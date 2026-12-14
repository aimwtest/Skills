# Pitfalls — playbooks that import, run green, and are wrong

Every entry is a failure where the playbook **imported cleanly, finished without
error, and produced a plausible result**. Nobody investigates a green run, so
these outlive crashes.

`fsr_validate.py` catches the ones marked **Validator: `[tag]`**. The rest need a
human read — walk this file before delivery (checklist at the end).

Source: adapted from [git-Jimit/fortisoar-playbook-builder](https://github.com/git-Jimit/fortisoar-playbook-builder)
`reference/pitfalls.md`, `triggers.md`, `conventions.md` (MIT, © 2026 Jimit Patel).
His measurements were taken on FortiSOAR 8.0.0; entries marked **(corpus)** were
re-checked against the 1,367 official playbooks and corrected where they disagreed.
Lines starting **8.0.1:** record what throwaway probe playbooks measured on the
8.0.1 dev instance (build 8.0.1-6095, 2026-12-14); where they differ from Jimit's
8.0.0 results, both are kept.

## Contents

- Input data: 1–9
- Wiring and references: 10–18
- Loops: 19–21
- Queries, limits, dates: 22–25
- Triggers and write-back: 26–30
- Verdict quality: 31–34
- Testing: 35–37
- Code Snippet sandbox: 38
- Pre-delivery checklist

---

## Input data

### 1. A scheduled playbook receives no record

Schedules use the Referenced trigger (`b348f017-...`) with `referenceid: null`, so
`vars.input.records` is empty. Every `vars.input.records[0]...` renders nothing and
the run completes green having done nothing.
**Fix:** the first real step of a scheduled playbook finds its own data (Find
Records or a connector query).

### 2. `sourcedata` is often a JSON string, and a string has no fields

Ingestion playbooks commonly store `sourcedata` with `| toJSON`. Then `sd.body`,
`sd.headers` and `sd is mapping` yield nothing — an empty extraction, no error.

```
{% set sd = vars.input.records[0].sourcedata %}
{% set sd = sd if sd is mapping else (sd | default('{}', true)) | toDict %}
```

Expect the shape to change after creation too: FortiSIEM-ingested alerts first
hold `incident_data` only, later `{"incident_data": {...}, "associated_events": [...]}`
(the key is `associated_events`, not `events`). An on-create playbook can see either.

### 3. A nested-object field renders as the string `Array`

If a record field holds a nested object (not a JSON string), every Jinja reference
to it — `{{ r.sourcedata }}`, `| safe`, a Set Variable copy, a re-fetch — renders
the five characters `Array`. Real integrations store JSON strings, so this mostly
bites **test data**.
**Fix:** seed test alerts with `"sourcedata": json.dumps(...)`. If extraction
returns zero from a record you know is loaded, print the injected value first.

### 4. JSON `null` survives `default('')`

`default(x)` only replaces *undefined*. A field that exists with value `null`
renders as `None` (a string in output, a `NameError` in code). Use the boolean form
for every optional field from a record or connector reply:

```
{{ r.ticketId | default('', true) }}
```

**8.0.1:** verified — `{{ null | default('X') }}` stays `null`; `default('X', true)` gives `X`.

### 5. An undefined value passes `is sequence` and `is iterable`

`x.missing is sequence` is **true** in Jinja, so this guard lets a missing list
through and `[:50]` then raises `UndefinedError`:

```
{% set evs = sd.associated_events if sd.associated_events is sequence else [] %}   {# WRONG #}
{% set v = sd.associated_events %}
{% set evs = v if (v is defined and v is iterable and v is not string and v is not mapping) else [] %}
```

**8.0.1:** verified — an undefined value is `sequence` and `iterable`, not `defined`.

### 6. A code snippet that renders the whole record fails with a bare 500

`{{ vars.input.records[0].sourcedata | tojson }}` puts every byte into the
code-snippet request. A 2.3 MB phishing alert (inline base64 images) failed with
only `500 Server Error ... /integration/execute/` — no traceback. Build a trimmed
dict in Jinja with only what the code reads, cap long text
(`(b.text | default('', true) | string)[:50000]`), and keep the **rendered**
snippet under ~150 KB. Threat-intel loop results bloat the same way (VirusTotal
`last_analysis_results` has ~90 engines) — see `connector-responses.md`.
Validator: `[code-whole-record]`.
**8.0.1:** a 200 KB snippet ran fine, so the ceiling sits somewhere between
200 KB and 2.3 MB. Treat ~150 KB as a safe budget, not a measured limit.

### 7. `urlencode` turns spaces into `+` — decode with `unquote_plus`

The robust way to inject free text into code:

```python
from urllib.parse import unquote_plus
X = json.loads(unquote_plus("{{ v | tojson | urlencode }}"))
```

With `unquote`, `+` stays a `+` and `json.loads` fails on the first space.
Validator: `[code-unquote]`.

### 8. Emoji in snippet data make the step fail with a bare 500

`tojson` escapes characters above U+FFFF as surrogate pairs; after the round trip a
lone surrogate cannot be stored and the step fails with a bare 500.

**8.0.1:** narrowed down — emoji in the *input* are fine (rendered literally or via
`tojson | urlencode`). The 500 happens only when the *output* carries them as
`\ud83d\ude00` escapes, which is what `print(json.dumps(x))` does by default.
Same data with `json.dumps(x, ensure_ascii=False)`, a plain `print(x)`, or
non-emoji escapes like `\u00e9`/`\u4e2d` all succeed. So the simplest fix is:

```python
print(json.dumps(result, ensure_ascii=False))
```

Validator: `[code-ascii]`.

Or scrub decoded data before use and before printing (keeps accented, CJK, Arabic
text):

```python
def scrub(o):
    if isinstance(o, builtins.dict):
        out_ = {}
        for k_ in o:
            out_[scrub(k_)] = scrub(o[k_])
        return out_
    if isinstance(o, builtins.list):
        return [scrub(x_) for x_ in o]
    if isinstance(o, builtins.str):
        return "".join([ch for ch in o if not (0xD800 <= ord(ch) <= 0xDFFF or ord(ch) > 0xFFFF or ord(ch) == 0)])
    return o
```

### 9. Strip control characters before extracting indicators

Regex extraction over raw text swallowed `https://...ReportMessage\r\nDISCLAIMER:`
as one "URL" and sent it to threat intel. Replace `\r`/`\n` with spaces before
matching; reject candidates containing whitespace, `\` or control characters.
Prefer `cyops_utilities` `extract_artifacts_new` (`private_whitelist: true`,
`extract_defang_indicators: true`) over hand-written regexes.

---

## Wiring and references

### 10. Find Records has no `.data`, and `default([])` hides it

Find Records returns its list **directly** at `vars.steps.<Name>`;
`vars.steps.<Name>.data` is undefined and `| default([])` turns that into a clean
empty list — the playbook takes its "nothing found" branch and finishes green.
Connector steps are the opposite: they *do* carry `.data`.
Some instances wrap loop/Find output as `{"result": [...], "status": ...}`; this
reads both:

```
(X.result if (X is mapping and X.result is defined) else X) | default([], true)
```

Validator: `[find-data]`.
**8.0.1:** verified — the step is a bare list (`is mapping` false, `| length` 5),
`.data is defined` false, `.data | default([]) | length` 0.

### 11. A skipped step makes its own reference an error

A step with `when` false never runs, so `vars.steps.<Name>` is undefined and
`.data` on it fails to render. Guard every step that is conditional, switchable,
or deletable:

```
(vars.steps.AbuseIPDB_Lookup | default({}, true)).data | default({}, true)
```

**8.0.1:** not reproduced as an error — a skipped step *is* defined (as `{}`), and
the unguarded `{{ vars.steps.Skip_Me.data.x }}` rendered `""` and the step finished.
That is the silent version of the same bug, so keep the guard; it also makes the
fallback value explicit instead of an empty string.

### 12. A converging step cannot read a branch-local step

When branches converge on one Update Record step, an expression naming a step
that ran on only one branch writes an **empty string** on the other — `default()`
does not rescue it because the whole chain is undefined.
**Fix:** a converging step names only steps that run on every incoming branch;
otherwise give each branch its own writer.

### 13. `vars.result` is whichever step ran last **(corpus)**

Jimit documents `vars.result` as "only the current step's output inside its own
`step_variables`". The official playbooks disagree: 44 of them read `vars.result`
in the step *after* a connector (e.g. a "Set Result" Set Variable) and it holds that
previous step's output. It works — until someone inserts a step, or branches
converge, and it silently reads the wrong step. Prefer `vars.steps.<Name>`.
Validator: `[vars-result]` (WARN).
**8.0.1:** verified — in a Set Variable after a Find Records step, `vars.result`
held that Find's 5 rows.

### 14. A Configuration value nothing reads is worse than none

A Set Variable holds `malicious_threshold = 10`; the scoring snippet says
`threshold = 10`. Changing the config changes nothing. One generated playbook had
all three config values shadowed by literals. Read every config value where it is
used — scalars quoted and cast, objects bare:

```python
threshold = int("{{ vars.malicious_threshold }}")
enabled = "{{ vars.enabled_types | default('ip') }}".lower()
```

The validator only checks that the key is referenced; read the snippet for a
hard-coded duplicate. Validator: `[dead-config]` (steps named Config/Settings/Constant).

### 15. The Jinja loop and the code that reads it drift apart

The loop builds `{"value": ..., "ticket_missing": ...}`; the code reads
`record['ticket']` → `KeyError`, run stops. After writing the loop, list its keys
and check every access against them; use `.get(key, default)` on record-derived data.

### 16. Cloning and copying keep foreign references

- A cloned step keeps the original's name inside its `step_variables`,
  `for_each.item`, `operation` and `version` — check it references itself.
- Copying a playbook for another client: regenerate **only its own** ids —
  collection, workflow, step and route uuids, plus `triggerStep`, `sourceStep`,
  `targetStep`, decision/manual-input/timeout `step_iri`. Never touch `stepType`,
  `workflowReference`, connector `config`, picklist/tag IRIs, `priority`.
  A blanket remap rewrote every `stepType` to ids that exist nowhere.
- Importing the original export again **overwrites** the original (same uuid).
- A copied Manual Input keeps `parentstepid` pointing into the old playbook —
  delete the key; FortiSOAR sets it on import. Validator: `[parentstepid]`.

### 17. Sub-playbook argument names differ between clients

Two clients' "Domain Block" children take `DomianList` + `Ticket` and
`Domain_List` + `Ticket_id`. A mismatched name is not rejected; the child gets an
empty value and succeeds having blocked nothing. Read the child's `parameters`
before wiring a Reference step, and re-check when adapting for another client.
(Official playbooks do pass undeclared arguments, so this is a WARN, not an
import error.) Validator: `[subpb-args]` when the child is in the same file.

### 18. Routing must test the same value the verdict uses

A playbook computed its verdict from a per-entity score but routed on the old
estate-wide total — the verdict said dismiss, the route alerted anyway. The
Decision expression must name the field the verdict logic produced.

---

## Loops

### 19. An empty `for_each` block kills the step

`"for_each": {"item": "", "parallel": false, "condition": ""}` fails with
`CS-WF-3: Invalid format of value for for_each loop ''`. It does not skip. A step
that does not loop has **no** `for_each` key. Validator: `[foreach-empty]`.
**8.0.1:** verified — same `CS-WF-3` message; the playbook run fails.

### 20. Parallel `for_each` results arrive in completion order

Aligning parallel results to inputs by index attaches each enrichment to the wrong
item. Measured, 10 IPs through AbuseIPDB: **6 of 10 wrong** — `8.8.8.8` scored 100,
a host with 984 abuse reports scored 0 — and the totals still looked right.
Either join on a value the reply echoes (AbuseIPDB `data.ipAddress`, VirusTotal
`data.id`; table in `connector-responses.md`), or set `"parallel": false`.
Validator: `[parallel-index]`.
**8.0.1:** verified with FortiGuard over 10 indicators — parallel returned
`1.1.1.1, google.com, microsoft.com, 8.8.8.8, …` for input
`8.8.8.8, 1.1.1.1, 185.220.101.34, …`; sequential kept input order exactly.

### 21. `sorted()` on tuples crashes on equal first values

`sorted([(t, {...}), (t, {...})])` compares the dicts → `TypeError`. Events often
share a timestamp, so it fails on real data and passes on samples. Add a unique
tie-breaker: `(ev_time(ev), i, ev)`.
**8.0.1:** verified in the snippet sandbox (`'<' not supported between ... 'dict'`).
Note `enumerate` is not available there — keep your own counter for `i`.

---

## Queries, limits, dates

### 22. The page size lives in `module`, not `query.limit`

Measured against a module of 550 records:

| `module` | `query.limit` | rows |
|---|---|---|
| `alerts` | 5 / 30 / 1000 | **30** |
| `alerts?$limit=200` | 200 | 200 |
| `alerts?$limit=1000` | 1000 | 550 |

Set `?$limit=N` in `module` and the same integer in `query.limit`. A Jinja string
in `limit` is ignored too (string `"10"` returned 30). For a configurable cap,
slice in code after the fetch. `$page=2` pages.
Validator: `[find-limit]`, `[find-limit-string]`.
**8.0.1:** verified on 305 alerts — `alerts` + `limit: 100` → 30 rows;
`alerts` + `limit: "{{ 100 }}"` → 30; `alerts?$limit=100` + `limit: 100` → 100.

### 23. "Examined 30 of 30" when there are 550

Find Records returns a bare list with no total, so `len(records)` is not the
population. Fetch more than the batch cap if you filter afterwards (a 10-record
fetch returned 10 IPs; the domain run found nothing). Never report `N of N` from one
list — say "examined 30 (population unknown)", or claim a full sweep only when the
row count came back **below** the `$limit` you asked for.

### 24. Date filters take ISO strings — and a bare date means midnight

`createDate`/`modifyDate` hold epoch floats, but filtering with an epoch (float,
int, string, ms) returns `DriverException 400` with no useful message. Use
`"2026-08-01"` or `"2026-08-01T00:00:00"`. A bare date is midnight, so "up to and
including the 31st" is `lt` the 1st of the next month, not `lte` the 31st. Build
relative windows as dates: `{{ arrow.utcnow().shift(days=-7).format('YYYY-MM-DD') }}`.
Validator: `[date-epoch]`.
**8.0.1:** verified — `createDate gte 1700000000` → `/api/query/alerts ... 400`;
`gte "2020-01-01"` returns rows.

### 25. `isnotnull` must not carry a `value` **(corpus)**

An `isnotnull` filter with any `value` key (even `""` or `null`) returns 400.
Omit it. **Exception:** `isnull` with `"value": "true"` / `"false"` is the boolean
form official playbooks use (9 times) and is valid. Validator: `[isnull-value]`.
**8.0.1:** verified — `isnotnull` with `"value": ""` → 400; without `value` → rows;
`isnull` with `"value": "true"` → no error.

---

## Triggers and write-back

### 26. Automatic triggers fire on everything, including yourself

- `post_create`/`post_update` run for **every** record in the module — every
  enrichment call is multiplied by alert volume.
- An on-update playbook that updates the same record re-triggers itself. Guard
  with a `when` on the field you are about to change.
- `Is Changed` fires on every change to the field, not only the first write — an
  external rewrite repeats the playbook's actions.

### 27. On MSSP instances, put the client in the trigger — and ship inactive

All clients' alerts share one module, so a trigger without a client condition
runs for all of them (a per-client playbook fired for thirty clients). Filter on
the field the alerts carry (`organizationName eq ClientA.org`). Deliver
automatically-triggered playbooks with `"isActive": false` and state which
condition must be added before switching on. Keep per-client copies thin: trigger
+ Configuration step, shared logic in one referenced child.

### 28. Two playbooks writing back the same alert overwrite each other

An existing on-update playbook cleared the FortiSIEM incident as False Positive
whenever an alert closed; a new playbook closed alerts as True Positive — and the
old one overwrote it. Before adding a close-alert or SIEM write-back step, **ask**
what else triggers on alert updates (you cannot see it in the export). Let one
playbook own the write-back, or tag synced alerts (`fsm-cleared`) and exclude the
tag in the other trigger. Name the affected playbook on delivery.

### 29. A placeholder response step must not record an outcome

If the block step is a placeholder (Set Variable / no-op), every step after it
still runs. Those steps must not tag `blocked`, close as resolved, or clear the
SIEM incident — a closed alert that claims a block nobody did is never re-checked.
Carry an explicit `PENDING_BLOCK_ACTION` status, keep the alert open, and list the
placeholder on delivery.

### 30. Uploading a file is not attaching it

`upload_file_to_cyops(..., create_attachment=True)` creates a standalone
Attachment. Link it with an Update Record step, guarded by `when` on a non-empty IRI:

```json
"resource": {"attachments": "{{ vars.steps.Build_Report.data['code_output']['attachment_iris'] }}"},
"operation": "Append", "collection": "{{ vars.input.records[0]['@id'] }}",
"collectionType": "/api/3/alerts", "fieldOperation": {"attachments": "Append"}
```

---

## Verdict quality

### 31. Read threat-intel hits by field, never by substring

Lower-casing a reply and searching for `"spam"` matches FortiGuard's own key
`spam_cates`, present on every reply — `8.8.8.8` scored malicious. And AV
detections are in `av_cate`, not `malware_name` (EICAR scored clean). Field-by-field
tests are in `connector-responses.md`.

### 32. Absence of a record is not a clean result

"Information not found", or AbuseIPDB `abuseConfidenceScore: 0` with
`totalReports: 0`, means **unrated** — exactly what new campaign infrastructure
looks like. Count "no response", "not rated" and "rated clean" separately, and
state at the top of the result when lookups returned nothing.

### 33. Do not auto-block on behaviour, or on your own infrastructure

Only indicators with an external malicious rating go on an automatic block list;
behavioural findings go to analyst review. Low-confidence hits on major platforms
(`t.me` tagged "Vidar C2", confidence Low) go to a human. Never propose blocking
the customer's own ranges or their resolver, or a system binary hash
(`cmd.exe`, `powershell.exe`, `/bin/bash`).

### 34. Do not enrich your own infrastructure

One phishing email yielded 59 indicators including `127.0.0.1`, private IPs and
`microsoft.com` — which FortiGuard tagged as stealer C2 and which then appeared as
evidence. Drop private/reserved ranges, your own domains, the mail platform's
domains and boilerplate (`w3.org`, `schema.org`) before enriching.

---

## Testing

### 35. A test must use a real known-bad value

An invented hash returns "not found"; the path "works" and proves nothing. Use the
EICAR test-file hash or a published Tor exit node. If a scenario passes with zero
enrichment findings, confirm the lookup actually ran. Pass criteria should check a
step's **output** (non-empty, a specific verdict), not only "job finished".

### 36. A Manual Input cannot be resumed over the API

`PUT /api/wf/api/manual-wf-input/{id}/` returns 200 but the run stays `awaiting`.
An API-driven test therefore stops at the first manual input. Report which steps
were never reached and ask the user to click it once in the GUI — do not report
the playbook as end-to-end tested. `fsr_import_test.py` exits 2 and prints the
never-reached steps in this case.

### 37. Spend appliance runs carefully

Appliances cap playbook actions per day (`CS-WF-38: Daily limit for action count
has been exceeded` after a few dozen runs of a 15-step playbook). Before importing,
render each snippet's `python_function` locally with `jinja2` against a real
exported alert (`vars.input.records[0]`, `vars.steps.<Name>` stubbed with captured
outputs) and run it. On the appliance, run one case per branch. In a lab whose
connectors may point at production systems, disable every non-read-only step in
the test copy.

---

## Code Snippet sandbox

### 38. The sandbox is not full Python **(8.0.1)**

Measured on the 8.0.1 dev instance (`code-snippet` 2.2.1), each call in a `try`:

- `set`, `any`, `all`, `enumerate`, `sum`, `type`, `eval`, `reversed`, `map`,
  `filter`, `max`, `min` → `NameError: name '...' is not defined`. Use loops,
  a dict as a set, `sorted(x)[-1]` for max, a manual counter for `enumerate`.
  Validator: `[code-banned]`.
- `lambda` **works** on 8.0.1 (Jimit saw it rejected on 8.0.0 — avoid it if the
  playbook may run on another build).
- `list` is a function (`limited_list`), not a type, so `isinstance(x, list)`
  raises `TypeError: isinstance() arg 2 must be a type`. `dict`, `tuple` work;
  `import builtins` + `isinstance(x, builtins.list)` works. Jimit saw the bare
  form run on two production instances — write the `builtins.list` form.
  Validator: `[code-isinstance-list]`.
- Two `print()` calls produce one concatenated string (`"onetwo"`), so the second
  print corrupts a JSON output. Validator: `[code-print]`.
- Jinja templates (in any step) may not contain dunder names such as
  `__class__`: the step fails with `CS-WF-45: Substring(s) ['__class__'] ... are
  not allowed`. Official `vars.__schedule` (no trailing `__`) is fine.
  Validator: `[jinja-dunder]`.

---

## Pre-delivery checklist (what the validator cannot see)

- [ ] Scheduled playbook finds its own data (1)
- [ ] `sourcedata` read via `is mapping` / `toDict`; optional fields use `default('', true)` (2, 4)
- [ ] Optional lists guarded with `is defined` first (5)
- [ ] Snippet input trimmed, rendered size < ~150 KB; output printed with `ensure_ascii=False` or emoji scrubbed (6, 8)
- [ ] Snippet uses no missing builtins and no bare `isinstance(x, list)` (38)
- [ ] Every skippable `vars.steps.X` guarded; converging steps read only steps on every branch (11, 12)
- [ ] Config values read where used, not shadowed by literals (14)
- [ ] Jinja-built keys match the keys the code reads (15)
- [ ] Copied playbook changed only its own ids (16)
- [ ] Decision routes on the same field the verdict produced (18)
- [ ] Fetch window > batch cap; coverage stated honestly (23)
- [ ] Inclusive date end bounds use `lt` next day (24)
- [ ] Auto-trigger: self-retrigger guarded, client condition present, shipped inactive (26, 27)
- [ ] Other playbooks reacting to alert updates asked about before write-back (28)
- [ ] No outcome recorded after a placeholder response step (29)
- [ ] Generated files linked to the record (30)
- [ ] Threat-intel parsed by field; "not found" not scored clean; no auto-block on behaviour/own infra (31–34)
- [ ] Test plan uses real known-bad values and checks step output; manual-input gaps stated (35, 36)
