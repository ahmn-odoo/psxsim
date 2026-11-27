# End-to-end acceptance checks (run by `./psxsim test`: processes running, seed state).
# Scenario ids are those of the brief (section 8). Every check reads records produced by the stock engine
# after driving the simulator like a developer or a trainer would; nothing is written by hand.
# Each check prints PASS/FAIL; the script ends with "ACCEPTANCE RESULT: <passed>/<total>".
import time

t0 = time.time()
results = []
trainer = env['psx.sim.trainer']
scen = env['psx.sim.scenario']
sim = env['psx.sim']
client = scen._client_repo()
CTX = ('ci/psxrunbot', 'ci/security', 'ci/precommit')
LIGHT = tuple(c + ' (light)' for c in CTX)


def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)


def check(name, condition, detail=''):
    results.append((name, bool(condition)))
    log(f'{"PASS" if condition else "FAIL"} {name} {detail if not condition else ""}')


def fresh():
    env.cr.rollback()
    env.invalidate_all()


def settle(timeout=600):
    ok = trainer.wait(timeout=timeout)
    fresh()
    if not ok:
        log(f'   engine still busy: {trainer._busy()}')
    return ok


def wait(cond, timeout=120):
    start = time.time()
    while time.time() - start < timeout:
        fresh()
        res = cond()
        if res:
            return res
        time.sleep(1)
    fresh()
    return False


def pr_of(branch, repo=None):
    return trainer._pr(branch, repo, state=None)


def checks(pr):
    return {s.context: s.state for s in env['psx.sim.gh.pr'].browse(pr.id).status_ids}


def rb_branch(pr):
    return trainer._rb_branch(pr)


def batch_logs(batch):
    return ' | '.join(batch.log_ids.mapped('message'))


def hooktimes(repo_name):
    return env['runbot.repo.hooktime'].search_count([('repo_id.name', '=', repo_name)])


base = trainer._base_bundle()

