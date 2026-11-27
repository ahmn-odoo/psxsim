# Gallery capture of one storyboard part (run by `./psxsim gallery`, processes running, from the part's prepared
# state). Plays the part with tools/scripts/dryrun.py (same steps, same engine calls for show steps, same scenario
# checks) and captures pages through dryrun's capture hook (GALLERY): after each step once the engine is idle, and
# for Part 2 step 3 after each stage of step mode. Pages are saved by the capture worker (tools/gallery_capture.py,
# headless Chrome in the gallery tools venv) under RAW, with manifest.json; tools/gallery_build.py assembles them.
#
# Injected by psxsim: PART, OPTIONAL (bool), LABEL, PORT, RAW, TOOLS_PYTHON, WORKER, ORG_FROM, ORG_TO, CHANNEL.
#
# What the gallery shows per step (SPEC below): a developer-facing caption (from the step's Show and Say lines of
# the storyboard; answers, never the ASK question) and the pages, as link kinds of psx.sim.trainer._links plus a
# few gallery kinds (GALLERY_KINDS). Steps not listed in SPEC are played but not shown (console-only steps).
# Rules (gallery plan Part A, storyboard brief v4 G7): no NOT TAUGHT fact, no trainer console, no Tools panel, no
# config-experiment page, no S15 or S17 content, no simulated autorebase.
import json
import os
import re
import resource
import subprocess
import time

from odoo.addons.psx_runbot_sim.models import storyboard as sb

CAPTURE_LOGIN = 'gallery'
CAPTURE_NAME = 'Ammar Albakery'  # chosen by Ahmad (2026-11-26): the navbar shows a developer, not "Administrator"

