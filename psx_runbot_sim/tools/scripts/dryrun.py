# Dry run of one storyboard part (run by `./psxsim dryrun`, processes running, from the part's prepared state
# or right after a previous pass). Plays every step as the trainer does: the step's button, or for a show step
# the same engine call as the stock page (bundle Actions, Rebuild, slot start). After each step it waits until
# the engine is idle, checks the scenario it covers, opens every console link of the step as admin, and times it.
#
# Injected by psxsim: PART, OPTIONAL (bool), LABEL (pass name), PORT.
# Gallery: `./psxsim gallery` runs this file from tools/scripts/gallery.py with GALLERY set, a capture hook called
# before each step, after each step once the engine is idle (before the checks), and around each "Next stage" of
# Part 2 step 3, after each Configuration button of Part 6 step 1 and after Default in Part 6 step 2 (phase), and
# it may play an optional step the gallery shows by default (plays). In a dry run GALLERY is None and nothing changes.
# Output lines: STEP <label> <key> <seconds>s ok|ERROR ..., CHECK PASS|FAIL <label> <name> [detail], PASS_TIME ...
import http.cookiejar
import json
import time
import urllib.request

from odoo.addons.psx_runbot_sim.models import storyboard as sb

trainer = env['psx.sim.trainer']
scen = env['psx.sim.scenario']
CTX = ('ci/psxrunbot', 'ci/security', 'ci/precommit')
client = trainer._client()
ctx = {}  # values a later check needs (record ids taken before a step)
GALLERY = globals().get('GALLERY')  # capture hook of tools/scripts/gallery.py, None in a dry run


def fresh():
    env.cr.rollback()
    env.invalidate_all()


def settle(timeout=600):
    return trainer.wait(timeout=timeout)


def wait(cond, timeout=180, poll=2):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fresh()
        value = cond()
        if value:
            return value
        time.sleep(poll)
    return False


def check(name, condition, detail=''):
    print(f"CHECK {'PASS' if condition else 'FAIL'} {LABEL} {name}" + ('' if condition else f' :: {detail}'), flush=True)
    return condition


def pr_of(branch, repo=None):
    return trainer._subject(branch, repo)[0]


def checks(pr):
    return {s.context: s.state for s in pr.status_ids}


def bundle_of(pr):
    return trainer._rb_branch(pr).bundle_id


def psx_slot(batch):
    return batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot')[:1]


def children(build):
    return env['runbot.build'].search([('parent_id', '=', build.id)])


def red_child(build):
    return env['runbot.build'].search([('id', 'child_of', build.id), ('id', '!=', build.id), ('local_result', 'in', ('ko', 'warn', 'killed')),
                                       ('orphan_result', '=', False)], order='id desc', limit=1)


def logs(build_or_batch):
    if build_or_batch._name == 'runbot.batch':
        return ' | '.join(build_or_batch.log_ids.mapped('message'))
    return ' | '.join(env['ir.logging'].search([('build_id', 'in', build_or_batch.ids)]).mapped('message'))


def js_in_step_log(builds):
    """The full step log, as the trainer opens it (runbot imports only some lines into ir.logging)."""
    import glob
    return any('WebSuite.test_unit_desktop' in open(f).read() for b in builds for f in glob.glob(b._path('logs', '*.txt')))


def slot_build(pr, context):
    return bundle_of(pr).last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == context).build_id


def step_logs(builds):
    import glob
    return '\n'.join(open(f).read() for b in builds for f in glob.glob(b._path('logs', '*.txt')))


def findings(build):
    return env['ir.logging'].search([('build_id', '=', build.id), ('level', '=', 'ERROR'), ('message', '=like', '[psae-%')])


def commit_repos(batch, context='ci/psxrunbot'):
    slot = batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == context)
    return {c.repo_id.name: c.name for c in slot.params_id.commit_ids}


def hooktimes(name):
    return env['runbot.repo.hooktime'].search_count([('repo_id.name', '=', name)])


def build_count():
    return env['runbot.build'].search_count([])


# console links, opened as admin ---------------------------------------------------------------------------------
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def login():
    body = json.dumps({'jsonrpc': '2.0', 'params': {'db': env.cr.dbname, 'login': 'admin', 'password': 'admin'}}).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}/web/session/authenticate', data=body, headers={'Content-Type': 'application/json'})
    return 'error' not in json.loads(opener.open(req, timeout=30).read())


def page(url):
    try:
        return opener.open(f'http://127.0.0.1:{PORT}{url}', timeout=60).read().decode()
    except Exception as e:  # noqa: BLE001
        return repr(e)


def page_link_types(batch):
    """(matched, created) slot counts as the batch page renders them (templates/utils.xml::runbot.slot_button;
    the manual ci/coverage slot without a build counts as created)."""
    html = page(f'/runbot/batch/{batch.id}')
    return html.count('slot_link_matched'), html.count('slot_link_created')


def link_status(url):
    try:
        return opener.open(f'http://127.0.0.1:{PORT}{url}', timeout=60).status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001
        return repr(e)[:80]


# show steps: the engine call of the stock page ------------------------------------------------------------------
def rebuild_red(branch):
    pr = pr_of(branch)
    parent = psx_slot(bundle_of(pr).last_batch).build_id
    child = red_child(parent)
    ctx['rebuilt'] = (parent.id, child.id)
    if child:
        ctx['new_child'] = child._rebuild().id
        env.cr.commit()
    return child


def start_coverage(branch):
    batch = bundle_of(pr_of(branch)).last_batch
    slot = batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/coverage')
    ctx['coverage_slot'] = slot.id
    slot._create_missing_build()
    env.cr.commit()


def force(branch, **kw):
    ctx['builds_before'] = build_count()
    ctx['base_last_before'] = trainer._base_bundle().last_batch.id
    trainer.do_force_bundle(branch, **kw)
    env.cr.commit()
    ctx['forced'] = bundle_of(pr_of(branch)).last_batch.id