# S1 happy path, stage by stage (step mode) ---------------------------------------------------------------
trainer.run_step('p2_step_mode')
before_hooks = hooktimes(client.name)
trainer.run_step('p2_open_pr')
env.cr.commit()
pr1 = pr_of('19.0-route-codes')
time.sleep(4)
fresh()
tl = trainer.timeline()
check('S1 step mode: webhook held, nothing reached runbot', tl['stages'][0]['state'] == 'held' and hooktimes(client.name) == before_hooks and not rb_branch(pr1), str(tl['stages'][0]))
order = []
for expected in ('webhook', 'fetch', 'batch', 'checks', 'builds', 'checks'):
    def _next():
        stage = trainer.next_stage()
        env.cr.commit()
        return stage if stage and not stage.startswith('wait:') else False
    released = wait(_next, timeout=90)
    env.cr.commit()
    order.append(released)
    if expected == 'webhook':
        wait(lambda: hooktimes(client.name) > before_hooks, timeout=30)
        check('S1 webhook: a runbot.repo.hooktime row', hooktimes(client.name) > before_hooks)
        time.sleep(6)
        fresh()
        check('S1 fetch held: no runbot branch yet', not rb_branch(pr1))
    elif expected == 'fetch':
        wait(lambda: rb_branch(pr1).bundle_id, timeout=60)
        branch = rb_branch(pr1)
        check('S1 PR branch in bundle 19.0-route-codes with forced base 19.0',
              branch.bundle_id.name == '19.0-route-codes' and branch.bundle_id.defined_base_id.name == '19.0', f'{branch.bundle_id.name} / {branch.bundle_id.defined_base_id.name}')
        time.sleep(int(sim._param('psx_sim.process_delay')) + 6)
        fresh()
        check('S1 batch held: still preparing', rb_branch(pr1).bundle_id.last_batch.state == 'preparing')
    elif expected == 'batch':
        wait(lambda: rb_branch(pr1).bundle_id.last_batch.state != 'preparing', timeout=90)
        batch1 = rb_branch(pr1).bundle_id.last_batch
        links = {l.commit_id.repo_id.name: l.match_type for l in batch1.commit_link_ids}
        check('S1 one batch, commit link "New head of branch"', len(rb_branch(pr1).bundle_id.batch_ids) == 1 and links.get(client.name) == 'new', str(links))
        check('S1 batch log "Using batch [N] to define missing commits"', 'to define missing commits' in batch_logs(batch1), batch_logs(batch1))
        slots = {s.trigger_id.ci_context: s for s in batch1.slot_ids}
        check('S1 one slot per active trigger, link type created',
              set(slots) == {'ci/psxrunbot', 'ci/security', 'ci/precommit', 'ci/coverage'} and all(slots[c].link_type == 'created' for c in CTX), str({c: s.link_type for c, s in slots.items()}))
        check('S1 no build on the manual ci/coverage slot', not slots['ci/coverage'].build_id)
        time.sleep(4)
        fresh()
        check('S1 checks held: statuses exist in runbot, none on GitHub', not checks(pr1) and env['runbot.commit.status'].search_count([('commit_id.name', '=', pr1.head_sha)]) > 0, str(checks(pr1)))
    elif expected == 'checks' and order.count('checks') == 1:
        st = wait(lambda: set(checks(pr1)) >= set(CTX) and checks(pr1), timeout=60) or checks(pr1)
        check('S1 statuses pending first', st and all(st.get(c) == 'pending' for c in CTX), str(st))
    elif expected == 'builds':
        wait(lambda: rb_branch(pr1).bundle_id.last_batch.state == 'done', timeout=300)
        check('S1 batch done', rb_branch(pr1).bundle_id.last_batch.state == 'done', rb_branch(pr1).bundle_id.last_batch.state)
        parent = rb_branch(pr1).bundle_id.last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot').build_id
        children = env['runbot.build'].search([('parent_id', '=', parent.id)])
        descriptions = sorted(children.mapped('description'))
        check('S1 ci/psxrunbot children (PS-Default live shape): "Test at install" and "Test post install", no "Test JS suite"',
              'Test at install' in descriptions and any(d.startswith('Post install') for d in descriptions)
              and not any('JS' in d for d in descriptions), str(descriptions))
        post = children.filtered(lambda b: (b.description or '').startswith('Post install'))
        # the full step log (runbot imports only some lines into ir.logging)
        import glob
        js = [f for b in post for f in glob.glob(b._path('logs', '*.txt')) if 'WebSuite.test_unit_desktop' in open(f).read()]
        check('S1 the JS unit suite runs inside "Test post install" (step log)', bool(js), str(post.ids))
    else:
        st = wait(lambda: all(checks(pr1).get(c) == 'success' for c in CTX) and checks(pr1), timeout=120) or checks(pr1)
        check('S1 statuses success for ci/psxrunbot, ci/security, ci/precommit', st and all(st.get(c) == 'success' for c in CTX), str(st))
check('S1 "Next stage" order', order == ['webhook', 'fetch', 'batch', 'checks', 'builds', 'checks'], str(order))
trainer.run_step('p2_step_mode_off')
env.cr.commit()
check('step mode off: no hold left, builder running', not sim._held() and not env['runbot.host'].search([('paused', '=', True)]))

# S2 push without PR, S3 draft, S7/S8/S9/S10/S11 failures: opened together ---------------------------------------------
trainer.run_step('p2_push_no_pr')
events_before = env['psx.sim.gh.event'].search_count([('state', '=', 'delivered')])
trainer.run_step('p2_draft')
prs = {'draft': pr_of('19.0-delivery-windows')}
for key, kind in [('test_fail', 'test_fail'), ('warning', 'warning'), ('traceback', 'install_traceback'), ('precommit', 'precommit'),
                  ('limit', 'limit'), ('flaky', 'flaky'), ('security', 'security')]:
    trainer.do_open_pr(f'19.0-acc-{key.replace("_", "-")}', kind=kind, author='omar-dw')
    prs[key] = trainer._focus()
env.cr.commit()
settle(900)
check('S2 push without PR: no runbot branch, no bundle', not env['runbot.branch'].search([('name', '=', '19.0-wip-pallet-labels')])
      and not env['runbot.bundle'].search([('name', '=', '19.0-wip-pallet-labels')]))
