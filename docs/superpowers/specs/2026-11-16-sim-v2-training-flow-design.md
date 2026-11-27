# psx_runbot_sim v2: training flow, missing scenarios, config testing

Date: 2026-11-16. Source: `psxrunbot-simulator-brief.md` (version 2) and
`psxrunbot-training-plan.md`. Approved in conversation by Ahmad with one
adjustment: put more weight on improving the existing flow, judged by how a
training session actually runs.

## Intent

The simulator exists so that a trainer can run the 90 minute psxrunbot session
live, shoot screenshots for guides, and try config changes locally. Today it
has the engine edges right and about 20 scenarios, but the trainer UI is a flat
dropdown on a backend form that does not refresh, every demo starts from the
same empty seed, and nothing lets the trainer stop the engine between stages to
talk. This work makes the tool follow the session instead of the other way
round, then fills the v2 scenario gaps and adds the config-testing tools.

## Goals

1. A trainer can run each of the six training parts from one page, in order,
   without typing, and jump to a prepared state for any part in seconds.
2. The stages of the timeline (webhook, fetch, batch, builds, checks) are
   visible live and can be held one by one.
3. Screenshots are repeatable: fixed names, fixed PR numbers per prepared state.
4. v2 scenarios that are missing are added through real engine code.
5. Config testing: diff an export before loading, list local drift, ask "what
   would happen", preview fetched refs.
6. Everything the page does is callable from `odoo shell` and `./psxsim`.

## Non-goals

- No change to the runbot addon. No rewrite of the container simulator.
- No copy of the GitHub UI.
- S16 ("Only X out of Y merge base matched") stays not reproducible with one
  repo per project.
- Real psxrunbot step logs are not available yet: log text stays generated.
- Realistic back-dated durations (brief T6) are left for a later pass.
- Not updating the runbot clone: it stays on `1fc0440`; the brief was checked
  on `8081a06`, which is not in the local clone. Engine references used by new
  code are re-checked against `1fc0440`.

## Anti-goals

- A scenario that writes final records (build results, statuses) by hand.
- A hold or gate that changes what the engine decides. Gates may only delay.
- Sim-only UI showing up in a runbot screenshot with no way to hide it.

## Approaches considered

A. Keep the backend transient form and add more buttons and scenarios.
   Cheapest, but the form cannot refresh by itself, so the timeline cannot be
   watched, and 30 flat scenarios do not match a six-part session.

B. (picked) Replace the form with a trainer console page (`/sim/trainer`, a
   plain controller page with a small polling script) organised by training
   part, backed by a storyboard defined once in Python. All actions stay model
   methods on `psx.sim.scenario` / `psx.sim.trainer`, so the shell and CLI use
   the same code. Prepared states are snapshots built by `./psxsim prepare`.

C. A browser overlay injected into every runbot page. Keeps the trainer on
   runbot pages, but puts sim UI in the screenshots and is fragile against
   runbot template changes. Only a small, hideable user-switch chip is kept
   from this idea.

B is my call (Ahmad delegated the how). The old form and its view are removed
so there is one UI to maintain.

## Design

### 1. Storyboard (single source)

