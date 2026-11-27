# psx_runbot_sim v2 Training Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the simulator follow a six-part training session (console, stage holds, prepared states), add the missing v2 scenarios, and add config-testing tools.

**Architecture:** One storyboard defined in Python drives a trainer console page (`/sim/trainer`), the CLI and the tests. All actions are model methods (`psx.sim.scenario`, `psx.sim.trainer`, `psx.sim.config`) so UI, shell and `./psxsim` share code. Engine code stays stock; new overrides only delay (gates) or fake an edge.

**Tech Stack:** Odoo 19 addon `psx_runbot_sim` (Python, QWeb, a small vanilla JS file), stock runbot at `../runbot` (`1fc0440`), launcher `./psxsim`, PostgreSQL template snapshots.

**Spec:** `docs/superpowers/specs/2026-11-16-sim-v2-training-flow-design.md` (and `psxrunbot-simulator-brief.md`, `psxrunbot-training-plan.md`).

## Global Constraints

- Do not modify anything under `../runbot`.
- Strictly local: no network, no real tokens. Placeholder token stays `sim-placeholder-not-a-token`.
- A scenario never writes final records (build results, statuses, batch logs) by hand.
- A gate only delays; it never changes an engine decision.
- Sim-only UI on runbot pages must be hideable (screenshot mode).
- Invented names only: org `odoo-ps`, clients `psae-dunewave`, `psae-saltmarsh`, `psae-oldquay`; developers from `models/sim.py::DEVELOPERS`.
- Demo users: logins `dev`, `lead`, `admin`; password equals login.
- Every UI action has a model method reachable from `odoo shell`.
- No commit unless Ahmad asks (session rule); "checkpoint" below means run the listed verification.
- Run commands with `PSXSIM_DB=psxsimdev ./psxsim ...` from the repo root. Odoo tests: `./psxsim test` (tag `psx_sim`).

## Review Focus