SPEC = {
    'part2': {
        'intro': 'Follow one PR from push to green, then walk the finished PR page by page. Step numbers are those of the '
                 'session; steps 2 and 4 only switched the simulator\'s step mode and have no page.',
        'steps': {
            'p2_push_no_pr': {
                'caption': '`19.0-wip-pallet-labels` is pushed with no PR. The repository sends `pull_request` webhooks only and '
                           'dev branches are not fetched, so the push is "not sent" and the project page has no bundle for the branch.',
                'key_point': 'No PR, no build.',
                'pages': ['events', 'project', 'project_all'],
            },
            'p2_open_pr': {
                'caption': 'A developer pushes `19.0-route-codes` and opens a PR into `19.0`. The demo held the engine between '
                           'stages; the pages below were captured after each one.',
                'key_point': 'The PR webhook starts everything. On psxrunbot, checks appear on the PR only after about 2 minutes.',
                'stages': {
                    'opened': ('PR opened', 'GitHub has the PR; the webhook is not delivered yet, so psxrunbot knows nothing.', ['pr', 'events']),
                    'webhook': ('Webhook', 'The `pull_request` "opened" webhook is delivered (HTTP 200) and a hook time is recorded.', ['events']),
                    'fetch': ('Fetch', 'psxrunbot fetches the repository. The bundle appears, named after the branch, with base 19.0 because '
                              'the PR targets 19.0. Its first batch is preparing (60 s on psxrunbot).', ['bundle', 'batch']),
                    'batch': ('Batch', 'The batch is prepared: `Using batch [N] to define missing commits`, then one build per trigger.', ['batch', 'bundle']),
                    'checks': ('Checks pending', 'Pending statuses reach the PR (on psxrunbot once a build is about 2 minutes old).', ['pr']),
                    'builds': ('Builds', 'The builds run. PS-Default runs "Install all", then its child builds.', ['build', 'children', 'batch']),
                    'checks_2': ('Checks green', 'The checks are green on the PR.', ['pr', 'commit', 'bundle', 'batch', 'slot_builds']),
                },
            },
            'p2_batch': {
                'caption': 'The batch of `19.0-route-codes`. Commit list: "New head of branch" for the client repo; odoo, enterprise '
                           'and psae-internal come from the 19.0 base batch. The batch log line `Using batch [N] to define missing '
                           'commits` names the 19.0 batch the dependencies came from (Part 3 comes back to it). One slot per trigger; '
                           'ci/coverage has no build: it is manual.',
                'pages': ['batch', 'base_batch', 'base_bundle'],
            },
            'p2_coverage': {
                'caption': 'ci/coverage only runs when someone starts it, from its slot on the batch page. Its result is the test result.',
                'pages': ['batch', 'coverage_build'],
            },
            'p2_inside': {
                'caption': '"Install all" runs first: every client module and what they depend on, no tests. If it fails, nothing '
                           'else runs. Then the children run in parallel: "Test at install" (fresh install, at-install tests) and '
                           '"Test post install" (restores "Install all", runs the post-install tests, the JS unit suite '
                           '`WebSuite.test_unit_desktop` included; the page lists this child as "Post install: ->"). "Test extra" '
                           'only runs when the trigger defines extra_tests.',
                'key_point': 'The parent takes the worst result of its children. Open the red child to find the error.',
                'pages': ['build', 'children', 'pr'],
            },
            'p2_draft': {
                'caption': 'A draft PR from `19.0-delivery-windows`. Every check is green, but they are named `ci/psxrunbot (light)` '
                           'and so on: the light config (Dummy) ran. The build log says `Draft PR: nothing to run. Mark the PR ready '
                           'for review to start the full CI.`',
                'key_point': 'Green "(light)" means untested.',
                'pages': ['pr', 'bundle', 'batch', 'build'],
            },
            'p2_ready': {
                'caption': 'Marking the PR ready for review starts a real batch by itself, without a push or a fetch, with the full '
                           'configs and the plain check names. The old "(light)" checks stay listed on the PR.',
                'key_point': 'Marking the PR ready starts the real CI. No need to push again.',
                'pages': ['pr', 'bundle', 'batch'],
            },
            'p2_rapid': {
                'caption': 'Two commits are pushed on `19.0-route-codes` within the minute: one batch for the two, log `New head on '
                           'branch ... during throttle phase`. A third commit lands once that batch is prepared: the batch before it '
                           'is skipped (`Skipping batch`) and its builds are killed. The builds of the last batch have not run yet '
                           'on these pages; step 11 shows their result.',
                'key_point': 'Push when you want a result. Each push cancels the run before it, and the builders are shared with every office.',
                'pages': ['bundle', 'skipped_batch', 'batch'],
                'hold_builds': True,
            },
            'p2_red_child': {
                'caption': 'The last push carried a flaky test and "Test post install" failed. The PR shows a red ci/psxrunbot; '
                           '"Details" opens the ci/psxrunbot build, which is ko because one child is. The red "Test post install" '
                           'child has the error lines.',
                'key_point': 'Red ci/psxrunbot: open the red child. Part 4 reads a failure in depth.',
                'pages': ['pr', 'commit', 'build', 'failing_build', 'slot_builds'],
            },
            'p2_reuse': {
                'caption': 'An empty commit on `19.0-route-codes` gives a new batch but no new build: the red result is reused. On '
                           'the batch page the trigger names on the slots are in italics: each build was matched, not created (same '
                           'build ids as the batch before). A build is identified by the tree of every repo plus the trigger and its '
                           'config, not by the commit hash or message. So a reworded commit, an amend, or a rebase onto the same 19.0 '
                           'commit reruns nothing either; a rebase onto a newer 19.0 does. "Start a new batch" matches the same '
                           'builds again. To rerun, use Rebuild, on the red child only.',
                'key_point': 'Same code, same build, failed builds included.',
                'pages': ['pr', 'bundle', 'batch'],
            },
            'p2_rebuild': {
                'caption': 'Rebuild on the red "Test post install" child reruns only that child, as a new child marked "rebuild", and '
                           'it passes: the test was flaky. The old child stays listed, struck through, with a broken chain: its result '
                           'no longer counts for the parent. The parent and ci/psxrunbot turn green.',
                'key_point': 'Do not kick the runbot, use Rebuild. The PR ends green.',
                'pages': ['build', 'children', 'batch', 'pr'],
            },
            'p2_finished': {
                'caption': 'The PR at the end of the demo, page by page, with the terms of Part 1 ("What is psxrunbot", article '
                           '"The model and vocabulary").',
                'notes': [
                    'Project: one per client repo. odoo and enterprise live in a separate project, "R&D".',
                    'Repo and remote: the client repo on GitHub. Dependencies (odoo, enterprise, psae-internal) are other repos.',
                    'Branch or PR: what runbot fetched. On client repos only PRs and branches ending in .0 are fetched.',
                    'Bundle: everything with the same branch name in a project. Your PR is a bundle; 19.0 is the base bundle. '
                    'One row per batch, newest on top, the Configuration row (Part 6 comes back to it) and the Actions dropdown.',
                    'Batch: one snapshot of commits (yours plus the dependencies) and the builds made from it. A new push makes a new batch.',
                    'Trigger: the rule that creates one build and one PR check. Four per client project.',
                    'Build: one run of one trigger. A build can have child builds: "Install all", then "Test at install" and '
                    '"Test post install" (the JS suite runs inside post install). Errors are read in the full step log of a child.',
                    'Check: the line on the GitHub PR, named after the trigger. "Details" goes back to the build.',
                    'This PR went through the whole demo: four batches (the first push; the two quick pushes, skipped, its build '
                    'killed: the red slot; the push with the flaky test; the empty commit).',
                    'The flaky push\'s batch is green now: a batch shows the current result of its builds, and Rebuild changed it.',
                    'The ci/psxrunbot build was made for the flaky push and reused by the empty commit: its page lists both batches '
                    'and shows the commit that created it.',
                    'Two "Post install" children: the struck-through red one no longer counts (broken chain) and still has its '
                    'error lines in its step log; the green one is its rebuild.',
                    'The commit statuses page lists ci/psxrunbot error, then pending, then success, on the same commit.',
                ],
                'key_point': 'A push makes a batch, each trigger of the batch makes a build, each build reports one check.',
                'pages': ['project', 'project_all', 'repo', 'pr', 'bundle', 'all_batches', 'triggers', 'build', 'children', 'slot_builds', 'commit'],
            },
            'p2_base': {
                'caption': 'The same triggers run on the 19.0 base bundle: it shows the state of the staging branch. ci/security '
                           'skips base bundles: `Bundle is a base, skipping`.',
                'pages': ['base_bundle', 'base_last_batch', 'base_slot_builds'],
            },
        },
    },
    'part3': {
        'intro': 'What psxrunbot sees of 19.0, and how a branch moves to a newer 19.0: a merge, Request fetch, a new batch '
                 'that keeps the old base batch, then rebase and push. The part starts with two green PRs, `19.0-route-codes` '
                 '(#1) and `19.0-dispatch-board` (#2). The rule: a new batch picks the newest 19.0 batch that contains the '
                 'branch point; only a rebase moves it.',
        'steps': {
            'p3_merge': {
                'caption': '`19.0-route-codes` is merged into `19.0` on GitHub. The webhook sends `pull_request` "closed", which '
                           'records no hook time, so nothing is fetched: the 19.0 bundle has no new batch and psxrunbot still has '
                           'the old head of 19.0. psxrunbot does not build 19.0 by itself.',
                'key_point': 'A merge into 19.0 is not seen by psxrunbot by itself.',
                'pages': ['pr', 'events', 'base_bundle'],
            },
            'p3_request_fetch': {
                'caption': 'Request fetch is in the **Action** menu of the 19.0 bundle in the backend (Runbot > Objects > Bundles). '
                           'psxrunbot fetches within seconds: the 19.0 bundle gets a new base batch, "New head of branch". Request '
                           'fetch fetches the bundle\'s own repos, not the dependencies.',
                'key_point': 'Merged and nothing built? Request fetch on the 19.0 bundle.',
                'pages': ['backend_actions', 'base_bundle', 'base_last_batch'],
            },
            'p3_new_batch': {
                'caption': '"Start a new batch" (bundle **Actions**) on `19.0-dispatch-board`. The new batch does not use the new '
                           '19.0 batch: its log line `Using batch [N] to define missing commits` still names the old base batch, '
                           'and the trigger names on the slots are in italics: the builds are matched, nothing runs. The branch '
                           'was not rebased, so it keeps the dependencies of where it branched from.',
                'key_point': 'A new batch picks the newest 19.0 batch that contains the branch point.',
                'pages': ['bundle', 'batch', 'base_batch', 'base_bundle'],
            },
            'p3_rebase_push': {
                'caption': '`19.0-dispatch-board` is rebased on the new 19.0 head and pushed: the PR gets `pull_request` '
                           '"synchronize" (HTTP 200). The new batch\'s `Using batch [N] to define missing commits` names the base '
                           'batch Request fetch opened in step 2, and new builds start: the trigger names on the slots are in plain '
                           'type (created, new build ids), no longer in italics. Rebase and push is what moves your base; a new batch '
                           'alone does not. Rebase, never merge 19.0 into your branch.',
                'key_point': 'To test on the new 19.0, rebase and push.',
                'pages': ['pr', 'events', 'bundle', 'batch', 'base_batch', 'build'],
                'new_batch': True,
            },
            'p3_release': {
                'caption': 'A PR from `19.0` into `main`, "Release to production". It lands in the Dummy bundle: no build of its '
                           'own, no security result of its own. Its checks are the 19.0 ones (same commit).',
                'key_point': 'The release PR shows the result of the 19.0 base batch: still reviewed, and 19.0 must be green.',
                'pages': ['pr', 'base_bundle', 'base_last_batch'],
            },
            'p3_next_event': {
                'caption': 'Any PR opened, pushed to or reopened on the same repo makes runbot fetch, 19.0 included: after a push '
                           'on `19.0-dispatch-board`, the 19.0 bundle has a new base batch, "New head of branch", without Request fetch.',
                'pages': ['base_bundle', 'base_last_batch', 'bundle'],
                'new_batch': True,
            },
            'p3_pins': {
                'caption': 'The batch of `19.0-dispatch-board`: the odoo, enterprise and psae-internal commits come from the base '
                           'batch it was branched from.',
                'pages': ['batch', 'base_batch'],
            },
            'p3_daily': {
                'caption': 'odoo and enterprise are fetched once a day by the scheduled action "Update RD repos (hook repos)"; a '
                           'client 19.0 batch takes the odoo commit of the moment it is created. Newer psae-internal: Request fetch '
                           'on a bundle of the psae-internal project. Newer odoo or enterprise: Start a new batch on the project\'s '
                           '19.0 bundle, then rebase yours. A new batch on your bundle is enough only if your branch starts from the '
                           'current 19.0 head (step 3 showed why).',
                # not the cron form: a developer (the capture user's rights) may not read scheduled actions
                'pages': ['base_bundle', 'base_last_batch'],
            },
        },
    },
    'part4': {
        'intro': 'Reading a failure, every time: which check is red (PR page); "Details", then the red child build; the full '
                 'step log, the first ERROR, WARNING or Traceback; whose failure it is. psxrunbot decides green, not Odoo SH. '
                 'Then the known standard errors. The failure catalog is in the article.',
        'steps': {
            'p4_test_fail': {
                'caption': 'PR `19.0-discount-rules`: ci/psxrunbot is red. "Details" opens the ci/psxrunbot build, ko because one '
                           'child is. The failing build is that red child; its full step log has the first ERROR, the Traceback, and '
                           'the path that tells whose code it is: under `/data/build/odoo` or `/data/build/enterprise` it is '
                           'standard, under your repo name it is yours.',
                'key_point': 'Which check, red child, first error, whose failure.',
                'pages': ['pr', 'build', 'failing_build'],
            },
            'p4_test_error': {
                'caption': 'PR `19.0-dispatch-export`: the red "Test post install" child has an ERROR line: the test raised an '
                           'exception (a FAIL is a failed assertion).',
                'pages': ['pr', 'failing_build'],
            },
            'p4_warning': {
                'caption': 'PR `19.0-delivery-zones`: ci/psxrunbot is red. The failing build has no error, one WARNING line (a '
                           'model without `_description`), and the build is yellow.',
                'key_point': 'One WARNING line is enough for a red check. Fix the warning.',
                'pages': ['pr', 'build', 'failing_build'],
            },
            'p4_standard': {
                'caption': 'PR `19.0-loyalty-points`: the failing test is in `odoo/addons/sale`, standard code. The psae-dunewave '
                           '19.0 bundle fails the same check on its last batch.',
                'key_point': 'Not caused by the branch, still the developer\'s to get fixed before approval.',
                'pages': ['pr', 'failing_build', 'base_bundle', 'base_last_batch'],
            },
            'p4_base_commits': {
                'caption': '"Start a batch without the branch commits" (bundle **Actions**) on `19.0-loyalty-points`. The new batch '
                           'logs `This batch will use base commits instead of bundle commits`, and its builds are matched with the '
                           'base builds: the failure is still there, without the branch\'s code.',
                'pages': ['bundle', 'batch', 'build'],
            },
            'p4_flaky': {
                'caption': 'PR `19.0-delivery-slots`: a time-dependent test failed. Rebuild on the red child reruns that child: it '
                           'passes and the check turns green.',
                'key_point': 'Rebuild once. If it fails again, it is not flaky.',
                'phases': {
                    'before': ('Red', 'Before the Rebuild: the failing build, a time-dependent test.', ['pr', 'failing_build']),
                    'run': ('After Rebuild', 'The rebuilt child passes; the parent and the check are green.', ['pr', 'build', 'children']),
                },
            },
            'p4_traceback': {
                'caption': 'PR `19.0-order-priority`: "Install all" fails, "Traceback found in logs", and no child build is created. '
                           'PR `19.0-export-flag` fails the same way on a broken XML view.',
                'pages': ['pr', 'failing_build', 'failing_build@19.0-export-flag'],
            },
            'p4_hang': {
                'caption': 'A PR from `19.0-bulk-import` with a test that never ends. runbot\'s own timeout check logs "time exceeded" '
                           'and kills the build. The simulator moved its clock to get there; the build log says so. Look for slow or '
                           'looping tests, rebuild once; a long suite can be split (the trigger variables are in the article).',
                'pages': ['pr', 'build', 'failing_build'],
            },
            'p4_oom': {
                'caption': 'A PR from `19.0-print-all-orders`: its post-install child is killed by the container memory limit '
                           '(oom flag); the log ends with "Killed", no "Initiating shutdown".',
                'pages': ['pr', 'bundle', 'failing_build'],
            },
            'p4_errors': {
                'caption': 'Nothing records errors by itself on psxrunbot: expect the Build errors page to be thin. "Parse build '
                           'logs" (a manual server action) is run on the failed builds; the failing build of `19.0-loyalty-points` '
                           'then shows "This error is already known" under the error line, linked to its record. The two runbots are '
                           'separate databases: known or muted on the R&D runbot says nothing about psxrunbot.',
                'phases': {
                    'before': ('Build errors', 'The Build errors page before "Parse build logs": nearly empty.', ['errors']),
                    'run': ('After "Parse build logs"', 'The failing build of `19.0-loyalty-points`: "This error is already known" '
                                                         'under the error line.', ['failing_build', 'errors']),
                },
            },
            'p4_rd_errors': {
                'caption': 'Known standard errors: search the R&D runbot error page (the real site, not part of this gallery) for '
                           'the test name or a part of the message. A record with a fixing PR: fixed upstream, update the dependency '
                           'commits. A record with the Random flag and test tags: flaky; R&D muted it on its own builds, psxrunbot '
                           'still runs it.',
                'key_point': 'The R&D runbot error page is the reference for known standard errors.',
                'external': True,
            },
            'p4_ignore_bundle': {
                'caption': 'Confirm nothing else fails: the known test is ignored on the bundle only, with a line in the bundle\'s '
                           '"Trigger customisation" for the project\'s ci/psxrunbot trigger. Green "(custom)" proves the known error '
                           'was the only failure; it never replaces the plain check. The Configuration buttons would not have '
                           'removed the line: it is deleted on the bundle form. Never set test tags on a psxrunbot error record: it '
                           'mutes the test for every office.',
                'phases': {
                    'run': ('Custom line', 'The line, config data `{"dynamic_vars": {"ignored_tests": '
                                           '"-/sale:TestDiscountRules.test_discount_on_confirm"}}`, then a new batch: a green '
                                           '`ci/psxrunbot (custom)` next to the red plain check.', ['backend_bundle', 'pr', 'bundle', 'batch']),
                    'followup': ('Line deleted', 'The line is deleted on the bundle form and a new batch starts, without "(custom)".',
                                 ['backend_bundle', 'pr', 'bundle']),
                },
            },
            'p4_ignore_project': {
                'caption': 'The same variable in the Config data of psae-dunewave\'s ci/psxrunbot trigger, then new batches on 19.0 '
                           'and on `19.0-loyalty-points`: the plain ci/psxrunbot is green. For an error that blocks every PR of the '
                           'client for a while: agree with the TL, note the R&D link, remove it once fixed upstream.',
                'phases': {
                    'run': ('On the trigger', 'The variable on the project\'s trigger; the plain check is green.', ['trigger', 'pr', 'base_bundle']),
                    'followup': ('Removed', 'The variable is taken out of the trigger again.', ['trigger']),
                },
            },
            'p4_odoo_fix': {
                'caption': 'odoo reverts the breaking commit and the daily R&D fetch runs: once fetched, the client\'s 19.0 gets a '
                           'new batch, green. The dev bundle stays red until it gets a new batch.',
                'key_point': 'Fixed upstream? New batch on the client\'s 19.0, then rebase.',
                'pages': ['base_bundle', 'base_last_batch', 'bundle'],
            },
        },
    },
    'part5': {
        'intro': 'ci/security reads added lines, not code. ci/precommit runs the repo\'s pre-commit config on all files. Every '
                 'new repo gets ci/precommit; some repos set up before it do not have it.',
        'steps': {
            'p5_finding': {
                'caption': 'PR `19.0-route-report`: ci/security is red. Its build opens with the message that the build contains '
                           'potential security issues, then, per finding, the file and line, the line, the rule code with the matched '
                           'text, and the link to the rule. One match makes the check red; there is no way to silence a finding in '
                           'the code. If the code is right, the check stays red: add psae-security as reviewer and say in the PR why '
                           'each flagged line is safe.',
                'pages': ['pr', 'failing_build'],
            },
            'p5_variants': {
                'caption': 'PR `19.0-report-cleanup` removes a `Markup(` line and changes the line next to another one: ci/security '
                           'is green. PR `19.0-report-comment` adds one comment line with `Markup(` in it: ci/security is red, one '
                           'finding.',
                'key_point': 'The check reads added lines, not code: removed and unchanged lines are not scanned, a comment is.',
                'pages': ['pr', 'security_build', 'pr@19.0-report-comment', 'failing_build@19.0-report-comment'],
            },
            'p5_limit': {
                'caption': 'PR `19.0-customer-import` has 60 commits from 19.0, all clean. ci/security is red: "Limit reached", no '
                           'finding lines. Over 50 commits or 450 files from the base, nothing is scanned, and the check is red. One '
                           'commit per ticket; rebase on 19.0.',
                'pages': ['pr', 'failing_build'],
            },
            'p5_no_mergebase': {
                'caption': 'PR `19.0-site-visits` on psae-sandgate, a repo set up minutes ago. On the batch, "Base head" and "Merge '
                           'base" are empty and the log says `No reference batch found to fill missing commits`: the batch was '
                           'prepared before the project\'s first 19.0 batch was ready. ci/security says `No mergebase found for '
                           '<sha>`: nothing scanned, red. It says nothing about your code. The fix, once the project\'s 19.0 has a '
                           'finished batch: push a change. A new batch, an amend or a no-change rebase keep the same code, so they '
                           'reuse the red build.',
                'pages': ['pr', 'batch', 'failing_build'],
            },
            'p5_precommit': {
                'caption': 'PR `19.0-log-confirmations` changes one file; only ci/precommit is red. Its step log shows the failed '
                           'hooks and their diff, on a file the PR never touched: ci/precommit runs the repo\'s config on all files, '
                           'so an untidy file merged earlier turns every new PR red. Run `pre-commit run --all-files` locally, put '
                           'the fixes in your commit, push.',
                'pages': ['pr', 'failing_build'],
            },
            'p5_no_config': {
                'caption': 'PR `19.0-drop-precommit` removes `.pre-commit-config.yaml`. Its ci/precommit build logs `skipping` and '
                           'the check is green.',
                'key_point': 'A green ci/precommit on a repo without the config file means nothing was checked.',
                'pages': ['pr', 'precommit_build', 'bundle'],
            },
            'p5_markup': {
                'caption': 'PR `19.0-receipt-markup` uses `Markup(\'<b>%s</b>\') % self.name`, the safe form. ci/security is red all '
                           'the same: PY014. Only a reviewer can tell a safe Markup from an unsafe one: psae-security approves '
                           'instead of the green check.',
                'pages': ['pr', 'failing_build'],
            },
        },
    },
    'part6': {
        'intro': 'Scopes are three nested rings: my bundle, inside my client project, inside shared with every office. Unsure '
                 'which ring? Take the outer one: Shared. The part starts with two green PRs, `19.0-route-codes` (#1) and '
                 '`19.0-dispatch-board` (#2); `19.0-dispatch-board` still carries a custom line and its "(custom)" check.',
        'steps': {
            'p6_config_row': {
                'caption': 'The Configuration row of the bundle of `19.0-route-codes`, button by button, each followed by '
                           '**Actions**, **Start a new batch**. Once a button was used, the row also shows **Custom**, one mode per '
                           'trigger. The bundle form in the backend shows what the buttons wrote in "Trigger customisation".',
                'key_point': 'This is the MY BUNDLE ring: go ahead, clean up before review. For review: Default, and no custom '
                             'trigger line.',
                'phases': {
                    'light_all': ('Light', 'Light, then a new batch: the light config (Dummy) runs on the automatic triggers, and '
                                           'the PR gets "(light)" checks.', ['bundle', 'batch', 'pr']),
                    'disable_all': ('Disable all', 'Disable all, then a new batch: no build.', ['bundle', 'batch']),
                    'force_all': ('Force', 'Force, then a new batch: every automatic trigger starts. Force does not start '
                                           'ci/coverage: the buttons only set the automatic triggers. The bundle form shows the '
                                           'lines the buttons wrote.', ['bundle', 'batch', 'backend_bundle']),
                    'run': ('Default', 'Default: every line back to auto, clean again.', ['bundle', 'backend_bundle', 'pr']),
                },
            },
            'p6_handmade': {
                'caption': 'A custom line is added by hand on `19.0-route-codes` (ignored_tests), then a new batch. The '
                           'Configuration buttons change the start mode of the lines; they never delete a line: the hand-made '
                           'line survives Default and is deleted on the bundle form.',
                'key_point': 'The MY CLIENT PROJECT ring: always filter on your own project before opening a record.',
                'phases': {
                    'run': ('Hand-made line', 'The line on the bundle form and the "(custom)" check on the PR.', ['backend_bundle', 'bundle', 'pr']),
                    'default': ('Default', 'After Default: the hand-made line is still there, with its config data.', ['backend_bundle', 'bundle']),
                    'followup': ('Line deleted', 'The line is deleted on the bundle form and a new batch starts.', ['backend_bundle', 'bundle', 'pr']),
                },
            },
            'p6_scopes': {
                'caption': 'Where each ring lives. MY BUNDLE: the bundle form, "Trigger customisation". MY CLIENT PROJECT: the '
                           'client\'s triggers and its repo form. SHARED: the PS-Default config, the odoo repo form with "Modules '
                           'to install".',
                'pages': ['backend_bundle', 'triggers', 'repo', 'config', 'odoo_repo'],
            },
            'p6_real_case': {
                'caption': 'What if "Modules to install" of the odoo repo were `*` (nothing is written): the modules selected by '
                           'psae-dunewave and psae-saltmarsh both change. A repo field applies to every trigger and every bundle '
                           'that builds with that repo; odoo is a dependency of every project of every office.',
                'pages': ['odoo_repo'],
            },
            'p6_reviewer': {
                'caption': 'The PR of `19.0-dispatch-board` has a "(custom)" check, and its bundle form the line left behind.',
                'key_point': 'Read the plain checks: "(light)" and "(custom)" do not count. Nothing custom may be left on the bundle.',
                'pages': ['pr', 'backend_bundle'],
            },
        },
    },
    'part7': {
        'intro': 'Pain points: a dependency the trigger does not have (module x not found), a dependency fix that was not '
                 'fetched, a missing webhook, a transferred repo. Under the hood, to close: one leader fetches and plans, the '
                 'builders run the steps in Docker, everything goes through one database; three builders, 24 slots, shared by '
                 'every office.',
        # gallery plan Part A, CONTENT PER PART: "1 (and 3 to 5 if built)"; they are built, so they are shown by default
        'play_optional': ['p7_dep_fix', 'p7_webhook', 'p7_transfer'],
        'steps': {
            'p7_needs_internal': {
                'caption': 'A PR on psae-saltmarsh adds `saltmarsh_loyalty`, which depends on `psae_base` (psae-internal). '
                           'psae-internal is then added to the ci/psxrunbot and ci/coverage triggers of psae-saltmarsh (Runbot > '
                           'Settings > Triggers, filtered on the project), with a new batch on its 19.0 bundle, then on the dev bundle.',
                'key_point': 'After a setup tool re-run, add the dependency again.',
                'phases': {
                    'run': ('module x not found', '"Install all" fails at once: the module is not found. The batch has no '
                                                  'psae-internal commit, and the trigger has no psae-internal dependency.',
                            ['pr', 'batch', 'failing_build', 'second_trigger']),
                    'followup': ('psae-internal added', 'The trigger depends on psae-internal; the new batch has the psae-internal '
                                                        'commit in its commit list and the build passes.',
                                 ['second_trigger', 'batch', 'build', 'pr']),
                },
            },
            'p7_dep_drop': {
                'caption': 'The setup tool is re-run on psae-saltmarsh, then a new batch on its 19.0 bundle: no psae-internal '
                           'commit any more.',
                'pages': ['second_base', 'second_last_batch'],
            },
            'p7_dep_fix': {
                'caption': 'A psae-internal PR is merged but not fetched. Request fetch on a bundle of the psae-internal project '
                           'fetches it; then a new batch on the client 19.0 and on `19.0-route-codes` take the new psae-internal commit.',
                'key_point': 'A new batch on your bundle is enough here because the branch starts from the current 19.0 head. '
                             'Otherwise rebase.',
                'phases': {
                    'run': ('Merged, not fetched', 'A new batch on the client 19.0 still pins the old psae-internal commit.',
                            ['base_bundle', 'base_last_batch']),
                    'followup': ('Request fetch on psae-internal', 'The client 19.0 and `19.0-route-codes` have the new '
                                                                   'psae-internal commit.', ['base_last_batch', 'batch', 'bundle']),
                },
            },
            'p7_webhook': {
                'caption': 'psae-palmgate is an old client repo whose GitHub webhook is missing. Re-running the setup tool puts the '
                           'webhook back.',
                'key_point': 'No check on the PR and no bundle on psxrunbot: the webhook is missing.',
                'phases': {
                    'run': ('No webhook', 'A PR on psae-palmgate: nothing is sent, no check on the PR, no bundle on runbot.', ['pr', 'events']),
                    'followup': ('Setup tool re-run', 'The webhook is back: a push on the PR sends an event, and the PR gets its '
                                                      'bundle, batch and checks.', ['events', 'pr', 'bundle', 'batch']),
                },
                'new_batch_followup': True,
            },
            'p7_transfer': {
                'caption': 'psae-saltmarsh moves to the organisation `saltmarsh-trading` and a commit is pushed on its open PR. The '
                           'webhook is delivered (HTTP 200), and the bundle gets no new batch: runbot does not find the remote it '
                           'knows. Nothing to do on your side. A repo that should still build and stopped: tell the CI/CD SPOC.',
                'pages': ['events', 'branch_bundle'],
            },
            'p7_pending': {
                'caption': 'Every office\'s builds queue for the same builders: a new build can wait 30 to 40 minutes on a busy '
                           'afternoon. Run the tests locally first; prioritize once, only if urgent.',
                'phases': {
                    'run': ('Pending', 'The builder is held and a PR is opened from `19.0-stock-seals`: builds and checks stay '
                                       'pending. The batch page has **Prioritize**.', ['pr', 'batch']),
                    'followup': ('Builder resumed', 'The builds run and the checks are final.', ['pr', 'batch']),
                },
            },
        },
    },
}