check('S2 push without PR: no webhook sent', env['psx.sim.gh.event'].search_count([('summary', 'like', '19.0-wip-pallet-labels'), ('state', '!=', 'not_sent')]) == 0)
st = checks(prs['draft'])
check('S3 draft: light config, "(light)" contexts only', all(st.get(c) == 'success' for c in LIGHT) and not any(c in st for c in CTX), str(st))
draft_bundle = rb_branch(prs['draft']).bundle_id
check('S3 draft: build uses the light config', set(draft_bundle.last_batch.slot_ids.filtered('build_id').mapped('params_id.config_id.name')) == {'Dummy'},
      str(draft_bundle.last_batch.slot_ids.mapped('params_id.config_id.name')))
expected = {
    'test_fail': {'ci/psxrunbot': 'error'},
    'warning': {'ci/psxrunbot': 'error'},
    'traceback': {'ci/psxrunbot': 'error', 'ci/precommit': 'error'},
    'precommit': {'ci/precommit': 'error', 'ci/psxrunbot': 'success'},
    'limit': {'ci/security': 'error'},
    'flaky': {'ci/psxrunbot': 'error'},
}
labels = {'test_fail': 'S7 failing test: status error', 'warning': 'S8 WARNING line: status error', 'traceback': 'S9 install Traceback: status error',
          'precommit': 'pre-commit failure: only ci/precommit red', 'limit': 'S11 Limit reached: ci/security error', 'flaky': 'S13 flaky: first run red'}
for key, want in expected.items():
    st = checks(prs[key])
    check(labels[key], all(st.get(c) == v for c, v in want.items()), str(st))
builds = lambda key: rb_branch(prs[key]).bundle_id.last_batch.all_build_ids
check('S7 build ko', 'ko' in builds('test_fail').mapped('global_result'), str(builds('test_fail').mapped('global_result')))
check('S8 build warn (yellow)', 'warn' in builds('warning').mapped('global_result'), str(builds('warning').mapped('global_result')))
tb_logs = env['ir.logging'].search([('build_id', 'in', builds('traceback').ids), ('message', 'ilike', 'Traceback')], limit=1)
check('S9 "Traceback found in logs" on the build', bool(tb_logs))
limit_logs = env['ir.logging'].search([('build_id', 'in', builds('limit').ids), ('message', 'ilike', 'Limit reached')], limit=1)
check('S11 "Limit reached" log', bool(limit_logs))
st = checks(prs['security'])
check('S10 security finding with the exported step, unmodified: ci/security error', st.get('ci/security') == 'error', str(st))
finding = env['ir.logging'].search([('build_id', 'in', builds('security').ids), ('level', '=', 'ERROR'), ('message', '=like', '[psae-dunewave/%PY001%')], limit=1)
check('S10 finding logged with file, line and rule code (no b/ prefix: git diff.noprefix, as on psxrunbot)', bool(finding))

# S3 ready for review: new batch without fetch -------------------------------------------------------------------------
hooks = hooktimes(client.name)
batches = len(draft_bundle.batch_ids)
trainer.run_step('p2_ready')
env.cr.commit()
settle()
st = checks(prs['draft'])
check('S3 ready for review: no hook time recorded (no fetch)', hooktimes(client.name) == hooks)
check('S3 ready for review: new batch, full config, plain contexts', len(draft_bundle.batch_ids) == batches + 1 and all(st.get(c) == 'success' for c in CTX), str(st))

# S13 flaky: rebuild --------------------------------------------------------------------------------------------------------
flaky_child = builds('flaky').filtered(lambda b: b.parent_id and b.local_result == 'ko')[:1]
new_child = flaky_child._rebuild()
env.cr.commit()
settle()
check('S13 flaky: rebuild passes, check turns green', env['runbot.build'].browse(new_child.id).global_result == 'ok' and checks(prs['flaky']).get('ci/psxrunbot') == 'success',
      str(checks(prs['flaky'])))

# S5 reuse, S4 rapid pushes ---------------------------------------------------------------------------------------------------
bundle1 = rb_branch(pr1).bundle_id
builds_before = env['runbot.build'].search_count([])
trainer.do_push('19.0-route-codes', kind='empty')
env.cr.commit()
settle()
pr1 = pr_of('19.0-route-codes')
last = bundle1.last_batch
check('S5 empty commit: slots matched, no new build', set(last.slot_ids.filtered('build_id').mapped('link_type')) == {'matched'} and env['runbot.build'].search_count([]) == builds_before,
      str(last.slot_ids.mapped('link_type')))
