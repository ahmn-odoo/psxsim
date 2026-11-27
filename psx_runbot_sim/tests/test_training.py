import inspect
import json
import tempfile
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.psx_runbot_sim.models import storyboard

from .test_sim import TestSimulator


def _full_export():
    """The minimal export of test_sim plus the three other client triggers and their configs."""
    data = TestSimulator._export(None)
    data['configs'] += [{'id': 24, 'name': 'Security-test'}, {'id': 101, 'name': 'Precommit-test'}, {'id': 4, 'name': 'Coverage-test'}]
    data['triggers'] += [
        {'id': 101, 'name': 'psae-exampleclient: security', 'project_id': [20, 'x'], 'repo_ids': [21], 'dependency_ids': [],
         'config_id': [24, 'x'], 'light_config_id': [44, 'x'], 'ci_context': 'ci/security', 'config_data': {}, 'category_id': [1, 'Default']},
        {'id': 102, 'name': 'psae-exampleclient: precommit', 'project_id': [20, 'x'], 'repo_ids': [21], 'dependency_ids': [],
         'config_id': [101, 'x'], 'light_config_id': [44, 'x'], 'ci_context': 'ci/precommit', 'config_data': {}, 'category_id': [1, 'Default']},
        {'id': 103, 'name': 'psae-exampleclient: coverage', 'project_id': [20, 'x'], 'repo_ids': [], 'dependency_ids': [2, 3, 21],
         'config_id': [4, 'x'], 'light_config_id': [44, 'x'], 'ci_context': 'ci/coverage', 'manual': True, 'config_data': {}, 'category_id': [1, 'Default']},
    ]
    return data


