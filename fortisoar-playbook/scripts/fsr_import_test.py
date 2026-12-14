#!/usr/bin/env python3
"""Import a generated playbook into a FortiSOAR instance and (optionally) execute a test plan.

Flow verified against a live FortiSOAR 8.0.1 instance:
  1. import  : POST /api/3/workflow_collections (collection shell)
               POST /api/3/workflows with nested steps/routes (whole playbook in one call)
               NOTE: the import-wizard endpoints (/api/import/, import_jobs) acknowledge
               but never process via API — direct CRUD is the reliable path.
  2. execute : POST /api/3/<module> (synthetic test record)
               POST /api/triggers/1/notrigger/<workflow-uuid>  -> {"task_id": ...}
  3. verify  : POST /api/wf/api/workflows/log_list/?format=json&task_id=<id> -> status
               GET  /api/3/<module>/<uuid> (record-field criteria)

Usage:
  python3 fsr_import_test.py <playbook.json> [--run --test-plan plan.json]
                             [--regen-uuids] [--cleanup] [--allow-production]
                             [--allow-duplicates] [--insecure]

SAFETY: refuses to run against an instance whose config says environment="prod"
unless --allow-production is passed. The skill instructs the agent to also get
explicit in-chat confirmation before targeting production.

Duplicate guard: FortiSOAR's direct-CRUD API cannot update a playbook in place —
a soft-deleted collection/workflow keeps reserving both its name and UUID, so a
re-import mints a brand-new copy (and the collection name gets a random
"(xxxxxx)" suffix). This script therefore refuses to import when a workflow with
the same name already exists, unless --allow-duplicates is passed. To update an
existing playbook, use the UI import wizard's "Replace existing playbook
collection" (matches by UUID) or purge the recycle bin and re-import.

Test plan JSON shape:
{
  "trigger": "manual|on_create|on_update|referenced|rest|schedule",
  "module": "alerts",
  "record_data": { ... },                       // synthetic record to create
  "existing_record": "/api/3/alerts/<uuid>",    // OR use an existing record
                                                // (neither: run without a record)
  "params": { ... },                            // extra trigger payload fields
  "success_criteria": [
    {"type": "job_status",  "equals": "finished"},
    {"type": "step_status", "step": "Enrich IOC", "equals": "finished"},   // or "skipped"
    {"type": "step_output", "step": "Enrich IOC", "path": "data.av_cate",
     "equals": "EICAR_TEST_FILE"},              // or "contains": x; neither = not empty
    {"type": "record_field", "field": "status", "equals": "/api/3/picklists/<uuid>"}
  ]
}
step_output reads the step's result (connector steps: {data, status, message};
Set Variable: the variables it set). Prefer it over job_status — a run can finish
green having done nothing.

Exit codes: 0 all criteria passed; 1 a criterion failed (or import/trigger error);
2 the run stopped unfinished (e.g. 'awaiting' a Manual Input) — the script lists
the steps it never reached.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import uuid as uuidlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fsr_common import (ConfigError, FSRClient, die, extract_items, load_config)

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def guard_environment(environment, allow_production, host):
    if environment.lower() in ("prod", "production") and not allow_production:
        die(f"config marks {host} as PRODUCTION. Re-run with --allow-production "
            f"ONLY after explicit user confirmation in chat.")
    if environment.lower() in ("prod", "production"):
        print(f"WARNING: running against PRODUCTION {host} — user confirmed.", file=sys.stderr)


def regen_uuids(doc):
    """Mint fresh UUIDs for objects OWNED by the export (workflow, steps, routes,
    groups, collection) and rewrite all references to them.

    UUIDs found in `uuid` fields of the export are the only ones replaced —
    picklist IRIs, connector config IDs, and other instance references are
    left untouched (they must keep pointing at real instance entities).
    """
    owned = set()
    def collect(obj):
        if isinstance(obj, dict):
            u = obj.get("uuid")
            if isinstance(u, str) and UUID_RE.fullmatch(u):
                owned.add(u)
            for v in obj.values():
                collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)
    collect(doc)
    idmap = {u: str(uuidlib.uuid4()) for u in owned}
    pattern = re.compile("|".join(re.escape(u) for u in sorted(owned, key=len, reverse=True))) \
        if owned else None

    def walk(obj):
        if isinstance(obj, dict):
            return {k: walk(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [walk(v) for v in obj]
        if isinstance(obj, str) and pattern:
            return pattern.sub(lambda m: idmap[m.group(0)], obj)
        return obj
    return walk(doc)


def import_playbook(client, doc):
    """Create collection + workflow (nested steps/routes). Returns (wf_uuid, wf_name, coll_iri)."""
    workflows = []
    if doc.get("type") == "workflow_collections":
        for coll in doc.get("data", []):
            workflows.extend((coll, wf) for wf in coll.get("workflows", []))
    elif doc.get("@type") == "Workflow":
        workflows.append((None, doc))
    if not workflows:
        die("no workflows found in the playbook file", code=1)

    imported = []
    for coll, wf in workflows:
        coll_iri = None
        if coll is not None:
            name = coll.get("name")
            for attempt in range(3):
                body = {"name": name, "description": coll.get("description"),
                        "visible": True, "uuid": coll.get("uuid") if attempt == 0
                        else str(uuidlib.uuid4())}
                status, data = client.request("POST", "/api/3/workflow_collections", body=body)
                if status == 409:
                    q = urllib.parse.quote(name)
                    s2, d2 = client.get(f"/api/3/workflow_collections?$limit=1&name={q}")
                    items = extract_items(d2)
                    if items:
                        coll_iri = items[0].get("@id")
                        print(f"  collection '{name}' already exists — reusing")
                        break
                    # 409 but invisible => soft-deleted conflict; retry with new name
                    name = f"{coll.get('name')} ({uuidlib.uuid4().hex[:6]})"
                    print(f"  collection name conflicts with a soft-deleted record — "
                          f"retrying as '{name}'")
                    print(f"  (purge the recycle bin — System > Recycle Bin — to "
                          f"restore the clean name '{coll.get('name')}')")
                    continue
                if not (200 <= status < 300):
                    die(f"collection create failed: HTTP {status}: {str(data)[:300]}", code=1)
                coll_iri = data.get("@id")
                break

        wf_body = {k: v for k, v in wf.items() if not k.startswith("@context")}
        wf_body["collection"] = coll_iri  # always point at the collection we just resolved
        if not wf_body.get("isActive"):
            wf_body["isActive"] = True  # test imports must be triggerable
            print("  note: forced isActive=true for the test import")
        status, data = client.request("POST", "/api/3/workflows", body=wf_body)
        if status == 409:
            die(f"workflow '{wf.get('name')}' conflicts with existing entities (409). "
                f"Delete the previous import (UI: Automation > Playbooks) or re-run "
                f"with --regen-uuids.", code=1)
        if not (200 <= status < 300):
            die(f"workflow create failed: HTTP {status}: {str(data)[:400]}", code=1)
        imported.append((data.get("uuid"), wf.get("name"), coll_iri))
    return imported


def find_workflow(client, wf_uuid, wf_name):
    """Verify via list endpoint (single-GET can be 403 for restricted keys)."""
    q = urllib.parse.quote(wf_name or "")
    status, data = client.get(f"/api/3/workflows?$limit=5&name={q}")
    for w in extract_items(data):
        if wf_uuid is None or w.get("uuid") == wf_uuid:
            return w
    return None


def doc_workflow_names(doc):
    """Names of every workflow the playbook file would import."""
    names = []
    if doc.get("type") == "workflow_collections":
        for coll in doc.get("data", []):
            for wf in coll.get("workflows", []):
                if isinstance(wf, dict) and wf.get("name"):
                    names.append(wf["name"])
    elif doc.get("@type") == "Workflow":
        if doc.get("name"):
            names.append(doc["name"])
    return names


def existing_workflows_by_name(client, names):
    """Map name -> list of already-imported (non-soft-deleted) workflows."""
    found = {}
    for name in names:
        q = urllib.parse.quote(name)
        status, data = client.get(f"/api/3/workflows?$limit=100&name={q}")
        found[name] = [w for w in extract_items(data) if w.get("name") == name]
    return found


def create_test_record(client, module, record_data):
    status, data = client.request("POST", f"/api/3/{module}", body=record_data)
    if not (200 <= status < 300):
        die(f"could not create test record in '{module}': HTTP {status}: "
            f"{json.dumps(data)[:400]}", code=1)
    return data.get("@id"), data.get("uuid")


def execute_workflow(client, wf_uuid, record_uuid, params):
    payload = dict(params or {})
    if record_uuid:
        payload["records"] = [{"uuid": record_uuid}]
    status, data = client.request("POST", f"/api/triggers/1/notrigger/{wf_uuid}", body=payload)
    if not (200 <= status < 300):
        die(f"could not trigger workflow {wf_uuid}: HTTP {status}: {str(data)[:400]}. "
            f"(workflow inactive? trigger not manual?)", code=1)
    return data.get("task_id")


def poll_execution(client, task_id, timeout_s=120, interval_s=4):
    """Poll the wf-engine log for the task; returns (wf_entry, all_entries)."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        status, data = client.request(
            "POST", f"/api/wf/api/workflows/log_list/?format=json&task_id={task_id}", body={})
        if status == 200:
            items = extract_items(data)
            wf_entry = next((x for x in items if x.get("@type") == "Workflow"), None)
            if wf_entry and wf_entry.get("status") not in (None, "running", "in_progress", "pending", "active"):
                return wf_entry, items
        time.sleep(interval_s)
    return None, []


