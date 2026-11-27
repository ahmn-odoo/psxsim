"""Training storyboard: the deck of 2026-11-25 (43 slides) and its speaker notes,
as data (psxrunbot-storyboard-brief.md version 4, psxrunbot-handoff-v19.md).

One source for the trainer console (/sim/trainer), ``./psxsim storyboard``
(markdown for the README and the handout), the prepared states
(tools/scripts/prepare_parts.py) and the tests.

Parts follow the deck one to one: Part 0 (no prepared state, no step), Part 1
(no demo, no step; its prepared state is kept for screenshots), then Parts 2 to
7. Minutes live in MINUTES and DEMO_MINUTES only (2-hour slot, not timed yet).
Each part names the article its slide footers point to (``article``): a
pointer for later, no step reads it.

A step is something the trainer does or shows:

* ``action``: a ``do_*`` method of psx.sim.trainer, called with ``args``;
  ``None`` means "show this on the stock runbot pages" (the links say where).
* ``ask``: the prediction question of the speaker notes, word for word. The
  console shows it first and set apart: ask the room before clicking.
* ``say``: the trainer's notes for the step (see "Notes" below).
* ``followup``: a second button on the same step ({'label', 'action', 'args'}),
  for what happens once the engine got there (Skip clock, delete the line).
* ``scope``: for steps that change something, who it reaches (the plan's
  blast radius): MY BUNDLE, MY CLIENT PROJECT or SHARED. Shown as the badge.
* ``optional``: run it only if time allows (notes "if time", handoff).
* ``covers``: scenario ids of the simulator brief (section 8).
* ``links``: link kinds resolved by psx.sim.trainer._links. Runbot links
  open as the session user (admin): no step switches demo users any more.

Notes (``say`` and a part's ``intro``) use a small subset of markdown, rendered
by the console (trainer.js, ``notes``) and by ``as_markdown``:

* a blank line starts a new section;
* a line ending with ":" alone is a section heading ("Do:", "Show:");
* "- " lines are bullets, "1. " lines are numbered steps;
* a line starting with "Key point:" is the one message to leave the room with;
* inline: **bold** for buttons and menus to click, `code` for branches,
  checks and log text.

Names are fixed (branches, authors) so that screenshots can be re-shot.
"""
import textwrap

CLIENT = 'psae-dunewave'
SECOND = 'psae-saltmarsh'
SCOPES = ('MY BUNDLE', 'MY CLIENT PROJECT', 'SHARED')
RD_ERRORS = [
    ('R&D runbot errors', 'https://runbot.odoo.com/odoo/error'),
    ('R&D error with a fixing PR', 'https://runbot.odoo.com/odoo/error/944214'),
    ('R&D error with the Random flag and test tags', 'https://runbot.odoo.com/odoo/error/232877'),
]
# the standard test that odoo/odoo breaks in the Part 4 prepared state (do_odoo_breaks)
STANDARD_TEST_TAG = '-/sale:TestDiscountRules.test_discount_on_confirm'
# minutes per part and, of those, demo minutes (storyboard brief v4 section 4, from the speaker notes of the
# deck of 2026-11-25, not timed yet). The closing (pr-quiz 4, two checklists 2, "Red, but accepted" 1,
# where 1: 8 min) and the questions have no tab.
MINUTES = {'part0': 2, 'part1': 6, 'part2': 29, 'part3': 8, 'part4': 22, 'part5': 8, 'part6': 8.5, 'part7': 9}
DEMO_MINUTES = {'part0': 0, 'part1': 0, 'part2': 16, 'part3': 5, 'part4': 11, 'part5': 4, 'part6': 3, 'part7': 6}
CLOSING_MINUTES = 8


def _n(text):
    return textwrap.dedent(text).strip()


def _s(key, label, say, action=None, args=None, links=(), covers=(), scope=None, optional=False, ask=None, followup=None):
    assert scope in (None,) + SCOPES, scope
    return {'key': key, 'label': label, 'say': _n(say), 'action': action, 'args': args or {}, 'links': list(links),
            'covers': list(covers), 'scope': scope, 'optional': optional, 'ask': ask, 'followup': followup}


def _p(key, title, article, intro, steps, state=True, demo=True):
    """``state``: the part has a prepared state (``./psxsim prepare``, ``goto``). ``demo``: the trainer runs
    a demo in it; a part without demo shows no "Start of part" button (Part 1 keeps its state for screenshots)."""
    return {'key': key, 'title': title, 'minutes': MINUTES[key], 'demo_minutes': DEMO_MINUTES[key], 'state': state,
            'demo': demo and bool(steps), 'article': article, 'intro': _n(intro), 'steps': steps}


