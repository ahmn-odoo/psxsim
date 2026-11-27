"""Pages of the simulated Git host (not a copy of GitHub's UI): repositories,
pull requests with their checks, commits. Links to github.com in runbot pages
are rewritten to these pages by static/src/js/github_links.js."""
import re

from odoo import http
from odoo.http import request

ACTIONS = {
    'ready': 'action_ready_for_review',
    'draft': 'action_convert_to_draft',
    'merge': 'action_merge',
    'close': 'action_close',
    'reopen': 'action_reopen',
}


class SimGithub(http.Controller):

    def _repo(self, owner, name):
        repo = request.env['psx.sim.gh.repo'].search([('owner', '=', owner), ('name', '=', name)], limit=1)
        if not repo:
            raise request.not_found()
        return repo

    @http.route('/sim/github', type='http', auth='user', website=True, sitemap=False)
    def repos(self, **kw):
        repos = request.env['psx.sim.gh.repo'].search([])
        return request.render('psx_runbot_sim.sim_repos', {'repos': repos})

    @http.route(['/sim/github/<string:owner>/<string:name>', '/sim/github/<string:owner>/<string:name>/tree/<path:branch>'],
                type='http', auth='user', website=True, sitemap=False)
    def repo(self, owner, name, branch=None, **kw):
        repo = self._repo(owner, name)
        branches = repo._branches()
        branch = branch if branch in branches else repo.default_branch
        commits = repo._log(f'refs/heads/{branch}', limit=30) if branch in branches else []
        return request.render('psx_runbot_sim.sim_repo', {
            'repo': repo, 'branches': sorted(branches.items()), 'branch': branch, 'commits': commits,
            'prs': repo.pr_ids, 'events': repo.event_ids[:30],
        })

    @http.route('/sim/github/<string:owner>/<string:name>/pull/<int:number>', type='http', auth='user', website=True, sitemap=False)
    def pull(self, owner, name, number, **kw):
        repo = self._repo(owner, name)
        pr = repo.pr_ids.filtered(lambda p: p.number == number)
        if not pr:
            raise request.not_found()
        base_sha = repo._sha(pr.base_branch)
        commits = repo._log(f'{base_sha}..{pr.head_sha}' if base_sha and pr.head_sha else (pr.head_sha or ''), limit=50) if pr.head_sha else []
        if pr.merged and not commits:
            commits = repo._log(f'{pr.head_sha}', limit=1)
        statuses = pr.status_ids.sorted('context')
        overall = 'success'
        if any(s.state in ('error', 'failure') for s in statuses):
            overall = 'failure'
        elif any(s.state == 'pending' for s in statuses) or not statuses:
            overall = 'pending'
        return request.render('psx_runbot_sim.sim_pull', {
            'repo': repo, 'pr': pr, 'commits': commits, 'statuses': statuses, 'overall': overall,
            'events': pr.repo_id.event_ids.filtered(lambda e: e.pr_id == pr)[:20],
            'comments': request.env['psx.sim.gh.comment'].search([('pr_id', '=', pr.id)]),
        })

    @http.route('/sim/github/<string:owner>/<string:name>/pull/<int:number>/<string:action>', type='http', auth='user',
                methods=['POST'], website=True, sitemap=False)
    def pull_action(self, owner, name, number, action, **kw):
        if not request.env.user.has_group('runbot.group_runbot_admin'):
            raise request.not_found()
        repo = self._repo(owner, name)
        pr = repo.pr_ids.filtered(lambda p: p.number == number)
        if not pr or action not in ACTIONS:
            raise request.not_found()
        getattr(pr, ACTIONS[action])()
        return request.redirect(f'/sim/github/{owner}/{name}/pull/{number}')

    @http.route('/sim/github/<string:owner>/<string:name>/commit/<string:sha>', type='http', auth='user', website=True, sitemap=False)
    def commit(self, owner, name, sha, **kw):
        repo = self._repo(owner, name)
        if not re.match(r'^[0-9a-f]{4,40}$', sha):
            raise request.not_found()
        sim = request.env['psx.sim'].sudo()
        show = sim._git(repo._bare_path(), 'show', '--stat', '--patch', '--format=commit %H%nAuthor: %an <%ae>%nDate:   %ad%n%n    %s%n', sha, check=False)
        return request.render('psx_runbot_sim.sim_commit', {'repo': repo, 'sha': sha, 'show': show[:200000]})
