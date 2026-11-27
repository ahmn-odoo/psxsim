# Stage 3b: branch naming, release PR into main, bundle actions through runbot's own HTTP routes,
# pending builds when the builder is paused or busy.
import time
import requests
t0 = time.time()
def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)

scen = env['psx.sim.scenario']
client = scen._client_repo()
CTX = ('ci/psxrunbot', 'ci/security', 'ci/precommit')
base_url = env['ir.config_parameter'].get_param('web.base.url').replace('localhost', '127.0.0.1')
http = requests.Session()
r = http.post(base_url + '/web/session/authenticate', json={'jsonrpc': '2.0', 'params': {'db': env.cr.dbname, 'login': 'admin', 'password': 'admin'}})
log(f'logged in as admin: {"error" not in r.json()}')

def wait(cond, what, timeout=300):
    start = time.time()
    while time.time() - start < timeout:
        env.cr.rollback(); env.invalidate_all()
        res = cond()
        if res:
            return res
        time.sleep(2)
    log(f'TIMEOUT waiting for {what}')
    return False

def rb_branch(pr):
    return env['runbot.branch'].search([('name', '=', str(pr.number)), ('remote_id.repo_id.name', '=', pr.repo_id.name)])

def bundle_of(pr):
    return rb_branch(pr).bundle_id

def done(batch):
    return batch and batch.state == 'done' and all(not s.build_id or s.build_id.global_state in ('done', 'running') for s in batch.slot_ids)

def slots(batch):
    return ', '.join(f'{s.trigger_id.ci_context}:{s.link_type}:{s.params_id.config_id.name}:{s.build_id.global_result or "-"}' for s in batch.slot_ids)

def checks(pr):
    return {s.context: s.state for s in env['psx.sim.gh.pr'].browse(pr.id).status_ids}

def new_batch(b, after):
    b = env['runbot.bundle'].browse(b.id)
    return b.last_batch.id > after and b.last_batch.state != 'preparing' and b.last_batch

# G. branch naming: no version prefix --------------------------------------------------------
pr = scen.open_pr('fix-invoice-rounding', kind='feature', author='omar-dw')
env.cr.commit()
log(f'G. opened PR #{pr.number} from branch fix-invoice-rounding (no 19.0- prefix)')
br = wait(lambda: rb_branch(pr).bundle_id.last_batch.state in ('ready', 'done') and rb_branch(pr), 'runbot branch')
b = br.bundle_id
log(f'G. bundle {b.name!r} version={b.version_id.name} base={b.base_id.name} project={b.project_id.name}; batch slots: {slots(b.last_batch) or "none"}')
for l in b.last_batch.log_ids.sorted('id'):
    log(f'      batch log: {l.level} {l.message[:160]}')
st = wait(lambda: checks(pr) and all(v in ('success', 'error') for v in checks(pr).values()) and checks(pr), 'checks', timeout=120)
log(f'G. checks on PR #{pr.number}: {checks(pr) or "none"}')

# H. release PR: 19.0 -> main ----------------------------------------------------------------
rel = client._open_pr('19.0', base='main', title='Release 2026-11', author='sara-ps')
env.cr.commit()
log(f'H. opened release PR #{rel.number}: 19.0 -> main')
br = wait(lambda: rb_branch(rel) and rb_branch(rel), 'runbot branch for release PR')
log(f'H. runbot branch {br.dname}: bundle {br.bundle_id.name!r} (dummy={br.bundle_id == br.bundle_id.project_id.dummy_bundle_id}), batches={len(br.bundle_id.batch_ids)}')
time.sleep(15)
log(f'H. checks on release PR after 15 s: {checks(rel) or "none"}')

# setup: a normal PR to play with --------------------------------------------------------------
pr = scen.open_pr('19.0-bundle-actions', kind='feature', author='lina-dw')
env.cr.commit()
wait(lambda: all(checks(pr).get(c) == 'success' for c in CTX), 'green PR')
b = bundle_of(pr)
log(f'setup: PR #{pr.number} green, bundle {b.name} id {b.id}')

# I. configuration modes (bundle page buttons) ---------------------------------------------------
for action in ('light_all', 'disable_all', 'force_all', 'auto_all'):
    r = http.get(f'{base_url}/runbot/bundle/{b.id}/triggers/{action}', allow_redirects=False)
    env.cr.rollback(); env.invalidate_all()
    modes = ', '.join(f'{c.trigger_id.ci_context}={c.start_mode}' for c in env['runbot.bundle'].browse(b.id).trigger_custom_ids)
    before = env['runbot.bundle'].browse(b.id).last_batch.id
    r2 = http.get(f'{base_url}/runbot/bundle/{b.id}/force', allow_redirects=False)
    nb = wait(lambda: new_batch(b, before), f'batch after {action}')
    log(f'I. {action}: HTTP {r.status_code}, custom triggers [{modes}]; Start a new batch HTTP {r2.status_code} -> batch {nb.id if nb else "?"}: {slots(nb) if nb else ""}')
    wait(lambda: done(env['runbot.batch'].browse(nb.id)), 'batch done', timeout=200)
