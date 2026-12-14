#!/usr/bin/env python3
"""Tests for fsr_import_test.py criterion evaluation (v2.10). No instance needed.

Run: python3 -m unittest discover -s scripts/tests
step_runs mirrors what the script reads from /api/wf/api/workflows/<id>/ and
/api/wf/api/workflow_steps/<id>/ (shapes captured live on 8.0.1).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fsr_import_test as T  # noqa: E402

FG_DATA = {"av_cate": "", "wf_cate": "Information Technology", "spam_cates": [],
           "ioc_tags": [], "confidence": "Low"}
STEP_RUNS = {
    "Start": {"status": "finished", "result": {}},
    "FortiGuard Lookup": {"status": "finished",
                          "result": {"data": FG_DATA, "status": "Success", "message": ""}},
    "Note": {"status": "finished", "result": {"verdict": "CLEAN", "hits": []}},
    "No End": {"status": "skipped", "result": {}},
}
PLAYBOOK_STEPS = ["Start", "FortiGuard Lookup", "Note", "No End", "Ask Analyst", "Close Alert"]


def run(criteria, wf_status="finished", step_runs=STEP_RUNS):
    plan = {"success_criteria": criteria}
    return T.evaluate_criteria(plan, {"status": wf_status}, step_runs, None)


def marks(results):
    return [ok for ok, _, _ in results]


class TestStepStatus(unittest.TestCase):
    def test_named_step_status_must_match_that_step(self):
        self.assertEqual(marks(run([{"type": "step_status", "step": "No End", "equals": "finished"}])), [False])

    def test_success_is_accepted_for_finished(self):
        self.assertEqual(marks(run([{"type": "step_status", "step": "Note", "equals": "success"}])), [True])

    def test_name_match_ignores_underscores_and_case(self):
        self.assertEqual(marks(run([{"type": "step_status", "step": "fortiguard_lookup"}])), [True])


class TestStepOutput(unittest.TestCase):
    def test_equals_on_path(self):
        c = {"type": "step_output", "step": "FortiGuard Lookup", "path": "data.wf_cate",
             "equals": "Information Technology"}
        self.assertEqual(marks(run([c])), [True])

    def test_equals_mismatch_fails(self):
        c = {"type": "step_output", "step": "Note", "path": "verdict", "equals": "MALICIOUS"}
        self.assertEqual(marks(run([c])), [False])

    def test_contains(self):
        c = {"type": "step_output", "step": "FortiGuard Lookup", "path": "data.wf_cate", "contains": "Technology"}
        self.assertEqual(marks(run([c])), [True])

    def test_default_is_not_empty(self):
        self.assertEqual(marks(run([{"type": "step_output", "step": "Note", "path": "hits"}])), [False])
        self.assertEqual(marks(run([{"type": "step_output", "step": "Note", "path": "verdict"}])), [True])

    def test_missing_path_fails(self):
        c = {"type": "step_output", "step": "FortiGuard Lookup", "path": "data.av_cate.nope", "not_empty": True}
        self.assertEqual(marks(run([c])), [False])

    def test_step_that_did_not_run_fails_on_finished_job(self):
        c = {"type": "step_output", "step": "Close Alert", "path": "data"}
        self.assertEqual(marks(run([c])), [False])


class TestIncompleteRun(unittest.TestCase):
    def test_unreached_steps_listed_in_playbook_order(self):
        self.assertEqual(T.unreached_steps(PLAYBOOK_STEPS, STEP_RUNS), ["Ask Analyst", "Close Alert"])

    def test_awaiting_job_is_skip_not_fail(self):
        self.assertEqual(marks(run([{"type": "job_status", "equals": "finished"}], wf_status="awaiting")), [None])

    def test_unreached_step_is_skip_when_awaiting(self):
        c = {"type": "step_output", "step": "Close Alert", "path": "data"}
        self.assertEqual(marks(run([c], wf_status="awaiting")), [None])

    def test_reached_step_still_evaluated_when_awaiting(self):
        c = {"type": "step_output", "step": "Note", "path": "verdict", "equals": "CLEAN"}
        self.assertEqual(marks(run([c], wf_status="awaiting")), [True])

    def test_failed_job_is_fail(self):
        self.assertEqual(marks(run([{"type": "job_status", "equals": "finished"}], wf_status="failed")), [False])


if __name__ == "__main__":
    unittest.main()
