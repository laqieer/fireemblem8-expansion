"""Focused behavioral release-publication and completion-evidence tests for Restoration of Grado M13 (#341 / TC-GRADO-M13-001)."""

from __future__ import annotations

import copy
import importlib.util
import os
import pathlib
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
from scripts.modernize import bps_patch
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

    def _valid_post_merge_evidence(self) -> dict:
        return {
            "schema_version": 1,
            "issue": "#341",
            "case_id": "TC-GRADO-M13-001",
            "stage": "post_merge",
            "master_commit": "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d",
            "master_build_run_id": 987654321,
            "remote_completion_check_passed": True,
            "dependent_issues": {
                issue: {"status": "closed"} for issue in self.verifier.REQUIRED_DEPENDENT_ISSUES
            },
            "retrospective": copy.deepcopy(self.verifier.DEFAULT_DELIVERY_RETROSPECTIVE),
            "manual_testing_boundary": copy.deepcopy(self.verifier.M13_MANUAL_TESTING_BOUNDARY),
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
                    {
                        "path": "/workspace/completed-m12",
                        "decision": "eligible",
                        "reasons": [],
                        "allocated_bytes": 409600,
                    },
                ],
            },
        }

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

        # Complete synthetic post-merge evidence fixture validates cleanly
        post = self._valid_post_merge_evidence()
        post_res = self.verifier.validate_m13_completion_evidence(
            post,
            active_worktree_paths=["/workspace/coordinator"],
        )
        self.assertEqual(post_res["status"], "complete")
        self.assertTrue(post_res["publish_ready_for_closure"])
        self.assertEqual(post_res["master_commit"], post["master_commit"])
        self.assertEqual(post_res["master_build_run_id"], 987654321)
        self.assertTrue(post_res["remote_completion_check_passed"])
        self.assertFalse(post_res["manual_testing_bypassed"])
        self.assertEqual(post_res["pending_dependent_issues"], [])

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


if __name__ == "__main__":
    unittest.main()
