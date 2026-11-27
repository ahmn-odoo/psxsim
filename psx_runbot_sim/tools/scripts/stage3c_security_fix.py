# Stage 3c: ci/security with the exported step (green, engine finding 1), then with the one-character fix (red).
# Run with: ./psxsim exec psx_runbot_sim/tools/scripts/stage3c_security_fix.py  (processes running, seed state)
import time
t0 = time.time()

def log(msg):
    print(f'[{time.time() - t0:6.1f}s] {msg}', flush=True)

scen = env['psx.sim.scenario']
CTX = ('ci/psxrunbot', 'ci/security', 'ci/precommit')

def security_build(pr):
    branch = env['runbot.branch'].search([('name', '=', str(pr.number)), ('remote_id.repo_id.name', '=', pr.repo_id.name)])
    builds = branch.bundle_id.last_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/security').build_id
    return builds[:1]

def show(pr, label):
    pr = env['psx.sim.gh.pr'].browse(pr.id)
    st = {s.context: (s.state, s.description) for s in pr.status_ids}
    log(f'{label}: ci/security = {st.get("ci/security")}')
    build = security_build(pr)
    for line in build.log_ids.filtered(lambda l: l.level in ('WARNING', 'ERROR', 'INFO') and l.type != 'subbuild')[-12:]:
        log(f'    [{line.level}] {line.message[:200]}')
    return st.get('ci/security', (None,))[0], build

pr = scen.open_pr('19.0-sec-check', kind='security', author='lina-dw')
env.cr.commit()
log(f'opened PR #{pr.number} (eval, request.params.copy, sudo().search) with the exported check_security')
scen.wait_checks(pr, contexts=CTX, timeout=400)
before, build_before = show(pr, 'exported step')

env['psx.sim.dashboard'].create({}).action_apply_security_fix()
env.cr.commit()
log('applied "Apply check_security fix (local)": target_file[:2] -> target_file[2:]')
scen.push(pr.head_branch, kind='feature')  # a real change: an empty commit would reuse the old build (same tree)
env.cr.commit()
log('pushed a feature commit on the PR (the diff from the merge base still has the findings)')
start = time.time()
while time.time() - start < 400:
    env.cr.rollback(); env.invalidate_all()
    build = security_build(pr)
    if build and build != build_before and build.global_state == 'done':
        break
    time.sleep(2)
time.sleep(8)  # status delay
env.cr.rollback(); env.invalidate_all()
after, build_after = show(pr, 'fixed step')
print(f'SECURITY RESULT: exported={before} (build {build_before.id}) fixed={after} (build {build_after.id}, '
      f'link {"new build" if build_after != build_before else "reused"})', flush=True)