_MISSING = object()


def norm_step(name):
    return re.sub(r"[\s_]+", "_", (name or "").strip().lower())


def run_incomplete(status):
    """A run that stopped without finishing or failing, e.g. 'awaiting' a Manual Input."""
    return status is not None and status != "finished" and not re.search(r"fail|error", status)


def fetch_step_runs(client, wf_entry, wanted):
    """{step name: {"status", "result"}} for the run; results only for steps in `wanted`.

    Live 8.0.1 shapes: GET /api/wf/api/workflows/<id>/ -> steps[{name, status, @id}]
    with @id "/wf/api/steps/<n>/"; GET /api<@id> -> result ({data, status, message}
    for connectors).
    """
    run_id = (wf_entry or {}).get("@id", "").rstrip("/").split("/")[-1]
    if not run_id:
        return {}
    status, data = client.get(f"/api/wf/api/workflows/{run_id}/?format=json")
    if status != 200 or not isinstance(data, dict):
        return {}
    wanted = {norm_step(w) for w in wanted}
    runs = {}
    for st in data.get("steps") or []:
        result = None
        if norm_step(st.get("name")) in wanted:
            s2, d2 = client.get(f"/api{st.get('@id', '')}?format=json")
            result = d2.get("result") if s2 == 200 and isinstance(d2, dict) else None
        runs[st.get("name")] = {"status": st.get("status"), "result": result}
    return runs


