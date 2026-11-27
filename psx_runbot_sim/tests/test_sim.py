import os

import requests
import requests.adapters

from odoo.tests import TransactionCase, tagged

from odoo.addons.psx_runbot_sim import safety
from odoo.addons.psx_runbot_sim.models.loader import find_secret


@tagged('post_install', '-at_install', 'psx_sim')
class TestSimulator(TransactionCase):

    @staticmethod
    def _export(self=None):
        """Minimal export shaped like psxrunbot_export.py output, with invented names and fake secrets."""
        return {
            'projects': [
                {'id': 1, 'name': 'R&D', 'process_delay': 60, 'group_ids': []},
                {'id': 10, 'name': 'psae-internal', 'process_delay': 60, 'use_light_draft': True, 'group_ids': [21]},
                {'id': 20, 'name': 'psae-exampleclient', 'process_delay': 60, 'use_light_draft': True, 'group_ids': [21]},
            ],
            'repos': [
                {'id': 2, 'name': 'odoo', 'project_id': [1, 'R&D'], 'modules': '-*', 'server_files': 'odoo-bin', 'manifest_files': '__manifest__.py', 'addons_paths': 'addons,odoo/addons', 'mode': 'hook'},
                {'id': 3, 'name': 'enterprise', 'project_id': [1, 'R&D'], 'modules': '-*', 'manifest_files': '__manifest__.py', 'mode': 'hook', 'sequence': 1},
                {'id': 11, 'name': 'psae-internal', 'project_id': [10, 'psae-internal'], 'modules': '-*', 'manifest_files': '__manifest__.py', 'mode': 'hook'},
                {'id': 21, 'name': 'psae-exampleclient', 'project_id': [20, 'psae-exampleclient'], 'manifest_files': '__manifest__.py', 'mode': 'hook'},
            ],
            'remotes': [
                {'id': 2, 'name': 'git@github.com:odoo/odoo', 'repo_id': [2, 'odoo'], 'fetch_heads': True},
                {'id': 3, 'name': 'git@github.com:odoo/enterprise', 'repo_id': [3, 'enterprise'], 'fetch_heads': True},
                {'id': 12, 'name': 'git@github.com:odoo-ps/psae-internal', 'repo_id': [11, 'psae-internal'], 'fetch_pull': True, 'send_status': True},
                {'id': 22, 'name': 'git@github.com:odoo-ps/psae-exampleclient', 'repo_id': [21, 'psae-exampleclient'], 'fetch_pull': True, 'send_status': True},
            ],
            'configs': [{'id': 8, 'name': 'PS-Default-test', 'description': 'test'}, {'id': 44, 'name': 'Dummy-test'}],
            'config_steps': [{'id': 141, 'name': 'dummy_noop_test', 'job_type': 'python', 'python_code': "log('noop')\n"}],
            'config_step_orders': [{'id': 1, 'sequence': 10, 'config_id': [44, 'Dummy-test'], 'step_id': [141, 'dummy_noop_test']}],
            'triggers': [
                {'id': 100, 'name': 'psae-exampleclient', 'project_id': [20, 'x'], 'repo_ids': [21], 'dependency_ids': [2, 3, 11],
                 'config_id': [8, 'x'], 'light_config_id': [44, 'x'], 'ci_context': 'ci/psxrunbot', 'config_data': {}, 'category_id': [1, 'Default']},
            ],
            'module_filters': [{'id': 1, 'trigger_id': [999, 'some-other-client'], 'repo_id': [2, 'odoo'], 'modules': '-*'}],
            'config_parameters': [
                {'key': 'runbot.runbot_timeout', 'value': '10000'},
                {'key': 'runbot.runbot_logdb_uri', 'value': 'postgres://user:not-a-real-password@example.com/db'},
                {'key': 'runbot.some_uri', 'value': 'postgres://user:also-fake@example.com/db'},
            ],
            'server_actions': [
                {'id': 1, 'name': 'Create PS project', 'model_id': [221, 'Project'], 'code': "token = 'ghp_" + 'x' * 36 + "'", 'usage': 'ir_actions_server'},
                {'id': 2, 'name': 'Request fetch', 'model_id': [212, 'Bundle'], 'code': 'records', 'usage': 'ir_actions_server'},
            ],
            'categories': [{'id': 1, 'name': 'Default', 'icon': 'gear', 'active': True}],
            'error_regexes': [], 'bundles': [], 'views': [], 'crons': [], 'automations': [],
        }

    def test_loader_renames_and_refuses_secrets(self):
        res = self.env['psx.sim.loader'].load_data(self._export(), client_short='testclient')
        self.assertEqual(res['client_project'], 'psae-testclient')
        self.assertTrue(self.env['runbot.project'].search([('name', '=', 'psae-testclient')]))
        self.assertFalse(self.env['runbot.project'].search([('name', 'ilike', 'exampleclient')]))
        self.assertFalse(self.env['runbot.trigger'].search([('name', 'ilike', 'exampleclient')]))
        self.assertFalse(self.env['runbot.remote'].search([('name', 'ilike', 'exampleclient')]))
        refused = '\n'.join(res['refused'])
        self.assertIn('Create PS project', refused)
        self.assertIn('runbot.some_uri', refused)
        self.assertFalse(self.env['ir.actions.server'].search([('name', '=', 'Create PS project')]))
        self.assertFalse(self.env['ir.config_parameter'].get_param('runbot.runbot_logdb_uri'))
        self.assertEqual(self.env['ir.config_parameter'].get_param('runbot.runbot_timeout'), '10000')
        remote = self.env['runbot.remote'].search([('name', '=', 'git@github.com:odoo-ps/psae-testclient')])
        self.assertEqual(remote.sudo().token, 'sim-placeholder-not-a-token')
        self.assertFalse(self.env['runbot.trigger'].search([('name', '=', 'some-other-client')]))

    def test_loader_one_client_of_several(self):
        """An export with two clients (one per config to compare): the client with the most triggers is
        simulated even if listed after the other; the other client's project, repo, remote and trigger are
        not loaded (real names), its config is."""
        data = self._export()
        data['projects'].insert(2, {'id': 30, 'name': 'psae-otherclient', 'process_delay': 60, 'group_ids': [21]})
        data['repos'].append({'id': 31, 'name': 'psae-otherclient', 'project_id': [30, 'x'], 'manifest_files': '__manifest__.py', 'mode': 'hook'})
        data['remotes'].append({'id': 32, 'name': 'git@github.com:odoo-ps/psae-otherclient', 'repo_id': [31, 'x'], 'fetch_pull': True})
        data['configs'].append({'id': 102, 'name': 'PS-Custom-Only-test'})
        data['triggers'].append({'id': 300, 'name': 'psae-otherclient', 'project_id': [30, 'x'], 'repo_ids': [31], 'dependency_ids': [2, 3],
                                 'config_id': [102, 'x'], 'light_config_id': [44, 'x'], 'ci_context': 'ci/psxrunbot', 'config_data': {}, 'category_id': [1, 'Default']})
        data['triggers'].append({'id': 101, 'name': 'psae-exampleclient: security', 'project_id': [20, 'x'], 'repo_ids': [21], 'dependency_ids': [],
                                 'config_id': [44, 'x'], 'ci_context': 'ci/security', 'config_data': {}, 'category_id': [1, 'Default']})
        res = self.env['psx.sim.loader'].load_data(data, client_short='testclient')
        self.assertEqual(res['client_project'], 'psae-testclient')
        self.assertEqual(len(self.env['runbot.trigger'].search([('project_id.name', '=', 'psae-testclient')])), 2)
        for model in ('runbot.project', 'runbot.repo', 'runbot.remote', 'runbot.trigger'):
            self.assertFalse(self.env[model].with_context(active_test=False).search([('name', 'ilike', 'otherclient')]), model)
        self.assertTrue(self.env['runbot.build.config'].search([('name', '=', 'PS-Custom-Only-test')]))
        self.assertIn('1 other client project(s) of the export not loaded', '\n'.join(res['summary']))

    def test_loader_mirrors_project_groups(self):
        """R&D has no required group in the export: runbot's default (runbot.group_user) must not stay, or the
        commit rule (user.group_ids, direct groups only) hides odoo/enterprise commits from an advanced user."""
        self.env['psx.sim.loader'].load_data(self._export(), client_short='testclient')
        rnd = self.env.ref('runbot.main_project')
        self.assertFalse(rnd.group_ids)
        ps_group = self.env['res.groups'].search([('name', '=', 'PS (simulated Runbot/PS group)')])
        self.assertEqual(self.env['runbot.project'].search([('name', '=', 'psae-testclient')]).group_ids, ps_group)
        users = self.env['psx.sim.seed']._create_users()
        commits = self.env['runbot.commit'].create([
            {'name': 'a' * 40, 'repo_id': self.env['runbot.repo'].search([('name', '=', 'odoo')]).id},
            {'name': 'b' * 40, 'repo_id': self.env['runbot.repo'].search([('name', '=', 'psae-testclient')]).id},
        ])
        for user in users:
            commits.with_user(user).check_access('read')

    def test_find_secret(self):
        self.assertTrue(find_secret("x = 'ghp_" + 'a' * 36 + "'"))
        self.assertTrue(find_secret('postgres://u:p@host/db'))
        self.assertTrue(find_secret("dsn = 'host=db user=runbot password=hunter2fake dbname=logs'"))
        self.assertTrue(find_secret('PGPASSWORD=fakefake psql -h db'))
        self.assertFalse(find_secret("password = fields.Char()"))
        self.assertFalse(find_secret('postgres:///runbot_logs'))
        self.assertFalse(find_secret('git@github.com:odoo-ps/psae-x'))
        self.assertFalse(find_secret('psxrunbot.odoo.com'))

    def test_network_guard(self):
        # Odoo's test framework patches Session.send itself: call the guarded adapter directly
        request = requests.Request('GET', 'https://api.github.com/user').prepare()
        with self.assertRaises(safety.BlockedRequest):
            requests.adapters.HTTPAdapter().send(request, timeout=2)
        self.assertEqual(os.environ.get('GIT_ALLOW_PROTOCOL'), 'file')

    def test_fake_github_api(self):
        repo = self.env['psx.sim.gh.repo'].create({'owner': 'odoo-ps', 'name': 'psae-apitest'})
        self.env['psx.sim.gh.pr'].create({'repo_id': repo.id, 'number': 7, 'title': 'T', 'head_branch': '19.0-x', 'base_branch': '19.0', 'author': 'dev'})
        api = self.env['psx.sim.gh.api']
        info = api._handle('/repos/odoo-ps/psae-apitest/pulls/7')
        self.assertEqual(info['head']['label'], 'odoo-ps:19.0-x')
        self.assertEqual(info['base']['ref'], '19.0')
        api._handle('/repos/odoo-ps/psae-apitest/statuses/' + 'a' * 40, {'context': 'ci/psxrunbot', 'state': 'success', 'description': 'ok', 'target_url': 'http://x'})
        self.assertEqual(self.env['psx.sim.gh.status'].search([('repo_id', '=', repo.id)]).context, 'ci/psxrunbot')
        with self.assertRaises(requests.HTTPError):
            api._handle('/repos/odoo-ps/psae-apitest/pulls/8')
        with self.assertRaises(requests.HTTPError):
            api._handle('/repos/odoo/unknown/pulls/1')

    def test_remote_github_goes_to_simulator(self):
        repo = self.env['psx.sim.gh.repo'].create({'owner': 'odoo-ps', 'name': 'psae-remotetest'})
        self.env['psx.sim.gh.pr'].create({'repo_id': repo.id, 'number': 3, 'title': 'T', 'head_branch': '19.0-y', 'base_branch': '19.0'})
        project = self.env['runbot.project'].create({'name': 'psae-remotetest'})
        rb_repo = self.env['runbot.repo'].create({'name': 'psae-remotetest', 'project_id': project.id, 'mode': 'disabled'})
        remote = self.env['runbot.remote'].create({'name': 'git@github.com:odoo-ps/psae-remotetest', 'repo_id': rb_repo.id})
        self.assertEqual(remote._github('/repos/:owner/:repo/pulls/3')['number'], 3)

    def test_git_config_rewrite(self):
        project = self.env['runbot.project'].create({'name': 'psae-configtest'})
        rb_repo = self.env['runbot.repo'].create({'name': 'psae-configtest', 'project_id': project.id})
        self.env['runbot.remote'].create({'name': 'git@github.com:odoo-ps/psae-configtest', 'repo_id': rb_repo.id, 'fetch_heads': False, 'fetch_pull': True})
        config = str(self.env['ir.ui.view']._render_template('runbot.git_config', {'repo': rb_repo}))
        self.assertIn('insteadOf = git@github.com:', config)
        self.assertIn('fetch = +refs/pull/*/head:', config)

    def test_fake_docker_is_installed(self):
        import docker
        from odoo.addons.psx_runbot_sim import fake_docker
        self.assertIsInstance(docker.from_env(), fake_docker.FakeDockerClient)