PARTS = [
    _p('part0', 'Why we are here', 'psxrunbot for developers', '''
        No demo: slides only.

        Say:
        - The rule: a reviewer does not accept a PR unless psxrunbot is green, including failures the developer did not cause.
        - Three exceptions exist; they are covered at the end ("Red, but accepted").
        - The article is for later: everything shown today is written down there.
    ''', [], state=False),
    _p('part1', 'What is psxrunbot', 'The model and vocabulary', '''
        No demo: slides only (the loop, the branches, the model). The finished PR is walked page by page at the end of the Part 2 demo (step 14).

        Prepared state:
        - `part1` (one green PR `19.0-route-codes`) is kept for screenshots and the article only. The trainer does not need it.
    ''', [], demo=False),
    _p('part2', 'The PR flow, live, end to end', 'What happens when you open a PR', '''
        Follow one PR from push to green, pausing at each stage, then walk the finished PR page by page. 2 minutes of questions at the end.

        Starts with:
        - The seed: green 19.0 base batches, no PR.

        Before you start:
        - Click **Start of part 2** for a clean state.
        - Open **GitHub** and **runbot** in two tabs next to the console.
        - Keep the timeline (right column) in view: it shows where the PR is.

        After the demo, the slides:
        - Repo setup tool, PR hygiene (article "Setup checklist and PR hygiene").
    ''', [
        _s('p2_push_no_pr', 'Push a branch without a PR', '''
            Do:
            1. Click **Run**: `19.0-wip-pallet-labels` is pushed, no PR is opened.
            2. Open **Webhook deliveries**: the push is "not sent".
            3. Open the **runbot** project page: no bundle for that branch.

            Say:
            - The repository sends `pull_request` webhooks only, and dev branches are not fetched.

            Key point: no PR, no build.
        ''', 'do_push_no_pr', {'branch': '19.0-wip-pallet-labels'}, ask='I push a branch, no PR yet. What appears on psxrunbot?',
           links=('events', 'project'), covers=('S2',)),
        _s('p2_step_mode', 'Turn step mode on', '''
            Do:
            1. Click **Run**: the top bar now shows **Step mode: on**.

            Say:
            - Every stage (webhook, fetch, batch, builds, checks) now waits for **Next stage ▶**.
            - Nothing is faked: the real engine is only being held between stages.
        ''', 'do_step_mode', {'on': True}),
        _s('p2_open_pr', 'Open the PR from 19.0-route-codes', '''
            Do:
            1. Click **Run**: a developer pushes `19.0-route-codes` and opens a PR into `19.0`.
            2. Open the **PR** link: GitHub has the PR, runbot knows nothing yet.
            3. Click **Next stage ▶** once per stage, and stop on each one (below).

            Show, stage by stage:
            - **Webhook**: on **Webhook deliveries**, `pull_request` "opened", HTTP 200; a hook time is recorded.
            - **Fetch**: the leader runs `git fetch`; the **Bundle** appears, named after the branch, with base 19.0 because the PR targets 19.0.
            - **Batch**: preparing during the process delay (60 s on psxrunbot), then `Using batch [N] to define missing commits` and one build per trigger.
            - **Checks**: pending statuses reach the PR once a build is about 2 minutes old (on psxrunbot).
            - **Builds**: PS-Default starts its child builds.
            - **Checks** again: green on the PR.

            Key point: the PR webhook starts everything. Checks appear on the PR only after about 2 minutes.
        ''', 'do_open_pr', {'branch': '19.0-route-codes', 'kind': 'feature', 'author': 'lina-dw'},
           links=('pr', 'events', 'bundle', 'batch', 'commit'), covers=('S1',)),
        _s('p2_step_mode_off', 'Turn step mode off', '''
            Do:
            1. Click **Run**: stages flow freely again.

            Say:
            - Back to demo speed for the rest of the session.
        ''', 'do_step_mode', {'on': False}),
        _s('p2_batch', 'Read the batch', '''
            Do:
            1. Open the **Batch** of `19.0-route-codes`.

            Show:
            - Commit list: "New head of branch" for the client repo; odoo, enterprise and psae-internal from the 19.0 base batch.
            - Batch log: `Using batch [N] to define missing commits`.
            - One slot per trigger, link type "created". ci/coverage has no build: it is manual.

            Say:
            - `Using batch [N] to define missing commits` names the 19.0 batch the dependencies came from. Part 3 comes back to it.
        ''', links=('batch', 'base_bundle'), covers=('S1',)),
        _s('p2_coverage', 'Start ci/coverage', '''
            Do:
            1. On the **Batch** page, click the start button of the ci/coverage slot.
            2. Open the new build.

            Say:
            - ci/coverage only runs when someone starts it. Its result is the test result.
        ''', links=('batch',), covers=('S1',), scope='MY BUNDLE', optional=True),
        _s('p2_inside', 'Inside ci/psxrunbot', '''
            Do:
            1. Open the **ci/psxrunbot build** of `19.0-route-codes`.
            2. Open the "Test post install" child, then its step log; search `WebSuite.test_unit_desktop`.

            Show:
            - "Install all" first: every client module and what they depend on, no tests. If it fails, nothing else runs.
            - Then the children, in parallel: "Test at install" (fresh install, at-install tests) and "Test post install" (restores "Install all", runs the post-install tests, the JS unit suite included).
            - "Test extra" only when the trigger defines extra_tests.

            Say:
            - Builds created before 2026-11-20 still show a "Test JS suite" child: a build keeps the config it was created with.
            - Some projects run PS-Custom-Only instead: one child, the client's own tests only. The trigger's Config field says which.

            Key point: the parent takes the worst result of its children. Open the red child to find the error.
        ''', links=('build', 'pr'), covers=('S1',)),
        _s('p2_draft', 'Open a draft PR', '''
            Do:
            1. Click **Run**: a draft PR is opened from `19.0-delivery-windows`.
            2. Open the **PR** link and wait for the checks.
            3. Open the **Batch**: the light config (Dummy) ran.

            Show:
            - The checks are named `ci/psxrunbot (light)` and so on, and they are green.
            - The build log: `Draft PR: nothing to run. Mark the PR ready for review to start the full CI.`

            Key point: green "(light)" means untested.
        ''', 'do_open_pr', {'branch': '19.0-delivery-windows', 'kind': 'feature', 'draft': True, 'author': 'omar-dw'},
           ask='I open a draft PR and every check turns green. What was tested?', links=('pr', 'bundle', 'batch'), covers=('S3',)),
        _s('p2_ready', 'Mark it ready for review', '''
            Do:
            1. Click **Run**: the draft PR is marked ready for review.
            2. Open the **Bundle**: a new batch, with the full configs.
            3. Open the **PR**: the real checks next to the old "(light)" ones.

            Show:
            - A real batch starts by itself, without a fetch, with the plain check names.
            - The old "(light)" checks stay listed on the PR.

            Key point: marking the PR ready starts the real CI. No need to push again.
        ''', 'do_ready', links=('pr', 'bundle', 'batch'), covers=('S3',)),
        _s('p2_rapid', 'Rapid pushes', '''
            Do:
            1. Click **Run**: two commits are pushed on `19.0-route-codes` within the minute.
            2. Open the **Batch**: one batch for the two, log `New head on branch ... during throttle phase`.
            3. Once that batch is prepared, a third commit lands by itself. Open the **Bundle**.

            Show:
            - The previous batch is skipped (`Skipping batch`) and its builds are killed.
            - Stop here: do not open the result of the last batch yet. Step 11 asks about it first.

            Key point: push when you want a result. Each push cancels the run before it, and the builders are shared with every office.
        ''', 'do_rapid_pushes', {'branch': '19.0-route-codes', 'count': 2, 'late_kind': 'flaky'},
           ask='I push twice, 30 seconds apart. How many batches?', links=('bundle', 'batch'), covers=('S4',)),
        _s('p2_red_child', 'The red child', '''
            Do:
            1. Wait until the batch of step 10 has settled (timeline: builds done).
            2. Open the **PR** checks view: ci/psxrunbot is red; "Details".
            3. On the ci/psxrunbot build, the parent is ko because one child is: open the **Failing build** link, the red "Test post install" child, and its error lines.

            Show:
            - Red ci/psxrunbot on the PR, then the red child: that is where the error is.

            Key point: red ci/psxrunbot: open the red child. Part 4 reads a failure in depth.
        ''', ask='Test post install is red. What does the PR show, and what do you open?',
           links=('pr', 'commit', 'build', 'failing_build'), args={'branch': '19.0-route-codes'}, covers=('S4', 'S7')),
        _s('p2_reuse', 'Empty commit: same build', '''
            Do:
            1. Click **Run**: an empty commit is pushed on `19.0-route-codes`.
            2. Open the new **Batch**: the trigger names on the slots are in italics: each build was matched, not created (same build ids as the batch before).

            Show:
            - No new build: the red result is reused.

            Say:
            - A build is identified by the tree of every repo plus the trigger and its config, not by the commit hash or message.
            - So a reworded commit, an amend, or a rebase onto the same 19.0 commit reruns nothing either; a rebase onto a newer 19.0 does.
            - "Start a new batch" matches the same builds again.
            - To rerun, use Rebuild, on the red child only: the parent picks up the new result.

            Key point: same code, same build, failed builds included.
        ''', 'do_push', {'branch': '19.0-route-codes', 'kind': 'empty'}, ask='A test failed. I push an empty commit to run it again. What happens?',
           links=('pr', 'bundle', 'batch'), covers=('S5',)),
        _s('p2_rebuild', 'Rerun on purpose: Rebuild the red child', '''
            Do:
            1. Open the **Failing build** link: the red "Test post install" child.
            2. Click **Rebuild** on it.
            3. Open the **Batch** and the **PR** again.

            Show:
            - Only that child reruns, as a new child marked "rebuild", and it passes: the test was flaky.
            - The old child stays listed, struck through, with a broken chain: its result no longer counts for the parent. The parent and ci/psxrunbot turn green.

            Key point: do not kick the runbot, use Rebuild. The PR ends green.
        ''', links=('failing_build', 'batch', 'pr'), args={'branch': '19.0-route-codes'}, covers=('S5', 'S24'), scope='MY BUNDLE'),
        _s('p2_finished', 'The finished PR, page by page', '''
            Do:
            1. Open the **Bundle**: one row per batch, newest on top; the Configuration row (Part 6 comes back to it), the **Actions** dropdown.
            2. Open the **Batch**: the commit list per repo, the batch log, one build per trigger.
            3. Open the **ci/psxrunbot build**: "Install all", then its children "Test at install" and "Test post install" (the JS suite runs inside post install).
            4. Open the struck-through "Post install" child (the one Rebuild replaced), then its full step log: errors are read here.
            5. Open the **PR**: one check per trigger; "Details" goes back to the build.

            Say, because this PR went through the whole demo:
            - Four batches: the first push, the two quick pushes (skipped, its build killed: the red slot), the push with the flaky test, the empty commit.
            - The flaky push's batch is green now: a batch shows the current result of its builds, and Rebuild changed it.
            - The ci/psxrunbot build was made for the flaky push and reused by the empty commit: its page lists both batches and shows the commit that created it.
            - Two "Post install" children: the struck-through red one no longer counts (broken chain), the green one is its rebuild. The red one still has its error lines.
            - The commit statuses page lists ci/psxrunbot error, then pending, then success, on the same commit.

            Show, one term per link, in this order:
            - **Project**: one per client repo. odoo and enterprise live in a separate project, "R&D".
            - **Repo and remote**: the client repo on GitHub. Dependencies (odoo, enterprise, psae-internal) are other repos.
            - **Branch or PR**: what runbot fetched. On client repos only PRs and branches ending in .0 are fetched.
            - **Bundle**: everything with the same branch name in a project. Your PR is a bundle; 19.0 is the base bundle.
            - **Batch**: one snapshot of commits (yours plus the dependencies) and the builds made from it. A new push makes a new batch.
            - **Trigger**: the rule that creates one build and one PR check. Four per client project.
            - **Build**: one run of one trigger. A build can have child builds.
            - **Check**: the line on the GitHub PR, named after the trigger.

            Key point: a push makes a batch, each trigger of the batch makes a build, each build reports one check.
        ''', links=('project', 'repo', 'pr', 'bundle', 'batch', 'triggers', 'build', 'children', 'commit'),
           args={'branch': '19.0-route-codes'}, covers=('S1',)),
        _s('p2_base', 'The 19.0 bundle runs the same triggers', '''
            Do:
            1. Open **psae-dunewave 19.0**, then its last batch.

            Say:
            - The same triggers run on the base bundle: it shows the state of the staging branch.
            - ci/security skips base bundles: `Bundle is a base, skipping`.
        ''', links=('base_bundle',), optional=True),
    ]),
    _p('part3', 'The base branch', 'The base branch', '''
        Does the commit 19.0 is on matter? Yes: dependencies, what is counted and scanned, and what psxrunbot sees of 19.0.

        Starts with:
        - Two green PRs: `19.0-route-codes` (#1) and `19.0-dispatch-board` (#2).

        The base slide teaches the rule before the demo:
        - A new batch picks the newest 19.0 batch that contains the branch point; only a rebase moves it.

        Key point: psxrunbot only learns about a merge into 19.0 when something makes it fetch, and your branch only moves to it when you rebase and push.
    ''', [
        _s('p3_merge', 'Merge 19.0-route-codes into 19.0', '''
            Do:
            1. Click **Run**: `19.0-route-codes` is merged into `19.0`.
            2. Open **Webhook deliveries**: `pull_request` "closed".
            3. Open **psae-dunewave 19.0**: no new batch, psxrunbot still has the old head.

            Show:
            - The "closed" event records no hook time: no fetch.

            Key point: a merge into 19.0 is not seen by psxrunbot by itself.
        ''', 'do_merge', {'branch': '19.0-route-codes'}, ask='A PR is merged into 19.0. Does psxrunbot build 19.0 by itself?',
           links=('pr', 'events', 'base_bundle'), covers=('S18',)),
        _s('p3_request_fetch', 'Request fetch on the 19.0 bundle', '''
            Do:
            1. In the backend, open the 19.0 bundle of psae-dunewave (**Runbot > Objects > Bundles**), **Action** menu, **Request fetch**. Or click **Run**: the same server action on that bundle.
            2. Open **psae-dunewave 19.0**: fetched within seconds, a new base batch, "New head of branch".

            Say:
            - Request fetch fetches the bundle's own repos, not the dependencies.

            Key point: merged and nothing built? Request fetch on the 19.0 bundle.
        ''', 'do_request_fetch', {'project': CLIENT}, links=('base_bundle', 'backend_bundle'), covers=('S18',), scope='MY BUNDLE'),
        _s('p3_new_batch', 'Start a new batch on the dev bundle', '''
            Do:
            1. Open the **Bundle** of `19.0-dispatch-board`, **Actions**, **Start a new batch**.
            2. Open the new batch.

            Show:
            - `Using batch [N] to define missing commits` still points at the old base batch.
            - The builds are matched (trigger names in italics): nothing runs.

            Say:
            - The branch was not rebased, so it keeps the dependencies of where it branched from: a new batch picks the newest 19.0 batch that contains the branch point.
        ''', ask='19.0 has a new batch. Does my new batch use it?',
           links=('bundle', 'batch', 'base_bundle'), args={'branch': '19.0-dispatch-board'}, covers=('S18', 'S22'), scope='MY BUNDLE'),
        _s('p3_rebase_push', 'Rebase and push 19.0-dispatch-board on the new 19.0 head', '''
            Do:
            1. Click **Run**: `19.0-dispatch-board` is rebased on the new 19.0 head and pushed; the PR gets `pull_request` "synchronize".
            2. Open **Webhook deliveries**: "synchronize", HTTP 200.
            3. Open the new **Batch**: `Using batch [N] to define missing commits` now names the base batch Request fetch opened in step 2.

            Show:
            - New builds start: the trigger names on the slots are in plain type (created, new build ids), no longer in italics (matched).

            Say:
            - Rebase and push is what moves your base; a new batch alone does not.
            - Rebase, never merge 19.0 into your branch.

            Key point: to test on the new 19.0, rebase and push.
        ''', 'do_rebase_push', {'branch': '19.0-dispatch-board'},
           links=('pr', 'events', 'bundle', 'batch', 'base_bundle'), covers=('S18',)),
        _s('p3_release', 'Release PR 19.0 into main', '''
            Do:
            1. Click **Run**: a PR from `19.0` into `main` ("Release to production").
            2. Open the **PR**: look at its checks.

            Show:
            - The PR lands in the Dummy bundle: no build of its own, no security result of its own.
            - Its checks are the 19.0 ones (same commit).

            Key point: the release PR shows the result of the 19.0 base batch: still reviewed, and 19.0 must be green.
        ''', 'do_plain_pr', {'head': '19.0', 'base': 'main', 'title': 'Release to production'},
           ask='The release PR, 19.0 into main: what does psxrunbot build for it?', links=('pr', 'base_bundle'), covers=('S20',)),
        _s('p3_next_event', 'Or: any PR event on the repo', '''
            Do:
            1. From a fresh part 3 state (**Start of part 3**), after the merge: click **Run**, a commit is pushed on `19.0-dispatch-board`.
            2. Open **psae-dunewave 19.0**: a new base batch, "New head of branch", without the action.

            Say:
            - Any PR opened, pushed to or reopened on the same repo makes runbot fetch, 19.0 included.
        ''', 'do_push', {'branch': '19.0-dispatch-board', 'kind': 'feature'}, links=('base_bundle', 'bundle'), covers=('S18',), optional=True),
        _s('p3_pins', 'Where you branched from pins the dependencies', '''
            Do:
            1. Open the **Batch** of `19.0-dispatch-board`.

            Show:
            - The odoo, enterprise and psae-internal commits come from the base batch it was branched from.
        ''', links=('batch', 'base_bundle'), args={'branch': '19.0-dispatch-board'}, optional=True),
        _s('p3_daily', 'odoo and enterprise move once a day', '''
            Do:
            1. Open the cron "Update RD repos (hook repos)", then the last batch of **psae-dunewave 19.0**: its odoo commit.

            Say:
            - Newer psae-internal: Request fetch on a bundle of the psae-internal project.
            - Newer odoo or enterprise: Start a new batch on the project's 19.0 bundle, then rebase yours.
            - A new batch on your bundle is enough only if your branch starts from the current 19.0 head (step 3 showed why).
            - The live daily fetch is Part 4, step 14 (optional).
        ''', links=('cron', 'base_bundle'), optional=True),
    ]),
    _p('part4', 'Making it green, including known standard errors', 'Making it green', '''
        Method first, catalog second. psxrunbot decides green, not Odoo SH. 2 minutes of questions at the end.

        Starts with:
        - One PR per failure of the catalog, already built.
        - A standard failure on the client's 19.0: `19.0-loyalty-points` is red because of it.

        Reading a failure, every time:
        1. Which check is red? (PR page)
        2. "Details": open its build, then the red child build.
        3. Open the full step log; search the first ERROR, WARNING or Traceback.
        4. Decide whose failure it is.

        Slides between the steps:
        - After step 9: the "whose failure?" exercise (3 min), the R&D record and the recipes.
        - The failure catalog is in the article: point to it, do not walk it.
    ''', [
        _s('p4_test_fail', 'ko: a test failed', '''
            Do:
            1. Click **Run**: PR `19.0-discount-rules` is in focus.
            2. Open the **PR** checks view, then "Details" on ci/psxrunbot: the parent is ko because one child is.
            3. Open the **Failing build** link: the red child and its error lines.
            4. Open the full step log: the first ERROR, the Traceback, and the path that tells whose code it is.

            Say:
            - Which check, red child, first error, whose failure.
            - Path under `/data/build/odoo` or `/data/build/enterprise`: standard. Under your repo name: ours.
        ''', 'do_focus', {'branch': '19.0-discount-rules'}, ask='ci/psxrunbot is red. Where do you click first?',
           links=('pr', 'bundle', 'failing_build'), covers=('S7',)),
        _s('p4_test_error', 'ko: an exception in a test', '''
            Do:
            1. Click **Run**: PR `19.0-dispatch-export` is in focus.
            2. Open the **Failing build** link: the red "Test post install" child.

            Show:
            - An ERROR line: the test raised an exception (a FAIL is a failed assertion).
        ''', 'do_focus', {'branch': '19.0-dispatch-export'}, links=('pr', 'bundle', 'failing_build'), covers=('S7',), optional=True),
        _s('p4_warning', 'Yellow build, red check', '''
            Do:
            1. Click **Run**: PR `19.0-delivery-zones` is in focus.
            2. Open the **PR**: ci/psxrunbot is red.
            3. Open the **Failing build** link: one WARNING line (a model without `_description`), no error, a yellow build.

            Key point: one WARNING line is enough for a red check. Fix the warning.
        ''', 'do_focus', {'branch': '19.0-delivery-zones'}, ask='No error, one WARNING line in the log. What does the PR check show?',
           links=('pr', 'bundle', 'failing_build'), covers=('S8',)),
        _s('p4_standard', 'Standard or mine?', '''
            Do:
            1. Click **Run**: PR `19.0-loyalty-points` is in focus.
            2. Open the **Failing build** link: the failing test is in `odoo/addons/sale`.
            3. Open **psae-dunewave 19.0**: the same check fails on its last batch.

            Key point: not caused by the branch, still the developer's to get fixed before approval.
        ''', 'do_focus', {'branch': '19.0-loyalty-points'}, links=('pr', 'bundle', 'base_bundle', 'failing_build'), covers=('S13',)),
        _s('p4_base_commits', 'Start a batch without the branch commits', '''
            Do:
            1. Open the **Bundle** of `19.0-loyalty-points`.
            2. **Actions**, **Start a batch without the branch commits**, then open the new batch.

            Show:
            - The warning `This batch will use base commits instead of bundle commits`.
            - The builds are matched with the base builds: the failure is still there, without your code.
        ''', links=('bundle',), args={'branch': '19.0-loyalty-points'}, covers=('S13',), scope='MY BUNDLE'),
        _s('p4_flaky', 'Flaky: rebuild once', '''
            Do:
            1. Click **Run**: PR `19.0-delivery-slots` is in focus.
            2. Open the **Failing build** link: a time-dependent test failed.
            3. Click **Rebuild** on that child: it passes, the check turns green.

            Key point: rebuild once. If it fails again, it is not flaky.
        ''', 'do_focus', {'branch': '19.0-delivery-slots'}, links=('pr', 'bundle', 'failing_build'), covers=('S13',), scope='MY BUNDLE'),
        _s('p4_traceback', 'ko: Traceback during install', '''
            Do:
            1. Click **Run**: PR `19.0-order-priority` is in focus.
            2. Open the **Failing build** link, then PR `19.0-export-flag` from the PR list (a broken XML view).

            Show:
            - "Install all" fails: "Traceback found in logs". No child build is created.
        ''', 'do_focus', {'branch': '19.0-order-priority'}, links=('pr', 'bundle', 'failing_build'), covers=('S9',), optional=True),
        _s('p4_hang', 'killed: time exceeded', '''
            Do:
            1. Click **Run**: a PR from `19.0-bulk-import`, with a test that never ends.
            2. Watch the timeline until the post-install child is running.
            3. Click **Skip clock**: runbot's own timeout check logs "time exceeded" and kills the build.

            Say:
            - Look for slow or looping tests, rebuild once; a long suite is split with split_builds (one of the trigger variables, in the article).
            - The simulator moves the clock; the build log says so.
        ''', 'do_open_pr', {'branch': '19.0-bulk-import', 'kind': 'hang', 'author': 'omar-dw'},
           followup={'label': 'Skip clock', 'action': 'do_skip_clock', 'args': {}}, links=('pr', 'bundle'), covers=('S12',), optional=True),
        _s('p4_oom', 'Out of memory', '''
            Do:
            1. Click **Run**: a PR from `19.0-print-all-orders`.
            2. When its post-install child is done, open it from the **Bundle**.

            Show:
            - Killed by the container memory limit (oom flag); the log ends with "Killed", no "Initiating shutdown".
        ''', 'do_open_pr', {'branch': '19.0-print-all-orders', 'kind': 'oom', 'author': 'lina-dw'}, links=('pr', 'bundle'), covers=('S12', 'S9'), optional=True),
        _s('p4_errors', 'Build errors page on psxrunbot', '''
            Do:
            1. Open the **Build errors** link: nearly empty.
            2. Click **Run**: "Parse build logs" (the manual server action) runs on the failed builds.
            3. Open the **Failing build** of `19.0-loyalty-points`: "This error is already known" under the error line, linked to its record.

            Say:
            - Nothing records errors by itself on psxrunbot: expect this page to be thin.
            - The two runbots are separate databases. Known or muted on the R&D runbot says nothing about psxrunbot.
        ''', 'do_parse_logs', {'branch': '19.0-loyalty-points'}, links=('errors', 'failing_build'), covers=('S14',)),
        _s('p4_rd_errors', 'Known errors: R&D runbot first', '''
            Do:
            1. Open the **R&D runbot errors** link (the real site, in a new tab) and search the test name or a part of the message.
            2. Open the two example records.

            Show:
            - A record with a fixing PR: fixed upstream, update the dependency commits.
            - A record with the Random flag and test tags: flaky; R&D muted it on its own builds, psxrunbot still runs it.

            Key point: the R&D runbot error page is the reference for known standard errors.
        ''', links=('rd_errors',), covers=('S14',)),
        _s('p4_ignore_bundle', 'Confirm nothing else fails: ignored_tests on the bundle', '''
            Do:
            1. Click **Run**: on the `19.0-loyalty-points` bundle (backend, "Trigger customisation"), a line for the project's ci/psxrunbot trigger with `{"dynamic_vars": {"ignored_tests": "-/sale:TestDiscountRules.test_discount_on_confirm"}}`, then a new batch.
            2. Open the **PR**: a green `ci/psxrunbot (custom)` next to the red plain check.
            3. Click **Delete the line**: the line is deleted on the bundle form and a new batch starts.

            Say:
            - The Configuration buttons would not have removed the line.
            - Green "(custom)" proves the known error was the only failure. It never replaces the plain check.
            - Never set test tags on a psxrunbot error record: it mutes the test for every office.
            - One module: test it locally; the psxrunbot recipe for long suites is in the article.
        ''', 'do_ignore_test', {'branch': '19.0-loyalty-points', 'scope': 'bundle'},
           followup={'label': 'Delete the line', 'action': 'do_ignore_test', 'args': {'branch': '19.0-loyalty-points', 'scope': 'bundle', 'off': True}},
           links=('pr', 'bundle', 'backend_bundle'), covers=('S31',), scope='MY BUNDLE'),
        _s('p4_ignore_project', 'ignored_tests on the project\'s trigger', '''
            Do:
            1. Click **Run**: the same variable in the Config data of psae-dunewave's ci/psxrunbot trigger; new batches on 19.0 and on `19.0-loyalty-points`.
            2. Open the **PR**: the plain ci/psxrunbot is green.
            3. Click **Remove it**: the variable is taken out of the trigger.

            Say:
            - For an error that blocks every PR of the client for a while. Agree with the TL, note the R&D link, remove it once fixed upstream.
        ''', 'do_ignore_test', {'branch': '19.0-loyalty-points', 'scope': 'project'},
           followup={'label': 'Remove it', 'action': 'do_ignore_test', 'args': {'scope': 'project', 'off': True}},
           links=('pr', 'trigger', 'base_bundle'), covers=('S31',), scope='MY CLIENT PROJECT', optional=True),
        _s('p4_odoo_fix', 'odoo fixes the standard failure', '''
            Do:
            1. Click **Run**: odoo/odoo reverts the breaking commit, and the daily R&D fetch cron is run now.
            2. Open **psae-dunewave 19.0**: once fetched, a new batch, green.
            3. Open the dev **Bundle**: still red until it gets a new batch.

            Key point: fixed upstream? New batch on the client's 19.0, then rebase.
        ''', 'do_odoo_fix', {'branch': '19.0-loyalty-points'}, links=('base_bundle', 'bundle'), covers=('S13',), optional=True),
    ]),
    _p('part5', 'Security and precommit', 'The security check; The precommit check', '''
        ci/security reads added lines, not code. ci/precommit runs the repo's pre-commit config on all files.
        Every new repo gets ci/precommit; some repos set up before it do not have it.

        Starts with:
        - Security: `19.0-route-report`, `19.0-report-cleanup`, `19.0-report-comment`, `19.0-receipt-markup`; `19.0-customer-import` (60 commits); `19.0-site-visits` on psae-sandgate, a repo set up minutes ago.
        - Precommit: `19.0-log-confirmations`, opened after an untidy file was merged into 19.0; `19.0-drop-precommit`.

        Slides around the demo:
        - "Which one is safe?" (Markup question), then the Markup slide; the psae-security route.
    ''', [
        _s('p5_finding', 'A finding', '''
            Do:
            1. Click **Run**: PR `19.0-route-report` is in focus.
            2. Open the **PR**: ci/security is red; "Details".
            3. Open the **Failing build** link: the opening message, then per finding the file and line, the line, the rule code with the matched text, and the link to the rule.

            Say:
            - One match makes the check red. There is no way to silence a finding in the code.
            - If the code is right, the check stays red: add psae-security as reviewer and say in the PR why each flagged line is safe.
        ''', 'do_focus', {'branch': '19.0-route-report'}, links=('pr', 'failing_build'), covers=('S10',)),
        _s('p5_variants', 'Variants: removed or unchanged, and in a comment', '''
            Do:
            1. Click **Run**: PR `19.0-report-cleanup` is in focus: it removes a `Markup(` line and changes the line next to another one. ci/security is green.
            2. Open PR `19.0-report-comment`: one comment line with `Markup(` in it. ci/security is red, one finding.

            Say:
            - The check reads added lines, not code: removed and unchanged lines are not scanned, a comment is.
        ''', 'do_focus', {'branch': '19.0-report-cleanup'}, links=('pr', 'pr@19.0-report-comment', 'failing_build@19.0-report-comment'), covers=('S10',)),
        _s('p5_limit', 'Limit reached', '''
            Do:
            1. Click **Run**: PR `19.0-customer-import` is in focus: 60 commits from 19.0.
            2. Open the **Failing build** link: "Limit reached", no finding lines.

            Say:
            - Over 50 commits or 450 files from the base, nothing is scanned, and the check is red.
            - One commit per ticket; rebase on 19.0.
        ''', 'do_focus', {'branch': '19.0-customer-import'}, ask='My branch has 60 commits since 19.0, all clean code. What does ci/security say?',
           links=('pr', 'failing_build'), covers=('S11',)),
        _s('p5_no_mergebase', 'No merge base', '''
            Do:
            1. Click **Run**: PR `19.0-site-visits` on psae-sandgate is in focus: the repo was set up minutes ago.
            2. Open the **Batch**: "Base head" and "Merge base" are empty; the log says `No reference batch found to fill missing commits`.
            3. Open the **Failing build** link: `No mergebase found for <sha>`, nothing scanned, red.

            Say:
            - The PR's batch was prepared before the project's first 19.0 batch was ready (here: "Start a new batch" during that minute).
            - Red with nothing scanned is still red. It says nothing about your code.
            - Fix, once the project's 19.0 has a finished batch: push a change. A new batch, an amend or a no-change rebase keep the same code, so they reuse the red build.
        ''', 'do_focus', {'branch': '19.0-site-visits', 'repo': 'psae-sandgate'}, links=('pr', 'batch', 'failing_build'), covers=('S29',)),
        _s('p5_precommit', 'pre-commit failure', '''
            Do:
            1. Click **Run**: PR `19.0-log-confirmations` is in focus. Only ci/precommit is red.
            2. Open the **Failing build** link, then its step log: the failed hooks and their diff, on a file the PR never touched.

            Say:
            - ci/precommit runs the repo's config on all files: an untidy file merged earlier turns every new PR red.
            - Run `pre-commit run --all-files` locally, put the fixes in your commit, push.
        ''', 'do_focus', {'branch': '19.0-log-confirmations'}, ask='My PR changes one file. ci/precommit is red on a file I never opened. How?',
           links=('pr', 'failing_build'), covers=('S30',)),
        _s('p5_no_config', 'No config file: green, unchecked', '''
            Do:
            1. Click **Run**: PR `19.0-drop-precommit` is in focus: it removes `.pre-commit-config.yaml`.
            2. Open its ci/precommit build: `skipping`.

            Key point: a green ci/precommit on a repo without the config file means nothing was checked.
        ''', 'do_focus', {'branch': '19.0-drop-precommit'}, links=('pr', 'bundle'), covers=('S30',)),
        _s('p5_markup', 'Red on good code: Markup', '''
            Do:
            1. Click **Run**: PR `19.0-receipt-markup` is in focus: `Markup('<b>%s</b>') % self.name`, the safe form.
            2. Open the **Failing build** link: PY014, red all the same.

            Say:
            - Only a reviewer can tell a safe Markup from an unsafe one: psae-security approves instead of the green check.
        ''', 'do_focus', {'branch': '19.0-receipt-markup'}, links=('pr', 'failing_build'), covers=('S10',), optional=True),
    ]),
    _p('part6', 'Access on a shared instance', 'Access on a shared instance', '''
        Scopes are three nested rings: my bundle, inside my client project, inside shared with every office. Unsure which ring? Take the outer one: Shared.

        Starts with:
        - Two green PRs: `19.0-route-codes` (#1) and `19.0-dispatch-board` (#2); `19.0-dispatch-board` still carries a custom line and its "(custom)" check.

        Slides around the demo:
        - The scopes slide (the rings), the real case on the odoo repo, the scope exercise ("which ring?"). The reviewer checklist is in the closing slide "Before review: two checklists".
    ''', [
        _s('p6_config_row', 'Configuration row', '''
            Do:
            1. Open the **Bundle** of `19.0-route-codes`.
            2. **Light**, then **Actions**, **Start a new batch**: what runs, and the check names on the PR.
            3. **Disable all**, then a new batch: no build.
            4. **Force**, then a new batch.
            5. Open the bundle in the backend: what the buttons wrote in "Trigger customisation".
            6. **Default**: clean again.

            Say:
            - Once a button was used, the row also shows **Custom**, one mode per trigger.
            - Force does not start ci/coverage: the buttons only set the automatic triggers.
            - This is the MY BUNDLE ring: go ahead, clean up before review.
            - For review: Default, no custom trigger line, no module filter.
        ''', links=('bundle', 'backend_bundle', 'pr'), args={'branch': '19.0-route-codes'}, covers=('S23',), scope='MY BUNDLE'),
        _s('p6_handmade', 'A hand-made line survives Default', '''
            Do:
            1. Click **Run**: a custom line is added by hand on `19.0-route-codes` (ignored_tests), then a new batch.
            2. On the bundle, click **Default**: the hand-made line is still there, with its config data.
            3. Click **Delete the line**: deleted on the bundle form, new batch.

            Say:
            - The Configuration buttons change the start mode of the lines; they never delete a line.
            - The MY CLIENT PROJECT ring: always filter on your own project before opening a record.
        ''', 'do_ignore_test', {'branch': '19.0-route-codes', 'scope': 'bundle'},
           followup={'label': 'Delete the line', 'action': 'do_ignore_test', 'args': {'branch': '19.0-route-codes', 'scope': 'bundle', 'off': True}},
           links=('bundle', 'backend_bundle', 'pr'), covers=('S23',), scope='MY BUNDLE'),
        _s('p6_scopes', 'Where each ring lives', '''
            Do:
            1. MY BUNDLE ring: the bundle form, "Trigger customisation".
            2. MY CLIENT PROJECT ring: the client's triggers and its repo form.
            3. SHARED ring: the PS-Default config, the odoo repo form with "Modules to install".
        ''', links=('backend_bundle', 'triggers', 'repo', 'config', 'odoo_repo'), args={'branch': '19.0-route-codes'}, optional=True),
        _s('p6_real_case', 'The real case: odoo "Modules to install"', '''
            Do:
            1. Click **Run**: what if "Modules to install" of the odoo repo were `*`. Nothing is written.
            2. Read the message: the modules selected by psae-dunewave and psae-saltmarsh both change.

            Say:
            - A repo field applies to every trigger and every bundle that builds with that repo. odoo is a dependency of every project of every office.
        ''', 'do_whatif_repo_modules', {'repo': 'odoo', 'modules': '*'}, links=('odoo_repo',), scope='SHARED', optional=True),
        _s('p6_reviewer', 'Reviewer check', '''
            Do:
            1. Open the **PR** of `19.0-dispatch-board`: a "(custom)" check.
            2. Open its bundle in the backend: the line left behind.

            Key point: read the plain checks: "(light)" and "(custom)" do not count. Nothing custom may be left on the bundle.
        ''', links=('pr', 'backend_bundle'), args={'branch': '19.0-dispatch-board'}, optional=True),
    ]),
    _p('part7', 'Pain points and what is under the hood', 'Pain points and fixes; Under the hood', '''
        Slide "pain" (3 min), then the demo: S21, then the others if time.

        Starts with:
        - `19.0-route-codes` green on psae-dunewave, `19.0-price-lists` green on psae-saltmarsh.
        - psae-palmgate: an old client repo whose GitHub webhook is missing.

        Under the hood, to close:
        - One leader fetches and plans, the builders run the steps in Docker, everything goes through one database.
        - Three builders, 24 slots, shared by every office.
    ''', [
        _s('p7_needs_internal', 'module x not found', '''
            Do:
            1. Click **Run**: a PR on psae-saltmarsh adds `saltmarsh_loyalty`, which depends on `psae_base` (psae-internal).
            2. Open the **Failing build** link: "Install all" fails at once, the module is not found. The **Batch** has no psae-internal commit.
            3. Click **Add psae-internal**: added to ci/psxrunbot and ci/coverage of psae-saltmarsh (**Runbot > Settings > Triggers**, filtered on the project), a new batch on its 19.0 bundle, then on the dev bundle.
            4. Open the new **Batch**: psae-internal in the commit list, the build passes.

            Say:
            - After a setup tool re-run, add the dependency again.
        ''', 'do_open_pr', {'branch': '19.0-loyalty-card', 'kind': 'needs_internal', 'repo': SECOND, 'author': 'yusuf-ps'},
           followup={'label': 'Add psae-internal', 'action': 'do_add_internal', 'args': {'project': SECOND, 'branch': '19.0-loyalty-card', 'repo': SECOND}},
           links=('pr', 'batch', 'failing_build', 'second_base'), covers=('S21',), scope='MY CLIENT PROJECT'),
        _s('p7_dep_drop', 'The setup tool re-run drops it', '''
            Do:
            1. Click **Run**: the setup tool is re-run on psae-saltmarsh, then a new batch on its 19.0 bundle.
            2. Open **psae-saltmarsh 19.0**: no psae-internal commit any more.
        ''', 'do_dependency', {'project': SECOND, 'add': False}, links=('second_base',), covers=('S21',), scope='MY CLIENT PROJECT', optional=True),
        _s('p7_dep_fix', 'A dependency fix is merged, my build still fails', '''
            Do:
            1. Click **Run**: a psae-internal PR is merged (not fetched), then a new batch on the client 19.0: it still pins the old psae-internal commit.
            2. Click **Request fetch on psae-internal**: Request fetch on a bundle of the psae-internal project, a new batch on the client 19.0, then on `19.0-route-codes`.
            3. Open the new **Batch** of `19.0-route-codes`: the new psae-internal commit.

            Say:
            - A new batch on your bundle is enough here because the branch starts from the current 19.0 head. Otherwise rebase.
        ''', 'do_dependency_moved', {'branch': '19.0-route-codes'},
           followup={'label': 'Request fetch on psae-internal', 'action': 'do_fetch_dependency', 'args': {'branch': '19.0-route-codes'}},
           links=('base_bundle', 'batch'), covers=('S19',), scope='MY BUNDLE', optional=True),
        _s('p7_webhook', 'No build at all: missing webhook', '''
            Do:
            1. Click **Run**: a PR on psae-palmgate. **Webhook deliveries**: nothing sent. No check on the PR, no bundle on runbot.
            2. Click **Re-run the setup tool**: the webhook is back, and a push on the PR sends an event.
            3. Open the **PR**: bundle, batch, checks.
        ''', 'do_missing_webhook', {'repo': 'psae-palmgate', 'branch': '19.0-showroom-orders'},
           followup={'label': 'Re-run the setup tool', 'action': 'do_restore_webhook', 'args': {'repo': 'psae-palmgate', 'branch': '19.0-showroom-orders'}},
           links=('pr', 'events', 'bundle'), covers=('S32',), scope='MY CLIENT PROJECT', optional=True),
        _s('p7_transfer', 'Repo transferred', '''
            Do:
            1. Click **Run**: psae-saltmarsh moves to the organisation `saltmarsh-trading`, and a commit is pushed on its open PR.
            2. Open **Webhook deliveries**: delivered, HTTP 200, and no batch on runbot (runbot logs "Remote ... not found").

            Say:
            - Nothing to do on your side. A repo that should still build and stopped: tell Ahmad.
        ''', 'do_transfer_demo', {'repo': SECOND, 'new_owner': 'saltmarsh-trading', 'branch': '19.0-price-lists'},
           links=('events',), covers=('S27',), optional=True),
        _s('p7_pending', 'Takes ages: pending builds', '''
            Do:
            1. Click **Run**: the builder is held and a PR is opened from `19.0-stock-seals`: builds and checks stay pending.
            2. On the batch page, click **Prioritize**.
            3. Click **Resume the builder**: the builds run.

            Say:
            - Every office's builds queue for the same builders: a new build can wait 30 to 40 minutes on a busy afternoon.
            - Run the tests locally first; prioritize once, only if urgent.
        ''', 'do_pending_demo', {'branch': '19.0-stock-seals'},
           followup={'label': 'Resume the builder', 'action': 'do_pause_builder', 'args': {'on': False}},
           links=('pr', 'batch'), covers=('S25', 'S24'), optional=True),
    ]),
]


