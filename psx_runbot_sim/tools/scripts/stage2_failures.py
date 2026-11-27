# Stage 2: one PR per failure kind, report checks and what runbot shows.
# Run with: ./psxsim exec psx_runbot_sim/tools/scripts/stage2_failures.py  (processes must be running)
import os, time
from odoo import fields
t0 = time.time()
def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)

KINDS = os.environ.get('PSX_KINDS', 'test_fail,test_error,install_traceback,xml_error,warning,security,precommit,limit,oom,hang').split(',')
scen = env['psx.sim.scenario']
prs = {}
for kind in KINDS:
    pr = scen.open_pr(f'19.0-sim-{kind.replace("_", "-")}', kind=kind, author='omar-dw')
    env.cr.commit()
    prs[kind] = (pr.repo_id.id, pr.number)
    log(f'opened PR #{pr.number} [{kind}] {pr.title!r}')

skipped = False
deadline = time.time() + 900
while time.time() < deadline:
    env.cr.rollback(); env.invalidate_all()
    if 'hang' in prs and not skipped:
        pr = env['psx.sim.gh.pr'].search([('repo_id', '=', prs['hang'][0]), ('number', '=', prs['hang'][1])])
        branch = env['runbot.branch'].search([('name', '=', str(pr.number)), ('remote_id.repo_id.name', '=', pr.repo_id.name)])
        hanging = branch.bundle_id.last_batch.all_build_ids.filtered(lambda b: b.local_state == 'testing' and b.job_start and 'post install' in (b.description or '').lower())
        if hanging and all((fields.Datetime.now() - b.job_start).total_seconds() > 25 for b in hanging):
            moved = scen.skip_clock()
            env.cr.commit()
            skipped = True
            log(f'clock skipped for builds {moved.ids} (hang scenario)')
    states = {}
    done = True
    for kind, (repo_id, number) in prs.items():
        pr = env['psx.sim.gh.pr'].search([('repo_id', '=', repo_id), ('number', '=', number)])
        st = {s.context: s.state for s in pr.status_ids}
        states[kind] = st
        if not all(st.get(c) in ('success', 'error', 'failure') for c in ('ci/psxrunbot', 'ci/security', 'ci/precommit')):
            done = False
    if done:
        break
    time.sleep(3)
log('DONE' if done else 'TIMEOUT')

for kind, (repo_id, number) in prs.items():
    pr = env['psx.sim.gh.pr'].search([('repo_id', '=', repo_id), ('number', '=', number)])
    st = {s.context: s.state for s in pr.status_ids}
    print(f'\n=== [{kind}] PR #{number}: ' + ', '.join(f'{c}={st.get(c, "-")}' for c in ('ci/psxrunbot', 'ci/security', 'ci/precommit')))
    branch = env['runbot.branch'].search([('name', '=', str(number)), ('remote_id.repo_id.name', '=', pr.repo_id.name)])
    batch = branch.bundle_id.last_batch
    for build in batch.all_build_ids.sorted('id'):
        flag = f' oom_killed' if build.oom_killed else ''
        print(f'  build {build.id} {build.description or build.params_id.config_id.name}: local {build.local_state}/{build.local_result} global {build.global_result}{flag}')
        for l in build.log_ids.filtered(lambda l: l.level in ('ERROR', 'WARNING', 'CRITICAL')).sorted('id')[:3]:
            print(f'      {l.level} {l.type}: ' + l.message.replace('\n', ' | ')[:230])