log(f'I. checks now: {checks(pr)}')

# M. without branch commits -------------------------------------------------------------------------
before = env['runbot.bundle'].browse(b.id).last_batch.id
r = http.get(f'{base_url}/runbot/bundle/{b.id}/force?use_base_commits=1', allow_redirects=False)
nb = wait(lambda: new_batch(b, before), 'batch with base commits')
log(f'M. Start a new batch "without branch commits": HTTP {r.status_code}, batch {nb.id}: ' +
    ', '.join(f'{l.commit_id.repo_id.name}:{l.commit_id.name[:8]}({l.match_type})' for l in nb.commit_link_ids))
for l in nb.log_ids.sorted('id'):
    log(f'      batch log: {l.level} {l.message[:160]}')
log(f'M. slots: {slots(nb)}')
wait(lambda: done(env['runbot.batch'].browse(nb.id)), 'batch done', timeout=200)

# N. simulated autorebase -----------------------------------------------------------------------------
before = env['runbot.bundle'].browse(b.id).last_batch.id
r = http.get(f'{base_url}/runbot/bundle/{b.id}/force/1', allow_redirects=False)
nb = wait(lambda: new_batch(b, before), 'autorebase batch')
log(f'N. Start a new batch with autorebase: HTTP {r.status_code}, batch {nb.id}: ' +
    ', '.join(f'{l.commit_id.repo_id.name}:{l.commit_id.name[:8]}{" rebased on " + l.commit_id.rebase_on_id.name[:8] if l.commit_id.rebase_on_id else ""}({l.match_type})' for l in nb.commit_link_ids))
log(f'N. slots: {slots(nb)}')
wait(lambda: done(env['runbot.batch'].browse(nb.id)), 'batch done', timeout=200)

# L. pending builds: builder paused ---------------------------------------------------------------------
builder = env['runbot.host'].search([('is_builder', '=', True)], limit=1)
builder.paused = True
env.cr.commit()
log(f'L. builder host {builder.name} paused')
pr2 = scen.open_pr('19.0-pending-demo', kind='feature', author='yusuf-ps')
env.cr.commit()
b2 = wait(lambda: bundle_of(pr2) and bundle_of(pr2).last_batch.state == 'ready' and bundle_of(pr2), 'batch ready')
time.sleep(10)
env.cr.rollback(); env.invalidate_all()
pending = b2.last_batch.slot_ids.build_id.filtered(lambda x: x.local_state == 'pending')
log(f'L. batch {b2.last_batch.id}: {len(pending)} builds pending while paused: ' + ', '.join(f'{x.id}:{x.local_state}' for x in b2.last_batch.slot_ids.build_id))
r = http.get(f'{base_url}/runbot', allow_redirects=False)
import re
m = re.search(r'Pending[^<]{0,40}<[^>]*>\s*(\d+)', r.text) or re.search(r'(\d+)\s*pending', r.text, re.I)
log(f'L. /runbot page mentions pending count: {m.group(0)[:60] if m else "not found"}')

# K. prioritize the batch (runbot route) -------------------------------------------------------------------
batch = b2.last_batch
old = batch.priority_level
r = http.get(f'{base_url}/runbot/batch/{batch.id}/prioritize', allow_redirects=False)
env.cr.rollback(); env.invalidate_all()
log(f'K. prioritize batch {batch.id}: HTTP {r.status_code}, priority_level {old} -> {env["runbot.batch"].browse(batch.id).priority_level}')

builder.paused = False
builder.nb_worker = 1
env.cr.commit()
log('L. builder unpaused with 1 slot')
time.sleep(12)
env.cr.rollback(); env.invalidate_all()
log('L. after 12 s: ' + ', '.join(f'{x.id}:{x.local_state}' for x in env['runbot.batch'].browse(batch.id).slot_ids.build_id))

# J. kill a running build (build page button) ----------------------------------------------------------------
target = wait(lambda: env['runbot.batch'].browse(batch.id).slot_ids.build_id.filtered(lambda x: x.local_state in ('testing', 'pending'))[:1], 'build to kill')
r = http.post(f'{base_url}/runbot/build/{target.id}/kill')
done_kill = wait(lambda: env['runbot.build'].browse(target.id).local_state == 'done' and env['runbot.build'].browse(target.id), 'killed build')
log(f'J. kill build {target.id}: HTTP {r.status_code}, now {done_kill.local_state}/{done_kill.local_result}' if done_kill else 'J. kill: timeout')
builder.nb_worker = 4
env.cr.commit()
st = wait(lambda: all(checks(pr2).get(c) in ('success', 'error') for c in CTX) and checks(pr2), 'PR2 checks', timeout=300)
log(f'J. PR #{pr2.number} checks: {st}')
log('DONE')