check('S5 status posted on the new sha', all(checks(pr1).get(c) == 'success' for c in CTX), str(checks(pr1)))
batches = len(bundle1.batch_ids)
trainer.do_push('19.0-route-codes', kind='feature', count=2)
env.cr.commit()
fresh()
wait(lambda: len(bundle1.batch_ids) > batches and bundle1.last_batch.state != 'preparing', timeout=90)
check('S4 two pushes inside the delay: one batch with the "during throttle phase" log',
      len(bundle1.batch_ids) == batches + 1 and 'during throttle phase' in batch_logs(bundle1.last_batch), batch_logs(bundle1.last_batch))
older = bundle1.last_batch
trainer.do_push('19.0-route-codes', kind='feature')
env.cr.commit()
wait(lambda: bundle1.last_batch != older and bundle1.last_batch.state != 'preparing', timeout=90)
fresh()
older = env['runbot.batch'].browse(older.id)
check('S4 push after preparation: older batch skipped with "Skipping batch"', older.state == 'skipped' and 'Skipping batch' in batch_logs(older), f'{older.state} {batch_logs(older)}')
settle()

# S22 bundle actions (engine entry points of the frontend routes), S24 kill ------------------------------------------------------
from odoo.addons.runbot.controllers.frontend import Runbot as Frontend
lead = env['res.users'].search([('login', '=', 'lead')])
dev = env['res.users'].search([('login', '=', 'dev')])
check('S26 three demo users with the right groups', lead.has_group('runbot.group_runbot_advanced_user') and not dev.has_group('runbot.group_runbot_advanced_user')
      and dev.has_group('runbot.group_user'))
batch = bundle1._force()
batch._log('Batch forced by %s', lead.name)
batch._prepare(use_base_commits=True)
env.cr.commit()
check('S22 without branch commits: batch warning', 'This batch will use base commits instead of bundle commits' in batch_logs(batch), batch_logs(batch))
settle()
trainer.do_pause_builder(True)
trainer.do_open_pr('19.0-acc-pending', kind='feature')
env.cr.commit()
pending_pr = trainer._focus()
wait(lambda: rb_branch(pending_pr).bundle_id.last_batch.state == 'ready' and checks(pending_pr), timeout=120)
pending_builds = rb_branch(pending_pr).bundle_id.last_batch.slot_ids.build_id
check('S25 builder paused: builds stay pending with pending statuses', set(pending_builds.mapped('local_state')) == {'pending'} and set(checks(pending_pr).values()) == {'pending'},
      f'{pending_builds.mapped("local_state")} {checks(pending_pr)}')
victim = pending_builds[0]
victim._ask_kill()
env.cr.commit()
fresh()
check('S24 kill of a pending build: done and killed at once', (victim.local_state, victim.local_result) == ('done', 'killed'), f'{victim.local_state} {victim.local_result}')
trainer.do_pause_builder(False)
env.cr.commit()
running = wait(lambda: env['runbot.build'].search([('id', 'in', pending_builds.ids), ('local_state', '=', 'testing')], limit=1), timeout=120)
if running:
    running._ask_kill()
    env.cr.commit()
    message = env['runbot.host.message'].search([('build_id', '=', running.id)])
    wait(lambda: env['runbot.build'].browse(running.id).local_state == 'done', timeout=60)
    kill_log = env['ir.logging'].search([('build_id', '=', running.id), ('message', 'ilike', 'Kill build')], limit=1)
    check('S24 kill of a testing build: host message, then "Kill build" log', bool(message) and bool(kill_log), f'message={bool(message)} log={bool(kill_log)}')
else:
    check('S24 kill of a testing build: host message, then "Kill build" log', False, 'no build reached testing')
settle()

# S18 merge into 19.0 -------------------------------------------------------------------------------------------------------------
fresh()
base_batches = len(base.batch_ids)
hooks = hooktimes(client.name)
base_head = env['runbot.branch'].search([('bundle_id', '=', base.id), ('is_pr', '=', False)], limit=1).head_name
trainer.do_merge('19.0-delivery-windows')
env.cr.commit()
time.sleep(15)
fresh()
merged_branch = rb_branch(prs['draft'])
check('S18 PR closed: branch not alive, no new hooktime row, 19.0 head unchanged',
      not merged_branch.alive and hooktimes(client.name) == hooks and len(base.batch_ids) == base_batches
      and env['runbot.branch'].search([('bundle_id', '=', base.id), ('is_pr', '=', False)], limit=1).head_name == base_head,
      f'alive={merged_branch.alive} hooks={hooktimes(client.name) - hooks} batches={len(base.batch_ids) - base_batches}')
