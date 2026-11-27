#!/usr/bin/env python3
"""Read-only export of psxrunbot configuration for the local simulator.

Reads (never writes) the records that decide what runbot does for a client
project: projects, repos, remotes, triggers, configs and steps, semgrep rules,
versions, error regexes, runbot settings, custom git_config / template views,
automations and crons on runbot models, hosts.

Secrets are skipped: fields named like tokens, webhook secrets, passwords,
the default odoorc (holds the running-build master password). Every exported
text value (parameter values, code, view archs, URLs) is also scanned:
anything that looks like a GitHub token, a password in a URI
(scheme://user:password@), a database password (password=..., PGPASSWORD=...)
or a private key is replaced by a
<removed: ...> marker, and the places are listed at the end (never the values).

Usage:
  python3 psxrunbot_export.py --url https://psxrunbot.example --db <db> \
      --login <you@odoo.com> --key <api key> \
      --project <client project name> [--project psae-internal ...] \
      [--out psxrunbot_config.json]

  python3 psxrunbot_export.py --check psxrunbot_config.json [--out cleaned.json]
      scan an existing export (no connection); with --out, write a cleaned copy

Create the API key in psxrunbot: avatar > My Preferences > Account Security > New API Key.
Pass every project you want simulated: one or two client projects, plus any
project whose repos the triggers depend on (the script follows trigger
dependencies into other projects automatically).
"""
import argparse
import json
import re
import sys
import xmlrpc.client

SECRET_WORDS = ('token', 'secret', 'password', 'passwd', 'odoorc', 'api_key')
SKIP_TYPES = ('binary', 'html')
# heavy or noisy fields we do not need
SKIP_FIELDS = {
    'message_ids', 'message_follower_ids', 'activity_ids', 'website_message_ids',
    'rating_ids', 'message_partner_ids', '__last_update',
}
# secrets inside values (same patterns as psx_runbot_sim/models/loader.py::SECRET_PATTERNS)
SECRET_VALUE_PATTERNS = [
    ('GitHub token', re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}')),
    ('GitHub token', re.compile(r'github_pat_[A-Za-z0-9_]{20,}')),
    ('password in URI', re.compile(r'(?<=://)[^/\s:@]+:[^@\s]+(?=@)')),
    ('database password', re.compile(r'(?i)(?<=\bpassword=)[^\s\'";&]+')),   # libpq "host=x user=y password=z", ?password=z
    ('database password', re.compile(r'(?<=PGPASSWORD=)[^\s\'";&]+')),
    ('private key', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)', re.S)),
]


def scrub(data):
    """Replace secret-looking parts of every string in the export, in place.
    Returns [(section, record, field, kind)] for each replacement, without the values."""
    found = []

    def clean(value, where):
        for kind, pattern in SECRET_VALUE_PATTERNS:
            value, n = pattern.subn(f'<removed: {kind}>', value)
            found.extend([where + (kind,)] * n)
        return value

    def walk(obj, section, label, field):
        if isinstance(obj, dict):
            return {k: walk(v, section, label, f'{field}.{k}' if field else k) for k, v in obj.items()}
        if isinstance(obj, list):
            return [walk(v, section, label, field) for v in obj]
        if isinstance(obj, str):
            return clean(obj, (section, label, field or '-'))
        return obj

    for section, records in data.items():
        if not isinstance(records, list):
            continue
        for i, rec in enumerate(records):
            label = (rec.get('name') or rec.get('key') or f'id {rec.get("id", i)}') if isinstance(rec, dict) else f'#{i}'
            records[i] = walk(rec, section, str(label), '')
    return found


def report(found):
    if not found:
        print('secret scan: nothing found')
        return
    print(f'secret scan: {len(found)} value(s) removed:')
    for section, record, field, kind in found:
        print(f'  - {kind}: {section} / {record!r} / {field}')


class Rpc:
    def __init__(self, url, db, login, key):
        self.db, self.key = db, key
        common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common', allow_none=True)
        self.uid = common.authenticate(db, login, key, {})
        if not self.uid:
            raise SystemExit('Authentication failed')
        self.obj = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object', allow_none=True)
        self._fields = {}

    def call(self, model, method, *args, **kw):
        kw.setdefault('context', {'active_test': False})
        return self.obj.execute_kw(self.db, self.uid, self.key, model, method, list(args), kw)

    def model_exists(self, model):
        return bool(self.call('ir.model', 'search_count', [('model', '=', model)]))

    def fields(self, model, only=None, exclude=()):
        if model not in self._fields:
            self._fields[model] = self.call(model, 'fields_get', attributes=['type', 'store', 'relation'])
        out = []
        for name, info in self._fields[model].items():
            if only and name not in only:
                continue
            if name in SKIP_FIELDS or name in exclude:
                continue
            if any(w in name.lower() for w in SECRET_WORDS):
                continue
            if info['type'] in SKIP_TYPES:
                continue
            if not only and not info.get('store', True):
                continue
            out.append(name)
        return out

    def read(self, model, domain, only=None, exclude=()):
        if not self.model_exists(model):
            return []
        return self.call(model, 'search_read', domain, fields=self.fields(model, only, exclude))


def ids_of(records, field):
    res = set()
    for rec in records:
        val = rec.get(field)
        if isinstance(val, list):
            # many2one -> [id, name]; x2many -> [ids]
            if len(val) == 2 and isinstance(val[1], str):
                res.add(val[0])
            else:
                res.update(v for v in val if isinstance(v, int))
        elif isinstance(val, int) and val:
            res.add(val)
    return res


