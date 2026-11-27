"""Config testing: try a config change locally before it goes to psxrunbot.

* ``snapshot`` / ``compare``: the configuration as plain data keyed by names.
* ``diff_export``: what loading an export would change (loader run in a
  savepoint, rolled back).
* ``drift``: local changes since the export was loaded, to replay on psxrunbot.
* ``whatif``: which triggers, configs, status contexts and commits a batch
  would get, computed by the engine's own ``Batch._prepare`` in a savepoint.
* ``fetch_preview``: which refs a repo fetches with the current git_config view.
"""
import base64
import json
import logging
import re

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

BASELINE = 'psx_sim.config_baseline.json'
SKIP_FIELDS = {
    'id', 'display_name', 'create_uid', 'create_date', 'write_uid', 'write_date', '__last_update',
    # secrets
    'token', 'identity_file',
    # runtime state, not configuration
    'last_processed_hook_time', 'hook_time', 'get_ref_time', 'master_bundle_id', 'dummy_bundle_id', 'main_remote_id',
    # managed by the simulator speed settings
    'process_delay',
}
PARAM_SKIP = re.compile(r'^(runbot\.runbot_nginx|runbot\.runbot_domain|runbot\.runbot_forced_host|runbot\.logdb|runbot\.runbot_logdb|runbot\.build_)')


class _Rollback(Exception):
    pass


