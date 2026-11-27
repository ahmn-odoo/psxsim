"""Repository lifecycle, reproduced with the same writes psxrunbot receives:

* the department setup tool (new client repo, re-run),
* decommissioning (repo transferred to the client's organisation),
* the transfer itself on the simulated GitHub side,
* config experiments used by the training (branch naming rule, testing only
  some modules).

Nothing here writes results: these methods change configuration, then the
stock engine reacts to the next webhook, fetch or forced batch.
"""
import logging
import os
import shutil

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

PLACEHOLDER_TOKEN = 'sim-placeholder-not-a-token'  # not a credential: commit.py::CommitStatus._send skips remotes without a token
VERSION = '19.0'


class PsxSimLifecycle(models.AbstractModel):
    _inherit = 'psx.sim.scenario'

    # lookups ---------------------------------------------------------------------
    @api.model
    def _sim_repo(self, repo):
        """Accept a psx.sim.gh.repo record, 'owner/name' or a bare repo name."""
        if isinstance(repo, models.BaseModel):
            return repo
        Repo = self.env['psx.sim.gh.repo']
        if '/' in repo:
            owner, name = repo.split('/', 1)
            found = Repo.search([('owner', '=', owner), ('name', '=', name)], limit=1)
        else:
            found = Repo.search([('name', '=', repo)], limit=1)
        if not found:
            raise UserError(f'Simulated repository {repo} not found.')
        return found

    @api.model
    def _runbot_repo(self, name):
        return self.env['runbot.repo'].with_context(active_test=False).search([('name', '=', name)], limit=1)

    @api.model
    def _template_project(self):
        name = self.env['ir.config_parameter'].sudo().get_param('psx_sim.client_project') or 'psae-dunewave'
        project = self.env['runbot.project'].search([('name', '=', name)], limit=1)
        if not project:
            raise UserError(f'Client project {name} not found: load the export first.')
        return project

    # department setup tool -------------------------------------------------------
    @api.model
    def setup_tool(self, repo, notify=True):
        """What the department setup tool leaves on psxrunbot for a client repo
        (INSTANCE facts, brief section 4), applied to ``repo``:

        * project (PS group, light config for draft PRs), repo in hook mode, one
          remote ``git@github.com:<org>/<repo>`` with Fetch PR on, Fetch branches
          off, Send status on and a token;
        * the client triggers (ci/psxrunbot, ci/security, ci/precommit, manual
          ci/coverage) with the configs of the reference client project;
        * ``dependency_ids`` of ci/psxrunbot rewritten to odoo + enterprise: a
          re-run therefore drops a hand-added psae-internal;
        * on the GitHub side: the version branch created as a ref on the default
          branch head when missing, then an empty POST to /runbot/hook/<remote_id>.

        Re-running it on a decommissioned repo restores the configuration
        (only the project's "hidden" flag stays set, as on psxrunbot).
        """
        sim_repo = self._sim_repo(repo)
        name = sim_repo.name
        template = self._template_project()
        template_repo = template.repo_ids[:1]
        Project = self.env['runbot.project'].with_context(active_test=False)
        Trigger = self.env['runbot.trigger'].with_context(active_test=False)
        odoo = self._runbot_repo('odoo')
        enterprise = self._runbot_repo('enterprise')

        project = Project.search([('name', '=', name)], limit=1)
        if not project:
            project = Project.create({
                'name': name,
                'group_ids': [(6, 0, template.group_ids.ids)],
                'use_light_draft': template.use_light_draft,
                'process_delay': template.process_delay,
            })
        rb_repo = self._runbot_repo(name)
        repo_vals = {'project_id': project.id, 'mode': 'hook'}
        if not rb_repo:
            rb_repo = self.env['runbot.repo'].create(dict(
                repo_vals, name=name, modules=template_repo.modules, manifest_files=template_repo.manifest_files,
                addons_paths=template_repo.addons_paths, enforce_version=template_repo.enforce_version,
                allow_slashes=template_repo.allow_slashes))
        else:
            rb_repo.write(repo_vals)
        remote_name = sim_repo.ssh_url
        remote = self.env['runbot.remote'].search([('repo_id', '=', rb_repo.id)], limit=1)
        remote_vals = {'name': remote_name, 'fetch_pull': True, 'fetch_heads': False, 'send_status': True, 'token': PLACEHOLDER_TOKEN}
        if remote:
            remote.sudo().write(remote_vals)
        else:
            remote = self.env['runbot.remote'].sudo().create(dict(remote_vals, repo_id=rb_repo.id))

        for source in Trigger.search([('project_id', '=', template.id)]):
            repos = rb_repo if template_repo in source.repo_ids else self.env['runbot.repo']
            if source.ci_context == 'ci/psxrunbot':
                dependencies = odoo | enterprise
            else:
                dependencies = (source.dependency_ids - template_repo) | (rb_repo if template_repo in source.dependency_ids else self.env['runbot.repo'])
                dependencies -= self._runbot_repo('psae-internal') if source.ci_context != 'ci/coverage' else self.env['runbot.repo']
            vals = {
                'active': True,
                'repo_ids': [(6, 0, repos.ids)],
                'dependency_ids': [(6, 0, dependencies.ids)],
            }
            trigger = Trigger.search([('project_id', '=', project.id), ('ci_context', '=', source.ci_context)], limit=1)
            if trigger:
                trigger.write(vals)
            else:
                source.copy(dict(vals, name=source.name.replace(template.name, name), project_id=project.id))

        # GitHub side: the tool (re)creates the webhook (pull_request events only), creates the base
        # branch as a ref on the default branch head when missing, then sends the empty POST
        if sim_repo.hook_events == 'none':
            sim_repo.hook_events = 'pull_request'
        sim_repo._ensure_git()
        if not sim_repo._sha(VERSION):
            head = sim_repo._sha(sim_repo.default_branch)
            if not head:
                raise UserError(f'{sim_repo.full_name} has no commit on {sim_repo.default_branch}.')
            self.env['psx.sim']._git(sim_repo._bare_path(), 'update-ref', f'refs/heads/{VERSION}', head)
        if notify:
            self.env['psx.sim.gh.event']._queue_empty_post(sim_repo, remote)
        return project

    @api.model
    def add_dependency(self, project_name, repo_name='psae-internal', ci_context='ci/psxrunbot'):
        """The hand edit some client projects carry: psae-internal as a dependency.
        ``ci_context`` may be a list (the plan: ci/psxrunbot and ci/coverage)."""
        contexts = [ci_context] if isinstance(ci_context, str) else list(ci_context)
        triggers = self.env['runbot.trigger'].search([('project_id.name', '=', project_name), ('ci_context', 'in', contexts)])
        dependency = self._runbot_repo(repo_name)
        if len(triggers) != len(contexts) or not dependency:
            raise UserError(f'Triggers {", ".join(contexts)} of {project_name} or repo {repo_name} not found.')
        triggers.write({'dependency_ids': [(4, dependency.id)]})
        return triggers

    # decommission ------------------------------------------------------------------
    @api.model
    def decommission(self, repo):
        """Same writes, same order as psxrunbot_decommission.py (state tested
        on psxrunbot 2026-11-09). The order matters: Send status is cleared
        before the builds are killed, so the PR checks stay pending (brief T10)."""
        sim_repo = self._sim_repo(repo)
        rb_repo = self._runbot_repo(sim_repo.name)
        if not rb_repo:
            raise UserError(f'{sim_repo.name} has no runbot repo.')
        project = rb_repo.project_id
        others = self.env['runbot.trigger'].search([('dependency_ids', 'in', rb_repo.ids), ('project_id', '!=', project.id)])
        if others:
            raise UserError(f'Refused: triggers of other projects depend on {rb_repo.name} ({", ".join(others.mapped("name"))}).')
        rb_repo.mode = 'disabled'
        rb_repo.remote_ids.sudo().write({'fetch_pull': False, 'fetch_heads': False, 'send_status': False, 'token': False})
        self.env['runbot.trigger'].search([('project_id', '=', project.id)]).write({'active': False})
        builds = self.env['runbot.build'].search([
            ('params_id.project_id', '=', project.id), ('parent_id', '=', False),
            ('global_state', 'in', ('pending', 'waiting', 'testing', 'running')),
        ])
        for build in builds:
            build._ask_kill(message=f'Killing build {build.dest}: repository {rb_repo.name} is decommissioned')
        project.hidden = True
        return project

    # transfer (GitHub side) -----------------------------------------------------------
    @api.model
    def transfer(self, repo, new_owner):
        """The repository moves to another GitHub organisation. Its webhook
        keeps pointing at runbot, but payloads now carry the new owner, which
        no runbot remote is named after (controllers/hook.py::Hook.hook)."""
        sim_repo = self._sim_repo(repo)
        if sim_repo.owner == new_owner:
            return sim_repo
        old_bare, old_work = sim_repo._bare_path(), sim_repo._work_path()
        sim_repo.owner = new_owner
        sim_repo.flush_recordset()
        for old, new in ((old_bare, sim_repo._bare_path()), (old_work, sim_repo._work_path())):
            if os.path.isdir(old):
                os.makedirs(os.path.dirname(new), exist_ok=True)
                shutil.move(old, new)
        if os.path.isdir(os.path.join(sim_repo._work_path(), '.git')):
            self.env['psx.sim']._git(sim_repo._work_path(), 'remote', 'set-url', 'origin', sim_repo._bare_path())
        return sim_repo

    # config experiments used by the training --------------------------------------------
    @api.model
    def set_branch_naming_rule(self, repo, regex=r'^(?!\d+\.\d+)(?!main$).*', message='Branch name must start with the version: 19.0-<topic>'):
        """psxrunbot has no forbidden_regex today (EXPORT): this is a local
        config experiment to show the "Branch naming" status."""
        rb_repo = self._runbot_repo(self._sim_repo(repo).name)
        rb_repo.write({'forbidden_regex': regex or False, 'invalid_branch_message': message if regex else False})
        return rb_repo

    @api.model
    def set_test_modules(self, bundle, mode='custom', modules=None, config_data=None, ci_context='ci/psxrunbot'):
        """ADMIN ways to test only some modules on a bundle.

        ``custom``: a custom trigger line with config_data: the check becomes
        "<context> (custom)" and the plain context is not updated. PS-Default
        is a dynamic config (EXPORT): its knobs live under ``dynamic_vars``
        (split_builds, ignored_tests, extra_tests), so the default line adds
        the module's tests as extra tests. Pass ``config_data`` for anything else.
        ``modules``: bundle "Modules to install": the plain context is used,
        so a one-module run can turn the real check green.
        ``clear``: remove both.
        """
        bundle.ensure_one()
        trigger = self.env['runbot.trigger'].search([('project_id', '=', bundle.project_id.id), ('ci_context', '=', ci_context)], limit=1)
        custom = bundle.trigger_custom_ids.filtered(lambda c: c.trigger_id == trigger)
        if mode == 'clear':
            custom.unlink()
            bundle.modules = False
        elif mode == 'modules':
            if not modules:
                raise UserError('Give the modules to install.')
            bundle.modules = modules
        elif mode == 'custom':
            if config_data is None:
                if not modules:
                    raise UserError('Give the modules to test or a config_data dict.')
                config_data = {'dynamic_vars': {'extra_tests': ','.join(f'/{m.strip()}' for m in modules.split(','))}}
            vals = {'bundle_id': bundle.id, 'trigger_id': trigger.id, 'start_mode': 'force', 'config_data': config_data}
            if custom:
                custom.write(vals)
            else:
                self.env['runbot.bundle.trigger.custom'].create(vals)
        else:
            raise UserError(f'Unknown mode {mode}')
        return bundle