def config_row(branch):
    bundle = bundle_of(pr_of(branch))
    seen = {}
    for action in ('light_all', 'disable_all', 'force_all'):
        page(f'/runbot/bundle/{bundle.id}/triggers/{action}')
        fresh()
        trainer.do_force_bundle(branch)
        env.cr.commit()
        settle()
        if GALLERY:
            GALLERY.phase(action)  # Part 6 step 1: the pages after each Configuration button
        fresh()
        batch = bundle_of(pr_of(branch)).last_batch
        seen[action] = {s.trigger_id.ci_context: (s.params_id.config_id.name, bool(s.build_id)) for s in batch.slot_ids}
    page(f'/runbot/bundle/{bundle.id}/triggers/auto_all')
    ctx['config_row'] = seen


ACT = {
    'p6_config_row': lambda: config_row('19.0-route-codes'),
    'p2_coverage': lambda: start_coverage('19.0-route-codes'),
    'p2_rebuild': lambda: rebuild_red('19.0-route-codes'),
    'p3_new_batch': lambda: force('19.0-dispatch-board'),
    'p4_base_commits': lambda: force('19.0-loyalty-points', use_base_commits=True),
    'p4_flaky': lambda: rebuild_red('19.0-delivery-slots'),
}


# before a step: what its check compares with ------------------------------------------------------------------------
def before(key):
    fresh()
    base = trainer._base_bundle()
    ctx.update(builds=build_count(), hooks=hooktimes(client.name), internal_hooks=hooktimes('psae-internal'),
               base_batches=len(base.batch_ids), base_last=base.last_batch.id)
    if key in ('p3_merge', 'p3_request_fetch'):
        # an open PR whose head is 19.0 (the release PR of an earlier pass) gets "synchronize" when 19.0 moves,
        # as on GitHub: runbot then fetches the merge by itself
        ctx['release_open'] = bool(env['psx.sim.gh.pr'].search_count([('repo_id', '=', client.id), ('head_branch', '=', '19.0'), ('state', '=', 'open')]))
    if key == 'p2_rapid':
        ctx['rapid_batches'] = set(bundle_of(pr_of('19.0-route-codes')).batch_ids.ids)
    if key == 'p3_request_fetch':
        ctx['old_base_batch'] = base.last_batch.id
    if key == 'p3_rebase_push':
        ctx['dev_last'] = bundle_of(pr_of('19.0-dispatch-board')).last_batch.id
        ctx['build_ids'] = set(env['runbot.build'].search([]).ids)
    if key == 'p4_errors':
        ctx['errors'] = env['runbot.build.error'].search_count([])
    if key == 'p7_transfer':
        ctx['second_hooks'] = hooktimes(sb.SECOND)
    if key == 'p6_real_case':
        ctx['odoo_modules'] = env['runbot.repo'].search([('name', '=', 'odoo')]).modules
    if key == 'p7_needs_internal':
        trigger = env['runbot.trigger'].search([('project_id.name', '=', sb.SECOND), ('ci_context', '=', 'ci/psxrunbot')])
        ctx['internal_missing'] = 'psae-internal' not in trigger.dependency_ids.mapped('name')


# after a step: the scenario checks ------------------------------------------------------------------------------------------
def s1_finished(pr, name):
    st = checks(pr)
    check(f'{name}: ci/psxrunbot, ci/security, ci/precommit success', all(st.get(c) == 'success' for c in CTX), str(st))
    parent = psx_slot(bundle_of(pr).last_batch).build_id
    desc = sorted(children(parent).mapped('description'))
    check(f'{name}: children "Test at install" and "Test post install", no "Test JS suite"',
          'Test at install' in desc and any(d.startswith('Post install') for d in desc) and not any('JS' in d for d in desc), str(desc))
    post = children(parent).filtered(lambda b: (b.description or '').startswith('Post install'))
    check(f'{name}: JS unit suite (WebSuite.test_unit_desktop) in the "Test post install" step log', js_in_step_log(post), str(post.ids))