LABELS = {'pr': 'PR #{n} (simulated GitHub)', 'events': 'Webhook deliveries (simulated GitHub)'}


# capture user -------------------------------------------------------------------------------------------------------
def capture_user():
    """A developer as on psxrunbot (runbot administrator rights and the PS group, instance fact), with a developer's
    name in the navbar. Created in the running database only (prepared states are not touched)."""
    Users = env['res.users'].sudo()
    ps_group = env['res.groups'].search([('name', '=', 'PS (simulated Runbot/PS group)')], limit=1)
    groups = [env.ref('base.group_user').id, env.ref('runbot.group_runbot_admin').id] + ps_group.ids
    user = Users.search([('login', '=', CAPTURE_LOGIN)], limit=1)
    vals = {'name': CAPTURE_NAME, 'group_ids': [(6, 0, groups)], 'password': CAPTURE_LOGIN, 'tz': 'UTC'}
    if user:
        user.write(vals)
    else:
        user = Users.create(dict(vals, login=CAPTURE_LOGIN, email='ammar.albakery@example.com'))
    if 'odoobot_state' in Users._fields:
        user.odoobot_state = 'disabled'
    env.cr.commit()
    return user


# gallery link kinds (the others are psx.sim.trainer._links kinds) -------------------------------------------------------
def _subject(step):
    trainer = env['psx.sim.trainer']
    branch, repo = step['args'].get('branch'), step['args'].get('repo')
    if branch:
        return trainer._subject(branch, repo)
    pr = trainer._focus()
    return pr, trainer._rb_branch(pr).bundle_id if pr else env['runbot.bundle']