1. A step is run twice in one session (branch already exists, PR already open): it must make a `-2` branch, not crash or push onto the old PR.
2. "Go to part N" when snapshot `partN` was never prepared: clear message with the command to run, not a traceback or a half reset.
3. Step mode left on, then reset or goto: gates must come back open (the snapshot's own value is cleared after restore), otherwise the sim looks dead.
4. `whatif` or export diff raising in the middle: the savepoint must roll back; no stray bundle, batch, branch or config change remains.
5. A user switched to `dev` opens `/sim/trainer`: gets a page with the switch links back to `admin`, not a 404 dead end.

---

## File Structure

- Create `psx_runbot_sim/models/storyboard.py`: `PARTS` data and lookup helpers. No ORM.
- Create `psx_runbot_sim/models/trainer.py`: `psx.sim.trainer` (run step, timeline, gates, speed, users, goto/reset), folding in what is kept from `models/dashboard.py`.
- Create `psx_runbot_sim/models/lifecycle.py`: `setup_tool`, `decommission`, `transfer` on `psx.sim.scenario` (inherit).
- Create `psx_runbot_sim/models/config_tools.py`: `psx.sim.config` (snapshot, diff, drift, whatif, fetch preview).
- Create `psx_runbot_sim/controllers/trainer.py`, `views/trainer_templates.xml`, `static/src/js/trainer.js`, `static/src/js/sim_chip.js`.
- Create `psx_runbot_sim/tools/scripts/prepare_parts.py`, `tools/scripts/acceptance.py`.
- Modify `models/runbot_patches.py` (gates, cleanup guard), `models/sim_github.py` (webhook hold, transfer), `models/scenario.py` (fixed names, new changes), `models/seed.py` (two more repos, users), `models/loader.py` (store snapshot), `psxsim` (prepare, goto, diff, drift, whatif, storyboard), `views/menus.xml`, `__manifest__.py`, `tests/test_sim.py`, `README.md`, `REPORT.md`.
- Delete `models/dashboard.py`, `views/sim_dashboard_views.xml`, `tools/scripts/smoke.py` once their replacements pass.

---

### Task 1: Cleanup guard (brief T4)

**Files:** Modify `psx_runbot_sim/models/runbot_patches.py`; Test `psx_runbot_sim/tests/test_sim.py`.

**Produces:** `runbot.build._local_pg_dropdb(dbname)` override that refuses any database not created by the simulator.

- [ ] Step 1: Test `test_local_dropdb_is_neutralized`: patch `odoo.addons.runbot.models.build.local_pgadmin_cursor` with a mock; call `env['runbot.build']._local_pg_dropdb('12345-19-0-all')`; assert the mock was not called.
- [ ] Step 2: Run `./psxsim test`; expect that test to fail.
- [ ] Step 3: Override `BuildResult._local_pg_dropdb` in `runbot_patches.py`: log `psx_runbot_sim: not dropping local database %s (simulated builds have no real database)` and return. Docstring tagged `SIM PATCH (edge)`.
- [ ] Step 4: Run tests; expect pass.

### Task 2: Stage gates

**Files:** Modify `models/runbot_patches.py`, `models/sim_github.py`, `models/sim.py`; Test `tests/test_sim.py`.

**Produces (on `psx.sim`):**
- `STAGES = ('webhook', 'fetch', 'batch', 'builds', 'checks')`
- `_held() -> set[str]` (reads `psx_sim.hold`, comma separated)
- `_set_held(stages: Iterable[str]) -> None` (also sets `paused` on builder hosts to `'builds' in stages`)
- `_release(stage: str) -> None`

Gate points: `SimGithubEvent._deliver` returns without sending when `webhook` is held (events stay `queued`); `Runbot._fetch_loop_turn` returns `default_sleep` when `fetch` is held; new override `Batch._process` skips batches in state `preparing` when `batch` is held and calls `super()` for the rest; `CommitStatus._send_to_process` returns when `checks` is held. Releasing `webhook` delivers queued events.

- [ ] Step 1: Tests: `test_gate_webhook_holds_delivery` (hold, `_queue` an event, call `_deliver`, assert state `queued` and no HTTP call via patched `requests.post`); `test_gate_batch_holds_preparing` (create a bundle and a preparing batch, hold `batch`, call `batch._process()`, assert state still `preparing`); `test_set_held_pauses_builder`; `test_release_unknown_stage_raises` (`ValueError`).
- [ ] Step 2: Run; expect failures.
- [ ] Step 3: Implement as above.
- [ ] Step 4: Run; expect pass.

### Task 3: Fixed names and repeatable steps

**Files:** Modify `models/scenario.py`; Test `tests/test_sim.py`.

**Produces:** `psx.sim.scenario._free_branch(repo, name) -> str` returning `name`, or `name-2`, `name-3`... when the branch exists in the simulated repo; `open_pr(...)` and the trainer use it. No PR counter in branch names.

- [ ] Step 1: Test `test_free_branch_suffix`: repo with branches `19.0-route-codes` and `19.0-route-codes-2` gives `19.0-route-codes-3`; unknown name is returned unchanged.
- [ ] Step 2: Run; fail. Step 3: implement. Step 4: pass.

### Task 4: Lifecycle mechanics and seed additions

**Files:** Create `models/lifecycle.py`; Modify `models/seed.py`, `models/sim_github.py`, `models/__init__.py`, `psxsim` (`INIT_SCRIPT`, wait list); Test `tests/test_sim.py`.

**Produces (on `psx.sim.scenario`):**
- `setup_tool(repo, with_module=True) -> runbot.project`: creates or re-applies project (group, `use_light_draft`), hook repo, remote `git@github.com:<org>/<repo>` (fetch_pull on, fetch_heads off, send_status on, placeholder token), triggers `ci/psxrunbot` (deps odoo, enterprise), `ci/security`, `ci/precommit`, manual `ci/coverage`, copying config, light config and flags by name from the `psae-dunewave` triggers; re-activates archived triggers and sets mode hook; always rewrites `dependency_ids` to odoo and enterprise. Then creates the `19.0` ref at the default branch head if missing and POSTs an empty body to `/runbot/hook/<remote_id>` after commit.
- `add_dependency(project_name, repo_name='psae-internal')`.
- `decommission(repo)`: order from `../runbot/Claude outputs/psxrunbot_decommission.py`: repo mode disabled; remote `fetch_pull`, `fetch_heads`, `send_status` off and token cleared; triggers archived; pending builds written done/killed, testing and running ones through `build._ask_kill()`; project `hidden`.
- `transfer(repo, new_owner)`: renames the simulated repo's owner (bare and work dirs moved); runbot records untouched.
- `set_branch_naming_rule(repo, regex, message)` for S15.
- `set_test_modules(bundle, mode, ...)`: `mode='custom'` adds a custom trigger line with `config_data` `{'install_module_pattern': ..., 'test_tags': ...}`; `mode='modules'` writes `bundle.modules`.

Seed: `_create_repositories` also creates `odoo-ps/psae-saltmarsh` (client-shaped, one module) and `odoo-ps/psae-oldquay`; `INIT_SCRIPT` calls `setup_tool` on both, `add_dependency` nowhere for them, and after the first base batches are green calls `decommission` on `psae-oldquay`. Demo users `dev` (`runbot.group_user`), `lead` (`runbot.group_runbot_advanced_user`) created by `psx.sim.seed._create_users()`; `admin` keeps runbot admin.

- [ ] Step 1: Tests (TransactionCase, loader fixture from `_export()` extended with the three more triggers): `test_setup_tool_creates_project_like_client` (four triggers with the listed ci_contexts, remote flags, coverage manual); `test_setup_tool_rerun_drops_extra_dependency`; `test_decommission_writes` (mode, flags, token False, triggers inactive, project hidden, a pending build is done/killed); `test_setup_tool_undoes_decommission`; `test_demo_users_groups`.
- [ ] Step 2: Run; fail. Step 3: implement. Step 4: pass.
- [ ] Step 5: End to end: `./psxsim init --force`; expect base batches green for `psae-internal`, `psae-dunewave`, `psae-saltmarsh`; `psae-oldquay` disabled and hidden; snapshot `seed` saved.

### Task 5: Storyboard

**Files:** Create `models/storyboard.py`; Test `tests/test_sim.py`.

**Produces:**
- `PARTS: list[dict]` with keys `key` (`part1`..`part6`), `title`, `minutes`, `intro`, `steps`; each step `{'key', 'label', 'say', 'action' (method name on psx.sim.trainer or None), 'args' (dict), 'level' ('YOU'|'ADVANCED'|'ADMIN'|None), 'covers' (list of 'S1'..), 'links' (list of link kinds: 'pr', 'bundle', 'batch', 'errors', 'events', 'base_bundle')}`.
- `step(key) -> dict`, `part_of(step_key) -> dict`, `as_markdown() -> str`.

Content: the part breakdown in spec section "Storyboard"; talking points reuse the texts of `dashboard.py::SCENARIOS` where the scenario already exists.

- [ ] Step 1: Tests: `test_storyboard_keys_unique`; `test_storyboard_actions_resolve` (every `action` is a method of `psx.sim.trainer` whose signature accepts `args`); `test_storyboard_covers_m1` (union of `covers` includes S1, S2, S3, S4, S5, S7, S8, S10, S18, S22, S24).
- [ ] Step 2: Run; fail (after Task 6 skeleton exists for resolution, so write Task 6 method stubs first if needed). Step 3: write data. Step 4: pass.

### Task 6: Trainer model

**Files:** Create `models/trainer.py`; Delete `models/dashboard.py`; Modify `models/__init__.py`, `security/ir.model.access.csv`; Test `tests/test_sim.py`.

**Consumes:** Tasks 2 to 5.

**Produces (`psx.sim.trainer`, AbstractModel):**
- `run_step(step_key, author=None) -> dict` `{'message': html, 'focus': {'repo': full_name, 'number': int} | None}`; stores the focus PR in `psx_sim.focus`.
- One `do_<name>(**args)` method per scenario kind (ported from `dashboard.py::action_run_scenario` branches and follow-ups, plus the Task 4 mechanics); each returns the same dict.
- `timeline(repo_full_name=None, number=None) -> dict` with keys `pr`, `stages` (list of five `{'key', 'label', 'state' ('waiting'|'held'|'active'|'done'), 'detail', 'rows'}`), `checks` (last sent status per context on the head sha, plus `unsent` runbot statuses), `held`, `step_mode`.
- `set_step_mode(on: bool)`, `next_stage() -> str` (releases the first held stage that is not `done` for the focus PR; when step mode is on the gate closes again on the next `timeline()` call that sees the stage `done`).
- `set_speed(preset=None, step_seconds=None, process_delay=None, status_delay=None, slots=None)` with presets `demo` (6, 10, 3) and `psxrunbot` (6, 60, 120).
- `engine() -> dict` (hosts, build counts), `open_prs() -> list[dict]`, `pr_action(repo, number, action, kind=None)`.
- `goto(name)` / `snapshot(name)`: launches `psxsim reset|snapshot`, raising `UserError('Prepared state "part3" does not exist. Run ./psxsim prepare first.')` when the snapshot is missing (check `var/snapshots/<name>.tar.gz`).
- `set_screenshot_mode(on)`.

- [ ] Step 1: Tests: `test_timeline_shape_without_pr`; `test_next_stage_order` (hold all, `next_stage()` returns `webhook`, then `fetch`...); `test_goto_missing_snapshot_message`; `test_run_step_twice_uses_new_branch` (patch `_commit`/`_open_pr` to record branch names); `test_set_speed_preset_psxrunbot` (projects get `process_delay` 60, param `psx_sim.status_delay` `120`).
- [ ] Step 2: Run; fail. Step 3: implement. Step 4: pass.

### Task 7: Console page, user switch, chip

**Files:** Create `controllers/trainer.py`, `views/trainer_templates.xml`, `static/src/js/trainer.js`, `static/src/js/sim_chip.js`; Delete `views/sim_dashboard_views.xml`; Modify `views/menus.xml` (act_url to `/sim/trainer`), `views/sim_github_templates.xml` (badge hidden in screenshot mode, link to console), `__manifest__.py`.

**Consumes:** Task 6 methods.

**Produces routes:**
- `GET /sim/trainer` (auth user; non-admin demo users get a minimal page with the switch links).
- `POST /sim/trainer/call` (type `jsonrpc`, admin): `{'method': one of an allow-list of psx.sim.trainer methods, 'args': {}}`.
- `GET /sim/trainer/state` (JSON: timeline, engine, open PRs, held, speed).
- `GET /sim/as/<login>`: only `dev`, `lead`, `admin`; authenticates the session with password equal to login and redirects to `redirect` param or `/runbot`.
- `/odoo/psx-sim` keeps working (redirect to `/sim/trainer`).

Layout as in spec section "Trainer console". `sim_chip.js` (in `runbot.assets_frontend`) shows current user and switch links bottom-right unless `psx_sim.screenshot_mode` is on (value embedded by a tiny inherited template on `runbot.layout`).

- [ ] Step 1: HttpCase tests (tag `psx_sim`): `test_trainer_page_admin_200`; `test_trainer_call_rejects_unknown_method`; `test_switch_user_then_trainer_shows_switch_links` (as `dev`: status 200 and contains `/sim/as/admin`); `test_switch_refuses_other_login` (404).
- [ ] Step 2: Run; fail. Step 3: implement. Step 4: pass.
- [ ] Step 5: Live check with processes running: open `/sim/trainer`, run Part 1 in step mode, confirm each "Next stage" advances exactly one stage and the checks panel ends green.

### Task 8: Prepared states

**Files:** Create `tools/scripts/prepare_parts.py`; Modify `psxsim`; Modify `README.md`.

**Produces CLI:** `psxsim prepare [part...]` (for each part: reset `seed`, start, run that part's preparation function from `prepare_parts.py` through the shell, wait until no batch is preparing and no build is pending or testing, stop, snapshot `partN`); `psxsim goto <partN|seed|name>` (alias of reset); `psxsim storyboard` (prints `as_markdown()`); `init` ends with `prepare`. After any restore, `psx_sim.hold` is cleared and builder hosts unpaused.

Preparation content: part1 = seed. part2 = seed. part3 = one green PR ready to merge, one open PR to push on, psae-internal with a PR open. part4 = the planted-problems set listed in the spec plus the standard failure on base and build logs not yet parsed. part5 = two green PRs, one building PR is not needed (trainer starts it). part6 = one green PR (for reuse); `psae-saltmarsh` with an open PR for transfer.

- [ ] Step 1: Implement. Step 2: `./psxsim prepare`; expect snapshots `part1`..`part6` listed by `./psxsim status`.
- [ ] Step 3: `./psxsim goto part4`; expect the PR list and numbers identical on two consecutive runs (compare `open_prs()` output).

### Task 9: Config testing

**Files:** Create `models/config_tools.py`; Modify `models/loader.py`, `psxsim`, console (a "Config" panel calling these); Test `tests/test_sim.py`.

**Produces (`psx.sim.config`):**
- `snapshot() -> dict[model_label, dict[record_key, dict[field, value]]]`, keys by name (triggers by `project/name`), many2one as names, tokens excluded.
- `compare(old, new) -> list[dict]` `{'model', 'record', 'change' ('added'|'removed'|'changed'), 'fields': {name: [old, new]}}`.
- `diff_export(path, client_short=None) -> list[dict]` (loader inside `env.cr.savepoint()`, forced rollback).
- `drift() -> list[dict]` against the snapshot stored in attachment `psx_sim.config_baseline` by the loader.
- `whatif(project, bundle='new_dev'|'base'|<name>, draft=False, modules=None, trigger_mode=None) -> dict` `{'slots': [{'trigger', 'config', 'starts', 'link_type', 'contexts'}], 'commits': [{'repo', 'sha', 'match_type', 'subject'}], 'warnings': [batch log lines]}`, built in a savepoint with the engine's `Batch._prepare`, always rolled back.
- `fetch_preview(repo_name) -> dict` `{'config': str, 'refspecs': [...], 'refs': [matching ref names]}`.

CLI: `psxsim diff FILE`, `psxsim drift`, `psxsim whatif --project P [--bundle B] [--draft]`, `psxsim refs REPO`, printing tables.

- [ ] Step 1: Tests: `test_compare_changed_field`; `test_diff_export_rolls_back` (project count unchanged after, diff lists the added project); `test_drift_after_local_edit` (change a trigger's `manual`, drift has one `changed` row with that field); `test_whatif_rolls_back_on_error` (patch `_prepare` to raise; no new bundle/batch remains, error propagates as `UserError`); `test_fetch_preview_base_only` (remote with fetch_heads off: refspecs include `refs/pull/*/head`).
- [ ] Step 2: Run; fail. Step 3: implement. Step 4: pass.
- [ ] Step 5: Live: `./psxsim whatif --project psae-dunewave --draft` lists light configs and `(light)` contexts.

### Task 10: Acceptance tests and docs

**Files:** Create `tools/scripts/acceptance.py`; Delete `tools/scripts/smoke.py`; Modify `psxsim` (`run_tests`), `README.md`, `REPORT.md`.

- [ ] Step 1: `acceptance.py`: keep the smoke checks, named by scenario id, and add the brief's checks: S1 (hooktime row, forced base, "New head of branch", "Using batch", no build on coverage slot, pending then success), S2, S3 (no plain context on the sha), S4 (throttle log, "Skipping batch"), S5, S7, S8, S10, S18 (no new hooktime on closed, base batch on next PR event, push switch), S22, S24, S6, S17, S21, S27 (400, no hooktime), S28 (statuses stay pending, forced batch has no slots). Ends with `ACCEPTANCE RESULT: <passed>/<total>`.
- [ ] Step 2: `./psxsim test`; expect all unit tests pass and the acceptance line with zero FAIL. Fix or record each failure as a finding in REPORT.md (an acceptance check that psxrunbot's config cannot satisfy is a finding, not a bug).
- [ ] Step 3: README: console, parts, naming table, prepare/goto, config commands, where sim state lives (`var/`, `../runbot/runbot/static`). REPORT.md: new patch points (gates, dropdb guard, session switch), scenario rows for what was run, T4 and T8 results, differences. Tags TESTED only for what ran here.
