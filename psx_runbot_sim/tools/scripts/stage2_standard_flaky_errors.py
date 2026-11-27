# Stage 2 (continued): standard failure vs own failure, flaky test and rebuild, build errors page.
import time
t0 = time.time()
def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)

scen = env['psx.sim.scenario']
Repo = env['psx.sim.gh.repo']
client = scen._client_repo()
odoo_repo = Repo.search([('owner', '=', 'odoo'), ('name', '=', 'odoo')])

def wait(cond, what, timeout=400):
    start = time.time()
    while time.time() - start < timeout:
        env.cr.rollback(); env.invalidate_all()
        res = cond()
        if res:
            return res
        time.sleep(2)
    log(f'TIMEOUT waiting for {what}')
    return False

def bundle(project, name):
    return env['runbot.bundle'].search([('project_id.name', '=', project), ('name', '=', name)], limit=1)

def batch_done(b, after_id=0):
    batch = b.last_batch
    if batch.id > after_id and batch.state == 'done' and all(not s.build_id or s.build_id.global_state in ('done', 'running') for s in batch.slot_ids):
        return batch
    return False

def summary(batch):
    return ', '.join(f'{s.trigger_id.ci_context}={s.build_id.global_result or "-"}' for s in batch.slot_ids if s.build_id)

# 0. flaky test on a green base: fails once, passes when the failing child is rebuilt
pr2 = scen.open_pr('19.0-delivery-slots', kind='flaky', author='omar-dw')
env.cr.commit()
log(f'opened PR #{pr2.number} (flaky test)')
res = scen.wait_checks(pr2, timeout=400, verbose=False)[pr2.number]
log(f'PR #{pr2.number} checks: {res}')
branch2 = env['runbot.branch'].search([('name', '=', str(pr2.number)), ('remote_id.repo_id.name', '=', client.name)])
failing = branch2.bundle_id.last_batch.all_build_ids.filtered(lambda b: b.local_result == 'ko' and b.parent_id)
for b in failing:
    log(f'failing child {b.id} {b.description}: ' + '; '.join(l.message.split(chr(10))[0] for l in b.log_ids if l.level == 'ERROR')[:160])
new = failing[:1]._rebuild(message='rebuild from stage 2 script')
env.cr.commit()
log(f'Rebuild of child {failing[:1].id} -> new build {new.id}')
def rebuilt():
    nb = env['runbot.build'].browse(new.id)
    pr = env['psx.sim.gh.pr'].browse(pr2.id)
    st = {s.context: s.state for s in pr.status_ids}
    return (nb.global_state == 'done' and st.get('ci/psxrunbot') in ('success', 'error')) and (nb.global_result, st)
r = wait(rebuilt, 'rebuild')
log(f'rebuild result {r[0] if r else "?"}; PR #{pr2.number} checks now: {r[1] if r else "?"}')

# 1. odoo 19.0 moves: a commit breaks a test in addons/sale (a "standard" failure)
sha = scen.push('19.0', kind='test_fail', repo=odoo_repo, author=None)
env.cr.commit()
log(f'odoo/odoo 19.0 moved to {sha[:10]} (no webhook: {odoo_repo.hook_events})')
# psxrunbot runs "Update RD repos (hook repos)" once a day; run it now (same code)
cron = env['ir.cron'].search([('name', '=', 'Update RD repos (hook repos)')])
cron.ir_actions_server_id.run()
env.cr.commit()
log('ran cron "Update RD repos (hook repos)"')
rd = bundle('R&D', '19.0')
last_rd = rd.last_batch.id
wait(lambda: rd.last_batch.id > last_rd and rd.last_batch.commit_ids.filtered(lambda c: c.name == sha), 'R&D 19.0 batch with the new odoo commit')
log(f'R&D 19.0 batch {rd.last_batch.id} sees odoo {sha[:10]}')

# 2. the client 19.0 base bundle does not rebuild by itself: a dev admin clicks "Start a new batch"
base = bundle(client.name, '19.0')
before = base.last_batch.id
base._force()
env.cr.commit()
log(f'{client.name} 19.0: Start a new batch (bundle._force)')
batch = wait(lambda: batch_done(base, before), 'client base batch')
log(f'{client.name} 19.0 batch {batch.id}: {summary(batch)}; odoo commit {batch.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == "odoo").commit_id.name[:10]}')

# 3. a developer opens a green PR: it fails too (standard failure), with the same error as the base
pr = scen.open_pr('19.0-invoice-layout', kind='feature', author='sara-ps')
env.cr.commit()
log(f'opened PR #{pr.number} (green change)')
res = scen.wait_checks(pr, timeout=400, verbose=False)[pr.number]
log(f'PR #{pr.number} checks: {res}')
branch = env['runbot.branch'].search([('name', '=', str(pr.number)), ('remote_id.repo_id.name', '=', client.name)])
dev_batch = branch.bundle_id.last_batch
log(f'dev batch {dev_batch.id} reference base batch {dev_batch.base_reference_batch_id.id}; odoo link: ' +
    ', '.join(f'{l.commit_id.name[:10]} ({l.match_type})' for l in dev_batch.commit_link_ids if l.commit_id.repo_id.name == 'odoo'))

# 4. build errors page: psxrunbot has no automation for it, so use the "Parse build logs" action
failed = env['runbot.build'].search([('local_result', '=', 'ko'), ('build_error_link_ids', '=', False)])
failed._parse_logs()
env.cr.commit()
for err in env['runbot.build.error'].search([]):
    builds = err.build_error_link_ids.build_id
    bundles = set(builds.mapped(lambda b: b.top_parent.slot_ids.batch_id.bundle_id.name))
    log(f'build error #{err.id}: {err.name[:70]!r} builds={len(builds)} bundles={sorted(bundles)}')

# 5. odoo fixes the test; nothing tells runbot until the daily cron / a forced batch
sha2 = scen.revert_last('19.0', repo=odoo_repo)
env.cr.commit()
log(f'odoo/odoo 19.0 fixed at {sha2[:10]}')
cron.ir_actions_server_id.run(); env.cr.commit()
wait(lambda: rd.last_batch.commit_ids.filtered(lambda c: c.name == sha2), 'R&D batch with the fix')
before = base.last_batch.id
base._force(); env.cr.commit()
batch = wait(lambda: batch_done(base, before), 'client base batch after fix')
log(f'{client.name} 19.0 batch {batch.id}: {summary(batch)}')
dev_bundle = branch.bundle_id
before = dev_bundle.last_batch.id
dev_bundle._force(); env.cr.commit()
log(f'dev bundle {dev_bundle.name}: Start a new batch')
d = wait(lambda: batch_done(dev_bundle, before), 'dev batch after fix')
ok = wait(lambda: {s.context: s.state for s in env['psx.sim.gh.pr'].browse(pr.id).status_ids}.get('ci/psxrunbot') == 'success', 'green check')
res = {s.context: s.state for s in env['psx.sim.gh.pr'].browse(pr.id).status_ids}
log(f'PR #{pr.number} checks after new batch: {res} (batch {d.id if d else "?"}: {summary(d) if d else "?"})')
