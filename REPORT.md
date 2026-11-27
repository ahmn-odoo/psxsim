# psxrunbot simulator: report

Addon: `psx_runbot_sim` (this repository), runbot `odoo/runbot` 19.0 @ `1fc0440` (module version 19.0.5.18, same as psxrunbot per the export), Odoo 19.0 @ `b865fb3`, Python 3.12.3, PostgreSQL 17 (local socket), no Docker daemon, no nginx.

Tags: **TESTED** = I ran it and saw the result. **READ** = from reading the code only. `file::method` paths are relative to the runbot repository unless they start with `psx_runbot_sim/`.

Status on 2026-11-26: see GALLERY (MILESTONE 2: PARTS 3 TO 7), EXPORT OF 2026-11-26 (P1), GALLERY (MILESTONE 1) and STORYBOARD V4 UPDATE below (STORYBOARD V3 UPDATE of 2026-11-24 after it). Version 1 status (2026-11-09): stages 1 to 3 done. All scenarios of the brief are TESTED except "Only X out of Y merge base matched" (not reproducible with one repo per project, see 3.). `./psxsim test` (unit tests, Odoo tests, 17 end-to-end checks) passes: TESTED on 2026-11-09.

## GALLERY (MILESTONE 2: PARTS 3 TO 7)

Written 2026-11-26 (afternoon) for Part A of psxrunbot-gallery-and-release-plan.md, on top of GALLERY (MILESTONE 1). Runbot checkout unchanged (`1fc0440`, 5.18), export of 2026-11-26. Every TESTED claim was seen in the simulator or in the built files, never on psxrunbot.

Result in one line: `./psxsim gallery` now builds `var/gallery/part2.html` to `part7.html` and the combined `var/gallery/gallery.html` (2.60 MB, six parts, 221 pages) from the prepared states in 18.5 minutes; every scenario check of the dry run passes during the capture (131 checks, 0 failed), and the name check, the secret scan (gitleaks and regex), the link check and the text style check PASS on all seven files (TESTED, two full runs back to back).

### 0. WHAT WAS DONE FIRST

- `./psxsim prepare` (storyboard.py had changed after the last prepare): PREPARED True for part1 to part7; times part1 77 s, part2 34 s, part3 106 s, part4 304 s, part5 440 s, part6 143 s, part7 143 s. TESTED. No second instance (`psxsimdev`) was running at any time; another Odoo (20.0, port 8070, another database) was running and was left alone.
- Nothing under `psx_runbot_sim/models`, `views`, `data` or `security` was changed: the addon fingerprint and the prepared states are those of this prepare.

### 1. HOW TO BUILD AND REGENERATE (IN THE README, "TRAINING GALLERY")

```
./psxsim gallery                     # every part (part2.html to part7.html) and gallery.html, about 20 minutes
./psxsim gallery part3 part5         # only these parts
./psxsim gallery part4 --combined    # this part, then gallery.html again from the last capture of every part
./psxsim gallery --optional          # also the optional steps
./psxsim gallery --build-only        # assemble and check again from the last capture, without playing the parts
```

Each part starts from its own prepared state, as in milestone 1. The command ends in the prepared state of the first part played (part2 for the default run) with the processes as they were before. A part whose capture does not finish is reported and left out; the other parts are still built. The combined file is built only when every part has a capture. The previous build of each file is kept in `var/gallery/previous/` and compared with the new one.

### 2. METHOD (WHAT IS NEW SINCE MILESTONE 1)

