---
name: fortisoar-playbook
description: Design, generate, and self-test FortiSOAR playbooks (workflow JSON). Use when the user mentions FortiSOAR, playbook, SOAR workflow, playbook collection, connector operations, playbook JSON import/export, or wants to automate a security process in FortiSOAR. Covers trigger setup, step types, routing, Jinja templating, instance connector discovery, static validation, live import-testing, and producing import-ready JSON.
---

# FortiSOAR Playbook Builder — v2.11

This skill helps design and generate FortiSOAR playbooks. Its bundled JSON/API
guidance and scripts were live-tested against an **8.0.1 instance (build
8.0.1-6095)** — import, execution, discovery, connector install and the runtime
behaviour in `reference/pitfalls.md`. Its **8.0.1 AI guidance** (Generic LLM,
agents) is documentation-backed, not live-tested. The condensed Playbooks Guide in
`reference/` is the 7.6.1 edition. Perform authorized live verification when
access is available; otherwise state that it was not performed. Reference
material is bundled in `reference/`, `templates/`, and `scripts/`.

**v2.11:** community runtime claims re-measured on the 8.0.1 dev instance
(`reference/pitfalls.md` **8.0.1:** lines, new pitfall 38 on the Code Snippet sandbox); validator adds
`code-isinstance-list`, `code-ascii`, `jinja-dunder`.

**v2.10:** test plans prove step **output** with real known-bad values (Step 2,
Step 4.5); empty connector `config` and version drift are verified to run (rule 8);
designer grid layout (rule 3); `?` goes in descriptions/labels, not names (rule 4).

**v2.9:** `fsr_validate.py` also checks runtime silent failures (playbooks that
import, run green and do nothing) — see Step 4; `--strict` is the delivery bar.
New `reference/pitfalls.md` and `reference/connector-responses.md`.

**v2.8:** read `reference/fortisoar-8.0.1-ai.md` for Generic LLM, custom tool-calling
loops, native agent entry points, timeout-only retries, concurrency, and AI demos.

**v2.7:** new "Iterating on an existing playbook" guidance + a duplicate guard in
`fsr_import_test.py` (`--allow-duplicates`) so a fix updates the existing playbook
instead of silently importing a new suffixed copy.
**v2.6:** after a live import test, the agent must ask the user whether to keep
the imported playbook/collection or clean it up — never auto-cleanup and never
silently leave artifacts.
**v2.5:** generated playbooks default to `"debug": true` (verbose per-step logging);
new configurations are created with `"default": true`; step names must be
alphanumeric/space/underscore only (no `?`).
**v2.4:** new configurations are created with `"default": true`; step names must
be alphanumeric/space/underscore only (no `?`); `debug` defaults to `false`.
**v2.3:** connector install API verified end-to-end on a live dev instance
(metadata source, install endpoint, async polling, permission probe). **v2.2:**
missing-connector handling (install-then-discover with user approval);
native-steps-first generation rule (Code Snippet = last resort). **v2.1:** every
API endpoint verified against a live 8.0.1 instance; MCP added as a second
discovery method. **v2.0:** instance discovery (real connector versions + config
UUIDs), clarification gate (no generation on vague requirements), agreed test plan
before generation, automated static validation, guarded live import-test loop.

## When to use

- User wants to build / create / generate a FortiSOAR playbook.
- User wants to modify or extend an existing playbook JSON.
- User asks how to accomplish X in FortiSOAR automation.
- User mentions FortiSOAR, SOAR playbook, workflow collection, connector step, etc.

Do NOT use for: generic Python/Ansible scripting unrelated to FortiSOAR, or for
configuring FortiSOAR appliance infrastructure (that is ops, not playbook design).

## Version evidence and AI workflow selection

For 8.0.1, Generic LLM, AI agent calls, or agentic demos, read
`reference/fortisoar-8.0.1-ai.md` **before proposing an implementation**. Distinguish
officially documented capabilities, the instance's installed content, and behavior
actually tested here. The scripts' live tests on 8.0.1 cover import, run and
discovery mechanics — not Generic LLM, agent or retry/timeout behaviour. Permission
failures below are observations from the tested 8.0.1 account, not universal API
restrictions across roles or versions.

Choose and label the requested pattern:
- **LLM-assisted playbook:** Generic LLM `chat_completions` or `create_responses`
  produces an assessment; the fixed playbook decides what executes.
- **Custom agent in a playbook:** the model selects allowlisted tools; the
  playbook validates arguments, dispatches approved operations, returns correlated
  tool results, and enforces a bounded loop. Tools definitions alone do not
  establish automatic tool execution. This is not the native Orchestrator.
- **Native FortiSOAR agentic workflow:** the documented Orchestrator entry point
  is AI Assistant; SOC Response Action Agent runs only when called by Orchestrator.
  Do not invent a direct agent step/API. Verify any other agent's supported
  interface against its installed documentation/export before using it.

For a design-only discussion, explain known capabilities and remaining evidence
without requesting credentials or contacting an instance. Before generating JSON,
apply Steps 0–4: require real connector manifests, installed versions/config IDs,
and a target-version export for new settings. Display labels are not parameter
keys. The new reference does not add Generic LLM to the static manifest catalog.

Use local structured-output validation, read-only tools by default, and an
enforced approval workflow before containment. Prompt wording is not an approval
barrier. Generic LLM does not automatically inherit native FortiAI masking,
entitlement, or AI Agent Traceability guarantees.

## Reference material (read these before generating)

This skill bundles eight reference docs. **Always read the relevant ones before
producing JSON** — FortiSOAR hard-fails on invalid structure.

**When sources disagree, follow official.** Order of authority: (1) behaviour
verified on the user's instance, (2) official Fortinet playbooks
(`official-playbook-analysis.md`, `Sample Playbooks/OFFICIAL/`), (3) adapted
community notes (`pitfalls.md`, `connector-responses.md` — measured on 8.0.0).
If official playbooks do something, it is valid: never ERROR on it, at most WARN.
Before relying on a community claim the official set can confirm or refute, check
it there; say so when a rule rests on community notes alone.