def _batch_label(batch):
    return f'Batch {batch.id} ({batch.state})' if batch.state in ('skipped', 'preparing') else f'Batch {batch.id}'


def kind_base_batch(step):
    batch = _subject(step)[1].last_batch.base_reference_batch_id
    return [('base_batch', f'Batch {batch.id} (19.0 base batch)', f'/runbot/batch/{batch.id}')] if batch else []


def kind_skipped_batch(step):
    return [('batch', _batch_label(b), f'/runbot/batch/{b.id}') for b in _subject(step)[1].batch_ids.filtered(lambda b: b.state == 'skipped').sorted('id')]


def kind_all_batches(step):
    bundle = _subject(step)[1]
    return [('batch', _batch_label(b), f'/runbot/batch/{b.id}') for b in bundle.batch_ids.sorted('id', reverse=True) if b != bundle.last_batch]


def kind_coverage_build(step):
    slot = _subject(step)[1].last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/coverage')
    return [('build', f'ci/coverage build {slot.build_id.id}', f'/runbot/build/{slot.build_id.id}')] if slot.build_id else []


def kind_slot_builds(step):
    """The other builds of the last batch (ci/security, ci/precommit): where "Details" of their PR check goes."""
    batch = _subject(step)[1].last_batch
    slots = batch.slot_ids.filtered(lambda s: s.build_id and s.trigger_id.ci_context not in ('ci/psxrunbot', False))
    return [('build', f'{s.trigger_id.ci_context} build {s.build_id.id}', f'/runbot/build/{s.build_id.id}') for s in slots.sorted(lambda s: s.trigger_id.ci_context)]