trainer.do_push('19.0-acc-precommit', kind='fix')
env.cr.commit()
wait(lambda: len(base.batch_ids) > base_batches, timeout=60)
new_base = base.last_batch
links = {l.commit_id.repo_id.name: l.match_type for l in new_base.commit_link_ids}
check('S18 next PR event: 19.0 base batch with "New head of branch"', len(base.batch_ids) > base_batches and links.get(client.name) == 'new', str(links))
settle()
trainer.do_push_webhook(True)
base_batches = len(base.batch_ids)
trainer.do_merge('19.0-acc-precommit')
env.cr.commit()
got = wait(lambda: len(base.batch_ids) > base_batches, timeout=40)
check('S18 with the push webhook: base batch right after the merge', bool(got))
trainer.do_push_webhook(False)
env.cr.commit()
settle()

# S18 rebase and push (storyboard brief v4, Part 3 steps 3 and 4; Q5) ----------------------------------------------------------
fresh()
bundle1 = rb_branch(pr_of('19.0-route-codes')).bundle_id
trainer.do_force_bundle('19.0-route-codes')
env.cr.commit()
settle()
fresh()
forced = bundle1.last_batch
check('Q5 "Start a new batch" without a rebase keeps the old base batch, builds matched',
      forced.base_reference_batch_id and forced.base_reference_batch_id != base.last_batch
      and set(forced.slot_ids.filtered('build_id').mapped('link_type')) == {'matched'},
      f'uses {forced.base_reference_batch_id.id}, 19.0 last {base.last_batch.id}, {forced.slot_ids.mapped("link_type")}')
known_builds = set(env['runbot.build'].search([]).ids)
trainer.do_rebase_push('19.0-route-codes')
env.cr.commit()
wait(lambda: bundle1.last_batch != forced and bundle1.last_batch.state != 'preparing', timeout=90)
settle()
fresh()
rebased = bundle1.last_batch
check('Q5 rebase and push: the batch uses the last 19.0 base batch ("Using batch [N]"), new builds start',
      rebased.base_reference_batch_id == base.last_batch and f'Using batch [{base.last_batch.id}]' in batch_logs(rebased)
      and 'matched' not in rebased.slot_ids.filtered('build_id').mapped('link_type')
      and not rebased.slot_ids.build_id.filtered(lambda b: b.id in known_builds),
      f'uses {rebased.base_reference_batch_id.id}, 19.0 last {base.last_batch.id}, {rebased.slot_ids.mapped("link_type")}: {batch_logs(rebased)}')

# S20 release PR ----------------------------------------------------------------------------------------------------------------------
trainer.run_step('p3_release')
env.cr.commit()
release = trainer._focus()
wait(lambda: rb_branch(release), timeout=60)
rel = rb_branch(release)
check('S20 release PR 19.0 into main: PR record in the Dummy bundle', rel.bundle_id == rel.bundle_id.project_id.dummy_bundle_id, rel.bundle_id.name)
release.action_close()
env.cr.commit()
settle()

# S6 new client repo through the setup tool, with and without a module --------------------------------------------------------------------
trainer.do_new_repo('corallane', 'Coral Lane Hospitality')
trainer.do_new_repo('northpier', 'North Pier Catering', with_module=False)
env.cr.commit()
settle(900)
for short, want_warn in (('corallane', False), ('northpier', True)):
    name = f'psae-{short}'
    new_base = env['runbot.bundle'].search([('project_id.name', '=', name), ('name', '=', '19.0')])
    event = env['psx.sim.gh.event'].search([('repo_id.name', '=', name), ('event', '=', 'setup-tool')], limit=1)
    check(f'S6 {name}: empty POST to /runbot/hook/<remote_id> delivered, 19.0 base bundle with a first batch',
          event.state == 'delivered' and bool(event.hook_remote_id) and len(new_base.batch_ids) >= 1, f'{event.state} batches={len(new_base.batch_ids)}')
    results_ = new_base.last_batch.slot_ids.build_id.mapped('global_result')
    if want_warn:
        check(f'S6 {name}: no module on the base branch gives a warn build', 'warn' in results_, str(results_))
    else:
        check(f'S6 {name}: base batch green', results_ and set(results_) == {'ok'}, str(results_))

