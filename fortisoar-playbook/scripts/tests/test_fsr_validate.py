#!/usr/bin/env python3
"""Tests for fsr_validate.py runtime-silent-failure checks (v2.9).

Run: python3 -m unittest discover -s scripts/tests
Each test mutates a known-clean playbook and asserts the tagged check fires
(or, for the negative cases, does not fire).
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)
import fsr_validate  # noqa: E402

START = "f414d039-bb0d-4e59-9c39-a8f1e880b18a"
FIND = "b593663d-7d13-40ce-a3a3-96dece928770"
UPDATE = "b593663d-7d13-40ce-a3a3-96dece928722"
DECISION = "12254cf5-5db7-4b1a-8cb1-3af081924b28"
SETVAR = "04d0cf46-b6a8-42c4-8683-60a7eaa69e8f"
UTILS = "0109f35d-090b-4a2b-bd8a-94cbc3508562"
CONNECTOR = "0bfed618-0316-11e7-93ae-92361f002671"
CODE = "1fdd14cc-d6b4-4335-a3af-ab49c8ed2fd8"
REF = "74932bdc-b8b6-4d24-88c4-1a4dfbc524f3"
REF_START = "b348f017-9a94-471f-87f8-ce88b6a7ad62"
MANUAL_INPUT = "fc04082a-d7dc-4299-96fb-6837b1baa0fe"


def step_iri(u):
    return f"/api/3/workflow_steps/{u}"


def make_step(name, step_type, arguments, row=0):
    return {"@type": "WorkflowStep", "name": name, "description": None,
            "stepType": f"/api/3/workflow_step_types/{step_type}",
            "arguments": arguments, "status": None,
            "top": str(30 + 135 * row), "left": "125", "uuid": str(uuid.uuid4())}


def make_workflow(name, steps, routes, parameters=None, coll_uuid="c0000000-0000-4000-8000-000000000000"):
    by_name = {s["name"]: s for s in steps}
    return {
        "@type": "Workflow", "name": name, "aliasName": None, "tag": None,
        "description": "Test playbook", "isActive": False, "debug": True,
        "singleRecordExecution": False, "remoteExecutableFlag": False,
        "parameters": parameters or [], "synchronous": False,
        "collection": f"/api/3/workflow_collections/{coll_uuid}", "versions": [],
        "triggerStep": step_iri(steps[0]["uuid"]), "steps": steps,
        "routes": [route(by_name[a], by_name[b]) for a, b in routes],
        "groups": [], "priority": "/api/3/picklists/2b563c61-ae2c-41c0-a85a-c9709585e3f2",
        "isEditable": True, "uuid": str(uuid.uuid4()), "owners": [], "isPrivate": False,
        "deletedAt": None, "recordTags": [],
    }


def route(src, tgt):
    return {"@type": "WorkflowRoute", "name": f"{src['name']} -> {tgt['name']}",
            "sourceStep": step_iri(src["uuid"]), "targetStep": step_iri(tgt["uuid"]),
            "label": None, "isExecuted": False, "uuid": str(uuid.uuid4())}


def wrap(*workflows):
    return {"type": "workflow_collections", "data": [{
        "@type": "WorkflowCollection", "name": "Test", "description": "", "visible": True,
        "uuid": "c0000000-0000-4000-8000-000000000000", "deletedAt": None,
        "recordTags": [], "importedBy": [], "workflows": list(workflows)}],
        "exported_tags": []}


def end_args():
    return {"connector": "cyops_utilities", "operation": "no_op",
            "operationTitle": "Utils: No Operation", "version": "3.2.1",
            "params": {}, "step_variables": {}}


def base_doc():
    """Start -> Find Alerts -> Has Alerts -(Yes)-> Set Result ; -(No)-> End."""
    start = make_step("Start", START, {
        "route": str(uuid.uuid4()), "resources": ["alerts"],
        "step_variables": {"input": {"params": [], "records": "{{vars.input.records}}"}}})
    find = make_step("Find Alerts", FIND, {
        "module": "alerts?$limit=30",
        "query": {"sort": [], "limit": 30, "logic": "AND", "filters": [
            {"type": "primitive", "field": "severity", "operator": "eq",
             "_operator": "eq", "value": "high"}]},
        "step_variables": {}}, row=1)
    result = make_step("Set Result", SETVAR,
                       {"alert_count": "{{ vars.steps.Find_Alerts | length }}"}, row=3)
    end = make_step("End", UTILS, end_args(), row=3)
    decision = make_step("Has Alerts", DECISION, {"conditions": [
        {"option": "Yes", "step_iri": step_iri(result["uuid"]),
         "condition": "{{ vars.steps.Find_Alerts | length > 0 }}"},
        {"option": "No", "default": True, "step_iri": step_iri(end["uuid"])}]}, row=2)
    wf = make_workflow("Base", [start, find, decision, result, end],
                       [("Start", "Find Alerts"), ("Find Alerts", "Has Alerts"),
                        ("Has Alerts", "Set Result"), ("Has Alerts", "End")])
    return wrap(wf)


def wf0(doc):
    return doc["data"][0]["workflows"][0]


def step(doc, name):
    return next(s for s in wf0(doc)["steps"] if s["name"] == name)


def add_step(doc, new_step, after="Start", before="End"):
    wf = wf0(doc)
    wf["steps"].append(new_step)
    by_name = {s["name"]: s for s in wf["steps"]}
    wf["routes"].append(route(by_name[after], new_step))
    if before:
        wf["routes"].append(route(new_step, by_name[before]))
    return new_step


def code_step(code, name="Score"):
    return make_step(name, CODE, {
        "connector": "code-snippet", "operation": "python_inline_code_editor",
        "operationTitle": "Execute Python Code", "version": "2.2.1", "config": "",
        "params": {"python_function": code}, "step_variables": {}}, row=4)


GOOD_CODE = ("import json\ntrue, false, null = True, False, None\n"
             "rows = {{ vars.steps.Find_Alerts | tojson }}\n"
             "print(json.dumps({'n': len(rows)}, ensure_ascii=False))")


def codes(messages, code):
    tag = f"[{code}]"
    return [m for m in messages if tag in m]


class Base(unittest.TestCase):
    def run_v(self, doc):
        return fsr_validate.validate(doc)

    def assertError(self, doc, code):
        errors, warnings = self.run_v(doc)
        self.assertTrue(codes(errors, code), f"expected ERROR [{code}]; errors={errors} warnings={warnings}")

    def assertWarn(self, doc, code):
        errors, warnings = self.run_v(doc)
        self.assertTrue(codes(warnings, code), f"expected WARN [{code}]; errors={errors} warnings={warnings}")
        self.assertFalse(codes(errors, code), f"[{code}] should be WARN, not ERROR")

    def assertClean(self, doc, code):
        errors, warnings = self.run_v(doc)
        self.assertFalse(codes(errors + warnings, code), f"unexpected [{code}]: {errors + warnings}")


class TestBaseline(Base):
    def test_base_playbook_is_fully_clean(self):
        errors, warnings = self.run_v(base_doc())
        self.assertEqual((errors, warnings), ([], []))

    def test_clean_code_snippet_raises_nothing(self):
        doc = base_doc()
        add_step(doc, code_step(GOOD_CODE))
        errors, warnings = self.run_v(doc)
        self.assertEqual((errors, warnings), ([], []))


class TestErrors(Base):
    def test_step_name_with_question_mark(self):
        doc = base_doc()
        step(doc, "Set Result")["name"] = "Set Result?"
        self.assertError(doc, "step-name")

    def test_find_records_read_with_data(self):
        doc = base_doc()
        step(doc, "Has Alerts")["arguments"]["conditions"][0]["condition"] = \
            "{{ vars.steps.Find_Alerts.data | length > 0 }}"
        self.assertError(doc, "find-data")

    def test_find_records_guarded_data_form(self):
        doc = base_doc()
        step(doc, "Set Result")["arguments"]["alert_count"] = \
            "{{ (vars.steps.Find_Alerts | default([], true)).data | length }}"
        self.assertError(doc, "find-data")

    def test_connector_step_data_is_fine(self):
        doc = base_doc()
        add_step(doc, make_step("Lookup", UTILS, dict(end_args(), operation="no_op"), row=4))
        step(doc, "Set Result")["arguments"]["x"] = "{{ vars.steps.Lookup.data }}"
        self.assertClean(doc, "find-data")

    def test_empty_for_each(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["for_each"] = {"item": "", "parallel": False, "condition": ""}
        self.assertError(doc, "foreach-empty")

    def test_decision_condition_without_route(self):
        doc = base_doc()
        wf = wf0(doc)
        wf["routes"] = [r for r in wf["routes"] if r["name"] != "Has Alerts -> End"]
        self.assertError(doc, "decision-route")

    def test_find_shape_on_update_record_type(self):
        doc = base_doc()
        step(doc, "Find Alerts")["stepType"] = f"/api/3/workflow_step_types/{UPDATE}"
        self.assertError(doc, "update-shape")

    def test_query_limit_as_jinja_string(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["limit"] = "{{ vars.batch }}"
        self.assertError(doc, "find-limit-string")

    def test_isnotnull_with_value_key(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "source", "operator": "isnotnull",
             "_operator": "isnotnull", "value": ""})
        self.assertError(doc, "isnull-value")

    def test_isnull_with_empty_value(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "source", "operator": "isnull",
             "_operator": "isnull", "value": ""})
        self.assertError(doc, "isnull-value")

    def test_isnull_boolean_form_ok(self):
        # Official exports use isnull + "true"/"false" (1,367-playbook corpus, 9 uses)
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "source", "operator": "isnull",
             "_operator": "isnull", "value": "false"})
        self.assertClean(doc, "isnull-value")

    def test_isnotnull_without_value_ok(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "source", "operator": "isnotnull", "_operator": "isnotnull"})
        self.assertClean(doc, "isnull-value")

    def test_date_filter_epoch_number(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "createDate", "operator": "gte",
             "_operator": "gte", "value": 1788331664.5})
        self.assertError(doc, "date-epoch")

    def test_date_filter_iso_ok(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "createDate", "operator": "gte",
             "_operator": "gte", "value": "2026-08-01"})
        self.assertClean(doc, "date-epoch")


class TestSubPlaybookArgs(Base):
    def make(self, passed, declared):
        doc = base_doc()
        child_start = make_step("Start", REF_START, {"step_variables": {"input": {"params": {
            p: f"{{{{ vars.{p} }}}}" for p in declared}}}})
        child_end = make_step("End", UTILS, end_args(), row=1)
        child = make_workflow("Child", [child_start, child_end], [("Start", "End")], parameters=declared)
        add_step(doc, make_step("Call Child", REF, {
            "arguments": passed, "apply_async": False, "step_variables": {},
            "pass_parent_env": False, "pass_input_record": False,
            "workflowReference": f"/api/3/workflows/{child['uuid']}"}, row=4))
        doc["data"][0]["workflows"].append(child)
        return doc

    def test_undeclared_argument_is_warn(self):
        # WARN, not ERROR: official playbooks pass undeclared arguments (corpus, 3 uses)
        self.assertWarn(self.make({"alert_ids": "x", "typo": "y"}, ["alert_ids"]), "subpb-args")

    def test_declared_but_not_passed_is_warn(self):
        self.assertWarn(self.make({"alert_ids": "x"}, ["alert_ids", "ticket"]), "subpb-args")

    def test_matching_arguments_clean(self):
        self.assertClean(self.make({"alert_ids": "x"}, ["alert_ids"]), "subpb-args")


class TestWarnings(Base):
    def test_step_name_with_hyphen_or_parens(self):
        # WARN, not ERROR: official step names use '-' and '()' and import fine
        doc = base_doc()
        step(doc, "Set Result")["name"] = "Set Result (Sub-Total)"
        self.assertWarn(doc, "step-name")

    def test_description_over_255(self):
        # WARN, not ERROR: 31 official playbooks exceed 255 chars and import fine
        doc = base_doc()
        wf0(doc)["description"] = "x" * 256
        self.assertWarn(doc, "desc-length")

    def test_description_of_255_ok(self):
        doc = base_doc()
        wf0(doc)["description"] = "x" * 255
        self.assertClean(doc, "desc-length")

    def test_step_reference_typo(self):
        doc = base_doc()
        step(doc, "Set Result")["arguments"]["alert_count"] = "{{ vars.steps.Find_Alert | length }}"
        self.assertWarn(doc, "step-ref")

    def test_step_reference_with_space(self):
        doc = base_doc()
        step(doc, "Set Result")["arguments"]["alert_count"] = "{{ vars.steps.Find Alerts | length }}"
        self.assertWarn(doc, "step-ref")

    def test_cycle(self):
        doc = base_doc()
        wf = wf0(doc)
        wf["routes"].append(route(step(doc, "End"), step(doc, "Find Alerts")))
        self.assertWarn(doc, "cycle")

    def test_date_filter_timestamp_jinja(self):
        doc = base_doc()
        step(doc, "Find Alerts")["arguments"]["query"]["filters"].append(
            {"type": "primitive", "field": "createDate", "operator": "gte", "_operator": "gte",
             "value": "{{ arrow.utcnow().timestamp() - 604800 }}"})
        self.assertWarn(doc, "date-epoch")

    def test_find_limit_without_module_limit(self):
        doc = base_doc()
        a = step(doc, "Find Alerts")["arguments"]
        a["module"], a["query"]["limit"] = "alerts", 200
        self.assertWarn(doc, "find-limit")

    def test_find_limit_with_module_limit_ok(self):
        doc = base_doc()
        a = step(doc, "Find Alerts")["arguments"]
        a["module"], a["query"]["limit"] = "alerts?$limit=200", 200
        self.assertClean(doc, "find-limit")

    def test_vars_result_outside_step_variables(self):
        doc = base_doc()
        step(doc, "Has Alerts")["arguments"]["conditions"][0]["condition"] = "{{ vars.result.data }}"
        self.assertWarn(doc, "vars-result")

    def test_vars_result_inside_step_variables_ok(self):
        doc = base_doc()
        step(doc, "End")["arguments"]["step_variables"] = {"x": "{{ vars.result.data }}"}
        self.assertClean(doc, "vars-result")

    def test_dead_config_value(self):
        doc = base_doc()
        wf = wf0(doc)
        wf["routes"] = [r for r in wf["routes"] if r["name"] != "Start -> Find Alerts"]
        add_step(doc, make_step("Configuration", SETVAR, {"threshold": "10"}, row=1),
                 after="Start", before="Find Alerts")
        self.assertWarn(doc, "dead-config")

    def test_config_value_that_is_read_ok(self):
        doc = base_doc()
        wf = wf0(doc)
        wf["routes"] = [r for r in wf["routes"] if r["name"] != "Start -> Find Alerts"]
        add_step(doc, make_step("Configuration", SETVAR, {"threshold": "10"}, row=1),
                 after="Start", before="Find Alerts")
        step(doc, "Has Alerts")["arguments"]["conditions"][0]["condition"] = \
            "{{ vars.steps.Find_Alerts | length > vars.threshold | int }}"
        self.assertClean(doc, "dead-config")

    def test_stale_parentstepid(self):
        doc = base_doc()
        add_step(doc, make_step("Ask Analyst", MANUAL_INPUT, {"message": {
            "parentstepid": step_iri(str(uuid.uuid4()))}}, row=4))
        self.assertWarn(doc, "parentstepid")

    def test_parallel_for_each_read_by_position(self):
        doc = base_doc()
        enrich = make_step("Enrich", UTILS, dict(end_args(), for_each={
            "item": "{{ vars.steps.Find_Alerts }}", "parallel": True, "condition": ""}), row=4)
        add_step(doc, enrich)
        add_step(doc, code_step(GOOD_CODE.replace(
            "print(", "res = {{ vars.steps.Enrich | tojson }}\nfor i in range(len(rows)):\n    x = res[i]\nprint(")),
            after="Enrich")
        self.assertWarn(doc, "parallel-index")

    def test_sequential_for_each_read_by_position_ok(self):
        doc = base_doc()
        enrich = make_step("Enrich", UTILS, dict(end_args(), for_each={
            "item": "{{ vars.steps.Find_Alerts }}", "parallel": False, "condition": ""}), row=4)
        add_step(doc, enrich)
        add_step(doc, code_step(GOOD_CODE.replace(
            "print(", "res = {{ vars.steps.Enrich | tojson }}\nfor i in range(len(rows)):\n    x = res[i]\nprint(")),
            after="Enrich")
        self.assertClean(doc, "parallel-index")


class TestCodeSnippet(Base):
    def with_code(self, code):
        doc = base_doc()
        add_step(doc, code_step(code))
        return doc

    def test_banned_builtin_call(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace("len(rows)", "max(rows)")), "code-banned")

    def test_lambda(self):
        self.assertWarn(self.with_code(GOOD_CODE + "\nf = lambda x: x"), "code-banned")

    def test_banned_word_in_comment_string_identifier_or_method_ok(self):
        code = GOOD_CODE.replace("import json", "import json\n# avoid max() here\nusage_type = 1\n"
                                 "msg = 'use set(x)'\nd = {}\nd.get('filter')")
        self.assertClean(self.with_code(code), "code-banned")

    def test_jinja_filters_not_flagged(self):
        code = GOOD_CODE.replace("rows = {{ vars.steps.Find_Alerts | tojson }}",
                                 "rows = {{ vars.steps.Find_Alerts | map(attribute='id') | list | tojson }}")
        self.assertClean(self.with_code(code), "code-banned")

    def test_no_print(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace("print(", "out = (")), "code-print")

    def test_two_prints(self):
        self.assertWarn(self.with_code(GOOD_CODE + "\nprint('done')"), "code-print")

    def test_print_in_comment_not_counted(self):
        self.assertClean(self.with_code(GOOD_CODE + "\n# print('debug')"), "code-print")

    def test_missing_json_aliases(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace("true, false, null = True, False, None\n", "")),
                        "code-aliases")

    def test_no_jinja_no_alias_needed(self):
        self.assertClean(self.with_code("import json\nprint(json.dumps({'ok': 1}))"), "code-aliases")

    def test_urlencode_with_unquote(self):
        code = GOOD_CODE.replace("rows = {{ vars.steps.Find_Alerts | tojson }}",
                                 "from urllib.parse import unquote\n"
                                 "rows = json.loads(unquote(\"{{ vars.steps.Find_Alerts | tojson | urlencode }}\"))")
        self.assertWarn(self.with_code(code), "code-unquote")

    def test_urlencode_with_unquote_plus_ok(self):
        code = GOOD_CODE.replace("rows = {{ vars.steps.Find_Alerts | tojson }}",
                                 "from urllib.parse import unquote_plus\n"
                                 "rows = json.loads(unquote_plus(\"{{ vars.steps.Find_Alerts | tojson | urlencode }}\"))")
        self.assertClean(self.with_code(code), "code-unquote")

    def test_whole_record_rendered(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace(
            "{{ vars.steps.Find_Alerts | tojson }}", "{{ vars.input.records[0] }}")), "code-whole-record")

    def test_whole_sourcedata_rendered(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace(
            "{{ vars.steps.Find_Alerts | tojson }}", "{{ vars.input.records[0].sourcedata | tojson }}")),
            "code-whole-record")

    def test_single_field_rendered_ok(self):
        self.assertClean(self.with_code(GOOD_CODE.replace(
            "{{ vars.steps.Find_Alerts | tojson }}", "{{ vars.input.records[0].name | tojson }}")),
            "code-whole-record")

    def test_banned_message_says_lambda_works_on_761(self):
        _, warnings = self.run_v(self.with_code(GOOD_CODE + "\nf = lambda x: x"))
        self.assertTrue(any("8.0.1" in w for w in codes(warnings, "code-banned")), warnings)

    def test_bare_isinstance_list(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace(
            "print(", "ok = isinstance(rows, list)\nprint(")), "code-isinstance-list")

    def test_isinstance_list_in_tuple(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace(
            "print(", "ok = isinstance(rows, (list, tuple))\nprint(")), "code-isinstance-list")

    def test_isinstance_builtins_list_ok(self):
        self.assertClean(self.with_code(GOOD_CODE.replace(
            "print(", "import builtins\nok = isinstance(rows, builtins.list)\nprint(")),
            "code-isinstance-list")

    def test_isinstance_dict_ok(self):
        self.assertClean(self.with_code(GOOD_CODE.replace(
            "print(", "ok = isinstance(rows, dict)\nprint(")), "code-isinstance-list")

    def test_jinja_data_printed_ascii(self):
        self.assertWarn(self.with_code(GOOD_CODE.replace(", ensure_ascii=False", "")), "code-ascii")

    def test_no_jinja_printed_ascii_ok(self):
        self.assertClean(self.with_code("import json\nprint(json.dumps({'ok': 1}))"), "code-ascii")


class TestJinjaDunder(Base):
    def test_dunder_in_template(self):
        doc = base_doc()
        step(doc, "Set Result")["arguments"]["alert_count"] = \
            "{{ vars.steps.Find_Alerts.__class__.__name__ }}"
        self.assertWarn(doc, "jinja-dunder")

    def test_official_schedule_var_ok(self):
        doc = base_doc()
        step(doc, "Set Result")["arguments"]["alert_count"] = \
            "{{ vars.request.currentUser or vars.__schedule.createUser }}"
        self.assertClean(doc, "jinja-dunder")

    def test_dunder_outside_jinja_ok(self):
        doc = base_doc()
        add_step(doc, code_step(GOOD_CODE.replace("print(", "x = __name__\nprint(")))
        self.assertClean(doc, "jinja-dunder")


FG_CFG = "e02562a9-a719-4081-ac83-3dfebbb66422"


def fg_step(config="", version="4.2.0", drop_config=False):
    args = {"name": "Fortinet FortiGuard Threat Intelligence", "config": config,
            "params": {"indicator": "8.8.8.8"}, "version": version,
            "connector": "fortinet-fortiguard-threat-intelligence",
            "operation": "threat_intel_search", "operationTitle": "Threat Intel Search",
            "pickFromTenant": False, "step_variables": {}}
    if drop_config:
        del args["config"]
    return make_step("FortiGuard Lookup", CONNECTOR, args, row=4)


def fg_profile(*configs):
    return {"connectors": [{"name": "fortinet-fortiguard-threat-intelligence", "version": "4.2.0"}],
            "configs": [{"uuid": u, "name": n, "connector": "fortinet-fortiguard-threat-intelligence",
                         "default": d} for u, n, d in configs]}


class TestConnectorBinding(Base):
    """Empty config and version drift run fine (verified live on 8.0.1) -> WARN, not ERROR."""

    def with_step(self, s):
        doc = base_doc()
        add_step(doc, s)
        return doc

    def test_empty_config_without_profile_is_warn(self):
        self.assertWarn(self.with_step(fg_step("")), "config-default")

    def test_quoted_empty_config_is_warn(self):
        self.assertWarn(self.with_step(fg_step("''")), "config-default")

    def test_absent_config_is_warn(self):
        self.assertWarn(self.with_step(fg_step(drop_config=True)), "config-default")

    def test_empty_config_with_one_default_config_is_clean(self):
        doc = self.with_step(fg_step(""))
        errors, warnings = fsr_validate.validate(doc, fg_profile((FG_CFG, "Default", True)))
        self.assertFalse(codes(errors + warnings, "config-default"), errors + warnings)

    def test_empty_config_with_several_configs_is_warn(self):
        doc = self.with_step(fg_step(""))
        profile = fg_profile((FG_CFG, "Default", True), (str(uuid.uuid4()), "Client B", False))
        errors, warnings = fsr_validate.validate(doc, profile)
        self.assertTrue(codes(warnings, "config-default"), warnings)
        self.assertFalse(codes(errors, "config-default"), errors)

    def test_config_uuid_is_clean(self):
        self.assertClean(self.with_step(fg_step(FG_CFG)), "config-default")

    def test_version_drift_is_warn(self):
        doc = self.with_step(fg_step(FG_CFG, version="4.0.0"))
        errors, warnings = fsr_validate.validate(doc, fg_profile((FG_CFG, "Default", True)))
        self.assertTrue(codes(warnings, "version-drift"), warnings)
        self.assertFalse(codes(errors, "version-drift"), errors)


class TestStrictFlag(unittest.TestCase):
    def run_cli(self, doc, *flags):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(doc, f)
        try:
            return subprocess.run([sys.executable, os.path.join(SCRIPTS, "fsr_validate.py"), f.name, *flags],
                                  capture_output=True, text=True).returncode
        finally:
            os.unlink(f.name)

    def warn_only_doc(self):
        doc = base_doc()
        step(doc, "Set Result")["arguments"]["alert_count"] = "{{ vars.steps.Find_Alert | length }}"
        return doc

    def test_warnings_pass_by_default(self):
        self.assertEqual(self.run_cli(self.warn_only_doc()), 0)

    def test_warnings_fail_with_strict(self):
        self.assertEqual(self.run_cli(self.warn_only_doc(), "--strict"), 1)

    def test_clean_passes_with_strict(self):
        self.assertEqual(self.run_cli(base_doc(), "--strict"), 0)


if __name__ == "__main__":
    unittest.main()