def steps():
    for part in PARTS:
        yield from part['steps']


def step(key):
    for s in steps():
        if s['key'] == key:
            return s
    raise KeyError(key)


def part_of(step_key):
    for part in PARTS:
        if any(s['key'] == step_key for s in part['steps']):
            return part
    raise KeyError(step_key)


def part(key):
    for p in PARTS:
        if p['key'] == key:
            return p
    raise KeyError(key)


def prepared_parts():
    """Keys of the parts that have a prepared state (Part 0 has none)."""
    return [p['key'] for p in PARTS if p['state']]


def note_markdown(text):
    """A note (``say`` or ``intro``) as plain markdown: headings in bold,
    the key point as a quote, a blank line before each list."""
    out = []
    for line in text.split('\n'):
        line = line.strip()
        if line.endswith(':') and len(line) <= 60 and ': ' not in line:
            line = f'**{line[:-1]}**'
        elif line.startswith('Key point:'):
            line = f'> **Key point:**{line[len("Key point:"):]}'
        is_item = line.startswith('- ') or line[:1].isdigit() and '. ' in line[:4]
        if is_item and out and out[-1] and not (out[-1].startswith('- ') or out[-1][:1].isdigit()):
            out.append('')
        out.append(line)
    return '\n'.join(out)


def as_markdown():
    """The storyboard as markdown (README, handout)."""
    lines = []
    for p in PARTS:
        n = int(p['key'][4:])
        timing = f"{p['minutes']:g} min" + (f", of which {p['demo_minutes']:g} demo" if p['demo_minutes'] else ', no demo')
        lines += [f"### Part {n}: {p['title']} ({timing})", '', note_markdown(p['intro']), '',
                  f"Article: {p['article']} (a pointer for later, not read in the session).", '']
        if p['state'] and p['demo']:
            lines += [f"Prepared state: `{p['key']}` (console: \"Start of part {n}\", or `./psxsim goto {p['key']}`).", '']
        elif p['state']:
            lines += [f"No demo. Prepared state `{p['key']}` for screenshots only (`./psxsim goto {p['key']}`).", '']
        for i, s in enumerate(p['steps'], 1):
            facts = ['button' if s['action'] else 'show on runbot']
            if s['scope']:
                facts.append(s['scope'])
            if s['optional']:
                facts.append('optional')
            if s['covers']:
                facts.append(', '.join(s['covers']))
            if s['followup']:
                facts.append(f"follow-up button: {s['followup']['label']}")
            lines += [f"#### {n}.{i} {s['label']}", '', f"*{' · '.join(facts)}*", '']
            if s['ask']:
                lines += [f"**ASK:** \"{s['ask']}\"", '']
            lines += [note_markdown(s['say']), '']
    lines += [f"### Closing ({CLOSING_MINUTES} min, no console tab)", '',
              'pr-quiz (4), "Before review: two checklists" (2), "Red, but accepted" (1), where (1), then questions for the rest of the slot.', '']
    return '\n'.join(lines)