def kind_base_slot_builds(step):
    """The builds of the client's last 19.0 batch (the ci/security one logs "Bundle is a base, skipping")."""
    batch = env['psx.sim.trainer']._base_bundle().last_batch
    slots = batch.slot_ids.filtered(lambda s: s.build_id).sorted(lambda s: s.trigger_id.ci_context or '')
    return [('build', f'{s.trigger_id.ci_context} build {s.build_id.id} (19.0)', f'/runbot/build/{s.build_id.id}') for s in slots]


def kind_project_all(step):
    project = env['runbot.project'].search([('name', '=', env['psx.sim.trainer']._client().name)], limit=1)
    # the project page shows "Sticky only" (base bundles) by default; "All" lists the dev bundles too
    return [('project', f'Project {project.name}, all bundles', f'/runbot/{project.id}?filter_mode=all')] if project else []


def kind_base_last_batch(step):
    batch = env['psx.sim.trainer']._base_bundle().last_batch
    return [('batch', f'Batch {batch.id} (19.0)', f'/runbot/batch/{batch.id}')] if batch else []


def _context_build(step, context):
    slot = _subject(step)[1].last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == context)
    return [('build', f'{context} build {slot.build_id.id}', f'/runbot/build/{slot.build_id.id}')] if slot.build_id else []