`models/storyboard.py`: `PARTS`, a list of six parts matching the training
plan. Each part has a title, the prepared state it starts from, and ordered
steps. A step has: key, label, the talking point (what to say and what to
show), the action (a scenario method name with arguments, or none for "show
this page"), links to open (bundle, PR, batch, build errors), the access level
it demonstrates (YOU / ADVANCED / ADMIN), and the brief scenario ids it covers.
The console, `./psxsim storyboard` (prints markdown for the README and the
handout) and the tests all read this list.

Part content, from the training plan:
- Part 1 fundamentals: happy path in step mode (hold at each stage).
- Part 2 setup checklist: push without PR, draft then ready, branch naming,
  Configuration row, new client repo through the setup tool path (with the
  no-module variant).
- Part 3 base commit: merge into 19.0 not fetched, next PR event fetches it,
  push-webhook switch, psae-internal moved, Limit reached, autorebase.
- Part 4 making it green: prepared state already holds finished PRs for
  failing test, test error, WARNING, install traceback, security finding,
  pre-commit, limit, a standard failure on the 19.0 base and a flaky test.
  Live steps: rebuild the flaky child, "without branch commits", parse build
  logs, test some modules (custom trigger and bundle.modules false green),
  time exceeded.
- Part 5 controls and permissions: the three users, bundle actions, rebuild,
  kill, prioritize, pending builds (pause, slots).
- Part 6 under the hood: reuse (empty commit), pending and assignment, and
  repo lifecycle (transferred repo, decommissioned repo, dependency dropped
  from a trigger).

### 2. Trainer console

`/sim/trainer` (admin only), replacing the transient form:
- Left: parts and their steps. Each step shows its talking point, a Run button
  when it has an action, its links, and a done mark for this session.
- Top bar: "Go to start of part N" (restores that part's prepared state),
  "Reset to seed", step mode toggle with a "Next stage" button, speed presets
  (demo / psxrunbot delays), builder pause and slots, current user with
  switch links, screenshot mode toggle.
- Right: live timeline of the PR in focus (default: the last PR touched), as
  five stages with their real records: webhook delivery (state, HTTP code),
  fetch (hook time, runbot branch), batch (state, seconds left in the process
  delay, log lines), builds (one row per slot: trigger, config, link type,
  state), checks as GitHub would list them (last status per context on the
  head sha, plus statuses created but not yet sent). Polls a JSON route every
  2 seconds.
- Below: open PRs with Ready / Push / Merge / Close, the free "developer push"
  form, engine status, tools (request fetch, parse logs, skip clock).

### 3. Stage holds (step mode)

Five gates stored in `ir.config_parameter` (`psx_sim.hold`, a set of stage
names). Each gate only delays:
- webhook: queued deliveries are not sent until released.
- fetch: `Runbot._fetch_loop_turn` override skips the turn while held.
- batch: `Batch._process` override leaves preparing batches alone while held.
- builds: the builder host is paused (stock `host.paused`).
- checks: `CommitStatus._send_to_process` override sends nothing while held.

Step mode on = all gates closed; "Next stage" opens the next closed gate for
the PR in focus's stage and re-closes it once that stage has happened, so the
trainer advances one stage per click. Off = all open. The batch and fetch
overrides are new patch points and go in the report as "middle, delay only".

### 4. Prepared states and reset

`./psxsim prepare` (run at the end of `init`, or alone): from the seed, runs a
preparation script per part with the stock processes, waits for it to settle,
and saves snapshot `part<N>`. `./psxsim goto <part>` and the console button
restore it (same mechanism as reset, a few seconds). Preparation is scripted
and sequential, so PR numbers and names are the same every time.

Names: scenario branches no longer embed the PR counter. Each storyboard step
has a fixed branch name; a second run of the same step in one session appends
`-2`, `-3`. The README gets the naming table (org, repos, branches, PR
numbers, authors, modules).

Seed additions: a second client repo and project (`psae-saltmarsh`), created
through the setup tool path below, and a decommissioned one (`psae-oldquay`)
created the same way and then decommissioned.

### 5. New scenario mechanics (all through engine code)

- Setup tool (`psx.sim.scenario.setup_tool(repo)`): the same writes as the
  exported "Create PS project" action plus what psxrunbot projects received
  afterwards (fetch flags, security and precommit triggers, light config),
  then the base ref and the empty POST to `/runbot/hook/<remote_id>` (S6).
  Re-running it rewrites `dependency_ids` and so drops psae-internal (S21).
- Decommission (`decommission(repo)`): same writes in the same order as
  `psxrunbot_decommission.py` (mode disabled, remote flags and token cleared,
  triggers archived, builds killed through the engine's kill, project hidden).
  Undo is `setup_tool` again (S28).
- Transfer (`transfer(repo, new_owner)`): the simulated repo changes owner, so
  later webhooks carry the new owner and the hook answers 400 (S27).
- Branch naming (S15): the export has no `forbidden_regex`, so on psxrunbot the
  red "Branch naming" check cannot appear today. The step sets a
  `forbidden_regex` on the client repo as a config experiment, says so in its
  talking point, and reports whether the status is ever sent (brief T8).
- Test some modules (S17): one step adds a custom trigger line with
  `config_data`, one sets `bundle.modules`.
- Permission levels (S26): users `dev` (runbot user), `lead` (advanced) and
  `admin`, password equal to login, with `/sim/as/<login>` to switch session
  (allowed for these users only; the server listens on 127.0.0.1). A small
  chip on runbot pages shows the current user and the switch links.
- Screenshot mode: hides the chip and the "simulated" header badge.
- Push-event switch for the planned webhook fix: already exists per repo
  (`hook_events`); exposed in the console.

### 6. Config testing

- `psx.sim.config.snapshot()`: normalized dump of the config models (projects,
  repos, remotes without tokens, triggers, configs, steps, step orders, module
  filters, error regexes, runbot parameters, runbot views), keyed by names,
  not ids.
- Diff before load: run the loader inside a savepoint, snapshot, roll back,
  compare with the current snapshot. Output per model and record: added,
  removed, changed fields. `./psxsim diff <export.json>` and a console panel.
- Drift: the snapshot is stored after each load; `./psxsim drift` and the
  panel compare it with now, as a list that can be replayed on psxrunbot.
- What would happen: `whatif(project, bundle kind, draft, options)` builds the
  situation inside a savepoint (a bundle and PR branch on the current heads,
  or an existing bundle), calls the engine's `Batch._prepare`, reads slots,
  configs, expected status contexts and commit links with their match type,
  then rolls back. No re-implementation of the rules.
- Fetch preview: renders `runbot.git_config` for a repo and lists which refs
  of the simulated repository match the rendered refspecs.

### 7. Tests

`tools/scripts/acceptance.py` replaces `smoke.py`: the M1 scenarios with the
acceptance checks of brief section 8 (hook time rows, forced base, batch log
lines, slot link types, status contexts), plus the new mechanics. Unit tests
for the storyboard (every action resolves), snapshot diff, whatif and gates.
`./psxsim test` runs all of it.

### 8. Safety check to do first

Brief T4: the builder's second turn runs `_local_cleanup`, which can drop
local databases named like `12345-...`. Confirm how the current sim handles
it; neutralize the drop if it is live.

### 9. Docs

README: console, parts, naming table, prepare/goto, config testing commands.
REPORT.md: new patch points, new scenario rows tagged TESTED only for what was
run here, differences list. Full re-layout of REPORT.md to the v2 section
numbering is included only as far as the changed sections.

## Order of work

1. Safety check (T4), storyboard, console, stage holds, fixed names.
2. Seed additions and new scenario mechanics, demo users.
3. Prepared states (`prepare`, `goto`).
4. Config testing.
5. Acceptance tests, README, REPORT.

## Left to the builder

Page layout details, polling payload shape, exact step wording, snapshot file
layout, which existing dashboard helpers are kept or folded into
`psx.sim.trainer`.
