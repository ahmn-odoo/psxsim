"""Load a psxrunbot export (psxrunbot_export.py output) into the local runbot.

The export wins over code defaults. Two rules are enforced while loading:

* invented names only: the exported client project is renamed (for example
  psae-<client> -> psae-dunewave) everywhere, and data that only makes sense for
  other real clients (their triggers, module filters, automations) is skipped;
* no secrets: parameters and server action code are scanned and anything that
  looks like a credential is refused (and reported in the load summary).
"""
import json
import logging
import re

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

SECRET_PATTERNS = [
    re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}'),
    re.compile(r'github_pat_[A-Za-z0-9_]{20,}'),
    re.compile(r'[a-z][a-z0-9+.-]*://[^/\s:@]+:[^@\s]+@'),  # scheme://user:password@
    re.compile(r'(?i)\bpassword=[^\s\'";&]+'),  # libpq "host=x user=y password=z", ?password=z
    re.compile(r'PGPASSWORD=[^\s\'";&]+'),
    re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
]

# runbot settings copied from the export. Others are replaced by local values.
PARAMS_COPY = {
    'runbot.db_gc_days', 'runbot.db_gc_days_child', 'runbot.full_gc_days',
    'runbot.pending.critical', 'runbot.pending.warning',
    'runbot.runbot_containers_cpus', 'runbot.runbot_containers_memory',
    'runbot.runbot_forwardport_author', 'runbot.runbot_is_base_regex',
    'runbot.runbot_running_max', 'runbot.runbot_timeout', 'runbot.runbot_update_frequency',
    'runbot.runbot_workers', 'runbot.runbot_organisation', 'runbot.runbot_upgrade_exception_message',
    'runbot_fetch_on_start', 'runbot.runbot_max_age',
}
PARAMS_LOCAL = {
    # value used locally instead of the exported one, and why (REPORT.md)
    'runbot.runbot_domain': None,             # set to the local base url host
    'runbot.logdb_name': 'psxsim_runbot_logs',   # avoid clashing with another local runbot
    'runbot.runbot_db_template': 'psxsim_template_runbot',
}
PARAMS_SKIP = {
    'runbot.runbot_logdb_uri',          # contains a password on psxrunbot
    'runbot.docker_registry_host_id',   # no registry locally
    'runbot.use_ssl', 'runbot.runbot_starting_port', 'runbot.runbot_dockerfile_public_by_default',
}
# custom views copied from the export (by key). Others are runbot's own views.
SERVER_ACTIONS = {'Request fetch', 'Force network_enabled to True on triggers', '[EMI] Deactivate project fully',
                  'Mark is base', 'Mark no build', 'Mark build'}
STEP_SKIP_FIELDS = {'id', 'step_order_ids', 'create_uid', 'create_date', 'write_uid', 'write_date', 'display_name',
                    'build_stat_regex_ids', 'upgrade_matrix_id', 'upgrade_config_id', 'upgrade_dbs', 'fallback_reviewer',
                    'group', 'dockerfile_id', 'create_config_ids'}


def live_ps_default(text):
    """PS-Default as it is live since 2026-11-20 (psxrunbot-instance.md, Configs and steps,
    LIVE, edited by the Belgium team, recorded as permanent by Ahmad): no "Create JS suite"
    step and no js_tags var; post_install_tags "-at_install", so the desktop JS unit suite
    (WebSuite.test_unit_desktop, a post-install test) runs inside "Test post install".
    The export of 2026-11-16 still has the previous shape. Returns (json text, changed).
    A newer export that already has the live shape is left as is."""
    config = json.loads(text)
    steps = config.get('steps') or []
    js_steps = [s for s in steps if any(c.get('name') == 'Test JS suite' for c in s.get('children') or [])]
    if not js_steps:
        return text, False
    config['steps'] = [s for s in steps if s not in js_steps]
    variables = config.get('vars') or {}
    variables.pop('js_tags', None)
    if variables.get('post_install_tags') == '-at_install,-:WebSuite.test_unit_desktop':
        variables['post_install_tags'] = '-at_install'
    return json.dumps(config, indent=2), True


def find_secret(text):
    if not isinstance(text, str):
        return None
    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return pattern.pattern
    return None


