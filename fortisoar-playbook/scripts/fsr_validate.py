#!/usr/bin/env python3
"""Static validator for FortiSOAR playbook JSON (automates the SKILL.md Step 4 checklist).

Usage:
  python3 fsr_validate.py <playbook.json> [--profile .fortisoar/instance-profile.json] [--strict]

Checks (ERROR = will break import/execution; WARN = likely problem):
  JSON validity, unique UUIDs, triggerStep, route integrity, reachability,
  stepType UUIDs vs step-types-quickref.md, string coordinates, End step,
  workflow parameters, condition branches, versions:[], placeholder IRIs,
  connector operation/params vs connector-operations.md catalog,
  and (if --profile given) installed connector / version / config-UUID binding.

  v2.9 runtime checks (silent failures — import fine, run green, do nothing);
  each message ends in a [tag]. Adapted from git-Jimit/fortisoar-playbook-builder
  (MIT, (c) 2026 Jimit Patel), reference/validation-checklist.md + pitfalls.md.
    ERROR: step-name ('?'), find-data, foreach-empty, decision-route, update-shape,
           find-limit-string, isnull-value, date-epoch (number)
    WARN : step-name (other punctuation), desc-length, subpb-args, step-ref, cycle,
           find-limit, date-epoch (timestamp()), vars-result, dead-config, parentstepid,
           parallel-index, code-banned, code-print, code-aliases, code-unquote,
           code-whole-record
  Severities were calibrated against 1,367 official playbooks: no ERROR check
  fires on official content.

  v2.10 connector binding (verified live on 8.0.1): an empty config ("" / "''" /
  absent) runs with the connector's default configuration, and a version that is
  not installed still runs (resolved by name). Both are WARN, not ERROR:
    WARN : config-default (skipped when the profile shows exactly one, default,
           config), version-drift

Exit code 1 if any ERROR (or, with --strict, any WARN), else 0.
"""

import argparse
import json
import os
import re
import sys

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUICKREF = os.path.join(SKILL_DIR, "reference", "step-types-quickref.md")
CATALOG = os.path.join(SKILL_DIR, "reference", "connector-operations.md")

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
IRI_RE = re.compile(r"^/api/3/workflow_step_types/([0-9a-f-]{36})$")
PARENT_TYPE = "ee73e569-2188-43fe-a7f0-1964ba82a4de"
CYOPS_UTILS_TYPE = "0109f35d-090b-4a2b-bd8a-94cbc3508562"
EXTERNAL_CONN_TYPE = "0bfed618-0316-11e7-93ae-92361f002671"
FIND_TYPE = "b593663d-7d13-40ce-a3a3-96dece928770"
UPDATE_TYPE = "b593663d-7d13-40ce-a3a3-96dece928722"
REF_TYPE = "74932bdc-b8b6-4d24-88c4-1a4dfbc524f3"
SETVAR_TYPE = "04d0cf46-b6a8-42c4-8683-60a7eaa69e8f"
START_TYPES = {  # trigger step types from quickref
    "f414d039-bb0d-4e59-9c39-a8f1e880b18a", "ea155646-3821-4542-9702-b246da430a8d",
    "9300bf69-5063-486d-b3a6-47eb9da24872", "b348f017-9a94-471f-87f8-ce88b6a7ad62",
    "df26c7a2-4166-4ca5-91e5-548e24c01b5f",
}
BUILTIN_CONNECTORS = {  # ship with platform; not in the GitHub catalog
    "cyops_utilities", "smtp", "ssh", "exchange", "slack", "mysql", "http",
    "code-snippet", "sentinelone", "whois-rdap",
}
REQUIRED_WORKFLOW_FIELDS = [
    "@type", "name", "isActive", "debug", "singleRecordExecution",
    "remoteExecutableFlag", "parameters", "synchronous", "collection",
    "versions", "triggerStep", "steps", "routes", "groups", "priority",
    "isEditable", "uuid", "owners", "isPrivate", "deletedAt", "recordTags",
    "aliasName", "tag", "description",
]

