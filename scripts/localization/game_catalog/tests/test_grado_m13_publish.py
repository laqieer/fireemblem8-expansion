"""Focused behavioral release-publication and completion-evidence tests for Restoration of Grado M13 (#341 / TC-GRADO-M13-001)."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import html as html_lib
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import artifact_guard
from scripts.modernize import bps_patch, patch_release, verify_rom_header as vrh
from scripts.workflow_pilot import worktree_cleanup as wc


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _render_inline_fixture_html(text: str) -> str:
    """Test-only helper rendering simple clean Markdown inline spans (`code`, **bold**, [text](url))
    into GitHub-style HTML for non-HTML-parser behavioral test fixtures."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "`":
            end = text.find("`", i + 1)
            if end != -1:
                out.append(f'<code class="notranslate">{html_lib.escape(text[i + 1 : end])}</code>')
                i = end + 1
                continue
        if text.startswith("**", i):
            end = text.find("**", i + 2)
            if end != -1:
                out.append(f"<strong>{html_lib.escape(text[i + 2 : end])}</strong>")
                i = end + 2
                continue
        if text[i] == "[":
            rb = text.find("]", i + 1)
            if rb != -1 and rb + 1 < n and text[rb + 1] == "(":
                rp = text.find(")", rb + 2)
                if rp != -1:
                    lbl = html_lib.escape(text[i + 1 : rb])
                    url = html_lib.escape(text[rb + 2 : rp], quote=True)
                    out.append(f'<a href="{url}">{lbl}</a>')
                    i = rp + 1
                    continue
        out.append(html_lib.escape(text[i]))
        i += 1
    return "".join(out)


def _render_fixture_html(md: str) -> str:
    """Test-only fixture renderer turning clean test Markdown comments/PR bodies into GitHub-style
    `body_html` so behavioral reconciliation tests exercise the real HTMLParser path. HTML-exclusion
    security tests feed exact verbatim GitHub `cmark-gfm` HTML directly instead of this helper."""
    if not isinstance(md, str) or not md.strip():
        return ""
    stripped = md.strip()
    if stripped.startswith("<pre>") and stripped.endswith("</pre>"):
        return stripped
    lines = md.splitlines()
    blocks: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```") or s.startswith("~~~"):
            ch = s[0]
            flen = len(s) - len(s.lstrip(ch))
            info = s[flen:].strip().lower()
            i += 1
            body_lines: list[str] = []
            while i < n and not (lines[i].strip().startswith(ch * flen) and not lines[i].strip().lstrip(ch)):
                body_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            escaped = html_lib.escape("\n".join(body_lines))
            if info == "json":
                blocks.append(f'<div class="highlight highlight-source-json"><pre class="notranslate">{escaped}</pre></div>')
            else:
                blocks.append(f'<pre class="notranslate"><code class="notranslate">{escaped}</code></pre>')
            continue
        if s.startswith(">"):
            bq: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq.append(lines[i].strip()[1:].lstrip())
                i += 1
            blocks.append(f"<blockquote><p>{_render_inline_fixture_html(chr(10).join(bq))}</p></blockquote>")
            continue
        if s.startswith("- "):
            items: list[str] = []
            while i < n and lines[i].strip().startswith("- "):
                item_txt = lines[i].strip()[2:]
                i += 1
                sub_ol: list[str] = []
                while i < n and re.match(r"^\s+[0-9]+\.\s+", lines[i]):
                    sub_ol.append(re.sub(r"^\s+[0-9]+\.\s+", "", lines[i]))
                    i += 1
                if sub_ol:
                    ol_html = "<ol>" + "".join(f"<li>{_render_inline_fixture_html(x)}</li>" for x in sub_ol) + "</ol>"
                    items.append(f"<li>{_render_inline_fixture_html(item_txt)}{ol_html}</li>")
                else:
                    items.append(f"<li>{_render_inline_fixture_html(item_txt)}</li>")
            blocks.append("<ul>" + "".join(items) + "</ul>")
            continue
        if re.match(r"^[0-9]+\.\s+", s):
            m0 = re.match(r"^([0-9]+)\.\s+", s)
            start_n = int(m0.group(1)) if m0 else 1
            ol_items: list[str] = []
            while i < n and re.match(r"^[0-9]+\.\s+", lines[i].strip()):
                ol_items.append(re.sub(r"^[0-9]+\.\s+", "", lines[i].strip()))
                i += 1
            start_attr = f' start="{start_n}"' if start_n != 1 else ""
            blocks.append(f"<ol{start_attr}>" + "".join(f"<li>{_render_inline_fixture_html(x)}</li>" for x in ol_items) + "</ol>")
            continue
        para: list[str] = []
        while i < n and lines[i].strip() and not lines[i].strip().startswith(("- ", ">", "```", "~~~")) and not re.match(r"^[0-9]+\.\s+", lines[i].strip()):
            para.append(lines[i])
            i += 1
        blocks.append("<p>" + "<br>".join(_render_inline_fixture_html(p) for p in para) + "</p>")
    return "\n".join(blocks)


def _attach_fixture_html(obj):
    """Recursively attach `body_html` to mock GitHub comment/PR dicts that provide `body` without
    an explicit `body_html` key (preserving explicit `body_html: None` or custom HTML verbatim)."""
    if isinstance(obj, dict):
        if "body" in obj and "body_html" not in obj and isinstance(obj["body"], str):
            obj["body_html"] = _render_fixture_html(obj["body"])
        for v in obj.values():
            _attach_fixture_html(v)
    elif isinstance(obj, list):
        for item in obj:
            _attach_fixture_html(item)
    return obj


class _HtmlFixtureGitHub(wc.GitHub):
    """Test-only wc.GitHub base class that attaches fixture `body_html` to mock REST responses
    that omit an explicit `body_html` key (while preserving explicit `body_html: None` or custom HTML)."""

    def get(self, *args, **kwargs):
        return _attach_fixture_html(super().get(*args, **kwargs))

    def pages(self, *args, **kwargs):
        return _attach_fixture_html(super().pages(*args, **kwargs))


class _DeterministicWorktreeGitHub(_HtmlFixtureGitHub):
    """Deterministic in-memory GitHub API stub for real disposable-Git worktree_cleanup tests."""
    def graphql(self, _query: str, _variables: dict | None = None):
        return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}

    def __init__(self, root: pathlib.Path, repo_name: str, head: str, merge: str, branch: str = "completed-topic"):
        super().__init__(root)
        self.repo_name = repo_name
        self.prefix = "repos/" + repo_name
        repo_obj = {"id": 91, "full_name": repo_name}
        pr = {
            "id": 101,
            "number": 101,
            "state": "closed",
            "merged": True,
            "merged_at": "2026-06-01T00:00:00Z",
            "merge_commit_sha": merge,
            "head": {"ref": branch, "sha": head, "repo": dict(repo_obj)},
            "base": {"ref": "master", "sha": merge, "repo": dict(repo_obj)},
        }
        run = {
            "id": 202,
            "workflow_id": 22,
            "run_number": 50,
            "run_attempt": 1,
            "check_suite_id": 303,
            "path": wc.BUILD_PATH,
            "event": "push",
            "head_branch": "master",
            "head_sha": merge,
            "repository": dict(repo_obj),
            "head_repository": dict(repo_obj),
            "status": "completed",
            "conclusion": "success",
            "created_at": "2026-06-01T00:00:05Z",
            "updated_at": "2026-06-01T00:05:00Z",
        }
        check = {
            "id": 404,
            "head_sha": merge,
            "check_suite": {"id": 303},
            "app": {"id": 505, "slug": "github-actions"},
            "name": "summary",
            "status": "completed",
            "conclusion": "success",
        }
        self._data = {
            "": {**repo_obj, "default_branch": "master"},
            "/git/ref/heads/master": {
                "ref": "refs/heads/master",
                "object": {"type": "commit", "sha": merge},
            },
            "/pulls": [pr],
            "/pulls/101": pr,
            "/actions/workflows/build.yml": {"id": 22, "path": wc.BUILD_PATH},
            "/actions/runs": {"workflow_runs": [run]},
            "/actions/runs/202": run,
            f"/commits/{merge}/check-runs": {"check_runs": [check]},
            f"/commits/{merge}/statuses": [],
        }

    def request(self, endpoint: str):
        path, _, query = endpoint.partition("?")
        if not path.startswith(self.prefix):
            raise AssertionError(f"unexpected GitHub API endpoint: {endpoint}")
        data = copy.deepcopy(self._data[path.removeprefix(self.prefix)])
        args = parse_qs(query)
        if "page" in args:
            offset = (int(args["page"][0]) - 1) * wc.PAGE_SIZE
            if isinstance(data, list):
                return data[offset : offset + wc.PAGE_SIZE]
            key = next(k for k in ("workflow_runs", "check_runs") if k in data)
            rows = data[key]
            return {"total_count": len(rows), key: rows[offset : offset + wc.PAGE_SIZE]}
        return data


class GradoM13PublishTests(unittest.TestCase):
    _DESIGN_ISSUE_TO_PR: dict[int, int] = {
        312: 1,
        369: 2,
        **{n: n - 314 for n in range(317, 325)},
    }

    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m13_slice",
            "examples/restoration-of-grado/m13/verify_m13_slice.py",
        )
        cls.m12 = _load_module(
            "grado_verify_m12_slice_for_m13_test",
            "examples/restoration-of-grado/m12/verify_m12_slice.py",
        )

        # Build one real deterministic 16 MiB -> 32 MiB M12 RC package fixture once for fast
        # reuse across positive and negative manifest/BPS tests (strictly inside build/).
        cls.build_dir = REPO_ROOT / "build"
        cls.build_dir.mkdir(parents=True, exist_ok=True)
        cls.commit = cls.verifier._git_head_sha(REPO_ROOT)
        cls.syn_base, cls.syn_contract = cls.m12.make_synthetic_fe8u_base()
        cls.syn_target = cls.m12._make_synthetic_primary_target(REPO_ROOT, cls.commit)
        with tempfile.TemporaryDirectory(prefix="grado-m13-fixture-", dir=cls.build_dir) as td:
            pkg_dir = pathlib.Path(td) / "rc-pkg"
            cls.sample_manifest = cls.m12.stage_m12_rc_package(
                cls.syn_base,
                cls.syn_target,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=cls.syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=cls.commit,
            )
            cls.sample_patch = (pkg_dir / cls.sample_manifest["patch_filename"]).read_bytes()

    def _valid_post_merge_evidence(
        self,
        *,
        master_commit: str = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d",
        master_build_run_id: int = 987654321,
    ) -> dict:
        return {
            "schema_version": 1,
            "issue": "#341",
            "case_id": "TC-GRADO-M13-001",
            "stage": "post_merge",
            "master_commit": master_commit,
            "master_build_run_id": master_build_run_id,
            "remote_completion_check_passed": True,
            "dependent_issues": {
                issue: {"status": "closed"} for issue in self.verifier.REQUIRED_DEPENDENT_ISSUES
            },
            "retrospective": copy.deepcopy(self.verifier.DEFAULT_DELIVERY_RETROSPECTIVE),
            "manual_testing_boundary": {
                "handoff_schema": ".github/manual-testing-handoff.json",
                "waiting_label": "waiting-for-manual-testing",
                "recorded_by_owner": True,
                "bypassed": False,
                "human_native_lqa_claimed": False,
                "physical_hardware_verified_by_agent": False,
                "lqa_authority": self.verifier.M13_MANUAL_TESTING_BOUNDARY["lqa_authority"],
                "open_manual_criteria": [],
                "criteria": {
                    "physical_gba_hardware": {
                        "case_id": "TC-GRADO-M13-001",
                        "bypassed": False,
                        "recorded_by_owner": True,
                        "commit": master_commit,
                        "actual_result": "Booted patched 32 MiB ROM on GBA SP + flashcart; verified SRAM persistence.",
                        "evidence_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                        "outcome": "accepted",
                    },
                    "human_visual_audio_ux": {
                        "case_id": "TC-GRADO-M13-001",
                        "bypassed": False,
                        "recorded_by_owner": True,
                        "commit": master_commit,
                        "actual_result": "Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing.",
                        "evidence_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                        "outcome": "accepted",
                    },
                },
            },
            "worktree_cleanup": {
                "mode": "dry-run",
                "repository": "laqieer/fireemblem8-expansion",
                "results": [
                    {
                        "path": "/workspace/coordinator",
                        "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                ],
            },
        }

    _DEFAULT_COMPLETION_EVIDENCE_URL = (
        "https://github.com/user-attachments/assets/11111111-2222-3333-4444-555555555555"
    )
    _DEFAULT_POSITIVE_ARTIFACT_SHA256 = (
        "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"
    )

    @staticmethod
    def _format_activation_comment(
        *,
        case_id: str = "TC-GRADO-M13-001",
        commit: str,
        manual_criterion: str | None = None,
        manual_criteria: list[str] | tuple[str, ...] | str | None = None,
        mention: str = "@laqieer",
        positive_artifact_path: str = "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba",
        positive_artifact_sha256: str = _DEFAULT_POSITIVE_ARTIFACT_SHA256,
        control_artifact_path: str = "build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.gba",
        control_artifact_sha256: str = "1f2e3d4c5b6a798091a2b3c4d5e6f7081f2e3d4c5b6a798091a2b3c4d5e6f708",
        environment: str = "Physical GBA SP (AGS-101) + EverDrive GBA Mini",
        clean_state: str = "Fresh blank SRAM at save_compat_epoch 256 with no prior saves",
        steps: list[str] | None = None,
        expected: str = "32 MiB primary ROM boots cleanly, renders trilingual text, and persists epoch-256 SRAM.",
        requested_judgment: str = "Confirm physical GBA hardware boot, timing, battery SRAM persistence, and visual/audio/UX quality.",
        merge_hold: bool = True,
        closure_hold: bool = True,
    ) -> str:
        step_lines = steps if steps is not None else [
            "Patch clean FE8U rev-0 with the primary BPS patch and flash to cartridge.",
            "Boot on GBA hardware, select language, start CH-00, save, power-cycle, and reload.",
        ]
        rendered_steps = "\n".join(f"  {i}. {text}" for i, text in enumerate(step_lines, 1))
        crit_lines: list[str] = []
        if manual_criterion is not None:
            crit_lines.append(f"- **manual_criterion:** `{manual_criterion}`")
        if manual_criteria is not None:
            if isinstance(manual_criteria, str):
                crit_lines.append(f"- **manual_criteria:** {manual_criteria}")
            else:
                crit_lines.append(f"- **manual_criteria:** [{', '.join(manual_criteria)}]")
        crit_block = ("\n".join(crit_lines) + "\n") if crit_lines else ""
        return (
            f"{mention} Manual-testing handoff activated.\n\n"
            f"- **case_id:** `{case_id}`\n"
            f"- **commit:** `{commit}`\n"
            f"{crit_block}"
            f"- **positive_artifact_path:** `{positive_artifact_path}`\n"
            f"- **positive_artifact_sha256:** `{positive_artifact_sha256}`\n"
            f"- **control_artifact_path:** `{control_artifact_path}`\n"
            f"- **control_artifact_sha256:** `{control_artifact_sha256}`\n"
            f"- **environment:** `{environment}`\n"
            f"- **clean_state:** `{clean_state}`\n"
            f"- **steps:**\n{rendered_steps}\n"
            f"- **expected:** `{expected}`\n"
            f"- **requested_judgment:** `{requested_judgment}`\n"
            f"- **merge_hold:** `{'true' if merge_hold else 'false'}`\n"
            f"- **closure_hold:** `{'true' if closure_hold else 'false'}`\n"
        )

    @classmethod
    def _format_completion_comment(
        cls,
        *,
        case_id: str = "TC-GRADO-M13-001",
        commit: str,
        manual_criterion: str | None = None,
        manual_criteria: list[str] | tuple[str, ...] | str | None = None,
        outcome: str = "accepted",
        actual_result: str = "Booted patched 32 MiB ROM on GBA SP + flashcart; verified SRAM persistence.",
        evidence_url: str | None = _DEFAULT_COMPLETION_EVIDENCE_URL,
        other_ownership: bool | None = None,
        ownership_reason: str | None = None,
    ) -> str:
        lines = [
            f"- **case_id:** `{case_id}`",
            f"- **commit:** `{commit}`",
        ]
        if manual_criterion is not None:
            lines.append(f"- **manual_criterion:** `{manual_criterion}`")
        if manual_criteria is not None:
            if isinstance(manual_criteria, str):
                lines.append(f"- **manual_criteria:** {manual_criteria}")
            else:
                lines.append(f"- **manual_criteria:** [{', '.join(manual_criteria)}]")
        lines.extend([
            f"- **outcome:** `{outcome}`",
            f"- **actual_result:** {actual_result}",
        ])
        if evidence_url is not None:
            lines.append(f"- **evidence_url:** {evidence_url}")
        if other_ownership is not None:
            lines.append(f"- **other_ownership:** `{'true' if other_ownership else 'false'}`")
        if ownership_reason is not None:
            lines.append(f"- **ownership_reason:** {ownership_reason}")
        return "\n".join(lines) + "\n"

    def _passing_published_release(
        self,
        master_sha: str,
        *,
        package_dir: pathlib.Path | None = None,
        tag_name: str = "restoration-of-grado-v1.0.0",
        draft: bool = False,
        prerelease: bool = False,
        target_commitish: str | None = None,
        resolved_tag_commit: str | None = None,
        omit_resolved_tag_commit: bool = False,
        tag_resolution_error: str | None = None,
    ) -> dict:
        assets: list[dict] = []
        if package_dir is not None:
            for idx, fname in enumerate(sorted(self.verifier.GRADO_RELEASE_REQUIRED_FILES), 1):
                raw = (package_dir / fname).read_bytes()
                assets.append(
                    {
                        "id": 8000 + idx,
                        "name": fname,
                        "size": len(raw),
                        "state": "uploaded",
                        "digest": f"sha256:{patch_release.sha256(raw)}",
                        "browser_download_url": (
                            f"https://github.com/laqieer/fireemblem8-expansion/releases/download/{tag_name}/{fname}"
                        ),
                    }
                )
        else:
            for idx, fname in enumerate(sorted(self.verifier.GRADO_RELEASE_REQUIRED_FILES), 1):
                digest = hashlib.sha256(f"{master_sha}:{fname}".encode("utf-8")).hexdigest()
                assets.append(
                    {
                        "id": 8000 + idx,
                        "name": fname,
                        "size": 1024 * idx,
                        "state": "uploaded",
                        "digest": f"sha256:{digest}",
                        "browser_download_url": (
                            f"https://github.com/laqieer/fireemblem8-expansion/releases/download/{tag_name}/{fname}"
                        ),
                    }
                )
        rec: dict = {
            "id": 77001,
            "tag_name": tag_name,
            "name": "Restoration of Grado v1.0.0",
            "html_url": f"https://github.com/laqieer/fireemblem8-expansion/releases/tag/{tag_name}",
            "draft": draft,
            "prerelease": prerelease,
            "target_commitish": target_commitish if target_commitish is not None else master_sha,
            "published_at": "2026-06-01T01:00:00Z",
            "assets": assets,
        }
        if not omit_resolved_tag_commit:
            rec["resolved_tag_commit"] = resolved_tag_commit if resolved_tag_commit is not None else master_sha
        if tag_resolution_error is not None:
            rec["tag_resolution_error"] = tag_resolution_error
        return rec

    def _expected_package_identities_for_release(self, rel: dict) -> tuple[dict, str]:
        files = {
            a["name"]: {"size": a["size"], "sha256": a["digest"].removeprefix("sha256:")}
            for a in rel["assets"]
        }
        return files, files[self.verifier.GRADO_PATCH_FILENAME]["sha256"]

    def _passing_m12_qualification(
        self,
        rom_sha256: str,
        commit: str,
        *,
        automated_rc_checks_passed: bool = True,
    ) -> dict:
        """Build a valid M12 check_m12_all qualification payload bound to (rom_sha256, commit)."""
        dense_scenes: dict[str, dict] = {}
        for ch_label in self.m12.REQUIRED_TEST_PERF_CHAPTERS:
            sc: dict = {
                "completed_main_loops": 300,
                "observed_stack_headroom_bytes": self.m12.MIN_TEST_PERF_STACK_HEADROOM_BYTES + 256,
                "stalls": 0,
            }
            if ch_label in self.m12.HEAVY_WORKLOAD_PERF_CHAPTERS:
                sc["heavy_workload_phase"] = {
                    "completed_main_loops": 240,
                    "observed_stack_headroom_bytes": self.m12.MIN_TEST_PERF_STACK_HEADROOM_BYTES + 128,
                    "stalls": 0,
                }
                sc["idle_cursor_baseline"] = {
                    "completed_main_loops": 120,
                    "observed_stack_headroom_bytes": self.m12.MIN_TEST_PERF_STACK_HEADROOM_BYTES + 256,
                    "stalls": 0,
                }
            dense_scenes[ch_label] = sc
        assertions_by_key: dict[str, dict] = {
            "m1_ch00_ch02_progression_prep_choices_retire_suspend_seize": {
                "ch00_clear_to_ch02_prep_gold": 2000,
                "prep_reload_gold": 2000,
                "title_vram_matches_intro_and_savemenu": True,
                "choice_branches_verified": list(self.m12.EXPECTED_M1_CHOICE_BRANCHES),
                "choice_branch_count": len(self.m12.EXPECTED_M1_CHOICE_BRANCHES),
                "retire_suspend_resume": {"turn": 4, "legitimacy": 1, "natasha_retired": 1},
                "seize_ending_next_chapter": 3,
                "sallycursor_provider_binding": {"container_symbol": "gProcScr_SallyCursor"},
            },
            "m2_ch01_ch04_titles_banner_escape_and_provider_binding": {
                "ch01": {"map_size": [17, 12]},
                "ch03": {"wyvern_kept": 3, "baldric_gone": 1, "suspend_resume_verified": True},
                "ch04": {"green_ai_civ01_evacuated": 1, "suspend_resume_verified": True, "next_chapter_index": 5},
                "cp_perform_provider_binding": {"container_symbol": "gProcScr_CpPerform"},
            },
            "m3_ch06_ch08_skip_held_a_cancel_and_choices": {
                "choice_chapters_verified": 2,
                "ch06_renais": {
                    "held_a_start_blocked": True,
                    "b_blocked_on_3way": True,
                    "confirm_held_a_blocked": True,
                    "b_cancel_left_unset": True,
                    "confirmed_onehot": 2,
                    "next_chapter": 8,
                },
                "ch08_saltroad": {
                    "held_a_start_blocked": True,
                    "b_blocked_on_3way": True,
                    "confirm_held_a_blocked": True,
                    "b_cancel_left_unset": True,
                    "confirmed_onehot": 4,
                    "next_chapter": 10,
                },
            },
            "m4_ch09_ch12_medical_truth_ration_and_summons": {
                "m4_live_scenarios_verified": list(self.m12.EXPECTED_M4_LIVE_SCENARIOS),
                "m4_live_scenario_count": len(self.m12.EXPECTED_M4_LIVE_SCENARIOS),
                "ch11_seize_blocked_before_delivery": True,
                "ch11_choice_ration_cancel_then_confirm": "FRONTIER",
                "ch11_persisted_gold": 5000,
                "ch12_denial_cores_sealed": 4,
                "ch12_denial_cores_knoll_retired": 3,
            },
        }
        executed_regs = {
            key: {
                "passed": True,
                "patched_rom_sha256": rom_sha256,
                "function": f"verify_{key}",
                "elapsed_seconds": 0.25,
                "assertions": assertions_by_key.get(key, {"status": "ok"}),
            }
            for key in self.m12.REQUIRED_RETAINED_REGRESSION_KEYS
        }
        return {
            "status": "pending_manual_hardware_av_ux",
            "rc_qualified": False,
            "automated_rc_checks_passed": automated_rc_checks_passed,
            "reproducible_build": {
                "git_commit": commit,
                "rom_a_sha256": rom_sha256,
                "rom_b_sha256": rom_sha256,
                "pt_load_binding_a": {"rom_sha256": rom_sha256},
                "pt_load_binding_b": {"rom_sha256": rom_sha256},
            },
            "copyright_packaging": {
                "synthetic_base_package": {"target_rom_sha256": rom_sha256, "roundtrip_byte_exact": True},
                "real_fe8u_base_package": {
                    "tested": True,
                    "status": "ok",
                    "git_commit": commit,
                    "target_rom_sha256": rom_sha256,
                    "target_roundtrip_exact": True,
                },
            },
            "rom_space_and_save_compat": {
                "primary": {"rom_sha256": rom_sha256, "pt_load_binding": {"rom_sha256": rom_sha256}}
            },
            "regression_suite": {
                "patched_rom_sha256": rom_sha256,
                "test_perf": {
                    "status": "ok",
                    "rom_sha256": rom_sha256,
                    "elf_rom_binding_verified": True,
                    "dense_scene_perf": dense_scenes,
                },
                "executed_retained_regressions": executed_regs,
            },
        }

    def _passing_manual_observations(
        self,
        master_sha: str,
        *,
        positive_artifact_sha256: str | None = None,
    ) -> dict:
        pos_sha = positive_artifact_sha256 or self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        hw_act = {
            "id": 123456700,
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                positive_artifact_sha256=pos_sha,
            ),
            "created_at": "2026-06-01T00:05:00Z",
        }
        hw_comp = {
            "id": 123456789,
            "url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Booted patched 32 MiB ROM on GBA SP + flashcart; verified SRAM persistence.",
            ),
            "created_at": "2026-06-01T00:15:00Z",
        }
        ux_act = {
            "id": 987654300,
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654300",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 555,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                positive_artifact_sha256=pos_sha,
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }
        ux_comp = {
            "id": 987654321,
            "url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 555,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                outcome="accepted",
                actual_result="Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing.",
            ),
            "created_at": "2026-06-01T00:20:00Z",
        }
        ux_orig_act = {
            "id": 123456701,
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456701",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                positive_artifact_sha256=pos_sha,
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }
        ux_orig_comp = {
            "id": 123456790,
            "url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456790",
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456790",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                outcome="accepted",
                actual_result="Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing on #341.",
            ),
            "created_at": "2026-06-01T00:16:00Z",
        }
        return {
            "physical_gba_hardware": {
                "completion_comment": hw_comp,
                "activation_comment": None,
                "issue_comments": [hw_act, hw_comp],
                "target_pr": {
                    "is_pr": False,
                    "number": 341,
                    "state": "closed",
                    "head_sha": None,
                },
                "error": None,
            },
            "human_visual_audio_ux": {
                "completion_comment": ux_comp,
                "activation_comment": None,
                "issue_comments": [ux_act, ux_comp],
                "target_pr": {
                    "is_pr": True,
                    "number": 555,
                    "state": "closed",
                    "head_sha": master_sha,
                    "merged": True,
                    "merge_commit_sha": master_sha,
                },
                "error": None,
            },
            "originating_issue": {
                "number": 341,
                "kind": "issue",
                "state": "closed",
                "has_waiting_label": False,
                "issue_comments": [hw_act, hw_comp, ux_orig_act, ux_orig_comp],
                "error": None,
            },
            "linked_open_implementation_prs": [],
            "labeled_cleanup_targets": [],
            "target_discovery_error": None,
        }

    def _passing_dependent_issues_observation(self, master_sha: str, run_id: int) -> dict:
        out: dict[str, dict] = {}
        for idx, issue in enumerate(self.verifier.REQUIRED_DEPENDENT_ISSUES, 1):
            inum = int(issue.lstrip("#"))
            if issue in self.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                design_sha = hashlib.sha1(f"design:{issue}:{master_sha}".encode("utf-8")).hexdigest()
                out[issue] = {
                    "number": inum,
                    "dependency_class": "design_repo",
                    "state": "closed",
                    "state_reason": "completed",
                    "delivery_pr": {
                        "repo": self.verifier.DESIGN_REPO_NAME,
                        "number": self._DESIGN_ISSUE_TO_PR[inum],
                        "relationship": "owner_closing_comment",
                        "state": "closed",
                        "merged": True,
                        "merge_commit_sha": design_sha,
                        "base_ref": "main",
                        "merged_at": "2026-06-01T00:00:00Z",
                    },
                    "delivery_error": None,
                }
            else:
                dep_sha = hashlib.sha1(f"impl:{issue}:{master_sha}".encode("utf-8")).hexdigest()
                out[issue] = {
                    "number": inum,
                    "dependency_class": "implementation_repo",
                    "state": "closed",
                    "state_reason": "completed",
                    "delivery_pr": {
                        "repo": "laqieer/fireemblem8-expansion",
                        "number": 300 + idx,
                        "relationship": "pr_closing_keyword",
                        "state": "closed",
                        "merged": True,
                        "merge_commit_sha": dep_sha,
                        "base_ref": "master",
                        "merged_at": "2026-06-01T00:00:00Z",
                    },
                    "merge_commit_is_master_ancestor": True,
                    "proof_commit_sha": dep_sha,
                    "proof_commit_contains_merge": True,
                    "proof_commit_is_master_ancestor": True,
                    "master_build_run": {
                        "id": run_id + idx,
                        "workflow_path": wc.BUILD_PATH,
                        "event": "push",
                        "head_branch": "master",
                        "head_sha": dep_sha,
                        "status": "completed",
                        "conclusion": "success",
                        "created_at": "2026-06-01T00:00:05Z",
                    },
                    "delivery_error": None,
                }
        return out

    @staticmethod
    def _passing_worktree_observation(
        retained_rows: list[dict] | None = None,
    ) -> dict:
        rows = retained_rows if retained_rows is not None else [
            {
                "path": "/workspace/coordinator",
                "decision": "retained",
                "reasons": ["current, source, repository, home, or ancestor path is protected"],
                "allocated_bytes": None,
            }
        ]
        return {
            "registered_worktrees": sorted(r["path"] for r in rows),
            "coordinator_path": rows[0]["path"],
            "preserved_paths": [rows[0]["path"]],
            "live_plan": {
                "mode": "dry-run",
                "repository": "laqieer/fireemblem8-expansion",
                "results": rows,
            },
            "error": None,
        }

    def _passing_delivery_observer(
        self,
        overrides: dict | None = None,
        *,
        positive_artifact_sha256: str | None = None,
    ):
        def _observe(repo_root: pathlib.Path, master_sha: str, run_id: int) -> dict:
            obs = {
                "origin_master_sha": master_sha,
                "github_master_sha": master_sha,
                "master_build_run": {
                    "id": run_id,
                    "workflow_path": wc.BUILD_PATH,
                    "event": "push",
                    "head_branch": "master",
                    "head_sha": master_sha,
                    "status": "completed",
                    "conclusion": "success",
                },
                "remote_completion_check": {
                    "command": "make remote-completion-check",
                    "passed": True,
                    "exit_code": 0,
                    "checked_commit": master_sha,
                    "detail": f"Remote completion gate passed: {master_sha} (laqieer/fireemblem8-expansion)",
                },
                "dependent_issues": self._passing_dependent_issues_observation(master_sha, run_id),
                "manual_handoff_observations": self._passing_manual_observations(
                    master_sha, positive_artifact_sha256=positive_artifact_sha256
                ),
                "worktree_cleanup_observation": self._passing_worktree_observation(),
                "published_release_observation": {
                    "releases": [self._passing_published_release(master_sha)],
                    "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                    "error": None,
                },
                "errors": [],
            }
            if overrides:
                for k, v in overrides.items():
                    if callable(v):
                        obs[k] = v(obs.get(k), master_sha)
                    elif isinstance(v, dict) and isinstance(obs.get(k), dict):
                        obs[k] = {**obs[k], **v}
                    else:
                        obs[k] = v
            _attach_fixture_html(obs.get("manual_handoff_observations"))
            return obs

        return _observe

    def _make_non_synthetic_base_and_target(self, commit: str) -> tuple[bytes, patch_release.BaseContract, bytes]:
        """Build a distinct non-synthetic-marker 16 MiB base + 32 MiB target pair strictly in memory
        to exercise the production_package path with a test-patched FE8U_REV0 contract."""
        pattern = bytes((i * 53 + 91) & 0xFF for i in range(4096))
        reps, rem = divmod(patch_release.BASE_ROM_SIZE, len(pattern))
        buf = bytearray(pattern * reps + pattern[:rem])
        buf[0x00:0x04] = b"\x2E\x00\x00\xEA"
        buf[0x04:0x14] = artifact_guard.GBA_LOGO_PREFIX
        buf[0xA0:0xAC] = patch_release.BASE_TITLE.encode("ascii")
        buf[0xAC:0xB0] = patch_release.BASE_GAME_CODE.encode("ascii")
        buf[0xB0:0xB2] = patch_release.BASE_MAKER_CODE.encode("ascii")
        buf[0xB2] = patch_release.BASE_FIXED_BYTE
        buf[0xB3:0xBC] = b"\x00" * 9
        buf[0xBC] = patch_release.BASE_REVISION
        buf[0xBD] = vrh.compute_checksum(bytes(buf))
        base_bytes = bytes(buf)
        base_contract = patch_release.BaseContract(
            size=len(base_bytes),
            sha256=patch_release.sha256(base_bytes),
            sha1=hashlib.sha1(base_bytes).hexdigest(),
            checksum=buf[0xBD],
        )
        # Target without the synthetic fixture marker at 0x01000000
        target_buf = bytearray(self.m12._make_synthetic_primary_target(REPO_ROOT, commit))
        target_buf[0x01000000:0x01000010] = b"GRADO-PROD-TEST!"
        return base_bytes, base_contract, bytes(target_buf)

    # -------------------------------------------------------------------------
    # Positive Tests
    # -------------------------------------------------------------------------
    def test_m13_artifact_guard_and_manifest_bps_roundtrip(self) -> None:
        ag = self.verifier.check_m13_artifact_guard(REPO_ROOT, revision="HEAD")
        self.assertEqual(ag["status"], "ok")
        self.assertEqual(ag["exit_code"], 0)
        self.assertEqual(ag["findings_count"], 0)

        verified = self.verifier.verify_m13_release_manifest(
            self.sample_manifest,
            base_bytes=self.syn_base,
            patch_bytes=self.sample_patch,
            expected_target_bytes=self.syn_target,
        )
        self.assertEqual(verified["status"], "ok")
        self.assertTrue(verified["roundtrip_byte_exact"])
        self.assertEqual(verified["save_compat_epoch"], 256)
        self.assertFalse(verified["contingency_required"])
        self.assertEqual(len(verified["patch_sha256"]), 64)
        self.assertEqual(len(verified["target_rom_sha256"]), 64)
        self.assertEqual(len(verified["base_rom_sha256"]), 64)
        self.assertEqual(verified["git_commit"], self.commit)

    def test_m13_parsed_registry_inventory_profiles_and_provenance(self) -> None:
        res = self.verifier.check_m13_release_docs_and_registry(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["registry_cases_verified"], len(self.verifier.EXPECTED_GRADO_CASE_SEQUENCE))
        self.assertEqual(res["inventory_docs_verified"], len(self.verifier.EXPECTED_GRADO_DOC_PATHS))

        profiles = res["profiles_verified"]
        self.assertEqual(
            set(profiles.keys()),
            {"primary", "en-backup", "ja-backup", "zh-Hans-backup", "reference"},
        )
        for prof, info in profiles.items():
            self.assertEqual(info["save_compat_epoch"], 256, prof)
            self.assertEqual(len(info["config_fingerprint"]), 16, prof)
        self.assertEqual(profiles["primary"]["rom_size_bytes"], 32 * 1024 * 1024)
        self.assertEqual(profiles["primary"]["enabled_locales"], ["en", "ja", "zh-Hans"])
        self.assertEqual(profiles["reference"]["rom_size_bytes"], 16 * 1024 * 1024)

        fp = res["font_provenance"]
        self.assertEqual(fp["total_glyphs"], fp["fehrr_glyphs"] + fp["febuilder_fallback_glyphs"])
        self.assertEqual(fp["total_glyphs"], 7829)
        self.assertEqual(fp["fehrr_glyphs"], 7806)
        self.assertEqual(fp["febuilder_fallback_glyphs"], 23)
        self.assertGreater(fp["total_aligned_bytes"], 500000)

        pp = res["portrait_provenance"]
        self.assertEqual(pp["total_packages"], 31)
        self.assertEqual(pp["generated_original_packages"], 27)
        self.assertEqual(pp["existing_components_aliases"], 4)
        self.assertEqual(
            pp["early_325_portraits"],
            ["CHAR-ODO", "CHAR-PERRIN", "CHAR-RODERICH", "CHAR-INGRID"],
        )

    def test_m13_read_only_worktree_cleanup_planner_live_and_disposable_repo(self) -> None:
        # 1. Real repository read-only check on the active M13 worktree
        live = self.verifier.check_m13_worktree_cleanup_plan(REPO_ROOT)
        self.assertEqual(live["status"], "ok")
        self.assertEqual(live["mode"], "dry-run")
        self.assertFalse(live["fabricated_freed_bytes_present"])
        self.assertGreaterEqual(live["retained_count"], 1)
        self.assertEqual(live["removed_count"], 0)
        by_path = {r["path"]: r for r in live["results"]}
        self.assertEqual(by_path[str(REPO_ROOT.resolve())]["decision"], "retained")
        self.assertTrue(by_path[str(REPO_ROOT.resolve())]["reasons"])

        if not (sys.platform == "linux" and pathlib.Path("/proc/self/mountinfo").is_file()):
            return

        # 2. Real disposable Git repo with 4 linked worktrees: eligible, active-preserved, dirty, ambiguous
        with tempfile.TemporaryDirectory(prefix="grado-m13-wt-", dir=self.build_dir) as td_str:
            sandbox = pathlib.Path(td_str).resolve()
            root = sandbox / "repo"
            wt_completed = sandbox / "wt-completed"
            wt_active = sandbox / "wt-active"
            wt_dirty = sandbox / "wt-dirty"
            wt_detached = sandbox / "wt-detached"
            root.mkdir()

            def _git(cwd: pathlib.Path, *args: str) -> str:
                env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
                env.update(
                    GIT_CONFIG_NOSYSTEM="1",
                    GIT_CONFIG_GLOBAL=os.devnull,
                    GIT_TERMINAL_PROMPT="0",
                )
                cp = subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return cp.stdout.strip()

            _git(root, "init", "-q", "-b", "master")
            _git(root, "config", "user.email", "m13-test@example.invalid")
            _git(root, "config", "user.name", "M13 Test")
            _git(root, "config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("base\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "base")

            # Completed merged worktree
            _git(root, "worktree", "add", "-qb", "completed-topic", str(wt_completed))
            (wt_completed / "README.txt").write_text("done\n", encoding="utf-8")
            _git(wt_completed, "commit", "-qam", "completed work")
            head_sha = _git(wt_completed, "rev-parse", "HEAD")
            _git(root, "merge", "-q", "--no-ff", "completed-topic", "-m", "merge completed")
            merge_sha = _git(root, "rev-parse", "HEAD")

            # Active preserved worktree, dirty worktree, and detached ambiguous worktree
            _git(root, "worktree", "add", "-qb", "active-topic", str(wt_active))
            _git(root, "worktree", "add", "-qb", "dirty-topic", str(wt_dirty))
            (wt_dirty / "untracked.txt").write_text("wip\n", encoding="utf-8")
            _git(root, "worktree", "add", "-q", "--detach", str(wt_detached), merge_sha)

            repo_name = "example/grado-m13-worktree"
            _git(root, "remote", "add", "origin", f"https://github.com/{repo_name}.git")
            api = _DeterministicWorktreeGitHub(root, repo_name, head_sha, merge_sha)

            orig_iterdir = pathlib.Path.iterdir

            def _owned_procs(path_obj: pathlib.Path):
                if path_obj == pathlib.Path("/proc"):
                    return iter([path_obj / str(os.getpid())])
                return orig_iterdir(path_obj)

            with patch.object(pathlib.Path, "iterdir", _owned_procs):
                plan = self.verifier.check_m13_worktree_cleanup_plan(
                    root,
                    targets=[wt_completed, wt_active, wt_dirty, wt_detached],
                    preserve=[root, wt_active],
                    dirty_or_ambiguous_paths=[wt_dirty, wt_detached],
                    github_adapter=api,
                )

            self.assertEqual(plan["status"], "ok")
            self.assertEqual(plan["mode"], "dry-run")
            self.assertEqual(plan["eligible_count"], 1)
            self.assertEqual(plan["retained_count"], 3)
            self.assertEqual(plan["removed_count"], 0)
            self.assertFalse(plan["fabricated_freed_bytes_present"])

            rows = {r["path"]: r for r in plan["results"]}
            self.assertEqual(rows[str(wt_completed)]["decision"], "eligible")
            self.assertIsInstance(rows[str(wt_completed)]["allocated_bytes"], int)
            self.assertGreater(rows[str(wt_completed)]["allocated_bytes"], 0)
            for retained_p in (wt_active, wt_dirty, wt_detached):
                self.assertEqual(rows[str(retained_p)]["decision"], "retained")
                self.assertTrue(rows[str(retained_p)]["reasons"])
                self.assertTrue(retained_p.is_dir())
            # Dry-run planner MUST NOT delete even the eligible worktree!
            self.assertTrue(wt_completed.is_dir())

    def test_m13_completion_evidence_pre_merge_and_post_merge(self) -> None:
        # Honest pre-merge evaluation MUST return pending_master_merge, never faking complete/green
        pre = self.verifier.build_pre_merge_completion_evidence(REPO_ROOT)
        pre_res = self.verifier.validate_m13_completion_evidence(
            pre,
            active_worktree_paths=[REPO_ROOT, pathlib.Path.cwd().resolve()],
        )
        self.assertEqual(pre_res["status"], "pending_master_merge")
        self.assertFalse(pre_res["publish_ready_for_closure"])
        self.assertIsNone(pre_res["master_commit"])
        self.assertIsNone(pre_res["master_build_run_id"])
        self.assertFalse(pre_res["remote_completion_check_passed"])
        self.assertFalse(pre_res["manual_testing_bypassed"])
        self.assertEqual(pre_res["dependent_issues_checked"], len(self.verifier.REQUIRED_DEPENDENT_ISSUES))
        self.assertGreaterEqual(len(pre_res["pending_gates"]), 3)

        # Complete post-merge evidence evaluated OFFLINE (caller JSON alone) MUST NEVER
        # grant publish_ready_for_closure=True, manual_handoff_verified=True,
        # worktree_cleanup_complete=True, or status=="complete" — only schema_valid_only!
        post = self._valid_post_merge_evidence()
        offline_res = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
        )
        self.assertEqual(offline_res["status"], "schema_valid_only")
        self.assertFalse(offline_res["publish_ready_for_closure"])
        self.assertFalse(offline_res["authoritatively_verified"])
        self.assertFalse(offline_res["remote_completion_check_passed"])
        self.assertTrue(offline_res["worktree_cleanup_schema_valid"])
        self.assertFalse(offline_res["worktree_cleanup_complete"])
        self.assertTrue(offline_res["manual_handoff"]["schema_valid"])
        self.assertFalse(offline_res["manual_handoff_verified"])

        # Standalone completion-evidence verification WITH authoritative delivery observation
        # (and NO audited production package / qualified target ROM) MUST remain strictly
        # evidence-only and non-closure-ready (status == "authoritative_evidence_only")!
        standalone_res = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(),
        )
        self.assertEqual(standalone_res["status"], "authoritative_evidence_only")
        self.assertFalse(standalone_res["publish_ready_for_closure"])
        self.assertFalse(standalone_res["release_qualified"])
        self.assertFalse(standalone_res["published_artifact_verified"])
        self.assertFalse(standalone_res["authoritatively_verified"])
        self.assertTrue(standalone_res["authoritative_delivery"]["verified"])
        self.assertTrue(standalone_res["worktree_cleanup_complete"])
        self.assertFalse(standalone_res["manual_handoff_verified"])
        self.assertTrue(standalone_res["manual_handoff"]["timeline_verified"])
        self.assertFalse(standalone_res["manual_handoff"]["target_artifact_bound"])

        # Complete post-merge evidence WITH authoritative delivery verification AND audited
        # production package identities + target ROM SHA-256 matching the published GitHub Release!
        default_rel = self._passing_published_release(post["master_commit"])
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        post_res = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertEqual(post_res["status"], "complete")
        self.assertTrue(post_res["publish_ready_for_closure"])
        self.assertTrue(post_res["release_qualified"])
        self.assertTrue(post_res["published_artifact_verified"])
        self.assertTrue(post_res["authoritatively_verified"])
        self.assertTrue(post_res["worktree_cleanup_complete"])
        self.assertTrue(post_res["manual_handoff_verified"])
        self.assertEqual(post_res["master_commit"], post["master_commit"])
        self.assertEqual(post_res["master_build_run_id"], 987654321)
        self.assertTrue(post_res["remote_completion_check_passed"])
        self.assertFalse(post_res["manual_testing_bypassed"])
        self.assertEqual(post_res["pending_dependent_issues"], [])

        # Conservative dry-run worktree report where ALL registered targets are retained with
        # valid reasons MUST remain acceptable for completion (zero unapplied eligible targets).
        retained_rows = [
            {
                "path": "/workspace/coordinator",
                "decision": "retained",
                "reasons": ["current, source, repository, home, or ancestor path is protected"],
                "allocated_bytes": None,
            },
            {
                "path": "/workspace/ambiguous-detached",
                "decision": "retained",
                "reasons": ["bare/detached/ambiguous worktree"],
                "allocated_bytes": None,
            },
        ]
        post_all_retained = self._valid_post_merge_evidence()
        post_all_retained["worktree_cleanup"] = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": retained_rows,
        }
        retained_res = self.verifier.validate_m13_completion_evidence(
            post_all_retained,
            active_worktree_paths=["/workspace/coordinator"],
            dirty_or_ambiguous_worktree_paths=["/workspace/ambiguous-detached"],
            delivery_observer=self._passing_delivery_observer(
                {"worktree_cleanup_observation": self._passing_worktree_observation(retained_rows)}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertEqual(retained_res["status"], "complete")
        self.assertTrue(retained_res["publish_ready_for_closure"])
        self.assertTrue(retained_res["worktree_cleanup_complete"])
        self.assertEqual(retained_res["unapplied_eligible_worktrees"], [])

    def test_m13_authoritative_delivery_observer_live_adapter_wiring(self) -> None:
        run_id = 987654321
        repo_name = "laqieer/fireemblem8-expansion"

        # Build a real disposable Git repo with real registered worktrees so
        # observe_m13_authoritative_delivery exercises REAL git worktree list --porcelain,
        # REAL worktree_cleanup across all registered worktrees, AND REAL GitHub API comment fetches.
        with tempfile.TemporaryDirectory(prefix="grado-m13-live-obs-", dir=self.build_dir) as td_str:
            sandbox = pathlib.Path(td_str).resolve()
            root = sandbox / "repo"
            wt_active = sandbox / "wt-active"
            root.mkdir()

            def _git(cwd: pathlib.Path, *args: str) -> str:
                env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
                env.update(
                    GIT_CONFIG_NOSYSTEM="1",
                    GIT_CONFIG_GLOBAL=os.devnull,
                    GIT_TERMINAL_PROMPT="0",
                )
                cp = subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return cp.stdout.strip()

            _git(root, "init", "-q", "-b", "master")
            _git(root, "config", "user.email", "m13-live@example.invalid")
            _git(root, "config", "user.name", "M13 Live")
            _git(root, "config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("dependency merge\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "earlier dependency merge")
            dep_merge_sha = _git(root, "rev-parse", "HEAD")
            (root / "README.txt").write_text("master\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "master release")
            master_sha = _git(root, "rev-parse", "HEAD")
            design_merge_sha = "11223344556677889900aabbccddeeff00112233"
            _git(root, "remote", "add", "origin", f"https://github.com/{repo_name}.git")
            _git(root, "update-ref", "refs/remotes/origin/master", master_sha)
            _git(root, "worktree", "add", "-qb", "active-topic", str(wt_active))

            ev_payload = self._valid_post_merge_evidence(master_commit=master_sha, master_build_run_id=run_id)
            ev_payload["worktree_cleanup"] = {
                "mode": "dry-run",
                "repository": repo_name,
                "results": [
                    {
                        "path": str(root),
                        "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_active),
                        "decision": "retained",
                        "reasons": ["explicitly preserved active workspace"],
                        "allocated_bytes": None,
                    },
                ],
            }

            hw_act = {
                "id": 123456700,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
                "user": {"login": "github-actions[bot]"},
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001", commit=master_sha, manual_criterion="physical_gba_hardware"
                ),
                "created_at": "2026-06-01T00:05:00Z",
            }
            hw_comp = {
                "id": 123456789,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
                "user": {"login": "laqieer"},
                "body": self._format_completion_comment(
                    case_id="TC-GRADO-M13-001", commit=master_sha, manual_criterion="physical_gba_hardware"
                ),
                "created_at": "2026-06-01T00:10:00Z",
            }
            ux_act = {
                "id": 987654300,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
                "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654300",
                "user": {"login": "github-actions[bot]"},
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001", commit=master_sha, manual_criterion="human_visual_audio_ux"
                ),
                "created_at": "2026-06-01T00:06:00Z",
            }
            ux_comp = {
                "id": 987654321,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
                "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654321",
                "user": {"login": "laqieer"},
                "body": self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=master_sha,
                    manual_criterion="human_visual_audio_ux",
                    actual_result="Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing.",
                ),
                "created_at": "2026-06-01T00:12:00Z",
            }

            ux_orig_act = {
                "id": 123456701,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456701",
                "user": {"login": "github-actions[bot]"},
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001", commit=master_sha, manual_criterion="human_visual_audio_ux"
                ),
                "created_at": "2026-06-01T00:06:00Z",
            }
            ux_orig_comp = {
                "id": 123456790,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456790",
                "user": {"login": "laqieer"},
                "body": self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=master_sha,
                    manual_criterion="human_visual_audio_ux",
                    actual_result="Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing on #341.",
                ),
                "created_at": "2026-06-01T00:12:00Z",
            }

            published_release = self._passing_published_release(
                master_sha, omit_resolved_tag_commit=True
            )
            annotated_tag_sha = "7a6b5c4d3e2f109876543210fedcba9876543210"
            tag_name = published_release["tag_name"]

            class _LiveObserverGitHub(_HtmlFixtureGitHub):
                def graphql(self, _query: str, _variables: dict | None = None):
                    return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
                def __init__(self, r: pathlib.Path):
                    super().__init__(r)
                    self.seen_endpoints: list[str] = []

                def request(self, endpoint: str):
                    self.seen_endpoints.append(endpoint)
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/git/ref/heads/master":
                        return {"ref": "refs/heads/master", "object": {"type": "commit", "sha": master_sha}}
                    if path == f"repos/{repo_name}/git/ref/tags/{tag_name}":
                        return {
                            "ref": f"refs/tags/{tag_name}",
                            "object": {"type": "tag", "sha": annotated_tag_sha},
                        }
                    if path == f"repos/{repo_name}/git/tags/{annotated_tag_sha}":
                        return {
                            "sha": annotated_tag_sha,
                            "tag": tag_name,
                            "object": {"type": "commit", "sha": master_sha},
                        }
                    if path == f"repos/{repo_name}/actions/runs/{run_id}":
                        return {
                            "id": run_id,
                            "path": wc.BUILD_PATH,
                            "event": "push",
                            "head_branch": "master",
                            "head_sha": master_sha,
                            "status": "completed",
                            "conclusion": "success",
                            "repository": {"full_name": repo_name},
                        }
                    if path == f"repos/{repo_name}/actions/runs":
                        q_sha = parse_qs(endpoint.partition("?")[2]).get("head_sha", [None])[0]
                        if q_sha in (dep_merge_sha, master_sha):
                            return {
                                "total_count": 1,
                                "workflow_runs": [
                                    {
                                        "id": run_id + (1 if q_sha == dep_merge_sha else 0),
                                        "run_number": 50,
                                        "run_attempt": 1,
                                        "path": wc.BUILD_PATH,
                                        "event": "push",
                                        "head_branch": "master",
                                        "head_sha": q_sha,
                                        "status": "completed",
                                        "conclusion": "success",
                                        "created_at": "2026-06-01T00:00:05Z",
                                        "updated_at": "2026-06-01T00:02:00Z",
                                        "repository": {"full_name": repo_name},
                                    }
                                ],
                            }
                        return {"total_count": 0, "workflow_runs": []}
                    if path == f"repos/{repo_name}/issues/comments/123456789":
                        return copy.deepcopy(hw_comp)
                    if path == f"repos/{repo_name}/issues/comments/987654321":
                        return copy.deepcopy(ux_comp)
                    if path == f"repos/{repo_name}/issues/341/comments":
                        return [
                            copy.deepcopy(hw_act),
                            copy.deepcopy(hw_comp),
                            copy.deepcopy(ux_orig_act),
                            copy.deepcopy(ux_orig_comp),
                        ]
                    if path == f"repos/{repo_name}/issues/555/comments":
                        return [copy.deepcopy(ux_act), copy.deepcopy(ux_comp)]
                    if path == f"repos/{repo_name}/pulls/555/comments":
                        return []
                    if path == f"repos/{repo_name}/pulls/555/reviews":
                        return []
                    if path == f"repos/{repo_name}/pulls/555":
                        return {
                            "number": 555,
                            "state": "closed",
                            "merged": True,
                            "head": {"sha": dep_merge_sha},
                            "base": {"ref": "master"},
                            "merge_commit_sha": master_sha,
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    if path == f"repos/{repo_name}/releases":
                        return [copy.deepcopy(published_release)]
                    design_pr_prefix = f"repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/"
                    if path.startswith(design_pr_prefix) and path.removeprefix(design_pr_prefix).isdigit():
                        pr_num = int(path.removeprefix(design_pr_prefix))
                        return {
                            "number": pr_num,
                            "state": "closed",
                            "merged": True,
                            "base": {"ref": "main"},
                            "merge_commit_sha": design_merge_sha,
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    impl_pr_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(impl_pr_prefix) and (path.endswith("/comments") or path.endswith("/reviews")):
                        return []
                    if path.startswith(impl_pr_prefix) and path.removeprefix(impl_pr_prefix).isdigit():
                        pr_num = int(path.removeprefix(impl_pr_prefix))
                        return {
                            "number": pr_num,
                            "state": "closed",
                            "merged": True,
                            "head": {"sha": dep_merge_sha},
                            "base": {"ref": "master"},
                            "merge_commit_sha": dep_merge_sha,
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/comments"):
                        return []
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if num >= 1000:
                            return []
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                {
                                    "event": "cross-referenced",
                                    "source": {
                                        "issue": {
                                            "number": d_pr,
                                            "title": f"Design manuscript for #{num}",
                                            "body": f"Part of {repo_name}#{num}.",
                                            "repository_url": f"https://api.github.com/repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}",
                                            "pull_request": {
                                                "url": f"https://api.github.com/repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/{d_pr}",
                                                "merged_at": "2026-06-01T00:00:00Z",
                                            },
                                        }
                                    },
                                },
                                {
                                    "event": "commented",
                                    "user": {"login": "laqieer"},
                                    "body": (
                                        f"Completed and merged in {GradoM13PublishTests.verifier.DESIGN_REPO_NAME}#{d_pr} "
                                        f"(`{design_merge_sha}`)."
                                    ),
                                },
                            ]
                        i_pr = 1000 + num
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": i_pr,
                                        "title": f"Deliver #{num}",
                                        "body": f"Closes #{num}",
                                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                                        "pull_request": {
                                            "url": f"https://api.github.com/repos/{repo_name}/pulls/{i_pr}",
                                            "merged_at": "2026-06-01T00:00:00Z",
                                        },
                                    }
                                },
                            }
                        ]
                    if path.startswith(prefix):
                        num = int(path.removeprefix(prefix))
                        return {"number": num, "state": "closed", "state_reason": "completed"}
                    raise AssertionError(f"unexpected endpoint: {endpoint}")

            fake_api = _LiveObserverGitHub(root)
            real_run = subprocess.run

            def _fake_run(cmd, **kwargs):
                if cmd == ["make", "--no-print-directory", "remote-completion-check"]:
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout=f"Remote completion gate passed: {master_sha} ({repo_name})\n",
                        stderr="",
                    )
                return real_run(cmd, **kwargs)

            with patch.object(self.verifier.subprocess, "run", side_effect=_fake_run):
                obs = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    master_sha,
                    run_id,
                    manual_testing_boundary=ev_payload["manual_testing_boundary"],
                    preserve_worktree_paths=[root, wt_active],
                    github_adapter=fake_api,
                )

            def _observer(_rr, _sha, _rid, **_kw):
                return obs

            # Standalone validate_m13_completion_evidence without audited package identities
            # stays strictly evidence-only (authoritative_evidence_only, non-closure-ready).
            res_standalone = self.verifier.validate_m13_completion_evidence(
                ev_payload,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=_observer,
            )
            self.assertEqual(res_standalone["status"], "authoritative_evidence_only", res_standalone)
            self.assertFalse(res_standalone["publish_ready_for_closure"])
            self.assertFalse(res_standalone["release_qualified"])
            self.assertFalse(res_standalone["published_artifact_verified"])
            self.assertTrue(res_standalone["authoritative_delivery"]["verified"])
            self.assertFalse(res_standalone["manual_handoff_verified"])
            self.assertTrue(res_standalone["manual_handoff"]["timeline_verified"])
            self.assertFalse(res_standalone["manual_handoff"]["target_artifact_bound"])
            self.assertTrue(res_standalone["worktree_cleanup_complete"])

            # With audited package identities + target ROM SHA-256 matching the observed release +
            # peeled annotated tag, completion succeeds end-to-end.
            exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(published_release)
            res = self.verifier.validate_m13_completion_evidence(
                ev_payload,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=_observer,
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
            )
            self.assertEqual(res["status"], "complete", res)
            self.assertTrue(res["publish_ready_for_closure"])
            self.assertTrue(res["release_qualified"])
            self.assertTrue(res["authoritatively_verified"])
            self.assertTrue(res["manual_handoff_verified"])
            self.assertTrue(res["worktree_cleanup_complete"])
            self.assertIn(f"repos/{repo_name}/actions/runs/{run_id}", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/issues/312", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/issues/317", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/issues/325", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/issues/340", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/issues/375", fake_api.seen_endpoints)
            self.assertTrue(any(ep.startswith(f"repos/{repo_name}/releases") for ep in fake_api.seen_endpoints))
            self.assertIn(f"repos/{repo_name}/git/ref/tags/{tag_name}", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/git/tags/{annotated_tag_sha}", fake_api.seen_endpoints)
            self.assertEqual(
                obs["published_release_observation"]["releases"][0]["resolved_tag_commit"],
                master_sha,
            )
            self.assertTrue(any(ep.startswith(f"repos/{repo_name}/pulls/555/comments") for ep in fake_api.seen_endpoints))
            self.assertIn(f"repos/{repo_name}/issues/comments/123456789", fake_api.seen_endpoints)
            self.assertIn(f"repos/{repo_name}/issues/comments/987654321", fake_api.seen_endpoints)
            self.assertTrue(res["published_artifact_verified"])
            self.assertEqual(
                res["published_release"]["matched_release"]["resolved_tag_commit"],
                master_sha,
            )
            self.assertEqual(
                obs["worktree_cleanup_observation"]["registered_worktrees"],
                sorted([str(root), str(wt_active)]),
            )
            self.assertEqual(res["authoritative_delivery"]["dependent_issues_delivery_verified"], 32)
            self.assertEqual(
                obs["dependent_issues"]["#317"]["delivery_pr"]["repo"],
                self.verifier.DESIGN_REPO_NAME,
            )
            self.assertTrue(obs["dependent_issues"]["#325"]["merge_commit_is_master_ancestor"])
            self.assertEqual(obs["dependent_issues"]["#325"]["delivery_pr"]["merge_commit_sha"], dep_merge_sha)
            self.assertIn(f"repos/{repo_name}/pulls/555", fake_api.seen_endpoints)

    # -------------------------------------------------------------------------
    # Negative Controls (All 5 Must Fail Closed With M13VerificationError)
    # -------------------------------------------------------------------------
    def test_negative_control_1_restricted_binaries_rejected_by_artifact_guard(self) -> None:
        with tempfile.TemporaryDirectory(prefix="grado-m13-neg-art-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

            def _git(*args: str) -> None:
                subprocess.run(["git", *args], cwd=td, env=env, capture_output=True, text=True, check=True)

            _git("init", "-q", "-b", "master")
            _git("config", "user.email", "m13-neg@example.invalid")
            _git("config", "user.name", "M13 Neg")
            _git("config", "commit.gpgsign", "false")

            fake_gba = bytearray(0xC0)
            fake_gba[4:20] = artifact_guard.GBA_LOGO_PREFIX
            fake_gba[0xB2] = 0x96
            (td / "restricted.gba").write_bytes(bytes(fake_gba))
            (td / "restricted.bps").write_bytes(b"BPS1\x80\x80\x80" + b"\x00" * 12)
            (td / "restricted.elf").write_bytes(b"\x7fELF" + b"\x00" * 60)
            _git("add", "restricted.gba", "restricted.bps", "restricted.elf")
            _git("commit", "-qm", "inject restricted binaries")

            with self.assertRaisesRegex(
                self.verifier.M13VerificationError,
                r"TEST-COPYRIGHT-PACKAGING.*restricted\.(gba|bps|elf)",
            ):
                self.verifier.check_m13_artifact_guard(td, revision="HEAD", guard_script_root=REPO_ROOT)

    def test_negative_control_2_corrupted_bps_mismatched_sha_and_wrong_epoch(self) -> None:
        # 2a. 1-byte corrupted BPS patch (even with manifest updated to the corrupted digest!)
        bad_patch = bytearray(self.sample_patch)
        bad_patch[len(bad_patch) // 2] ^= 0xFF
        bad_patch_bytes = bytes(bad_patch)
        m_corrupt = copy.deepcopy(self.sample_manifest)
        m_corrupt["patch_sha256"] = self.m12.patch_release.sha256(bad_patch_bytes)
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "BPS patch roundtrip failed"):
            self.verifier.verify_m13_release_manifest(
                m_corrupt, base_bytes=self.syn_base, patch_bytes=bad_patch_bytes
            )

        # 2b. Mismatched target ROM SHA-256
        m_bad_sha = copy.deepcopy(self.sample_manifest)
        m_bad_sha["target_rom_sha256"] = ("0" if m_bad_sha["target_rom_sha256"][0] != "0" else "1") + m_bad_sha["target_rom_sha256"][1:]
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "reconstructed ROM SHA-256"):
            self.verifier.verify_m13_release_manifest(
                m_bad_sha, base_bytes=self.syn_base, patch_bytes=self.sample_patch
            )

        # 2c. Wrong save_compat_epoch (default framework epoch 2, and boolean True)
        for bad_epoch in (2, 255, True):
            m_ep = copy.deepcopy(self.sample_manifest)
            m_ep["save_compat_epoch"] = bad_epoch
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "save_compat_epoch"):
                self.verifier.verify_m13_release_manifest(m_ep)

        # 2d. contingency_required == True
        m_cont = copy.deepcopy(self.sample_manifest)
        m_cont["contingency_required"] = True
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "contingency_required"):
            self.verifier.verify_m13_release_manifest(m_cont)

    def test_negative_control_3_fabricated_master_missing_issue_or_bypassed_manual_claim(self) -> None:
        # 3a. Fabricated/malformed master_commit
        for bad_sha in ("0" * 40, "a" * 40, "deadbeef", "TBD", "1A2B3C4D" * 5):
            ev = self._valid_post_merge_evidence()
            ev["master_commit"] = bad_sha
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "master_commit"):
                self.verifier.validate_m13_completion_evidence(ev)

        # 3b. Invalid master_build_run_id (0, negative, bool, string)
        for bad_run in (0, -7, True, "987654321"):
            ev = self._valid_post_merge_evidence()
            ev["master_build_run_id"] = bad_run
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "master_build_run_id"):
                self.verifier.validate_m13_completion_evidence(ev)

        # 3c. Missing dependent issue (#339) or non-terminal dependent issue (#340 open)
        ev_missing = self._valid_post_merge_evidence()
        del ev_missing["dependent_issues"]["#339"]
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "missing required dependent issues"):
            self.verifier.validate_m13_completion_evidence(ev_missing)

        ev_open = self._valid_post_merge_evidence()
        ev_open["dependent_issues"]["#340"] = {"status": "open"}
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "non-terminal dependent issues"):
            self.verifier.validate_m13_completion_evidence(ev_open)

        # 3d. Bypassed physical GBA hardware / human UX manual boundary
        ev_bypass = self._valid_post_merge_evidence()
        ev_bypass["manual_testing_boundary"]["bypassed"] = True
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "bypassed must be False"):
            self.verifier.validate_m13_completion_evidence(ev_bypass)

        ev_hw = self._valid_post_merge_evidence()
        ev_hw["manual_testing_boundary"]["physical_hardware_verified_by_agent"] = True
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "physical_hardware_verified_by_agent"):
            self.verifier.validate_m13_completion_evidence(ev_hw)

    def test_negative_control_4_missing_retrospective_or_fabricated_freed_bytes(self) -> None:
        # 4a. Missing required retrospective section
        ev_no_fric = self._valid_post_merge_evidence()
        del ev_no_fric["retrospective"]["what_caused_friction"]
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "what_caused_friction"):
            self.verifier.validate_m13_completion_evidence(ev_no_fric)

        # 4b. Placeholder retrospective entry
        ev_tbd = self._valid_post_merge_evidence()
        ev_tbd["retrospective"]["lessons_and_followups"] = ["TBD"]
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "placeholder"):
            self.verifier.validate_m13_completion_evidence(ev_tbd)

        # 4c. Fabricated freed-byte claim at top level or row level
        ev_freed_top = self._valid_post_merge_evidence()
        ev_freed_top["worktree_cleanup"]["total_freed_bytes"] = 104857600
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "fabricated freed-byte"):
            self.verifier.validate_m13_completion_evidence(ev_freed_top)

        ev_freed_row = self._valid_post_merge_evidence()
        ev_freed_row["worktree_cleanup"]["results"][0]["freed_bytes"] = 409600
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "fabricated freed-byte"):
            self.verifier.validate_m13_completion_evidence(ev_freed_row)

    def test_negative_control_5_marking_active_dirty_or_ambiguous_worktree_removable(self) -> None:
        # 5a. Active worktree marked 'eligible'
        report_active = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/active-agent",
                    "decision": "eligible",
                    "reasons": [],
                    "allocated_bytes": 123456,
                }
            ],
        }
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "protected active/dirty/ambiguous worktree"):
            self.verifier.validate_worktree_cleanup_plan(
                report_active, active_paths=["/workspace/active-agent"]
            )

        # 5b. Dirty or ambiguous worktree marked 'eligible' or 'removed'
        report_dirty = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/dirty-wip",
                    "decision": "eligible",
                    "reasons": [],
                    "allocated_bytes": 65536,
                }
            ],
        }
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "protected active/dirty/ambiguous worktree"):
            self.verifier.validate_worktree_cleanup_plan(
                report_dirty, dirty_or_ambiguous_paths=["/workspace/dirty-wip"]
            )

        # 5c. Attempting 'removed' decision in dry-run read-only mode
        report_removed = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/ambiguous-detached",
                    "decision": "removed",
                    "reasons": [],
                    "allocated_bytes": 65536,
                }
            ],
        }
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "disallowed decision"):
            self.verifier.validate_worktree_cleanup_plan(
                report_removed, dirty_or_ambiguous_paths=["/workspace/ambiguous-detached"]
            )

    def test_negative_control_6_package_dir_full_m12_audit_and_required_base_rom(self) -> None:
        with tempfile.TemporaryDirectory(prefix="grado-m13-neg-pkg-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            base_file = td / "syn_base.bin"
            base_file.write_bytes(self.syn_base)
            pkg_dir = td / "rc-pkg"
            self.m12.stage_m12_rc_package(
                self.syn_base,
                self.syn_target,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=self.syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=self.commit,
            )

            # Positive sanity: full package audit via verify_m12_rc_package succeeds with matching base
            ok_res = self.verifier.check_m13_release_manifest(
                REPO_ROOT, package_dir=pkg_dir, base_rom_path=base_file
            )
            self.assertEqual(ok_res["status"], "ok")
            self.assertTrue(ok_res["m12_package_audit_passed"])
            self.assertTrue(ok_res["manifest_verification"]["roundtrip_byte_exact"])
            self.assertEqual(ok_res["package_qualification_mode"], "synthetic_fixture")
            self.assertEqual(ok_res["qualification_status"], "non_release_fixture")
            self.assertFalse(ok_res["package_audit_eligible"])
            self.assertFalse(ok_res["release_qualified"])

            # 6a. Missing --base-rom (None or nonexistent path) MUST fail closed
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "--base-rom is required"):
                self.verifier.check_m13_release_manifest(
                    REPO_ROOT, package_dir=pkg_dir, base_rom_path=None
                )
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "--base-rom must be an existing"):
                self.verifier.check_m13_release_manifest(
                    REPO_ROOT, package_dir=pkg_dir, base_rom_path=td / "missing_base.gba"
                )

            # 6b. Missing required .bps patch file fails verify_m12_rc_package audit
            pkg_no_bps = td / "pkg-no-bps"
            shutil.copytree(pkg_dir, pkg_no_bps)
            (pkg_no_bps / self.sample_manifest["patch_filename"]).unlink()
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "allowlist mismatch.*missing"):
                self.verifier.check_m13_release_manifest(
                    REPO_ROOT, package_dir=pkg_no_bps, base_rom_path=base_file
                )

            # 6c. Missing required NOTICES.md fails verify_m12_rc_package audit
            pkg_no_notices = td / "pkg-no-notices"
            shutil.copytree(pkg_dir, pkg_no_notices)
            (pkg_no_notices / "NOTICES.md").unlink()
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "allowlist mismatch.*NOTICES.md"):
                self.verifier.check_m13_release_manifest(
                    REPO_ROOT, package_dir=pkg_no_notices, base_rom_path=base_file
                )

            # 6d. Dropping an extra restricted file (extra.gba) into --package-dir fails loudly
            pkg_extra_gba = td / "pkg-extra-gba"
            shutil.copytree(pkg_dir, pkg_extra_gba)
            (pkg_extra_gba / "extra.gba").write_bytes(b"FAKE-GBA-CONTENT")
            with self.assertRaisesRegex(
                self.verifier.M13VerificationError, "forbidden artifact extension.*extra.gba"
            ):
                self.verifier.check_m13_release_manifest(
                    REPO_ROOT, package_dir=pkg_extra_gba, base_rom_path=base_file
                )

    def test_negative_control_7_worktree_cleanup_required_and_blocks_unapplied_eligible(self) -> None:
        # 7a. Omitted worktree_cleanup raises M13VerificationError
        ev_omitted = self._valid_post_merge_evidence()
        del ev_omitted["worktree_cleanup"]
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "non-null worktree_cleanup"):
            self.verifier.validate_m13_completion_evidence(
                ev_omitted, delivery_observer=self._passing_delivery_observer()
            )

        # 7b. Null worktree_cleanup raises M13VerificationError
        ev_null = self._valid_post_merge_evidence()
        ev_null["worktree_cleanup"] = None
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "non-null worktree_cleanup"):
            self.verifier.validate_m13_completion_evidence(
                ev_null, delivery_observer=self._passing_delivery_observer()
            )

        # 7c. Dry-run report with an unapplied 'eligible' worktree MUST block completion
        ev_dry_eligible = self._valid_post_merge_evidence()
        ev_dry_eligible["worktree_cleanup"] = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                },
                {
                    "path": "/workspace/completed-m12",
                    "decision": "eligible",
                    "reasons": [],
                    "allocated_bytes": 409600,
                },
            ],
        }
        blocked = self.verifier.validate_m13_completion_evidence(
            ev_dry_eligible,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(),
        )
        self.assertEqual(blocked["status"], "pending_worktree_cleanup")
        self.assertFalse(blocked["publish_ready_for_closure"])
        self.assertFalse(blocked["worktree_cleanup_complete"])
        self.assertEqual(blocked["unapplied_eligible_worktrees"], ["/workspace/completed-m12"])

        # 7d. Disallowed decision ('eligible' in apply mode) fails schema
        ev_bad_apply = self._valid_post_merge_evidence()
        ev_bad_apply["worktree_cleanup"] = {
            "mode": "apply",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                },
                {
                    "path": "/workspace/completed-m12",
                    "decision": "eligible",
                    "reasons": [],
                    "allocated_bytes": 409600,
                },
            ],
        }
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "disallowed decision 'eligible' in mode 'apply'"):
            self.verifier.validate_m13_completion_evidence(ev_bad_apply)

    def test_negative_control_8_authoritative_delivery_gates_block_completion(self) -> None:
        post = self._valid_post_merge_evidence()

        # 8a. Caller-supplied JSON alone NEVER returns complete or publish_ready_for_closure=True
        offline = self.verifier.validate_m13_completion_evidence(
            post, active_worktree_paths=["/workspace/coordinator"]
        )
        self.assertEqual(offline["status"], "schema_valid_only")
        self.assertFalse(offline["publish_ready_for_closure"])
        self.assertFalse(offline["authoritatively_verified"])

        # 8b. Mismatched authoritative origin/master SHA blocks completion
        wrong_sha = "9f8e7d6c5b4a39281706f5e4d3c2b1a09f8e7d6c"
        res_sha = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"origin_master_sha": wrong_sha}),
        )
        self.assertEqual(res_sha["status"], "pending_authoritative_delivery")
        self.assertFalse(res_sha["publish_ready_for_closure"])
        self.assertFalse(res_sha["authoritatively_verified"])
        self.assertTrue(any("origin/master" in b for b in res_sha["authoritative_delivery"]["blockers"]))

        # 8c. Non-green Build CI run blocks completion
        res_ci = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"master_build_run": {"conclusion": "failure"}}
            ),
        )
        self.assertEqual(res_ci["status"], "pending_authoritative_delivery")
        self.assertFalse(res_ci["publish_ready_for_closure"])
        self.assertFalse(res_ci["authoritatively_verified"])
        self.assertTrue(any("Build CI" in b for b in res_ci["authoritative_delivery"]["blockers"]))

        # 8d. Failed make remote-completion-check blocks completion AND derives
        # remote_completion_check_passed == False from the observed result (NEVER the caller claim!)
        res_rcc = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"remote_completion_check": {"passed": False, "exit_code": 1, "detail": "dirty worktree"}}
            ),
        )
        self.assertEqual(res_rcc["status"], "pending_authoritative_delivery")
        self.assertFalse(res_rcc["publish_ready_for_closure"])
        self.assertFalse(res_rcc["authoritatively_verified"])
        self.assertFalse(res_rcc["remote_completion_check_passed"])
        self.assertTrue(any("remote-completion-check" in b for b in res_rcc["authoritative_delivery"]["blockers"]))

        # Also verify passing exit_code=0 bound to wrong/missing commit sets remote_completion_check_passed=False
        for bad_rcc_commit in (wrong_sha, None):
            res_rcc_sha = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer(
                    {
                        "remote_completion_check": {
                            "command": "make remote-completion-check",
                            "passed": True,
                            "exit_code": 0,
                            "checked_commit": bad_rcc_commit,
                            "detail": "wrong commit",
                        }
                    }
                ),
            )
            self.assertEqual(res_rcc_sha["status"], "pending_authoritative_delivery", repr(bad_rcc_commit))
            self.assertFalse(res_rcc_sha["remote_completion_check_passed"], repr(bad_rcc_commit))

        # 8f. Finding 4957058540: Closed dependencies MUST still hold in
        # pending_dependent_delivery_evidence when issue-specific delivery PR, Git master ancestry,
        # or exact-master Build CI evidence is missing or failed!
        # (a) Closed implementation issue (#325) missing a merged PR
        res_impl_no_pr = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {
                    "dependent_issues": {
                        "#325": {
                            "number": 325,
                            "dependency_class": "implementation_repo",
                            "state": "closed",
                            "state_reason": "completed",
                            "delivery_pr": None,
                            "merge_commit_is_master_ancestor": False,
                            "proof_commit_sha": None,
                            "master_build_run": None,
                            "delivery_error": "no merged delivery PR in laqieer/fireemblem8-expansion referenced in issue #325 timeline",
                        }
                    }
                }
            ),
        )
        self.assertEqual(res_impl_no_pr["status"], "pending_dependent_delivery_evidence")
        self.assertFalse(res_impl_no_pr["publish_ready_for_closure"])
        self.assertFalse(res_impl_no_pr["authoritatively_verified"])
        self.assertFalse(res_impl_no_pr["authoritative_delivery"]["dependent_delivery_verified"])
        self.assertTrue(any("#325" in b for b in res_impl_no_pr["authoritative_delivery"]["dependent_delivery_blockers"]))

        # (b1) Closed implementation issue (#340) whose exact-master Build CI FAILED
        def _impl_failed_ci(dep_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(dep_obs)
            mut["#340"]["master_build_run"]["conclusion"] = "failure"
            return mut

        res_impl_fail_ci = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"dependent_issues": _impl_failed_ci}),
        )
        self.assertEqual(res_impl_fail_ci["status"], "pending_dependent_delivery_evidence")
        self.assertFalse(res_impl_fail_ci["publish_ready_for_closure"])
        self.assertTrue(any("#340" in b and "failure" in b for b in res_impl_fail_ci["authoritative_delivery"]["dependent_delivery_blockers"]))

        # (b2) Closed implementation issue (#340) whose exact-master Build CI is MISSING
        def _impl_missing_ci(dep_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(dep_obs)
            mut["#340"]["master_build_run"] = None
            return mut

        res_impl_miss_ci = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"dependent_issues": _impl_missing_ci}),
        )
        self.assertEqual(res_impl_miss_ci["status"], "pending_dependent_delivery_evidence")
        self.assertFalse(res_impl_miss_ci["publish_ready_for_closure"])
        self.assertTrue(any("#340" in b and "Build CI" in b for b in res_impl_miss_ci["authoritative_delivery"]["dependent_delivery_blockers"]))

        # (b3) Closed implementation issue (#326) whose merge_commit_sha is NOT an ancestor of master_commit
        def _impl_non_ancestor(dep_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(dep_obs)
            mut["#326"]["merge_commit_is_master_ancestor"] = False
            return mut

        res_impl_non_anc = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"dependent_issues": _impl_non_ancestor}),
        )
        self.assertEqual(res_impl_non_anc["status"], "pending_dependent_delivery_evidence")
        self.assertFalse(res_impl_non_anc["publish_ready_for_closure"])
        self.assertTrue(any("#326" in b and "ancestor" in b for b in res_impl_non_anc["authoritative_delivery"]["dependent_delivery_blockers"]))

        # (c) Closed Design-repo manuscript issue (#317) missing its merged Design PR
        for bad_design, label in (
            (
                {
                    "number": 317,
                    "dependency_class": "design_repo",
                    "state": "closed",
                    "state_reason": "completed",
                    "delivery_pr": None,
                    "delivery_error": "no merged delivery PR in laqieer/Restoration_of_Grado-Design referenced in issue #317 timeline",
                },
                "missing_design_pr",
            ),
            (
                {
                    "number": 317,
                    "dependency_class": "design_repo",
                    "state": "closed",
                    "state_reason": "completed",
                    "delivery_pr": {
                        "repo": self.verifier.DESIGN_REPO_NAME,
                        "number": 3,
                        "state": "closed",
                        "merged": False,
                        "merge_commit_sha": None,
                    },
                    "delivery_error": None,
                },
                "unmerged_design_pr",
            ),
        ):
            res_design_bad = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"dependent_issues": {"#317": bad_design}}),
            )
            self.assertEqual(res_design_bad["status"], "pending_dependent_delivery_evidence", label)
            self.assertFalse(res_design_bad["publish_ready_for_closure"], label)
            self.assertTrue(
                any("#317" in b for b in res_design_bad["authoritative_delivery"]["dependent_delivery_blockers"]),
                label,
            )

        # 8e. Still-open milestone (#340) OR foundational M0A/framework (#325, #317, #375)
        # dependent issue on GitHub blocks completion even while all #328-#340 are closed!
        expected_32_deps = {*(f"#{n}" for n in range(312, 341)), "#369", "#374", "#375"}
        self.assertEqual(set(self.verifier.REQUIRED_DEPENDENT_ISSUES), expected_32_deps)
        for open_issue in ("#340", "#325", "#317", "#375"):
            res_issue = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer(
                    {
                        "dependent_issues": {
                            open_issue: {"number": int(open_issue.lstrip("#")), "state": "open", "state_reason": None}
                        }
                    }
                ),
            )
            self.assertEqual(res_issue["status"], "pending_authoritative_delivery", open_issue)
            self.assertFalse(res_issue["publish_ready_for_closure"], open_issue)
            self.assertFalse(res_issue["authoritatively_verified"], open_issue)
            self.assertTrue(
                any(open_issue in b for b in res_issue["authoritative_delivery"]["blockers"]),
                open_issue,
            )

        # Also verify missing/open foundational issue (#325) in post-merge JSON fails schema loudly
        ev_open_foundation = self._valid_post_merge_evidence()
        ev_open_foundation["dependent_issues"]["#325"] = {"status": "open"}
        with self.assertRaisesRegex(self.verifier.M13VerificationError, "#325=open"):
            self.verifier.validate_m13_completion_evidence(ev_open_foundation)

    def test_negative_control_9_manual_testing_handoff_contract_holds_completion(self) -> None:
        obs = self._passing_delivery_observer()

        # 9a. recorded_by_owner=False holds completion in pending_manual_handoff
        ev_unrecorded = self._valid_post_merge_evidence()
        ev_unrecorded["manual_testing_boundary"] = copy.deepcopy(self.verifier.M13_MANUAL_TESTING_BOUNDARY)
        res_unrec = self.verifier.validate_m13_completion_evidence(
            ev_unrecorded, active_worktree_paths=["/workspace/coordinator"], delivery_observer=obs
        )
        self.assertEqual(res_unrec["status"], "pending_manual_handoff")
        self.assertFalse(res_unrec["publish_ready_for_closure"])
        self.assertFalse(res_unrec["manual_handoff_verified"])

        # 9b. outcome="rejected" retains closure hold in pending_manual_handoff
        ev_rej = self._valid_post_merge_evidence()
        ev_rej["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["outcome"] = "rejected"
        res_rej = self.verifier.validate_m13_completion_evidence(
            ev_rej, active_worktree_paths=["/workspace/coordinator"], delivery_observer=obs
        )
        self.assertEqual(res_rej["status"], "pending_manual_handoff")
        self.assertFalse(res_rej["publish_ready_for_closure"])
        self.assertFalse(res_rej["manual_handoff_verified"])
        self.assertTrue(any("rejected" in b for b in res_rej["manual_handoff"]["blockers"]))

        # 9c. Mismatched commit (stale handoff from an earlier commit) holds completion
        ev_stale = self._valid_post_merge_evidence()
        ev_stale["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["commit"] = (
            "fedcba9876543210fedcba9876543210fedcba98"
        )
        res_stale = self.verifier.validate_m13_completion_evidence(
            ev_stale, active_worktree_paths=["/workspace/coordinator"], delivery_observer=obs
        )
        self.assertEqual(res_stale["status"], "pending_manual_handoff")
        self.assertFalse(res_stale["publish_ready_for_closure"])
        self.assertFalse(res_stale["manual_handoff_verified"])
        self.assertTrue(any("does not match master_commit" in b for b in res_stale["manual_handoff"]["blockers"]))

        # 9d. Bare issue URL (or bare PR URL) as evidence_url fails .github/manual-testing-handoff.json shapes
        for bare_url in (
            "https://github.com/laqieer/fireemblem8-expansion/issues/341",
            "https://github.com/laqieer/fireemblem8-expansion/pull/555",
            "https://github.com/other/repo/issues/341#issuecomment-123",
        ):
            ev_bare = self._valid_post_merge_evidence()
            ev_bare["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = bare_url
            res_bare = self.verifier.validate_m13_completion_evidence(
                ev_bare, active_worktree_paths=["/workspace/coordinator"], delivery_observer=obs
            )
            self.assertEqual(res_bare["status"], "pending_manual_handoff", bare_url)
            self.assertFalse(res_bare["publish_ready_for_closure"], bare_url)
            self.assertFalse(res_bare["manual_handoff_verified"], bare_url)

        # 9e. Empty/whitespace actual_result holds completion
        ev_blank = self._valid_post_merge_evidence()
        ev_blank["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["actual_result"] = "   "
        res_blank = self.verifier.validate_m13_completion_evidence(
            ev_blank, active_worktree_paths=["/workspace/coordinator"], delivery_observer=obs
        )
        self.assertEqual(res_blank["status"], "pending_manual_handoff")
        self.assertFalse(res_blank["publish_ready_for_closure"])
        self.assertFalse(res_blank["manual_handoff_verified"])

    def test_negative_control_10_non_release_modes_and_production_package_qualification(self) -> None:
        master_sha = self.commit
        other_sha = "2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e"
        if other_sha == master_sha:
            other_sha = "3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f"

        prod_base, prod_contract, prod_target = self._make_non_synthetic_base_and_target(master_sha)
        _, _, other_target = self._make_non_synthetic_base_and_target(other_sha)
        obs = self._passing_delivery_observer()

        with tempfile.TemporaryDirectory(prefix="grado-m13-qual-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            ev_path = td / "post_merge_evidence.json"
            ev_path.write_text(
                json.dumps(self._valid_post_merge_evidence(master_commit=master_sha)),
                encoding="utf-8",
            )

            syn_base_file = td / "syn_base.bin"
            syn_base_file.write_bytes(self.syn_base)
            syn_pkg = td / "syn-pkg"
            self.m12.stage_m12_rc_package(
                self.syn_base,
                self.syn_target,
                syn_pkg,
                repo_root=REPO_ROOT,
                contract=self.syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=master_sha,
            )

            # 10a. Synthetic base ROM + staged package -> synthetic_fixture, release_qualified=False
            res_syn_base = self.verifier.check_m13_all(
                REPO_ROOT,
                package_dir=syn_pkg,
                base_rom_path=syn_base_file,
                evidence_path=ev_path,
                delivery_observer=obs,
            )
            self.assertEqual(res_syn_base["package_qualification_mode"], "synthetic_fixture")
            self.assertFalse(res_syn_base["release_qualified"])
            self.assertFalse(res_syn_base["publish_ready_for_closure"])
            self.assertEqual(res_syn_base["status"], "pending_production_package")

            # 10b. Default fixture mode (no --package-dir) -> release_qualified=False, NEVER complete
            res_fixture = self.verifier.check_m13_all(
                REPO_ROOT,
                evidence_path=ev_path,
                delivery_observer=obs,
            )
            self.assertIn(res_fixture["package_qualification_mode"], {"synthetic_fixture", "none"})
            self.assertFalse(res_fixture["release_qualified"])
            self.assertFalse(res_fixture["publish_ready_for_closure"])
            self.assertEqual(res_fixture["status"], "pending_production_package")

            # 10c. Metadata-only --manifest check -> metadata_only, release_qualified=False
            res_meta = self.verifier.check_m13_all(
                REPO_ROOT,
                manifest_path=syn_pkg / "manifest.json",
                evidence_path=ev_path,
                delivery_observer=obs,
            )
            self.assertEqual(res_meta["package_qualification_mode"], "metadata_only")
            self.assertFalse(res_meta["release_qualified"])
            self.assertFalse(res_meta["publish_ready_for_closure"])
            self.assertEqual(res_meta["status"], "pending_production_package")

            # Stage real production-contract packages (one matching master_sha, one for other_sha,
            # plus a self-consistent package containing a different/invalid target ROM at master_sha)
            prod_base_file = td / "prod_fe8u.bin"
            prod_base_file.write_bytes(prod_base)
            prod_target_file = td / "qualified_master_primary.gba"
            prod_target_file.write_bytes(prod_target)
            other_target_file = td / "qualified_other_primary.gba"
            other_target_file.write_bytes(other_target)

            invalid_target_buf = bytearray(prod_target)
            invalid_target_buf[0x01000040] ^= 0x5A
            invalid_target = bytes(invalid_target_buf)

            prod_pkg_ok = td / "prod-pkg-ok"
            prod_pkg_wrong_commit = td / "prod-pkg-wrong-commit"
            prod_pkg_invalid_target = td / "prod-pkg-invalid-target"
            prod_target_sha = patch_release.sha256(prod_target)

            with patch.object(patch_release, "FE8U_REV0", prod_contract):
                self.m12.stage_m12_rc_package(
                    prod_base,
                    prod_target,
                    prod_pkg_ok,
                    repo_root=REPO_ROOT,
                    contract=prod_contract,
                    base_mode="fe8u-rev0",
                    commit=master_sha,
                )
                self.m12.stage_m12_rc_package(
                    prod_base,
                    other_target,
                    prod_pkg_wrong_commit,
                    repo_root=REPO_ROOT,
                    contract=prod_contract,
                    base_mode="fe8u-rev0",
                    commit=other_sha,
                )
                self.m12.stage_m12_rc_package(
                    prod_base,
                    invalid_target,
                    prod_pkg_invalid_target,
                    repo_root=REPO_ROOT,
                    contract=prod_contract,
                    base_mode="fe8u-rev0",
                    commit=master_sha,
                )
                # 10d. Production package whose git_commit != master_commit stays non-release
                # even when bound to its own expected target ROM!
                res_wrong_commit = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_wrong_commit,
                    base_rom_path=prod_base_file,
                    expected_target_rom_path=other_target_file,
                    evidence_path=ev_path,
                    delivery_observer=obs,
                )
                self.assertEqual(res_wrong_commit["package_qualification_mode"], "production_package")
                self.assertTrue(res_wrong_commit["expected_target_bound"])
                self.assertFalse(res_wrong_commit["release_qualified"])
                self.assertFalse(res_wrong_commit["publish_ready_for_closure"])
                self.assertEqual(res_wrong_commit["status"], "pending_production_package")
                self.assertTrue(
                    any("git_commit" in r for r in res_wrong_commit["package_qualification_reasons"])
                )

                # 10e. Self-consistent package with a different/invalid target ROM WITHOUT
                # --expected-target-rom stays release_qualified=False (pending_qualified_target_binding)!
                res_unbound_invalid = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_invalid_target,
                    base_rom_path=prod_base_file,
                    evidence_path=ev_path,
                    delivery_observer=obs,
                )
                self.assertEqual(res_unbound_invalid["package_qualification_mode"], "production_package")
                self.assertFalse(res_unbound_invalid["expected_target_bound"])
                self.assertFalse(res_unbound_invalid["release_qualified"])
                self.assertFalse(res_unbound_invalid["publish_ready_for_closure"])
                self.assertEqual(res_unbound_invalid["status"], "pending_qualified_target_binding")

                # 10f. Even the real production package WITHOUT --expected-target-rom stays held!
                res_unbound_ok = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_ok,
                    base_rom_path=prod_base_file,
                    evidence_path=ev_path,
                    delivery_observer=obs,
                )
                self.assertEqual(res_unbound_ok["package_qualification_mode"], "production_package")
                self.assertFalse(res_unbound_ok["expected_target_bound"])
                self.assertFalse(res_unbound_ok["release_qualified"])
                self.assertFalse(res_unbound_ok["publish_ready_for_closure"])
                self.assertEqual(res_unbound_ok["status"], "pending_qualified_target_binding")

                # 10g. Supplying --expected-target-rom whose bytes differ from the BPS-reconstructed
                # ROM fails cleanly via M12's verify_m12_rc_package!
                with self.assertRaisesRegex(
                    self.verifier.M13VerificationError,
                    r"reconstructed ROM bytes != built primary ROM",
                ):
                    self.verifier.check_m13_release_manifest(
                        REPO_ROOT,
                        package_dir=prod_pkg_invalid_target,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                    )
                with self.assertRaisesRegex(
                    self.verifier.M13VerificationError,
                    r"reconstructed ROM bytes != built primary ROM",
                ):
                    self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg_invalid_target,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        evidence_path=ev_path,
                        delivery_observer=obs,
                    )

                # 10h0. Finding 4959606718 & 4964030432: standalone check-manifest MUST require
                # M12 reproducibility/regression qualification binding (--m12-qualification) before
                # granting package_audit_eligible=True, and still reserve release_qualified=True
                # strictly for completed check_m13_all gates!
                m12_qual_ok = self._passing_m12_qualification(prod_target_sha, master_sha)
                m12_qual_file = td / "m12_qual_master.json"
                m12_qual_file.write_text(json.dumps(m12_qual_ok), encoding="utf-8")

                # Supplying --expected-target-rom WITHOUT M12 qualification holds at
                # pending_m12_target_qualification (package_audit_eligible=False, release_qualified=False)!
                unqual_manifest = self.verifier.check_m13_release_manifest(
                    REPO_ROOT,
                    package_dir=prod_pkg_ok,
                    base_rom_path=prod_base_file,
                    expected_target_rom_path=prod_target_file,
                )
                self.assertTrue(unqual_manifest["expected_target_bound"])
                self.assertFalse(unqual_manifest["m12_target_qualified"])
                self.assertFalse(unqual_manifest["package_audit_eligible"])
                self.assertEqual(unqual_manifest["qualification_status"], "pending_m12_target_qualification")
                self.assertFalse(unqual_manifest["release_qualified"])

                # Attack control (4964030432): a metadata-preserving modified ROM (`invalid_target`)
                # repackaged and passed as BOTH --package-dir AND --expected-target-rom MUST hold
                # without M12 qualification AND fail closed against real M12 qualification!
                invalid_target_file = td / "modified_untested_primary.gba"
                invalid_target_file.write_bytes(invalid_target)
                res_mod_no_qual = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_invalid_target,
                    base_rom_path=prod_base_file,
                    expected_target_rom_path=invalid_target_file,
                    evidence_path=ev_path,
                    delivery_observer=self._passing_delivery_observer(
                        {
                            "published_release_observation": {
                                "releases": [self._passing_published_release(master_sha, package_dir=prod_pkg_invalid_target)],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            }
                        },
                        positive_artifact_sha256=patch_release.sha256(invalid_target),
                    ),
                )
                self.assertEqual(res_mod_no_qual["status"], "pending_m12_target_qualification")
                self.assertFalse(res_mod_no_qual["m12_target_qualified"])
                self.assertFalse(res_mod_no_qual["release_qualified"])
                with self.assertRaisesRegex(
                    self.verifier.M13VerificationError,
                    r"M12 qualification bound_rom_sha256 .* != expected target ROM SHA-256",
                ):
                    self.verifier.check_m13_release_manifest(
                        REPO_ROOT,
                        package_dir=prod_pkg_invalid_target,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=invalid_target_file,
                        m12_qualification_path=m12_qual_file,
                    )
                # Mismatched commit in M12 qualification MUST also fail closed!
                with self.assertRaisesRegex(
                    self.verifier.M13VerificationError,
                    r"M12 qualification git_commit .* != reconstructed ROM build_commit",
                ):
                    self.verifier.check_m13_release_manifest(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        m12_qualification=self._passing_m12_qualification(prod_target_sha, other_sha),
                    )

                # Finding 4981486332: an imported caller-supplied --m12-qualification JSON report
                # (even with forged/matching ROM digests) is schema-only and MUST NEVER grant
                # m12_target_qualified=True, package_audit_eligible=True, or release_qualified=True!
                imported_manifest_only = self.verifier.check_m13_release_manifest(
                    REPO_ROOT,
                    package_dir=prod_pkg_ok,
                    base_rom_path=prod_base_file,
                    expected_target_rom_path=prod_target_file,
                    m12_qualification_path=m12_qual_file,
                )
                self.assertEqual(imported_manifest_only["package_qualification_mode"], "production_package")
                self.assertTrue(imported_manifest_only["expected_target_bound"])
                self.assertFalse(imported_manifest_only["m12_target_qualified"])
                self.assertFalse(imported_manifest_only["package_audit_eligible"])
                self.assertFalse(imported_manifest_only["m12_qualification"]["executed_live"])
                self.assertEqual(
                    imported_manifest_only["qualification_status"],
                    "pending_m12_target_qualification",
                )
                self.assertFalse(imported_manifest_only["release_qualified"])

                forged_invalid_qual = self._passing_m12_qualification(
                    patch_release.sha256(invalid_target), master_sha
                )
                forged_qual_file = td / "forged_m12_qual.json"
                forged_qual_file.write_text(json.dumps(forged_invalid_qual), encoding="utf-8")
                res_forged_imported = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_invalid_target,
                    base_rom_path=prod_base_file,
                    expected_target_rom_path=invalid_target_file,
                    m12_qualification_path=forged_qual_file,
                    evidence_path=ev_path,
                    delivery_observer=self._passing_delivery_observer(
                        {
                            "published_release_observation": {
                                "releases": [self._passing_published_release(master_sha, package_dir=prod_pkg_invalid_target)],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            }
                        },
                        positive_artifact_sha256=patch_release.sha256(invalid_target),
                    ),
                )
                self.assertEqual(res_forged_imported["status"], "pending_m12_target_qualification")
                self.assertFalse(res_forged_imported["m12_target_qualified"])
                self.assertFalse(res_forged_imported["package_audit_eligible"])
                self.assertFalse(res_forged_imported["release_qualified"])
                self.assertFalse(res_forged_imported["publish_ready_for_closure"])

                with patch.object(self.verifier, "_load_m12_verifier", return_value=self.m12), patch.object(
                    self.m12, "check_m12_all", return_value=m12_qual_ok
                ):
                    standalone_manifest_prod = self.verifier.check_m13_release_manifest(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                    )
                    self.assertEqual(standalone_manifest_prod["package_qualification_mode"], "production_package")
                    self.assertTrue(standalone_manifest_prod["expected_target_bound"])
                    self.assertTrue(standalone_manifest_prod["m12_target_qualified"])
                    self.assertTrue(standalone_manifest_prod["m12_qualification"]["executed_live"])
                    self.assertTrue(standalone_manifest_prod["package_audit_eligible"])
                    self.assertEqual(
                        standalone_manifest_prod["qualification_status"],
                        "package_audit_passed_pending_release_gates",
                    )
                    self.assertFalse(standalone_manifest_prod["release_qualified"])

                    cli_manifest_buf = io.StringIO()
                    with contextlib.redirect_stdout(cli_manifest_buf):
                        cli_rc = self.verifier.main(
                            [
                                "check-manifest",
                                "--package-dir",
                                str(prod_pkg_ok),
                                "--base-rom",
                                str(prod_base_file),
                                "--expected-target-rom",
                                str(prod_target_file),
                                "--run-m12-qualification",
                            ]
                        )
                    self.assertEqual(cli_rc, 0)
                    cli_manifest_out = json.loads(cli_manifest_buf.getvalue())
                    self.assertTrue(cli_manifest_out["m12_target_qualified"])
                    self.assertTrue(cli_manifest_out["package_audit_eligible"])
                    self.assertEqual(
                        cli_manifest_out["qualification_status"],
                        "package_audit_passed_pending_release_gates",
                    )
                    self.assertFalse(cli_manifest_out["release_qualified"])

                    standalone_manifest_unbound = self.verifier.check_m13_release_manifest(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                    )
                    self.assertFalse(standalone_manifest_unbound["package_audit_eligible"])
                    self.assertEqual(
                        standalone_manifest_unbound["qualification_status"],
                        "pending_qualified_target_binding",
                    )
                    self.assertFalse(standalone_manifest_unbound["release_qualified"])

                    standalone_manifest_meta = self.verifier.check_m13_release_manifest(
                        REPO_ROOT,
                        manifest_path=prod_pkg_ok / "manifest.json",
                    )
                    self.assertFalse(standalone_manifest_meta["package_audit_eligible"])
                    self.assertEqual(standalone_manifest_meta["qualification_status"], "non_release_fixture")
                    self.assertFalse(standalone_manifest_meta["release_qualified"])

                    # Pre-merge check_m13_all with the same audited production package + M12-qualified
                    # target ROM MUST admit package_audit_eligible=True while keeping release_qualified=False!
                    res_pre_merge_prod = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                    )
                    self.assertEqual(res_pre_merge_prod["status"], "pending_master_merge")
                    self.assertTrue(res_pre_merge_prod["package_audit_eligible"])
                    self.assertFalse(res_pre_merge_prod["release_qualified"])
                    self.assertFalse(res_pre_merge_prod["publish_ready_for_closure"])

                    # 10h. Positive control: production package bound byte-for-byte to M12-qualified
                    # exact-master --expected-target-rom + matching non-draft published Grado GitHub
                    # Release + matching activation positive_artifact_sha256 reaches status='complete'
                    # AND sets release_qualified=True ONLY on check_m13_all!
                    matching_rel = self._passing_published_release(master_sha, package_dir=prod_pkg_ok)
                    obs_with_pub = self._passing_delivery_observer(
                        {
                            "published_release_observation": {
                                "releases": [matching_rel],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            }
                        },
                        positive_artifact_sha256=prod_target_sha,
                    )
                    res_prod_ok = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=obs_with_pub,
                    )
                    self.assertEqual(res_prod_ok["package_qualification_mode"], "production_package")
                    self.assertTrue(res_prod_ok["expected_target_bound"])
                    self.assertTrue(res_prod_ok["m12_target_qualified"])
                    self.assertTrue(res_prod_ok["package_audit_eligible"])
                    self.assertTrue(res_prod_ok["release_manifest"]["package_audit_eligible"])
                    self.assertFalse(res_prod_ok["release_manifest"]["release_qualified"])
                    self.assertTrue(res_prod_ok["published_artifact_verified"])
                    self.assertTrue(res_prod_ok["release_qualified"])
                    self.assertTrue(res_prod_ok["authoritatively_verified"])
                    self.assertTrue(res_prod_ok["publish_ready_for_closure"])
                    self.assertEqual(res_prod_ok["status"], "complete")

                    # 10i. Finding 6a: local staged target-bound production package with NO observed
                    # published Grado GitHub Release stays held at pending_release_publication!
                    for no_rel_obs in (
                        {
                            "releases": [],
                            "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                            "error": None,
                        },
                        None,
                    ):
                        res_no_pub = self.verifier.check_m13_all(
                            REPO_ROOT,
                            package_dir=prod_pkg_ok,
                            base_rom_path=prod_base_file,
                            expected_target_rom_path=prod_target_file,
                            run_m12_qualification=True,
                            evidence_path=ev_path,
                            delivery_observer=self._passing_delivery_observer(
                                {"published_release_observation": no_rel_obs},
                                positive_artifact_sha256=prod_target_sha,
                            ),
                        )
                        self.assertEqual(res_no_pub["status"], "pending_release_publication")
                        self.assertFalse(res_no_pub["published_artifact_verified"])
                        self.assertFalse(res_no_pub["release_qualified"])
                        self.assertFalse(res_no_pub["publish_ready_for_closure"])
                        self.assertIn(
                            "package_ci_patch.sh",
                            res_no_pub["completion_evidence"]["published_release"]["framework_ci_publisher_scope"],
                        )

                    # 10j. Finding 6b & 4981656478: draft release OR conflicting 40-hex
                    # target_commitish stays pending_release_publication, while an existing-tag
                    # release with branch-valued target_commitish="master" and matching
                    # resolved_tag_commit == master_sha is accepted!
                    for bad_rel, label in (
                        (self._passing_published_release(master_sha, package_dir=prod_pkg_ok, draft=True), "draft"),
                        (self._passing_published_release(master_sha, package_dir=prod_pkg_ok, target_commitish=other_sha), "wrong_sha"),
                    ):
                        res_bad_rel = self.verifier.check_m13_all(
                            REPO_ROOT,
                            package_dir=prod_pkg_ok,
                            base_rom_path=prod_base_file,
                            expected_target_rom_path=prod_target_file,
                            run_m12_qualification=True,
                            evidence_path=ev_path,
                            delivery_observer=self._passing_delivery_observer(
                                {
                                    "published_release_observation": {
                                        "releases": [bad_rel],
                                        "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                        "error": None,
                                    }
                                },
                                positive_artifact_sha256=prod_target_sha,
                            ),
                        )
                        self.assertEqual(res_bad_rel["status"], "pending_release_publication", label)
                        self.assertFalse(res_bad_rel["published_artifact_verified"], label)
                        self.assertFalse(res_bad_rel["publish_ready_for_closure"], label)

                    branch_tag_rel = self._passing_published_release(
                        master_sha, package_dir=prod_pkg_ok, target_commitish="master"
                    )
                    res_branch_tag = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=self._passing_delivery_observer(
                            {
                                "published_release_observation": {
                                    "releases": [branch_tag_rel],
                                    "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                    "error": None,
                                }
                            },
                            positive_artifact_sha256=prod_target_sha,
                        ),
                    )
                    self.assertEqual(res_branch_tag["status"], "complete")
                    self.assertTrue(res_branch_tag["published_artifact_verified"])
                    self.assertTrue(res_branch_tag["publish_ready_for_closure"])

                    # 10k. Finding 6c: published release whose .bps patch SHA-256 or manifest.json SHA-256
                    # differs from the verified package (or includes a forbidden .gba asset) stays held!
                    bad_patch_rel = copy.deepcopy(matching_rel)
                    for a in bad_patch_rel["assets"]:
                        if a["name"].endswith(".bps"):
                            a["digest"] = "sha256:" + ("9a8b7c6d" * 8)
                    bad_manifest_rel = copy.deepcopy(matching_rel)
                    for a in bad_manifest_rel["assets"]:
                        if a["name"] == "manifest.json":
                            a["digest"] = "sha256:" + ("7e6d5c4b" * 8)
                    bad_gba_rel = copy.deepcopy(matching_rel)
                    bad_gba_rel["assets"].append(
                        {"id": 8999, "name": "leaked.gba", "size": 1024, "state": "uploaded", "digest": "sha256:" + ("12345678" * 8)}
                    )
                    for bad_rel, label in (
                        (bad_patch_rel, "patch_sha_mismatch"),
                        (bad_manifest_rel, "manifest_sha_mismatch"),
                        (bad_gba_rel, "forbidden_gba_asset"),
                    ):
                        res_mismatch = self.verifier.check_m13_all(
                            REPO_ROOT,
                            package_dir=prod_pkg_ok,
                            base_rom_path=prod_base_file,
                            expected_target_rom_path=prod_target_file,
                            run_m12_qualification=True,
                            evidence_path=ev_path,
                            delivery_observer=self._passing_delivery_observer(
                                {
                                    "published_release_observation": {
                                        "releases": [bad_rel],
                                        "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                        "error": None,
                                    }
                                },
                                positive_artifact_sha256=prod_target_sha,
                            ),
                        )
                        self.assertEqual(res_mismatch["status"], "pending_release_publication", label)
                        self.assertFalse(res_mismatch["published_artifact_verified"], label)
                        self.assertFalse(res_mismatch["publish_ready_for_closure"], label)

                    # 10l. Finding 4948129170 negative controls: target_commitish == master_sha
                    # MUST NOT suffice when resolved_tag_commit != master_sha (or is missing / errored)!
                    for bad_tag_rel, label in (
                        (
                            self._passing_published_release(
                                master_sha,
                                package_dir=prod_pkg_ok,
                                target_commitish=master_sha,
                                resolved_tag_commit=other_sha,
                            ),
                            "target_commitish_matches_but_resolved_tag_commit_mismatches",
                        ),
                        (
                            self._passing_published_release(
                                master_sha,
                                package_dir=prod_pkg_ok,
                                target_commitish=master_sha,
                                omit_resolved_tag_commit=True,
                            ),
                            "missing_resolved_tag_commit",
                        ),
                        (
                            self._passing_published_release(
                                master_sha,
                                package_dir=prod_pkg_ok,
                                target_commitish=master_sha,
                                omit_resolved_tag_commit=True,
                                tag_resolution_error="tag ref missing",
                            ),
                            "tag_resolution_error",
                        ),
                    ):
                        res_bad_tag = self.verifier.check_m13_all(
                            REPO_ROOT,
                            package_dir=prod_pkg_ok,
                            base_rom_path=prod_base_file,
                            expected_target_rom_path=prod_target_file,
                            run_m12_qualification=True,
                            evidence_path=ev_path,
                            delivery_observer=self._passing_delivery_observer(
                                {
                                    "published_release_observation": {
                                        "releases": [bad_tag_rel],
                                        "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                        "error": None,
                                    }
                                },
                                positive_artifact_sha256=prod_target_sha,
                            ),
                        )
                        self.assertEqual(res_bad_tag["status"], "pending_release_publication", label)
                        self.assertFalse(res_bad_tag["published_artifact_verified"], label)
                        self.assertFalse(res_bad_tag["release_qualified"], label)
                        self.assertFalse(res_bad_tag["publish_ready_for_closure"], label)

                    # 10m. Finding 4948129170 live annotated-tag peeling tests (single-hop, multi-hop
                    # nested annotated tags, lightweight tag, wrong peeled commit, cycle, non-commit, 404).
                    tag_sha_1 = "aa11bb22cc33dd44ee55ff660011223344556677"
                    tag_sha_2 = "bb22cc33dd44ee55ff6600112233445566778899"
                    tag_sha_bad = "cc33dd44ee55ff660011223344556677889900aa"
                    tag_sha_cyc = "dd44ee55ff660011223344556677889900aabbcc"

                    class _TagResolutionGitHub(_HtmlFixtureGitHub):
                        def __init__(self, responses: dict[str, object]):
                            super().__init__(REPO_ROOT)
                            self._responses = responses

                        def request(self, endpoint: str):
                            path, _, _ = endpoint.partition("?")
                            if path not in self._responses:
                                raise wc.Retain(f"HTTP 404 Not Found: {path}")
                            return copy.deepcopy(self._responses[path])

                    prefix = "repos/laqieer/fireemblem8-expansion"
                    tag_api = _TagResolutionGitHub(
                        {
                            f"{prefix}/git/ref/tags/v1.0.0-light": {
                                "ref": "refs/tags/v1.0.0-light",
                                "object": {"type": "commit", "sha": master_sha},
                            },
                            f"{prefix}/git/ref/tags/v1.0.0-annot": {
                                "ref": "refs/tags/v1.0.0-annot",
                                "object": {"type": "tag", "sha": tag_sha_1},
                            },
                            f"{prefix}/git/tags/{tag_sha_1}": {
                                "sha": tag_sha_1,
                                "tag": "v1.0.0-annot",
                                "object": {"type": "commit", "sha": master_sha},
                            },
                            f"{prefix}/git/ref/tags/v1.0.0-nested": {
                                "ref": "refs/tags/v1.0.0-nested",
                                "object": {"type": "tag", "sha": tag_sha_2},
                            },
                            f"{prefix}/git/tags/{tag_sha_2}": {
                                "sha": tag_sha_2,
                                "tag": "v1.0.0-nested",
                                "object": {"type": "tag", "sha": tag_sha_1},
                            },
                            f"{prefix}/git/ref/tags/v1.0.0-spoof": {
                                "ref": "refs/tags/v1.0.0-spoof",
                                "object": {"type": "tag", "sha": tag_sha_bad},
                            },
                            f"{prefix}/git/tags/{tag_sha_bad}": {
                                "sha": tag_sha_bad,
                                "tag": "v1.0.0-spoof",
                                "object": {"type": "commit", "sha": other_sha},
                            },
                            f"{prefix}/git/ref/tags/v1.0.0-cycle": {
                                "ref": "refs/tags/v1.0.0-cycle",
                                "object": {"type": "tag", "sha": tag_sha_cyc},
                            },
                            f"{prefix}/git/tags/{tag_sha_cyc}": {
                                "sha": tag_sha_cyc,
                                "tag": "v1.0.0-cycle",
                                "object": {"type": "tag", "sha": tag_sha_cyc},
                            },
                            f"{prefix}/git/ref/tags/v1.0.0-tree": {
                                "ref": "refs/tags/v1.0.0-tree",
                                "object": {"type": "tree", "sha": master_sha},
                            },
                        }
                    )
                    self.assertEqual(
                        self.verifier._resolve_release_tag_commit(tag_api, prefix, "v1.0.0-light"),
                        (master_sha, None),
                    )
                    peeled_sha, peeled_err = self.verifier._resolve_release_tag_commit(
                        tag_api, prefix, "v1.0.0-annot"
                    )
                    self.assertEqual((peeled_sha, peeled_err), (master_sha, None))
                    nested_sha, nested_err = self.verifier._resolve_release_tag_commit(
                        tag_api, prefix, "v1.0.0-nested"
                    )
                    self.assertEqual((nested_sha, nested_err), (master_sha, None))
                    spoof_sha, spoof_err = self.verifier._resolve_release_tag_commit(
                        tag_api, prefix, "v1.0.0-spoof"
                    )
                    self.assertEqual((spoof_sha, spoof_err), (other_sha, None))
                    for bad_tname, err_sub in (
                        ("v1.0.0-cycle", "cycle"),
                        ("v1.0.0-tree", "non-commit"),
                        ("v1.0.0-missing", "404"),
                    ):
                        r_sha, r_err = self.verifier._resolve_release_tag_commit(tag_api, prefix, bad_tname)
                        self.assertIsNone(r_sha, bad_tname)
                        self.assertIn(err_sub, (r_err or "").lower(), bad_tname)

                    # Feed the peeled annotated tag result into check_m13_all: matching peeled commit
                    # passes, whereas spoofed annotated tag (target_commitish==master_sha, peeled==other_sha)
                    # fails closed in pending_release_publication!
                    annot_ok_rel = self._passing_published_release(
                        master_sha,
                        package_dir=prod_pkg_ok,
                        tag_name="v1.0.0-annot",
                        target_commitish=master_sha,
                        resolved_tag_commit=peeled_sha,
                    )
                    res_annot_ok = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=self._passing_delivery_observer(
                            {
                                "published_release_observation": {
                                    "releases": [annot_ok_rel],
                                    "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                    "error": None,
                                }
                            },
                            positive_artifact_sha256=prod_target_sha,
                        ),
                    )
                    self.assertEqual(res_annot_ok["status"], "complete")
                    self.assertTrue(res_annot_ok["publish_ready_for_closure"])
                    self.assertEqual(
                        res_annot_ok["completion_evidence"]["published_release"]["matched_release"]["resolved_tag_commit"],
                        master_sha,
                    )

                    annot_spoof_rel = self._passing_published_release(
                        master_sha,
                        package_dir=prod_pkg_ok,
                        tag_name="v1.0.0-spoof",
                        target_commitish=master_sha,
                        resolved_tag_commit=spoof_sha,
                    )
                    res_annot_spoof = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg_ok,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=self._passing_delivery_observer(
                            {
                                "published_release_observation": {
                                    "releases": [annot_spoof_rel],
                                    "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                    "error": None,
                                }
                            },
                            positive_artifact_sha256=prod_target_sha,
                        ),
                    )
                    self.assertEqual(res_annot_spoof["status"], "pending_release_publication")
                    self.assertFalse(res_annot_spoof["published_artifact_verified"])
                    self.assertFalse(res_annot_spoof["publish_ready_for_closure"])

                    # 10n. Finding 4948129321 negative control: standalone
                    # `check-completion --verify-authoritative` (no audited production package +
                    # qualified target ROM) MUST NEVER return status=='complete' or
                    # publish_ready_for_closure==True, even when every delivery/manual/worktree gate
                    # passes and 5 valid-looking uploaded release assets exist!
                    standalone_ev = self._valid_post_merge_evidence(master_commit=master_sha)
                    standalone_ev["worktree_cleanup"] = {
                        "mode": "dry-run",
                        "repository": "laqieer/fireemblem8-expansion",
                        "results": [
                            {
                                "path": str(REPO_ROOT.resolve()),
                                "decision": "retained",
                                "reasons": ["current, source, repository, home, or ancestor path is protected"],
                                "allocated_bytes": None,
                            }
                        ],
                    }
                    standalone_ev_path = td / "standalone_post_merge_evidence.json"
                    standalone_ev_path.write_text(json.dumps(standalone_ev), encoding="utf-8")
                    standalone_wt_obs = self._passing_worktree_observation(standalone_ev["worktree_cleanup"]["results"])
                    standalone_obs = self._passing_delivery_observer(
                        {
                            "worktree_cleanup_observation": standalone_wt_obs,
                            "published_release_observation": {
                                "releases": [matching_rel],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            },
                        }
                    )
                    cli_buf = io.StringIO()
                    with patch.object(
                        self.verifier,
                        "observe_m13_authoritative_delivery",
                        side_effect=lambda rr, sha, rid, **_kw: standalone_obs(rr, sha, rid),
                    ), contextlib.redirect_stdout(cli_buf):
                        rc = self.verifier.main(
                            [
                                "check-completion",
                                "--evidence",
                                str(standalone_ev_path),
                                "--verify-authoritative",
                            ]
                        )
                    self.assertEqual(rc, 0)
                    cli_out = json.loads(cli_buf.getvalue())
                    self.assertEqual(cli_out["status"], "authoritative_evidence_only", cli_out)
                    self.assertNotEqual(cli_out["status"], "complete")
                    self.assertFalse(cli_out["publish_ready_for_closure"])
                    self.assertFalse(cli_out["release_qualified"])
                    self.assertFalse(cli_out["published_artifact_verified"])
                    self.assertTrue(cli_out["authoritative_delivery"]["verified"])
                    self.assertFalse(cli_out["manual_handoff_verified"])
                    self.assertTrue(cli_out["manual_handoff"]["timeline_verified"])
                    self.assertFalse(cli_out["manual_handoff"]["target_artifact_bound"])
                    self.assertTrue(cli_out["worktree_cleanup_complete"])

    def test_negative_control_11_authoritative_manual_handoff_comment_observation(self) -> None:
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]

        # 11a. Non-owner completion comment author is rejected!
        def _non_owner(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["completion_comment"]["author"] = "random-contributor"
            return mut

        res_non_owner = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _non_owner}),
        )
        self.assertEqual(res_non_owner["status"], "pending_manual_handoff")
        self.assertFalse(res_non_owner["publish_ready_for_closure"])
        self.assertFalse(res_non_owner["manual_handoff_verified"])
        self.assertTrue(
            any("random-contributor" in b and "laqieer" in b for b in res_non_owner["manual_handoff"]["blockers"])
        )

        # 11b. Nonexistent / 404 evidence_url is rejected (both via observer error AND live gh api)!
        def _missing_404(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["human_visual_audio_ux"] = {
                "completion_comment": None,
                "activation_comment": None,
                "issue_comments": None,
                "error": "failed to fetch completion comment: gh failed (exit 1): HTTP 404: Not Found",
            }
            return mut

        res_404 = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _missing_404}),
        )
        self.assertEqual(res_404["status"], "pending_manual_handoff")
        self.assertFalse(res_404["publish_ready_for_closure"])
        self.assertFalse(res_404["manual_handoff_verified"])
        self.assertTrue(any("404" in b for b in res_404["manual_handoff"]["blockers"]))

        # Also exercise _fetch_github_comment live when GitHub adapter raises wc.Retain (404)
        class _Failing404GitHub(_HtmlFixtureGitHub):
            def request(self, endpoint: str):
                raise wc.Retain(f"gh failed (exit 1): HTTP 404 Not Found for {endpoint}")

        rec, _, err = self.verifier._fetch_github_comment(
            _Failing404GitHub(REPO_ROOT),
            "laqieer/fireemblem8-expansion",
            "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-999999999",
            role="completion",
        )
        self.assertIsNone(rec)
        self.assertIn("404", err or "")

        # 11c. Completion case_id mismatching activation comment is rejected!
        def _bad_act_case(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["issue_comments"][0]["body"] = self._format_activation_comment(
                case_id="TC-GRADO-M12-001", commit=sha, manual_criterion="physical_gba_hardware"
            )
            return mut

        res_act_case = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _bad_act_case}),
        )
        self.assertEqual(res_act_case["status"], "pending_manual_handoff")
        self.assertFalse(res_act_case["publish_ready_for_closure"])
        self.assertFalse(res_act_case["manual_handoff_verified"])
        self.assertTrue(any("case_id" in b for b in res_act_case["manual_handoff"]["blockers"]))

        # 11d. Completion commit mismatching activation comment is rejected!
        stale_sha = "fedcba9876543210fedcba9876543210fedcba98"

        def _bad_act_commit(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["human_visual_audio_ux"]["issue_comments"][0]["body"] = self._format_activation_comment(
                case_id="TC-GRADO-M13-001", commit=stale_sha, manual_criterion="human_visual_audio_ux"
            )
            return mut

        res_act_commit = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _bad_act_commit}),
        )
        self.assertEqual(res_act_commit["status"], "pending_manual_handoff")
        self.assertFalse(res_act_commit["publish_ready_for_closure"])
        self.assertFalse(res_act_commit["manual_handoff_verified"])
        self.assertTrue(any("commit" in b for b in res_act_commit["manual_handoff"]["blockers"]))

        # 11e. outcome == "rejected" in observed owner comment keeps hold active even when caller
        # JSON falsely claims outcome == "accepted"!
        def _observed_rejected(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["completion_comment"]["body"] = self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=sha,
                manual_criterion="physical_gba_hardware",
                outcome="rejected",
                actual_result="SRAM failed persistence check on physical GBA SP after power cycle.",
            )
            return mut

        res_obs_rej = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _observed_rejected}),
        )
        self.assertEqual(res_obs_rej["status"], "pending_manual_handoff")
        self.assertFalse(res_obs_rej["publish_ready_for_closure"])
        self.assertFalse(res_obs_rej["manual_handoff_verified"])
        self.assertTrue(any("rejected" in b for b in res_obs_rej["manual_handoff"]["blockers"]))

        # 11f. Quoted markdown blockquote (`> outcome: accepted`) cannot override actual rejection!
        def _blockquote_spoof(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["human_visual_audio_ux"]["completion_comment"]["body"] = (
                f"> case_id: TC-GRADO-M13-001\n> commit: {sha}\n> outcome: accepted\n\n"
                + self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    manual_criterion="human_visual_audio_ux",
                    outcome="rejected",
                    actual_result="Audio clipping observed in Chapter 9.",
                )
            )
            return mut

        res_quote = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _blockquote_spoof}),
        )
        self.assertEqual(res_quote["status"], "pending_manual_handoff")
        self.assertFalse(res_quote["publish_ready_for_closure"])
        self.assertFalse(res_quote["manual_handoff_verified"])

        # 11g. Missing manual_handoff_observations in observer output fails closed!
        res_no_obs = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": None}),
        )
        self.assertEqual(res_no_obs["status"], "pending_manual_handoff")
        self.assertFalse(res_no_obs["publish_ready_for_closure"])
        self.assertFalse(res_no_obs["manual_handoff_verified"])
        self.assertEqual(res_no_obs["master_commit"], master_sha)

        # 11h. Finding 2: Activation comments omitting required .github/manual-testing-handoff.json
        # fields (artifact identities, environment, clean_state, numbered steps, expected,
        # requested_judgment) or sharing identical positive & control SHA-256 / path MUST fail!
        minimal_act = (
            f"@laqieer Manual-testing handoff activated.\n\n"
            f"- **case_id:** `TC-GRADO-M13-001`\n"
            f"- **commit:** `{master_sha}`\n"
            f"- **manual_criterion:** `physical_gba_hardware`\n"
            f"- **merge_hold:** `true`\n"
            f"- **closure_hold:** `true`\n"
        )
        unnumbered_steps_act = self._format_activation_comment(
            commit=master_sha, manual_criterion="physical_gba_hardware"
        ).replace(
            "  1. ", "  - "
        ).replace("  2. ", "  - ")
        no_judgment_act = "\n".join(
            line
            for line in self._format_activation_comment(
                commit=master_sha, manual_criterion="physical_gba_hardware"
            ).splitlines()
            if "requested_judgment" not in line
        )
        same_sha_act = self._format_activation_comment(
            commit=master_sha,
            manual_criterion="physical_gba_hardware",
            positive_artifact_sha256="a1b2c3d4" * 8,
            control_artifact_sha256="a1b2c3d4" * 8,
        )
        same_path_act = self._format_activation_comment(
            commit=master_sha,
            manual_criterion="physical_gba_hardware",
            positive_artifact_path="build/projects/restoration-of-grado/primary/fireemblem8.gba",
            control_artifact_path="./build\\projects\\restoration-of-grado\\primary\\fireemblem8.gba",
        )
        for bad_act_body, label in (
            (minimal_act, "minimal_activation_missing_fields"),
            (unnumbered_steps_act, "unnumbered_steps"),
            (no_judgment_act, "missing_requested_judgment"),
            (same_sha_act, "identical_positive_control_sha256"),
            (same_path_act, "identical_normalized_positive_control_path"),
        ):
            def _mut_act(manual_obs: dict, _sha: str, body: str = bad_act_body) -> dict:
                mut = copy.deepcopy(manual_obs)
                mut["physical_gba_hardware"]["issue_comments"][0]["body"] = body
                return mut

            res_bad_act = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_act}),
            )
            self.assertEqual(res_bad_act["status"], "pending_manual_handoff", label)
            self.assertFalse(res_bad_act["publish_ready_for_closure"], label)
            self.assertFalse(res_bad_act["manual_handoff_verified"], label)

        # 11i. Finding 3: Owner completion comment omitting evidence_url (even when caller payload's
        # evidence_url points to the completion comment itself!) or posting bare/external URL MUST fail!
        for bad_ev_url, label in (
            (None, "omitted_evidence_url_in_owner_comment"),
            ("", "blank_evidence_url_in_owner_comment"),
            ("https://github.com/laqieer/fireemblem8-expansion/issues/341", "bare_issue_url_in_owner_comment"),
            ("https://example.com/unverified-proof.png", "external_url_in_owner_comment"),
        ):
            def _mut_comp_ev(manual_obs: dict, sha: str, ev_val: str | None = bad_ev_url) -> dict:
                mut = copy.deepcopy(manual_obs)
                mut["physical_gba_hardware"]["completion_comment"]["body"] = self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    manual_criterion="physical_gba_hardware",
                    outcome="accepted",
                    evidence_url=ev_val,
                )
                return mut

            res_bad_ev = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_comp_ev}),
            )
            self.assertEqual(res_bad_ev["status"], "pending_manual_handoff", label)
            self.assertFalse(res_bad_ev["publish_ready_for_closure"], label)
            self.assertFalse(res_bad_ev["manual_handoff_verified"], label)
            self.assertTrue(any("evidence_url" in b for b in res_bad_ev["manual_handoff"]["blockers"]), label)

        # 11j. Finding 4: Later owner "rejected" comment on the same timeline overrides earlier
        # "accepted" comment for the same (case_id, commit) — BOTH with automatic activation
        # discovery AND when an explicit activation_comment_url is supplied!
        later_rej_comment = {
            "id": 123456900,
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456900",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                outcome="rejected",
                actual_result="Follow-up power-cycle test corrupted epoch-256 save slot 2.",
                evidence_url=None,  # Even a minimal owner rejection comment MUST retain the hold!
            ),
            "created_at": "2026-06-01T00:45:00Z",
        }

        def _later_rej_auto(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["issue_comments"].append(copy.deepcopy(later_rej_comment))
            return mut

        res_rej_auto = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _later_rej_auto}),
        )
        self.assertEqual(res_rej_auto["status"], "pending_manual_handoff")
        self.assertFalse(res_rej_auto["publish_ready_for_closure"])
        self.assertFalse(res_rej_auto["manual_handoff_verified"])
        self.assertTrue(any("rejected" in b for b in res_rej_auto["manual_handoff"]["blockers"]))

        post_explicit_act = self._valid_post_merge_evidence()
        post_explicit_act["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["activation_comment_url"] = (
            "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700"
        )

        def _later_rej_explicit(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            act_c = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
            mut["physical_gba_hardware"]["activation_comment"] = act_c
            mut["physical_gba_hardware"]["issue_comments"].append(copy.deepcopy(later_rej_comment))
            return mut

        res_rej_explicit = self.verifier.validate_m13_completion_evidence(
            post_explicit_act,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _later_rej_explicit}),
        )
        self.assertEqual(res_rej_explicit["status"], "pending_manual_handoff")
        self.assertFalse(res_rej_explicit["publish_ready_for_closure"])
        self.assertFalse(res_rej_explicit["manual_handoff_verified"])
        self.assertTrue(any("rejected" in b for b in res_rej_explicit["manual_handoff"]["blockers"]))

        # Also verify explicit activation WITHOUT timeline comments fails closed!
        def _explicit_no_timeline(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["activation_comment"] = copy.deepcopy(
                mut["physical_gba_hardware"]["issue_comments"][0]
            )
            mut["physical_gba_hardware"]["issue_comments"] = None
            return mut

        res_no_tl = self.verifier.validate_m13_completion_evidence(
            post_explicit_act,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _explicit_no_timeline}),
        )
        self.assertEqual(res_no_tl["status"], "pending_manual_handoff")
        self.assertFalse(res_no_tl["manual_handoff_verified"])

        # And verify _observe_manual_criteria ALWAYS fetches issue timeline even when explicit activation URL is supplied!
        class _ExplicitActTimelineGitHub(_HtmlFixtureGitHub):
            def graphql(self, _query: str, _variables: dict | None = None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
            def __init__(self):
                super().__init__(REPO_ROOT)
                self.seen: list[str] = []

            def request(self, endpoint: str):
                self.seen.append(endpoint)
                path, _, _ = endpoint.partition("?")
                if path == "repos/laqieer/fireemblem8-expansion/issues/comments/123456789":
                    return {
                        "id": 123456789,
                        "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/341",
                        "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            commit=master_sha, manual_criterion="physical_gba_hardware"
                        ),
                        "created_at": "2026-06-01T00:15:00Z",
                    }
                if path == "repos/laqieer/fireemblem8-expansion/issues/comments/123456700":
                    return {
                        "id": 123456700,
                        "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/341",
                        "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            commit=master_sha, manual_criterion="physical_gba_hardware"
                        ),
                        "created_at": "2026-06-01T00:05:00Z",
                    }
                if path == "repos/laqieer/fireemblem8-expansion/issues/341/comments":
                    return [
                        {
                            "id": 123456700,
                            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700",
                            "user": {"login": "github-actions[bot]"},
                            "body": GradoM13PublishTests._format_activation_comment(
                                commit=master_sha, manual_criterion="physical_gba_hardware"
                            ),
                            "created_at": "2026-06-01T00:05:00Z",
                        },
                        {
                            "id": 123456789,
                            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                            "user": {"login": "laqieer"},
                            "body": GradoM13PublishTests._format_completion_comment(
                                commit=master_sha, manual_criterion="physical_gba_hardware"
                            ),
                            "created_at": "2026-06-01T00:15:00Z",
                        },
                        {
                            "id": 123456900,
                            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456900",
                            "user": {"login": "laqieer"},
                            "body": later_rej_comment["body"],
                            "created_at": "2026-06-01T00:45:00Z",
                        },
                    ]
                if path == "repos/laqieer/fireemblem8-expansion/issues/341":
                    return {"number": 341, "state": "closed", "state_reason": "completed"}
                if path == "repos/laqieer/fireemblem8-expansion/issues/341/timeline":
                    return []
                if path == "repos/laqieer/fireemblem8-expansion/issues/comments/987654321":
                    return {
                        "id": 987654321,
                        "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/555",
                        "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            commit=master_sha, manual_criterion="human_visual_audio_ux"
                        ),
                        "created_at": "2026-06-01T00:20:00Z",
                    }
                if path == "repos/laqieer/fireemblem8-expansion/issues/555/comments":
                    return [
                        {
                            "id": 987654300,
                            "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654300",
                            "user": {"login": "github-actions[bot]"},
                            "body": GradoM13PublishTests._format_activation_comment(
                                commit=master_sha, manual_criterion="human_visual_audio_ux"
                            ),
                            "created_at": "2026-06-01T00:06:00Z",
                        }
                    ]
                if path == "repos/laqieer/fireemblem8-expansion/pulls/555/comments":
                    return []
                if path == "repos/laqieer/fireemblem8-expansion/pulls/555/reviews":
                    return []
                if path == "repos/laqieer/fireemblem8-expansion/pulls/555":
                    return {
                        "number": 555,
                        "state": "closed",
                        "merged": True,
                        "head": {"sha": master_sha},
                        "merge_commit_sha": master_sha,
                    }
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        tl_api = _ExplicitActTimelineGitHub()
        live_manual_obs = self.verifier._observe_manual_criteria(
            tl_api, "laqieer/fireemblem8-expansion", post_explicit_act["manual_testing_boundary"]
        )
        self.assertTrue(any(ep.startswith("repos/laqieer/fireemblem8-expansion/issues/341/comments") for ep in tl_api.seen))
        self.assertTrue(any(ep.startswith("repos/laqieer/fireemblem8-expansion/pulls/555/comments") for ep in tl_api.seen))
        res_live_rej = self.verifier.validate_m13_completion_evidence(
            post_explicit_act,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": live_manual_obs}),
        )
        self.assertEqual(res_live_rej["status"], "pending_manual_handoff")
        self.assertFalse(res_live_rej["manual_handoff_verified"])

        # 11k. Finding 4959232247: Act1 -> Reject1 -> Accept2 for the unchanged case/commit/criteria/artifacts
        # MUST pass WITHOUT requiring an extra reactivation, AND Act1 -> Reject1 -> Act2 -> Accept2 ALSO passes
        # (binding the newer Act2)!
        def _rej_then_acc_no_fresh_act(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            act1 = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
            rej1 = copy.deepcopy(later_rej_comment)
            rej1["id"] = 123456750
            rej1["created_at"] = "2026-06-01T00:10:00Z"
            acc2 = copy.deepcopy(mut["physical_gba_hardware"]["completion_comment"])
            mut["physical_gba_hardware"]["issue_comments"] = [act1, rej1, acc2]
            mut["originating_issue"]["issue_comments"] = [
                act1,
                rej1,
                acc2,
                *mut["originating_issue"]["issue_comments"][2:],
            ]
            return mut

        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        res_retest_ok = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _rej_then_acc_no_fresh_act}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertEqual(res_retest_ok["status"], "complete", res_retest_ok)
        self.assertTrue(res_retest_ok["manual_handoff_verified"])
        self.assertEqual(
            res_retest_ok["manual_handoff"]["criteria"]["physical_gba_hardware"]["observed_activation_comment_id"],
            123456700,
        )

        def _rej_then_fresh_act_then_acc(manual_obs: dict, sha: str) -> dict:
            mut = _rej_then_acc_no_fresh_act(manual_obs, sha)
            act2 = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
            act2["id"] = 123456770
            act2["created_at"] = "2026-06-01T00:12:00Z"
            mut["physical_gba_hardware"]["issue_comments"].insert(2, act2)
            mut["originating_issue"]["issue_comments"].insert(2, copy.deepcopy(act2))
            return mut

        res_fresh_ok = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _rej_then_fresh_act_then_acc}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertEqual(res_fresh_ok["status"], "complete", res_fresh_ok)
        self.assertTrue(res_fresh_ok["manual_handoff_verified"])
        self.assertEqual(
            res_fresh_ok["manual_handoff"]["criteria"]["physical_gba_hardware"]["observed_activation_comment_id"],
            123456770,
        )

        # 11l & 11m. Finding 4948129253 negative controls: BOTH
        # `/pull/<num>#issuecomment-...` AND `/issues/<num>#issuecomment-...` (URL alias for a PR)
        # MUST identify PR targets regardless of comment kind/URL shape, ALWAYS fetch BOTH
        # `issues/{num}/comments` AND `pulls/{num}/comments`, and reconcile chronologically so a
        # later owner `#discussion_r...` rejection overrides the earlier `#issuecomment-...` acceptance!
        for ux_url_kind, ux_url, ux_html_url, expect_issue_meta_lookup in (
            (
                "pull_issuecomment_then_discussion_r_rejection",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                False,
            ),
            (
                "issues_alias_issuecomment_then_discussion_r_rejection",
                "https://github.com/laqieer/fireemblem8-expansion/issues/555#issuecomment-987654321",
                "https://github.com/laqieer/fireemblem8-expansion/issues/555#issuecomment-987654321",
                True,
            ),
        ):
            post_mixed = self._valid_post_merge_evidence()
            post_mixed["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = ux_url

            class _MixedPRStreamGitHub(_HtmlFixtureGitHub):
                def graphql(self, _query: str, _variables: dict | None = None):
                    return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
                def __init__(self, comp_html: str):
                    super().__init__(REPO_ROOT)
                    self._comp_html = comp_html
                    self.seen: list[str] = []

                def request(self, endpoint: str):
                    self.seen.append(endpoint)
                    path, _, _ = endpoint.partition("?")
                    if path == "repos/laqieer/fireemblem8-expansion/issues/341":
                        return {"number": 341, "state": "closed", "state_reason": "completed"}
                    if path == "repos/laqieer/fireemblem8-expansion/issues/341/timeline":
                        return []
                    if path == "repos/laqieer/fireemblem8-expansion/issues/555":
                        return {
                            "number": 555,
                            "state": "closed",
                            "pull_request": {
                                "url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/pulls/555"
                            },
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/issues/comments/123456789":
                        return {
                            "id": 123456789,
                            "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/341",
                            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                            "user": {"login": "laqieer"},
                            "body": GradoM13PublishTests._format_completion_comment(
                                commit=master_sha, manual_criterion="physical_gba_hardware"
                            ),
                            "created_at": "2026-06-01T00:15:00Z",
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/issues/341/comments":
                        return [
                            {
                                "id": 123456700,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700",
                                "user": {"login": "github-actions[bot]"},
                                "body": GradoM13PublishTests._format_activation_comment(
                                    commit=master_sha, manual_criterion="physical_gba_hardware"
                                ),
                                "created_at": "2026-06-01T00:05:00Z",
                            },
                            {
                                "id": 123456789,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha, manual_criterion="physical_gba_hardware"
                                ),
                                "created_at": "2026-06-01T00:15:00Z",
                            },
                        ]
                    if path == "repos/laqieer/fireemblem8-expansion/issues/comments/987654321":
                        return {
                            "id": 987654321,
                            "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/555",
                            "html_url": self._comp_html,
                            "user": {"login": "laqieer"},
                            "body": GradoM13PublishTests._format_completion_comment(
                                commit=master_sha,
                                manual_criterion="human_visual_audio_ux",
                                outcome="accepted",
                                actual_result="Initial visual/audio check accepted.",
                            ),
                            "created_at": "2026-06-01T00:20:00Z",
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/issues/555/comments":
                        return [
                            {
                                "id": 987654300,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654300",
                                "user": {"login": "github-actions[bot]"},
                                "body": GradoM13PublishTests._format_activation_comment(
                                    commit=master_sha, manual_criterion="human_visual_audio_ux"
                                ),
                                "created_at": "2026-06-01T00:06:00Z",
                            },
                            {
                                "id": 987654321,
                                "html_url": self._comp_html,
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha,
                                    manual_criterion="human_visual_audio_ux",
                                    outcome="accepted",
                                    actual_result="Initial visual/audio check accepted.",
                                ),
                                "created_at": "2026-06-01T00:20:00Z",
                            },
                        ]
                    if path == "repos/laqieer/fireemblem8-expansion/pulls/555":
                        return {
                            "number": 555,
                            "state": "closed",
                            "merged": True,
                            "head": {"sha": master_sha},
                            "merge_commit_sha": master_sha,
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/pulls/555/reviews":
                        return []
                    if path == "repos/laqieer/fireemblem8-expansion/pulls/555/comments":
                        return [
                            {
                                "id": 987654900,
                                "pull_request_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/pulls/555",
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#discussion_r987654900",
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha,
                                    outcome="rejected",
                                    actual_result="Inline review found CJK portrait palette flicker on CH-04.",
                                    evidence_url=None,
                                ),
                                "created_at": "2026-06-01T00:35:00Z",
                            }
                        ]
                    raise AssertionError(f"unexpected endpoint: {endpoint}")

            mixed_api = _MixedPRStreamGitHub(ux_html_url)
            mixed_obs = self.verifier._observe_manual_criteria(
                mixed_api,
                "laqieer/fireemblem8-expansion",
                post_mixed["manual_testing_boundary"],
            )
            self.assertTrue(
                any(ep.startswith("repos/laqieer/fireemblem8-expansion/issues/555/comments") for ep in mixed_api.seen),
                ux_url_kind,
            )
            self.assertTrue(
                any(ep.startswith("repos/laqieer/fireemblem8-expansion/pulls/555/comments") for ep in mixed_api.seen),
                ux_url_kind,
            )
            if expect_issue_meta_lookup:
                self.assertIn("repos/laqieer/fireemblem8-expansion/issues/555", mixed_api.seen, ux_url_kind)

            res_mixed_rej = self.verifier.validate_m13_completion_evidence(
                post_mixed,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": mixed_obs}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
            )
            self.assertEqual(res_mixed_rej["status"], "pending_manual_handoff", ux_url_kind)
            self.assertFalse(res_mixed_rej["publish_ready_for_closure"], ux_url_kind)
            self.assertFalse(res_mixed_rej["manual_handoff_verified"], ux_url_kind)
            self.assertTrue(
                any("987654900" in b and "rejected" in b for b in res_mixed_rej["manual_handoff"]["blockers"]),
                ux_url_kind,
            )

        # 11n. Same-second tie across distinct comment ID spaces (#issuecomment-987654321 accepted vs
        # #discussion_r1000 rejected with smaller numeric ID at identical timestamp) MUST fail closed!
        def _same_second_cross_stream_rej(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["human_visual_audio_ux"]["issue_comments"].append(
                {
                    "id": 1000,
                    "kind": "pull_review_comment",
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#discussion_r1000",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 555,
                    "author": "laqieer",
                    "body": self._format_completion_comment(
                        commit=sha,
                        outcome="rejected",
                        actual_result="Same-second review rejection in pull_review_comment stream.",
                        evidence_url=None,
                    ),
                    "created_at": "2026-06-01T00:20:00Z",
                }
            )
            return mut

        res_tie_rej = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _same_second_cross_stream_rej}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
        )
        self.assertEqual(res_tie_rej["status"], "pending_manual_handoff")
        self.assertFalse(res_tie_rej["publish_ready_for_closure"])
        self.assertFalse(res_tie_rej["manual_handoff_verified"])

        # 11o. Finding 4957058485 negative & positive controls:
        # Timeline activation A -> acceptance B -> renewed activation C (different artifact bytes
        # on the SAME (case_id, commit)) MUST reject B in BOTH auto-discovery AND explicit
        # activation_comment_url=A paths!
        renewed_act_c = {
            "id": 123456850,
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456850",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                positive_artifact_path="build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8-rebuilt.gba",
                positive_artifact_sha256="99887766554433221100aabbccddeeff99887766554433221100aabbccddeeff",
                control_artifact_path="build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8-rebuilt.gba",
                control_artifact_sha256="00112233445566778899ffeeddccbbaa00112233445566778899ffeeddccbbaa",
            ),
            "created_at": "2026-06-01T00:25:00Z",
        }

        def _act_a_acc_b_renewed_c_auto(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["issue_comments"].append(copy.deepcopy(renewed_act_c))
            return mut

        res_renewed_auto = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _act_a_acc_b_renewed_c_auto}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
        )
        self.assertEqual(res_renewed_auto["status"], "pending_manual_handoff")
        self.assertFalse(res_renewed_auto["publish_ready_for_closure"])
        self.assertFalse(res_renewed_auto["manual_handoff_verified"])
        self.assertTrue(
            any("superseded_activation" in b and "123456850" in b for b in res_renewed_auto["manual_handoff"]["blockers"])
        )

        # Explicit activation_comment_url=A with renewed activation C on timeline MUST also reject!
        def _act_a_acc_b_renewed_c_explicit(manual_obs: dict, _sha: str) -> dict:
            mut = _act_a_acc_b_renewed_c_auto(manual_obs, _sha)
            mut["physical_gba_hardware"]["activation_comment"] = copy.deepcopy(
                mut["physical_gba_hardware"]["issue_comments"][0]
            )
            return mut

        res_renewed_explicit = self.verifier.validate_m13_completion_evidence(
            post_explicit_act,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _act_a_acc_b_renewed_c_explicit}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
        )
        self.assertEqual(res_renewed_explicit["status"], "pending_manual_handoff")
        self.assertFalse(res_renewed_explicit["publish_ready_for_closure"])
        self.assertFalse(res_renewed_explicit["manual_handoff_verified"])
        self.assertTrue(
            any("superseded_activation" in b and "123456850" in b for b in res_renewed_explicit["manual_handoff"]["blockers"])
        )

        # Positive control after renewed activation C: fresh acceptance D (strictly after C) passes
        # with auto-discovery and with explicit activation_comment_url=C, while explicit A STILL fails!
        fresh_acc_d = {
            "id": 123456890,
            "url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456890",
            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456890",
            "repo": "laqieer/fireemblem8-expansion",
            "target_number": 341,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Retested renewed artifact bytes on GBA SP + flashcart; SRAM persistence verified.",
            ),
            "created_at": "2026-06-01T00:35:00Z",
        }
        post_retest_d = self._valid_post_merge_evidence()
        post_retest_d["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = fresh_acc_d["url"]

        def _act_a_acc_b_renewed_c_acc_d(manual_obs: dict, _sha: str) -> dict:
            mut = _act_a_acc_b_renewed_c_auto(manual_obs, _sha)
            mut["physical_gba_hardware"]["completion_comment"] = copy.deepcopy(fresh_acc_d)
            mut["physical_gba_hardware"]["issue_comments"].append(copy.deepcopy(fresh_acc_d))
            mut["human_visual_audio_ux"]["issue_comments"][0]["body"] = self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                positive_artifact_path="build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8-rebuilt.gba",
                positive_artifact_sha256="99887766554433221100aabbccddeeff99887766554433221100aabbccddeeff",
                control_artifact_path="build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8-rebuilt.gba",
                control_artifact_sha256="00112233445566778899ffeeddccbbaa00112233445566778899ffeeddccbbaa",
            )
            mut["originating_issue"]["issue_comments"][2]["body"] = copy.deepcopy(
                mut["human_visual_audio_ux"]["issue_comments"][0]["body"]
            )
            mut["originating_issue"]["issue_comments"] = [
                *copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"]),
                *copy.deepcopy(mut["originating_issue"]["issue_comments"][2:]),
            ]
            return mut

        res_retest_auto = self.verifier.validate_m13_completion_evidence(
            post_retest_d,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _act_a_acc_b_renewed_c_acc_d}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256="99887766554433221100aabbccddeeff99887766554433221100aabbccddeeff",
        )
        self.assertEqual(res_retest_auto["status"], "complete", res_retest_auto)
        self.assertEqual(
            res_retest_auto["manual_handoff"]["criteria"]["physical_gba_hardware"]["observed_activation_comment_id"],
            123456850,
        )

        # Even with fresh acceptance D, pinning superseded activation A explicitly MUST STILL reject!
        post_retest_d_stale_a = copy.deepcopy(post_retest_d)
        post_retest_d_stale_a["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["activation_comment_url"] = (
            "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700"
        )

        def _retest_d_explicit_a(manual_obs: dict, _sha: str) -> dict:
            mut = _act_a_acc_b_renewed_c_acc_d(manual_obs, _sha)
            mut["physical_gba_hardware"]["activation_comment"] = copy.deepcopy(
                mut["physical_gba_hardware"]["issue_comments"][0]
            )
            return mut

        res_d_stale_a = self.verifier.validate_m13_completion_evidence(
            post_retest_d_stale_a,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _retest_d_explicit_a}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256="99887766554433221100aabbccddeeff99887766554433221100aabbccddeeff",
        )
        self.assertEqual(res_d_stale_a["status"], "pending_manual_handoff")
        self.assertTrue(any("superseded_activation" in b for b in res_d_stale_a["manual_handoff"]["blockers"]))

        # 11p. Finding 4957058517 negative & positive controls (`open_pr_head_validation`):
        # For BOTH direct `/pull/555` URLs AND `/issues/555` PR aliases, when live PR #555 is
        # `state == "open"` and its current head has advanced to H2 != H, reject as stale
        # (`open_pr_head_changed`)! When `state == "open"` and `head.sha == H` (or `state == "closed"`
        # merged), allow normal timeline verification!
        advanced_head_h2 = "fedcba9876543210fedcba9876543210fedcba98"
        for pr_url_kind, ux_url, ux_html_url, pr_state, pr_head_sha, pr_merged, expect_complete in (
            (
                "open_pull_url_head_changed",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "open",
                advanced_head_h2,
                False,
                False,
            ),
            (
                "open_issues_alias_head_changed",
                "https://github.com/laqieer/fireemblem8-expansion/issues/555#issuecomment-987654321",
                "https://github.com/laqieer/fireemblem8-expansion/issues/555#issuecomment-987654321",
                "open",
                advanced_head_h2,
                False,
                False,
            ),
            (
                "open_pull_url_head_matches",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "open",
                master_sha,
                False,
                True,
            ),
            (
                "closed_merged_pr_head_differs_from_merge_commit",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                "closed",
                advanced_head_h2,
                True,
                True,
            ),
        ):
            post_pr_head = self._valid_post_merge_evidence()
            post_pr_head["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = ux_url

            class _OpenPRHeadGitHub(_HtmlFixtureGitHub):
                def graphql(self, _query: str, _variables: dict | None = None):
                    return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
                def __init__(self, comp_html: str, state: str, head_sha: str, merged: bool):
                    super().__init__(REPO_ROOT)
                    self._comp_html = comp_html
                    self._state = state
                    self._head_sha = head_sha
                    self._merged = merged
                    self.seen: list[str] = []

                def request(self, endpoint: str):
                    self.seen.append(endpoint)
                    path, _, _ = endpoint.partition("?")
                    if path == "repos/laqieer/fireemblem8-expansion/issues/341":
                        return {"number": 341, "state": "closed", "state_reason": "completed"}
                    if path == "repos/laqieer/fireemblem8-expansion/issues/341/timeline":
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": 555,
                                        "title": "Deliver M13 (#341)",
                                        "body": "Closes #341.",
                                        "repository_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion",
                                        "pull_request": {
                                            "url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/pulls/555",
                                        },
                                    }
                                },
                            }
                        ]
                    if path == "repos/laqieer/fireemblem8-expansion/issues/555":
                        return {
                            "number": 555,
                            "state": self._state,
                            "pull_request": {
                                "url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/pulls/555"
                            },
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/pulls/555":
                        return {
                            "number": 555,
                            "state": self._state,
                            "merged": self._merged,
                            "head": {"sha": self._head_sha},
                            "merge_commit_sha": master_sha if self._merged else None,
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/issues/comments/123456789":
                        return {
                            "id": 123456789,
                            "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/341",
                            "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                            "user": {"login": "laqieer"},
                            "body": GradoM13PublishTests._format_completion_comment(
                                commit=master_sha, manual_criterion="physical_gba_hardware"
                            ),
                            "created_at": "2026-06-01T00:15:00Z",
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/issues/341/comments":
                        return [
                            {
                                "id": 123456700,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700",
                                "user": {"login": "github-actions[bot]"},
                                "body": GradoM13PublishTests._format_activation_comment(
                                    commit=master_sha, manual_criterion="physical_gba_hardware"
                                ),
                                "created_at": "2026-06-01T00:05:00Z",
                            },
                            {
                                "id": 123456789,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha, manual_criterion="physical_gba_hardware"
                                ),
                                "created_at": "2026-06-01T00:15:00Z",
                            },
                            {
                                "id": 123456701,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456701",
                                "user": {"login": "github-actions[bot]"},
                                "body": GradoM13PublishTests._format_activation_comment(
                                    commit=master_sha, manual_criterion="human_visual_audio_ux"
                                ),
                                "created_at": "2026-06-01T00:06:00Z",
                            },
                            {
                                "id": 123456790,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456790",
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha, manual_criterion="human_visual_audio_ux"
                                ),
                                "created_at": "2026-06-01T00:16:00Z",
                            },
                        ]
                    if path == "repos/laqieer/fireemblem8-expansion/issues/comments/987654321":
                        return {
                            "id": 987654321,
                            "issue_url": "https://api.github.com/repos/laqieer/fireemblem8-expansion/issues/555",
                            "html_url": self._comp_html,
                            "user": {"login": "laqieer"},
                            "body": GradoM13PublishTests._format_completion_comment(
                                commit=master_sha,
                                manual_criterion="human_visual_audio_ux",
                                outcome="accepted",
                                actual_result="Reviewed visual/audio/UX on candidate PR.",
                            ),
                            "created_at": "2026-06-01T00:20:00Z",
                        }
                    if path == "repos/laqieer/fireemblem8-expansion/issues/555/comments":
                        return [
                            {
                                "id": 987654299,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654299",
                                "user": {"login": "github-actions[bot]"},
                                "body": GradoM13PublishTests._format_activation_comment(
                                    commit=master_sha, manual_criterion="physical_gba_hardware"
                                ),
                                "created_at": "2026-06-01T00:05:00Z",
                            },
                            {
                                "id": 987654320,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654320",
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha,
                                    manual_criterion="physical_gba_hardware",
                                    outcome="accepted",
                                    actual_result="Verified GBA SP hardware boot on candidate PR.",
                                ),
                                "created_at": "2026-06-01T00:19:00Z",
                            },
                            {
                                "id": 987654300,
                                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654300",
                                "user": {"login": "github-actions[bot]"},
                                "body": GradoM13PublishTests._format_activation_comment(
                                    commit=master_sha, manual_criterion="human_visual_audio_ux"
                                ),
                                "created_at": "2026-06-01T00:06:00Z",
                            },
                            {
                                "id": 987654321,
                                "html_url": self._comp_html,
                                "user": {"login": "laqieer"},
                                "body": GradoM13PublishTests._format_completion_comment(
                                    commit=master_sha,
                                    manual_criterion="human_visual_audio_ux",
                                    outcome="accepted",
                                    actual_result="Reviewed visual/audio/UX on candidate PR.",
                                ),
                                "created_at": "2026-06-01T00:20:00Z",
                            },
                        ]
                    if path == "repos/laqieer/fireemblem8-expansion/pulls/555/comments":
                        return []
                    if path == "repos/laqieer/fireemblem8-expansion/pulls/555/reviews":
                        return []
                    raise AssertionError(f"unexpected endpoint: {endpoint}")

            pr_head_api = _OpenPRHeadGitHub(ux_html_url, pr_state, pr_head_sha, pr_merged)
            pr_head_obs = self.verifier._observe_manual_criteria(
                pr_head_api,
                "laqieer/fireemblem8-expansion",
                post_pr_head["manual_testing_boundary"],
            )
            self.assertIn("repos/laqieer/fireemblem8-expansion/pulls/555", pr_head_api.seen, pr_url_kind)
            res_pr_head = self.verifier.validate_m13_completion_evidence(
                post_pr_head,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": pr_head_obs}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
            )
            if expect_complete:
                self.assertEqual(res_pr_head["status"], "complete", (pr_url_kind, res_pr_head))
                self.assertTrue(res_pr_head["manual_handoff_verified"], pr_url_kind)
            else:
                self.assertEqual(res_pr_head["status"], "pending_manual_handoff", pr_url_kind)
                self.assertFalse(res_pr_head["publish_ready_for_closure"], pr_url_kind)
                self.assertFalse(res_pr_head["manual_handoff_verified"], pr_url_kind)
                self.assertTrue(
                    any("open_pr_head_changed" in b for b in res_pr_head["manual_handoff"]["blockers"]),
                    (pr_url_kind, res_pr_head["manual_handoff"]["blockers"]),
                )

    def test_negative_control_12_authoritative_all_registered_worktree_reconciliation(self) -> None:
        # 12a. Evidence JSON listing ONLY the coordinator while another registered worktree exists
        # MUST be rejected in authoritative mode!
        post_only_coord = self._valid_post_merge_evidence()
        post_only_coord["worktree_cleanup"] = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                }
            ],
        }
        two_retained_obs = self._passing_worktree_observation(
            [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                },
                {
                    "path": "/workspace/unlisted-other-worktree",
                    "decision": "retained",
                    "reasons": ["dirty tracked or untracked work"],
                    "allocated_bytes": None,
                },
            ]
        )
        res_missing = self.verifier.validate_m13_completion_evidence(
            post_only_coord,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"worktree_cleanup_observation": two_retained_obs}
            ),
        )
        self.assertEqual(res_missing["status"], "pending_worktree_cleanup")
        self.assertFalse(res_missing["publish_ready_for_closure"])
        self.assertFalse(res_missing["worktree_cleanup_complete"])
        self.assertEqual(
            res_missing["worktree_cleanup_reconciliation"]["missing_from_report"],
            ["/workspace/unlisted-other-worktree"],
        )

        # 12b. Live registered worktree freshly assessed as 'eligible' blocks authoritative
        # completion EVEN IF omitted from the evidence JSON!
        live_eligible_obs = {
            "registered_worktrees": ["/workspace/coordinator", "/workspace/unapplied-completed-m12"],
            "coordinator_path": "/workspace/coordinator",
            "preserved_paths": ["/workspace/coordinator"],
            "live_plan": {
                "mode": "dry-run",
                "repository": "laqieer/fireemblem8-expansion",
                "results": [
                    {
                        "path": "/workspace/coordinator",
                        "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": "/workspace/unapplied-completed-m12",
                        "decision": "eligible",
                        "reasons": [],
                        "allocated_bytes": 524288,
                    },
                ],
            },
            "error": None,
        }
        res_live_elig = self.verifier.validate_m13_completion_evidence(
            post_only_coord,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"worktree_cleanup_observation": live_eligible_obs}
            ),
        )
        self.assertEqual(res_live_elig["status"], "pending_worktree_cleanup")
        self.assertFalse(res_live_elig["publish_ready_for_closure"])
        self.assertFalse(res_live_elig["worktree_cleanup_complete"])
        self.assertIn("/workspace/unapplied-completed-m12", res_live_elig["unapplied_eligible_worktrees"])
        self.assertIn(
            "/workspace/unapplied-completed-m12",
            res_live_elig["worktree_cleanup_reconciliation"]["live_eligible_worktrees"],
        )

        # 12c. Worktree claimed 'removed' in evidence JSON that is STILL registered in Git fails!
        post_false_removed = self._valid_post_merge_evidence()
        post_false_removed["worktree_cleanup"] = {
            "mode": "apply",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                },
                {
                    "path": "/workspace/completed-m12",
                    "decision": "removed",
                    "reasons": [],
                    "allocated_bytes": 409600,
                },
            ],
        }
        still_reg_obs = self._passing_worktree_observation(
            [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                },
                {
                    "path": "/workspace/completed-m12",
                    "decision": "retained",
                    "reasons": ["explicitly preserved active workspace"],
                    "allocated_bytes": None,
                },
            ]
        )
        res_still_reg = self.verifier.validate_m13_completion_evidence(
            post_false_removed,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"worktree_cleanup_observation": still_reg_obs}
            ),
        )
        self.assertEqual(res_still_reg["status"], "pending_worktree_cleanup")
        self.assertFalse(res_still_reg["publish_ready_for_closure"])
        self.assertFalse(res_still_reg["worktree_cleanup_complete"])
        self.assertEqual(
            res_still_reg["worktree_cleanup_reconciliation"]["still_registered_removed_worktrees"],
            ["/workspace/completed-m12"],
        )

        # 12e. Finding 5: Fabricated unregistered 'removed' row with invented allocated_bytes
        # MUST NEVER pass authoritative reconciliation without a live worktree_cleanup --apply observation!
        post_fabricated_removed = self._valid_post_merge_evidence()
        post_fabricated_removed["worktree_cleanup"] = {
            "mode": "apply",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["current, source, repository, home, or ancestor path is protected"],
                    "allocated_bytes": None,
                },
                {
                    "path": "/workspace/never-existed-m99",
                    "decision": "removed",
                    "reasons": [],
                    "allocated_bytes": 999999,
                },
            ],
        }
        res_fab_rem = self.verifier.validate_m13_completion_evidence(
            post_fabricated_removed,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(),
        )
        self.assertEqual(res_fab_rem["status"], "pending_worktree_cleanup")
        self.assertFalse(res_fab_rem["publish_ready_for_closure"])
        self.assertFalse(res_fab_rem["worktree_cleanup_complete"])
        self.assertEqual(
            res_fab_rem["worktree_cleanup_reconciliation"]["unverified_historical_removals"],
            ["/workspace/never-existed-m99"],
        )

        # 12f. Finding 5: Even when a live observed_apply_report exists, tampering with allocated_bytes
        # on the submitted 'removed' row is rejected as unverified_historical_removal!
        obs_with_real_apply = self._passing_worktree_observation()
        obs_with_real_apply["observed_apply_report"] = {
            "mode": "apply",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/never-existed-m99",
                    "decision": "removed",
                    "reasons": [],
                    "allocated_bytes": 4096,
                }
            ],
        }
        res_tampered_alloc = self.verifier.validate_m13_completion_evidence(
            post_fabricated_removed,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"worktree_cleanup_observation": obs_with_real_apply}
            ),
        )
        self.assertEqual(res_tampered_alloc["status"], "pending_worktree_cleanup")
        self.assertFalse(res_tampered_alloc["worktree_cleanup_complete"])
        self.assertEqual(
            res_tampered_alloc["worktree_cleanup_reconciliation"]["unverified_historical_removals"],
            ["/workspace/never-existed-m99"],
        )

        # 12d. End-to-end REAL disposable Git repo test via observe_m13_authoritative_delivery:
        # proves real `git worktree list --porcelain` + real `worktree_cleanup` across ALL
        # registered worktrees blocks on (i) an unlisted live eligible worktree and (ii) an
        # unlisted retained worktree, then passes once eligible is removed via REAL
        # `worktree_cleanup.cleanup(..., apply=True)` and bound to its observed apply report!
        if not (sys.platform == "linux" and pathlib.Path("/proc/self/mountinfo").is_file()):
            return

        with tempfile.TemporaryDirectory(prefix="grado-m13-allwt-", dir=self.build_dir) as td_str:
            sandbox = pathlib.Path(td_str).resolve()
            root = sandbox / "repo"
            wt_completed = sandbox / "wt-completed"
            wt_active = sandbox / "wt-active"
            root.mkdir()

            def _git(cwd: pathlib.Path, *args: str) -> str:
                env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
                env.update(
                    GIT_CONFIG_NOSYSTEM="1",
                    GIT_CONFIG_GLOBAL=os.devnull,
                    GIT_TERMINAL_PROMPT="0",
                )
                cp = subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return cp.stdout.strip()

            _git(root, "init", "-q", "-b", "master")
            _git(root, "config", "user.email", "m13-allwt@example.invalid")
            _git(root, "config", "user.name", "M13 AllWT")
            _git(root, "config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("base\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "base")

            _git(root, "worktree", "add", "-qb", "completed-topic", str(wt_completed))
            (wt_completed / "README.txt").write_text("done\n", encoding="utf-8")
            _git(wt_completed, "commit", "-qam", "completed work")
            head_sha = _git(wt_completed, "rev-parse", "HEAD")
            _git(root, "merge", "-q", "--no-ff", "completed-topic", "-m", "merge completed")
            merge_sha = _git(root, "rev-parse", "HEAD")

            _git(root, "worktree", "add", "-qb", "active-topic", str(wt_active))

            repo_name = "laqieer/fireemblem8-expansion"
            _git(root, "remote", "add", "origin", f"https://github.com/{repo_name}.git")
            _git(root, "update-ref", "refs/remotes/origin/master", merge_sha)
            published_rel = self._passing_published_release(merge_sha, omit_resolved_tag_commit=True)
            published_tag = published_rel["tag_name"]

            class _AllWtGitHub(_DeterministicWorktreeGitHub):
                def __init__(self, r: pathlib.Path):
                    super().__init__(r, repo_name, head_sha, merge_sha, branch="completed-topic")
                    self._hw_act = {
                        "id": 123456700,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            case_id="TC-GRADO-M13-001", commit=merge_sha, manual_criterion="physical_gba_hardware"
                        ),
                        "created_at": "2026-06-01T00:05:00Z",
                    }
                    self._hw_comp = {
                        "id": 123456789,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            case_id="TC-GRADO-M13-001", commit=merge_sha, manual_criterion="physical_gba_hardware"
                        ),
                        "created_at": "2026-06-01T00:10:00Z",
                    }
                    self._ux_act = {
                        "id": 987654300,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
                        "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654300",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            case_id="TC-GRADO-M13-001", commit=merge_sha, manual_criterion="human_visual_audio_ux"
                        ),
                        "created_at": "2026-06-01T00:06:00Z",
                    }
                    self._ux_comp = {
                        "id": 987654321,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
                        "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654321",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=merge_sha,
                            manual_criterion="human_visual_audio_ux",
                            actual_result="Reviewed trilingual portraits, CJK boxes, BGM, and pacing.",
                        ),
                        "created_at": "2026-06-01T00:12:00Z",
                    }
                    self._ux_orig_act = {
                        "id": 123456701,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456701",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            case_id="TC-GRADO-M13-001", commit=merge_sha, manual_criterion="human_visual_audio_ux"
                        ),
                        "created_at": "2026-06-01T00:06:00Z",
                    }
                    self._ux_orig_comp = {
                        "id": 123456790,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456790",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=merge_sha,
                            manual_criterion="human_visual_audio_ux",
                            actual_result="Reviewed trilingual portraits, CJK boxes, BGM, and pacing on #341.",
                        ),
                        "created_at": "2026-06-01T00:12:00Z",
                    }

                def request(self, endpoint: str):
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/issues/comments/123456789":
                        return copy.deepcopy(self._hw_comp)
                    if path == f"repos/{repo_name}/issues/comments/987654321":
                        return copy.deepcopy(self._ux_comp)
                    if path == f"repos/{repo_name}/issues/341/comments":
                        return [
                            copy.deepcopy(self._hw_act),
                            copy.deepcopy(self._hw_comp),
                            copy.deepcopy(self._ux_orig_act),
                            copy.deepcopy(self._ux_orig_comp),
                        ]
                    if path == f"repos/{repo_name}/issues/555/comments":
                        return [copy.deepcopy(self._ux_act), copy.deepcopy(self._ux_comp)]
                    if path == f"repos/{repo_name}/pulls/555/comments":
                        return []
                    if path == f"repos/{repo_name}/pulls/555/reviews":
                        return []
                    if path == f"repos/{repo_name}/pulls/555":
                        return {
                            "number": 555,
                            "state": "closed",
                            "merged": True,
                            "head": {"sha": head_sha},
                            "base": {"ref": "master"},
                            "merge_commit_sha": merge_sha,
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    if path == f"repos/{repo_name}/releases":
                        return [copy.deepcopy(published_rel)]
                    if path == f"repos/{repo_name}/git/ref/tags/{published_tag}":
                        return {
                            "ref": f"refs/tags/{published_tag}",
                            "object": {"type": "commit", "sha": merge_sha},
                        }
                    design_pr_prefix = f"repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/"
                    if path.startswith(design_pr_prefix) and path.removeprefix(design_pr_prefix).isdigit():
                        pr_num = int(path.removeprefix(design_pr_prefix))
                        return {
                            "number": pr_num,
                            "state": "closed",
                            "merged": True,
                            "base": {"ref": "main"},
                            "merge_commit_sha": "11223344556677889900aabbccddeeff00112233",
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    impl_pr_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(impl_pr_prefix) and (path.endswith("/comments") or path.endswith("/reviews")):
                        return []
                    if path.startswith(impl_pr_prefix) and path.removeprefix(impl_pr_prefix).isdigit():
                        pr_num = int(path.removeprefix(impl_pr_prefix))
                        if pr_num != 101:
                            return {
                                "number": pr_num,
                                "state": "closed",
                                "merged": True,
                                "head": {"sha": head_sha},
                                "base": {"ref": "master"},
                                "merge_commit_sha": merge_sha,
                                "merged_at": "2026-06-01T00:00:00Z",
                            }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/comments"):
                        return []
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if num >= 1000:
                            return []
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                {
                                    "event": "cross-referenced",
                                    "source": {
                                        "issue": {
                                            "number": d_pr,
                                            "title": f"Design manuscript for #{num}",
                                            "body": f"Closes {repo_name}#{num}",
                                            "repository_url": f"https://api.github.com/repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}",
                                            "pull_request": {
                                                "url": f"https://api.github.com/repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/{d_pr}",
                                                "merged_at": "2026-06-01T00:00:00Z",
                                            },
                                        }
                                    },
                                }
                            ]
                        i_pr = 1000 + num
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": i_pr,
                                        "title": f"Deliver #{num}",
                                        "body": f"Closes #{num}",
                                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                                        "pull_request": {
                                            "url": f"https://api.github.com/repos/{repo_name}/pulls/{i_pr}",
                                            "merged_at": "2026-06-01T00:00:00Z",
                                        },
                                    }
                                },
                            }
                        ]
                    if path.startswith(prefix) and path.removeprefix(prefix).isdigit():
                        num = int(path.removeprefix(prefix))
                        return {"number": num, "state": "closed", "state_reason": "completed"}
                    return super().request(endpoint)

            api = _AllWtGitHub(root)
            orig_iterdir = pathlib.Path.iterdir

            def _owned_procs(path_obj: pathlib.Path):
                if path_obj == pathlib.Path("/proc"):
                    return iter([path_obj / str(os.getpid())])
                return orig_iterdir(path_obj)

            real_run = subprocess.run

            def _fake_run(cmd, **kwargs):
                if cmd == ["make", "--no-print-directory", "remote-completion-check"]:
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout=f"Remote completion gate passed: {merge_sha} ({repo_name})\n",
                        stderr="",
                    )
                return real_run(cmd, **kwargs)

            ev_coord_only = self._valid_post_merge_evidence(master_commit=merge_sha, master_build_run_id=202)
            ev_coord_only["worktree_cleanup"] = {
                "mode": "dry-run",
                "repository": repo_name,
                "results": [
                    {
                        "path": str(root),
                        "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    }
                ],
            }

            with patch.object(pathlib.Path, "iterdir", _owned_procs), patch.object(
                self.verifier.subprocess, "run", side_effect=_fake_run
            ):
                obs_before = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    manual_testing_boundary=ev_coord_only["manual_testing_boundary"],
                    preserve_worktree_paths=[root, wt_active],
                    github_adapter=api,
                )

            res_before = self.verifier.validate_m13_completion_evidence(
                ev_coord_only,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=lambda *_a, **_kw: obs_before,
            )
            self.assertEqual(res_before["status"], "pending_worktree_cleanup")
            self.assertFalse(res_before["publish_ready_for_closure"])
            self.assertFalse(res_before["worktree_cleanup_complete"])
            self.assertIn(str(wt_completed), res_before["unapplied_eligible_worktrees"])
            self.assertIn(str(wt_active), res_before["worktree_cleanup_reconciliation"]["missing_from_report"])

            # Now remove wt_completed using the REAL worktree_cleanup.py --apply helper and bind
            # the submitted 'removed' row to the helper's exact observed apply report!
            with patch.object(pathlib.Path, "iterdir", _owned_procs):
                repo_obj = wc.Repository(root, [root, wt_active])
                live_apply_report = wc.cleanup(repo_obj, api, targets=[str(wt_completed)], apply=True)
            removed_row = next(r for r in live_apply_report["results"] if r["path"] == str(wt_completed))
            self.assertEqual(removed_row["decision"], "removed")
            self.assertIsInstance(removed_row["allocated_bytes"], int)
            self.assertGreater(removed_row["allocated_bytes"], 0)

            ev_reconciled = self._valid_post_merge_evidence(master_commit=merge_sha, master_build_run_id=202)
            ev_reconciled["worktree_cleanup"] = {
                "mode": "apply",
                "repository": repo_name,
                "results": [
                    {
                        "path": str(root),
                        "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_active),
                        "decision": "retained",
                        "reasons": ["explicitly preserved active workspace"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_completed),
                        "decision": "removed",
                        "reasons": [],
                        "allocated_bytes": removed_row["allocated_bytes"],
                    },
                ],
            }

            # Without passing observed_worktree_apply_report, the 'removed' claim stays unverified!
            with patch.object(pathlib.Path, "iterdir", _owned_procs), patch.object(
                self.verifier.subprocess, "run", side_effect=_fake_run
            ):
                obs_unverified = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    manual_testing_boundary=ev_reconciled["manual_testing_boundary"],
                    preserve_worktree_paths=[root, wt_active],
                    github_adapter=api,
                )
            res_unverified = self.verifier.validate_m13_completion_evidence(
                ev_reconciled,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=lambda *_a, **_kw: obs_unverified,
            )
            self.assertEqual(res_unverified["status"], "pending_worktree_cleanup")
            self.assertEqual(
                res_unverified["worktree_cleanup_reconciliation"]["unverified_historical_removals"],
                [str(wt_completed)],
            )

            # With the REAL live worktree_cleanup --apply observation bound, completion succeeds!
            with patch.object(pathlib.Path, "iterdir", _owned_procs), patch.object(
                self.verifier.subprocess, "run", side_effect=_fake_run
            ):
                obs_after = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    manual_testing_boundary=ev_reconciled["manual_testing_boundary"],
                    preserve_worktree_paths=[root, wt_active],
                    observed_worktree_apply_report=live_apply_report,
                    github_adapter=api,
                )

            # Standalone validate_m13_completion_evidence (no audited package identities) confirms
            # worktree cleanup, manual handoff, and delivery passed while staying evidence-only.
            res_after_standalone = self.verifier.validate_m13_completion_evidence(
                ev_reconciled,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=lambda *_a, **_kw: obs_after,
            )
            self.assertEqual(res_after_standalone["status"], "authoritative_evidence_only", res_after_standalone)
            self.assertFalse(res_after_standalone["publish_ready_for_closure"])
            self.assertFalse(res_after_standalone["release_qualified"])
            self.assertFalse(res_after_standalone["published_artifact_verified"])
            self.assertTrue(res_after_standalone["worktree_cleanup_complete"])
            self.assertFalse(res_after_standalone["manual_handoff_verified"])
            self.assertTrue(res_after_standalone["manual_handoff"]["timeline_verified"])
            self.assertFalse(res_after_standalone["manual_handoff"]["target_artifact_bound"])
            self.assertTrue(res_after_standalone["authoritative_delivery"]["verified"])

            # With audited package identities + target ROM SHA-256 bound to the published release,
            # completion succeeds!
            exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(published_rel)
            res_after = self.verifier.validate_m13_completion_evidence(
                ev_reconciled,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=lambda *_a, **_kw: obs_after,
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
            )
            self.assertEqual(res_after["status"], "complete", res_after)
            self.assertTrue(res_after["publish_ready_for_closure"])
            self.assertTrue(res_after["release_qualified"])
            self.assertTrue(res_after["authoritatively_verified"])
            self.assertTrue(res_after["worktree_cleanup_complete"])
            self.assertTrue(res_after["manual_handoff_verified"])
            self.assertTrue(res_after["published_artifact_verified"])

    def test_m13_opt_in_apply_worktree_cleanup_target_cli_and_reconciliation(self) -> None:
        """Finding 4957058573: default check-all --verify-authoritative stays 100% read-only and
        rejects unverified caller 'removed' claims, whereas opt-in
        --apply-worktree-cleanup-target <path> (paired with --preserve and --verify-authoritative)
        executes the real worktree_cleanup --apply helper, binds its live observation into
        reconciliation, verifies real removal + allocated_bytes, and STILL rejects any extra
        caller-authored 'removed' row not in that live apply observation."""
        if not (sys.platform == "linux" and pathlib.Path("/proc/self/mountinfo").is_file()):
            return

        with tempfile.TemporaryDirectory(prefix="grado-m13-apply-flag-", dir=self.build_dir) as td_str:
            sandbox = pathlib.Path(td_str).resolve()
            root = sandbox / "repo"
            wt_completed = sandbox / "wt-completed"
            wt_active = sandbox / "wt-active"
            root.mkdir()

            def _git(cwd: pathlib.Path, *args: str) -> str:
                env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
                env.update(
                    GIT_CONFIG_NOSYSTEM="1",
                    GIT_CONFIG_GLOBAL=os.devnull,
                    GIT_TERMINAL_PROMPT="0",
                )
                cp = subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return cp.stdout.strip()

            _git(root, "init", "-q", "-b", "master")
            _git(root, "config", "user.email", "m13-apply@example.invalid")
            _git(root, "config", "user.name", "M13 Apply")
            _git(root, "config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("base\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "base")

            _git(root, "worktree", "add", "-qb", "completed-topic", str(wt_completed))
            (wt_completed / "README.txt").write_text("done\n", encoding="utf-8")
            _git(wt_completed, "commit", "-qam", "completed work")
            head_sha = _git(wt_completed, "rev-parse", "HEAD")
            _git(root, "merge", "-q", "--no-ff", "completed-topic", "-m", "merge completed")
            merge_sha = _git(root, "rev-parse", "HEAD")
            _git(root, "worktree", "add", "-qb", "active-topic", str(wt_active))

            repo_name = "laqieer/fireemblem8-expansion"
            _git(root, "remote", "add", "origin", f"https://github.com/{repo_name}.git")
            _git(root, "update-ref", "refs/remotes/origin/master", merge_sha)

            prod_base, prod_contract, prod_target = self._make_non_synthetic_base_and_target(merge_sha)
            prod_target_sha = patch_release.sha256(prod_target)
            prod_base_file = sandbox / "prod_fe8u.bin"
            prod_base_file.write_bytes(prod_base)
            prod_target_file = sandbox / "prod_target.gba"
            prod_target_file.write_bytes(prod_target)
            prod_pkg = sandbox / "prod-pkg"
            with patch.object(patch_release, "FE8U_REV0", prod_contract):
                self.m12.stage_m12_rc_package(
                    prod_base,
                    prod_target,
                    prod_pkg,
                    repo_root=REPO_ROOT,
                    contract=prod_contract,
                    base_mode="fe8u-rev0",
                    commit=merge_sha,
                )
            published_rel = self._passing_published_release(
                merge_sha, package_dir=prod_pkg, omit_resolved_tag_commit=True
            )
            published_tag = published_rel["tag_name"]

            class _ApplyFlagGitHub(_DeterministicWorktreeGitHub):
                def __init__(self, r: pathlib.Path):
                    super().__init__(r, repo_name, head_sha, merge_sha, branch="completed-topic")
                    self._hw_act = {
                        "id": 123456700,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            commit=merge_sha,
                            manual_criterion="physical_gba_hardware",
                            positive_artifact_sha256=prod_target_sha,
                        ),
                        "created_at": "2026-06-01T00:05:00Z",
                    }
                    self._hw_comp = {
                        "id": 123456789,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            commit=merge_sha, manual_criterion="physical_gba_hardware"
                        ),
                        "created_at": "2026-06-01T00:10:00Z",
                    }
                    self._ux_act = {
                        "id": 987654300,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
                        "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654300",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            commit=merge_sha,
                            manual_criterion="human_visual_audio_ux",
                            positive_artifact_sha256=prod_target_sha,
                        ),
                        "created_at": "2026-06-01T00:06:00Z",
                    }
                    self._ux_comp = {
                        "id": 987654321,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
                        "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654321",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            commit=merge_sha,
                            manual_criterion="human_visual_audio_ux",
                            actual_result="Reviewed trilingual portraits, CJK boxes, BGM, and pacing.",
                        ),
                        "created_at": "2026-06-01T00:12:00Z",
                    }
                    self._ux_orig_act = {
                        "id": 123456701,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456701",
                        "user": {"login": "github-actions[bot]"},
                        "body": GradoM13PublishTests._format_activation_comment(
                            commit=merge_sha,
                            manual_criterion="human_visual_audio_ux",
                            positive_artifact_sha256=prod_target_sha,
                        ),
                        "created_at": "2026-06-01T00:06:00Z",
                    }
                    self._ux_orig_comp = {
                        "id": 123456790,
                        "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                        "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456790",
                        "user": {"login": "laqieer"},
                        "body": GradoM13PublishTests._format_completion_comment(
                            commit=merge_sha,
                            manual_criterion="human_visual_audio_ux",
                            actual_result="Reviewed trilingual portraits, CJK boxes, BGM, and pacing on #341.",
                        ),
                        "created_at": "2026-06-01T00:12:00Z",
                    }

                def request(self, endpoint: str):
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/issues/comments/123456789":
                        return copy.deepcopy(self._hw_comp)
                    if path == f"repos/{repo_name}/issues/comments/987654321":
                        return copy.deepcopy(self._ux_comp)
                    if path == f"repos/{repo_name}/issues/341/comments":
                        return [
                            copy.deepcopy(self._hw_act),
                            copy.deepcopy(self._hw_comp),
                            copy.deepcopy(self._ux_orig_act),
                            copy.deepcopy(self._ux_orig_comp),
                        ]
                    if path == f"repos/{repo_name}/issues/555/comments":
                        return [copy.deepcopy(self._ux_act), copy.deepcopy(self._ux_comp)]
                    if path == f"repos/{repo_name}/pulls/555/comments":
                        return []
                    if path == f"repos/{repo_name}/pulls/555/reviews":
                        return []
                    if path == f"repos/{repo_name}/pulls/555":
                        return {
                            "number": 555,
                            "state": "closed",
                            "merged": True,
                            "head": {"sha": head_sha},
                            "base": {"ref": "master"},
                            "merge_commit_sha": merge_sha,
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    if path == f"repos/{repo_name}/releases":
                        return [copy.deepcopy(published_rel)]
                    if path == f"repos/{repo_name}/git/ref/tags/{published_tag}":
                        return {
                            "ref": f"refs/tags/{published_tag}",
                            "object": {"type": "commit", "sha": merge_sha},
                        }
                    design_pr_prefix = f"repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/"
                    if path.startswith(design_pr_prefix) and path.removeprefix(design_pr_prefix).isdigit():
                        pr_num = int(path.removeprefix(design_pr_prefix))
                        return {
                            "number": pr_num,
                            "state": "closed",
                            "merged": True,
                            "base": {"ref": "main"},
                            "merge_commit_sha": "11223344556677889900aabbccddeeff00112233",
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    impl_pr_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(impl_pr_prefix) and (path.endswith("/comments") or path.endswith("/reviews")):
                        return []
                    if path.startswith(impl_pr_prefix) and path.removeprefix(impl_pr_prefix).isdigit():
                        pr_num = int(path.removeprefix(impl_pr_prefix))
                        if pr_num != 101:
                            return {
                                "number": pr_num,
                                "state": "closed",
                                "merged": True,
                                "head": {"sha": head_sha},
                                "base": {"ref": "master"},
                                "merge_commit_sha": merge_sha,
                                "merged_at": "2026-06-01T00:00:00Z",
                            }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/comments"):
                        return []
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if num >= 1000:
                            return []
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                {
                                    "event": "cross-referenced",
                                    "source": {
                                        "issue": {
                                            "number": d_pr,
                                            "title": f"Design manuscript for #{num}",
                                            "body": f"Closes {repo_name}#{num}",
                                            "repository_url": f"https://api.github.com/repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}",
                                            "pull_request": {
                                                "url": f"https://api.github.com/repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/{d_pr}",
                                                "merged_at": "2026-06-01T00:00:00Z",
                                            },
                                        }
                                    },
                                }
                            ]
                        i_pr = 1000 + num
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": i_pr,
                                        "title": f"Deliver #{num}",
                                        "body": f"Closes #{num}",
                                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                                        "pull_request": {
                                            "url": f"https://api.github.com/repos/{repo_name}/pulls/{i_pr}",
                                            "merged_at": "2026-06-01T00:00:00Z",
                                        },
                                    }
                                },
                            }
                        ]
                    if path.startswith(prefix) and path.removeprefix(prefix).isdigit():
                        num = int(path.removeprefix(prefix))
                        return {"number": num, "state": "closed", "state_reason": "completed"}
                    return super().request(endpoint)

            api = _ApplyFlagGitHub(root)
            orig_iterdir = pathlib.Path.iterdir

            def _owned_procs(path_obj: pathlib.Path):
                if path_obj == pathlib.Path("/proc"):
                    return iter([path_obj / str(os.getpid())])
                return orig_iterdir(path_obj)

            real_run = subprocess.run

            def _fake_run(cmd, **kwargs):
                if cmd == ["make", "--no-print-directory", "remote-completion-check"]:
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout=f"Remote completion gate passed: {merge_sha} ({repo_name})\n",
                        stderr="",
                    )
                return real_run(cmd, **kwargs)

            # Observe real pre-removal allocated_bytes from read-only dry-run plan first
            with patch.object(pathlib.Path, "iterdir", _owned_procs):
                dry_plan = self.verifier.check_m13_worktree_cleanup_plan(
                    root, preserve=[root, wt_active], github_adapter=api, all_registered=True
                )
            elig_row = next(r for r in dry_plan["results"] if r["path"] == str(wt_completed))
            self.assertEqual(elig_row["decision"], "eligible")
            pre_removal_bytes = elig_row["allocated_bytes"]
            self.assertIsInstance(pre_removal_bytes, int)
            self.assertGreater(pre_removal_bytes, 0)

            ev_apply_truthful = self._valid_post_merge_evidence(
                master_commit=merge_sha, master_build_run_id=202
            )
            ev_apply_truthful["worktree_cleanup"] = {
                "mode": "apply",
                "repository": repo_name,
                "results": [
                    {
                        "path": str(root),
                        "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_active),
                        "decision": "retained",
                        "reasons": ["explicitly preserved active workspace"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_completed),
                        "decision": "removed",
                        "reasons": [],
                        "allocated_bytes": pre_removal_bytes,
                    },
                ],
            }
            ev_truthful_path = sandbox / "ev_truthful.json"
            ev_truthful_path.write_text(json.dumps(ev_apply_truthful), encoding="utf-8")

            # Guard 1: --apply-worktree-cleanup-target WITHOUT --verify-authoritative MUST fail closed & NOT mutate!
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "--verify-authoritative"):
                self.verifier.check_m13_all(
                    REPO_ROOT,
                    evidence_path=ev_truthful_path,
                    preserve_worktree_paths=[root, wt_active],
                    apply_worktree_cleanup_targets=[wt_completed],
                    verify_authoritative=False,
                )
            self.assertTrue(wt_completed.is_dir())

            # Guard 2: --apply-worktree-cleanup-target WITHOUT --preserve MUST fail closed & NOT mutate!
            with self.assertRaisesRegex(self.verifier.M13VerificationError, "--preserve"):
                self.verifier.check_m13_all(
                    REPO_ROOT,
                    evidence_path=ev_truthful_path,
                    preserve_worktree_paths=[],
                    apply_worktree_cleanup_targets=[wt_completed],
                    verify_authoritative=True,
                )
            self.assertTrue(wt_completed.is_dir())

            # Guard 3: Default read-only check-all --verify-authoritative (NO --apply-worktree-cleanup-target)
            # NEVER mutates wt_completed on disk and holds because wt_completed is still registered!
            real_observe = self.verifier.observe_m13_authoritative_delivery

            def _real_disposable_observer(_rr, sha, rid, **kw):
                return real_observe(
                    root,
                    sha,
                    rid,
                    manual_testing_boundary=kw.get("manual_testing_boundary"),
                    dependent_issues_payload=kw.get("dependent_issues_payload"),
                    preserve_worktree_paths=[root, wt_active],
                    apply_worktree_cleanup_targets=kw.get("apply_worktree_cleanup_targets", ()),
                    github_adapter=api,
                )

            m12_qual_wt = self._passing_m12_qualification(patch_release.sha256(prod_target), merge_sha)
            with patch.object(patch_release, "FE8U_REV0", prod_contract), patch.object(
                self.verifier, "_load_m12_verifier", return_value=self.m12
            ), patch.object(self.m12, "check_m12_all", return_value=m12_qual_wt), patch.object(
                pathlib.Path, "iterdir", _owned_procs
            ), patch.object(self.verifier.subprocess, "run", side_effect=_fake_run):
                res_ro = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg,
                    base_rom_path=prod_base_file,
                    expected_target_rom_path=prod_target_file,
                    run_m12_qualification=True,
                    evidence_path=ev_truthful_path,
                    preserve_worktree_paths=[root, wt_active],
                    verify_authoritative=True,
                    delivery_observer=_real_disposable_observer,
                )
            self.assertEqual(res_ro["status"], "pending_worktree_cleanup")
            self.assertTrue(wt_completed.is_dir())

            # Guard 4: Opt-in CLI `check-all --verify-authoritative --apply-worktree-cleanup-target`
            # invokes real worktree_cleanup --apply on wt_completed, verifies its real removal +
            # allocated_bytes + post-removal git worktree list, and reaches status=='complete'!
            cli_buf = io.StringIO()
            with patch.object(patch_release, "FE8U_REV0", prod_contract), patch.object(
                self.verifier, "_load_m12_verifier", return_value=self.m12
            ), patch.object(self.m12, "check_m12_all", return_value=m12_qual_wt), patch.object(
                pathlib.Path, "iterdir", _owned_procs
            ), patch.object(self.verifier.subprocess, "run", side_effect=_fake_run), patch.object(
                self.verifier,
                "observe_m13_authoritative_delivery",
                side_effect=lambda _rr, sha, rid, **kw: _real_disposable_observer(root, sha, rid, **kw),
            ), contextlib.redirect_stdout(cli_buf):
                rc = self.verifier.main(
                    [
                        "check-all",
                        "--package-dir",
                        str(prod_pkg),
                        "--base-rom",
                        str(prod_base_file),
                        "--expected-target-rom",
                        str(prod_target_file),
                        "--run-m12-qualification",
                        "--evidence",
                        str(ev_truthful_path),
                        "--preserve",
                        str(root),
                        "--preserve",
                        str(wt_active),
                        "--apply-worktree-cleanup-target",
                        str(wt_completed),
                        "--verify-authoritative",
                    ]
                )
            self.assertEqual(rc, 0)
            cli_res = json.loads(cli_buf.getvalue())
            self.assertEqual(cli_res["status"], "complete", cli_res)
            self.assertTrue(cli_res["publish_ready_for_closure"])
            self.assertTrue(cli_res["completion_evidence"]["worktree_cleanup_complete"])
            self.assertEqual(
                cli_res["completion_evidence"]["worktree_cleanup_reconciliation"]["verified_applied_removals"],
                [str(wt_completed)],
            )
            # Prove real filesystem & Git worktree removal occurred while wt_active survived!
            self.assertFalse(wt_completed.exists())
            self.assertTrue(wt_active.is_dir())
            self.assertNotIn(str(wt_completed), wc.inventory(root))

            # Guard 5: Even when a live apply report legitimately verified wt_completed, an EXTRA
            # caller-authored 'removed' row NOT in that live apply observation MUST STILL be
            # rejected as unverified_historical_removal!
            live_apply_obs = cli_res["completion_evidence"]["worktree_cleanup_reconciliation"]["observed_apply_report"]
            ev_extra_fake = copy.deepcopy(ev_apply_truthful)
            ev_extra_fake["worktree_cleanup"]["results"].append(
                {
                    "path": "/workspace/caller-fabricated-removal",
                    "decision": "removed",
                    "reasons": [],
                    "allocated_bytes": 40960,
                }
            )
            with patch.object(pathlib.Path, "iterdir", _owned_procs), patch.object(
                self.verifier.subprocess, "run", side_effect=_fake_run
            ):
                obs_with_live_apply = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    manual_testing_boundary=ev_extra_fake["manual_testing_boundary"],
                    dependent_issues_payload=ev_extra_fake["dependent_issues"],
                    preserve_worktree_paths=[root, wt_active],
                    observed_worktree_apply_report=live_apply_obs,
                    github_adapter=api,
                )
            exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(published_rel)
            res_extra_fake = self.verifier.validate_m13_completion_evidence(
                ev_extra_fake,
                repo_root=REPO_ROOT,
                active_worktree_paths=[root, wt_active],
                delivery_observer=lambda *_a, **_kw: obs_with_live_apply,
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=prod_target_sha,
            )
            self.assertEqual(res_extra_fake["status"], "pending_worktree_cleanup")
            self.assertFalse(res_extra_fake["publish_ready_for_closure"])
            self.assertEqual(
                res_extra_fake["worktree_cleanup_reconciliation"]["unverified_historical_removals"],
                ["/workspace/caller-fabricated-removal"],
            )

    def test_negative_control_13_manual_handoff_strict_m13_case_and_target_rom_sha_binding(self) -> None:
        """Findings 4957359444 & 4957359566: manual-handoff criteria MUST bind strictly to
        registered M13 release case TC-GRADO-M13-001 (rejecting unrelated valid same-commit
        cases) AND each accepted activation's positive_artifact_sha256 MUST equal the audited
        production target_rom_sha256 (rejecting other profiles built from the same commit)."""
        master_sha = self.commit
        prod_base, prod_contract, prod_target = self._make_non_synthetic_base_and_target(master_sha)
        prod_target_sha = patch_release.sha256(prod_target)
        other_profile_sha = hashlib.sha256(b"same-commit-en-backup-profile-rom").hexdigest()
        self.assertNotEqual(other_profile_sha, prod_target_sha)

        # 13a. Finding 4957359444: Unrelated valid case IDs (TC-GRADO-M11-001, TC-OTHER-001) on
        # the EXACT same commit with matching owner-accepted GitHub activation + completion
        # comments under BOTH criteria MUST fail BOTH schema validation AND authoritative observation!
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        for unrelated_case in ("TC-GRADO-M11-001", "TC-OTHER-001"):
            ev_other_case = self._valid_post_merge_evidence(master_commit=master_sha)
            for cname in self.verifier.REQUIRED_MANUAL_CRITERIA:
                ev_other_case["manual_testing_boundary"]["criteria"][cname]["case_id"] = unrelated_case

            def _unrelated_case_obs(_manual_obs: dict, sha: str, cid: str = unrelated_case) -> dict:
                hw_act = {
                    "id": 123456700,
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 341,
                    "author": "github-actions[bot]",
                    "body": self._format_activation_comment(
                        case_id=cid,
                        commit=sha,
                        manual_criterion="physical_gba_hardware",
                        positive_artifact_sha256=prod_target_sha,
                    ),
                    "created_at": "2026-06-01T00:05:00Z",
                }
                hw_comp = {
                    "id": 123456789,
                    "url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456789",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 341,
                    "author": "laqieer",
                    "body": self._format_completion_comment(
                        case_id=cid, commit=sha, manual_criterion="physical_gba_hardware", outcome="accepted"
                    ),
                    "created_at": "2026-06-01T00:15:00Z",
                }
                ux_act = {
                    "id": 987654300,
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654300",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 555,
                    "author": "github-actions[bot]",
                    "body": self._format_activation_comment(
                        case_id=cid,
                        commit=sha,
                        manual_criterion="human_visual_audio_ux",
                        positive_artifact_sha256=prod_target_sha,
                    ),
                    "created_at": "2026-06-01T00:06:00Z",
                }
                ux_comp = {
                    "id": 987654321,
                    "url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654321",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 555,
                    "author": "laqieer",
                    "body": self._format_completion_comment(
                        case_id=cid, commit=sha, manual_criterion="human_visual_audio_ux", outcome="accepted"
                    ),
                    "created_at": "2026-06-01T00:20:00Z",
                }
                return {
                    "physical_gba_hardware": {
                        "completion_comment": hw_comp,
                        "activation_comment": None,
                        "issue_comments": [hw_act, hw_comp],
                        "target_pr": {"is_pr": False, "number": 341, "state": "closed", "head_sha": None},
                        "error": None,
                    },
                    "human_visual_audio_ux": {
                        "completion_comment": ux_comp,
                        "activation_comment": None,
                        "issue_comments": [ux_act, ux_comp],
                        "target_pr": {
                            "is_pr": True, "number": 555, "state": "closed",
                            "head_sha": sha, "merged": True, "merge_commit_sha": sha,
                        },
                        "error": None,
                    },
                    "originating_issue": {
                        "number": 341,
                        "kind": "issue",
                        "state": "closed",
                        "has_waiting_label": False,
                        "issue_comments": [hw_act, hw_comp],
                        "error": None,
                    },
                    "linked_open_implementation_prs": [],
                    "labeled_cleanup_targets": [],
                    "target_discovery_error": None,
                }

            res_unrelated = self.verifier.validate_m13_completion_evidence(
                ev_other_case,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer(
                    {"manual_handoff_observations": _unrelated_case_obs}
                ),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=prod_target_sha,
            )
            self.assertEqual(res_unrelated["status"], "pending_manual_handoff", unrelated_case)
            self.assertFalse(res_unrelated["publish_ready_for_closure"], unrelated_case)
            self.assertFalse(res_unrelated["manual_handoff_verified"], unrelated_case)
            self.assertFalse(res_unrelated["manual_handoff"]["schema_valid"], unrelated_case)
            self.assertTrue(
                any("TC-GRADO-M13-001" in b for b in res_unrelated["manual_handoff"]["schema_blockers"]),
                unrelated_case,
            )
            self.assertTrue(
                any("TC-GRADO-M13-001" in b for b in res_unrelated["manual_handoff"]["timeline_blockers"]),
                unrelated_case,
            )

        # 13b. Finding 4957359566: Valid same-commit TC-GRADO-M13-001 owner-accepted handoff whose
        # positive_artifact_sha256 belongs to another profile (e.g., en-backup) built from the
        # SAME commit MUST fail both check_m13_all (production package + --expected-target-rom)
        # and validate_m13_completion_evidence!
        with tempfile.TemporaryDirectory(prefix="grado-m13-sha-bind-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            prod_base_file = td / "prod_fe8u.bin"
            prod_base_file.write_bytes(prod_base)
            prod_target_file = td / "prod_primary.gba"
            prod_target_file.write_bytes(prod_target)
            ev_path = td / "post_merge.json"
            ev_path.write_text(
                json.dumps(self._valid_post_merge_evidence(master_commit=master_sha)),
                encoding="utf-8",
            )
            prod_pkg = td / "prod-pkg"
            with patch.object(patch_release, "FE8U_REV0", prod_contract):
                self.m12.stage_m12_rc_package(
                    prod_base,
                    prod_target,
                    prod_pkg,
                    repo_root=REPO_ROOT,
                    contract=prod_contract,
                    base_mode="fe8u-rev0",
                    commit=master_sha,
                )
                matching_rel = self._passing_published_release(master_sha, package_dir=prod_pkg)

                # Negative control: same-commit en-backup profile SHA-256 in activation comments!
                obs_wrong_profile = self._passing_delivery_observer(
                    {
                        "published_release_observation": {
                            "releases": [matching_rel],
                            "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                            "error": None,
                        }
                    },
                    positive_artifact_sha256=other_profile_sha,
                )
                m12_qual_nc13 = self._passing_m12_qualification(prod_target_sha, master_sha)
                with patch.object(self.verifier, "_load_m12_verifier", return_value=self.m12), patch.object(
                    self.m12, "check_m12_all", return_value=m12_qual_nc13
                ):
                    res_wrong_profile = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=obs_wrong_profile,
                    )
                    self.assertEqual(res_wrong_profile["status"], "pending_manual_handoff", res_wrong_profile)
                    self.assertFalse(res_wrong_profile["publish_ready_for_closure"])
                    self.assertFalse(res_wrong_profile["completion_evidence"]["manual_handoff_verified"])
                    self.assertFalse(res_wrong_profile["completion_evidence"]["manual_handoff"]["target_artifact_bound"])
                    self.assertTrue(
                        any(
                            "positive_artifact_sha256_mismatch" in b
                            for b in res_wrong_profile["completion_evidence"]["manual_handoff"]["target_artifact_blockers"]
                        )
                    )

                    # Negative control: ONLY ONE criterion mismatches (hardware matches, AV/UX has en-backup hash)
                    def _one_mismatched(manual_obs: dict, sha: str) -> dict:
                        mut = copy.deepcopy(manual_obs)
                        mut["human_visual_audio_ux"]["issue_comments"][0]["body"] = self._format_activation_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=sha,
                            manual_criterion="human_visual_audio_ux",
                            positive_artifact_sha256=other_profile_sha,
                        )
                        return mut

                    obs_one_mismatch = self._passing_delivery_observer(
                        {
                            "manual_handoff_observations": _one_mismatched,
                            "published_release_observation": {
                                "releases": [matching_rel],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            },
                        },
                        positive_artifact_sha256=prod_target_sha,
                    )
                    res_one_mismatch = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=obs_one_mismatch,
                    )
                    self.assertEqual(res_one_mismatch["status"], "pending_manual_handoff")
                    self.assertFalse(res_one_mismatch["publish_ready_for_closure"])
                    self.assertFalse(res_one_mismatch["completion_evidence"]["manual_handoff_verified"])

                    # Negative control: control_artifact_sha256 == audited target_rom_sha256 rejected!
                    def _control_eq_target(manual_obs: dict, sha: str) -> dict:
                        mut = copy.deepcopy(manual_obs)
                        mut["physical_gba_hardware"]["issue_comments"][0]["body"] = self._format_activation_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=sha,
                            manual_criterion="physical_gba_hardware",
                            positive_artifact_sha256=other_profile_sha,
                            control_artifact_sha256=prod_target_sha,
                        )
                        return mut

                    obs_ctrl_target = self._passing_delivery_observer(
                        {
                            "manual_handoff_observations": _control_eq_target,
                            "published_release_observation": {
                                "releases": [matching_rel],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            },
                        },
                        positive_artifact_sha256=prod_target_sha,
                    )
                    res_ctrl_target = self.verifier.check_m13_all(
                        REPO_ROOT,
                        package_dir=prod_pkg,
                        base_rom_path=prod_base_file,
                        expected_target_rom_path=prod_target_file,
                        run_m12_qualification=True,
                        evidence_path=ev_path,
                        delivery_observer=obs_ctrl_target,
                    )
                    self.assertEqual(res_ctrl_target["status"], "pending_manual_handoff")
                    self.assertFalse(res_ctrl_target["publish_ready_for_closure"])

                # Negative control: omitting expected_positive_artifact_sha256 in direct validator
                # NEVER reports manual_handoff_verified=True or complete even with package identities!
                pkg_files, patch_sha = self._expected_package_identities_for_release(matching_rel)
                res_no_target_sha = self.verifier.validate_m13_completion_evidence(
                    self._valid_post_merge_evidence(master_commit=master_sha),
                    active_worktree_paths=["/workspace/coordinator"],
                    delivery_observer=self._passing_delivery_observer(
                        {
                            "published_release_observation": {
                                "releases": [matching_rel],
                                "framework_ci_publisher_scope": self.verifier.FRAMEWORK_CI_PUBLISHER_NOTE,
                                "error": None,
                            }
                        },
                        positive_artifact_sha256=prod_target_sha,
                    ),
                    expected_package_files=pkg_files,
                    expected_patch_sha256=patch_sha,
                    expected_positive_artifact_sha256=None,
                )
                self.assertEqual(res_no_target_sha["status"], "authoritative_evidence_only")
                self.assertFalse(res_no_target_sha["manual_handoff_verified"])
                self.assertFalse(res_no_target_sha["publish_ready_for_closure"])

    def test_negative_control_14_dependent_issue_verified_closing_relationship_and_hints(self) -> None:
        """Finding 4957359488: merged PRs that merely say 'Depends on #N' / 'Part of #N' or
        unrelated cross-referenced Design PRs MUST BE REJECTED (even when passed as a caller
        pr_number hint), while verified closing keywords, GraphQL closedByPullRequestsReferences,
        and owner-authored Design closing comments succeed."""
        repo_name = "laqieer/fireemblem8-expansion"
        design_repo = self.verifier.DESIGN_REPO_NAME

        def _xref(pr_repo: str, pr_num: int, title: str, body: str, merged_at: str = "2026-06-01T00:00:00Z") -> dict:
            return {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": pr_num,
                        "title": title,
                        "body": body,
                        "body_html": _render_fixture_html(body),
                        "repository_url": f"https://api.github.com/repos/{pr_repo}",
                        "pull_request": {
                            "url": f"https://api.github.com/repos/{pr_repo}/pulls/{pr_num}",
                            "merged_at": merged_at,
                        },
                    }
                },
            }

        # 14a. Implementation issue #340: merged PR whose body ONLY says "Depends on #340"
        # (plus Part of / Refs / quoted closing / #3400 prefix collision) MUST BE REJECTED!
        for bad_title, bad_body, label in (
            ("feat(grado): M13 publish (#341)", "Depends on #340.", "depends_on"),
            ("feat(grado): M13 follow-up (#340)", "Part of #340.", "part_of_with_title_ref"),
            ("chore: reference #340", "Refs #340 and see #340.", "refs_and_see"),
            ("chore: quote", "> Closes #340\n\n```text\nFixes #340\n```\n", "quoted_and_fenced_close"),
            ("feat: unrelated", "Does not close #340 and will not fix #340.", "negated_close"),
            ("feat: unrelated", "Closes #3400", "prefix_collision_3400"),
        ):
            pr_num, rel, err = self.verifier._select_dependent_issue_pr(
                [_xref(repo_name, 555, bad_title, bad_body)],
                issue_number=340,
                issue_repo=repo_name,
                expected_pr_repo=repo_name,
                hint_pr_number=None,
                owner_login="laqieer",
            )
            self.assertIsNone(pr_num, label)
            self.assertIsNone(rel, label)
            self.assertIsNotNone(err, label)

            # Even when caller passes hint_pr_number=555, STILL REJECTED!
            pr_num_h, rel_h, err_h = self.verifier._select_dependent_issue_pr(
                [_xref(repo_name, 555, bad_title, bad_body)],
                issue_number=340,
                issue_repo=repo_name,
                expected_pr_repo=repo_name,
                hint_pr_number=555,
                owner_login="laqieer",
            )
            self.assertIsNone(pr_num_h, f"{label}_hint")
            self.assertIsNone(rel_h, f"{label}_hint")
            self.assertIsNotNone(err_h, f"{label}_hint")

        # 14b. When BOTH real closing PR #554 ("Closes #340") AND unrelated PR #555 ("Depends on #340")
        # exist on #340's timeline:
        # - No hint selects #554 (verified closing PR).
        # - Hint 554 selects #554.
        # - Hint 555 (the "Depends on #340" PR) is REJECTED (cannot override real closing PR)!
        mixed_impl_tl = [
            _xref(repo_name, 554, "feat(grado): deliver M12 (#340)", "Closes #340.", "2026-06-01T00:00:00Z"),
            _xref(repo_name, 555, "feat(grado): deliver M13 (#341)", "Depends on #340.", "2026-06-02T00:00:00Z"),
        ]
        self.assertEqual(
            self.verifier._select_dependent_issue_pr(
                mixed_impl_tl, issue_number=340, issue_repo=repo_name, expected_pr_repo=repo_name,
                hint_pr_number=None, owner_login="laqieer",
            ),
            (554, "pr_closing_keyword", None),
        )
        self.assertEqual(
            self.verifier._select_dependent_issue_pr(
                mixed_impl_tl, issue_number=340, issue_repo=repo_name, expected_pr_repo=repo_name,
                hint_pr_number=554, owner_login="laqieer",
            ),
            (554, "pr_closing_keyword", None),
        )
        bad_hint_pr, bad_hint_rel, bad_hint_err = self.verifier._select_dependent_issue_pr(
            mixed_impl_tl, issue_number=340, issue_repo=repo_name, expected_pr_repo=repo_name,
            hint_pr_number=555, owner_login="laqieer",
        )
        self.assertIsNone(bad_hint_pr)
        self.assertIsNone(bad_hint_rel)
        self.assertIn("555", bad_hint_err or "")

        # 14c. GraphQL closedByPullRequestsReferences selects verified closing PR even without body keyword,
        # while STILL rejecting a caller hint pointing to a "Depends on #340" PR!
        gql_only_tl = [
            _xref(repo_name, 554, "feat(grado): deliver M12", "Implements M12.", "2026-06-01T00:00:00Z"),
            _xref(repo_name, 555, "feat(grado): deliver M13", "Depends on #340.", "2026-06-02T00:00:00Z"),
        ]
        self.assertEqual(
            self.verifier._select_dependent_issue_pr(
                gql_only_tl, issue_number=340, issue_repo=repo_name, expected_pr_repo=repo_name,
                hint_pr_number=None, owner_login="laqieer",
                closed_by_prs=frozenset({(repo_name, 554)}),
            ),
            (554, "graphql_closed_by", None),
        )
        gql_bad_pr, _, _ = self.verifier._select_dependent_issue_pr(
            gql_only_tl, issue_number=340, issue_repo=repo_name, expected_pr_repo=repo_name,
            hint_pr_number=555, owner_login="laqieer",
            closed_by_prs=frozenset({(repo_name, 554)}),
        )
        self.assertIsNone(gql_bad_pr)

        # 14d. Cross-repository Design PRs (#317): unrelated cross-referenced Design PRs
        # (Part of / Depends on / bare "Closes #317" without repo prefix / non-owner comment /
        # quoted owner comment) MUST BE REJECTED (with or without caller hint)!
        for bad_tl, label in (
            ([_xref(design_repo, 9, "Draft support manuscripts", f"Part of {repo_name}#317.")], "design_part_of"),
            ([_xref(design_repo, 9, "Follow-up", f"Depends on {repo_name}#317.")], "design_depends_on"),
            ([_xref(design_repo, 9, "Design manuscript for #317", "Closes #317")], "design_bare_unqualified_close"),
            (
                [
                    _xref(design_repo, 9, "Unrelated Design PR", "Unrelated."),
                    {
                        "event": "commented",
                        "user": {"login": "random-user"},
                        "body": f"Completed and merged in {design_repo}#9.",
                        "body_html": _render_fixture_html(f"Completed and merged in {design_repo}#9."),
                    },
                ],
                "design_non_owner_closing_comment",
            ),
            (
                [
                    _xref(design_repo, 9, "Unrelated Design PR", "Unrelated."),
                    {
                        "event": "commented",
                        "user": {"login": "laqieer"},
                        "body": f"> Completed and merged in {design_repo}#9.",
                        "body_html": _render_fixture_html(f"> Completed and merged in {design_repo}#9."),
                    },
                ],
                "design_quoted_owner_comment",
            ),
        ):
            for hint in (None, 9):
                d_pr, d_rel, d_err = self.verifier._select_dependent_issue_pr(
                    bad_tl, issue_number=317, issue_repo=repo_name, expected_pr_repo=design_repo,
                    hint_pr_number=hint, owner_login="laqieer",
                )
                self.assertIsNone(d_pr, (label, hint))
                self.assertIsNone(d_rel, (label, hint))
                self.assertIsNotNone(d_err, (label, hint))

        # 14e. Positive controls for Design PR #317 (owner closing comment & qualified cross-repo
        # closing reference), while an invalid hint for unrelated cross-referenced Design PR #9 fails!
        design_owner_tl = [
            _xref(design_repo, 3, "Draft early-campaign EN/JA source", f"Part of {repo_name}#317."),
            _xref(design_repo, 9, "Later support batch", f"Depends on {repo_name}#317."),
            {
                "event": "commented",
                "user": {"login": "laqieer"},
                "body": f"Completed and merged in {design_repo}#3 (`dc81ff163f99b71f50b3bbc43ad58c0090cf8fa6`).",
                "body_html": _render_fixture_html(f"Completed and merged in {design_repo}#3 (`dc81ff163f99b71f50b3bbc43ad58c0090cf8fa6`)."),
            },
        ]
        self.assertEqual(
            self.verifier._select_dependent_issue_pr(
                design_owner_tl, issue_number=317, issue_repo=repo_name, expected_pr_repo=design_repo,
                hint_pr_number=None, owner_login="laqieer",
            ),
            (3, "owner_closing_comment", None),
        )
        d_bad_hint, _, _ = self.verifier._select_dependent_issue_pr(
            design_owner_tl, issue_number=317, issue_repo=repo_name, expected_pr_repo=design_repo,
            hint_pr_number=9, owner_login="laqieer",
        )
        self.assertIsNone(d_bad_hint)

        design_kw_tl = [
            _xref(design_repo, 3, "Draft early-campaign EN/JA source", f"Closes {repo_name}#317."),
        ]
        self.assertEqual(
            self.verifier._select_dependent_issue_pr(
                design_kw_tl, issue_number=317, issue_repo=repo_name, expected_pr_repo=design_repo,
                hint_pr_number=None, owner_login="laqieer",
            ),
            (3, "pr_closing_keyword", None),
        )

        # 14f. End-to-end _observe_dependent_issues check in a real disposable Git repo proving:
        # (a) #340 with ONLY a "Depends on #340" merged PR (even passed as caller pr_number hint!)
        #     fails delivery verification, AND
        # (b) #317 with ONLY an unrelated cross-referenced Design PR fails delivery verification!
        with tempfile.TemporaryDirectory(prefix="grado-m13-dep-rel-", dir=self.build_dir) as td_str:
            root = pathlib.Path(td_str).resolve() / "repo"
            root.mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")

            def _git(*args: str) -> str:
                return subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(root), *args],
                    env=env, capture_output=True, text=True, check=True,
                ).stdout.strip()

            _git("init", "-q", "-b", "master")
            _git("config", "user.email", "m13-dep@example.invalid")
            _git("config", "user.name", "M13 Dep")
            _git("config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("base\n", encoding="utf-8")
            _git("add", ".")
            _git("commit", "-qm", "master")
            master_sha = _git("rev-parse", "HEAD")
            _git("remote", "add", "origin", f"https://github.com/{repo_name}.git")

            class _DepRelGitHub(_HtmlFixtureGitHub):
                def graphql(self, _query: str, variables: dict):
                    if variables.get("number") == 313:
                        return {
                            "data": {
                                "repository": {
                                    "issue": {
                                        "closedByPullRequestsReferences": {
                                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                                            "nodes": [
                                                {
                                                    "number": 1313,
                                                    "merged": True,
                                                    "repository": {"nameWithOwner": repo_name},
                                                }
                                            ]
                                        }
                                    }
                                }
                            }
                        }
                    return {
                        "data": {
                            "repository": {
                                "issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}
                            }
                        }
                    }

                def request(self, endpoint: str):
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/actions/runs":
                        return {
                            "total_count": 1,
                            "workflow_runs": [
                                {
                                    "id": 7001, "run_number": 1, "run_attempt": 1,
                                    "path": wc.BUILD_PATH, "event": "push", "head_branch": "master",
                                    "head_sha": master_sha, "status": "completed", "conclusion": "success",
                                    "created_at": "2026-06-01T00:00:05Z", "updated_at": "2026-06-01T00:01:00Z",
                                    "repository": {"full_name": repo_name},
                                }
                            ],
                        }
                    d_prefix = f"repos/{design_repo}/pulls/"
                    if path.startswith(d_prefix) and path.removeprefix(d_prefix).isdigit():
                        pnum = int(path.removeprefix(d_prefix))
                        return {
                            "number": pnum, "state": "closed", "merged": True, "base": {"ref": "main"},
                            "merge_commit_sha": "11223344556677889900aabbccddeeff00112233",
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    i_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(i_prefix) and path.removeprefix(i_prefix).isdigit():
                        pnum = int(path.removeprefix(i_prefix))
                        return {
                            "number": pnum, "state": "closed", "merged": True, "base": {"ref": "master"},
                            "merge_commit_sha": master_sha, "merged_at": "2026-06-01T00:00:00Z",
                        }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if num == 340:
                            # ONLY a "Depends on #340" merged PR (NO closing PR)!
                            return [_xref(repo_name, 555, "feat(grado): M13 (#341)", "Depends on #340.")]
                        if num == 317:
                            # ONLY an unrelated cross-referenced Design PR!
                            return [_xref(design_repo, 99, "Unrelated Design PR", f"Depends on {repo_name}#317.")]
                        if num == 313:
                            # No closing keyword in body, verified purely via GraphQL closedByPullRequestsReferences!
                            return [_xref(repo_name, 1313, "Select project input providers", "Implements selector.")]
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                _xref(design_repo, d_pr, f"Design manuscript {num}", f"Part of {repo_name}#{num}."),
                                {
                                    "event": "commented", "user": {"login": "laqieer"},
                                    "body": f"Completed and merged in {design_repo}#{d_pr}.",
                                },
                            ]
                        return [_xref(repo_name, 1000 + num, f"Deliver #{num}", f"Closes #{num}")]
                    if path.startswith(prefix) and path.removeprefix(prefix).isdigit():
                        num = int(path.removeprefix(prefix))
                        return {"number": num, "state": "closed", "state_reason": "completed"}
                    raise AssertionError(f"unexpected endpoint: {endpoint}")

            repo_obj = wc.Repository(root, [root])
            dep_payload = {
                issue: {"status": "closed"} for issue in self.verifier.REQUIRED_DEPENDENT_ISSUES
            }
            # Caller explicitly hints the bogus "Depends on #340" PR #555 and unrelated Design PR #99!
            dep_payload["#340"] = {"status": "closed", "pr_number": 555}
            dep_payload["#317"] = {"status": "closed", "pr_number": 99}
            observed_deps, dep_errs = self.verifier._observe_dependent_issues(
                repo_obj, _DepRelGitHub(root), master_sha, dependent_issues_payload=dep_payload
            )
            self.assertEqual(dep_errs, [])
            # #340 ("Depends on #340" + hint 555) and #317 (unrelated Design PR + hint 99) MUST BE REJECTED!
            self.assertIsNone(observed_deps["#340"]["delivery_pr"])
            self.assertIsNotNone(observed_deps["#340"]["delivery_error"])
            self.assertIsNone(observed_deps["#317"]["delivery_pr"])
            self.assertIsNotNone(observed_deps["#317"]["delivery_error"])
            # #313 (GraphQL closedByPullRequestsReferences) and #318 (owner Design closing comment) SUCCEED!
            self.assertEqual(observed_deps["#313"]["delivery_pr"]["number"], 1313)
            self.assertEqual(observed_deps["#313"]["delivery_pr"]["relationship"], "graphql_closed_by")
            self.assertEqual(observed_deps["#318"]["delivery_pr"]["relationship"], "owner_closing_comment")

    def test_negative_control_15_opt_in_worktree_apply_gated_on_coordinator_completion_checks(self) -> None:
        """Finding 4957359534: observe_m13_authoritative_delivery MUST run and validate exact
        origin/master, GitHub refs/heads/master, green exact-master Build CI, AND passing
        make remote-completion-check BEFORE invoking any --apply-worktree-cleanup-target runner;
        on ANY completion-gate failure, apply_calls MUST stay 0 and eligible worktrees remain intact!"""
        if not (sys.platform == "linux" and pathlib.Path("/proc/self/mountinfo").is_file()):
            return

        with tempfile.TemporaryDirectory(prefix="grado-m13-apply-gate-", dir=self.build_dir) as td_str:
            sandbox = pathlib.Path(td_str).resolve()
            root = sandbox / "repo"
            wt_completed = sandbox / "wt-completed"
            wt_active = sandbox / "wt-active"
            root.mkdir()

            def _git(cwd: pathlib.Path, *args: str) -> str:
                env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
                env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
                return subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
                    env=env, capture_output=True, text=True, check=True,
                ).stdout.strip()

            _git(root, "init", "-q", "-b", "master")
            _git(root, "config", "user.email", "m13-gate@example.invalid")
            _git(root, "config", "user.name", "M13 Gate")
            _git(root, "config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("base\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "base")

            _git(root, "worktree", "add", "-qb", "completed-topic", str(wt_completed))
            (wt_completed / "README.txt").write_text("done\n", encoding="utf-8")
            _git(wt_completed, "commit", "-qam", "completed work")
            head_sha = _git(wt_completed, "rev-parse", "HEAD")
            _git(root, "merge", "-q", "--no-ff", "completed-topic", "-m", "merge completed")
            merge_sha = _git(root, "rev-parse", "HEAD")
            _git(root, "worktree", "add", "-qb", "active-topic", str(wt_active))

            repo_name = "laqieer/fireemblem8-expansion"
            _git(root, "remote", "add", "origin", f"https://github.com/{repo_name}.git")
            _git(root, "update-ref", "refs/remotes/origin/master", merge_sha)

            class _GateGitHub(_DeterministicWorktreeGitHub):
                def __init__(self, r: pathlib.Path, *, ci_conclusion: str = "success"):
                    super().__init__(r, repo_name, head_sha, merge_sha, branch="completed-topic")
                    self._ci_conclusion = ci_conclusion

                def request(self, endpoint: str):
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/actions/runs/202":
                        run = copy.deepcopy(self._data["/actions/runs/202"])
                        run["conclusion"] = self._ci_conclusion
                        return run
                    if path == f"repos/{repo_name}/releases":
                        return []
                    d_prefix = f"repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/"
                    if path.startswith(d_prefix) and path.removeprefix(d_prefix).isdigit():
                        pr_num = int(path.removeprefix(d_prefix))
                        return {
                            "number": pr_num, "state": "closed", "merged": True, "base": {"ref": "main"},
                            "merge_commit_sha": "11223344556677889900aabbccddeeff00112233",
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    i_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(i_prefix) and path.removeprefix(i_prefix).isdigit():
                        pr_num = int(path.removeprefix(i_prefix))
                        if pr_num != 101:
                            return {
                                "number": pr_num, "state": "closed", "merged": True,
                                "head": {"sha": head_sha}, "base": {"ref": "master"},
                                "merge_commit_sha": merge_sha, "merged_at": "2026-06-01T00:00:00Z",
                            }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                {
                                    "event": "commented", "user": {"login": "laqieer"},
                                    "body": f"Completed and merged in {GradoM13PublishTests.verifier.DESIGN_REPO_NAME}#{d_pr}.",
                                }
                            ]
                        i_pr = 1000 + num
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": i_pr, "title": f"Deliver #{num}", "body": f"Closes #{num}",
                                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                                        "pull_request": {
                                            "url": f"https://api.github.com/repos/{repo_name}/pulls/{i_pr}",
                                            "merged_at": "2026-06-01T00:00:00Z",
                                        },
                                    }
                                },
                            }
                        ]
                    if path.startswith(prefix) and path.removeprefix(prefix).isdigit():
                        return {"number": int(path.removeprefix(prefix)), "state": "closed", "state_reason": "completed"}
                    return super().request(endpoint)

            orig_iterdir = pathlib.Path.iterdir

            def _owned_procs(path_obj: pathlib.Path):
                if path_obj == pathlib.Path("/proc"):
                    return iter([path_obj / str(os.getpid())])
                return orig_iterdir(path_obj)

            real_run = subprocess.run
            ev_post = self._valid_post_merge_evidence(master_commit=merge_sha, master_build_run_id=202)
            ev_post["worktree_cleanup"] = {
                "mode": "dry-run",
                "repository": repo_name,
                "results": [
                    {
                        "path": str(root), "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_active), "decision": "retained",
                        "reasons": ["explicitly preserved active workspace"],
                        "allocated_bytes": None,
                    },
                ],
            }

            # Case 15a: make remote-completion-check fails (dirty/non-master checkout, exit code 1)
            # Case 15b: make remote-completion-check exits 0 for wrong commit
            # Case 15c: exact-master Build CI fails (conclusion == "failure") while rcc passes
            scenarios = (
                ("rcc_failed_dirty_checkout", "success", 1, "", "dirty working tree on feature branch"),
                ("rcc_wrong_commit", "success", 0, f"Remote completion gate passed: {head_sha} ({repo_name})\n", ""),
                ("master_build_ci_failed", "failure", 0, f"Remote completion gate passed: {merge_sha} ({repo_name})\n", ""),
            )
            for label, ci_concl, rcc_rc, rcc_out, rcc_err in scenarios:
                apply_calls = 0

                def _spy_apply_runner(*_args, **_kwargs):
                    nonlocal apply_calls
                    apply_calls += 1
                    raise AssertionError(f"apply runner MUST NOT be called when {label}")

                def _fake_run(cmd, _rc=rcc_rc, _out=rcc_out, _err=rcc_err, **kwargs):
                    if cmd == ["make", "--no-print-directory", "remote-completion-check"]:
                        return subprocess.CompletedProcess(cmd, _rc, stdout=_out, stderr=_err)
                    return real_run(cmd, **kwargs)

                api = _GateGitHub(root, ci_conclusion=ci_concl)
                with patch.object(pathlib.Path, "iterdir", _owned_procs), patch.object(
                    self.verifier.subprocess, "run", side_effect=_fake_run
                ):
                    obs = self.verifier.observe_m13_authoritative_delivery(
                        root,
                        merge_sha,
                        202,
                        preserve_worktree_paths=[root, wt_active],
                        apply_worktree_cleanup_targets=[wt_completed],
                        worktree_apply_runner=_spy_apply_runner,
                        github_adapter=api,
                    )

                self.assertEqual(apply_calls, 0, label)
                wt_obs = obs["worktree_cleanup_observation"]
                self.assertTrue(wt_obs["apply_skipped_due_to_completion_gate_failure"], label)
                self.assertEqual(wt_obs["applied_targets"], [], label)
                self.assertTrue(wt_obs["apply_skip_reasons"], label)
                self.assertIsNone(wt_obs["observed_apply_report"], label)
                # Eligible worktree MUST remain intact on disk and still registered in Git!
                self.assertTrue(wt_completed.is_dir(), label)
                self.assertIn(str(wt_completed), wc.inventory(root), label)

                # Validate through validate_m13_completion_evidence as well
                res = self.verifier.validate_m13_completion_evidence(
                    ev_post,
                    repo_root=REPO_ROOT,
                    active_worktree_paths=[root, wt_active],
                    delivery_observer=lambda *_a, **_kw: obs,
                )
                self.assertEqual(res["status"], "pending_authoritative_delivery", label)
                self.assertFalse(res["publish_ready_for_closure"], label)
                self.assertTrue(
                    res["worktree_cleanup_reconciliation"]["apply_skipped_due_to_completion_gate_failure"],
                    label,
                )

            # Case 15d: Even WITHOUT a custom spy runner (exercising the real default live
            # worktree_cleanup.cleanup(..., apply=True) path!), failed remote-completion-check
            # MUST leave wt_completed untouched on disk!
            def _fail_rcc(cmd, **kwargs):
                if cmd == ["make", "--no-print-directory", "remote-completion-check"]:
                    return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not on master")
                return real_run(cmd, **kwargs)

            with patch.object(pathlib.Path, "iterdir", _owned_procs), patch.object(
                self.verifier.subprocess, "run", side_effect=_fail_rcc
            ):
                obs_live_default = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    preserve_worktree_paths=[root, wt_active],
                    apply_worktree_cleanup_targets=[wt_completed],
                    github_adapter=_GateGitHub(root, ci_conclusion="success"),
                )
            self.assertTrue(
                obs_live_default["worktree_cleanup_observation"]["apply_skipped_due_to_completion_gate_failure"]
            )
            self.assertTrue(wt_completed.is_dir())
            self.assertIn(str(wt_completed), wc.inventory(root))

    def test_negative_control_16_incomparable_same_second_cross_stream_latest_activations_rejected(self) -> None:
        """Finding 4957644839: auto-discovery MUST reject same-second latest activations across
        incomparable GitHub comment streams (issue_comment vs pull_review_comment) as
        ambiguous_same_second_latest_activation instead of breaking ties by numeric ID."""
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        other_sha = "f0e1d2c3b4a5968778695a4b3c2d1e0ff0e1d2c3b4a5968778695a4b3c2d1e0f"

        # 16a. Both ID orderings (issue_comment ID > review_comment ID AND review_comment ID >
        # issue_comment ID) with different artifact SHA-256 values at the EXACT same second
        # followed by owner acceptance MUST fail closed in auto-discovery!
        for label, ic_id, rc_id, ic_sha, rc_sha in (
            ("issue_comment_higher_id_good_sha", 987654300, 100, good_sha, other_sha),
            ("review_comment_higher_id_good_sha", 100, 987654300, other_sha, good_sha),
            ("both_good_sha_still_incomparable", 987654300, 987654301, good_sha, good_sha),
        ):
            def _same_sec_pair(
                manual_obs: dict,
                sha: str,
                _ic_id: int = ic_id,
                _rc_id: int = rc_id,
                _ic_sha: str = ic_sha,
                _rc_sha: str = rc_sha,
            ) -> dict:
                mut = copy.deepcopy(manual_obs)
                ux_comp = copy.deepcopy(mut["human_visual_audio_ux"]["completion_comment"])
                ic_act = {
                    "id": _ic_id,
                    "kind": "issue_comment",
                    "html_url": f"https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-{_ic_id}",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 555,
                    "author": "github-actions[bot]",
                    "body": self._format_activation_comment(
                        case_id="TC-GRADO-M13-001",
                        commit=sha,
                        manual_criterion="human_visual_audio_ux",
                        positive_artifact_sha256=_ic_sha,
                    ),
                    "created_at": "2026-06-01T00:06:00Z",
                }
                rc_act = {
                    "id": _rc_id,
                    "kind": "pull_review_comment",
                    "html_url": f"https://github.com/laqieer/fireemblem8-expansion/pull/555#discussion_r{_rc_id}",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 555,
                    "author": "github-actions[bot]",
                    "body": self._format_activation_comment(
                        case_id="TC-GRADO-M13-001",
                        commit=sha,
                        manual_criterion="human_visual_audio_ux",
                        positive_artifact_sha256=_rc_sha,
                    ),
                    "created_at": "2026-06-01T00:06:00Z",
                }
                mut["human_visual_audio_ux"]["issue_comments"] = [ic_act, rc_act, ux_comp]
                return mut

            res = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer(
                    {"manual_handoff_observations": _same_sec_pair}
                ),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res["status"], "pending_manual_handoff", label)
            self.assertFalse(res["publish_ready_for_closure"], label)
            self.assertFalse(res["manual_handoff_verified"], label)
            self.assertTrue(
                any(
                    "ambiguous_same_second_latest_activation" in b
                    for b in res["manual_handoff"]["criteria"]["human_visual_audio_ux"]["blockers"]
                ),
                (label, res["manual_handoff"]["criteria"]["human_visual_audio_ux"]["blockers"]),
            )

        # 16b. Explicit activation URL referencing one of the incomparable pair ALSO fails closed.
        post_exp = copy.deepcopy(post)
        post_exp["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["activation_comment_url"] = (
            "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654300"
        )

        def _same_sec_explicit(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            ux_comp = copy.deepcopy(mut["human_visual_audio_ux"]["completion_comment"])
            ic_act = copy.deepcopy(mut["human_visual_audio_ux"]["issue_comments"][0])
            rc_act = {
                "id": 100,
                "kind": "pull_review_comment",
                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#discussion_r100",
                "repo": "laqieer/fireemblem8-expansion",
                "target_number": 555,
                "author": "github-actions[bot]",
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    manual_criterion="human_visual_audio_ux",
                    positive_artifact_sha256=other_sha,
                ),
                "created_at": "2026-06-01T00:06:00Z",
            }
            mut["human_visual_audio_ux"]["activation_comment"] = copy.deepcopy(ic_act)
            mut["human_visual_audio_ux"]["issue_comments"] = [ic_act, rc_act, ux_comp]
            return mut

        res_exp = self.verifier.validate_m13_completion_evidence(
            post_exp,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _same_sec_explicit}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_exp["status"], "pending_manual_handoff")
        self.assertFalse(res_exp["manual_handoff_verified"])

        # 16c. Positive control: a fresh unambiguous activation posted at a strictly later second
        # before owner acceptance resolves the ambiguity and clears the manual hold cleanly!
        def _same_sec_then_fresh(manual_obs: dict, sha: str) -> dict:
            mut = _same_sec_explicit(manual_obs, sha)
            mut["human_visual_audio_ux"]["activation_comment"] = None
            fresh_act = {
                "id": 987654310,
                "kind": "issue_comment",
                "html_url": "https://github.com/laqieer/fireemblem8-expansion/pull/555#issuecomment-987654310",
                "repo": "laqieer/fireemblem8-expansion",
                "target_number": 555,
                "author": "github-actions[bot]",
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    manual_criterion="human_visual_audio_ux",
                    positive_artifact_sha256=good_sha,
                ),
                "created_at": "2026-06-01T00:07:00Z",
            }
            mut["human_visual_audio_ux"]["issue_comments"].insert(2, fresh_act)
            return mut

        res_fresh = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _same_sec_then_fresh}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_fresh["status"], "complete", res_fresh)
        self.assertTrue(res_fresh["manual_handoff_verified"])
        self.assertEqual(
            res_fresh["manual_handoff"]["criteria"]["human_visual_audio_ux"]["observed_activation_comment_id"],
            987654310,
        )

    def test_negative_control_17_manual_criterion_binding_and_cross_criterion_replay_rejected(self) -> None:
        """Finding 4957644881: observed activation and owner completion comments MUST bind the
        covered manual criterion(s) so a physical_gba_hardware-only acceptance cannot be replayed
        to satisfy human_visual_audio_ux, while explicit combined coverage and separate per-criterion
        evidence on the same issue work cleanly."""
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256

        # 17a. Cross-criterion replay attack: hardware-only activation + hardware-only owner
        # acceptance supplied under BOTH physical_gba_hardware AND human_visual_audio_ux!
        post_replay = copy.deepcopy(post)
        post_replay["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"]
        )

        def _hw_only_replayed_to_ux(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["human_visual_audio_ux"] = copy.deepcopy(mut["physical_gba_hardware"])
            return mut

        res_replay = self.verifier.validate_m13_completion_evidence(
            post_replay,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _hw_only_replayed_to_ux}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_replay["status"], "pending_manual_handoff")
        self.assertFalse(res_replay["publish_ready_for_closure"])
        self.assertFalse(res_replay["manual_handoff_verified"])
        self.assertTrue(res_replay["manual_handoff"]["criteria"]["physical_gba_hardware"]["verified"])
        self.assertFalse(res_replay["manual_handoff"]["criteria"]["human_visual_audio_ux"]["verified"])
        self.assertTrue(
            any(
                "cross_criterion_replay" in b
                for b in res_replay["manual_handoff"]["criteria"]["human_visual_audio_ux"]["blockers"]
            ),
            res_replay["manual_handoff"]["criteria"]["human_visual_audio_ux"]["blockers"],
        )

        # 17b. Asymmetric mismatches & missing/invalid/conflicting criterion declarations:
        # - Combined activation + hardware-only completion replayed under UX -> REJECTED!
        # - Hardware-only activation + combined completion replayed under UX -> REJECTED!
        # - Activation omitting manual_criterion/manual_criteria -> REJECTED!
        # - Owner completion omitting manual_criterion/manual_criteria -> REJECTED!
        # - Unknown criterion name / empty list / conflicting manual_criterion + manual_criteria -> REJECTED!
        invalid_cases = (
            (
                "combined_act_hw_only_comp_under_ux",
                {"manual_criteria": ["physical_gba_hardware", "human_visual_audio_ux"]},
                {"manual_criterion": "physical_gba_hardware"},
            ),
            (
                "hw_only_act_combined_comp_under_ux",
                {"manual_criterion": "physical_gba_hardware"},
                {"manual_criteria": ["physical_gba_hardware", "human_visual_audio_ux"]},
            ),
            (
                "missing_criterion_on_activation",
                {},
                {"manual_criterion": "human_visual_audio_ux"},
            ),
            (
                "missing_criterion_on_completion",
                {"manual_criterion": "human_visual_audio_ux"},
                {},
            ),
            (
                "unknown_criterion_on_completion",
                {"manual_criterion": "human_visual_audio_ux"},
                {"manual_criterion": "gameplay_smoke"},
            ),
            (
                "unknown_criterion_in_list_on_activation",
                {"manual_criteria": ["human_visual_audio_ux", "bogus_criterion"]},
                {"manual_criterion": "human_visual_audio_ux"},
            ),
            (
                "empty_criteria_list_on_completion",
                {"manual_criterion": "human_visual_audio_ux"},
                {"manual_criteria": "[]"},
            ),
            (
                "conflicting_single_and_multi_on_completion",
                {"manual_criterion": "human_visual_audio_ux"},
                {"manual_criterion": "physical_gba_hardware", "manual_criteria": ["human_visual_audio_ux"]},
            ),
        )
        for label, act_kw, comp_kw in invalid_cases:
            def _mut_ux(manual_obs: dict, sha: str, _akw=act_kw, _ckw=comp_kw) -> dict:
                mut = copy.deepcopy(manual_obs)
                mut["human_visual_audio_ux"]["issue_comments"][0]["body"] = self._format_activation_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    positive_artifact_sha256=good_sha,
                    **_akw,
                )
                comp_body = self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    outcome="accepted",
                    actual_result="Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing.",
                    **_ckw,
                )
                mut["human_visual_audio_ux"]["completion_comment"]["body"] = comp_body
                mut["human_visual_audio_ux"]["issue_comments"][1]["body"] = comp_body
                return mut

            res_bad = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_ux}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_bad["status"], "pending_manual_handoff", label)
            self.assertFalse(res_bad["publish_ready_for_closure"], label)
            self.assertFalse(res_bad["manual_handoff_verified"], label)
            self.assertFalse(res_bad["manual_handoff"]["criteria"]["human_visual_audio_ux"]["verified"], label)

        # 17c. Positive control: BOTH criteria referencing the SAME combined activation and SAME
        # combined owner completion explicitly declaring [physical_gba_hardware, human_visual_audio_ux]
        # succeeds cleanly!
        def _combined_both_criteria(manual_obs: dict, sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            comb_act = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
            comb_act["body"] = self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            )
            comb_comp = copy.deepcopy(mut["physical_gba_hardware"]["completion_comment"])
            comb_comp["body"] = self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Verified both GBA SP hardware SRAM persistence and full visual/audio/UX.",
            )
            shared = {
                "completion_comment": comb_comp,
                "activation_comment": None,
                "issue_comments": [comb_act, comb_comp],
                "target_pr": {"is_pr": False, "number": 341, "state": "closed", "head_sha": None},
                "error": None,
            }
            return {
                "physical_gba_hardware": copy.deepcopy(shared),
                "human_visual_audio_ux": copy.deepcopy(shared),
                "originating_issue": {
                    "number": 341,
                    "kind": "issue",
                    "state": "closed",
                    "has_waiting_label": False,
                    "issue_comments": copy.deepcopy([comb_act, comb_comp]),
                    "error": None,
                },
                "linked_open_implementation_prs": [],
                "labeled_cleanup_targets": [],
                "target_discovery_error": None,
            }

        res_comb = self.verifier.validate_m13_completion_evidence(
            post_replay,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _combined_both_criteria}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_comb["status"], "complete", res_comb)
        self.assertTrue(res_comb["manual_handoff_verified"])
        for cname in self.verifier.REQUIRED_MANUAL_CRITERIA:
            self.assertEqual(
                res_comb["manual_handoff"]["criteria"][cname]["observed_completion_criteria"],
                ["human_visual_audio_ux", "physical_gba_hardware"],
            )
            self.assertEqual(
                res_comb["manual_handoff"]["criteria"][cname]["observed_activation_criteria"],
                ["human_visual_audio_ux", "physical_gba_hardware"],
            )

        # 17d. Positive + negative control on a SINGLE shared issue #341 hosting separate sequential
        # activations & acceptances: HW act -> HW acc -> UX act -> UX acc passes cleanly (UX act
        # does NOT spuriously supersede HW acc), while a later unscoped owner rejection STILL fails closed!
        post_same_issue = copy.deepcopy(post)
        post_same_issue["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456820"
        )

        def _shared_issue_separate_criteria(manual_obs: dict, sha: str, *, add_unscoped_rej: bool = False) -> dict:
            mut = copy.deepcopy(manual_obs)
            hw_act = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
            hw_comp = copy.deepcopy(mut["physical_gba_hardware"]["completion_comment"])
            ux_act = {
                "id": 123456810,
                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456810",
                "repo": "laqieer/fireemblem8-expansion",
                "target_number": 341,
                "author": "github-actions[bot]",
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    manual_criterion="human_visual_audio_ux",
                    positive_artifact_sha256=good_sha,
                ),
                "created_at": "2026-06-01T00:25:00Z",
            }
            ux_comp = {
                "id": 123456820,
                "url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456820",
                "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456820",
                "repo": "laqieer/fireemblem8-expansion",
                "target_number": 341,
                "author": "laqieer",
                "body": self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=sha,
                    manual_criterion="human_visual_audio_ux",
                    outcome="accepted",
                    actual_result="Reviewed trilingual portraits, CJK text boxes, BGM mixing, and pacing.",
                ),
                "created_at": "2026-06-01T00:30:00Z",
            }
            timeline = [hw_act, hw_comp, ux_act, ux_comp]
            if add_unscoped_rej:
                timeline.append(
                    {
                        "id": 123456850,
                        "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456850",
                        "repo": "laqieer/fireemblem8-expansion",
                        "target_number": 341,
                        "author": "laqieer",
                        "body": self._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=sha,
                            outcome="rejected",
                            actual_result="Blanket owner hold re-opened on #341.",
                            evidence_url=None,
                        ),
                        "created_at": "2026-06-01T00:40:00Z",
                    }
                )
            return {
                "physical_gba_hardware": {
                    "completion_comment": hw_comp,
                    "activation_comment": None,
                    "issue_comments": copy.deepcopy(timeline),
                    "target_pr": {"is_pr": False, "number": 341, "state": "closed", "head_sha": None},
                    "error": None,
                },
                "human_visual_audio_ux": {
                    "completion_comment": ux_comp,
                    "activation_comment": None,
                    "issue_comments": copy.deepcopy(timeline),
                    "target_pr": {"is_pr": False, "number": 341, "state": "closed", "head_sha": None},
                    "error": None,
                },
                "originating_issue": {
                    "number": 341,
                    "kind": "issue",
                    "state": "closed",
                    "has_waiting_label": False,
                    "issue_comments": copy.deepcopy(timeline),
                    "error": None,
                },
                "linked_open_implementation_prs": [],
                "labeled_cleanup_targets": [],
                "target_discovery_error": None,
            }

        res_sep_ok = self.verifier.validate_m13_completion_evidence(
            post_same_issue,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"manual_handoff_observations": _shared_issue_separate_criteria}
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_sep_ok["status"], "complete", res_sep_ok)
        self.assertTrue(res_sep_ok["manual_handoff_verified"])

        res_unscoped_rej = self.verifier.validate_m13_completion_evidence(
            post_same_issue,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {
                    "manual_handoff_observations": lambda m, s: _shared_issue_separate_criteria(
                        m, s, add_unscoped_rej=True
                    )
                }
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_unscoped_rej["status"], "pending_manual_handoff")
        self.assertFalse(res_unscoped_rej["manual_handoff_verified"])



    def test_negative_control_20_manual_handoff_complete_target_set_discovery_and_reconciliation(self) -> None:
        """Finding 4957945716: _observe_manual_criteria and _evaluate_manual_handoff MUST discover
        and reconcile the COMPLETE .github/manual-testing-handoff.json target set for originating
        issue #341 (originating issue #341 + EVERY linked open implementation PR + EVERY labeled
        cleanup target, even if closed/superseded) before clearing the aggregate manual hold."""
        repo_name = "laqieer/fireemblem8-expansion"
        post_issue_only = self._valid_post_merge_evidence()
        master_sha = post_issue_only["master_commit"]
        advanced_head_h2 = "fedcba9876543210fedcba9876543210fedcba98"
        other_artifact_sha = "f0e1d2c3b4a5968778695a4b3c2d1e0ff0e1d2c3b4a5968778695a4b3c2d1e0f"
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        # Point BOTH submitted manual criteria to originating issue #341 so any failure on a
        # linked open PR (#555) or closed/superseded labeled cleanup PR (#556) MUST be caught by
        # complete target-set discovery rather than by submitted completion URLs alone!
        post_issue_only["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post_issue_only["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )

        orig_act_raw = {
            "id": 123456700,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:05:00Z",
        }
        orig_comp_raw = {
            "id": 123456789,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Verified both physical GBA SP hardware and visual/audio/UX on #341.",
            ),
            "created_at": "2026-06-01T00:15:00Z",
        }
        pr555_act_raw = {
            "id": 555001,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-555001",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }
        pr555_comp_raw = {
            "id": 555002,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-555002",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Verified both physical GBA SP hardware and visual/audio/UX on PR #555.",
            ),
            "created_at": "2026-06-01T00:16:00Z",
        }
        pr555_rej_issue_raw = {
            "id": 555003,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-555003",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                outcome="rejected",
                actual_result="Owner rejected PR #555 due to BGM loop click.",
                evidence_url=None,
            ),
            "created_at": "2026-06-01T00:25:00Z",
        }
        pr555_rej_review_raw = {
            "id": 555009,
            "pull_request_url": f"https://api.github.com/repos/{repo_name}/pulls/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#discussion_r555009",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="rejected",
                actual_result="Owner rejected PR #555 in inline review after hardware glitch.",
                evidence_url=None,
            ),
            "created_at": "2026-06-01T00:26:00Z",
        }
        pr556_comp_raw = {
            "id": 556002,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/556",
            "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556002",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Superseded PR #556 cleanup recorded after acceptance on final commit.",
            ),
            "created_at": "2026-06-01T00:18:00Z",
        }

        class _TargetSetGitHub(_HtmlFixtureGitHub):
            def graphql(self, _query: str, _variables: dict | None = None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
            def __init__(
                self,
                *,
                timeline_341: list[dict],
                prs: dict[int, dict],
                pr_issue_comments: dict[int, list[dict]],
                pr_review_comments: dict[int, list[dict]],
                pr_timelines: dict[int, list[dict]] | None = None,
                orig_labels: list[dict] | None = None,
                orig_assignees: list[dict] | None = None,
            ):
                super().__init__(REPO_ROOT)
                self._timeline_341 = timeline_341
                self._prs = prs
                self._pr_ic = pr_issue_comments
                self._pr_rc = pr_review_comments
                self._pr_tl = pr_timelines or {}
                self._orig_labels = list(orig_labels) if orig_labels is not None else []
                self._orig_assignees = list(orig_assignees) if orig_assignees is not None else []
                self.seen: list[str] = []

            def request(self, endpoint: str):
                self.seen.append(endpoint)
                path, _, _ = endpoint.partition("?")
                if path == f"repos/{repo_name}/issues/341":
                    return {
                        "number": 341,
                        "state": "open",
                        "labels": copy.deepcopy(self._orig_labels),
                        "assignees": copy.deepcopy(self._orig_assignees),
                    }
                if path == f"repos/{repo_name}/issues/341/timeline":
                    return copy.deepcopy(self._timeline_341)
                if path == f"repos/{repo_name}/issues/comments/123456789":
                    return copy.deepcopy(orig_comp_raw)
                if path == f"repos/{repo_name}/issues/341/comments":
                    return [copy.deepcopy(orig_act_raw), copy.deepcopy(orig_comp_raw)]
                p_pref = f"repos/{repo_name}/pulls/"
                if path.startswith(p_pref):
                    rest = path.removeprefix(p_pref)
                    if rest.endswith("/comments"):
                        pnum = int(rest.removesuffix("/comments"))
                        return copy.deepcopy(self._pr_rc.get(pnum, []))
                    if rest.endswith("/reviews"):
                        return []
                    if rest.isdigit():
                        pnum = int(rest)
                        return copy.deepcopy(self._prs[pnum])
                i_pref = f"repos/{repo_name}/issues/"
                if path.startswith(i_pref) and path.endswith("/comments"):
                    pnum = int(path.removeprefix(i_pref).removesuffix("/comments"))
                    return copy.deepcopy(self._pr_ic.get(pnum, []))
                if path.startswith(i_pref) and path.endswith("/timeline"):
                    pnum = int(path.removeprefix(i_pref).removesuffix("/timeline"))
                    return copy.deepcopy(self._pr_tl.get(pnum, []))
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        def _tl_xref(pnum: int, body: str, title: str = "Grado M13") -> dict:
            return {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": pnum,
                        "title": title,
                        "body": body,
                        "body_html": _render_fixture_html(body),
                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                        "pull_request": {"url": f"https://api.github.com/repos/{repo_name}/pulls/{pnum}"},
                    }
                },
            }

        # 20a. Negative control: Acceptance on #341 while linked open implementation PR #555 has a
        # changed head H2 != master_commit MUST keep the aggregate manual hold active (even when
        # PR #555 itself has valid activation + acceptance comments for master_commit!).
        api_head_changed = _TargetSetGitHub(
            timeline_341=[_tl_xref(555, "Closes #341.")],
            prs={
                555: {
                    "number": 555, "state": "open", "merged": False, "title": "M13 (#341)",
                    "body": "Closes #341.", "head": {"sha": advanced_head_h2},
                    "labels": [{"name": "waiting-for-manual-testing"}],
                }
            },
            pr_issue_comments={555: [pr555_act_raw, pr555_comp_raw]},
            pr_review_comments={555: []},
        )
        obs_head_changed = self.verifier._observe_manual_criteria(
            api_head_changed, repo_name, post_issue_only["manual_testing_boundary"]
        )
        self.assertEqual([p["number"] for p in obs_head_changed["linked_open_implementation_prs"]], [555])
        res_head_changed = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_head_changed}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_head_changed["status"], "pending_manual_handoff")
        self.assertFalse(res_head_changed["publish_ready_for_closure"])
        self.assertFalse(res_head_changed["manual_handoff_verified"])
        self.assertTrue(
            any("open_pr_head_changed" in b and "#555" in b for b in res_head_changed["manual_handoff"]["blockers"]),
            res_head_changed["manual_handoff"]["blockers"],
        )

        # 20b. Negative controls: Acceptance on #341 while linked open implementation PR #555 at
        # head == master_commit has:
        #   - owner outcome: rejected in issue comment stream
        #   - owner outcome: rejected in PR review comment stream (#discussion_r...)
        #   - missing completion comment (activation only)
        #   - missing activation comment (completion only)
        #   - activation with mismatched positive_artifact_sha256
        bad_act_555 = copy.deepcopy(pr555_act_raw)
        bad_act_555["body"] = self._format_activation_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
            positive_artifact_sha256=other_artifact_sha,
        )
        for label, ic_555, rc_555, expected_substr in (
            ("open_pr_issue_comment_rejected", [pr555_act_raw, pr555_comp_raw, pr555_rej_issue_raw], [], "rejected"),
            ("open_pr_review_comment_rejected", [pr555_act_raw, pr555_comp_raw], [pr555_rej_review_raw], "rejected"),
            ("open_pr_missing_completion", [pr555_act_raw], [], "missing valid owner-authored accepted completion"),
            ("open_pr_missing_activation", [pr555_comp_raw], [], "missing valid activation"),
            ("open_pr_mismatched_artifact_sha", [bad_act_555, pr555_comp_raw], [], "positive_artifact_sha256_mismatch"),
        ):
            api_bad_open = _TargetSetGitHub(
                timeline_341=[_tl_xref(555, "Closes #341.")],
                prs={
                    555: {
                        "number": 555, "state": "open", "merged": False, "title": "M13 (#341)",
                        "body": "Closes #341.", "head": {"sha": master_sha},
                        "labels": [{"name": "waiting-for-manual-testing"}],
                    }
                },
                pr_issue_comments={555: ic_555},
                pr_review_comments={555: rc_555},
            )
            obs_bad_open = self.verifier._observe_manual_criteria(
                api_bad_open, repo_name, post_issue_only["manual_testing_boundary"]
            )
            res_bad_open = self.verifier.validate_m13_completion_evidence(
                post_issue_only,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_bad_open}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_bad_open["status"], "pending_manual_handoff", label)
            self.assertFalse(res_bad_open["publish_ready_for_closure"], label)
            self.assertFalse(res_bad_open["manual_handoff_verified"], label)
            self.assertTrue(
                any(expected_substr in b for b in res_bad_open["manual_handoff"]["blockers"]),
                (label, res_bad_open["manual_handoff"]["blockers"]),
            )

        # 20c. Negative & positive control: Acceptance on #341 while a CLOSED/SUPERSEDED labeled
        # cleanup PR #556 (holding waiting-for-manual-testing) lacks its required typed completion
        # comment MUST keep the hold active; adding its owner-authored accepted completion comment
        # while STILL keeping waiting-for-manual-testing MUST STILL HOLD (manual_handoff_label_not_removed);
        # removing waiting-for-manual-testing and temporary assignee clears cleanly!
        api_cleanup_missing = _TargetSetGitHub(
            timeline_341=[_tl_xref(556, "Closes #341. Superseded draft for #341.")],
            prs={
                556: {
                    "number": 556, "state": "closed", "merged": False, "title": "Draft M13 (#341)",
                    "body": "Closes #341. Superseded draft for #341.", "head": {"sha": advanced_head_h2},
                    "labels": [{"name": "waiting-for-manual-testing"}],
                    "assignees": [],
                }
            },
            pr_issue_comments={556: []},
            pr_review_comments={556: []},
        )
        obs_cleanup_missing = self.verifier._observe_manual_criteria(
            api_cleanup_missing, repo_name, post_issue_only["manual_testing_boundary"]
        )
        self.assertEqual(obs_cleanup_missing["linked_open_implementation_prs"], [])
        self.assertEqual([c["number"] for c in obs_cleanup_missing["labeled_cleanup_targets"]], [556])
        res_cleanup_missing = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_cleanup_missing}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_cleanup_missing["status"], "pending_manual_handoff")
        self.assertFalse(res_cleanup_missing["publish_ready_for_closure"])
        self.assertFalse(res_cleanup_missing["manual_handoff_verified"])
        self.assertTrue(
            any("required_per_cleanup_target" in b and "#556" in b for b in res_cleanup_missing["manual_handoff"]["blockers"]),
            res_cleanup_missing["manual_handoff"]["blockers"],
        )

        # Even WITH accepted comment on #556, leaving waiting-for-manual-testing on #556 STILL HOLDS!
        api_cleanup_still_labeled = _TargetSetGitHub(
            timeline_341=[_tl_xref(556, "Closes #341. Superseded draft for #341.")],
            prs={
                556: {
                    "number": 556, "state": "closed", "merged": False, "title": "Draft M13 (#341)",
                    "body": "Closes #341. Superseded draft for #341.", "head": {"sha": advanced_head_h2},
                    "labels": [{"name": "waiting-for-manual-testing"}],
                    "assignees": [],
                }
            },
            pr_issue_comments={556: [pr556_comp_raw]},
            pr_review_comments={556: []},
        )
        obs_cleanup_still_labeled = self.verifier._observe_manual_criteria(
            api_cleanup_still_labeled, repo_name, post_issue_only["manual_testing_boundary"]
        )
        res_cleanup_still_labeled = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_cleanup_still_labeled}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_cleanup_still_labeled["status"], "pending_manual_handoff")
        self.assertFalse(res_cleanup_still_labeled["manual_handoff_verified"])
        self.assertTrue(
            any("manual_handoff_label_not_removed" in b and "#556" in b for b in res_cleanup_still_labeled["manual_handoff"]["blockers"]),
            res_cleanup_still_labeled["manual_handoff"]["blockers"],
        )

        # After removing waiting-for-manual-testing and temporary assignee on #556, cleanup completes!
        api_cleanup_ok = _TargetSetGitHub(
            timeline_341=[_tl_xref(556, "Closes #341. Superseded draft for #341.")],
            prs={
                556: {
                    "number": 556, "state": "closed", "merged": False, "title": "Draft M13 (#341)",
                    "body": "Closes #341. Superseded draft for #341.", "head": {"sha": advanced_head_h2},
                    "labels": [],
                    "assignees": [],
                }
            },
            pr_issue_comments={556: [pr556_comp_raw]},
            pr_review_comments={556: []},
        )
        obs_cleanup_ok = self.verifier._observe_manual_criteria(
            api_cleanup_ok,
            repo_name,
            post_issue_only["manual_testing_boundary"],
            labeled_cleanup_target_discoverer=lambda *_a: [556],
        )
        res_cleanup_ok = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_cleanup_ok}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_cleanup_ok["status"], "complete", res_cleanup_ok)
        self.assertTrue(res_cleanup_ok["manual_handoff_verified"])
        self.assertTrue(res_cleanup_ok["manual_handoff"]["targets"]["verified"])

        # 20d. Positive multi-target control: BOTH #341 AND linked open implementation PR #555 at
        # head == master_commit have valid activation + acceptance and completed label/assignee
        # cleanup, alongside an unrelated open PR #559 ('Depends on #341', unlabeled) and a closed
        # unlabeled historical PR #550 -> completes!
        api_multi_ok = _TargetSetGitHub(
            timeline_341=[
                _tl_xref(555, "Closes #341."),
                _tl_xref(559, "Depends on #341.", title="Unrelated downstream PR"),
                _tl_xref(550, "Closes #341.", title="Old closed unlabeled PR"),
            ],
            prs={
                555: {
                    "number": 555, "state": "open", "merged": False, "title": "M13 (#341)",
                    "body": "Closes #341.", "head": {"sha": master_sha},
                    "labels": [],
                    "assignees": [],
                },
                559: {
                    "number": 559, "state": "open", "merged": False, "title": "Unrelated downstream PR",
                    "body": "Depends on #341.", "head": {"sha": advanced_head_h2},
                    "labels": [],
                    "assignees": [],
                },
                550: {
                    "number": 550, "state": "closed", "merged": False, "title": "Old closed unlabeled PR",
                    "body": "Closes #341.", "head": {"sha": advanced_head_h2},
                    "labels": [],
                    "assignees": [],
                },
            },
            pr_issue_comments={555: [pr555_act_raw, pr555_comp_raw]},
            pr_review_comments={555: []},
        )
        obs_multi_ok = self.verifier._observe_manual_criteria(
            api_multi_ok, repo_name, post_issue_only["manual_testing_boundary"]
        )
        self.assertEqual([p["number"] for p in obs_multi_ok["linked_open_implementation_prs"]], [555])
        self.assertEqual(obs_multi_ok["labeled_cleanup_targets"], [])
        res_multi_ok = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_multi_ok}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_multi_ok["status"], "complete", res_multi_ok)
        self.assertTrue(res_multi_ok["publish_ready_for_closure"])
        self.assertTrue(res_multi_ok["manual_handoff_verified"])
        self.assertTrue(res_multi_ok["manual_handoff"]["targets"]["verified"])

        # 20e. Positive issue-only control (queue.issue_only_when_no_open_implementation_pr: true):
        # with linked_open_implementation_prs == [] and labeled_cleanup_targets == [], #341 alone suffices!
        api_issue_only = _TargetSetGitHub(
            timeline_341=[], prs={}, pr_issue_comments={}, pr_review_comments={},
        )
        obs_issue_only = self.verifier._observe_manual_criteria(
            api_issue_only, repo_name, post_issue_only["manual_testing_boundary"]
        )
        self.assertEqual(obs_issue_only["linked_open_implementation_prs"], [])
        self.assertEqual(obs_issue_only["labeled_cleanup_targets"], [])
        res_issue_only = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_issue_only}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_issue_only["status"], "complete", res_issue_only)
        self.assertTrue(res_issue_only["manual_handoff_verified"])

        # 20f. Fail-closed check: omitting originating_issue, linked_open_implementation_prs, or
        # labeled_cleanup_targets from manual_handoff_observations MUST keep the hold active!
        for omitted_key in ("originating_issue", "linked_open_implementation_prs", "labeled_cleanup_targets"):
            def _omit_target_key(manual_obs: dict, _sha: str, k: str = omitted_key) -> dict:
                mut = copy.deepcopy(manual_obs)
                del mut[k]
                return mut

            res_omitted = self.verifier.validate_m13_completion_evidence(
                post_issue_only,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _omit_target_key}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_omitted["status"], "pending_manual_handoff", omitted_key)
            self.assertFalse(res_omitted["manual_handoff_verified"], omitted_key)

        # 20g. Injectable linked_open_pr_discoverer & labeled_cleanup_target_discoverer hooks:
        # even when issues/341/timeline is empty, injected targets are inspected and enforced!
        api_injected = _TargetSetGitHub(
            timeline_341=[],
            prs={
                558: {
                    "number": 558, "state": "open", "merged": False, "title": "Injected open PR",
                    "body": "Work in progress", "head": {"sha": advanced_head_h2}, "labels": [],
                }
            },
            pr_issue_comments={558: []},
            pr_review_comments={558: []},
        )
        obs_injected = self.verifier._observe_manual_criteria(
            api_injected,
            repo_name,
            post_issue_only["manual_testing_boundary"],
            linked_open_pr_discoverer=lambda _api, _repo, _inum: [558],
        )
        self.assertEqual([p["number"] for p in obs_injected["linked_open_implementation_prs"]], [558])
        res_injected = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_injected}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_injected["status"], "pending_manual_handoff")
        self.assertFalse(res_injected["manual_handoff_verified"])
        self.assertTrue(any("open_pr_head_changed" in b and "#558" in b for b in res_injected["manual_handoff"]["blockers"]))

    def test_negative_control_21_provenance_breakdown_drift_rejected_in_notices_and_readme(self) -> None:
        """Finding 4958236897: check_m13_release_docs_and_registry MUST cross-check EVERY
        manifest-computed font and portrait provenance count in BOTH NOTICES.md and m13/README.md
        and raise M13VerificationError on any drift."""
        orig_notices = (REPO_ROOT / self.verifier.NOTICES_REL).read_text(encoding="utf-8")
        orig_readme = (REPO_ROOT / self.verifier.M13_DOC_REL).read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory(prefix="grado-m13-prov-doc-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            clean_notices = td / "NOTICES.clean.md"
            clean_readme = td / "README.clean.md"
            clean_notices.write_text(orig_notices, encoding="utf-8")
            clean_readme.write_text(orig_readme, encoding="utf-8")

            # Positive control: unmodified copies pass cleanly
            ok = self.verifier.check_m13_release_docs_and_registry(
                REPO_ROOT, notices_path=clean_notices, m13_doc_path=clean_readme
            )
            self.assertEqual(ok["status"], "ok")

            notices_mutations: tuple[tuple[str, str, str], ...] = (
                ("notices_wrong_fehrr_count", "`7,806 / 7,829`", "`7,805 / 7,829`"),
                ("notices_wrong_fehrr_pct", "`99.71%`", "`99.70%`"),
                ("notices_wrong_febuilder_count", "`23 / 7,829`", "`24 / 7,829`"),
                ("notices_wrong_font_bytes", "`540,204` aligned bytes", "`540,200` aligned bytes"),
                ("notices_wrong_slot_glyph_count", "`ja.system` `1,495`", "`ja.system` `1,494`"),
                ("notices_wrong_slot_fallback_count", "`8` `ja.system`", "`9` `ja.system`"),
                ("notices_wrong_total_portraits", "`31` total", "`32` total"),
                ("notices_wrong_generated_portraits", "`27` newly created", "`28` newly created"),
                ("notices_wrong_alias_count", "`4` returning FE8 characters", "`5` returning FE8 characters"),
                ("notices_missing_alias_symbol", "`Natasha`, `Knoll`", "`Natasha`"),
                ("notices_wrong_early_325_count", "the four `#325`", "the three `#325`"),
                ("notices_wrong_remaining_cast_count", "remaining `23` original Grado cast portraits", "remaining `24` original Grado cast portraits"),
            )
            for label, old_s, new_s in notices_mutations:
                self.assertIn(old_s, orig_notices, label)
                mut_path = td / f"{label}.md"
                mut_path.write_text(orig_notices.replace(old_s, new_s, 1), encoding="utf-8")
                with self.assertRaises(self.verifier.M13VerificationError, msg=label):
                    self.verifier.check_m13_release_docs_and_registry(
                        REPO_ROOT, notices_path=mut_path, m13_doc_path=clean_readme
                    )

            # Adding an inconsistent generated-portrait phrase alongside intact counts also fails
            extra_gen_notices = td / "notices_extra_28_gen.md"
            extra_gen_notices.write_text(
                orig_notices + "\nNote: 28 generated portraits shipped.\n", encoding="utf-8"
            )
            with self.assertRaises(self.verifier.M13VerificationError, msg="notices_extra_28_gen"):
                self.verifier.check_m13_release_docs_and_registry(
                    REPO_ROOT, notices_path=extra_gen_notices, m13_doc_path=clean_readme
                )

            readme_mutations: tuple[tuple[str, str, str], ...] = (
                ("readme_wrong_fehrr_credits", "`7,806 / 7,829`", "`7,805 / 7,829`"),
                ("readme_wrong_fehrr_expected_results", "`7,806` FEHRR", "`7,805` FEHRR"),
                ("readme_wrong_febuilder_credits", "`23 / 7,829`", "`24 / 7,829`"),
                ("readme_wrong_febuilder_expected_results", "`23` FEBuilderGBA fallback", "`24` FEBuilderGBA fallback"),
                ("readme_wrong_font_bytes", "`540,204` aligned bytes", "`540,200` aligned bytes"),
                ("readme_wrong_slot_glyph_count", "`ja.talk` `1,892`", "`ja.talk` `1,891`"),
                ("readme_wrong_slot_fallback_count", "`12` `ja.talk`", "`11` `ja.talk`"),
                ("readme_wrong_generated_portraits_credits", "`27` newly created", "`28` newly created"),
                ("readme_wrong_generated_portraits_expected", "`27` generated", "`28` generated"),
                ("readme_wrong_total_portraits_credits", "`31` portrait packages", "`32` portrait packages"),
                ("readme_wrong_alias_count_credits", "`4` `existing-components`", "`5` `existing-components`"),
            )
            for label, old_s, new_s in readme_mutations:
                self.assertIn(old_s, orig_readme, label)
                mut_path = td / f"{label}.md"
                mut_path.write_text(orig_readme.replace(old_s, new_s, 1), encoding="utf-8")
                with self.assertRaises(self.verifier.M13VerificationError, msg=label):
                    self.verifier.check_m13_release_docs_and_registry(
                        REPO_ROOT, notices_path=clean_notices, m13_doc_path=mut_path
                    )

    def test_negative_control_22_open_pr_both_criteria_and_historical_cleanup_own_activation_commit(self) -> None:
        """Findings 4958236805 & 4958236923:
        1) BOTH originating issue #341 AND every linked open implementation PR MUST verify ALL
           mandatory criteria (physical_gba_hardware + human_visual_audio_ux) — an open PR or #341
           with only physical_gba_hardware accepted keeps the aggregate hold active.
        2) Closed/superseded labeled cleanup PRs reconcile their completion comment against their
           OWN latest activation's (case_id, commit) rather than the later release master_commit."""
        repo_name = "laqieer/fireemblem8-expansion"
        post_issue_only = self._valid_post_merge_evidence()
        master_sha = post_issue_only["master_commit"]
        hist_old_sha = "111122223333444455556666777788889999aaaa"
        hist_other_sha = "bbbbccccddddeeeeffff00001111222233334444"
        hist_rom_sha = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        post_issue_only["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post_issue_only["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )

        orig_both_act = {
            "id": 123456700,
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
            "repo": repo_name,
            "target_number": 341,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:05:00Z",
        }
        orig_both_comp = {
            "id": 123456789,
            "url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
            "repo": repo_name,
            "target_number": 341,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Verified both physical GBA SP hardware and visual/audio/UX on #341.",
            ),
            "created_at": "2026-06-01T00:15:00Z",
        }

        def _base_obs_both_on_341() -> dict:
            shared = {
                "completion_comment": copy.deepcopy(orig_both_comp),
                "activation_comment": None,
                "issue_comments": [copy.deepcopy(orig_both_act), copy.deepcopy(orig_both_comp)],
                "target_pr": {"is_pr": False, "number": 341, "state": "open", "head_sha": None},
                "error": None,
            }
            return {
                "physical_gba_hardware": copy.deepcopy(shared),
                "human_visual_audio_ux": copy.deepcopy(shared),
                "originating_issue": {
                    "number": 341,
                    "kind": "issue",
                    "state": "open",
                    "has_waiting_label": False,
                    "assignees": [],
                    "has_temporary_assignee": False,
                    "issue_comments": [copy.deepcopy(orig_both_act), copy.deepcopy(orig_both_comp)],
                    "error": None,
                },
                "linked_open_implementation_prs": [],
                "labeled_cleanup_targets": [],
                "target_discovery_error": None,
            }

        # 22a. Finding 4958236805 negative control: #341 has BOTH criteria accepted, while linked
        # open implementation PR #555 ONLY has physical_gba_hardware accepted (missing
        # human_visual_audio_ux) -> MUST keep aggregate hold active!
        pr555_hw_only_act = {
            "id": 555101,
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-555101",
            "repo": repo_name,
            "target_number": 555,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }
        pr555_hw_only_comp = {
            "id": 555102,
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-555102",
            "repo": repo_name,
            "target_number": 555,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Verified hardware only on open PR #555; visual/audio/UX still pending.",
            ),
            "created_at": "2026-06-01T00:16:00Z",
        }
        obs_open_pr_partial = _base_obs_both_on_341()
        obs_open_pr_partial["linked_open_implementation_prs"] = [
            {
                "number": 555,
                "kind": "pr",
                "state": "open",
                "merged": False,
                "head_sha": master_sha,
                "has_waiting_label": True,
                "issue_comments": [pr555_hw_only_act, pr555_hw_only_comp],
                "error": None,
            }
        ]
        res_open_partial = self.verifier.validate_m13_completion_evidence(
            post_issue_only,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_open_pr_partial}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_open_partial["status"], "pending_manual_handoff")
        self.assertFalse(res_open_partial["publish_ready_for_closure"])
        self.assertFalse(res_open_partial["manual_handoff_verified"])
        self.assertFalse(res_open_partial["manual_handoff"]["targets"]["linked_open_implementation_prs"][0]["verified"])
        self.assertTrue(
            any("#555" in b and "human_visual_audio_ux" in b for b in res_open_partial["manual_handoff"]["blockers"]),
            res_open_partial["manual_handoff"]["blockers"],
        )

        # 22b. Finding 4958236805 negative control: originating issue #341 ONLY has
        # physical_gba_hardware accepted (missing human_visual_audio_ux on #341), even when
        # closed merged PR #555 accepted human_visual_audio_ux -> MUST keep aggregate hold active!
        post_split = self._valid_post_merge_evidence()
        def _orig_341_hw_only(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["originating_issue"]["issue_comments"] = mut["originating_issue"]["issue_comments"][:2]
            return mut

        res_orig_partial = self.verifier.validate_m13_completion_evidence(
            post_split,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _orig_341_hw_only}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_orig_partial["status"], "pending_manual_handoff")
        self.assertFalse(res_orig_partial["publish_ready_for_closure"])
        self.assertFalse(res_orig_partial["manual_handoff_verified"])
        self.assertFalse(res_orig_partial["manual_handoff"]["targets"]["originating_issue"]["verified"])
        self.assertTrue(
            any("#341" in b and "human_visual_audio_ux" in b for b in res_orig_partial["manual_handoff"]["blockers"]),
            res_orig_partial["manual_handoff"]["blockers"],
        )

        # 22c. Finding 4958236923 positive controls: closed/superseded labeled cleanup PR #556
        # whose activation & owner-authored accepted completion match historical commit
        # H_old != master_commit (both criterion-scoped narrow cleanup AND unscoped v1 activation)
        # MUST PASS cleanly!
        for label, crit_kw in (
            ("hist_narrow_hardware_only", {"manual_criterion": "physical_gba_hardware"}),
            ("hist_unscoped_v1_handoff", {}),
        ):
            pr556_act_old = {
                "id": 556201,
                "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556201",
                "repo": repo_name,
                "target_number": 556,
                "author": "github-actions[bot]",
                "body": self._format_activation_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=hist_old_sha,
                    positive_artifact_sha256=hist_rom_sha,
                    **crit_kw,
                ),
                "created_at": "2026-05-20T10:00:00Z",
            }
            pr556_comp_old = {
                "id": 556202,
                "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556202",
                "repo": repo_name,
                "target_number": 556,
                "author": "laqieer",
                "body": self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=hist_old_sha,
                    outcome="accepted",
                    actual_result="Historical superseded PR #556 cleanup completed against original activation commit.",
                    **crit_kw,
                ),
                "created_at": "2026-05-20T10:15:00Z",
            }
            obs_hist_ok = _base_obs_both_on_341()
            obs_hist_ok["labeled_cleanup_targets"] = [
                {
                    "number": 556,
                    "kind": "pr",
                    "state": "closed",
                    "merged": False,
                    "head_sha": hist_old_sha,
                    "has_waiting_label": False,
                    "assignees": [],
                    "has_temporary_assignee": False,
                    "issue_comments": [pr556_act_old, pr556_comp_old],
                    "error": None,
                }
            ]
            res_hist_ok = self.verifier.validate_m13_completion_evidence(
                post_issue_only,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_hist_ok}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_hist_ok["status"], "complete", (label, res_hist_ok))
            self.assertTrue(res_hist_ok["publish_ready_for_closure"], label)
            self.assertTrue(res_hist_ok["manual_handoff_verified"], label)
            self.assertTrue(res_hist_ok["manual_handoff"]["targets"]["labeled_cleanup_targets"][0]["verified"], label)

        # 22d. Finding 4958236923 negative controls: closed/superseded labeled cleanup PR #556
        # MUST FAIL when its completion commit differs from its own activation commit H_old
        # (including when completion mistakenly uses master_sha or another SHA), when a later
        # owner rejection follows, when authored by a non-owner, or when evidence_url is missing!
        base_pr556_act = {
            "id": 556301,
            "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556301",
            "repo": repo_name,
            "target_number": 556,
            "author": "github-actions[bot]",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                positive_artifact_sha256=hist_rom_sha,
            ),
            "created_at": "2026-05-20T10:00:00Z",
        }
        good_pr556_comp = {
            "id": 556302,
            "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556302",
            "repo": repo_name,
            "target_number": 556,
            "author": "laqieer",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Accepted on H_old.",
            ),
            "created_at": "2026-05-20T10:15:00Z",
        }
        bad_cleanup_cases: tuple[tuple[str, list[dict]], ...] = (
            (
                "completion_uses_master_instead_of_h_old",
                [
                    base_pr556_act,
                    {
                        **good_pr556_comp,
                        "body": self._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=master_sha,
                            manual_criterion="physical_gba_hardware",
                            outcome="accepted",
                            actual_result="Mismatched commit (master_sha != H_old).",
                        ),
                    },
                ],
            ),
            (
                "completion_uses_unrelated_commit_h_other",
                [
                    base_pr556_act,
                    {
                        **good_pr556_comp,
                        "body": self._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=hist_other_sha,
                            manual_criterion="physical_gba_hardware",
                            outcome="accepted",
                            actual_result="Mismatched commit (H_other != H_old).",
                        ),
                    },
                ],
            ),
            (
                "subsequent_owner_rejection_on_h_old",
                [
                    base_pr556_act,
                    good_pr556_comp,
                    {
                        "id": 556303,
                        "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556303",
                        "repo": repo_name,
                        "target_number": 556,
                        "author": "laqieer",
                        "body": self._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=hist_old_sha,
                            manual_criterion="physical_gba_hardware",
                            outcome="rejected",
                            actual_result="Owner later rejected H_old.",
                            evidence_url=None,
                        ),
                        "created_at": "2026-05-20T10:30:00Z",
                    },
                ],
            ),
            (
                "non_owner_completion_on_h_old",
                [base_pr556_act, {**good_pr556_comp, "author": "external-contributor"}],
            ),
            (
                "missing_evidence_url_on_h_old",
                [
                    base_pr556_act,
                    {
                        **good_pr556_comp,
                        "body": self._format_completion_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=hist_old_sha,
                            manual_criterion="physical_gba_hardware",
                            outcome="accepted",
                            actual_result="Missing evidence URL.",
                            evidence_url=None,
                        ),
                    },
                ],
            ),
        )
        for label, comments_556 in bad_cleanup_cases:
            obs_hist_bad = _base_obs_both_on_341()
            obs_hist_bad["labeled_cleanup_targets"] = [
                {
                    "number": 556,
                    "kind": "pr",
                    "state": "closed",
                    "merged": False,
                    "head_sha": hist_old_sha,
                    "has_waiting_label": True,
                    "issue_comments": comments_556,
                    "error": None,
                }
            ]
            res_hist_bad = self.verifier.validate_m13_completion_evidence(
                post_issue_only,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_hist_bad}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_hist_bad["status"], "pending_manual_handoff", label)
            self.assertFalse(res_hist_bad["publish_ready_for_closure"], label)
            self.assertFalse(res_hist_bad["manual_handoff_verified"], label)
            self.assertFalse(res_hist_bad["manual_handoff"]["targets"]["labeled_cleanup_targets"][0]["verified"], label)


    def test_negative_control_24_same_stream_same_second_chronological_id_ordering(self) -> None:
        """Finding 4958549339: same-stream comments sharing GitHub's second-resolution timestamp
        MUST be ordered strictly chronologically by comment ID (NOT by outcome):
          (a) Same-stream same-second rejection #100 -> fresh activation #101 -> acceptance #102 PASSES.
          (b) Same-stream same-second activation #100 -> acceptance #101 -> rejection #102 HOLDS.
          (c) Cross-stream same-second acceptance vs rejection (in either ID order) HOLDS (fail-closed)."""
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        repo_name = "laqieer/fireemblem8-expansion"
        same_ts = "2026-06-01T00:06:00Z"

        def _make_pr_comment(
            cid: int, *, kind: str, author: str, body: str, created_at: str = same_ts
        ) -> dict:
            frag = f"discussion_r{cid}" if kind == "pull_review_comment" else f"issuecomment-{cid}"
            url = f"https://github.com/{repo_name}/pull/555#{frag}"
            return {
                "id": cid,
                "kind": kind,
                "url": url,
                "html_url": url,
                "repo": repo_name,
                "target_number": 555,
                "author": author,
                "body": body,
                "created_at": created_at,
            }

        ux_act_body = self._format_activation_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="human_visual_audio_ux",
            positive_artifact_sha256=good_sha,
        )
        ux_rej_body = self._format_completion_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="human_visual_audio_ux",
            outcome="rejected",
            actual_result="Earlier visual issue found before fresh retest.",
        )
        ux_acc_body = self._format_completion_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="human_visual_audio_ux",
            outcome="accepted",
            actual_result="Retested after fresh activation; portraits, CJK text, and BGM verified.",
        )

        # 24a. Positive control: same-stream same-second rejection #100 -> fresh activation #101 ->
        # acceptance #102 MUST PASS in both issue_comment and pull_review_comment streams (even when
        # timeline list order is scrambled and with explicit activation_comment_url).
        for stream_kind in ("issue_comment", "pull_review_comment"):
            for use_explicit_act in (False, True):
                c100_rej = _make_pr_comment(100, kind=stream_kind, author="laqieer", body=ux_rej_body)
                c101_act = _make_pr_comment(101, kind=stream_kind, author="github-actions[bot]", body=ux_act_body)
                c102_acc = _make_pr_comment(102, kind=stream_kind, author="laqieer", body=ux_acc_body)

                post_a = copy.deepcopy(post)
                post_a["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = c102_acc["html_url"]
                if use_explicit_act:
                    post_a["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["activation_comment_url"] = c101_act["html_url"]

                def _mut_same_stream_pass(
                    manual_obs: dict,
                    _sha: str,
                    _rej: dict = c100_rej,
                    _act: dict = c101_act,
                    _acc: dict = c102_acc,
                    _exp: bool = use_explicit_act,
                ) -> dict:
                    mut = copy.deepcopy(manual_obs)
                    mut["human_visual_audio_ux"]["completion_comment"] = copy.deepcopy(_acc)
                    mut["human_visual_audio_ux"]["activation_comment"] = copy.deepcopy(_act) if _exp else None
                    # Intentionally scramble input order to prove chronological ID sorting.
                    mut["human_visual_audio_ux"]["issue_comments"] = [
                        copy.deepcopy(_acc), copy.deepcopy(_rej), copy.deepcopy(_act)
                    ]
                    return mut

                res_a = self.verifier.validate_m13_completion_evidence(
                    post_a,
                    active_worktree_paths=["/workspace/coordinator"],
                    delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_same_stream_pass}),
                    expected_package_files=exp_pkg_files,
                    expected_patch_sha256=exp_patch_sha,
                    expected_positive_artifact_sha256=good_sha,
                )
                label = (stream_kind, use_explicit_act)
                self.assertEqual(res_a["status"], "complete", (label, res_a))
                self.assertTrue(res_a["publish_ready_for_closure"], label)
                self.assertTrue(res_a["manual_handoff_verified"], label)
                ux_summary = res_a["manual_handoff"]["criteria"]["human_visual_audio_ux"]
                self.assertEqual(ux_summary["observed_activation_comment_id"], 101, label)
                self.assertEqual(ux_summary["observed_completion_comment_id"], 102, label)

        # Also verify the same-stream same-second rejection #100 -> activation #101 -> acceptance #102
        # scenario passes through originating_issue target reconciliation on issue #341!
        hw_act_body = self._format_activation_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="physical_gba_hardware",
            positive_artifact_sha256=good_sha,
        )
        hw_rej_body = self._format_completion_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="physical_gba_hardware",
            outcome="rejected",
            actual_result="Earlier hardware boot issue before fresh activation.",
        )
        hw_acc_body = self._format_completion_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="physical_gba_hardware",
            outcome="accepted",
            actual_result="Retested on GBA SP after fresh activation; passed.",
        )
        i100_rej = {
            "id": 100, "kind": "issue_comment", "repo": repo_name, "target_number": 341,
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-100",
            "author": "laqieer", "body": hw_rej_body, "created_at": same_ts,
        }
        i101_act = {
            "id": 101, "kind": "issue_comment", "repo": repo_name, "target_number": 341,
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-101",
            "author": "github-actions[bot]", "body": hw_act_body, "created_at": same_ts,
        }
        i102_acc = {
            "id": 102, "kind": "issue_comment", "repo": repo_name, "target_number": 341,
            "url": f"https://github.com/{repo_name}/issues/341#issuecomment-102",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-102",
            "author": "laqieer", "body": hw_acc_body, "created_at": same_ts,
        }
        post_issue_a = copy.deepcopy(post)
        post_issue_a["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = i102_acc["html_url"]

        def _mut_issue_same_stream_pass(manual_obs: dict, _sha: str) -> dict:
            mut = copy.deepcopy(manual_obs)
            mut["physical_gba_hardware"]["completion_comment"] = copy.deepcopy(i102_acc)
            mut["physical_gba_hardware"]["issue_comments"] = [i100_rej, i101_act, i102_acc]
            orig_ux_tail = copy.deepcopy(mut["originating_issue"]["issue_comments"][2:])
            mut["originating_issue"]["issue_comments"] = [i100_rej, i101_act, i102_acc, *orig_ux_tail]
            return mut

        res_issue_a = self.verifier.validate_m13_completion_evidence(
            post_issue_a,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_issue_same_stream_pass}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_issue_a["status"], "complete", res_issue_a)
        self.assertTrue(res_issue_a["manual_handoff_verified"])
        self.assertEqual(
            res_issue_a["manual_handoff"]["criteria"]["physical_gba_hardware"]["observed_activation_comment_id"],
            101,
        )

        # 24b. Same-stream same-second controls (Finding 4959232247):
        #   - Activation #100 -> acceptance #101 -> rejection #102 MUST HOLD.
        #   - Earlier activation #99 -> same-stream same-second rejection #100 -> accepted retest #102
        #     (unchanged case/commit/criteria/artifacts) MUST PASS without requiring extra reactivation!
        b100_act = _make_pr_comment(100, kind="issue_comment", author="github-actions[bot]", body=ux_act_body)
        b101_acc = _make_pr_comment(101, kind="issue_comment", author="laqieer", body=ux_acc_body)
        b102_rej = _make_pr_comment(102, kind="issue_comment", author="laqieer", body=ux_rej_body)
        b099_old_act = _make_pr_comment(
            99, kind="issue_comment", author="github-actions[bot]", body=ux_act_body, created_at="2026-06-01T00:05:00Z"
        )
        b100_rej = _make_pr_comment(100, kind="issue_comment", author="laqieer", body=ux_rej_body)
        b102_acc = _make_pr_comment(102, kind="issue_comment", author="laqieer", body=ux_acc_body)

        for label, selected_acc, tl_comments, expect_pass in (
            ("same_stream_act100_acc101_rej102", b101_acc, [b100_act, b101_acc, b102_rej], False),
            ("same_stream_old_act99_rej100_acc102_retest", b102_acc, [b099_old_act, b100_rej, b102_acc], True),
        ):
            post_b = copy.deepcopy(post)
            post_b["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = selected_acc["html_url"]

            def _mut_same_stream_case(
                manual_obs: dict,
                _sha: str,
                _sel: dict = selected_acc,
                _tl: list[dict] = tl_comments,
            ) -> dict:
                mut = copy.deepcopy(manual_obs)
                mut["human_visual_audio_ux"]["completion_comment"] = copy.deepcopy(_sel)
                mut["human_visual_audio_ux"]["issue_comments"] = copy.deepcopy(_tl)
                return mut

            res_b = self.verifier.validate_m13_completion_evidence(
                post_b,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_same_stream_case}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            if expect_pass:
                self.assertEqual(res_b["status"], "complete", (label, res_b))
                self.assertTrue(res_b["publish_ready_for_closure"], label)
                self.assertTrue(res_b["manual_handoff_verified"], label)
                self.assertEqual(
                    res_b["manual_handoff"]["criteria"]["human_visual_audio_ux"]["observed_activation_comment_id"],
                    99,
                    label,
                )
            else:
                self.assertEqual(res_b["status"], "pending_manual_handoff", label)
                self.assertFalse(res_b["publish_ready_for_closure"], label)
                self.assertFalse(res_b["manual_handoff_verified"], label)

        # 24c. Negative control: cross-stream same-second acceptance vs rejection MUST remain
        # fail-closed regardless of relative numeric ID across issue_comment and pull_review_comment!
        prior_act = _make_pr_comment(
            90, kind="issue_comment", author="github-actions[bot]", body=ux_act_body, created_at="2026-06-01T00:05:00Z"
        )
        cross_cases = (
            (
                "cross_stream_issue_acc200_vs_review_rej100",
                _make_pr_comment(200, kind="issue_comment", author="laqieer", body=ux_acc_body),
                [
                    prior_act,
                    _make_pr_comment(100, kind="pull_review_comment", author="laqieer", body=ux_rej_body),
                    _make_pr_comment(200, kind="issue_comment", author="laqieer", body=ux_acc_body),
                ],
            ),
            (
                "cross_stream_issue_acc100_vs_review_rej200",
                _make_pr_comment(100, kind="issue_comment", author="laqieer", body=ux_acc_body),
                [
                    prior_act,
                    _make_pr_comment(100, kind="issue_comment", author="laqieer", body=ux_acc_body),
                    _make_pr_comment(200, kind="pull_review_comment", author="laqieer", body=ux_rej_body),
                ],
            ),
            (
                "cross_stream_review_rej100_with_issue_act150_and_issue_acc200",
                _make_pr_comment(200, kind="issue_comment", author="laqieer", body=ux_acc_body),
                [
                    _make_pr_comment(100, kind="pull_review_comment", author="laqieer", body=ux_rej_body),
                    _make_pr_comment(150, kind="issue_comment", author="github-actions[bot]", body=ux_act_body),
                    _make_pr_comment(200, kind="issue_comment", author="laqieer", body=ux_acc_body),
                ],
            ),
        )
        for label, selected_acc, tl_comments in cross_cases:
            post_c = copy.deepcopy(post)
            post_c["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = selected_acc["html_url"]

            def _mut_cross_stream_hold(
                manual_obs: dict,
                _sha: str,
                _sel: dict = selected_acc,
                _tl: list[dict] = tl_comments,
            ) -> dict:
                mut = copy.deepcopy(manual_obs)
                mut["human_visual_audio_ux"]["completion_comment"] = copy.deepcopy(_sel)
                mut["human_visual_audio_ux"]["issue_comments"] = copy.deepcopy(_tl)
                return mut

            res_c = self.verifier.validate_m13_completion_evidence(
                post_c,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_cross_stream_hold}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_c["status"], "pending_manual_handoff", label)
            self.assertFalse(res_c["publish_ready_for_closure"], label)
            self.assertFalse(res_c["manual_handoff_verified"], label)
            self.assertTrue(
                any(
                    "ambiguous_same_second_owner_outcome" in b or "superseded by subsequent owner rejection" in b
                    for b in res_c["manual_handoff"]["criteria"]["human_visual_audio_ux"]["blockers"]
                ),
                (label, res_c["manual_handoff"]["criteria"]["human_visual_audio_ux"]["blockers"]),
            )



    def test_negative_control_27_duplicate_json_keys_rejected_in_raw_and_fenced_json(self) -> None:
        """Finding 4958818371: raw and top-level fenced JSON comment bodies containing duplicate
        keys (e.g. `"outcome": "rejected", "outcome": "accepted"`, case-variant `"Outcome"`/
        `"outcome"`, or duplicate `case_id`/`commit`) MUST be rejected via object_pairs_hook and
        retain the manual hold, while clean raw & fenced JSON without duplicates passes."""
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        other_sha = "fedcba9876543210fedcba9876543210fedcba98"
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        ev_url = self._DEFAULT_COMPLETION_EVIDENCE_URL

        dup_outcome_raw = (
            '{\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            f'  "commit": "{master_sha}",\n'
            '  "manual_criterion": "physical_gba_hardware",\n'
            '  "outcome": "rejected",\n'
            '  "outcome": "accepted",\n'
            '  "actual_result": "Contradictory duplicate outcome key.",\n'
            f'  "evidence_url": "{ev_url}"\n'
            '}'
        )
        dup_outcome_casefold_raw = (
            '{\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            f'  "commit": "{master_sha}",\n'
            '  "manual_criterion": "physical_gba_hardware",\n'
            '  "Outcome": "rejected",\n'
            '  "outcome": "accepted",\n'
            '  "actual_result": "Case-variant duplicate outcome key.",\n'
            f'  "evidence_url": "{ev_url}"\n'
            '}'
        )
        dup_case_id_raw = (
            '{\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            f'  "commit": "{master_sha}",\n'
            '  "manual_criterion": "physical_gba_hardware",\n'
            '  "outcome": "accepted",\n'
            '  "actual_result": "Duplicate case_id key.",\n'
            f'  "evidence_url": "{ev_url}"\n'
            '}'
        )
        dup_commit_raw = (
            '{\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            f'  "commit": "{master_sha}",\n'
            f'  "commit": "{other_sha}",\n'
            '  "manual_criterion": "physical_gba_hardware",\n'
            '  "outcome": "accepted",\n'
            '  "actual_result": "Duplicate conflicting commit key.",\n'
            f'  "evidence_url": "{ev_url}"\n'
            '}'
        )

        dup_cases = (
            ("raw_dup_outcome", dup_outcome_raw, "outcome"),
            ("fenced_bt_dup_outcome", f"```json\n{dup_outcome_raw}\n```\n", "outcome"),
            ("fenced_tilde_dup_outcome", f"~~~json\n{dup_outcome_raw}\n~~~\n", "outcome"),
            ("raw_dup_outcome_casefold", dup_outcome_casefold_raw, "outcome"),
            ("fenced_bt_dup_outcome_casefold", f"```json\n{dup_outcome_casefold_raw}\n```\n", "outcome"),
            ("raw_dup_case_id", dup_case_id_raw, "case_id"),
            ("fenced_bt_dup_case_id", f"```json\n{dup_case_id_raw}\n```\n", "case_id"),
            ("raw_dup_commit", dup_commit_raw, "commit"),
            ("fenced_bt_dup_commit", f"```json\n{dup_commit_raw}\n```\n", "commit"),
        )
        for label, bad_body, expected_key in dup_cases:
            bad_html = _render_fixture_html(bad_body) if label.startswith("fenced_") else None
            parsed, errs = self.verifier._parse_handoff_comment_body(bad_body, body_html=bad_html)
            self.assertTrue(
                any("duplicate JSON key" in e and expected_key in e for e in errs),
                (label, parsed, errs),
            )
            if expected_key == "outcome":
                self.assertNotEqual(parsed.get("outcome"), "accepted", (label, parsed))

            def _mut_dup_json(manual_obs: dict, _sha: str, b: str = bad_body, h: str | None = bad_html) -> dict:
                mut = copy.deepcopy(manual_obs)
                for rec in (
                    mut["physical_gba_hardware"]["completion_comment"],
                    mut["physical_gba_hardware"]["issue_comments"][1],
                    mut["originating_issue"]["issue_comments"][1],
                ):
                    rec["body"] = b
                    rec["body_html"] = h
                return mut

            res = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_dup_json}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res["status"], "pending_manual_handoff", label)
            self.assertFalse(res["publish_ready_for_closure"], label)
            self.assertFalse(res["manual_handoff_verified"], label)
            self.assertTrue(
                any("duplicate JSON key" in b for b in res["manual_handoff"]["criteria"]["physical_gba_hardware"]["blockers"]),
                (label, res["manual_handoff"]["criteria"]["physical_gba_hardware"]["blockers"]),
            )

        # Timeline reconciliation negative control: a LATER owner raw/fenced JSON comment containing
        # contradictory `"outcome": "rejected", "outcome": "accepted"` on the same timeline MUST
        # also block an earlier clean acceptance rather than being silently ignored!
        for label, later_body in (
            ("timeline_later_raw_dup_outcome", dup_outcome_raw),
            ("timeline_later_fenced_dup_outcome", f"```json\n{dup_outcome_raw}\n```\n"),
        ):
            def _mut_later_dup(manual_obs: dict, _sha: str, b: str = later_body) -> dict:
                mut = copy.deepcopy(manual_obs)
                later_c = {
                    "id": 999888,
                    "kind": "issue_comment",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 341,
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-999888",
                    "author": "laqieer",
                    "body": b,
                    "created_at": "2026-06-01T00:09:00Z",
                }
                mut["physical_gba_hardware"]["issue_comments"].append(copy.deepcopy(later_c))
                mut["originating_issue"]["issue_comments"].append(copy.deepcopy(later_c))
                return mut

            res_tl = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_later_dup}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_tl["status"], "pending_manual_handoff", label)
            self.assertFalse(res_tl["publish_ready_for_closure"], label)
            self.assertFalse(res_tl["manual_handoff_verified"], label)
            self.assertTrue(
                any(
                    "conflicting outcome declarations" in b
                    for b in res_tl["manual_handoff"]["criteria"]["physical_gba_hardware"]["blockers"]
                ),
                (label, res_tl["manual_handoff"]["criteria"]["physical_gba_hardware"]["blockers"]),
            )

        # Positive controls: clean raw JSON and clean top-level fenced JSON without duplicates PASS!
        clean_json_raw = json.dumps(
            {
                "case_id": "TC-GRADO-M13-001",
                "commit": master_sha,
                "manual_criterion": "physical_gba_hardware",
                "outcome": "accepted",
                "actual_result": "Booted patched 32 MiB ROM on GBA SP + flashcart; verified SRAM persistence.",
                "evidence_url": ev_url,
            },
            indent=2,
        )
        for label, ok_body in (
            ("clean_raw_json", clean_json_raw),
            ("clean_fenced_bt_json", f"```json\n{clean_json_raw}\n```\n"),
        ):
            def _mut_clean_json(manual_obs: dict, _sha: str, b: str = ok_body) -> dict:
                mut = copy.deepcopy(manual_obs)
                mut["physical_gba_hardware"]["completion_comment"]["body"] = b
                mut["physical_gba_hardware"]["issue_comments"][1]["body"] = b
                mut["originating_issue"]["issue_comments"][1]["body"] = b
                return mut

            res_ok = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_clean_json}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_ok["status"], "complete", (label, res_ok))
            self.assertTrue(res_ok["publish_ready_for_closure"], label)
            self.assertTrue(res_ok["manual_handoff_verified"], label)



    def test_negative_control_30_packaged_readme_includes_standalone_bps1_and_checkout_prereq(self) -> None:
        """Finding 4959232195: The staged 5-file package README.md audited by M12/M13 MUST include
        BOTH Option A standalone BPS1 patcher instructions (download-only players, no source checkout)
        AND Option B explicit fireemblem8-expansion source-checkout prerequisite, and substituting
        an old repo-only, empty, or unrelated README MUST fail the M13 package audit."""
        head_commit = self.m12._git_head_sha(REPO_ROOT)
        syn_base, syn_contract = self.m12.make_synthetic_fe8u_base()
        target_bytes = self.m12._make_synthetic_primary_target(REPO_ROOT, head_commit)

        with tempfile.TemporaryDirectory(prefix="grado-m13-pkg-readme-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            pkg_dir = td / "pkg"
            base_path = td / "syn_base.gba"
            base_path.write_bytes(syn_base)
            manifest = self.m12.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )

            readme_text = (pkg_dir / "README.md").read_text(encoding="utf-8")
            self.assertIn("Option A", readme_text)
            self.assertIn("no source checkout required", readme_text.lower())
            self.assertIn("Floating IPS / Flips", readme_text)
            self.assertIn("RomPatcher.js", readme_text)
            self.assertIn(manifest["target_rom_sha256"], readme_text)
            self.assertIn("Option B", readme_text)
            self.assertIn("source checkout", readme_text.lower())
            self.assertIn("ModuleNotFoundError", readme_text)
            self.assertIn("scripts/modernize/bps_patch.py apply", readme_text)
            self.assertIn("cd /path/to/fireemblem8-expansion && python3 -m scripts.modernize.bps_patch apply", readme_text)
            # Finding 4959606928: packaged README and m13/README.md MUST pin checkout to manifest git_commit
            # before building because resolve_build_commit embeds HEAD into ExpansionMetadata.
            checkout_cmd = f"git checkout {head_commit}"
            self.assertIn(checkout_cmd, readme_text)
            self.assertIn("resolve_build_commit", readme_text)
            self.assertIn("ExpansionMetadata", readme_text)
            self.assertLess(
                readme_text.index(checkout_cmd),
                readme_text.index("make expansion-modern-rom"),
            )

            m13_readme_text = (REPO_ROOT / "examples/restoration-of-grado/m13/README.md").read_text(encoding="utf-8")
            self.assertIn("git checkout <manifest.git_commit>", m13_readme_text)
            self.assertIn("resolve_build_commit", m13_readme_text)
            self.assertLess(
                m13_readme_text.index("git checkout <manifest.git_commit>"),
                m13_readme_text.index("make expansion-modern-rom"),
            )

            ok_res = self.verifier.check_m13_release_manifest(
                REPO_ROOT,
                package_dir=pkg_dir,
                base_rom_path=base_path,
                base_contract=syn_contract,
            )
            self.assertTrue(ok_res["m12_package_audit_passed"])
            self.assertFalse(ok_res["package_audit_eligible"])
            self.assertFalse(ok_res["release_qualified"])

            unpinned_readme = readme_text.replace(f"{checkout_cmd}\n", "").encode("utf-8")
            old_repo_only_readme = (
                "# Restoration of Grado\n"
                "```bash\n"
                "sha256sum -c SHA256SUMS.txt\n"
                "python3 -m scripts.modernize.bps_patch apply \\\n"
                "  --source /path/to/legal-fe8u-rev0.gba \\\n"
                f"  --patch {self.m12.RC_PATCH_FILENAME} \\\n"
                "  --output /path/to/restoration-of-grado-primary.gba\n"
                "```\n"
            ).encode("utf-8")

            for label, bad_bytes in (
                ("unpinned_source_build_readme", unpinned_readme),
                ("old_repo_only_readme", old_repo_only_readme),
                ("empty_readme", b""),
                ("unrelated_readme", b"# Unrelated\n"),
            ):
                with self.subTest(readme=label):
                    (pkg_dir / "README.md").write_bytes(bad_bytes)
                    (pkg_dir / "SHA256SUMS.txt").write_bytes(self.m12._format_sha256sums(pkg_dir))
                    with self.assertRaisesRegex(
                        self.verifier.M13VerificationError,
                        r"README\.md does not match deterministic RC package README renderer",
                    ):
                        self.verifier.check_m13_release_manifest(
                            REPO_ROOT,
                            package_dir=pkg_dir,
                            base_rom_path=base_path,
                            base_contract=syn_contract,
                        )

    def test_control_31_activation_rejection_accepted_retest_without_reactivation(self) -> None:
        """Finding 4959232247: Activation A -> Owner Rejection B -> Accepted Retest C for the
        unchanged (case_id, commit, criteria, artifacts) MUST pass in BOTH auto-discovery and
        explicit activation-URL modes without requiring an extra reactivation, while preserving
        subsequent-rejection and superseded-activation holds."""
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256

        rej_body = self._format_completion_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criterion="physical_gba_hardware",
            outcome="rejected",
            actual_result="First flashcart boot attempt failed due to dirty cartridge pins.",
            evidence_url=None,
        )

        # 31a. Positive controls: Activation A -> Rejection B -> Accepted Retest C passes in BOTH
        # auto-discovery mode AND explicit activation_comment_url=A mode!
        for mode_label, use_explicit_act_url in (
            ("auto_discovery", False),
            ("explicit_activation_url", True),
        ):
            ev = copy.deepcopy(post)
            if use_explicit_act_url:
                ev["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["activation_comment_url"] = (
                    "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700"
                )

            def _mut_a_b_c(manual_obs: dict, _sha: str, with_explicit: bool = use_explicit_act_url) -> dict:
                mut = copy.deepcopy(manual_obs)
                act_a = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
                rej_b = {
                    "id": 123456750,
                    "kind": "issue_comment",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 341,
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456750",
                    "author": "laqieer",
                    "body": rej_body,
                    "created_at": "2026-06-01T00:10:00Z",
                }
                acc_c = copy.deepcopy(mut["physical_gba_hardware"]["completion_comment"])
                mut["physical_gba_hardware"]["issue_comments"] = [act_a, rej_b, acc_c]
                if with_explicit:
                    mut["physical_gba_hardware"]["activation_comment"] = copy.deepcopy(act_a)
                mut["originating_issue"]["issue_comments"] = [
                    act_a,
                    copy.deepcopy(rej_b),
                    acc_c,
                    *mut["originating_issue"]["issue_comments"][2:],
                ]
                return mut

            res = self.verifier.validate_m13_completion_evidence(
                ev,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_a_b_c}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res["status"], "complete", (mode_label, res))
            self.assertTrue(res["publish_ready_for_closure"], mode_label)
            self.assertTrue(res["manual_handoff_verified"], mode_label)
            self.assertEqual(
                res["manual_handoff"]["criteria"]["physical_gba_hardware"]["observed_activation_comment_id"],
                123456700,
                mode_label,
            )

        # 31b. Negative controls: Activation A -> Acceptance B -> Rejection C MUST STILL HOLD in
        # BOTH auto-discovery and explicit activation-URL modes!
        for mode_label, use_explicit_act_url in (
            ("auto_discovery_later_rejection", False),
            ("explicit_activation_url_later_rejection", True),
        ):
            ev = copy.deepcopy(post)
            if use_explicit_act_url:
                ev["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["activation_comment_url"] = (
                    "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700"
                )

            def _mut_a_acc_rej(manual_obs: dict, _sha: str, with_explicit: bool = use_explicit_act_url) -> dict:
                mut = copy.deepcopy(manual_obs)
                act_a = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
                acc_b = copy.deepcopy(mut["physical_gba_hardware"]["completion_comment"])
                rej_c = {
                    "id": 123456900,
                    "kind": "issue_comment",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 341,
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456900",
                    "author": "laqieer",
                    "body": rej_body,
                    "created_at": "2026-06-01T00:25:00Z",
                }
                mut["physical_gba_hardware"]["issue_comments"] = [act_a, acc_b, rej_c]
                if with_explicit:
                    mut["physical_gba_hardware"]["activation_comment"] = copy.deepcopy(act_a)
                mut["originating_issue"]["issue_comments"] = [
                    act_a,
                    acc_b,
                    copy.deepcopy(rej_c),
                    *mut["originating_issue"]["issue_comments"][2:],
                ]
                return mut

            res = self.verifier.validate_m13_completion_evidence(
                ev,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_a_acc_rej}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res["status"], "pending_manual_handoff", mode_label)
            self.assertFalse(res["publish_ready_for_closure"], mode_label)
            self.assertFalse(res["manual_handoff_verified"], mode_label)

        # 31c. Negative control: superseded activation STILL holds (Activation A -> Rejection B ->
        # Accepted Retest C -> Renewed Activation D, AND explicit stale A1 when A2 exists)!
        for mode_label, use_explicit_act_url, add_after_acc in (
            ("auto_discovery_renewed_act_after_acc", False, True),
            ("explicit_stale_act_before_renewed_act", True, False),
        ):
            ev = copy.deepcopy(post)
            if use_explicit_act_url:
                ev["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["activation_comment_url"] = (
                    "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456700"
                )

            def _mut_superseded(
                manual_obs: dict,
                _sha: str,
                with_explicit: bool = use_explicit_act_url,
                after_acc: bool = add_after_acc,
            ) -> dict:
                mut = copy.deepcopy(manual_obs)
                act_a1 = copy.deepcopy(mut["physical_gba_hardware"]["issue_comments"][0])
                rej_b = {
                    "id": 123456750,
                    "kind": "issue_comment",
                    "repo": "laqieer/fireemblem8-expansion",
                    "target_number": 341,
                    "html_url": "https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-123456750",
                    "author": "laqieer",
                    "body": rej_body,
                    "created_at": "2026-06-01T00:10:00Z",
                }
                acc_c = copy.deepcopy(mut["physical_gba_hardware"]["completion_comment"])
                act_a2 = copy.deepcopy(act_a1)
                act_a2["id"] = 123456950 if after_acc else 123456770
                act_a2["html_url"] = f"https://github.com/laqieer/fireemblem8-expansion/issues/341#issuecomment-{act_a2['id']}"
                act_a2["created_at"] = "2026-06-01T00:25:00Z" if after_acc else "2026-06-01T00:12:00Z"
                tl = [act_a1, rej_b, acc_c, act_a2] if after_acc else [act_a1, rej_b, act_a2, acc_c]
                mut["physical_gba_hardware"]["issue_comments"] = tl
                if with_explicit:
                    mut["physical_gba_hardware"]["activation_comment"] = copy.deepcopy(act_a1)
                mut["originating_issue"]["issue_comments"] = [
                    *copy.deepcopy(tl),
                    *mut["originating_issue"]["issue_comments"][2:],
                ]
                return mut

            res = self.verifier.validate_m13_completion_evidence(
                ev,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_superseded}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res["status"], "pending_manual_handoff", mode_label)
            self.assertFalse(res["manual_handoff_verified"], mode_label)
            self.assertTrue(
                any(
                    "superseded_activation" in b
                    for b in res["manual_handoff"]["criteria"]["physical_gba_hardware"]["blockers"]
                ),
                (mode_label, res["manual_handoff"]["criteria"]["physical_gba_hardware"]["blockers"]),
            )

    def test_negative_control_32_make_env_scrubbed_and_dry_run_rcc_rejected(self) -> None:
        """Finding 4959606833: observe_m13_authoritative_delivery MUST clear inherited Make
        execution-control env vars (MAKEFLAGS, MFLAGS, GNUMAKEFLAGS, MAKEOVERRIDES, MAKELEVEL,
        MAKEFILES) before running `make remote-completion-check`, AND MUST require the exact
        `Remote completion gate passed: <40-hex-sha>` stdout line with zero HEAD fallback so
        dry-run / non-executing exit-0 runs cannot pass or trigger worktree cleanup apply."""
        if not (sys.platform == "linux" and pathlib.Path("/proc/self/mountinfo").is_file()):
            return

        with tempfile.TemporaryDirectory(prefix="grado-m13-makeflags-", dir=self.build_dir) as td_str:
            sandbox = pathlib.Path(td_str).resolve()
            root = sandbox / "repo"
            wt_completed = sandbox / "wt-completed"
            wt_active = sandbox / "wt-active"
            root.mkdir()

            def _git(cwd: pathlib.Path, *args: str) -> str:
                env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
                env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
                return subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
                    env=env, capture_output=True, text=True, check=True,
                ).stdout.strip()

            _git(root, "init", "-q", "-b", "master")
            _git(root, "config", "user.email", "m13-makeflags@example.invalid")
            _git(root, "config", "user.name", "M13 Makeflags")
            _git(root, "config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("base\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "base")

            _git(root, "worktree", "add", "-qb", "completed-topic", str(wt_completed))
            (wt_completed / "README.txt").write_text("done\n", encoding="utf-8")
            _git(wt_completed, "commit", "-qam", "completed work")
            head_sha = _git(wt_completed, "rev-parse", "HEAD")
            _git(root, "merge", "-q", "--no-ff", "completed-topic", "-m", "merge completed")
            merge_sha = _git(root, "rev-parse", "HEAD")
            _git(root, "worktree", "add", "-qb", "active-topic", str(wt_active))

            repo_name = "laqieer/fireemblem8-expansion"
            _git(root, "remote", "add", "origin", f"https://github.com/{repo_name}.git")
            _git(root, "update-ref", "refs/remotes/origin/master", merge_sha)

            class _MakeGateGitHub(_DeterministicWorktreeGitHub):
                def __init__(self, r: pathlib.Path):
                    super().__init__(r, repo_name, head_sha, merge_sha, branch="completed-topic")

                def request(self, endpoint: str):
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/releases":
                        return []
                    d_prefix = f"repos/{GradoM13PublishTests.verifier.DESIGN_REPO_NAME}/pulls/"
                    if path.startswith(d_prefix) and path.removeprefix(d_prefix).isdigit():
                        pr_num = int(path.removeprefix(d_prefix))
                        return {
                            "number": pr_num, "state": "closed", "merged": True, "base": {"ref": "main"},
                            "merge_commit_sha": "11223344556677889900aabbccddeeff00112233",
                            "merged_at": "2026-06-01T00:00:00Z",
                        }
                    i_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(i_prefix) and path.removeprefix(i_prefix).isdigit():
                        pr_num = int(path.removeprefix(i_prefix))
                        if pr_num != 101:
                            return {
                                "number": pr_num, "state": "closed", "merged": True,
                                "head": {"sha": head_sha}, "base": {"ref": "master"},
                                "merge_commit_sha": merge_sha, "merged_at": "2026-06-01T00:00:00Z",
                            }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                {
                                    "event": "commented", "user": {"login": "laqieer"},
                                    "body": f"Completed and merged in {GradoM13PublishTests.verifier.DESIGN_REPO_NAME}#{d_pr}.",
                                }
                            ]
                        i_pr = 1000 + num
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": i_pr, "title": f"Deliver #{num}", "body": f"Closes #{num}",
                                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                                        "pull_request": {
                                            "url": f"https://api.github.com/repos/{repo_name}/pulls/{i_pr}",
                                            "merged_at": "2026-06-01T00:00:00Z",
                                        },
                                    }
                                },
                            }
                        ]
                    if path.startswith(prefix) and path.removeprefix(prefix).isdigit():
                        return {"number": int(path.removeprefix(prefix)), "state": "closed", "state_reason": "completed"}
                    return super().request(endpoint)

            orig_iterdir = pathlib.Path.iterdir

            def _owned_procs(path_obj: pathlib.Path):
                if path_obj == pathlib.Path("/proc"):
                    return iter([path_obj / str(os.getpid())])
                return orig_iterdir(path_obj)

            poisoned_make_env = {
                "MAKEFLAGS": "n",
                "MFLAGS": "-n",
                "GNUMAKEFLAGS": "-n",
                "MAKEOVERRIDES": "FOO=1",
                "MAKELEVEL": "3",
                "MAKEFILES": "/nonexistent.mk",
            }
            ev_post = self._valid_post_merge_evidence(master_commit=merge_sha, master_build_run_id=202)
            ev_post["worktree_cleanup"] = {
                "mode": "dry-run",
                "repository": repo_name,
                "results": [
                    {
                        "path": str(root), "decision": "retained",
                        "reasons": ["current, source, repository, home, or ancestor path is protected"],
                        "allocated_bytes": None,
                    },
                    {
                        "path": str(wt_active), "decision": "retained",
                        "reasons": ["explicitly preserved active workspace"],
                        "allocated_bytes": None,
                    },
                ],
            }

            # 32a. Intercepted make call verifies child env scrubs ALL inherited Make control vars
            # AND exit-0 dry-run / non-pass-line stdout returns passed=False, checked_commit=None,
            # skipping worktree cleanup application!
            real_run = subprocess.run
            dry_run_outputs = (
                ("make_n_recipe_echo", 'set -eu; printf \'Remote completion gate passed: %s (%s)\\n\' "$head_sha" "$repo"\n'),
                ("empty_stdout", ""),
                ("prefixed_echo_not_pass_line", f"echo Remote completion gate passed: {merge_sha} ({repo_name})\n"),
            )
            for label, fake_stdout in dry_run_outputs:
                captured_make_envs: list[dict[str, str]] = []
                captured_make_cmds: list[list[str]] = []
                apply_calls = 0

                def _spy_apply(*_a, **_kw):
                    nonlocal apply_calls
                    apply_calls += 1
                    raise AssertionError(f"apply runner MUST NOT run on dry-run rcc ({label})")

                def _intercept_make(cmd, _out=fake_stdout, **kwargs):
                    if isinstance(cmd, list) and cmd and cmd[0] == "make":
                        captured_make_cmds.append(list(cmd))
                        captured_make_envs.append(dict(kwargs.get("env") or {}))
                        return subprocess.CompletedProcess(cmd, 0, stdout=_out, stderr="")
                    return real_run(cmd, **kwargs)

                with patch.dict(os.environ, poisoned_make_env, clear=False), patch.object(
                    pathlib.Path, "iterdir", _owned_procs
                ), patch.object(self.verifier.subprocess, "run", side_effect=_intercept_make):
                    obs = self.verifier.observe_m13_authoritative_delivery(
                        root,
                        merge_sha,
                        202,
                        preserve_worktree_paths=[root, wt_active],
                        apply_worktree_cleanup_targets=[wt_completed],
                        worktree_apply_runner=_spy_apply,
                        github_adapter=_MakeGateGitHub(root),
                    )

                self.assertEqual(len(captured_make_cmds), 1, label)
                self.assertEqual(
                    captured_make_cmds[0],
                    ["make", "--no-print-directory", "remote-completion-check"],
                    label,
                )
                child_env = captured_make_envs[0]
                for var in ("MAKEFLAGS", "MFLAGS", "GNUMAKEFLAGS", "MAKEOVERRIDES", "MAKELEVEL", "MAKEFILES"):
                    self.assertNotIn(var, child_env, (label, var))

                rcc = obs["remote_completion_check"]
                self.assertIs(rcc["passed"], False, (label, rcc))
                self.assertIsNone(rcc["checked_commit"], (label, rcc))
                self.assertEqual(apply_calls, 0, label)
                self.assertTrue(
                    obs["worktree_cleanup_observation"]["apply_skipped_due_to_completion_gate_failure"],
                    label,
                )
                self.assertTrue(wt_completed.is_dir(), label)

                res = self.verifier.validate_m13_completion_evidence(
                    ev_post,
                    repo_root=REPO_ROOT,
                    active_worktree_paths=[root, wt_active],
                    delivery_observer=lambda *_a, **_kw: obs,
                )
                self.assertEqual(res["status"], "pending_authoritative_delivery", label)
                self.assertIs(res["remote_completion_check_passed"], False, label)
                self.assertFalse(res["publish_ready_for_closure"], label)

            # 32b. LIVE real GNU `make` execution (no subprocess mock!) under inherited
            # MAKEFLAGS=n and GNUMAKEFLAGS=-n proves the recipe actually executes rather than
            # silently dry-running to exit 0.
            fail_marker = root / "executed_fail.marker"
            (root / "Makefile").write_text(
                ".PHONY: remote-completion-check\n"
                "remote-completion-check:\n"
                "\t@touch executed_fail.marker; echo 'error: simulated dirty master' >&2; exit 1\n",
                encoding="utf-8",
            )
            live_apply_calls = 0

            def _spy_live_apply(*_a, **_kw):
                nonlocal live_apply_calls
                live_apply_calls += 1
                raise AssertionError("apply runner MUST NOT run when live make remote-completion-check fails")

            with patch.dict(os.environ, poisoned_make_env, clear=False), patch.object(
                pathlib.Path, "iterdir", _owned_procs
            ):
                obs_live_fail = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    preserve_worktree_paths=[root, wt_active],
                    apply_worktree_cleanup_targets=[wt_completed],
                    worktree_apply_runner=_spy_live_apply,
                    github_adapter=_MakeGateGitHub(root),
                )
            self.assertTrue(fail_marker.is_file(), "scrubbed make must execute recipe despite inherited MAKEFLAGS=n")
            self.assertIs(obs_live_fail["remote_completion_check"]["passed"], False)
            self.assertNotEqual(obs_live_fail["remote_completion_check"]["exit_code"], 0)
            self.assertIsNone(obs_live_fail["remote_completion_check"]["checked_commit"])
            self.assertEqual(live_apply_calls, 0)
            self.assertTrue(
                obs_live_fail["worktree_cleanup_observation"]["apply_skipped_due_to_completion_gate_failure"]
            )
            self.assertTrue(wt_completed.is_dir())

            # Positive live check under the same inherited MAKEFLAGS=n / GNUMAKEFLAGS=-n:
            # when the recipe executes and emits the exact pass line, checked_commit binds to stdout.
            pass_marker = root / "executed_pass.marker"
            (root / "Makefile").write_text(
                ".PHONY: remote-completion-check\n"
                "remote-completion-check:\n"
                f"\t@touch executed_pass.marker; printf 'Remote completion gate passed: {merge_sha} ({repo_name})\\n'\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, poisoned_make_env, clear=False), patch.object(
                pathlib.Path, "iterdir", _owned_procs
            ):
                obs_live_pass = self.verifier.observe_m13_authoritative_delivery(
                    root,
                    merge_sha,
                    202,
                    preserve_worktree_paths=[root, wt_active],
                    github_adapter=_MakeGateGitHub(root),
                )
            self.assertTrue(pass_marker.is_file(), "scrubbed make must execute recipe despite inherited MAKEFLAGS=n")
            self.assertIs(obs_live_pass["remote_completion_check"]["passed"], True)
            self.assertEqual(obs_live_pass["remote_completion_check"]["exit_code"], 0)
            self.assertEqual(obs_live_pass["remote_completion_check"]["checked_commit"], merge_sha)

    def test_control_33_design_repo_312_and_369_owner_closure_comments_and_counts(self) -> None:
        """Finding 4959883452: BOTH #312 (Design#1, issuecomment-6555090082) AND sibling #369
        (Design#2, issuecomment-6578139418) belong to DESIGN_REPO_DEPENDENT_ISSUES (10 Design +
        22 Implementation = 32), recognizing all recorded owner Design closure comment styles
        while rejecting WIP comments, unrelated cross-references, negated/quoted/code text, and
        non-owner comments."""
        repo_name = "laqieer/fireemblem8-expansion"
        design_repo = self.verifier.DESIGN_REPO_NAME

        expected_design = frozenset(f"#{n}" for n in (312, 317, 318, 319, 320, 321, 322, 323, 324, 369))
        self.assertEqual(self.verifier.DESIGN_REPO_DEPENDENT_ISSUES, expected_design)
        self.assertEqual(len(self.verifier.DESIGN_REPO_DEPENDENT_ISSUES), 10)
        self.assertEqual(len(self.verifier.IMPLEMENTATION_REPO_DEPENDENT_ISSUES), 22)
        self.assertEqual(
            self.verifier.DESIGN_REPO_DEPENDENT_ISSUES | self.verifier.IMPLEMENTATION_REPO_DEPENDENT_ISSUES,
            frozenset(self.verifier.REQUIRED_DEPENDENT_ISSUES),
        )
        self.assertEqual(
            self.verifier.DESIGN_REPO_DEPENDENT_ISSUES & self.verifier.IMPLEMENTATION_REPO_DEPENDENT_ISSUES,
            frozenset(),
        )

        # Verbatim owner closure comments recorded on #312 (issuecomment-6555090082) and
        # #369 (issuecomment-6578139418), plus #317 style.
        comment_312_verbatim = (
            "Completed the documentation-only contract reconciliation in\n"
            "[laqieer/Restoration_of_Grado-Design#1](https://github.com/laqieer/Restoration_of_Grado-Design/pull/1).\n"
            "Exact candidate `dcaf0279423fe98cfe2e3a3e11462ae440a92f8d` was immediately\n"
            "owner-pushed and merged autonomously to main\n"
            "`bb09e7766574aea5e3262c9abf8f062d7a42d117`.\n\n"
            "The original bound architecture disposition and independent source reviews are retained in the\n"
            "[canonical private evidence](https://github.com/laqieer/Restoration_of_Grado-Design/pull/1#issuecomment-6532249847).\n"
        )
        comment_369_verbatim = (
            "Completed the **owning source-contract update**, not the native game.\n\n"
            "laqieer/Restoration_of_Grado-Design#2 merged normally at13:12:36Z as\n"
            "`578bcc136581c52c537f0cacb0591cb840626e89`; exact GitHub main and clean/pushed\n"
            "source workspace verified. Candidate `458a8438466fc0dea5c4861a7ea117a7e8dfe851`\n"
            "was immediately owner-pushed after each task commit.\n"
            "Canonical evidence:\n"
            "https://github.com/laqieer/Restoration_of_Grado-Design/pull/2#issuecomment-6577338825\n"
        )
        comment_317_verbatim = (
            "Completed and merged in laqieer/Restoration_of_Grado-Design#3 "
            "(`dc81ff163f99b71f50b3bbc43ad58c0090cf8fa6`)."
        )

        def _xref(pr_num: int, body: str) -> dict:
            return {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": pr_num,
                        "title": f"Design PR #{pr_num}",
                        "body": body,
                        "body_html": _render_fixture_html(body),
                        "repository_url": f"https://api.github.com/repos/{design_repo}",
                        "pull_request": {
                            "url": f"https://api.github.com/repos/{design_repo}/pulls/{pr_num}",
                            "merged_at": "2026-11-01T07:39:17Z",
                        },
                    }
                },
            }

        # Positive controls for #312, #369, and #317 verbatim owner closure comments
        for inum, exp_pr, body in (
            (312, 1, comment_312_verbatim),
            (369, 2, comment_369_verbatim),
            (317, 3, comment_317_verbatim),
        ):
            tl = [
                _xref(exp_pr, f"Refs {repo_name}#{inum}."),
                _xref(99, f"Depends on {repo_name}#{inum}."),
                {"event": "commented", "user": {"login": "laqieer"}, "body": body, "body_html": _render_fixture_html(body)},
            ]
            self.assertEqual(
                self.verifier._select_dependent_issue_pr(
                    tl,
                    issue_number=inum,
                    issue_repo=repo_name,
                    expected_pr_repo=design_repo,
                    hint_pr_number=None,
                    owner_login="laqieer",
                ),
                (exp_pr, "owner_closing_comment", None),
                (inum, exp_pr),
            )
            # Unrelated hint #99 STILL rejected!
            bad_pr, _, _ = self.verifier._select_dependent_issue_pr(
                tl,
                issue_number=inum,
                issue_repo=repo_name,
                expected_pr_repo=design_repo,
                hint_pr_number=99,
                owner_login="laqieer",
            )
            self.assertIsNone(bad_pr, (inum, "bad_hint_99"))

        # Negative controls: WIP comments (actual pre-merge comments on #312 & #369), unrelated
        # cross-references, negated merge/completion, quoted/fenced/inline-code/HTML blocks,
        # and non-owner comments MUST ALL BE REJECTED!
        comment_312_wip = (
            "Delivery evidence: the design reconciliation is committed and immediately owner-pushed "
            "at 36206758de7f5abbd29305008074c380bde1e070 in laqieer/Restoration_of_Grado-Design#1. "
            "COMMENTED with zero inline findings is not a clean review, so the PR and this issue remain open."
        )
        comment_369_wip = (
            "Owner-accepted domains are now implemented in the complete owning-source update: "
            "laqieer/Restoration_of_Grado-Design#2, branch feat/accepted-outcome-domains-369."
        )
        for label, author, body in (
            ("wip_312_not_merged", "laqieer", comment_312_wip),
            ("wip_369_not_merged", "laqieer", comment_369_wip),
            ("non_owner_312", "external-user", comment_312_verbatim),
            ("non_owner_369", "external-user", comment_369_verbatim),
            ("quoted_312", "laqieer", "\n".join(f"> {ln}" for ln in comment_312_verbatim.splitlines())),
            ("quoted_369", "laqieer", "\n".join(f"> {ln}" for ln in comment_369_verbatim.splitlines())),
            ("fenced_312", "laqieer", f"```text\n{comment_312_verbatim}\n```"),
            ("tilde_fenced_369", "laqieer", f"~~~\n{comment_369_verbatim}\n~~~"),
            ("html_pre_312", "laqieer", f"<pre>{comment_312_verbatim}</pre>"),
            ("inline_code_369", "laqieer", f"Example: `Completed and merged in {design_repo}#2`."),
            ("depends_on_after_completed", "laqieer", f"Completed prep. Depends on {design_repo}#99 merged earlier."),
            ("completed_in_not_merged", "laqieer", f"Completed draft in {design_repo}#1. Not merged yet."),
            ("pr_was_not_merged", "laqieer", f"Completed update.\n\n{design_repo}#2 was not merged."),
        ):
            tl = [
                _xref(1, f"Refs {repo_name}#312."),
                _xref(2, f"Refs {repo_name}#369."),
                _xref(99, f"Refs {repo_name}#312."),
                {"event": "commented", "user": {"login": author}, "body": body, "body_html": _render_fixture_html(body)},
            ]
            pr_num, rel, err = self.verifier._select_dependent_issue_pr(
                tl,
                issue_number=312,
                issue_repo=repo_name,
                expected_pr_repo=design_repo,
                hint_pr_number=None,
                owner_login="laqieer",
            )
            self.assertIsNone(pr_num, label)
            self.assertIsNone(rel, label)
            self.assertIsNotNone(err, label)

        # End-to-end _observe_dependent_issues check in a real disposable Git repo verifying #312
        # (Design #1, verbatim 6555090082) and #369 (Design #2, verbatim 6578139418) resolve as
        # design_repo deliveries without requiring an implementation-repo PR or master Build CI.
        with tempfile.TemporaryDirectory(prefix="grado-m13-design-312-369-", dir=self.build_dir) as td_str:
            root = pathlib.Path(td_str).resolve() / "repo"
            root.mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")

            def _git(*args: str) -> str:
                return subprocess.run(
                    ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(root), *args],
                    env=env, capture_output=True, text=True, check=True,
                ).stdout.strip()

            _git("init", "-q", "-b", "master")
            _git("config", "user.email", "m13-312@example.invalid")
            _git("config", "user.name", "M13 312")
            _git("config", "commit.gpgsign", "false")
            (root / "README.txt").write_text("master\n", encoding="utf-8")
            _git("add", ".")
            _git("commit", "-qm", "master")
            master_sha = _git("rev-parse", "HEAD")
            _git("remote", "add", "origin", f"https://github.com/{repo_name}.git")

            class _Design312369GitHub(_HtmlFixtureGitHub):
                def graphql(self, _query: str, _variables: dict):
                    return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}

                def request(self, endpoint: str):
                    path, _, _ = endpoint.partition("?")
                    if path == f"repos/{repo_name}/actions/runs":
                        return {
                            "total_count": 1,
                            "workflow_runs": [
                                {
                                    "id": 7701, "run_number": 1, "run_attempt": 1,
                                    "path": wc.BUILD_PATH, "event": "push", "head_branch": "master",
                                    "head_sha": master_sha, "status": "completed", "conclusion": "success",
                                    "created_at": "2026-06-01T00:00:05Z", "updated_at": "2026-06-01T00:01:00Z",
                                    "repository": {"full_name": repo_name},
                                }
                            ],
                        }
                    d_prefix = f"repos/{design_repo}/pulls/"
                    if path.startswith(d_prefix) and path.removeprefix(d_prefix).isdigit():
                        pnum = int(path.removeprefix(d_prefix))
                        return {
                            "number": pnum, "state": "closed", "merged": True, "base": {"ref": "main"},
                            "merge_commit_sha": "bb09e7766574aea5e3262c9abf8f062d7a42d117",
                            "merged_at": "2026-11-01T07:39:17Z",
                        }
                    i_prefix = f"repos/{repo_name}/pulls/"
                    if path.startswith(i_prefix) and path.removeprefix(i_prefix).isdigit():
                        pnum = int(path.removeprefix(i_prefix))
                        return {
                            "number": pnum, "state": "closed", "merged": True, "base": {"ref": "master"},
                            "merge_commit_sha": master_sha, "merged_at": "2026-06-01T00:00:00Z",
                        }
                    prefix = f"repos/{repo_name}/issues/"
                    if path.startswith(prefix) and path.endswith("/timeline"):
                        num = int(path.removeprefix(prefix).removesuffix("/timeline"))
                        if num == 312:
                            return [
                                _xref(1, f"Refs {repo_name}#312."),
                                {"event": "commented", "user": {"login": "laqieer"}, "body": comment_312_wip},
                                {"event": "commented", "user": {"login": "laqieer"}, "body": comment_312_verbatim},
                            ]
                        if num == 369:
                            return [
                                _xref(2, f"Refs {repo_name}#369."),
                                {"event": "commented", "user": {"login": "laqieer"}, "body": comment_369_wip},
                                {"event": "commented", "user": {"login": "laqieer"}, "body": comment_369_verbatim},
                            ]
                        if f"#{num}" in GradoM13PublishTests.verifier.DESIGN_REPO_DEPENDENT_ISSUES:
                            d_pr = GradoM13PublishTests._DESIGN_ISSUE_TO_PR[num]
                            return [
                                _xref(d_pr, f"Part of {repo_name}#{num}."),
                                {
                                    "event": "commented", "user": {"login": "laqieer"},
                                    "body": f"Completed and merged in {design_repo}#{d_pr}.",
                                },
                            ]
                        return [
                            {
                                "event": "cross-referenced",
                                "source": {
                                    "issue": {
                                        "number": 1000 + num, "title": f"Deliver #{num}", "body": f"Closes #{num}.",
                                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                                        "pull_request": {
                                            "url": f"https://api.github.com/repos/{repo_name}/pulls/{1000 + num}",
                                            "merged_at": "2026-06-01T00:00:00Z",
                                        },
                                    }
                                },
                            }
                        ]
                    if path.startswith(prefix) and path.removeprefix(prefix).isdigit():
                        return {"number": int(path.removeprefix(prefix)), "state": "closed", "state_reason": "completed"}
                    raise AssertionError(f"unexpected endpoint: {endpoint}")

            repo_obj = wc.Repository(root, [root])
            observed_deps, dep_errs = self.verifier._observe_dependent_issues(
                repo_obj, _Design312369GitHub(root), master_sha
            )
            self.assertEqual(dep_errs, [])
            self.assertEqual(observed_deps["#312"]["dependency_class"], "design_repo")
            self.assertEqual(observed_deps["#312"]["delivery_pr"]["repo"], design_repo)
            self.assertEqual(observed_deps["#312"]["delivery_pr"]["number"], 1)
            self.assertEqual(observed_deps["#312"]["delivery_pr"]["relationship"], "owner_closing_comment")
            self.assertEqual(observed_deps["#369"]["dependency_class"], "design_repo")
            self.assertEqual(observed_deps["#369"]["delivery_pr"]["repo"], design_repo)
            self.assertEqual(observed_deps["#369"]["delivery_pr"]["number"], 2)
            self.assertEqual(observed_deps["#369"]["delivery_pr"]["relationship"], "owner_closing_comment")

            # Verify _evaluate_authoritative_observation accepts all 32 (10 Design + 22 Impl)
            eval_ok = self.verifier._evaluate_authoritative_observation(
                {
                    "repository": repo_name,
                    "origin_master_sha": master_sha,
                    "github_master_sha": master_sha,
                    "master_build_run": {
                        "id": 7701, "workflow_path": wc.BUILD_PATH, "event": "push",
                        "head_branch": "master", "head_sha": master_sha,
                        "status": "completed", "conclusion": "success",
                    },
                    "remote_completion_check": {
                        "command": "make remote-completion-check", "passed": True, "exit_code": 0,
                        "checked_commit": master_sha, "detail": f"Remote completion gate passed: {master_sha} ({repo_name})",
                    },
                    "dependent_issues": observed_deps,
                    "errors": [],
                },
                master_commit=master_sha,
                master_build_run_id=7701,
            )
            self.assertTrue(eval_ok["verified"], eval_ok)
            self.assertEqual(eval_ok["dependent_issues_delivery_verified"], 32)

    def test_control_34_manual_handoff_label_removal_and_temporary_assignee_cleanup(self) -> None:
        """Finding 4959883547: Manual handoff completion MUST reconcile .github/manual-testing-handoff.json
        label removal (`waiting-for-manual-testing`) and temporary-assignee (`laqieer`) cleanup
        including the independent-ownership exception (`other_ownership` + `ownership_reason`,
        rejecting `ownership_reason` when `other_ownership` is False) across originating issue #341,
        linked open implementation PRs, and cleanup PRs before granting completion."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )

        orig_act_raw = {
            "id": 123456700,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:05:00Z",
        }

        def _make_comp_raw(
            target_num: int,
            cid: int,
            *,
            is_pr: bool = False,
            other_ownership: bool | None = None,
            ownership_reason: str | None = None,
        ) -> dict:
            url_kind = "pull" if is_pr else "issues"
            return {
                "id": cid,
                "issue_url": f"https://api.github.com/repos/{repo_name}/issues/{target_num}",
                "html_url": f"https://github.com/{repo_name}/{url_kind}/{target_num}#issuecomment-{cid}",
                "user": {"login": "laqieer"},
                "body": self._format_completion_comment(
                    case_id="TC-GRADO-M13-001",
                    commit=master_sha,
                    manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                    outcome="accepted",
                    actual_result=f"Verified hardware and visual/audio/UX on #{target_num}.",
                    other_ownership=other_ownership,
                    ownership_reason=ownership_reason,
                ),
                "created_at": "2026-06-01T00:15:00Z",
            }

        pr555_act_raw = {
            "id": 555001,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-555001",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }

        def _tl_xref(pnum: int, body: str) -> dict:
            return {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": pnum,
                        "title": f"M13 PR #{pnum}",
                        "body": body,
                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                        "pull_request": {"url": f"https://api.github.com/repos/{repo_name}/pulls/{pnum}"},
                    }
                },
            }

        class _CleanupStateGitHub(_HtmlFixtureGitHub):
            def graphql(self, _query: str, _variables: dict | None = None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
            def __init__(
                self,
                *,
                orig_labels: list[dict],
                orig_assignees: list[dict],
                orig_comp: dict,
                timeline_341: list[dict] | None = None,
                prs: dict[int, dict] | None = None,
                pr_comments: dict[int, list[dict]] | None = None,
            ):
                super().__init__(REPO_ROOT)
                self._orig_labels = orig_labels
                self._orig_assignees = orig_assignees
                self._orig_comp = orig_comp
                self._timeline_341 = timeline_341 or []
                self._prs = prs or {}
                self._pr_comments = pr_comments or {}

            def request(self, endpoint: str):
                path, _, _ = endpoint.partition("?")
                if path == f"repos/{repo_name}/issues/341":
                    return {
                        "number": 341,
                        "state": "open",
                        "labels": copy.deepcopy(self._orig_labels),
                        "assignees": copy.deepcopy(self._orig_assignees),
                    }
                if path == f"repos/{repo_name}/issues/341/timeline":
                    return copy.deepcopy(self._timeline_341)
                if path == f"repos/{repo_name}/issues/comments/123456789":
                    return copy.deepcopy(self._orig_comp)
                if path == f"repos/{repo_name}/issues/341/comments":
                    return [copy.deepcopy(orig_act_raw), copy.deepcopy(self._orig_comp)]
                p_pref = f"repos/{repo_name}/pulls/"
                if path.startswith(p_pref):
                    rest = path.removeprefix(p_pref)
                    if rest.endswith("/comments") or rest.endswith("/reviews"):
                        return []
                    if rest.isdigit():
                        return copy.deepcopy(self._prs[int(rest)])
                i_pref = f"repos/{repo_name}/issues/"
                if path.startswith(i_pref) and path.endswith("/comments"):
                    pnum = int(path.removeprefix(i_pref).removesuffix("/comments"))
                    return copy.deepcopy(self._pr_comments.get(pnum, []))
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        def _eval_with_api(api: _CleanupStateGitHub, *, labeled_discoverer=None) -> dict:
            obs = self.verifier._observe_manual_criteria(
                api,
                repo_name,
                post["manual_testing_boundary"],
                labeled_cleanup_target_discoverer=labeled_discoverer,
            )
            return self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )

        clean_orig_comp = _make_comp_raw(341, 123456789)
        clean_pr555_comp = _make_comp_raw(555, 555002, is_pr=True)
        clean_pr556_comp = _make_comp_raw(556, 556002, is_pr=True)

        # Baseline positive: labels=[] and assignees=[] on #341 -> PASSES!
        res_clean = _eval_with_api(
            _CleanupStateGitHub(orig_labels=[], orig_assignees=[], orig_comp=clean_orig_comp)
        )
        self.assertEqual(res_clean["status"], "complete", res_clean)
        self.assertTrue(res_clean["manual_handoff_verified"])

        # (a) waiting-for-manual-testing STILL present on #341, open PR #555, or cleanup PR #556 -> HOLDS!
        res_341_label = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[{"name": "waiting-for-manual-testing"}],
                orig_assignees=[],
                orig_comp=clean_orig_comp,
            )
        )
        self.assertEqual(res_341_label["status"], "pending_manual_handoff")
        self.assertFalse(res_341_label["manual_handoff_verified"])
        self.assertTrue(
            any("manual_handoff_label_not_removed" in b for b in res_341_label["manual_handoff"]["blockers"]),
            res_341_label["manual_handoff"]["blockers"],
        )

        res_open_pr_label = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[],
                orig_assignees=[],
                orig_comp=clean_orig_comp,
                timeline_341=[_tl_xref(555, "Closes #341.")],
                prs={
                    555: {
                        "number": 555, "state": "open", "merged": False, "title": "M13 (#341)",
                        "body": "Closes #341.", "head": {"sha": master_sha},
                        "labels": [{"name": "waiting-for-manual-testing"}], "assignees": [],
                    }
                },
                pr_comments={555: [pr555_act_raw, clean_pr555_comp]},
            )
        )
        self.assertEqual(res_open_pr_label["status"], "pending_manual_handoff")
        self.assertFalse(res_open_pr_label["manual_handoff_verified"])
        self.assertTrue(
            any("manual_handoff_label_not_removed" in b and "#555" in b for b in res_open_pr_label["manual_handoff"]["blockers"]),
            res_open_pr_label["manual_handoff"]["blockers"],
        )

        res_cleanup_pr_label = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[],
                orig_assignees=[],
                orig_comp=clean_orig_comp,
                timeline_341=[_tl_xref(556, "Superseded draft for #341.")],
                prs={
                    556: {
                        "number": 556, "state": "closed", "merged": False, "title": "Draft M13 (#341)",
                        "body": "Superseded draft for #341.", "head": {"sha": master_sha},
                        "labels": [{"name": "waiting-for-manual-testing"}], "assignees": [],
                    }
                },
                pr_comments={556: [clean_pr556_comp]},
            )
        )
        self.assertEqual(res_cleanup_pr_label["status"], "pending_manual_handoff")
        self.assertFalse(res_cleanup_pr_label["manual_handoff_verified"])
        self.assertTrue(
            any("manual_handoff_label_not_removed" in b and "#556" in b for b in res_cleanup_pr_label["manual_handoff"]["blockers"]),
            res_cleanup_pr_label["manual_handoff"]["blockers"],
        )

        # (b) laqieer STILL assigned without other_ownership=True + nonblank ownership_reason -> HOLDS
        # on #341, on linked open PR #555, AND on closed linked cleanup PR #556 (even after label removal)!
        res_341_assignee = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[],
                orig_assignees=[{"login": "laqieer"}],
                orig_comp=clean_orig_comp,
            )
        )
        self.assertEqual(res_341_assignee["status"], "pending_manual_handoff")
        self.assertFalse(res_341_assignee["manual_handoff_verified"])
        self.assertTrue(
            any("temporary_assignee_not_removed" in b for b in res_341_assignee["manual_handoff"]["blockers"]),
            res_341_assignee["manual_handoff"]["blockers"],
        )

        res_open_pr_assignee = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[],
                orig_assignees=[],
                orig_comp=clean_orig_comp,
                timeline_341=[_tl_xref(555, "Closes #341.")],
                prs={
                    555: {
                        "number": 555, "state": "open", "merged": False, "title": "M13 (#341)",
                        "body": "Closes #341.", "head": {"sha": master_sha},
                        "labels": [], "assignees": [{"login": "laqieer"}],
                    }
                },
                pr_comments={555: [pr555_act_raw, clean_pr555_comp]},
            )
        )
        self.assertEqual(res_open_pr_assignee["status"], "pending_manual_handoff")
        self.assertFalse(res_open_pr_assignee["manual_handoff_verified"])
        self.assertTrue(
            any("temporary_assignee_not_removed" in b and "#555" in b for b in res_open_pr_assignee["manual_handoff"]["blockers"]),
            res_open_pr_assignee["manual_handoff"]["blockers"],
        )

        res_closed_pr_assignee = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[],
                orig_assignees=[],
                orig_comp=clean_orig_comp,
                timeline_341=[_tl_xref(556, "Closes #341.")],
                prs={
                    556: {
                        "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                        "body": "Closes #341.", "head": {"sha": master_sha},
                        "labels": [], "assignees": [{"login": "laqieer"}],
                    }
                },
                pr_comments={556: [clean_pr556_comp]},
            )
        )
        self.assertEqual(res_closed_pr_assignee["status"], "pending_manual_handoff")
        self.assertFalse(res_closed_pr_assignee["manual_handoff_verified"])
        self.assertTrue(
            any("temporary_assignee_not_removed" in b and "#556" in b for b in res_closed_pr_assignee["manual_handoff"]["blockers"]),
            res_closed_pr_assignee["manual_handoff"]["blockers"],
        )

        # (c) laqieer STILL assigned WITH other_ownership=True + nonblank ownership_reason
        # (and waiting-for-manual-testing removed) -> PASSES!
        owned_orig_comp = _make_comp_raw(
            341,
            123456789,
            other_ownership=True,
            ownership_reason="Repository owner retains ongoing release tracking ownership of #341.",
        )
        res_owned_ok = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[],
                orig_assignees=[{"login": "laqieer"}],
                orig_comp=owned_orig_comp,
            )
        )
        self.assertEqual(res_owned_ok["status"], "complete", res_owned_ok)
        self.assertTrue(res_owned_ok["manual_handoff_verified"])
        self.assertTrue(res_owned_ok["manual_handoff"]["targets"]["originating_issue"]["other_ownership"])

        # Same ownership exception on #341 while waiting-for-manual-testing is NOT removed -> STILL HOLDS!
        res_owned_still_labeled = _eval_with_api(
            _CleanupStateGitHub(
                orig_labels=[{"name": "waiting-for-manual-testing"}],
                orig_assignees=[{"login": "laqieer"}],
                orig_comp=owned_orig_comp,
            )
        )
        self.assertEqual(res_owned_still_labeled["status"], "pending_manual_handoff")
        self.assertFalse(res_owned_still_labeled["manual_handoff_verified"])
        self.assertTrue(
            any("manual_handoff_label_not_removed" in b for b in res_owned_still_labeled["manual_handoff"]["blockers"]),
            res_owned_still_labeled["manual_handoff"]["blockers"],
        )

        # other_ownership=True with missing/blank ownership_reason -> REJECTED!
        for bad_label, bad_reason in (("missing_reason", None), ("blank_reason", '""'), ("placeholder_reason", "n/a")):
            bad_owned_comp = _make_comp_raw(
                341, 123456789, other_ownership=True, ownership_reason=bad_reason
            )
            res_bad_own = _eval_with_api(
                _CleanupStateGitHub(
                    orig_labels=[],
                    orig_assignees=[{"login": "laqieer"}],
                    orig_comp=bad_owned_comp,
                )
            )
            self.assertEqual(res_bad_own["status"], "pending_manual_handoff", bad_label)
            self.assertFalse(res_bad_own["manual_handoff_verified"], bad_label)
            self.assertTrue(
                any("missing_ownership_reason" in b for b in res_bad_own["manual_handoff"]["blockers"]),
                (bad_label, res_bad_own["manual_handoff"]["blockers"]),
            )

        # (d) other_ownership=False (or omitted) with nonblank ownership_reason -> REJECTED per
        # ownership_exception.forbidden_when_false (both via completion comment AND via target_obs)!
        for bad_label, own_flag in (("false_with_reason", False), ("omitted_with_reason", None)):
            forbid_comp = _make_comp_raw(
                341,
                123456789,
                other_ownership=own_flag,
                ownership_reason="Should be rejected when other_ownership is false or omitted.",
            )
            res_forbid = _eval_with_api(
                _CleanupStateGitHub(
                    orig_labels=[],
                    orig_assignees=[],
                    orig_comp=forbid_comp,
                )
            )
            self.assertEqual(res_forbid["status"], "pending_manual_handoff", bad_label)
            self.assertFalse(res_forbid["manual_handoff_verified"], bad_label)
            self.assertTrue(
                any("forbidden_ownership_reason" in b for b in res_forbid["manual_handoff"]["blockers"]),
                (bad_label, res_forbid["manual_handoff"]["blockers"]),
            )

        # Direct target_obs ownership exception positive + negative (forbidden_when_false) controls
        def _with_target_ownership(other_own: bool, reason: str | None, *, assign_owner: bool):
            def _mut(manual_obs: dict, _sha: str) -> dict:
                m = copy.deepcopy(manual_obs)
                m["originating_issue"]["assignees"] = ["laqieer"] if assign_owner else []
                m["originating_issue"]["has_temporary_assignee"] = assign_owner
                m["originating_issue"]["other_ownership"] = other_own
                if reason is not None:
                    m["originating_issue"]["ownership_reason"] = reason
                return m
            return _mut

        res_target_own_ok = self.verifier.validate_m13_completion_evidence(
            self._valid_post_merge_evidence(),
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {
                    "manual_handoff_observations": _with_target_ownership(
                        True, "Independent release ownership of #341", assign_owner=True
                    )
                }
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_target_own_ok["status"], "complete", res_target_own_ok)
        self.assertTrue(res_target_own_ok["manual_handoff_verified"])

        res_target_own_forbid = self.verifier.validate_m13_completion_evidence(
            self._valid_post_merge_evidence(),
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {
                    "manual_handoff_observations": _with_target_ownership(
                        False, "Unexpected reason with other_ownership=False", assign_owner=False
                    )
                }
            ),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_target_own_forbid["status"], "pending_manual_handoff")
        self.assertFalse(res_target_own_forbid["manual_handoff_verified"])
        self.assertTrue(
            any("forbidden_ownership_reason" in b for b in res_target_own_forbid["manual_handoff"]["blockers"]),
            res_target_own_forbid["manual_handoff"]["blockers"],
        )

    def test_control_35_cli_json_output_preserves_surrogate_escaped_non_utf8_worktree_paths(self) -> None:
        """Finding 4959883639: CLI JSON output MUST use ensure_ascii=True (matching
        worktree_cleanup.py:948) so surrogate-escaped non-UTF-8 worktree paths emit valid UTF-8
        JSON and round-trip losslessly."""
        surrogate_path = "/tmp/wt-\udcff"
        fake_plan = {
            "status": "ok",
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "total_assessed": 1,
            "retained_count": 1,
            "eligible_count": 0,
            "removed_count": 0,
            "unapplied_eligible_paths": [],
            "fabricated_freed_bytes_present": False,
            "registered_worktree_count": 1,
            "results": [
                {
                    "path": surrogate_path,
                    "decision": "retained",
                    "reasons": ["explicitly preserved active workspace"],
                    "allocated_bytes": None,
                }
            ],
        }
        buf = io.StringIO()
        with patch.object(
            self.verifier, "check_m13_worktree_cleanup_plan", return_value=fake_plan
        ), contextlib.redirect_stdout(buf):
            rc = self.verifier.main(["check-worktree"])
        self.assertEqual(rc, 0)
        raw_stdout = buf.getvalue()
        # Must encode cleanly as strict UTF-8 (would raise UnicodeEncodeError with ensure_ascii=False!)
        encoded = raw_stdout.encode("utf-8", errors="strict")
        self.assertIn(rb"\udcff", encoded)
        parsed = json.loads(encoded.decode("utf-8"))
        self.assertEqual(parsed["results"][0]["path"], surrogate_path)

    def test_control_36_activation_edit_after_completion_requires_fresh_owner_acceptance(self) -> None:
        """Finding 4960364303: Both comment-observation helpers (_fetch_github_comment and
        _normalize_timeline_comment) MUST preserve `updated_at`, and activation/rejection ordering
        MUST use effective modification timestamps (`max(created_at, updated_at)`), rejecting any
        activation edited at or after owner acceptance (`activation_edited_after_completion`),
        rejecting malformed `updated_at` timestamps, and allowing verification only after a fresh
        owner acceptance strictly following the edit."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )

        # 36a. Live GitHub observation test: BOTH _fetch_github_comment and
        # _normalize_timeline_comment (via _observe_manual_criteria) preserve updated_at, and an
        # activation created at 09:00, accepted at 10:00, then edited at 11:00 to swap
        # positive_artifact_sha256 to good_sha MUST FAIL CLOSED in BOTH auto-discovery and
        # explicit activation_comment_url paths!
        edited_act_raw = {
            "id": 123456700,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T09:00:00Z",
            "updated_at": "2026-06-01T11:00:00Z",
        }
        old_comp_raw = {
            "id": 123456789,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Owner accepted original 09:00 artifact.",
            ),
            "created_at": "2026-06-01T10:00:00Z",
            "updated_at": "2026-06-01T10:00:00Z",
        }
        fresh_comp_raw = {
            "id": 123456890,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456890",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Owner retested and accepted the 11:00 edited artifact.",
            ),
            "created_at": "2026-06-01T11:30:00Z",
            "updated_at": "2026-06-01T11:30:00Z",
        }

        class _EditedCommentGitHub(_HtmlFixtureGitHub):
            def graphql(self, _query: str, _variables: dict | None = None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
            def __init__(self, comments_341: list[dict], by_id: dict[int, dict]):
                super().__init__(REPO_ROOT)
                self._comments_341 = comments_341
                self._by_id = by_id

            def request(self, endpoint: str):
                path, _, _ = endpoint.partition("?")
                if path == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if path == f"repos/{repo_name}/issues/341/timeline":
                    return []
                if path == f"repos/{repo_name}/issues/341/comments":
                    return copy.deepcopy(self._comments_341)
                c_pref = f"repos/{repo_name}/issues/comments/"
                if path.startswith(c_pref):
                    cid = int(path.removeprefix(c_pref))
                    return copy.deepcopy(self._by_id[cid])
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        for mode_label, use_explicit_act in (("auto_discovery", False), ("explicit_activation_url", True)):
            ev_edited = copy.deepcopy(post)
            if use_explicit_act:
                act_url = f"https://github.com/{repo_name}/issues/341#issuecomment-123456700"
                ev_edited["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["activation_comment_url"] = act_url
                ev_edited["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["activation_comment_url"] = act_url

            api_edited = _EditedCommentGitHub(
                comments_341=[edited_act_raw, old_comp_raw],
                by_id={123456700: edited_act_raw, 123456789: old_comp_raw},
            )
            obs_edited = self.verifier._observe_manual_criteria(
                api_edited, repo_name, ev_edited["manual_testing_boundary"]
            )
            # Verify BOTH observation paths preserved updated_at!
            self.assertEqual(
                obs_edited["physical_gba_hardware"]["completion_comment"]["updated_at"],
                "2026-06-01T10:00:00Z",
                mode_label,
            )
            self.assertEqual(
                obs_edited["physical_gba_hardware"]["issue_comments"][0]["updated_at"],
                "2026-06-01T11:00:00Z",
                mode_label,
            )
            if use_explicit_act:
                self.assertEqual(
                    obs_edited["physical_gba_hardware"]["activation_comment"]["updated_at"],
                    "2026-06-01T11:00:00Z",
                    mode_label,
                )

            res_edited = self.verifier.validate_m13_completion_evidence(
                ev_edited,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_edited}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_edited["status"], "pending_manual_handoff", mode_label)
            self.assertFalse(res_edited["publish_ready_for_closure"], mode_label)
            self.assertFalse(res_edited["manual_handoff_verified"], mode_label)
            self.assertTrue(
                any("activation_edited_after_completion" in b for b in res_edited["manual_handoff"]["blockers"]),
                (mode_label, res_edited["manual_handoff"]["blockers"]),
            )

            # Even editing the old 10:00 completion comment's updated_at to 11:15 MUST NOT qualify
            # the 11:00 activation edit — a fresh owner acceptance comment is required!
            old_comp_edited = dict(old_comp_raw, updated_at="2026-06-01T11:15:00Z")
            api_comp_edited = _EditedCommentGitHub(
                comments_341=[edited_act_raw, old_comp_edited],
                by_id={123456700: edited_act_raw, 123456789: old_comp_edited},
            )
            obs_comp_edited = self.verifier._observe_manual_criteria(
                api_comp_edited, repo_name, ev_edited["manual_testing_boundary"]
            )
            res_comp_edited = self.verifier.validate_m13_completion_evidence(
                ev_edited,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_comp_edited}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_comp_edited["status"], "pending_manual_handoff", mode_label)
            self.assertFalse(res_comp_edited["manual_handoff_verified"], mode_label)
            self.assertTrue(
                any("activation_edited_after_completion" in b for b in res_comp_edited["manual_handoff"]["blockers"]),
                (mode_label, res_comp_edited["manual_handoff"]["blockers"]),
            )

            # 36b. Positive control: Fresh owner acceptance posted at 11:30 strictly after the
            # 11:00 activation edit MUST PASS in BOTH auto-discovery and explicit-URL paths!
            ev_fresh = copy.deepcopy(ev_edited)
            fresh_url = f"https://github.com/{repo_name}/issues/341#issuecomment-123456890"
            ev_fresh["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = fresh_url
            ev_fresh["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = fresh_url
            api_fresh = _EditedCommentGitHub(
                comments_341=[edited_act_raw, old_comp_raw, fresh_comp_raw],
                by_id={123456700: edited_act_raw, 123456789: old_comp_raw, 123456890: fresh_comp_raw},
            )
            obs_fresh = self.verifier._observe_manual_criteria(
                api_fresh, repo_name, ev_fresh["manual_testing_boundary"]
            )
            res_fresh = self.verifier.validate_m13_completion_evidence(
                ev_fresh,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_fresh}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_fresh["status"], "complete", (mode_label, res_fresh))
            self.assertTrue(res_fresh["publish_ready_for_closure"], mode_label)
            self.assertTrue(res_fresh["manual_handoff_verified"], mode_label)

        # 36c. Same-second edit tie (activation created 09:00, edited 10:00, id=123456700;
        # completion created 10:00, id=123456789 on same stream): creation-time ID MUST NOT break
        # an edit-time tie -> MUST FAIL CLOSED!
        same_sec_edit_act = dict(edited_act_raw, updated_at="2026-06-01T10:00:00Z")
        api_same_sec = _EditedCommentGitHub(
            comments_341=[same_sec_edit_act, old_comp_raw],
            by_id={123456700: same_sec_edit_act, 123456789: old_comp_raw},
        )
        obs_same_sec = self.verifier._observe_manual_criteria(
            api_same_sec, repo_name, post["manual_testing_boundary"]
        )
        res_same_sec = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_same_sec}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_same_sec["status"], "pending_manual_handoff")
        self.assertFalse(res_same_sec["manual_handoff_verified"])
        self.assertTrue(
            any("activation_edited_after_completion" in b for b in res_same_sec["manual_handoff"]["blockers"]),
            res_same_sec["manual_handoff"]["blockers"],
        )

        # 36d. Positive controls: activation edited BEFORE acceptance (09:00 -> 09:30, accepted 10:00)
        # AND unedited activation with updated_at == created_at BOTH PASS!
        for label, act_upd in (("edited_before_acceptance", "2026-06-01T09:30:00Z"), ("unedited_equal_ts", "2026-06-01T09:00:00Z")):
            ok_act = dict(edited_act_raw, updated_at=act_upd)
            api_ok = _EditedCommentGitHub(
                comments_341=[ok_act, old_comp_raw],
                by_id={123456700: ok_act, 123456789: old_comp_raw},
            )
            obs_ok = self.verifier._observe_manual_criteria(
                api_ok, repo_name, post["manual_testing_boundary"]
            )
            res_ok = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_ok}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_ok["status"], "complete", (label, res_ok))
            self.assertTrue(res_ok["manual_handoff_verified"], label)

        # 36e. Negative controls: malformed/unparseable updated_at on activation OR completion
        # MUST fail closed!
        for bad_label, target_is_act, bad_ts in (
            ("act_bad_string", True, "not-a-timestamp"),
            ("act_empty_string", True, ""),
            ("act_naive_ts", True, "2026-06-01T09:30:00"),
            ("comp_bad_string", False, "not-a-timestamp"),
        ):
            bad_act = dict(edited_act_raw, updated_at=bad_ts if target_is_act else "2026-06-01T09:00:00Z")
            bad_comp = dict(old_comp_raw, updated_at="2026-06-01T10:00:00Z" if target_is_act else bad_ts)
            api_bad_ts = _EditedCommentGitHub(
                comments_341=[bad_act, bad_comp],
                by_id={123456700: bad_act, 123456789: bad_comp},
            )
            obs_bad_ts = self.verifier._observe_manual_criteria(
                api_bad_ts, repo_name, post["manual_testing_boundary"]
            )
            res_bad_ts = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_bad_ts}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertEqual(res_bad_ts["status"], "pending_manual_handoff", bad_label)
            self.assertFalse(res_bad_ts["manual_handoff_verified"], bad_label)

        # 36f. Sibling control: Owner comment created at 09:30, acceptance posted at 10:00, then
        # owner comment edited at 11:00 to `outcome: rejected` MUST supersede the 10:00 acceptance;
        # a fresh acceptance at 11:30 clears it!
        unedited_act = dict(edited_act_raw, updated_at="2026-06-01T09:00:00Z")
        edited_rej_raw = {
            "id": 123456710,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456710",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="rejected",
                actual_result="Edited earlier note to record hardware save corruption.",
                evidence_url=None,
            ),
            "created_at": "2026-06-01T09:30:00Z",
            "updated_at": "2026-06-01T11:00:00Z",
        }
        api_edited_rej = _EditedCommentGitHub(
            comments_341=[unedited_act, edited_rej_raw, old_comp_raw],
            by_id={123456700: unedited_act, 123456710: edited_rej_raw, 123456789: old_comp_raw},
        )
        obs_edited_rej = self.verifier._observe_manual_criteria(
            api_edited_rej, repo_name, post["manual_testing_boundary"]
        )
        res_edited_rej = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_edited_rej}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_edited_rej["status"], "pending_manual_handoff")
        self.assertFalse(res_edited_rej["manual_handoff_verified"])
        self.assertTrue(
            any("123456710" in b and "reject" in b.lower() for b in res_edited_rej["manual_handoff"]["blockers"]),
            res_edited_rej["manual_handoff"]["blockers"],
        )

        ev_after_rej = copy.deepcopy(post)
        fresh_url = f"https://github.com/{repo_name}/issues/341#issuecomment-123456890"
        ev_after_rej["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = fresh_url
        ev_after_rej["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = fresh_url
        api_after_rej = _EditedCommentGitHub(
            comments_341=[unedited_act, edited_rej_raw, old_comp_raw, fresh_comp_raw],
            by_id={123456700: unedited_act, 123456710: edited_rej_raw, 123456789: old_comp_raw, 123456890: fresh_comp_raw},
        )
        obs_after_rej = self.verifier._observe_manual_criteria(
            api_after_rej, repo_name, ev_after_rej["manual_testing_boundary"]
        )
        res_after_rej = self.verifier.validate_m13_completion_evidence(
            ev_after_rej,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_after_rej}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_after_rej["status"], "complete", res_after_rej)
        self.assertTrue(res_after_rej["manual_handoff_verified"])

        # 36g. Sibling control: two activations sharing the same effective second where one was
        # edited (A1 created 09:00 edited 10:00 vs A2 created 10:00) MUST fail closed as
        # ambiguous_same_second_latest_activation!
        act_a1_edited = dict(edited_act_raw, id=123456700, updated_at="2026-06-01T10:00:00Z")
        act_a2_new = dict(
            edited_act_raw,
            id=123456705,
            html_url=f"https://github.com/{repo_name}/issues/341#issuecomment-123456705",
            created_at="2026-06-01T10:00:00Z",
            updated_at="2026-06-01T10:00:00Z",
        )
        api_ambig_edit = _EditedCommentGitHub(
            comments_341=[act_a1_edited, act_a2_new, fresh_comp_raw],
            by_id={123456700: act_a1_edited, 123456705: act_a2_new, 123456890: fresh_comp_raw},
        )
        obs_ambig_edit = self.verifier._observe_manual_criteria(
            api_ambig_edit, repo_name, ev_after_rej["manual_testing_boundary"]
        )
        res_ambig_edit = self.verifier.validate_m13_completion_evidence(
            ev_after_rej,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_ambig_edit}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_ambig_edit["status"], "pending_manual_handoff")
        self.assertFalse(res_ambig_edit["manual_handoff_verified"])
        self.assertTrue(
            any("ambiguous_same_second_latest_activation" in b for b in res_ambig_edit["manual_handoff"]["blockers"]),
            res_ambig_edit["manual_handoff"]["blockers"],
        )

        # 36h. PR review comment stream (#discussion_r...): BOTH _fetch_github_comment
        # (pulls/comments/{id}) AND _normalize_timeline_comment (pulls/{num}/comments) preserve
        # updated_at and reject an activation review comment edited after owner acceptance!
        pr555_act_review = {
            "id": 987654100,
            "pull_request_url": f"https://api.github.com/repos/{repo_name}/pulls/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#discussion_r987654100",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T09:00:00Z",
            "updated_at": "2026-06-01T11:00:00Z",
        }
        pr555_comp_review = {
            "id": 987654200,
            "pull_request_url": f"https://api.github.com/repos/{repo_name}/pulls/555",
            "html_url": f"https://github.com/{repo_name}/pull/555#discussion_r987654200",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Owner accepted PR #555 inline review at 10:00.",
            ),
            "created_at": "2026-06-01T10:00:00Z",
            "updated_at": "2026-06-01T10:00:00Z",
        }

        class _ReviewCommentEditGitHub(_HtmlFixtureGitHub):
            def graphql(self, _query: str, _variables: dict | None = None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
            def request(self, endpoint: str):
                path, _, _ = endpoint.partition("?")
                if path == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if path == f"repos/{repo_name}/issues/341/timeline":
                    return []
                if path == f"repos/{repo_name}/issues/341/comments":
                    return [copy.deepcopy(unedited_act), copy.deepcopy(old_comp_raw)]
                if path == f"repos/{repo_name}/pulls/555":
                    return {
                        "number": 555, "state": "open", "merged": False, "title": "M13 (#341)",
                        "body": "Closes #341.", "head": {"sha": master_sha}, "labels": [], "assignees": [],
                    }
                if path == f"repos/{repo_name}/issues/555/comments":
                    return []
                if path == f"repos/{repo_name}/pulls/555/comments":
                    return [copy.deepcopy(pr555_act_review), copy.deepcopy(pr555_comp_review)]
                if path == f"repos/{repo_name}/pulls/555/reviews":
                    return []
                if path == f"repos/{repo_name}/pulls/comments/987654100":
                    return copy.deepcopy(pr555_act_review)
                if path == f"repos/{repo_name}/pulls/comments/987654200":
                    return copy.deepcopy(pr555_comp_review)
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        ev_pr_rev = copy.deepcopy(post)
        pr_rev_comp_url = f"https://github.com/{repo_name}/pull/555#discussion_r987654200"
        pr_rev_act_url = f"https://github.com/{repo_name}/pull/555#discussion_r987654100"
        for cname in ("physical_gba_hardware", "human_visual_audio_ux"):
            ev_pr_rev["manual_testing_boundary"]["criteria"][cname]["evidence_url"] = pr_rev_comp_url
            ev_pr_rev["manual_testing_boundary"]["criteria"][cname]["activation_comment_url"] = pr_rev_act_url

        obs_pr_rev = self.verifier._observe_manual_criteria(
            _ReviewCommentEditGitHub(REPO_ROOT), repo_name, ev_pr_rev["manual_testing_boundary"]
        )
        self.assertEqual(
            obs_pr_rev["physical_gba_hardware"]["activation_comment"]["updated_at"],
            "2026-06-01T11:00:00Z",
        )
        self.assertEqual(
            obs_pr_rev["physical_gba_hardware"]["issue_comments"][0]["updated_at"],
            "2026-06-01T11:00:00Z",
        )
        res_pr_rev = self.verifier.validate_m13_completion_evidence(
            ev_pr_rev,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_pr_rev}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertEqual(res_pr_rev["status"], "pending_manual_handoff")
        self.assertFalse(res_pr_rev["manual_handoff_verified"])
        self.assertTrue(
            any("activation_edited_after_completion" in b for b in res_pr_rev["manual_handoff"]["blockers"]),
            res_pr_rev["manual_handoff"]["blockers"],
        )

    def test_control_37_closed_cleanup_target_discovered_from_history_after_label_and_assignee_removal(self) -> None:
        """Finding 4960364356: Clearing `waiting-for-manual-testing` and temporary assignee `laqieer`
        from a closed/superseded linked PR MUST NOT hide its manual-handoff history. Previously
        labeled or activated cleanup targets MUST still be discovered via comment history and/or
        GitHub issue timeline `labeled`/`unlabeled` events and reconciled fail-closed, while
        unrelated historical PRs that were never labeled/activated for M13 remain excluded."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        hist_old_sha = "111122223333444455556666777788889999aaaa"
        hist_rom_sha = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )

        orig_act_raw = {
            "id": 123456700,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
            "created_at": "2026-06-01T00:05:00Z",
            "updated_at": "2026-06-01T00:05:00Z",
        }
        orig_comp_raw = {
            "id": 123456789,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                outcome="accepted",
                actual_result="Verified both criteria on #341.",
            ),
            "created_at": "2026-06-01T00:15:00Z",
            "updated_at": "2026-06-01T00:15:00Z",
        }
        pr556_act_raw = {
            "id": 556101,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/556",
            "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556101",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                positive_artifact_sha256=hist_rom_sha,
            ),
            "created_at": "2026-05-20T09:00:00Z",
            "updated_at": "2026-05-20T09:00:00Z",
        }
        pr556_rej_raw = {
            "id": 556102,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/556",
            "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556102",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                outcome="rejected",
                actual_result="Owner rejected superseded PR #556 due to flashcart freeze.",
                evidence_url=None,
            ),
            "created_at": "2026-05-20T10:00:00Z",
            "updated_at": "2026-05-20T10:00:00Z",
        }
        pr556_acc_raw = {
            "id": 556103,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/556",
            "html_url": f"https://github.com/{repo_name}/pull/556#issuecomment-556103",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Owner verified and closed out superseded PR #556 handoff.",
            ),
            "created_at": "2026-05-20T10:30:00Z",
            "updated_at": "2026-05-20T10:30:00Z",
        }

        def _tl_xref(pnum: int, body: str, title: str = "Superseded M13 PR") -> dict:
            return {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": pnum,
                        "title": title,
                        "body": body,
                        "body_html": _render_fixture_html(body),
                        "repository_url": f"https://api.github.com/repos/{repo_name}",
                        "pull_request": {"url": f"https://api.github.com/repos/{repo_name}/pulls/{pnum}"},
                    }
                },
            }

        waiting_label_history_events = [
            {"event": "labeled", "label": {"name": "waiting-for-manual-testing"}},
            {"event": "unlabeled", "label": {"name": "waiting-for-manual-testing"}},
        ]

        class _HistoryDiscoveryGitHub(_HtmlFixtureGitHub):
            def graphql(self, _query: str, _variables: dict | None = None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
            def __init__(
                self,
                *,
                timeline_341: list[dict],
                prs: dict[int, dict],
                pr_issue_comments: dict[int, list[dict]],
                pr_review_comments: dict[int, list[dict]] | None = None,
                pr_timelines: dict[int, list[dict]] | None = None,
                fail_timeline_prs: set[int] | None = None,
                fail_comment_prs: set[int] | None = None,
            ):
                super().__init__(REPO_ROOT)
                self._timeline_341 = timeline_341
                self._prs = prs
                self._pr_ic = pr_issue_comments
                self._pr_rc = pr_review_comments or {}
                self._pr_tl = pr_timelines or {}
                self._fail_tl = fail_timeline_prs or set()
                self._fail_cm = fail_comment_prs or set()

            def request(self, endpoint: str):
                path, _, _ = endpoint.partition("?")
                if path == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if path == f"repos/{repo_name}/issues/341/timeline":
                    return copy.deepcopy(self._timeline_341)
                if path == f"repos/{repo_name}/issues/comments/123456789":
                    return copy.deepcopy(orig_comp_raw)
                if path == f"repos/{repo_name}/issues/341/comments":
                    return [copy.deepcopy(orig_act_raw), copy.deepcopy(orig_comp_raw)]
                p_pref = f"repos/{repo_name}/pulls/"
                if path.startswith(p_pref):
                    rest = path.removeprefix(p_pref)
                    if rest.endswith("/comments"):
                        pnum = int(rest.removesuffix("/comments"))
                        if pnum in self._fail_cm:
                            raise wc.Retain(f"HTTP 502 error fetching pulls/{pnum}/comments")
                        return copy.deepcopy(self._pr_rc.get(pnum, []))
                    if rest.endswith("/reviews"):
                        pnum = int(rest.removesuffix("/reviews"))
                        if pnum in self._fail_cm:
                            raise wc.Retain(f"HTTP 502 error fetching pulls/{pnum}/reviews")
                        return []
                    if rest.isdigit():
                        return copy.deepcopy(self._prs[int(rest)])
                i_pref = f"repos/{repo_name}/issues/"
                if path.startswith(i_pref) and path.endswith("/comments"):
                    pnum = int(path.removeprefix(i_pref).removesuffix("/comments"))
                    if pnum in self._fail_cm:
                        raise wc.Retain(f"HTTP 502 error fetching issues/{pnum}/comments")
                    return copy.deepcopy(self._pr_ic.get(pnum, []))
                if path.startswith(i_pref) and path.endswith("/timeline"):
                    pnum = int(path.removeprefix(i_pref).removesuffix("/timeline"))
                    if pnum in self._fail_tl:
                        raise wc.Retain(f"HTTP 503 error fetching issues/{pnum}/timeline")
                    return copy.deepcopy(self._pr_tl.get(pnum, []))
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        def _eval(api: _HistoryDiscoveryGitHub) -> tuple[dict, dict]:
            obs = self.verifier._observe_manual_criteria(
                api, repo_name, post["manual_testing_boundary"]
            )
            res = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            return obs, res

        # 37a. Exact Finding 2 reproduction: accepted evidence on #341 + owner-rejected handoff on
        # linked closed PR #556 whose waiting-for-manual-testing label AND laqieer assignee were
        # ALREADY removed (tested for BOTH direct closing-keyword PR and xref-only draft PR) ->
        # MUST STILL discover #556 from history and FAIL CLOSED!
        for link_label, pr_body in (
            ("direct_closing_keyword_pr", "Closes #341."),
            ("xref_only_superseded_draft", "Superseded draft for #341."),
        ):
            api_rej_unlabeled = _HistoryDiscoveryGitHub(
                timeline_341=[_tl_xref(556, pr_body)],
                prs={
                    556: {
                        "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                        "body": pr_body, "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                    }
                },
                pr_issue_comments={556: [pr556_act_raw, pr556_rej_raw]},
                pr_timelines={556: waiting_label_history_events},
            )
            obs_rej, res_rej = _eval(api_rej_unlabeled)
            self.assertEqual([c["number"] for c in obs_rej["labeled_cleanup_targets"]], [556], link_label)
            self.assertEqual(res_rej["status"], "pending_manual_handoff", link_label)
            self.assertFalse(res_rej["publish_ready_for_closure"], link_label)
            self.assertFalse(res_rej["manual_handoff_verified"], link_label)
            self.assertTrue(
                any("#556" in b and "reject" in b.lower() for b in res_rej["manual_handoff"]["blockers"]),
                (link_label, res_rej["manual_handoff"]["blockers"]),
            )

            # 37b. Label-history-only discovery: closed linked PR #556 has ZERO comments (missing
            # completion!) and labels=[]/assignees=[], ONLY historical labeled/unlabeled events on
            # issues/556/timeline -> direct M13 delivery PRs (`Closes #341`) MUST still be
            # discovered and FAIL CLOSED, whereas xref-only PRs without an actual M13 delivery
            # relationship or M13 handoff history MUST NOT be admitted from the repo-wide label alone
            # (Review 6389543690 finding 4960828287).
            api_missing_unlabeled = _HistoryDiscoveryGitHub(
                timeline_341=[_tl_xref(556, pr_body)],
                prs={
                    556: {
                        "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                        "body": pr_body, "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                    }
                },
                pr_issue_comments={556: []},
                pr_timelines={556: waiting_label_history_events},
            )
            obs_miss, res_miss = _eval(api_missing_unlabeled)
            if link_label == "direct_closing_keyword_pr":
                self.assertEqual([c["number"] for c in obs_miss["labeled_cleanup_targets"]], [556], link_label)
                self.assertTrue(obs_miss["labeled_cleanup_targets"][0]["had_waiting_label_history"], link_label)
                self.assertEqual(res_miss["status"], "pending_manual_handoff", link_label)
                self.assertFalse(res_miss["manual_handoff_verified"], link_label)
                self.assertTrue(
                    any("required_per_cleanup_target" in b and "#556" in b for b in res_miss["manual_handoff"]["blockers"]),
                    (link_label, res_miss["manual_handoff"]["blockers"]),
                )
            else:
                self.assertEqual(obs_miss["labeled_cleanup_targets"], [], link_label)
                self.assertEqual(res_miss["status"], "complete", (link_label, res_miss))

            # 37c. Positive control: previously labeled/activated closed PR #556 WITH valid
            # owner-accepted completion at its own activation commit H_old AND label/assignee
            # removed -> MUST be discovered and PASS cleanly!
            api_clean_ok = _HistoryDiscoveryGitHub(
                timeline_341=[_tl_xref(556, pr_body)],
                prs={
                    556: {
                        "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                        "body": pr_body, "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                    }
                },
                pr_issue_comments={556: [pr556_act_raw, pr556_acc_raw]},
                pr_timelines={556: waiting_label_history_events},
            )
            obs_ok, res_ok = _eval(api_clean_ok)
            self.assertEqual([c["number"] for c in obs_ok["labeled_cleanup_targets"]], [556], link_label)
            self.assertEqual(res_ok["status"], "complete", (link_label, res_ok))
            self.assertTrue(res_ok["publish_ready_for_closure"], link_label)
            self.assertTrue(res_ok["manual_handoff_verified"], link_label)
            self.assertTrue(res_ok["manual_handoff"]["targets"]["labeled_cleanup_targets"][0]["verified"], link_label)

        # 37d. Positive exclusion controls: unrelated historical PRs MUST NOT spuriously block:
        #   - #550: closed PR closing #341 that was NEVER labeled/activated (only normal review
        #     prose plus a quoted blockquote mentioning merge_hold/closure_hold),
        #   - #510: closed xref-only PR ("Closes #340. Prepares for #341.") whose historical
        #     waiting-for-manual-testing handoff belonged strictly to foreign TC-GRADO-M12-001
        #     with owner completion for TC-GRADO-M12-001,
        #   - #559: open xref-only PR ("Depends on #341.") never labeled/activated.
        pr510_m12_act = {
            "id": 510001,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/510",
            "html_url": f"https://github.com/{repo_name}/pull/510#issuecomment-510001",
            "user": {"login": "github-actions[bot]"},
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M12-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                positive_artifact_sha256=hist_rom_sha,
            ),
            "created_at": "2026-05-01T09:00:00Z",
            "updated_at": "2026-05-01T09:00:00Z",
        }
        pr510_m12_comp = {
            "id": 510002,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/510",
            "html_url": f"https://github.com/{repo_name}/pull/510#issuecomment-510002",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M12-001",
                commit=hist_old_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="M12 accepted.",
            ),
            "created_at": "2026-05-01T10:00:00Z",
            "updated_at": "2026-05-01T10:00:00Z",
        }
        pr550_prose = {
            "id": 550001,
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/550",
            "html_url": f"https://github.com/{repo_name}/pull/550#issuecomment-550001",
            "user": {"login": "contributor"},
            "body": "Early WIP PR closed before manual testing.\n> @laqieer\n> merge_hold: true\n> closure_hold: true\n",
            "created_at": "2026-05-10T09:00:00Z",
            "updated_at": "2026-05-10T09:00:00Z",
        }
        api_unrelated = _HistoryDiscoveryGitHub(
            timeline_341=[
                _tl_xref(550, "Closes #341.", title="Early closed non-handoff draft"),
                _tl_xref(510, "Closes #340. Prepares for #341.", title="Completed M12 PR"),
                _tl_xref(559, "Depends on #341.", title="Unrelated open downstream PR"),
            ],
            prs={
                550: {
                    "number": 550, "state": "closed", "merged": False, "title": "Early closed non-handoff draft",
                    "body": "Closes #341.", "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                },
                510: {
                    "number": 510, "state": "closed", "merged": True, "title": "Completed M12 PR",
                    "body": "Closes #340. Prepares for #341.", "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                },
                559: {
                    "number": 559, "state": "open", "merged": False, "title": "Unrelated open downstream PR",
                    "body": "Depends on #341.", "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                },
            },
            pr_issue_comments={550: [pr550_prose], 510: [pr510_m12_act, pr510_m12_comp], 559: []},
            pr_timelines={550: [{"event": "labeled", "label": {"name": "enhancement"}}], 510: waiting_label_history_events, 559: []},
        )
        obs_unrel, res_unrel = _eval(api_unrelated)
        self.assertEqual(obs_unrel["linked_open_implementation_prs"], [])
        self.assertEqual(obs_unrel["labeled_cleanup_targets"], [])
        self.assertEqual(res_unrel["status"], "complete", res_unrel)
        self.assertTrue(res_unrel["manual_handoff_verified"])

        # 37e. Fail-closed API error controls: timeline OR comment observation failure on a linked
        # closed PR MUST populate target_discovery_error and block manual_handoff_verified!
        for err_label, fail_tl, fail_cm in (
            ("timeline_api_failure", {556}, set()),
            ("comments_api_failure", set(), {556}),
        ):
            api_err = _HistoryDiscoveryGitHub(
                timeline_341=[_tl_xref(556, "Closes #341.")],
                prs={
                    556: {
                        "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                        "body": "Closes #341.", "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                    }
                },
                pr_issue_comments={556: []},
                pr_timelines={556: []},
                fail_timeline_prs=fail_tl,
                fail_comment_prs=fail_cm,
            )
            obs_err, res_err = _eval(api_err)
            self.assertIsNotNone(obs_err["target_discovery_error"], err_label)
            self.assertEqual(res_err["status"], "pending_manual_handoff", err_label)
            self.assertFalse(res_err["manual_handoff_verified"], err_label)
            self.assertTrue(
                any("target_discovery_error" in b and "#556" in b for b in res_err["manual_handoff"]["blockers"]),
                (err_label, res_err["manual_handoff"]["blockers"]),
            )

        # 37f. Sibling control: open xref-only PR #557 ("Draft for #341.") that had an M13 handoff
        # rejection and then had its waiting-for-manual-testing label cleared while still open ->
        # MUST STILL be discovered and FAIL CLOSED!
        pr557_act = dict(
            pr556_act_raw,
            id=557101,
            issue_url=f"https://api.github.com/repos/{repo_name}/issues/557",
            html_url=f"https://github.com/{repo_name}/pull/557#issuecomment-557101",
            body=self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
        )
        pr557_rej = dict(
            pr556_rej_raw,
            id=557102,
            issue_url=f"https://api.github.com/repos/{repo_name}/issues/557",
            html_url=f"https://github.com/{repo_name}/pull/557#issuecomment-557102",
            body=self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="rejected",
                actual_result="Owner rejected open draft PR #557.",
                evidence_url=None,
            ),
        )
        api_open_xref = _HistoryDiscoveryGitHub(
            timeline_341=[_tl_xref(557, "Draft for #341.")],
            prs={
                557: {
                    "number": 557, "state": "open", "merged": False, "title": "Draft M13 (#341)",
                    "body": "Draft for #341.", "head": {"sha": master_sha}, "labels": [], "assignees": [],
                }
            },
            pr_issue_comments={557: [pr557_act, pr557_rej]},
            pr_timelines={557: waiting_label_history_events},
        )
        obs_open_xref, res_open_xref = _eval(api_open_xref)
        self.assertEqual([c["number"] for c in obs_open_xref["labeled_cleanup_targets"]], [557])
        self.assertEqual(res_open_xref["status"], "pending_manual_handoff")
        self.assertFalse(res_open_xref["manual_handoff_verified"])

        # 37g. Cross-finding sibling control: closed cleanup PR #556 whose activation was edited at
        # 11:00 AFTER its 10:30 owner acceptance -> MUST FAIL CLOSED with
        # activation_edited_after_completion even after label & assignee removal!
        pr556_edited_act = dict(pr556_act_raw, updated_at="2026-05-20T11:00:00Z")
        api_hist_edited = _HistoryDiscoveryGitHub(
            timeline_341=[_tl_xref(556, "Closes #341.")],
            prs={
                556: {
                    "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                    "body": "Closes #341.", "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                }
            },
            pr_issue_comments={556: [pr556_edited_act, pr556_acc_raw]},
            pr_timelines={556: waiting_label_history_events},
        )
        obs_hist_ed, res_hist_ed = _eval(api_hist_edited)
        self.assertEqual([c["number"] for c in obs_hist_ed["labeled_cleanup_targets"]], [556])
        self.assertEqual(res_hist_ed["status"], "pending_manual_handoff")
        self.assertFalse(res_hist_ed["manual_handoff_verified"])
        self.assertTrue(
            any("activation_edited_after_completion" in b and "#556" in b for b in res_hist_ed["manual_handoff"]["blockers"]),
            res_hist_ed["manual_handoff"]["blockers"],
        )

        # 37h. Review 6391759637 (4962563286) & 6393675897 (4964030505): closed cleanup PR #556
        # with valid activation + acceptance for commit A (`hist_old_sha`) followed by a malformed
        # renewal activation for commit B (omitting `requested_judgment`, `merge_hold`,
        # `closure_hold`, or `@laqieer`) MUST FAIL CLOSED with `incomplete_renewal_activation`
        # instead of clearing on commit A's stale acceptance, and historical comment-history
        # discovery MUST still detect a malformed activation lacking `merge_hold`/`@laqieer`!
        hist_commit_b = "fedcba0987654321fedcba0987654321fedcba09"
        full_hist_renewal = self._format_activation_comment(
            case_id="TC-GRADO-M13-001",
            commit=hist_commit_b,
            manual_criteria=["physical_gba_hardware"],
            positive_artifact_sha256=good_sha,
        )
        for omit_token in ("requested_judgment", "merge_hold", "closure_hold", "@laqieer"):
            with self.subTest(hist_malformed_renewal=omit_token):
                pr556_malformed_renewal_b = dict(
                    pr556_act_raw,
                    id=556199,
                    created_at="2026-05-20T11:30:00Z",
                    updated_at="2026-05-20T11:30:00Z",
                    html_url=f"https://github.com/{repo_name}/pull/556#issuecomment-556199",
                    body="\n".join(
                        ln for ln in full_hist_renewal.splitlines() if omit_token not in ln.lower()
                    ),
                )
                api_hist_malformed = _HistoryDiscoveryGitHub(
                    timeline_341=[_tl_xref(556, "Closes #341.")],
                    prs={
                        556: {
                            "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                            "body": "Closes #341.", "head": {"sha": hist_commit_b}, "labels": [], "assignees": [],
                        }
                    },
                    pr_issue_comments={556: [pr556_act_raw, pr556_acc_raw, pr556_malformed_renewal_b]},
                    pr_timelines={556: waiting_label_history_events},
                )
                obs_hist_mal, res_hist_mal = _eval(api_hist_malformed)
                self.assertEqual([c["number"] for c in obs_hist_mal["labeled_cleanup_targets"]], [556], omit_token)
                self.assertEqual(res_hist_mal["status"], "pending_manual_handoff", omit_token)
                self.assertFalse(res_hist_mal["manual_handoff_verified"], omit_token)
                self.assertTrue(
                    any("incomplete_renewal_activation" in b and "#556199" in b for b in res_hist_mal["manual_handoff"]["blockers"]),
                    (omit_token, res_hist_mal["manual_handoff"]["blockers"]),
                )

                # Historical discovery from comment history ALONE (no label events) MUST still discover #556
                # even when its sole activation comment omits `merge_hold`, `closure_hold`, or `@laqieer`!
                api_hist_only_malformed = _HistoryDiscoveryGitHub(
                    timeline_341=[_tl_xref(556, "Closes #341.")],
                    prs={
                        556: {
                            "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                            "body": "Closes #341.", "head": {"sha": hist_commit_b}, "labels": [], "assignees": [],
                        }
                    },
                    pr_issue_comments={556: [pr556_malformed_renewal_b]},
                    pr_timelines={556: []},
                )
                obs_hist_only, res_hist_only = _eval(api_hist_only_malformed)
                self.assertEqual([c["number"] for c in obs_hist_only["labeled_cleanup_targets"]], [556], omit_token)
                self.assertEqual(res_hist_only["status"], "pending_manual_handoff", omit_token)
                self.assertFalse(res_hist_only["manual_handoff_verified"], omit_token)

        # 37i. Review 6391986296 (4962746258): an open PR connected to #341 and then disconnected
        # MUST NOT be classified as an active linked_open_implementation_pr, MUST STILL be retained
        # in labeled_cleanup_targets when carrying waiting-for-manual-testing / laqieer / handoff
        # history, and MUST block completion if its handoff or rejection is unresolved!
        pr558_ev = {
            "number": 558, "state": "open", "merged": False, "title": "Disconnected open PR",
            "body": "Unlinked draft.", "head": {"sha": master_sha},
            "labels": [{"name": "waiting-for-manual-testing"}], "assignees": [{"login": "laqieer"}],
        }
        pr558_src = {
            "number": 558,
            "html_url": f"https://github.com/{repo_name}/pull/558",
            "pull_request": {"url": f"https://api.github.com/repos/{repo_name}/pulls/558"},
        }
        api_disc_open = _HistoryDiscoveryGitHub(
            timeline_341=[
                {"event": "connected", "source": {"issue": pr558_src}},
                {"event": "disconnected", "source": {"issue": pr558_src}},
            ],
            prs={558: pr558_ev},
            pr_issue_comments={558: [dict(pr557_act, id=558101, issue_url=f"https://api.github.com/repos/{repo_name}/issues/558", html_url=f"https://github.com/{repo_name}/pull/558#issuecomment-558101")]},
            pr_timelines={558: waiting_label_history_events},
        )
        obs_disc, res_disc = _eval(api_disc_open)
        self.assertEqual(obs_disc["linked_open_implementation_prs"], [])
        self.assertEqual([c["number"] for c in obs_disc["labeled_cleanup_targets"]], [558])
        self.assertEqual(res_disc["status"], "pending_manual_handoff")
        self.assertFalse(res_disc["manual_handoff_verified"])

        # 37j. Review 6393232023 (4963678366): closed cleanup PR #556 with valid activation +
        # acceptance for `hist_old_sha` followed by a later owner rejection whose duplicate
        # `case_id` puts an unrelated case first (`"TC-OTHER-001"`, `"TC-GRADO-M13-001"`) MUST
        # STILL block historical cleanup reconciliation with `conflicting_identity_declaration`!
        pr556_conflicting_rej = dict(
            pr556_rej_raw,
            id=556299,
            created_at="2026-05-20T11:45:00Z",
            updated_at="2026-05-20T11:45:00Z",
            html_url=f"https://github.com/{repo_name}/pull/556#issuecomment-556299",
            body=(
                '{\n'
                '  "case_id": "TC-OTHER-001",\n'
                '  "case_id": "TC-GRADO-M13-001",\n'
                f'  "commit": "{hist_old_sha}",\n'
                '  "manual_criterion": "physical_gba_hardware",\n'
                '  "outcome": "rejected",\n'
                '  "actual_result": "Conflicting identity rejection on historical cleanup PR."\n'
                '}'
            ),
            body_html=None,
        )
        api_hist_conf = _HistoryDiscoveryGitHub(
            timeline_341=[_tl_xref(556, "Closes #341.")],
            prs={
                556: {
                    "number": 556, "state": "closed", "merged": False, "title": "Superseded M13 (#341)",
                    "body": "Closes #341.", "head": {"sha": hist_old_sha}, "labels": [], "assignees": [],
                }
            },
            pr_issue_comments={556: [pr556_act_raw, pr556_acc_raw, pr556_conflicting_rej]},
            pr_timelines={556: waiting_label_history_events},
        )
        obs_hist_conf, res_hist_conf = _eval(api_hist_conf)
        self.assertEqual([c["number"] for c in obs_hist_conf["labeled_cleanup_targets"]], [556])
        self.assertEqual(res_hist_conf["status"], "pending_manual_handoff")
        self.assertFalse(res_hist_conf["manual_handoff_verified"])
        self.assertTrue(
            any("conflicting_identity_declaration" in b and "#556299" in b for b in res_hist_conf["manual_handoff"]["blockers"]),
            res_hist_conf["manual_handoff"]["blockers"],
        )

    def test_control_38_cross_reference_only_pr_with_waiting_label_does_not_block_m13(self) -> None:
        """PR #555 Review 6389543690 finding 4960828287: a cross-reference-only PR
        (e.g. `Depends on #341`) carrying the repository-wide `waiting-for-manual-testing`
        label (currently or historically) for its own unrelated work MUST NOT be admitted
        as an M13 delivery/cleanup target, while a cross-referenced PR with actual
        M13 (`TC-GRADO-M13-001`) handoff history STILL gets reconciled fail-closed."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        other_sha = "1234567890abcdef1234567890abcdef12345678"
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        issue_act = {
            "id": 9101,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T09:00:00Z",
            "updated_at": "2026-05-20T09:00:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9101",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
        }
        issue_acc_hw = {
            "id": 9102,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T10:00:00Z",
            "updated_at": "2026-05-20T10:00:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9102",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Physical GBA flashcart verified.",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-9102",
            ),
        }
        issue_acc_ux = {
            "id": 9103,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T10:05:00Z",
            "updated_at": "2026-05-20T10:05:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9103",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                outcome="accepted",
                actual_result="Visual/audio/UX verified.",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-9103",
            ),
        }
        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = issue_acc_hw["html_url"]
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = issue_acc_ux["html_url"]
        unrelated_act = {
            "id": 9201,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T09:15:00Z",
            "updated_at": "2026-05-20T09:15:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/560",
            "html_url": f"https://github.com/{repo_name}/pull/560#issuecomment-9201",
            "body": self._format_activation_comment(
                case_id="TC-OTHER-001",
                commit=other_sha,
                manual_criteria=["physical_gba_hardware"],
                positive_artifact_sha256="b" * 64,
            ),
        }
        waiting_tl = [
            {"event": "labeled", "label": {"name": "waiting-for-manual-testing"}},
            {"event": "unlabeled", "label": {"name": "waiting-for-manual-testing"}},
        ]

        class _XrefGitHub:
            def __init__(self, prs, comments, timelines):
                self._prs = prs
                self._comments = comments
                self._timelines = timelines

            def get(self, endpoint: str):
                return _attach_fixture_html(copy.deepcopy(self._get_raw(endpoint)))

            def _get_raw(self, endpoint: str):
                base = endpoint.split("?", 1)[0]
                if "page=2" in endpoint:
                    return []
                if base == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if base == f"repos/{repo_name}/issues/341/comments":
                    return [issue_act, issue_acc_hw, issue_acc_ux]
                if base == f"repos/{repo_name}/issues/comments/9102":
                    return issue_acc_hw
                if base == f"repos/{repo_name}/issues/comments/9103":
                    return issue_acc_ux
                if base == f"repos/{repo_name}/issues/341/timeline":
                    return [
                        {
                            "event": "cross-referenced",
                            "source": {
                                "issue": {
                                    "number": pnum,
                                    "state": pr["state"],
                                    "title": pr["title"],
                                    "body": pr["body"],
                                    "pull_request": {"url": f"https://api.github.com/repos/{repo_name}/pulls/{pnum}"},
                                    "repository": {"full_name": repo_name},
                                    "labels": pr["labels"],
                                    "assignees": pr["assignees"],
                                }
                            },
                        }
                        for pnum, pr in self._prs.items()
                    ]
                for pnum, pr in self._prs.items():
                    if base == f"repos/{repo_name}/pulls/{pnum}":
                        return pr
                    if base == f"repos/{repo_name}/issues/{pnum}":
                        return pr
                    if base == f"repos/{repo_name}/issues/{pnum}/comments":
                        return self._comments.get(pnum, [])
                    if base == f"repos/{repo_name}/issues/{pnum}/timeline":
                        return self._timelines.get(pnum, [])
                return []

            def pages(self, endpoint: str):
                return self.get(endpoint)

            def graphql(self, _query: str, _vars=None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"nodes": [], "pageInfo": {"hasNextPage": False}}}}}}

        # 38a. Open `Depends on #341` PR #560 carrying `waiting-for-manual-testing` + `laqieer` +
        # unrelated case `TC-OTHER-001`, PLUS closed `Depends on #341` PR #561 with historical
        # `waiting-for-manual-testing` label -> BOTH excluded, M13 handoff verifies cleanly!
        def _eval_xref(api_obj):
            obs = self.verifier._observe_manual_criteria(
                api_obj, repo_name, post["manual_testing_boundary"]
            )
            res = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            return obs, res

        api_unrelated = _XrefGitHub(
            prs={
                560: {
                    "number": 560, "state": "open", "merged": False, "title": "Unrelated feature",
                    "body": "Depends on #341.", "head": {"sha": other_sha},
                    "labels": [{"name": "waiting-for-manual-testing"}],
                    "assignees": [{"login": "laqieer"}],
                },
                561: {
                    "number": 561, "state": "closed", "merged": False, "title": "Old unrelated feature",
                    "body": "Depends on #341.", "head": {"sha": other_sha},
                    "labels": [], "assignees": [],
                },
            },
            comments={560: [unrelated_act], 561: []},
            timelines={560: waiting_tl, 561: waiting_tl},
        )
        obs_unrel, res_unrel = _eval_xref(api_unrelated)
        self.assertEqual(obs_unrel["linked_open_implementation_prs"], [])
        self.assertEqual(obs_unrel["labeled_cleanup_targets"], [])
        self.assertTrue(res_unrel["manual_handoff_verified"], res_unrel["manual_handoff"]["blockers"])
        self.assertEqual(res_unrel["status"], "complete")

        # 38b. Positive control: a cross-referenced PR #562 that DOES carry an M13
        # `TC-GRADO-M13-001` handoff activation MUST STILL be discovered and fail closed!
        m13_xref_act = dict(
            issue_act,
            id=9301,
            issue_url=f"https://api.github.com/repos/{repo_name}/issues/562",
            html_url=f"https://github.com/{repo_name}/pull/562#issuecomment-9301",
        )
        api_m13_xref = _XrefGitHub(
            prs={
                562: {
                    "number": 562, "state": "open", "merged": False, "title": "Draft M13 handoff",
                    "body": "Follow-up for #341.", "head": {"sha": other_sha},
                    "labels": [{"name": "waiting-for-manual-testing"}],
                    "assignees": [{"login": "laqieer"}],
                },
            },
            comments={562: [m13_xref_act]},
            timelines={562: waiting_tl},
        )
        obs_m13, res_m13 = _eval_xref(api_m13_xref)
        self.assertEqual([p["number"] for p in obs_m13["linked_open_implementation_prs"]], [562])
        self.assertFalse(res_m13["manual_handoff_verified"])
        self.assertEqual(res_m13["status"], "pending_manual_handoff")






    def test_rendered_github_html_exclusions_and_fail_closed_body_html(self) -> None:
        """Verify GitHub-rendered `body_html` (`Accept: application/vnd.github.full+json`) parsing
        via stdlib `HTMLParser` excludes blockquotes, code blocks, nested-list/blockquote JSON
        fences, inline code spans, HTML comments/PI/CDATA/declarations, raw-text elements, tag
        attributes, and image alt attributes; preserves real owner rejections (including blank-line-
        free `<div>` with backticks, escaped `&lt;pre`, and split `</code\\n>`); strips single-line
        PR title backticks; and fails closed on `missing_rendered_body_html` in both directions."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        ev_url = self._DEFAULT_COMPLETION_EVIDENCE_URL
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)
        close_pat = self.verifier._closing_keyword_pattern(340, issue_repo=repo_name, is_cross_repo=False)

        acc_kv_lines = (
            "case_id: TC-GRADO-M13-001<br>"
            f"commit: {master_sha}<br>"
            "manual_criterion: physical_gba_hardware<br>"
            "outcome: accepted<br>"
            "actual_result: Hidden acceptance must never count.<br>"
            f"evidence_url: {ev_url}"
        )
        acc_json = json.dumps({
            "case_id": "TC-GRADO-M13-001",
            "commit": master_sha,
            "manual_criterion": "physical_gba_hardware",
            "outcome": "accepted",
            "actual_result": "Hidden JSON must never count.",
            "evidence_url": ev_url,
        })
        acc_plain = (
            "case_id: TC-GRADO-M13-001\n"
            f"commit: {master_sha}\n"
            "manual_criterion: physical_gba_hardware\n"
            "outcome: accepted\n"
            "actual_result: Hidden acceptance.\n"
            f"evidence_url: {ev_url}\n"
        )

        # 1. Excluded handoff HTML constructs MUST parse zero fields and retain pending_manual_handoff.
        for label, bad_html in (
            ("blockquote", f"<blockquote><p>{acc_kv_lines}</p></blockquote>"),
            ("pre_code_indented_or_fenced", f"<pre><code>{acc_plain}</code></pre>"),
            ("pre_code_indented_json", f"<pre><code>{acc_json}</code></pre>"),
            ("list_nested_fenced_json", f'<ul><li><div class="highlight highlight-source-json"><pre>{acc_json}</pre></div></li></ul>'),
            ("blockquote_nested_fenced_json", f'<blockquote><div class="highlight highlight-source-json"><pre>{acc_json}</pre></div></blockquote>'),
            ("inline_code_full_kv", f"<p><code>case_id: TC-GRADO-M13-001</code><br><code>outcome: accepted</code></p>"),
            ("inline_code_multiline", f"<p>Example <code>quoted\n{acc_plain}end</code></p>"),
            ("html_comment", f"<!--\n{acc_plain}\n-->"),
            ("html_pi", f"<?example\n\n{acc_plain}\n?>"),
            ("html_cdata", f"<![CDATA[\n\n{acc_plain}\n]]>"),
            ("html_decl", f"<!DOCTYPE example [\n\n{acc_plain}\n]>"),
            ("html_script", f"<script>{acc_plain}</script>"),
            ("html_style", f"<style>{acc_plain}</style>"),
            ("html_textarea", f"<textarea>{acc_plain}</textarea>"),
            ("anchor_title_attr", f'<p><a title="\n{acc_plain}\n">Details</a></p>'),
            ("img_alt_attr", f'<p><img src="https://example.org/a.png" alt="\n{acc_plain}\n"></p>'),
            ("empty_rendered_html_comment_only", ""),
        ):
            parsed, errs = self.verifier._parse_handoff_comment_body("raw", body_html=bad_html, mention="@laqieer")
            self.assertNotIn("outcome", parsed, (label, parsed, errs))
            self.assertNotIn("case_id", parsed, (label, parsed, errs))
            self.assertEqual(errs, [], (label, errs))

        # 2. Inline code mention `@laqieer` inside <code> MUST NOT count as activation mention.
        p_cm, _ = self.verifier._parse_handoff_comment_body("`@laqieer`", body_html="<p><code>@laqieer</code></p>")
        self.assertFalse(p_cm.get("_mention_present"), p_cm)

        # 3. Positive controls: top-level fenced JSON (all 3 standard HTML renderings) & raw JSON.
        for label, good_html in (
            ("github_highlight_json", f'<div class="highlight highlight-source-json"><pre class="notranslate">{html_lib.escape(acc_json)}</pre></div>'),
            ("pre_lang_json", f'<pre lang="json">{html_lib.escape(acc_json)}</pre>'),
            ("pre_code_language_json", f'<pre><code class="language-json">{html_lib.escape(acc_json)}</code></pre>'),
            ("top_level_p_raw_json", f"<p>{html_lib.escape(acc_json)}</p>"),
        ):
            parsed_ok, errs_ok = self.verifier._parse_handoff_comment_body("raw", body_html=good_html)
            self.assertEqual(errs_ok, [], (label, errs_ok))
            self.assertEqual(parsed_ok.get("outcome"), "accepted", (label, parsed_ok))
            self.assertEqual(parsed_ok.get("case_id"), "TC-GRADO-M13-001", (label, parsed_ok))

        # 3b. Tight vs loose numbered lists (`<li>Step</li>` vs `<li><p>Step</p></li>`, including
        # leading inline `<code>` in a loose step) MUST both preserve `steps` identically!
        tight_steps_html = (
            "<p>@laqieer Handoff activated.</p>"
            "<ul><li><strong>steps:</strong><ol>"
            "<li>Patch clean FE8U rev-0 ROM.</li>"
            "<li><code>make</code> and verify SRAM on GBA hardware.</li>"
            "</ol></li></ul>"
        )
        loose_steps_html = (
            "<p>@laqieer Handoff activated.</p>"
            "<ul><li><p><strong>steps:</strong></p><ol>"
            "<li>\n<p>Patch clean FE8U rev-0 ROM.</p>\n</li>"
            "<li>\n<p><code>make</code> and verify SRAM on GBA hardware.</p>\n</li>"
            "</ol></li></ul>"
        )
        expected_steps = [
            "Patch clean FE8U rev-0 ROM.",
            "`make` and verify SRAM on GBA hardware.",
        ]
        for s_label, s_html in (("tight_ol", tight_steps_html), ("loose_ol", loose_steps_html)):
            p_steps, e_steps = self.verifier._parse_handoff_comment_body("raw", body_html=s_html)
            self.assertEqual(e_steps, [], (s_label, e_steps))
            self.assertEqual(p_steps.get("steps"), expected_steps, (s_label, p_steps))

        # 4. Closing-keyword HTML exclusions + PR title single-line backtick stripping.
        for label, bad_close_html in (
            ("blockquote_close", "<blockquote><p>Closes #340</p></blockquote>"),
            ("pre_close", "<pre><code>Closes #340</code></pre>"),
            ("inline_code_close", "<p>See <code>Closes #340</code>.</p>"),
            ("split_code_close", "<p>Closes <code>something</code> #340</p>"),
            ("attr_close", '<p><a title="Closes #340">Details</a></p>'),
            ("img_alt_close", '<p><img src="https://example.org/x.png" alt="Closes #340"></p>'),
            ("comment_close", "<!-- Closes #340 -->"),
            ("pi_close", "<?example Closes #340 ?>"),
            ("cdata_close", "<![CDATA[Closes #340]]>"),
            ("missing_html_none", None),
        ):
            cleaned = self.verifier._strip_rendered_html_for_keywords(bad_close_html)
            self.assertFalse(self.verifier._has_closing_keyword(cleaned, close_pat), (label, cleaned))
        self.assertTrue(
            self.verifier._has_closing_keyword(
                self.verifier._strip_rendered_html_for_keywords("<p>Closes #340.</p>"), close_pat
            )
        )
        self.assertFalse(
            self.verifier._has_closing_keyword(
                self.verifier._strip_single_line_code_spans("docs: document `Closes #340` example"), close_pat
            )
        )
        self.assertTrue(
            self.verifier._has_closing_keyword(
                self.verifier._strip_single_line_code_spans("feat: Closes #340"), close_pat
            )
        )

        # 5. End-to-end reconciliation: real owner rejections rendered via GitHub HTML (split `</code\n>`,
        #    escaped `&lt;pre`, blank-line-free `<div>` with backticks) AND missing `body_html` on an
        #    owner comment ALL block completion fail-closed!
        rej_lines = (
            "case_id: TC-GRADO-M13-001\n"
            f"commit: {master_sha}\n"
            "manual_criterion: physical_gba_hardware\n"
            "outcome: rejected\n"
            "actual_result: Regression observed on hardware retest.\n"
            f"evidence_url: https://github.com/{repo_name}/issues/341#issuecomment-9804\n"
        )
        rej_br = "<br>".join(rej_lines.strip().splitlines())
        conflicting_id_json_rej = (
            '{\n'
            '  "case_id": "TC-OTHER-001",\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            f'  "commit": "{master_sha}",\n'
            '  "manual_criterion": "physical_gba_hardware",\n'
            '  "outcome": "rejected",\n'
            '  "actual_result": "Conflicting case_id owner rejection."\n'
            '}'
        )
        conflicting_id_md_rej_html = (
            "<p>case_id: TC-OTHER-001<br>"
            "case_id: TC-GRADO-M13-001<br>"
            f"commit: {master_sha}<br>"
            "manual_criterion: physical_gba_hardware<br>"
            "outcome: rejected</p>"
        )
        blank_line_json_rej = (
            '{\n'
            '  "case_id": "TC-GRADO-M13-001",\n'
            f'  "commit": "{master_sha}",\n\n'
            '  "manual_criterion": "physical_gba_hardware",\n'
            '  "outcome": "rejected",\n'
            '  "actual_result": "Blank-line raw JSON rejection."\n'
            '}'
        )
        blank_line_json_rej_html = (
            f'<p>{{<br>"case_id": "TC-GRADO-M13-001",<br>"commit": "{master_sha}",</p>\n'
            '<p>"manual_criterion": "physical_gba_hardware",<br>"outcome": "rejected",<br>'
            '"actual_result": "Blank-line raw JSON rejection."<br>}</p>'
        )
        for label, extra_body, extra_html, exp_token in (
            ("split_close_code_tag_rejection", "raw", f"<p><code>x</code\n></p><p>{rej_br}</p>", "rejected"),
            ("escaped_lt_pre_rejection", "raw", f"<p>Retest note: literal &lt;pre token.</p><p>{rej_br}</p>", "rejected"),
            ("div_backticks_rejection", "raw", f"<div>\n`\n{rej_lines}`\n</div>", "rejected"),
            ("blank_line_raw_json_with_multi_p_html", blank_line_json_rej, blank_line_json_rej_html, "rejected"),
            ("conflicting_case_id_json_rejection", conflicting_id_json_rej, None, "conflicting_identity_declaration"),
            ("conflicting_case_id_md_rejection", "raw", conflicting_id_md_rej_html, "conflicting_identity_declaration"),
            ("missing_body_html_fails_closed", rej_lines, None, "missing_rendered_body_html"),
        ):
            def _mut_later(manual_obs: dict, _sha: str, b: str = extra_body, h: str | None = extra_html) -> dict:
                mut = copy.deepcopy(manual_obs)
                extra = {
                    "id": 9804,
                    "repo": repo_name,
                    "target_number": 341,
                    "author": "laqieer",
                    "body": b,
                    "body_html": h,
                    "created_at": "2026-06-01T00:30:00Z",
                    "updated_at": "2026-06-01T00:30:00Z",
                }
                mut["physical_gba_hardware"]["issue_comments"].append(extra)
                mut["originating_issue"]["issue_comments"].append(dict(extra))
                return mut

            res = self.verifier.validate_m13_completion_evidence(
                post,
                active_worktree_paths=["/workspace/coordinator"],
                delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": _mut_later}),
                expected_package_files=exp_pkg_files,
                expected_patch_sha256=exp_patch_sha,
                expected_positive_artifact_sha256=good_sha,
            )
            self.assertFalse(res["manual_handoff_verified"], label)
            self.assertEqual(res["status"], "pending_manual_handoff", label)
            self.assertTrue(
                any(exp_token in blk.lower() for blk in res["manual_handoff"]["blockers"]),
                (label, exp_token, res["manual_handoff"]["blockers"]),
            )

    def test_control_39_graphql_closed_by_lookup_failure_fails_closed(self) -> None:
        """PR #555 Review 6389756859 (4961003287): GraphQL closedByPullRequestsReferences lookup
        unavailability, transport failures, GraphQL errors, and malformed responses MUST populate
        `target_discovery_error` and block issue-only completion fail-closed."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        issue_act = _attach_fixture_html({
            "id": 9501,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T09:00:00Z",
            "updated_at": "2026-05-20T09:00:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9501",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
        })
        issue_acc_hw = _attach_fixture_html({
            "id": 9502,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T10:00:00Z",
            "updated_at": "2026-05-20T10:00:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9502",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Physical GBA flashcart verified.",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-9502",
            ),
        })
        issue_acc_ux = _attach_fixture_html({
            "id": 9503,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T10:05:00Z",
            "updated_at": "2026-05-20T10:05:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9503",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                outcome="accepted",
                actual_result="Visual/audio/UX verified.",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-9503",
            ),
        })
        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = issue_acc_hw["html_url"]
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = issue_acc_ux["html_url"]

        class _BaseIssueOnlyGitHub:
            def get(self, endpoint: str):
                base = endpoint.split("?", 1)[0]
                if "page=2" in endpoint:
                    return []
                if base == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if base == f"repos/{repo_name}/issues/341/comments":
                    return [issue_act, issue_acc_hw, issue_acc_ux]
                if base == f"repos/{repo_name}/issues/comments/9502":
                    return issue_acc_hw
                if base == f"repos/{repo_name}/issues/comments/9503":
                    return issue_acc_ux
                if base == f"repos/{repo_name}/issues/341/timeline":
                    return []
                return []

            def pages(self, endpoint: str):
                return self.get(endpoint)

        class _UnavailableGqlGitHub(_BaseIssueOnlyGitHub):
            pass

        class _RaisingGqlGitHub(_BaseIssueOnlyGitHub):
            def graphql(self, _query: str, _vars=None):
                raise wc.Retain("HTTP 503 GraphQL unavailable")

        class _ErrorsGqlGitHub(_BaseIssueOnlyGitHub):
            def graphql(self, _query: str, _vars=None):
                return {"data": None, "errors": [{"message": "API rate limit exceeded"}]}

        class _MalformedGqlGitHub(_BaseIssueOnlyGitHub):
            def graphql(self, _query: str, _vars=None):
                return {"data": {"repository": {}}}

        for mode_label, bad_api in (
            ("unavailable_graphql_method", _UnavailableGqlGitHub()),
            ("raising_graphql_transport", _RaisingGqlGitHub()),
            ("graphql_errors_payload", _ErrorsGqlGitHub()),
            ("malformed_graphql_schema", _MalformedGqlGitHub()),
        ):
            with self.subTest(graphql_failure=mode_label):
                obs = self.verifier._observe_manual_criteria(
                    bad_api, repo_name, post["manual_testing_boundary"]
                )
                self.assertIsNotNone(obs["target_discovery_error"], mode_label)
                self.assertIn("GraphQL closedByPullRequestsReferences", obs["target_discovery_error"])
                res = self.verifier.validate_m13_completion_evidence(
                    post,
                    active_worktree_paths=["/workspace/coordinator"],
                    delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs}),
                    expected_package_files=exp_pkg_files,
                    expected_patch_sha256=exp_patch_sha,
                    expected_positive_artifact_sha256=good_sha,
                )
                self.assertFalse(res["manual_handoff_verified"], mode_label)
                self.assertEqual(res["status"], "pending_manual_handoff", mode_label)

    def test_control_40_incomplete_renewal_activation_keeps_hold_active(self) -> None:
        """PR #555 Review 6390038431 (4961230035): a renewed activation-shaped comment for the
        same case, commit, and criterion posted after owner acceptance that omits a required field
        (`requested_judgment`) MUST keep the hold active (`incomplete_renewal_activation`)."""
        repo_name = "laqieer/fireemblem8-expansion"
        post = self._valid_post_merge_evidence()
        master_sha = post["master_commit"]
        good_sha = self._DEFAULT_POSITIVE_ARTIFACT_SHA256
        default_rel = self._passing_published_release(master_sha)
        exp_pkg_files, exp_patch_sha = self._expected_package_identities_for_release(default_rel)

        issue_act = _attach_fixture_html({
            "id": 9601,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T09:00:00Z",
            "updated_at": "2026-05-20T09:00:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9601",
            "body": self._format_activation_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
                positive_artifact_sha256=good_sha,
            ),
        })
        issue_acc_hw = _attach_fixture_html({
            "id": 9602,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T10:00:00Z",
            "updated_at": "2026-05-20T10:00:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9602",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                outcome="accepted",
                actual_result="Physical GBA flashcart verified.",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-9602",
            ),
        })
        issue_acc_ux = _attach_fixture_html({
            "id": 9603,
            "user": {"login": "laqieer"},
            "created_at": "2026-05-20T10:05:00Z",
            "updated_at": "2026-05-20T10:05:00Z",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9603",
            "body": self._format_completion_comment(
                case_id="TC-GRADO-M13-001",
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                outcome="accepted",
                actual_result="Visual/audio/UX verified.",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-9603",
            ),
        })
        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = issue_acc_hw["html_url"]
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = issue_acc_ux["html_url"]

        class _SingleIssueGitHub:
            def __init__(self, comments):
                self._comments = comments

            def get(self, endpoint: str):
                base = endpoint.split("?", 1)[0]
                if "page=2" in endpoint:
                    return []
                if base == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if base == f"repos/{repo_name}/issues/341/comments":
                    return list(self._comments)
                if base == f"repos/{repo_name}/issues/comments/9602":
                    return issue_acc_hw
                if base == f"repos/{repo_name}/issues/comments/9603":
                    return issue_acc_ux
                if base == f"repos/{repo_name}/issues/341/timeline":
                    return []
                return []

            def pages(self, endpoint: str):
                return self.get(endpoint)

            def graphql(self, _query: str, _vars=None):
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}

        full_renewal_body = self._format_activation_comment(
            case_id="TC-GRADO-M13-001",
            commit=master_sha,
            manual_criteria=["physical_gba_hardware"],
            positive_artifact_sha256=good_sha,
        )
        for omit_label, omit_token in (
            ("omit_requested_judgment", "requested_judgment"),
            ("omit_merge_hold", "merge_hold"),
            ("omit_closure_hold", "closure_hold"),
            ("omit_mention", "@laqieer"),
        ):
            with self.subTest(malformed_renewal=omit_label):
                incomplete_renewal = _attach_fixture_html({
                    "id": 9605,
                    "user": {"login": "laqieer"},
                    "created_at": "2026-05-20T11:30:00Z",
                    "updated_at": "2026-05-20T11:30:00Z",
                    "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                    "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9605",
                    "body": "\n".join(
                        ln for ln in full_renewal_body.splitlines() if omit_token not in ln.lower()
                    ),
                })
                obs_ren = self.verifier._observe_manual_criteria(
                    _SingleIssueGitHub([issue_act, issue_acc_hw, issue_acc_ux, incomplete_renewal]),
                    repo_name,
                    post["manual_testing_boundary"],
                )
                res_ren = self.verifier.validate_m13_completion_evidence(
                    post,
                    active_worktree_paths=["/workspace/coordinator"],
                    delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_ren}),
                    expected_package_files=exp_pkg_files,
                    expected_patch_sha256=exp_patch_sha,
                    expected_positive_artifact_sha256=good_sha,
                )
                self.assertFalse(res_ren["manual_handoff_verified"], omit_label)
                self.assertEqual(res_ren["status"], "pending_manual_handoff", omit_label)
                self.assertTrue(
                    any("incomplete_renewal_activation" in b and "#9605" in b for b in res_ren["manual_handoff"]["blockers"]),
                    (omit_label, res_ren["manual_handoff"]["blockers"]),
                )

                # Review 6394127393 (4964382484): Valid Activation A (09:00) -> Malformed Renewal B
                # (09:30, changing positive_artifact_sha256 and omitting a required field) -> Owner
                # Acceptance C (10:00) MUST NOT fall back to Activation A and clear the hold!
                new_rom_sha = "f0e1d2c3b4a5968778695a4b3c2d1e0ff0e1d2c3b4a5968778695a4b3c2d1e0f"
                between_renewal = _attach_fixture_html({
                    "id": 9606,
                    "user": {"login": "laqieer"},
                    "created_at": "2026-05-20T09:30:00Z",
                    "updated_at": "2026-05-20T09:30:00Z",
                    "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                    "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9606",
                    "body": "\n".join(
                        ln
                        for ln in self._format_activation_comment(
                            case_id="TC-GRADO-M13-001",
                            commit=master_sha,
                            manual_criteria=["physical_gba_hardware"],
                            positive_artifact_sha256=new_rom_sha,
                        ).splitlines()
                        if omit_token not in ln.lower()
                    ),
                })
                obs_between = self.verifier._observe_manual_criteria(
                    _SingleIssueGitHub([issue_act, between_renewal, issue_acc_hw, issue_acc_ux]),
                    repo_name,
                    post["manual_testing_boundary"],
                )
                res_between = self.verifier.validate_m13_completion_evidence(
                    post,
                    active_worktree_paths=["/workspace/coordinator"],
                    delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_between}),
                    expected_package_files=exp_pkg_files,
                    expected_patch_sha256=exp_patch_sha,
                    expected_positive_artifact_sha256=good_sha,
                )
                self.assertFalse(res_between["manual_handoff_verified"], f"between_{omit_label}")
                self.assertEqual(res_between["status"], "pending_manual_handoff", f"between_{omit_label}")
                self.assertTrue(
                    any("incomplete_renewal_activation" in b and "#9606" in b for b in res_between["manual_handoff"]["blockers"]),
                    (f"between_{omit_label}", res_between["manual_handoff"]["blockers"]),
                )

        # Review 6394388770 (4964595328): malformed renewal carrying `outcome: null` or invalid
        # `outcome: pending` between valid Activation A and Owner Acceptance C MUST still trigger
        # `incomplete_renewal_activation` instead of falling back to Activation A!
        for bad_out_label, bad_out_json in (
            ("null_outcome", None),
            ("invalid_outcome", "pending"),
        ):
            with self.subTest(malformed_renewal_outcome=bad_out_label):
                bad_out_payload = {
                    "mention": "@laqieer",
                    "case_id": "TC-GRADO-M13-001",
                    "commit": master_sha,
                    "manual_criteria": ["physical_gba_hardware"],
                    "positive_artifact_path": "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba",
                    "positive_artifact_sha256": "f0e1d2c3b4a5968778695a4b3c2d1e0ff0e1d2c3b4a5968778695a4b3c2d1e0f",
                    "control_artifact_path": "build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.gba",
                    "control_artifact_sha256": "1f2e3d4c5b6a798091a2b3c4d5e6f7081f2e3d4c5b6a798091a2b3c4d5e6f708",
                    "environment": "Physical GBA SP + EverDrive",
                    "clean_state": "Fresh blank SRAM",
                    "steps": ["Patch ROM and boot on GBA hardware."],
                    "expected": "Boots cleanly.",
                    "merge_hold": True,
                    "closure_hold": True,
                    "outcome": bad_out_json,
                }
                bad_out_renewal = {
                    "id": 9607,
                    "user": {"login": "laqieer"},
                    "created_at": "2026-05-20T09:30:00Z",
                    "updated_at": "2026-05-20T09:30:00Z",
                    "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
                    "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-9607",
                    "body": json.dumps(bad_out_payload),
                    "body_html": None,
                }
                obs_bo = self.verifier._observe_manual_criteria(
                    _SingleIssueGitHub([issue_act, bad_out_renewal, issue_acc_hw, issue_acc_ux]),
                    repo_name,
                    post["manual_testing_boundary"],
                )
                res_bo = self.verifier.validate_m13_completion_evidence(
                    post,
                    active_worktree_paths=["/workspace/coordinator"],
                    delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_bo}),
                    expected_package_files=exp_pkg_files,
                    expected_patch_sha256=exp_patch_sha,
                    expected_positive_artifact_sha256=good_sha,
                )
                self.assertFalse(res_bo["manual_handoff_verified"], bad_out_label)
                self.assertEqual(res_bo["status"], "pending_manual_handoff", bad_out_label)
                self.assertTrue(
                    any("incomplete_renewal_activation" in b and "#9607" in b for b in res_bo["manual_handoff"]["blockers"]),
                    (bad_out_label, res_bo["manual_handoff"]["blockers"]),
                )

        obs_ok = self.verifier._observe_manual_criteria(
            _SingleIssueGitHub([issue_act, issue_acc_hw, issue_acc_ux]),
            repo_name,
            post["manual_testing_boundary"],
        )
        res_ok = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_ok}),
            expected_package_files=exp_pkg_files,
            expected_patch_sha256=exp_patch_sha,
            expected_positive_artifact_sha256=good_sha,
        )
        self.assertTrue(res_ok["manual_handoff_verified"], res_ok["manual_handoff"]["blockers"])
        self.assertEqual(res_ok["status"], "complete")

        # Review 6394127393 (4964382584): CLI `emit-evidence-template` produces a reusable
        # post-merge `--evidence` JSON document containing all required sections.
        tmpl_buf = io.StringIO()
        with contextlib.redirect_stdout(tmpl_buf):
            tmpl_rc = self.verifier.main([
                "emit-evidence-template",
                "--master-commit", master_sha,
                "--master-build-run-id", "987654321",
            ])
        self.assertEqual(tmpl_rc, 0)
        tmpl = json.loads(tmpl_buf.getvalue())
        self.assertEqual(tmpl["stage"], "post_merge")
        self.assertEqual(tmpl["master_commit"], master_sha)
        self.assertEqual(tmpl["master_build_run_id"], 987654321)
        self.assertEqual(set(tmpl["dependent_issues"].keys()), set(self.verifier.REQUIRED_DEPENDENT_ISSUES))
        self.assertIn("retrospective", tmpl)
        self.assertIn("manual_testing_boundary", tmpl)
        self.assertIn("worktree_cleanup", tmpl)

        # Review 6394127393 (4964382388): verify actual M12 check_m12_reproducible_build() emits
        # `git_commit` matching the embedded ROM build_commit (using a deterministic mocked build pair).
        with tempfile.TemporaryDirectory(prefix="grado-m13-repro-commit-", dir=self.build_dir) as rtd_s:
            rtd = pathlib.Path(rtd_s)
            rom_a = rtd / "a.gba"
            rom_b = rtd / "b.gba"
            elf_a = rtd / "a.elf"
            elf_b = rtd / "b.elf"
            rom_a.write_bytes(self.syn_target)
            rom_b.write_bytes(self.syn_target)
            elf_a.write_bytes(b"\x7fELF")
            elf_b.write_bytes(b"\x7fELF")
            fake_pt = {"rom_sha256": patch_release.sha256(self.syn_target)}
            with patch.object(self.m12, "_verify_elf_pt_load_rom_binding", return_value=fake_pt), patch.object(
                self.m12, "_read_compiled_save_compat_epoch", return_value=256
            ), patch.object(self.m12, "_load_py") as mock_load_py:
                mock_m0b = mock_load_py.return_value
                mock_m0b._read_elf_symbols.return_value = {}
                repro_out = self.m12.check_m12_reproducible_build(
                    REPO_ROOT, rom_a=rom_a, elf_a=elf_a, rom_b=rom_b, elf_b=elf_b, rebuild_second_root=False
                )
            self.assertEqual(repro_out.get("git_commit"), self.commit)

    def test_control_41_pr_review_body_rejection_blocks_manual_handoff(self) -> None:
        """PR #555 Review 6415103137 (4980965484): a typed outcome=rejected posted in a
        submitted PR review summary body (/pulls/{num}/reviews) after an earlier accepted
        issue comment MUST be reconciled with submitted_at and block manual_handoff_verified."""
        repo_name = "laqieer/fireemblem8-expansion"
        master_sha = self.commit
        post = self._valid_post_merge_evidence(master_commit=master_sha)
        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["completion_comment_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post["manual_testing_boundary"]["criteria"]["physical_gba_hardware"]["evidence_url"] = (
            f"https://github.com/{repo_name}/issues/341#issuecomment-123456789"
        )
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["completion_comment_url"] = (
            f"https://github.com/{repo_name}/pull/555#issuecomment-987654321"
        )
        post["manual_testing_boundary"]["criteria"]["human_visual_audio_ux"]["evidence_url"] = (
            f"https://github.com/{repo_name}/pull/555#issuecomment-987654321"
        )

        hw_act = {
            "id": 123456700,
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456700",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "user": {"login": "laqieer"},
            "body": self._format_activation_comment(
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
            ),
            "created_at": "2026-06-01T00:01:00Z",
        }
        hw_comp = {
            "id": 123456789,
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-123456789",
                outcome="accepted",
            ),
            "created_at": "2026-06-01T00:05:00Z",
        }
        ux_orig_comp = {
            "id": 123456790,
            "html_url": f"https://github.com/{repo_name}/issues/341#issuecomment-123456790",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/341",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                evidence_url=f"https://github.com/{repo_name}/issues/341#issuecomment-123456790",
                outcome="accepted",
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }
        pr_act = {
            "id": 987654300,
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654300",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "user": {"login": "laqieer"},
            "body": self._format_activation_comment(
                commit=master_sha,
                manual_criteria=["physical_gba_hardware", "human_visual_audio_ux"],
            ),
            "created_at": "2026-06-01T00:02:00Z",
        }
        pr_comp = {
            "id": 987654321,
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654321",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                evidence_url=f"https://github.com/{repo_name}/pull/555#issuecomment-987654321",
                outcome="accepted",
            ),
            "created_at": "2026-06-01T00:06:00Z",
        }
        pr_hw_comp = {
            "id": 987654322,
            "html_url": f"https://github.com/{repo_name}/pull/555#issuecomment-987654322",
            "issue_url": f"https://api.github.com/repos/{repo_name}/issues/555",
            "user": {"login": "laqieer"},
            "body": self._format_completion_comment(
                commit=master_sha,
                manual_criterion="physical_gba_hardware",
                evidence_url=f"https://github.com/{repo_name}/pull/555#issuecomment-987654322",
                outcome="accepted",
            ),
            "created_at": "2026-06-01T00:06:30Z",
        }
        pr_review_reject = {
            "id": 555000999,
            "html_url": f"https://github.com/{repo_name}/pull/555#pullrequestreview-555000999",
            "user": {"login": "laqieer"},
            "state": "CHANGES_REQUESTED",
            "body": self._format_completion_comment(
                commit=master_sha,
                manual_criterion="human_visual_audio_ux",
                evidence_url=f"https://github.com/{repo_name}/pull/555#issuecomment-987654321",
                outcome="rejected",
            ),
            "submitted_at": "2026-06-01T00:10:00Z",
        }

        class _ReviewRejectGitHub(_HtmlFixtureGitHub):
            def __init__(self, reviews_list, graphql_review_nodes=None):
                super().__init__(REPO_ROOT)
                self.reviews_list = reviews_list
                self.graphql_review_nodes = graphql_review_nodes
                self.seen: list[str] = []

            def graphql(self, query: str, _variables: dict | None = None):
                if "reviews(" in query:
                    if self.graphql_review_nodes is None:
                        return {"data": {"repository": {"pullRequest": None}}}
                    return {
                        "data": {
                            "repository": {
                                "pullRequest": {
                                    "reviews": {
                                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                                        "nodes": copy.deepcopy(self.graphql_review_nodes),
                                    }
                                }
                            }
                        }
                    }
                return {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}

            def request(self, endpoint: str):
                self.seen.append(endpoint)
                path, _, _ = endpoint.partition("?")
                if path == f"repos/{repo_name}/issues/comments/123456789":
                    return copy.deepcopy(hw_comp)
                if path == f"repos/{repo_name}/issues/comments/987654321":
                    return copy.deepcopy(pr_comp)
                if path == f"repos/{repo_name}/issues/341":
                    return {"number": 341, "state": "open", "labels": [], "assignees": []}
                if path == f"repos/{repo_name}/pulls/555":
                    return {
                        "number": 555, "state": "closed", "merged": True,
                        "head": {"sha": master_sha}, "merge_commit_sha": master_sha,
                        "labels": [], "assignees": [], "title": "M13", "body": "Closes #341.",
                    }
                if path == f"repos/{repo_name}/issues/341/comments":
                    return [copy.deepcopy(hw_act), copy.deepcopy(hw_comp), copy.deepcopy(ux_orig_comp)]
                if path == f"repos/{repo_name}/issues/555/comments":
                    return [copy.deepcopy(pr_act), copy.deepcopy(pr_comp), copy.deepcopy(pr_hw_comp)]
                if path == f"repos/{repo_name}/pulls/555/comments":
                    return []
                if path == f"repos/{repo_name}/pulls/555/reviews":
                    return copy.deepcopy(self.reviews_list)
                if path in (
                    f"repos/{repo_name}/issues/341/timeline",
                    f"repos/{repo_name}/issues/555/timeline",
                    f"repos/{repo_name}/issues/341/events",
                    f"repos/{repo_name}/issues/555/events",
                    f"repos/{repo_name}/pulls",
                    f"repos/{repo_name}/issues",
                ):
                    return []
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        # (a) Submitted review rejection with submitted_at after acceptance blocks
        rej_api = _ReviewRejectGitHub(
            [pr_review_reject],
            graphql_review_nodes=[
                {
                    "databaseId": 555000999,
                    "submittedAt": "2026-06-01T00:10:00Z",
                    "updatedAt": "2026-06-01T00:10:00Z",
                    "lastEditedAt": None,
                    "state": "CHANGES_REQUESTED",
                }
            ],
        )
        obs_rej = self.verifier._observe_manual_criteria(
            rej_api, repo_name, post["manual_testing_boundary"],
            linked_open_pr_discoverer=lambda *a, **kw: [],
            labeled_cleanup_target_discoverer=lambda *a, **kw: [],
        )
        self.assertTrue(any(ep.startswith(f"repos/{repo_name}/pulls/555/reviews") for ep in rej_api.seen))
        res_rej = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_rej}),
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertFalse(res_rej["manual_handoff_verified"])
        self.assertEqual(res_rej["status"], "pending_manual_handoff")
        self.assertTrue(
            any("rejected" in b.lower() or "555000999" in b for b in res_rej["manual_handoff"]["blockers"]),
            res_rej["manual_handoff"]["blockers"],
        )

        # (b) Finding 4981230050: older review (submitted_at BEFORE acceptance) edited AFTER
        # acceptance (GraphQL lastEditedAt > acceptance) MUST block completion!
        older_edited_rev = dict(pr_review_reject, submitted_at="2026-06-01T00:03:00Z")
        edited_api = _ReviewRejectGitHub(
            [older_edited_rev],
            graphql_review_nodes=[
                {
                    "databaseId": 555000999,
                    "submittedAt": "2026-06-01T00:03:00Z",
                    "updatedAt": "2026-06-01T00:12:00Z",
                    "lastEditedAt": "2026-06-01T00:12:00Z",
                    "state": "CHANGES_REQUESTED",
                }
            ],
        )
        obs_edited = self.verifier._observe_manual_criteria(
            edited_api, repo_name, post["manual_testing_boundary"],
            linked_open_pr_discoverer=lambda *a, **kw: [],
            labeled_cleanup_target_discoverer=lambda *a, **kw: [],
        )
        res_edited = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_edited}),
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertFalse(res_edited["manual_handoff_verified"])
        self.assertEqual(res_edited["status"], "pending_manual_handoff")

        # (c) Finding 4981230050 fail-closed: older review rejection WITHOUT GraphQL edit
        # timestamp cannot prove chronology and MUST retain the manual-testing hold!
        no_gql_api = _ReviewRejectGitHub([older_edited_rev], graphql_review_nodes=None)
        obs_no_gql = self.verifier._observe_manual_criteria(
            no_gql_api, repo_name, post["manual_testing_boundary"],
            linked_open_pr_discoverer=lambda *a, **kw: [],
            labeled_cleanup_target_discoverer=lambda *a, **kw: [],
        )
        res_no_gql = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_no_gql}),
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertFalse(res_no_gql["manual_handoff_verified"])
        self.assertEqual(res_no_gql["status"], "pending_manual_handoff")

        # (d) Positive control: unedited earlier review rejection (GraphQL updatedAt == submittedAt
        # < acceptance) superseded by later accepted retest passes cleanly.
        earlier_unedited_api = _ReviewRejectGitHub(
            [older_edited_rev],
            graphql_review_nodes=[
                {
                    "databaseId": 555000999,
                    "submittedAt": "2026-06-01T00:03:00Z",
                    "updatedAt": "2026-06-01T00:03:00Z",
                    "lastEditedAt": None,
                    "state": "CHANGES_REQUESTED",
                }
            ],
        )
        obs_earlier = self.verifier._observe_manual_criteria(
            earlier_unedited_api, repo_name, post["manual_testing_boundary"],
            linked_open_pr_discoverer=lambda *a, **kw: [],
            labeled_cleanup_target_discoverer=lambda *a, **kw: [],
        )
        res_earlier = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_earlier}),
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertTrue(res_earlier["manual_handoff_verified"])

        # (e) Negative control: ignoring PENDING draft reviews (not submitted) still passes cleanly
        pending_rev = dict(pr_review_reject, state="PENDING")
        ok_api = _ReviewRejectGitHub([pending_rev])
        obs_ok = self.verifier._observe_manual_criteria(
            ok_api, repo_name, post["manual_testing_boundary"],
            linked_open_pr_discoverer=lambda *a, **kw: [],
            labeled_cleanup_target_discoverer=lambda *a, **kw: [],
        )
        res_ok = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_ok}),
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertTrue(res_ok["manual_handoff_verified"])

        # (f) Finding 4981371567: production worktree_cleanup.GitHub adapter (which has no
        # .graphql method) MUST use `gh api --hostname github.com graphql` so an earlier
        # unedited review rejection superseded by a later accepted retest clears the hold.
        prod_api = wc.GitHub(REPO_ROOT)
        seen_cmds: list[list[str]] = []

        def _fake_execute(cmd, cwd):
            seen_cmds.append(list(cmd))
            if "graphql" in cmd:
                if "reviews(" in " ".join(cmd):
                    return json.dumps(
                        {
                            "data": {
                                "repository": {
                                    "pullRequest": {
                                        "reviews": {
                                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                                            "nodes": [
                                                {
                                                    "databaseId": 555000999,
                                                    "submittedAt": "2026-06-01T00:03:00Z",
                                                    "updatedAt": "2026-06-01T00:03:00Z",
                                                    "lastEditedAt": None,
                                                    "state": "CHANGES_REQUESTED",
                                                }
                                            ],
                                        }
                                    }
                                }
                            }
                        }
                    )
                return json.dumps(
                    {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}}
                )
            endpoint = cmd[-1]
            return json.dumps(_attach_fixture_html(earlier_unedited_api.request(endpoint)))

        with patch.object(wc, "execute", side_effect=_fake_execute):
            obs_prod = self.verifier._observe_manual_criteria(
                prod_api,
                repo_name,
                post["manual_testing_boundary"],
                linked_open_pr_discoverer=lambda *a, **kw: [],
                labeled_cleanup_target_discoverer=lambda *a, **kw: [],
            )
        self.assertTrue(any("graphql" in c and "reviews(" in " ".join(c) for c in seen_cmds), seen_cmds)
        res_prod = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer({"manual_handoff_observations": obs_prod}),
            expected_positive_artifact_sha256=self._DEFAULT_POSITIVE_ARTIFACT_SHA256,
        )
        self.assertTrue(res_prod["manual_handoff_verified"], res_prod["manual_handoff"]["blockers"])

    def test_control_42_metadata_only_manifest_rejects_duplicate_and_arbitrary_allowed_files(self) -> None:
        """PR #555 Review 6415103137 (4980965561) & Review 6415486527 (4981230145):
        1. verify_m13_release_manifest MUST require exact GRADO_RELEASE_REQUIRED_FILES membership.
        2. Provenance attribution validation normalizes inline Markdown emphasis/code syntax."""
        patch_name = self.verifier.GRADO_PATCH_FILENAME
        dup_manifest = copy.deepcopy(self.sample_manifest)
        dup_manifest["allowed_files"] = [patch_name] * 5
        with self.assertRaisesRegex(self.verifier.M13VerificationError, r"manifest\.allowed_files invalid"):
            self.verifier.verify_m13_release_manifest(dup_manifest)

        arb_manifest = copy.deepcopy(self.sample_manifest)
        arb_manifest["allowed_files"] = [patch_name, "a.txt", "b.txt", "c.txt", "d.txt"]
        with self.assertRaisesRegex(self.verifier.M13VerificationError, r"manifest\.allowed_files invalid"):
            self.verifier.verify_m13_release_manifest(arb_manifest)

        # Finding 4981230145: stripping bold/code Markdown formatting from NOTICES.md without
        # altering portrait IDs, symbols, or counts MUST still pass provenance validation.
        notices_src = (REPO_ROOT / self.verifier.NOTICES_REL).read_text(encoding="utf-8")
        plain_notices = notices_src.replace("**`CHAR-ODO`**", "CHAR-ODO").replace("**", "").replace("`", "")
        with tempfile.TemporaryDirectory(prefix="grado-m13-mdnorm-", dir=self.build_dir) as td_s:
            plain_path = pathlib.Path(td_s) / "NOTICES.md"
            plain_path.write_text(plain_notices, encoding="utf-8")
            docs_res = self.verifier.check_m13_release_docs_and_registry(
                REPO_ROOT, notices_path=plain_path
            )
            self.assertEqual(docs_res["status"], "ok")

        # Finding 4981656408: a fenced JSON block with `"mention": "@laqieer"` inside the code
        # fence and NO non-code owner ping outside the fence MUST NOT set `_mention_present=True`.
        fenced_payload = json.dumps(
            {
                "mention": "@laqieer",
                "case_id": "TC-GRADO-M13-001",
                "commit": self.commit,
                "merge_hold": True,
                "closure_hold": True,
            }
        )
        fenced_only_body = f"```json\n{fenced_payload}\n```\n"
        fenced_only_parsed, _ = self.verifier._parse_handoff_comment_body(
            fenced_only_body,
            body_html=_render_fixture_html(fenced_only_body),
            mention="@laqieer",
        )
        self.assertFalse(fenced_only_parsed["_mention_present"])

        fenced_with_ping_body = f"@laqieer Manual handoff activated.\n\n```json\n{fenced_payload}\n```\n"
        fenced_with_ping_parsed, _ = self.verifier._parse_handoff_comment_body(
            fenced_with_ping_body,
            body_html=_render_fixture_html(fenced_with_ping_body),
            mention="@laqieer",
        )
        self.assertTrue(fenced_with_ping_parsed["_mention_present"])

    def test_m13_doc_count_formatting_and_nullable_retained_allocated_bytes(self) -> None:
        # Finding 4984789903: unformatted numeric count (e.g. 7829 vs 7,829) still passes
        # check_m13_release_docs_and_registry, while a drifted count (7830) still fails loudly.
        notices_src = (REPO_ROOT / self.verifier.NOTICES_REL).read_text(encoding="utf-8")
        self.assertIn("7,829", notices_src)
        with tempfile.TemporaryDirectory(prefix="grado-m13-fmt-", dir=self.build_dir) as td_str:
            td = pathlib.Path(td_str)
            unformatted = td / "NOTICES.md"
            unformatted.write_text(notices_src.replace("7,829", "7829"), encoding="utf-8")
            ok_res = self.verifier.check_m13_release_docs_and_registry(REPO_ROOT, notices_path=unformatted)
            self.assertEqual(ok_res["status"], "ok")

            drifted = td / "NOTICES_DRIFT.md"
            drifted.write_text(notices_src.replace("7,829", "7830"), encoding="utf-8")
            with self.assertRaises(self.verifier.M13VerificationError):
                self.verifier.check_m13_release_docs_and_registry(REPO_ROOT, notices_path=drifted)

        # Finding 4984789955: retained worktree row omitting allocated_bytes normalizes cleanly to None (no KeyError).
        report = {
            "mode": "dry-run",
            "repository": "laqieer/fireemblem8-expansion",
            "results": [
                {
                    "path": "/workspace/coordinator",
                    "decision": "retained",
                    "reasons": ["preserved-active-workspace"],
                }
            ],
        }
        norm = self.verifier.validate_worktree_cleanup_plan(report)
        self.assertEqual(norm["retained_count"], 1)
        self.assertIsNone(norm["results"][0]["allocated_bytes"])

        # Finding 4984977065: inline <code> cannot join surrounding fragments into a synthetic @laqieer mention.
        split_mention_parsed, _ = self.verifier._parse_handoff_comment_body(
            "@la`NOT-A-MENTION`qieer",
            body_html="<p>@la<code>NOT-A-MENTION</code>qieer</p>",
            mention="@laqieer",
        )
        self.assertFalse(split_mention_parsed["_mention_present"])

        # Finding 4985138724: invented allocated_bytes or retention reasons on a submitted retained
        # worktree row MUST be rejected against the live planner observation!
        live_obs = {
            "registered_worktrees": ["/workspace/coordinator"],
            "live_plan": {
                "mode": "dry-run",
                "repository": "laqieer/fireemblem8-expansion",
                "results": [
                    {
                        "path": "/workspace/coordinator",
                        "decision": "retained",
                        "reasons": ["preserved-active-workspace"],
                        "allocated_bytes": 123456,
                    }
                ],
            },
            "error": None,
        }
        good_sub = self.verifier.validate_worktree_cleanup_plan(live_obs["live_plan"])
        ok_auth = self.verifier._reconcile_authoritative_worktree_cleanup(good_sub, live_obs)
        self.assertTrue(ok_auth["verified"])

        for bad_name, bad_patch in (
            ("invented_bytes", {"allocated_bytes": 999999}),
            ("invented_reasons", {"reasons": ["made-up-reason"]}),
        ):
            bad_raw = copy.deepcopy(live_obs["live_plan"])
            bad_raw["results"][0].update(bad_patch)
            bad_sub = self.verifier.validate_worktree_cleanup_plan(bad_raw)
            bad_auth = self.verifier._reconcile_authoritative_worktree_cleanup(bad_sub, live_obs)
            self.assertFalse(bad_auth["verified"], bad_name)
            self.assertTrue(any("/workspace/coordinator" in b for b in bad_auth["blockers"]), bad_name)

        # Finding 4985247411: _query_closed_by_prs_graphql must paginate across multiple pages
        # and fail closed under strict=True when pageInfo is missing, cursor is missing/repeating,
        # or pagination exceeds max_pages.
        class _PagedGqlApi:
            def __init__(self, pages):
                self._pages = pages
                self.calls = []

            def graphql(self, _query, variables):
                self.calls.append(dict(variables))
                cur = variables.get("cursor")
                return self._pages[cur]

        paged_api = _PagedGqlApi(
            {
                None: {
                    "data": {
                        "repository": {
                            "issue": {
                                "closedByPullRequestsReferences": {
                                    "pageInfo": {"hasNextPage": True, "endCursor": "CUR_P2"},
                                    "nodes": [{"number": 101, "merged": True, "repository": {"nameWithOwner": "laqieer/fireemblem8-expansion"}}],
                                }
                            }
                        }
                    }
                },
                "CUR_P2": {
                    "data": {
                        "repository": {
                            "issue": {
                                "closedByPullRequestsReferences": {
                                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": [{"number": 202, "merged": False, "repository": {"nameWithOwner": "laqieer/fireemblem8-expansion"}}],
                                }
                            }
                        }
                    }
                },
            }
        )
        found = self.verifier._query_closed_by_prs_graphql(
            paged_api, "laqieer/fireemblem8-expansion", 341, include_unmerged=True, strict=True
        )
        self.assertEqual(
            found,
            frozenset(
                {
                    ("laqieer/fireemblem8-expansion", 101),
                    ("laqieer/fireemblem8-expansion", 202),
                }
            ),
        )
        self.assertEqual(len(paged_api.calls), 2)

        # Fail closed when pagination remains incomplete at max_pages
        with self.assertRaisesRegex(wc.Retain, r"pagination exceeded"):
            self.verifier._query_closed_by_prs_graphql(
                paged_api, "laqieer/fireemblem8-expansion", 341, include_unmerged=True, strict=True, max_pages=1
            )

        # Fail closed when pageInfo is missing under strict=True
        no_pageinfo_api = _PagedGqlApi(
            {None: {"data": {"repository": {"issue": {"closedByPullRequestsReferences": {"nodes": []}}}}}}
        )
        with self.assertRaisesRegex(wc.Retain, r"pageInfo\.hasNextPage"):
            self.verifier._query_closed_by_prs_graphql(
                no_pageinfo_api, "laqieer/fireemblem8-expansion", 341, include_unmerged=True, strict=True
            )

        # Fail closed when hasNextPage=True but endCursor is missing
        missing_cursor_api = _PagedGqlApi(
            {
                None: {
                    "data": {
                        "repository": {
                            "issue": {
                                "closedByPullRequestsReferences": {
                                    "pageInfo": {"hasNextPage": True, "endCursor": None},
                                    "nodes": [],
                                }
                            }
                        }
                    }
                }
            }
        )
        with self.assertRaisesRegex(wc.Retain, r"missing or repeating endCursor"):
            self.verifier._query_closed_by_prs_graphql(
                missing_cursor_api, "laqieer/fireemblem8-expansion", 341, include_unmerged=True, strict=True
            )


if __name__ == "__main__":
    unittest.main()