def check(path, out_path=None):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    found = scrub(data)
    report(found)
    if out_path:
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=1, default=str, ensure_ascii=False)
        print(f'cleaned copy: {out_path}')
    return 1 if found and not out_path else 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--check', metavar='EXPORT_JSON', help='scan an existing export instead of connecting')
    p.add_argument('--url')
    p.add_argument('--db')
    p.add_argument('--login')
    p.add_argument('--key')
    p.add_argument('--project', action='append')
    p.add_argument('--out')
    a = p.parse_args()
    if a.check:
        sys.exit(check(a.check, a.out))
    missing_args = [n for n in ('url', 'db', 'login', 'key', 'project') if not getattr(a, n)]
    if missing_args:
        p.error('required: ' + ', '.join('--' + n for n in missing_args))
    a.out = a.out or 'psxrunbot_config.json'
    rpc = Rpc(a.url.rstrip('/'), a.db, a.login, a.key)
    out = {}

    projects = rpc.read('runbot.project', [('name', 'in', a.project)])
    missing = set(a.project) - {pr['name'] for pr in projects}
    if missing:
        raise SystemExit(f'Projects not found: {missing}')
    project_ids = {pr['id'] for pr in projects}

    triggers = rpc.read('runbot.trigger', [('project_id', 'in', list(project_ids))])
    repo_ids = ids_of(triggers, 'repo_ids') | ids_of(triggers, 'dependency_ids')
    repo_ids |= set(rpc.call('runbot.repo', 'search', [('project_id', 'in', list(project_ids))]))
    repos = rpc.read('runbot.repo', [('id', 'in', list(repo_ids))])
    # dependency repos live in other projects (odoo, enterprise, psae-internal): export those projects too
    project_ids |= ids_of(repos, 'project_id')
    projects = rpc.read('runbot.project', [('id', 'in', list(project_ids))])
    remotes = rpc.read('runbot.remote', [('repo_id', 'in', list(repo_ids))])
    out.update(projects=projects, triggers=triggers, repos=repos, remotes=remotes)
    out['trigger_dependencies'] = rpc.read('runbot.trigger.dependency', [('dependant_id', 'in', [t['id'] for t in triggers])])
    out['module_filters'] = rpc.read('runbot.module.filter', ['|', ('trigger_id', 'in', [t['id'] for t in triggers]), ('repo_id', 'in', list(repo_ids))])

    # configs: trigger configs, then follow create_config_ids until closed
    config_ids = ids_of(triggers, 'config_id') | ids_of(triggers, 'light_config_id')
    seen, steps, orders = set(), {}, {}
    while config_ids - seen:
        todo = list(config_ids - seen)
        seen |= set(todo)
        for o in rpc.read('runbot.build.config.step.order', [('config_id', 'in', todo)]):
            orders[o['id']] = o
        step_ids = ids_of(orders.values(), 'step_id') - set(steps)
        for s in rpc.read('runbot.build.config.step', [('id', 'in', list(step_ids))]):
            steps[s['id']] = s
        config_ids |= ids_of(steps.values(), 'create_config_ids')
    out['configs'] = rpc.read('runbot.build.config', [('id', 'in', list(seen))])
    out['config_step_orders'] = list(orders.values())
    out['config_steps'] = list(steps.values())

    # base and sticky bundles of the exported projects (names and flags only)
    out['bundles'] = rpc.read('runbot.bundle', [('project_id', 'in', list(project_ids)), '|', ('is_base', '=', True), ('sticky', '=', True)],
                              exclude=('branch_ids', 'last_batch', 'last_batchs', 'last_done_batch', 'batch_ids', 'commit_ids'))
    out['versions'] = rpc.read('runbot.version', [])
    out['categories'] = rpc.read('runbot.category', [])
    out['checker_categories'] = rpc.read('runbot.checker_category', [])
    out['semgrep_rules'] = rpc.read('runbot.semgrep_rule', [])
    out['error_regexes'] = rpc.read('runbot.error.regex', [])
    out['dockerfiles'] = rpc.read('runbot.dockerfile', [], only={'id', 'name', 'image_tag', 'to_build', 'active', 'description'})
    out['hosts'] = rpc.read('runbot.host', [], only={'id', 'name', 'is_leader', 'is_builder', 'is_assigner', 'send_status',
                                                     'assigned_only', 'paused', 'nb_worker', 'nb_run_slot', 'active'})

    params = rpc.read('ir.config_parameter', [('key', '=like', 'runbot%')], only={'key', 'value'})
    out['config_parameters'] = [x for x in params if not any(w in x['key'].lower() for w in SECRET_WORDS)]

    # custom views on runbot templates (e.g. "psx: git_config base branches only"), any module
    out['views'] = rpc.read('ir.ui.view', ['|', ('key', '=like', 'runbot.%'), ('inherit_id.key', '=like', 'runbot.%')],
                            only={'id', 'name', 'key', 'inherit_id', 'arch_db', 'mode', 'priority', 'active', 'type'})
    out['automations'] = rpc.read('base.automation', [('model_id.model', '=like', 'runbot.%')])
    out['server_actions'] = rpc.read('ir.actions.server', [('model_id.model', '=like', 'runbot.%'), ('state', '=', 'code')],
                                     only={'id', 'name', 'model_id', 'code', 'state', 'usage'})
    out['crons'] = rpc.read('ir.cron', [('model_id.model', '=like', 'runbot.%')],
                            only={'id', 'name', 'model_id', 'code', 'interval_number', 'interval_type', 'active', 'ir_actions_server_id'})
    out['module_versions'] = rpc.read('ir.module.module', [('name', 'like', 'runbot')], only={'name', 'state', 'latest_version', 'installed_version'})

    found = scrub(out)
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=1, default=str, ensure_ascii=False)
    print(a.out)
    for k, v in out.items():
        print(f'  {k}: {len(v)}')
    report(found)


if __name__ == '__main__':
    main()
