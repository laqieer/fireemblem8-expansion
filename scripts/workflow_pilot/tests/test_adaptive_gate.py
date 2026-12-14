"""TC-WORKFLOW-REVIEW-FIRST-001: real seams and bounded scheduling controls."""

import copy
import ast
import base64
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator

from scripts.workflow_pilot import adaptive_gate as gate
from scripts.workflow_pilot import agent_handoff as handoff
from scripts.workflow_pilot import candidate_evidence
from scripts.workflow_pilot import coordinator_observations as observations
from scripts.workflow_pilot import pr_metadata as github
from scripts.workflow_pilot import raw_diff_check as raw
from scripts.workflow_pilot import reporter, review_family as review
from scripts.workflow_pilot import trusted_review_gate
from scripts.workflow_pilot import event_classifier
from scripts.workflow_pilot.tests.review_support import diff_scope_assessments
from scripts.workflow_pilot.tests.test_agent_handoff import GitFixture, at_offset, write_json, git


ROOT = Path(__file__).resolve().parents[3]


def git_commit_utc(root, revision):
    seconds = int(git(root, "show", "-s", "--format=%ct", revision))
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


def decisions(number=191, risks=("none",), mode="concurrent", *, paused=False):
    return {"schema_version": 1, "artifacts": [], "pull_requests": [{
        "pull_request": number, "risk_boundaries": list(risks), "gate_mode": mode,
        "threshold": {"triggers": ["none"], "override_history": []},
        "stack": {"depth": 0, "parent_pr": None, "exception_reason": None},
        "pilot": {"included": False, "disposition": "paused" if paused else "excluded"},
    }]}


def completed_cli_review(root, base, head, scope, identity, *, implementer, time_scale=1,
                         diff_limit=None):
    reader = trusted_review_gate.CandidateReader(root, base, head)
    instructions = review._review_instructions(
        head, scope, "[]", base=base, checkout=str(root))
    diff = reader.base_tree.git(
        "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color",
        "--unified=3", base, head, "--").decode()
    if diff_limit is not None:
        diff = diff[:diff_limit]
    anchor = datetime.now(timezone.utc)

    def event(kind, seconds, owner, data):
        recorded_at = (anchor + timedelta(seconds=seconds * time_scale)).isoformat().replace("+00:00", "Z")
        return ("root", {"type": kind, "timestamp": recorded_at,
                         "agentId": owner, "data": data})

    events = (
        event("tool.execution_start", -100, "coordinator", {
            "toolCallId": "review-task", "toolName": "task",
            "arguments": {"agent_type": "code-review", "prompt": instructions}}),
        event("subagent.started", -99, "reviewer", {
            "toolCallId": "review-task", "interactionId": "review-turn",
            "agentType": "code-review"}),
        event("user.message", -98, "reviewer", {
            "source": "agent-root", "interactionId": "review-turn", "turnId": "turn-1",
            "transformedContent": instructions}),
        event("tool.execution_start", -97, "reviewer", {
            "turnId": "turn-1", "toolCallId": "review-diff",
            "toolName": "bash", "arguments": {
                "command": f"git -C {root} diff {base}..{head}"}}),
        event("tool.execution_complete", -96, "reviewer", {
            "interactionId": "review-turn", "turnId": "turn-1", "toolCallId": "review-diff",
            "success": True, "result": {"content": diff}}),
        event("assistant.message", -95, "reviewer", {
            "interactionId": "review-turn", "turnId": "turn-1",
            "phase": "final_answer", "content": "No findings."}),
        event("subagent.completed", -90, "reviewer", {"toolCallId": "review-task"}),
        event("tool.execution_complete", -98, "coordinator", {
            "toolCallId": "review-task", "success": True}),
    )
    session = review.ReviewSession(
        "coordinator", implementer, scope, head, identity=identity,
        owners=review.ReviewOwnership(), readers={"read-candidate": reader})
    runtime = review.CliReviewRuntime(
        events, dispatch_id="review-task", root_session_id="root", candidate_reader=reader)
    session.begin(runtime, "reviewer")
    session.finish(runtime)
    session.triage_report(
        session.report, (), shell_assessments=(("review-diff", "read-only"),),
        file_scope_assessments=diff_scope_assessments(reader))
    return session


def model_control(decision, pr):
    """Explicit typed observation for reducer-only fixtures, not provider evidence."""
    return replace(decision, control=gate.PilotControl(
        pr.repository, pr.repository_id, "master", pr.base_sha, "c" * 40, False, at_offset(-150)))


def git_scope_files(root, base, head):
    stats = {}
    for row in git(root, "diff", "--numstat", "--no-renames", base, head).splitlines():
        added, deleted, name = row.split("\t")
        stats[name] = (int(added), int(deleted))
    files = []
    for name, (old_mode, new_mode, old_oid, new_oid) in handoff._changes(root, base, head).items():
        added, deleted = stats[name]
        files.append({
            "filename": name, "sha": (old_oid if new_mode == b"000000" else new_oid).decode(),
            "status": "removed" if new_mode == b"000000" else
                      "added" if old_mode == b"000000" else "modified",
            "additions": added, "deletions": deleted, "changes": added + deleted})
    return files


class ModeTests(unittest.TestCase):
    def select(self, raw, lines=100):
        return gate.select_mode(raw, number=191, head_sha="a" * 40,
                                decision_oid="b" * 40, changed_lines=lines)

    def test_named_risks_size_small_unknown_and_pause_reuse_the_record(self):
        for risk in gate.HIGH_RISKS:
            with self.subTest(risk=risk):
                actual = self.select(decisions(risks=(risk,)))
                self.assertEqual(actual.mode, "review-first")
                self.assertTrue(actual.pre_review_required)
        for count, expected in ((0, "concurrent"), (2000, "concurrent"), (2001, "review-first")):
            self.assertEqual(self.select(decisions(), count).mode, expected)
        for raw in (None, {}, decisions(number=192), decisions(risks=("unknown",))):
            result = self.select(raw, 5000)
            self.assertEqual(result.mode, "concurrent")
            self.assertFalse(result.known)
            self.assertIn("unknown-decision", result.reason)
        paused = self.select(decisions(risks=("save",), paused=True), 5000)
        self.assertEqual(paused.mode, "concurrent")
        self.assertTrue(paused.pre_review_required)
        self.assertTrue(paused.paused)

    def test_unavailable_override_provenance_is_visible_and_broader(self):
        raw = decisions(risks=("generated-data",))
        raw["pull_requests"][0]["threshold"]["override_history"] = [
            {"enabled": True, "reason": "Generated-only size is not semantic risk"}]
        selected = self.select(raw, 5000)
        self.assertFalse(selected.known)
        self.assertEqual(selected.mode, "concurrent")
        self.assertIn("override", selected.reason)
        self.assertEqual(self.select(decisions(risks=("save",), mode="concurrent")).mode, "review-first")

    def test_provenance_callback_without_scope_is_not_an_override(self):
        raw = decisions()
        raw["pull_requests"][0]["threshold"]["override_history"] = [
            {"enabled": True, "reason": "A reason cannot supply missing scope evidence"}]
        selected = gate.select_mode(raw, number=191, head_sha="a" * 40, decision_oid="b" * 40,
                                    changed_lines=3000, verify_override=lambda record: None)
        self.assertFalse(selected.known)
        self.assertEqual(selected.mode, "concurrent")
        self.assertIn("scope authority unavailable", selected.reason)

    def test_actual_git_pre_review_override_and_late_introduction(self):
        from scripts.workflow_pilot.tests import test_reporter as fixtures
        fixtures.TEST_ARTIFACTS.mkdir(parents=True, exist_ok=True)
        for introduction, accepted in (("a", True), ("c", False)):
            with self.subTest(introduction=introduction):
                owner = fixtures.FailClosedDataTests()
                self.addCleanup(owner.doCleanups)
                root, fixture, raw, _, shas = owner.make_override_case(
                    introduction=introduction, marker_path="docs/override.md", marker_lines=3000)
                data = reporter.validate_fixture(fixture)
                data["repository_authority"] = reporter.validate_repository_authority(root, data)
                head = data["pull_requests"][1]["head_sha"]
                oid = reporter.run_git(root, "rev-parse", head + ":" + str(reporter.DECISION_RECORD_PATH))
                selected = gate.select_mode(
                    raw, number=1, head_sha=head, decision_oid=oid.decode().strip(),
                    changed_lines=sum(item["changes"] for item in git_scope_files(root, shas["0"], head)),
                    data=data, repository_root=root)
                self.assertEqual(selected.known, accepted, selected.reason)
                self.assertEqual(selected.mode, "concurrent")
                self.assertTrue(selected.pre_review_required, "timing override must not waive local review")
                self.assertEqual(selected.reason == "validated-pre-review-override", accepted)

    def test_safety_pause_uses_existing_events_and_never_counts_fixtures(self):
        raw = decisions()
        record = raw["pull_requests"][0]
        self.assertEqual(gate.pause_for_safety(record, [{"id": "unrelated", "type": "pilot_coordination"}]), ())
        for event_type in ("broken_master", "security_finding", "escaped_defect"):
            self.assertEqual(gate.pause_for_safety(record, [{"id": event_type, "type": event_type}]),
                             (event_type,))
        self.assertEqual(record["pilot"]["disposition"], "paused")
        self.assertFalse(record["pilot"]["included"])

    def test_live_decisions_can_be_projected_without_changing_the_frozen_cohort(self):
        raw = decisions(number=150)
        baseline = copy.deepcopy(raw)
        raw["pull_requests"].extend(decisions(number=191, mode="review-first")["pull_requests"])
        self.assertEqual(reporter.project_cohort_decisions(raw, {150}), baseline)
        self.assertEqual(len(raw["pull_requests"]), 2)
        with self.assertRaises(reporter.PilotDataError):
            reporter.project_cohort_decisions(
                {**raw, "pull_requests": [*raw["pull_requests"], raw["pull_requests"][0]]}, {150})


class OverrideScopeTests(unittest.TestCase):
    def setUp(self):
        control = patch.object(gate, "fetch_pilot_control", side_effect=lambda client, repository, repository_id=None:
                               gate.PilotControl(repository, repository_id or 1, "master", "a" * 40,
                                                 "b" * 40, False, at_offset(-1)))
        control.start()
        self.addCleanup(control.stop)

    def route(self, category, *, risk="none", fault=None):
        from scripts.workflow_pilot.tests import test_pr_metadata as m
        artifacts = ROOT / "build/test-artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        owned = tempfile.TemporaryDirectory(prefix="override-scope-", dir=artifacts)
        self.addCleanup(owned.cleanup)
        root = Path(owned.name)
        git(root, "init", "-b", m.HEAD_REF)
        git(root, "config", "user.name", "Scope regression")
        git(root, "config", "user.email", "scope@example.invalid")
        path = {
            "generated": "src/data/supports.json",
            "localization": "texts/expansion/catalog.en.json",
            "docs": "docs/scope.md", "delete": "src/retired.c",
            "runtime": "src/runtime.c", "archival": "asm/archive.s",
            "spoofed": "src/generated/claimed.c", "partial-delete": "src/retired.c",
            "renamed-runtime": "src/runtime.c", "renamed-docs": "docs/old.md",
        }[category]
        if category in {"generated", "localization"}:
            before = (ROOT / path).read_text()
            after = before + "\n" * 2100
            self.assertEqual(json.loads(before), json.loads(after))
        else:
            before = "old\n" * 2100
            after = None if category == "delete" else (
                "old\n" if category == "partial-delete" else "new\n" * 2100)
        if category.startswith("renamed-"):
            before, after = "old\n" * 4200, "old\n" * 4200 + "new\n" * 2100
        source = root / path
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(before)
        raw = decisions(m.PR_NUMBER, (risk,))
        if fault == "reordered":
            raw["pull_requests"].extend(decisions(m.PR_NUMBER + 1)["pull_requests"])
        decision_path = root / reporter.DECISION_RECORD_PATH
        decision_path.parent.mkdir(parents=True)
        write_json(decision_path, raw)
        git(root, "add", ".")
        git(root, "commit", "-m", "Scope base")
        base = git(root, "rev-parse", "HEAD")
        git(root, "branch", "master", base)
        raw["pull_requests"][0]["threshold"]["override_history"] = [
            {"enabled": True, "reason": "Generated, localized, documented or bulk deletion work"}]
        if fault == "reordered":
            raw["pull_requests"].reverse()
        if fault in {"other-decision", "masked-decision"}:
            raw["pull_requests"].extend(decisions(m.PR_NUMBER + 1)["pull_requests"])
        write_json(decision_path, raw)
        if after is None:
            source.unlink()
        else:
            source.write_text(after)
        if category.startswith("renamed-"):
            destination = root / "docs/moved.md"
            destination.parent.mkdir(exist_ok=True)
            source.rename(destination)
        if fault == "mixed":
            (root / "src").mkdir(exist_ok=True)
            (root / "src/other.c").write_text("int runtime_change;\n")
        git(root, "add", ".")
        git(root, "commit", "-m", "Actual scope delta and timing record")
        head = git(root, "rev-parse", "HEAD")
        if fault in {"advanced-base", "masked-decision"}:
            upstream = reporter.load_decisions_from_commit(root, base)
            upstream["pull_requests"].extend(decisions(m.PR_NUMBER + 1)["pull_requests"])
            git(root, "checkout", "master")
            write_json(decision_path, upstream)
            git(root, "add", ".")
            git(root, "commit", "-m", "Independent integration-base metadata")
            base = git(root, "rev-parse", "HEAD")
        frozen = git(root, "merge-base", "--all", base, head)
        files = git_scope_files(root, frozen, head)
        if category.startswith("renamed-"):
            renames = [row.split("\t") for row in git(root, "diff", "--name-status", "-M", frozen, head).splitlines()
                       if row.startswith("R")]
            self.assertEqual(len(renames), 1)
            _, old, new = renames[0]
            stats = [row.split("\t") for row in git(root, "diff", "--numstat", "-M", frozen, head).splitlines()
                     if not row.endswith(str(reporter.DECISION_RECORD_PATH))]
            self.assertEqual(len(stats), 1)
            added, deleted = map(int, stats[0][:2])
            files = [item for item in files if item["filename"] not in {old, new}]
            files.append({"filename": new, "previous_filename": old, "status": "renamed",
                          "sha": git(root, "rev-parse", head + ":" + new),
                          "additions": added, "deletions": deleted, "changes": added + deleted})
        pr = m._pr(head=head, base=base)
        pr.update(changed_files=len(files), additions=sum(item["additions"] for item in files),
                  deletions=sum(item["deletions"] for item in files))
        payload = {"number": m.PR_NUMBER, "action": "synchronize", "pull_request": copy.deepcopy(pr)}
        event = event_classifier.classify_event(
            "pull_request", payload, github_ref=f"refs/pull/{m.PR_NUMBER}/merge", github_sha="f" * 40,
            pr_base_sha=base, pr_head_sha=head, push_sha="")
        endpoint = m._endpoint(f"compare/{base}...{head}")
        comparison = {"url": github._api_url(endpoint), "base_commit": {"sha": base},
                      "merge_base_commit": {"sha": git(root, "merge-base", "--all", base, head)},
                      "total_commits": 1, "commits": [{"sha": head}], "files": files}
        if fault == "missing":
            comparison.pop("files")
        elif fault == "truncated":
            comparison["files"] = files[:-1]
        elif fault == "stale":
            comparison["commits"] = [{"sha": base}]
        elif fault == "commit-truncated":
            comparison["total_commits"] = 2
        elif fault == "foreign-url":
            comparison["url"] = comparison["url"].replace("owner/repo", "foreign/repo")
        elif fault == "missing-count":
            pr.pop("changed_files")
        elif fault == "bad-status":
            comparison["files"][-1]["status"] = "claimed-generated"
        elif fault == "wrong-count":
            comparison["files"][-1]["changes"] += 1
        committed = git_commit_utc(root, head)
        submitted = (reporter.parse_time(committed, "commit") + timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
        if fault == "late":
            submitted = committed
        review_data = {"data": {"repository": {"nameWithOwner": m.REPOSITORY, "pullRequest": {
            "number": m.PR_NUMBER, "baseRefOid": base, "headRefOid": head,
            "reviews": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [{
                "id": "scope-review", "state": "APPROVED", "submittedAt": submitted,
                "body": "", "commit": {"oid": head},
                "author": {"__typename": "Bot", "id": "BOT_kgDOCnlnWA",
                           "login": "copilot-pull-request-reviewer"},
                "comments": {"pageInfo": {"hasNextPage": False}, "nodes": []},
            }]}, "reviewThreads": {"pageInfo": {"hasNextPage": False}, "nodes": []},
        }}}}
        responses = {
            ("GET", m._endpoint("").rstrip("/")): {
                "id": m.REPOSITORY_ID, "full_name": m.REPOSITORY, "default_branch": "master"},
            ("GET", m._endpoint(f"pulls/{m.PR_NUMBER}")): pr,
            ("GET", endpoint): comparison,
            ("GET", m._endpoint(f"compare/{head}...{head}")): {
                "base_commit": {"sha": head}, "merge_base_commit": {"sha": head}},
            ("GET", m._endpoint(f"git/commits/{head}")): {"sha": head, "committer": {"date": committed}},
            ("POST", "graphql"): review_data,
        }
        for revision in {base, frozen, head}:
            content = reporter.run_git(root, "show", revision + ":" + str(reporter.DECISION_RECORD_PATH))
            responses[("GET", m._query("contents/" + str(reporter.DECISION_RECORD_PATH), [("ref", revision)]))] = {
                "path": str(reporter.DECISION_RECORD_PATH), "type": "file", "encoding": "base64",
                "sha": git(root, "rev-parse", revision + ":" + str(reporter.DECISION_RECORD_PATH)),
                "content": base64.b64encode(content).decode()}
        calls = []

        def transport(argv, **kwargs):
            method = argv[argv.index("--method") + 1]
            target = argv[argv.index("X-GitHub-Api-Version: 2022-11-28") + 1]
            calls.append((method, target))
            if fault in {"head-moves", "base-ref-moves"} and calls.count(("GET", endpoint)) >= 2 and target.endswith(
                    f"pulls/{m.PR_NUMBER}"):
                if fault == "head-moves":
                    (root / "later.md").write_text("A genuinely newer local Git candidate\n")
                    git(root, "add", ".")
                    git(root, "commit", "-m", "Candidate advanced during observation")
                    pr["head"]["sha"] = git(root, "rev-parse", "HEAD")
                else:
                    git(root, "branch", "retargeted", base)
                    pr["base"]["ref"] = "retargeted"
            headers = "HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n"
            if fault == "paginated" and target == endpoint:
                headers += f'Link: <{github._api_url(endpoint)}?page=2>; rel="next"\r\n'
            body = json.dumps(responses[(method, target)])
            return subprocess.CompletedProcess(argv, 0, (headers + "\r\n" + body).encode(), b"")

        result, selected, _ = gate.route_event(
            github.GitHubClient("/usr/bin/gh", runner=transport), event, payload, m.REPOSITORY)
        self.observed = {"category": category, "risk": risk, "fault": fault, "base": base, "head": head,
                         "root": root, "committed": committed,
                         "files": files, "calls": calls, "decision": asdict(selected),
                         "classification": result.classification}
        return result, selected

    def test_scope_route_uses_the_same_commit_instant_in_different_git_timezones(self):
        git_environment = raw.git_environment
        expected_epoch = 1704164645
        for zone, offsets in (("UTC", ("Z", "+00:00")), ("UTC-8", ("+08:00",))):
            with self.subTest(zone=zone), patch.object(
                raw, "git_environment", side_effect=lambda: {
                    **git_environment(), "TZ": zone,
                    "GIT_AUTHOR_DATE": f"@{expected_epoch}",
                    "GIT_COMMITTER_DATE": f"@{expected_epoch}",
                }
            ):
                result, selected = self.route("docs", risk="security")
                self.assertEqual((selected.reason, result.classification), ("named-risk", "review-first"))
                root, head = self.observed["root"], self.observed["head"]
                native = git(root, "show", "-s", "--format=%cI", head)
                epoch = int(git(root, "show", "-s", "--format=%ct", head))
                self.assertTrue(native.endswith(offsets), native)
                self.assertEqual(epoch, expected_epoch)
                self.assertEqual(
                    reporter.parse_time(self.observed["committed"], "commit").timestamp(),
                    epoch,
                )

    def test_only_actual_eligible_categories_honor_a_timely_override(self):
        for category, fault in (("generated", None), ("localization", None), ("docs", None),
                                ("delete", None), ("docs", "reordered"), ("renamed-docs", None)):
            with self.subTest(category=category, fault=fault):
                result, selected = self.route(category, fault=fault)
                self.assertTrue(selected.known, self.observed)
                self.assertEqual(selected.reason, "validated-pre-review-override")
                self.assertEqual(result.classification, "full")

    def test_known_ineligible_runtime_archival_and_claims_keep_size_timing(self):
        for category, risk, fault in (
            ("runtime", "runtime", None), ("archival", "archival", None),
            ("runtime", "none", None), ("runtime", "generated-data", None),
            ("spoofed", "generated-data", None), ("partial-delete", "none", None),
            ("renamed-runtime", "none", None),
            ("generated", "generated-data", "mixed"), ("docs", "none", "other-decision"),
        ):
            with self.subTest(category=category, risk=risk, fault=fault):
                result, selected = self.route(category, risk=risk, fault=fault)
                self.assertTrue(selected.known, self.observed)
                self.assertEqual((selected.reason, result.classification),
                                 ("large-change", "review-first"), self.observed)

    def test_bookkeeping_uses_actual_diff_origin_not_an_advanced_live_base(self):
        for fault, expected in (("advanced-base", "full"), ("masked-decision", "review-first")):
            with self.subTest(fault=fault):
                result, selected = self.route("docs", fault=fault)
                self.assertTrue(selected.known, self.observed)
                self.assertEqual(result.classification, expected, self.observed)

    def test_missing_stale_truncated_or_moving_authority_stays_unknown_and_broader(self):
        for fault in ("missing", "truncated", "stale", "commit-truncated", "foreign-url",
                      "missing-count", "bad-status", "wrong-count", "paginated",
                      "head-moves", "base-ref-moves", "late"):
            with self.subTest(fault=fault):
                result, selected = self.route("docs", fault=fault)
                self.assertFalse(selected.known, self.observed)
                self.assertTrue(selected.reason.startswith("unknown-decision:"), selected.reason)
                self.assertEqual(result.classification, "full")

    def test_named_risk_cannot_be_overridden_by_scope_or_missing_scope_facts(self):
        for fault in (None, "missing", "late"):
            with self.subTest(fault=fault):
                result, selected = self.route("docs", risk="security", fault=fault)
                self.assertEqual((selected.reason, result.classification), ("named-risk", "review-first"))


