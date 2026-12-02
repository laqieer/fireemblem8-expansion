"""Real coordinator-owned checks, without a delegated owner or new result commit."""

import copy
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

from jsonschema import Draft202012Validator

from scripts.workflow_pilot import adaptive_gate as gate, agent_handoff as handoff
from scripts.workflow_pilot import coordinator_observations as observations, raw_diff_check as raw
from scripts.workflow_pilot.tests.test_agent_handoff import (
    GitFixture, SESSION, at_offset, gh_stub_environment, git, native_event, write_json,
)
from scripts.workflow_pilot.tests.test_adaptive_gate import decisions, model_control
from scripts.workflow_pilot.tests.test_coordinator_observations import complete_logical_task, reserve_task, task_event


ROOT = Path(__file__).resolve().parents[3]
CHECKS = {
    "raw": {"contract": "git-diff-check", "evidence_id": "raw-v1", "inputs": []},
    "config": {"contract": "coordinator-check", "evidence_id": "config-v1", "inputs": []},
}
CONFIG_CHECK = """
import json, sys
from pathlib import Path
value = json.loads((Path(sys.argv[1]) / 'docs/value.json').read_text())
if value != {'value': 7}:
    raise SystemExit(7)
print(json.dumps({'protocol_changes': 1}))
"""


def legacy_local(local):
    local = copy.deepcopy(local)
    definitions = local.pop("definition_sets", None)
    if definitions is not None:
        for captured in local["checks"].values():
            captured["definitions"] = copy.deepcopy(definitions[captured.pop("definition_index")])
    return local