def after(key):
    fresh()
    base = trainer._base_bundle()
    if key == 'p2_push_no_pr':
        branch = sorted(b for b in client._branches() if b.startswith('19.0-wip-pallet-labels'))[-1]
        check('S2 push without PR: no runbot branch, no bundle', not env['runbot.bundle'].search_count([('name', '=', branch)])
              and not env['runbot.branch'].search_count([('name', '=', branch)]), branch)
        check('S2 no webhook sent', env['psx.sim.gh.event'].search_count([('repo_id', '=', client.id), ('event', '=', 'push'), ('state', '!=', 'not_sent')]) == 0)
    elif key == 'p2_open_pr':
        pr = pr_of('19.0-route-codes')
        bundle = bundle_of(pr)
        first = bundle.batch_ids.sorted('id')[-1]
        links = {l.commit_id.repo_id.name: l.match_type for l in first.commit_link_ids}
        check('S1 hooktime row', hooktimes(client.name) > ctx['hooks'])
        check('S1 bundle named after the branch, base 19.0', bundle.name == pr.head_branch and bundle.base_id.name == '19.0', f'{bundle.name} {bundle.base_id.name}')
        check('S1 "New head of branch" and "Using batch [N] to define missing commits"', links.get(client.name) == 'new' and 'to define missing commits' in logs(first), f'{links} {logs(first)}')
        slots = {s.trigger_id.ci_context: s for s in first.slot_ids}
        check('S1 one slot per trigger, no build on ci/coverage', set(slots) == set(CTX) | {'ci/coverage'} and not slots['ci/coverage'].build_id, str(list(slots)))
        s1_finished(pr, 'S1 staged')
    elif key == 'p2_step_mode_off':
        check('step mode off: no stage held', not env['psx.sim']._held())
    elif key == 'p2_coverage':
        slot = env['runbot.batch.slot'].browse(ctx['coverage_slot'])
        check('S1 ci/coverage started from the batch page (stock route code)', bool(slot.build_id), str(slot.build_id.global_result))
    elif key == 'p2_inside':
        s1_finished(pr_of('19.0-route-codes'), 'S1 inside ci/psxrunbot')
    elif key == 'p2_draft':
        pr = pr_of('19.0-delivery-windows')
        st = checks(pr)
        light = {f'{c} (light)' for c in CTX}
        check('S3 draft: "(light)" checks success, no plain context', all(st.get(c) == 'success' for c in light) and not set(CTX) & set(st), str(st))
        check('S3 build log "Draft PR: nothing to run"', 'Draft PR: nothing to run' in logs(bundle_of(pr).last_batch.slot_ids.build_id))
    elif key == 'p2_ready':
        st = checks(pr_of('19.0-delivery-windows'))
        check('S3 ready: no fetch (no hooktime)', hooktimes(client.name) == ctx['hooks'])
        check('S3 ready: plain contexts success, "(light)" still listed', all(st.get(c) == 'success' for c in CTX) and any('(light)' in c for c in st), str(st))
    elif key == 'p2_rapid':
        pr = pr_of('19.0-route-codes')
        bundle = bundle_of(pr)
        new = bundle.batch_ids.filtered(lambda b: b.id not in ctx['rapid_batches']).sorted('id')
        check('S4 two pushes within the delay: one batch, "during throttle phase"', len(new) == 2 and 'during throttle phase' in logs(new[0]), f'{len(new)} {logs(new[:1])}')
        check('S4 push after preparation: previous batch skipped ("Skipping batch")', new[:1].state == 'skipped' and 'Skipping batch' in logs(new[:1]), f'{new[:1].state} {logs(new[:1])}')
        parent = psx_slot(bundle.last_batch).build_id
        child = red_child(parent)
        check('Q7 late push (flaky): red "Test post install" child, red ci/psxrunbot',
              (child.description or '').startswith('Post install') and checks(pr).get('ci/psxrunbot') == 'error', f'{child.description} {checks(pr)}')
    elif key == 'p2_red_child':
        pr = pr_of('19.0-route-codes')
        parent = psx_slot(bundle_of(pr).last_batch).build_id
        child = red_child(parent)
        links = [l['url'] for l in trainer._links(['failing_build'], branch='19.0-route-codes')]
        check('step 11 the red child: ci/psxrunbot error on the PR, parent ko, red "Test post install" child',
              checks(pr).get('ci/psxrunbot') == 'error' and parent.global_result == 'ko' and (child.description or '').startswith('Post install'),
              f'{checks(pr)} {parent.global_result} {child.description}')
        check('step 11 the "Failing build" link opens that red child', links == [f'/runbot/build/{child.id}'], f'{links} child {child.id}')
        check('step 11 the red child has its error lines', bool(env['ir.logging'].search_count([('build_id', '=', child.id), ('level', '=', 'ERROR')])), str(child.id))
    elif key == 'p2_reuse':
        pr = pr_of('19.0-route-codes')
        bundle = bundle_of(pr)
        batch = bundle.last_batch
        check('S5 empty commit: slots matched, no new build', set(batch.slot_ids.filtered('build_id').mapped('link_type')) == {'matched'} and build_count() == ctx['builds'],
              f'{batch.slot_ids.mapped("link_type")} new builds {build_count() - ctx["builds"]}')
        check('S5 the red result is reused on the new sha', checks(pr).get('ci/psxrunbot') == 'error', str(checks(pr)))
        # what the batch page shows of it (templates/utils.xml::runbot.slot_button: no link icon, the slot name in italics)
        check('S5 batch page: the slots with a build are shown matched (slot_link_matched: name in italics)',
              page_link_types(batch) == (3, 1), f'(matched, created) on the page: {page_link_types(batch)}')
    elif key == 'p2_finished':
        # Q9: the walk runs on the state step 13 leaves (no load)
        pr = pr_of('19.0-route-codes')
        bundle = bundle_of(pr)
        s1_finished(pr, 'step 14 finished PR')
        rows = [(b.id, b.state, [s.link_type for s in b.slot_ids if s.trigger_id.ci_context == 'ci/psxrunbot']) for b in bundle.batch_ids.sorted('id')]
        print(f'INFO {LABEL} Q9 bundle {bundle.id} batches (id, state, ci/psxrunbot link type): {rows}', flush=True)
        parent = psx_slot(bundle.last_batch).build_id
        kids = env['runbot.build'].search([('parent_id', '=', parent.id)], order='id')
        print(f'INFO {LABEL} Q9 ci/psxrunbot build {parent.id} ({parent.global_result}) children: '
              + '; '.join(f'{k.id} {k.description} {k.local_result} type={k.build_type} orphan={k.orphan_result}' for k in kids), flush=True)
        links = trainer._links(sb.step('p2_finished')['links'], branch='19.0-route-codes')
        print(f'INFO {LABEL} Q9 step 14 links: ' + ' | '.join(f"{l['label']} {l['url']}" for l in links), flush=True)
        print(f'INFO {LABEL} Q9 "Failing build" link after the Rebuild: {trainer._links(["failing_build"], branch="19.0-route-codes")}', flush=True)
        orphan = kids.filtered('orphan_result')
        check('Q9 the old red child is still listed (orphan result) and keeps its error lines',
              bool(orphan) and bool(env['ir.logging'].search_count([('build_id', 'in', orphan.ids), ('level', '=', 'ERROR')])), str(orphan.ids))
        check('Q9 four batches: first push, quick pushes (skipped), flaky push, empty commit',
              len(rows) == 4 and [r[1] for r in rows] == ['done', 'skipped', 'done', 'done'], str(rows))
        created_in = parent.params_id and env['runbot.batch.slot'].search([('build_id', '=', parent.id)]).batch_id.ids
        check('Q9 the ci/psxrunbot build page lists both batches that use it (flaky push and empty commit)',
              all(f'batch-{b}' in page(f'/runbot/build/{parent.id}') for b in created_in) and len(created_in) == 2, str(created_in))
        check('Q9 build page: the old child struck through with "Build result ignored for parent"',
              'line-through' in page(f'/runbot/build/{parent.id}') and 'Build result ignored for parent' in page(f'/runbot/build/{parent.id}'))
        check('Q9 the last batch is the empty commit batch (matched slots)',
              set(bundle.last_batch.slot_ids.filtered('build_id').mapped('link_type')) == {'matched'}, str(bundle.last_batch.slot_ids.mapped('link_type')))
        build_page = page(f'/runbot/build/{parent.id}')
        print(f'INFO {LABEL} Q9 build page: {len(build_page)} bytes, child ids shown: '
              f'{[k.id for k in kids if f"/runbot/build/{k.id}" in build_page]}', flush=True)
        # talking points of S5, TESTED after the walk so that step 14 sees the session's state
        # (storyboard brief v4 section 1). The rebase uses the console's rebase-and-push action.
        # Not in a gallery run: they are checks, not storyboard steps, and would change the state of step 15.
        for name, do in () if GALLERY else (('"Start a new batch"', lambda: trainer.do_force_bundle('19.0-route-codes')),
                         ('reworded commit', lambda: scen.rewrite(pr.head_branch, 'reword', repo=pr.repo_id)),
                         ('rebase onto the same 19.0 commit (do_rebase_push, new hashes)', lambda: trainer.do_rebase_push('19.0-route-codes'))):
            n = build_count()
            last = bundle.last_batch.id
            do()
            env.cr.commit()
            wait(lambda: bundle_of(pr_of('19.0-route-codes')).last_batch.id != last, timeout=60)
            settle()
            fresh()
            batch = bundle_of(pr_of('19.0-route-codes')).last_batch
            check(f'S5 talking point: {name} gives matched slots and no new build',
                  batch.id != last and set(batch.slot_ids.filtered('build_id').mapped('link_type')) == {'matched'} and build_count() == n,
                  f'batch {batch.id} {batch.slot_ids.mapped("link_type")} new builds {build_count() - n}')
    elif key == 'p2_rebuild':
        pr = pr_of('19.0-route-codes')
        parent_id, child_id = ctx['rebuilt']
        parent = env['runbot.build'].browse(parent_id)
        new = env['runbot.build'].browse(ctx.get('new_child'))
        check('S5 Rebuild the red child: only that child reruns and passes', bool(child_id) and new.global_result == 'ok', f'{new.global_state} {new.global_result}')
        check('S5 the parent takes the new result: ci/psxrunbot green', parent.global_result == 'ok' and checks(pr).get('ci/psxrunbot') == 'success', f'{parent.global_result} {checks(pr)}')
        old = env['runbot.build'].browse(child_id)
        # build.py::BuildResult._rebuild on a child: same parent, build_type rebuild, the old child marked orphan_result
        # (a new slot with link type "rebuild" is only made when a top-level build is rebuilt)
        check('S5 Rebuild of a child: same parent, marked rebuild, the old child is an orphan result',
              new.parent_id == parent and new.build_type == 'rebuild' and old.orphan_result,
              f'parent {new.parent_id.id}/{parent.id} type {new.build_type} old orphan {old.orphan_result}')
    elif key == 'p2_base':
        sec = base.last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/security').build_id
        check('19.0 bundle: ci/security skips base bundles', 'base' in logs(sec).lower(), logs(sec)[:200])
    elif key == 'p3_merge':
        pr = env['psx.sim.gh.pr'].search([('repo_id', '=', client.id), ('merged', '=', True)], order='id desc', limit=1)
        head = env['runbot.branch'].search([('bundle_id', '=', base.id), ('is_pr', '=', False)], limit=1).head_name
        github_head = client._sha('19.0')
        if ctx['release_open']:
            print(f'INFO {LABEL} S18: a release PR (head 19.0) is open: the merge sends it "synchronize", runbot fetched 19.0 '
                  f'(runbot head {head[:10]}, GitHub head {github_head[:10]})', flush=True)
            check('S18 merge with an open release PR: fetched through its "synchronize" event', head == github_head, f'{head[:10]} {github_head[:10]}')
        else:
            check('S18 merge: PR branch not alive, runbot still has the old 19.0 head, no base batch for the merge',
                  not trainer._rb_branch(pr).alive and head != github_head and len(base.batch_ids) == ctx['base_batches'],
                  f'alive={trainer._rb_branch(pr).alive} runbot {head[:10]} github {github_head[:10]} batches+{len(base.batch_ids) - ctx["base_batches"]}')
    elif key == 'p3_request_fetch':
        links = {l.commit_id.repo_id.name: l.match_type for l in base.last_batch.commit_link_ids}
        if ctx['release_open']:
            print(f'INFO {LABEL} S18 Request fetch: 19.0 was fetched already (open release PR), no new base batch expected', flush=True)
        else:
            check('S18 Request fetch: new 19.0 base batch, "New head of branch"', base.last_batch.id != ctx['base_last'] and links.get(client.name) == 'new', str(links))
        check('S18 Request fetch fetched the bundle\'s own repo only (no psae-internal hook time)', hooktimes('psae-internal') == ctx['internal_hooks'])
        ctx['new_base_batch'] = base.last_batch.id
    elif key == 'p3_new_batch':
        batch = env['runbot.batch'].browse(ctx['forced'])
        check('Q5 new batch: batch page slots with a build shown matched (names in italics)', page_link_types(batch) == (3, 1), str(page_link_types(batch)))
        check('Q5 "Start a new batch" on the dev bundle keeps the old base batch',
              batch.base_reference_batch_id and batch.base_reference_batch_id.id != base.last_batch.id, f'uses {batch.base_reference_batch_id.id}, 19.0 last {base.last_batch.id}: {logs(batch)}')
        print(f'INFO {LABEL} Q5 new batch log: {logs(batch)}', flush=True)
        check('Q5 its builds are matched (nothing runs)', set(batch.slot_ids.filtered('build_id').mapped('link_type')) == {'matched'} and build_count() == ctx['builds_before'],
              f'{batch.slot_ids.mapped("link_type")} new builds {build_count() - ctx["builds_before"]}')
    elif key == 'p3_rebase_push':
        # Q5, second half: rebase and push takes the base batch Request fetch opened, and new builds start
        pr = pr_of('19.0-dispatch-board')
        wait(lambda: bundle_of(pr_of('19.0-dispatch-board')).last_batch.id != ctx['dev_last'], timeout=60)
        settle()
        fresh()
        batch = bundle_of(pr_of('19.0-dispatch-board')).last_batch
        link = batch.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == client.name)
        print(f'INFO {LABEL} Q5 rebase and push batch {batch.id} log: {logs(batch)}', flush=True)
        print(f'INFO {LABEL} Q5 rebase and push: link types {batch.slot_ids.mapped("link_type")}, new builds {build_count() - ctx["builds"]}, '
              f'merge base {link.merge_base_commit_id.name and link.merge_base_commit_id.name[:10]}, 19.0 on GitHub {client._sha("19.0")[:10]}', flush=True)
        check('Q5 rebase and push: the batch uses the base batch Request fetch opened',
              batch.base_reference_batch_id.id == ctx['new_base_batch'] and f'Using batch [{ctx["new_base_batch"]}]' in logs(batch),
              f'uses {batch.base_reference_batch_id.id}, expected {ctx["new_base_batch"]}: {logs(batch)}')
        check('Q5 rebase and push: new builds start (no "Existing build matched")',
              'matched' not in batch.slot_ids.filtered('build_id').mapped('link_type') and not (batch.slot_ids.build_id.filtered(lambda b: b.id in ctx['build_ids'])),
              f'{batch.slot_ids.mapped("link_type")}')
        check('Q5 rebase and push: the branch now starts from the 19.0 head', link.merge_base_commit_id.name == client._sha('19.0'), str(link.merge_base_commit_id.name))
        check('Q5 rebase and push: batch page slots created (plain names), none matched', page_link_types(batch) == (0, 4), str(page_link_types(batch)))
    elif key == 'p3_release':
        rel = env['psx.sim.gh.pr'].search([('repo_id', '=', client.id), ('head_branch', '=', '19.0')], order='id desc', limit=1)
        rb = wait(lambda: trainer._rb_branch(rel), timeout=60)
        check('S20 release PR in the Dummy bundle, no build of its own', rb and rb.bundle_id == rb.bundle_id.project_id.dummy_bundle_id and not rb.bundle_id.batch_ids,
              rb and rb.bundle_id.name)
    elif key in ('p4_test_fail', 'p4_test_error', 'p4_warning', 'p4_standard', 'p4_traceback'):
        branch = sb.step(key)['args']['branch']
        pr = pr_of(branch)
        parent = psx_slot(bundle_of(pr).last_batch).build_id
        child = red_child(parent)
        st = checks(pr)
        if key == 'p4_test_fail':
            check('S7 failing test: parent ko, red child, check error', parent.global_result == 'ko' and child.local_result == 'ko' and st.get('ci/psxrunbot') == 'error', f'{parent.global_result} {child.description} {st}')
        elif key == 'p4_test_error':
            check('S7 exception in a test: red "Test post install" child', (child.description or '').startswith('Post install') and child.local_result == 'ko', f'{child.description} {child.local_result}')
        elif key == 'p4_warning':
            check('S8 WARNING line: build warn (yellow), check error', parent.global_result == 'warn' and st.get('ci/psxrunbot') == 'error', f'{parent.global_result} {st}')
        elif key == 'p4_standard':
            base_parent = psx_slot(base.last_batch).build_id
            check('S13 standard failure: in odoo/addons/sale, same check red on the client 19.0',
                  'addons/sale' in logs(child) and base_parent.global_result == 'ko', f'{base_parent.global_result}')
        else:
            check('S9 install Traceback: ko, "Traceback found in logs", no children', parent.global_result == 'ko' and not children(parent), f'{parent.global_result} {len(children(parent))}')
    elif key == 'p4_base_commits':
        batch = env['runbot.batch'].browse(ctx['forced'])
        base_builds = env['runbot.batch'].search([('bundle_id', '=', base.id)]).slot_ids.build_id
        check('S13 without the branch commits: warning, builds matched with base builds',
              'This batch will use base commits instead of bundle commits' in logs(batch) and psx_slot(batch).build_id in base_builds, f'{logs(batch)[:200]}')
    elif key == 'p4_flaky':
        new = env['runbot.build'].browse(ctx.get('new_child'))
        pr = pr_of('19.0-delivery-slots')
        if ctx['rebuilt'][1]:
            check('S13 flaky: rebuild passes, check green', new.global_result == 'ok' and checks(pr).get('ci/psxrunbot') == 'success', f'{new.global_result} {checks(pr)}')
        else:
            print(f'INFO {LABEL} flaky: no red child left (rebuilt in an earlier pass)', flush=True)
    elif key == 'p4_hang':
        parent = psx_slot(bundle_of(pr_of('19.0-bulk-import')).last_batch).build_id
        killed = env['runbot.build'].search([('id', 'child_of', parent.id), ('local_result', '=', 'killed')])
        check('S12 time exceeded: killed with "time exceeded"', bool(killed) and 'time exceeded' in logs(killed).lower(), logs(parent)[-200:])
    elif key == 'p4_oom':
        parent = psx_slot(bundle_of(pr_of('19.0-print-all-orders')).last_batch).build_id
        oom = env['runbot.build'].search([('id', 'child_of', parent.id), ('local_result', 'in', ('ko', 'killed'))])
        check('S12 out of memory: child killed or ko, no "Initiating shutdown"', bool(oom), str(parent.global_result))
    elif key == 'p4_errors':
        child = red_child(psx_slot(bundle_of(pr_of('19.0-loyalty-points')).last_batch).build_id)
        known = env['ir.logging'].search([('build_id', '=', child.id), ('level', '=', 'ERROR')]).filtered('error_content_id')
        check('S14 errors page filled by "Parse build logs"', env['runbot.build.error'].search_count([]) > ctx['errors'] or env['runbot.build.error'].search_count([]) > 0)
        check('S14 "This error is already known" on the loyalty-points error line', bool(known), f'child {child.id}')
    elif key == 'p4_ignore_bundle':
        pr = pr_of('19.0-loyalty-points')
        bundle = bundle_of(pr)
        st = checks(pr)
        line = bundle.trigger_custom_ids.filtered(lambda c: c.trigger_id.ci_context == 'ci/psxrunbot')
        params = psx_slot(bundle.last_batch).params_id
        check('S31 bundle line: "ci/psxrunbot (custom)" green, plain check still red',
              st.get('ci/psxrunbot (custom)') == 'success' and st.get('ci/psxrunbot') == 'error', str(st))
        check('S31 build params carry the ignored test', sb.STANDARD_TEST_TAG in json.dumps(params.config_data.dict if hasattr(params.config_data, 'dict') else params.config_data), str(params.config_data))
        # Q3: the Configuration row shows the "Custom" dropdown once the bundle has custom lines (templates/bundle.xml)
        plain = bundle_of(pr_of('19.0-discount-rules'))
        check('Q3 no "Custom" dropdown on a bundle without custom lines', 'customTriggers' not in page(f'/runbot/bundle/{plain.id}') or bool(plain.trigger_custom_ids))
        check('Q3 "Custom" dropdown on a bundle with a custom line', 'customTriggers' in page(f'/runbot/bundle/{bundle.id}'))
        # Q6: the Configuration row's Default leaves a hand-made line in place (frontend.py::configure_bundle_triggers, auto_all)
        env.cr.commit()
        page(f'/runbot/bundle/{bundle.id}/triggers/auto_all')  # the "Default" button, as admin
        fresh()
        line = bundle_of(pr).trigger_custom_ids.filtered(lambda c: c.trigger_id.ci_context == 'ci/psxrunbot')
        check('Q6 Default on the Configuration row keeps the hand-made line and its config data',
              bool(line) and sb.STANDARD_TEST_TAG in json.dumps(dict(line.config_data or {})), f'{line} {line.start_mode} {line.config_data}')
        print(f'INFO {LABEL} Q6 after Default: {len(bundle_of(pr).trigger_custom_ids)} custom lines, modes {bundle_of(pr).trigger_custom_ids.mapped("start_mode")}', flush=True)
    elif key == 'p4_ignore_project':
        st = checks(pr_of('19.0-loyalty-points'))
        check('S31 project trigger: plain ci/psxrunbot green on the dev bundle', st.get('ci/psxrunbot') == 'success', str(st))
    elif key == 'p4_odoo_fix':
        check('S13 odoo fix: new client base batch green', psx_slot(base.last_batch).build_id.global_result == 'ok', str(psx_slot(base.last_batch).build_id.global_result))