errors, warnings = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def load_valid_step_types():
    """All UUIDs in quickref except the 'NEVER use' section."""
    if not os.path.isfile(QUICKREF):
        return None
    valid, in_never = set(), False
    uuid_in_backticks = re.compile(r"`([0-9a-f-]{36})`")
    with open(QUICKREF) as f:
        for line in f:
            if line.startswith("## "):
                in_never = "NEVER use" in line
            if not in_never:
                valid.update(u for u in uuid_in_backticks.findall(line) if UUID_RE.match(u))
    return valid


def load_connector_catalog():
    """Parse connector-operations.md -> {slug: {version, ops: {op: {title, params}}}}."""
    if not os.path.isfile(CATALOG):
        return {}
    catalog, slug, version = {}, None, None
    row_re = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|[^|]*\|[^|]*\|\s*([^|]*?)\s*\|$")
    param_re = re.compile(r"`([^`]+)`\(([^)]*)\)")
    with open(CATALOG) as f:
        for line in f:
            m = re.match(r"^### `([^`]+)`", line)
            if m:
                slug, version = m.group(1), None
                catalog[slug] = {"version": None, "ops": {}}
                continue
            if slug:
                vm = re.match(r"^version (\S+)", line)
                if vm:
                    catalog[slug]["version"] = vm.group(1)
                    continue
                rm = row_re.match(line)
                if rm and rm.group(1) != "operation":
                    op, title, params_col = rm.group(1), rm.group(2).strip(), rm.group(3)
                    params = {p: ("REQ" in req) for p, req in param_re.findall(params_col)}
                    catalog[slug]["ops"][op] = {"title": title, "params": params}
    return catalog


def iri_uuid(iri):
    return iri.rstrip("/").split("/")[-1] if isinstance(iri, str) else None


def find_workflows(doc):
    if isinstance(doc, dict) and doc.get("type") == "workflow_collections":
        wfs = []
        for coll in doc.get("data", []):
            wfs.extend(coll.get("workflows", []))
        return wfs
    if isinstance(doc, dict) and doc.get("@type") == "Workflow":
        return [doc]
    return []


PLACEHOLDER_MARKERS = re.compile(r"TODO|PLACEHOLDER|REPLACE[_-]?ME|XXX", re.IGNORECASE)