# S17 testing only some modules ------------------------------------------------------------------------------------------------------------
target = pr_of('19.0-acc-test-fail')
trainer.do_test_modules('19.0-acc-test-fail', mode='custom', modules='dunewave_hr')
env.cr.commit()
settle()
st = checks(target)
tb = rb_branch(target).bundle_id
check('S17 custom trigger line: status "ci/psxrunbot (custom)", plain context untouched', st.get('ci/psxrunbot (custom)') in ('success', 'error') and st.get('ci/psxrunbot') == 'error', str(st))
custom_params = tb.last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot').params_id
check('S17 build params show the config data', bool(custom_params.config_data.get('dynamic_vars')) and custom_params.used_custom_trigger, str(custom_params.config_data))
trainer.do_test_modules('19.0-acc-test-fail', mode='modules', modules='-*,dunewave_hr')
env.cr.commit()
settle()
st = checks(target)
check('S17 bundle.modules: plain "ci/psxrunbot" success with one module (false green)', st.get('ci/psxrunbot') == 'success', str(st))
trainer.do_test_modules('19.0-acc-test-fail', mode='clear')
env.cr.commit()
settle()

# S21 dependency dropped by a setup tool re-run ----------------------------------------------------------------------------------------------
second = 'psae-saltmarsh'
second_base = trainer._base_bundle(second)
trainer.do_dependency(second, add=True)
env.cr.commit()
settle()
with_dep = second_base.last_batch
trainer.do_dependency(second, add=False)
env.cr.commit()
settle()
without_dep = second_base.last_batch
repos_with = set(with_dep.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot').params_id.commit_ids.mapped('repo_id.name'))
repos_without = set(without_dep.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot').params_id.commit_ids.mapped('repo_id.name'))
check('S21 hand-added psae-internal is in the build commits, gone after the setup tool re-run',
      'psae-internal' in repos_with and 'psae-internal' not in repos_without and with_dep != without_dep, f'{repos_with} -> {repos_without}')

# S28 decommission while building, then PR event, forced batch, undo ----------------------------------------------------------------------------
trainer.do_decommission_demo(second, '19.0-price-lists-v2')
env.cr.commit()
dec_pr = trainer._focus()
wait(lambda: not trainer._p('psx_sim.decommission_pending'), timeout=180)
env.cr.commit()
time.sleep(10)
fresh()
st = checks(dec_pr)
dec_repo = env['runbot.repo'].with_context(active_test=False).search([('name', '=', second)])
dec_builds = env['runbot.build'].search([('params_id.project_id.name', '=', second), ('params_id.create_batch_id.bundle_id', '=', rb_branch(dec_pr).bundle_id.id)])
check('S28 decommission: repo disabled, builds killed', dec_repo.mode == 'disabled' and dec_builds and set(dec_builds.mapped('global_result')) <= {'killed'},
      f'{dec_repo.mode} {dec_builds.mapped("global_result")}')
check('S28 PR statuses stay pending after the kill', st and set(st.values()) == {'pending'}, str(st))
dec_bundle = rb_branch(dec_pr).bundle_id
batches = len(dec_bundle.batch_ids)
trainer.do_push(repo=second, branch='19.0-price-lists-v2', kind='feature')
env.cr.commit()
time.sleep(15)
fresh()
check('S28 a new PR event opens no batch', len(dec_bundle.batch_ids) == batches, str(len(dec_bundle.batch_ids) - batches))
forced = dec_bundle._force()
forced._prepare()
env.cr.commit()
check('S28 a forced batch has no slots', not forced.slot_ids, str(forced.slot_ids.mapped('trigger_id.name')))
trainer.do_setup_tool(second)
env.cr.commit()
settle()
check('S28 undo with the setup tool: mode hook, triggers active, hidden flag stays',
      dec_repo.mode == 'hook' and env['runbot.trigger'].search_count([('project_id.name', '=', second)]) == 4 and dec_repo.project_id.hidden)

# S27 transferred repo ---------------------------------------------------------------------------------------------------------------------------
hooks = hooktimes(second)
batches = env['runbot.batch'].search_count([('bundle_id.project_id.name', '=', second)])
trainer.do_transfer_demo(second, 'saltmarsh-trading', branch='19.0-price-lists-v2')
env.cr.commit()
time.sleep(12)
fresh()
event = env['psx.sim.gh.event'].search([('repo_id.name', '=', second), ('event', '=', 'pull_request')], limit=1)
check('S27 transferred repo: payload carries the new owner', 'saltmarsh-trading' in (event.payload or ''))
check('S27 transferred repo: no hooktime row, no batch', hooktimes(second) == hooks and env['runbot.batch'].search_count([('bundle_id.project_id.name', '=', second)]) == batches,
      f'hooks={hooktimes(second) - hooks}')
log(f'   S27 hook answer: HTTP {event.response_code} {(event.response_body or "")[:60]!r}')

# S15 branch naming (config experiment), T8 -----------------------------------------------------------------------------------------------------
trainer.do_naming_rule('hotfix-vat-report')
env.cr.commit()
named = trainer._focus()
wait(lambda: rb_branch(named), timeout=60)
time.sleep(8)
fresh()
nb = rb_branch(named)
naming = env['runbot.commit.status'].search([('commit_id.name', '=', named.head_sha), ('context', '=', 'Branch naming')], limit=1)
check('S15 forbidden name: branch in Dummy and a "Branch naming" status in runbot', nb.bundle_id == nb.bundle_id.project_id.dummy_bundle_id and naming.state == 'error',
      f'{nb.bundle_id.name} {naming.state}')
log(f'   T8: "Branch naming" status reached GitHub: {"Branch naming" in checks(named)} (to_process={naming.to_process}, sent_date={naming.sent_date})')
trainer.do_naming_rule(off=True)
env.cr.commit()

# S14 build errors page ----------------------------------------------------------------------------------------------------------------------------
trainer.do_parse_logs()
env.cr.commit()
check('S14 build errors page filled after "Parse build logs"', env['runbot.build.error'].search_count([]) > 0)

# config testing ------------------------------------------------------------------------------------------------------------------------------------
cfg = env['psx.sim.config']
counts = (env['runbot.batch'].search_count([]), env['runbot.branch'].search_count([]), env['psx.sim.gh.pr'].search_count([]))
res = cfg.whatif(client.name, bundle='new_dev', draft=True)
light = {s['trigger']: s for s in res['slots']}
check('whatif draft PR: light configs and "(light)" contexts, from the engine', all(s['config'] == 'Dummy' for s in res['slots'] if s['starts'])
      and {c for s in res['slots'] for c in s['contexts']} == set(LIGHT), str(res['slots']))
res = cfg.whatif(client.name, bundle='new_dev')
check('whatif normal PR: full contexts, coverage does not start, dependency commits listed',
      {c for s in res['slots'] for c in s['contexts']} == set(CTX) and not [s for s in res['slots'] if s['manual'] and s['starts']]
      and {'odoo', 'enterprise', 'psae-internal', client.name} <= {c['repo'] for c in res['commits']}, str(res))
fresh()
check('whatif leaves nothing behind', counts == (env['runbot.batch'].search_count([]), env['runbot.branch'].search_count([]), env['psx.sim.gh.pr'].search_count([])))
refs = cfg.fetch_preview(client.name)
check('fetch preview: base branch and PR heads fetched, dev branches not',
      any(r.endswith('refs/heads/19.0') for r in refs['refs']) and any('refs/pull/' in r for r in refs['refs']) and any('refs/heads/19.0-' in r for r in refs['skipped']),
      str(refs['refspecs']))
drift = cfg.drift()
check('drift: check_security runs as exported (no local patch, Q1)', not any(r['model'] == 'config step' and r['record'] == 'check_security' for r in drift), str([(r['model'], r['record']) for r in drift])[:300])

passed = sum(1 for _n, ok in results if ok)
print(f'ACCEPTANCE RESULT: {passed}/{len(results)} passed in {time.time() - t0:.0f}s', flush=True)