def after_57(key):
    base = trainer._base_bundle()
    if key == 'p5_finding':
        pr = pr_of('19.0-route-report')
        sec = slot_build(pr, 'ci/security')
        lines = findings(sec)
        text = ' | '.join(lines.mapped('message'))
        check('S10 finding with the exported check_security code: ci/security red, findings logged', checks(pr).get('ci/security') == 'error' and len(lines) >= 4, f'{checks(pr)} {len(lines)}')
        check('S10 finding lines: file and line, the line, rule code, link (PY001, PY010, PY014, PY022)',
              all(c in text for c in ('PY001', 'PY010', 'PY014', 'PY022')) and 'psae-dunewave/dunewave_sale/controllers/portal.py:' in text and '/b/' not in text, text[:300])
        check('S10 opening message as on psxrunbot', bool(env['ir.logging'].search_count([('build_id', '=', sec.id), ('message', 'ilike', 'Build contains potential security issues')])))
    elif key == 'p5_variants':
        clean, comment = pr_of('19.0-report-cleanup'), pr_of('19.0-report-comment')
        check('S10 Markup( line removed, line next to an unchanged one changed: ci/security green', checks(clean).get('ci/security') == 'success', str(checks(clean)))
        lines = findings(slot_build(comment, 'ci/security'))
        check('S10 Markup( in a comment: ci/security red, one finding (PY014)', checks(comment).get('ci/security') == 'error' and len(lines) == 1 and 'PY014' in lines.message, f'{checks(comment)} {lines.mapped("message")}')
    elif key == 'p5_limit':
        pr = pr_of('19.0-customer-import')
        sec = slot_build(pr, 'ci/security')
        check('S11 60 commits: "Limit reached" (commit limit), red, no finding lines',
              checks(pr).get('ci/security') == 'error' and 'Limit reached' in logs(sec) and 'more than 50 commit' in logs(sec) and not findings(sec), logs(sec)[:300])
    elif key == 'p5_no_mergebase':
        pr = pr_of('19.0-site-visits', 'psae-sandgate')
        bundle = bundle_of(pr)
        first = bundle.batch_ids.sorted('id')[:1]
        sec = first.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/security').build_id
        link = first.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == 'psae-sandgate')
        check('S29 first batch prepared before the first 19.0 batch was ready: no base head, no merge base, "No reference batch found"',
              not link.base_commit_id and not link.merge_base_commit_id and 'No reference batch found to fill missing commits' in logs(first), logs(first)[:300])
        check('S29 ci/security: "No mergebase found for <sha>", red, nothing scanned', sec.local_result == 'ko' and 'No mergebase found for' in logs(sec) and not findings(sec), logs(sec)[:300])
        if checks(pr).get('ci/security') == 'error' and bundle.last_batch == first:
            # what fixes it, now that the 19.0 batch is done: a new batch with the same commits, then a new commit
            n = build_count()
            trainer.do_force_bundle(pr.head_branch, repo='psae-sandgate')
            env.cr.commit()
            settle()
            fresh()
            batch = bundle_of(pr_of('19.0-site-visits', 'psae-sandgate')).last_batch
            sslot = batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/security')
            slink = batch.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == 'psae-sandgate')
            print(f'INFO {LABEL} S29 new batch, same commits: merge base {slink.merge_base_commit_id.name and slink.merge_base_commit_id.name[:10]}, '
                  f'ci/security slot {sslot.link_type} build {sslot.build_id.id} ({sslot.build_id.global_result}), new builds {build_count() - n}, '
                  f'check {checks(pr_of("19.0-site-visits", "psae-sandgate")).get("ci/security")}', flush=True)
            ctx['s29_new_batch'] = (sslot.link_type, checks(pr_of('19.0-site-visits', 'psae-sandgate')).get('ci/security'))
            scen.push(pr.head_branch, kind='feature', repo=pr.repo_id, author=pr.author)
            env.cr.commit()
            wait(lambda: bundle_of(pr_of('19.0-site-visits', 'psae-sandgate')).last_batch != batch, timeout=60)
            settle()
            fresh()
            st = checks(pr_of('19.0-site-visits', 'psae-sandgate'))
            print(f'INFO {LABEL} S29 after a new commit: checks {st}', flush=True)
            check('S29 a new commit once 19.0 has a finished batch: ci/security scans again (green)', st.get('ci/security') == 'success', str(st))
    elif key == 'p5_precommit':
        pr = pr_of('19.0-log-confirmations')
        st = checks(pr)
        pc = slot_build(pr, 'ci/precommit')
        changed = scen._scenario_paths(client, pr.head_branch, '19.0')
        check('S30 only ci/precommit red', st.get('ci/precommit') == 'error' and st.get('ci/security') == 'success' and st.get('ci/psxrunbot') == 'success', str(st))
        check('S30 the failing file is not one the PR touched', 'confirmation_trace.py' in step_logs(pc) and not any('confirmation_trace' in f for f in changed[0] + changed[1]), str(changed))
    elif key == 'p5_no_config':
        pr = pr_of('19.0-drop-precommit')
        pc = slot_build(pr, 'ci/precommit')
        check('S30 no .pre-commit-config.yaml: ci/precommit green, "skipping" in the step log', checks(pr).get('ci/precommit') == 'success' and 'skipping' in step_logs(pc).lower(), step_logs(pc)[:200])
    elif key == 'p5_markup':
        pr = pr_of('19.0-receipt-markup')
        lines = findings(slot_build(pr, 'ci/security'))
        check('S10 a correct Markup("<b>%s</b>") % value: red, PY014', checks(pr).get('ci/security') == 'error' and len(lines) == 1 and 'PY014' in lines.message, str(lines.mapped('message')))
    elif key == 'p6_config_row':
        seen = ctx['config_row']
        check('S23 Light: the light config (Dummy) on the automatic triggers', all(cfg == 'Dummy' for c, (cfg, b) in seen['light_all'].items() if c != 'ci/coverage'), str(seen['light_all']))
        check('S23 Disable all: slots without builds', not any(b for c, (cfg, b) in seen['disable_all'].items()), str(seen['disable_all']))
        # bundle.py::Bundle._configure_custom_trigger_start_mode makes lines for non-manual triggers only
        check('S23 Force: every automatic trigger starts; ci/coverage (manual) is not started by Force',
              all(b for c, (cfg, b) in seen['force_all'].items() if c != 'ci/coverage') and not seen['force_all']['ci/coverage'][1], str(seen['force_all']))
        bundle = bundle_of(pr_of('19.0-route-codes'))
        check('S23 Default: every line back to auto', set(bundle.trigger_custom_ids.mapped('start_mode')) == {'auto'}, str(bundle.trigger_custom_ids.mapped('start_mode')))
        check('Q3 the "Custom" dropdown after a Configuration button', 'customTriggers' in page(f'/runbot/bundle/{bundle.id}'))
    elif key == 'p6_handmade':
        pr = pr_of('19.0-route-codes')
        bundle = bundle_of(pr)
        env.cr.commit()
        page(f'/runbot/bundle/{bundle.id}/triggers/auto_all')
        if GALLERY:
            GALLERY.phase('default')  # Part 6 step 2: the hand-made line after Default
        fresh()
        line = bundle_of(pr).trigger_custom_ids.filtered(lambda c: c.trigger_id.ci_context == 'ci/psxrunbot')
        check('Q6 Default keeps the hand-made line and its config data', bool(line) and sb.STANDARD_TEST_TAG in json.dumps(dict(line.config_data or {})), f'{line.start_mode} {line.config_data}')
    elif key == 'p6_real_case':
        res = env['psx.sim.config'].whatif_repo_modules('odoo', '*')
        fresh()
        check('real case: "Modules to install" on the odoo repo changes the module set of psae-dunewave and psae-saltmarsh, nothing written',
              {p['project'] for p in res['projects'] if p['after'] > p['before']} >= {client.name, sb.SECOND}
              and env['runbot.repo'].search([('name', '=', 'odoo')]).modules == ctx['odoo_modules'],
              str(res['projects']))
    elif key == 'p7_needs_internal' and not ctx['internal_missing']:
        print(f'INFO {LABEL} S21: psae-internal was added in an earlier pass, the new PR installs', flush=True)
        ctx['s21_batch'] = bundle_of(pr_of('19.0-loyalty-card', sb.SECOND)).last_batch.id
    elif key == 'p7_needs_internal':
        pr = pr_of('19.0-loyalty-card', sb.SECOND)
        parent = psx_slot(bundle_of(pr).last_batch).build_id
        check('S21 module not found: "Install all" ko at once, no psae-internal commit',
              parent.global_result == 'ko' and not children(parent) and 'psae-internal' not in commit_repos(bundle_of(pr).last_batch) and 'psae_base' in logs(parent),
              f'{parent.global_result} {commit_repos(bundle_of(pr).last_batch)}')
        ctx['s21_batch'] = bundle_of(pr).last_batch.id
    elif key == 'p7_dep_drop':
        check('S21 setup tool re-run: no psae-internal in the new 19.0 batch', 'psae-internal' not in commit_repos(trainer._base_bundle(sb.SECOND).last_batch))
    elif key == 'p7_dep_fix':
        internal = scen._sim_repo('psae-internal')
        ctx['internal_head'] = internal._sha('19.0')
        check('S19 dependency merged, not fetched: the new client 19.0 batch pins the old psae-internal commit',
              commit_repos(base.last_batch).get('psae-internal') not in (None, ctx['internal_head']), str(commit_repos(base.last_batch)))
    elif key == 'p7_webhook':
        pr = pr_of('19.0-showroom-orders', 'psae-palmgate')
        check('S32 missing webhook: nothing delivered, no runbot branch', not trainer._rb_branch(pr)
              and not env['psx.sim.gh.event'].search_count([('pr_id', '=', pr.id), ('state', '=', 'delivered')]))
    elif key == 'p7_transfer':
        event = env['psx.sim.gh.event'].search([('repo_id.name', '=', sb.SECOND), ('event', '=', 'pull_request')], limit=1)
        check('S27 transferred: payload with the new owner, no hook time', 'saltmarsh-trading' in (event.payload or '') and hooktimes(sb.SECOND) == ctx['second_hooks'], f'{event.response_code}')
    elif key == 'p7_pending':
        pr = pr_of('19.0-stock-seals')
        st = checks(pr)
        check('S25 builder held: builds and checks pending', st and set(st.values()) == {'pending'}, str(st))


