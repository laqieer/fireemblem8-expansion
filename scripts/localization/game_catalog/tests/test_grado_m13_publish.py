"""Focused behavioral release-publication and completion-evidence tests for Restoration of Grado M13 (#341 / TC-GRADO-M13-001)."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import pathlib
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


class _DeterministicWorktreeGitHub(wc.GitHub):
    """Deterministic in-memory GitHub API stub for real disposable-Git worktree_cleanup tests."""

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
            },
        }

    def _passing_delivery_observer(self, overrides: dict | None = None):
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
                "dependent_issues": {
                    issue: {"number": int(issue.lstrip("#")), "state": "closed", "state_reason": "completed"}
                    for issue in self.verifier.REQUIRED_DEPENDENT_ISSUES
                },
                "errors": [],
            }
            if overrides:
                for k, v in overrides.items():
                    if isinstance(v, dict) and isinstance(obs.get(k), dict):
                        obs[k] = {**obs[k], **v}
                    else:
                        obs[k] = v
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
        # grant publish_ready_for_closure=True or status=="complete" — only schema_valid_only!
        post = self._valid_post_merge_evidence()
        offline_res = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
        )
        self.assertEqual(offline_res["status"], "schema_valid_only")
        self.assertFalse(offline_res["publish_ready_for_closure"])
        self.assertFalse(offline_res["authoritatively_verified"])
        self.assertTrue(offline_res["worktree_cleanup_complete"])
        self.assertTrue(offline_res["manual_handoff_verified"])

        # Complete post-merge evidence WITH authoritative delivery verification passes cleanly!
        post_res = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(),
        )
        self.assertEqual(post_res["status"], "complete")
        self.assertTrue(post_res["publish_ready_for_closure"])
        self.assertTrue(post_res["authoritatively_verified"])
        self.assertTrue(post_res["worktree_cleanup_complete"])
        self.assertTrue(post_res["manual_handoff_verified"])
        self.assertEqual(post_res["master_commit"], post["master_commit"])
        self.assertEqual(post_res["master_build_run_id"], 987654321)
        self.assertTrue(post_res["remote_completion_check_passed"])
        self.assertFalse(post_res["manual_testing_bypassed"])
        self.assertEqual(post_res["pending_dependent_issues"], [])

        # Conservative dry-run worktree report where ALL targets are retained with valid reasons
        # MUST remain acceptable for completion (zero unapplied eligible targets).
        post_all_retained = self._valid_post_merge_evidence()
        post_all_retained["worktree_cleanup"] = {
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
                    "path": "/workspace/ambiguous-detached",
                    "decision": "retained",
                    "reasons": ["bare/detached/ambiguous worktree"],
                    "allocated_bytes": None,
                },
            ],
        }
        retained_res = self.verifier.validate_m13_completion_evidence(
            post_all_retained,
            active_worktree_paths=["/workspace/coordinator"],
            dirty_or_ambiguous_worktree_paths=["/workspace/ambiguous-detached"],
            delivery_observer=self._passing_delivery_observer(),
        )
        self.assertEqual(retained_res["status"], "complete")
        self.assertTrue(retained_res["publish_ready_for_closure"])
        self.assertTrue(retained_res["worktree_cleanup_complete"])
        self.assertEqual(retained_res["unapplied_eligible_worktrees"], [])

    def test_m13_authoritative_delivery_observer_live_adapter_wiring(self) -> None:
        master_sha = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d"
        run_id = 987654321
        repo_name = "laqieer/fireemblem8-expansion"

        class _LiveObserverGitHub(wc.GitHub):
            def __init__(self, root: pathlib.Path):
                super().__init__(root)
                self.seen_endpoints: list[str] = []

            def request(self, endpoint: str):
                self.seen_endpoints.append(endpoint)
                if endpoint == f"repos/{repo_name}/git/ref/heads/master":
                    return {"ref": "refs/heads/master", "object": {"type": "commit", "sha": master_sha}}
                if endpoint == f"repos/{repo_name}/actions/runs/{run_id}":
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
                prefix = f"repos/{repo_name}/issues/"
                if endpoint.startswith(prefix):
                    num = int(endpoint.removeprefix(prefix))
                    return {"number": num, "state": "closed", "state_reason": "completed"}
                raise AssertionError(f"unexpected endpoint: {endpoint}")

        fake_api = _LiveObserverGitHub(REPO_ROOT)
        real_run = subprocess.run

        def _fake_run(cmd, **kwargs):
            if cmd[:3] == ["git", "rev-parse", "--verify"] and "refs/remotes/origin/master" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=master_sha + "\n", stderr="")
            if cmd == ["make", "remote-completion-check"]:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=f"Remote completion gate passed: {master_sha} ({repo_name})\n",
                    stderr="",
                )
            return real_run(cmd, **kwargs)

        with patch.object(self.verifier.subprocess, "run", side_effect=_fake_run):
            obs = self.verifier.observe_m13_authoritative_delivery(
                REPO_ROOT, master_sha, run_id, github_adapter=fake_api
            )
        ev = self.verifier._evaluate_authoritative_observation(
            obs, master_commit=master_sha, master_build_run_id=run_id
        )
        self.assertTrue(ev["verified"], ev)
        self.assertEqual(ev["dependent_issues_closed"], len(self.verifier.REQUIRED_DEPENDENT_ISSUES))
        self.assertIn(f"repos/{repo_name}/actions/runs/{run_id}", fake_api.seen_endpoints)
        self.assertIn(f"repos/{repo_name}/issues/340", fake_api.seen_endpoints)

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
        ev_freed_row["worktree_cleanup"]["results"][1]["freed_bytes"] = 409600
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

        # 7d. Disallowed decision ('eligible' in apply mode, or non-vocabulary 'removable') fails schema
        ev_bad_apply = self._valid_post_merge_evidence()
        ev_bad_apply["worktree_cleanup"]["results"][1]["decision"] = "eligible"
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

        # 8d. Failed make remote-completion-check blocks completion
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
        self.assertTrue(any("remote-completion-check" in b for b in res_rcc["authoritative_delivery"]["blockers"]))

        # 8e. Still-open dependent issue (#340) on GitHub blocks completion
        res_issue = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
            delivery_observer=self._passing_delivery_observer(
                {"dependent_issues": {"#340": {"number": 340, "state": "open", "state_reason": None}}}
            ),
        )
        self.assertEqual(res_issue["status"], "pending_authoritative_delivery")
        self.assertFalse(res_issue["publish_ready_for_closure"])
        self.assertFalse(res_issue["authoritatively_verified"])
        self.assertTrue(any("#340" in b for b in res_issue["authoritative_delivery"]["blockers"]))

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

            # Stage real production-contract packages (one matching master_sha, one for other_sha)
            prod_base_file = td / "prod_fe8u.bin"
            prod_base_file.write_bytes(prod_base)
            prod_pkg_ok = td / "prod-pkg-ok"
            prod_pkg_wrong_commit = td / "prod-pkg-wrong-commit"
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

            with patch.object(patch_release, "FE8U_REV0", prod_contract):
                # 10d. Production package whose git_commit != master_commit stays non-release!
                res_wrong_commit = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_wrong_commit,
                    base_rom_path=prod_base_file,
                    evidence_path=ev_path,
                    delivery_observer=obs,
                )
                self.assertEqual(res_wrong_commit["package_qualification_mode"], "production_package")
                self.assertFalse(res_wrong_commit["release_qualified"])
                self.assertFalse(res_wrong_commit["publish_ready_for_closure"])
                self.assertEqual(res_wrong_commit["status"], "pending_production_package")
                self.assertTrue(
                    any("git_commit" in r for r in res_wrong_commit["package_qualification_reasons"])
                )

                # 10e. Positive control: production package bound to exact master_commit + all gates
                # green reaches release_qualified=True, publish_ready_for_closure=True, status='complete'!
                res_prod_ok = self.verifier.check_m13_all(
                    REPO_ROOT,
                    package_dir=prod_pkg_ok,
                    base_rom_path=prod_base_file,
                    evidence_path=ev_path,
                    delivery_observer=obs,
                )
                self.assertEqual(res_prod_ok["package_qualification_mode"], "production_package")
                self.assertTrue(res_prod_ok["release_qualified"])
                self.assertTrue(res_prod_ok["authoritatively_verified"])
                self.assertTrue(res_prod_ok["publish_ready_for_closure"])
                self.assertEqual(res_prod_ok["status"], "complete")


if __name__ == "__main__":
    unittest.main()
