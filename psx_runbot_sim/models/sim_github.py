"""Simulated GitHub: repositories (local bare git repos), pull requests,
commit statuses, comments and webhook deliveries.

Git hosting is real git: ``<root>/github/<owner>/<repo>.git`` bare
repositories, with GitHub's ``refs/pull/<n>/head`` refs maintained here.
runbot reaches them through its own ``git fetch`` thanks to the url.insteadOf
rewrite added to runbot.git_config (views/git_config_templates.xml).
"""
import datetime
import json
import logging
import os
import shutil
import uuid

import requests

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

HOOK_EVENTS = [
    ('pull_request', 'Pull requests only (department tool)'),
    ('pull_request_push', 'Pull requests and pushes'),
    ('none', 'No webhook'),
]


class SimGithubRepo(models.Model):
    _name = 'psx.sim.gh.repo'
    _description = 'Simulated GitHub repository'
    _order = 'sequence, owner, name'
    _rec_name = 'full_name'

    sequence = fields.Integer(default=10)
    owner = fields.Char(required=True)
    name = fields.Char(required=True)
    full_name = fields.Char(compute='_compute_full_name', store=True)
    ssh_url = fields.Char(compute='_compute_full_name', store=True)
    default_branch = fields.Char(default='19.0', required=True)
    hook_events = fields.Selection(HOOK_EVENTS, default='pull_request', required=True,
                                   help='Which webhooks the repository sends to runbot. Repositories made by the '
                                        'department tool only send pull_request events.')
    next_number = fields.Integer(default=1, help='Next pull request number')
    pr_ids = fields.One2many('psx.sim.gh.pr', 'repo_id')
    event_ids = fields.One2many('psx.sim.gh.event', 'repo_id')
    remote_id = fields.Many2one('runbot.remote', compute='_compute_remote_id')
    branch_list = fields.Text(compute='_compute_branch_list')

    _uniq_name = models.Constraint('unique (owner, name)', 'Repository already exists')

    @api.depends('owner', 'name')
    def _compute_full_name(self):
        for repo in self:
            repo.full_name = f'{repo.owner}/{repo.name}'
            repo.ssh_url = f'git@github.com:{repo.owner}/{repo.name}'

    def _compute_remote_id(self):
        for repo in self:
            repo.remote_id = self.env['runbot.remote'].search([('name', 'in', [repo.ssh_url, repo.ssh_url + '.git'])], limit=1)

    def _compute_branch_list(self):
        for repo in self:
            repo.branch_list = '\n'.join(f'{name}  {sha[:10]}' for name, sha in sorted(repo._branches().items()))

    # paths --------------------------------------------------------------------
    def _bare_path(self):
        self.ensure_one()
        return self.env['psx.sim']._path('github', self.owner, f'{self.name}.git')

    def _work_path(self):
        self.ensure_one()
        return self.env['psx.sim']._path('work', self.owner, self.name)

    def _ensure_git(self):
        sim = self.env['psx.sim']
        for repo in self:
            bare = repo._bare_path()
            if not os.path.isdir(bare):
                os.makedirs(bare)
                sim._git(bare, 'init', '-q', '--bare')
                sim._git(bare, 'symbolic-ref', 'HEAD', f'refs/heads/{repo.default_branch}')
            work = repo._work_path()
            if not os.path.isdir(os.path.join(work, '.git')):
                os.makedirs(work, exist_ok=True)
                sim._git(work, 'init', '-q')
                sim._git(work, 'remote', 'add', 'origin', bare)

    # git helpers ------------------------------------------------------------
    def _branches(self):
        self.ensure_one()
        if not os.path.isdir(self._bare_path()):
            return {}
        out = self.env['psx.sim']._git(self._bare_path(), 'for-each-ref', '--format=%(refname:strip=2) %(objectname)', 'refs/heads')
        return dict(line.split(' ', 1) for line in out.splitlines() if line)

    def _sha(self, branch):
        return self._branches().get(branch)

    def _log(self, rev_range, limit=50):
        out = self.env['psx.sim']._git(self._bare_path(), 'log', f'-{limit}', '--format=%H%x00%an%x00%ad%x00%s', '--date=iso', rev_range, check=False)
        return [dict(zip(('sha', 'author', 'date', 'subject'), line.split('\x00'))) for line in out.splitlines() if line]

    def _commit(self, branch, files=None, message='Update', author=None, base=None, delete=(), empty=False, force=False, notify=True):
        """Commit ``files`` ({path: content}) on ``branch`` and push it to the simulated GitHub.

        This is what a developer does from their laptop. The push itself sends
        no webhook unless the repository subscribes to push events; open pull
        requests whose head is ``branch`` get a ``synchronize`` event, as on GitHub.
        """
        self.ensure_one()
        sim = self.env['psx.sim']
        self._ensure_git()
        work = self._work_path()
        dev = author if isinstance(author, tuple) else sim._developer(author)
        before = self._sha(branch)
        sim._git(work, 'fetch', '-q', '--prune', 'origin')
        start = f'origin/{branch}' if before else (f'origin/{base or self.default_branch}' if self._sha(base or self.default_branch) else None)
        if start:
            sim._git(work, 'checkout', '-q', '-f', '-B', branch, start)
        else:
            sim._git(work, 'checkout', '-q', '-f', '--orphan', branch)
            sim._git(work, 'rm', '-rfq', '--ignore-unmatch', '.')
        sim._git(work, 'clean', '-fdq')
        for path, content in (files or {}).items():
            full = os.path.join(work, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as f:
                f.write(content)
        for path in delete:
            full = os.path.join(work, path)
            if os.path.isdir(full):
                shutil.rmtree(full)
            elif os.path.exists(full):
                os.remove(full)
        sim._git(work, 'add', '-A')
        if not empty and not sim._git(work, 'status', '--porcelain'):
            raise UserError(f'Nothing to commit on {branch}: this change is already there.')
        args = ['commit', '-q', '-m', message]
        if empty:
            args.append('--allow-empty')
        sim._git(work, *args, author=dev)
        sim._git(work, 'push', '-q', *(['--force'] if force else []), 'origin', f'{branch}:refs/heads/{branch}')
        after = sim._git(work, 'rev-parse', 'HEAD')
        if notify:
            self._after_push(branch, before, after, dev)
        return after

    def _after_push(self, branch, before, after, dev=None):
        """What GitHub does after a push: update PR head refs, send webhooks."""
        self.ensure_one()
        prs = self.pr_ids.filtered(lambda pr: pr.state == 'open' and pr.head_branch == branch)
        for pr in prs:
            pr._set_pull_ref(after)
        if self.hook_events == 'pull_request_push':
            self.env['psx.sim.gh.event']._queue(self, 'push', None, self._push_payload(branch, before, after, dev))
        else:
            self.env['psx.sim.gh.event']._record_not_sent(self, 'push', branch, after)
        for pr in prs:
            pr._send_event('synchronize', before=before, after=after)

    def _push_payload(self, branch, before, after, dev=None):
        dev = dev or self.env['psx.sim']._developer()
        return {
            'ref': f'refs/heads/{branch}',
            'before': before or '0' * 40,
            'after': after,
            'repository': self._repository_json(),
            'pusher': {'name': dev[2], 'email': dev[1]},
            'sender': {'login': dev[2]},
        }

    def _repository_json(self):
        self.ensure_one()
        return {
            'name': self.name,
            'full_name': self.full_name,
            'owner': {'login': self.owner},
            'private': True,
            'default_branch': self.default_branch,
            'ssh_url': f'{self.ssh_url}.git',
            'clone_url': f'https://github.com/{self.full_name}.git',
            'html_url': f'https://github.com/{self.full_name}',
        }

    def _open_pr(self, head, base=None, title=None, body='', draft=False, author=None):
        self.ensure_one()
        base = base or self.default_branch
        sha = self._sha(head)
        if not sha:
            raise UserError(f'Branch {head} does not exist in {self.full_name}')
        dev = self.env['psx.sim']._developer(author)
        pr = self.env['psx.sim.gh.pr'].create({
            'repo_id': self.id,
            'number': self.next_number,
            'title': title or head,
            'body': body or '',
            'head_branch': head,
            'base_branch': base,
            'draft': draft,
            'author': dev[2],
        })
        self.next_number += 1
        pr._set_pull_ref(sha)
        pr._send_event('opened')
        return pr


class SimGithubPullRequest(models.Model):
    _name = 'psx.sim.gh.pr'
    _description = 'Simulated GitHub pull request'
    _order = 'id desc'
    _rec_name = 'display_title'

    repo_id = fields.Many2one('psx.sim.gh.repo', required=True, ondelete='cascade', index=True)
    number = fields.Integer(required=True)
    title = fields.Char(required=True)
    display_title = fields.Char(compute='_compute_display_title')
    body = fields.Text()
    head_branch = fields.Char(required=True)
    base_branch = fields.Char(required=True)
    author = fields.Char()
    draft = fields.Boolean()
    state = fields.Selection([('open', 'Open'), ('closed', 'Closed')], default='open', required=True)
    merged = fields.Boolean()
    merged_at = fields.Datetime()
    head_sha = fields.Char(help='refs/pull/<n>/head in the simulated GitHub')
    status_ids = fields.One2many('psx.sim.gh.status', compute='_compute_status_ids')
    checks_summary = fields.Char(compute='_compute_status_ids')
    url = fields.Char(compute='_compute_display_title')

    _uniq_number = models.Constraint('unique (repo_id, number)', 'PR number already used')

    def _compute_display_title(self):
        for pr in self:
            pr.display_title = f'{pr.repo_id.full_name}#{pr.number} {pr.title}'
            pr.url = f'/sim/github/{pr.repo_id.full_name}/pull/{pr.number}'

    def _compute_status_ids(self):
        for pr in self:
            statuses = self.env['psx.sim.gh.status'].search([('repo_id', '=', pr.repo_id.id), ('sha', '=', pr.head_sha)])
            latest = {}
            for status in statuses.sorted('id', reverse=True):
                latest.setdefault(status.context, status)
            pr.status_ids = self.env['psx.sim.gh.status'].union(*latest.values()) if latest else False
            states = [s.state for s in latest.values()]
            pr.checks_summary = ', '.join(f'{s.context}: {s.state}' for s in sorted(latest.values(), key=lambda s: s.context)) or 'no checks'

    def _set_pull_ref(self, sha):
        for pr in self:
            self.env['psx.sim']._git(pr.repo_id._bare_path(), 'update-ref', f'refs/pull/{pr.number}/head', sha)
            pr.head_sha = sha

    def _api_json(self):
        self.ensure_one()
        repo = self.repo_id
        repo_json = repo._repository_json()
        return {
            'url': f'https://api.github.com/repos/{repo.full_name}/pulls/{self.number}',
            'html_url': f'https://github.com/{repo.full_name}/pull/{self.number}',
            'number': self.number,
            'state': self.state,
            'title': self.title,
            'body': self.body or None,
            'draft': self.draft,
            'merged': self.merged,
            'merged_at': self.merged_at and self.merged_at.isoformat() + 'Z' or None,
            'user': {'login': self.author or 'unknown'},
            'created_at': self.create_date and self.create_date.isoformat() + 'Z',
            'updated_at': (self.write_date or self.create_date) and (self.write_date or self.create_date).isoformat() + 'Z',
            'head': {'label': f'{repo.owner}:{self.head_branch}', 'ref': self.head_branch, 'sha': self.head_sha, 'repo': repo_json | {'full_name': repo.full_name}},
            'base': {'label': f'{repo.owner}:{self.base_branch}', 'ref': self.base_branch, 'sha': repo._sha(self.base_branch), 'repo': repo_json | {'full_name': repo.full_name}},
        }

    def _send_event(self, action, **extra):
        for pr in self:
            payload = {
                'action': action,
                'number': pr.number,
                'pull_request': pr._api_json(),
                'repository': pr.repo_id._repository_json(),
                'sender': {'login': pr.author or 'unknown'},
            }
            payload.update({k: v for k, v in extra.items() if v})
            if pr.repo_id.hook_events in ('pull_request', 'pull_request_push'):
                self.env['psx.sim.gh.event']._queue(pr.repo_id, 'pull_request', pr, payload)
            else:
                self.env['psx.sim.gh.event']._record_not_sent(pr.repo_id, 'pull_request', pr.head_branch, pr.head_sha, pr=pr, action=action)

    # developer / reviewer actions ---------------------------------------------
    def action_ready_for_review(self):
        for pr in self.filtered('draft'):
            pr.draft = False
            pr._send_event('ready_for_review')

    def action_convert_to_draft(self):
        for pr in self.filtered(lambda p: not p.draft):
            pr.draft = True
            pr._send_event('converted_to_draft')

    def action_close(self):
        for pr in self.filtered(lambda p: p.state == 'open'):
            pr.state = 'closed'
            pr._send_event('closed')

    def action_reopen(self):
        for pr in self.filtered(lambda p: p.state == 'closed' and not p.merged):
            pr.state = 'open'
            pr._send_event('reopened')

    def action_merge(self):
        sim = self.env['psx.sim']
        for pr in self.filtered(lambda p: p.state == 'open'):
            repo = pr.repo_id
            work = repo._work_path()
            dev = sim._developer(pr.author)
            before = repo._sha(pr.base_branch)
            sim._git(work, 'fetch', '-q', '--prune', 'origin')
            sim._git(work, 'checkout', '-q', '-f', '-B', pr.base_branch, f'origin/{pr.base_branch}')
            # every scenario change appends its import to the package __init__.py: two PRs from the same base
            # always "conflict" there. Keep both lines (local attribute, not committed), as a developer would.
            info = os.path.join(work, '.git', 'info')
            os.makedirs(info, exist_ok=True)
            with open(os.path.join(info, 'attributes'), 'w') as f:
                f.write('__init__.py merge=union\n')
            try:
                sim._git(work, 'merge', '-q', '--no-ff', '-m', f'Merge pull request #{pr.number} from {repo.owner}/{pr.head_branch}\n\n{pr.title}',
                         f'origin/{pr.head_branch}', author=dev)
            except RuntimeError as e:
                sim._git(work, 'merge', '--abort', check=False)
                conflicts = [line.rsplit(' ', 1)[-1] for line in str(e).splitlines() if line.startswith('CONFLICT')]
                raise UserError(f'PR #{pr.number} cannot be merged: this branch has conflicts with {pr.base_branch} '
                                f'({", ".join(conflicts) or "see the git output"}). Close it, or push a fix on the branch.') from e
            sim._git(work, 'push', '-q', 'origin', f'{pr.base_branch}:refs/heads/{pr.base_branch}')
            after = sim._git(work, 'rev-parse', 'HEAD')
            pr.write({'state': 'closed', 'merged': True, 'merged_at': fields.Datetime.now()})
            pr._send_event('closed')
            repo._after_push(pr.base_branch, before, after, dev)

    def action_edit_title(self, title):
        for pr in self:
            pr.title = title
            pr._send_event('edited')

    def action_open_page(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.url, 'target': 'new'}

    def action_refresh(self):
        return True


class SimGithubStatus(models.Model):
    _name = 'psx.sim.gh.status'
    _description = 'Simulated GitHub commit status'
    _order = 'id desc'

    repo_id = fields.Many2one('psx.sim.gh.repo', required=True, ondelete='cascade', index=True)
    sha = fields.Char(required=True, index=True)
    context = fields.Char(required=True)
    state = fields.Selection([('pending', 'Pending'), ('success', 'Success'), ('failure', 'Failure'), ('error', 'Error')], required=True)
    description = fields.Char()
    target_url = fields.Char()


class SimGithubComment(models.Model):
    _name = 'psx.sim.gh.comment'
    _description = 'Simulated GitHub PR comment'
    _order = 'id desc'

    pr_id = fields.Many2one('psx.sim.gh.pr', required=True, ondelete='cascade')
    body = fields.Text()


class SimGithubEvent(models.Model):
    _name = 'psx.sim.gh.event'
    _description = 'Simulated GitHub webhook delivery'
    _order = 'id desc'

    repo_id = fields.Many2one('psx.sim.gh.repo', required=True, ondelete='cascade', index=True)
    pr_id = fields.Many2one('psx.sim.gh.pr', ondelete='set null')
    event = fields.Char(required=True)
    action = fields.Char()
    guid = fields.Char()
    summary = fields.Char()
    payload = fields.Text()
    state = fields.Selection([
        ('queued', 'Queued'),
        ('delivered', 'Delivered'),
        ('failed', 'Failed'),
        ('not_sent', 'Not sent (repository does not subscribe to it)'),
    ], default='queued', required=True)
    hook_remote_id = fields.Integer(help='Delivered to /runbot/hook/<remote id> (setup tool) instead of /runbot/hook')
    response_code = fields.Integer()
    response_body = fields.Text()
    delivered_at = fields.Datetime()

    def _queue(self, repo, event, pr, payload):
        action = payload.get('action')
        summary = f'{event}' + (f' {action}' if action else '') + (f' #{pr.number}' if pr else f" {payload.get('ref', '')}")
        rec = self.create({
            'repo_id': repo.id,
            'pr_id': pr.id if pr else False,
            'event': event,
            'action': action,
            'guid': str(uuid.uuid4()),
            'summary': summary,
            'payload': json.dumps(payload, indent=1),
        })
        rec._deliver_after_commit()
        return rec

    def _queue_empty_post(self, repo, remote):
        """The setup tool's last call: an empty body to /runbot/hook/<remote_id>,
        which records a hook time (controllers/hook.py::Hook.hook, empty payload)."""
        rec = self.create({
            'repo_id': repo.id, 'event': 'setup-tool', 'guid': str(uuid.uuid4()), 'hook_remote_id': remote.id,
            'summary': f'empty POST /runbot/hook/{remote.id} (setup tool)',
        })
        rec._deliver_after_commit()
        return rec

    def _deliver_after_commit(self):
        """Webhooks leave once the developer action is committed, as GitHub
        sends them after the push or the PR change is stored."""
        ids = self.ids
        registry = self.env.registry
        if not ids:
            return

        def deliver():
            with registry.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                env['psx.sim.gh.event'].browse(ids).exists()._deliver()

        self.env.cr.postcommit.add(deliver)

    def _record_not_sent(self, repo, event, ref, sha, pr=None, action=None):
        return self.create({
            'repo_id': repo.id,
            'pr_id': pr.id if pr else False,
            'event': event,
            'action': action,
            'state': 'not_sent',
            'summary': f'{event} {ref} {(sha or "")[:10]}: no webhook, the repository only sends {dict(HOOK_EVENTS)[repo.hook_events]}',
        })

    def _deliver(self):
        if 'webhook' in self.env['psx.sim']._held():
            return  # trainer hold: deliveries stay queued until released
        url = self.env['psx.sim']._hook_url()
        for event in self.filtered(lambda e: e.state in ('queued', 'failed')).sorted('id'):
            try:
                if event.hook_remote_id:
                    response = requests.post(f'{url}/{event.hook_remote_id}', data={}, timeout=30)
                else:
                    response = requests.post(url, data={'payload': event.payload}, headers={
                        'X-GitHub-Event': event.event,
                        'X-GitHub-Delivery': event.guid,
                        'User-Agent': 'GitHub-Hookshot/psx-sim',
                    }, timeout=30)
                event.write({
                    'state': 'delivered' if response.ok else 'failed',
                    'response_code': response.status_code,
                    'response_body': response.text[:2000],
                    'delivered_at': fields.Datetime.now(),
                })
            except requests.RequestException as e:
                event.write({'state': 'failed', 'response_body': str(e)[:2000], 'delivered_at': fields.Datetime.now()})
                _logger.warning('psx_runbot_sim: webhook delivery to %s failed: %s', url, e)

    def action_redeliver(self):
        self.write({'state': 'queued'})
        self._deliver()