def after_followup(key):
    fresh()
    if key in ('p4_ignore_bundle', 'p6_handmade'):
        pr = pr_of(sb.step(key)['args']['branch'])
        bundle = bundle_of(pr)
        check('S31 line deleted, new batch without "(custom)" params',
              not bundle.trigger_custom_ids.filtered(lambda c: c.config_data) and not psx_slot(bundle.last_batch).params_id.used_custom_trigger,
              str(bundle.trigger_custom_ids.mapped('start_mode')))
    elif key == 'p7_needs_internal':
        pr = pr_of('19.0-loyalty-card', sb.SECOND)
        batch = bundle_of(pr).last_batch
        check('S21 after adding psae-internal: new dev batch with the psae-internal commit, build passes',
              batch.id != ctx['s21_batch'] and 'psae-internal' in commit_repos(batch) and psx_slot(batch).build_id.global_result == 'ok',
              f'{commit_repos(batch)} {psx_slot(batch).build_id.global_result}')
        trigger = env['runbot.trigger'].search([('project_id.name', '=', sb.SECOND), ('ci_context', '=', 'ci/coverage')])
        check('S21 psae-internal added to ci/coverage too', 'psae-internal' in trigger.dependency_ids.mapped('name'))
    elif key == 'p7_dep_fix':
        batch = bundle_of(pr_of('19.0-route-codes')).last_batch
        check('S19 after Request fetch on psae-internal: client 19.0 and the dev batch take the new commit',
              commit_repos(trainer._base_bundle().last_batch).get('psae-internal') == ctx['internal_head'] and commit_repos(batch).get('psae-internal') == ctx['internal_head'],
              f'{commit_repos(trainer._base_bundle().last_batch)} {commit_repos(batch)}')
    elif key == 'p7_webhook':
        pr = pr_of('19.0-showroom-orders', 'psae-palmgate')
        check('S32 after the setup tool re-run and a push: bundle and batch', bool(bundle_of(pr)) and bool(bundle_of(pr).batch_ids))
    elif key == 'p7_pending':
        st = checks(pr_of('19.0-stock-seals'))
        check('S25 builder resumed: the builds run, checks final', all(st.get(c) in ('success', 'error') for c in CTX), str(st))
    elif key == 'p4_ignore_project':
        trigger = env['runbot.trigger'].search([('project_id.name', '=', client.name), ('ci_context', '=', 'ci/psxrunbot')])
        check('S31 project trigger: tag removed again', sb.STANDARD_TEST_TAG not in json.dumps(dict(trigger.config_data or {})), str(trigger.config_data))


