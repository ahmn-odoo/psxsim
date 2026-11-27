# Prepared states of the training parts (run by `./psxsim prepare`, from the seed, processes running).
# Each function drives the simulator like a developer would and waits for the real engine to finish.
# Names here are the fixed names of the storyboard (models/storyboard.py) and of the README naming table.
trainer = env['psx.sim.trainer']
scen = env['psx.sim.scenario']


def _open(branch, kind='feature', author='lina-dw', draft=False, repo=None):
    res = trainer.do_open_pr(branch, kind=kind, author=author, draft=draft, repo=repo)
    env.cr.commit()
    print('  ', branch, kind, flush=True)
    return res


def _settle(timeout=900):
    ok = trainer.wait(timeout=timeout)
    if not ok:
        print('   !! engine still busy:', trainer._busy(), flush=True)
    return ok


def _two_green():
    _open('19.0-route-codes', author='lina-dw')
    ok = _settle()
    _open('19.0-dispatch-board', author='omar-dw')
    return _settle() and ok


def prepare_part1():
    # Part 1 has no demo (deck of 2026-11-25): this state is kept for screenshots and the article only.
    # The finished PR is walked at the end of Part 2 (step 14), on the state the Part 2 demo leaves.
    _open('19.0-route-codes', author='lina-dw')
    ok = _settle()
    trainer.do_focus('19.0-route-codes')
    env.cr.commit()
    return ok


def prepare_part2():
    # Part 2 starts from the seed: the PR flow is shown live
    return True


def prepare_part3():
    return _two_green()


def prepare_part4():
    ok = True
    # one PR per failure of the catalog, built against a green base (security and precommit PRs belong to Part 5)
    for branch, kind, author in [
        ('19.0-discount-rules', 'test_fail', 'lina-dw'),
        ('19.0-dispatch-export', 'test_error', 'omar-dw'),
        ('19.0-delivery-zones', 'warning', 'lina-dw'),
        ('19.0-order-priority', 'install_traceback', 'omar-dw'),
        ('19.0-export-flag', 'xml_error', 'omar-dw'),
        ('19.0-delivery-slots', 'flaky', 'lina-dw'),
    ]:
        _open(branch, kind=kind, author=author)
        ok = _settle() and ok
    # standard failure: odoo/odoo breaks a test, the client 19.0 base gets a new (red) batch,
    # then a clean PR fails with the same error
    trainer.do_odoo_breaks()
    env['ir.config_parameter'].sudo().set_param('psx_sim.force_base_after_fetch', '1')
    env.cr.commit()
    ok = _settle() and ok
    _open('19.0-loyalty-points', author='omar-dw')
    ok = _settle() and ok
    trainer.do_focus('19.0-discount-rules')
    env.cr.commit()
    return ok


def _merge_and_fetch(branch, kind, author):
    """A PR merged into 19.0, then fetched (Request fetch on the client 19.0 bundle) and built,
    so that the PRs opened next branch from it and their base batch has it."""
    _open(branch, kind=kind, author=author)
    ok = _settle()
    trainer.do_merge(branch)
    env.cr.commit()
    trainer.do_request_fetch(project=scen._client_repo().name)
    env.cr.commit()
    return _settle() and ok


def _first_batch_race():
    """S29 as seen on psxrunbot (batch 716384, 2026-11-20): a client repo just set up; its first PR is fetched
    together with 19.0, and "Start a new batch" on the PR's bundle prepares at once (frontend.py::force_bundle)
    while the project's first 19.0 batch is still preparing (process delay). No finished base batch: no merge
    base (batch.py::Batch._prepare), check_security logs "No mergebase found". The 19.0 batch is kept
    preparing with the simulator's "batch" hold while the PR's batch is forced: a delay only."""
    sim = env['psx.sim']
    repo = env['psx.sim.seed'].create_client_repo('sandgate', 'Sand Gate Builders')
    scen.setup_tool(repo, notify=False)
    sim._set_held(sim._held() | {'batch'})
    env.cr.commit()
    _open('19.0-site-visits', author='omar-dw', repo=repo.name)
    pr = trainer._pr('19.0-site-visits', repo.name)
    trainer._wait_fetched(pr, pr.head_sha, timeout=120)
    base = trainer._base_bundle(repo.name)
    print('   19.0 batch of', repo.name, base.last_batch.state, flush=True)
    trainer.do_force_bundle('19.0-site-visits', repo=repo.name)
    env.cr.commit()
    sim._set_held(sim._held() - {'batch'})
    env.cr.commit()
    return _settle()


def prepare_part5():
    # delivery notes with Markup( lines on 19.0: the security variants change that file
    ok = _merge_and_fetch('19.0-delivery-notes', 'notes', 'lina-dw')
    for branch, kind, author in [
        ('19.0-route-report', 'security', 'omar-dw'),
        ('19.0-report-cleanup', 'security_removed', 'lina-dw'),
        ('19.0-report-comment', 'security_comment', 'lina-dw'),
        ('19.0-customer-import', 'limit', 'omar-dw'),
        ('19.0-drop-precommit', 'no_precommit', 'lina-dw'),
        ('19.0-receipt-markup', 'markup', 'omar-dw'),
    ]:
        _open(branch, kind=kind, author=author)
        ok = _settle() and ok
    ok = _first_batch_race() and ok
    # an untidy file reaches 19.0 (merged with a red ci/precommit); the next PR touches another file
    ok = _merge_and_fetch('19.0-confirmation-trace', 'precommit', 'omar-dw') and ok
    _open('19.0-log-confirmations', kind='feature', author='lina-dw')
    ok = _settle() and ok
    trainer.do_focus('19.0-route-report')
    env.cr.commit()
    return ok


def prepare_part6():
    ok = _two_green()
    # a custom line left behind on 19.0-dispatch-board, with its "(custom)" check (reviewer check backup)
    trainer.do_ignore_test('19.0-dispatch-board', scope='bundle')
    env.cr.commit()
    ok = _settle() and ok
    trainer.do_focus('19.0-route-codes')
    env.cr.commit()
    return ok


def prepare_part7():
    _open('19.0-route-codes', author='lina-dw')
    ok = _settle()
    _open('19.0-price-lists', author='yusuf-ps', repo='psae-saltmarsh')
    ok = _settle() and ok
    # an old client repo: set up by the tool (project, triggers, 19.0 base batch), webhook lost since
    repo = env['psx.sim.seed'].create_client_repo('palmgate', 'Palm Gate Interiors')
    scen.setup_tool(repo)
    env.cr.commit()
    ok = _settle() and ok
    repo.hook_events = 'none'
    trainer.do_focus('19.0-route-codes')
    env.cr.commit()
    return ok


def prepare(part):
    icp = env['ir.config_parameter'].sudo()
    before = icp.get_param('psx_sim.step_seconds')
    icp.set_param('psx_sim.step_seconds', '3')
    env.cr.commit()
    ok = globals()[f'prepare_{part}']()
    icp.set_param('psx_sim.step_seconds', before or '6')
    icp.set_param('psx_sim.done_steps', '')
    env.cr.commit()
    return bool(ok)