def scan_placeholder_iris(obj, path="$"):
    """Flag TODO-style placeholder text inside /api/... IRIs.

    Only flags explicit placeholder markers — many legitimate IRIs end in
    non-UUID segments (/api/3/comments, /api/3/upsert/<module>, etc.).
    """
    if isinstance(obj, dict):
        for k, v in obj.items():
            scan_placeholder_iris(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            scan_placeholder_iris(v, f"{path}[{i}]")
    elif isinstance(obj, str) and obj.startswith("/api/") and PLACEHOLDER_MARKERS.search(obj):
        err(f"placeholder IRI at {path}: '{obj}'")


# --- v2.9 runtime checks (adapted from git-Jimit/fortisoar-playbook-builder, MIT) ---

STEP_NAME_RE = re.compile(r"^[A-Za-z0-9 _]+$")
STEP_REF_RE = re.compile(r"vars\.steps\.([A-Za-z0-9_]+)|vars\.steps\[\s*['\"]([^'\"]+)['\"]\s*\]")
DATE_FIELD_RE = re.compile(r"date|time|seen|dueby|_at$|At$", re.IGNORECASE)
JINJA_RE = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.DOTALL)
PY_STRING_RE = re.compile(r"('''|\"\"\")(?:.|\n)*?\1|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"")
PY_COMMENT_RE = re.compile(r"#[^\n]*")
BANNED_BUILTINS = ("set", "any", "all", "enumerate", "sum", "type", "eval", "exec", "open",
                   "reversed", "map", "filter", "max", "min")
BANNED_CALL_RE = re.compile(r"(?<![\w.])(" + "|".join(BANNED_BUILTINS) + r")\s*\(|\blambda\b")
PRINT_RE = re.compile(r"(?<![\w.])print\s*\(")
ISINSTANCE_LIST_RE = re.compile(r"\bisinstance\s*\([^\n]*?,\s*(?:\([^)\n]*?)?(?<![\w.])list\s*[,)]")
PRINT_DUMPS_RE = re.compile(r"(?<![\w.])print\s*\(\s*json\.dumps\s*\(")
ENSURE_ASCII_OFF_RE = re.compile(r"ensure_ascii\s*=\s*False")
DUNDER_RE = re.compile(r"__\w+__")
ALIASES_RE = re.compile(r"\btrue\s*,\s*false\s*,\s*null\s*=")
WHOLE_RECORD_RE = re.compile(
    r"vars\.input\.records(?:\[\s*\d+\s*\])?(?:\.sourcedata|\[\s*['\"]sourcedata['\"]\s*\])?\s*(?:\||\}\})")
CONFIG_STEP_RE = re.compile(r"config|setting|constant", re.IGNORECASE)


def ref_key(name):
    """FortiSOAR exposes a step as vars.steps.<name with non-alphanumerics as '_'>."""
    return re.sub(r"[^A-Za-z0-9_]", "_", name or "")


def strings_in(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from strings_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings_in(v)
    elif isinstance(obj, str):
        yield obj


def values_of_key(obj, key):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from values_of_key(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from values_of_key(v, key)


def iter_filters(filters):
    for f in filters or []:
        if isinstance(f, dict):
            yield f
            yield from iter_filters(f.get("filters"))


def python_tokens(code):
    """Code with Jinja, string literals and comments removed — what the sandbox parses."""
    return PY_COMMENT_RE.sub("", PY_STRING_RE.sub("''", JINJA_RE.sub("None", code)))


def find_cycle(step_by_uuid, adj):
    state = {}
    for root in step_by_uuid:
        stack = [(root, iter(adj.get(root, [])))]
        if state.get(root):
            continue
        state[root] = 1
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                state[node] = 2
                stack.pop()
            elif nxt in step_by_uuid:
                if state.get(nxt) == 1:
                    return step_by_uuid[nxt].get("name", "?")
                if not state.get(nxt):
                    state[nxt] = 1
                    stack.append((nxt, iter(adj.get(nxt, []))))
    return None


def check_code_snippet(label, code):
    toks = python_tokens(code)
    banned = sorted({m.group(1) or "lambda" for m in BANNED_CALL_RE.finditer(toks)})
    missing = [b for b in banned if b != "lambda"]
    if missing:
        warn(f"{label}: code snippet uses {missing} — not defined in the sandbox (NameError, "
             f"verified 8.0.1; use loops / dict-as-set / sorted) [code-banned]")
    if "lambda" in banned:
        warn(f"{label}: code snippet uses lambda — works on 8.0.1 but reported rejected on "
             f"8.0.0; use def [code-banned]")
    if ISINSTANCE_LIST_RE.search(toks):
        warn(f"{label}: bare isinstance(x, list) — in the sandbox 'list' is a function, so it "
             f"raises TypeError (verified 8.0.1); use builtins.list [code-isinstance-list]")
    if "{{" in code and PRINT_DUMPS_RE.search(toks) and not ENSURE_ASCII_OFF_RE.search(toks):
        warn(f"{label}: prints json.dumps(...) of rendered data without ensure_ascii=False — "
             f"emoji become \\ud83d escapes and the step fails with a bare 500 (verified 8.0.1; "
             f"fine if the data is scrubbed of chars above U+FFFF) [code-ascii]")
    n_print = len(PRINT_RE.findall(toks))
    if n_print != 1:
        warn(f"{label}: code snippet has {n_print} print() calls — exactly one "
             f"print(json.dumps(...)) is the step output [code-print]")
    if "{{" in code and not ALIASES_RE.search(code):
        warn(f"{label}: code snippet renders Jinja but lacks 'true, false, null = True, False, None' "
             f"(rendered JSON literals raise NameError) [code-aliases]")
    if "urlencode" in code and re.search(r"\bunquote\s*\(", code):
        warn(f"{label}: urlencode is decoded with unquote — use unquote_plus "
             f"(spaces arrive as '+') [code-unquote]")
    for block in JINJA_RE.findall(code):
        if WHOLE_RECORD_RE.search(block):
            warn(f"{label}: whole record / sourcedata rendered into code ({block[:60]}) — pass only "
                 f"the fields needed (large records fail with a bare 500) [code-whole-record]")
            break


def check_runtime(wf, tag, steps, step_by_uuid, adj, wf_by_uuid):
    desc = wf.get("description") or ""
    if len(desc) > 255:
        warn(f"{tag}: description is {len(desc)} chars — reported as an import failure on 8.0.0, "
             f"though official content exceeds 255; keep it short [desc-length]")

    cyc = find_cycle(step_by_uuid, adj)
    if cyc:
        warn(f"{tag}: route cycle through step '{cyc}' — use do_until / for_each for retries "
             f"[cycle]")

    known_refs = {ref_key(s.get("name")) for s in steps}
    find_refs = {ref_key(s.get("name")) for s in steps if s.get("stepType", "").endswith(FIND_TYPE)}
    parallel_refs = {ref_key(s.get("name")) for s in steps
                     if isinstance((s.get("arguments") or {}).get("for_each"), dict)
                     and s["arguments"]["for_each"].get("parallel")}

    for s in steps:
        name = s.get("name", "?")
        label = f"{tag}: step '{name}'"
        st_uuid = iri_uuid(s.get("stepType", ""))
        args = s.get("arguments") or {}
        if not isinstance(args, dict):
            continue

        if "?" in name:
            err(f"{label}: '?' in a step name is rejected by FortiSOAR [step-name]")
        elif not STEP_NAME_RE.match(name):
            warn(f"{label}: punctuation in step name — use letters, digits, spaces and '_' so "
                 f"vars.steps.<Name> stays predictable [step-name]")

        texts = list(strings_in(args))
        dunders = sorted({d for t in texts for b in JINJA_RE.findall(t) for d in DUNDER_RE.findall(b)})
        if dunders:
            warn(f"{label}: Jinja uses {dunders} — dunder names fail with CS-WF-45 "
                 f"(verified 8.0.1) [jinja-dunder]")
        bad_refs = set()
        for t in texts:
            for m in STEP_REF_RE.finditer(t):
                ref = m.group(1) or ref_key(m.group(2))
                if ref not in known_refs:
                    bad_refs.add(ref)
            for ref in find_refs:
                if re.search(r"vars\.steps\." + ref + r"(?:\s*\|\s*default\([^)]*\))?\s*\)?\s*"
                             r"(?:\.data\b|\[\s*['\"]data['\"]\s*\])", t):
                    err(f"{label}: reads vars.steps.{ref}.data — Find Records returns the list "
                        f"itself, so .data is always empty [find-data]")
            for ref in parallel_refs:
                direct = re.search(r"vars\.steps\." + ref + r"\s*\[\s*(?!['\"])", t)
                aliases = re.findall(r"^\s*(\w+)\s*=.*vars\.steps\." + ref + r"\b", t, re.MULTILINE)
                if direct or any(re.search(r"\b" + a + r"\s*\[\s*(?!['\"])", t) for a in aliases):
                    warn(f"{label}: indexes results of parallel for_each '{ref}' by position — "
                         f"parallel results arrive in completion order; match on a key "
                         f"[parallel-index]")
        for ref in sorted(bad_refs):
            warn(f"{label}: vars.steps.{ref} matches no step in this playbook "
                 f"(names map spaces/punctuation to '_') [step-ref]")

        outside_sv = {k: v for k, v in args.items() if k != "step_variables"}
        if any(re.search(r"\bvars\.result\b", t) for t in strings_in(outside_sv)):
            warn(f"{label}: reads vars.result outside step_variables — that is whichever step ran "
                 f"last, so it breaks when a step is inserted or branches converge; prefer "
                 f"vars.steps.<Name> [vars-result]")

        fe = args.get("for_each")
        if isinstance(fe, dict) and not str(fe.get("item") or "").strip():
            err(f"{label}: for_each with empty 'item' — fails at run time with CS-WF-3 "
                f"[foreach-empty]")

        if isinstance(args.get("conditions"), list):
            targets = set(adj.get(s.get("uuid"), []))
            for cond in args["conditions"]:
                cu = iri_uuid(cond.get("step_iri", "")) if isinstance(cond, dict) else None
                if cu in step_by_uuid and cu not in targets:
                    err(f"{label}: condition '{cond.get('option')}' targets "
                        f"'{step_by_uuid[cu].get('name')}' but no route connects them "
                        f"[decision-route]")

        if st_uuid == UPDATE_TYPE and "query" in args and "module" in args:
            err(f"{label}: has Find Records arguments (query + module) on the Update Record "
                f"stepType ...722 — Find Records is ...770 [update-shape]")

        query = args.get("query")
        if isinstance(query, dict) and "module" in args:
            limit = query.get("limit")
            if isinstance(limit, str) and "{{" in limit:
                err(f"{label}: query.limit is a Jinja string — ignored, step returns 30 rows "
                    f"[find-limit-string]")
            elif isinstance(limit, int) and limit > 30 and "$limit=" not in str(args["module"]):
                warn(f"{label}: query.limit={limit} but module has no '?$limit={limit}' — "
                     f"only 30 rows come back [find-limit]")
            for f in iter_filters(query.get("filters")):
                op = f.get("operator")
                boolean_isnull = op == "isnull" and str(f.get("value")).lower() in ("true", "false")
                if op in ("isnull", "isnotnull") and "value" in f and not boolean_isnull:
                    err(f"{label}: '{op}' filter on '{f.get('field')}' carries a 'value' key — "
                        f"the API returns 400 (omit it; only isnull accepts \"true\"/\"false\") "
                        f"[isnull-value]")
                val, field = f.get("value"), str(f.get("field") or "")
                if DATE_FIELD_RE.search(field):
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        err(f"{label}: date filter on '{field}' uses an epoch number — the API "
                            f"needs an ISO string (DriverException 400) [date-epoch]")
                    elif isinstance(val, str) and "timestamp()" in val:
                        warn(f"{label}: date filter on '{field}' renders timestamp() — the API "
                             f"needs an ISO string, e.g. arrow.utcnow().shift(days=-7).isoformat() "
                             f"[date-epoch]")

        if st_uuid == REF_TYPE:
            child = wf_by_uuid.get(iri_uuid(args.get("workflowReference", "")))
            if child is not None:
                passed = set(args["arguments"]) if isinstance(args.get("arguments"), dict) else set()
                declared = set(child.get("parameters") or [])
                for p in sorted(passed - declared):
                    warn(f"{label}: passes '{p}' but child '{child.get('name')}' does not declare it "
                         f"in parameters — likely a renamed or misspelled argument [subpb-args]")
                for p in sorted(declared - passed):
                    warn(f"{label}: child '{child.get('name')}' declares '{p}' but it is not passed "
                         f"[subpb-args]")

        for pid in values_of_key(args, "parentstepid"):
            if isinstance(pid, str) and "{{" not in pid and iri_uuid(pid) not in step_by_uuid:
                warn(f"{label}: parentstepid points at a step not in this playbook "
                     f"(copied from another playbook?) [parentstepid]")

        if args.get("connector") == "code-snippet":
            code = (args.get("params") or {}).get("python_function")
            if isinstance(code, str):
                check_code_snippet(label, code)

        if st_uuid == SETVAR_TYPE and CONFIG_STEP_RE.search(name):
            others = [t for o in steps if o is not s for t in strings_in(o.get("arguments"))]
            for key in args:
                if key == "step_variables":
                    continue
                pat = re.compile(r"vars\.(?:steps\.\w+\.)?" + re.escape(key) + r"\b|\[\s*['\"]"
                                 + re.escape(key) + r"['\"]\s*\]")
                if not any(pat.search(t) for t in others):
                    warn(f"{label}: config key '{key}' is never read — changing it has no effect "
                         f"[dead-config]")


def check_workflow(wf, idx, valid_types, catalog, profile, wf_by_uuid=None):
    tag = f"workflow[{idx}] '{wf.get('name', '?')}'"

    for field in REQUIRED_WORKFLOW_FIELDS:
        if field not in wf:
            err(f"{tag}: missing required field '{field}'")
    if wf.get("versions") != []:
        err(f"{tag}: 'versions' must be [] (never embed snapshots)")

    steps = [s for s in wf.get("steps", []) if isinstance(s, dict)]
    routes = [r for r in wf.get("routes", []) if isinstance(r, dict)]
    groups = [g for g in wf.get("groups", []) if isinstance(g, dict)]
    for kind, raw in (("steps", wf.get("steps")), ("routes", wf.get("routes")),
                      ("groups", wf.get("groups"))):
        if not isinstance(raw, list):
            err(f"{tag}: '{kind}' must be a list")
        elif len(raw) != len({"steps": steps, "routes": routes, "groups": groups}[kind]):
            err(f"{tag}: '{kind}' contains non-object entries")
    step_by_uuid = {s.get("uuid"): s for s in steps}

    # --- UUID uniqueness -----------------------------------------------------
    seen = {}
    for kind, objs in [("workflow", [wf]), ("step", steps), ("route", routes), ("group", groups)]:
        for o in objs:
            u = o.get("uuid")
            if not u:
                err(f"{tag}: {kind} missing uuid")
                continue
            if u in seen:
                err(f"{tag}: duplicate uuid {u} ({seen[u]} and {kind} '{o.get('name', '?')}')")
            seen[u] = f"{kind} '{o.get('name', '?')}'"

    # --- triggerStep ----------------------------------------------------------
    trigger_uuid = iri_uuid(wf.get("triggerStep", ""))
    if trigger_uuid not in step_by_uuid:
        err(f"{tag}: triggerStep IRI does not match any step uuid")
    elif valid_types is not None:
        st = step_by_uuid[trigger_uuid]
        m = IRI_RE.match(st.get("stepType", ""))
        if m and m.group(1) not in START_TYPES:
            warn(f"{tag}: triggerStep '{st.get('name')}' stepType is not a known trigger type")

    # --- routes + reachability ------------------------------------------------
    adj = {}
    for r in routes:
        src, tgt = iri_uuid(r.get("sourceStep", "")), iri_uuid(r.get("targetStep", ""))
        if src not in step_by_uuid:
            err(f"{tag}: route '{r.get('name', '?')}' sourceStep not a real step")
        if tgt not in step_by_uuid:
            err(f"{tag}: route '{r.get('name', '?')}' targetStep not a real step")
        adj.setdefault(src, []).append(tgt)
    reachable = set()
    stack = [trigger_uuid] if trigger_uuid in step_by_uuid else []
    while stack:
        cur = stack.pop()
        if cur in reachable:
            continue
        reachable.add(cur)
        stack.extend(adj.get(cur, []))
    for s in steps:
        if s.get("uuid") not in reachable:
            err(f"{tag}: step '{s.get('name', '?')}' is unreachable from trigger")

    # --- per-step checks ------------------------------------------------------
    end_found = False
    for s in steps:
        name = s.get("name", "?")
        st_iri = s.get("stepType", "")
        m = IRI_RE.match(st_iri)
        if not m:
            err(f"{tag}: step '{name}' stepType is not a full /api/3/workflow_step_types/ IRI")
            st_uuid = None
        else:
            st_uuid = m.group(1)
            if st_uuid == PARENT_TYPE:
                err(f"{tag}: step '{name}' uses parent stepType {PARENT_TYPE} (never usable)")
            elif valid_types is not None and st_uuid not in valid_types:
                err(f"{tag}: step '{name}' stepType UUID {st_uuid} not in step-types-quickref.md "
                    f"(typo? check character-by-character)")

        for coord in ("top", "left"):
            if not isinstance(s.get(coord), str):
                err(f"{tag}: step '{name}' '{coord}' must be a string, got {type(s.get(coord)).__name__}")

        args = s.get("arguments", {}) or {}
        if st_uuid == CYOPS_UTILS_TYPE and args.get("operation") == "no_op":
            end_found = True

        # Condition steps: step_iri targets must exist
        for cond in args.get("conditions", []) or []:
            cu = iri_uuid(cond.get("step_iri", ""))
            if cu not in step_by_uuid:
                err(f"{tag}: condition in step '{name}' points at unknown step_iri {cu}")
        if "conditions" in args and isinstance(args["conditions"], list):
            if not any(c.get("default") for c in args["conditions"]):
                warn(f"{tag}: condition step '{name}' has no default branch")

        # Connector steps
        connector = args.get("connector")
        if connector:
            check_connector_step(tag, name, st_uuid, args, catalog, profile)

    if not end_found:
        warn(f"{tag}: no End step (cyops_utilities / no_op) — official guidance is to "
             f"terminate every path in an End step, though FortiSOAR tolerates its absence")

    # --- parameters vs start step --------------------------------------------
    params = set(wf.get("parameters", []) or [])
    if params and trigger_uuid in step_by_uuid:
        start_args = step_by_uuid[trigger_uuid].get("arguments", {}) or {}
        sv = (start_args.get("step_variables") or {}).get("input") or {}
        exposed = set((sv.get("params") or {}).keys())
        exposed |= set((start_args.get("inputVariables") or {}).keys()
                       if isinstance(start_args.get("inputVariables"), dict) else [])
        missing = params - exposed
        if missing:
            warn(f"{tag}: workflow parameters {sorted(missing)} not exposed on start step "
                 f"(step_variables.input.params / inputVariables)")

    check_runtime(wf, tag, steps, step_by_uuid, adj, wf_by_uuid or {})
    scan_placeholder_iris(wf)


def check_connector_step(tag, step_name, st_uuid, args, catalog, profile):
    connector = args.get("connector")
    label = f"{tag}: step '{step_name}' (connector '{connector}')"

    if st_uuid == EXTERNAL_CONN_TYPE:
        if args.get("config") in (None, "", "''"):
            # Verified on 8.0.1: "" and "''" run with the connector's default config.
            cfgs = [c for c in (profile or {}).get("configs", []) if c.get("connector") == connector]
            if not profile:
                why = "no instance profile to confirm a single default config"
            elif len(cfgs) != 1 or not cfgs[0].get("default"):
                why = f"instance has {len(cfgs)} config(s) for it" + (
                    "" if any(c.get("default") for c in cfgs) else ", none marked default")
            else:
                why = None
            if why:
                warn(f"{label}: empty 'config' runs with the default configuration ({why}) — "
                     f"pin a config UUID for response actions or multi-config connectors "
                     f"[config-default]")
        if "name" not in args:
            warn(f"{label}: external connector step missing display 'name'")

    # --- catalog checks (3rd-party connectors only) ---------------------------
    if connector in BUILTIN_CONNECTORS:
        pass  # ops not fully catalogued; rely on profile/live test
    elif connector in catalog:
        entry = catalog[connector]
        op = args.get("operation")
        if op not in entry["ops"]:
            err(f"{label}: operation '{op}' not in catalog "
                f"(have: {', '.join(sorted(entry['ops'])[:8])}...)")
        else:
            op_entry = entry["ops"][op]
            if args.get("operationTitle") and args["operationTitle"] != op_entry["title"]:
                err(f"{label}: operationTitle '{args['operationTitle']}' != catalog title "
                    f"'{op_entry['title']}'")
            known = set(op_entry["params"])
            used = set((args.get("params") or {}).keys())
            for p in sorted(used - known):
                warn(f"{label}: param '{p}' not in catalog for operation '{op}'")
            for p in sorted(p for p, req in op_entry["params"].items() if req):
                if p not in used:
                    err(f"{label}: required param '{p}' missing for operation '{op}'")
        if entry["version"] and args.get("version") and args["version"] != entry["version"]:
            warn(f"{label}: version '{args['version']}' != catalog version '{entry['version']}'")
    else:
        warn(f"{label}: connector not in catalog and not a known built-in — verify slug")

    # --- instance profile checks ----------------------------------------------
    if profile:
        installed = {c["name"]: c for c in profile.get("connectors", [])}
        configs = profile.get("configs", [])
        if connector not in BUILTIN_CONNECTORS and connector not in installed:
            err(f"{label}: connector '{connector}' is NOT INSTALLED on the profiled instance")
        elif connector in installed and args.get("version"):
            inst_ver = installed[connector].get("version")
            if inst_ver and args["version"] != inst_ver:
                warn(f"{label}: version '{args['version']}' != installed '{inst_ver}' — runs "
                     f"anyway (connector resolved by name), but use the installed version "
                     f"[version-drift]")
        cfg_uuid = args.get("config")
        if cfg_uuid and UUID_RE.match(str(cfg_uuid)):
            match = [c for c in configs if c.get("uuid") == cfg_uuid]
            if not match:
                err(f"{label}: config UUID {cfg_uuid} not found in instance configs")
            elif match[0].get("connector") not in (None, connector):
                err(f"{label}: config '{match[0].get('name')}' belongs to connector "
                    f"'{match[0].get('connector')}', not '{connector}'")


def validate(doc, profile=None):
    """Validate a loaded document; returns (errors, warnings). Used by the tests."""
    del errors[:], warnings[:]
    valid_types = load_valid_step_types()
    catalog = load_connector_catalog()
    workflows = find_workflows(doc)
    wf_by_uuid = {w.get("uuid"): w for w in workflows}
    for i, wf in enumerate(workflows):
        check_workflow(wf, i, valid_types, catalog, profile, wf_by_uuid)
    return list(errors), list(warnings)


def main():
    ap = argparse.ArgumentParser(description="Validate FortiSOAR playbook JSON")
    ap.add_argument("playbook")
    ap.add_argument("--profile", help="path to instance-profile.json (enables live-instance checks)")
    ap.add_argument("--strict", action="store_true",
                    help="treat warnings as errors (the delivery bar: 0 errors, 0 warnings)")
    args = ap.parse_args()

    try:
        with open(args.playbook) as f:
            doc = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: cannot load {args.playbook}: {e}", file=sys.stderr)
        sys.exit(1)

    profile = None
    if args.profile:
        try:
            with open(args.profile) as f:
                profile = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            warn(f"could not load profile {args.profile}: {e} — skipping instance checks")

    workflows = find_workflows(doc)
    if not workflows:
        print("ERROR: no Workflow found (expected Shape A collection export or Shape B bare workflow)",
              file=sys.stderr)
        sys.exit(1)

    valid_types = load_valid_step_types()
    if valid_types is None:
        warn("step-types-quickref.md not found — skipping stepType whitelist checks")
    catalog = load_connector_catalog()
    if not catalog:
        warn("connector-operations.md not found — skipping connector catalog checks")

    wf_by_uuid = {w.get("uuid"): w for w in workflows}
    for i, wf in enumerate(workflows):
        check_workflow(wf, i, valid_types, catalog, profile, wf_by_uuid)

    for w in warnings:
        print(f"WARN : {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s) across {len(workflows)} workflow(s)")
    sys.exit(1 if errors or (args.strict and warnings) else 0)


if __name__ == "__main__":
    main()