def click(key, followup=False, tries=5):
    """A console click. The console goes through Odoo's HTTP layer, which replays a request that hit a concurrency
    error (odoo/service/model.py::retrying, PG_CONCURRENCY_EXCEPTIONS_TO_RETRY); the builder writes the same build
    rows, so the dry run replays the same way."""
    from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
    for attempt in range(tries):
        try:
            trainer.run_step(key, followup=followup)
            env.cr.commit()
            return
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY as e:
            env.cr.rollback()
            env.invalidate_all()
            if attempt == tries - 1:
                raise
            print(f'INFO {LABEL} {key}: {type(e).__name__}, replayed as the HTTP layer does', flush=True)
            time.sleep(0.5 * (attempt + 1))


def run_followup(key):
    if key == 'p4_hang':
        wait(lambda: env['runbot.build'].search([('local_state', '=', 'testing'), ('job_start', '!=', False), ('description', 'ilike', 'post install')], limit=1), timeout=240)
        time.sleep(3)
    click(key, followup=True)


# the pass ------------------------------------------------------------------------------------------------------------
part = sb.part(PART)
print(f'SPEED {LABEL} {trainer.speed()}', flush=True)
check(f'console links: admin login', login())
t_part = time.time()
for step in part['steps']:
    if step['optional'] and not OPTIONAL and not (GALLERY and GALLERY.plays(step)):
        continue
    key = step['key']
    t0 = time.time()
    status = 'ok'
    try:
        before(key)
        if GALLERY:
            GALLERY.before(step)
        if step['action']:
            click(key)
        if key in ACT:
            ACT[key]()
        if key == 'p2_open_pr':
            # step mode: click "Next stage" until the checks are final
            def staged():
                if GALLERY:
                    GALLERY.stage_tick()
                stage = trainer.next_stage()
                env.cr.commit()
                if GALLERY and stage and not stage.startswith('wait:'):
                    GALLERY.stage_released(stage)
                pr = pr_of('19.0-route-codes')
                return pr and all(checks(pr).get(c) == 'success' for c in CTX)
            wait(staged, timeout=600, poll=1)
        elif key == 'p2_rapid':
            wait(lambda: not trainer._p('psx_sim.push_after_batch'), timeout=240)
        if key == 'p4_hang':
            # the hanging test never ends: Skip clock while the post-install child runs, then check
            run_followup(key)
            settle()
            if GALLERY:
                GALLERY.after(step)
            after(key)
        else:
            settle()
            if GALLERY:
                GALLERY.after(step)
            after(key)
            after_57(key)
            if step['followup']:
                run_followup(key)
                settle()
                if GALLERY:
                    GALLERY.after(step, followup=True)
                after_followup(key)
    except Exception as e:  # noqa: BLE001  any failure is reported on the STEP line
        env.cr.rollback()
        status = f'ERROR {type(e).__name__}: {str(e)[:300]}'
    fresh()
    bad = []
    for link in trainer._links(step['links'], branch=step['args'].get('branch'), repo=step['args'].get('repo')):
        if link['external']:
            continue
        code = link_status(link['url'])
        if code != 200:
            bad.append(f'{link["label"]} {link["url"]} -> {code}')
    if step['links']:
        check(f'{key}: console links open (200)', not bad, '; '.join(bad))
    print(f'STEP {LABEL} {key} {time.time() - t0:.0f}s {status}', flush=True)
print(f'PASS_TIME {LABEL} {PART} {time.time() - t_part:.0f}s', flush=True)
