# Stage 3a: push without PR, draft PR, rapid pushes, build reuse, merge into 19.0, dependency update.
import time
t0 = time.time()
def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)

scen = env['psx.sim.scenario']
client = scen._client_repo()
internal = env['psx.sim.gh.repo'].search([('owner', '=', 'odoo-ps'), ('name', '=', 'psae-internal')])
CTX = ('ci/psxrunbot', 'ci/security', 'ci/precommit')
LIGHT = tuple(c + ' (light)' for c in CTX)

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

def rb_branch(repo, pr_or_name):
    name = str(pr_or_name.number) if hasattr(pr_or_name, 'number') else pr_or_name
    return env['runbot.branch'].search([('name', '=', name), ('remote_id.repo_id.name', '=', repo.name)])

def bundle(project, name):
    return env['runbot.bundle'].search([('project_id.name', '=', project), ('name', '=', name)], limit=1)

def done(batch):
    return batch and batch.state == 'done' and all(not s.build_id or s.build_id.global_state in ('done', 'running') for s in batch.slot_ids)

def checks(pr):
    return {s.context: s.state for s in env['psx.sim.gh.pr'].browse(pr.id).status_ids}

def final(pr, contexts, want=None):
    st = checks(pr)
    ok = all(st.get(c) in ('success', 'error', 'failure') for c in contexts)
    if want:
        ok = ok and all(st.get(c) == want for c in contexts)
    return ok and st

def slots(batch):
    return ', '.join(f'{s.trigger_id.ci_context}:{s.link_type}:{s.params_id.config_id.name}:{s.build_id.global_result or "-"}' for s in batch.slot_ids)

# A. push without PR -----------------------------------------------------------------
sha = scen.push('19.0-wip-no-pr', kind='feature', author='yusuf-ps')
env.cr.commit()
ev = client.event_ids[:1]
log(f'A. pushed {sha[:10]} on 19.0-wip-no-pr without PR; GitHub webhook: {ev.state} ({ev.summary})')
time.sleep(25)
env.cr.rollback(); env.invalidate_all()
log(f'A. after 25 s: runbot branch for 19.0-wip-no-pr: {bool(rb_branch(client, "19.0-wip-no-pr"))} (remote fetch_heads={client.remote_id.fetch_heads}); bundle exists: {bool(bundle(client.name, "19.0-wip-no-pr"))}')

# B. draft PR, then ready for review --------------------------------------------------
pr = scen.open_pr('19.0-draft-pr', kind='feature', draft=True, author='lina-dw')
env.cr.commit()
log(f'B. opened draft PR #{pr.number}')
st = wait(lambda: final(pr, LIGHT), 'light checks')
log(f'B. draft checks: {st}')
br = rb_branch(client, pr)
log(f'B. runbot branch draft={br.draft}; batch slots: {slots(br.bundle_id.last_batch)}')
pr.action_ready_for_review()
env.cr.commit()
log('B. Ready for review (webhook pull_request ready_for_review)')
st = wait(lambda: final(pr, CTX), 'full checks')
br = rb_branch(client, pr)
log(f'B. checks after ready: {st}')
log(f'B. new batch {br.bundle_id.last_batch.id} slots: {slots(br.bundle_id.last_batch)}')

# C. rapid pushes on the PR -------------------------------------------------------------
b = br.bundle_id
last_before = b.last_batch.id
shas = []
for i in range(3):
    shas.append(scen.push('19.0-draft-pr', kind='feature', author='lina-dw'))
    env.cr.commit()
    time.sleep(2)
log(f'C. pushed 3 commits in ~6 s: {[s[:8] for s in shas]}')
first = wait(lambda: b.last_batch.id > last_before and b.last_batch.state != 'preparing' and b.last_batch, 'batch after rapid pushes')
log(f'C. batch {first.id}: commits {[l.commit_id.name[:8] for l in first.commit_link_ids if l.commit_id.repo_id.name == client.name]} (only the last push), batches created since: {len(b.batch_ids.filtered(lambda x: x.id > last_before))}')
# a push while the batch builds: older batch is skipped
sha4 = scen.push('19.0-draft-pr', kind='feature', author='lina-dw')
env.cr.commit()
second = wait(lambda: b.last_batch.id > first.id and b.last_batch.state != 'preparing' and b.last_batch, 'batch after 4th push')
first = env['runbot.batch'].browse(first.id)
log(f'C. 4th push {sha4[:8]} while batch {first.id} was building: new batch {second.id}; batch {first.id} state={first.state}; its builds: ' +
    ', '.join(f'{x.id}:{x.global_state}/{x.global_result}' for x in first.slot_ids.build_id))
wait(lambda: done(env['runbot.batch'].browse(second.id)), 'batch done')

# D. build reuse: empty commit -----------------------------------------------------------
sha5 = scen.push('19.0-draft-pr', kind='empty', author='lina-dw')
env.cr.commit()
third = wait(lambda: b.last_batch.id > second.id and b.last_batch.state != 'preparing' and b.last_batch, 'batch after empty commit')
log(f'D. empty commit {sha5[:8]}: batch {third.id} slots: {slots(third)}')
st = wait(lambda: done(env['runbot.batch'].browse(third.id)) and final(pr, CTX), 'checks after empty commit')
log(f'D. checks on the new head: {st}')