class PsxSimConfig(models.AbstractModel):
    _name = 'psx.sim.config'
    _description = 'psxrunbot simulator config testing'

    # snapshot ------------------------------------------------------------------------
    @api.model
    def _dump(self, record):
        values = {}
        for name, field in record._fields.items():
            if name in SKIP_FIELDS or not field.store or field.type in ('one2many', 'binary') or name.startswith(('message_', 'activity_', 'website_', 'rating_')):
                continue
            value = record[name]
            if field.type == 'many2one':
                value = value.display_name if value else False
            elif field.type == 'many2many':
                value = sorted(value.mapped('display_name'))
            elif field.type in ('date', 'datetime'):
                value = str(value) if value else False
            elif hasattr(value, 'dict'):  # runbot JsonDictField
                value = value.dict
            elif not isinstance(value, (str, int, float, bool, list, dict, type(None))):
                value = str(value)
            values[name] = value
        return values

    @api.model
    def snapshot(self):
        """{model label: {record key: {field: value}}}, keyed by names so that
        it can be compared with psxrunbot, where ids differ."""
        env = self.env(context=dict(self.env.context, active_test=False), su=True)
        snap = {}

        def add(label, records, key):
            snap[label] = {key(r): self._dump(r) for r in records}

        add('project', env['runbot.project'].search([]), lambda r: r.name)
        add('repo', env['runbot.repo'].search([]), lambda r: r.name)
        remotes = env['runbot.remote'].search([])
        add('remote', remotes, lambda r: r.name)
        for remote in remotes:
            snap['remote'][remote.name]['has_token'] = bool(remote.token)
        add('trigger', env['runbot.trigger'].search([]), lambda r: f'{r.project_id.name} / {r.name}')
        add('module filter', env['runbot.module.filter'].search([]), lambda r: f'{r.trigger_id.project_id.name} / {r.trigger_id.name} / {r.repo_id.name} / {r.modules}')
        add('config', env['runbot.build.config'].search([]), lambda r: r.name)
        add('config step', env['runbot.build.config.step'].search([]), lambda r: r.name)
        add('config step order', env['runbot.build.config.step.order'].search([]), lambda r: f'{r.config_id.name} / {r.sequence:04d} / {r.step_id.name}')
        add('error regex', env['runbot.error.regex'].search([]), lambda r: f'{r.re_type}: {r.regex}')
        snap['setting'] = {
            p.key: {'value': p.value} for p in env['ir.config_parameter'].search([('key', '=like', 'runbot.%')]) if not PARAM_SKIP.match(p.key)
        }
        views = env['ir.ui.view'].search([('type', '=', 'qweb'), '|', ('key', '=like', 'runbot.%'), ('inherit_id.key', '=like', 'runbot.%')])
        snap['view'] = {
            (v.key or v.name): {'name': v.name, 'active': v.active, 'inherit': v.inherit_id.key or False, 'priority': v.priority, 'arch': v.arch_db}
            for v in views if not (v.key or '').startswith('psx_runbot_sim.')
        }
        return snap

    @api.model
    def compare(self, old, new):
        """Differences from ``old`` to ``new``: a list of
        {'model', 'record', 'change': added|removed|changed, 'fields': {name: [old, new]}}."""
        rows = []
        for model in sorted(set(old) | set(new)):
            before, after = old.get(model, {}), new.get(model, {})
            for key in sorted(set(before) | set(after)):
                if key not in before:
                    rows.append({'model': model, 'record': key, 'change': 'added', 'fields': {}})
                elif key not in after:
                    rows.append({'model': model, 'record': key, 'change': 'removed', 'fields': {}})
                else:
                    fields = {f: [before[key].get(f), after[key].get(f)]
                              for f in sorted(set(before[key]) | set(after[key])) if before[key].get(f) != after[key].get(f)}
                    if fields:
                        rows.append({'model': model, 'record': key, 'change': 'changed', 'fields': fields})
        return rows

    # baseline and drift -----------------------------------------------------------------
    @api.model
    def store_baseline(self):
        """Remember the configuration as loaded (called at the end of init and
        after each export load): ``drift`` compares against it."""
        data = base64.b64encode(json.dumps(self.snapshot(), sort_keys=True).encode())
        Attachment = self.env['ir.attachment'].sudo()
        attachment = Attachment.search([('name', '=', BASELINE), ('res_model', '=', False)], limit=1)
        if attachment:
            attachment.datas = data
        else:
            Attachment.create({'name': BASELINE, 'datas': data, 'mimetype': 'application/json'})
        return True

    @api.model
    def _baseline(self):
        attachment = self.env['ir.attachment'].sudo().search([('name', '=', BASELINE), ('res_model', '=', False)], limit=1)
        if not attachment:
            raise UserError('No baseline stored yet: run ./psxsim init, or env["psx.sim.config"].store_baseline().')
        return json.loads(base64.b64decode(attachment.datas))

    @api.model
    def drift(self):
        """Local configuration changes since the baseline, as a list that can
        be replayed on psxrunbot."""
        return self.compare(self._baseline(), json.loads(json.dumps(self.snapshot())))

    # export diff ----------------------------------------------------------------------------
    @api.model
    def diff_export(self, path, client_short=None):
        """What ``./psxsim load <path>`` would change, without changing anything."""
        if not client_short:
            name = self.env['ir.config_parameter'].sudo().get_param('psx_sim.client_project') or 'psae-dunewave'
            client_short = name.removeprefix('psae-')
        before = json.loads(json.dumps(self.snapshot()))
        after = None
        postcommit = list(self.env.cr.postcommit._funcs)  # the loader queues git config rewrites: they must not outlive the rollback
        try:
            with self.env.cr.savepoint():
                self.env['psx.sim.loader'].load(path, client_short=client_short)
                self.env.flush_all()
                after = json.loads(json.dumps(self.snapshot()))
                raise _Rollback()
        except _Rollback:
            pass
        finally:
            self.env.cr.postcommit._funcs.clear()
            self.env.cr.postcommit._funcs.extend(postcommit)
            self.env.invalidate_all()
        return self.compare(before, after)

    # what would happen -------------------------------------------------------------------------
    @api.model
    def whatif(self, project, bundle='new_dev', draft=False, modules=None, trigger_mode=None):
        """Prepare a batch for a situation with the engine's own code, read the
        outcome, roll everything back.

        ``bundle``: 'new_dev' (a new PR from 19.0-<x> into 19.0 on the current
        heads), 'base' (the 19.0 base bundle), or the name of an existing bundle.
        ``trigger_mode``: Configuration row mode (default, light, force, disabled).
        """
        result = None
        try:
            with self.env.cr.savepoint():
                result = self._whatif(project, bundle, draft, modules, trigger_mode)
                raise _Rollback()
        except _Rollback:
            pass
        except UserError:
            raise
        except Exception as e:  # noqa: BLE001 the engine can raise anything on a broken config: report it, state is rolled back
            _logger.info('psx_runbot_sim: whatif failed', exc_info=True)
            raise UserError(f'The engine could not prepare this batch: {e}') from e
        finally:
            # runbot keeps the builds awaiting a status in the cursor cache; ours were rolled back
            self.env.cr.cache.pop('_runbot_pending_github_status_build_ids', None)
            self.env.invalidate_all()
        return result

    @api.model
    def whatif_repo_modules(self, repo='odoo', modules='*', projects=None):
        """The real case of Part 6: what a value in "Modules to install" of a shared repo does to
        every project that builds with it. For each project, the modules the ci/psxrunbot build of
        its last 19.0 batch selects (models/build.py::BuildResult._get_modules_to_test, which goes
        through repo.py::Trigger._filter_modules_to_test), before and after the change. Done in a
        savepoint and rolled back: nothing is written."""
        env = self.env(su=True)
        rb_repo = env['runbot.repo'].search([('name', '=', repo)], limit=1)
        if not rb_repo:
            raise UserError(f'No repo {repo}.')
        names = projects or [p.name for p in env['runbot.trigger'].search([('dependency_ids', 'in', rb_repo.ids), ('ci_context', '=', 'ci/psxrunbot')]).project_id]
        out = {'repo': repo, 'before': rb_repo.modules or '', 'after': modules, 'projects': []}
        builds = {}
        for name in names:
            base = env['runbot.bundle'].search([('project_id.name', '=', name), ('name', '=', '19.0')], limit=1)
            slot = base.last_done_batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot' and s.build_id)[:1]
            if slot:
                builds[name] = slot.build_id
        before = {name: sorted(b._get_modules_to_test()) for name, b in builds.items()}
        after = {}
        try:
            with self.env.cr.savepoint():
                rb_repo.modules = modules
                env.flush_all()
                env.invalidate_all()
                after = {name: sorted(env['runbot.build'].browse(b.id)._get_modules_to_test()) for name, b in builds.items()}
                raise _Rollback()
        except _Rollback:
            pass
        finally:
            self.env.invalidate_all()
        for name in builds:
            out['projects'].append({'project': name, 'before': len(before[name]), 'after': len(after[name]),
                                    'added': [m for m in after[name] if m not in before[name]]})
        return out

    @api.model
    def _whatif(self, project_name, bundle_name, draft, modules, trigger_mode):
        env = self.env(su=True)
        project = env['runbot.project'].search([('name', '=', project_name)], limit=1)
        if not project:
            raise UserError(f'No project named {project_name}.')
        Bundle = env['runbot.bundle']
        base = Bundle.search([('project_id', '=', project.id), ('name', '=', '19.0')], limit=1)
        if not base:
            raise UserError(f'{project_name} has no 19.0 base bundle yet.')
        if bundle_name == 'base':
            bundle = base
        elif bundle_name == 'new_dev':
            bundle = self._whatif_dev_bundle(env, project, base, draft)
        else:
            bundle = Bundle.search([('project_id', '=', project.id), ('name', '=', bundle_name)], limit=1)
            if not bundle:
                raise UserError(f'No bundle {bundle_name} in {project_name}.')
        if modules:
            bundle.modules = modules
        if trigger_mode and trigger_mode != 'default':
            bundle._configure_custom_trigger_start_mode({'disabled': 'disabled', 'light': 'light', 'force': 'force'}[trigger_mode])
        batch = bundle.last_batch if bundle.last_batch.state == 'preparing' else bundle._force()
        for branch in bundle.branch_ids.filtered(lambda b: b.alive and b.head):
            if bundle_name == 'new_dev':
                batch._new_commit(branch)
        batch._prepare()
        if batch.state == 'ready':
            batch._start_builds()  # what Batch._process does next: decides which slots get a build
        env.flush_all()
        slots = []
        for slot in batch.slot_ids.sorted(lambda s: s.trigger_id.sequence or s.trigger_id.id):
            trigger, params = slot.trigger_id, slot.params_id
            contexts = []
            if trigger.ci_context and trigger.repo_ids:
                context = trigger.ci_context
                if params.used_custom_trigger:
                    context += ' (custom)'
                if params.config_id == trigger.light_config_id:
                    context += ' (light)'
                contexts.append(context)
            slots.append({
                'trigger': trigger.name, 'config': params.config_id.name, 'starts': bool(slot.build_id), 'manual': trigger.manual,
                'link_type': slot.link_type if slot.build_id else '', 'contexts': contexts if slot.build_id else [],
                'modules': params.modules or '', 'config_data': params.config_data.dict if hasattr(params.config_data, 'dict') else dict(params.config_data or {}),
            })
        commits = [{
            'repo': link.commit_id.repo_id.name, 'sha': link.commit_id.name[:10], 'match_type': link.match_type or '',
            'subject': link.commit_id.subject or '',
        } for link in batch.commit_link_ids.sorted(lambda l: l.commit_id.repo_id.sequence)]
        missing = [t.name for t in env['runbot.trigger'].search([('project_id', '=', project.id)]) if t not in batch.slot_ids.trigger_id]
        return {
            'bundle': bundle.name, 'base': bundle.base_id.name or '', 'slots': slots, 'commits': commits,
            'no_slot': missing, 'warnings': [f'[{log.level}] {log.message}' for log in batch.log_ids.sorted('id')],
        }

    @api.model
    def _whatif_dev_bundle(self, env, project, base, draft):
        """A PR from 19.0-whatif into 19.0, created the way the engine learns
        about one: a pull request on the simulated GitHub, then a runbot branch
        (branch.py::Branch.create asks the GitHub API for the PR info)."""
        remote = env['runbot.remote'].search([('repo_id.project_id', '=', project.id), ('fetch_pull', '=', True)], limit=1)
        if not remote:
            raise UserError(f'{project.name} has no remote with Fetch PR: a dev branch cannot build there.')
        sim_repo = env['psx.sim.gh.repo'].search([('owner', '=', remote.owner), ('name', '=', remote.repo_name)], limit=1)
        head = env['runbot.branch'].search([('remote_id', '=', remote.id), ('name', '=', '19.0'), ('is_pr', '=', False)], limit=1).head
        if not sim_repo or not head:
            raise UserError(f'{project.name}: the 19.0 branch was never fetched, nothing to branch from.')
        number = max(sim_repo.next_number, 9000)
        env['psx.sim.gh.pr'].create({
            'repo_id': sim_repo.id, 'number': number, 'title': 'What would happen', 'head_branch': '19.0-whatif', 'base_branch': '19.0',
            'draft': draft, 'author': 'whatif', 'head_sha': head.name,
        })
        branch = env['runbot.branch'].create({'remote_id': remote.id, 'name': str(number), 'is_pr': True, 'head': head.id})
        return branch.bundle_id

    # fetch preview -------------------------------------------------------------------------------
    @api.model
    def fetch_preview(self, repo_name):
        """Render runbot.git_config for a repo (with its custom views) and say
        which refs of the simulated GitHub the refspecs match."""
        repo = self.env['runbot.repo'].sudo().with_context(active_test=False).search([('name', '=', repo_name)], limit=1)
        if not repo:
            raise UserError(f'No runbot repo named {repo_name}.')
        config = str(self.env['ir.ui.view'].sudo()._render_template('runbot.git_config', {'repo': repo}))
        refspecs, refs, skipped = [], [], []
        sections = re.split(r'(?m)^\[remote "([^"]+)"\]\s*$', config)
        for i in range(1, len(sections), 2):
            remote_name, body = sections[i], sections[i + 1].split('\n[')[0]
            remote = repo.remote_ids.filtered(lambda r: r.remote_name == remote_name)[:1]
            sim_repo = self.env['psx.sim.gh.repo'].sudo().search([('owner', '=', remote.owner), ('name', '=', remote.repo_name)], limit=1) if remote else None
            specs = re.findall(r'(?m)^\s*fetch\s*=\s*\+?(\S+):(\S+)\s*$', body)
            refspecs += [f'{remote_name}: {src} -> {dst}' for src, dst in specs]
            if not sim_repo:
                continue
            out = self.env['psx.sim']._git(sim_repo._bare_path(), 'for-each-ref', '--format=%(refname)', check=False)
            for ref in out.splitlines():
                patterns = [re.compile('^' + re.escape(src).replace(r'\*', '(.*)') + '$') for src, _dst in specs]
                (refs if any(p.match(ref) for p in patterns) else skipped).append(f'{sim_repo.full_name}: {ref}')
        return {'repo': repo.name, 'mode': repo.mode, 'config': config, 'refspecs': refspecs, 'refs': refs, 'skipped': skipped}