def unreached_steps(playbook_step_names, step_runs):
    seen = {norm_step(n) for n in step_runs}
    return [n for n in playbook_step_names if norm_step(n) not in seen]


def resolve_path(obj, path):
    for part in [p for p in (path or "").split(".") if p]:
        if isinstance(obj, dict) and part in obj:
            obj = obj[part]
        elif isinstance(obj, list) and part.isdigit() and int(part) < len(obj):
            obj = obj[int(part)]
        else:
            return _MISSING
    return obj


def evaluate_criteria(plan, wf_entry, step_runs, record_after):
    status = (wf_entry or {}).get("status")
    incomplete = run_incomplete(status)
    runs = {norm_step(k): v for k, v in (step_runs or {}).items()}
    results = []
    for crit in plan.get("success_criteria", []):
        ctype, ok, detail = crit.get("type"), None, ""
        step_run = runs.get(norm_step(crit.get("step")))
        if ctype == "job_status":
            if incomplete:
                detail = f"job status = {status!r} — run did not complete (see INCOMPLETE)"
            else:
                ok = (status == crit.get("equals"))
                detail = f"job status = {status!r} (expected {crit.get('equals')!r})"
        elif ctype in ("step_status", "step_output") and step_run is None:
            ok = None if incomplete else False
            detail = f"step '{crit.get('step')}' never ran"
        elif ctype == "step_status":
            want = crit.get("equals", "finished")
            want = "finished" if want == "success" else want
            ok = (step_run["status"] == want)
            detail = f"step '{crit.get('step')}' status = {step_run['status']!r} (expected {want!r})"
        elif ctype == "step_output":
            val = resolve_path(step_run.get("result"), crit.get("path"))
            if "equals" in crit:
                ok, how = (val == crit["equals"]), f"== {crit['equals']!r}"
            elif "contains" in crit:
                hay = val if isinstance(val, (list, dict)) else str(val)
                ok, how = (val is not _MISSING and crit["contains"] in hay), f"contains {crit['contains']!r}"
            else:
                ok, how = (val is not _MISSING and val not in (None, "", [], {})), "not empty"
            shown = "<missing>" if val is _MISSING else json.dumps(val, default=str)[:120]
            detail = (f"step '{crit.get('step')}' output {crit.get('path') or '(result)'} = "
                      f"{shown} (expected {how})")
        elif ctype == "record_field":
            actual = (record_after or {}).get(crit.get("field"))
            ok = (actual == crit.get("equals"))
            detail = f"record field '{crit.get('field')}' = {actual!r} (expected {crit.get('equals')!r})"
        else:
            detail = f"unknown criterion type '{ctype}' — skipped"
        results.append((ok, ctype, detail))
    return results