@tagged('post_install', '-at_install', 'psx_sim')
class TestTrainingTools(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sim = cls.env['psx.sim']
        cls.scen = cls.env['psx.sim.scenario']
        cls.trainer = cls.env['psx.sim.trainer']
        cls.icp = cls.env['ir.config_parameter'].sudo()
        for key in ('psx_sim.hold', 'psx_sim.step_mode', 'psx_sim.released', 'psx_sim.focus'):
            cls.icp.set_param(key, '')
        cls.env['psx.sim.loader'].load_data(_full_export(), client_short='unitclient')
        cls.icp.set_param('psx_sim.client_project', 'psae-unitclient')
        cls.gh_repo = cls.env['psx.sim.gh.repo'].create({'owner': 'odoo-ps', 'name': 'psae-newclient', 'default_branch': 'main'})
        # the GitHub side of the setup tool (refs, empty POST) is covered by the end-to-end checks
        Repo = type(cls.gh_repo)
        for name, fake in (('_ensure_git', lambda self: None), ('_sha', lambda self, branch: 'a' * 40)):
            patcher = patch.object(Repo, name, fake)
            patcher.start()
            cls.addClassCleanup(patcher.stop)

    def _main_trigger(self, project='psae-unitclient'):
        return self.env['runbot.trigger'].search([('project_id.name', '=', project), ('ci_context', '=', 'ci/psxrunbot')])

    # safety --------------------------------------------------------------------------------
    def test_local_dropdb_is_neutralized(self):
        with patch('odoo.addons.runbot.models.build.local_pgadmin_cursor') as cursor:
            self.env['runbot.build']._local_pg_dropdb('12345-19-0-all')
        cursor.assert_not_called()

    # gates ---------------------------------------------------------------------------------
    def test_gate_webhook_holds_delivery(self):
        self.sim._set_held({'webhook'})
        event = self.env['psx.sim.gh.event'].create({'repo_id': self.gh_repo.id, 'event': 'pull_request', 'payload': '{}', 'summary': 'x'})
        with patch('odoo.addons.psx_runbot_sim.models.sim_github.requests.post') as post:
            event._deliver()
        post.assert_not_called()
        self.assertEqual(event.state, 'queued')

    def test_gate_batch_holds_preparing(self):
        project = self.env['runbot.project'].search([('name', '=', 'psae-unitclient')])
        project.process_delay = 0
        bundle = self.env['runbot.bundle'].create({'name': '19.0-gate', 'project_id': project.id})
        batch = bundle._force()
        self.sim._set_held({'batch'})
        with patch.object(type(batch), '_prepare') as prepare:
            batch._process()
            prepare.assert_not_called()
            self.assertEqual(batch.state, 'preparing')
            self.sim._set_held(())
            batch._process()
            prepare.assert_called_once()

    def test_set_held_pauses_builder(self):
        host = self.env['runbot.host'].create({'name': 'unit-builder.sim', 'is_builder': True})
        self.sim._set_held({'builds'})
        self.assertTrue(host.paused)
        self.sim._release('builds')
        self.assertFalse(host.paused)

    def test_release_unknown_stage_raises(self):
        with self.assertRaises(ValueError):
            self.sim._release('lunch')
        with self.assertRaises(ValueError):
            self.sim._set_held({'webhook', 'lunch'})

    def _queued_event(self):
        return self.env['psx.sim.gh.event'].create({'repo_id': self.gh_repo.id, 'event': 'pull_request', 'payload': '{}', 'summary': 'x'})

    def test_next_stage_nothing_waiting(self):
        self.env['psx.sim.gh.pr'].search([]).unlink()
        self.env['psx.sim.gh.event'].search([]).unlink()
        self.trainer.set_step_mode(True)
        self.assertEqual(self.sim._held(), {'webhook', 'fetch', 'batch', 'builds', 'checks'})
        if not self.trainer._waiting_stages():
            self.assertEqual(self.trainer.next_stage(), '')
            self.assertEqual(self.sim._held(), {'webhook', 'fetch', 'batch', 'builds', 'checks'})
        self.trainer.set_step_mode(False)
        self.assertFalse(self.sim._held())
        self.assertEqual(self.trainer.next_stage(), '')

    def test_next_stage_waits_for_the_released_stage(self):
        self.env['psx.sim.gh.pr'].search([]).unlink()
        self.env['psx.sim.gh.event'].search([]).unlink()
        self.trainer.set_step_mode(True)
        event = self._queued_event()
        with patch('odoo.addons.psx_runbot_sim.models.sim_github.requests.post'):
            self.assertEqual(self.trainer.next_stage(), 'webhook')
        self.assertNotIn('webhook', self.sim._held())
        self.assertEqual(event.state, 'queued')
        self.assertEqual(self.trainer.next_stage(), 'wait:webhook', 'a second click must not skip the stage still happening')
        event.state = 'delivered'
        self.assertNotEqual(self.trainer.next_stage(), 'wait:webhook')
        self.assertIn('webhook', self.sim._held(), 'held again once it happened')

    def test_decommission_demo_twice_is_refused(self):
        self.scen.setup_tool(self.gh_repo, notify=False)
        self.scen.decommission(self.gh_repo)
        with self.assertRaises(UserError):
            self.trainer.do_decommission_demo('psae-newclient', '19.0-x')
        self.assertNotIn('builds', self.sim._held())

    def test_stale_decommission_followup_is_dropped(self):
        self.scen.setup_tool(self.gh_repo, notify=False)
        self.scen.decommission(self.gh_repo)
        self.icp.set_param('psx_sim.decommission_pending', 'psae-newclient')
        self.sim._set_held({'builds'})
        self.assertTrue(self.trainer._run_pending_followups())
        self.assertFalse(self.trainer._p('psx_sim.decommission_pending'))
        self.assertNotIn('builds', self.sim._held())

    def test_snapshot_reserved_names(self):
        with patch.object(type(self.trainer), '_psxsim') as run:
            for name in ('seed', 'part4'):
                with self.assertRaises(UserError):
                    self.trainer.snapshot(name)
            run.assert_not_called()

    def test_odoo_revert_needs_a_break(self):
        Repo = type(self.gh_repo)
        odoo = self.env['psx.sim.gh.repo'].search([('owner', '=', 'odoo'), ('name', '=', 'odoo')]) or self.env['psx.sim.gh.repo'].create({'owner': 'odoo', 'name': 'odoo'})
        self.assertTrue(odoo)
        with patch.object(Repo, '_log', lambda self, rev, limit=50: [{'subject': '[ADD] initial import'}]):
            with self.assertRaises(UserError):
                self.trainer.do_odoo_fix()
        with patch.object(Repo, '_log', lambda self, rev, limit=50: [{'subject': '[FIX] addons/sale: apply route discount on confirmation'}]):
            with self.assertRaises(UserError):
                self.trainer.do_odoo_breaks()

    # names -----------------------------------------------------------------------------------
    def test_free_branch_suffix(self):
        with patch.object(type(self.gh_repo), '_branches', lambda self: {'19.0-route-codes': 'a' * 40, '19.0-route-codes-2': 'b' * 40}):
            self.assertEqual(self.scen._free_branch(self.gh_repo, '19.0-route-codes'), '19.0-route-codes-3')
            self.assertEqual(self.scen._free_branch(self.gh_repo, '19.0-other'), '19.0-other')

    def test_run_step_twice_uses_new_branch(self):
        opened = []
        gh_repo = self.gh_repo

        def fake_open_pr(scen, branch, **kw):
            opened.append(branch)
            return scen.env['psx.sim.gh.pr'].create({'repo_id': gh_repo.id, 'number': len(opened), 'title': branch, 'head_branch': branch, 'base_branch': '19.0'})

        with patch.object(type(gh_repo), '_branches', lambda self: {}), \
                patch.object(type(self.scen), '_client_repo', lambda scen: gh_repo), \
                patch.object(type(self.scen), 'open_pr', fake_open_pr):
            self.trainer.run_step('p2_open_pr')
            self.trainer.run_step('p2_open_pr')
        self.assertEqual(opened, ['19.0-route-codes', '19.0-route-codes-2'])
        self.assertEqual(self.trainer._focus().head_branch, '19.0-route-codes-2')

    def test_step_links_follow_the_step_branch(self):
        Pr = self.env['psx.sim.gh.pr']
        values = {'repo_id': self.gh_repo.id, 'title': 'x', 'base_branch': '19.0'}
        first = Pr.create(dict(values, number=1, head_branch='19.0-discount-rules'))
        Pr.create(dict(values, number=2, head_branch='19.0-delivery-zones'))
        rerun = Pr.create(dict(values, number=3, head_branch='19.0-delivery-zones-2'))
        Pr.create(dict(values, number=4, head_branch='19.0-delivery-zones-extra'))
        self.trainer._set_focus(first)
        with patch.object(type(self.scen), '_client_repo', lambda scen: self.gh_repo):
            self.assertEqual(self.trainer._links(['pr'], branch='19.0-delivery-zones'), [{'label': 'PR #3 on GitHub', 'url': rerun.url, 'external': False}],
                             'the latest PR of the step branch (run again: -N), not the PR in focus')
            self.assertEqual(self.trainer._links(['pr', 'bundle', 'failing_build'], branch='19.0-not-opened-yet'), [],
                             'no link to another PR before the step ran')
            self.assertEqual(self.trainer._links(['pr'])[0]['label'], 'PR #1 on GitHub', 'steps without a branch follow the focus')
            part4 = next(p for p in self.trainer.storyboard_state() if p['key'] == 'part4')
            zones = next(s for s in part4['steps'] if s['key'] == 'p4_warning')
            self.assertEqual(zones['links'][0]['label'], 'PR #3 on GitHub')

    def test_developer_push_rejects_bad_branch_names(self):
        for branch in ('bad name', '-x', 'a..b', 'topic/', 'x.lock', ''):
            with self.assertRaises(UserError, msg=branch):
                self.trainer.developer_push('odoo-ps/psae-newclient', branch)
        with self.assertRaises(UserError):
            self.trainer.developer_push('odoo-ps/psae-newclient', '19.0-ok', base='19 .0')

    def test_runbot_home_is_the_client_project(self):
        client = type('Client', (), {'name': 'psae-unitclient'})()
        with patch.object(type(self.scen), '_client_repo', lambda scen: client):
            home = self.trainer.runbot_home()
        project = self.env['runbot.project'].search([('name', '=', 'psae-unitclient')])
        self.assertTrue(project)
        self.assertEqual(home, f'/runbot/{project.id}')

    # setup tool, decommission -------------------------------------------------------------------
    def test_setup_tool_creates_project_like_client(self):
        project = self.scen.setup_tool(self.gh_repo, notify=False)
        triggers = self.env['runbot.trigger'].search([('project_id', '=', project.id)])
        self.assertEqual(sorted(triggers.mapped('ci_context')), ['ci/coverage', 'ci/precommit', 'ci/psxrunbot', 'ci/security'])
        main = triggers.filtered(lambda t: t.ci_context == 'ci/psxrunbot')
        self.assertEqual(sorted(main.dependency_ids.mapped('name')), ['enterprise', 'odoo'])
        self.assertEqual(main.repo_ids.name, 'psae-newclient')
        coverage = triggers.filtered(lambda t: t.ci_context == 'ci/coverage')
        self.assertTrue(coverage.manual)
        self.assertIn('psae-newclient', coverage.dependency_ids.mapped('name'))
        remote = self.env['runbot.remote'].search([('name', '=', 'git@github.com:odoo-ps/psae-newclient')])
        self.assertEqual((remote.fetch_pull, remote.fetch_heads, remote.send_status), (True, False, True))
        self.assertEqual(remote.sudo().token, 'sim-placeholder-not-a-token')
        self.assertEqual(remote.repo_id.mode, 'hook')

    def test_setup_tool_rerun_drops_extra_dependency(self):
        project = self.scen.setup_tool(self.gh_repo, notify=False)
        trigger = self.scen.add_dependency(project.name)
        self.assertIn('psae-internal', trigger.dependency_ids.mapped('name'))
        self.scen.setup_tool(self.gh_repo, notify=False)
        self.assertEqual(sorted(trigger.dependency_ids.mapped('name')), ['enterprise', 'odoo'])
        self.assertEqual(self.env['runbot.trigger'].search_count([('project_id', '=', project.id)]), 4)

    def test_decommission_and_undo(self):
        project = self.scen.setup_tool(self.gh_repo, notify=False)
        repo = project.repo_ids
        trigger = self._main_trigger('psae-newclient')
        version = self.env['runbot.version'].search([], limit=1) or self.env['runbot.version'].create({'name': '19.0'})
        params = self.env['runbot.build.params'].create({
            'project_id': project.id, 'trigger_id': trigger.id, 'config_id': trigger.config_id.id, 'version_id': version.id})
        build = self.env['runbot.build'].create({'params_id': params.id})
        self.assertEqual(build.local_state, 'pending')
        self.scen.decommission(self.gh_repo)
        self.assertEqual(repo.mode, 'disabled')
        remote = repo.remote_ids
        self.assertEqual((remote.fetch_pull, remote.fetch_heads, remote.send_status, remote.sudo().token), (False, False, False, False))
        self.assertFalse(self.env['runbot.trigger'].search([('project_id', '=', project.id)]))
        self.assertTrue(project.hidden)
        self.assertEqual((build.local_state, build.local_result), ('done', 'killed'))
        self.scen.setup_tool(self.gh_repo, notify=False)
        self.assertEqual(repo.mode, 'hook')
        self.assertTrue(remote.send_status)
        self.assertEqual(self.env['runbot.trigger'].search_count([('project_id', '=', project.id)]), 4)
        self.assertTrue(project.hidden, 'the hidden flag stays, as on psxrunbot')

    def test_decommission_refuses_shared_dependency(self):
        Repo = self.env['psx.sim.gh.repo']
        internal = Repo.search([('name', '=', 'psae-internal')]) or Repo.create({'owner': 'odoo-ps', 'name': 'psae-internal'})
        with self.assertRaises(UserError):
            self.scen.decommission(internal)

    def test_demo_users_groups(self):
        users = self.env['psx.sim.seed']._create_users()
        dev = users.filtered(lambda u: u.login == 'dev')
        lead = users.filtered(lambda u: u.login == 'lead')
        self.assertTrue(dev.has_group('runbot.group_user'))
        self.assertFalse(dev.has_group('runbot.group_runbot_advanced_user'))
        self.assertTrue(lead.has_group('runbot.group_runbot_advanced_user'))
        self.assertFalse(lead.has_group('runbot.group_runbot_admin'))
        # no OdooBot onboarding chat on the first backend visit (keeps screenshots clean)
        for user in users | self.env.ref('base.user_admin'):
            self.assertEqual(user.odoobot_state, 'disabled', user.login)

    def test_upgrade_fixes_older_seed(self):
        """A snapshot seeded by older code (R&D with runbot's default group, OdooBot on) is fixed on upgrade."""
        seed = self.env['psx.sim.seed']
        users = seed._create_users()
        users.odoobot_state = 'not_initialized'
        rnd = self.env.ref('runbot.main_project')
        rnd.group_ids = self.env.ref('runbot.group_user')
        self.env['ir.config_parameter'].set_param('psx_sim.client_project', 'psae-unitclient')
        seed._upgrade_seeded_db()
        self.assertFalse(rnd.group_ids)
        self.assertEqual(set(users.mapped('odoobot_state')), {'disabled'})

    def test_live_ps_default(self):
        """The export of 2026-11-16 has the previous PS-Default shape; the loader gives the live one (G4)."""
        from odoo.addons.psx_runbot_sim.models.loader import live_ps_default
        old = {'vars': {'post_install_tags': '-at_install,-:WebSuite.test_unit_desktop', 'js_tags': ':WebSuite.test_unit_desktop'},
               'steps': [{'name': 'Install all'}, {'name': 'Create JS suite', 'children': [{'name': 'Test JS suite'}]},
                         {'name': 'Create extra tests', 'children': [{'name': 'Test extra'}]}]}
        text, changed = live_ps_default(json.dumps(old))
        live = json.loads(text)
        self.assertTrue(changed)
        self.assertEqual(live['vars'], {'post_install_tags': '-at_install'})
        self.assertEqual([s['name'] for s in live['steps']], ['Install all', 'Create extra tests'])
        self.assertEqual(live_ps_default(text), (text, False), 'a live shape is left as is')

    def test_security_variants_added_lines(self):
        """Part 5 variants on the delivery notes file: removed/unchanged Markup( lines are not added
        lines (green), a comment with Markup( is one added line (red, PY014). Checked on a real git diff."""
        import os
        import re
        import subprocess
        import tempfile
        repo = type('Repo', (), {'name': 'psae-unitclient', 'owner': 'odoo-ps'})()
        path = 'unitclient_sale/models/sale_order_notes.py'
        notes = self.scen._notes_file('unitclient')
        for kind, added_markup in (('security_removed', 0), ('security_comment', 1)):
            files, _message = self.scen.change_files(kind, repo, f'19.0-{kind}')
            with tempfile.TemporaryDirectory() as d:
                git = ['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false']
                subprocess.run(git[:3] + ['init', '-q'], check=True)
                os.makedirs(os.path.dirname(os.path.join(d, path)))
                with open(os.path.join(d, path), 'w') as f:
                    f.write(notes)
                subprocess.run(git + ['add', '-A'], check=True)
                subprocess.run(git + ['commit', '-qm', 'base'], check=True)
                with open(os.path.join(d, path), 'w') as f:
                    f.write(files[path])
                subprocess.run(git + ['commit', '-qam', kind], check=True)
                diff = subprocess.run(git + ['diff', 'HEAD~1..HEAD'], capture_output=True, text=True, check=True).stdout
            added = [line for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++')]
            self.assertEqual(sum(bool(re.search(r'\bMarkup\s*\(', line)) for line in added), added_markup, f'{kind}: {added}')
            self.assertTrue(any(line.startswith('-') and 'Markup(' in line for line in diff.splitlines()) or kind == 'security_comment', kind)

    def test_ignore_test_on_project_trigger(self):
        """S31, project scope: the tag goes into the trigger's dynamic_vars and back out, other keys kept."""
        trigger = self._main_trigger()
        trigger.config_data = {'dynamic_vars': {'split_builds': '{{split_2}}'}}
        client = type('Client', (), {'name': 'psae-unitclient'})()
        with patch.object(type(self.scen), '_client_repo', lambda scen: client), \
                patch.object(type(self.trainer), 'do_force_base', lambda trainer, project=None: None):
            self.trainer.do_ignore_test(scope='project')
            self.assertEqual(trigger.config_data, {'dynamic_vars': {'split_builds': '{{split_2}}', 'ignored_tests': storyboard.STANDARD_TEST_TAG}})
            self.trainer.do_ignore_test(scope='project', off=True)
        self.assertEqual(trigger.config_data, {'dynamic_vars': {'split_builds': '{{split_2}}'}})

    def test_rebase_push_shares_the_rewrite_path(self):
        """Part 3 step 4: do_rebase_push is scenario.rewrite(mode rebase) on the PR's branch and base, the code
        path the build-reuse checks use (dry run, acceptance), committed by the PR's author."""
        pr = self.env['psx.sim.gh.pr'].create({'repo_id': self.gh_repo.id, 'number': 7, 'title': 'x', 'head_branch': '19.0-dispatch-board',
                                               'base_branch': '19.0', 'author': 'omar-dw'})
        calls = []

        def fake_rewrite(scen, branch, mode='reword', repo=None, base='19.0', author=None):
            calls.append((branch, mode, repo, base, author))
            return 'b' * 40

        with patch.object(type(self.scen), '_client_repo', lambda scen: self.gh_repo), \
                patch.object(type(self.scen), 'rewrite', fake_rewrite):
            result = self.trainer.run_step('p3_rebase_push')
        self.assertEqual(calls, [('19.0-dispatch-board', 'rebase', pr.repo_id, '19.0', 'omar-dw')])
        self.assertIn('synchronize', result['message'])

    def test_storyboard_state_part1_no_demo(self):
        parts = {p['key']: p for p in self.trainer.storyboard_state()}
        self.assertFalse(parts['part1']['demo'])
        self.assertEqual(parts['part1']['steps'], [])
        self.assertTrue(parts['part2']['demo'])
        self.assertEqual(parts['part6']['minutes'], 8.5)

    # storyboard ---------------------------------------------------------------------------------
    def test_storyboard_keys_unique(self):
        keys = [s['key'] for s in storyboard.steps()]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual([p['key'] for p in storyboard.PARTS], ['part0', 'part1', 'part2', 'part3', 'part4', 'part5', 'part6', 'part7'])
        self.assertEqual(storyboard.prepared_parts(), ['part1', 'part2', 'part3', 'part4', 'part5', 'part6', 'part7'])
        # storyboard brief v4 section 4 (deck of 2026-11-25): minutes and demo minutes of the parts
        self.assertEqual([p['minutes'] for p in storyboard.PARTS], [2, 6, 29, 8, 22, 8, 8.5, 9])
        self.assertEqual([p['demo_minutes'] for p in storyboard.PARTS], [0, 0, 16, 5, 11, 4, 3, 6])
        self.assertEqual(storyboard.part('part6')['title'], 'Access on a shared instance')
        self.assertEqual(storyboard.part('part1')['title'], 'What is psxrunbot')
        self.assertFalse(storyboard.part('part0')['steps'])
        # Part 1: no steps, no demo, its prepared state kept for screenshots
        part1 = storyboard.part('part1')
        self.assertFalse(part1['steps'])
        self.assertFalse(part1['demo'])
        self.assertTrue(part1['state'])
        self.assertEqual([p['key'] for p in storyboard.PARTS if p['demo']], ['part2', 'part3', 'part4', 'part5', 'part6', 'part7'])
        # the new step order of Parts 2 and 3, optional steps as in the brief
        part2 = [s['key'] for s in storyboard.part('part2')['steps']]
        self.assertEqual(part2, ['p2_push_no_pr', 'p2_step_mode', 'p2_open_pr', 'p2_step_mode_off', 'p2_batch', 'p2_coverage', 'p2_inside',
                                 'p2_draft', 'p2_ready', 'p2_rapid', 'p2_red_child', 'p2_reuse', 'p2_rebuild', 'p2_finished', 'p2_base'])
        part3 = [s['key'] for s in storyboard.part('part3')['steps']]
        self.assertEqual(part3, ['p3_merge', 'p3_request_fetch', 'p3_new_batch', 'p3_rebase_push', 'p3_release', 'p3_next_event', 'p3_pins', 'p3_daily'])
        optional = {p['key']: [i for i, s in enumerate(p['steps'], 1) if s['optional']] for p in storyboard.PARTS}
        self.assertEqual(optional['part2'], [6, 15])
        self.assertEqual(optional['part3'], [6, 7, 8])
        self.assertEqual(optional['part4'], [2, 7, 8, 9, 13, 14])
        self.assertEqual(storyboard.step('p3_rebase_push')['action'], 'do_rebase_push')
        self.assertIsNone(storyboard.step('p3_rebase_push')['scope'])
        self.assertEqual(storyboard.step('p2_finished')['links'][:8], ['project', 'repo', 'pr', 'bundle', 'batch', 'triggers', 'build', 'children'])
        for step in storyboard.steps():
            self.assertNotIn('level', step)
            self.assertIn(step['scope'], (None,) + storyboard.SCOPES, step['key'])
        for part in storyboard.PARTS:
            self.assertTrue(part['article'], part['key'])

    def test_storyboard_actions_resolve(self):
        for step in storyboard.steps():
            if not step['action']:
                self.assertTrue(step['links'], f"{step['key']}: a show step needs links")
                continue
            method = getattr(type(self.trainer), step['action'], None)
            self.assertTrue(method, f"{step['key']}: unknown action {step['action']}")
            inspect.signature(method).bind(self.trainer, **step['args'])
        for step in storyboard.steps():
            if step['followup']:
                method = getattr(type(self.trainer), step['followup']['action'], None)
                self.assertTrue(method, f"{step['key']}: unknown follow-up {step['followup']['action']}")
                inspect.signature(method).bind(self.trainer, **step['followup']['args'])

    def test_storyboard_asks(self):
        """Storyboard brief v3, G3: the ASK lines of the speaker notes, on the steps of their scenarios."""
        asks = {s['key']: s['ask'] for s in storyboard.steps() if s['ask']}
        self.assertEqual(asks['p2_rapid'], 'I push twice, 30 seconds apart. How many batches?')
        # the two new ASK lines of the deck of 2026-11-25 (storyboard brief v4)
        self.assertEqual(asks['p2_red_child'], 'Test post install is red. What does the PR show, and what do you open?')
        self.assertEqual(asks['p3_new_batch'], '19.0 has a new batch. Does my new batch use it?')
        self.assertNotIn('ci/psxrunbot has child builds. If one child fails, what colour is the parent?', asks.values())
        self.assertNotIn('p2_finished', asks)
        covered = {c for s in storyboard.steps() if s['ask'] for c in s['covers']}
        # S1 has no ASK since brief v4: its question was the Part 1 one (parent colour), dropped; Part 2 step 14 has none
        for scenario in ('S2', 'S3', 'S4', 'S5', 'S18', 'S20', 'S7', 'S8', 'S11', 'S30'):
            self.assertIn(scenario, covered)

    def test_storyboard_covers_m1(self):
        covered = {c for s in storyboard.steps() for c in s['covers']}
        for scenario in ('S1', 'S2', 'S3', 'S4', 'S5', 'S7', 'S8', 'S10', 'S18', 'S22', 'S24'):
            self.assertIn(scenario, covered)
        self.assertIn('#### 2.2 Turn step mode on', storyboard.as_markdown())

    def test_storyboard_notes_format(self):
        """Every step note starts with a section heading; a "Do:" section is numbered;
        sections are separated by exactly one blank line (see storyboard.py, "Notes").
        House rules of the console text: no em dashes, no double hyphens as dashes,
        and none of the facts the plan does not teach."""
        headings = ('Ask the room first:', 'Do:', 'Say:', 'Show:')
        not_taught = ('administrator', 'branch protection', 'install_module_pattern', 'modules to install" field')
        texts = [(s['key'], s['say']) for s in storyboard.steps()] + [(p['key'], p['intro']) for p in storyboard.PARTS]
        # simulated autorebase has no console step and no console text (storyboard brief v4, G7)
        for key, text in texts + [(s['key'], s['label'] + ' ' + (s['ask'] or '')) for s in storyboard.steps()]:
            self.assertNotIn('autorebase', text.lower(), key)
        # Part 6: the scopes are rings, never columns
        for step in storyboard.part('part6')['steps']:
            self.assertNotIn('column', step['say'].lower(), step['key'])
        self.assertNotIn('column', storyboard.part('part6')['intro'].lower())
        for step in storyboard.steps():
            lines = step['say'].split('\n')
            self.assertIn(lines[0], headings, step['key'])
            if 'Do:' in lines:
                self.assertTrue(lines[lines.index('Do:') + 1].startswith('1. '), step['key'])
            for line in lines:
                self.assertEqual(line, line.strip(), f"{step['key']}: {line!r}")
        for key, text in texts:
            self.assertNotIn('\n\n\n', text, key)
            self.assertNotIn('\u2014', text, key)
            self.assertNotIn(' -- ', text, key)
            for fact in not_taught:
                self.assertNotIn(fact, text.lower(), key)

    # trainer --------------------------------------------------------------------------------------
    def test_timeline_shape_without_pr(self):
        self.env['psx.sim.gh.pr'].search([]).unlink()
        tl = self.trainer.timeline()
        self.assertIsNone(tl['pr'])
        self.assertEqual([s['key'] for s in tl['stages']], ['webhook', 'fetch', 'batch', 'builds', 'checks'])
        state = self.trainer.state()
        self.assertGreaterEqual(set(state), {'timeline', 'engine', 'open_prs', 'speed', 'users', 'snapshots'})
        parts = self.trainer.storyboard_state()
        self.assertEqual(len(parts), 8)
        self.assertFalse(parts[0]['has_state'] or parts[0]['prepared'], 'Part 0 has no prepared state')

    def test_goto_missing_snapshot_message(self):
        with patch.object(type(self.trainer), '_snapshots', lambda self: ['seed']), patch.object(type(self.trainer), '_psxsim') as run:
            with self.assertRaises(UserError) as error:
                self.trainer.goto('part3')
            self.assertIn('./psxsim prepare', str(error.exception))
            run.assert_not_called()
            with patch.object(type(self.trainer), '_snapshot_db_exists', lambda self, name: False):
                with self.assertRaises(UserError) as error:
                    self.trainer.goto('seed')
                self.assertIn('incomplete', str(error.exception))
            with patch.object(type(self.trainer), '_snapshot_db_exists', lambda self, name: True):
                self.assertEqual(self.trainer.goto('seed'), {'restarting': True, 'name': 'seed'})
            run.assert_called_once_with('reset', 'seed')

    def test_set_speed_preset_psxrunbot(self):
        self.trainer.set_speed(preset='psxrunbot')
        self.assertEqual(set(self.env['runbot.project'].search([]).mapped('process_delay')), {60})
        self.assertEqual(self.icp.get_param('psx_sim.status_delay'), '120')
        self.assertEqual(self.trainer.speed()['preset'], 'psxrunbot')
        with self.assertRaises(UserError):
            self.trainer.set_speed(preset='warp')

    # config testing ---------------------------------------------------------------------------------
    def test_compare_changed_field(self):
        rows = self.env['psx.sim.config'].compare(
            {'trigger': {'a': {'manual': False, 'x': 1}, 'gone': {}}}, {'trigger': {'a': {'manual': True, 'x': 1}, 'new': {}}})
        self.assertEqual(rows, [
            {'model': 'trigger', 'record': 'a', 'change': 'changed', 'fields': {'manual': [False, True]}},
            {'model': 'trigger', 'record': 'gone', 'change': 'removed', 'fields': {}},
            {'model': 'trigger', 'record': 'new', 'change': 'added', 'fields': {}},
        ])

    def test_drift_after_local_edit(self):
        cfg = self.env['psx.sim.config']
        cfg.store_baseline()
        self.assertEqual(cfg.drift(), [])
        self._main_trigger().manual = True
        rows = cfg.drift()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['fields'], {'manual': [False, True]})
        self.assertEqual(rows[0]['record'], 'psae-unitclient / psae-unitclient')

    def test_snapshot_has_no_token(self):
        remote = self.env['psx.sim.config'].snapshot()['remote']['git@github.com:odoo-ps/psae-unitclient']
        self.assertNotIn('token', remote)
        self.assertTrue(remote['has_token'])

    def test_diff_export_rolls_back(self):
        data = _full_export()
        data['triggers'][0]['manual'] = True
        with tempfile.NamedTemporaryFile('w', suffix='.json') as f:
            json.dump(data, f)
            f.flush()
            rows = self.env['psx.sim.config'].diff_export(f.name, client_short='unitclient')
        changed = [(r['record'], r['fields']) for r in rows if r['model'] == 'trigger' and r['change'] == 'changed']
        self.assertEqual(changed, [('psae-unitclient / psae-unitclient', {'manual': [False, True]})])
        self.assertFalse(self._main_trigger().manual, 'nothing is changed by the diff')

    def test_whatif_rolls_back_on_error(self):
        project = self.env['runbot.project'].search([('name', '=', 'psae-unitclient')])
        if not self.env['runbot.bundle'].search([('project_id', '=', project.id), ('name', '=', '19.0')]):
            self.env['runbot.bundle'].create({'name': '19.0', 'project_id': project.id, 'is_base': True})
        batches = self.env['runbot.batch'].search_count([])
        with patch('odoo.addons.runbot.models.batch.Batch._prepare', side_effect=ValueError('boom')):
            with self.assertRaises(UserError) as error:
                self.env['psx.sim.config'].whatif('psae-unitclient', bundle='base')
        self.assertIn('boom', str(error.exception))
        self.assertEqual(self.env['runbot.batch'].search_count([]), batches)
        with self.assertRaises(UserError):
            self.env['psx.sim.config'].whatif('no-such-project')

    def test_fetch_preview_base_only(self):
        res = self.env['psx.sim.config'].fetch_preview('psae-unitclient')
        self.assertTrue(any('refs/pull/*/head' in spec for spec in res['refspecs']), res['refspecs'])
        self.assertFalse(any('refs/heads/* ->' in spec for spec in res['refspecs']), 'Fetch branches is off')
        with self.assertRaises(UserError):
            self.env['psx.sim.config'].fetch_preview('nope')


@tagged('post_install', '-at_install', 'psx_sim')
class TestTrainerPages(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['psx.sim.seed']._create_users()
        cls.env.ref('base.user_admin').group_ids = [(4, cls.env.ref('runbot.group_runbot_admin').id)]

    def _json(self, url, params):
        return self.url_open(url, json={'jsonrpc': '2.0', 'method': 'call', 'params': params}).json()

    def test_trainer_page_admin(self):
        self.authenticate('admin', 'admin')
        response = self.url_open('/sim/trainer')
        self.assertEqual(response.status_code, 200)
        self.assertIn('psx_console', response.text)
        state = self._json('/sim/trainer/state', {})['result']
        self.assertEqual(len(state['parts']), 8)

    def test_trainer_call_rejects_unknown_method(self):
        self.authenticate('admin', 'admin')
        self.assertIn('error', self._json('/sim/trainer/call', {'method': 'unlink', 'args': {}}))
        res = self._json('/sim/trainer/call', {'method': 'goto', 'args': {'name': 'part9'}})
        self.assertEqual(res['result']['ok'], False)
        self.assertIn('does not exist', res['result']['error'])

    def test_trainer_call_acts_like_the_scripts(self):
        """Console actions run with the rights of the prepare/test scripts (runbot's batch logs are
        superuser-only), as the admin who clicked; a demo user still cannot call them."""
        seen = {}

        def fake(trainer, project=None):
            seen.update(su=trainer.env.su, login=trainer.env.user.login)
            return {'message': 'ok'}

        self.authenticate('admin', 'admin')
        with patch.object(type(self.env['psx.sim.trainer']), 'do_force_base', fake):
            res = self._json('/sim/trainer/call', {'method': 'do_force_base', 'args': {}})
            self.assertTrue(res['result']['ok'])
            self.assertEqual(seen, {'su': True, 'login': 'admin'})
            self.url_open('/sim/as/dev?redirect=/runbot')
            seen.clear()
            self.assertIn('error', self._json('/sim/trainer/call', {'method': 'do_force_base', 'args': {}}))
            self.assertFalse(seen)

    def test_switch_user(self):
        self.authenticate('admin', 'admin')
        response = self.url_open('/sim/as/dev?redirect=/sim/trainer')
        self.assertEqual(response.status_code, 200)
        self.assertIn('/sim/as/admin', response.text)
        self.assertNotIn('psx_console', response.text)
        self.assertEqual(self._json('/sim/trainer/state', {})['result'], {'switched': 'dev'})
        response = self.url_open('/sim/as/admin?redirect=/sim/trainer')
        self.assertIn('psx_console', response.text)

    def test_switch_refuses_other_login(self):
        self.authenticate('admin', 'admin')
        self.assertEqual(self.url_open('/sim/as/root').status_code, 404)
        self.assertEqual(self.url_open('/sim/as/__system__').status_code, 404)