class GateTests(unittest.TestCase):
    def setUp(self):
        self.fixture = GitFixture()
        self.addCleanup(self.fixture.close)
        result = self.fixture.complete()
        self.assertTrue(self.fixture.validate(result)["handoff_ready"])
        self.state = self.fixture.state
        self.pr = github.PullRequestState(
            "owner/repository", 1, 2, 3, "PR_node", 191, result["result_sha"], "agent/test",
            self.fixture.parent, "master", "Stable contract", "Stable body",
            datetime.now(timezone.utc))
        self.decision = gate.select_mode(
            decisions(risks=("lifecycle",), mode="review-first"), number=191,
            head_sha=self.pr.head_sha, decision_oid="d" * 40, changed_lines=50)
        self.decision = model_control(self.decision, self.pr)
        self.control_observation = patch.object(
            gate, "fetch_pilot_control", side_effect=lambda *args: self.decision.control)
        self.control_observation.start()
        self.addCleanup(self.control_observation.stop)
        self.record = gate.begin_candidate(self.state, self.pr, self.fixture.parent, self.decision, runs=())
        self.record["created_at"] = at_offset(-120)
        self.scope = frozenset({"TC-WORKFLOW-REVIEW-FAMILY-001/review-session"})
        self.session = completed_cli_review(
            self.fixture.worktree, self.fixture.parent, self.pr.head_sha, self.scope,
            (self.pr.repository, self.pr.number, self.fixture.parent), implementer="implementer")
        self.fact = review.ReviewFact(
            "review-1", self.pr.head_sha, "BOT_kgDOCnlnWA", "APPROVED", at_offset(-60),
            "Complete coordinator-triaged content", ())
        self.session.triage(review.Triage(self.fact, "clean"))
        self.checks = tuple(gate.SecurityCheck(
            index, name, app_id, slug, self.pr.head_sha, "completed", "success",
            at_offset(-50), at_offset(-40))
            for index, (name, app_id, slug) in enumerate(sorted(gate.SECURITY_CHECKS), 1))
        self.runs = [self.workflow_run(1, "review-first")]

    def workflow_run(self, run_id, mode="full", *, event=None, conclusion=None, attempt=1):
        from scripts.workflow_pilot.tests.test_pr_metadata import WORKFLOW_ID
        created = reporter.parse_time(at_offset(-20), "run")
        classifier = (candidate_evidence.PREFLIGHT_CLASSIFIER if mode == "review-first"
                      else candidate_evidence.FULL_CLASSIFIER)
        jobs = []
        for index, job_id in enumerate(sorted(candidate_evidence.KNOWN_JOB_IDS)):
            name = classifier if job_id == "event-classifier" else job_id
            verdict = ("skipped" if mode == "review-first" and job_id in candidate_evidence.METADATA_SKIPPED_JOB_IDS
                       else "failure" if mode == "review-first" and job_id == "summary" else "success")
            jobs.append(github.JobState(
                index + 1, run_id, name, "completed", verdict,
                None if verdict == "skipped" else "hosted-runner", created, created, created,
                candidate_binding=(self.pr.number, self.pr.head_sha, self.fixture.parent)
                if job_id == "event-classifier" else None,
                candidate_base_ref=self.pr.base_ref if job_id == "event-classifier" else None))
        return github.RunState(
            run_id, WORKFLOW_ID, run_id, attempt, self.pr.head_ref, created, created, created, "completed",
            conclusion or ("failure" if mode == "review-first" else "success"),
            "explicit-same", mode, tuple(jobs), event or ("pull_request" if mode == "review-first"
                                                        else "workflow_dispatch"),
            self.pr.head_sha, (self.pr.number, self.pr.head_sha, self.fixture.parent), self.pr.base_ref)

    def parsed_dispatch(self, run_id, *, queued=False, created=None, number=None, branch=None):
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        created = created or datetime.now(timezone.utc).replace(microsecond=0)
        self.assertEqual(created.microsecond, 0, "fixture must retain the provider's actual precision")
        start = created.isoformat().replace("+00:00", "Z")
        end = (created + timedelta(seconds=3)).isoformat().replace("+00:00", "Z")
        raw, jobs = fixtures._run(run_id, number or run_id, mode="full")
        raw.update(event="workflow_dispatch", head_sha=self.pr.head_sha,
                   head_branch=branch or self.pr.head_ref, pull_requests=[],
                   path=".github/workflows/build.yml@refs/heads/" + (branch or self.pr.head_ref),
                   created_at=start, run_started_at=None if queued else start,
                   updated_at=start if queued else end,
                   status="queued" if queued else "completed", conclusion=None if queued else "success")
        raw["url"] = raw["url"].replace(fixtures.REPOSITORY, self.pr.repository)
        jobs = [] if queued else [job for job in jobs if job["name"] != "patch-release"]
        for job in jobs:
            job.update(event="workflow_dispatch", head_sha=raw["head_sha"], head_branch=raw["head_branch"],
                       created_at=start, started_at=start, completed_at=end)
            for field in ("url", "run_url", "check_run_url", "html_url"):
                job[field] = job[field].replace(fixtures.REPOSITORY, self.pr.repository)
            if job["name"] == "event-classifier":
                job["steps"] = [{
                    "name": gate.binding_name(self.pr.number, self.pr.head_sha, self.record["base_sha"], self.pr.base_ref),
                    "status": "completed", "conclusion": "success"}]
        workflow = fixtures._workflow()
        for field in ("url", "html_url", "badge_url"):
            workflow[field] = workflow[field].replace(fixtures.REPOSITORY, self.pr.repository)
        client = fixtures.ScriptedClient()
        client.add("GET", github._endpoint(self.pr.repository, "actions/workflows/build.yml"), workflow)
        client.add("GET", github._query_endpoint(
            self.pr.repository, "actions/workflows/build.yml/runs",
            [("head_sha", self.pr.head_sha), ("per_page", "100"), ("page", "1")]),
            {"total_count": 1, "workflow_runs": [raw]})
        if not queued:
            client.add("GET", github._endpoint(self.pr.repository, f"actions/runs/{run_id}"), raw)
            client.add("GET", github._endpoint(
                self.pr.repository, f"compare/{self.pr.base_sha}...{self.pr.head_sha}"),
                {"base_commit": {"sha": self.pr.base_sha},
                 "merge_base_commit": {"sha": self.record["base_sha"]}})
        client.add("GET", github._query_endpoint(
            self.pr.repository, f"actions/runs/{run_id}/attempts/1/jobs",
            [("per_page", "100"), ("page", "1")]), {"total_count": len(jobs), "jobs": jobs})
        parsed = github.list_candidate_runs(client, self.pr)
        self.assertEqual(len(parsed), 1)
        return parsed[0]

    def assess(self, **changes):
        args = dict(state=self.state, record=self.record, decision=self.decision, pr=self.pr,
                    session=self.session, facts=(self.fact,), triage=tuple(self.session.rounds.events),
                    checks=self.checks, runs=tuple(self.runs), criteria_ready=True)
        args.update(changes)
        return gate.assess_candidate(**args)

    def dispatched(self):
        report = self.assess()
        self.assertTrue(report["dispatchable"], report)
        with patch.object(observations, "utc_now", return_value=at_offset(-30)):
            gate.reserve_full_dispatch(self.state, self.record, report, self.runs)
        self.record["dispatch_sent_at"] = at_offset(-29)
        self.runs.append(self.workflow_run(2))

    def test_clean_exact_review_security_and_handoff_admit_one_complete_run(self):
        self.assertFalse(self.assess()["merge_eligible"])
        self.dispatched()
        report = self.assess()
        self.assertTrue(report["merge_eligible"], report)
        self.assertFalse(report["dispatchable"])
        self.assertEqual((self.record["full_run_id"], self.record["full_attempt"]), (2, 1))
        with self.assertRaises(ValueError):
            gate.reserve_full_dispatch(self.state, self.record, report, self.runs)
        body = gate.evidence_comment(report, "Preserved local/runtime evidence.")
        self.assertEqual(body.count(github.EVIDENCE_MARKER), 1)
        self.assertIn("Preserved local/runtime evidence.", body)
        self.assertTrue(report["final_master_build_required"])

    def test_candidate_assessment_forwards_explicit_snapshot_completeness(self):
        captured = []
        original_read = review.CliReviewRuntime.read

        def capture(runtime, task):
            result = original_read(runtime, task)
            captured.append(runtime.events)
            return result

        with patch.object(review.CliReviewRuntime, "read", capture):
            self.session = completed_cli_review(
                self.fixture.worktree, self.fixture.parent, self.pr.head_sha, self.scope,
                (self.pr.repository, self.pr.number, self.fixture.parent), implementer="implementer")
        self.session.triage(review.Triage(self.fact, "clean"))
        events = captured[0]
        final = next(event for _, event in events
                     if event.get("agentId") == "reviewer"
                     and event.get("type") == "assistant.message"
                     and event.get("data", {}).get("phase") == "final_answer")
        partial = tuple(record for record in events if record[1] is not final)
        self.assertTrue(self.assess(cli_events=partial)["dispatchable"])
        self.assertTrue(self.assess(cli_events=events, cli_events_complete=True)["dispatchable"])
        changed = copy.deepcopy(events)
        next(event for _, event in changed
             if event.get("agentId") == "reviewer"
             and event.get("type") == "assistant.message"
             and event.get("data", {}).get("phase") == "final_answer")["agentId"] = "other"
        self.assertFalse(self.assess(cli_events=changed, cli_events_complete=True)["dispatchable"])

    def test_review_report_must_match_the_closed_ownership_record(self):
        original = self.session.report
        self.assertTrue(self.assess()["dispatchable"])
        self.session.report = replace(original, owner="different-reviewer")
        report = self.assess()
        self.assertFalse(report["dispatchable"])
        self.assertFalse(report["merge_eligible"])
        self.session.report = original
        self.assertTrue(self.assess()["dispatchable"])

    def test_incomplete_pre_review_diff_cannot_dispatch_or_merge(self):
        self.assertTrue(self.assess()["dispatchable"])
        self.session = completed_cli_review(
            self.fixture.worktree, self.fixture.parent, self.pr.head_sha, self.scope,
            (self.pr.repository, self.pr.number, self.fixture.parent),
            implementer="implementer", diff_limit=0)
        self.session.triage(review.Triage(self.fact, "clean"))
        result = self.assess()
        self.assertFalse(result["dispatchable"])
        self.assertFalse(result["merge_eligible"])
        self.assertTrue(any("candidate path coverage" in reason for reason in result["missing"]))

    def test_latest_full_requires_the_current_shape(self):
        def historical(run_id):
            run = self.workflow_run(run_id)
            jobs = tuple(job for job in run.jobs
                         if job.name not in candidate_evidence.NEW_WORKER_JOB_IDS)
            self.assertEqual(
                github._run_mode(jobs, run_id=run_id, status="completed"), "historical-full")
            return replace(run, mode="historical-full", jobs=jobs)

        old = historical(10)
        self.runs.append(old)
        old_only = self.assess()
        self.assertFalse(old_only["merge_eligible"])
        self.assertTrue(old_only["dispatchable"])

        self.dispatched()
        self.runs[-1] = self.workflow_run(20)
        preflight, _, current = self.runs
        self.assertTrue(self.assess()["merge_eligible"])
        self.assertTrue(self.assess(runs=(current, old, preflight))["merge_eligible"])

        newer = historical(30)
        result = self.assess(runs=(preflight, newer, old, current))
        self.assertFalse(result["merge_eligible"], result)
        self.assertIn("newer-historical-full", result["missing"])
        self.assertFalse(self.assess(runs=(
            preflight, old, current, replace(newer, run_number=current.run_number)))["merge_eligible"])
        self.assertFalse(self.assess(runs=(
            preflight, old, current, replace(newer, candidate_binding=None)))["merge_eligible"])
        self.assertTrue(self.assess(runs=(
            preflight, old, current, replace(newer, head_branch="another-branch")))["merge_eligible"])
        self.assertTrue(self.assess(runs=(
            preflight, old, current, replace(newer, candidate_base_ref="another-base")))["merge_eligible"])
        self.assertTrue(self.assess(runs=(
            preflight, old, current,
            replace(newer, candidate_binding=(self.pr.number, self.pr.head_sha, "b" * 40))))["merge_eligible"])
        self.assertFalse(self.assess(runs=(
            preflight, old, current, self.workflow_run(40)))["merge_eligible"])

    def test_historical_preflight_preserves_lane_without_current_authority(self):
        run = self.workflow_run(10, "review-first")
        jobs = tuple(job for job in run.jobs
                     if job.name not in candidate_evidence.NEW_WORKER_JOB_IDS)
        self.assertEqual(
            github._run_mode(jobs, run_id=run.run_id, status="completed"),
            "historical-review-first")
        old = replace(run, mode="historical-review-first", jobs=jobs)
        current_pr_full = self.workflow_run(20, event="pull_request")
        with self.assertRaises(ValueError):
            gate._history_lane(self.pr, self.fixture.parent, (old, current_pr_full))
        self.assertEqual(gate._history_lane(self.pr, self.fixture.parent, (old,)), "review-first")
        skipped_publisher = replace(
            old.jobs[0], job_id=1000, name="patch-release", conclusion="skipped",
            runner_name=None, started_at=None)
        old_with_publisher = replace(old, jobs=(*old.jobs, skipped_publisher))
        self.assertEqual(gate._history_lane(
            self.pr, self.fixture.parent, (old_with_publisher,)), "review-first")
        with self.assertRaises(ValueError):
            gate._history_lane(self.pr, self.fixture.parent, (
                replace(old_with_publisher, jobs=(*old.jobs, replace(
                    skipped_publisher, conclusion="success"))), current_pr_full))
        for worker in candidate_evidence.NEW_WORKER_JOB_IDS:
            with self.subTest(unexpected_worker=worker):
                extra = next(job for job in run.jobs if job.name == worker)
                with self.assertRaises(ValueError):
                    gate._history_lane(
                        self.pr, self.fixture.parent,
                        (replace(old, jobs=(*old.jobs, extra)), current_pr_full))
        old_only = self.assess(runs=(old,))
        self.assertFalse(old_only["dispatchable"])
        self.assertFalse(old_only["merge_eligible"])
        self.assertIn("exact-preflight", old_only["missing"])

        current_preflight = self.runs[0]
        self.assertEqual(
            gate._history_lane(self.pr, self.fixture.parent, (old, current_preflight)),
            "review-first")
        self.assertTrue(self.assess(runs=(old, current_preflight))["dispatchable"])

        for preflight in (
            old,
            replace(old, candidate_binding=None),
            replace(old, jobs=tuple(replace(job, conclusion="failure")
                                    if job.name == "event-identity" else job
                                    for job in old.jobs)),
            replace(old, jobs=tuple(replace(job, conclusion="success")
                                    if job.name == "summary" else job
                                    for job in old.jobs)),
            replace(current_preflight, jobs=tuple(replace(job, conclusion="failure")
                                                  if job.name == "event-router" else job
                                                  for job in current_preflight.jobs)),
            replace(current_preflight, mode="active-review-first", status="in_progress"),
        ):
            with self.subTest(mode=preflight.mode, binding=preflight.candidate_binding):
                with self.assertRaises(ValueError):
                    gate._history_lane(self.pr, self.fixture.parent, (preflight, current_pr_full))
                result = self.assess(runs=(preflight, current_pr_full))
                self.assertFalse(result["merge_eligible"], result)

        self.runs = [old, current_preflight]
        self.dispatched()
        self.runs[-1] = self.workflow_run(20)
        self.assertTrue(self.assess()["merge_eligible"])

    def test_failed_preflight_history_does_not_block_a_successful_retry(self):
        for mode in ("review-first", "historical-review-first"):
            for worker in candidate_evidence.METADATA_ADAPTER_JOB_IDS:
                for conclusion in ("failure", "cancelled", "timed_out"):
                    with self.subTest(mode=mode, worker=worker, conclusion=conclusion):
                        failed = self.workflow_run(10, "review-first")
                        jobs = tuple(
                            replace(job, conclusion=conclusion) if job.name == worker else job
                            for job in failed.jobs
                            if mode == "review-first"
                            or job.name not in candidate_evidence.NEW_WORKER_JOB_IDS)
                        failed = replace(failed, mode=mode, jobs=jobs)
                        retry = self.workflow_run(20, "review-first")
                        for runs in ((failed, retry), (retry, failed)):
                            self.assertEqual(
                                gate._history_lane(self.pr, self.fixture.parent, runs), "review-first")
                            result = self.assess(runs=runs)
                            self.assertTrue(result["dispatchable"], result)
                            self.assertFalse(result["merge_eligible"])
                        with self.assertRaises(ValueError):
                            gate._history_lane(self.pr, self.fixture.parent, (failed,))
                        with self.assertRaises(ValueError):
                            gate._history_lane(self.pr, self.fixture.parent, (
                                failed, self.workflow_run(30, event="pull_request")))

        self.runs = [failed, retry]
        self.dispatched()
        self.runs[-1] = self.workflow_run(30)
        self.assertTrue(self.assess()["merge_eligible"])

    def test_failed_preflight_retry_still_rejects_unproven_history(self):
        run = self.workflow_run(10, "review-first")
        failed = replace(run, jobs=tuple(
            replace(job, conclusion="failure") if job.name == "host-tests" else job
            for job in run.jobs))
        retry = self.workflow_run(20, "review-first")
        variants = (
            replace(failed, candidate_binding=None),
            replace(failed, candidate_base_ref=None),
            replace(failed, mode="active-review-first", status="in_progress"),
            replace(failed, status="in_progress"),
            replace(failed, conclusion="success"),
            replace(failed, event="workflow_dispatch"),
            replace(failed, jobs=(*failed.jobs, failed.jobs[0])),
            replace(failed, jobs=tuple(
                replace(job, conclusion="failure") if job.name == "event-identity" else job
                for job in failed.jobs)),
            replace(failed, jobs=tuple(
                replace(job, conclusion="success") if job.name == "summary" else job
                for job in failed.jobs)),
            replace(failed, jobs=tuple(
                replace(job, conclusion="skipped") if job.name == "host-tests" else job
                for job in failed.jobs)),
        )
        for invalid in variants:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    gate._history_lane(self.pr, self.fixture.parent, (invalid, retry))
                self.assertFalse(self.assess(runs=(invalid, retry))["dispatchable"])
        with self.assertRaises(ValueError):
            gate._history_lane(self.pr, self.fixture.parent, (
                failed, retry, self.workflow_run(30, event="pull_request")))

    def test_registered_local_criteria_are_not_hidden_by_an_accepted_delegate(self):
        self.assertTrue(gate._local_ready(self.state, self.pr, self.record))
        gate.register_local_validation(self.state, self.record, self.pr, self.fixture.worktree, {
            "raw": {"contract": "git-diff-check", "evidence_id": "raw", "inputs": []},
            "extra": {"contract": "coordinator-check", "evidence_id": "extra", "inputs": []},
        })
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        self.assertFalse(self.assess()["dispatchable"])

    def test_accepted_finding_abandons_even_if_an_early_or_later_build_passes(self):
        finding = review.Finding(
            "finding", next(iter(self.scope)), "wire", "validators:review-session",
            self.pr.head_sha, "scripts/workflow_pilot/review_family.py", self.fact.id)
        changed = replace(self.fact, body="Actual valid defect", state="CHANGES_REQUESTED")
        self.session.triage(review.Triage(changed, "changes-requested", (finding,)))
        self.fact = changed
        self.runs.append(self.workflow_run(2))
        report = self.assess()
        self.assertEqual(report["state"], "review-abandoned")
        self.assertFalse(report["dispatchable"])
        self.assertFalse(report["merge_eligible"])
        clean = replace(changed, body="Later edit cannot revive the head", state="APPROVED")
        self.session.triage(review.Triage(clean, "clean"))
        self.fact = clean
        self.assertFalse(self.assess()["merge_eligible"])
        self.assertIs(gate.begin_candidate(
            self.state, self.pr, self.fixture.parent, self.decision), self.record)

    def test_false_positive_retriage_unresolved_and_missing_evidence_do_not_abandon(self):
        unresolved = replace(self.fact, unresolved_threads=("thread-1",))
        self.session.triage(review.Triage(unresolved, "untriaged"))
        self.fact = unresolved
        report = self.assess()
        self.assertFalse(report["dispatchable"])
        self.assertIsNone(self.record["abandoned_reason"])
        explained = replace(unresolved, body="False positive: inspected source and observed behavior",
                            unresolved_threads=())
        self.session.triage(review.Triage(explained, "clean"))
        self.fact = explained
        self.assertTrue(self.assess()["dispatchable"])
        for changes in ({"checks": ()}, {"criteria_ready": False}, {"facts": ()}, {"runs": ()}):
            self.assertFalse(self.assess(**changes)["dispatchable"])
        empty_handoff = {**self.state, "assignments": []}
        self.assertFalse(self.assess(state=empty_handoff)["dispatchable"])

    def test_security_failure_requires_triage_and_valid_finding_is_terminal(self):
        failed = replace(self.checks[0], conclusion="failure")
        self.checks = failed, self.checks[1]
        self.assertFalse(self.assess()["dispatchable"])
        self.assertIsNone(self.record["abandoned_reason"])
        self.assertEqual(self.assess(accepted_security=(failed,))["state"], "review-abandoned")
        self.checks = replace(failed, conclusion="success"), self.checks[1]
        self.assertFalse(self.assess()["dispatchable"])

    def test_stale_security_review_run_and_changed_head_base_reject(self):
        stale = replace(self.checks[0], head_sha="a" * 40)
        self.assertFalse(self.assess(checks=(stale, self.checks[1]))["dispatchable"])
        self.assertFalse(self.assess(facts=(replace(self.fact, head="a" * 40),))["dispatchable"])
        self.dispatched()
        self.assertTrue(self.assess()["merge_eligible"])
        for run in (
            replace(self.runs[-1], head_sha="a" * 40),
            replace(self.runs[-1], candidate_binding=(191, self.pr.head_sha, "b" * 40)),
            replace(self.runs[-1], run_attempt=2),
            replace(self.runs[-1], conclusion="cancelled"),
        ):
            self.assertFalse(self.assess(runs=(self.runs[0], run))["merge_eligible"])
        for pr in (replace(self.pr, head_sha="a" * 40), replace(self.pr, base_ref="other-base")):
            with self.assertRaises(ValueError):
                self.assess(pr=pr)
        other = replace(self.pr, head_sha="a" * 40)
        gate.begin_candidate(self.state, other, self.fixture.parent,
                             replace(self.decision, head_sha=other.head_sha), runs=())
        self.assertEqual(self.record["abandoned_reason"], "superseded-head-or-base")
        self.assertFalse(self.assess()["merge_eligible"])

    def test_unrelated_live_base_movement_does_not_cancel_a_candidate(self):
        from scripts.workflow_pilot.trusted_review_gate import GitTree, ReviewTools
        root = self.fixture.repository
        (root / "docs/unrelated.txt").write_text("Independent master work\n")
        git(root, "add", ".")
        git(root, "commit", "-m", "Independent upstream change")
        advanced = git(root, "rev-parse", "HEAD")
        tools = SimpleNamespace(model=review, tree=lambda revision: GitTree(self.fixture.worktree, revision))
        request = {"candidate_sha": self.pr.head_sha, "base_sha": self.fixture.parent}
        ReviewTools.validate_base(tools, request, advanced)
        with self.assertRaises(ValueError):
            ReviewTools.validate_base(tools, request, self.pr.head_sha)
        report = self.assess(pr=replace(self.pr, base_sha=advanced))
        self.assertTrue(report["dispatchable"])
        self.assertIsNone(self.record["abandoned_reason"])

    def test_new_head_checks_can_start_before_coordinator_registration_but_base_rebind_cannot_reuse_them(self):
        self.record["created_at"] = observations.utc_now()
        self.assertTrue(self.assess()["dispatchable"], "automatic checks precede coordinator observation")
        rebound_pr = replace(self.pr, base_ref="changed-base")
        rebound = gate.begin_candidate(self.state, rebound_pr, self.fixture.parent, self.decision, runs=())
        report = self.assess(record=rebound, pr=rebound_pr)
        self.assertFalse(report["dispatchable"])
        self.assertIn("review-predates-candidate-binding", report["missing"])
        self.assertIn("exact-clean-security", report["missing"])

    def test_early_manual_duplicate_and_abandoned_cancelled_runs_are_inadmissible(self):
        self.runs.append(self.workflow_run(2))
        self.assertIn("early-or-unbound-full-run", self.assess()["missing"])
        self.assertFalse(self.assess()["merge_eligible"])
        self.runs.append(self.workflow_run(3))
        self.assertIn("duplicate-full-run", self.assess()["missing"])
        self.record["abandoned_reason"] = "accepted-review-or-security-finding"
        self.runs = [replace(run, conclusion="cancelled") for run in self.runs]
        self.assertFalse(self.assess()["merge_eligible"])

    def test_real_queued_unbound_dispatch_blocks_both_dispatch_and_merge(self):
        queued = self.parsed_dispatch(3, queued=True)
        self.assertEqual((queued.mode, queued.binding, queued.candidate_binding, queued.jobs),
                         ("active-unknown", "unbound", None, ()))
        self.boundary_evidence = {"queued": asdict(queued), "assessments": []}
        pending = self.assess(runs=(*self.runs, queued))
        self.boundary_evidence["assessments"].append(pending)
        with self.subTest(state="before dispatch"):
            self.assertFalse(pending["dispatchable"])
            self.assertFalse(pending["merge_eligible"])
            self.assertIn(queued.run_id, {item["run_id"] for item in pending["runs"]})
        self.dispatched()
        self.runs[-1] = self.parsed_dispatch(2)
        ready = self.assess()
        self.assertTrue(ready["merge_eligible"], ready)
        pending = self.assess(runs=(*self.runs, queued))
        self.boundary_evidence["assessments"].append(pending)
        with self.subTest(state="beside successful full"):
            self.assertFalse(pending["merge_eligible"])
            self.assertFalse(pending["dispatchable"])
            self.assertIn(queued.run_id, {item["run_id"] for item in pending["runs"]})
        unrelated = self.parsed_dispatch(4, queued=True, branch="other-pr")
        self.assertTrue(self.assess(runs=(*self.runs, unrelated))["merge_eligible"])
        resolved = self.parsed_dispatch(3)
        duplicate = self.assess(runs=(*self.runs, resolved))
        self.assertFalse(duplicate["merge_eligible"])
        self.assertIn("duplicate-full-run", duplicate["missing"])

    def test_queued_pr_run_with_old_base_tip_stays_visible_until_marker(self):
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        root = self.fixture.repository
        (root / "docs/unrelated.txt").write_text("Independent master work\n")
        git(root, "add", ".")
        git(root, "commit", "-m", "Advance unrelated base")
        advanced = git(root, "rev-parse", "HEAD")
        merge_bases = git(root, "merge-base", "--all", advanced, self.pr.head_sha).splitlines()
        self.assertEqual(merge_bases, [self.fixture.parent])
        self.pr = replace(self.pr, base_sha=advanced)
        before_dispatch = copy.deepcopy(self.state)
        self.dispatched()
        preflight = self.runs[0]
        start = datetime.now(timezone.utc).replace(microsecond=0)
        end = (start + timedelta(seconds=3)).isoformat().replace("+00:00", "Z")
        start = start.isoformat().replace("+00:00", "Z")

        def read_pair(queued, *, foreign=False):
            rows = []
            for run_id in (3, 2):
                waiting = run_id == 3 and queued
                number = self.pr.number + int(run_id == 3 and foreign)
                event = "workflow_dispatch" if run_id == 2 else "pull_request"
                raw, jobs = fixtures._run(run_id, run_id, mode="full")
                raw.update(
                    event=event, head_sha=self.pr.head_sha, head_branch=self.pr.head_ref,
                    pull_requests=[] if run_id == 2 else [{
                        "number": number, "head": {"sha": self.pr.head_sha},
                        "base": {"sha": self.fixture.parent}}],
                    path=".github/workflows/build.yml@" + (
                        "refs/heads/" + self.pr.head_ref if run_id == 2
                        else f"refs/pull/{number}/merge"),
                    created_at=start, run_started_at=None if waiting else start,
                    updated_at=start if waiting else end,
                    status="queued" if waiting else "completed",
                    conclusion=None if waiting else "success")
                raw["url"] = raw["url"].replace(fixtures.REPOSITORY, self.pr.repository)
                jobs = [] if waiting else [job for job in jobs if job["name"] != "patch-release"]
                for job in jobs:
                    job.update(event=event, head_sha=self.pr.head_sha, head_branch=self.pr.head_ref,
                               created_at=start, started_at=start, completed_at=end)
                    for field in ("url", "run_url", "check_run_url", "html_url"):
                        job[field] = job[field].replace(fixtures.REPOSITORY, self.pr.repository)
                    if job["name"] == "event-classifier":
                        job["steps"] = [{
                            "name": gate.binding_name(number, self.pr.head_sha, merge_bases[0], self.pr.base_ref),
                            "status": "completed", "conclusion": "success"}]
                rows.append((raw, jobs))
            workflow = fixtures._workflow()
            for field in ("url", "html_url", "badge_url"):
                workflow[field] = workflow[field].replace(fixtures.REPOSITORY, self.pr.repository)
            client = fixtures.ScriptedClient()
            client.add("GET", github._endpoint(self.pr.repository, "actions/workflows/build.yml"), workflow)
            client.add("GET", github._query_endpoint(
                self.pr.repository, "actions/workflows/build.yml/runs",
                [("head_sha", self.pr.head_sha), ("per_page", "100"), ("page", "1")]),
                {"total_count": len(rows), "workflow_runs": [raw for raw, _ in rows]})
            for raw, jobs in rows:
                if raw["status"] == "completed":
                    client.add("GET", github._endpoint(
                        self.pr.repository, f"actions/runs/{raw['id']}"), raw)
                client.add("GET", github._query_endpoint(
                    self.pr.repository, f"actions/runs/{raw['id']}/attempts/1/jobs",
                    [("per_page", "100"), ("page", "1")]),
                    {"total_count": len(jobs), "jobs": jobs})
            client.add("GET", github._endpoint(
                self.pr.repository, f"compare/{advanced}...{self.pr.head_sha}"),
                *({"base_commit": {"sha": advanced}, "merge_base_commit": {"sha": merge_bases[0]}}
                  for _ in rows))
            return github.list_candidate_runs(client, self.pr)

        parsed = read_pair(True)
        self.assertEqual({run.run_id for run in parsed}, {2, 3})
        full = next(run for run in parsed if run.run_id == 2)
        queued = next(run for run in parsed if run.run_id == 3)
        self.assertEqual((full.binding, full.mode), ("explicit-same", "full"))
        self.assertEqual((queued.binding, queued.mode, queued.candidate_binding),
                         ("unbound", "active-unknown", None))
        ready = self.assess(runs=(preflight, full))
        self.assertTrue(ready["merge_eligible"], ready)
        dispatch = self.assess(state=before_dispatch, record=before_dispatch["candidates"][0],
                               runs=(preflight, queued))
        merge = self.assess(runs=(preflight, full, queued))
        classified = read_pair(False)
        duplicate = self.assess(runs=(preflight, *classified))
        unrelated = self.assess(runs=(preflight, *read_pair(False, foreign=True)))
        self.boundary_evidence = {
            "live_base": advanced, "merge_bases": merge_bases,
            "parsed_runs": [asdict(full), asdict(queued)],
            "dispatch": dispatch, "merge": merge, "duplicate": duplicate, "unrelated": unrelated,
        }
        for phase, report in (("dispatch", dispatch), ("merge", merge)):
            with self.subTest(phase=phase):
                self.assertFalse(report["dispatchable"])
                self.assertFalse(report["merge_eligible"])
                self.assertIn(queued.run_id, {item["run_id"] for item in report["runs"]})
        self.assertIn("duplicate-full-run", duplicate["missing"])
        self.assertFalse(duplicate["merge_eligible"])
        self.assertTrue(unrelated["merge_eligible"], unrelated)

    def test_base_rebind_accepts_fresh_clean_after_complete_history_without_dropping_holds(self):
        old = self.fact
        self.pr = replace(self.pr, base_ref="retargeted-base")
        with patch.object(observations, "utc_now", return_value=at_offset(-30)):
            self.record = gate.begin_candidate(
                self.state, self.pr, self.fixture.parent, self.decision, runs=())
        self.runs.append(self.workflow_run(2, "review-first"))
        self.assertFalse(self.assess()["dispatchable"])
        fresh = replace(old, id="review-2", submitted_at=at_offset(-10), body="Fresh complete clean review")
        self.session.triage(review.Triage(fresh, "clean"))
        self.checks = tuple(replace(check, created_at=at_offset(-20), completed_at=at_offset(-5))
                            for check in self.checks)

        def assess():
            return self.assess(facts=tuple(item.fact for item in self.session.rounds.events))

        current = assess()
        self.boundary_evidence = {"fresh_after_history": current}
        with self.subTest(history="fully triaged"):
            self.assertTrue(current["dispatchable"], current["missing"])
        self.assertFalse(self.assess(facts=(fresh,))["dispatchable"])
        changed = replace(old, body="Historical content changed")
        self.session.triage(review.Triage(changed, "untriaged"))
        self.assertFalse(assess()["dispatchable"])
        unresolved = replace(changed, unresolved_threads=("historical-thread",))
        self.session.triage(review.Triage(unresolved, "changes-requested"))
        self.assertFalse(assess()["dispatchable"])
        explained = replace(unresolved, body="Resolved with source-backed explanation", unresolved_threads=())
        self.session.triage(review.Triage(explained, "clean"))
        with self.subTest(history="resolved and fully retriaged"):
            self.assertTrue(assess()["dispatchable"])
        finding = review.Finding(
            "historical-valid", next(iter(self.scope)), "wire", "validators:review-session",
            self.pr.head_sha, "scripts/workflow_pilot/review_family.py", old.id)
        valid = replace(explained, body="Accepted real defect", state="CHANGES_REQUESTED")
        self.session.triage(review.Triage(valid, "changes-requested", (finding,)))
        self.assertEqual(assess()["state"], "review-abandoned")
        self.session.triage(review.Triage(replace(valid, body="Later edit", state="APPROVED"), "clean"))
        self.assertFalse(assess()["dispatchable"])

    def test_native_fractional_reservation_correlates_with_actual_second_precision_runs(self):
        second = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=10)
        reservation = second.replace(microsecond=250000).isoformat().replace("+00:00", "Z")
        with patch.object(observations, "utc_now", return_value=reservation):
            actual = gate.reserve_full_dispatch(self.state, self.record, self.assess(), self.runs)
        self.assertEqual(actual, reservation)
        self.record["dispatch_sent_at"] = second.replace(microsecond=750000).isoformat().replace("+00:00", "Z")
        run = self.parsed_dispatch(2, created=second)
        self.assertEqual(run.created_at, second)
        current = self.assess(runs=(*self.runs, run))
        self.boundary_evidence = {"reservation": reservation, "run": asdict(run), "assessment": current}
        with self.subTest(ordering="legitimate same second"):
            self.assertTrue(current["merge_eligible"], current["missing"])
        self.assertEqual(self.record["dispatch_requested_at"], reservation)
        for wrong in (
            self.parsed_dispatch(2, created=second - timedelta(seconds=1)),
            self.parsed_dispatch(2, created=second, number=self.record["watermark"]),
            replace(run, run_attempt=2),
        ):
            with self.subTest(wrong=(wrong.created_at, wrong.run_number, wrong.run_attempt)):
                self.assertFalse(self.assess(runs=(*self.runs, wrong))["merge_eligible"])
        duplicate = self.parsed_dispatch(3, created=second)
        self.assertFalse(self.assess(runs=(*self.runs, run, duplicate))["merge_eligible"])
        with self.assertRaises(ValueError):
            gate.reserve_full_dispatch(self.state, self.record, current, self.runs)
        self.assertEqual(self.record["dispatch_requested_at"], reservation)

    def test_concurrent_and_paused_routes_keep_the_full_graph_and_every_final_gate(self):
        for paused in (False, True):
            with self.subTest(paused=paused):
                self.decision = gate.select_mode(
                    decisions(paused=paused), number=191, head_sha=self.pr.head_sha,
                    decision_oid=self.record["decision_oid"], changed_lines=30)
                self.decision = model_control(self.decision, self.pr)
                self.record["mode"] = "concurrent"
                self.runs = [self.workflow_run(2, event="pull_request")]
                self.assertTrue(self.assess()["merge_eligible"])
                self.assertFalse(self.assess(criteria_ready=False)["merge_eligible"])
                self.assertFalse(self.assess(checks=())["merge_eligible"])
                self.assertFalse(self.assess(runs=())["merge_eligible"])

    def test_schema_preserves_existing_state_and_bounds_optional_candidate_records(self):
        schema = json.loads((ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text())
        validator = Draft202012Validator(schema)
        self.assertTrue(validator.is_valid(self.state))
        handoff.validate_state(self.state)
        for value in (None, {}, self.state["candidates"] * 129):
            bad = {**self.state, "candidates": value}
            self.assertFalse(validator.is_valid(bad))
            with self.assertRaises(ValueError):
                handoff.validate_state(bad)

    def test_watcher_ownership_uses_the_existing_real_process_seam(self):
        first = self.fixture.waiting_process()
        handoff.reserve_watcher(self.state, "watch-one", 2, 1, self.pr.head_sha, first.pid)
        second = self.fixture.waiting_process()
        with self.assertRaises(ValueError):
            handoff.reserve_watcher(self.state, "watch-two", 2, 1, self.pr.head_sha, second.pid)

    def test_dispatch_persists_before_network_and_unknown_delivery_cannot_retry(self):
        path = self.fixture.home / "coordinator.json"
        write_json(path, self.state)
        calls = []
        pr = self.pr

        class Client:
            def request(inner, method, endpoint, **kwargs):
                if method == "GET":
                    self.assertEqual(endpoint, github._endpoint(
                        pr.repository, f"compare/{pr.base_sha}...{pr.head_sha}"))
                    return SimpleNamespace(payload={
                        "base_commit": {"sha": pr.base_sha},
                        "merge_base_commit": {"sha": git(self.fixture.worktree, "merge-base",
                                                        pr.base_sha, pr.head_sha)}})
                calls.append((method, endpoint, kwargs))
                saved = observations.load_json(path)
                self.assertIsNotNone(saved["candidates"][0]["dispatch_requested_at"])
                self.assertEqual(kwargs["body"], {"ref": pr.head_ref})
                raise github.MetadataEditError("network outcome unknown")

        def assess(state):
            record = state["candidates"][0]
            report = self.assess(state=state, record=record)
            return record, report, self.runs

        with patch.object(github, "fetch_pull_request", return_value=self.pr):
            with self.assertRaises(github.MetadataEditError):
                gate.dispatch_full(Client(), path, self.pr, assess)
            with self.assertRaises(ValueError):
                gate.dispatch_full(Client(), path, self.pr, assess)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(observations.load_json(path)["candidates"][0]["dispatch_sent_at"])

    def test_observed_run_recovers_lost_post_ack_without_another_post(self):
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        self.runs[0] = replace(self.runs[0], workflow_id=fixtures.WORKFLOW_ID)
        path = self.fixture.home / "lost-ack.json"
        write_json(path, self.state)
        calls = []
        def accept_post(argv, **kwargs):
            if argv[argv.index("--method") + 1] == "GET":
                self.assertEqual(argv[-1], github._endpoint(
                    self.pr.repository, f"compare/{self.pr.base_sha}...{self.pr.head_sha}"))
                payload = {"base_commit": {"sha": self.pr.base_sha}, "merge_base_commit": {
                    "sha": git(self.fixture.worktree, "merge-base", self.pr.base_sha, self.pr.head_sha)}}
                wire = "HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n\r\n" + json.dumps(payload)
                return subprocess.CompletedProcess(argv, 0, wire.encode(), b"")
            calls.append((argv, kwargs))
            self.assertEqual(json.loads(kwargs["input"]), {"ref": self.pr.head_ref})
            return subprocess.CompletedProcess(argv, 0, b"HTTP/2.0 204 No Content\r\n\r\n", b"")
        client = github.GitHubClient("/usr/bin/gh", runner=accept_post)
        locked = observations.locked_state
        attempts = []

        def fail_second_lock(target):
            attempts.append(str(target))
            if len(attempts) == 2:
                raise observations.ObservationError("accepted POST, second lock unavailable")
            return locked(target)

        def assess(state):
            record = state["candidates"][0]
            return record, self.assess(state=state, record=record), self.runs

        with patch.object(github, "fetch_pull_request", return_value=self.pr), \
             patch.object(observations, "locked_state", side_effect=fail_second_lock):
            with self.assertRaises(observations.ObservationError):
                gate.dispatch_full(client, path, self.pr, assess)
        self.assertEqual(len(calls), 1)
        saved = observations.load_json(path)
        record = saved["candidates"][0]
        self.assertIsNotNone(record["dispatch_requested_at"])
        self.assertIsNone(record["dispatch_sent_at"])
        run = self.parsed_dispatch(2)
        before = self.assess(state=saved, record=record, runs=(*self.runs, run))
        self.assertFalse(before["merge_eligible"])
        self.boundary_evidence = {"requested": record["dispatch_requested_at"], "before": before}
        with patch.object(github, "list_candidate_runs", return_value=(*self.runs, run)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr), \
             patch.object(gate, "frozen_base", return_value=self.fixture.parent):
            gate.reconcile_full_dispatch(client, path, self.pr)
        recovered = observations.load_json(path)
        record = recovered["candidates"][0]
        self.assertIsNone(record["dispatch_sent_at"], "missing HTTP acknowledgement must not be invented")
        self.assertEqual(record["dispatch_requested_at"], self.boundary_evidence["requested"])
        self.assertEqual((record["full_run_id"], record["full_attempt"]), (2, 1))
        after = self.assess(state=recovered, record=record, runs=(*self.runs, run))
        self.assertTrue(after["merge_eligible"], after)
        self.assertFalse(self.assess(state=recovered, record=record, runs=(*self.runs, run),
                                    checks=())["merge_eligible"])
        self.boundary_evidence["after"] = after
        self.assertEqual(len(calls), 1, "reconciliation must never dispatch again")

    def test_dispatch_reconciliation_keeps_ambiguity_stale_runs_and_abandonment_closed(self):
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        self.runs[0] = replace(self.runs[0], workflow_id=fixtures.WORKFLOW_ID)
        with patch.object(observations, "utc_now", return_value=at_offset(-30)):
            gate.reserve_full_dispatch(self.state, self.record, self.assess(), self.runs)
        good = self.parsed_dispatch(2)
        other = self.parsed_dispatch(3)
        queued = self.parsed_dispatch(3, queued=True)
        path = self.fixture.home / "reconciliation.json"
        def read_compare(method, endpoint, **kwargs):
            self.assertEqual((method, endpoint), ("GET", github._endpoint(
                self.pr.repository, f"compare/{self.pr.base_sha}...{self.pr.head_sha}")))
            return SimpleNamespace(payload={"base_commit": {"sha": self.pr.base_sha}, "merge_base_commit": {
                "sha": git(self.fixture.worktree, "merge-base", self.pr.base_sha, self.pr.head_sha)}})

        client = SimpleNamespace(request=read_compare)
        cases = (
            (), (good, other), (good, queued),
            (replace(good, created_at=reporter.parse_time(at_offset(-60), "earlier")),),
            (replace(good, run_number=self.record["watermark"]),),
            (replace(good, head_sha="a" * 40),),
            (replace(good, head_branch="other"),),
            (replace(good, candidate_binding=(191, self.pr.head_sha, "a" * 40)),),
            (replace(good, workflow_id=good.workflow_id + 1),),
            (replace(good, event="pull_request"),),
        )
        for index, extra in enumerate(cases):
            with self.subTest(case=index):
                write_json(path, self.state)
                with patch.object(github, "list_candidate_runs", return_value=(*self.runs, *extra)):
                    result = gate.reconcile_full_dispatch(client, path, self.pr)
                self.assertEqual(result["state"], "dispatch-uncertain")
                record = observations.load_json(path)["candidates"][0]
                self.assertIsNone(record["full_run_id"])
                self.assertIsNone(record["dispatch_sent_at"])
                self.assertNotIn("dispatch_observed_at", record)
        for reason in ("accepted-review-or-security-finding", "superseded-head-or-base"):
            with self.subTest(abandoned=reason):
                state = copy.deepcopy(self.state)
                state["candidates"][0]["abandoned_reason"] = reason
                write_json(path, state)
                with patch.object(github, "list_candidate_runs", return_value=(*self.runs, good)), \
                     patch.object(github, "fetch_pull_request", return_value=self.pr), \
                     patch.object(gate, "frozen_base", return_value=self.fixture.parent):
                    result = gate.reconcile_full_dispatch(client, path, self.pr)
                self.assertEqual(result["state"], "observed-abandoned")
                state = observations.load_json(path)
                record = state["candidates"][0]
                self.assertEqual(record["full_run_id"], good.run_id)
                self.assertIsNone(record["dispatch_sent_at"])
                self.assertFalse(self.assess(state=state, record=record,
                                             runs=(*self.runs, good))["merge_eligible"])
        state = copy.deepcopy(self.state)
        state["candidates"][0].update(full_run_id=2, full_attempt=2)
        write_json(path, state)
        with patch.object(github, "list_candidate_runs", return_value=(*self.runs, good)):
            self.assertEqual(gate.reconcile_full_dispatch(client, path, self.pr)["state"], "dispatch-uncertain")
        write_json(path, self.state)
        with patch.object(github, "list_candidate_runs", return_value=(*self.runs, good)), \
             patch.object(github, "fetch_pull_request", return_value=replace(self.pr, head_sha="a" * 40)):
            self.assertEqual(gate.reconcile_full_dispatch(client, path, self.pr)["state"], "observed-abandoned")
        observed = observations.load_json(path)
        self.assertEqual(observed["candidates"][0]["abandoned_reason"], "superseded-head-or-base")
        schema = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        self.assertTrue(schema.is_valid(observed))
        observed["candidates"][0]["dispatch_observed_at"] = None
        self.assertFalse(schema.is_valid(observed))
        with self.assertRaises(ValueError):
            handoff.validate_state(observed)

    def test_observed_adapter_uses_shared_review_git_and_refreshes_all_remote_facts(self):
        from scripts.workflow_pilot import trusted_review_gate
        tools = SimpleNamespace(model=review, tree=lambda revision: trusted_review_gate.GitTree(
            self.fixture.worktree, revision))
        tools.validate_base = lambda request, base: trusted_review_gate.ReviewTools.validate_base(
            tools, request, base)
        payload = {"data": {"repository": {"nameWithOwner": self.pr.repository, "pullRequest": {
            "number": self.pr.number, "baseRefOid": self.pr.base_sha, "headRefOid": self.pr.head_sha,
            "reviews": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [{
                "id": self.fact.id, "state": self.fact.state, "submittedAt": self.fact.submitted_at,
                "body": self.fact.body, "commit": {"oid": self.fact.head},
                "author": {"__typename": "Bot", "id": trusted_review_gate.COPILOT[1],
                           "login": trusted_review_gate.COPILOT[2]},
                "comments": {"pageInfo": {"hasNextPage": False}, "nodes": []},
            }]},
            "reviewThreads": {"pageInfo": {"hasNextPage": False}, "nodes": []},
        }}}}
        calls = []

        def request(method, endpoint, **kwargs):
            self.assertEqual((method, endpoint), ("POST", "graphql"))
            calls.append(kwargs["body"])
            return SimpleNamespace(payload=copy.deepcopy(payload))

        client = SimpleNamespace(request=request)
        with patch.object(gate, "fetch_candidate", return_value=(self.pr, 10)), \
             patch.object(gate, "fetch_decision", return_value=self.decision), \
             patch.object(gate, "security_checks", return_value=self.checks), \
             patch.object(github, "list_candidate_runs", return_value=tuple(self.runs)) as run_reader:
            report, actual_runs = gate.assess_observed(
                client, self.state, self.record, self.session, tuple(self.session.rounds.events),
                tools, criteria_ready=True)
            self.assertTrue(report["dispatchable"], report)
            self.assertEqual(actual_runs, tuple(self.runs))
            self.assertEqual(run_reader.call_count, 2)
            self.assertEqual(len(calls), 2)
            run_reader.side_effect = [tuple(self.runs), (*self.runs, self.workflow_run(2))]
            with self.assertRaisesRegex(ValueError, "Build evidence changed"):
                gate.assess_observed(client, self.state, self.record, self.session,
                                     tuple(self.session.rounds.events), tools, criteria_ready=True)

    def test_cancellation_requires_persisted_abandonment_and_exact_actual_run(self):
        path = self.fixture.home / "coordinator.json"
        write_json(path, self.state)
        run = self.workflow_run(2)
        calls = []
        client = SimpleNamespace(request=lambda *args, **kwargs: calls.append((args, kwargs)))
        self.record["abandoned_reason"] = "accepted-review-or-security-finding"
        with self.assertRaisesRegex(ValueError, "recorded abandonment"):
            gate.cancel_abandoned(client, path, self.record, run)
        self.assertEqual(calls, [])
        write_json(path, self.state)
        actual = {"repository": self.pr.repository, "run_id": 2, "attempt": 1,
                  "head_sha": self.pr.head_sha, "workflow_id": run.workflow_id,
                  "status": "in_progress", "conclusion": None}
        with patch.object(observations, "github_run", return_value=actual) as read:
            gate.cancel_abandoned(client, path, self.record, run)
            read.assert_called_once_with(self.pr.repository, 2, 1, self.pr.head_sha)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], ("POST", github._endpoint(
            self.pr.repository, "actions/runs/2/cancel")))
        with self.assertRaises(ValueError):
            gate.cancel_abandoned(client, path, self.record, replace(run, head_sha="a" * 40))
        self.assertEqual(len(calls), 1)

    def _finish_test_watcher(self, state, watcher_id, process):
        process.stdin.write(b"done\n")
        process.stdin.flush()
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
        handoff.finish_watcher(state, watcher_id, process)

    def _prior_attempt_payload(self, run, *, attempt, status="completed", conclusion="cancelled",
                               created_at=None, started_at=None, updated_at=None, **overrides):
        created = (created_at or run.created_at).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        started = (None if started_at is False else
                   (started_at or run.created_at).replace(microsecond=0).isoformat().replace("+00:00", "Z"))
        updated = (updated_at or run.updated_at).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        payload = {
            "id": run.run_id, "run_number": run.run_number, "run_attempt": attempt,
            "workflow_id": run.workflow_id, "event": run.event,
            "head_sha": run.head_sha, "head_branch": run.head_branch,
            "status": status, "conclusion": conclusion,
            "path": github.WORKFLOW_PATH,
            "url": github._api_url(github._endpoint(self.pr.repository, f"actions/runs/{run.run_id}")),
            "repository": {"id": self.pr.repository_id, "full_name": self.pr.repository},
            "created_at": created, "run_started_at": started, "updated_at": updated,
        }
        payload.update(overrides)
        return payload

    def _rerun_client(self, prior_payloads, *, workflow_id=None, pr_compare=None):
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        wf = fixtures._workflow(id=workflow_id or fixtures.WORKFLOW_ID)
        for field in ("url", "html_url", "badge_url"):
            wf[field] = wf[field].replace(fixtures.REPOSITORY, self.pr.repository)
        base_sha = self.fixture.parent

        def request(method, endpoint, **kwargs):
            self.assertEqual(method, "GET", f"rerun reconciliation must be read-only: {method} {endpoint}")
            if endpoint == github._endpoint(self.pr.repository, "actions/workflows/build.yml"):
                return SimpleNamespace(payload=copy.deepcopy(wf), headers={})
            if endpoint.startswith(github._endpoint(self.pr.repository, "compare/")):
                left, right = endpoint.rsplit("/", 1)[1].split("...")
                merge_base = pr_compare(left, right) if pr_compare is not None else base_sha
                return SimpleNamespace(payload={
                    "base_commit": {"sha": left}, "merge_base_commit": {"sha": merge_base},
                }, headers={})
            for (run_id, attempt), payload in prior_payloads.items():
                if endpoint == github._endpoint(self.pr.repository, f"actions/runs/{run_id}/attempts/{attempt}"):
                    if isinstance(payload, Exception):
                        raise payload
                    return SimpleNamespace(payload=copy.deepcopy(payload), headers={})
            raise AssertionError(f"unexpected rerun client request: {method} {endpoint}")

        return SimpleNamespace(request=request)

    def test_concurrent_same_run_rerun_reconciles_and_preserves_prior_attempt_and_watchers(self):
        schema = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        self.decision = model_control(gate.select_mode(
            decisions(), number=191, head_sha=self.pr.head_sha,
            decision_oid=self.record["decision_oid"], changed_lines=30), self.pr)
        self.record["mode"] = "concurrent"
        base_time = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=40)
        attempt1 = replace(
            self.workflow_run(2, event="pull_request", conclusion="cancelled", attempt=1),
            created_at=base_time, run_started_at=base_time,
            updated_at=base_time + timedelta(seconds=10),
        )
        attempt2 = replace(
            self.workflow_run(2, event="pull_request", conclusion="success", attempt=2),
            created_at=base_time, run_started_at=base_time + timedelta(seconds=15),
            updated_at=base_time + timedelta(seconds=25),
        )
        self.runs = [attempt1]
        failed = self.assess()
        self.assertEqual(failed["state"], "build-failed")
        self.assertFalse(failed["merge_eligible"])
        self.assertIn("full-Build-cancelled", failed["missing"])
        self.assertEqual((self.record["full_run_id"], self.record["full_attempt"]), (2, 1))
        self.assertNotIn("prior_full_attempts", self.record)
        self.assertTrue(schema.is_valid(self.state))

        # Retain attempt 1 watcher history alongside attempt 2 watcher.
        proc1 = self.fixture.waiting_process()
        handoff.reserve_watcher(self.state, "watch-a1", 2, 1, self.pr.head_sha, proc1.pid)
        self._finish_test_watcher(self.state, "watch-a1", proc1)
        with patch.object(observations, "github_run", return_value={
            "repository": self.pr.repository, "run_id": 2, "attempt": 1,
            "head_sha": self.pr.head_sha, "workflow_id": attempt1.workflow_id,
            "status": "completed", "conclusion": "cancelled", "observed_at": observations.utc_now(),
        }):
            handoff.reconcile_run(self.state, 2)

        # Before explicit reconciliation, attempt 2 must not be silently promoted.
        unreconciled = self.assess(runs=(attempt2,))
        self.assertFalse(unreconciled["merge_eligible"])
        self.assertIn("unbound-run-attempt", unreconciled["missing"])
        self.assertIn("full-Build-missing", unreconciled["missing"])
        self.assertEqual(self.record["full_attempt"], 1)

        proc2 = self.fixture.waiting_process()
        handoff.reserve_watcher(self.state, "watch-a2", 2, 2, self.pr.head_sha, proc2.pid)
        duplicate_proc = self.fixture.waiting_process()
        with self.assertRaises(ValueError):
            handoff.reserve_watcher(self.state, "watch-a2-dup", 2, 2, self.pr.head_sha, duplicate_proc.pid)
        self._finish_test_watcher(self.state, "watch-a2", proc2)
        with patch.object(observations, "github_run", return_value={
            "repository": self.pr.repository, "run_id": 2, "attempt": 2,
            "head_sha": self.pr.head_sha, "workflow_id": attempt2.workflow_id,
            "status": "completed", "conclusion": "success", "observed_at": observations.utc_now(),
        }):
            handoff.reconcile_run(self.state, 2)

        path = self.fixture.home / "concurrent-rerun.json"
        write_json(path, self.state)
        client = self._rerun_client({(2, 1): self._prior_attempt_payload(
            attempt1, attempt=1, conclusion="cancelled",
            created_at=attempt1.created_at, started_at=attempt1.run_started_at,
            updated_at=attempt1.updated_at)})
        with patch.object(github, "list_candidate_runs", return_value=(attempt2,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            reconciled = gate.reconcile_full_rerun(client, path, self.pr)
        self.assertEqual(reconciled, {
            "state": "rerun-observed", "head_sha": self.pr.head_sha,
            "run_id": 2, "attempt": 2, "prior_attempts": [1],
        })
        saved = observations.load_json(path)
        self.assertTrue(schema.is_valid(saved))
        handoff.validate_state(saved)
        record = saved["candidates"][0]
        self.assertEqual((record["full_run_id"], record["full_attempt"]), (2, 2))
        self.assertEqual(len(record["prior_full_attempts"]), 1)
        self.assertEqual(
            (record["prior_full_attempts"][0]["attempt"],
             record["prior_full_attempts"][0]["status"],
             record["prior_full_attempts"][0]["conclusion"]),
            (1, "completed", "cancelled"),
        )
        self.assertEqual(
            [(item["id"], item["attempt"], item["run"]["conclusion"]) for item in saved["watchers"]],
            [("watch-a1", 1, "cancelled"), ("watch-a2", 2, "success")],
        )
        self.assertEqual(
            handoff.summarize_handoffs(saved)["runs"],
            [{"run_id": 2, "attempt": 1, "ci_state": "failure"},
             {"run_id": 2, "attempt": 2, "ci_state": "success"}],
        )

        ready = self.assess(state=saved, record=record, runs=(attempt2,))
        self.assertEqual(ready["state"], "merge-ready")
        self.assertTrue(ready["merge_eligible"], ready)
        self.assertIn("prior_full_attempts", gate.evidence_comment(ready))
        for changes in ({"facts": ()}, {"checks": ()}, {"criteria_ready": False}):
            self.assertFalse(self.assess(state=saved, record=record, runs=(attempt2,), **changes)["merge_eligible"])
        no_handoff = {**copy.deepcopy(saved), "assignments": []}
        self.assertFalse(self.assess(
            state=no_handoff, record=no_handoff["candidates"][0], runs=(attempt2,))["merge_eligible"])

    def test_review_first_reserved_dispatch_rerun_preserves_ack_and_lost_ack_provenance(self):
        schema = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        for ack in ("sent", "observed"):
            with self.subTest(ack=ack):
                state = copy.deepcopy(self.state)
                record = state["candidates"][0]
                preflight = self.runs[0]
                with patch.object(observations, "utc_now", return_value=at_offset(-45)):
                    gate.reserve_full_dispatch(state, record, self.assess(state=state, record=record), [preflight])
                base_time = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=35)
                attempt1 = replace(
                    self.workflow_run(2, event="workflow_dispatch", conclusion="failure", attempt=1),
                    created_at=base_time, run_started_at=base_time,
                    updated_at=base_time + timedelta(seconds=10),
                )
                attempt2 = replace(
                    self.workflow_run(2, event="workflow_dispatch", conclusion="success", attempt=2),
                    created_at=base_time, run_started_at=base_time + timedelta(seconds=15),
                    updated_at=base_time + timedelta(seconds=25),
                )
                path = self.fixture.home / f"review-first-rerun-{ack}.json"
                if ack == "sent":
                    record["dispatch_sent_at"] = at_offset(-44)
                    failed = self.assess(state=state, record=record, runs=(preflight, attempt1))
                    self.assertEqual(failed["state"], "build-failed")
                    self.assertFalse(failed["merge_eligible"])
                    write_json(path, state)
                else:
                    write_json(path, state)
                    client0 = self._rerun_client({})
                    with patch.object(github, "list_candidate_runs", return_value=(preflight, attempt1)), \
                         patch.object(github, "fetch_pull_request", return_value=self.pr):
                        self.assertEqual(gate.reconcile_full_dispatch(client0, path, self.pr)["state"],
                                         "dispatch-observed")
                    state = observations.load_json(path)
                    record = state["candidates"][0]
                    self.assertIsNone(record["dispatch_sent_at"])
                    self.assertIn("dispatch_observed_at", record)

                # Unreconciled attempt 2 must stay held for both assess and reconcile_full_dispatch.
                held = self.assess(state=state, record=record, runs=(preflight, attempt2))
                self.assertFalse(held["merge_eligible"])
                self.assertIn("unbound-run-attempt", held["missing"])
                client = self._rerun_client({(2, 1): self._prior_attempt_payload(
                    attempt1, attempt=1, conclusion="failure",
                    created_at=attempt1.created_at, started_at=attempt1.run_started_at,
                    updated_at=attempt1.updated_at)})
                with patch.object(github, "list_candidate_runs", return_value=(preflight, attempt2)):
                    self.assertEqual(gate.reconcile_full_dispatch(client, path, self.pr)["state"],
                                     "dispatch-uncertain")
                with patch.object(github, "list_candidate_runs", return_value=(preflight, attempt2)), \
                     patch.object(github, "fetch_pull_request", return_value=self.pr):
                    reconciled = gate.reconcile_full_rerun(client, path, self.pr)
                self.assertEqual(reconciled["state"], "rerun-observed")
                saved = observations.load_json(path)
                self.assertTrue(schema.is_valid(saved))
                handoff.validate_state(saved)
                updated = saved["candidates"][0]
                self.assertEqual((updated["full_run_id"], updated["full_attempt"]), (2, 2))
                if ack == "observed":
                    self.assertIsNone(updated["dispatch_sent_at"])
                    self.assertEqual(updated["dispatch_observed_at"], record["dispatch_observed_at"])
                else:
                    self.assertEqual(updated["dispatch_sent_at"], record["dispatch_sent_at"])
                self.assertEqual(updated["prior_full_attempts"][0]["conclusion"], "failure")
                ready = self.assess(state=saved, record=updated, runs=(preflight, attempt2))
                self.assertTrue(ready["merge_eligible"], ready)
                self.assertFalse(self.assess(state=saved, record=updated, runs=(preflight, attempt2),
                                             checks=())["merge_eligible"])

    def test_multi_attempt_rerun_progression_building_failed_and_skipped_intermediate(self):
        self.decision = model_control(gate.select_mode(
            decisions(), number=191, head_sha=self.pr.head_sha,
            decision_oid=self.record["decision_oid"], changed_lines=30), self.pr)
        self.record["mode"] = "concurrent"
        base_time = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=60)
        attempt1 = replace(
            self.workflow_run(2, event="pull_request", conclusion="failure", attempt=1),
            created_at=base_time, run_started_at=base_time,
            updated_at=base_time + timedelta(seconds=10),
        )
        active2 = replace(
            self.workflow_run(2, mode="active-full", event="pull_request", attempt=2),
            status="in_progress", conclusion=None,
            created_at=base_time, run_started_at=base_time + timedelta(seconds=15),
            updated_at=base_time + timedelta(seconds=20),
        )
        failed2 = replace(
            self.workflow_run(2, event="pull_request", conclusion="failure", attempt=2),
            created_at=base_time, run_started_at=base_time + timedelta(seconds=15),
            updated_at=base_time + timedelta(seconds=25),
        )
        attempt3 = replace(
            self.workflow_run(2, event="pull_request", conclusion="success", attempt=3),
            created_at=base_time, run_started_at=base_time + timedelta(seconds=30),
            updated_at=base_time + timedelta(seconds=45),
        )
        self.assertEqual(self.assess(runs=(attempt1,))["state"], "build-failed")
        path = self.fixture.home / "multi-rerun.json"
        write_json(path, self.state)

        # Step 1: attempt 1 failed -> active attempt 2 (building, not eligible).
        prior1 = self._prior_attempt_payload(
            attempt1, attempt=1, conclusion="failure",
            created_at=attempt1.created_at, started_at=attempt1.run_started_at,
            updated_at=attempt1.updated_at)
        # Real GitHub /attempts/2 can report created_at > run.created_at and run_started_at 1s earlier.
        prior2 = self._prior_attempt_payload(
            failed2, attempt=2, conclusion="failure",
            created_at=base_time + timedelta(seconds=16),
            started_at=base_time + timedelta(seconds=15),
            updated_at=failed2.updated_at)
        client = self._rerun_client({(2, 1): prior1, (2, 2): prior2})
        with patch.object(github, "list_candidate_runs", return_value=(active2,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["attempt"], 2)
        saved = observations.load_json(path)
        building = self.assess(state=saved, record=saved["candidates"][0], runs=(active2,))
        self.assertEqual(building["state"], "building")
        self.assertFalse(building["merge_eligible"])

        # Step 2: attempt 2 fails -> build-failed, not eligible.
        second_fail = self.assess(state=saved, record=saved["candidates"][0], runs=(failed2,))
        self.assertEqual(second_fail["state"], "build-failed")
        self.assertIn("full-Build-failure", second_fail["missing"])
        self.assertFalse(second_fail["merge_eligible"])

        # Step 3: attempt 3 succeeds -> reconcile preserves [1, 2] and becomes eligible.
        with patch.object(github, "list_candidate_runs", return_value=(attempt3,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            res3 = gate.reconcile_full_rerun(client, path, self.pr)
        self.assertEqual(res3["prior_attempts"], [1, 2])
        saved = observations.load_json(path)
        record = saved["candidates"][0]
        self.assertEqual(record["full_attempt"], 3)
        self.assertEqual([item["attempt"] for item in record["prior_full_attempts"]], [1, 2])
        self.assertTrue(self.assess(state=saved, record=record, runs=(attempt3,))["merge_eligible"])

        # Skipped intermediate observation: bound at 1, provider already at attempt 3.
        skipped_path = self.fixture.home / "skipped-rerun.json"
        write_json(skipped_path, self.state)
        with patch.object(github, "list_candidate_runs", return_value=(attempt3,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            skipped = gate.reconcile_full_rerun(client, skipped_path, self.pr)
        self.assertEqual(skipped["prior_attempts"], [1, 2])
        self.assertEqual(observations.load_json(skipped_path)["candidates"][0]["full_attempt"], 3)

    def test_rerun_reconciliation_negative_controls_and_abandonment_stay_closed(self):
        schema = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        self.decision = model_control(gate.select_mode(
            decisions(), number=191, head_sha=self.pr.head_sha,
            decision_oid=self.record["decision_oid"], changed_lines=30), self.pr)
        self.record["mode"] = "concurrent"
        base_time = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=40)
        attempt1 = replace(
            self.workflow_run(2, event="pull_request", conclusion="cancelled", attempt=1),
            created_at=base_time, run_started_at=base_time,
            updated_at=base_time + timedelta(seconds=10),
        )
        good2 = replace(
            self.workflow_run(2, event="pull_request", conclusion="success", attempt=2),
            created_at=base_time, run_started_at=base_time + timedelta(seconds=15),
            updated_at=base_time + timedelta(seconds=25),
        )
        self.assertEqual(self.assess(runs=(attempt1,))["state"], "build-failed")
        prior1 = self._prior_attempt_payload(
            attempt1, attempt=1, conclusion="cancelled",
            created_at=attempt1.created_at, started_at=attempt1.run_started_at,
            updated_at=attempt1.updated_at)
        path = self.fixture.home / "negative-rerun.json"

        # Different run_id with higher attempt reports wrong-full-run (not unbound-run-attempt).
        other_run = replace(good2, run_id=3, run_number=3)
        wrong_id_report = self.assess(runs=(other_run,))
        self.assertIn("wrong-full-run", wrong_id_report["missing"])
        self.assertNotIn("unbound-run-attempt", wrong_id_report["missing"])
        self.assertFalse(wrong_id_report["merge_eligible"])

        # Reconcile negative controls on run snapshot and prior attempt payload.
        historical = replace(
            good2, run_id=9, run_number=9, mode="historical-full",
            jobs=tuple(job for job in good2.jobs if job.name not in candidate_evidence.NEW_WORKER_JOB_IDS),
        )
        queued = replace(good2, run_id=4, run_number=4, mode="active-unknown",
                         status="queued", conclusion=None, candidate_binding=None,
                         candidate_base_ref=None, jobs=())
        bad_run_cases = (
            ("wrong-run-id", (other_run,), prior1),
            ("same-attempt", (attempt1,), prior1),
            ("wrong-head", (replace(good2, head_sha="a" * 40),), prior1),
            ("wrong-base", (replace(good2, candidate_binding=(191, self.pr.head_sha, "b" * 40)),), prior1),
            ("wrong-base-ref", (replace(good2, candidate_base_ref="other-base"),), prior1),
            ("wrong-branch", (replace(good2, head_branch="other-branch"),), prior1),
            ("wrong-workflow", (replace(good2, workflow_id=good2.workflow_id + 1),), prior1),
            ("wrong-event", (replace(good2, event="workflow_dispatch"),), prior1),
            ("unknown-binding", (replace(good2, candidate_binding=None),), prior1),
            ("missing-base-ref", (replace(good2, candidate_base_ref=None),), prior1),
            ("unclassified-active", (good2, queued), prior1),
            ("stale-run", (good2, replace(other_run, head_sha="a" * 40)), prior1),
            ("duplicate-full", (good2, other_run), prior1),
            ("newer-historical-full", (good2, historical), prior1),
            ("prior-active", (good2,), {**prior1, "status": "in_progress", "conclusion": None}),
            ("prior-wrong-workflow", (good2,), {**prior1, "workflow_id": good2.workflow_id + 1}),
            ("prior-wrong-event", (good2,), {**prior1, "event": "workflow_dispatch"}),
            ("prior-wrong-repo-id", (good2,), {**prior1, "repository": {
                "id": self.pr.repository_id + 1, "full_name": self.pr.repository}}),
            ("prior-wrong-url", (good2,), {**prior1, "url": "https://api.github.com/repos/other/repo/actions/runs/2"}),
            ("prior-wrong-path", (good2,), {**prior1, "path": ".github/workflows/other.yml"}),
            ("prior-bad-chronology", (good2,), {**prior1, "updated_at": (
                good2.updated_at + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")}),
            ("prior-unavailable", (good2,), github.MetadataEditError("prior attempt unavailable")),
        )
        for label, runs_arg, prior_arg in bad_run_cases:
            with self.subTest(case=label):
                write_json(path, self.state)
                client = self._rerun_client({(2, 1): prior_arg})
                with patch.object(github, "list_candidate_runs", return_value=runs_arg), \
                     patch.object(github, "fetch_pull_request", return_value=self.pr):
                    result = gate.reconcile_full_rerun(client, path, self.pr)
                self.assertEqual(result["state"], "rerun-uncertain", label)
                self.assertEqual(observations.load_json(path)["candidates"], self.state["candidates"])

        # Older attempt rollback must reject in both reconcile_full_rerun and assess_candidate.
        reconciled_state = copy.deepcopy(self.state)
        reconciled_state["candidates"][0]["full_attempt"] = 2
        reconciled_state["candidates"][0]["prior_full_attempts"] = [{
            "repository": self.pr.repository, "run_id": 2, "attempt": 1,
            "head_sha": self.pr.head_sha, "workflow_id": attempt1.workflow_id,
            "status": "completed", "conclusion": "cancelled", "observed_at": observations.utc_now(),
        }]
        write_json(path, reconciled_state)
        client = self._rerun_client({(2, 1): prior1})
        with patch.object(github, "list_candidate_runs", return_value=(attempt1,)):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["state"], "rerun-uncertain")
        self.assertEqual(observations.load_json(path)["candidates"][0]["full_attempt"], 2)
        rollback = self.assess(state=reconciled_state, record=reconciled_state["candidates"][0], runs=(attempt1,))
        self.assertIn("unbound-run-attempt", rollback["missing"])
        self.assertFalse(rollback["merge_eligible"])
        # Wrong workflow_id in assess_candidate against prior_full_attempts must reject.
        wrong_wf = self.assess(
            state=reconciled_state, record=reconciled_state["candidates"][0],
            runs=(replace(good2, workflow_id=good2.workflow_id + 1),),
        )
        self.assertIn("unproven-full-run-ownership", wrong_wf["missing"])
        self.assertFalse(wrong_wf["merge_eligible"])

        # Watcher conclusion contradiction must reject reconciliation and assessment.
        conflict_state = copy.deepcopy(self.state)
        proc = self.fixture.waiting_process()
        handoff.reserve_watcher(conflict_state, "watch-conflict", 2, 1, self.pr.head_sha, proc.pid)
        self._finish_test_watcher(conflict_state, "watch-conflict", proc)
        conflict_state["watchers"][-1]["run"] = {
            "repository": self.pr.repository, "run_id": 2, "attempt": 1,
            "head_sha": self.pr.head_sha, "workflow_id": attempt1.workflow_id,
            "status": "completed", "conclusion": "failure", "observed_at": observations.utc_now(),
        }
        write_json(path, conflict_state)
        with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["state"], "rerun-uncertain")
        self.assertEqual(observations.load_json(path)["candidates"][0]["full_attempt"], 1)

        # Abandoned candidates (both review-abandoned and superseded) must never be promoted.
        for reason in ("accepted-review-or-security-finding", "superseded-head-or-base"):
            with self.subTest(abandoned=reason):
                abandoned = copy.deepcopy(self.state)
                abandoned["candidates"][0]["abandoned_reason"] = reason
                write_json(path, abandoned)
                with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
                     patch.object(github, "fetch_pull_request", return_value=self.pr):
                    res = gate.reconcile_full_rerun(client, path, self.pr)
                self.assertEqual(res["state"], "rerun-abandoned")
                saved = observations.load_json(path)
                self.assertEqual(saved["candidates"][0]["full_attempt"], 1)
                self.assertNotIn("prior_full_attempts", saved["candidates"][0])
                self.assertFalse(self.assess(
                    state=saved, record=saved["candidates"][0], runs=(good2,))["merge_eligible"])

        # Live PR drift during reconcile_full_rerun marks abandoned without promoting.
        write_json(path, self.state)
        with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
             patch.object(github, "fetch_pull_request", return_value=replace(self.pr, head_sha="a" * 40)):
            drifted = gate.reconcile_full_rerun(client, path, self.pr)
        self.assertEqual(drifted["state"], "rerun-abandoned")
        saved = observations.load_json(path)
        self.assertEqual(saved["candidates"][0]["abandoned_reason"], "superseded-head-or-base")
        self.assertEqual(saved["candidates"][0]["full_attempt"], 1)
        self.assertNotIn("prior_full_attempts", saved["candidates"][0])

        # Sibling candidate cannot hijack run 2 or its newer attempt.
        sibling_state = copy.deepcopy(self.state)
        sibling_pr = replace(self.pr, base_ref="alternate-base")
        sibling = gate.begin_candidate(sibling_state, sibling_pr, self.fixture.parent, self.decision, runs=())
        with self.assertRaisesRegex(ValueError, "contradicts recorded candidate ownership"):
            gate._candidate_runs(sibling_state, sibling, sibling_pr,
                                 (replace(good2, candidate_base_ref="alternate-base"),))
        duplicate_bound = copy.deepcopy(sibling_state)
        duplicate_bound["candidates"][1].update(full_run_id=2, full_attempt=2)
        with self.assertRaisesRegex(ValueError, "duplicate bound full run"):
            handoff.validate_state(duplicate_bound)

        # Schema & runtime parity for prior_full_attempts.
        self.assertTrue(schema.is_valid(reconciled_state))
        handoff.validate_state(reconciled_state)
        valid_prior = reconciled_state["candidates"][0]["prior_full_attempts"][0]
        for label, mutate in (
            ("empty", lambda s: s["candidates"][0].update(prior_full_attempts=[])),
            ("non-completed", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(
                status="in_progress", conclusion=None)),
            ("passing-success", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(
                conclusion="success")),
            ("passing-neutral", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(
                conclusion="neutral")),
            ("passing-skipped", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(
                conclusion="skipped")),
            ("attempt-1-with-prior", lambda s: s["candidates"][0].update(full_attempt=1)),
            ("gap", lambda s: s["candidates"][0].update(full_attempt=3)),
            ("duplicate-attempt-diff-time", lambda s: s["candidates"][0].update(
                full_attempt=3,
                prior_full_attempts=[valid_prior, {**valid_prior, "observed_at": at_offset(-5)}])),
            ("wrong-run-id", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(run_id=99)),
            ("wrong-head", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(head_sha="a" * 40)),
            ("wrong-repo", lambda s: s["candidates"][0]["prior_full_attempts"][0].update(repository="other/repo")),
            ("wrong-workflow", lambda s: s["candidates"][0].update(
                full_attempt=3,
                prior_full_attempts=[valid_prior, {**valid_prior, "attempt": 2,
                                                   "workflow_id": valid_prior["workflow_id"] + 1}])),
            ("over-limit", lambda s: s["candidates"][0].update(
                full_attempt=66,
                prior_full_attempts=[{**valid_prior, "attempt": i} for i in range(1, 66)])),
        ):
            with self.subTest(schema_case=label):
                bad = copy.deepcopy(reconciled_state)
                mutate(bad)
                if label in {"empty", "non-completed", "passing-success", "passing-neutral",
                             "passing-skipped", "attempt-1-with-prior", "over-limit"}:
                    self.assertFalse(schema.is_valid(bad), label)
                with self.assertRaises(ValueError, msg=label):
                    handoff.validate_state(bad)

        # Provider returning a passing/non-failing superseded attempt must not reconcile.
        for bad_conclusion in ("success", "neutral", "skipped"):
            with self.subTest(prior_conclusion=bad_conclusion):
                write_json(path, self.state)
                passing_prior_client = self._rerun_client({(2, 1): self._prior_attempt_payload(
                    attempt1, attempt=1, conclusion=bad_conclusion,
                    created_at=attempt1.created_at, started_at=attempt1.run_started_at,
                    updated_at=attempt1.updated_at)})
                with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
                     patch.object(github, "fetch_pull_request", return_value=self.pr):
                    self.assertEqual(
                        gate.reconcile_full_rerun(passing_prior_client, path, self.pr)["state"],
                        "rerun-uncertain",
                    )

        # Watcher for attempt 2 already completed contradicts active or different-conclusion attempt 2.
        a2_conflict = copy.deepcopy(self.state)
        proc2 = self.fixture.waiting_process()
        handoff.reserve_watcher(a2_conflict, "watch-a2-conflict", 2, 2, self.pr.head_sha, proc2.pid)
        self._finish_test_watcher(a2_conflict, "watch-a2-conflict", proc2)
        a2_conflict["watchers"][-1]["run"] = {
            "repository": self.pr.repository, "run_id": 2, "attempt": 2,
            "head_sha": self.pr.head_sha, "workflow_id": attempt1.workflow_id,
            "status": "completed", "conclusion": "failure", "observed_at": observations.utc_now(),
        }
        write_json(path, a2_conflict)
        with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["state"], "rerun-uncertain")
        a2_conflict_bound = copy.deepcopy(a2_conflict)
        a2_conflict_bound["candidates"][0]["full_attempt"] = 2
        a2_conflict_bound["candidates"][0]["prior_full_attempts"] = [valid_prior]
        self.assertIn("unproven-full-run-ownership", self.assess(
            state=a2_conflict_bound, record=a2_conflict_bound["candidates"][0], runs=(good2,))["missing"])

        # Review-first unacknowledged dispatch and wrong event stay uncertain.
        rf_state = copy.deepcopy(self.state)
        rf_state["candidates"][0].update(
            mode="review-first", watermark=1, dispatch_requested_at=at_offset(-45),
            dispatch_sent_at=None, full_run_id=2, full_attempt=1,
        )
        rf_state["candidates"][0].pop("dispatch_observed_at", None)
        preflight = self.workflow_run(1, "review-first")
        rf_attempt2 = replace(good2, event="workflow_dispatch")
        write_json(path, rf_state)
        rf_client = self._rerun_client({(2, 1): {**prior1, "event": "workflow_dispatch"}})
        with patch.object(github, "list_candidate_runs", return_value=(preflight, rf_attempt2)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(rf_client, path, self.pr)["state"], "rerun-uncertain")
        rf_state["candidates"][0]["dispatch_sent_at"] = at_offset(-44)
        write_json(path, rf_state)
        with patch.object(github, "list_candidate_runs", return_value=(preflight, good2)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(rf_client, path, self.pr)["state"], "rerun-uncertain")

        # Unbound candidate and mismatched repository fail preconditions.
        unbound_state = copy.deepcopy(self.state)
        unbound_state["candidates"][0].update(full_run_id=None, full_attempt=None)
        write_json(path, unbound_state)
        with self.assertRaisesRegex(ValueError, "no bound full Build"):
            gate.reconcile_full_rerun(client, path, self.pr)
        write_json(path, self.state)
        with self.assertRaisesRegex(ValueError, "repository changed"):
            gate.reconcile_full_rerun(client, path, replace(self.pr, repository="other/repo"))

        # Unrelated master advance (same frozen base) still permits rerun reconciliation,
        # and cancel_abandoned respects the reconciled attempt and workflow_id.
        root = self.fixture.repository
        (root / "docs/unrelated-rerun.txt").write_text("Unrelated advance\n")
        git(root, "add", ".")
        git(root, "commit", "-m", "Unrelated advance during rerun")
        advanced_base = git(root, "rev-parse", "HEAD")
        write_json(path, self.state)
        with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
             patch.object(github, "fetch_pull_request", return_value=replace(self.pr, base_sha=advanced_base)):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["state"], "rerun-observed")
        saved = observations.load_json(path)
        saved["candidates"][0]["abandoned_reason"] = "accepted-review-or-security-finding"
        write_json(path, saved)
        cancel_calls = []
        cancel_client = SimpleNamespace(request=lambda *args, **kwargs: cancel_calls.append((args, kwargs)))
        with self.assertRaises(ValueError):
            gate.cancel_abandoned(cancel_client, path, saved["candidates"][0], attempt1)
        with self.assertRaises(ValueError):
            gate.cancel_abandoned(cancel_client, path, saved["candidates"][0],
                                  replace(good2, workflow_id=good2.workflow_id + 1))
        with patch.object(observations, "github_run", return_value={
            "repository": self.pr.repository, "run_id": 2, "attempt": 2,
            "head_sha": self.pr.head_sha, "workflow_id": good2.workflow_id,
            "status": "in_progress", "conclusion": None,
        }):
            gate.cancel_abandoned(cancel_client, path, saved["candidates"][0], good2)
        self.assertEqual(len(cancel_calls), 1)

        # Watcher recording a newer attempt (> run.run_attempt) blocks stale attempt
        # admission in both assess_candidate and reconcile_full_rerun.
        newer_watcher_state = copy.deepcopy(self.state)
        newer_proc = self.fixture.waiting_process()
        handoff.reserve_watcher(newer_watcher_state, "watch-newer-attempt-3", 2, 3,
                                self.pr.head_sha, newer_proc.pid)
        self._finish_test_watcher(newer_watcher_state, "watch-newer-attempt-3", newer_proc)
        with patch.object(observations, "github_run", return_value={
            "repository": self.pr.repository, "run_id": 2, "attempt": 3,
            "head_sha": self.pr.head_sha, "workflow_id": good2.workflow_id,
            "status": "completed", "conclusion": "failure", "observed_at": observations.utc_now(),
        }):
            handoff.reconcile_run(newer_watcher_state, 2)
        write_json(path, newer_watcher_state)
        with patch.object(github, "list_candidate_runs", return_value=(good2,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["state"], "rerun-uncertain")
        newer_watcher_state["candidates"][0]["full_attempt"] = 2
        stale_assess = self.assess(state=newer_watcher_state, record=newer_watcher_state["candidates"][0],
                                   runs=(good2,))
        self.assertFalse(stale_assess["merge_eligible"])
        self.assertIn("unproven-full-run-ownership", stale_assess["missing"])

        # Completed watcher contradicting an already-stored prior_full_attempts entry
        # blocks both assess_candidate and subsequent reconcile_full_rerun (2 -> 3).
        prior_conflict_state = copy.deepcopy(saved)
        prior_conflict_state["candidates"][0]["abandoned_reason"] = None
        conflict_proc = self.fixture.waiting_process()
        handoff.reserve_watcher(prior_conflict_state, "watch-prior-conflict-1", 2, 1,
                                self.pr.head_sha, conflict_proc.pid)
        self._finish_test_watcher(prior_conflict_state, "watch-prior-conflict-1", conflict_proc)
        with patch.object(observations, "github_run", return_value={
            "repository": self.pr.repository, "run_id": 2, "attempt": 1,
            "head_sha": self.pr.head_sha, "workflow_id": good2.workflow_id,
            "status": "completed", "conclusion": "failure", "observed_at": observations.utc_now(),
        }):
            handoff.reconcile_run(prior_conflict_state, 2)
        conflict_assess = self.assess(
            state=prior_conflict_state, record=prior_conflict_state["candidates"][0], runs=(good2,))
        self.assertFalse(conflict_assess["merge_eligible"])
        self.assertIn("unproven-full-run-ownership", conflict_assess["missing"])
        good3 = replace(good2, run_attempt=3)
        write_json(path, prior_conflict_state)
        with patch.object(github, "list_candidate_runs", return_value=(good3,)), \
             patch.object(github, "fetch_pull_request", return_value=self.pr):
            self.assertEqual(gate.reconcile_full_rerun(client, path, self.pr)["state"], "rerun-uncertain")

    def test_rerun_reconciliation_parses_unpatched_provider_run_and_attempt_responses(self):
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        self.decision = model_control(gate.select_mode(
            decisions(), number=191, head_sha=self.pr.head_sha,
            decision_oid=self.record["decision_oid"], changed_lines=30), self.pr)
        self.record["mode"] = "concurrent"
        start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=30)
        attempt1_end = start + timedelta(seconds=10)
        attempt2_start = start + timedelta(seconds=15)
        attempt2_end = start + timedelta(seconds=25)
        start_s = start.isoformat().replace("+00:00", "Z")
        a1_end_s = attempt1_end.isoformat().replace("+00:00", "Z")
        a2_start_s = attempt2_start.isoformat().replace("+00:00", "Z")
        a2_end_s = attempt2_end.isoformat().replace("+00:00", "Z")

        raw2, jobs2 = fixtures._run(2, 2, mode="full", attempt=2)
        raw2.update(
            event="pull_request", head_sha=self.pr.head_sha, head_branch=self.pr.head_ref,
            path=f".github/workflows/build.yml@refs/pull/{self.pr.number}/merge",
            created_at=start_s, run_started_at=a2_start_s, updated_at=a2_end_s,
            status="completed", conclusion="success",
            pull_requests=[{"number": self.pr.number, "head": {"sha": self.pr.head_sha},
                            "base": {"sha": self.pr.base_sha}}],
        )
        raw2["url"] = raw2["url"].replace(fixtures.REPOSITORY, self.pr.repository)
        jobs2 = [job for job in jobs2 if job["name"] != "patch-release"]
        for job in jobs2:
            job.update(event="pull_request", head_sha=self.pr.head_sha, head_branch=self.pr.head_ref,
                       run_attempt=2, created_at=a2_start_s, started_at=a2_start_s, completed_at=a2_end_s)
            for field in ("url", "run_url", "check_run_url", "html_url"):
                job[field] = job[field].replace(fixtures.REPOSITORY, self.pr.repository)
            if job["name"] == "event-classifier":
                job["steps"] = [{
                    "name": gate.binding_name(self.pr.number, self.pr.head_sha,
                                              self.fixture.parent, self.pr.base_ref),
                    "status": "completed", "conclusion": "success",
                }]
        prior1 = {
            **raw2, "run_attempt": 1, "status": "completed", "conclusion": "cancelled",
            "run_started_at": start_s, "updated_at": a1_end_s,
            "repository": {"id": self.pr.repository_id, "full_name": self.pr.repository},
        }
        pr_payload = fixtures._pr(head=self.pr.head_sha, base=self.pr.base_sha)
        pr_payload.update(number=self.pr.number, id=self.pr.pull_request_id,
                          node_id=self.pr.pull_request_node_id, title=self.pr.title, body=self.pr.body)
        pr_payload["url"] = github._api_url(github._endpoint(self.pr.repository, f"pulls/{self.pr.number}"))
        pr_payload["head"]["ref"] = self.pr.head_ref
        pr_payload["base"]["ref"] = self.pr.base_ref
        owner, repo_name = self.pr.repository.split("/", 1)
        pr_payload["base"]["repo"].update(
            id=self.pr.repository_id, name=repo_name, full_name=self.pr.repository,
            url=github._api_url(github._endpoint(self.pr.repository, "")).rstrip("/"),
            html_url=f"https://github.com/{self.pr.repository}",
        )
        pr_payload["base"]["repo"]["owner"].update(id=self.pr.repository_owner_id, login=owner)
        workflow = fixtures._workflow()
        for field in ("url", "html_url", "badge_url"):
            workflow[field] = workflow[field].replace(fixtures.REPOSITORY, self.pr.repository)

        routes = {
            github._endpoint(self.pr.repository, "actions/workflows/build.yml"): workflow,
            github._query_endpoint(self.pr.repository, "actions/workflows/build.yml/runs",
                                   [("head_sha", self.pr.head_sha), ("per_page", "100"), ("page", "1")]):
                {"total_count": 1, "workflow_runs": [raw2]},
            github._endpoint(self.pr.repository, "actions/runs/2"): raw2,
            github._query_endpoint(self.pr.repository, "actions/runs/2/attempts/2/jobs",
                                   [("per_page", "100"), ("page", "1")]):
                {"total_count": len(jobs2), "jobs": jobs2},
            github._endpoint(self.pr.repository, "actions/runs/2/attempts/1"): prior1,
            github._endpoint(self.pr.repository, f"pulls/{self.pr.number}"): pr_payload,
            github._endpoint(self.pr.repository, f"compare/{self.pr.base_sha}...{self.pr.head_sha}"):
                {"base_commit": {"sha": self.pr.base_sha},
                 "merge_base_commit": {"sha": self.fixture.parent}},
        }
        client = SimpleNamespace(request=lambda method, endpoint, **kwargs: (
            self.assertEqual(method, "GET"),
            SimpleNamespace(payload=copy.deepcopy(routes[endpoint]), headers={}),
        )[1])

        # Bind attempt 1 first, then reconcile and assess using unpatched list_candidate_runs & fetch_pull_request.
        attempt1 = replace(
            self.workflow_run(2, event="pull_request", conclusion="cancelled", attempt=1),
            created_at=start, run_started_at=start, updated_at=attempt1_end,
        )
        self.assertEqual(self.assess(runs=(attempt1,))["state"], "build-failed")
        path = self.fixture.home / "e2e-rerun.json"
        write_json(path, self.state)
        reconciled = gate.reconcile_full_rerun(client, path, self.pr)
        self.assertEqual(reconciled, {
            "state": "rerun-observed", "head_sha": self.pr.head_sha,
            "run_id": 2, "attempt": 2, "prior_attempts": [1],
        })
        saved = observations.load_json(path)
        parsed_runs = github.list_candidate_runs(client, self.pr, include_dispatch=True)
        self.assertEqual([(item.run_id, item.run_attempt, item.mode) for item in parsed_runs],
                         [(2, 2, "full")])
        ready = self.assess(state=saved, record=saved["candidates"][0], runs=parsed_runs)
        self.assertEqual(ready["state"], "merge-ready")
        self.assertTrue(ready["merge_eligible"], ready)

    def _concurrent_setup(self, *, paused=False):
        self.decision = model_control(gate.select_mode(
            decisions(paused=paused), number=191, head_sha=self.pr.head_sha,
            decision_oid=self.record["decision_oid"], changed_lines=30), self.pr)
        self.record["mode"] = "concurrent"
        self.record.pop("intake_control", None)

    def _concurrent_pr_run(self, run_id, run_number, *, mode="full", status="completed",
                           conclusion="success", attempt=1, event="pull_request",
                           cancelled_job=None):
        run = replace(
            self.workflow_run(run_id, mode="full", event=event, conclusion=conclusion, attempt=attempt),
            run_number=run_number, mode=mode, status=status, conclusion=conclusion,
        )
        if status != "completed":
            jobs = tuple(
                replace(job, status="in_progress", conclusion=None, completed_at=None)
                if job.name in {"extended-host-tests", "summary"} else job
                for job in run.jobs
            )
            return replace(run, jobs=jobs)
        if cancelled_job is not None:
            jobs = tuple(
                replace(job, conclusion="cancelled") if job.name == cancelled_job else
                replace(job, conclusion="failure") if job.name == "summary" else job
                for job in run.jobs
            )
            return replace(run, jobs=jobs)
        if conclusion != "success":
            jobs = tuple(
                replace(job, conclusion=conclusion) if job.name == "summary" else job
                for job in run.jobs
            )
            return replace(run, jobs=jobs)
        return run

    def test_concurrent_duplicate_automatic_full_runs_admit_only_complete_unanimous_success(self):
        schema = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        self._concurrent_setup()
        run1 = self._concurrent_pr_run(45110824540, 540)
        run2 = self._concurrent_pr_run(45110836179, 541)
        run3 = self._concurrent_pr_run(45110850000, 542)

        # Deterministic selection across both 2-run orderings and 3-run sets when unbound.
        for label, pair, expected_id in (
            ("pair-ordered", (run1, run2), run2.run_id),
            ("pair-reversed", (run2, run1), run2.run_id),
            ("triple-unordered", (run2, run3, run1), run3.run_id),
        ):
            with self.subTest(case=label):
                state = copy.deepcopy(self.state)
                record = state["candidates"][0]
                report = self.assess(state=state, record=record, runs=pair)
                self.assertEqual(report["state"], "merge-ready", report)
                self.assertTrue(report["merge_eligible"], report)
                self.assertFalse(report["dispatchable"])
                self.assertEqual(report["missing"], [])
                self.assertEqual((record["full_run_id"], record["full_attempt"]), (expected_id, 1))
                self.assertTrue(schema.is_valid(state))
                handoff.validate_state(state)

        # Preserve an already-bound older successful run without silently rebinding.
        bound_state = copy.deepcopy(self.state)
        bound_record = bound_state["candidates"][0]
        self.assertTrue(self.assess(state=bound_state, record=bound_record, runs=(run1,))["merge_eligible"])
        self.assertEqual((bound_record["full_run_id"], bound_record["full_attempt"]), (run1.run_id, 1))
        for runs_arg in ((run1, run2), (run2, run1), (run1, run2, run3)):
            report = self.assess(state=bound_state, record=bound_record, runs=runs_arg)
            self.assertTrue(report["merge_eligible"], report)
            self.assertEqual((bound_record["full_run_id"], bound_record["full_attempt"]), (run1.run_id, 1))

        # Preserve a reconciled rerun binding alongside a second successful concurrent run & watchers.
        rerun_state = copy.deepcopy(self.state)
        rerun_record = rerun_state["candidates"][0]
        rerun_record.update(
            full_run_id=run1.run_id, full_attempt=2,
            prior_full_attempts=[{
                "repository": self.pr.repository, "run_id": run1.run_id, "attempt": 1,
                "head_sha": self.pr.head_sha, "workflow_id": run1.workflow_id,
                "status": "completed", "conclusion": "cancelled", "observed_at": observations.utc_now(),
            }],
        )
        for watcher_id, rid, att, concl in (
            ("watch-dup-1a", run1.run_id, 1, "cancelled"),
            ("watch-dup-1b", run1.run_id, 2, "success"),
            ("watch-dup-2a", run2.run_id, 1, "success"),
        ):
            proc = self.fixture.waiting_process()
            handoff.reserve_watcher(rerun_state, watcher_id, rid, att, self.pr.head_sha, proc.pid)
            self._finish_test_watcher(rerun_state, watcher_id, proc)
            rerun_state["watchers"][-1]["run"] = {
                "repository": self.pr.repository, "run_id": rid, "attempt": att,
                "head_sha": self.pr.head_sha, "workflow_id": run1.workflow_id,
                "status": "completed", "conclusion": concl, "observed_at": observations.utc_now(),
            }
        run1_a2 = replace(run1, run_attempt=2)
        rerun_report = self.assess(state=rerun_state, record=rerun_record, runs=(run1_a2, run2))
        self.assertTrue(rerun_report["merge_eligible"], rerun_report)
        self.assertEqual((rerun_record["full_run_id"], rerun_record["full_attempt"]), (run1.run_id, 2))

        # Provisional intake finalizes cleanly to concurrent and admits the unanimous pair.
        prov_state = copy.deepcopy(self.state)
        prov_record = prov_state["candidates"][0]
        prov_record["mode"] = "review-first"
        prov_record["intake_control"] = asdict(self.decision.control)
        prov_report = self.assess(state=prov_state, record=prov_record, runs=(run1, run2))
        self.assertTrue(prov_report["merge_eligible"], prov_report)
        self.assertEqual(prov_record["mode"], "concurrent")
        self.assertNotIn("intake_control", prov_record)
        self.assertEqual((prov_record["full_run_id"], prov_record["full_attempt"]), (run2.run_id, 1))

        # Missing review, security, local handoff, objective criteria, or required pre-review still holds.
        for label, overrides, expected_missing in (
            ("security", {"checks": ()}, "exact-clean-security"),
            ("criteria", {"criteria_ready": False}, "objective-or-manual-criteria"),
        ):
            with self.subTest(missing_gate=label):
                state = copy.deepcopy(self.state)
                report = self.assess(state=state, record=state["candidates"][0],
                                     runs=(run1, run2), **overrides)
                self.assertFalse(report["merge_eligible"])
                self.assertIn(expected_missing, report["missing"])
                self.assertNotIn("duplicate-full-run", report["missing"])
        no_review = copy.deepcopy(self.state)
        no_review_report = self.assess(
            state=no_review, record=no_review["candidates"][0], runs=(run1, run2), facts=())
        self.assertFalse(no_review_report["merge_eligible"])
        self.assertTrue(any(item.startswith("review:") for item in no_review_report["missing"]))
        self.assertNotIn("duplicate-full-run", no_review_report["missing"])
        unclean_session = completed_cli_review(
            self.fixture.worktree, self.fixture.parent, self.pr.head_sha, self.scope,
            (self.pr.repository, self.pr.number, self.fixture.parent), implementer="implementer")
        unresolved = replace(self.fact, unresolved_threads=("thread-1",))
        unclean_session.triage(review.Triage(unresolved, "untriaged"))
        unclean_state = copy.deepcopy(self.state)
        unclean_report = self.assess(
            state=unclean_state, record=unclean_state["candidates"][0],
            session=unclean_session, facts=(unresolved,),
            triage=tuple(unclean_session.rounds.events), runs=(run1, run2))
        self.assertFalse(unclean_report["merge_eligible"])
        self.assertIn("exact-clean-review", unclean_report["missing"])
        self.assertNotIn("duplicate-full-run", unclean_report["missing"])
        no_local = copy.deepcopy(self.state)
        no_local["assignments"] = []
        no_local_report = self.assess(state=no_local, record=no_local["candidates"][0], runs=(run1, run2))
        self.assertFalse(no_local_report["merge_eligible"])
        self.assertIn("exact-local-handoff", no_local_report["missing"])

        paused_decision = replace(self.decision, pre_review_required=True, paused=True)
        no_prereview_session = copy.copy(self.session)
        no_prereview_session.report = None
        paused_state = copy.deepcopy(self.state)
        paused_report = self.assess(
            state=paused_state, record=paused_state["candidates"][0],
            decision=paused_decision, session=no_prereview_session, runs=(run1, run2),
        )
        self.assertFalse(paused_report["merge_eligible"])
        self.assertIn("unbound-original-review-context", paused_report["missing"])
        self.assertIsNone(paused_state["candidates"][0]["full_run_id"])

        # Unpatched provider parsing: unanimous pair admits; #466 success + timeout/cancelled holds.
        from scripts.workflow_pilot.tests import test_pr_metadata as fixtures
        start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=30)
        workflow = fixtures._workflow()
        for field in ("url", "html_url", "badge_url"):
            workflow[field] = workflow[field].replace(fixtures.REPOSITORY, self.pr.repository)

        def parse_provider_pair(second_cancelled):
            rows = []
            for offset, (rid, rnum, cancelled) in enumerate((
                (45110824540, 540, False),
                (45110836179, 541, second_cancelled),
            )):
                r_start = (start + timedelta(seconds=offset * 7)).isoformat().replace("+00:00", "Z")
                r_end = (start + timedelta(seconds=offset * 7 + 10)).isoformat().replace("+00:00", "Z")
                raw_run, raw_jobs = fixtures._run(rid, rnum, mode="full")
                raw_run.update(
                    event="pull_request", head_sha=self.pr.head_sha, head_branch=self.pr.head_ref,
                    path=f".github/workflows/build.yml@refs/pull/{self.pr.number}/merge",
                    created_at=r_start, run_started_at=r_start, updated_at=r_end,
                    status="completed", conclusion="cancelled" if cancelled else "success",
                    pull_requests=[{"number": self.pr.number, "head": {"sha": self.pr.head_sha},
                                    "base": {"sha": self.pr.base_sha}}],
                )
                raw_run["url"] = raw_run["url"].replace(fixtures.REPOSITORY, self.pr.repository)
                raw_jobs = [job for job in raw_jobs if job["name"] != "patch-release"]
                for job in raw_jobs:
                    concl = ("cancelled" if cancelled and job["name"] == "extended-host-tests" else
                             "failure" if cancelled and job["name"] == "summary" else "success")
                    job.update(event="pull_request", head_sha=self.pr.head_sha,
                               head_branch=self.pr.head_ref, created_at=r_start,
                               started_at=r_start, completed_at=r_end, conclusion=concl)
                    for field in ("url", "run_url", "check_run_url", "html_url"):
                        job[field] = job[field].replace(fixtures.REPOSITORY, self.pr.repository)
                    if job["name"] == "event-classifier":
                        job["steps"] = [{
                            "name": gate.binding_name(self.pr.number, self.pr.head_sha,
                                                      self.fixture.parent, self.pr.base_ref),
                            "status": "completed", "conclusion": "success",
                        }]
                rows.append((raw_run, raw_jobs))
            routes = {
                github._endpoint(self.pr.repository, "actions/workflows/build.yml"): workflow,
                github._query_endpoint(self.pr.repository, "actions/workflows/build.yml/runs",
                                       [("head_sha", self.pr.head_sha), ("per_page", "100"), ("page", "1")]):
                    {"total_count": len(rows), "workflow_runs": [r for r, _ in reversed(rows)]},
                github._endpoint(self.pr.repository, f"compare/{self.pr.base_sha}...{self.pr.head_sha}"):
                    {"base_commit": {"sha": self.pr.base_sha},
                     "merge_base_commit": {"sha": self.fixture.parent}},
            }
            for raw_run, raw_jobs in rows:
                routes[github._endpoint(self.pr.repository, f"actions/runs/{raw_run['id']}")] = raw_run
                routes[github._query_endpoint(
                    self.pr.repository, f"actions/runs/{raw_run['id']}/attempts/1/jobs",
                    [("per_page", "100"), ("page", "1")])] = {
                        "total_count": len(raw_jobs), "jobs": raw_jobs}
            client = SimpleNamespace(request=lambda method, endpoint, **kwargs: SimpleNamespace(
                payload=copy.deepcopy(routes[endpoint]), headers={}))
            return github.list_candidate_runs(client, self.pr, include_dispatch=True)

        parsed_ok = parse_provider_pair(False)
        self.assertEqual(len(parsed_ok), 2)
        e2e_ok_state = copy.deepcopy(self.state)
        e2e_ok = self.assess(state=e2e_ok_state, record=e2e_ok_state["candidates"][0], runs=parsed_ok)
        self.assertTrue(e2e_ok["merge_eligible"], e2e_ok)
        self.assertEqual(e2e_ok_state["candidates"][0]["full_run_id"], 45110836179)

        parsed_466 = parse_provider_pair(True)
        e2e_466_state = copy.deepcopy(self.state)
        e2e_466 = self.assess(state=e2e_466_state, record=e2e_466_state["candidates"][0], runs=parsed_466)
        self.assertFalse(e2e_466["merge_eligible"], e2e_466)
        self.assertIn("duplicate-full-run", e2e_466["missing"])
        self.assertIn("full-Build-missing", e2e_466["missing"])
        self.assertIsNone(e2e_466_state["candidates"][0]["full_run_id"])

    def test_concurrent_duplicate_full_runs_negative_controls_and_review_first_stay_closed(self):
        self._concurrent_setup()
        run1 = self._concurrent_pr_run(45110824540, 540)
        run2 = self._concurrent_pr_run(45110836179, 541)
        active1 = self._concurrent_pr_run(45110824540, 540, mode="active-full",
                                          status="in_progress", conclusion=None)
        active2 = self._concurrent_pr_run(45110836179, 541, mode="active-full",
                                          status="in_progress", conclusion=None)
        failed1 = self._concurrent_pr_run(45110824540, 540, conclusion="failure")
        failed2 = self._concurrent_pr_run(45110836179, 541, conclusion="failure")
        # Exact #466 pair: 45110824540 success + 45110836179 extended-host-tests cancelled / summary failure.
        cancelled_466 = self._concurrent_pr_run(
            45110836179, 541, conclusion="cancelled", cancelled_job="extended-host-tests")
        timed_out2 = self._concurrent_pr_run(45110836179, 541, conclusion="timed_out")
        unbacked_job2 = replace(run2, jobs=tuple(
            replace(job, runner_name=None) if job.name == "extended-host-tests" else job
            for job in run2.jobs))
        incomplete_jobs2 = replace(run2, jobs=run2.jobs[:-1])

        duplicate_hold_cases = (
            ("two-active", (active1, active2)),
            ("older-active-newer-success", (active1, run2)),
            ("older-success-newer-active", (run1, active2)),
            ("success-plus-failed", (run1, failed2)),
            ("failed-plus-success", (failed1, run2)),
            ("pr466-success-plus-cancelled-timeout", (run1, cancelled_466)),
            ("success-plus-timed-out", (run1, timed_out2)),
            ("two-failed", (failed1, failed2)),
            ("unbacked-job-in-second", (run1, unbacked_job2)),
            ("incomplete-job-graph-in-second", (run1, incomplete_jobs2)),
            ("duplicate-run-id-same-attempt", (run1, replace(run1))),
            ("duplicate-run-id-conflicting-attempt", (run1, replace(run1, run_attempt=2))),
            ("different-workflow-id", (run1, replace(run2, workflow_id=run2.workflow_id + 1))),
            ("workflow-dispatch-second", (run1, replace(run2, event="workflow_dispatch"))),
            ("unbound-candidate-binding", (run1, replace(run2, candidate_binding=None))),
            ("missing-candidate-base-ref", (run1, replace(run2, candidate_base_ref=None))),
        )
        for label, runs_arg in duplicate_hold_cases:
            with self.subTest(case=label):
                state = copy.deepcopy(self.state)
                record = state["candidates"][0]
                report = self.assess(state=state, record=record, runs=runs_arg)
                self.assertFalse(report["merge_eligible"], label)
                self.assertIn("duplicate-full-run", report["missing"], label)
                self.assertIn("full-Build-missing", report["missing"], label)
                self.assertIsNone(record["full_run_id"], label)

        # Already-bound run1 still holds if second run is #466 cancelled/timeout (never hides failure).
        bound_466 = copy.deepcopy(self.state)
        bound_466["candidates"][0].update(full_run_id=run1.run_id, full_attempt=1)
        bound_466_report = self.assess(
            state=bound_466, record=bound_466["candidates"][0], runs=(run1, cancelled_466))
        self.assertFalse(bound_466_report["merge_eligible"])
        self.assertEqual(bound_466_report["missing"], ["duplicate-full-run", "full-Build-missing"])
        self.assertEqual(bound_466["candidates"][0]["full_run_id"], run1.run_id)

        # Direct predicate guard against explicit mismatched candidate_binding / base_ref / head / branch.
        expected_binding = gate.candidate_identity(self.record)[:3]
        for label, bad_run in (
            ("wrong-binding-base", replace(run2, candidate_binding=(191, self.pr.head_sha, "b" * 40))),
            ("wrong-binding-pr", replace(run2, candidate_binding=(192, self.pr.head_sha, self.fixture.parent))),
            ("wrong-base-ref", replace(run2, candidate_base_ref="other-base")),
            ("wrong-head-sha", replace(run2, head_sha="a" * 40)),
            ("wrong-head-branch", replace(run2, head_branch="other-branch")),
        ):
            with self.subTest(direct_guard=label):
                self.assertIsNone(gate._select_concurrent_duplicate_full(
                    self.state, self.record, self.pr, [run1, bad_run], expected_binding))

        # Already-bound full_run_id absent from pair, or bound full_attempt mismatch -> hold without rebinding.
        absent_bound = copy.deepcopy(self.state)
        absent_bound["candidates"][0].update(full_run_id=999, full_attempt=1)
        absent_report = self.assess(
            state=absent_bound, record=absent_bound["candidates"][0], runs=(run1, run2))
        self.assertFalse(absent_report["merge_eligible"])
        self.assertEqual(absent_report["missing"], ["duplicate-full-run", "full-Build-missing"])
        self.assertEqual((absent_bound["candidates"][0]["full_run_id"],
                          absent_bound["candidates"][0]["full_attempt"]), (999, 1))

        attempt_mismatch = copy.deepcopy(self.state)
        attempt_mismatch["candidates"][0].update(full_run_id=run1.run_id, full_attempt=1)
        attempt_report = self.assess(
            state=attempt_mismatch, record=attempt_mismatch["candidates"][0],
            runs=(replace(run1, run_attempt=2), run2))
        self.assertFalse(attempt_report["merge_eligible"])
        self.assertEqual(attempt_report["missing"], ["duplicate-full-run", "full-Build-missing"])
        self.assertEqual((attempt_mismatch["candidates"][0]["full_run_id"],
                          attempt_mismatch["candidates"][0]["full_attempt"]), (run1.run_id, 1))

        # Contradictory watcher history on either run holds with duplicate-full-run.
        watcher_cases = (
            ("wrong-head-watcher", run2.run_id, 1, "a" * 40, run2.workflow_id, "success"),
            ("conflicting-conclusion", run2.run_id, 1, self.pr.head_sha, run2.workflow_id, "failure"),
            ("newer-watcher-attempt", run2.run_id, 2, self.pr.head_sha, run2.workflow_id, "success"),
            ("wrong-watcher-workflow", run2.run_id, 1, self.pr.head_sha, run2.workflow_id + 1, "success"),
            ("wrong-head-on-first", run1.run_id, 1, "a" * 40, run1.workflow_id, "success"),
        )
        for label, rid, att, w_head, w_wf, w_concl in watcher_cases:
            with self.subTest(watcher_case=label):
                w_state = copy.deepcopy(self.state)
                proc = self.fixture.waiting_process()
                handoff.reserve_watcher(w_state, "w-" + label, rid, att, w_head, proc.pid)
                self._finish_test_watcher(w_state, "w-" + label, proc)
                w_state["watchers"][-1]["run"] = {
                    "repository": self.pr.repository, "run_id": rid, "attempt": att,
                    "head_sha": w_head, "workflow_id": w_wf,
                    "status": "completed", "conclusion": w_concl, "observed_at": observations.utc_now(),
                }
                report = self.assess(state=w_state, record=w_state["candidates"][0], runs=(run1, run2))
                self.assertFalse(report["merge_eligible"], label)
                self.assertEqual(report["missing"], ["duplicate-full-run", "full-Build-missing"], label)
                self.assertIsNone(w_state["candidates"][0]["full_run_id"], label)

        # Completed watcher contradicting stored prior_full_attempts on bound run1 holds.
        prior_w_state = copy.deepcopy(self.state)
        prior_w_state["candidates"][0].update(
            full_run_id=run1.run_id, full_attempt=2,
            prior_full_attempts=[{
                "repository": self.pr.repository, "run_id": run1.run_id, "attempt": 1,
                "head_sha": self.pr.head_sha, "workflow_id": run1.workflow_id,
                "status": "completed", "conclusion": "cancelled", "observed_at": observations.utc_now(),
            }],
        )
        p_proc = self.fixture.waiting_process()
        handoff.reserve_watcher(prior_w_state, "w-prior-contradict", run1.run_id, 1,
                                self.pr.head_sha, p_proc.pid)
        self._finish_test_watcher(prior_w_state, "w-prior-contradict", p_proc)
        prior_w_state["watchers"][-1]["run"] = {
            "repository": self.pr.repository, "run_id": run1.run_id, "attempt": 1,
            "head_sha": self.pr.head_sha, "workflow_id": run1.workflow_id,
            "status": "completed", "conclusion": "failure", "observed_at": observations.utc_now(),
        }
        prior_w_report = self.assess(
            state=prior_w_state, record=prior_w_state["candidates"][0],
            runs=(replace(run1, run_attempt=2), run2))
        self.assertFalse(prior_w_report["merge_eligible"])
        self.assertEqual(prior_w_report["missing"], ["duplicate-full-run", "full-Build-missing"])

        # Newer or interleaved historical-full, stale-run, unclassified active run, and abandoned holds.
        hist_jobs = tuple(job for job in run1.jobs
                          if job.name not in candidate_evidence.NEW_WORKER_JOB_IDS)
        for hnum in (541, 550):
            with self.subTest(historical_number=hnum):
                hist = replace(self._concurrent_pr_run(9000 + hnum, hnum),
                               mode="historical-full", jobs=hist_jobs)
                h_state = copy.deepcopy(self.state)
                h_report = self.assess(state=h_state, record=h_state["candidates"][0],
                                       runs=(run1, hist, replace(run2, run_number=545)))
                self.assertFalse(h_report["merge_eligible"])
                self.assertEqual(h_report["missing"], ["full-Build-missing", "newer-historical-full"])
                self.assertIsNone(h_state["candidates"][0]["full_run_id"])

        stale = replace(self._concurrent_pr_run(9991, 555), head_sha="a" * 40)
        stale_state = copy.deepcopy(self.state)
        stale_report = self.assess(state=stale_state, record=stale_state["candidates"][0],
                                   runs=(run1, run2, stale))
        self.assertFalse(stale_report["merge_eligible"])
        self.assertEqual(stale_report["missing"], ["full-Build-missing", "stale-run"])
        self.assertIsNone(stale_state["candidates"][0]["full_run_id"])

        queued = replace(run2, run_id=9992, run_number=556, mode="active-unknown",
                         status="queued", conclusion=None, candidate_binding=None,
                         candidate_base_ref=None, jobs=())
        q_state = copy.deepcopy(self.state)
        q_report = self.assess(state=q_state, record=q_state["candidates"][0],
                               runs=(run1, run2, queued))
        self.assertFalse(q_report["merge_eligible"])
        self.assertIn("unclassified-active-run", q_report["missing"])
        self.assertIsNone(q_state["candidates"][0]["full_run_id"])

        for reason, expected_phase in (
            ("accepted-review-or-security-finding", "review-abandoned"),
            ("superseded-head-or-base", "superseded"),
        ):
            with self.subTest(abandoned=reason):
                ab_state = copy.deepcopy(self.state)
                ab_state["candidates"][0]["abandoned_reason"] = reason
                ab_report = self.assess(state=ab_state, record=ab_state["candidates"][0],
                                        runs=(run1, run2))
                self.assertFalse(ab_report["merge_eligible"])
                self.assertEqual(ab_report["state"], expected_phase)
                self.assertEqual(ab_report["missing"],
                                 ["abandoned-candidate", "exact-local-handoff", "full-Build-missing"])
                self.assertIsNone(ab_state["candidates"][0]["full_run_id"])

        # Sibling candidate owning one of the duplicate runs cannot be hijacked.
        sib_state = copy.deepcopy(self.state)
        sib_pr = replace(self.pr, base_ref="alternate-base")
        sib = gate.begin_candidate(sib_state, sib_pr, self.fixture.parent, self.decision, runs=())
        sib_state["candidates"][0]["abandoned_reason"] = None
        sib.pop("intake_control", None)
        sib.update(full_run_id=run2.run_id, full_attempt=1)
        with self.assertRaisesRegex(ValueError, "contradicts recorded candidate ownership"):
            self.assess(state=sib_state, record=sib_state["candidates"][0], runs=(run1, run2))
        self.assertIsNone(gate._select_concurrent_duplicate_full(
            sib_state, sib_state["candidates"][0], self.pr, [run1, run2], expected_binding))

        # reconcile_full_rerun and cancel_abandoned remain fail-closed on duplicate ambiguity.
        rerun_path = self.fixture.home / "dup-rerun-check.json"
        rr_state = copy.deepcopy(self.state)
        rr_state["candidates"][0].update(full_run_id=run1.run_id, full_attempt=1)
        write_json(rerun_path, rr_state)
        rr_client = self._rerun_client({(run1.run_id, 1): self._prior_attempt_payload(
            run1, attempt=1, conclusion="cancelled")})
        with patch.object(github, "list_candidate_runs",
                          return_value=(replace(run1, run_attempt=2), run2)):
            self.assertEqual(gate.reconcile_full_rerun(rr_client, rerun_path, self.pr)["state"],
                             "rerun-uncertain")

        cancel_path = self.fixture.home / "dup-cancel-check.json"
        ab_active = copy.deepcopy(self.state)
        ab_active["candidates"][0]["abandoned_reason"] = "accepted-review-or-security-finding"
        ab_active["candidates"][0].update(full_run_id=active1.run_id, full_attempt=1)
        write_json(cancel_path, ab_active)
        cancel_calls = []
        cancel_client = SimpleNamespace(request=lambda *args, **kwargs: cancel_calls.append(args))
        with self.assertRaisesRegex(ValueError, "unrelated work"):
            gate.cancel_abandoned(cancel_client, cancel_path, ab_active["candidates"][0], active2)
        self.assertEqual(cancel_calls, [])

        # Review-first mode stays STRICTLY unchanged: 2 successful runs MUST ALWAYS emit duplicate-full-run.
        for rf_label, rf_event in (("workflow-dispatch", "workflow_dispatch"), ("pull-request", "pull_request")):
            with self.subTest(review_first_duplicate=rf_label):
                rf_state = copy.deepcopy(self.state)
                rf_record = rf_state["candidates"][0]
                rf_decision = model_control(gate.select_mode(
                    decisions(risks=("lifecycle",), mode="review-first"), number=191,
                    head_sha=self.pr.head_sha, decision_oid=rf_record["decision_oid"],
                    changed_lines=50), self.pr)
                rf_record.update(
                    mode="review-first", watermark=1,
                    dispatch_requested_at=at_offset(-40), dispatch_sent_at=at_offset(-39),
                )
                preflight = self.workflow_run(1, "review-first")
                rf1 = self._concurrent_pr_run(2, 2, event=rf_event)
                rf2 = self._concurrent_pr_run(3, 3, event=rf_event)
                rf_report = self.assess(
                    state=rf_state, record=rf_record, decision=rf_decision,
                    runs=(preflight, rf1, rf2))
                self.assertFalse(rf_report["merge_eligible"], rf_label)
                self.assertFalse(rf_report["dispatchable"], rf_label)
                self.assertIn("duplicate-full-run", rf_report["missing"], rf_label)
                if rf_event == "workflow_dispatch":
                    self.assertEqual(rf_report["missing"], ["duplicate-full-run"])
                self.assertIsNone(rf_record["full_run_id"], rf_label)


class SecurityTests(unittest.TestCase):
    def collect(self, rows):
        pr = SimpleNamespace(repository="owner/repository", repository_id=1, head_sha="a" * 40)
        payload = {"total_count": len(rows), "check_runs": rows}
        client = SimpleNamespace(request=lambda *args, **kwargs: SimpleNamespace(payload=payload, headers={}))
        return gate.security_checks(client, pr)

    def coherent_rows(self):
        return [
            {"id": index, "name": name, "app": {"id": app, "slug": slug},
             "head_sha": "a" * 40, "status": "completed", "conclusion": "success",
             "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:01:00Z"}
            for index, (name, app, slug) in enumerate(sorted(gate.SECURITY_CHECKS), 1)
        ]

    def test_unrelated_lifecycle_cannot_replace_or_block_required_security(self):
        rows = self.coherent_rows()
        expected = self.collect(rows)
        unrelated = {
            "id": 113786526363, "name": "extended-host-tests",
            "app": {"id": 1, "slug": "github-actions"}, "head_sha": "a" * 40,
            "status": "completed", "conclusion": "skipped",
            "started_at": "2026-10-09T10:53:26Z", "completed_at": "2026-10-09T10:53:25Z",
        }
        for changes in (
            {}, {"name": "legacy"},
            {"status": "queued", "completed_at": "not-a-security-timestamp"},
            {"status": "in_progress", "started_at": None},
            {"created_at": "2026-10-09T10:53:27Z"},
            {"status": "unknown", "conclusion": "unknown"},
        ):
            with self.subTest(changes=changes):
                candidate = {**unrelated, **changes}
                self.assertEqual(self.collect([*rows, candidate]), expected)
                self.assertEqual(self.collect([candidate]), ())

    def test_named_security_keeps_every_chronology_and_identity_refusal(self):
        for changes in (
            {"started_at": "2026-01-01T00:02:00Z"},
            {"completed_at": None}, {"completed_at": "invalid"},
            {"created_at": "2026-01-01T00:00:01Z"},
            {"status": "in_progress"}, {"status": "queued"},
            {"status": "unknown"}, {"conclusion": "unknown"},
            {"started_at": None}, {"head_sha": "b" * 40},
            {"app": {"id": 1, "slug": "github-actions"}}, {"id": True},
        ):
            rows = self.coherent_rows()
            rows[0].update(changes)
            with self.subTest(changes=changes), self.assertRaises((ValueError, reporter.PilotDataError)):
                self.collect(rows)
        rows = self.coherent_rows()
        for duplicate in (dict(rows[0]), {**rows[0], "id": 33}):
            with self.subTest(duplicate=duplicate), self.assertRaises(ValueError):
                self.collect([*rows, duplicate])
        for changes in (
            {"head_sha": "b" * 40}, {"id": True}, {"id": 1}, {"app": None},
        ):
            unrelated = {
                **self.coherent_rows()[0], "id": 7, "name": "legacy",
                "app": {"id": 1, "slug": "github-actions"}, **changes,
            }
            with self.subTest(envelope=changes), self.assertRaises((ValueError, reporter.PilotDataError)):
                self.collect([*self.coherent_rows(), unrelated])
        for missing in (0, 1):
            self.assertEqual(len(self.collect([self.coherent_rows()[missing]])), 1)

    def test_actual_client_parser_binds_app_sha_completion_and_pagination(self):
        pr = SimpleNamespace(repository="owner/repository", repository_id=1, head_sha="a" * 40)
        rows = [{"id": index, "name": name, "app": {"id": app, "slug": slug},
                 "head_sha": pr.head_sha, "status": "completed", "conclusion": "success",
                 "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:01:00Z"}
                for index, (name, app, slug) in enumerate(sorted(gate.SECURITY_CHECKS), 1)]
        payload = {"total_count": len(rows), "check_runs": rows}
        client = SimpleNamespace(request=lambda *args, **kwargs: SimpleNamespace(payload=payload, headers={}))
        self.assertEqual(len(gate.security_checks(client, pr)), 2)
        for field, wrong in (("head_sha", "b" * 40), ("app", {"id": 1, "slug": "github-actions"}),
                             ("status", "unknown"), ("id", True)):
            original = rows[0][field]
            rows[0][field] = wrong
            with self.subTest(field=field), self.assertRaises((ValueError, reporter.PilotDataError)):
                gate.security_checks(client, pr)
            rows[0][field] = original
        payload["total_count"] = 3
        with self.assertRaises(ValueError):
            gate.security_checks(client, pr)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        from scripts.workflow_pilot.tests import test_pr_metadata as metadata
        self.m = metadata
        control = patch.object(gate, "fetch_pilot_control", side_effect=lambda client, repository, repository_id=None:
                               gate.PilotControl(repository, repository_id or metadata.REPOSITORY_ID, "master",
                                                 "a" * 40, "b" * 40, False, at_offset(-1)))
        control.start()
        self.addCleanup(control.stop)

    def content(self, raw):
        payload = json.dumps(raw).encode()
        return {
            "type": "file", "path": reporter.DECISION_RECORD_PATH.as_posix(), "encoding": "base64",
            "sha": hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest(),
            "content": base64.b64encode(payload).decode(),
        }

    def route_client(self, raw, *, lines=10):
        m = self.m
        client = m.ScriptedClient()
        pr = {**m._pr(), "additions": lines, "deletions": 0}
        client.add("GET", m._endpoint(f"pulls/{m.PR_NUMBER}"), pr, pr)
        repository = {"id": m.REPOSITORY_ID, "full_name": m.REPOSITORY, "default_branch": "master"}
        client.add("GET", m._endpoint("").rstrip("/"), repository, repository)
        client.add("GET", m._query("contents/" + reporter.DECISION_RECORD_PATH.as_posix(),
                                  [("ref", m.HEAD)]), self.content(raw))
        client.add("GET", m._endpoint(f"compare/{m.BASE}...{m.HEAD}"),
                   {"base_commit": {"sha": m.BASE}, "merge_base_commit": {"sha": m.BASE}})
        payload = {"action": "opened", "number": m.PR_NUMBER, "pull_request": pr}
        decision = event_classifier.classify_event(
            "pull_request", payload, github_ref=f"refs/pull/{m.PR_NUMBER}/merge", github_sha="a" * 40,
            pr_base_sha=m.BASE, pr_head_sha=m.HEAD, push_sha="")
        return client, payload, decision

    def test_route_reads_real_record_bytes_without_candidate_programs_or_pass_flags(self):
        m = self.m
        for raw, lines, expected in (
            (decisions(m.PR_NUMBER, ("protocol",)), 10, "review-first"),
            (decisions(m.PR_NUMBER), 2001, "review-first"),
            (decisions(m.PR_NUMBER), 20, "full"),
            (decisions(m.PR_NUMBER, ("security",), paused=True), 20, "full"),
            (decisions(m.PR_NUMBER + 1), 2001, "full"),
        ):
            with self.subTest(lines=lines, expected=expected):
                client, payload, decision = self.route_client(raw, lines=lines)
                absent = not any(item["pull_request"] == m.PR_NUMBER
                                 for item in raw["pull_requests"])
                if absent:
                    client.add("GET", m._endpoint(f"git/commits/{m.HEAD}"),
                               OSError("candidate commit unavailable"))
                result, selected, binding = gate.route_event(client, decision, payload, m.REPOSITORY)
                self.assertEqual(result.classification, expected)
                self.assertEqual(result.expected_head, m.HEAD)
                self.assertEqual(binding, gate.binding_name(m.PR_NUMBER, m.HEAD, m.BASE, "master"))
                self.assertEqual(selected.decision_oid, self.content(raw)["sha"])
                if absent:
                    self.assertFalse(selected.known)
                self.assertTrue(all(method == "GET" for method, _, _ in client.calls))
        raw = decisions(m.PR_NUMBER, ("protocol",))
        raw["pull_requests"][0]["program"] = "invented success"
        client, payload, decision = self.route_client(raw)
        result, selected, _ = gate.route_event(client, decision, payload, m.REPOSITORY)
        self.assertEqual(result.classification, "full")
        self.assertFalse(selected.known)

    def test_production_route_observes_immutable_pre_review_override(self):
        from scripts.workflow_pilot.tests import test_reporter as fixtures
        fixtures.TEST_ARTIFACTS.mkdir(parents=True, exist_ok=True)
        m = self.m
        self.boundary_evidence = []
        for variant, accepted, count in (
            ("exact", True, 1), ("before-first-review", True, 1), ("late", False, 1),
            ("missing-entry", False, 1),
            ("missing-file", False, 1), ("changed-entry", False, 1),
            ("unavailable", False, 1), ("no-override", True, 0),
        ):
            with self.subTest(variant=variant):
                owner = fixtures.FailClosedDataTests()
                self.addCleanup(owner.doCleanups)
                root, fixture, raw, _, shas = owner.make_override_case(
                    first_tree="missing-entry" if variant == "late" else
                    variant if variant in {"missing-entry", "missing-file", "changed-entry"} else "exact",
                    override_count=count, marker_path="docs/override.md", marker_lines=3000)
                head, base = fixture["pull_requests"][0]["head_sha"], shas["0"]
                first = min((item for item in fixture["reviews"] if item["author"] == reporter.REVIEW_BOT),
                            key=lambda item: item["submitted_at"])
                if variant == "late":
                    first = {**first, "submitted_at": "2026-01-01T02:00:00Z"}
                files = git_scope_files(root, base, head)
                pr = {**m._pr(head=head, base=base), "number": 1, "changed_files": len(files),
                      "additions": sum(item["additions"] for item in files),
                      "deletions": sum(item["deletions"] for item in files)}
                pr["url"] = f"https://api.github.com/repos/{m.REPOSITORY}/pulls/1"
                payload = {"number": 1, "action": "synchronize", "pull_request": pr}
                event = event_classifier.classify_event(
                    "pull_request", payload, github_ref="refs/pull/1/merge", github_sha="f" * 40,
                    pr_base_sha=base, pr_head_sha=head, push_sha="")
                client = m.ScriptedClient()
                client.add("GET", m._endpoint("pulls/1"), pr, pr, pr, pr)
                repository = {"id": m.REPOSITORY_ID, "full_name": m.REPOSITORY, "default_branch": "master"}
                client.add("GET", m._endpoint("").rstrip("/"), repository, repository)
                for revision in {head, first["commit_sha"]}:
                    endpoint = m._query("contents/" + str(reporter.DECISION_RECORD_PATH), [("ref", revision)])
                    try:
                        content = reporter.run_git(root, "show", revision + ":" + str(reporter.DECISION_RECORD_PATH))
                    except reporter.PilotDataError:
                        client.add("GET", endpoint, github.MetadataEditError("immutable record missing"))
                    else:
                        client.add("GET", endpoint, {
                            "path": str(reporter.DECISION_RECORD_PATH), "type": "file", "encoding": "base64",
                            "sha": hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest(),
                            "content": base64.b64encode(content).decode(),
                        })
                    committed = git_commit_utc(root, revision)
                    client.add("GET", m._endpoint(f"git/commits/{revision}"),
                               {"sha": revision, "committer": {"date": committed}})
                for anchor in {base, first["commit_sha"]}:
                    merge_base = fixtures.git_run(root, "merge-base", "--all", anchor, head).stdout.decode().strip()
                    endpoint = m._endpoint(f"compare/{anchor}...{head}")
                    commits = git(root, "rev-list", "--reverse", f"{anchor}..{head}").splitlines()
                    comparison = {
                        "url": github._api_url(endpoint), "base_commit": {"sha": anchor},
                        "merge_base_commit": {"sha": merge_base}, "total_commits": len(commits),
                        "commits": [{"sha": sha} for sha in commits], "files": git_scope_files(root, anchor, head)}
                    client.add("GET", endpoint, comparison, comparison)
                reviews = {"data": {"repository": {"nameWithOwner": m.REPOSITORY, "pullRequest": {
                    "number": 1, "baseRefOid": base, "headRefOid": head,
                    "reviews": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [{
                        "id": str(first["id"]), "state": first["state"], "submittedAt": first["submitted_at"],
                        "body": "", "commit": {"oid": first["commit_sha"]},
                        "author": {"__typename": "Bot", "id": "BOT_kgDOCnlnWA",
                                   "login": "copilot-pull-request-reviewer"},
                        "comments": {"pageInfo": {"hasNextPage": False}, "nodes": []},
                    }]},
                    "reviewThreads": {"pageInfo": {"hasNextPage": False}, "nodes": []},
                }}}}
                if variant == "before-first-review":
                    reviews["data"]["repository"]["pullRequest"]["reviews"]["nodes"] = []
                client.add("POST", "graphql", github.MetadataEditError("review authority unavailable")
                           if variant == "unavailable" else reviews)
                result, selected, _ = gate.route_event(client, event, payload, m.REPOSITORY)
                self.boundary_evidence.append({"variant": variant, "decision": asdict(selected),
                                               "classification": result.classification})
                self.assertEqual(selected.known, accepted, selected.reason)
                self.assertEqual(result.classification, "review-first" if count == 0 else "full")
                if variant == "exact":
                    self.assertEqual(selected.reason, "validated-pre-review-override")

    def test_route_preserves_event_identity_across_real_unrelated_base_advance(self):
        m = self.m
        fixture = GitFixture(assign=False)
        self.addCleanup(fixture.close)
        head = fixture.commit()
        original_base = fixture.parent
        (fixture.repository / "docs/upstream.txt").write_text("Independent upstream work\n")
        git(fixture.repository, "add", ".")
        git(fixture.repository, "commit", "-m", "Independent master change")
        advanced_base = git(fixture.repository, "rev-parse", "HEAD")
        raw_event_pr = m._pr(head=head, base=original_base)
        payload = {"action": "synchronize", "number": m.PR_NUMBER, "pull_request": raw_event_pr}
        classified = event_classifier.classify_event(
            "pull_request", payload, github_ref=f"refs/pull/{m.PR_NUMBER}/merge",
            github_sha="f" * 40, pr_base_sha=original_base, pr_head_sha=head, push_sha="")
        self.boundary_evidence = {"event_base": original_base, "head": head, "cases": []}
        for name, live_base, live_head, base_ref, authentic, accepted in (
            ("unchanged", original_base, head, "master", True, True),
            ("unrelated-tip", advanced_base, head, "master", True, True),
            ("changed-merge-base", head, head, "master", True, False),
            ("changed-head", original_base, original_base, "master", True, False),
            ("changed-base-ref", original_base, head, "other-base", True, False),
            ("changed-head-ref", original_base, head, "master", True, False),
            ("changed-raw-event", original_base, head, "master", False, False),
        ):
            with self.subTest(case=name):
                client = m.ScriptedClient()
                current = {**m._pr(head=live_head, base=live_base), "additions": 10, "deletions": 0}
                current["base"]["ref"] = base_ref
                if name == "changed-head-ref":
                    current["head"]["ref"] = "other-head-ref"
                client.add("GET", m._endpoint(f"pulls/{m.PR_NUMBER}"), current, current)
                repository = {"id": m.REPOSITORY_ID, "full_name": m.REPOSITORY, "default_branch": "master"}
                client.add("GET", m._endpoint("").rstrip("/"), repository, repository)
                client.add("GET", m._query(
                    "contents/" + reporter.DECISION_RECORD_PATH.as_posix(), [("ref", live_head)]),
                    self.content(decisions(m.PR_NUMBER, ("lifecycle",))))
                bases = {}
                for base in {original_base, live_base}:
                    actual = git(fixture.repository, "merge-base", "--all", base, live_head).splitlines()
                    self.assertEqual(len(actual), 1)
                    bases[base] = actual[0]
                    client.add("GET", m._endpoint(f"compare/{base}...{live_head}"),
                               {"base_commit": {"sha": base}, "merge_base_commit": {"sha": actual[0]}})
                entry = {"case": name, "live_base": live_base, "merge_bases": bases}
                self.boundary_evidence["cases"].append(entry)
                event = copy.deepcopy(payload)
                if not authentic:
                    event["pull_request"]["base"]["sha"] = head

                def route():
                    try:
                        result = gate.route_event(client, classified, event, m.REPOSITORY)
                    except ValueError as error:
                        entry["error"] = str(error)
                        raise
                    entry["decision"] = asdict(result[0])
                    entry["binding"] = result[2]
                    return result

                if accepted:
                    result, _, binding = route()
                    self.assertEqual(result.classification, "review-first")
                    self.assertEqual(result.expected_base, original_base)
                    self.assertEqual(result.expected_head, head)
                    self.assertEqual(binding, gate.binding_name(m.PR_NUMBER, head, original_base, "master"))
                else:
                    with self.assertRaises(ValueError):
                        route()

    def test_input_free_dispatch_resolves_actual_pr_branch_and_stays_full(self):
        m = self.m
        client, payload, decision = self.route_client(decisions(m.PR_NUMBER, ("security",)))
        payload["pull_request"]["head"]["repo"] = copy.deepcopy(payload["pull_request"]["base"]["repo"])
        endpoint = m._query("pulls", [("state", "open"), ("head", "owner:" + m.HEAD_REF),
                                      ("per_page", "100")])
        client.add("GET", endpoint, [payload["pull_request"]])
        decision = replace(decision, reason="explicit-final-dispatch")
        result, selected, binding = gate.route_dispatch(
            client, decision, {"inputs": {}}, m.REPOSITORY, "refs/heads/" + m.HEAD_REF,
            expected_candidate=(m.PR_NUMBER, m.BASE, "master"))
        self.assertEqual(result.classification, "full")
        self.assertTrue(result.run_expensive)
        self.assertEqual(selected.mode, "review-first")
        self.assertEqual(binding, gate.binding_name(m.PR_NUMBER, m.HEAD, m.BASE, "master"))
        for bad in ({"inputs": {"pass": True}}, {"inputs": "success"}):
            with self.assertRaises(ValueError):
                gate.route_dispatch(client, decision, bad, m.REPOSITORY, "refs/heads/" + m.HEAD_REF,
                                    expected_candidate=(m.PR_NUMBER, m.BASE, "master"))

    def test_dispatched_run_uses_existing_job_parser_attempt_and_merge_base_identity(self):
        m = self.m
        pr = github._parse_pull_request_payload(m._pr(), m.REPOSITORY, m.PR_NUMBER)
        for event in ("pull_request", "workflow_dispatch"):
            with self.subTest(event=event):
                raw, jobs = m._run(10, 10, mode="full", attempt=2)
                raw["event"] = event
                if event == "workflow_dispatch":
                    raw["pull_requests"] = []
                for job in jobs:
                    job["event"] = event
                    if job["name"] == "event-classifier":
                        job["steps"] = [{
                            "name": gate.binding_name(m.PR_NUMBER, m.HEAD, "c" * 40, "master"),
                            "status": "completed", "conclusion": "success"}]
                client = m.ScriptedClient()
                m._add_snapshot(client, [(raw, jobs)], merge_base="c" * 40)
                observed = github.list_candidate_runs(client, pr)
                self.assertEqual(len(observed), 1)
                run = observed[0]
                self.assertEqual((run.run_id, run.run_attempt, run.event, run.head_sha),
                                 (10, 2, event, m.HEAD))
                self.assertEqual(run.binding, "explicit-same")
                self.assertEqual(run.candidate_binding, (m.PR_NUMBER, m.HEAD, "c" * 40))
                github.require_full_success(run)

    def test_actual_http_client_accepts_only_the_closed_dispatch_and_cancel_statuses(self):
        captured = []

        def runner(argv, **kwargs):
            captured.append((argv, kwargs))
            status = 204 if any(argument.endswith("/dispatches") for argument in argv) else 202
            return subprocess.CompletedProcess(argv, 0, f"HTTP/2.0 {status} Accepted\r\n\r\n".encode(), b"")

        client = github.GitHubClient("/usr/bin/gh", runner=runner)
        client.request("POST", "repos/owner/repo/actions/workflows/build.yml/dispatches",
                       body={"ref": "candidate"}, label="dispatch")
        client.request("POST", "repos/owner/repo/actions/runs/10/cancel", label="cancel")
        self.assertEqual(json.loads(captured[0][1]["input"]), {"ref": "candidate"})
        self.assertEqual(captured[1][1]["input"], None)


def workflow_condition(expression, context):
    expression = expression.removeprefix("${{").removesuffix("}}").strip()
    expression = expression.replace("always()", "True").replace("&&", "and").replace("||", "or")
    expression = re.sub(
        r"'[^']*'|[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)+",
        lambda match: match[0] if match[0].startswith("'") else repr(context[match[0]]), expression)

    def value(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.BoolOp):
            values = [bool(value(item)) for item in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = value(node.left), value(node.comparators[0])
            if isinstance(node.ops[0], ast.Eq):
                return left == right
            if isinstance(node.ops[0], ast.NotEq):
                return left != right
        raise AssertionError("unsupported workflow expression")

    return bool(value(ast.parse(expression, mode="eval").body))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        from tests.workflows import test_build_ci_topology as topology
        self.topology = topology
        self.text = (ROOT / ".github/workflows/build.yml").read_text()
        self.jobs = topology._job_blocks(self.text)

    def context(self, event="pull_request", classification="full"):
        head, base = "a" * 40, "b" * 40
        values = {
            "github.event_name": event, "github.sha": head,
            "github.event.after": head if event == "push" else "",
            "github.event.pull_request.head.sha": head, "github.event.pull_request.base.sha": base,
            "needs.event-identity.result": "success", "needs.event-classifier.result": "success",
            "needs.event-identity.outputs.fallback_kind": event,
            "needs.event-identity.outputs.fallback_sha": head,
        }
        for name, value in {
            "classification": classification, "head_valid": "true", "identity_valid": "true",
            "full_fallback": "false", "run_expensive": "true" if classification == "full" else "false",
            "expected_head": head, "expected_base": "" if event == "push" else base,
        }.items():
            values["needs.event-classifier.outputs." + name] = value
        return values

    def workers(self, context):
        return {name for name in candidate_evidence.WORKER_JOB_IDS
                if workflow_condition(self.topology._direct_job_if(self.jobs[name]), context)}

    def test_actual_job_guards_keep_full_graph_and_limit_initial_preflight(self):
        self.assertEqual(set(self.jobs), candidate_evidence.KNOWN_JOB_IDS)
        full = set(candidate_evidence.WORKER_JOB_IDS)
        for event in ("pull_request", "push", "workflow_dispatch"):
            self.assertEqual(self.workers(self.context(event)), full)
        for mode in ("metadata-only", "review-first"):
            context = self.context(classification=mode)
            self.assertEqual(self.workers(context), {"host-tests", "build"})
            for field, wrong in (
                ("needs.event-classifier.outputs.expected_head", "c" * 40),
                ("needs.event-classifier.outputs.expected_base", "c" * 40),
                ("needs.event-identity.result", "failure"),
                ("needs.event-classifier.outputs.identity_valid", "false"),
                ("needs.event-identity.outputs.fallback_sha", "c" * 40),
            ):
                with self.subTest(mode=mode, field=field):
                    self.assertEqual(self.workers({**context, field: wrong}), set())

    def test_actual_fast_preflight_scripts_reject_wrong_source_identity(self):
        for name in ("host-tests", "build"):
            script = self.topology._literal_run_script(self.topology._step_blocks(self.jobs[name])[0])
            environment = {
                **os.environ, "PR_NUMBER": "191", "PR_HEAD_SHA": "a" * 40, "PR_BASE_SHA": "b" * 40,
                "CLASSIFIED_HEAD": "a" * 40, "CLASSIFIED_BASE": "b" * 40,
                "DECISION_OID": "c" * 40, "CANDIDATE_BINDING": gate.binding_name(191, "a" * 40, "b" * 40),
            }
            for changes, success in (
                ({}, True), ({"PR_NUMBER": "false"}, False), ({"PR_HEAD_SHA": "HEAD"}, False),
                ({"CLASSIFIED_HEAD": "c" * 40}, False), ({"CLASSIFIED_BASE": "c" * 40}, False),
                ({"DECISION_OID": ""}, False),
                ({"CANDIDATE_BINDING": gate.binding_name(192, "a" * 40, "b" * 40)}, False),
            ):
                with self.subTest(job=name, changes=changes):
                    actual = subprocess.run(["/bin/bash", "-e", "-o", "pipefail", "-c", script],
                                            env={**environment, **changes}, capture_output=True, timeout=10)
                    self.assertEqual(actual.returncode == 0, success, actual.stderr.decode())

    def test_metadata_continuity_observes_real_dispatch_binding_and_current_merge_base(self):
        t = self.topology
        script = t._literal_run_script(t._step_blocks(self.jobs["summary"])[0])
        number, head, base = t.SUMMARY_TEST_PR_NUMBER, t.SUMMARY_TEST_HEAD_SHA, t.SUMMARY_TEST_BASE_SHA
        frozen = "c" * 40
        prior = t._summary_workflow_run(
            10, event="workflow_dispatch", pull_requests=[],
            path=".github/workflows/build.yml@refs/heads/fixture")
        current = t._summary_workflow_run(t.SUMMARY_TEST_RUN_ID)
        for marker, success in (
            (gate.binding_name(number, head, frozen), False),
            (gate.binding_name(number, head, frozen, "master"), True),
            (gate.binding_name(number, head, frozen, "different/base"), False),
            (gate.binding_name(number, "d" * 40, frozen), False),
            (gate.binding_name(number, head, "d" * 40), False),
            (gate.binding_name(number + 1, head, frozen), False),
            ("", False),
        ):
            with self.subTest(marker=marker):
                jobs = [job for job in t._summary_full_jobs() if job["name"] != "patch-release"]
                classifier = next(job for job in jobs if job["name"] == "event-classifier")
                classifier["steps"] = [{"name": marker, "status": "completed", "conclusion": "success"}]
                responses = {
                    t._summary_runs_path(): t._summary_response(t._summary_api_payload(
                        "workflow_runs", [current, prior])),
                    t._summary_jobs_path(10): t._summary_response(t._summary_api_payload("jobs", jobs)),
                    f"/repos/{t.SUMMARY_TEST_REPOSITORY}/compare/{base}...{head}": t._summary_response({
                        "base_commit": {"sha": base}, "merge_base_commit": {"sha": frozen}}),
                }
                actual, _ = t._run_summary_with_api(
                    script, environment=t._summary_metadata_env(), routes=responses)
                self.assertEqual(actual.returncode == 0, success, actual.stderr)


class DispatchBootstrapTests(unittest.TestCase):
    def setUp(self):
        from tests.workflows import test_build_ci_topology as topology
        from scripts.workflow_pilot.tests import test_pr_metadata as metadata
        self.t, self.m = topology, metadata
        artifacts = ROOT / "build" / "test-artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        owned = tempfile.TemporaryDirectory(prefix="dispatch-bootstrap-", dir=artifacts)
        self.addCleanup(owned.cleanup)
        self.owned = Path(owned.name)
        self.root = self.owned / "checkout"
        sources = self.root / "scripts/workflow_pilot"
        sources.mkdir(parents=True)
        for name in ("__init__.py", "event_classifier.py", "isolated_launcher.py"):
            shutil.copyfile(ROOT / "scripts/workflow_pilot" / name, sources / name)
        baseline = reporter.load_json(ROOT / reporter.BASELINE_FIXTURE_PATH)
        baseline_path = self.root / reporter.BASELINE_FIXTURE_PATH
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / reporter.BASELINE_FIXTURE_PATH, baseline_path)
        control_path = self.root / reporter.DECISION_RECORD_PATH
        control_path.parent.mkdir(parents=True)
        write_json(control_path, reporter.project_cohort_decisions(
            reporter.load_json(ROOT / reporter.DECISION_RECORD_PATH),
            (record["number"] for record in baseline["pull_requests"])))
        git(self.root, "init", "-b", "master")
        git(self.root, "config", "user.email", "bootstrap@example.invalid")
        git(self.root, "config", "user.name", "Bootstrap regression")
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "Pre-adaptive default classifier")
        self.default = git(self.root, "rev-parse", "HEAD")
        git(self.root, "checkout", "-b", "integration")
        for source in (ROOT / "scripts/workflow_pilot").glob("*.py"):
            shutil.copyfile(source, sources / source.name)
        self.parent_number = metadata.PR_NUMBER - 1
        self.decision_path = self.root / reporter.DECISION_RECORD_PATH
        self.decision_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.decision_path, decisions(self.parent_number))
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "Feature-containing integration base")
        self.base = git(self.root, "rev-parse", "HEAD")
        git(self.root, "checkout", "-b", metadata.HEAD_REF)
        (sources / "isolated_launcher.py").write_text("raise AssertionError('candidate executed')\n")
        child = decisions(metadata.PR_NUMBER, ("lifecycle",), "review-first")
        child["pull_requests"][0]["stack"].update(depth=1, parent_pr=self.parent_number)
        write_json(self.decision_path, child)
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "Candidate must not supply classifier programs")
        self.head = git(self.root, "rev-parse", "HEAD")
        self.pr = metadata._pr(head=self.head, base=self.base)
        self.pr["base"]["ref"] = "integration"
        self.pr["head"]["repo"] = copy.deepcopy(self.pr["base"]["repo"])
        self.pr.update(additions=1, deletions=1)
        self.parent_pr = metadata._pr(head=self.base, base=self.default)
        self.parent_pr.update(number=self.parent_number, id=9000, node_id="PR_parent",
                              url=github._api_url(metadata._endpoint(f"pulls/{self.parent_number}")))
        self.parent_pr["head"]["ref"] = "integration"
        self.query = {"data": {"repository": {
            "nameWithOwner": metadata.REPOSITORY, "pullRequests": {
                "totalCount": 1, "pageInfo": {"hasNextPage": False}, "nodes": [{
                    "number": metadata.PR_NUMBER, "state": "OPEN",
                    "headRefName": metadata.HEAD_REF, "headRefOid": self.head,
                    "baseRefName": "integration", "baseRefOid": self.base,
                    "headRepository": {"nameWithOwner": metadata.REPOSITORY},
                    "baseRepository": {"nameWithOwner": metadata.REPOSITORY},
                }]}}}}
        self.gh = self.owned / "gh"
        self.gh.write_text("#!/bin/sh\n"
                           "test \"${BOOTSTRAP_UNAVAILABLE:-0}\" = 0 || exit 1\n"
                           "exec /usr/bin/cat \"$BOOTSTRAP_RESPONSE\"\n")
        self.gh.chmod(0o755)
        self.launch = self.owned / "launch.py"
        self.launch.write_text(
            "import json, os, runpy, subprocess, sys\n"
            "from pathlib import Path\n"
            "native = subprocess.run\n"
            "def transport(argv, **kwargs):\n"
            "    if argv[0] != '/usr/bin/gh':\n"
            "        return native(argv, **kwargs)\n"
            "    assert argv[1:5] == ['api', '--hostname', 'github.com', '--include']\n"
            "    assert argv[argv.index('--method') + 1] == 'GET'\n"
            "    payload = json.loads(Path(os.environ['API_RESPONSES']).read_text())[argv[-1]]\n"
            "    raw = 'HTTP/2.0 ' + os.environ.get('API_STATUS', '200')\n"
            "    raw += ' Response\\r\\nContent-Type: application/json\\r\\n\\r\\n'\n"
            "    return subprocess.CompletedProcess(argv, 0, (raw + json.dumps(payload)).encode(), b'')\n"
            "subprocess.run = transport\n"
            "sys.argv[0] = 'scripts/workflow_pilot/isolated_launcher.py'\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n")
        self.jobs = topology._job_blocks((ROOT / ".github/workflows/build.yml").read_text())
        self.environment = {
            **os.environ, "DEFAULT_BRANCH": "master", "EVENT_NAME": "workflow_dispatch",
            "EVENT_REF": "refs/heads/" + metadata.HEAD_REF, "RAW_SHA": self.head,
            "RAW_SHA_JSON": json.dumps(self.head), "GITHUB_REPOSITORY": metadata.REPOSITORY,
            "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/" + metadata.HEAD_REF,
            "GITHUB_SHA": self.head, "PR_BASE_SHA": "", "PR_HEAD_SHA": "", "PUSH_SHA": "",
            "GITHUB_EVENT_PATH": str(self.owned / "event.json"),
            "BOOTSTRAP_RESPONSE": str(self.owned / "bootstrap.json"),
            "API_RESPONSES": str(self.owned / "api.json"),
        }
        write_json(self.owned / "event.json", {"inputs": {}})

    def identity(self, **environment):
        (self.owned / "bootstrap.json").write_text(json.dumps(self.query))
        self.environment.update(environment)
        return self.script("event-identity", 0)[1]

    def script(self, job, index, **environment):
        script = self.t._literal_run_script(self.t._step_blocks(self.jobs[job])[index])
        script = script.replace("/usr/bin/gh", str(self.gh))
        script = script.replace("scripts/workflow_pilot/isolated_launcher.py", str(self.launch))
        output = self.owned / "outputs"
        output.unlink(missing_ok=True)
        result = subprocess.run(
            ["/bin/bash", "-e", "-o", "pipefail", "-c", script], cwd=self.root,
            env={**self.environment, "GITHUB_OUTPUT": str(output), **environment},
            capture_output=True, text=True, timeout=30)
        values = dict(line.split("=", 1) for line in output.read_text().splitlines()) if output.exists() else {}
        return result, values

    def classify(self, identity, responses=None):
        from scripts.workflow_pilot.tests.test_live_pause import control_routes
        m = self.m
        git(self.root, "checkout", "--detach", identity["classifier_ref"])
        self.environment.update(
            CLASSIFIER_REF=identity["classifier_ref"],
            CLASSIFIER_EXPECTED_SHA=identity["classifier_expected_sha"],
            DISPATCH_PR_NUMBER=identity.get("dispatch_pr_number", ""),
            DISPATCH_BASE_REF=identity.get("dispatch_base_ref", ""),
            VALIDATED_FALLBACK_KIND=identity["fallback_kind"],
            VALIDATED_FALLBACK_SHA=identity["fallback_sha"])
        verified, _ = self.script("event-router", 2)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        routes = {
            m._endpoint("").rstrip("/"): {
                "id": m.REPOSITORY_ID, "full_name": m.REPOSITORY, "default_branch": "master"},
            m._query("pulls", [("state", "open"), ("head", "owner:" + m.HEAD_REF),
                               ("per_page", "100")]): [self.pr],
            m._endpoint(f"pulls/{m.PR_NUMBER}"): self.pr,
            m._endpoint(f"pulls/{self.parent_number}"): self.parent_pr,
            m._endpoint(f"compare/{self.pr['base']['sha']}...{self.head}"): {
                "base_commit": {"sha": self.pr["base"]["sha"]},
                "merge_base_commit": {"sha": git(self.root, "merge-base", self.pr["base"]["sha"], self.head)}},
        }
        routes.update(control_routes(
            self.root, m.REPOSITORY, m.REPOSITORY_ID, (git(self.root, "rev-parse", "master"),)))
        for revision in (self.head, self.base):
            content = reporter.run_git(self.root, "show", revision + ":" + str(reporter.DECISION_RECORD_PATH))
            routes[m._query("contents/" + str(reporter.DECISION_RECORD_PATH), [("ref", revision)])] = {
                "path": str(reporter.DECISION_RECORD_PATH), "type": "file", "encoding": "base64",
                "sha": git(self.root, "rev-parse", revision + ":" + str(reporter.DECISION_RECORD_PATH)),
                "content": base64.b64encode(content).decode()}
        routes.update(responses or {})
        write_json(self.owned / "api.json", routes)
        return self.script("event-router", 3)

    def test_pre_feature_default_executes_integration_base_and_emits_parsed_binding(self):
        identity = self.identity()
        result, values = self.classify(identity)
        self.assertEqual(result.returncode, 0, result.stderr)
        parsed = github._candidate_step({"steps": [{
            "name": values.get("candidate_binding", ""), "status": "completed", "conclusion": "success"}]})
        self.assertEqual(parsed, (self.m.PR_NUMBER, self.head, self.base), (identity, values))
        self.assertEqual(identity["classifier_ref"], self.base)
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), self.base)
        self.assertEqual((values["classification"], values["gate_mode"], values["run_expensive"]),
                         ("full", "review-first", "true"))
        m = self.m
        raw, jobs = m._run(10, 10, mode="full")
        raw.update(event="workflow_dispatch", head_sha=self.head, pull_requests=[])
        jobs = [job for job in jobs if job["name"] != "patch-release"]
        for job in jobs:
            job.update(event="workflow_dispatch", head_sha=self.head)
            if job["name"] == "event-classifier":
                job["steps"] = [{"name": values["candidate_binding"],
                                 "status": "completed", "conclusion": "success"}]
        client = m.ScriptedClient()
        m._add_snapshot(client, [(raw, jobs)])
        client.add("GET", m._endpoint(f"compare/{self.base}...{self.head}"),
                   {"base_commit": {"sha": self.base}, "merge_base_commit": {"sha": self.base}})
        pr = github._parse_pull_request_payload(self.pr, m.REPOSITORY, m.PR_NUMBER)
        _, _, observed = github._parse_run(client, pr, github._workflow_authority(client, pr), raw)
        self.assertEqual((observed.binding, observed.candidate_binding), ("explicit-same", parsed))
        github.require_full_success(observed)

    def test_dispatch_discovery_counts_repository_qualified_candidates(self):
        original = copy.deepcopy(self.query)
        own = copy.deepcopy(original["data"]["repository"]["pullRequests"]["nodes"][0])
        foreign = copy.deepcopy(own)
        foreign["number"] += 1
        foreign["headRepository"]["nameWithOwner"] = "foreign/repository"
        other = copy.deepcopy(own)
        other.update(number=own["number"] + 2, baseRefName="master", baseRefOid=self.default)
        malformed = copy.deepcopy(own)
        malformed["baseRefName"] = True
        for label, nodes, count, next_page, accepted in (
            ("own-only", [own], 1, False, True),
            ("foreign-first", [foreign, own], 2, False, True),
            ("foreign-last", [own, foreign], 2, False, True),
            ("foreign-only", [foreign], 1, False, False),
            ("two-eligible", [own, other], 2, False, False),
            ("two-eligible-reversed", [other, own], 2, False, False),
            ("malformed-eligible", [own, malformed], 2, False, False),
            ("unknown-node", [own, None], 2, False, False),
            ("count-mismatch", [own, foreign], 3, False, False),
            ("incomplete-page", [own, foreign], 2, True, False),
            ("over-response-bound", [own] + [foreign] * 100, 101, False, False),
        ):
            with self.subTest(case=label):
                self.query = copy.deepcopy(original)
                self.query["data"]["repository"]["pullRequests"].update(
                    totalCount=count, nodes=nodes, pageInfo={"hasNextPage": next_page})
                identity = self.identity()
                result, values = self.classify(identity)
                self.assertEqual(result.returncode, 0, result.stderr)
                if accepted:
                    self.assertEqual(identity["classifier_ref"], self.base)
                    self.assertEqual(identity["dispatch_pr_number"], str(self.m.PR_NUMBER))
                    self.assertEqual(
                        github._candidate_step({"steps": [{
                            "name": values["candidate_binding"], "status": "completed",
                            "conclusion": "success",
                        }]}),
                        (self.m.PR_NUMBER, self.head, self.base),
                    )
                else:
                    self.assertEqual(identity["classifier_ref"], "refs/heads/master")
                    self.assertEqual(identity["dispatch_pr_number"], "")
                    self.assertNotIn("candidate_binding", values)

    def test_missing_ambiguous_or_invalid_bootstrap_metadata_remains_unbound(self):
        original = copy.deepcopy(self.query)
        for field, value in (
            ("nodes", []), ("nodes", [None]), ("totalCount", 2), ("hasNextPage", True),
            ("headRefOid", self.default), ("headRefName", "other"), ("state", "CLOSED"),
            ("headRepository", {"nameWithOwner": "foreign/repo"}),
            ("baseRepository", {"nameWithOwner": "foreign/repo"}),
            ("baseRefOid", "HEAD"), ("baseRefName", "bad\nref"), ("baseRefName", "integration\n"),
            ("baseRefName", "x" * 1025), ("number", True),
            ("repository", None), ("errors", [{"message": "unavailable"}]),
        ):
            with self.subTest(field=field):
                self.query = copy.deepcopy(original)
                repository = self.query["data"]["repository"]
                prs = repository["pullRequests"]
                target = (prs if field in {"nodes", "totalCount"} else prs["pageInfo"]
                          if field == "hasNextPage" else self.query["data"]
                          if field == "repository" else self.query if field == "errors"
                          else prs["nodes"][0])
                target[field] = value
                identity = self.identity()
                result, values = self.classify(identity)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(identity["classifier_ref"], "refs/heads/master")
                self.assertNotIn("candidate_binding", values)

    def test_unavailable_oversized_and_foreign_metadata_cannot_select_authority(self):
        for change in ("unavailable", "oversized", "foreign"):
            with self.subTest(change=change):
                if change == "oversized":
                    self.query["padding"] = "x" * github.MAX_API_BYTES
                elif change == "foreign":
                    self.query.pop("padding")
                    self.query["data"]["repository"]["nameWithOwner"] = "foreign/repo"
                identity = self.identity(BOOTSTRAP_UNAVAILABLE="1" if change == "unavailable" else "0")
                self.assertEqual(identity["classifier_ref"], "refs/heads/master")
                self.assertEqual(identity["dispatch_pr_number"], "")

    def test_deployed_root_base_and_exact_checkout_verification(self):
        git(self.root, "update-ref", "refs/heads/master", self.base)
        root_decision = decisions(self.m.PR_NUMBER, ("lifecycle",), "review-first")
        write_json(self.decision_path, root_decision)
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "Actual root decision after base retarget")
        self.head = git(self.root, "rev-parse", "HEAD")
        self.pr["head"]["sha"] = self.head
        self.environment.update(RAW_SHA=self.head, RAW_SHA_JSON=json.dumps(self.head), GITHUB_SHA=self.head)
        self.query["data"]["repository"]["pullRequests"]["nodes"][0]["headRefOid"] = self.head
        self.query["data"]["repository"]["pullRequests"]["nodes"][0]["baseRefName"] = "master"
        self.pr["base"]["ref"] = "master"
        identity = self.identity(DEFAULT_BRANCH="")
        result, values = self.classify(identity)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(values["candidate_binding"], gate.binding_name(self.m.PR_NUMBER, self.head, self.base, "master"))
        wrong, _ = self.script("event-router", 2, CLASSIFIER_EXPECTED_SHA=self.head)
        self.assertNotEqual(wrong.returncode, 0)

    def test_changed_candidate_base_or_ref_after_bootstrap_cannot_bind(self):
        original = copy.deepcopy(self.pr)
        for side, field, value in (
            ("base", "sha", self.default), ("base", "ref", "retargeted"),
            ("head", "sha", self.base), ("head", "ref", "moved"),
            ("head", "repo", {**self.pr["head"]["repo"], "full_name": "foreign/repo"}),
        ):
            with self.subTest(side=side, field=field):
                self.pr = copy.deepcopy(original)
                identity = self.identity()
                self.pr[side][field] = value
                result, values = self.classify(identity)
                self.assertNotEqual(result.returncode, 0, (identity, values))
                self.assertNotIn("candidate_binding", values)

    def test_refresh_ambiguity_or_http_failure_cannot_emit_binding(self):
        endpoint = self.m._query("pulls", [("state", "open"), ("head", "owner:" + self.m.HEAD_REF),
                                          ("per_page", "100")])
        for rows, status in (([], "200"), ([self.pr, self.pr], "200"), ([self.pr], "503")):
            with self.subTest(count=len(rows), status=status):
                self.environment["API_STATUS"] = status
                result, values = self.classify(self.identity(), {endpoint: rows})
                self.assertNotEqual(result.returncode, 0, (result.stderr, values))
                self.assertNotIn("candidate_binding", values)

    def test_old_base_and_plain_deployed_manual_dispatch_keep_unbound_full_route(self):
        for deployed in (False, True):
            with self.subTest(deployed=deployed):
                if deployed:
                    git(self.root, "update-ref", "refs/heads/master", self.base)
                    self.query["data"]["repository"]["pullRequests"]["nodes"] = []
                    self.query["data"]["repository"]["pullRequests"]["totalCount"] = 0
                else:
                    node = self.query["data"]["repository"]["pullRequests"]["nodes"][0]
                    node.update(baseRefOid=self.default, baseRefName="master")
                    self.pr["base"].update(sha=self.default, ref="master")
                result, values = self.classify(self.identity())
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((values["classification"], values["run_expensive"]), ("full", "true"))
                self.assertNotIn("candidate_binding", values)