def try_delete(client, iri, label):
    if not iri:
        return
    status, _ = client.request("DELETE", iri)
    if status == 403:
        print(f"cleanup WARNING: no DELETE permission for {label} — remove it in the UI",
              file=sys.stderr)
    else:
        print(f"cleanup: deleted {label} (HTTP {status})")


def main():
    ap = argparse.ArgumentParser(description="Import-test a FortiSOAR playbook")
    ap.add_argument("playbook")
    ap.add_argument("--run", action="store_true", help="also execute the test plan")
    ap.add_argument("--test-plan", help="test plan JSON (required with --run)")
    ap.add_argument("--regen-uuids", action="store_true",
                    help="mint fresh UUIDs before import (for re-runs without cleanup)")
    ap.add_argument("--cleanup", action="store_true",
                    help="delete test record + imported workflow/collection afterwards")
    ap.add_argument("--allow-production", action="store_true")
    ap.add_argument("--allow-duplicates", action="store_true",
                    help="import even if a workflow with the same name already exists "
                         "(creates a NEW copy rather than updating)")
    ap.add_argument("--insecure", action="store_true")
    ap.add_argument("--host")
    ap.add_argument("--api-key")
    args = ap.parse_args()

    try:
        host, key, environment = load_config(args.host, args.api_key)
    except ConfigError as e:
        die(str(e))
    guard_environment(environment, args.allow_production, host)

    try:
        with open(args.playbook) as f:
            doc = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        die(f"cannot load {args.playbook}: {e}", code=1)
    if args.regen_uuids:
        doc = regen_uuids(doc)
        print("  regenerated all UUIDs for a fresh import")

    plan = None
    if args.run:
        if not args.test_plan:
            die("--run requires --test-plan <file>", code=1)
        with open(args.test_plan) as f:
            plan = json.load(f)

    client = FSRClient(host, key, insecure=args.insecure)

    # --- 0. duplicate guard -----------------------------------------------------
    names = doc_workflow_names(doc)
    if names:
        dups = {n: ws for n, ws in existing_workflows_by_name(client, names).items() if ws}
        if dups and not args.allow_duplicates:
            print("ERROR: a workflow with the same name already exists on the instance:",
                  file=sys.stderr)
            for n, ws in dups.items():
                for w in ws:
                    print(f"  - '{n}' ({w.get('uuid')}) active={w.get('isActive')}",
                          file=sys.stderr)
            print(file=sys.stderr)
            print("Re-importing now would create a DUPLICATE copy, and the collection",
                  file=sys.stderr)
            print("may get a random '(xxxxxx)' suffix because a soft-deleted record",
                  file=sys.stderr)
            print("still reserves the name. To UPDATE the existing playbook instead:",
                  file=sys.stderr)
            print("  * UI: Automation > Playbooks > Import > check 'Replace existing",
                  file=sys.stderr)
            print("    playbook collection' (matches by UUID).", file=sys.stderr)
            print("  * or purge the recycle bin (System > Recycle Bin) then re-import.",
                  file=sys.stderr)
            print("To proceed anyway and create a NEW copy, re-run with --allow-duplicates.",
                  file=sys.stderr)
            sys.exit(1)

    # --- 1. import -------------------------------------------------------------
    print(f"Importing {args.playbook} -> {host} ...")
    imported = import_playbook(client, doc)
    wf_uuid, wf_name, coll_iri = imported[0]
    found = find_workflow(client, wf_uuid, wf_name)
    if not found:
        print("  import POSTs succeeded but workflow not visible in list — aborting",
              file=sys.stderr)
        sys.exit(1)
    print(f"  import OK: workflow '{wf_name}' ({wf_uuid}), active={found.get('isActive')}")
    if not found.get("isActive"):
        print("  NOTE: workflow is INACTIVE — it can be imported but not triggered. "
              "Set isActive=true in the export or activate in the UI.")

    created_record_iri = None
    results = []
    incomplete = False

    # --- 2. execute test plan ---------------------------------------------------
    if plan:
        record_uuid = None
        if plan.get("existing_record"):
            record_uuid = plan["existing_record"].rstrip("/").split("/")[-1]
        elif plan.get("record_data") is not None:
            created_record_iri, record_uuid = create_test_record(
                client, plan.get("module", "alerts"), plan["record_data"])
            print(f"  test record created: {created_record_iri}")

        print(f"  triggering workflow (trigger type: {plan.get('trigger')}) ...")
        task_id = execute_workflow(client, wf_uuid, record_uuid, plan.get("params"))
        print(f"  task_id: {task_id}")

        wf_entry, entries = poll_execution(client, task_id)
        if wf_entry is None:
            print("  no execution record found within timeout — playbook may not have fired "
                  "(trigger filters? active? test data matches?).", file=sys.stderr)

        record_after = None
        if created_record_iri or plan.get("existing_record"):
            iri = created_record_iri or plan["existing_record"]
            status, record_after = client.get(iri)
            if status != 200:
                record_after = None

        wanted = [c.get("step") for c in plan.get("success_criteria", []) if c.get("type") == "step_output"]
        step_runs = fetch_step_runs(client, wf_entry, wanted)

        print("\n=== TEST RESULTS ===")
        results = evaluate_criteria(plan, wf_entry, step_runs, record_after)
        failed = 0
        for ok, ctype, detail in results:
            mark = "PASS" if ok else ("FAIL" if ok is False else "SKIP")
            if ok is False:
                failed += 1
            print(f"  [{mark}] {ctype}: {detail}")
        print(f"\n{len(results) - failed}/{len(results)} criteria passed")

        run_status = (wf_entry or {}).get("status")
        if run_incomplete(run_status):
            incomplete = True
            wf_doc = next((w for c in doc.get("data", []) for w in c.get("workflows", [])
                           if w.get("uuid") == wf_uuid), {})
            names = [s.get("name") for s in wf_doc.get("steps", [])]
            print(f"\n=== INCOMPLETE: run is {run_status!r}, not finished ===")
            print(f"  reached      : {', '.join(n for n in step_runs) or '(none)'}")
            print(f"  never reached: {', '.join(unreached_steps(names, step_runs)) or '(none)'}")
            print("  A Manual Input cannot be resumed over the API (PUT returns 200, the run stays")
            print("  awaiting). Ask the user to complete it once in the GUI; do NOT report the")
            print("  playbook as end-to-end tested.")

    # --- cleanup -----------------------------------------------------------------
    if args.cleanup:
        try_delete(client, created_record_iri, "test record")
        try_delete(client, f"/api/3/workflows/{wf_uuid}", f"workflow '{wf_name}'")
        try_delete(client, coll_iri, "collection")

    if plan and any(ok is False for ok, _, _ in results):
        sys.exit(1)
    if incomplete:
        sys.exit(2)


if __name__ == "__main__":
    main()