class PsxSimLoader(models.AbstractModel):
    _name = 'psx.sim.loader'
    _description = 'psxrunbot export loader'

    @api.model
    def load(self, path, client_project=None, client_short='dunewave', host_name=None, leader_host_name=None, base_url=None):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return self.load_data(data, client_project=client_project, client_short=client_short, host_name=host_name, leader_host_name=leader_host_name, base_url=base_url)

    @api.model
    def load_data(self, data, client_project=None, client_short='dunewave', host_name=None, leader_host_name=None, base_url=None):
        env = self.env
        summary = []
        refused = []
        projects = {p['id']: p for p in data['projects']}
        # which exported project is "the client": the one with ci/psxrunbot depending on psae-internal
        internal = next((p for p in projects.values() if p['name'] == 'psae-internal'), None)
        candidates = [p for p in projects.values() if p['name'] not in ('R&D', 'psae-internal')]
        if client_project:
            candidates = [p for p in candidates if p['name'] == client_project]
        if not candidates:
            raise UserError('No client project found in the export')
        # an export can hold several clients (one per config to compare): the simulated client is the one with
        # the most triggers, as the storyboard shows every check of a PR (ci/psxrunbot, security, precommit,
        # coverage); ties keep the export order. The other clients' projects, repos, remotes and triggers are
        # not loaded (real names), their configs are (PS-Custom-Only).
        trigger_count = {p['id']: sum(1 for t in data['triggers'] if t['project_id'][0] == p['id']) for p in candidates}
        client = max(candidates, key=lambda p: trigger_count[p['id']])
        projects = {pid: p for pid, p in projects.items() if p['name'] in ('R&D', 'psae-internal') or pid == client['id']}
        skipped_clients = sum(1 for p in data['projects'] if p['name'] not in ('R&D', 'psae-internal')) - 1
        client_name = f'psae-{client_short}'
        rename = {client['name']: client_name}

        def rn(text):
            if not isinstance(text, str):
                return text
            for old, new in rename.items():
                text = text.replace(old, new)
            return text

        for admin_xmlid in ('base.user_admin', 'base.user_root'):
            user = env.ref(admin_xmlid)
            user.group_ids = [(4, env.ref('runbot.group_build_config_administrator').id), (4, env.ref('runbot.group_runbot_admin').id)]

        # settings -------------------------------------------------------------
        icp = env['ir.config_parameter'].sudo()
        for param in data.get('config_parameters', []):
            key, value = param['key'], param.get('value')
            if key in PARAMS_SKIP or key in PARAMS_LOCAL:
                continue
            if find_secret(value):
                refused.append(f'config parameter {key}: value looks like a credential')
                continue
            if key in PARAMS_COPY and value not in (None, False):
                icp.set_param(key, value)
        base_url = base_url or icp.get_param('web.base.url')
        for key, value in PARAMS_LOCAL.items():
            icp.set_param(key, value if value is not None else re.sub(r'^https?://', '', base_url))
        summary.append('settings: %s copied, %s replaced locally, %s skipped' % (
            len([p for p in data.get('config_parameters', []) if p['key'] in PARAMS_COPY]), len(PARAMS_LOCAL), len(PARAMS_SKIP)))

        # categories, error regexes, dockerfiles ---------------------------------
        categories = {}
        for cat in data.get('categories', []):
            rec = env['runbot.category'].with_context(active_test=False).search([('name', '=', cat['name'])], limit=1)
            if not rec:
                rec = env['runbot.category'].create({'name': cat['name'], 'icon': cat.get('icon') or 'gear', 'active': cat.get('active', True)})
            categories[cat['id']] = rec
        for regex in data.get('error_regexes', []):
            if not env['runbot.error.regex'].search([('regex', '=', regex['regex']), ('re_type', '=', regex['re_type'])]):
                env['runbot.error.regex'].create({'regex': regex['regex'], 're_type': regex['re_type'], 'sequence': regex.get('sequence') or 100})
        dockerfiles = {}
        Dockerfile = env['runbot.dockerfile'].with_context(active_test=False)
        for name, tag in (('Docker19', 'odoo:Docker19'), ('Precommit', 'odoo:Precommit')):
            rec = Dockerfile.search([('image_tag', '=', tag)], limit=1) or Dockerfile.search([('name', '=', name)], limit=1)
            if not rec:
                rec = Dockerfile.create({'name': name, 'image_tag': tag, 'to_build': False, 'active': True,
                                         'description': 'Simulated image: psx_runbot_sim does not build Docker images'})
            else:
                rec.write({'to_build': False, 'active': True})
            dockerfiles[tag] = rec
        Dockerfile.search([('id', 'not in', [d.id for d in dockerfiles.values()])]).write({'to_build': False})
        version_19 = env['runbot.version']._get('19.0')
        version_19.dockerfile_id = dockerfiles['odoo:Docker19']
        env['runbot.version']._get('master').dockerfile_id = dockerfiles['odoo:Docker19']

        # custom fields used by custom views and server actions ---------------------
        project_model = env['ir.model']._get('runbot.project')
        for fname, ftype, label in (('x_running_builds_public', 'boolean', 'Running builds public'),
                                    ('x_ps_squad', 'char', 'PS squad'), ('x_ps_office', 'char', 'PS office')):
            if not env['ir.model.fields'].search([('model_id', '=', project_model.id), ('name', '=', fname)]):
                env['ir.model.fields'].create({'model_id': project_model.id, 'name': fname, 'ttype': ftype, 'field_description': label, 'state': 'manual'})

        # group required on PS projects -------------------------------------------
        ps_group = env['res.groups'].search([('name', '=', 'PS (simulated Runbot/PS group)')], limit=1)
        if not ps_group:
            ps_group = env['res.groups'].create({'name': 'PS (simulated Runbot/PS group)', 'user_ids': [(4, env.ref('base.user_admin').id)]})

        # projects -------------------------------------------------------------
        project_map = {}
        for pid, p in projects.items():
            if p['name'] == 'R&D':
                rec = env.ref('runbot.main_project')
            else:
                name = rn(p['name'])
                rec = env['runbot.project'].search([('name', '=', name)], limit=1)
                if not rec:
                    rec = env['runbot.project'].create({'name': name})
            vals = {k: p[k] for k in ('keep_sticky_running', 'sequence', 'organisation', 'always_use_foreign', 'tmp_prefix',
                                      'staging_prefix', 'hidden', 'process_delay', 'use_light_default', 'use_light_draft',
                                      'use_light_no_pr', 'x_running_builds_public', 'x_ps_squad', 'x_ps_office') if k in p}
            vals = {k: (v if v is not None else False) for k, v in vals.items()}
            # mirror the required groups, also an empty list (R&D on psxrunbot): runbot's default (runbot.group_user)
            # would stay otherwise, and runbot's commit rule only checks the user's direct groups (user.group_ids),
            # so an advanced user (no direct runbot.group_user) could not open a batch with odoo/enterprise commits
            vals['group_ids'] = [(6, 0, ps_group.ids if p.get('group_ids') else [])]
            rec.write(vals)
            project_map[pid] = rec
        summary.append(f'projects: {", ".join(project_map[p].name for p in project_map)}'
                       + (f' ({skipped_clients} other client project(s) of the export not loaded)' if skipped_clients else ''))

        # repos and remotes ------------------------------------------------------
        repo_map = {}
        for r in data['repos']:
            if r['project_id'][0] not in project_map:
                continue  # repo of another (real) client project: not loaded
            name = rn(r['name'])
            rec = env['runbot.repo'].search([('name', '=', name)], limit=1)
            vals = {k: (r[k] if r[k] is not None else False) for k in ('modules', 'server_files', 'manifest_files', 'addons_paths', 'upgrade_paths',
                                                                     'sequence', 'mode', 'enforce_version', 'forbidden_regex',
                                                                     'invalid_branch_message', 'allow_slashes') if k in r}
            vals['project_id'] = project_map[r['project_id'][0]].id
            vals['name'] = name
            if rec:
                rec.write(vals)
            else:
                rec = env['runbot.repo'].create(vals)
            repo_map[r['id']] = rec
        for remote in data['remotes']:
            if remote['repo_id'][0] not in repo_map:
                continue
            repo = repo_map[remote['repo_id'][0]]
            name = rn(remote['name'])
            rec = env['runbot.remote'].search([('name', '=', name)], limit=1)
            vals = {'name': name, 'repo_id': repo.id, 'sequence': remote.get('sequence') or 0,
                    'fetch_heads': remote.get('fetch_heads', False), 'fetch_pull': remote.get('fetch_pull', False),
                    'send_status': remote.get('send_status', False)}
            if vals['send_status']:
                # commit.py::CommitStatus._send skips remotes without token; this is NOT a real token
                vals['token'] = 'sim-placeholder-not-a-token'
            if rec:
                rec.write(vals)
            else:
                rec = env['runbot.remote'].create(vals)
        summary.append(f'repos: {", ".join(r.name for r in repo_map.values())}')

        # configs, steps, orders -------------------------------------------------
        Step = env['runbot.build.config.step'].with_context(active_test=False)
        Config = env['runbot.build.config'].with_context(active_test=False)
        step_fields = Step.fields_get(attributes=['type', 'store', 'readonly'])
        step_map = {}
        for s in data['config_steps']:
            vals = {}
            for k, v in s.items():
                if k in STEP_SKIP_FIELDS or k not in step_fields or not step_fields[k].get('store', True):
                    continue
                if step_fields[k]['type'] in ('many2one', 'one2many', 'many2many'):
                    continue
                if find_secret(v):
                    refused.append(f'config step {s["name"]}.{k}: looks like a credential')
                    continue
                vals[k] = v if v is not None else False
            vals['name'] = rn(s['name'])
            rec = Step.search([('name', '=', vals['name'])], limit=1)
            if rec:
                rec.write(vals)
            else:
                rec = Step.create(vals)
            step_map[s['id']] = rec
        config_map = {}
        config_fields = Config.fields_get(attributes=['type', 'store'])
        for c in data['configs']:
            vals = {k: (v if v is not None else False) for k, v in c.items()
                    if k in config_fields and k not in ('id', 'step_order_ids', 'create_uid', 'create_date', 'write_uid', 'write_date', 'display_name', 'group')
                    and config_fields[k].get('store', True) and config_fields[k]['type'] not in ('many2one', 'one2many', 'many2many')}
            vals['name'] = rn(c['name'])
            rec = Config.search([('name', '=', vals['name'])], limit=1)
            if rec:
                rec.write(vals)
            else:
                rec = Config.create(vals)
            config_map[c['id']] = rec
        ps_default = config_map and next((c for c in config_map.values() if c.name == 'PS-Default'), None)
        if ps_default and ps_default.default_dynamic_config:
            live, changed = live_ps_default(ps_default.default_dynamic_config)
            if changed:
                ps_default.default_dynamic_config = live
                summary.append('PS-Default brought to its live shape of 2026-11-20 (psxrunbot-instance.md, LIVE): '
                               'no "Test JS suite" child, the JS unit suite runs inside "Test post install"')
        for s in data['config_steps']:
            if s.get('create_config_ids'):
                step_map[s['id']].create_config_ids = [(6, 0, [config_map[c].id for c in s['create_config_ids'] if c in config_map])]
        for config_id, config in config_map.items():
            orders = [o for o in data['config_step_orders'] if o['config_id'][0] == config_id]
            config.step_order_ids.unlink()
            for o in orders:
                env['runbot.build.config.step.order'].create({'config_id': config.id, 'step_id': step_map[o['step_id'][0]].id, 'sequence': o['sequence']})
        summary.append(f'configs: {", ".join(c.name for c in config_map.values())}; steps: {", ".join(s.name for s in step_map.values())}')

        # triggers ---------------------------------------------------------------
        trigger_map = {}
        Trigger = env['runbot.trigger'].with_context(active_test=False)
        for t in data['triggers']:
            if t['project_id'][0] not in project_map:
                continue  # trigger of another (real) client project: not loaded
            name = rn(t['name'])
            vals = {k: (t[k] if t[k] is not None else False) for k in (
                'sequence', 'description', 'use_extra_slot', 'starts_after_failure', 'starts_after_pending', 'config_data',
                'network_enabled', 'backup_databases', 'batch_dependent', 'version_dependent', 'ci_context', 'version_domain',
                'on_staging', 'on_base', 'on_dev', 'hide', 'manual', 'ci_url', 'ci_description', 'ci_send_all', 'ci_strategy',
                'has_stats', 'active') if k in t}
            vals.update({
                'name': name,
                'project_id': project_map[t['project_id'][0]].id,
                'repo_ids': [(6, 0, [repo_map[r].id for r in t.get('repo_ids', [])])],
                'dependency_ids': [(6, 0, [repo_map[r].id for r in t.get('dependency_ids', [])])],
                'config_id': config_map[t['config_id'][0]].id,
                'light_config_id': t.get('light_config_id') and config_map[t['light_config_id'][0]].id or False,
                'category_id': t.get('category_id') and categories[t['category_id'][0]].id or env.ref('runbot.default_category').id,
            })
            rec = Trigger.search([('name', '=', name), ('project_id', '=', vals['project_id'])], limit=1)
            if rec:
                rec.write(vals)
            else:
                rec = Trigger.create(vals)
            trigger_map[t['id']] = rec
        for dep in data.get('trigger_dependencies', []):
            if dep['dependant_id'][0] in trigger_map and dep['dependency_id'][0] in trigger_map:
                trigger_map[dep['dependant_id'][0]].starts_after_ids = [(4, trigger_map[dep['dependency_id'][0]].id)]
        filters = 0
        for mf in data.get('module_filters', []):
            trigger = trigger_map.get(mf['trigger_id'][0])
            repo = repo_map.get(mf['repo_id'][0])
            if not trigger or not repo:
                continue  # filter of another (real) client project: not loaded
            if not env['runbot.module.filter'].search([('trigger_id', '=', trigger.id), ('repo_id', '=', repo.id), ('modules', '=', mf['modules'])]):
                env['runbot.module.filter'].create({'trigger_id': trigger.id, 'repo_id': repo.id, 'modules': mf['modules'], 'description': mf.get('description') or False})
                filters += 1
        summary.append(f'triggers: {", ".join(t.name + " [" + (t.ci_context or "-") + "]" for t in trigger_map.values())}; module filters: {filters}')

        # sticky base bundles ----------------------------------------------------
        for b in data.get('bundles', []):
            project = project_map.get(b['project_id'][0])
            if not project or b['name'] not in ('19.0', 'master'):
                continue
            bundle = env['runbot.bundle'].search([('name', '=', b['name']), ('project_id', '=', project.id)], limit=1)
            vals = {'sticky': b.get('sticky', False), 'is_base': b.get('is_base', False)}
            if bundle:
                bundle.write(vals)
            else:
                env['runbot.bundle'].create(dict(vals, name=b['name'], project_id=project.id))
        if not env['runbot.bundle'].search([('name', '=', '19.0'), ('project_id', '=', env.ref('runbot.main_project').id)]):
            env['runbot.bundle'].create({'name': '19.0', 'project_id': env.ref('runbot.main_project').id, 'sticky': True, 'is_base': True})

        # custom views -----------------------------------------------------------
        loaded_views = []
        for v in data.get('views', []):
            key = v.get('key') or ''
            if key.startswith('runbot.') and key != 'runbot.build.screenshot':
                continue
            if not v.get('inherit_id'):
                continue
            parent = env['ir.ui.view'].search([('key', '=', v['inherit_id'][1])], limit=1) if isinstance(v['inherit_id'], list) else None
            parent = parent or env['ir.ui.view'].search([('key', '=', v['inherit_id'][1])], limit=1)
            if not parent:
                refused.append(f'view {v["name"]}: parent {v["inherit_id"][1]} not found')
                continue
            existing = env['ir.ui.view'].with_context(active_test=False).search([('name', '=', v['name']), ('inherit_id', '=', parent.id)], limit=1)
            vals = {'name': v['name'], 'type': v.get('type') or 'qweb', 'inherit_id': parent.id, 'arch_db': v['arch_db'],
                    'mode': v.get('mode') or 'extension', 'priority': v.get('priority') or 16, 'active': v.get('active', True),
                    'key': key}
            try:
                with env.cr.savepoint():
                    if existing:
                        existing.write(vals)
                    else:
                        env['ir.ui.view'].create(vals)
                loaded_views.append(f'{v["name"]}{"" if vals["active"] else " (inactive)"}')
            except Exception as e:
                refused.append(f'view {v["name"]}: {e}')
        summary.append(f'custom views: {", ".join(loaded_views)}')

        # server actions, automations, crons ---------------------------------------
        loaded_actions = []
        for a in data.get('server_actions', []):
            if a['name'] not in SERVER_ACTIONS or a.get('usage') != 'ir_actions_server':
                continue
            if find_secret(a.get('code')):
                refused.append(f'server action {a["name"]}: code contains a credential')
                continue
            model = env['ir.model']._get(self._model_from_export(a['model_id']))
            if not model:
                continue
            if env['ir.actions.server'].search([('name', '=', a['name']), ('model_id', '=', model.id)]):
                continue
            env['ir.actions.server'].create({'name': a['name'], 'model_id': model.id, 'state': 'code', 'code': a['code'],
                                             'binding_model_id': model.id, 'binding_type': 'action'})
            loaded_actions.append(a['name'])
        for a in data.get('server_actions', []):
            if find_secret(a.get('code')):
                refused.append(f'server action "{a["name"]}" not loaded: its code contains a credential')
        for cron in data.get('crons', []):
            if cron['name'] != 'Update RD repos (hook repos)' or find_secret(cron.get('code')):
                continue
            if not env['ir.cron'].with_context(active_test=False).search([('name', '=', cron['name'])]):
                env['ir.cron'].create({'name': cron['name'], 'model_id': env['ir.model']._get('runbot.repo').id, 'state': 'code',
                                       'code': cron['code'], 'interval_number': cron['interval_number'],
                                       'interval_type': cron['interval_type'], 'active': cron.get('active', True)})
                loaded_actions.append(f'cron: {cron["name"]}')
        for auto in data.get('automations', []):
            if auto['name'] != 'PS project mush have group':
                continue  # the other exported automation is specific to one real client project
            action = next((a for a in data.get('server_actions', []) if a['id'] in (auto.get('action_server_ids') or [])), None)
            if not action or find_secret(action.get('code')):
                continue
            if not env['base.automation'].with_context(active_test=False).search([('name', '=', auto['name'])]):
                model = env['ir.model']._get('runbot.project')
                automation = env['base.automation'].create({
                    'name': auto['name'], 'model_id': model.id, 'trigger': auto.get('trigger') or 'on_create',
                    'active': bool(auto.get('active')),
                })
                env['ir.actions.server'].create({
                    'name': action['name'], 'model_id': model.id, 'state': 'code', 'code': action['code'],
                    'usage': 'base_automation', 'base_automation_id': automation.id,
                })
            loaded_actions.append(f'automation "{auto["name"]}" ({"active" if auto.get("active") else "inactive, as on psxrunbot"})')
        summary.append(f'server actions/crons: {", ".join(loaded_actions)}')

        # local host -------------------------------------------------------------------
        # psxrunbot: one leader/assigner host without slots, builders with 8 slots each.
        # Locally: one leader host and one builder host (4 slots by default).
        if leader_host_name:
            host = env['runbot.host'].search([('name', '=', leader_host_name)], limit=1) or env['runbot.host'].create({'name': leader_host_name})
            host.write({'is_leader': True, 'is_assigner': True, 'is_builder': False, 'send_status': True,
                        'nb_worker': 0, 'assigned_only': True, 'paused': False, 'disp_name': 'leader'})
        if host_name:
            host = env['runbot.host'].search([('name', '=', host_name)], limit=1) or env['runbot.host'].create({'name': host_name})
            host.write({'is_leader': False, 'is_assigner': False, 'is_builder': True, 'send_status': True,
                        'nb_worker': 4, 'paused': False, 'assigned_only': False, 'disp_name': 'builder'})

        env['ir.config_parameter'].sudo().set_param('psx_sim.client_project', client_name)
        env['ir.config_parameter'].sudo().set_param('psx_sim.export_process_delay', json.dumps({project_map[p].name: projects[p]['process_delay'] for p in projects}))
        for line in refused:
            _logger.warning('psx_runbot_sim loader refused: %s', line)
        return {'summary': summary, 'refused': refused, 'client_project': client_name}

    @api.model
    def _model_from_export(self, model_ref):
        names = {
            'Bundle': 'runbot.bundle', 'Project': 'runbot.project', 'Triggers': 'runbot.trigger', 'Repo': 'runbot.repo',
            'Build': 'runbot.build', 'Host': 'runbot.host', 'Build error': 'runbot.build.error',
        }
        return names.get(model_ref[1]) if isinstance(model_ref, list) else None