def kind_security_build(step):
    return _context_build(step, 'ci/security')


def kind_precommit_build(step):
    return _context_build(step, 'ci/precommit')


def kind_backend_actions(step):
    """Part 3 step 2: the client's 19.0 bundle form with its Action menu open (Request fetch), as a PNG."""
    base = env['psx.sim.trainer']._base_bundle()
    return [('backend_actions', f'Bundle {base.name} (backend), Action menu', f'/odoo/runbot.bundle/{base.id}')] if base else []


def kind_second_trigger(step):
    """Part 7: the ci/psxrunbot trigger of the second client project (its dependencies), as a PNG."""
    trigger = env['runbot.trigger'].search([('project_id.name', '=', sb.SECOND), ('ci_context', '=', 'ci/psxrunbot')], limit=1)
    return [('trigger', f'Trigger {trigger.name} (backend)', f'/odoo/runbot.trigger/{trigger.id}')] if trigger else []


def kind_branch_bundle(step):
    """The runbot bundle of the step's branch, found by name (Part 7 step 5: the PR's repo was transferred, so the
    console's PR-based link no longer finds it)."""
    bundle = env['runbot.bundle'].search([('name', '=', step['args'].get('branch'))], limit=1)
    return [('bundle', f'Bundle {bundle.name}', f'/runbot/bundle/{bundle.id}')] if bundle else []


def kind_second_last_batch(step):
    batch = env['psx.sim.trainer']._base_bundle(sb.SECOND).last_batch
    return [('batch', f'Batch {batch.id} ({sb.SECOND} 19.0)', f'/runbot/batch/{batch.id}')] if batch else []


GALLERY_KINDS = {'base_batch': kind_base_batch, 'skipped_batch': kind_skipped_batch, 'all_batches': kind_all_batches,
                 'coverage_build': kind_coverage_build, 'base_last_batch': kind_base_last_batch,
                 'project_all': kind_project_all, 'slot_builds': kind_slot_builds,
                 'base_slot_builds': kind_base_slot_builds, 'security_build': kind_security_build,
                 'precommit_build': kind_precommit_build, 'backend_actions': kind_backend_actions,
                 'second_trigger': kind_second_trigger, 'second_last_batch': kind_second_last_batch,
                 'branch_bundle': kind_branch_bundle}
NOT_IN_GALLERY = {'rd_errors', 'backend'}  # external links are not pages; the backend home is not a page developers need
MENUS = {'backend_actions': 'actions'}  # backend pages captured with a menu open


