# Stage 1 end-to-end: a developer opens a PR, runbot builds it, checks land on the PR.
# Run with: ./psxsim exec psx_runbot_sim/tools/scripts/stage1_happy_path.py
import time
t0 = time.time()
def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)

scen = env['psx.sim.scenario']
pr = scen.open_pr('19.0-route-codes', kind='feature', author='lina-dw')
env.cr.commit()
log(f'opened PR #{pr.number} {pr.title!r} head {pr.head_sha[:10]}')
repo_id, number = pr.repo_id.id, pr.number
expected = {'ci/psxrunbot', 'ci/security', 'ci/precommit'}
seen = {}
while time.time() - t0 < 400:
    env.cr.rollback(); env.invalidate_all()
    pr = env['psx.sim.gh.pr'].search([('repo_id', '=', repo_id), ('number', '=', number)])
    events = pr.repo_id.event_ids.filtered(lambda e: e.pr_id == pr)
    for e in events:
        key = ('event', e.id, e.state)
        if key not in seen:
            seen[key] = 1; log(f'webhook {e.summary}: {e.state} {e.response_code or ""}')
    branch = env['runbot.branch'].search([('name', '=', str(number)), ('remote_id.repo_id.name', '=', pr.repo_id.name)])
    if branch and ('branch', branch.id) not in seen:
        seen[('branch', branch.id)] = 1; log(f'runbot branch {branch.dname} -> bundle {branch.bundle_id.name} (draft={branch.draft}, target={branch.target_branch_name})')
    for batch in branch.bundle_id.batch_ids:
        key = ('batch', batch.id, batch.state)
        if key not in seen:
            seen[key] = 1; log(f'batch {batch.id} {batch.state}')
        for slot in batch.slot_ids:
            b = slot.build_id
            key = ('build', b.id, b.global_state, b.global_result)
            if b and key not in seen:
                seen[key] = 1; log(f'  build {b.id} [{slot.trigger_id.ci_context}] {slot.link_type} {b.global_state} {b.global_result}')
    for s in pr.status_ids:
        key = ('status', s.id)
        if key not in seen:
            seen[key] = 1; log(f'GitHub status on PR: {s.context} = {s.state} ({s.description})')
    final = {s.context: s.state for s in pr.status_ids}
    if expected <= set(final) and all(final[c] in ('success', 'error', 'failure') for c in expected):
        log(f'RESULT checks on PR #{number}: {final}')
        break
    time.sleep(2)
else:
    log('TIMEOUT')