| File | Use for |
|---|---|
| `reference/fortisoar-8.0.1-ai.md` | Read first for 8.0.1/Generic LLM/agentic designs: documented operations, version evidence, supported native entry points, bounded tool dispatch, retries/concurrency, governance, and three conceptual demos. Not an import schema. |
| `reference/playbook-json-schema.md` | The JSON export structure: shapes, every Workflow field, all 22 step types with argument skeletons + examples, routes, groups, picklists, positioning, validation rules. This is the authoritative schema. |
| `reference/connector-operations.md` | Catalog of all 3rd-party connector operations harvested from the official `fortinet-fortisoar` GitHub org (379 connectors, 3339 operations). For each connector: slug, version, operation → title, and parameters (name, title, required). **Read this before writing any connector-call step** to pick the exact `operation`/`operationTitle` and `params` keys. Full parameter detail (descriptions, data types, choices, defaults) is in `reference/connector-manifests.json`. |
| `reference/jinja-cookbook.md` | 50+ real production Jinja patterns (trigger input, params, REST request, step output, for_each item, picklist/fromIRI filters, arrow dates, list mutation, conditionals) harvested from 1367 official playbooks. Use as copy-paste templates. |
| `reference/guide-condensed.md` | Concepts from the official Playbooks Guide: trigger types, variables & Jinja, routing/conditions, connector operations, error handling, best practices, step-result Jinja patterns. |
| `reference/step-types-quickref.md` | One-page lookup: stepType UUID → label → argument skeleton + routing notes. Use for quick lookups while building. |
| `reference/pitfalls.md` | 38 measured ways a playbook imports, runs green and is wrong (input data, wiring, loops, queries, triggers/write-back, verdicts, testing, Code Snippet sandbox) + pre-delivery checklist; **8.0.1:** lines are instance-verified. Read while designing and before delivery. |
| `reference/connector-responses.md` | Live response shapes and parsing traps for FortiGuard, VirusTotal, AbuseIPDB, FortiAnalyzer, FortiDeceptor, CrowdStrike, RichText PDF and `extract_artifacts_new`. Read before writing code that scores a connector reply. |

Templates live in `templates/`:
- `skeleton-collection.json` — Shape A: collection export wrapper (most common import format).
- `skeleton-playbook.json` — Shape B: single bare Workflow.
- `templates/snippets/*.json` — Ready-to-paste step JSON: `start-manual-button`,
  `start-on-create`, `start-referenced`, `start-rest`, `set-variable`,
  `connector-call`, `condition`, `call-playbook`, `add-comment`, `end-noop`,
  `manual-task`, `for-each-create`.
- `templates/get-uuid-config.json` — Helper referenced playbook for MCP-based
  discovery (Step 0, Method 2): returns connector ↔ configuration `config_id`
  pairs. Import once into the instance, run it, harvest the output.

## Scripts (v2)

All scripts are python3 stdlib-only — no pip installs. They resolve FortiSOAR
credentials from `--host`/`--api-key` flags, `FORTISOAR_HOST`/`FORTISOAR_API_KEY`
env vars, or `<workspace>/.fortisoar/config.json` (see Step 0).