def resolve(kinds, step):
    trainer = env['psx.sim.trainer']
    out = []
    for kind in kinds:
        if kind in GALLERY_KINDS:
            out += GALLERY_KINDS[kind](step)
            continue
        if kind in NOT_IN_GALLERY:
            continue
        base_kind, _at, other = kind.partition('@')  # 'pr@19.0-report-comment': a link about another branch
        for link in trainer._links([kind], branch=step['args'].get('branch'), repo=step['args'].get('repo')):
            if link['external']:
                continue
            label = link['label']
            if base_kind in LABELS:
                pr = trainer._subject(other, step['args'].get('repo'))[0] if other else (_subject(step)[0] or trainer._focus())
                label = LABELS[base_kind].format(n=pr.number if pr else '')
            out.append((base_kind, label, link['url']))
    return out


def page_type(url):
    if url.startswith('/odoo'):
        return 'backend'
    if url.endswith('.txt'):
        return 'text'
    return 'frontend'


LOG_LINK = re.compile(r'^https?://[^/]+(/runbot/static/build/([^/]+)/logs/([^/]+\.txt))$')


def set_held(stages, tries=20):
    """Hold or release engine stages (psx.sim._set_held, as the console's Tools do). It pauses the builder host,
    a row the builder writes too: retry on a serialization conflict."""
    for i in range(tries):
        try:
            env.cr.rollback()
            env.invalidate_all()
            env['psx.sim']._set_held(stages)
            env.cr.commit()
            return
        except Exception as e:  # noqa: BLE001  psycopg2 SerializationFailure, retried
            env.cr.rollback()
            if i == tries - 1 or 'serialize' not in str(e):
                raise
            time.sleep(0.5)