class CoordinatorLocalTests(unittest.TestCase):
    def setUp(self):
        self.fixture = GitFixture(assign=False)
        self.addCleanup(self.fixture.close)
        self.head = self.fixture.commit('{"value":7}\n', name="docs/value.json")
        self.state = handoff.new_state("owner/repository", "coordinator-one", {
            "mode": "plan", "observed_at": at_offset(-10), "valid_until": at_offset(300),
            "autostop_enabled": None, "stop_on_disconnect": None,
            "plan": "Bounded test-owned validation; no host settings asserted.",
        })
        self.pr = SimpleNamespace(
            repository=self.state["repository"], repository_id=1, number=191, head_sha=self.head,
            head_ref="agent/test", base_sha=self.fixture.parent, base_ref="master")
        decision = gate.select_mode(decisions(), number=191, head_sha=self.head,
                                    decision_oid="a" * 40, changed_lines=1)
        self.record = gate.begin_candidate(
            self.state, self.pr, self.pr.base_sha, model_control(decision, self.pr), runs=())

    def executor(self, context, head):
        self.assertEqual(head, self.head)
        result = raw.run_process(
            ["/usr/bin/python3", "-I", "-B", "-c", CONFIG_CHECK, context["allowed_worktree"]],
            cwd=ROOT, env=raw.git_environment())
        measurements = dict.fromkeys(handoff.METRICS)
        if result.returncode == 0:
            measurements.update(json.loads(result.stdout), rom_bytes=0, ram_bytes=0)
        return result, measurements

    def complete(self):
        local = gate.register_local_validation(
            self.state, self.record, self.pr, self.fixture.worktree, CHECKS)
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        gate.capture_local_check(self.state, self.record, self.pr, "raw")
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        check = gate.capture_local_check(self.state, self.record, self.pr, "config", self.executor)
        self.assertEqual(check["exit_code"], 0)
        self.assertGreater(check["pid"], 0)
        self.assertGreater(check["peak_rss_bytes"], 0)
        self.assertEqual(check["measurements"]["protocol_changes"], 1)
        self.assertTrue(gate._local_ready(self.state, self.pr, self.record))
        self.assertEqual(self.state["assignments"], [])
        return local

    def test_current_committed_head_can_complete_all_checks_without_owner_or_commit(self):
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        self.complete()
        self.assertEqual(handoff.observe_git({"allowed_worktree": str(self.fixture.worktree)})["head"],
                         self.head)
        self.assertIsNone(self.record["full_run_id"])
        self.assertIsNone(self.record["dispatch_requested_at"])

    def test_successor_preserves_ended_watcher_owners_and_recaptures_local_proof(self):
        self.complete()
        previous_local = copy.deepcopy(self.record["local_validation"])
        ended = self.fixture.waiting_process()
        old_watcher = handoff.reserve_watcher(self.state, "old-ended", 91, 1, self.head, ended.pid)
        ended.stdin.write(b"done\n")
        ended.stdin.flush()
        os.waitid(os.P_PID, ended.pid, os.WEXITED | os.WNOWAIT)
        handoff.finish_watcher(self.state, old_watcher["id"])
        ended.wait()
        self.assertIsNone(old_watcher["exit_code"])
        old_watcher["run"] = {
            "repository": self.state["repository"], "run_id": 91, "attempt": 1,
            "head_sha": self.head, "workflow_id": 17, "status": "in_progress",
            "conclusion": None, "observed_at": observations.utc_now(),
        }
        live = self.fixture.waiting_process()
        handoff.reserve_watcher(self.state, "old-live", 92, 1, self.head, live.pid)
        path = self.fixture.home / "restart-state.json"
        path.write_bytes(observations.json_bytes(self.state))
        original_bytes = path.read_bytes()
        with self.assertRaisesRegex(handoff.HandoffDataError, "coordinator"):
            with observations.locked_state(path) as current:
                current["coordinator_id"] = "coordinator-successor"
                handoff.validate_state(current)
        self.assertEqual(path.read_bytes(), original_bytes)

        live.stdin.write(b"done\n")
        live.stdin.flush()
        os.waitid(os.P_PID, live.pid, os.WEXITED | os.WNOWAIT)
        handoff.finish_watcher(self.state, "old-live")
        live.wait()
        old_history = copy.deepcopy(self.state["watchers"])
        path.write_bytes(observations.json_bytes(self.state))
        with observations.locked_state(path) as current:
            current["coordinator_id"] = "coordinator-successor"
            handoff.validate_state(current)
        current = observations.load_json(path)
        handoff.validate_state(current)
        validator = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        self.assertTrue(validator.is_valid(current))
        self.assertEqual(current["watchers"], old_history)
        self.assertEqual(current["candidates"][0]["local_validation"], previous_local)
        self.assertFalse(gate._local_ready(current, self.pr, current["candidates"][0]))

        malformed = copy.deepcopy(current)
        malformed["watchers"][0]["coordinator_id"] = ""
        self.assertFalse(validator.is_valid(malformed))
        with self.assertRaises(handoff.HandoffDataError):
            handoff.validate_state(malformed)
        successor = self.fixture.waiting_process()
        with observations.locked_state(path) as current:
            candidate = current["candidates"][0]
            gate.register_local_validation(current, candidate, self.pr, self.fixture.worktree, CHECKS)
            gate.capture_local_check(current, candidate, self.pr, "raw")
            gate.capture_local_check(current, candidate, self.pr, "config", self.executor)
            self.assertTrue(gate._local_ready(current, self.pr, candidate))
            handoff.reserve_watcher(current, "new-live", 93, 1, self.head, successor.pid)
            with self.assertRaisesRegex(handoff.HandoffDataError, "previous watcher"):
                handoff.reserve_watcher(current, "new-duplicate", 93, 1, self.head,
                                        self.fixture.waiting_process().pid)
            with self.assertRaisesRegex(handoff.HandoffDataError, "process reused"):
                handoff.reserve_watcher(current, "new-alias", 94, 1, self.head, successor.pid)
            handoff.validate_state(current)
        current = observations.load_json(path)
        handoff.validate_state(current)
        self.assertTrue(validator.is_valid(current))
        self.assertEqual(current["watchers"][:-1], old_history)
        self.assertEqual(current["watchers"][-1]["coordinator_id"], "coordinator-successor")
        self.assertTrue(gate._local_ready(current, self.pr, current["candidates"][0]))

    def test_locked_state_preserves_local_proof_beyond_previous_node_limit(self):
        self.complete()
        actual = copy.deepcopy(self.record)
        seed = copy.deepcopy(actual)
        local = seed["local_validation"]
        # This fixture constructs legacy inline snapshots, not compact references.
        local.pop("definition_sets", None)
        definitions = {
            "raw": CHECKS["raw"],
            **{f"case-{index}": {**CHECKS["config"], "evidence_id": f"case-{index}"}
               for index in range(12)},
        }
        captures = {}
        for check_id, definition in definitions.items():
            observation = copy.deepcopy(
                local["checks"]["raw" if check_id == "raw" else "config"]["observation"])
            observation.update(id=check_id, evidence_id=definition["evidence_id"])
            captures[check_id] = {"definitions": copy.deepcopy(definitions), "observation": observation}
        local.update(required_checks=copy.deepcopy(definitions), checks=captures)
        state = copy.deepcopy(self.state)
        state["candidates"] = []

        def append_candidate(source, number):
            candidate = copy.deepcopy(source)
            candidate["pr_number"] = candidate["local_validation"]["pr_number"] = number
            state["candidates"].append(candidate)
            return candidate

        number = 200
        with mock.patch.object(observations, "MAX_NODES", 32768):
            while True:
                append_candidate(seed, number)
                try:
                    observations.json_bytes(state)
                except ValueError:
                    state["candidates"].pop()
                    break
                number += 1
            while True:
                append_candidate(actual, number)
                try:
                    observations.json_bytes(state)
                except ValueError:
                    state["candidates"].pop()
                    break
                number += 1
            handoff.validate_state(state)
            path = self.fixture.home / "capacity.json"
            before = observations.json_bytes(state)
            path.write_bytes(before)
            with self.assertRaisesRegex(ValueError, "node limit"):
                with observations.locked_state(path) as current:
                    current["candidates"].append(actual)
            self.assertEqual(path.read_bytes(), before)

        with observations.locked_state(path) as current:
            candidate = copy.deepcopy(actual)
            del candidate["local_validation"]
            current["candidates"].append(candidate)
            gate.register_local_validation(current, candidate, self.pr, self.fixture.worktree, CHECKS)
            gate.capture_local_check(current, candidate, self.pr, "raw")
            gate.capture_local_check(current, candidate, self.pr, "config", self.executor)
            handoff.validate_state(current)
        restored = observations.load_json(path)
        self.assertEqual(restored["candidates"][:-1], state["candidates"])
        restored_record = gate.find_candidate(restored, gate.candidate_identity(actual))
        self.assertTrue(gate._local_ready(restored, self.pr, restored_record))
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "node limit"):
            with observations.locked_state(path) as current:
                current["overflow"] = [None] * 65536
        self.assertEqual(path.read_bytes(), before)
        boundary = [None] * 65535
        self.assertEqual(observations.parse_bytes(observations.json_bytes(boundary)), boundary)
        with self.assertRaisesRegex(ValueError, "node limit"):
            observations.parse_bytes(json.dumps(boundary + [None]).encode())
    def test_accepted_logical_handoff_uses_released_validation_worktree(self):
        f = GitFixture(assign=False)
        self.addCleanup(f.close)
        result = complete_logical_task(f)
        pr = SimpleNamespace(
            repository=f.state["repository"], repository_id=1, number=191,
            head_sha=result["result_sha"], head_ref=f.assignment["expected_branch"],
            base_sha=f.parent, base_ref="master")
        decision = gate.select_mode(decisions(), number=pr.number, head_sha=pr.head_sha,
                                    decision_oid="a" * 40, changed_lines=1)
        record = gate.begin_candidate(f.state, pr, pr.base_sha, model_control(decision, pr), runs=())
        validation_worktree = f.home / "validation"
        fake_bin = Path(gh_stub_environment(
            f.home, {"name": pr.head_ref, "commit": {"sha": pr.head_sha}},
        )["PATH"].split(os.pathsep)[0])
        with mock.patch.dict(os.environ, {"PATH": str(fake_bin) + os.pathsep + os.environ["PATH"]}):
            handoff.release_logical_worktree(f.state, f.assignment["id"], f.repository, validation_worktree)
            verdict = handoff.validate_handoff(f.state, result, worktree=validation_worktree)
        self.assertTrue(verdict["handoff_ready"], verdict)
        self.assertFalse(f.worktree.exists())
        self.assertTrue(gate._local_ready(f.state, pr, record))
        tracked = validation_worktree / "docs/change.txt"
        original = tracked.read_bytes()
        tracked.write_bytes(b"modified after validation\n")
        self.assertFalse(gate._local_ready(f.state, pr, record))
        tracked.write_bytes(original)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        temporarily_missing = f.home / "validation-missing"
        validation_worktree.rename(temporarily_missing)
        try:
            self.assertFalse(gate._local_ready(f.state, pr, record))
        finally:
            temporarily_missing.rename(validation_worktree)

        log = Path(f.entry["cursors"][0]["path"])
        f.append(log, task_event("assistant.turn_start", "unrelated-turn", owner="other-owner",
                                 parentToolCallId="other-call", interactionId="other-interaction"))
        self.assertFalse(gate._local_ready(f.state, pr, record))
        handoff.observe_cli(f.entry, log)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        log.rename(f.home / "missing-log")
        try:
            self.assertFalse(gate._local_ready(f.state, pr, record))
        finally:
            (f.home / "missing-log").rename(log)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        original_log = log.read_bytes()
        log.write_bytes(original_log[:-1])
        self.assertFalse(gate._local_ready(f.state, pr, record))
        log.write_bytes(original_log)
        log.rename(f.home / "original-log")
        try:
            log.write_bytes(original_log)
            self.assertFalse(gate._local_ready(f.state, pr, record))
        finally:
            log.unlink()
            (f.home / "original-log").rename(log)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        with log.open("ab") as output:
            output.write(b'{"id":')
        self.assertFalse(gate._local_ready(f.state, pr, record))
        with log.open("r+b") as output:
            output.truncate(f.entry["cursors"][0]["offset"])
        self.assertTrue(gate._local_ready(f.state, pr, record))

        coordinator = f.home / "coordinator"
        git(f.repository, "worktree", "add", str(coordinator), f.assignment["expected_branch"])
        gate.register_local_validation(f.state, record, pr, coordinator, CHECKS)
        gate.capture_local_check(f.state, record, pr, "raw")

        def executor(context, head):
            check = raw.run_process(
                ["/usr/bin/python3", "-I", "-c",
                 "from pathlib import Path; assert Path('docs/change.txt').read_text() == 'change\\n'"],
                cwd=Path(context["allowed_worktree"]), env=raw.git_environment())
            measurements = dict.fromkeys(handoff.METRICS, 0)
            return check, measurements

        gate.capture_local_check(f.state, record, pr, "config", executor)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        tracked.write_bytes(b"modified after coordinator validation\n")
        self.assertFalse(gate._local_ready(f.state, pr, record))
        self.assertFalse(gate.coordinator_local_ready(f.state, record, pr))
        tracked.write_bytes(original)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        git(validation_worktree, "checkout", "--detach", f.parent)
        self.assertFalse(gate._local_ready(f.state, pr, record))
        git(validation_worktree, "checkout", "--detach", result["result_sha"])
        self.assertTrue(gate._local_ready(f.state, pr, record))
        validation_worktree.rename(temporarily_missing)
        try:
            self.assertFalse(gate._local_ready(f.state, pr, record))
        finally:
            temporarily_missing.rename(validation_worktree)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        replacement = f.home / "replacement-validation"
        git(f.repository, "worktree", "add", "--detach", str(replacement), result["result_sha"])
        validation_worktree.rename(temporarily_missing)
        replacement.rename(validation_worktree)
        try:
            current = handoff.observe_git({"allowed_worktree": str(validation_worktree)})
            self.assertEqual(current["head"], result["result_sha"])
            self.assertFalse(current["dirty_paths"])
            self.assertNotEqual(current["identity"], f.entry["worktree_release"]["validation_identity"])
            self.assertFalse(gate._local_ready(f.state, pr, record))
        finally:
            validation_worktree.rename(replacement)
            temporarily_missing.rename(validation_worktree)
        self.assertTrue(gate._local_ready(f.state, pr, record))
        f.append(log, task_event("assistant.turn_start", "late-owner", owner=f.assignment["owner_id"],
                                 parentToolCallId=f.assignment["dispatch_id"],
                                 interactionId="interaction-one"))
        self.assertFalse(gate._local_ready(f.state, pr, record))
        with self.assertRaisesRegex(handoff.HandoffDataError, "closed native owner"):
            handoff.observe_cli(f.entry, log)

    def test_review_successor_cannot_hide_unread_predecessor_activity(self):
        f = GitFixture(assign=False)
        self.addCleanup(f.close)
        first_result = complete_logical_task(f)
        first_entry = f.entry
        log = Path(first_entry["cursors"][0]["path"])
        validation = f.home / "validation"
        environment = gh_stub_environment(
            f.home, {"name": f.assignment["expected_branch"],
                     "commit": {"sha": first_result["result_sha"]}},
        )
        with mock.patch.dict(os.environ, {"PATH": environment["PATH"]}):
            handoff.release_logical_worktree(f.state, f.assignment["id"], f.repository, validation)
            self.assertTrue(handoff.validate_handoff(
                f.state, first_result, worktree=validation)["handoff_ready"])

        successor_worktree = f.home / "successor"
        git(f.repository, "worktree", "add", str(successor_worktree), f.assignment["expected_branch"])
        successor = copy.deepcopy(f.assignment)
        del successor["native"]
        successor.update(id="review-two", owner_id="review-owner", session_id="review-session",
                         dispatch_id="review-dispatch", kind="review", predecessor_id=f.assignment["id"],
                         assigned_parent_sha=first_result["result_sha"], allowed_worktree=str(successor_worktree))
        f.entry = handoff.assign(f.state, successor)
        f.assignment, f.worktree, f.parent = successor, successor_worktree, first_result["result_sha"]
        f.parent_log, f.owner_log = f.home / "successor-parent.jsonl", f.home / "successor-owner.jsonl"
        with mock.patch("scripts.workflow_pilot.tests.test_agent_handoff.SESSION", successor["session_id"]):
            result = f.complete(content="successor change\n")
        verdict = f.validate(result)
        self.assertTrue(verdict["handoff_ready"], verdict)
        pr = SimpleNamespace(
            repository=f.state["repository"], repository_id=1, number=191,
            head_sha=result["result_sha"], head_ref=successor["expected_branch"],
            base_sha=first_result["assigned_parent_sha"], base_ref="master")
        decision = gate.select_mode(decisions(), number=pr.number, head_sha=pr.head_sha,
                                    decision_oid="a" * 40, changed_lines=1)
        record = gate.begin_candidate(f.state, pr, pr.base_sha, model_control(decision, pr), runs=())
        self.assertTrue(gate._local_ready(f.state, pr, record))
        (validation / "docs/change.txt").write_text("modified predecessor after successor\n")
        self.assertTrue(gate._local_ready(f.state, pr, record))
        f.append(log, task_event("assistant.turn_start", "late-predecessor", owner="owner-one",
                                 parentToolCallId="call-one", interactionId="interaction-one"))
        self.assertFalse(gate._local_ready(f.state, pr, record))
        with self.assertRaisesRegex(handoff.HandoffDataError, "closed native owner"):
            handoff.observe_cli(first_entry, log)

    def test_successor_preserves_predecessor_verdict_on_revalidation(self):
        f = GitFixture(assign=False)
        self.addCleanup(f.close)
        first_result = complete_logical_task(f)
        first_entry = f.entry
        validation = f.home / "validation"
        environment = gh_stub_environment(
            f.home, {"name": f.assignment["expected_branch"],
                     "commit": {"sha": first_result["result_sha"]}},
        )
        with mock.patch.dict(os.environ, {"PATH": environment["PATH"]}):
            handoff.release_logical_worktree(f.state, f.assignment["id"], f.repository, validation)
            self.assertTrue(handoff.validate_handoff(
                f.state, first_result, worktree=validation)["handoff_ready"])
        accepted = copy.deepcopy(first_entry["validation"])
        successor_worktree = f.home / "successor"
        git(f.repository, "worktree", "add", str(successor_worktree), f.assignment["expected_branch"])
        successor = copy.deepcopy(f.assignment)
        del successor["native"]
        successor.update(id="review-two", owner_id="review-owner", session_id="review-session",
                         dispatch_id="review-dispatch", kind="review", predecessor_id=f.assignment["id"],
                         assigned_parent_sha=first_result["result_sha"], allowed_worktree=str(successor_worktree))
        f.entry = handoff.assign(f.state, successor)
        f.assignment, f.worktree, f.parent = successor, successor_worktree, first_result["result_sha"]
        f.parent_log, f.owner_log = f.home / "successor-parent.jsonl", f.home / "successor-owner.jsonl"

        def reject_predecessor():
            before = copy.deepcopy(f.state)
            with self.assertRaisesRegex(handoff.HandoffDataError, "successor"):
                handoff.validate_handoff(f.state, first_result, worktree=validation)
            self.assertEqual(f.state, before)
            self.assertEqual(first_entry["validation"], accepted)
            handoff.validate_state(f.state)

        reject_predecessor()
        with mock.patch("scripts.workflow_pilot.tests.test_agent_handoff.SESSION", successor["session_id"]):
            result = f.complete(content="successor change\n")
        self.assertTrue(f.validate(result)["handoff_ready"])
        missing = f.home / "missing-validation"
        validation.rename(missing)
        try:
            reject_predecessor()
        finally:
            missing.rename(validation)
        (validation / "docs/change.txt").write_text("modified retired predecessor\n")
        reject_predecessor()

        state_path, result_path = f.home / "state.json", f.home / "result.json"
        write_json(state_path, f.state)
        write_json(result_path, first_result)
        before = state_path.read_bytes()
        cli = raw.run_process(
            [sys.executable, "-I", str(ROOT / "scripts/workflow_pilot/isolated_launcher.py"),
             "agent-handoff", "validate", "--state", str(state_path),
             "--result", str(result_path), "--worktree", str(validation)],
            cwd=ROOT, env=environment,
        )
        self.assertEqual(cli.returncode, 2, cli.stderr.decode())
        self.assertIn(b"successor", cli.stderr)
        self.assertEqual(state_path.read_bytes(), before)
        self.assertTrue(f.validate(result)["handoff_ready"])
        (successor_worktree / "docs/change.txt").write_text("dirty current candidate\n")
        self.assertFalse(f.validate(result, run_checks=False)["handoff_ready"])

        other_worktree = f.home / "other"
        git(f.repository, "worktree", "add", "-b", "agent/other", str(other_worktree),
            first_result["assigned_parent_sha"])
        other = copy.deepcopy(successor)
        other.update(id="other-one", issue=179, pull_request=None, owner_id="other-owner",
                     session_id="other-session", dispatch_id="other-dispatch", kind="initial",
                     predecessor_id=None, assigned_parent_sha=first_result["assigned_parent_sha"],
                     expected_branch="agent/other", allowed_worktree=str(other_worktree))
        f.entry = handoff.assign(f.state, other)
        f.assignment, f.worktree, f.parent = other, other_worktree, other["assigned_parent_sha"]
        f.parent_log, f.owner_log = f.home / "other-parent.jsonl", f.home / "other-owner.jsonl"
        with mock.patch("scripts.workflow_pilot.tests.test_agent_handoff.SESSION", other["session_id"]):
            other_result = f.complete(content="independent change\n")
        self.assertTrue(f.validate(other_result)["handoff_ready"])
        self.assertEqual(first_entry["validation"], accepted)

    def test_delayed_process_completion_cannot_attribute_successor_head(self):
        for success in (True, False):
            with self.subTest(success=success):
                f = GitFixture(assign=False)
                self.addCleanup(f.close)
                log, root, prompt = reserve_task(f)
                f.append(log,
                         task_event("tool.execution_start", "dispatch", toolName="task", toolCallId="call-one",
                                    arguments={"prompt": prompt}),
                         task_event("subagent.started", "started", owner="owner-one", toolCallId="call-one",
                                    interactionId="interaction-one"))
                handoff.observe_cli(f.entry, log)
                process = f.waiting_process()
                handoff.bind_process(f.entry, process.pid)
                f.append(log,
                         task_event("user.message", "receipt", owner="owner-one", content=prompt,
                                    source=f"agent-{root}", interactionId="interaction-one",
                                    parentAgentTaskId="receipt-task"),
                         task_event("tool.execution_start", "progress", owner="owner-one", toolName="bash",
                                    toolCallId="edit", ownerNativeSessionId=SESSION))
                handoff.observe_cli(f.entry, log)
                revision = f.commit()
                result = {"schema_version": 3, "assignment_id": f.assignment["id"],
                          "assigned_parent_sha": f.parent, "result_sha": revision,
                          "evidence_refs": ["raw-evidence"]}
                f.append(log, task_event("assistant.message", "delivery", owner="owner-one",
                                         interactionId="interaction-one",
                                         content=json.dumps({"handoff_result": result})))
                handoff.observe_cli(f.entry, log)
                handoff.capture_check(f.entry, "raw", revision)
                f.finish_owner(process)
                late_completion = native_event("tool.execution_complete", "task-terminal",
                                               toolCallId="call-one", success=success)
                verdict = handoff.validate_handoff(f.state, result, worktree=f.worktree, run_checks=False)
                self.assertTrue(verdict["handoff_ready"], verdict)
                self.assertLess(handoff.timestamp(late_completion["timestamp"]),
                                handoff.timestamp(verdict["observed_at"]))
                first_entry, first_parent, closed_at = f.entry, f.parent, f.entry["closed_at"]

                successor = copy.deepcopy(f.assignment)
                del successor["native"]
                successor.update(id="review-two", owner_id="review-owner", session_id="review-session",
                                 dispatch_id="review-dispatch", kind="review", predecessor_id=f.assignment["id"],
                                 assigned_parent_sha=revision)
                f.entry = handoff.assign(f.state, successor)
                f.assignment, f.parent = successor, revision
                f.parent_log, f.owner_log = f.home / "successor-parent.jsonl", f.home / "successor-owner.jsonl"
                with mock.patch("scripts.workflow_pilot.tests.test_agent_handoff.SESSION", successor["session_id"]):
                    successor_result = f.complete(content="successor change\n")
                verdict = f.validate(successor_result)
                self.assertTrue(verdict["handoff_ready"], verdict)
                pr = SimpleNamespace(
                    repository=f.state["repository"], repository_id=1, number=191,
                    head_sha=successor_result["result_sha"], head_ref=successor["expected_branch"],
                    base_sha=first_parent, base_ref="master")
                decision = gate.select_mode(decisions(), number=pr.number, head_sha=pr.head_sha,
                                            decision_oid="a" * 40, changed_lines=1)
                record = gate.begin_candidate(f.state, pr, pr.base_sha, model_control(decision, pr), runs=())
                self.assertTrue(gate._local_ready(f.state, pr, record))
                f.append(log, late_completion)
                self.assertFalse(gate._local_ready(f.state, pr, record))
                state_path = f.home / "coordinator.json"
                state_path.write_bytes(observations.json_bytes(f.state))
                with observations.locked_state(state_path) as persisted:
                    handoff.observe_cli(handoff.find_entry(persisted, first_entry["assignment"]["id"]), log)
                    handoff.validate_state(persisted)
                persisted = observations.load_json(state_path)
                first_entry = handoff.find_entry(persisted, first_entry["assignment"]["id"])
                record = persisted["candidates"][0]
                handoff.validate_state(persisted)
                validator = Draft202012Validator(json.loads(
                    (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
                self.assertTrue(validator.is_valid(persisted))
                self.assertEqual(first_entry["closed_at"], closed_at)
                self.assertEqual(first_entry["terminal_task"]["success"], success)
                self.assertNotIn("head_sha", first_entry["terminal_task"])
                self.assertEqual(gate._local_ready(persisted, pr, record), success)
                if not success:
                    summary = handoff.summarize_handoffs(persisted)
                    self.assertEqual(summary["rejected"], 1)
                    self.assertIn("owner-task-failed", summary["rejection_codes"])
                handoff.observe_cli(first_entry, log)
                self.assertEqual(gate._local_ready(persisted, pr, record), success)

    def test_raw_only_and_candidate_success_or_commands_are_not_registration(self):
        for definitions in (
            {"raw": CHECKS["raw"]},
            {**CHECKS, "config": {**CHECKS["config"], "program": "passed"}},
            {**CHECKS, "config": {**CHECKS["config"], "inputs": ["candidate.py"]}},
        ):
            with self.subTest(definitions=definitions), self.assertRaises(ValueError):
                gate.register_local_validation(
                    self.state, self.record, self.pr, self.fixture.worktree, definitions)
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))

    def test_missing_failed_incomplete_and_changed_definitions_never_reuse_success(self):
        local = self.complete()
        good = copy.deepcopy(local)
        mutations = [
            lambda value: value["checks"].pop("config"),
            lambda value: value["checks"]["config"]["observation"].update(exit_code=7),
            lambda value: value["checks"]["config"]["observation"].update(completed_at=None, exit_code=None),
            lambda value: value["checks"]["config"]["observation"].update(pid=None),
            lambda value: value["checks"]["config"]["observation"].update(peak_rss_bytes=None),
            lambda value: value["checks"]["config"]["observation"].update(result_sha="b" * 40),
            lambda value: value["required_checks"]["config"].update(evidence_id="config-v2"),
            lambda value: value["required_checks"].update(extra={**CHECKS["config"], "evidence_id": "extra"}),
        ]
        for change in mutations:
            self.record["local_validation"] = copy.deepcopy(good)
            change(self.record["local_validation"])
            self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        self.record["local_validation"] = good
        missing = gate.capture_local_check(
            self.state, self.record, self.pr, "config", lambda *_: ({"passed": True}, {}))
        self.assertIsNone(missing["exit_code"])
        self.assertIn("unavailable", missing["detail"])
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        gate.register_local_validation(self.state, self.record, self.pr, self.fixture.worktree, CHECKS)
        self.assertEqual(self.record["local_validation"]["checks"], {})

    def test_worktree_base_identity_and_availability_are_reobserved(self):
        local = self.complete()
        good = copy.deepcopy(local)
        for field, value in (("head_sha", "b" * 40), ("base_sha", "b" * 40),
                             ("base_ref", "other"), ("coordinator_id", "other"),
                             ("worktree", str(self.fixture.repository))):
            self.record["local_validation"] = copy.deepcopy(good)
            self.record["local_validation"][field] = value
            self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        self.record["local_validation"] = copy.deepcopy(good)
        self.record["local_validation"]["git_identity"]["inode"] += 1
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        self.record["local_validation"] = copy.deepcopy(good)
        changed_base = SimpleNamespace(**{**vars(self.pr), "base_sha": self.head})
        self.assertFalse(gate._local_ready(self.state, changed_base, self.record))
        path = self.fixture.worktree / "docs/value.json"
        path.write_text('{"value":8}\n')
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        path.write_text('{"value":7}\n')
        self.record["local_validation"]["clock"]["boot_id"] = "changed-boot"
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        self.record["local_validation"] = copy.deepcopy(good)
        self.state["availability"]["valid_until"] = at_offset(-1)
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        with self.assertRaises(ValueError):
            gate.capture_local_check(self.state, self.record, self.pr, "config", self.executor)

    def test_real_failed_native_capture_replaces_prior_success(self):
        self.complete()

        def failed(context, head):
            result = raw.run_process(
                ["/usr/bin/python3", "-I", "-B", "-c", "raise SystemExit(7)"],
                cwd=ROOT, env=raw.git_environment())
            return result, dict.fromkeys(handoff.METRICS)

        check = gate.capture_local_check(self.state, self.record, self.pr, "config", failed)
        self.assertEqual(check["exit_code"], 7)
        self.assertGreater(check["pid"], 0)
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))

    def test_applicable_incomplete_delegation_cannot_be_hidden(self):
        self.complete()
        assignment = copy.deepcopy(self.fixture.assignment)
        assignment["assigned_parent_sha"] = self.head
        entry = handoff.assign(self.state, assignment)
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        with self.assertRaises(ValueError):
            gate.register_local_validation(self.state, self.record, self.pr, self.fixture.worktree, CHECKS)
        entry["closed_at"] = observations.utc_now()
        with self.assertRaisesRegex(handoff.HandoffDataError, "logical ownership release is unavailable"):
            gate._local_ready(self.state, self.pr, self.record)
        with self.assertRaises(ValueError):
            gate.register_local_validation(self.state, self.record, self.pr, self.fixture.worktree, CHECKS)

    def test_capture_detects_real_worktree_mutation_and_loses_prior_success(self):
        self.complete()

        def changing(context, head):
            result, measurements = self.executor(context, head)
            (self.fixture.worktree / "docs/value.json").write_text('{"value":8}\n')
            return result, measurements

        check = gate.capture_local_check(self.state, self.record, self.pr, "config", changing)
        self.assertIsNone(check["exit_code"])
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))
        (self.fixture.worktree / "docs/value.json").write_text('{"value":7}\n')
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))

    def test_registry_change_during_real_capture_invalidates_the_observation(self):
        self.complete()

        def changed(context, head):
            result = self.executor(context, head)
            self.record["local_validation"]["required_checks"]["config"]["evidence_id"] = "config-v2"
            return result

        check = gate.capture_local_check(self.state, self.record, self.pr, "config", changed)
        self.assertIsNone(check["exit_code"])
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))

    def test_removing_a_criterion_and_its_result_cannot_shrink_registered_coverage(self):
        definitions = {**CHECKS, "second": {**CHECKS["config"], "evidence_id": "second-v1"}}
        local = gate.register_local_validation(
            self.state, self.record, self.pr, self.fixture.worktree, definitions)
        for check_id in definitions:
            gate.capture_local_check(self.state, self.record, self.pr, check_id,
                                     self.executor if check_id != "raw" else None)
        self.assertTrue(gate._local_ready(self.state, self.pr, self.record))
        del local["required_checks"]["second"]
        del local["checks"]["second"]
        self.assertFalse(gate._local_ready(self.state, self.pr, self.record))

    def test_locked_migration_preserves_complete_stale_and_incomplete_captures(self):
        definitions = {
            **CHECKS,
            "second": {**CHECKS["config"], "evidence_id": "second"},
            "third": {**CHECKS["config"], "evidence_id": "third"},
        }
        gate.register_local_validation(self.state, self.record, self.pr, self.fixture.worktree, definitions)
        for check_id in definitions:
            gate.capture_local_check(self.state, self.record, self.pr, check_id,
                                     self.executor if check_id != "raw" else None)
        self.assertTrue(gate._local_ready(self.state, self.pr, self.record))
        original = copy.deepcopy(self.state)
        original["candidates"][0]["local_validation"] = legacy_local(
            original["candidates"][0]["local_validation"])
        path = self.fixture.home / "coordinator.json"

        for condition in ("current", "stale", "failed", "unfinished"):
            with self.subTest(condition=condition):
                old = copy.deepcopy(original)
                local = old["candidates"][0]["local_validation"]
                if condition == "stale":
                    local["checks"]["raw"]["definitions"]["config"]["evidence_id"] = "old-config"
                elif condition == "failed":
                    local["checks"]["config"]["observation"]["exit_code"] = 7
                elif condition == "unfinished":
                    local["checks"]["config"]["observation"].update(completed_at=None, exit_code=None)
                self.assertEqual(gate._local_ready(old, self.pr, old["candidates"][0]),
                                 condition == "current")
                self.assertTrue(Draft202012Validator(json.loads(
                    (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()
                )).is_valid(old))
                path.write_bytes(observations.json_bytes(old))
                result = subprocess.run(
                    [sys.executable, "-I", str(ROOT / "scripts/workflow_pilot/isolated_launcher.py"),
                     "agent-handoff", "compact", "--state", str(path)],
                    cwd=ROOT, env=raw.git_environment(), capture_output=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                loaded = observations.load_json(path)
                handoff.validate_state(loaded)
                self.assertTrue(Draft202012Validator(json.loads(
                    (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()
                )).is_valid(loaded))
                compact = loaded["candidates"][0]["local_validation"]
                self.assertEqual(len(compact["definition_sets"]), 2 if condition == "stale" else 1)
                self.assertEqual(legacy_local(compact), local)
                self.assertEqual(gate._local_ready(loaded, self.pr, loaded["candidates"][0]),
                                 condition == "current")
                expanded = copy.deepcopy(loaded)
                expanded["candidates"][0]["local_validation"] = legacy_local(compact)
                expanded["clock"]["at"] = old["clock"]["at"]
                self.assertEqual(expanded, old)
                if condition == "stale":
                    gate.capture_local_check(loaded, loaded["candidates"][0], self.pr, "raw")
                    self.assertTrue(gate._local_ready(loaded, self.pr, loaded["candidates"][0]))
                    self.assertEqual(len(compact["definition_sets"]), 1)

    def test_legacy_capture_compacts_only_when_repeated_sets_save_space(self):
        self.complete()
        local = legacy_local(self.record["local_validation"])
        del local["checks"]["config"]
        self.record["local_validation"] = local
        handoff.compact_state(self.state)
        self.assertNotIn("definition_sets", local)
        gate.capture_local_check(self.state, self.record, self.pr, "config", self.executor)
        self.assertIn("definition_sets", local)
        self.assertTrue(gate._local_ready(self.state, self.pr, self.record))

    def test_in_memory_compaction_keeps_current_candidate_and_registration_references(self):
        local = self.complete()
        handoff.compact_state(self.state)
        self.assertIs(self.state["candidates"][0], self.record)
        self.assertIs(self.record["local_validation"], local)
        gate.capture_local_check(self.state, self.record, self.pr, "config", self.executor)
        self.assertTrue(gate._local_ready(self.state, self.pr, self.state["candidates"][0]))

    def test_snapshot_compaction_recovers_a_real_locked_node_budget_failure(self):
        self.complete()
        seed = copy.deepcopy(self.record)
        local = legacy_local(seed["local_validation"])
        definitions = {
            "raw": CHECKS["raw"],
            **{f"case-{index}": {**CHECKS["config"], "evidence_id": f"case-{index}"}
               for index in range(12)},
        }
        captures = {}
        for check_id, definition in definitions.items():
            observation = copy.deepcopy(local["checks"]["raw" if check_id == "raw" else "config"]["observation"])
            observation.update(id=check_id, evidence_id=definition["evidence_id"])
            captures[check_id] = {"definitions": copy.deepcopy(definitions), "observation": observation}
        local.update(required_checks=copy.deepcopy(definitions), checks=captures)
        seed["local_validation"] = local
        state = copy.deepcopy(self.state)
        state["candidates"] = []

        for number in range(200, 300):
            candidate = copy.deepcopy(seed)
            candidate["pr_number"] = candidate["local_validation"]["pr_number"] = number
            state["candidates"].append(candidate)
            try:
                observations.json_bytes(state)
            except ValueError as error:
                self.assertIn("node limit", str(error))
                overflow = state["candidates"].pop()
                break
        else:
            self.fail("fixture did not reach the existing node bound")

        handoff.validate_state(state)
        path = self.fixture.home / "budget.json"
        before = observations.json_bytes(state)
        path.write_bytes(before)
        with self.assertRaisesRegex(ValueError, "node limit"):
            with observations.locked_state(path) as current:
                current["candidates"].append(overflow)
        self.assertEqual(path.read_bytes(), before)

        with observations.locked_state(path) as current:
            handoff.compact_state(current)
        compacted = observations.load_json(path)
        handoff.validate_state(compacted)
        self.assertLess(len(path.read_bytes()), len(before))
        with observations.locked_state(path) as current:
            current["candidates"].append(overflow)
            handoff.validate_state(current)
        self.assertEqual(len(observations.load_json(path)["candidates"]), len(state["candidates"]) + 1)

    def test_compaction_skips_growing_records_at_the_node_boundary(self):
        self.complete()
        legacy = legacy_local(self.record["local_validation"])
        state = copy.deepcopy(self.state)
        state["candidates"] = []
        for number in range(200, 217):
            candidate = copy.deepcopy(self.record)
            candidate["pr_number"] = number
            local = copy.deepcopy(legacy)
            local["pr_number"] = number
            if number != 216:
                del local["checks"]["config"]
            candidate["local_validation"] = local
            state["candidates"].append(candidate)

        def count_nodes(value):
            if isinstance(value, dict):
                return 1 + sum(count_nodes(key) + count_nodes(child) for key, child in value.items())
            if isinstance(value, list):
                return 1 + sum(count_nodes(child) for child in value)
            return 1

        handoff.validate_state(state)
        original = copy.deepcopy(state)
        path = self.fixture.home / "selective-compaction.json"
        with mock.patch.object(observations, "MAX_NODES", count_nodes(state)):
            path.write_bytes(observations.json_bytes(state))
            with observations.locked_state(path) as current:
                result = handoff.compact_state(current)
            reloaded = observations.load_json(path)
            handoff.validate_state(reloaded)
        self.assertEqual(result["compacted_candidates"], 1)
        for before, after in zip(original["candidates"][:-1], reloaded["candidates"][:-1]):
            self.assertEqual(after, before)
            self.assertNotIn("definition_sets", after["local_validation"])
        final = reloaded["candidates"][-1]["local_validation"]
        self.assertIn("definition_sets", final)
        self.assertEqual(legacy_local(final), original["candidates"][-1]["local_validation"])
        self.assertLess(count_nodes(reloaded), count_nodes(original))

    def test_compacting_reloaded_snapshots_never_grows_a_byte_limited_state(self):
        local = self.complete()
        raw_observation = local["checks"]["raw"]["observation"]
        semantic_observation = local["checks"]["config"]["observation"]
        definitions = {
            "raw": CHECKS["raw"],
            **{f"z-{index:02}": {**CHECKS["config"], "evidence_id": f"z-{index:02}"}
               for index in range(20)},
            **{f"a-{index:02}": {**CHECKS["config"], "evidence_id": f"a-{index:02}"}
               for index in range(10)},
        }
        snapshots = [copy.deepcopy(definitions)]
        for index in range(10):
            snapshot = copy.deepcopy(definitions)
            snapshot["raw"]["evidence_id"] = f"raw-version-{index}"
            snapshots.append(snapshot)

        checks = {}
        for check_id in definitions:
            observation = copy.deepcopy(raw_observation if check_id == "raw" else semantic_observation)
            observation.update(id=check_id, evidence_id=definitions[check_id]["evidence_id"])
            index = int(check_id[2:]) + 1 if check_id.startswith("a-") else 0
            checks[check_id] = {"definition_index": index, "observation": observation}
        local.update(required_checks=copy.deepcopy(definitions), definition_sets=snapshots, checks=checks)
        handoff.validate_state(self.state)
        path = self.fixture.home / "byte-limited-compaction.json"
        before = observations.json_bytes(self.state)
        path.write_bytes(before)
        with (mock.patch.object(observations, "MAX_JSON_BYTES", len(before)),
              mock.patch.object(observations, "utc_now", return_value=self.state["clock"]["at"])):
            with observations.locked_state(path) as current:
                result = handoff.compact_state(current)
            self.assertEqual(path.read_bytes(), before)
            reloaded = observations.load_json(path)
        self.assertEqual(result["compacted_candidates"], 0)
        self.assertEqual(legacy_local(reloaded["candidates"][0]["local_validation"]), legacy_local(local))

    def test_failed_migration_never_replaces_the_original_state(self):
        self.complete()
        old = copy.deepcopy(self.state)
        old["candidates"][0]["local_validation"] = legacy_local(
            old["candidates"][0]["local_validation"])
        path = self.fixture.home / "failed-migration.json"
        before = observations.json_bytes(old)
        path.write_bytes(before)
        output, error = io.StringIO(), io.StringIO()
        with (mock.patch.object(observations.os, "replace", side_effect=OSError("replace unavailable")),
              mock.patch.object(sys, "stdout", output), mock.patch.object(sys, "stderr", error)):
            self.assertEqual(handoff.main(["compact", "--state", str(path)]), 2)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("replace unavailable", error.getvalue())
        self.assertEqual(path.read_bytes(), before)

    def test_directory_sync_failure_reports_uncertain_replacement(self):
        self.complete()
        old = copy.deepcopy(self.state)
        old["candidates"][0]["local_validation"] = legacy_local(
            old["candidates"][0]["local_validation"])
        path = self.fixture.home / "uncertain-migration.json"
        before = observations.json_bytes(old)
        path.write_bytes(before)
        real_fsync = os.fsync

        def sync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("directory sync unavailable")
            return real_fsync(fd)

        output, error = io.StringIO(), io.StringIO()
        with (mock.patch.object(observations.os, "fsync", side_effect=sync),
              mock.patch.object(sys, "stdout", output), mock.patch.object(sys, "stderr", error)):
            self.assertEqual(handoff.main(["compact", "--state", str(path)]), 2)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("durability is uncertain", error.getvalue())
        self.assertIn("directory sync unavailable", error.getvalue())
        self.assertNotEqual(path.read_bytes(), before)
        reloaded = observations.load_json(path)
        handoff.validate_state(reloaded)
        self.assertEqual(legacy_local(reloaded["candidates"][0]["local_validation"]),
                         old["candidates"][0]["local_validation"])
        self.assertTrue(gate._local_ready(reloaded, self.pr, reloaded["candidates"][0]))

    def test_schema_and_runtime_reuse_closed_check_types(self):
        self.complete()
        validator = Draft202012Validator(json.loads(
            (ROOT / "scripts/workflow_pilot/agent_handoff.schema.json").read_text()))
        self.assertTrue(validator.is_valid(self.state))
        handoff.validate_state(self.state)
        for field, value in (("local_ready", True), ("program", "success"), ("checks", []),
                             ("required_checks", {"raw": CHECKS["raw"]}), ("definition_sets", None)):
            state = copy.deepcopy(self.state)
            state["candidates"][0]["local_validation"][field] = value
            self.assertFalse(validator.is_valid(state))
            with self.assertRaises(ValueError):
                handoff.validate_state(state)
        for index in (-1, True, 32):
            state = copy.deepcopy(self.state)
            state["candidates"][0]["local_validation"]["checks"]["raw"]["definition_index"] = index
            self.assertFalse(validator.is_valid(state))
            with self.assertRaises(ValueError):
                handoff.validate_state(state)
        state = copy.deepcopy(self.state)
        state["candidates"][0]["local_validation"]["checks"]["raw"]["definition_index"] = 31
        self.assertTrue(validator.is_valid(state))
        with self.assertRaisesRegex(ValueError, "definition index"):
            handoff.validate_state(state)
        state = copy.deepcopy(self.state)
        definitions = state["candidates"][0]["local_validation"]["definition_sets"]
        definitions.append(copy.deepcopy(definitions[0]))
        self.assertFalse(validator.is_valid(state))
        with self.assertRaisesRegex(ValueError, "duplicate captured definition set"):
            handoff.validate_state(state)
        state = copy.deepcopy(self.state)
        del state["candidates"][0]["local_validation"]["definition_sets"]
        self.assertFalse(validator.is_valid(state))
        with self.assertRaises(ValueError):
            handoff.validate_state(state)