| Script | Purpose |
|---|---|
| `scripts/fsr_discover.py` | Pull the instance profile (installed connectors + versions, configuration names/UUIDs, picklists) into `.fortisoar/instance-profile.json`. |
| `scripts/fsr_validate.py` | Automate the Step 4 static checklist against a generated playbook JSON; with `--profile` also checks installed connectors, versions, and config UUIDs; also checks runtime silent failures (tagged `[tag]`). Exit 1 on any ERROR, or any WARN with `--strict`. Tests: `python3 -m unittest discover -s scripts/tests`. |
| `scripts/fsr_import_test.py` | Import the playbook into the instance via API; optionally execute a test plan (create test data → trigger → poll → per-criterion pass/fail, including `step_output` checks on a step's returned data). Exit 2 + list of never-reached steps when the run stops unfinished (e.g. at a Manual Input). Refuses production unless explicitly allowed. |

Endpoint note: all endpoints in these scripts were verified against a live 8.0.1
instance. Auth is `Authorization: API-KEY <key>`. If your version behaves
differently, the instance's interactive API docs at `https://<host>/swagger` are
ground truth — update the paths at the top of the affected script.

## Workflow: how to build a playbook

### Step 0 — Instance profile (do this first, once per workspace)

Playbook steps that call connectors must bind to a **real installed connector
version** and a **real configuration UUID** — placeholders are the #1 cause of
broken imports. Two methods; prefer Method 1, use Method 2 when the agent
environment has FortiSOAR MCP servers configured.

**Method 1 — REST discovery script (works anywhere):**

1. Check for `<workspace>/.fortisoar/config.json` or `FORTISOAR_HOST` /
   `FORTISOAR_API_KEY` env vars.
2. If none exist, **ask the user for their FortiSOAR IP/hostname and API key**,
   and whether the instance is dev or production. Write:
   ```json
   // .fortisoar/config.json
   { "host": "https://<fsr-ip-or-host>", "api_key": "<key>", "environment": "dev" }
   ```
   Tell the user to add `.fortisoar/` to `.gitignore`. Never commit it, never log
   the key, never embed it in playbook JSON.
3. Run `python3 scripts/fsr_discover.py` (add `--insecure` for self-signed dev
   certs). Review `.fortisoar/instance-profile.json` with the user: which
   connectors are installed, which configs exist. Verified endpoints (8.0.1):
   `GET /api/integration/connectors/` (paged), `GET /api/integration/configuration/`
   (config UUIDs + health), `GET /api/3/picklists`. Auth header:
   `Authorization: API-KEY <key>`. The connectors list ignores `$limit` (30 rows
   per page, verified 8.0.1) — follow `?page=N` until `nextPage` is null (the
   script does), or ask by name: `?name=<slug>`. Never conclude a connector is
   missing from one page. Re-run discovery when the profile predates connector
   installs.

**Method 2 — FortiSOAR MCP servers (when configured):**

FortiSOAR 8.0.1 exposes MCP endpoints (`/mcp/modules/`, `/mcp/soc/`,
`/mcp/utility/`, `/mcp/playbooks/`) with the same `Authorization: API-KEY <key>`
header. If the user's agent config (e.g. `opencode.json` `mcp` section) has
these configured, you can call MCP tools directly instead of the script —
same profile fields: installed connectors + versions, configuration names/UUIDs,
picklists. A ready-made helper is bundled: `templates/get-uuid-config.json`
(a referenced playbook that returns connector↔config_id pairs); import it once,
run it via the playbooks MCP, and harvest its output. Persist the results to
`.fortisoar/instance-profile.json` in the same shape the script writes, so the
rest of the workflow (validation, generation) is method-agnostic.

**Connector missing? Install-then-discover (dev only, with user approval):**

If the needed connector is not in the profile, you may offer to install it — but
only on a dev instance and only after explicit in-chat user approval. Installing
pulls OS-level dependencies onto the appliance, so never auto-install, and never
install on prod without the same explicit confirmation Step 4.5 requires.

Verified API flow (verified end-to-end against a live 8.0.1 dev instance):

1. **Fetch install metadata**: `POST /api/3/fetch_repo_content` with
   `{"path": "connectors/info/<name>_<version>/info.json"}` returns `name`,
   `label`, `version`, `description`, `category`, `publisher`, and the critical
   `rpm_name` (`cyops-connector-<name>-<version>`). Browse
   `{"path": "connectors/info/"}` (autoindex HTML) to list every available
   connector+version. (Note: the prettier `content-hub/<name>-<ver>/...` repo
   tree has NO `rpm_name`; and `/api/integration/connectors/<name>/<version>/`
   only covers connectors the instance already knows — not-installed ones
   return "No matching connector by name".)
2. **Install**: `POST /api/integration/install-connector/?format=json` with
   `{"name", "label", "version", "rpm_name", "category", "description",
   "publisher"}` (PUT for an update of an already-installed connector).
   Minimal field: `rpm_name` alone passes validation, but send the full set
   like the UI does. The call is async — 200 returns immediately
   (`{"message": "Installing connector <name> version <ver>"}`); poll
   `GET /api/integration/connectors/?name=<name>` until `status` moves
   `In-Progress` → `Completed` (observed ~35 s for a small connector).
3. **Configure**: re-run discovery — the connector now appears with
   `config_count: 0`. Ask the user for the connector's configuration
   credentials (API keys, tokens — you cannot invent these). Create the
   configuration via `POST /api/integration/configuration/` with
   `{"name": "...", "connector": <numeric connector id>, "config": { ... }, "default": true}`
   — **always set `"default": true`** so the new config is the connector's
   unambiguous default (a non-default config can silently not-bind in the
   playbook). The response returns `config_id` (the UUID the step's `config`
   binds to). Then re-run discovery once more to harvest the real `config` UUID
   (or read `config_id` straight from the response).
4. Continue to Step 1. If the user declines the install, fall back to
   proposing an installed alternative or a built-in connector workaround.

The Content Hub UI (Content Hub > search > Install) remains a valid alternative
if the user prefers to click.

**No API access at all?** Fallback: ask the user to export one existing playbook
from their instance that uses a configured connector, and harvest real `config`
UUIDs from it. Say clearly that live validation (Step 4.5) is then unavailable.

### Step 1 — Clarify the use case (GATE: no generation until requirements are solid)

**If anything about the request is unclear, ask.** A vague one-liner
("enrich IOCs") is not a requirement. Ask one focused question at a time and keep
asking until every item below is nailed down. Do not proceed to Step 2, and
absolutely do not write JSON, while any of these is unknown or assumed:

1. **Trigger type** — how does the playbook start?
   - Manual button on a module record (e.g. a button on Alerts)
   - On Create (auto-fires when a record is created)
   - On field/status change (auto-fires on update)
   - Referenced (called from another playbook — sub-playbook)
   - REST API endpoint (inbound HTTP)
   - Scheduled (runs on a cron-like schedule — see Schedule API)
2. **Module(s)** — which FortiSOAR module(s)? (alerts, indicators, incidents, threat_intel_feeds, vulnerabilities, assets, etc.)
3. **Input** — user input form (manual trigger) or parameters (referenced)? What fields, with what example values?
4. **Logic / steps** — what should it do, in order? Which connectors (check them
   against the instance profile from Step 0 — if a requested connector is not
   installed, say so and offer, in order: (a) install-then-discover on dev with
   the user's approval (see Step 0), (b) an installed alternative, (c) a built-in
   connector workaround; never guess)? What conditions, what happens on each
   branch? What loops?
5. **Output** — comment on the record? create/update a record? send email? call a sub-playbook? return a value to a parent?
6. **Edge cases** — what should happen when a connector call fails, returns
   empty, or the record field is missing?

When you believe the requirement is solid, play it back in 3-6 lines
("Here's what I'll build: …") and get an explicit "yes". That playback is the gate.

### Step 2 — Design the flow AND the test plan

Present **two artifacts** for approval before generating:

**A. The flow:**
```
Start (trigger) → [Set Variable] → [Connector: ...] → [Condition: ...]
  → Yes: [Create Record / Comment] → End
  → No:  [Send Email] → End
```
- Every playbook needs exactly one Start step and at least one End step.
- Routes connect steps by UUID; the route `name` is `"<source> -> <target>"`.
- Use Groups (note/block) to annotate sections; optional but recommended.
- **Scoring table** (any playbook that reaches a verdict): each signal, its
  weight and why, and the thresholds (`>= 4 MALICIOUS`, `>= 2 SUSPICIOUS`, else
  CLEAN). Thresholds live in the Configuration step and are read from there.
- **Result contract**: end with one Set Variable holding everything a later
  email/ticket/report step needs — verdict + score breakdown, per-indicator
  verdicts with reasons, a flat `actionable` list, actions performed vs only
  recommended. Every path reaches it, including "nothing found".

**B. The test plan** — how we will prove the playbook works in Step 4.5:

| Element | Define |
|---|---|
| What to test | Scope: (a) import-only, (b) import + execute (default), (c) execute every branch |
| Scenarios | One per scoring path / branch, each with an **expected verdict**, plus an empty or malformed `sourcedata` case that must not crash. |
| Test data | You generate it: synthetic record JSON with field values matching what the playbook's Jinja reads. Use **real known-bad values** so lookups genuinely fire — EICAR MD5 `44d88612fea8a8f36de82e1278abb02f` / SHA-256 `275a021bbfb6489e54d471899f7db9d1663fc695ec2fe2a2c4538aabf651fd0f`, a currently listed Tor exit node. An invented hash returns "not found" and proves nothing. User confirms or overrides. Fallback: an existing record IRI in dev. |
| Success criteria | Explicit pass/fail list that checks **output**, not just completion: import OK → job Finished → `step_output` "Enrich" `data.av_cate` = `EICAR_TEST_FILE` → record field / comment as expected. "Job finished" alone passes a playbook that did nothing. |

When a scenario fails, decide whether the playbook or the expectation is wrong —
do not bend the scoring to make a bad expectation pass. (Adapted from
git-Jimit/fortisoar-playbook-builder `planning.md`, MIT.)

Trigger drives test data:

| Trigger | Test data | Default success criteria |
|---|---|---|
| Manual button | Synthetic record (or existing IRI) | Executes on record, job Finished |
| On Create | Script creates record with defined fields | Trigger fires, job Finished |
| On Update | Create → update watched field | Trigger fires on update, job Finished |
| Referenced | Call with declared test params | Returns expected output |
| REST endpoint | Sample JSON payload | Endpoint 200, job Finished |
| Scheduled | Trigger schedule immediately via API | Job Finished |

Get the user's approval on both artifacts. Then write the test plan to
`.fortisoar/test-plan-<playbook-name>.json` (shape documented in
`scripts/fsr_import_test.py`).

### Step 3 — Generate the JSON

Produce a single JSON file the user can import. Use **Shape A (collection export)**
unless the user asks for a bare single playbook.

#### Generation rules (MUST follow)

1. **UUIDs**: generate fresh random UUIDs (v4) for every `uuid` field — workflow,
   steps, routes, groups. Never reuse a UUID across objects within one playbook.
2. **stepType**: always a full IRI string `/api/3/workflow_step_types/<uuid>`.
   Look up the correct UUID in `reference/step-types-quickref.md`.
   - NEVER use `ee73e569-...` (it is a parent type, not usable on steps).
   - Watch the last-digit trap: `b593663d-...-770` = Find Records, `b593663d-...-722` = Update Record.
3. **Coordinates**: `top` and `left` are **strings**, not numbers (e.g. `"40"`,
   not `40`). Same for group `height`/`width`. Use the designer grid the official
   playbooks use: `left = 125 + 175 × column`, `top = 30 + 135 × row` (Start at
   `top:"30", left:"125"`). The main flow goes down one column, one row per step;
   branches go in columns to the right; no two steps share a position (when you
   insert a step, shift everything below by 135).
4. **Cross-references & step names**: steps reference each other via IRI built from
   the target's `uuid`: `/api/3/workflow_steps/<uuid>`. Routes' `sourceStep`/`targetStep`, the
   workflow's `triggerStep`, the Condition step's `step_iri`, the Call-Playbook's
   `workflowReference`, etc. **Step names may contain only alphanumeric characters,
   spaces, and underscores** — never `?`, `!`, `-`, `.`, or other punctuation. A
   `?` in a Condition step name (e.g. "Compromised?") is rejected by FortiSOAR;
   name it "Compromised" (or "Is Compromised") instead. Jinja references the step
   by name with spaces mapped to underscores (`vars.steps.<StepName>`), so keep
   names short, unique, and free of punctuation. (`-` and `()` do import — official
   playbooks use them — so the validator raises ERROR only for `?`, WARN otherwise.)
   Put the question where people read it instead: the step's `description`
   ("Did the sandbox return a verdict?") and the Decision `option` / route `label`
   ("Found?", "Not found (default)!") accept `?`, `!`, `-`, `()`, `:` and `/`
   (verified on 8.0.1: imported, stored unchanged, routed correctly).
5. **Jinja templating**: use `{{vars.<name>}}` for variables,
   `{{vars.input.records[0].<field>}}` for trigger record fields,
   `{{vars.input.params['<name>']}}` for declared parameters,
   `{{vars.steps.<StepName>.data}}` for previous step output (by step **name**).
   Use `{% if %}...{% endif %}` for logic inside `temporary_var`.
6. **Parameters**: if a playbook accepts inputs, declare them BOTH on the Workflow
   object (`"parameters": ["name1", "name2"]`) AND expose them on the Start step
   (via `step_variables.input.params` for referenced starts, or `inputVariables`
   for manual button forms).
7. **Picklists**: reference by IRI `/api/3/picklists/<uuid>`. Use real UUIDs from
   the instance profile (Step 0) when available; otherwise common ones are in the
   schema reference. If you don't know a picklist UUID, resolve it by name at run
   time with the `picklist` filter — `"{{ 'AlertStatus' | picklist('Closed', '@id') }}"`
   — and tell the user the list/item names must exist on their instance. Never
   write a `TODO` placeholder IRI (it causes the misleading "already exists"
   import error — see Step 4).
8. **Connector calls**: look up the connector in `reference/connector-operations.md`
   to get the exact `connector` slug, `operation`, `operationTitle`, `version`, and
   the `params` keys (parameter names + which are required). Include `connector`,
   `operation`, `operationTitle`, `version`, `params`, `step_variables`. For external
   connectors add `name` (display name), `config`, `pickFromTenant: false`.
   - **Config binding (v2)**: `config` should be the UUID of a real configuration
     from `.fortisoar/instance-profile.json` (or harvested from a user-provided
     export), and `version` the installed version in the profile. If the
     connector is not in the profile's installed list, STOP and tell the user —
     do not generate the step with guessed values.
   - **Empty config / version drift (verified 8.0.1)**: `"config": ""` (or `"''"`,
     the form 355 official steps use) runs with the connector's **default**
     configuration, and a `version` that is not installed still runs — FortiSOAR
     resolves the connector by name. So an empty config is acceptable for
     read-only lookups/utilities when the connector has exactly one config and it
     is the default (portable across instances). Pin a UUID for response actions
     (block, isolate, close) and whenever the connector has several configs —
     on MSSP instances the default is some other client's device. The validator
     reports these as `config-default` / `version-drift` WARNs.
   - **Slug accuracy**: the GitHub repo may be `connector-<slug>` but the playbook
     `connector` field uses the manifest `name` (e.g. `virustotal-premium`). A few
     built-in connectors (`cyops_utilities`, `smtp`, `ssh`, `exchange`, `slack`,
     `mysql`, `http`, `code-snippet`, `sentinelone`, `whois-rdap`) ship with the
     platform and are NOT in the GitHub catalog — consult the in-instance connector
     docs for their operations. `cyops_utilities` ops (`no_op`, `make_cyops_request`,
     `format_richtext`, `json_to_html`, etc.) are listed in the schema reference §6.
   - For the built-in `cyops_utilities` connector (stepType `0109f35d`) the
     `config`/`name`/`pickFromTenant` keys are omitted.
9. **Native steps first, Code Snippet last resort**: implement logic using, in
   order of preference: (1) native step types + Jinja (Set Variable, Condition,
   loops, record CRUD — patterns in `reference/jinja-cookbook.md`); (2) built-in
   utility connectors (`cyops_utilities` ops such as `format_richtext`,
   `json_to_html`, `make_cyops_request`; `http`; etc.); (3) the Code Snippet
   connector — only when neither (1) nor (2) can express the logic. When a Code
   Snippet step is used, justify it in one line (step `description` + tell the
   user) stating why native steps can't do it. Rationale: native steps are
   visible in the designer, show per-step input/output when debugging, and
   survive upgrades better; sandboxed Python is opaque and harder to maintain.
10. **End step**: terminate every playbook path in an End step (`cyops_utilities` /
    `no_op` / operationTitle "Utils: No Operation") — official guidance. FortiSOAR
    tolerates playbooks without one, so existing exports may lack it; still include
    it in anything you generate.
11. **Required Workflow fields** (minimum for valid import): `@type:"Workflow"`,
    `name`, `isActive`, `debug`, `singleRecordExecution`, `remoteExecutableFlag`,
    `parameters`, `synchronous`, `collection`, `versions:[]`, `triggerStep`,
    `steps`, `routes`, `groups`, `priority`, `isEditable`, `uuid`, `owners:[]`,
    `isPrivate`, `deletedAt:null`, `recordTags:[]`, `aliasName:null`,
    `tag:null`, `description`.
    Use `"priority": "/api/3/picklists/2b563c61-ae2c-41c0-a85a-c9709585e3f2"` (Medium).
    Set `"debug": true` by default — debug mode logs verbose per-step input/output
    so the user can see exactly what each step did during design and testing.
12. **Collection wrapper (Shape A)**: wrap the Workflow in
    `{ "type":"workflow_collections", "data":[ { ...collection..., "workflows":[ <workflow> ] } ], "exported_tags":[] }`.
    Give the collection a `uuid`, `name`, `description`, `visible:true`,
    `deletedAt:null`, `recordTags:[]`, `importedBy:[]`.
13. **Output the file** to `<meaningful-name>.json` in the current directory
    (or a path the user specifies).

### Step 4 — Validate (automated)

Run the validator — it enforces the checklist below as code:

```bash
python3 scripts/fsr_validate.py <playbook.json> --profile .fortisoar/instance-profile.json
```

- [ ] Valid JSON (no trailing commas, no comments).
- [ ] Every step has a unique `uuid`; every route and group too.
- [ ] `triggerStep` IRI matches the Start step's UUID.
- [ ] Every route's `sourceStep`/`targetStep` match real step UUIDs.
- [ ] Every step (except Start) is reachable via a route.
- [ ] No step uses `ee73e569-...` as its stepType.
- [ ] `top`/`left` are strings.
- [ ] End step present and reachable.
- [ ] Parameters declared on Workflow match what the Start step exposes.
- [ ] Condition steps: every `conditions[].step_iri` points to a real step; one
      condition has `"default": true` if a default branch is wanted.
- [ ] `versions` is `[]` (never embed snapshots).
- [ ] Connector calls: `operation`/`operationTitle`/`version` match a real entry in
      `connector-operations.md`; `params` keys match the operation's parameters;
      required params present.
- [ ] **No `TODO` or placeholder text inside `/api/3/...` IRIs** — every picklist
      IRI, connector config, or step IRI must be either a real UUID or a Jinja
      expression (a connector `config` may also be empty — rule 8). Invalid `/api/3/picklists/TODO-*` IRIs cause a misleading
      "Some of the Playbooks already exist" import error.
- [ ] **Every stepType UUID verified character-by-character** against
      `step-types-quickref.md`. A single-character typo (e.g. `472b` vs `472f`)
      produces an unrecognized step type and the same misleading import error.
- [ ] **(with `--profile`)** Connector installed on the instance, `version` matches
      installed version, `config` UUID exists in the instance's configurations.
      Version drift and an empty config run (rule 8) → `version-drift` /
      `config-default` WARN, silenced when the profile shows one default config.

**Runtime silent failures (v2.9)** — these import cleanly and run green, so a live
test that only checks "job finished" misses them. Each message ends in its tag:

| Tag | Sev | Catches |
|---|---|---|
| `find-data` | ERROR | `vars.steps.<FindRecords>.data` — Find Records returns the list itself |
| `foreach-empty` | ERROR | `for_each` with empty `item` (CS-WF-3) |
| `decision-route` | ERROR | Decision condition whose target has no route from the Decision |
| `update-shape` | ERROR | `query`+`module` on Update Record `...722` (meant Find Records `...770`) |
| `find-limit-string` / `find-limit` | ERROR / WARN | Jinja string in `query.limit`; `limit > 30` without `?$limit=N` in `module` (30 rows return) |
| `isnull-value` | ERROR | `isnotnull`/`isnull` filter carrying a `value` (400) — only `isnull` + `"true"/"false"` is valid |
| `date-epoch` | ERROR / WARN | Date filter with an epoch number / a `timestamp()` expression — use ISO strings |
| `step-name` | ERROR / WARN | `?` in a step name / other punctuation |
| `step-ref` | WARN | `vars.steps.<Ref>` matching no step (typo, or a space not mapped to `_`) |
| `parallel-index` | WARN | Parallel `for_each` results read by position — they arrive in completion order |
| `subpb-args` | WARN | Reference-a-Playbook arguments vs the child's `parameters` (child in same file) |
| `vars-result` | WARN | `vars.result` outside `step_variables` — reads whichever step ran last |
| `dead-config` | WARN | Key in a "Configuration"/"Settings" Set Variable that nothing reads |
| `config-default` / `version-drift` | WARN | Empty `config` (runs with the default config — pin a UUID for response actions or several configs); `version` ≠ installed (runs, resolved by name) |
| `cycle`, `parentstepid`, `desc-length` | WARN | Route loops; `parentstepid` copied from another playbook; description > 255 chars |
| `code-*` | WARN | Code Snippet: builtins missing from the sandbox (`set`, `any`, `enumerate`, `max` … — NameError on 8.0.1) or `lambda` (works on 8.0.1, rejected on 8.0.0), bare `isinstance(x, list)` (`list` is a function), printing `json.dumps` of rendered data without `ensure_ascii=False` (emoji → bare 500), not exactly one `print`, missing `true, false, null = True, False, None`, `unquote` on `urlencode`d data, whole record/`sourcedata` rendered into code |
| `jinja-dunder` | WARN | `__name__`-style dunder in a Jinja template (CS-WF-45) |

Then walk the **pre-delivery checklist in `reference/pitfalls.md`** — it covers
what the validator cannot see (skipped-step guards, write-back conflicts,
placeholder outcomes, honest coverage, test values).

Fix every ERROR and re-run until clean. Review WARNs and fix or justify each.
**Before final delivery run with `--strict`** (WARNs fail too); any WARN you keep
must be named in the delivery message with the reason.

### Step 4.5 — Live import test (when API access exists)

Prove the playbook in the dev instance using the approved test plan:

```bash
python3 scripts/fsr_import_test.py <playbook.json> --run \
    --test-plan .fortisoar/test-plan-<name>.json --regen-uuids
```

Verified mechanics (8.0.1): import is direct CRUD (`POST /api/3/workflow_collections`
+ `POST /api/3/workflows` with nested steps/routes — the import-wizard endpoints
`/api/import/` + `import_jobs` acknowledge but never process via API); execution is
`POST /api/triggers/1/notrigger/<wf-uuid>`; polling is
`POST /api/wf/api/workflows/log_list/?task_id=<id>`.

1. **Import** — the script imports and verifies visibility in the workflow list.
   On failure, map the error to a cause (see Step 5's known traps), fix the JSON,
   re-validate (Step 4), re-import. **Max 3 fix rounds**, then stop and show the
   user the raw error and your diagnosis. If a fix means re-importing a playbook
   that's already on the instance, do **not** just `--regen-uuids` — that mints a
   duplicate copy; follow "Iterating on an existing playbook" (below) to update in
   place instead. The script forces `isActive=true` on test imports so they can be
   triggered.
2. **Execute** — with `--run`, the script creates the test data, triggers the
   playbook, polls execution, and prints **per-criterion PASS/FAIL**. A failed
   criterion means the playbook (or the test data) is wrong — diagnose, fix,
   re-run. Do not declare success on "it imported" alone, nor on "job finished"
   alone — include `step_output` criteria on the steps that carry the verdict.
   **Exit 2 / `INCOMPLETE`** means the run stopped unfinished (typically
   `awaiting` a Manual Input, which cannot be resumed over the API): report the
   listed never-reached steps, ask the user to complete the input once in the GUI,
   and do not call the playbook end-to-end tested. Appliances cap daily playbook
   actions (`CS-WF-38`) — run one scenario per branch, not the same one repeatedly.
3. **Guardrails** — target only the instance from Step 0 marked `"environment":
   "dev"`. If the user explicitly asks to test against production, get explicit
   in-chat confirmation, then pass `--allow-production`. **Do not auto-cleanup** —
   after the test completes, ask the user whether to keep or clean up (item 5).
   **Permission note:** if the API key lacks Playbooks update/delete, the
   workflow itself can't be auto-cleaned (script warns) — delete test workflows
   in the UI, and purge the recycle bin (soft-deleted collections/workflows still
   block re-creation by name/uuid).
4. **No API access?** Skip this step, say so plainly, and hand over with the
   manual import instructions (Step 5) plus the test plan for the user to run
   through in the UI.
5. **Keep vs cleanup (always ask)** — once the test passes (or fails with a
   diagnosis), never silently leave artifacts or silently delete them. Ask the
   user which they want:

   - **Keep** — leave the imported collection + workflow (and test records) in
     place. Common when the user wants to review the playbook in the designer or
     is iterating. Tell them the exact collection name, and warn that FortiSOAR
     appends a random `(xxxxxx)` suffix when a soft-deleted record shares the
     name — purge the recycle bin to get a clean name.
   - **Clean up** — pass `--cleanup` (re-import with `--regen-uuids --cleanup`,
     or delete via the API/UI) to remove test records and the test collection.
     Where the key can't delete, give the user the exact items to remove in the
     UI and remind them to purge the recycle bin.

   If the user doesn't say, default to **ask** — never assume keep and never
   assume cleanup.
6. **On success, remind the user (every time the playbook is kept and working):**
   - Earlier iterations of this playbook are still in the **Recycle Bin**
     (soft-deleted) — they must be purged manually in the GUI (System > Recycle
     Bin). There is no API purge; the API only soft-deletes.
   - Re-importing after a fix re-uses the *same* playbook but may leave the
     collection with a random `(xxxxxx)` suffix unless the recycle bin was purged.
     The active list always holds only the latest, so this is cosmetic — but say
     so explicitly so the user isn't surprised by the changed name.
   - For a **stable name + stable UUID across updates**, use the GUI Import →
     "Replace existing playbook collection" (matches by UUID) rather than
     delete-then-re-import.

### Step 5 — Explain import

Tell the user:
1. In FortiSOAR, go to **Automation > Playbooks**.
2. Click **Import** and select the generated JSON file.
   (If Step 4.5 already passed, say the import is verified and this is only
   needed for their production instance.)
3. If importing a collection, ensure the collection name doesn't conflict with an
   existing one (or check "Replace existing playbook collection").
4. After import, open the playbook in the designer, verify connector configs are
   bound (should already be correct if Step 0 was done), and **Activate** it.
5. **If the import fails with "Some of the Playbooks already exist"**: this error
   is FortiSOAR's catch-all for import validation failures — it does NOT always
   mean a name/UUID conflict. Common causes: (a) invalid `/api/3/picklists/TODO-*`
   IRIs, (b) a typo in a stepType UUID, (c) soft-deleted records in the recycle
   bin. Check all stepType UUIDs against `step-types-quickref.md`, replace any
   placeholder IRIs with real UUIDs or Jinja picklist filters, and purge the
   recycle bin.

## Iterating on an existing playbook (update vs import-as-new)

The #1 trap when fixing a playbook is re-importing it as a brand-new copy.
The bundled direct-CRUD scripts have no verified in-place update path with the
tested 8.0.1 account: a deleted
collection/workflow is soft-deleted and keeps reserving **both its name and its
UUID**, so re-importing — especially with `--regen-uuids` — spawns a fresh
duplicate and the collection name gains a random `(xxxxxx)` suffix. The script
now refuses to do this silently (see below); the agent must pick the update path
deliberately.

**First import (or a genuinely separate copy):** normal import — no same-named
workflow exists, so the guard passes.

**Iterate / fix an already-imported playbook — update in place, don't copy:**
1. Keep the JSON's UUIDs stable — do **not** `--regen-uuids` when the goal is to
   update the same playbook. The UUIDs are the playbook's identity; regenerating
   them is exactly what turns "update" into "import a copy".
2. Update via one of:
   - **UI import wizard** — Automation > Playbooks > Import > select the file and
     check **"Replace existing playbook collection"** (matches by UUID). This is
     FortiSOAR's intended iteration path.
   - **Purge + re-import** — delete the stale copy, purge the recycle bin (System >
     Recycle Bin) to free the name+UUID, then re-import the JSON unchanged.
3. If the script stops with "a workflow with the same name already exists", that's
   the duplicate guard working. Do **not** reflexively add `--allow-duplicates` —
   that creates yet another copy. Use an update path above instead.

`--allow-duplicates` is only for when you truly want a second, independent copy of
the playbook (e.g. a variant under active development alongside the original).

**Why no API-only update was verified in the tested setup:** single-workflow
GET/PUT/DELETE returned `403` for the tested Playbook Administrator key, and even
a successful collection DELETE
soft-deletes rather than freeing the name/UUID — there is no API purge for the
recycle bin in these scripts. Use the UI update path for this tested setup; do
not infer that all roles or 8.0.1 have the same restriction. Track which
collection/workflow UUIDs you deployed (the import log prints them) so a fix can
re-target the same playbook.

## Credential handling (rules)

- Ask for the FortiSOAR host + API key only when Step 0 runs; store them in
  `<workspace>/.fortisoar/config.json` with the user's knowledge.
- Never print the API key in chat or logs, never write it into playbook JSON,
  never commit `.fortisoar/` — remind the user to gitignore it.
- Scripts mark the instance `environment`; treat `"prod"` as import-only with
  explicit per-run user confirmation.

**Permissions the API key needs** (verified against 8.0.1; assign to a dedicated
service user):

**Minimum roles (verified end-to-end): `Playbook Administrator` + `SOC Analyst`.**
Playbook Administrator alone already covers discovery, connector install,
configuration create, import, trigger, and polling; SOC Analyst adds alert
Create/Read/Update for synthetic test data (without it, use `existing_record`
in test plans). Even with both, deletes of workflows, configurations, and test
records return `403` — plan manual UI cleanup for those (collections CAN be
deleted and cascade to their workflows).

Per-area detail:

| Area | Access | Used for |
|---|---|---|
| Connectors | Read | discovery: `/api/integration/connectors/`, `/api/integration/configuration/` |
| Connectors | Install | optional, Step 0 install-then-discover: `POST /api/integration/install-connector/` + `POST /api/3/fetch_repo_content` (repo metadata). Verified end-to-end (real install completed) with **Playbook Administrator as the only role** — no admin role required, and that role also covers the discovery Read needs. Permission probe: POST an empty payload; a `400` validation reply means authorized, a `403` means escalate the role's Connectors access |
| Picklists | Read | discovery + test data picklist IRIs |
| Playbooks / Workflows | Full CRUD + Execute | import (create), trigger, **cleanup** — verified: **Playbook Administrator alone** can list collections/workflows, import (collection + workflow create), trigger execution and poll `log_list`, and delete collections (which cascades to their workflows); but single-workflow GET/PUT/DELETE return `403`, leaving test workflows for manual UI cleanup (+ recycle-bin purge) |
| Connector configurations | Create | Step 0 install-then-discover: `POST /api/integration/configuration/` — verified with Playbook Administrator alone (returns the `config_id` to bind in playbook steps); mark new configs `"default": true`; configuration DELETE returns `403` → manual UI cleanup |
| Test module(s) (Alerts, …) | Create, Read, Update (Delete = `403`) | synthetic test records — verified: Playbook Administrator alone gets `403` on create; **adding SOC Analyst** enables alert Create/Read/Update but **not Delete** (test records need manual cleanup or a higher role). Without any module access, use `existing_record` in the test plan instead of generated records |
| Schedules | Read, Update | only for testing schedule-triggered playbooks |

## Modifying existing playbooks

If the user gives you an existing playbook JSON to edit:
- Read it fully first.
- Preserve all UUIDs you don't need to change.
- Match the existing style (coordinate spacing, naming, group usage).
- Only add/change what the user asked for — surgical edits.
- Re-run Step 4 validation (`fsr_validate.py`) on the whole file, and Step 4.5
  if the change affects connector steps or logic paths.

## Connector knowledge

This skill ships a complete connector operations catalog harvested from the
official `fortinet-fortisoar` GitHub org. **Before generating any connector-call
step, look up the connector in `reference/connector-operations.md`** — it lists
every operation (with title, category, and parameters) for 379 3rd-party connectors
(3339 operations). For full parameter schemas (descriptions, data types, choices,
defaults), read `reference/connector-manifests.json` (the raw harvested manifests).

- The GitHub repo is named `connector-<slug>`; the playbook `connector` field uses
  the manifest `name` (often the same, sometimes with a `-premium`/`-enterprise`
  suffix). When in doubt, match the slug in the catalog.
- Built-in connectors (`cyops_utilities`, `smtp`, `ssh`, `exchange`, `slack`,
  `mysql`, `http`, `code-snippet`, `sentinelone`, `whois-rdap`) ship with the
  platform and are NOT on GitHub. Their operations are partially documented in
  `reference/playbook-json-schema.md` §6; for the rest, ask the user to consult the
  in-instance connector docs (Settings > Connector Configurations, or the connector
  info dialog in the playbook designer).
- If you need a connector NOT in the catalog at all (very new or custom), ask the
  user to export its sample playbook or paste its operation list from the UI.
- The catalog is static; the **instance profile (Step 0) is live truth**. When
  they disagree (e.g. instance runs an older connector version), the profile wins.

## Official playbook analysis

The `OFFICIAL/` folder (in the workspace, not the skill bundle) contains
`Sample.json` (68 collections) and `UseCase.json` (28 collections) — 1367 official
playbooks. A full analysis is in `OFFICIAL/_analysis.md` covering step-type usage,
trigger patterns, real argument shapes, Jinja patterns, routing, groups, macros,
and field surveys. Consult it when you need a real-world example of a pattern.

## Changelog

**v2.11** — Re-measured the runtime-only claims from
git-Jimit/fortisoar-playbook-builder (MIT; measured on 8.0.0) on the 8.0.1 dev
instance (8.0.1-6095) with two batches of throwaway read-only probe playbooks (removed
afterwards). Confirmed: parallel `for_each` returns in completion order
(FortiGuard, 10 indicators) while sequential keeps input order; Find Records
returns 30 rows unless `module` has `?$limit=N` (integer or Jinja `query.limit`
alone is ignored); epoch date filters and `isnotnull` + `value` return 400;
empty `for_each` fails with CS-WF-3; Find Records has no `.data`; `vars.result`
holds the previous step; `default()` keeps `null`; undefined passes `is sequence`.
Refined: emoji fail with a bare 500 only when *printed* as `\ud83d` escapes
(`json.dumps` default) — `ensure_ascii=False` fixes it; an unguarded read of a
skipped step renders `""` instead of erroring (still silent, guard kept); a 200 KB
snippet runs. New: the sandbox lacks `set`/`any`/`all`/`enumerate`/`sum`/`type`/
`eval`/`reversed`/`map`/`filter`/`max`/`min` (NameError), `lambda` works, `list`
is a function so `isinstance(x, list)` raises, two prints concatenate, and a
`__dunder__` in Jinja fails with CS-WF-45. `fsr_validate.py` gains WARNs
`code-isinstance-list`, `code-ascii`, `jinja-dunder` and clearer `code-banned`
wording; official-corpus error totals unchanged (154 / 2). 10 tests added (83).
**Version correction:** the dev instance is and always was **8.0.1-6095**
(`GET /api/version`), not 7.6.1 — every "verified 7.6.1" label in the skill,
scripts, `fortisoar-8.0.1-ai.md` and the version-evidence eval was relabelled
8.0.1. Generic LLM / agent features remain documented-only.

**v2.10** — Verified live on the 8.0.1 dev instance with throwaway probe
playbooks (removed afterwards): `"config": ""` and `"''"` run with the default
configuration, a non-installed `version` (4.0.0 vs 4.2.0) still runs, and `?`/`!`/
`()` survive in step descriptions, Decision options and route labels. So
`fsr_validate.py` no longer raises "missing 'config' UUID" or version mismatch as
ERROR — they are `config-default` / `version-drift` WARNs (`config-default`
silenced when the profile shows a single default config); official-corpus errors
drop 574 → 154 (Sample) and 29 → 2 (UseCase). The connectors list ignores `$limit`
but pages with `?page=N`/`nextPage` (Jimit saw `$page` ignored on 8.0.0);
`fsr_discover.py` was already correct. `fsr_import_test.py`: `step_output`
criteria (path + equals/contains/not-empty on a step's result), `step_status` now
checks the named step instead of substring-matching the log, runs without a record
when the plan gives none, and an unfinished run (`awaiting` Manual Input) exits 2
listing never-reached steps (unit-tested; not live-tested, to avoid leaving a
stuck run). Step 2 adds a scoring table, a result contract, expected verdicts per
scenario, real known-bad test values and output-based criteria. Rule 3 uses the
official designer grid (125 + 175 × col, 30 + 135 × row — measured on the corpus).
Planning/test guidance adapted from git-Jimit/fortisoar-playbook-builder (MIT).
21 tests total added across `scripts/tests/`. Source precedence made explicit under
"Reference material": instance-verified > official playbooks > community notes.

**v2.9** — `fsr_validate.py` gains 22 runtime silent-failure checks adapted from
[git-Jimit/fortisoar-playbook-builder](https://github.com/git-Jimit/fortisoar-playbook-builder)
(MIT, © 2026 Jimit Patel), a `--strict` flag (WARN = fail) for delivery, a
`validate(doc)` function, and 52 unit tests (`scripts/tests/`). Severities were
calibrated on 1,367 official playbooks: no ERROR check fires on official content,
which overturned four upstream claims — description > 255 chars, undeclared
sub-playbook arguments and `-`/`()` in step names all import (now WARN), `isnull`
with `"true"/"false"` is valid, and `vars.result` outside `step_variables` reads the
previous step (WARN: fragile, not empty). Added `reference/pitfalls.md` (37
silent-failure pitfalls + pre-delivery checklist, linked from Step 4) and
`reference/connector-responses.md` (live reply shapes), both adapted from the same
repo. Rule 7 now resolves unknown picklists with the `picklist` filter instead of a
`TODO` placeholder, which contradicted the Step 4 checklist.

**v2.8** — Added source-backed 8.0.1 AI reference and three regression cases.
Distinguishes LLM-assisted calls, custom validated tool loops, and native agentic
entry points. Documents Generic LLM operations, timeout-only retries, bounded
parallel loops, organizational context, trace/privacy boundaries, and conceptual
brute-force demos. Requires manifests/target-version exports rather than guessed
JSON fields. Keeps live-tested observations separate from documented 8.0.1 AI capabilities;
runtime scripts and connector catalog are unchanged.

**v2.7** — Addressed "import as new on every fix": a fix must update the existing
playbook, not spawn a copy. Added a "Iterating on an existing playbook" section
(update via UI "Replace existing playbook collection" or purge recycle bin +
re-import; keep UUIDs stable). `fsr_import_test.py` gains a duplicate guard that
refuses to import when a same-named workflow already exists, with
`--allow-duplicates` as the explicit opt-out; its collection-409 message now
points at recycle-bin purge.

**v2.6** — After a live import test, the agent must explicitly ask the user
whether to keep the imported collection/workflow or clean it up. Removed the
auto-`--cleanup` default; `--cleanup` is now opt-in after the user's choice.
Notes that FortiSOAR suffixes a soft-deleted name collision with a random
`(xxxxxx)`, and that purging the recycle bin restores the clean name.

**v2.4** — Three generation corrections from live-run feedback: (1) connector
configurations created during install-then-discover are marked `"default": true`
(non-default configs can silently not-bind); (2) step names allow only
alphanumerics, spaces, and underscores — `?` and other punctuation are rejected
(renamed the "Compromised?"-style Condition names); (3) `debug` is documented to
default to `true`.

**v2.3** — Connector install verified end-to-end on a live 8.0.1 dev instance:
metadata via `POST /api/3/fetch_repo_content` (`connectors/info/<name>_<ver>/info.json`
carries `rpm_name`; the `content-hub/` tree does not), install via
`POST /api/integration/install-connector/` (async; poll
`GET /api/integration/connectors/?name=<name>` until `status: Completed`,
observed ~35 s), PUT for updates. Permission probe: POST empty payload →
`400` = authorized, `403` = not; install rights verified with **Playbook
Administrator as the only role** (real install completed). Same single role also
verified for playbook list + import (collection/workflow create, collection
delete); single-workflow GET/PUT/DELETE return `403`. Same role further
verified: picklists read, workflow trigger + `log_list` polling, and connector
configuration create (returns `config_id`) work; configuration DELETE and
module-record create (alerts) return `403` — use `existing_record` in test
plans. Adding **SOC Analyst** enables alert Create/Read/Update (Delete still
`403`). Minimal verified entitlement for the full workflow incl. synthetic test
data = **Playbook Administrator + SOC Analyst**; only workflow/config/record
deletes remain manual. Permissions table gains Connectors-Install and
Configurations-Create rows.

**v2.2** — Missing-connector handling: agent may offer install-then-discover on
dev with explicit user approval. New
generation rule 9: native step types + Jinja first, built-in utility connectors
second, Code Snippet last resort with mandatory justification.

**v2.1** — All endpoints verified against a live 8.0.1 instance. Discovery now
uses `/api/integration/connectors/` + `/api/integration/configuration/` (with
config health). Import-test rewritten to direct CRUD (`POST /api/3/workflows`
nested) after finding the import-wizard endpoints don't process API calls;
execution via `/api/triggers/1/notrigger/<uuid>`; polling via
`/api/wf/api/workflows/log_list/`. Added `--regen-uuids` (instance references
preserved), soft-delete name-conflict handling, forced `isActive` on test
imports. Step 0 gains Method 2: FortiSOAR MCP servers (`/mcp/*`), with bundled
helper playbook `templates/get-uuid-config.json`. Empirical API-key permission
table.

**v2.0** — Instance discovery (`fsr_discover.py`): connector steps bind to real
installed versions and configuration UUIDs. Clarification gate in Step 1: no
generation until requirements are played back and confirmed. Test plan agreed in
Step 2 (scope, generated test data, success criteria). Static validation automated
(`fsr_validate.py`). Live import-test loop with per-criterion pass/fail
(`fsr_import_test.py`), guarded against production. Credential handling rules.

**v1.0** — Initial: schema/catalog/Jinja references, templates, manual checklist.
