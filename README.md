# psxrunbot simulator

A local runbot that behaves like psxrunbot, for training demos, documentation
screenshots and testing config changes before they go to psxrunbot.

It runs the stock runbot addon (unmodified) and the stock runbot scripts. Only
the edges are simulated: GitHub (API, git hosting, webhooks), the Docker
daemon, nginx. Nothing connects to GitHub or psxrunbot, and no real token is
used. See [REPORT.md](REPORT.md) for what is real, what is simulated, and how
it differs from psxrunbot.

- Addon: `psx_runbot_sim/`
- Launcher: `./psxsim`
- Runtime data: `var/` (snapshots, simulated GitHub repos, logs) and runbot's own `../runbot/runbot/static/{build,repo,sources,nginx,docker}` (git-ignored by runbot)
- Design and plan of the training flow: `docs/superpowers/`
- License: LGPL-3 (`LICENSE`), as runbot.

The simulator needs an export of a real psxrunbot configuration to start
from: `psxsim init` loads `psxrunbot_config.json`. The export is made with
`psxrunbot_export.py` (read-only, needs psxrunbot access and an API key). It
holds real client names, so it is git-ignored and never committed: keep it
local.

## Requirements

- runbot checkout at `../runbot` (branch 19.0), Odoo 19.0 sources and venv
  (defaults: `/home/odoo/odoo-dev/odoo-19.0`, `/home/odoo/odoo-dev/venv-19.0`;
  override with `PSXSIM_RUNBOT`, `PSXSIM_ODOO`, `PSXSIM_PYTHON`).
- Python packages needed by runbot in that venv: `docker` (7.1.0 on Python
  3.12; no Docker daemon is needed), `unidiff`, `markdown`, `matplotlib`.
- Local PostgreSQL where the current user can create databases, `git`, `curl`.
- No Docker daemon, no nginx, no network.

Builds write their files in runbot's own `runbot/static/{build,repo,sources}`
(git-ignored by runbot). Run one simulator database at a time.

## Install

```
./psxsim init                       # database "psxsim", port 8099, export psxrunbot_config.json
./psxsim init --export other.json --client sandcastle --force   # other export / client name, recreate
./psxsim init --no-prepare          # skip the prepared states of the training parts (faster)
```

`init` creates the database, installs `psx_runbot_sim`, loads the export
(renaming the client project to `psae-<client>`, default `psae-dunewave`),
creates the simulated GitHub repositories and the demo users, creates a second
client (`psae-saltmarsh`) and a client that is then decommissioned
(`psae-oldquay`) through the setup tool path, runs the stock processes until
the 19.0 base batches are green, and saves the snapshot `seed`. It then builds
one prepared state per training part (`./psxsim prepare`). Credentials found in
the export are refused and listed.

Logins (local only, password = login): `admin` (runbot admin), `lead`
(advanced user), `dev` (basic access).

## Start and stop

```
./psxsim run          # start everything, stay in the foreground, Ctrl-C stops
./psxsim start        # or in the background
./psxsim stop
./psxsim status
./psxsim logs builder # web | leader | builder
```

Pages:
- trainer console: http://localhost:8099/sim/trainer
- runbot: http://localhost:8099/runbot
- simulated GitHub: http://localhost:8099/sim/github

Another database or port: `PSXSIM_DB=psxsim2 PSXSIM_PORT=8098 ./psxsim ...`

## Trainer console

`/sim/trainer` (admin) follows the training deck of 2026-11-25 and its speaker
notes (storyboard brief version 4): one tab per part (Part 0 to Part 7), and in
each part the steps in the order they are taught. The part header gives the
minutes (and the demo minutes) and the article the slide footers point to, as
a pointer for later: no step reads the article. Part 0 and Part 1 have no demo
and no **Start of part** button; Part 1 is marked *no demo* (its prepared state
is kept for screenshots).

- A step has a talking point (what happens, what to show), links to the pages
  to open, and a **Run** button when the trainer triggers something. Steps
  marked *show* are done on the stock runbot pages. A yellow **ASK** line is
  the prediction question of the notes: ask the room before clicking.
- The badge says who a change reaches: MY BUNDLE (teal), MY CLIENT PROJECT
  (orange) or SHARED (coral), the colours of the scope rings on the slides.
  *optional* marks a step to run only if time allows. Some steps have a second
  button for what follows once the engine got there (Skip clock, Delete the
  line). Links marked *external* open the real R&D runbot.
- **Start of part N** restores the prepared state of that part (a few seconds,
  the page reloads by itself). No need to replay the earlier parts.
- The right column is the live **timeline** of one pull request: webhook,
  fetch, batch, builds, checks, each with the records the engine produced, and
  the checks as GitHub lists them. Click a PR in "Open pull requests" to follow it.
- **Step mode** holds the engine between stages. **Next stage** lets exactly
  one stage happen (webhook, fetch, batch, pending checks, builds, final
  checks), so a slide can be shown in between. A hold only delays: the engine
  code is the stock one. Single stages can be held from Tools.
- **Demo speed / psxrunbot delays** switches the process delay (10 s / 60 s)
  and the status delay (3 s / 120 s).
- **Open runbot as** dev / lead / admin switches the session without the login
  form. On runbot pages a small chip (bottom right) shows the current user and
  the switch links.
- **Screenshot mode** hides the chip and the simulator hints on the simulated
  GitHub pages. runbot pages are the stock ones.
- **Tools** (bottom): free developer push on any repository, engine actions
  (among them "Rebase and push" and "Simulated autorebase" on the PR in focus;
  autorebase is for config experiments, it has no storyboard step), speed
  fields, snapshots, and the config-testing panel.

## Prepared states, reset, snapshots

```
./psxsim prepare            # build part1..part7 from the seed (about 15 minutes)
./psxsim prepare part4      # only one
./psxsim goto part4         # restore it (same as the console button)
./psxsim reset              # back to the seed
./psxsim snapshot before-demo ; ./psxsim goto before-demo
```

A snapshot is a template database plus an archive of the simulated GitHub
repositories and runbot's build/repo/sources folders, under
`var/snapshots/<database>/`. Restoring one clears the stage holds and the
"done" marks. Prepared states are built by a script
(`psx_runbot_sim/tools/scripts/prepare_parts.py`), sequentially, so pull
request numbers and names are the same every time.

Each snapshot records a fingerprint of the addon (models, views, data). When
`psx_runbot_sim` changed since the snapshot was taken, restoring it upgrades
the addon on the restored database (about 15 s more) and says so: pages and
fields are current, but the content was still made by the old code. Run
`./psxsim prepare` after changing the addon to rebuild the prepared states.
The seed snapshot is saved again after its upgrade, so this happens once.