- Same method: the part is played by `tools/scripts/dryrun.py` with the capture hook; the SPEC in `tools/scripts/gallery.py` now has Parts 3 to 7 (captions, key points, page kinds). Captions are written from the step's Show, Say and Key point lines and state answers, never the ASK question.
- Stages for steps with several moments (SPEC `phases`), shown as numbered stage buttons like Part 2 step 3: `before` (captured before the step's button: Part 4 step 6 "Red" before the Rebuild, Part 4 step 10 the Build errors page before "Parse build logs"), `run` (after the button), `followup` (after the second button: Delete the line, Add psae-internal, Request fetch on psae-internal, Re-run the setup tool), and named moments of a show step: Part 6 step 1 after each Configuration button (Light, Disable all, Force, then Default), Part 6 step 2 after Default (the hand-made line still there).
- dryrun.py hooks added, all guarded by `GALLERY` (a dry run is unchanged): `GALLERY.phase(action)` after each button of `config_row` (Part 6 step 1), `GALLERY.phase('default')` after Default in the Q6 check of Part 6 step 2, and `GALLERY.plays(step)` in the step loop (an optional step the gallery shows by default, Part 7 only, see 3).
- New page kinds: the client's 19.0 bundle form with its **Action** menu open (PNG; the capture fails if "Request fetch" is not in the menu), the ci/security and ci/precommit builds of a step's batch, the ci/psxrunbot trigger form of psae-saltmarsh (its dependencies, PNG), the last 19.0 batch of psae-saltmarsh, the bundle of a branch found by name (the transferred repo of Part 7 step 5), and links about another branch (`pr@19.0-report-comment`) now get the simulated-GitHub label.
- Steps that push wait for the new batch before the capture (Part 3 step 4, the setup tool re-run of Part 7 step 4).
- Backend screenshots now show the whole form: the backend scrolls inside its own containers, so the window is made as tall as their content before the screenshot (before this, the bundle form was cut above "Trigger customisation"). Part 2's three backend PNGs are taller for the same reason; nothing else in Part 2 changed.
- A step with no simulator page (Part 4 step 11, the R&D runbot) shows its caption, the storyboard's live links (`storyboard.RD_ERRORS`) and a placeholder page with the yellow bar that says so.
- File format: one shared payload (each stylesheet and font once), one payload per part (decoded when the part is opened), each backend PNG once. A single-part file is the same viewer with one part. The combined file has a part bar; "Previous step" and "Next step" continue into the neighbouring part; the address bar hash names the part (`#part=4&s=...`). The checks and the comparison read the format of milestone 1 too.

### 3. STEPS SHOWN BY DEFAULT

Default as in milestone 1: the steps of the session without the optional ones; `--optional` adds the optional steps. This matches the gallery plan's CONTENT PER PART for Parts 3 to 6 exactly (Part 3: 1 to 5; Part 4: 1, 3 to 6, 10 to 12; Part 5: 1 to 6; Part 6: 1, 2). For Part 7 the plan says "1 (and 3 to 5 if built)": steps 3 to 5 are built, so part7.html shows steps 1, 3, 4 and 5 by default (SPEC `play_optional`); steps 2 and 6 only with `--optional`. Open question 1.

### 4. PER PART: STEPS, PAGES, SIZE (TESTED, SECOND FULL RUN)

Pages count every captured page (frontend pages, backend PNGs, step logs); a page captured twice in a step (before and after) counts twice.

| File | Size | Steps shown | Pages (frontend, PNG, logs) | Links inside, inactive, external |
|---|---|---|---|---|
| part2.html | 0.99 MB | 11 (1, 3, 5, 7 to 14) | 96 (67, 3, 26) | 620, 1063, 0 |
| part3.html | 0.51 MB | 5 (1 to 5) | 20 (18, 1, 1) | 47, 376, 0 |
| part4.html | 0.72 MB | 8 (1, 3, 4, 5, 6, 10, 11, 12) | 45 (28, 2, 15) | 128, 611, 3 |
| part5.html | 0.36 MB | 6 (1 to 6) | 18 (16, 0, 2) | 30, 281, 0 |
| part6.html | 0.94 MB | 2 (1, 2) | 19 (14, 5, 0) | 62, 404, 0 |
| part7.html | 0.73 MB | 4 (1, 3, 4, 5) | 23 (19, 2, 2) | 35, 374, 0 |
| gallery.html | 2.60 MB | the 36 above | 221 | 922, 3109, 3 |

Part 2 grew from 0.92 MB to 0.99 MB only because its backend PNGs are now full height. Capture times (engine at demo speed plus pages): part2 270 s, part3 97 s, part4 124 s, part5 84 s, part6 106 s, part7 220 s.

Part 3 (TESTED):
- 3.1 Merge: PR page, webhook deliveries ("closed", no hook time), the 19.0 bundle (no new batch).
- 3.2 Request fetch: the 19.0 bundle form with the Action menu open (Duplicate, Delete, Generate custom trigger, Mark is base, Mark no build, Mark build, Request fetch), the 19.0 bundle with the new base batch, that batch ("New head of branch"). The fetch itself is the console's Run (the same server action); the PNG shows where a developer finds it.
- 3.3 New batch on `19.0-dispatch-board`: bundle, the new batch (`Using batch [3]`, matched slots in italics), the old base batch 3, the 19.0 bundle.
- 3.4 Rebase and push: PR page, deliveries ("synchronize", 200), bundle, the new batch (`Using batch [8]`, created slots), base batch 8, the new ci/psxrunbot build and its step log.
- 3.5 Release PR: PR page with the 19.0 checks, the 19.0 bundle, its last batch.
- Without a page: none of the steps shown. Optional, not played by default: 3.6, 3.7, 3.8.

Part 4 (TESTED):
- 4.1 `19.0-discount-rules`: PR, ci/psxrunbot build (ko), the failing child and its step logs (ERROR, Traceback, `/data/build/odoo` path).
- 4.3 `19.0-delivery-zones`: PR, the yellow build, the failing child with the WARNING line.
- 4.4 `19.0-loyalty-points`: PR, failing child (`odoo/addons/sale`), the 19.0 bundle and its last batch (red the same way).
- 4.5 Start a batch without the branch commits: bundle, the new batch (`This batch will use base commits instead of bundle commits`), its ci/psxrunbot build (the base build).
- 4.6 Flaky, two stages: "Red" (PR, the failing child) and "After Rebuild" (PR green, the parent, the three children with the old one "replaced by Rebuild" and the rebuild, step logs).
- 4.10 Build errors, two stages: the Build errors page before, then after "Parse build logs" the failing build of `19.0-loyalty-points` with "This error is already known" and the Build errors page.
- 4.11 R&D runbot: no simulator page. Caption, the three live links of the storyboard (R&D error page and the two records) and a placeholder page.
- 4.12 ignored_tests on the bundle, two stages: "Custom line" (bundle form PNG with the line and its config data, PR with the green `ci/psxrunbot (custom)` next to the red plain check, bundle, batch) and "Line deleted" (bundle form without the line, PR, bundle).
- Optional, not played by default: 4.2, 4.7, 4.8, 4.9, 4.13, 4.14.

Part 5 (TESTED):
- 5.1 `19.0-route-report`: PR, the ci/security build with the opening message and the finding lines (PY001, PY010, PY014, PY022, file and line, rule link).
- 5.2 Variants: PR of `19.0-report-cleanup` and its green ci/security build, PR of `19.0-report-comment` and its red ci/security build (one PY014 finding).
- 5.3 `19.0-customer-import`: PR, ci/security build ("Limit reached", no finding).
- 5.4 `19.0-site-visits` on psae-sandgate: PR, the batch (empty Base head and Merge base, `No reference batch found to fill missing commits`), ci/security build (`No mergebase found for`). Captured before the dry run's S29 follow-up check (new batch, new commit), which is not a storyboard step and is not shown.
- 5.5 `19.0-log-confirmations`: PR, ci/precommit build and its step log (failed hooks and diff on `confirmation_trace.py`, git identity `runbot@odoo.com`, allowed by decision 2 of milestone 1).
- 5.6 `19.0-drop-precommit`: PR, ci/precommit build and its step log (`skipping`), bundle.
- Optional, not played by default: 5.7.

Part 6 (TESTED):
- 6.1 Configuration row, four stages: Light (bundle, the new batch on Dummy, PR with "(light)" checks), Disable all (bundle, batch without builds), Force (bundle, batch, the bundle form PNG with the lines the buttons wrote), Default (bundle with the Custom dropdown, bundle form with every line on auto, PR).
- 6.2 Hand-made line, three stages: the line (bundle form PNG, bundle, PR with the "(custom)" check), after Default (the line still there with its config data), after Delete the line (bundle form, bundle, PR).
- Optional, not played by default: 6.3, 6.4, 6.5. 6.4 has a console message only (the what-if result) and would show the odoo repo form.

Part 7 (TESTED):
- 7.1 module x not found, two stages: before (PR, the batch without psae-internal, the failing "Install all" build and its log, the psae-saltmarsh ci/psxrunbot trigger form PNG without psae-internal) and after Add psae-internal (the trigger form with psae-internal in its dependencies, the new batch with the psae-internal commit, the green build, PR).
- 7.3 Dependency fix, two stages: merged, not fetched (the 19.0 bundle and its new batch, still on the old psae-internal commit), then after Request fetch on psae-internal (the new 19.0 batch, the new batch of `19.0-route-codes`, its bundle).
- 7.4 Missing webhook, two stages: PR and webhook deliveries (nothing sent, no check), then after the setup tool re-run (deliveries with "synchronize" delivered, PR with checks, the new bundle and its batch).
- 7.5 Repo transferred: webhook deliveries of `saltmarsh-trading/psae-saltmarsh` (delivered, 200) and the bundle of `19.0-price-lists` with no new batch. runbot's "Remote ... not found" is only in the leader log: no page shows it.
- Optional, not played by default: 7.2, 7.6.

Steps the storyboard shows that the gallery cannot show as written: 4.11 (live site, links only), the "Remote ... not found" line of 7.5 (leader log only), and with `--optional` the cron form of 3.8 (developers may not open scheduled actions; the same on psxrunbot is an INFERENCE from the same rights). Console-only steps without a page: none in Parts 3 to 7 (Part 2's 2.2 and 2.4 as before).

### 5. COMBINED FILE AND SIZE

`var/gallery/gallery.html`: 2.60 MB for all six parts, against 4.25 MB for the six part files together. The two stylesheets and the icon fonts are stored once instead of six times, and each backend PNG once. Each part's payload is decoded only when the part is opened, so the browser does not decode all six at once. No further measure was needed at this size. TESTED (sizes) and READ (decoding on demand, viewer code).

### 6. CHECKS (TESTED, BOTH FULL RUNS)

- Scenario checks during the capture: every CHECK of the dry run passes in each part, 131 in all in the second run (part2 49, part3 18, part4 22, part5 19, part6 10, part7 13, console links included), 0 failed, no STEP error; plus the gallery's own check that the Action menu shows "Request fetch". The first full run had the same result.
- Name check (32 entries, real names read from the export and the internal docs at check time): PASS on part2.html to part7.html and gallery.html, scope as in milestone 1 (every page, step log, label, caption, the viewer, and the visible text of every backend view, the open Action menu included).
- Secret scan: gitleaks 8.21.2 on the decoded content and on each file, plus the regex scan: 0 findings, PASS on all seven files.
- Link check: every in-gallery link points to a page of the same part of the same file, every stylesheet and image a page uses is in the file, no live link but the storyboard's three external links (Part 4 step 11, in the step's caption and placeholder page), no resource or `url()` outside the file: PASS on all seven files.
- Text style check on captions, stage captions, key points, notes, link labels and intros (no em or en dash, no double hyphen as a dash, no emoji, no autorebase, no ASK, no trainer console or Tools, no S15 or S17): PASS on all seven files.
- Run to run: the second full run compared with the first, with the usual masks: part3, part5 and part6 0 pages differ; part4 1 page (a build age "26m" against "45m", now masked: 0); part2 1 page (the known step-3 race of milestone 1, pending against reserved builds); part7 differs by the page added between the runs (the transferred bundle). Backend PNGs are not compared (the avatar colour of the capture user changes from run to run).
- Offline (`var/gallery-tools/verify.py`, extended to walk every part of a file; every request other than file, data, about or blob blocked): Chrome on part3.html to part7.html and gallery.html, Firefox on gallery.html. Every file: 0 requests blocked, no script error, the yellow bar on every page and on every step and stage shown through the UI, every visible in-gallery link of every page clicked lands on its target in the same part (part3 47 clicks, part4 124, part5 30, part6 62, part7 35; gallery.html 842 in Chrome and 842 in Firefox), an inactive link does not navigate. The files checked are byte-identical to the final ones (rebuilt with `--build-only` from the same captures). part2.html was checked through gallery.html (same captures, same viewer).
- Optional steps: `./psxsim gallery part3 part4 part5 part6 part7 --optional` (19 minutes): every scenario check passes (part3 21, part4 35, part5 21, part6 14, part7 18), name check, secret scan, link check and text style PASS; sizes part3 0.52 MB (8 steps, 27 pages), part4 1.15 MB (14 steps, 76 pages), part5 0.36 MB (7 steps, 20 pages), part6 2.20 MB (5 steps, 28 pages, eight tall backend PNGs), part7 0.74 MB (6 steps, 29 pages). One capture failed in that run: Part 3 step 8 opened the cron "Update RD repos (hook repos)", and the capture user, with developer rights, may not read scheduled actions (web log: "You are not allowed to access 'Scheduled Actions' (ir.cron) records"). The cron page is taken out of that step (the caption still names the cron); Part 3 with `--optional` again: 0 failures. The default build was then put back (files and captures) and is what `var/gallery/` holds.

### 7. DIFFERENT FROM PSXRUNBOT ON THE CAPTURED PAGES (NEW ITEMS; PART 2'S LIST IS IN MILESTONE 1)

- Part 3 Action menu: the simulator loads four of the six server actions the export holds on the bundle model (Request fetch, Mark is base, Mark no build, Mark build); the menu also shows runbot's own "Generate custom trigger", Duplicate and Delete. The other two exported bundle actions are not loaded; whether psxrunbot's menu shows them (they may not be bound to the menu) is not known. EXPORT and TESTED.
- Backend forms open in edit mode ("Add a line", trash icons) for the capture user, who has write rights as a runbot admin; the chatter shows only OdooBot's "Bundle created" or "Triggers created" at the time of the seed or the prepare, and "My Company".
- Part 4 step 10: the "This error is already known" line links to the error record in the backend (`/odoo/error/1`): inactive in the gallery. The record numbering starts at 1 in the simulator.
- Part 4 step 11: no page; the live links open the real R&D runbot.
- Part 5: the rule links of the finding lines point to the security wiki on GitHub and the file links to the client repo on GitHub: inactive in the gallery (as every GitHub link but PR links).
- Part 4 step 12: on the bundle form PNG the trigger name of the custom line is cut by the column width ("psae-dune...") because the config data column takes the room.
- Part 7: webhook deliveries say "Webhooks sent to runbot: No webhook" or "Pull requests only (department tool)", simulator wording; step 5's "Remote ... not found" is not on any page.
- Timing as in milestone 1 (seconds, frozen ages).

### 8. FILES

- `psx_runbot_sim/tools/scripts/gallery.py`: SPEC for Parts 3 to 7, phases, `plays`, new page kinds, the wait for a new batch, the Action-menu check.
- `psx_runbot_sim/tools/gallery_capture.py`: backend capture with the Action menu open, full-height backend screenshots.
- `psx_runbot_sim/tools/gallery_build.py`: per-part and shared payloads, `--combined` and `--no-parts`, the viewer's part bar and pages without a simulator page, checks over every part of a file, reading the milestone 1 format.
- `psx_runbot_sim/tools/scripts/dryrun.py`: three guarded hook calls (section 2).
- `psxsim`: `gallery` defaults to every part plus the combined file, `--combined`, keeps going when one part fails, ends in the first part's prepared state.
- README "Training gallery (static HTML)".
- `var/gallery-tools/verify.py` (outside the repository): walks every part of a file.
- Nothing committed.

### 9. SIMULATOR STILL WORKS

- `./psxsim test --unit` after the last change: simulated container unit tests 6/6 OK, Odoo tests 55 with 0 failed and 0 errors, UNIT TESTS PASSED. TESTED.
- `./psxsim dryrun part6 part7` (passes A, B, O; the parts whose dryrun.py hooks changed; the other hook is the step loop, which only differs when GALLERY is set): DRY RUN: ALL CHECKS PASSED, 61 checks, 0 failed; pass times part6 A 78 s, B 51 s, O 96 s; part7 A 74 s, B 45 s, O 260 s, in line with the STORYBOARD V4 UPDATE. TESTED.
- Every default and optional gallery run above also ran the dry run's checks of Parts 2 to 7 with the hooks active.
- Incident during this work, repaired: a shell command of mine that only edited this report text was not quoted, and the shell ran the command names written in backticks. It started a `./psxsim gallery part3 ... part7 --optional` inside the agent sandbox while the unit tests and the dry run were running: it dropped and re-created the working database `psxsim` and cleared the raw captures of Parts 3 to 6, then stopped on an error. The prepared states were not touched (a reset only reads them; the snapshot files and databases still have the times of the prepare). What was done: the background run stopped, the processes stopped, the raw captures put back from the copy taken after the final build (the built files had not been touched: byte-identical), then the unit tests and the dry runs run again from scratch (results above; the first attempt ran 0 Odoo tests and is void). Since then every text edit goes through a file, not the shell.
- The simulator is left in the part2 prepared state with web, leader and builder running (`http://localhost:8099/runbot` answers 200). TESTED.

### 10. DECISIONS (2026-11-26)

1. DECIDED: Part 7 keeps its optional steps 3 to 5 in the default build.
2. DECIDED: Part 6 step 1 caption stays "Default, and no custom trigger line" (no "no module filter").
3. DECIDED: Part 7 step 5 caption ends with "A repo that should still build and stopped: tell the CI/CD SPOC." Changed in `psx_runbot_sim/tools/scripts/gallery.py` and in the Part 7 capture manifest, then `./psxsim gallery part7 --build-only --combined`: all checks PASS, 1 page differs from the previous build (that caption). TESTED. The console and README keep the storyboard's wording (storyboard.py not touched, prepared states stay valid).
4. DECIDED: 2.60 MB is fine; the combined file is stored on Google Drive.
5. DECIDED: the combined file keeps every answer and may be shared during the session, as a fallback if the simulator does not work on a step.

## EXPORT OF 2026-11-26 (P1)

Written 2026-11-26. Export `psxrunbot_config_261126.json` (taken 2026-11-26, last fetch 06:19 UTC), now also `psxrunbot_config.json` (the default of `./psxsim init`); the export of 2026-11-16 is kept as `psxrunbot_config_261116.json`. `.gitignore` now covers `psxrunbot_config*.json` (the new file was not ignored).

Result in one line: P1 is met. The simulator runs on the new export; `./psxsim test` passes (55 Odoo tests, acceptance 73/73), every part prepares, the dry runs of Parts 2 to 7 pass (passes A, B and O), and the gallery is rebuilt on it.

### 1. WHAT THE EXPORT CHANGES (EXPORT, COMPARED WITH 2026-11-16)

- PS-Default (live since 2026-11-20): the "Create JS suite" step and its "Test JS suite" child are gone, `js_tags` is gone, `post_install_tags` is `-at_install` (was `-at_install,-:WebSuite.test_unit_desktop`). The JS suite is not wired in anywhere: it runs inside "Test post install" because that child no longer excludes it. This is exactly what `psx_runbot_sim/models/loader.py::live_ps_default` built from the old export (`./psxsim diff`: no change to PS-Default); on the new export it is a no-op.
- PS-Custom-Only (new in the export, used by one client project in it): the same `ps_dynamic` step as PS-Default, with its own JSON (runbot reads the JSON of the build's config, READ `build_config.py::_run_dynamic`). One child "Test custom modules", created only if the build has default modules: installs them and runs only their tests (`default_modules|make_module_test_tags`, plus extra_tests and ignored_tests). No "Install all", no split_builds, no JS suite. Loaded as a config; not used by the simulated client. The console's line ("one child, the client's own tests only") matches it.
- check_security: identical to 2026-11-16, line for line (EXPORT). Q1: the earlier wrong reading was a misreading of how psxrunbot's git writes diffs (no `a/`/`b/` prefix), not a different code; the `diff.noprefix` fix of v3 stays.
- View "psx: git_config base branches only": remotes without "Fetch branches" (the client repos) now also fetch `maste*r` next to `*.0`. No effect on the simulator or the session: client repos have `main`, not `master` (Ahmad, 2026-11-26). The simulator brief's custom-view line (section 3) still says only `*.0`.
- Unchanged: triggers of the simulated client, the other configs and steps, settings, the other views, automations, crons.

### 2. LOADER CHANGE (TESTED)

The export now holds two client projects (one per ci/psxrunbot config). Before, the loader loaded every exported project and took the first client as the simulated one: it would have picked the PS-Custom-Only client (no ci/precommit trigger) and loaded the other one under its real name, with a remote the simulated GitHub does not have. Now (`loader.py::load_data`): the simulated client is the one with the most triggers (the storyboard shows ci/psxrunbot, ci/security, ci/precommit and ci/coverage), ties keep the export order; the other clients' projects, repos, remotes and triggers are not loaded, their configs are; the summary says how many client projects were left out (no names). Test: `test_sim.py::test_loader_one_client_of_several`. `./psxsim diff` on the new export: only "ADDED config PS-Custom-Only", its step order, and the changed view.

### 3. RUNS (TESTED, 2026-11-26)

- `./psxsim init --force` on the new export: PREPARED True for part1 to part7. Loader summary: projects R&D, psae-internal, psae-dunewave (1 other client project of the export not loaded); configs Coverage, PS-Default, Security, Dummy, Precommit, PS-Custom-Only.
- `./psxsim test`: unit tests of the simulated container pass, 55 Odoo tests (0 failed), acceptance 73/73 in 707 s.
- `./psxsim dryrun` (Parts 2 to 7, passes A, B, O): 427 of 428 checks passed. The failure: Part 4 optional step `p4_hang`, "Skip clock" raised `SerializationFailure` (the builder wrote the same build row at that moment). The console is not affected: Odoo's HTTP layer replays a request that hits a concurrency error (READ `odoo/service/model.py::retrying`). The dry run called the action directly; it now replays the same way (`dryrun.py::click`). Rerun of Part 4 (A, B, O): all 78 checks pass, `p4_hang` ok; pass times 96 s, 61 s, 233 s.
- A first rerun collided with a second simulator instance (database `psxsimdev`, started outside psxsim on the same port 8099 and sharing runbot's `static/repo`): logins failed and a snapshot restore hit a git object the other instance had recreated. Rerun after it was stopped: clean; the runbot repos pass `git fsck`. Two instances on one runbot checkout must not run at once.

### 4. STILL OPEN

- P2: one live ci/security step log with a finding, to compare with the simulated finding lines.
- The simulator brief's custom-view line (`maste*r`) and its PS-Custom-Only lines ("not in the export") are out of date (Ahmad's file, not edited).
- Is ci/precommit on every client project? In this export it is on psae-internal and one of the two clients. If not on every project, the console needs one line saying so.
- A timed dry run with a presenter.

## GALLERY (MILESTONE 1)

Written 2026-11-25 (evening, Ahmad away) for the static HTML training gallery, Part A of psxrunbot-gallery-and-release-plan.md. Runbot checkout unchanged (`1fc0440`, 5.18). Every TESTED claim was seen in the simulator or in the built file, never on psxrunbot.

Result in one line (rebuilt 2026-11-26 on the export of 2026-11-26, after Ahmad's decisions in 0): `./psxsim gallery` builds `var/gallery/part2.html` (0.91 MB, 11 steps, 96 pages, 620 links inside the gallery, 0 external, Part 1's pages at step 14) from the part2 prepared state; every scenario check of the dry run passes during the capture (49), and the name check (32 entries), the secret scan (gitleaks and regex, 0 findings), the link check and the text style check PASS. Compared with the build of 2026-11-25: only the capture user's name, the organisation (kept) and two timing values on the step-3 bundle page differ. Parts 3 to 7 and the combined file are not built.

Documents followed, newest wins: gallery plan Part A as edited 2026-11-25 (outcome and constraints; its "how it is built" taken as a suggestion), storyboard brief version 4, simulator brief version 4 as edited 2026-11-25 (sections 2, 9 and 11), training plan version 19 (NOT TAUGHT), psxrunbot-handoff-v19.md (GALLERY PLAN) and the STORYBOARD V4 UPDATE below. How this differs from Ahmad's task text, which cites storyboard brief v3, plan v18 and one file per part for Parts 1 to 7: Part 1 has no demo since the deck review of 2026-11-25, so there is no part1.html; the Part 1 pages (the finished PR walked term by term) are captured in part2.html at step 14, "The finished PR, page by page". Milestone 1 is therefore part2.html alone, with the regenerate command and the two checks.

### 0. DECISIONS (AHMAD, 2026-11-26) AND WHAT IS STILL OPEN

1. DECIDED: the GitHub organisation `odoo-ps` is kept in the output. `./psxsim gallery` no longer renames it (`--org-alias <name>` still can), and the name check no longer lists it. The "About this gallery" box only mentions the organisation when it is renamed.
2. DECIDED: `runbot@odoo.com`, the git identity in the exported precommit step that the simulated ci/precommit log prints, is allowed. Every other `@odoo.com` address still fails the name check (`tools/gallery_build.py::deny_list`).
3. DECIDED: pages are captured as the run-time user `gallery`, name "Ammar Albakery", with runbot administrator and PS group rights (what psxrunbot developers have, psxrunbot-instance.md), so the navbar never says "Administrator". It exists only in the running database: the command restores the part's prepared state at the end. The trainer's actions in the logs are still those of the dry run.
4. Byte-identical runs. Two runs give the same gallery once commit hashes, times, durations, ages, the simulator's random query counts and the dump size are masked, apart from a race on two step-3 pages (section 2). Byte identity would need fixed commit dates and seeded randomness in the simulator: not done (it changes the simulator and its prepared states).

### 1. HOW TO BUILD AND REGENERATE (FOR THE README; ALREADY IN IT, "TRAINING GALLERY")

```
./psxsim gallery                 # var/gallery/part2.html from the part2 prepared state, about 5 minutes
./psxsim gallery --optional      # also the optional steps (2.6, 2.15)
./psxsim gallery --build-only    # assemble and check again from the last capture, without playing the part
```

Run it with the processes in the same process namespace as any `./psxsim` command (outside a sandbox). It stops the processes, restores the part's prepared state, plays the part, builds and checks the file, compares it with the previous build (`var/gallery/previous/`), and restores the prepared state again. Exit 1 if a scenario check, a capture, the name check, the secret scan or the link check fails. First run installs Playwright into `var/gallery-tools/venv`.

### 2. METHOD AND WHY

- Played, not rebuilt: the capture runs `tools/scripts/dryrun.py` itself (the same steps, the same stock-page engine calls for show steps, the same `trainer.wait()`, the same scenario checks) with a capture hook. New in dryrun.py: `GALLERY = globals().get('GALLERY')` and four calls guarded by it (before a step, after a step once the engine is idle and before the checks, around each "Next stage" of Part 2 step 3, after a follow-up). The S5 talking-point checks that dryrun runs after step 14 are skipped in a gallery run (they change the state and are not storyboard steps). With no hook, `./psxsim dryrun` is unchanged (TESTED, section 6). Why: the gallery then shows exactly the states the dry run checks, and a scenario that stops working fails the gallery too.
- Pages: headless Chrome (Playwright, the installed Google Chrome) logged in as the capture user, screenshot mode on (no chip, no simulator hints on the simulated GitHub pages). Runbot and simulated GitHub pages are saved as the DOM Chrome rendered, minus scripts, templates and stylesheet links; backend views (repo form, trigger list, trigger form) as PNG, because the backend is drawn client side and would not work offline; step logs as text (every `.txt` log linked from a captured build page; shortened with a visible "[log shortened by the gallery: N lines left out]" line only above 1500 lines, none in Part 2). Why HTML and not only screenshots: developers can click through, read and search the pages, and the file stays small.
- When: after each step once the engine is idle; for step 3 after each stage of step mode (PR opened, webhook, fetch, batch, checks pending, builds, checks green), detected when `PsxSimTrainer._rehold` puts the released stage back on hold. Step 10 holds the builds stage while it runs (the console's own hold, it only delays) so its pages show the moment the step stops at ("Skipping batch", last batch not run yet); the hold is released and the engine settles before the checks and step 11.
- Which pages: per step, a spec in `tools/scripts/gallery.py` (SPEC): link kinds of `PsxSimTrainer._links` (the console's links, so the gallery follows the console) plus gallery kinds: the base batch named by "Using batch [N]", the skipped batch, every batch of the bundle, the other builds of the batch (where "Details" of ci/security and ci/precommit lead), the project page in its "All" view. External links (R&D error pages) are links, not pages.
- One file: a small viewer (steps on the left, caption, stage buttons, page tabs, the page below in an iframe built from the stored DOM), the pages, the stylesheets once each and the two icon fonts once, as gzip plus base64, opened with the browser's DecompressionStream. Backend PNGs are stored next to it. No server, no network: TESTED in Chrome and in Firefox (section 4).
- Links: a link to a captured page opens the copy captured at the same step (same stage first), else the nearest earlier step, else the nearest later one; the yellow bar on every page says after which step (and stage) it was captured. GitHub PR links go to the captured simulated PR page. Every other link is inactive: greyed, dotted underline, "Not in the gallery" on hover, no navigation. Forms do not submit and their buttons are greyed. Only `storyboard.RD_ERRORS` links stay live (none in Part 2). Bootstrap dropdowns (bundle Actions) open with a few lines of script.
- Every page carries the bar "Simulator snapshot, 2026-11-25. Not psxrunbot." with the capture step and the page name; the gallery header carries it too.
- What is changed in captured content, all mechanical and the same everywhere: the organisation rename (decision 1), links rewritten as above, scripts, templates, inline event handlers and hidden form inputs (CSRF tokens) removed, small images inlined, background images in the stylesheets replaced by `none`, font formats other than woff2 dropped. Nothing is hand-written: captions are the only text written for the gallery, from the step's Show and Say lines of the storyboard, stating answers, never the ASK question.
- Deterministic: TESTED twice with `tools/gallery_build.py compare` (`./psxsim gallery` prints the comparison with the previous build). Runs 4 and 5, back to back: 96 and 96 pages, same ids, steps, labels and links, 0 pages differ once commit hashes, times and dates, durations, ages, CSRF tokens, the simulated container's random query counts and the dump size are masked. The last two default runs (with a `--optional` run between them): 2 pages differ, both bundle pages of step 3 stages: the age of a batch created that second ("in 0 seconds" against "0 seconds ago") and, at the "Batch" stage, whether the leader had already assigned the pending builds to the builder host ("3" pending against "0 (3)" reserved). Real states, captured a moment apart; not masked.
- Files: new `psx_runbot_sim/tools/scripts/gallery.py` (capture hook, SPEC and captions), `psx_runbot_sim/tools/gallery_capture.py` (Playwright worker, runs in its own venv; started from the Odoo shell with the address-space limit of odoo-bin lifted, Chrome needs more than 2.5 GB of address space), `psx_runbot_sim/tools/gallery_build.py` (assembler, checks, compare; standard library only), `psxsim` (command `gallery`), `psx_runbot_sim/tools/scripts/dryrun.py` (hook calls), README section "Training gallery (static HTML)". Nothing under models, views, data or security: the addon fingerprint and the prepared states are unchanged. Nothing committed.

### 3. PART 2: STEPS, PAGES, SIZE

`var/gallery/part2.html`: 922 200 bytes (0.92 MB), 96 pages (82 distinct page bodies, identical captures stored once), 3 PNGs, 620 links inside the gallery, 1063 inactive, 0 external. With `--optional`: 13 steps, 106 pages, 0.94 MB. Capture 272 s for the part (engine at demo speed plus pages), about 5 minutes for the whole command. TESTED.

| Step | In the gallery | Pages (TESTED) |
|---|---|---|
| 2.1 Push a branch without a PR | yes | webhook deliveries (push "not sent"), project page (default "Sticky only" view), project page "All" view (no bundle for the branch) |
| 2.2 Turn step mode on | no | console only, no page |
| 2.3 Open the PR | yes, 7 stages | PR opened: PR page (no checks), deliveries (queued). Webhook: deliveries (delivered, 200). Fetch: bundle with its batch "preparing", batch page. Batch: batch page (log, slots), bundle. Checks pending: PR page. Builds: ci/psxrunbot build, children "Test at install" and "Post install: ->", their step logs, batch. Checks green: PR page, commit statuses, bundle, batch, ci/security and ci/precommit builds |
| 2.4 Turn step mode off | no | console only |
| 2.5 Read the batch | yes | batch, the 19.0 base batch named by "Using batch [3]", the 19.0 bundle |
| 2.6 Start ci/coverage | with `--optional` only | batch, coverage build and its step log |
| 2.7 Inside ci/psxrunbot | yes | ci/psxrunbot build, both children, step logs (`WebSuite.test_unit_desktop` in the post-install log), PR page |
| 2.8 Draft PR | yes | PR page ("(light)" checks), bundle, batch, the light build ("Draft PR: nothing to run") |
| 2.9 Ready for review | yes | PR page (plain checks next to the "(light)" ones), bundle, batch |
| 2.10 Rapid pushes | yes | bundle (first batch green, skipped batch grey, last batch pending), the skipped batch ("during throttle phase", "Skipping batch"), the last batch |
| 2.11 The red child | yes | PR page (red ci/psxrunbot), commit statuses, ci/psxrunbot build (ko), the red "Post install" child with its error lines and step logs, ci/security and ci/precommit builds |
| 2.12 Empty commit | yes | PR page (red reused), bundle, batch with the trigger names in italics |
| 2.13 Rebuild the red child | yes | ci/psxrunbot build (old child struck through with the broken chain, rebuild green), the three children and their step logs, batch, PR page (green) |
| 2.14 The finished PR (Part 1 pages) | yes | project ("Sticky only" and "All"), repo form (PNG), PR page, bundle, the three older batches, trigger list (PNG), trigger form (PNG), ci/psxrunbot build, the three children and their logs (the struck-through child's log keeps its error lines), ci/security and ci/precommit builds, commit statuses |
| 2.15 The 19.0 bundle | with `--optional` only | 19.0 bundle, its last batch, its builds (ci/security: "Bundle is a base, skipping") |

Missing and why: 2.2 and 2.4 switch the console's step mode and have no page (listed in "About this gallery"); 2.6 and 2.15 are optional, played only with `--optional`. Nothing of Part 2 fails to run in the simulator.

Captions follow the console text as corrected in the STORYBOARD V4 UPDATE (section 5 item 1): step 12 says the matched slots show the trigger name in italics; no caption mentions an "Existing build matched" icon, which the page does not have.

### 4. CHECKS

- Scenario checks: the dry run's checks run during the capture: every CHECK of Part 2 passes in the last three gallery runs (S1 staged, S2, S3, S4, Q7, step 11, S5, step 13, Q9), every console link answers 200. TESTED. An earlier run hit a serialization conflict when releasing the builds hold (the builder writes the same host row): the hold is now retried, and released at the next step if a step fails.
- Name check (`gallery_build.py::deny_list`, 33 entries): the organisation, psxrunbot and psrunbot host names, any `@odoo.com` address, identity file names, "install_module_pattern", "branch protection", "runbot administrator" and the word "Administrator", plus every real name read at check time from the export (project, repo, host and organisation names, every `psae-` name) and every `psae-` name in project-docs/claude/*.md and the repo's .md files, minus the invented ones of the naming table and psae-internal and psae-security. Real names are not written in the code or in the output: a hit on one is printed masked. Scope: the decoded payload (every page, every step log, labels, captions), the viewer outside the payload, and the visible text of each backend view (the proxy for its PNG). Result on part2.html: FAIL, only `runbot@odoo.com`, in the ci/precommit step logs (three pages, decision 2). TESTED negative: with the organisation kept it fails on every page with a remote; a real client name, a psrunbot host and a token pasted into the file are each reported.
- Secret scan: gitleaks 8.21.2 (`gitleaks dir`, redacted) on the decoded content and on the file itself, plus a documented regex scan (GitHub, AWS and Slack tokens, private keys, passwords in URIs, assigned secrets). Result: 0 findings, PASS. TESTED negative: a GitHub-token-shaped string pasted into the file is reported by gitleaks (rule github-pat) on both sources and by the regex scan. The CSRF tokens of the simulated GitHub forms were in the first builds: they are removed now (not found by either scanner, found by the run comparison).
- Link check: every in-gallery link points to a page of the file, no live link but the storyboard's external ones, no resource or `url()` outside the file. PASS.
- Text check on captions and the intro (no em or en dash, no double hyphen as a dash, no emoji, no autorebase, no ASK, no trainer console or Tools, no S15 or S17): PASS. Headers of the viewer are uppercase.
- Offline: the file opened from disk in headless Chrome and in Playwright's Firefox, every request other than file, data, about or blob blocked: 0 requests blocked, no script error, every page shows the bar, every visible in-gallery link of every page clicked (544 clicks) lands on its target. TESTED in both browsers on the final file, with `var/gallery-tools/verify.py` (a test script, kept outside the repository: `var/gallery-tools/venv/bin/python var/gallery-tools/verify.py var/gallery/part2.html OUTDIR [firefox]`, Firefox needs `PLAYWRIGHT_BROWSERS_PATH=var/gallery-tools/browsers`).

### 5. DIFFERENT FROM PSXRUNBOT ON THE CAPTURED PAGES

- Timing: build times and runtimes in seconds ("Build time: 5s", "runtime 0s" on the PR checks), the batch "preparing" for seconds (process delay 10 s at demo speed, 60 s on psxrunbot), checks pending after 3 s instead of about 2 minutes. Ages ("19 seconds ago", "3 minutes ago", "30 hours ago" for the seed's base batch) are frozen at capture time. T6 (realistic durations) is still not done in the simulator.
- Step log times are the machine's local time (UTC+4 here), the build pages show UTC: a line logged at 17:34 on the page reads 21:34 in the step log. On psxrunbot both are probably UTC (INFERENCE).
- Host names: step logs show `http://localhost:8099/...` (the restore step downloads the parent's dump from it). On psxrunbot, the builder host names.
- Logs are generated by the simulated container (12 modules, random query counts and timings), not real psxrunbot logs.
- The simulated GitHub PR page is not GitHub: one card of checks with "Details", the commit list, a "Developer actions" box and the webhook deliveries of the PR. "Webhook deliveries" is a simulator page (on GitHub it is in the repo settings).
- Matched slots: trigger name in italics, no "Existing build matched" icon (stock 5.18, STORYBOARD V4 UPDATE section 5 item 1). The gallery plan rows for Parts 2 and 3 and article 02 (placeholder "batch page with a build linked as Existing build matched") name the icon: they should say italics.
- Project page: opens in "Sticky only" (base bundles only); a dev bundle shows only in the "All" view. The console's project link (step 1, step 14) opens the default view, where "no bundle for that branch" is true for every dev branch. The gallery adds the "All" view. Worth a word in the step 1 notes (reported, not changed).
- The bundle Actions dropdown lists the stock "Start a batch with simulated autorebase" (runbot 5.18). It is a stock menu item, not a step, and is shown as on psxrunbot.
- Backend: "My Company", the chatter's OdooBot "Repo created" and "Triggers created" one day before the run (the seed), the Discuss icon with 2 unread.
- The organisation shows as `ps-demo-org` (decision 1); the PR author and the navbar show invented developers.

### 6. SIMULATOR STILL WORKS

- `./psxsim test --unit` after the changes: simulated container unit tests passed, Odoo tests 54 with 0 failed and 0 errors, UNIT TESTS PASSED. TESTED.
- `./psxsim dryrun part2` (passes A, B, O) after the changes: DRY RUN: ALL CHECKS PASSED (160 checks passed, 0 failed; pass times A 257 s, B 251 s, O 269 s, in line with the STORYBOARD V4 UPDATE). TESTED.
- `./psxsim gallery --optional`: 13 steps, 106 pages, every scenario check of pass O passes, same check results as the default (name check fails on `runbot@odoo.com` only). TESTED.
- After each `./psxsim gallery` the simulator is back in the part2 prepared state (processes as before the command).

### 7. INSTALLED (OUTSIDE THE SIMULATOR'S VENV)

- Playwright 1.65.2 (pip, PyPI) in `var/gallery-tools/venv`; it drives the installed Google Chrome. `./psxsim gallery` installs it if missing.
- gitleaks 8.21.2, linux x64 release binary from GitHub releases, SHA-256 checked against the release checksums, in `var/gallery-tools/bin/gitleaks`. Downloaded once by the agent; the simulator contacts nothing.
- Playwright's Firefox build in `var/gallery-tools/browsers`, only for the Firefox check of section 4; not needed to build.
- `var/` is git-ignored: nothing of this is in the repository.

### 8. NEXT MILESTONE (NOT STARTED)

Parts 3 to 7: one SPEC entry per part in `tools/scripts/gallery.py` (captions and page kinds), and `GALLERY_PARTS` in `psxsim`; the hook already handles follow-up buttons. Part 3 needs the backend Action menu of the 19.0 bundle as a PNG with the menu open (Request fetch), Part 4 the bundle form with a Trigger customisation line, Part 6 the bundle form after each Configuration button. Then the combined file (one viewer over the six parts). ESTIMATE: about one day.

## STORYBOARD V4 UPDATE (DECK OF 2026-11-25)

Written 2026-11-25 against psxrunbot-storyboard-brief.md version 4, psxrunbot-simulator-brief.md version 4 (edited 2026-11-25), psxrunbot-gallery-and-release-plan.md (edited 2026-11-25) and psxrunbot-handoff-v19.md. Runbot checkout unchanged: `odoo/runbot` 19.0 @ `1fc0440` (5.18). Every TESTED claim was seen in the simulator, not on psxrunbot. Engine claims (runbot code) and instance claims (psxrunbot configuration) are kept apart; the simulator still runs the export of 2026-11-16 (EXPORT).

Result in one line: milestone 1 of brief v4 section 8 is done (G1 to G7, Parts 2 to 4, the rebase-and-push action, Q5 and Q6 TESTED). Ahmad asked on 2026-11-25 evening to make the simulator ready for the session, so Parts 5 to 7 were also played again on the v4 code (they had no v4 change except the Part 6 rings and the minutes): every dry-run check passes in passes A, B and O for Parts 2 to 7. P1 (a fresh export) is still not met, so the second milestone's Q1 work stays as done in v3 (see 6).

### 1. WHAT CHANGED IN THE TOOL

- Parts and minutes (G1). `psx_runbot_sim/models/storyboard.py`: `MINUTES` (2, 6, 29, 8, 22, 8, 8.5, 9), `DEMO_MINUTES` (Part 2 16, Part 3 5, Part 4 11, Part 5 4, Part 6 3, Part 7 6) and `CLOSING_MINUTES` (8), in one place. A part has a new `demo` flag.
- Part 0: three bullets (the rule; three exceptions, covered at the end; the article is for later).
- Part 1 "What is psxrunbot": no steps, `demo` False. The console shows it with a "no demo" badge and no "Start of part" button. `prepare_parts.py::prepare_part1` still builds the state (one green `19.0-route-codes`), `./psxsim goto part1` works; `./psxsim dryrun` now defaults to part2..part7. Old keys `p1_terms`, `p1_walk`, `p1_results` are gone.
- Part 2, 15 steps in the order of brief v4: new step 11 `p2_red_child` (show step, ASK "Test post install is red. What does the PR show, and what do you open?"); step 10 `p2_rapid` now stops at "Skipping batch"; step 5 points forward to Part 3; step 13 ends on "do not kick the runbot, use Rebuild"; new step 14 `p2_finished` "The finished PR, page by page" (the old Part 1 walk and its eight term links, on the state step 13 leaves, no load, no ASK); step 15 `p2_base` optional. Optional steps: 6, 15.
- Part 3: step 3 `p3_new_batch` gets the ASK "19.0 has a new batch. Does my new batch use it?"; step 4 is `p3_rebase_push` (button, no scope badge); `p3_autorebase` is gone from the storyboard. Step 8 says "step 3 showed why" and points to Part 4 step 14; no autorebase text anywhere in the console (a test checks it).
- Part 4: the failure catalog walk is gone ("point to it, do not walk it"); the hang step no longer cites the removed "Trigger variables" slide.
- Part 6: "ring" wording (intro, steps 1 to 3, step label "Where each ring lives"); step 5 key point now reads "read the plain checks: (light) and (custom) do not count" as on the closing slide.
- Scope badge (G2, optional item done): teal MY BUNDLE, orange MY CLIENT PROJECT, coral SHARED (`psx_runbot_sim/static/src/js/trainer.js`). The part header shows minutes and demo minutes; the article line says it is a pointer for later (G3).
- Rebase and push (brief section 6). No trainer action did it before: the only rebase was `psx_runbot_sim/models/scenario.py::PsxSimScenario.rewrite(branch, 'rebase')` (`git rebase --force-rebase origin/19.0`, force push, `synchronize`), called only by the dry run's build-reuse checks. New `psx_runbot_sim/models/trainer.py::PsxSimTrainer.do_rebase_push(branch, repo)`: calls that same `rewrite` with the PR's base branch and the PR's author as committer. The build-reuse check "a rebase onto the same 19.0 commit gives matched slots" now calls `do_rebase_push` (`dryrun.py`, after Part 2 step 14), and Part 3 step 4 is the "rebase onto a newer 19.0 does not match" check: one code path for the console step and both tests. Deterministic: same commit messages and author, committer `omar-dw` (naming table); hashes change on each run, as for every simulated commit.
- Tools: "Rebase and push (PR in focus)" and "Simulated autorebase (PR in focus)" (`do_autorebase`, a wrapper of `do_force_bundle(auto_rebase=True)`), for config experiments. Autorebase has no console step and no console text.
- New link kind `children` (`PsxSimTrainer._links`): the child builds of the ci/psxrunbot build of the step's last batch, the one replaced by a Rebuild labelled "(replaced by Rebuild)", its rebuild "(rebuild)".
- Console text corrected to what the stock pages show (section 5, item 1): a matched slot is a trigger name in italics, not a link icon (Part 2 steps 12 and 14, Part 3 steps 3 and 4).
- Tests: `test_training.py` (minutes, demo flags, step order of Parts 2 and 3, optional steps of Parts 2 to 4, the two new ASK lines, no autorebase in console text, no "column" in Part 6, `do_rebase_push` goes through `rewrite` with mode rebase, `storyboard_state` of Part 1). `acceptance.py`: new S18 block (Q5) on the acceptance PR. `dryrun.py`: checks for steps 11 and 14 (Q9), the matched and created slots as the batch page renders them, Q5 on Part 3 steps 3 and 4.
- README: console section, prepared states, naming table (the Part 2 flaky push, the Part 3 rebase and push), scripted use, storyboard section regenerated with `./psxsim storyboard`.

### 2. ANSWERS (Q3, Q4, Q5, Q6, Q9)

Q5, TESTED in `./psxsim dryrun` Part 3, passes A, B and O, and in `acceptance.py`. The simulator agrees with the brief; no step was changed for it. Batch log lines seen (pass A; pass O is the same with the same ids):
- Step 2, Request fetch on the client 19.0 bundle: new base batch 8, "New head of branch" (the old base batch is 3).
- Step 3, "Start a new batch" on `19.0-dispatch-board`: `Batch forced by OdooBot | Using batch [3](/runbot/batch/3) to define missing commits | Batch done`. Slots matched, no new build; on the batch page the three slots with a build carry `slot_link_matched` (names in italics).
- Step 4, rebase and push: `Using batch [8](/runbot/batch/8) to define missing commits | Batch done`. Link types created on all four slots, 5 new builds (3 parents and 2 children), none reused; the merge base of the client commit is the 19.0 head on GitHub.
- Pass B (the part again, no reset): step 3 `Using batch [8]` (the base batch of pass A, where the branch now starts), step 4 `Using batch [12]` (the newest), 5 new builds.
- Engine, READ: `models/batch.py::Batch._prepare` takes the newest base batch that holds the branch's merge base commits; only a moved merge base (a rebase) changes it.

Q6, TESTED (Part 4 step 12 and Part 6 step 2, passes A, B and O): the Default button (`/runbot/bundle/<id>/triggers/auto_all`, as admin) keeps the hand-made line and its config data; after Default the bundle has three lines, all start mode auto. READ: `controllers/frontend.py::Runbot.configure_bundle_triggers` calls `models/bundle.py::Bundle._configure_custom_trigger_start_mode`, which creates and updates lines and deletes none. The slide card and the notes are right.

Q9, TESTED (Part 2 step 14, passes A, B and O, and the pages saved and read once). What the pages show on the state step 13 leaves:
- Bundle page: four batch tiles, newest first: the empty commit (green, matched), the flaky push (green: it was red, Rebuild changed the result of its build), the two quick pushes (skipped: grey tile, red ci/psxrunbot slot because its build was killed), the first push (green). The red result of step 11 is no longer visible on the bundle page.
- Batch page (last batch, the empty commit): commit list (client "found in branch", 5 ahead; odoo, enterprise, psae-internal "from base"), log `Using batch [3] to define missing commits`, `Batch done`, the slot names in italics (matched).
- ci/psxrunbot build page: the breadcrumb lists both batches that use the build (the flaky push and the empty commit), and the build shows the commit that created it, the flaky push `[IMP] dunewave_sale: schedule next delivery slot`, not the empty commit. Children: "Test at install" (green), "Post install: ->" red, struck through, with a broken-chain icon titled "Build result ignored for parent" (`orphan_result`), and "Post install: ->" green (build type rebuild). Both post-install children have the same name.
- Step log: the console's "Failing build" link is empty after the Rebuild (nothing red counts any more). The `children` links name the old child "(replaced by Rebuild)": its `test_post_install.txt` still has the error lines, so step 14 opens that one for "errors are read here". The rebuilt child's log has only passing tests.
- Commit statuses page (the empty commit): ci/psxrunbot error, then pending, then success, all for the same build.
- Say lines added to step 14 (the trainer must say them, because this PR went through the whole demo): four batches and what each is; the flaky push's batch is green now because Rebuild changed its build; the build page lists both batches and shows the commit that created the build; two "Post install" children, the struck-through one no longer counts and still has its errors; the status history on one commit.

Q3, unchanged since v3 (READ and TESTED on 2026-11-24): the "Custom" dropdown is stock since runbot `6fa50922`, shown once the bundle has custom lines; the dry run checks it again in Part 4 step 12 and Part 6 step 1 (TESTED 2026-11-25). Q4, unchanged since v3: `psxsim::env` puts the venv first on PATH; no web restart failure was seen in today's runs.

### 3. SCENARIO MATRIX (PARTS 2 TO 4, V4 STEP NUMBERS)

TESTED = checked by `./psxsim dryrun` on 2026-11-25 in passes A, B (twice in a row) and O; "O only" = optional step. Every console link of every step answered HTTP 200 as admin in every pass. New or changed rows are marked NEW or CHANGED; the others keep the v3 checks.

| Step | Scenario | Checked | Result |
|---|---|---|---|
| 2.1 Push without a PR | S2 | no runbot branch, no bundle, no webhook | TESTED |
| 2.2 to 2.4 Step mode, open the PR | S1 | staged: hooktime, bundle with base 19.0, "New head of branch", "Using batch [N]", one slot per trigger, no coverage build, children, JS suite in post install, checks green | TESTED |
| 2.5 Read the batch | S1 | links | TESTED |
| 2.6 Start ci/coverage (optional) | S1 | the stock "Create build" route code starts it | TESTED, O only |
| 2.7 Inside ci/psxrunbot | S1 | children, no "Test JS suite", `WebSuite.test_unit_desktop` in the post-install step log | TESTED |
| 2.8, 2.9 Draft, ready | S3 | "(light)" green, no plain context, Dummy log; ready: no fetch, plain contexts green | TESTED |
| 2.10 Rapid pushes (CHANGED: stops at "Skipping batch") | S4, Q7 | one batch "during throttle phase", skipped once the late push is prepared; the late push's batch ends red | TESTED |
| 2.11 The red child (NEW) | S4, S7 | ci/psxrunbot error on the PR, parent ko, red "Test post install" child with ERROR lines; the "Failing build" link opens exactly that child | TESTED |
| 2.12 Empty commit | S5 | slots matched, no new build, red reused; batch page: 3 matched slots, 1 created (manual coverage without a build) | TESTED |
| 2.13 Rebuild the red child | S5, S24 | only that child reruns and passes; parent and check green; same parent, build type rebuild, old child orphan | TESTED |
| 2.14 The finished PR (NEW) | S1, Q9 | S1 finished state; four batches (done, skipped, done, done); build page lists both batches; old child struck through with "Build result ignored for parent" and its error lines; last batch matched; eight term links plus children links | TESTED |
| 2.14 talking points (moved after the walk) | S5 | "Start a new batch", a reworded commit, `do_rebase_push` onto the same 19.0 commit: matched slots, no new build | TESTED |
| 2.15 The 19.0 bundle (optional) | | ci/security skips base bundles | TESTED, O only |
| 3.1 Merge | S18 | PR branch not alive, old 19.0 head on runbot, no base batch (pass B: fetched by the open release PR's "synchronize", as in v3) | TESTED |
| 3.2 Request fetch | S18 | new base batch "New head of branch", client repo only | TESTED (A, O); B see 3.1 |
| 3.3 New batch on the dev bundle (CHANGED: ASK) | S18, S22, Q5 | old base batch, matched, page shows matched slots | TESTED |
| 3.4 Rebase and push (NEW) | S18, Q5 | "synchronize"; "Using batch [N]" = the base batch of step 2; all slots created; no earlier build reused; merge base = 19.0 head | TESTED |
| 3.5 Release PR | S20 | Dummy bundle, no batch of its own | TESTED |
| 3.6 to 3.8 (optional) | S18 | next PR event fetches 19.0; links | TESTED, O only |
| 4.1 to 4.14 | S7, S8, S13, S9, S12, S14, S31, Q6 | as in v3 (steps unchanged, text only) | TESTED (optional ones O only); 4.11 external, not opened |

TESTED talking points of brief v4 section 1: "Start a new batch" after S5 gives matched slots and no new build; a reworded commit and a rebase onto the same 19.0 commit give matched slots; a rebase onto a newer 19.0 does not (Part 3 step 4); Rebuild on the red child reruns only that child and the parent takes the new result; Default keeps a hand-made line (Q6); after Request fetch a plain new batch keeps the old base batch, and rebase and push takes the new one and starts new builds (Q5). All TESTED.

Parts 5 to 7 (played again on the v4 code, steps unchanged except the Part 6 text): every check of the v3 matrix passes again in A, B and O (Part 5 and 7: 85 checks; Part 6: part of the 247 checks of the Parts 2, 3, 6 run).

### 4. DRY-RUN TIMES PER PART

Engine time at demo speed (step 6 s, process delay 10 s, status delay 3 s), from the click until the engine is idle, plus about 4 s per step to open its links. It does not include talk, slides or ASK answers. Runs of 2026-11-25: Parts 2, 3, 6 from the last run with the page checks; Part 4 from the run before (same Part 4 code); Parts 5 and 7 from their own run.

| Part | Min (demo min) | Without optional steps (A) | With optional steps (O) | Again right after A (B) |
|---|---|---|---|---|
| 2 The PR flow | 29 (16) | 268 s | 273 s | 256 s |
| 3 The base branch | 8 (5) | 80 s | 124 s | 92 s |
| 4 Making it green | 22 (11) | 92 s | 232 s | 61 s |
| 5 Security and precommit | 8 (4) | 69 s | 69 s | 25 s |
| 6 Access on a shared instance | 8.5 (3) | 82 s | 94 s | 49 s |
| 7 Pain points and under the hood | 9 (6) | 73 s | 259 s | 46 s |
| Parts 2 to 7 | 84.5 (45) | 664 s (11 min 4 s) | 1051 s (17 min 31 s) | 529 s |

Readings:
- Part 2 step 14 is a show step (4 s like the others). Its 43 s in the table are the S5 talking-point checks the dry run runs after it, which the trainer does not do: Part 2 in the session is about 229 s of engine time (3 min 49 s) against 16 demo minutes.
- Part 3 step 4 (rebase and push) takes 40 to 48 s: the push, the fetch, the process delay and five builds. Part 3 without optional steps is about 1.3 minutes against 5 demo minutes.
- Part 7 with every optional step is 4.3 minutes of engine time against 6 demo minutes: the trainer can run all of them only if the talk is short.
- Engine time stays well below the demo minutes in every part. A dry run with a presenter is still needed.

### 5. WHAT THE PLAN, THE NOTES OR THE GALLERY PLAN SHOULD KNOW

1. There is no "Existing build matched" link icon on the stock pages. READ: `templates/utils.xml::runbot.slot_button` at `1fc0440` (5.18, the version psxrunbot runs) has the link-type icon commented out; a matched slot only gets the class `slot_link_matched`, which `static/src/css/runbot.css` shows as the trigger name in italics in the link colour. "Existing build matched" is only the label of `runbot.batch.slot.link_type` in the backend. TESTED: matched and created slots counted on the batch pages of Part 2 step 12 and Part 3 steps 3 and 4. The console now says "trigger names in italics". Brief v4 (Part 2 step 12, Part 3 step 4), the notes and the gallery plan (Parts 2 and 3 captions) should say the same. Not checked on 5.20 (`8081a06` is not in the local clone).
2. After Part 2 step 13 the red result is gone from the bundle page (Q9): the flaky push's tile turns green with its build. Step 14 shows "red" only on the struck-through child and in the status history. If the notes say the walk shows the red batch, they should change.
3. The ci/psxrunbot build page of the walk shows the flaky push's commit, not the PR head (the empty commit): a reused build keeps the commit it was created for. Worth one sentence in the notes (the say text has it).
4. Part 3 run twice in a row with the release PR of the first run still open: the merge is fetched by itself (v3 finding, still true). Rebase and push works the same in both runs.
5. P1 not met: no export newer than 2026-11-16 on this machine. G4 (PS-Default without "Test JS suite") is still done from psxrunbot-instance.md (LIVE notes), PS-Custom-Only is still not in the simulator.

### 6. STILL OPEN

- P1 and P2 (a fresh export with PS-Default as live and PS-Custom-Only; one live ci/security step log). Brief v4 milestone 2 (Q1 from the fresh export) waits for P1; the v3 Q1 fix (`diff.noprefix`) stays in place and Part 5 passes on it.
- A timed dry run with a presenter (talk, slides, ASK answers).
- The gallery (gallery plan Part A): not built in this pass.

### 7. HOW IT WAS RUN

- `./psxsim prepare`: PREPARED True for part1 to part7 (2026-11-25, run twice; the last run after the last code change). Prepare times of the first run: part1 75 s, part2 34 s, part3 107 s, part4 301 s, part5 450 s, part6 143 s, part7 143 s.
- `./psxsim test` (2026-11-25, after the last code change): simulated container unit tests 6/6, Odoo tests 54 with 0 failed and 0 errors, end-to-end acceptance 73/73 in 706 s (including the new S18 rebase-and-push checks for Q5). ALL TESTS PASSED. A run before it had one failure, in the test itself: it still expected an ASK on a step covering S1, which brief v4 drops; the test was corrected.
- Final `./psxsim prepare` times: part1 70 s, part2 34 s, part3 106 s, part4 303 s, part5 440 s, part6 143 s, part7 144 s.
- The simulator processes and Postgres were driven outside the agent's sandbox (the sandbox gives each command its own network and hides processes, which breaks psxsim's pid files, REPORT v3 section 1).

## STORYBOARD V3 UPDATE (PLAN V18)

Written 2026-11-24 against psxrunbot-storyboard-brief.md version 3 and psxrunbot-training-plan.md version 18. Both milestones of the brief are done: milestone 1 (G5, Parts 1 to 4) and milestone 2 (Parts 5 to 7, Q1). Runbot checkout: `odoo/runbot` 19.0 @ `1fc0440` (5.18). Every TESTED claim below was seen in the simulator, not on psxrunbot. LIVE marks evidence Ahmad gave from psxrunbot on 2026-11-24 (the check_security code, build 822947 with findings, batch 716384 with "No mergebase found").

Result in one line: every must-work scenario of the plan's simulator table (S1 to S5, S18, S7, S8, S13, S14, S10, S30, S21) passes in `./psxsim dryrun` pass A and again in pass B right after it, without a reset; 380 dry-run checks pass over the seven parts and three passes. `./psxsim test`: section 4.

### 1. WHAT CHANGED IN THE TOOL

- G5, live-session risk, fixed first. `psxsim::env` now puts the venv's `bin` first on `PATH` for every process it starts. See Q4 below.
- Parts (G1). `psx_runbot_sim/models/storyboard.py` has Part 0 (no prepared state, no step) and Parts 1 to 7 with the titles of brief v3 and the minutes of plan v18, kept in one place (`storyboard.MINUTES`). Step keys `p1_` to `p7_`; old keys are gone. `./psxsim` knows part1 to part7; `prepare_parts.py` has `prepare_part1` to `prepare_part7`.
- Scopes replace levels (G2). Steps carry `scope` (MY BUNDLE, MY CLIENT PROJECT, SHARED), shown as the badge; `level` and `as` are gone from the steps, no step switches demo users; the demo users stay in the top bar and Tools.
- Talking points (G3). Every `say` of Parts 1 to 4 rewritten from plan v18 and brief v3. The ASK lines of the speaker notes are copied word for word from brief v3 into a new `ask` field, shown first on the console in a yellow box. Each part has an `article` field shown in its header.
- New step fields: `optional` (marked on the console; the optional steps of brief v3 section 4), `followup` (a second button on the same step: "Skip clock" on the time exceeded step, "Delete the line" and "Remove it" on the ignored_tests steps).
- Console (`trainer.js`): scope badge, optional marker, ASK box, follow-up button, "external" marker on links to the real R&D runbot, part header with the article, no "Start of part" button on Part 0.
- New link kinds (`psx_runbot_sim/models/trainer.py::PsxSimTrainer._links`): `repo` (backend repo form), `triggers` (backend trigger list and the client's ci/psxrunbot trigger), `trigger`, `build` (the ci/psxrunbot parent build), `backend_bundle`, `cron`, `rd_errors` (three external links: the R&D error page and the two records named in the notes).
- New or changed actions (`psx.sim.trainer`):
  - `do_request_fetch(project=...)`: the exported "Request fetch" server action on one project's 19.0 bundle.
  - `do_force_bundle(branch, auto_rebase, use_base_commits)`: what `controllers/frontend.py::Runbot.force_bundle` does (bundle Actions menu). Used by Tools, tests and the dry run; the console steps stay SHOW steps as the brief asks.
  - `do_ignore_test(branch, tag, scope='bundle'|'project', off)`: S31. Bundle: a custom trigger line (start mode Auto, as the bundle form makes it) with the trigger's own dynamic_vars copied in plus ignored_tests, then a new batch; off deletes the line and starts a new batch. Project: the same variable in the trigger's Config data, then new batches on the client 19.0 and the dev bundle; off takes the tag out again.
  - `do_rapid_pushes(branch, count, late_kind)`: S4 with Q7. Two pushes within the process delay (each fetched before the next lands), then a third push as soon as that batch is prepared (a leader follow-up, `psx_sim.push_after_batch`), carrying the flaky test.
  - `do_merge`: run again after the PR was merged, it opens `<branch>-N`, lets runbot fetch it, then merges it, so Part 3 runs twice in a row.
  - Step actions now act on the latest PR of a branch or of `<branch>-N` (same rule as the step links), so a part run twice in a row works on the `-2` PR it opened.
  - "Failing build" links skip children replaced by a Rebuild (`orphan_result`).
- New change mechanics (`psx_runbot_sim/models/scenario.py`): `rewrite(branch, 'reword'|'rebase')` (amend with a new message, or `git rebase --force-rebase` on 19.0, force pushed, "synchronize" sent); the flaky change kind writes a slot reference per push, so every flaky push fails once (the simulated container keys "fails once" on the test source).
- G4 without P1. No fresh export was available (P1 not met). The loader (`psx_runbot_sim/models/loader.py::live_ps_default`) brings PS-Default of the 2026-11-16 export to its live shape of 2026-11-20 as recorded in psxrunbot-instance.md (LIVE): the "Create JS suite" step and the js_tags var removed, post_install_tags "-at_install". A newer export that already has the live shape is left as is. The JS unit suite then runs inside "Test post install" by itself: the simulated container selects tests with Odoo's own tag selector, and the seed's web module carries `WebSuite.test_unit_desktop` as a post-install test. Seed and every prepared state were rebuilt (`./psxsim init --force`, then `./psxsim prepare`). PS-Custom-Only is not in the simulator (not in the export, not demoed).
- G6. Prepared states per brief v3 section 5 for Parts 1 to 4: part1 one green PR; part2 the seed; part3 two green PRs; part4 the catalog PRs without the security and precommit PRs, which moved to part5. Parts 5 to 7 carry the old steps until the second milestone (part5: security, limit and precommit PRs; part6: two green PRs; part7: green PRs on psae-dunewave and psae-saltmarsh).
- G7. No NOT TAUGHT fact in console text or the README; `test_training.py::test_storyboard_notes_format` checks the console text for them, for em dashes and for double hyphens.
- `./psxsim dryrun [PART ...]` (`psx_runbot_sim/tools/scripts/dryrun.py`): plays a part as the trainer does, at demo speed, with the scenario checks of each step, opens every console link of every step as admin (HTTP 200 expected), and times each step. Passes: A from the prepared state without the optional steps; B right after A without a reset (the part twice in a row, `<branch>-2`); O from the prepared state with the optional steps. Show steps that change something are played with the engine call of the stock page (bundle Actions, Rebuild, start of the coverage slot).
- Tests: `test_training.py` updated to the new parts and keys, plus tests for the PS-Default shape, ignored_tests on the trigger, the ASK lines and the follow-up actions. `acceptance.py` uses the new keys and checks the PS-Default children (no "Test JS suite") and the JS suite in the post-install child's step log.
- README: console section, prepared states, names, the storyboard section regenerated with `./psxsim storyboard`, `dryrun`, and two troubleshooting entries (G5; run psxsim where it can see the simulator's processes).

Milestone 2 (Parts 5 to 7):

- Q1 fix. `psxsim::env` runs every simulator process with `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=diff.noprefix`, `GIT_CONFIG_VALUE_0=true`: runbot's git then writes diffs without the `a/` and `b/` prefixes, as psxrunbot's does (section 2, Q1). The exported check_security step runs unchanged. The local patch (`psx.sim.trainer::do_security_fix`, dashboard button "Apply check_security fix (local)") is removed; `config_tools.py::drift` no longer lists check_security (acceptance check).
- Steps of Parts 5 to 7 rewritten from brief v3 and plan v18, with scopes, ASK lines word for word, optional marks and follow-up buttons:
  - Part 5: A finding; Variants (removed or unchanged line, and in a comment); Limit reached; No merge base; pre-commit failure; No config file; Red on good code: Markup (optional).
  - Part 6: Configuration row; A hand-made line survives Default (follow-up "Delete the line"); Where each scope lives, The real case: odoo "Modules to install", Reviewer check (all three optional).
  - Part 7: module x not found (follow-up "Add psae-internal"); then optional: the setup tool re-run drops it; a dependency fix merged, my build still fails (follow-up "Request fetch on psae-internal"); missing webhook (follow-up "Re-run the setup tool"); repo transferred; pending builds (follow-up "Resume the builder").
- New change kinds (`psx_runbot_sim/models/scenario.py::CHANGES`): `notes` (client file with two `Markup(` lines, merged on 19.0 in part5), `security` now adds an unsafe `Markup('<h1>%s</h1>' % ...)` line as well, `security_removed` (removes a `Markup(` line and changes the line next to an unchanged one), `security_comment` (`Markup(` in a comment), `markup` (a correct `Markup("<b>%s</b>") % value`), `limit` (60 commits, one file each), `no_mergebase`, `no_precommit` (deletes `.pre-commit-config.yaml`), `needs_internal`.
- New actions (`psx.sim.trainer`): `do_add_internal` (psae-internal on ci/psxrunbot and ci/coverage, as the plan says), `do_dependency_moved`, `do_fetch_dependency`, `do_missing_webhook`, `do_restore_webhook`, `do_whatif_repo_modules`. `do_internal_merge` now waits until runbot fetched the PR before merging it.
- New leader follow-up `psx_sim.force_after_base` (`_run_pending_followups`): forces the dev bundle once the client 19.0 has a new base batch (S19 path of Part 7).
- `config_tools.py::whatif_repo_modules(repo, modules, projects)`: what "Modules to install" on a shared repo would change in each client project's module set, computed with the engine's `_get_modules_to_test()` inside a savepoint that is rolled back (Part 6 real case; nothing written, TESTED).
- `lifecycle.py::setup_tool` restores a removed webhook (`hook_events` back to pull_request), as the department tool does; `add_dependency` takes a list of contexts.
- Prepared states per brief v3 section 5:
  - part5: `19.0-delivery-notes` merged first, then the security, cleanup, comment, limit, no pre-commit and Markup PRs; psae-sandgate (S29, below); `19.0-confirmation-trace` merged with a pre-commit violation on 19.0, then `19.0-log-confirmations` (S30).
  - part6: two green PRs plus a leftover ignored_tests line on `19.0-dispatch-board`.
  - part7: `19.0-route-codes` green, psae-saltmarsh `19.0-price-lists` green, psae-palmgate set up by the tool with its webhook removed since.
- S29 reproduced as on psxrunbot (`prepare_parts.py::_first_batch_race`): a new client repo psae-sandgate is set up; while its first 19.0 batch is still in the process delay, the PR batch of `19.0-site-visits` is prepared with "Start a new batch" (`do_force_bundle`, the bundle Actions menu).
- Tests: 52 Odoo tests (new: the security variants' added lines, ignored_tests on the trigger, ASK lines, follow-ups resolve). Acceptance S10 now expects ci/security error with a finding line `[psae-dunewave/...] PY001` from the exported code.

Found while doing it (environment, not the tool): a `./psxsim run` supervisor started on 2026-11-23 was still running, with four extra leader/builder pairs on the same database. `psxsim` finds its processes through pid files and checks them with `os.kill(pid, 0)`; run from a sandbox that hides those processes, it counts them as stopped and deletes the pid files, and the supervisor then starts another pair. Several leaders on one database gave "could not serialize access due to concurrent update" in the tests. Ahmad stopped them; README troubleshooting says where to run psxsim.

### 2. ANSWERS TO THE OPEN QUESTIONS

Q4 (G5, web restart without matplotlib). Fixed, TESTED.
- Cause, READ: Odoo's server reload (`odoo/service/server.py::_reexec`) re-executes `sys.executable` with `argv[0] = 'python'`. It runs on SIGHUP, and in the threaded server when a request thread passes `limit_time_real` (120 s); an idle browser keep-alive connection is enough. The 2026-11-20 log shows exactly that: "virtual real time limit (124/120s) reached", "Initiating server reload", then `ModuleNotFoundError: No module named 'matplotlib'`. Python finds its prefix from the `python` it finds on `PATH`; with pyenv first, the venv's site-packages are lost.
- TESTED, root cause: the venv python exec'd as `python` gets prefix `/home/odoo/.pyenv/versions/3.12.3` and no matplotlib with pyenv first on `PATH`; prefix `/home/odoo/odoo-dev/venv-19.0` and matplotlib with the venv first.
- TESTED, end to end: the web process started as psxsim starts it, with `--limit-time-real 10` and an idle connection held open. Old environment: reload, then `/runbot` and `/runbot/hook` answer 500, three matplotlib errors in the log. With the fix: reload, then both answer 200, no error.
- Left as is: the reload itself still happens on an idle connection (about one second, nothing lost). The web process of the supervisor of 2026-11-23 was started before the fix; it is stopped now.

Q3 (Configuration row "Custom" dropdown). READ: the dropdown is in `templates/bundle.xml` since runbot commit `6fa50922` (2026-03-25, "[IMP] runbot: allow to use lighter configs"), which the simulator's `1fc0440` (5.18, the version psxrunbot runs) contains. It is shown only when the bundle has custom trigger lines (`t-if="bundle.trigger_custom_ids"`); any Configuration button creates such lines for every trigger. TESTED: no dropdown on a bundle without lines, dropdown on a bundle with one. So psxrunbot and the simulator show the same row; REPORT 0.9 looked at a bundle that had no line yet. No visible difference to list.

Q5 (base batch after Request fetch). TESTED, the simulator agrees with Ahmad's answer, three passes. After the merge of `19.0-route-codes` and Request fetch on the client 19.0 bundle (new base batch 8), "Start a new batch" on `19.0-dispatch-board`, which was not rebased, logs `Using batch [3](/runbot/batch/3) to define missing commits`: the old base batch, and its slots are matched (no new build). "Start a batch with simulated autorebase" logs `Using batch [8]`: the last 19.0 base batch. Engine, READ: `models/batch.py::Batch._prepare` picks the newest base batch holding the commit links of the branch's merge base commits; only `auto_rebase` (or a bundle without branches) takes `last_base_batch`.

Q6 (Default and a hand-made line). TESTED through the route itself (`/runbot/bundle/<id>/triggers/auto_all`, the Default button, as admin), three passes: the hand-made line on `19.0-loyalty-points` stays, with its config data; its start mode becomes auto. READ: `controllers/frontend.py::Runbot.configure_bundle_triggers` calls `models/bundle.py::Bundle._configure_custom_trigger_start_mode`, which creates a line for every trigger that has none and sets the start mode of every line; it deletes nothing. After Default the bundle has three lines (one per automatic trigger), all auto. The slide card and the notes are right.

Q7. TESTED: the late push of Part 2 step 10 carries the flaky test; the new batch ends with a red "Test post install" child and a red ci/psxrunbot; the empty commit reuses that red result; Rebuild of the red child turns the PR green.

Q1 (S10, real ci/security findings). Fixed in the simulator, TESTED. What was wrong in the earlier REPORT reading (old section 3, finding 1, now marked CORRECTED):
- The code is the same. LIVE: the check_security code Ahmad pasted is the exported step, line for line, including `patcher_file_path = target_file[:2] if target_file.startswith('b/') else target_file`.
- The earlier reading was right about that line and wrong about psxrunbot. The line is only reached when a diff path starts with `b/`, which is git's default (`a/`, `b/` prefixes). The simulator ran runbot's git with that default, so every path became `psae-<client>/b/`, matched no rule set, and ci/security stayed green. I took that for psxrunbot's behavior.
- psxrunbot's diffs have no prefix. LIVE: the finding log of build 822947 names files as `<client>/<module>/<path>:<line>` (PY016 getattr, PY014 Markup), with no `b/`. With the `[:2]` line, a prefixed diff would give `<client>/b/` there. So the condition is false on psxrunbot, the path is used as is, and the rules match. How psxrunbot's host sets it (a gitconfig `diff.noprefix` or else) is not visible from here (INFERENCE from the log).
- Supporting reading, READ: runbot's own simulated autorebase (`models/commit.py`, the export of a commit's diff) applies `git diff` output with `patch -p0`, which also only works without prefixes. In the simulator, autorebase files had landed under `b/` before the fix; they land in place now (TESTED, Part 3 autorebase builds).
- Fix: the simulator's git runs with `diff.noprefix` (section 1). Nothing patched in runbot or in the step.
- TESTED with the exported step (Part 5, passes A, B and O): `19.0-route-report` gives ci/security error, "Build contains potential security issues", and finding lines with file and line, the added line, the rule code (PY001, PY010, PY014, PY022) and the rule link, paths `psae-dunewave/dunewave_sale/controllers/portal.py:<line>`, never `/b/`. The variants: a removed `Markup(` line plus a changed line next to an unchanged one: green (only added lines are scanned); `Markup(` in a comment: red, one PY014 finding; a correct `Markup("<b>%s</b>") % value`: red, PY014 (the rule is a regex on the added line). 60 commits: "Limit reached", red, no finding line (S11).
- The bug in the `[:2]` line is still there (`[2:]` was meant) but cannot fire on a host whose diffs have no prefix. Not worth a change request unless psxrunbot's git config changes.

S29 ("No mergebase found"). The plan's cause is wrong; LIVE batch 716384 and the engine agree on another one. TESTED.
- LIVE: batch 716384 (`19.0-1234567-bill-approvals-xyz`, a client project): "Base head" and "Merge base" empty; batch log "No reference batch found to fill missing commits", "Not all commit found in bundle branches and base batch. Fallback on base branches heads.", "Not all commit found in current version. Fallback on master branches heads."; ci/security red with "No mergebase found". The project's only 19.0 batch started at 12:30 on 2026-11-20.
- READ, `models/batch.py::Batch._prepare` (line 288) and `_update_commits_infos`: the merge base of each commit is computed against the commits of `last_base_batch`, the newest 19.0 batch in state ready or done (prepared; it need not be finished). While the project's first 19.0 batch is still preparing, there is none, so no reference: base head and merge base stay empty, the batch falls back on branch heads (the three log lines above), and check_security, which needs the merge base, logs "No mergebase found for <sha>" at ERROR level and fails without scanning.
- TESTED, reproduced (part5 state, psae-sandgate `19.0-site-visits`): PR batch prepared while the first 19.0 batch was still in its process delay. Same page: no base head, no merge base, the same "No reference batch found" and fallback lines, ci/security red "No mergebase found for <sha>", nothing scanned.
- TESTED, what fixes it: once 19.0 has a prepared batch, "Start a new batch" gets a merge base, but the ci/security slot reuses the red build (same commits, same params, same build: matched) and the check stays red. A new commit on the PR: new build, ci/security scans and turns green. By the same "same code, same build" rule an amend or a rebase that keeps the tree would not help either (the reuse rule is TESTED in Part 2; not tested on this case).
- TESTED, the plan's cause: a branch without 19.0 in its history (orphan branch, `scenario.py::_push_unrelated`) does not give this message. `git merge-base` fails, the batch log says "Commit info failed", and ci/security is green having scanned nothing.

### 3. SCENARIO MATRIX

Result: TESTED = checked by `./psxsim dryrun` in passes A, B (twice in a row) and O. "O only" = optional step, checked in pass O. Every step's console links answered HTTP 200 as admin in every pass.

| Step | Scenario | Checked | Result |
|---|---|---|---|
| 1.1 The eight terms | S1 | links: project, repo form, PR, bundle, batch, trigger list and trigger form, ci/psxrunbot build, commit statuses | TESTED |
| 1.2 Walk the finished PR | S1 | checks success; children "Test at install" and "Post install: ->", no "Test JS suite"; `WebSuite.test_unit_desktop` in the post-install step log | TESTED |
| 1.3 Results and colours | S1, S8 | text only | TESTED (links) |
| 2.1 Push a branch without a PR | S2 | no runbot branch, no bundle, no webhook sent | TESTED |
| 2.2 to 2.4 Step mode, open the PR | S1 | stage by stage with Next stage: hooktime row, bundle named after the branch with base 19.0, "New head of branch", "Using batch [N]", one slot per trigger, no coverage build, checks success, PS-Default children and JS suite | TESTED |
| 2.5 Read the batch | S1 | links | TESTED |
| 2.6 Start ci/coverage (optional) | S1 | the slot's stock route code (`runbot.batch.slot._create_missing_build`) creates the build | TESTED, O only |
| 2.7 Inside ci/psxrunbot | S1 | children and JS suite as 1.2 | TESTED |
| 2.8 Open a draft PR | S3 | "(light)" checks success, no plain context, "Draft PR: nothing to run" | TESTED |
| 2.9 Mark it ready | S3 | no new hooktime; plain checks success; "(light)" still listed | TESTED |
| 2.10 Rapid pushes | S4, Q7 | one batch with "during throttle phase"; it is skipped ("Skipping batch") once the late push is prepared; red "Test post install" child, red ci/psxrunbot | TESTED |
| 2.11 Empty commit | S5 | slots matched, no new build, red result on the new sha | TESTED |
| 2.11 talking points | S5 | "Start a new batch", a reworded commit, a rebase onto the same 19.0 commit (new hashes): each gives a batch with matched slots and no new build | TESTED |
| 2.12 Rebuild the red child | S5, S24 | only that child reruns and passes; parent and check green; new child has the same parent and build type rebuild; the old child is an orphan result | TESTED |
| 2.13 The 19.0 bundle (optional) | | ci/security log on the base batch says it skips base bundles | TESTED, O only |
| 3.1 Merge | S18 | PR branch not alive, runbot keeps the old 19.0 head, no base batch | TESTED (A, O); B see below |
| 3.2 Request fetch | S18 | new base batch, "New head of branch"; only the client repo got a hook time | TESTED (A, O); B see below |
| 3.3 Start a new batch on the dev bundle | S18, Q5 | old base batch kept, slots matched | TESTED |
| 3.4 Simulated autorebase | S22, Q5 | last 19.0 base batch used; three new builds (the rebased commit) | TESTED |
| 3.4 talking point | S5 | a real rebase of `19.0-dispatch-board` onto the newer 19.0: four created slots, no earlier build reused, not even the autorebase ones | TESTED |
| 3.5 Release PR | S20 | PR in the Dummy bundle, no batch of its own | TESTED |
| 3.6 Or: any PR event (optional) | S18 | runs | TESTED, O only |
| 3.7, 3.8 (optional) | | links | TESTED, O only |
| 4.1 a test failed | S7 | parent ko, red child, check error | TESTED |
| 4.2 an exception (optional) | S7 | red "Test post install" child | TESTED, O only |
| 4.3 Yellow build | S8 | build warn, check error | TESTED |
| 4.4 Standard or mine | S13 | failure in `odoo/addons/sale`; same check ko on the client 19.0 | TESTED |
| 4.5 Without the branch commits | S13 | warning in the batch log; the ci/psxrunbot build is a build of the base bundle | TESTED |
| 4.6 Flaky | S13 | Rebuild of the red child passes, check green | TESTED |
| 4.7 Traceback (optional) | S9 | ko, no child | TESTED, O only |
| 4.8 time exceeded (optional) | S12 | Skip clock while the post-install child runs: "Test post install time exceeded", child killed | TESTED, O only |
| 4.9 Out of memory (optional) | S12, S9 | child killed or ko | TESTED, O only |
| 4.10 Build errors page | S14 | errors recorded after "Parse build logs"; the loyalty-points error line links a known error (`ir_logging.py::IrLogging._compute_known_error`) | TESTED |
| 4.11 R&D runbot | | three external links, not opened by the test | not tested (external site) |
| 4.12 ignored_tests on the bundle | S31, Q6, Q3 | "ci/psxrunbot (custom)" green, plain still red; params carry the tag; Default keeps the line; the line deleted, the next batch without custom params | TESTED |
| 4.13 ignored_tests on the trigger (optional) | S31 | plain ci/psxrunbot green on the dev bundle; tag removed again | TESTED, O only |
| 4.14 odoo fix (optional) | S13 | new client base batch green | TESTED, O only |

Pass B of Part 3 (the part run again without a reset) differs by design: the release PR opened in pass A has head 19.0 and is still open, so the second merge sends it "synchronize" (`psx_runbot_sim/models/sim_github.py::SimGithubRepo._after_push`, as GitHub does for a pushed head branch) and runbot fetches 19.0 by itself; Request fetch then finds nothing new. See section 5.

Parts 5 to 7, same rules (`./psxsim dryrun` of 2026-11-24, every pass):

| Step | Scenario | Checked | Result |
|---|---|---|---|
| 5.1 A finding | S10, Q1 | exported check_security: ci/security red, "Build contains potential security issues", finding lines with file and line, the line, rule code (PY001, PY010, PY014, PY022) and link, no `/b/` in paths | TESTED |
| 5.2 Variants | S10 | removed `Markup(` line and a line changed next to an unchanged one: green; `Markup(` in a comment: red, one PY014 | TESTED |
| 5.3 Limit reached | S11 | 60 commits: "Limit reached" (commit limit), red, no finding line | TESTED |
| 5.4 No merge base | S29 | PR batch prepared before the first 19.0 batch: no base head, no merge base, "No reference batch found"; ci/security "No mergebase found for <sha>", red, nothing scanned; a new commit once 19.0 has a batch: green | TESTED (the new commit in A and O; B reads the red batch again, the fix is already pushed) |
| 5.5 pre-commit failure | S30 | only ci/precommit red; the failing file is on 19.0, not touched by the PR | TESTED |
| 5.6 No config file | S30 | ci/precommit green, "skipping" in the step log | TESTED |
| 5.7 Red on good code (optional) | S10 | correct `Markup("<b>%s</b>") % value`: red, PY014 | TESTED, O only |
| 6.1 Configuration row | S23, Q3 | Light: Dummy on the automatic triggers; Disable all: slots without builds; Force: every automatic trigger starts, ci/coverage (manual) does not; Default: every line auto; "Custom" dropdown once lines exist | TESTED |
| 6.2 A hand-made line survives Default | Q6, S31 | Default keeps the line and its config data; follow-up deletes it, next batch without "(custom)" params | TESTED |
| 6.3, 6.5 (optional) | | links | TESTED, O only |
| 6.4 The real case (optional) | | "Modules to install" on the odoo repo changes the module set of psae-dunewave and psae-saltmarsh; nothing written | TESTED, O only |
| 7.1 module x not found | S21 | "Install all" ko at once, no psae-internal commit in the batch; follow-up adds psae-internal to ci/psxrunbot and ci/coverage: new batch with the psae-internal commit, build passes | TESTED |
| 7.2 Setup tool re-run drops it (optional) | S21 | no psae-internal in the next 19.0 batch | TESTED, O only |
| 7.3 Dependency fix merged (optional) | S19 | client 19.0 batch pins the old psae-internal commit; after Request fetch on psae-internal, client 19.0 and the dev batch take the new one | TESTED, O only |
| 7.4 Missing webhook (optional) | S32 | psae-palmgate: nothing delivered, no runbot branch; after the setup tool re-run and a push: bundle and batch | TESTED, O only |
| 7.5 Repo transferred (optional) | S27 | payload with the new owner, no hook time | TESTED, O only |
| 7.6 Pending builds (optional) | S25 | builder held: builds and checks pending; resumed: builds run, checks final | TESTED, O only |

Must-work scenarios of the plan's simulator table: S1, S1 to S5, S18, S7, S8, S13, S14, S10, S30, S21: all TESTED in passes A and B (twice in a row) and O. Every optional scenario of Parts 5 to 7 (S11, S29, S23, S19, S32, S27, S25) is TESTED in pass O; those that are not optional steps also in A and B. `./psxsim test` (unit, Odoo and acceptance checks): see section 4.

### 4. DRY-RUN TIMES PER PART

Engine time at demo speed (step 6 s, process delay 10 s, status delay 3 s): from the click until the engine is idle, plus about 4 s per step to open its links. This is the shortest time the demo can take; it does not include the presenter's talk, the slides or the ASK answers, which need a dry run with a person.

| Part | Plan v18 (min) | Without optional steps (pass A) | With optional steps (pass O) | Again right after A (pass B) |
|---|---|---|---|---|
| 1 Fundamentals | 10 | 13 s | 13 s | 13 s |
| 2 The PR flow | 27 | 256 s | 255 s | 251 s |
| 3 The base branch | 7 | 104 s | 142 s | 134 s |
| 4 Making it green | 30 | 92 s | 236 s | 61 s |
| 5 Security and precommit | 11 | 69 s | 69 s | 25 s |
| 6 Access on a shared instance | 7 | 77 s | 94 s | 49 s |
| 7 Pain points and what is under the hood | 9 | 77 s | 279 s | 46 s |
| Parts 1 to 7 | 101 | 688 s (11 min 28 s) | 1088 s (18 min 8 s) | 579 s |

Source: one `./psxsim dryrun` of all seven parts on 2026-11-24, after `./psxsim prepare` rebuilt the seven prepared states the same day: 380 checks, all passed ("DRY RUN: ALL CHECKS PASSED"). Times vary by some seconds between runs (Part 3 pass A: 82 s in the milestone 1 run, 104 s here).

Readings:
- Part 2 is the longest on the engine side (about 4 min). It fits its 27 minutes.
- Part 5 without optional steps is about one minute, of which 48 s is the S29 step (the new commit and its build). Its other steps show prepared PRs and take 4 s each.
- Part 7 is about 1.3 minutes without the optional steps (module x not found, 77 s). With them it is about 4.7 minutes: dependency fix 83 s, pending builds 52 s, missing webhook 46 s. The trainer can pick one or two in a 9-minute part.
- Engine time is far below the plan's minutes in every part. The session length depends on talk and slides, not on the simulator.

Pass B is shorter in Parts 4 to 7 because some state from pass A is already there (Part 5: the S29 fix commit is not pushed again).

`./psxsim test`, run twice in a row on 2026-11-24 after the last change: each run, unit tests of the simulated container pass, 52 Odoo tests pass (0 failed, 0 errors), end-to-end acceptance 71/71 checks pass (670 s, then 661 s). TESTED. The acceptance S10 checks run the exported check_security step (no local patch): ci/security error with a `[psae-dunewave/...] PY001` finding line. One check was changed for that: "drift lists the local check_security fix" is now "check_security runs as exported" (it failed once in the run before, as expected after the patch was removed).

### 5. WHAT THE PLAN OR THE NOTES SHOULD KNOW

- A merge into 19.0 is fetched by itself when a PR whose head is 19.0 is open (a release PR 19.0 into main): GitHub sends that PR "synchronize" when 19.0 moves, and runbot records a hook time for it (`controllers/hook.py::Hook.hook`). TESTED in the simulator; on psxrunbot it follows from GitHub's behavior (INFERENCE, not tested there). Plan Part 3 ("a merge into 19.0 is not seen by psxrunbot by itself") holds when no such PR is open. For the demo: run Part 3 from its prepared state (the console's "Start of part 3"), not again after the release PR step.
- Rebuild of a child build (brief v3 Part 2 step 12, "slot link type rebuild"): the slot does not change. READ, `models/build.py::BuildResult._rebuild`: a child is rebuilt under the same parent with build type rebuild, and the old child is marked "no effect on the parent result"; a new slot with link type rebuild is only made when a top-level build is rebuilt. The console text says "marked rebuild". TESTED.
- Plan Part 2 says "Start a new batch goes through the same _create_build and matches again (INFERENCE, not tested)". TESTED in the simulator: matched, no new build. A reworded commit and a rebase onto the same 19.0 commit: matched. A rebase onto a newer 19.0: not matched.
- Simulated autorebase builds new builds (three in the test): the rebased commit is a new tree. A real rebase onto the same 19.0 head afterwards did not reuse those builds either (TESTED, see 3.4 talking point).
- Request fetch on the client 19.0 bundle fetches the client repo only (TESTED, no psae-internal hook time), as the notes say.
- The seed's web module has both `WebSuite.test_unit_desktop` and `test_unit_mobile`, and both run in "Test post install" with the live post_install_tags. Whether the mobile suite runs on psxrunbot was not checked (the real web module may tag it differently).
- Part 4 minutes: brief v3 section 4 says 28, plan v18 says 30 (trigger variables slide). The console uses 30 (`storyboard.MINUTES`).
- Not in the simulator: PS-Custom-Only (not in the export; one line in Part 2, not demoed). P1 (a fresh export) is still open: G4 was done from psxrunbot-instance.md.
- Not seen: the deck itself. The ASK lines are those quoted in brief v3, which says they are the notes word for word.

Milestone 2:
- "No mergebase found" (S29): the plan's cause, "the branch does not have 19.0 in its history", should change in Part 5, in the Part 7 pain-points row and in the security check article. Cause (LIVE batch 716384, READ, TESTED, section 2): the PR batch was prepared before the project's first 19.0 batch was ready, typically right after the setup tool made the repo. Fix to teach: once the project's 19.0 has a finished batch, push a change. "Start a new batch", an amend or a no-change rebase keep the same code and reuse the red build. "Rebase on the latest 19.0" is not the fix for this message (a branch that lacks 19.0 history gives "Commit info failed" and a green ci/security instead). The console text of step 5.4 says this already.
- ci/security reports findings on psxrunbot (Q1). Plan v18 already says so (DEPT 2026-11-24). The earlier REPORT reading is marked CORRECTED in old section 3.
- Force does not start ci/coverage (TESTED, `bundle.py::_configure_custom_trigger_start_mode` writes no line for a manual trigger). If the slide card for the Configuration row says Force runs every trigger, it should say "every automatic trigger". The console says it.
- Only added lines are scanned (TESTED, 5.2): a removed `Markup(` line, or a line changed next to an unchanged `Markup(` line, gives no finding. A `Markup(` in a comment does.
### 6. STILL OPEN

- A dry run with a presenter (talk and slides timed). The engine times above are the floor.
- P1: a fresh export. G4 was done from psxrunbot-instance.md (LIVE notes of 2026-11-20); a new export would confirm PS-Default's shape and the check_security code in the data itself.
- PS-Custom-Only is not in the simulator (not in the export, not demoed).
- `WebSuite.test_unit_mobile` runs in "Test post install" in the simulator; whether it does on psxrunbot was not checked.
- How psxrunbot's host turns off the diff prefixes (gitconfig or else) is not known; the simulator only reproduces the effect.

## 0. VERSION 2 UPDATE (2026-11-16)

Written against brief version 2. Runbot checkout used: `odoo/runbot` 19.0 @ `1fc0440` (module version 19.0.5.18). The brief was checked on `8081a06`, which is not in the local clone: every engine reference below was read at `1fc0440`. Sections 1 to 7 below are the version 1 report and still hold unless this section says otherwise. `./psxsim test` on 2026-11-16: 41 unit tests and 70 end to end checks pass (`psx_runbot_sim/tools/scripts/acceptance.py`, checks named by the scenario ids of brief section 8).

### 0.1 WHAT CHANGED IN THE TOOL

- Trainer console `/sim/trainer` replaces the backend dashboard form. It follows the training plan: six parts, ordered steps with talking points, a live timeline of one pull request (webhook, fetch, batch, builds, checks), and the checks as GitHub lists them. Source of the steps: `psx_runbot_sim/models/storyboard.py`.
- Step mode: the engine waits between stages and "Next stage" lets one stage happen.
- One prepared state per training part (`./psxsim prepare`, `./psxsim goto partN`, console button).
- Three demo users (`dev`, `lead`, `admin`) with a session switch (`/sim/as/<login>`) and a hideable chip on runbot pages.
- Seed: second client `psae-saltmarsh` and decommissioned client `psae-oldquay`, both created through the setup tool path.
- New mechanics: setup tool, decommission, transfer, branch naming rule, custom trigger line and bundle modules (`psx_runbot_sim/models/lifecycle.py`).
- Config testing: `./psxsim diff`, `load`, `drift`, `whatif`, `refs` (`psx_runbot_sim/models/config_tools.py`).
- Fixed names: scenario branches no longer carry the PR counter.

### 0.2 NEW PATCH POINTS (ADD TO SECTION 1)

| Kind | Patch point | Why | What a viewer could notice |
|---|---|---|---|
| Edge | `psx_runbot_sim/models/runbot_patches.py::BuildResult._local_pg_dropdb` overrides `models/build.py::BuildResult._local_pg_dropdb` | Brief T4. The stock method drops any local database named like a build once the build is past its gc date. Simulated builds have no PostgreSQL database, and this machine holds other databases. READ: before this change nothing prevented the drop; `models/build.py::BuildResult._local_cleanup` is called on the builder's second turn (`runbot_builder/builder.py::BuilderClient.loop_turn`). TESTED (unit test): the override never opens the admin cursor. | nothing |
| Middle, delay only | `runbot_patches.py::Repo._update_batches` | "fetch" hold of step mode: the leader does not look at the repositories while held. Hook times stay recorded. | nothing in the records; the fetch happens later |
| Middle, delay only | `runbot_patches.py::Batch._process` | "batch" hold: batches in state preparing are left alone, as if the process delay had not elapsed. | a batch stays "preparing" longer than `process_delay` |
| Middle, delay only | `runbot_patches.py::CommitStatus._send_to_process` (existing override) | "checks" hold: nothing is sent while held. | statuses have a later sent date |
| Edge | `psx_runbot_sim/models/sim_github.py::SimGithubEvent._deliver` | "webhook" hold: deliveries stay queued. | delivery time later than the PR event |
| Stock field | `runbot.host.paused` on the builder host | "builds" hold. No patch: `runbot_builder/tools.py::RunbotClient.main_loop` skips the turn of a paused host. | host shown as paused |
| Sim only, before the stock turn | `runbot_patches.py::Runbot._fetch_loop_turn` (existing override) | runs the trainer follow-ups at the start of each leader turn: redeliver webhooks left queued, start the base batch a step asked for once the fetch is done, decommission once the pending checks are out, close a step mode stage again once it happened. Each is an ordinary user action done at the right moment, by the leader only (single writer); the stock turn then runs unchanged. | nothing |
| Sim only | `psx_runbot_sim/controllers/trainer.py::SimTrainer.switch_user` | session switch between the three demo users, password equal to login, server bound to 127.0.0.1 | a chip at the bottom right of runbot pages, hidden in screenshot mode |

Simulator settings are now read with a direct query (`psx_runbot_sim/models/sim.py::PsxSim._param`). TESTED: `ir.config_parameter.get_param` is cached per process and the leader and builder loops did not see a value changed from the web process; with the cached read the holds had no effect in the leader. This also means the version 1 speed settings (status delay, step duration) changed from the dashboard may not have reached a running leader or builder.

### 0.3 TRAPS OF THE BRIEF

- T4 (local cleanup): held, and it was live in version 1. Neutralized as above. `_source_cleanup` and build dir trimming still run and only touch runbot's own `static` folder.
- T8 ("Branch naming" status without a build): TESTED in the sim. With a `forbidden_regex` set, a PR from `hotfix-vat-report` goes to the Dummy bundle and `models/repo.py::Repo._find_new_commits` creates a "Branch naming" status with state error and no build. It is never sent: `models/commit.py::CommitStatus._send_to_process` selects on `build_id.create_date`, so a status without build stays `to_process` forever (observed: `to_process` True, no sent date, nothing on the PR). The training plan row "Red Branch naming check" would not be seen on GitHub with this engine version.
- EXPORT: no repo of the export has a `forbidden_regex`. On psxrunbot today a badly named branch builds normally when it has a PR (version 1 finding 9). The console step that shows the naming status is a local config experiment and says so.
- T10 (decommission order): held. TESTED: with Send status cleared before the kill, the PR keeps its pending checks.
- E4 at `1fc0440`: `controllers/hook.py::Hook.hook` has no "Invalid remote" answer. For a payload whose repository matches no remote it logs `Remote <ssh_url> not found` and returns HTTP 200 with an empty body (TESTED: the simulated delivery shows 200). The brief's HTTP 400 was read at `8081a06`. The rest of S27 holds: no hook time, no batch.
- L10 (process delay 0): not used; demo delay is 10 s.

### 0.4 ENGINE FINDINGS (NEW)

1. `bundle.modules` patterns add to the defaults (`models/build.py::BuildResult._get_modules_to_test`, `models/repo.py::Trigger._filter_modules_to_test`). TESTED: "Modules to install" set to `dunewave_hr` still installed every client module and the failing test still ran; `-*,dunewave_hr` installed one module and the plain `ci/psxrunbot` turned green on a branch with a failing test (the false green of brief E8). Belongs under the playbook part on testing specific modules.
2. PS-Default is a dynamic config (EXPORT): a custom trigger line only has an effect through `config_data.dynamic_vars` (`split_builds`, `ignored_tests`, `extra_tests`). `install_module_pattern` and `test_tags` keys named in brief S17 are not read by it. TESTED: a line with `dynamic_vars.extra_tests` gives status `ci/psxrunbot (custom)`, the plain context keeps its previous state, and the build params show the config data.
3. Rapid pushes are only grouped with the "during throttle phase" log when runbot fetched the first push before the second arrives (`models/batch.py::Batch._new_commit`). Pushes that land before the fetch are simply seen as one new head. TESTED both ways.
4. Setup tool re-run and dependencies: TESTED: with psae-internal added by hand to `ci/psxrunbot` the build commits include psae-internal; after rewriting `dependency_ids` to odoo and enterprise the next base batch builds without it (S21).
5. Decommissioned project (S28), TESTED: repo mode disabled, a later PR push is delivered (HTTP 200) but opens no batch; a forced batch has no slots because the triggers are archived; re-applying the setup tool state restores mode, remote flags and triggers, and the project stays hidden.
6. New client repo (S6), TESTED: base ref created on the default branch head plus an empty POST to `/runbot/hook/<remote_id>` gives the 19.0 base bundle and its first batch. Without any module on the base branch the build is warn.

### 0.5 SCENARIO MATRIX, BRIEF NUMBERING

How to trigger: console part and step, or the `psx.sim.trainer` method. Result column: TESTED means checked by `acceptance.py` on 2026-11-16.

| # | Console | Result |
|---|---|---|
| S1 | Part 1, step mode then "Open a PR" | TESTED, stage by stage: hooktime row, forced base 19.0, "New head of branch", "Using batch", slots created, no coverage build, pending then success, batch done |
| S2 | Part 2 "Push a branch without a PR" | TESTED |
| S3 | Part 2 "Open a draft PR", "Mark it ready" | TESTED: light contexts only; ready opens a batch with no hook time |
| S4 | Part 6 "Rapid pushes" | TESTED: throttle log, then "Skipping batch" |
| S5 | Part 6 "Build reuse" | TESTED: slots matched, no new build |
| S6 | Part 2 "New client repo", "without any module" | TESTED |
| S7, S8, S9 | Part 4 prepared PRs | TESTED (S9: Traceback case; the missing "Initiating shutdown" case is the OOM step, tested in version 1) |
| S10 | Part 4 "Security finding" | TESTED: green with the exported step, error after the local fix. No INFO severity exists: psxrunbot's step is not semgrep (EXPORT) |
| S11 | Part 3 "Limit reached" | TESTED |
| S12 | Part 4 "time exceeded", "Skip clock", "Out of memory" | tested in version 1, not in `acceptance.py` |
| S13 | Part 4 "Standard or mine", "without the branch commits", "Flaky" | TESTED: base commits warning, flaky rebuild green. Standard failure on base: version 1, and built by `prepare_parts.py` |
| S14 | Part 4 "Build errors page" | TESTED: filled only after "Parse build logs" |
| S15 | Part 2 "Config experiment: add a naming rule" | TESTED, see 0.3 (status created, never sent) |
| S16 | none | NOT DONE: cannot occur with one repo per project |
| S17 | Part 4 "custom trigger", "Modules to install" | TESTED, see 0.4 |
| S18 | Part 3 merge steps | TESTED, including the push webhook switch |
| S19 | Part 3 psae-internal steps | tested in version 1; steps kept, not in `acceptance.py` |
| S20 | Part 3 "Release PR" | TESTED (Dummy bundle). Back-merge variant: use the free push form with head `main`, base `19.0`; not tested |
| S21 | Part 6 dependency steps | TESTED |
| S22 | Part 3 and 5, bundle Actions as `lead` | TESTED through the engine calls of the route (`_force`, `_prepare(use_base_commits=True)`); autorebase tested in version 1 |
| S23 | Part 2 and 5, Configuration row | tested in version 1 through the routes |
| S24 | Part 5 kill steps | TESTED: pending kill immediate; testing kill through `runbot.host.message` then "Kill build" |
| S25 | Part 5 "Hold the builder" | TESTED |
| S26 | Part 5, users `dev`, `lead`, `admin` | TESTED: groups of the three users. Page level checks (Actions menu, force route refusal, menus) are show steps, not automated |
| S27 | Part 6 "The repo is transferred" | TESTED, HTTP 200 at this runbot commit (0.3) |
| S28 | Part 6 decommission steps | TESTED |

### 0.6 CONFIG TESTING

TESTED: `whatif` for a draft PR returns the Dummy config and the "(light)" contexts for the three automatic triggers, and no build for the manual coverage slot; for a normal PR the plain contexts and the commits of odoo, enterprise and psae-internal with match type `base_match`. It runs `models/batch.py::Batch._prepare` and `_start_builds` in a savepoint and leaves no record. `refs` shows `refs/heads/19.0` and PR heads fetched and `19.0-<topic>` branches not fetched with the custom git_config view. `drift` listed the local `check_security` fix. `diff` is covered by a unit test only.

### 0.7 VISIBLE DIFFERENCES (ADD TO SECTION 6)

- A chip at the bottom right of runbot pages shows the demo user; "Screenshot mode" in the console hides it and the hints on the simulated GitHub pages.
- With step mode on, batches stay preparing and statuses unsent until released; dates on records reflect the pause.
- PR numbers and branch names are fixed per prepared state. Build ids are the same for a given prepared state because it is a snapshot; they are not guaranteed equal after a new `./psxsim prepare`.
- Durations are still seconds, not minutes (brief T6 not done). Log text is still generated (real psxrunbot step logs not received).
- Stopping the simulator while builds are testing can leave those builds in testing after the restart. Restore a prepared state instead of stopping mid build.

### 0.75 CODE REVIEW

An independent review of the branch (read only) found no issue in the routes, in HTML escaping or in the engine overrides. Fixed from it: a second "Next stage" click no longer skips a stage that is still happening; follow-ups no longer depend on an open console tab; the decommission step refuses a second run; "odoo/odoo reverts" and "breaks" check the state first; a repeated identical push says "Nothing to commit"; the console tells when the browser session was switched to a demo user; the export diff no longer leaves git config rewrites queued. Left as is: the re-hold of step mode looks at the whole engine, not one PR; `./psxsim prepare` and `test` take over from a foreground `./psxsim run` supervisor; a manual pause of the builder host is overwritten by the console's builder hold.

### 0.8 NOT DONE FROM BRIEF VERSION 2

- Realistic durations and ages (T6), logs derived from real psxrunbot logs, host names that do not look local (T7).
- REPORT sections 1 to 7 are not re-laid out in the version 2 numbering; this section carries the version 2 content.
- Visual check of the console in a browser: the page, its routes and its script were tested over HTTP and for syntax, not looked at.

### 0.9 FOUND WHILE TAKING THE KNOWLEDGE SCREENSHOTS (2026-11-20)

Seen on `psxsimdev`, restored from `part5`, while capturing the Knowledge screenshots with the demo users.

- **OdooBot crash on the backend (fixed in the seed; the cause is outside the simulator).** The first time a demo user (`dev`, `lead`, `admin`) opened the backend (`/odoo/...`), the request failed with an Internal Server Error: `web_client` calls `res.users._on_webclient_bootstrap()`, which runs mail_bot's `_init_odoobot()`, and its `channel.sudo().message_post(...)` raised. The traceback (`var/psxsimdev/log/web.log`, 2026-11-20 11:33) ends in `AttributeError: 'super' object has no attribute 'messagke_post'`: an uncommitted typo in the local Odoo checkout, `odoo-19.0/addons/sms/models/mail_thread.py` line 53 (file changed 2026-11-20 10:44), not a simulator bug. It breaks every `message_post` of that Odoo, not only OdooBot's; `git -C /home/odoo/odoo-dev/odoo-19.0 checkout addons/sms/models/mail_thread.py` restores it. Fix in the simulator anyway: the seed sets `odoobot_state = 'disabled'` on `admin`, `dev` and `lead` (`psx.sim.seed._disable_odoobot`, called by `_create_users`), so the first backend visit runs no OdooBot onboarding and no welcome chat pops up in screenshots. Test: `test_demo_users_groups`.
- **`lead` could not open batch or build pages (fixed).** `/runbot/batch/<id>` and `/runbot/build/<id>` answered 403 for `lead`: "Layla Lead (advanced user) doesn't have 'read' access to Commit (runbot.commit)". The cause was the R&D project, not the user. Runbot gives every project a required group by default (`runbot.project.group_ids`, default `runbot.group_user`), and its record rule `rule_commit` (`runbot/security/ir.rule.csv`) lets a user read a commit only if its project has no required group or one of the user's **direct** groups (`user.group_ids`; in Odoo 19 implied groups are in `all_group_ids`). `dev` has runbot "User" directly; `lead` has "Advanced runbot user", which does not imply it (same privilege, no implication in `runbot_security.xml`), and gets "User" only through Role / User. So the odoo and enterprise commits of every batch were hidden from `lead`. On psxrunbot the export shows R&D with no required group (`group_ids: []`), but the loader only copied non-empty lists, so the simulated R&D kept runbot's default. The loader now copies the list as is (empty for R&D, the PS group for the PS projects); the demo users' groups are unchanged (`lead` has no admin rights). Test: `test_loader_mirrors_project_groups` (every demo user reads an R&D and a client commit).
- **Older databases and snapshots.** `data/sim_data.xml` calls `psx.sim.seed._upgrade_seeded_db` on each install and upgrade of the addon: on a seeded database it disables OdooBot for the demo users and clears R&D's required group when it is still runbot's default. `./psxsim goto` and `reset` upgrade the addon when it changed since the snapshot (and re-save the seed), so the fixes reach existing snapshots without `init`; `./psxsim prepare` then rebuilds the parts from the fixed seed. Test: `test_upgrade_fixes_older_seed`.
- **The web process comes back without matplotlib (open).** Twice on 2026-11-20 the web process was restarted while the simulator ran, as `python /home/odoo/odoo-dev/odoo-19.0/odoo-bin -c psxsim.conf ...`, and every request then failed with `ModuleNotFoundError: No module named 'matplotlib'` (runbot `controllers/badge.py`), webhooks included (a `pull_request opened` delivery got a 500 and the PR never reached runbot). It looks like Odoo's server re-exec: it runs `sys.executable` with `argv[0] = 'python'`, and Python then finds its prefix from `python` on `PATH` (pyenv) instead of the venv. Workaround used: start with the venv first on `PATH`, `PATH=/home/odoo/odoo-dev/venv-19.0/bin:$PATH ./psxsim start`. A fix would put the venv's `bin` first on `PATH` in the environment `psxsim` gives to its processes; what triggers the re-exec is not known.
- **Configuration row differs (visible difference).** On psxrunbot a dev bundle's Configuration row shows Disable all, Light, Default and a **Custom** dropdown that opens one mode per trigger (for example "auto" next to the client project's trigger). The simulator shows Disable all, Light and Default only. Probably a newer runbot version on psxrunbot.

## 1. Design summary

### Real engine code (unchanged)

Everything in the runbot addon and the stock scripts: `odoo-bin` (web), `runbot_builder/leader.py`, `runbot_builder/builder.py`. That includes the webhook controller `controllers/hook.py::Hook.hook` (called over HTTP on localhost), `git fetch` (`models/repo.py::Repo._update_fetch_cmd`), refs parsing and branch/bundle creation (`repo.py::_get_refs`, `_find_or_create_branches`, `_find_new_commits`), PR info handling (`branch.py::_update_branch_infos`, `_recompute_infos`), batch preparation (`batch.py::_prepare`, `_process`, `_create_build`), build scheduling and results (`build.py::_schedule`, `build_config.py::_run_*`, `_make_*_results`, checkers), the dynamic config, `container.py` (command building and `_docker_run`), status computation and sending (`build.py::_github_status`, `commit.py::CommitStatus._send`), and the export's own config steps (`check_security`, `precommit`, `dummy_noop`) and custom views.

### Faked at the edges

| Edge | How | Patch point |
|---|---|---|
| GitHub REST API | answered from simulated-GitHub models | `psx_runbot_sim/models/runbot_patches.py::Remote._github_generator` overrides `models/repo.py::Remote._github_generator` |
| GitHub git hosting | local bare repos `var/<db>/github/<owner>/<repo>.git`, GitHub's `refs/pull/<n>/head` maintained by the simulator | inherited view `psx_runbot_sim.git_config_sim_github` on `runbot.git_config` adds `url.<file://...>.insteadOf = git@github.com:` (data, no Python patch) |
| GitHub webhooks | the simulator POSTs `pull_request` (and, if configured, `push`) payloads to `/runbot/hook` | `psx_runbot_sim/models/sim_github.py::SimGithubEvent._deliver` |
| Docker daemon | fake Docker SDK client: `containers.run` starts `tools/sim_container.py`, which interprets the real container command | `psx_runbot_sim/fake_docker.py::install` replaces `docker.from_env`, `docker.client.from_env`, `docker.APIClient`, `docker.DockerClient` |
| nginx | config rendered and written, nginx not started | `runbot_patches.py::Runbot._reload_nginx` overrides `models/runbot.py::Runbot._reload_nginx` |
| TLS | log/dump links use `http://` (runbot builds `https://` unless `runbot.use_ssl` is falsy, which an `ir.config_parameter` value cannot be: `get_param` returns `value or default`) | `runbot_patches.py::Host._static_url` overrides `models/host.py::Host._static_url` |
| github.com links in runbot pages | a click handler sends them to the simulated Git host pages (`/sim/github/...`) | `psx_runbot_sim/static/src/js/github_links.js` in `runbot.assets_frontend` |

### Faked or tuned in the middle

| What | Why | Where |
|---|---|---|
| Status send delay | `commit.py::CommitStatus._send_to_process` only sends statuses of builds older than 2 minutes (hard-coded) | `runbot_patches.py::CommitStatus._send_to_process`, setting `psx_sim.status_delay` (default 3 s) |
| `process_delay` | 60 s on every psxrunbot project | data only: set to `psx_sim.process_delay` (default 10 s) |
| Clock skip (time exceeded) | a hanging step would need `cpu_limit` seconds (3600–10000 s in the export) | trainer action `psx_runbot_sim/models/scenario.py::PsxSimScenario.skip_clock` moves `job_start`/`docker_start` back; runbot's own check in `build.py::BuildResult._schedule` then kills the build. The build log shows a line "Simulator: clock moved forward" |

### Processes and hosts

`psxsim run` (or `start`) launches the stock processes: `odoo-bin` (web, port 8099), `runbot_builder/leader.py --forced-host-name runbot-leader.sim` and `runbot_builder/builder.py --forced-host-name localhost:8099`. Two runbot hosts as on psxrunbot (leader/assigner without slots, builder with slots: 4 locally, 8 on psxrunbot). The builder host name is `localhost:8099` because runbot uses the host name in log links (`http://<host>/runbot/static/build/...`), which Odoo then serves directly. TESTED: log links open.

Using one host record for both processes caused `could not serialize access` errors on `runbot_host` (both loops write `last_start_loop`): TESTED, fixed by the two hosts.

### Simulated container (`psx_runbot_sim/tools/sim_container.py`)

Interprets the exact command `container.py::_docker_run` passes to Docker, with the volumes mapped to host paths: a small shell (`;`, `&&`, `||`, `if/then/else/fi`, redirections, `$?`) and simulated programs: `odoo-bin` (fake Odoo), `pre-commit`, `pip`, `pg_dump`, `createdb`, `psql`, `zip`, `unzip`, `wget` (reads the parent build's dump from runbot's static folder), `cp`, `mv`, `mkdir`, `rm`, `echo`, `touch`. The fake Odoo:
- reads the real exported sources: manifests (dependency closure), test files (classes, `@tagged`, methods) and selects tests with Odoo's own `odoo/tests/tag_selector.py` loaded from the local Odoo 19 sources;
- writes Odoo 19 formatted text logs and the JSON log (`logs/<step>_logs.json`) through the log config runbot writes (`logconfig.json` referenced by `.odoorc`);
- keeps a fake database registry (installed modules) so that dump → restore → post-install children see the parent's modules;
- detects real problems cheaply (Python syntax errors, malformed XML data files, models without `_description`) and scenario annotations (`# sim: fail|error|flaky|warning|hang|oom|slow`).

### Process generations

Each `psxsim start` writes a run token; every process (web, leader, builder, simulated containers) checks it every 3 s and exits when a newer generation started (`psx_runbot_sim/safety.py::_run_token_watchdog`, `tools/sim_container.py::watchdog`). Reason, TESTED: processes left over from an earlier start (closed terminal, lost supervisor) kept running against the same database; two builders then competed for the same containers and builds failed with "Docker was likely killed". `psxsim reset`/`snapshot` hold a maintenance lock so that the `psxsim run` supervisor does not restart processes during a reset.

### Python packages added to venv-19.0

docker 7.1.0 (runbot imports it at module level; 5.0.3 from runbot's requirements does not import on Python 3.12: `distutils`), unidiff 0.7.3, markdown 3.11.3, matplotlib 3.8.4 (3.6.3 has no Python 3.12 wheel; only used for badges), numpy 1.26.4, pyparsing 3.1.4 (3.3 floods the log with matplotlib deprecation warnings) and their dependencies. No pre-existing package was changed.

### Safety

`psx_runbot_sim/safety.py`: `GIT_ALLOW_PROTOCOL=file` for every process (a remote that is not rewritten fails instead of reaching github.com), a guard on `requests.adapters.HTTPAdapter.send` that refuses any host other than localhost, and the fake Docker client. The only token in the database is the placeholder `sim-placeholder-not-a-token` (needed because `commit.py::CommitStatus._send` skips remotes without a token).

## 2. Leads

1. **file:// remote parses into owner/repo** — holds (READ): `models/repo.py::Remote._compute_base_infos` keeps the last three path segments. Not used: remote names stay `git@github.com:<org>/<repo>` as on psxrunbot and git is redirected with `url.insteadOf`, the same mechanism as psxrunbot's custom git_config view.
2. **GitHub API through one method** — mostly holds (READ): `Remote._github` → `_github_generator` serves `branch.py::Branch._get_pull_info`, `branch.py::Branch._update_branch_infos` (page scan when > 30 PRs), `commit.py::CommitStatus._send`, `upgrade.py` (PR comments), `build_config_codeowner.py` (reviewers). Exceptions that call `make_github_session` directly: `repo.py::Remote.action_check_token`, `team.py::RunbotTeam._fetch_members` (manual buttons). Additional facts: `CommitStatus._send` skips remotes without a token; `CommitStatus._send_to_process` waits until the build is 2 minutes old; statuses are sent by the leader (`leader.py`, if `host.send_status`) or `status.py`.
3. **Webhook → hook time → fetch** — holds, with a detail (TESTED): `controllers/hook.py::Hook.hook` sets the hook time for `push` events, empty payloads, and `pull_request` actions `opened`, `synchronize`, `reopened` only. `closed` (merge), `ready_for_review`, `edited` only call `branch.py::Branch._recompute_infos`; `ready_for_review` then forces a new batch (`bundle._force()`), a merge does not trigger a fetch.
4. **Containers and result files** — holds (TESTED with the simulated container; the result files listed here are the ones the engine read): `container.py` functions are thin wrappers (`docker_run` → `_docker_run`) patched the same way by runbot's own tests (`tests/common.py`). Checkers read `logs/<step>.txt` only (`build_config.py::_check_log`, `_check_error`, `_check_module_loaded`, `_check_build_ended`, `_check_warning`). `logs/<step>_logs.json` is read by `host.py::Host._fetch_local_logs` only if `odoo_log.seek` exists, and `build.py::BuildResult._cmd` writes it only if `--log-config` appears in the exported `odoo/tools/config.py` (`build.py::_parse_config`); otherwise logs come from the logs database. `docker_state` has no wrapper. psxrunbot's `ci/security` is not semgrep (see 4.).
5. **builder.py needs neutralizing** — holds (READ): `builder.py::BuilderClient.loop_turn` calls `_reload_nginx` every turn, `host._docker_update_images` when Dockerfiles change, and `_docker_cleanup`/`_source_cleanup`/`_local_cleanup`/`git_gc` on the second turn; `on_start` starts `tools.py::docker_monitoring_loop` (not patchable from an addon, works against the fake client).
6. **runbot_populate** — not used (READ): it mocks `_git` and `_github` entirely, so no git and no PR flow run. Only useful as a reference for the PR payload shape.
7. **Build reuse keyed on tree hashes** — holds (READ): `batch.py::Batch._create_build` reuses a build with the same `params_id`; params fingerprint includes commit tree hashes (`build.py::BuildParameters._compute_fingerprint`).

## 3. Engine findings

Ordered by impact for the department.

1. **CORRECTED on 2026-11-24, see STORYBOARD V3 UPDATE, section 2, Q1: this reading of the code holds only for a git with the default `a/`/`b/` diff prefixes. psxrunbot's diffs have no prefix, so the step reports findings there. The simulator now runs runbot's git with `diff.noprefix`.** psxrunbot's `ci/security` cannot report a finding. Exported `check_security` step: `patcher_file_path = target_file[:2] if target_file.startswith('b/') else target_file`. unidiff's `target_file` is `b/<path>`, so `[:2]` is always `'b/'`; the path becomes `psae-<client>/b/`, its type (`split('.')[-1]`) is `'psae-<client>/b/'`, in no rule set, and `forbidden_filenames` never matches. TESTED twice: the step run by runbot in the simulator on a PR adding `eval(...)`, `request.params.copy(` and `sudo().search(...)` stays green; the same path logic on the same diff (`psx_runbot_sim/tools/scripts/unidiff_check.py`) gives type `'psae-dunewave/b/'` for every file while the `eval(` line is in the added lines. Fix: `target_file[2:]` (dashboard button "Apply check_security fix (local)" applies it locally). TESTED end to end (`psx_runbot_sim/tools/scripts/stage3c_security_fix.py`): same PR, exported step → `ci/security` success; after the fix and a new commit → new build, `ci/security` error, "Build contains potential security issues" with three findings in `controllers/portal.py` (lines 7, 9, 10: the route with `csrf=False`, `request.params.copy()`, `eval(`). The only red `ci/security` psxrunbot can show is "Limit reached" (TESTED).
2. **Merges into 19.0 are not fetched by their own webhook** (`controllers/hook.py::Hook.hook`: `closed` does not set the hook time). TESTED: after a merge, no 19.0 base batch for 25 s; the next `opened`/`synchronize` on any PR of the repo, or "Request fetch", fetches it. Exception, TESTED: while a release PR `19.0 → main` is open, a merge into 19.0 moves that PR's head, GitHub sends it `synchronize`, and runbot fetches at once.
3. **Dev builds use dependency commits from the client's 19.0 base batch** (`batch.py::Batch._prepare`, match type `base_match`), not the latest heads. TESTED with psae-internal: after a psae-internal PR is merged (not fetched) and then "Request fetch", a new batch on a client dev bundle still uses the old psae-internal commit; only after "Start a new batch" on the client 19.0 (which takes `base_head`) does a new dev batch get the new commit. Same with odoo: TESTED (standard failure stays on dev bundles until the base and then the dev bundle get new batches; a Rebuild reuses the old params, so it keeps the old commit).
4. **`ci/coverage` never reports to the PR.** The trigger has no `repo_ids` (the client repo is only a dependency) and `build.py::BuildResult._github_status` only notifies repos in `trigger.repo_ids` (unless `ci_send_all`). TESTED: manual coverage build started from the slot (`/runbot/batch/slot/<id>/build`), no `ci/coverage` status created. Also READ: the coverage trigger's dependencies (odoo, enterprise, client) do not include psae-internal, so a client depending on psae-internal modules cannot install them in coverage builds (simulated: `UserError ... depends on module "psae_base" ... not available`).
5. **The build errors page is not filled automatically** (READ: `build.py::BuildResult._parse_logs` is only called by the "Parse build logs" server action and `controllers/frontend.py::parse_log`; the export has no automation or cron calling it). TESTED: after "Parse build logs", errors are grouped by fingerprint across bundles (one error listed for 19.0 and a dev bundle in the standard failure scenario).
6. **The export's error regexes are for older Odoo**: filters `Module .+: \d+ failures, \d+ errors` and `At least one test failed when loading the modules.` Odoo 19 logs `N failed, M error(s) of K tests when loading database '<db>'` (`odoo/tests/result.py::OdooTestResult.__str__`, `odoo/service/server.py`), not filtered and containing the database name: one extra build error per failed build. TESTED (3 of 5 errors were these lines).
7. **An empty `split_builds` range turns `ci/psxrunbot` red.** Odoo 19 logs `0 failed, 0 error(s) of 0 tests` as WARNING when no test ran (`odoo/service/server.py`); the child is yellow, the parent yellow, and `_github_status` sends `warn` as `error`. TESTED in the simulator with psae-internal's `->poi,poi->pos_z,pos_z->` on modules that left `poi->pos_z` empty.
8. **Draft PRs leave "(light)" checks on the PR** after "Ready for review": the full checks are added next to `ci/psxrunbot (light)` etc. (statuses are per context, nothing removes the old ones). TESTED.
9. **A branch without the version prefix works when it is a PR**: `branch.py::Branch._update_bundle_id` sets the bundle base from the PR target. TESTED: PR from `fix-invoice-rounding` → bundle `fix-invoice-rounding`, version 19.0, normal builds and checks.
10. **Release PR 19.0 → main** goes to the Dummy bundle and builds nothing, but shows green checks because its head is the 19.0 head commit, whose statuses come from the 19.0 base builds. TESTED.
11. **"Only X out of Y merge base matched"** (`batch.py::Batch._prepare`) compares merge bases of repos of the bundle's own project; with one repo per client project the reference base batch always contains the single merge base, so the warning cannot appear (READ). Not simulated.
12. **Status timing**: `commit.py::CommitStatus._send_to_process` sends statuses only for builds created more than 2 minutes ago (hard-coded), so on psxrunbot PR checks appear at least 2 minutes after the batch starts; builds that finish earlier send their final state without a visible pending phase (TESTED with the delay set to 3 s).
13. **`process_delay = 0` race**: a base batch is prepared as soon as its own repo is fetched (`repo.py::Repo._find_new_commits` calls `batch._process()`), possibly before dependency repos are fetched in the same leader loop → `Missing commit for repo ['enterprise']`, the main trigger is skipped. TESTED (first seed attempt). psxrunbot's 60 s avoids it.
14. **Rapid pushes**: pushes within the process delay are grouped in one batch (last commit only), TESTED. A push while a batch builds creates a new batch and the older one is `skipped`, TESTED; in `batch.py::Batch._skip` its pending builds are skipped ("Newer build found") and builds already testing are only marked `killable` (READ; in the test the older batch's parent build was still `waiting`).
15. **Build reuse**: an empty commit gives a batch whose three slots are `matched` (same params fingerprint, tree hash unchanged). TESTED. "Force all" and "Default" configuration modes also reuse matching builds; "Disable all" creates slots without builds; "Light" uses the Dummy config. TESTED through `/runbot/bundle/<id>/triggers/<mode>` and `/runbot/bundle/<id>/force`.
16. **"Without branch commits"** (`/force?use_base_commits=1`) logs `This batch will use base commits instead of bundle commits` and builds the base commits (here: matched with the 19.0 builds). **Autorebase** (`/force/1`) creates a commit rebased on the 19.0 head (`commit.py::Commit._rebase_on`) and new builds. TESTED.
17. **Pending builds**: a paused builder host keeps new builds `pending` (`runbot_builder/tools.py::RunbotClient.main_loop` skips `loop_turn` when `host.paused`); with one slot builds run one at a time; "Prioritize" lowers `priority_level` by 3600; "Kill" ends a build as `killed` and the check turns red. TESTED.
18. **TLS in links**: runbot builds `https://<host>/runbot/static/...` unless `runbot.use_ssl` is falsy, and an `ir.config_parameter` cannot hold a falsy value (`get_param` returns `value or default`, default True). READ; worked around in the simulator.
19. **Time exceeded** is runbot's own check (`build.py::BuildResult._schedule`, `job_time > min(cpu_limit, runbot_timeout)`): TESTED with the clock skip: `Test post install time exceeded (10087s)`, `Kill build`, result `killed`.
20. **OOM**: runbot flags `oom_killed` from `State.OOMKilled` of the container inspection (`runbot.py::Runbot._docker_check_oom_kills`) while the container exists; the build fails on "No Initiating shutdown found". TESTED with the simulated inspection.

## 4. psxrunbot facts from the export

Export of 2026-11-06, runbot module 19.0.5.18, runbot_cla installed, runbot_merge and runbot_populate not installed. Client project data below comes from the one client project of the export, renamed `psae-dunewave` everywhere in the simulator.

**Projects**: R&D (odoo, enterprise; no triggers), psae-internal and the client project: `process_delay` 60, `use_light_draft` on (`use_light_default` and `use_light_no_pr` off), required group "Runbot/PS group", custom fields `x_ps_office = psae`, `x_running_builds_public = False`, `x_ps_squad` empty.

**Repos and remotes**:

| Repo | Project | modules | mode | Remote | Fetch branches | Fetch PR | Send status |
|---|---|---|---|---|---|---|---|
| odoo | R&D | `-*` | hook | git@github.com:odoo/odoo | yes | no | no |
| enterprise | R&D | `-*` | hook | git@github.com:odoo/enterprise | yes | no | no |
| psae-internal | psae-internal | `-*` | hook | git@github.com:odoo-ps/psae-internal | no | yes | yes |
| client | client | (all) | hook | git@github.com:odoo-ps/psae-<client> | no | yes | yes |

psae-internal and the client repo use an SSH identity file; `enforce_version` and `allow_slashes` on all.

**Triggers** (all: category Default, `version_dependent`, `network_enabled`, `ci_strategy` all, on dev/base/staging, light config **Dummy**, no `starts_after`):

| Trigger | ci_context | repos | dependencies | config | manual | extra |
|---|---|---|---|---|---|---|
| psae-internal | ci/psxrunbot | psae-internal | odoo, enterprise | PS-Default | no | `config_data.dynamic_vars`: `split_builds = ->poi,poi->pos_z,pos_z->`, `ignored_tests` (5 exclusions); module filter `*,-zkteco_biopro_attendance` |
| psae-internal: security | ci/security | psae-internal | – | Security | no | extra slot; same module filter |
| psae-internal: coverage | ci/coverage | – | odoo, enterprise, psae-internal | Coverage | yes | same module filter |
| psae-internal: precommit | ci/precommit | psae-internal | – | Precommit | no | extra slot |
| client | ci/psxrunbot | client | odoo, enterprise, psae-internal | PS-Default | no | `config_data` empty (defaults) |
| client: security | ci/security | client | – | Security | no | extra slot |
| client: coverage | ci/coverage | – | odoo, enterprise, client | Coverage | yes | |
| client: precommit | ci/precommit | client | – | Precommit | no | extra slot |

**Configs and steps**:
- **PS-Default**: one step `ps_dynamic` (type `dynamic`, `break_after_if_ko`, cpu 10000) running `default_dynamic_config`: "Install all" (db `all`, cpu 3600) → "Create at install" (child "Test at install", tags `-post_install` + ignored tests) → "Create post install" (one child per `split_builds` range: restore `all` + "Test post install" with module test tags, `-at_install,-:WebSuite.test_unit_desktop`) → "Create JS suite" (restore + `:WebSuite.test_unit_desktop`) → "Create extra tests" (only if `extra_tests`). Presets `split_1` (`->`, one child, default) to `split_4`.
- **Security**: one Python step `check_security`: skips base bundles, `_check_limits` (commit limit 50, file limit 450 from the step), then regex rules on added lines of `git diff merge_base..commit -- *.py *.xml *.js`: XML001–002, JS001–007, PY001–024 (+PY123 from 15.0), CSV001, forbidden file `odoo/tools/safe_eval.py`. See engine finding 1.
- **Precommit**: Python step `precommit` (cpu 1800) returning a container command for image `odoo:Precommit`: copy each trigger repo, `git init`, `pre-commit run --all-files --show-diff-on-failure`; result from `logs/precommit_failed`.
- **Coverage**: runbot's protected `coverage` step (install_odoo, coverage on, cpu 7000).
- **Dummy** (light): Python step `dummy_noop` that only logs "Draft PR: nothing to run. Mark the PR ready for review to start the full CI."
- Semgrep rules: none (the brief's "ci/security (semgrep)" does not match the export).

**Settings different from code defaults**: `runbot_running_max` 60 (code 5), `db_gc_days` 60 (30), `runbot_workers` 8, `runbot_db_template` template_runbot (template0), `runbot_starting_port` 2500, `runbot_update_frequency` 10, `use_ssl` True, `runbot_fetch_on_start` 0, containers memory/CPU 0 (no limit). Same as defaults: `runbot_timeout` 10000, pending warning/critical 5, `db_gc_days_child` 15, `full_gc_days` 365, `runbot_is_base_regex` `^((master)|(saas-)?\d+\.\d+)$`.

**Custom views**: "psx: git_config base branches only" (adds `fetch = +refs/heads/*.0:refs/<remote>/heads/*.0` when Fetch branches is unticked: base branches fetched, dev branches only through PRs; TESTED: a push on `19.0-<topic>` without PR creates no runbot branch), "psx_runbot_home" (top menu grouped by office prefix with a search box), "runbot.nginx_config_customisation_ps" (running builds need a token cookie unless `x_running_builds_public`), "runbot.build.screenshot" (inactive).

**Automations**: "PS project mush have group" (inactive; refuses projects without group); one automation specific to another client project (not loaded).

**Server actions of note**: "Create PS project" (the department tool: creates the project, a hook repo with an SSH remote and a token, a `ci/psxrunbot` trigger with odoo+enterprise and a manual coverage trigger; it does not set Fetch PR/branches, security, precommit or light config, so those were set later on the existing projects; it contains a GitHub token: not loaded), "Request fetch" (bundle: sets the hook time of its repos; loaded and TESTED), "Force network_enabled to True on triggers", "[EMI] Deactivate project fully", "PS tech dashboard" (not loaded).

**Crons**: "Update RD repos (hook repos)" daily (sets the hook time of the R&D repos: odoo/enterprise are fetched once a day unless something else triggers it; TESTED as the way odoo moves reach the simulator), "GC Commit Link Diffs" daily (runbot's own).

**Hosts**: one leader/assigner (assigned only, 0 workers), three active builders with 8 workers, all sending status.

## 5. Scenario matrix

Trigger column: dashboard = Simulator → Trainer dashboard → Scenario. Scripts are in `psx_runbot_sim/tools/scripts/` (run with `./psxsim exec <script>` while the simulator runs); `smoke.py` is run by `./psxsim test`.

| # | Scenario | How to trigger | What the trainer sees | Status |
|---|---|---|---|---|
| 1 | Happy path | dashboard "Happy path" | webhook delivered (200), bundle `19.0-<topic>`, batch preparing → ready after the process delay, `ci/psxrunbot` (PS-Default + at install / post install / JS suite children), `ci/security`, `ci/precommit`; checks pending then green on the PR page | TESTED (stage1, smoke): 24 s from PR to green checks |
| 2 | Push without a PR | dashboard "Push without a PR" | webhook "not sent", no runbot branch or bundle | TESTED (stage3a, smoke) |
| 3 | Draft PR | dashboard "Draft PR", then "Ready for review" | `ci/psxrunbot (light)` etc. green (Dummy config); after ready: new batch with full configs, full checks added | TESTED (stage3a, smoke) |
| 4 | Rapid pushes | dashboard "Rapid pushes on the last PR" | one batch with the last commit; a push during building → older batch `skipped` | TESTED (stage3a) |
| 5 | Build reuse | dashboard "Empty commit on the last PR" | new batch, all slots `matched` | TESTED (stage3a, smoke) |
| 6 | Failing test | dashboard "Failing test" | `FAIL: TestDiscountRules.test_discount_on_confirm` + traceback to the real file/line; `ci/psxrunbot` red | TESTED (stage2, smoke) |
| 7 | Test error | dashboard "Test error" | `ERROR: ... ValueError: Expected singleton` in a post-install child | TESTED (stage2) |
| 8 | Install Traceback (Python) | dashboard "Install Traceback (Python)" | `Couldn't load module`, `SyntaxError`, `Failed to initialize database`; `ci/precommit` red too | TESTED (stage2, smoke) |
| 9 | Install Traceback (XML) | dashboard "Install Traceback (XML view)" | `ParseError` traceback; `ci/precommit` red (check-xml) | TESTED (stage2) |
| 10 | WARNING line | dashboard "WARNING line" | build yellow, check red | TESTED (stage2, smoke) |
| 11 | Security finding | dashboard "Security finding" | `ci/security` green (finding 1); after "Apply check_security fix (local)" and a new push, findings would be reported | TESTED: green with the exported step; red with three findings after "Apply check_security fix (local)" and a new commit (stage3c). An empty commit after the fix is not enough: the build is reused (same tree) |
| 12 | pre-commit failure | dashboard "pre-commit failure" | `ci/precommit` red, hook list in the step log | TESTED (stage2, smoke) |
| 13 | Limit reached | dashboard "Limit reached" | `ci/security` red: `Limit reached: ... more than 450 modified files (460)` | TESTED (stage2, smoke) |
| 14 | Time exceeded | dashboard "Time exceeded", then "Skip clock" when the child runs | `time exceeded`, `Kill build`, child `killed` | TESTED (stage2); the clock skip is simulated |
| 15 | OOM | dashboard "Out of memory" | child red, `oom_killed`, log ends with `Killed` | TESTED (stage2) |
| 16 | Standard failure | dashboard "Standard failure", then "Start a new batch on client 19.0" | 19.0 base red; new PRs red with the same error; same build error for both bundles | TESTED (stage2) |
| 17 | Own failure vs standard | compare a "Failing test" PR (error only on the dev bundle) with 16 | build errors page: own error listed for one bundle only | TESTED (stage2) |
| 18 | Flaky test | dashboard "Flaky test", then Rebuild on the failing child | red, then green after rebuild | TESTED (stage2, smoke) |
| 19 | Build errors page | dashboard "Parse build logs" | `/runbot/errors` filled, grouped by fingerprint | TESTED (stage2) |
| 20 | Merge into 19.0 | dashboard "Merge the last green PR" | no base batch until the next PR event / "Request fetch"; immediate if a release PR is open | TESTED (stage3a, smoke) |
| 21 | Base batch as reference | after 20, open a PR | dev batch log "Using batch [N] to define missing commits" | TESTED (stage3a) |
| 22 | Dependency update (psae-internal) | dashboard "psae-internal: a PR is merged", "Request fetch", "Start a new batch on client 19.0" | client builds keep the old psae-internal commit until the client 19.0 gets a new batch | TESTED (stage3a) |
| 23 | Dependency update (odoo), lost push webhook | dashboard "Standard failure" / "odoo reverts" | odoo has no webhook: only the daily cron (run from the dashboard) or a forced batch picks it up | TESTED (stage2) |
| 24 | "Only X out of Y merge base matched" | – | – | NOT DONE: cannot occur with one repo per project (finding 11) |
| 25 | Branch without version prefix | dashboard "Branch without version prefix" | normal bundle with version/base 19.0 (from the PR target) | TESTED (stage3b) |
| 26 | Dummy bundle / release PR | dashboard "Release PR 19.0 -> main" | PR in the Dummy bundle, no batch, green checks from 19.0 | TESTED (stage3b, smoke) |
| 27 | Start a new batch / without branch commits / autorebase | bundle page buttons | new batch; warning "will use base commits"; rebased commit | TESTED via the same HTTP routes (stage3b) |
| 28 | Configuration modes | bundle page Default / Light / Force / Disable all | light configs; no builds; matched builds | TESTED via the routes (stage3b) |
| 29 | Rebuild, kill, prioritize | build page / batch page buttons | new build; `killed`; priority moved | TESTED via the routes (stage3b) |
| 30 | Pending builds | dashboard "Pause / resume builder", Speed → builder slots | builds stay pending while paused; one at a time with 1 slot | TESTED (stage3b) |
| 31 | Coverage (manual) | batch page: start the coverage slot | build runs, no `ci/coverage` status; fails on missing psae-internal modules | TESTED (simulated install failure) |
| 32 | Reset | dashboard Reset tab, or `./psxsim reset` | back to the seed in ~2 s (DB + git repos), processes restarted | TESTED (from the dashboard: web back in 4 s) |

The screenshots of runbot pages were not checked visually (no browser in this environment): pages were TESTED for HTTP 200 and the absence of errors (`/runbot`, bundle, batch, build, log files, `/runbot/errors`, simulated PR pages, dashboard), not for appearance.

## 6. Differences from real psxrunbot a viewer could notice

- **Timing**: a container step takes about 6 s (setting), process delay 10 s instead of 60 s, statuses sent 3 s after build creation instead of 120 s. The dashboard's "Use psxrunbot delays" restores 60 s / 120 s.
- **Logs**: generated by the simulated container in Odoo 19 format, from the real module and test sources, but: few modules (about 20 in the fake odoo/enterprise), test timings and query counts are random, pip lines are "Requirement already satisfied", no real test output (only start lines, failures and summaries), the JS suite is one test. Not compared with real psxrunbot logs yet (not provided).
- **Hosts**: `runbot-leader.sim` (leader) and `localhost:8099` (builder, 4 slots); psxrunbot has 3 builders with 8 slots.
- **Links**: links to github.com open the simulated Git host pages (plain pages with the PR, its commit statuses and webhook deliveries; not the GitHub UI). Log and dump links are `http://localhost:8099/...`.
- **Docker**: the "Using Dockerfile Tag odoo:Docker19" link leads to a Dockerfile that was never built; database dumps (`*.zip`) are tiny fake dumps.
- **Clock skip**: builds stopped with the trainer's clock skip have a line "Simulator: clock moved forward by N s" in their log.
- **Projects**: only R&D, psae-internal and `psae-dunewave` exist; the home page groups them under "Dubai" (custom view from the export).
- **Statuses**: commit statuses are shown on the simulated PR page, not as GitHub check runs.
- **Coverage**: the simulated coverage build fails on the missing psae-internal dependency of the invented client; a real client without psae-internal dependencies would not.

## 7. Open questions

For Ahmad:
1. The export contains a GitHub token (server action "Create PS project") and a database password (`runbot.runbot_logdb_uri`). The loader refuses both, but they should be rotated, and `psxrunbot_export.py` should scrub code fields and URIs (it only filters by field name).
2. Real step logs (one passing and one failing per trigger) to align the simulated logs.
3. Is "Parse build logs" run by hand, or does something not captured by the export fill the build errors page?
4. Do odoo/odoo and odoo/enterprise send any webhook to psxrunbot, or is the daily "Update RD repos" cron the only way they are fetched? (The simulator assumes the cron only.)
5. Do some client projects have more than one repository (the only way to see "Only X out of Y merge base matched")?
6. Is the open release PR (19.0 → main) intended as the way merges into 19.0 get fetched?

For the Belgium team:
7. `check_security`: `target_file[:2]` should be `target_file[2:]` (finding 1).
8. Error regexes: add Odoo 19's `N failed, M error(s) of K tests when loading database` filter (finding 6).
9. Coverage triggers have no `repo_ids` (never reported on the PR) and do not depend on psae-internal: intended?
10. Merges into 19.0 are not fetched by their `closed` webhook (runbot behaviour, finding 2): is a push webhook or a cron on PS repos wanted?