# the capture hook -----------------------------------------------------------------------------------------------------
class Gallery:
    def __init__(self, part_key):
        self.part = sb.part(part_key)
        self.spec = SPEC[part_key]
        self.numbers = {s['key']: i + 1 for i, s in enumerate(self.part['steps'])}
        self.steps = []
        self.pages = {}
        self.count = 0
        self.failures = []
        self.stage_pending = None
        self.stage_seen = {}
        self.opened_done = False
        self.current = None
        self.holding = False
        self.batch_before = None
        os.makedirs(RAW, exist_ok=True)
        args = json.dumps({'base': f'http://127.0.0.1:{PORT}', 'out': RAW, 'db': env.cr.dbname, 'login': CAPTURE_LOGIN,
                           'password': CAPTURE_LOGIN, 'org_from': ORG_FROM, 'org_to': ORG_TO, 'channel': CHANNEL})
        # odoo-bin limits the address space of its process (limit_memory_hard); Chrome needs more than that
        self.proc = subprocess.Popen([TOOLS_PYTHON, WORKER, args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                                     stderr=open(os.path.join(RAW, 'worker.log'), 'w'),
                                     preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (resource.RLIM_INFINITY, resource.RLIM_INFINITY)))
        ready = self.proc.stdout.readline()
        if 'ready' not in ready:
            raise RuntimeError(f'gallery capture worker did not start: {ready!r}, see {RAW}/worker.log')

    # worker
    def _ask(self, req):
        self.proc.stdin.write(json.dumps(req) + '\n')
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())

    def _capture(self, group, kind, label, url):
        """Capture one page into a page group (a step, or a stage of a step); a build page brings its step logs."""
        menu = MENUS.get(kind)
        if any(self.pages[p]['url'] == url and self.pages[p].get('menu') == menu for p in group['pages']):
            return
        self.count += 1
        pid = f'p{self.count:03d}'
        req = {'id': pid, 'url': url, 'type': page_type(url)}
        if menu:
            req['menu'] = menu
        res = self._ask(req)
        if not res.get('ok'):
            self.failures.append(f'{group["where"]} {label} {url}: {res.get("error") or res.get("status")}')
            print(f'CHECK FAIL {LABEL} gallery capture {group["where"]} {label} {url} :: {res}', flush=True)
            return
        self.pages[pid] = {'id': pid, 'url': url, 'final_url': res['final_url'], 'type': page_type(url), 'kind': kind, 'label': label,
                           'step': group['step'], 'stage': group.get('stage'), 'title': res.get('title', '')}
        if menu:
            self.pages[pid]['menu'] = menu
            if kind == 'backend_actions' and 'Request fetch' not in res.get('menu_items', []):
                self.failures.append(f'{group["where"]} {label}: "Request fetch" not in the Action menu {res.get("menu_items")}')
                print(f'CHECK FAIL {LABEL} gallery {group["where"]} Action menu without "Request fetch" :: {res.get("menu_items")}', flush=True)
            else:
                print(f'CHECK PASS {LABEL} gallery {group["where"]} Action menu shows "Request fetch"', flush=True)
        group['pages'].append(pid)
        if url.startswith('/runbot/build/'):
            build_id = url.rsplit('/', 1)[-1]
            for href in res.get('links', []):
                m = LOG_LINK.match(href or '')
                if m:
                    self._capture(group, 'log', f'Build {build_id} step log {m.group(3)}', m.group(1))

    def _capture_kinds(self, group, kinds, step):
        env.cr.commit()  # nothing of ours is pending; the web process reads committed data
        env.cr.rollback()
        env.invalidate_all()
        for kind, label, url in resolve(kinds, step):
            self._capture(group, kind, label, url)

    def _step_entry(self, step):
        spec = self.spec['steps'][step['key']]
        entry = {'key': step['key'], 'number': self.numbers[step['key']], 'label': step['label'], 'optional': step['optional'],
                 'scope': step['scope'], 'caption': spec['caption'], 'key_point': spec.get('key_point', ''), 'notes': spec.get('notes', []),
                 'pages': [], 'stages': [], 'step': step['key'], 'where': f'step {self.numbers[step["key"]]}'}
        if spec.get('external'):
            # a step on the live R&D runbot: no page of the simulator, the storyboard's external links stay live
            entry['links'] = [{'label': label, 'url': url} for label, url in sb.RD_ERRORS]
        self.steps.append(entry)
        return entry

    def _entry(self, step):
        return self.steps[-1] if self.steps and self.steps[-1]['key'] == step['key'] else self._step_entry(step)

    def _last_batch(self, step):
        env.cr.rollback()
        env.invalidate_all()
        return _subject(step)[1].last_batch.id

    def _wait_new_batch(self, step):
        """A push reaches runbot through webhook, fetch and batch: wait for the new batch, then for the engine."""
        deadline = time.time() + 90
        while time.time() < deadline and self._last_batch(step) == self.batch_before:
            time.sleep(2)
        env['psx.sim.trainer'].wait(timeout=600)

    def phase(self, name):
        """A capture point of the current step (gallery SPEC 'phases'): 'before' (before the step's button), 'run' (after
        it), 'followup' (after the second button), or a name dryrun.py passes for a show step done in several clicks."""
        step = self.current
        if not step:
            return
        phases = self.spec['steps'][step['key']].get('phases') or {}
        if name not in phases:
            return
        entry = self._entry(step)
        title, caption, kinds = phases[name]
        group = {'key': name, 'label': title, 'caption': caption, 'pages': [], 'step': step['key'], 'stage': name,
                 'where': f'step {entry["number"]} phase {name}'}
        entry['stages'].append(group)
        self._capture_kinds(group, kinds, step)

    # hook API (called by dryrun.py)
    def plays(self, step):
        """An optional step the gallery shows by default (SPEC 'play_optional', from the gallery plan)."""
        return step['key'] in self.spec.get('play_optional', ())

    def before(self, step):
        if self.holding:  # the step before failed while it held the builds
            set_held(set())
            self.holding = False
        self.current = step if step['key'] in self.spec['steps'] else None
        if not self.current:
            return
        spec = self.spec['steps'][step['key']]
        if spec.get('new_batch') or spec.get('new_batch_followup'):
            self.batch_before = self._last_batch(step)
        if spec.get('hold_builds'):
            set_held({'builds'})
            self.holding = True
        self.phase('before')

    def stage_tick(self):
        """Part 2 step 3, before each "Next stage": capture the stage released last once it has happened everywhere
        (psx.sim.trainer._rehold put it back on hold), and the opened PR before the first stage."""
        step = self.current
        if not step or 'stages' not in self.spec['steps'][step['key']]:
            return
        trainer = env['psx.sim.trainer']
        env.cr.rollback()
        env.invalidate_all()
        trainer._rehold()
        env.cr.commit()
        entry = self.steps[-1] if self.steps and self.steps[-1]['key'] == step['key'] else self._step_entry(step)
        if not self.opened_done:
            self.opened_done = True
            self._stage_capture(entry, step, 'opened')
        if self.stage_pending and self.stage_pending not in trainer._released():
            name = self.stage_pending
            self.stage_pending = None
            self.stage_seen[name] = self.stage_seen.get(name, 0) + 1
            self._stage_capture(entry, step, name if self.stage_seen[name] == 1 else f'{name}_{self.stage_seen[name]}')

    def stage_released(self, stage):
        if self.current and 'stages' in self.spec['steps'][self.current['key']]:
            self.stage_pending = stage

    def _stage_capture(self, entry, step, name):
        stages = self.spec['steps'][step['key']]['stages']
        if name not in stages:
            print(f'INFO {LABEL} gallery: stage {name} has no capture', flush=True)
            return
        title, caption, kinds = stages[name]
        group = {'key': name, 'label': title, 'caption': caption, 'pages': [], 'step': step['key'], 'stage': name,
                 'where': f'step {entry["number"]} stage {name}'}
        entry['stages'].append(group)
        self._capture_kinds(group, kinds, step)

    def after(self, step, followup=False):
        if not self.current or self.current['key'] != step['key']:
            return
        spec = self.spec['steps'][step['key']]
        entry = self._entry(step)
        if spec.get('new_batch') and not followup or spec.get('new_batch_followup') and followup:
            self._wait_new_batch(step)
        if 'phases' in spec:
            self.phase('followup' if followup else 'run')
        elif followup:
            pass  # a step without phases shows the state after its button only
        elif 'stages' in spec:
            self.stage_tick()  # the last stage, when the checks turned green in the same "Next stage" call
            missing =[k for k in spec['stages'] if k not in [s['key'] for s in entry['stages']]]
            if missing:
                self.failures.append(f'step {entry["number"]}: stages not captured: {missing}')
                print(f'CHECK FAIL {LABEL} gallery stages of step {entry["number"]} :: missing {missing}', flush=True)
        else:
            self._capture_kinds(entry, spec.get('pages', []), step)
        if spec.get('hold_builds'):
            set_held(set())
            self.holding = False
            env['psx.sim.trainer'].wait(timeout=600)

    def finish(self):
        try:
            self.proc.stdin.write(json.dumps({'cmd': 'quit'}) + '\n')
            self.proc.stdin.flush()
            self.proc.wait(timeout=30)
        except Exception:  # noqa: BLE001
            self.proc.kill()
        part = self.part
        for entry in self.steps:
            phases = self.spec['steps'][entry['key']].get('phases') or {}
            missing = [k for k in phases if k not in [s['key'] for s in entry['stages']]]
            if missing:
                self.failures.append(f'step {entry["number"]}: phases not captured: {missing}')
                print(f'CHECK FAIL {LABEL} gallery phases of step {entry["number"]} :: missing {missing}', flush=True)
            if not entry['pages'] and not any(s['pages'] for s in entry['stages']) and not entry.get('links'):
                self.failures.append(f'step {entry["number"]}: no page captured')
                print(f'CHECK FAIL {LABEL} gallery step {entry["number"]} :: no page captured', flush=True)
        manifest = {
            'part': part['key'], 'number': int(part['key'][4:]), 'title': part['title'], 'article': part['article'],
            'intro': self.spec['intro'], 'captured_at': time.strftime('%Y-%m-%d %H:%M'), 'date': time.strftime('%Y-%m-%d'),
            'optional': OPTIONAL, 'org_from': ORG_FROM, 'org_to': ORG_TO, 'steps': [], 'pages': self.pages,
            'skipped': [{'number': self.numbers[s['key']], 'key': s['key'], 'label': s['label'],
                         'why': 'optional step (run with --optional)' if s['optional'] and not OPTIONAL else 'console only, no page'}
                        for s in part['steps'] if s['key'] not in [e['key'] for e in self.steps]],
            'failures': self.failures,
        }
        for entry in self.steps:
            manifest['steps'].append({k: v for k, v in entry.items() if k not in ('step', 'where')} | {
                'stages': [{k: v for k, v in s.items() if k not in ('step', 'where', 'stage')} for s in entry['stages']]})
        with open(os.path.join(RAW, 'manifest.json'), 'w') as f:
            json.dump(manifest, f, indent=1, sort_keys=True)
        print(f'GALLERY {LABEL} {len(self.pages)} pages, {len(self.steps)} steps, {len(self.failures)} capture failure(s)', flush=True)


if PART not in SPEC:
    print(f'CHECK FAIL {LABEL} gallery: no gallery spec for {PART} yet', flush=True)
else:
    env['psx.sim.trainer'].set_screenshot_mode(True)
    capture_user()
    env.cr.commit()
    GALLERY = Gallery(PART)
    try:
        exec(open(os.path.join(os.path.dirname(WORKER), 'scripts', 'dryrun.py')).read())
    finally:
        GALLERY.finish()
        env.cr.rollback()
        env['psx.sim.trainer'].set_screenshot_mode(False)
        env.cr.commit()