| Prepared state | Content |
|---|---|
| `seed`, `part2` | green 19.0 base batches for psae-internal, psae-dunewave, psae-saltmarsh; psae-oldquay decommissioned; no PR |
| `part1` | one green PR `19.0-route-codes` (#1). Part 1 has no demo: screenshots and the article only |
| `part3` | two green PRs: `19.0-route-codes` (#1), `19.0-dispatch-board` (#2) |
| `part6` | as `part3`, and `19.0-dispatch-board` carries a custom line (ignored_tests) with its `ci/psxrunbot (custom)` check |
| `part4` | one PR per failure: `19.0-discount-rules` (#1), `19.0-dispatch-export` (#2), `19.0-delivery-zones` (#3), `19.0-order-priority` (#4), `19.0-export-flag` (#5), `19.0-delivery-slots` (#6); odoo/odoo broken, client 19.0 base red, `19.0-loyalty-points` (#7) red from the standard failure |
| `part5` | `19.0-delivery-notes` (#1, merged: client code with `Markup(` lines on 19.0); `19.0-route-report` (#2, findings), `19.0-report-cleanup` (#3, green), `19.0-report-comment` (#4, one finding), `19.0-customer-import` (#5, 60 commits, Limit reached), `19.0-drop-precommit` (#6, no pre-commit config), `19.0-receipt-markup` (#7, PY014 on good code); psae-sandgate (Sand Gate Builders, set up in this state) `19.0-site-visits` (#1, No mergebase found: its batch was prepared before the first 19.0 batch was ready); `19.0-confirmation-trace` (#8, merged: an untidy file on 19.0); `19.0-log-confirmations` (#9, only ci/precommit red) |
| `part7` | `19.0-route-codes` (#1) green; psae-saltmarsh `19.0-price-lists` (#1) green; `psae-palmgate` (Palm Gate Interiors) set up by the tool, its GitHub webhook removed since |

Part 0 has no prepared state.

## Names (fixed, invented)

| What | Value |
|---|---|
| Organisation | `odoo-ps` (client repos, psae-internal), `odoo` (odoo, enterprise) |
| Main client | `psae-dunewave` (Dunewave Logistics LLC): modules `dunewave_sale`, `dunewave_stock`, `dunewave_hr` |
| Second client | `psae-saltmarsh` (Saltmarsh Trading FZE): module `saltmarsh_sale`; transferred to `saltmarsh-trading` in part 7 |
| Decommissioned client | `psae-oldquay` (Old Quay Marine Services) |
| New client repo (part 5) | `psae-sandgate` (Sand Gate Builders): module `sandgate_sale`; PR `19.0-site-visits` |
| Client without webhook (part 7) | `psae-palmgate` (Palm Gate Interiors): module `palmgate_sale`; PR `19.0-showroom-orders` |
| New repos (setup tool, Tools and tests only) | `psae-corallane` (Coral Lane Hospitality), `psae-northpier` (North Pier Catering, no module) |
| Shared repo | `psae-internal` (module `psae_base` and others) |
| Developers | Lina Haddad `lina-dw`, Omar Farouk `omar-dw`, Sara Nouri `sara-ps`, Yusuf Kaya `yusuf-ps` |
| runbot users | `admin`, `lead` (Layla Lead, advanced), `dev` (Dana Developer, basic) |
| Branches | version `19.0` (staging, runbot base), `main` (production), dev `19.0-<topic>` as listed in the storyboard and the prepared states. Part 2: `19.0-wip-pallet-labels` (push without PR), `19.0-route-codes` (the PR followed; its third rapid push adds the flaky test `test_schedule_next_slot`, red once: step 11 shows it, step 13 rebuilds it), `19.0-delivery-windows` (draft). Part 3: `19.0-route-codes` (#1) merged into 19.0, then `19.0-dispatch-board` (#2) rebased on the new 19.0 head and force pushed by its author Omar Farouk `omar-dw` (step 4: same commit messages and author, new hashes; run again, it is rebased again on the 19.0 head of that run). Part 4 optional: `19.0-bulk-import` (hang), `19.0-print-all-orders` (out of memory). Part 5: see the prepared states. Part 7: `19.0-loyalty-card` on psae-saltmarsh (module `saltmarsh_loyalty`, depends on `psae_base`), `19.0-shared-partner-fix` on psae-internal, `19.0-stock-seals` (pending builds) |
| Hosts | `runbot-leader.sim` (leader), `localhost:8099` (builder) |

A step run twice in one session uses `<branch>-2`, `<branch>-3`.

## Storyboard

Printed from the code with `./psxsim storyboard` (single source:
`psx_runbot_sim/models/storyboard.py`, storyboard brief version 4 on the deck
of 2026-11-25). Scenario ids are those of the simulator brief. Minutes come
from the speaker notes (2-hour slot) and are not timed yet.

### Part 0: Why we are here (2 min, no demo)

No demo: slides only.

**Say**

- The rule: a reviewer does not accept a PR unless psxrunbot is green, including failures the developer did not cause.
- Three exceptions exist; they are covered at the end ("Red, but accepted").
- The article is for later: everything shown today is written down there.

Article: psxrunbot for developers (a pointer for later, not read in the session).

### Part 1: What is psxrunbot (6 min, no demo)

No demo: slides only (the loop, the branches, the model). The finished PR is walked page by page at the end of the Part 2 demo (step 14).

**Prepared state**

- `part1` (one green PR `19.0-route-codes`) is kept for screenshots and the article only. The trainer does not need it.

Article: The model and vocabulary (a pointer for later, not read in the session).

No demo. Prepared state `part1` for screenshots only (`./psxsim goto part1`).

### Part 2: The PR flow, live, end to end (29 min, of which 16 demo)

Follow one PR from push to green, pausing at each stage, then walk the finished PR page by page. 2 minutes of questions at the end.

**Starts with**

- The seed: green 19.0 base batches, no PR.

**Before you start**

- Click **Start of part 2** for a clean state.
- Open **GitHub** and **runbot** in two tabs next to the console.
- Keep the timeline (right column) in view: it shows where the PR is.

**After the demo, the slides**

- Repo setup tool, PR hygiene (article "Setup checklist and PR hygiene").

Article: What happens when you open a PR (a pointer for later, not read in the session).

Prepared state: `part2` (console: "Start of part 2", or `./psxsim goto part2`).

#### 2.1 Push a branch without a PR

*button · S2*

**ASK:** "I push a branch, no PR yet. What appears on psxrunbot?"

**Do**

1. Click **Run**: `19.0-wip-pallet-labels` is pushed, no PR is opened.
2. Open **Webhook deliveries**: the push is "not sent".
3. Open the **runbot** project page: no bundle for that branch.

**Say**

- The repository sends `pull_request` webhooks only, and dev branches are not fetched.

> **Key point:** no PR, no build.

#### 2.2 Turn step mode on

*button*

**Do**

1. Click **Run**: the top bar now shows **Step mode: on**.

**Say**

- Every stage (webhook, fetch, batch, builds, checks) now waits for **Next stage ▶**.
- Nothing is faked: the real engine is only being held between stages.

#### 2.3 Open the PR from 19.0-route-codes

*button · S1*

**Do**

1. Click **Run**: a developer pushes `19.0-route-codes` and opens a PR into `19.0`.
2. Open the **PR** link: GitHub has the PR, runbot knows nothing yet.
3. Click **Next stage ▶** once per stage, and stop on each one (below).

**Show, stage by stage**

- **Webhook**: on **Webhook deliveries**, `pull_request` "opened", HTTP 200; a hook time is recorded.
- **Fetch**: the leader runs `git fetch`; the **Bundle** appears, named after the branch, with base 19.0 because the PR targets 19.0.
- **Batch**: preparing during the process delay (60 s on psxrunbot), then `Using batch [N] to define missing commits` and one build per trigger.
- **Checks**: pending statuses reach the PR once a build is about 2 minutes old (on psxrunbot).
- **Builds**: PS-Default starts its child builds.
- **Checks** again: green on the PR.

> **Key point:** the PR webhook starts everything. Checks appear on the PR only after about 2 minutes.

#### 2.4 Turn step mode off

*button*

**Do**

1. Click **Run**: stages flow freely again.

**Say**

- Back to demo speed for the rest of the session.

#### 2.5 Read the batch

*show on runbot · S1*

**Do**

1. Open the **Batch** of `19.0-route-codes`.

**Show**

- Commit list: "New head of branch" for the client repo; odoo, enterprise and psae-internal from the 19.0 base batch.
- Batch log: `Using batch [N] to define missing commits`.
- One slot per trigger, link type "created". ci/coverage has no build: it is manual.

**Say**

- `Using batch [N] to define missing commits` names the 19.0 batch the dependencies came from. Part 3 comes back to it.

#### 2.6 Start ci/coverage

*show on runbot · MY BUNDLE · optional · S1*

**Do**

1. On the **Batch** page, click the start button of the ci/coverage slot.
2. Open the new build.

**Say**

- ci/coverage only runs when someone starts it. Its result is the test result.

#### 2.7 Inside ci/psxrunbot

*show on runbot · S1*

**Do**

1. Open the **ci/psxrunbot build** of `19.0-route-codes`.
2. Open the "Test post install" child, then its step log; search `WebSuite.test_unit_desktop`.

**Show**

- "Install all" first: every client module and what they depend on, no tests. If it fails, nothing else runs.
- Then the children, in parallel: "Test at install" (fresh install, at-install tests) and "Test post install" (restores "Install all", runs the post-install tests, the JS unit suite included).
- "Test extra" only when the trigger defines extra_tests.

**Say**

- Builds created before 2026-11-20 still show a "Test JS suite" child: a build keeps the config it was created with.
- Some projects run PS-Custom-Only instead: one child, the client's own tests only. The trigger's Config field says which.

> **Key point:** the parent takes the worst result of its children. Open the red child to find the error.

#### 2.8 Open a draft PR

*button · S3*

**ASK:** "I open a draft PR and every check turns green. What was tested?"

**Do**

1. Click **Run**: a draft PR is opened from `19.0-delivery-windows`.
2. Open the **PR** link and wait for the checks.
3. Open the **Batch**: the light config (Dummy) ran.

**Show**

- The checks are named `ci/psxrunbot (light)` and so on, and they are green.
- The build log: `Draft PR: nothing to run. Mark the PR ready for review to start the full CI.`

> **Key point:** green "(light)" means untested.

#### 2.9 Mark it ready for review

*button · S3*

**Do**

1. Click **Run**: the draft PR is marked ready for review.
2. Open the **Bundle**: a new batch, with the full configs.
3. Open the **PR**: the real checks next to the old "(light)" ones.

**Show**

- A real batch starts by itself, without a fetch, with the plain check names.
- The old "(light)" checks stay listed on the PR.

> **Key point:** marking the PR ready starts the real CI. No need to push again.

#### 2.10 Rapid pushes

*button · S4*

**ASK:** "I push twice, 30 seconds apart. How many batches?"

**Do**

1. Click **Run**: two commits are pushed on `19.0-route-codes` within the minute.
2. Open the **Batch**: one batch for the two, log `New head on branch ... during throttle phase`.
3. Once that batch is prepared, a third commit lands by itself. Open the **Bundle**.

**Show**

- The previous batch is skipped (`Skipping batch`) and its builds are killed.
- Stop here: do not open the result of the last batch yet. Step 11 asks about it first.

> **Key point:** push when you want a result. Each push cancels the run before it, and the builders are shared with every office.

#### 2.11 The red child

*show on runbot · S4, S7*

**ASK:** "Test post install is red. What does the PR show, and what do you open?"

**Do**

1. Wait until the batch of step 10 has settled (timeline: builds done).
2. Open the **PR** checks view: ci/psxrunbot is red; "Details".
3. On the ci/psxrunbot build, the parent is ko because one child is: open the **Failing build** link, the red "Test post install" child, and its error lines.

**Show**

- Red ci/psxrunbot on the PR, then the red child: that is where the error is.

> **Key point:** red ci/psxrunbot: open the red child. Part 4 reads a failure in depth.

#### 2.12 Empty commit: same build

*button · S5*

**ASK:** "A test failed. I push an empty commit to run it again. What happens?"

**Do**

1. Click **Run**: an empty commit is pushed on `19.0-route-codes`.
2. Open the new **Batch**: the trigger names on the slots are in italics: each build was matched, not created (same build ids as the batch before).

**Show**

- No new build: the red result is reused.

**Say**

- A build is identified by the tree of every repo plus the trigger and its config, not by the commit hash or message.
- So a reworded commit, an amend, or a rebase onto the same 19.0 commit reruns nothing either; a rebase onto a newer 19.0 does.
- "Start a new batch" matches the same builds again.
- To rerun, use Rebuild, on the red child only: the parent picks up the new result.

> **Key point:** same code, same build, failed builds included.

#### 2.13 Rerun on purpose: Rebuild the red child

*show on runbot · MY BUNDLE · S5, S24*

**Do**

1. Open the **Failing build** link: the red "Test post install" child.
2. Click **Rebuild** on it.
3. Open the **Batch** and the **PR** again.

**Show**

- Only that child reruns, as a new child marked "rebuild", and it passes: the test was flaky.
- The old child stays listed, struck through, with a broken chain: its result no longer counts for the parent. The parent and ci/psxrunbot turn green.

> **Key point:** do not kick the runbot, use Rebuild. The PR ends green.

#### 2.14 The finished PR, page by page

*show on runbot · S1*

**Do**

1. Open the **Bundle**: one row per batch, newest on top; the Configuration row (Part 6 comes back to it), the **Actions** dropdown.
2. Open the **Batch**: the commit list per repo, the batch log, one build per trigger.
3. Open the **ci/psxrunbot build**: "Install all", then its children "Test at install" and "Test post install" (the JS suite runs inside post install).
4. Open the struck-through "Post install" child (the one Rebuild replaced), then its full step log: errors are read here.
5. Open the **PR**: one check per trigger; "Details" goes back to the build.

**Say, because this PR went through the whole demo**

- Four batches: the first push, the two quick pushes (skipped, its build killed: the red slot), the push with the flaky test, the empty commit.
- The flaky push's batch is green now: a batch shows the current result of its builds, and Rebuild changed it.
- The ci/psxrunbot build was made for the flaky push and reused by the empty commit: its page lists both batches and shows the commit that created it.
- Two "Post install" children: the struck-through red one no longer counts (broken chain), the green one is its rebuild. The red one still has its error lines.
- The commit statuses page lists ci/psxrunbot error, then pending, then success, on the same commit.

**Show, one term per link, in this order**

- **Project**: one per client repo. odoo and enterprise live in a separate project, "R&D".
- **Repo and remote**: the client repo on GitHub. Dependencies (odoo, enterprise, psae-internal) are other repos.
- **Branch or PR**: what runbot fetched. On client repos only PRs and branches ending in .0 are fetched.
- **Bundle**: everything with the same branch name in a project. Your PR is a bundle; 19.0 is the base bundle.
- **Batch**: one snapshot of commits (yours plus the dependencies) and the builds made from it. A new push makes a new batch.
- **Trigger**: the rule that creates one build and one PR check. Four per client project.
- **Build**: one run of one trigger. A build can have child builds.
- **Check**: the line on the GitHub PR, named after the trigger.

> **Key point:** a push makes a batch, each trigger of the batch makes a build, each build reports one check.

#### 2.15 The 19.0 bundle runs the same triggers

*show on runbot · optional*

**Do**

1. Open **psae-dunewave 19.0**, then its last batch.

**Say**

- The same triggers run on the base bundle: it shows the state of the staging branch.
- ci/security skips base bundles: `Bundle is a base, skipping`.

### Part 3: The base branch (8 min, of which 5 demo)

Does the commit 19.0 is on matter? Yes: dependencies, what is counted and scanned, and what psxrunbot sees of 19.0.

**Starts with**

- Two green PRs: `19.0-route-codes` (#1) and `19.0-dispatch-board` (#2).

**The base slide teaches the rule before the demo**

- A new batch picks the newest 19.0 batch that contains the branch point; only a rebase moves it.

> **Key point:** psxrunbot only learns about a merge into 19.0 when something makes it fetch, and your branch only moves to it when you rebase and push.

Article: The base branch (a pointer for later, not read in the session).

Prepared state: `part3` (console: "Start of part 3", or `./psxsim goto part3`).

#### 3.1 Merge 19.0-route-codes into 19.0

*button · S18*

**ASK:** "A PR is merged into 19.0. Does psxrunbot build 19.0 by itself?"

**Do**

1. Click **Run**: `19.0-route-codes` is merged into `19.0`.
2. Open **Webhook deliveries**: `pull_request` "closed".
3. Open **psae-dunewave 19.0**: no new batch, psxrunbot still has the old head.

**Show**

- The "closed" event records no hook time: no fetch.

> **Key point:** a merge into 19.0 is not seen by psxrunbot by itself.

#### 3.2 Request fetch on the 19.0 bundle

*button · MY BUNDLE · S18*

**Do**

1. In the backend, open the 19.0 bundle of psae-dunewave (**Runbot > Objects > Bundles**), **Action** menu, **Request fetch**. Or click **Run**: the same server action on that bundle.
2. Open **psae-dunewave 19.0**: fetched within seconds, a new base batch, "New head of branch".

**Say**

- Request fetch fetches the bundle's own repos, not the dependencies.

> **Key point:** merged and nothing built? Request fetch on the 19.0 bundle.

#### 3.3 Start a new batch on the dev bundle

*show on runbot · MY BUNDLE · S18, S22*

**ASK:** "19.0 has a new batch. Does my new batch use it?"

**Do**

1. Open the **Bundle** of `19.0-dispatch-board`, **Actions**, **Start a new batch**.
2. Open the new batch.

**Show**

- `Using batch [N] to define missing commits` still points at the old base batch.
- The builds are matched (trigger names in italics): nothing runs.

**Say**

- The branch was not rebased, so it keeps the dependencies of where it branched from: a new batch picks the newest 19.0 batch that contains the branch point.

#### 3.4 Rebase and push 19.0-dispatch-board on the new 19.0 head

*button · S18*

**Do**

1. Click **Run**: `19.0-dispatch-board` is rebased on the new 19.0 head and pushed; the PR gets `pull_request` "synchronize".
2. Open **Webhook deliveries**: "synchronize", HTTP 200.
3. Open the new **Batch**: `Using batch [N] to define missing commits` now names the base batch Request fetch opened in step 2.

**Show**

- New builds start: the trigger names on the slots are in plain type (created, new build ids), no longer in italics (matched).

**Say**

- Rebase and push is what moves your base; a new batch alone does not.
- Rebase, never merge 19.0 into your branch.

> **Key point:** to test on the new 19.0, rebase and push.

#### 3.5 Release PR 19.0 into main

*button · S20*

**ASK:** "The release PR, 19.0 into main: what does psxrunbot build for it?"

**Do**

1. Click **Run**: a PR from `19.0` into `main` ("Release to production").
2. Open the **PR**: look at its checks.

**Show**

- The PR lands in the Dummy bundle: no build of its own, no security result of its own.
- Its checks are the 19.0 ones (same commit).

> **Key point:** the release PR shows the result of the 19.0 base batch: still reviewed, and 19.0 must be green.

#### 3.6 Or: any PR event on the repo

*button · optional · S18*

**Do**

1. From a fresh part 3 state (**Start of part 3**), after the merge: click **Run**, a commit is pushed on `19.0-dispatch-board`.
2. Open **psae-dunewave 19.0**: a new base batch, "New head of branch", without the action.

**Say**

- Any PR opened, pushed to or reopened on the same repo makes runbot fetch, 19.0 included.

#### 3.7 Where you branched from pins the dependencies

*show on runbot · optional*

**Do**

1. Open the **Batch** of `19.0-dispatch-board`.

**Show**

- The odoo, enterprise and psae-internal commits come from the base batch it was branched from.

#### 3.8 odoo and enterprise move once a day

*show on runbot · optional*

**Do**

1. Open the cron "Update RD repos (hook repos)", then the last batch of **psae-dunewave 19.0**: its odoo commit.

**Say**

- Newer psae-internal: Request fetch on a bundle of the psae-internal project.
- Newer odoo or enterprise: Start a new batch on the project's 19.0 bundle, then rebase yours.
- A new batch on your bundle is enough only if your branch starts from the current 19.0 head (step 3 showed why).
- The live daily fetch is Part 4, step 14 (optional).

### Part 4: Making it green, including known standard errors (22 min, of which 11 demo)

Method first, catalog second. psxrunbot decides green, not Odoo SH. 2 minutes of questions at the end.

**Starts with**

- One PR per failure of the catalog, already built.
- A standard failure on the client's 19.0: `19.0-loyalty-points` is red because of it.

**Reading a failure, every time**

1. Which check is red? (PR page)
2. "Details": open its build, then the red child build.
3. Open the full step log; search the first ERROR, WARNING or Traceback.
4. Decide whose failure it is.

**Slides between the steps**

- After step 9: the "whose failure?" exercise (3 min), the R&D record and the recipes.
- The failure catalog is in the article: point to it, do not walk it.

Article: Making it green (a pointer for later, not read in the session).

Prepared state: `part4` (console: "Start of part 4", or `./psxsim goto part4`).

#### 4.1 ko: a test failed

*button · S7*

**ASK:** "ci/psxrunbot is red. Where do you click first?"

**Do**

1. Click **Run**: PR `19.0-discount-rules` is in focus.
2. Open the **PR** checks view, then "Details" on ci/psxrunbot: the parent is ko because one child is.
3. Open the **Failing build** link: the red child and its error lines.
4. Open the full step log: the first ERROR, the Traceback, and the path that tells whose code it is.

**Say**

- Which check, red child, first error, whose failure.
- Path under `/data/build/odoo` or `/data/build/enterprise`: standard. Under your repo name: ours.

#### 4.2 ko: an exception in a test

*button · optional · S7*

**Do**

1. Click **Run**: PR `19.0-dispatch-export` is in focus.
2. Open the **Failing build** link: the red "Test post install" child.

**Show**

- An ERROR line: the test raised an exception (a FAIL is a failed assertion).

#### 4.3 Yellow build, red check

*button · S8*

**ASK:** "No error, one WARNING line in the log. What does the PR check show?"

**Do**

1. Click **Run**: PR `19.0-delivery-zones` is in focus.
2. Open the **PR**: ci/psxrunbot is red.
3. Open the **Failing build** link: one WARNING line (a model without `_description`), no error, a yellow build.

> **Key point:** one WARNING line is enough for a red check. Fix the warning.

#### 4.4 Standard or mine?

*button · S13*

**Do**

1. Click **Run**: PR `19.0-loyalty-points` is in focus.
2. Open the **Failing build** link: the failing test is in `odoo/addons/sale`.
3. Open **psae-dunewave 19.0**: the same check fails on its last batch.

> **Key point:** not caused by the branch, still the developer's to get fixed before approval.

#### 4.5 Start a batch without the branch commits

*show on runbot · MY BUNDLE · S13*

**Do**

1. Open the **Bundle** of `19.0-loyalty-points`.
2. **Actions**, **Start a batch without the branch commits**, then open the new batch.

**Show**

- The warning `This batch will use base commits instead of bundle commits`.
- The builds are matched with the base builds: the failure is still there, without your code.

#### 4.6 Flaky: rebuild once

*button · MY BUNDLE · S13*

**Do**

1. Click **Run**: PR `19.0-delivery-slots` is in focus.
2. Open the **Failing build** link: a time-dependent test failed.
3. Click **Rebuild** on that child: it passes, the check turns green.

> **Key point:** rebuild once. If it fails again, it is not flaky.

#### 4.7 ko: Traceback during install

*button · optional · S9*

**Do**

1. Click **Run**: PR `19.0-order-priority` is in focus.
2. Open the **Failing build** link, then PR `19.0-export-flag` from the PR list (a broken XML view).

**Show**

- "Install all" fails: "Traceback found in logs". No child build is created.

#### 4.8 killed: time exceeded

*button · optional · S12 · follow-up button: Skip clock*

**Do**

1. Click **Run**: a PR from `19.0-bulk-import`, with a test that never ends.
2. Watch the timeline until the post-install child is running.
3. Click **Skip clock**: runbot's own timeout check logs "time exceeded" and kills the build.

**Say**

- Look for slow or looping tests, rebuild once; a long suite is split with split_builds (one of the trigger variables, in the article).
- The simulator moves the clock; the build log says so.

#### 4.9 Out of memory

*button · optional · S12, S9*

**Do**

1. Click **Run**: a PR from `19.0-print-all-orders`.
2. When its post-install child is done, open it from the **Bundle**.

**Show**

- Killed by the container memory limit (oom flag); the log ends with "Killed", no "Initiating shutdown".

#### 4.10 Build errors page on psxrunbot

*button · S14*

**Do**

1. Open the **Build errors** link: nearly empty.
2. Click **Run**: "Parse build logs" (the manual server action) runs on the failed builds.
3. Open the **Failing build** of `19.0-loyalty-points`: "This error is already known" under the error line, linked to its record.

**Say**

- Nothing records errors by itself on psxrunbot: expect this page to be thin.
- The two runbots are separate databases. Known or muted on the R&D runbot says nothing about psxrunbot.

#### 4.11 Known errors: R&D runbot first

*show on runbot · S14*

**Do**

1. Open the **R&D runbot errors** link (the real site, in a new tab) and search the test name or a part of the message.
2. Open the two example records.

**Show**

- A record with a fixing PR: fixed upstream, update the dependency commits.
- A record with the Random flag and test tags: flaky; R&D muted it on its own builds, psxrunbot still runs it.

> **Key point:** the R&D runbot error page is the reference for known standard errors.

#### 4.12 Confirm nothing else fails: ignored_tests on the bundle

*button · MY BUNDLE · S31 · follow-up button: Delete the line*

**Do**

1. Click **Run**: on the `19.0-loyalty-points` bundle (backend, "Trigger customisation"), a line for the project's ci/psxrunbot trigger with `{"dynamic_vars": {"ignored_tests": "-/sale:TestDiscountRules.test_discount_on_confirm"}}`, then a new batch.
2. Open the **PR**: a green `ci/psxrunbot (custom)` next to the red plain check.
3. Click **Delete the line**: the line is deleted on the bundle form and a new batch starts.

**Say**

- The Configuration buttons would not have removed the line.
- Green "(custom)" proves the known error was the only failure. It never replaces the plain check.
- Never set test tags on a psxrunbot error record: it mutes the test for every office.
- One module: test it locally; the psxrunbot recipe for long suites is in the article.

#### 4.13 ignored_tests on the project's trigger

*button · MY CLIENT PROJECT · optional · S31 · follow-up button: Remove it*

**Do**

1. Click **Run**: the same variable in the Config data of psae-dunewave's ci/psxrunbot trigger; new batches on 19.0 and on `19.0-loyalty-points`.
2. Open the **PR**: the plain ci/psxrunbot is green.
3. Click **Remove it**: the variable is taken out of the trigger.

**Say**

- For an error that blocks every PR of the client for a while. Agree with the TL, note the R&D link, remove it once fixed upstream.

#### 4.14 odoo fixes the standard failure

*button · optional · S13*

**Do**

1. Click **Run**: odoo/odoo reverts the breaking commit, and the daily R&D fetch cron is run now.
2. Open **psae-dunewave 19.0**: once fetched, a new batch, green.
3. Open the dev **Bundle**: still red until it gets a new batch.

> **Key point:** fixed upstream? New batch on the client's 19.0, then rebase.

### Part 5: Security and precommit (8 min, of which 4 demo)

ci/security reads added lines, not code. ci/precommit runs the repo's pre-commit config on all files.
Every new repo gets ci/precommit; some repos set up before it do not have it.

**Starts with**

- Security: `19.0-route-report`, `19.0-report-cleanup`, `19.0-report-comment`, `19.0-receipt-markup`; `19.0-customer-import` (60 commits); `19.0-site-visits` on psae-sandgate, a repo set up minutes ago.
- Precommit: `19.0-log-confirmations`, opened after an untidy file was merged into 19.0; `19.0-drop-precommit`.

**Slides around the demo**

- "Which one is safe?" (Markup question), then the Markup slide; the psae-security route.

Article: The security check; The precommit check (a pointer for later, not read in the session).

Prepared state: `part5` (console: "Start of part 5", or `./psxsim goto part5`).

#### 5.1 A finding

*button · S10*

**Do**

1. Click **Run**: PR `19.0-route-report` is in focus.
2. Open the **PR**: ci/security is red; "Details".
3. Open the **Failing build** link: the opening message, then per finding the file and line, the line, the rule code with the matched text, and the link to the rule.

**Say**

- One match makes the check red. There is no way to silence a finding in the code.
- If the code is right, the check stays red: add psae-security as reviewer and say in the PR why each flagged line is safe.

#### 5.2 Variants: removed or unchanged, and in a comment

*button · S10*

**Do**

1. Click **Run**: PR `19.0-report-cleanup` is in focus: it removes a `Markup(` line and changes the line next to another one. ci/security is green.
2. Open PR `19.0-report-comment`: one comment line with `Markup(` in it. ci/security is red, one finding.

**Say**

- The check reads added lines, not code: removed and unchanged lines are not scanned, a comment is.

#### 5.3 Limit reached

*button · S11*

**ASK:** "My branch has 60 commits since 19.0, all clean code. What does ci/security say?"

**Do**

1. Click **Run**: PR `19.0-customer-import` is in focus: 60 commits from 19.0.
2. Open the **Failing build** link: "Limit reached", no finding lines.

**Say**

- Over 50 commits or 450 files from the base, nothing is scanned, and the check is red.
- One commit per ticket; rebase on 19.0.

#### 5.4 No merge base

*button · S29*

**Do**

1. Click **Run**: PR `19.0-site-visits` on psae-sandgate is in focus: the repo was set up minutes ago.
2. Open the **Batch**: "Base head" and "Merge base" are empty; the log says `No reference batch found to fill missing commits`.
3. Open the **Failing build** link: `No mergebase found for <sha>`, nothing scanned, red.

**Say**

- The PR's batch was prepared before the project's first 19.0 batch was ready (here: "Start a new batch" during that minute).
- Red with nothing scanned is still red. It says nothing about your code.
- Fix, once the project's 19.0 has a finished batch: push a change. A new batch, an amend or a no-change rebase keep the same code, so they reuse the red build.

#### 5.5 pre-commit failure

*button · S30*

**ASK:** "My PR changes one file. ci/precommit is red on a file I never opened. How?"

**Do**

1. Click **Run**: PR `19.0-log-confirmations` is in focus. Only ci/precommit is red.
2. Open the **Failing build** link, then its step log: the failed hooks and their diff, on a file the PR never touched.

**Say**

- ci/precommit runs the repo's config on all files: an untidy file merged earlier turns every new PR red.
- Run `pre-commit run --all-files` locally, put the fixes in your commit, push.

#### 5.6 No config file: green, unchecked

*button · S30*

**Do**

1. Click **Run**: PR `19.0-drop-precommit` is in focus: it removes `.pre-commit-config.yaml`.
2. Open its ci/precommit build: `skipping`.

> **Key point:** a green ci/precommit on a repo without the config file means nothing was checked.

#### 5.7 Red on good code: Markup

*button · optional · S10*

**Do**

1. Click **Run**: PR `19.0-receipt-markup` is in focus: `Markup('<b>%s</b>') % self.name`, the safe form.
2. Open the **Failing build** link: PY014, red all the same.

**Say**

- Only a reviewer can tell a safe Markup from an unsafe one: psae-security approves instead of the green check.

### Part 6: Access on a shared instance (8.5 min, of which 3 demo)

Scopes are three nested rings: my bundle, inside my client project, inside shared with every office. Unsure which ring? Take the outer one: Shared.

**Starts with**

- Two green PRs: `19.0-route-codes` (#1) and `19.0-dispatch-board` (#2); `19.0-dispatch-board` still carries a custom line and its "(custom)" check.

**Slides around the demo**

- The scopes slide (the rings), the real case on the odoo repo, the scope exercise ("which ring?"). The reviewer checklist is in the closing slide "Before review: two checklists".

Article: Access on a shared instance (a pointer for later, not read in the session).

Prepared state: `part6` (console: "Start of part 6", or `./psxsim goto part6`).

#### 6.1 Configuration row

*show on runbot · MY BUNDLE · S23*

**Do**

1. Open the **Bundle** of `19.0-route-codes`.
2. **Light**, then **Actions**, **Start a new batch**: what runs, and the check names on the PR.
3. **Disable all**, then a new batch: no build.
4. **Force**, then a new batch.
5. Open the bundle in the backend: what the buttons wrote in "Trigger customisation".
6. **Default**: clean again.

**Say**

- Once a button was used, the row also shows **Custom**, one mode per trigger.
- Force does not start ci/coverage: the buttons only set the automatic triggers.
- This is the MY BUNDLE ring: go ahead, clean up before review.
- For review: Default, no custom trigger line, no module filter.

#### 6.2 A hand-made line survives Default

*button · MY BUNDLE · S23 · follow-up button: Delete the line*

**Do**

1. Click **Run**: a custom line is added by hand on `19.0-route-codes` (ignored_tests), then a new batch.
2. On the bundle, click **Default**: the hand-made line is still there, with its config data.
3. Click **Delete the line**: deleted on the bundle form, new batch.

**Say**

- The Configuration buttons change the start mode of the lines; they never delete a line.
- The MY CLIENT PROJECT ring: always filter on your own project before opening a record.

#### 6.3 Where each ring lives

*show on runbot · optional*

**Do**

1. MY BUNDLE ring: the bundle form, "Trigger customisation".
2. MY CLIENT PROJECT ring: the client's triggers and its repo form.
3. SHARED ring: the PS-Default config, the odoo repo form with "Modules to install".

#### 6.4 The real case: odoo "Modules to install"

*button · SHARED · optional*

**Do**

1. Click **Run**: what if "Modules to install" of the odoo repo were `*`. Nothing is written.
2. Read the message: the modules selected by psae-dunewave and psae-saltmarsh both change.

**Say**

- A repo field applies to every trigger and every bundle that builds with that repo. odoo is a dependency of every project of every office.

#### 6.5 Reviewer check

*show on runbot · optional*

**Do**

1. Open the **PR** of `19.0-dispatch-board`: a "(custom)" check.
2. Open its bundle in the backend: the line left behind.

> **Key point:** read the plain checks: "(light)" and "(custom)" do not count. Nothing custom may be left on the bundle.

### Part 7: Pain points and what is under the hood (9 min, of which 6 demo)

Slide "pain" (3 min), then the demo: S21, then the others if time.

**Starts with**

- `19.0-route-codes` green on psae-dunewave, `19.0-price-lists` green on psae-saltmarsh.
- psae-palmgate: an old client repo whose GitHub webhook is missing.

**Under the hood, to close**

- One leader fetches and plans, the builders run the steps in Docker, everything goes through one database.
- Three builders, 24 slots, shared by every office.

Article: Pain points and fixes; Under the hood (a pointer for later, not read in the session).

Prepared state: `part7` (console: "Start of part 7", or `./psxsim goto part7`).

#### 7.1 module x not found

*button · MY CLIENT PROJECT · S21 · follow-up button: Add psae-internal*

**Do**

1. Click **Run**: a PR on psae-saltmarsh adds `saltmarsh_loyalty`, which depends on `psae_base` (psae-internal).
2. Open the **Failing build** link: "Install all" fails at once, the module is not found. The **Batch** has no psae-internal commit.
3. Click **Add psae-internal**: added to ci/psxrunbot and ci/coverage of psae-saltmarsh (**Runbot > Settings > Triggers**, filtered on the project), a new batch on its 19.0 bundle, then on the dev bundle.
4. Open the new **Batch**: psae-internal in the commit list, the build passes.

**Say**

- After a setup tool re-run, add the dependency again.

#### 7.2 The setup tool re-run drops it

*button · MY CLIENT PROJECT · optional · S21*

**Do**

1. Click **Run**: the setup tool is re-run on psae-saltmarsh, then a new batch on its 19.0 bundle.
2. Open **psae-saltmarsh 19.0**: no psae-internal commit any more.

#### 7.3 A dependency fix is merged, my build still fails

*button · MY BUNDLE · optional · S19 · follow-up button: Request fetch on psae-internal*

**Do**

1. Click **Run**: a psae-internal PR is merged (not fetched), then a new batch on the client 19.0: it still pins the old psae-internal commit.
2. Click **Request fetch on psae-internal**: Request fetch on a bundle of the psae-internal project, a new batch on the client 19.0, then on `19.0-route-codes`.
3. Open the new **Batch** of `19.0-route-codes`: the new psae-internal commit.

**Say**

- A new batch on your bundle is enough here because the branch starts from the current 19.0 head. Otherwise rebase.

#### 7.4 No build at all: missing webhook

*button · MY CLIENT PROJECT · optional · S32 · follow-up button: Re-run the setup tool*

**Do**

1. Click **Run**: a PR on psae-palmgate. **Webhook deliveries**: nothing sent. No check on the PR, no bundle on runbot.
2. Click **Re-run the setup tool**: the webhook is back, and a push on the PR sends an event.
3. Open the **PR**: bundle, batch, checks.

#### 7.5 Repo transferred

*button · optional · S27*

**Do**

1. Click **Run**: psae-saltmarsh moves to the organisation `saltmarsh-trading`, and a commit is pushed on its open PR.
2. Open **Webhook deliveries**: delivered, HTTP 200, and no batch on runbot (runbot logs "Remote ... not found").

**Say**

- Nothing to do on your side. A repo that should still build and stopped: tell Ahmad.

#### 7.6 Takes ages: pending builds

*button · optional · S25, S24 · follow-up button: Resume the builder*

**Do**

1. Click **Run**: the builder is held and a PR is opened from `19.0-stock-seals`: builds and checks stay pending.
2. On the batch page, click **Prioritize**.
3. Click **Resume the builder**: the builds run.

**Say**

- Every office's builds queue for the same builders: a new build can wait 30 to 40 minutes on a busy afternoon.
- Run the tests locally first; prioritize once, only if urgent.

### Closing (8 min, no console tab)

pr-quiz (4), "Before review: two checklists" (2), "Red, but accepted" (1), where (1), then questions for the rest of the slot.

## Training gallery (static HTML)

```
./psxsim gallery                     # every part (part2.html to part7.html) and gallery.html, about 20 minutes
./psxsim gallery part3 part5         # only these parts
./psxsim gallery part4 --combined    # this part, then gallery.html again from the last capture of every part
./psxsim gallery --optional          # also the optional steps
./psxsim gallery --build-only        # assemble and check again from the last capture, without playing the parts
```

One self-contained HTML file per part in `var/gallery/` (`part2.html` to `part7.html`; Part 1 has no demo, its
pages are in `part2.html`, step 14), and `gallery.html` with every part and a part bar to move between them (the
fallback during the session if the simulator does not work on a step, and the reference after it). Each opens offline in a browser from a single download: no server, no request leaves
the file except the R&D runbot error links of the storyboard (Part 4 step 11, which has no simulator page).

Steps shown by default: the steps of the session without the optional ones, as the gallery plan lists them; Part 7
also shows its optional steps 3 to 5 (the plan names them). `--optional` adds every optional step. A step that has
several moments (a button and its follow-up, a Rebuild, the Configuration buttons) shows them as numbered stages.

How it is made: `goto partN`, start, then the part is played exactly as `./psxsim dryrun` plays it (same steps,
same stock-page engine calls, same scenario checks) with a capture hook (`tools/scripts/gallery.py`): after each
step once the engine is idle, and at the stages above, the pages of the step are opened in headless Chrome as a
developer with psxrunbot's rights (screenshot mode on) and saved: runbot and simulated GitHub pages as their
rendered HTML without scripts, backend forms as PNG (Part 3 step 2 with the Action menu open), step logs as text.
`tools/gallery_build.py` assembles the files (each stylesheet, font and screenshot stored once per file, links
between captured pages kept, every other link greyed out, gzip payloads) and runs the checks on every file: a name
check (real names, hosts, logins, identity file, NOT TAUGHT words; real names are read from the export and from the
`.md` files of the folders in `PSXSIM_NAME_DOCS` at check time), a secret scan (gitleaks, plus a regex scan), a link check and a text style check on
the captions. The command fails if a check, a scenario check or a capture fails. The simulator ends in the
prepared state of the first part played. The previous build of each file is kept in `var/gallery/previous/` and
compared with the new one (hashes, times, durations and ages masked).

Tools (installed once, outside the Odoo venv): Playwright in `var/gallery-tools/venv` (the command installs it),
the installed Google Chrome (else Playwright's Chromium), gitleaks in `var/gallery-tools/bin/gitleaks` or on
`PATH` (without it, the regex scan only). The simulator's GitHub organisation `odoo-ps` is shown as is
(`--org-alias <name>` renames it). Pages are captured as the user Ammar Albakery (runbot admin and PS group).

## Scripted use and tests

```
./psxsim shell                                   # odoo shell on the simulator database
./psxsim exec some_script.py                     # run a python file in that shell
./psxsim test                                    # unit tests + end-to-end acceptance checks (resets to seed)
./psxsim test --unit                             # unit tests only (seconds)
./psxsim dryrun part2 part3 part4                # play the storyboard parts with their scenario checks, timed (default part2..part7)
```

`./psxsim dryrun` (script `psx_runbot_sim/tools/scripts/dryrun.py`) plays each
part as the trainer does, at demo speed: the step buttons, and for show steps
the engine call of the stock page (bundle Actions, Rebuild, start a slot). After
each step it waits until the engine is idle, checks the scenario the step
covers, opens every console link as admin and times the step. Passes: A from
the prepared state without the optional steps, B right after A without a reset
(the part run twice in a row, `<branch>-2` names), O from the prepared state
with the optional steps. Part 1 has no demo and is not played.

Everything the console does is a method of `psx.sim.trainer`:

```python
trainer = env['psx.sim.trainer']
trainer.run_step('p2_open_pr'); env.cr.commit()        # webhooks are sent after commit
trainer.wait()                                         # until the engine is idle
trainer.timeline()                                     # stages and checks of the PR in focus
trainer.do_open_pr('19.0-my-topic', kind='test_fail')  # kinds: PsxSimScenario.CHANGES
trainer.do_push('19.0-my-topic', kind='fix'); trainer.do_merge('19.0-my-topic')
trainer.do_rebase_push('19.0-my-topic')              # git rebase on the 19.0 head, force push, "synchronize"
trainer.set_step_mode(True); trainer.next_stage()
scen = env['psx.sim.scenario']
scen.setup_tool('psae-saltmarsh'); scen.decommission('psae-saltmarsh'); scen.transfer('psae-saltmarsh', 'saltmarsh-trading')
```

`psx_runbot_sim/tools/scripts/acceptance.py` drives every scenario and checks
the records the engine produced (brief section 8); it is the best example of
scripted use. The older `stage*.py` scripts are kept as history of the first
version and use the removed dashboard in places.

Scenario control lives in the repository tree: comments like `# sim: fail
<message>`, `# sim: flaky`, `# sim: hang`, `# sim: oom`, `# sim: warning` in
test methods, plus real syntax errors, malformed XML and models without
`_description`. You can write your own changes in the simulated repos
(`var/<db>/work/...` clones, push to `origin`) and use `repo._after_push(...)`
to send the webhooks.

## Testing config changes

Edit triggers, configs, steps and settings in the runbot backend as on
psxrunbot, then:

```
./psxsim whatif --project psae-dunewave                 # a new PR: slots, configs, status contexts, commits and where they come from
./psxsim whatif --project psae-dunewave --draft         # same for a draft PR
./psxsim whatif --project psae-dunewave --bundle base --mode force
./psxsim refs psae-dunewave                             # which refs the repo fetches with the current git_config view
./psxsim drift                                          # local changes since the export was loaded, to replay on psxrunbot
./psxsim test                                           # the whole scenario set against the changed config
```

`whatif` runs the engine's own batch preparation inside a savepoint and rolls
it back, so the answer is immediate and nothing is left behind. The same tools
are in the console under Tools. The simulated container runs whatever command
runbot builds; unknown programs are logged as no-ops. Reset to drop a change.

## Loading a new psxrunbot export

1. Run `psxrunbot_export.py` against psxrunbot (read-only), pass the client
   project(s) and psae-internal.
2. `./psxsim diff new_export.json`: what loading it would change, per model
   and record, against what is loaded now. Nothing is changed.
3. `./psxsim load new_export.json` to load it over the current state (then
   `./psxsim snapshot seed` if it should become the starting state), or
   `./psxsim init --export new_export.json --client <invented name> --force`
   to rebuild everything.

The loader refuses any value that looks like a GitHub token or a
`scheme://user:password@` URI and lists what it refused (the export script
filters field names only; code fields can contain tokens). The first client
project of the export is renamed `psae-<invented name>`; data of other real
clients is skipped. Do not commit the export file (`.gitignore` excludes it).

The seed repositories are invented (`psx_runbot_sim/models/seed.py`); the
export provides projects, repos/remotes settings, triggers, configs, steps,
error regexes, settings, custom views, some server actions and the "Update RD
repos" cron.

## Troubleshooting

- Builds stay pending: check the console: Engine panel (running?), "Pause builder" and step mode (a held stage is yellow on the timeline) and `./psxsim logs builder`.
- Nothing happens after a push: the repository only sends `pull_request` webhooks (as on psxrunbot). Open a PR or use "Request fetch".
- "Docker was likely killed": a container process died; `var/<db>/containers/<name>.stderr` has the reason.
- Stray processes from an earlier run exit by themselves when a new `psxsim start` begins (run token).
- Run `psxsim` in the same process namespace as the simulator (not from a container or a sandbox that hides
  its processes): it finds the processes through their pid files, and a pid it cannot see counts as stopped,
  so `status`, `start` or `test` from there remove the pid files and a running `./psxsim run` starts a second
  set of processes.
- Processes are started with `diff.noprefix=true` for git (`GIT_CONFIG_COUNT`, git 2.31 or newer), as runbot hosts
  run: runbot's simulated autorebase pipes `git diff` into `patch -p0`, and psxrunbot's check_security step only
  finds the rule set of a file when its diff path has no `b/` prefix. Without it ci/security never reports a finding.
- Processes are started with the venv's `bin` first on `PATH`: Odoo's server reload (on SIGHUP, or when a
  request thread passes `limit_time_real`, an idle browser connection is enough) re-runs `python` from `PATH`,
  and a pyenv `python` there loses the venv (runbot then fails on `import matplotlib`, every request 500).
- The console says a part is "not prepared yet": run `./psxsim prepare` (or `./psxsim prepare partN`).
- Everything seems stuck: step mode is probably on. Turn it off or use "Next stage".