# E. merge into 19.0 ------------------------------------------------------------------------
base = bundle(client.name, '19.0')
base_before = base.last_batch.id
pr.action_merge()
env.cr.commit()
evs = env['psx.sim.gh.event'].search([('repo_id', '=', client.id)], limit=3)
log(f'E. merged PR #{pr.number} into 19.0; webhooks: ' + '; '.join(f'{e.summary} -> {e.state}' for e in evs))
time.sleep(25)
env.cr.rollback(); env.invalidate_all()
log(f'E. after 25 s: 19.0 base last batch {base.last_batch.id} (before {base_before}): {"no new base batch" if base.last_batch.id == base_before else "new base batch"}')
pr_f = scen.open_pr('19.0-after-merge', kind='feature', author='omar-dw')
env.cr.commit()
log(f'E. a colleague opens PR #{pr_f.number} (pull_request opened: hook time set for the repo)')
nb = wait(lambda: base.last_batch.id != base_before and base.last_batch, 'base batch after next PR event')
log(f'E. 19.0 base batch {nb.id} created (state {nb.state}) with client commit {nb.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == client.name).commit_id.name[:8]}')
st = wait(lambda: final(pr_f, CTX), 'PR F checks')
fb = rb_branch(client, pr_f).bundle_id.last_batch
log(f'E. PR #{pr_f.number} batch {fb.id}: reference base batch {fb.base_reference_batch_id.id}; checks {st}')
for l in fb.log_ids.sorted('id'):
    log(f'      batch log: {l.level} {l.message[:150]}')

# F. dependency update: psae-internal merges, nobody tells the client project ---------------
ipr = scen.open_pr('19.0-vat-rounding', kind='feature', repo=internal, author='sara-ps')
env.cr.commit()
wait(lambda: final(ipr, CTX), 'psae-internal PR checks')
ipr.action_merge()
env.cr.commit()
new_internal = internal._sha('19.0')
log(f'F. psae-internal PR #{ipr.number} merged: 19.0 = {new_internal[:8]} (merge: no fetch)')
iba = bundle('psae-internal', '19.0')
time.sleep(15)
env.cr.rollback(); env.invalidate_all()
known = env['runbot.commit'].search([('name', '=', new_internal)])
log(f'F. after 15 s: runbot knows the psae-internal merge commit: {bool(known)}')
pr_g = scen.open_pr('19.0-dispatch-board', kind='feature', author='lina-dw')
env.cr.commit()
st = wait(lambda: final(pr_g, CTX), 'client PR G')
gb = rb_branch(client, pr_g).bundle_id.last_batch
used = gb.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == 'psae-internal')
log(f'F. client PR #{pr_g.number} builds with psae-internal {used.commit_id.name[:8]} ({used.match_type}); latest psae-internal 19.0 is {new_internal[:8]}')
# fetch psae-internal: the "Request fetch" action of psxrunbot on the psae-internal 19.0 bundle
action = env['ir.actions.server'].search([('name', '=', 'Request fetch')], limit=1)
action.with_context(active_model='runbot.bundle', active_id=iba.id, active_ids=iba.ids).run()
env.cr.commit()
log('F. "Request fetch" on psae-internal 19.0 (server action from the export)')
wait(lambda: env['runbot.commit'].search([('name', '=', new_internal)]), 'psae-internal fetch')
log('F. psae-internal merge commit fetched')
pr_g_branch = rb_branch(client, pr_g).bundle_id
before = pr_g_branch.last_batch.id
pr_g_branch._force(); env.cr.commit()
gb2 = wait(lambda: pr_g_branch.last_batch.id > before and pr_g_branch.last_batch.state != 'preparing' and pr_g_branch.last_batch, 'forced dev batch')
used = gb2.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == 'psae-internal')
log(f'F. "Start a new batch" on the dev bundle: psae-internal {used.commit_id.name[:8]} ({used.match_type}) - still the client base batch value')
before = base.last_batch.id
base._force(); env.cr.commit()
bb = wait(lambda: base.last_batch.id > before and done(base.last_batch) and base.last_batch, 'client base batch')
used = bb.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == 'psae-internal')
log(f'F. "Start a new batch" on client 19.0: psae-internal {used.commit_id.name[:8]} ({used.match_type})')
before = pr_g_branch.last_batch.id
pr_g_branch._force(); env.cr.commit()
gb3 = wait(lambda: pr_g_branch.last_batch.id > before and pr_g_branch.last_batch.state != 'preparing' and pr_g_branch.last_batch, 'dev batch 3')
used = gb3.commit_link_ids.filtered(lambda l: l.commit_id.repo_id.name == 'psae-internal')
log(f'F. then on the dev bundle again: psae-internal {used.commit_id.name[:8]} ({used.match_type})')
log('DONE')
