"""Trainer console backend: runs storyboard steps, reports the live timeline
of a pull request, drives the stage holds (step mode), speed, users and
prepared states.

Everything the console page does is a method here, so the same calls work
from ``./psxsim shell``::

    trainer = env['psx.sim.trainer']
    trainer.run_step('p1_open_pr'); env.cr.commit()
    trainer.timeline()
"""
import datetime
import json
import os
import re
import subprocess
import time

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import storyboard
from .seed import DEMO_USERS
from .sim import ADDON_REPO, STAGE_LABELS, STAGES

FINAL = ('success', 'error', 'failure')
SPEED_PRESETS = {
    # step seconds, process delay, status delay
    'demo': (6.0, 10, 3),
    'psxrunbot': (6.0, 60, 120),
}
# the order "Next stage" walks through: pending checks leave before the builds run
STAGE_ORDER = ('webhook', 'fetch', 'batch', 'checks', 'builds', 'checks')


class PsxSimTrainer(models.AbstractModel):
    _name = 'psx.sim.trainer'
    _description = 'psxrunbot simulator trainer console'

    # small helpers ---------------------------------------------------------------
    @api.model
    def _icp(self):
        return self.env['ir.config_parameter'].sudo()

    @api.model
    def _p(self, key):
        """Runtime state shared by the web, leader and shell processes: read
        straight from the table (get_param is cached per process)."""
        return self.env['psx.sim']._param(key) or ''

    @api.model
    def _scen(self):
        return self.env['psx.sim.scenario']

    @api.model
    def _client(self):
        return self._scen()._client_repo()

    @api.model
    def _repo(self, repo=None):
        return self._scen()._sim_repo(repo) if repo else self._client()

    @api.model
    def _result(self, message, pr=None):
        if pr:
            self._set_focus(pr)
        return {'message': str(message), 'focus': self._focus_key()}

    # focus: the PR the timeline follows ------------------------------------------------
    @api.model
    def _set_focus(self, pr):
        self._icp().set_param('psx_sim.focus', f'{pr.repo_id.id}#{pr.number}' if pr else '')

    @api.model
    def _focus(self):
        value = self._p('psx_sim.focus') or ''
        Pr = self.env['psx.sim.gh.pr']
        if '#' in value:
            repo_id, number = value.split('#', 1)
            pr = Pr.search([('repo_id', '=', int(repo_id)), ('number', '=', int(number))], limit=1)
            if pr:
                return pr
        return Pr.search([], limit=1)

    @api.model
    def _focus_key(self):
        pr = self._focus()
        return {'repo': pr.repo_id.full_name, 'number': pr.number} if pr else None

    @api.model
    def _pr(self, branch=None, repo=None, state='open'):
        """The open PR whose head is ``branch`` (default: the PR in focus)."""
        if not branch:
            pr = self._focus()
            if not pr:
                raise UserError('No pull request yet: open one first.')
            return pr
        repo = self._repo(repo)
        # the latest PR of the branch, or of branch-N when the step that opened it was run again
        # (same rule as the step links, see _subject)
        pattern = re.compile(r'^%s(-\d+)?$' % re.escape(branch))
        prs = repo.pr_ids.filtered(lambda p: pattern.match(p.head_branch or '') and (not state or p.state == state))
        if not prs:
            raise UserError(f'No {state or ""} pull request from {branch} in {repo.full_name}. '
                            'Go to the start of this part, or run the earlier steps.')
        return prs.sorted('id')[-1]

    @api.model
    def _rb_branch(self, pr):
        remote = pr.repo_id.remote_id
        if not remote:
            return self.env['runbot.branch']
        return self.env['runbot.branch'].search([('remote_id', '=', remote.id), ('name', '=', str(pr.number)), ('is_pr', '=', True)], limit=1)

    @api.model
    def _base_bundle(self, project_name=None):
        project_name = project_name or self._client().name
        return self.env['runbot.bundle'].search([('project_id.name', '=', project_name), ('name', '=', '19.0')], limit=1)

    # storyboard --------------------------------------------------------------------------
    @api.model
    def run_step(self, step_key, author=None, followup=False):
        step = storyboard.step(step_key)
        if followup:
            if not step['followup']:
                raise UserError(f'{step_key} has no follow-up.')
            return getattr(self, step['followup']['action'])(**step['followup']['args'])
        if not step['action']:
            return self._result(Markup('<b>%s</b>: nothing to run, show it on the runbot pages.') % step['label'])
        args = dict(step['args'])
        if author and 'author' in args:
            args['author'] = author
        result = getattr(self, step['action'])(**args)
        done = set(filter(None, (self._p('psx_sim.done_steps') or '').split(',')))
        done.add(step_key)
        self._icp().set_param('psx_sim.done_steps', ','.join(sorted(done)))
        return result

    @api.model
    def _subject(self, branch, repo=None):
        """PR and bundle a step is about: the latest PR from ``branch`` (or
        ``branch-N`` when the step was run again), else the bundle of that
        branch when it was pushed without a PR. Empty when neither exists yet."""
        Pr, Bundle = self.env['psx.sim.gh.pr'], self.env['runbot.bundle']
        try:
            sim_repo = self._repo(repo)
        except UserError:
            return Pr, Bundle
        pattern = re.compile(r'^%s(-\d+)?$' % re.escape(branch))
        prs = sim_repo.pr_ids.filtered(lambda p: pattern.match(p.head_branch or ''))
        if prs:
            pr = prs.sorted('id')[-1]
            return pr, self._rb_branch(pr).bundle_id
        project = self.env['runbot.project'].search([('name', '=', sim_repo.name)], limit=1)
        return Pr, Bundle.search([('name', '=', branch), ('project_id', '=', project.id)], limit=1) if project else Bundle

    @api.model
    def runbot_home(self):
        """The client project's runbot page (the "Open runbot as" landing page)."""
        try:
            client = self._client()
        except UserError:
            return '/runbot'
        project = self.env['runbot.project'].search([('name', '=', client.name)], limit=1)
        return f'/runbot/{project.id}' if project else '/runbot'

    @api.model
    def _links(self, kinds, branch=None, repo=None):
        """Resolve link kinds of a step into [{'label', 'url', 'external'}]: for the
        step's own branch when it has one (see _subject), else for the PR in focus.
        Runbot links open as the session user: no step switches demo users."""
        if branch:
            pr, bundle = self._subject(branch, repo)
        else:
            pr = self._focus()
            bundle = self._rb_branch(pr).bundle_id if pr else self.env['runbot.bundle']
        batch = bundle.last_batch
        try:
            client = self._client()
        except UserError:  # no seed yet: only the links that need no client repo
            client = self.env['psx.sim.gh.repo']
        project = self.env['runbot.project'].search([('name', '=', client.name)], limit=1) if client else self.env['runbot.project']
        out = []

        def add(label, url, external=False):
            out.append({'label': label, 'url': url, 'external': external})

        def client_trigger(context='ci/psxrunbot'):
            return self.env['runbot.trigger'].search([('project_id', '=', project.id), ('ci_context', '=', context)], limit=1) if project else self.env['runbot.trigger']

        for kind in kinds:
            if '@' in kind:
                # a link about another branch than the step's own: 'pr@19.0-report-comment'
                kind, other = kind.split('@', 1)
                out += self._links([kind], branch=other, repo=repo)
                continue
            if kind == 'pr' and pr:
                add(f'PR #{pr.number} on GitHub', pr.url)
            elif kind == 'events':
                events_repo = pr.repo_id if pr else client
                add('Webhook deliveries', f'/sim/github/{events_repo.full_name}' if events_repo else '/sim/github')
            elif kind == 'bundle' and bundle:
                add(f'Bundle {bundle.name}', f'/runbot/bundle/{bundle.id}')
            elif kind == 'backend_bundle':
                # the step's own bundle; a step without a branch is about the client's 19.0 bundle
                target = bundle if branch else (self._base_bundle(client.name) if client else bundle)
                if target:
                    add(f'Bundle {target.name} (backend)', f'/odoo/runbot.bundle/{target.id}')
            elif kind == 'batch' and batch:
                add(f'Batch {batch.id}', f'/runbot/batch/{batch.id}')
            elif kind == 'build' and batch:
                slot = batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot' and s.build_id)[:1]
                if slot:
                    add(f'ci/psxrunbot build {slot.build_id.id}', f'/runbot/build/{slot.build_id.id}')
            elif kind == 'children' and batch:
                # the child builds of the ci/psxrunbot build, a rebuilt child next to the one it replaced
                parent = batch.slot_ids.filtered(lambda s: s.trigger_id.ci_context == 'ci/psxrunbot' and s.build_id)[:1].build_id
                for child in self.env['runbot.build'].search([('parent_id', '=', parent.id)], order='id') if parent else []:
                    note = ' (replaced by Rebuild)' if child.orphan_result else ' (rebuild)' if child.build_type == 'rebuild' else ''
                    add(f'Child {child.id} {child.description or ""}{note}'.replace('  ', ' '), f'/runbot/build/{child.id}')
            elif kind == 'commit' and pr and pr.head_sha:
                commit = self.env['runbot.commit'].search([('name', '=', pr.head_sha)], limit=1)
                if commit:
                    add('Commit statuses (the checks)', f'/runbot/commit/{commit.id}')
            elif kind == 'base_bundle' and client:
                base = self._base_bundle(client.name)
                if base:
                    add(f'{client.name} 19.0', f'/runbot/bundle/{base.id}')
            elif kind == 'second_base':
                base = self._base_bundle(storyboard.SECOND)
                if base:
                    add(f'{storyboard.SECOND} 19.0', f'/runbot/bundle/{base.id}')
            elif kind == 'failing_build' and batch:
                builds = batch.slot_ids.build_id
                bad = builds.filtered(lambda b: b.global_result in ('ko', 'warn', 'killed'))
                for build in bad[:2]:
                    # not a child replaced by a Rebuild (orphan_result: no effect on the parent any more)
                    child = self.env['runbot.build'].search([('id', 'child_of', build.id), ('local_result', 'in', ('ko', 'warn', 'killed')),
                                                             ('orphan_result', '=', False)], order='id desc', limit=1)
                    target = child or build
                    add(f'Failing build {target.id}', f'/runbot/build/{target.id}')
            elif kind == 'errors':
                add('Build errors', '/runbot/errors')
            elif kind == 'rd_errors':
                for label, url in storyboard.RD_ERRORS:
                    add(label, url, external=True)
            elif kind == 'project' and client:
                add(f'Project {client.name}', f'/runbot/{project.id}' if project else '/runbot')
            elif kind == 'repo' and client:
                rb_repo = self.env['runbot.repo'].search([('name', '=', client.name)], limit=1)
                if rb_repo:
                    add(f'Repo {rb_repo.name} (backend)', f'/odoo/runbot.repo/{rb_repo.id}')
            elif kind == 'triggers' and project:
                add('Triggers (backend)', '/odoo/action-runbot.runbot_triggers_action')
                trigger = client_trigger()
                if trigger:
                    add(f'Trigger {trigger.name} (backend)', f'/odoo/runbot.trigger/{trigger.id}')
            elif kind == 'trigger' and project:
                trigger = client_trigger()
                if trigger:
                    add(f'Trigger {trigger.name} (backend)', f'/odoo/runbot.trigger/{trigger.id}')
            elif kind == 'config':
                config = self.env['runbot.build.config'].search([('name', '=', 'PS-Default')], limit=1)
                if config:
                    add('Config PS-Default (backend)', f'/odoo/runbot.build.config/{config.id}')
            elif kind == 'odoo_repo':
                odoo = self.env['runbot.repo'].search([('name', '=', 'odoo')], limit=1)
                if odoo:
                    add('Repo odoo (backend, "Modules to install")', f'/odoo/runbot.repo/{odoo.id}')
            elif kind == 'cron':
                cron = self.env['ir.cron'].search([('name', '=', 'Update RD repos (hook repos)')], limit=1)
                if cron:
                    add('Cron "Update RD repos" (backend)', f'/odoo/ir.cron/{cron.id}')
            elif kind == 'backend':
                add('Backend (Runbot app)', '/odoo')
        return out

    @api.model
    def storyboard_state(self):
        """Parts and steps for the console, with resolved links and done marks."""
        done = set(filter(None, (self._p('psx_sim.done_steps') or '').split(',')))
        snapshots = self._snapshots()
        parts = []
        for part in storyboard.PARTS:
            parts.append({
                'key': part['key'], 'number': int(part['key'][4:]), 'title': part['title'], 'minutes': part['minutes'],
                'demo_minutes': part['demo_minutes'], 'demo': part['demo'],
                'intro': part['intro'], 'article': part['article'], 'has_state': part['state'],
                'prepared': part['state'] and part['key'] in snapshots,
                'steps': [{
                    'key': s['key'], 'label': s['label'], 'say': s['say'], 'has_action': bool(s['action']),
                    'scope': s['scope'], 'optional': s['optional'], 'covers': s['covers'], 'done': s['key'] in done,
                    'ask': s['ask'], 'followup': s['followup']['label'] if s['followup'] else None,
                    'links': self._links(s['links'], branch=s['args'].get('branch'), repo=s['args'].get('repo')),
                } for s in part['steps']],
            })
        return parts

    # step actions (do_*) -------------------------------------------------------------------
    @api.model
    def do_step_mode(self, on=True):
        self.set_step_mode(on)
        return self._result('Step mode on: every stage is held, use "Next stage".' if on else 'Step mode off: the engine runs freely.')

    @api.model
    def do_focus(self, branch=None, repo=None):
        pr = self._pr(branch, repo, state=None)
        return self._result(Markup('Showing PR #%s <code>%s</code>.') % (pr.number, pr.head_branch), pr)

    @api.model
    def do_open_pr(self, branch, kind='feature', draft=False, repo=None, base=None, title=None, author=None):
        scen = self._scen()
        repo = self._repo(repo)
        branch = scen._free_branch(repo, branch)
        pr = scen.open_pr(branch, kind=kind, draft=draft, repo=repo, base=base, title=title, author=author)
        return self._result(Markup('PR #%s opened from <code>%s</code>%s.') % (pr.number, branch, ' (draft)' if draft else ''), pr)

    @api.model
    def do_plain_pr(self, head, base, title=None, repo=None, author=None):
        """A PR between two existing branches (release PR, back-merge)."""
        repo = self._repo(repo)
        pr = repo._open_pr(head, base=base, title=title or f'{head} into {base}', author=author)
        return self._result(Markup('PR #%s opened: <code>%s</code> into <code>%s</code>.') % (pr.number, head, base), pr)

    @api.model
    def do_push(self, branch=None, kind='feature', count=1, repo=None, author=None):
        scen = self._scen()
        pr = self._pr(branch, repo)
        shas = []
        for i in range(count):
            shas.append(scen.push(pr.head_branch, kind=kind, repo=pr.repo_id, author=author or pr.author))
            if i < count - 1:
                # rapid pushes: let runbot fetch this one before the next, so that the next
                # lands in the same preparing batch ("during throttle phase")
                self._wait_fetched(pr, shas[-1])
        what = 'empty commit' if kind == 'empty' else f'{count} commit{"s" if count > 1 else ""}'
        return self._result(Markup('%s pushed on PR #%s (%s).') % (what, pr.number, ', '.join(s[:8] for s in shas)), pr)

    @api.model
    def do_rapid_pushes(self, branch=None, count=2, late_kind='flaky', repo=None, author=None):
        """S4: ``count`` pushes within the process delay (each one fetched before the next
        lands, so the batch log shows "during throttle phase"), then one more push once that
        batch is prepared (a follow-up of the leader loop): the earlier batch is skipped.
        The late push carries ``late_kind`` (flaky: a post-install test that fails once), so
        the PR ends red for S5 (reuse of the red result) and Rebuild of the red child."""
        scen = self._scen()
        pr = self._pr(branch, repo)
        shas = []
        for _i in range(count):
            shas.append(scen.push(pr.head_branch, kind='feature', repo=pr.repo_id, author=author or pr.author))
            self._wait_fetched(pr, shas[-1])
        batch = self._rb_branch(pr).bundle_id.last_batch
        self._icp().set_param('psx_sim.push_after_batch', json.dumps({
            'pr': pr.id, 'batch': batch.id, 'kind': late_kind, 'author': author or pr.author}))
        return self._result(Markup('%s commits pushed on PR #%s (%s); one more (%s) lands once batch %s is prepared.') % (
            count, pr.number, ', '.join(s[:8] for s in shas), late_kind, batch.id), pr)

    @api.model
    def _wait_fetched(self, pr, sha, timeout=8):
        """Commit (webhooks leave after commit) and wait until runbot fetched ``sha``."""
        self.env.cr.commit()
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.5)
            self.env.cr.rollback()
            self.env.invalidate_all()
            if self._rb_branch(pr).head_name == sha:
                return True
        return False

    @api.model
    def do_push_no_pr(self, branch, kind='feature', repo=None, author=None):
        scen = self._scen()
        repo = self._repo(repo)
        branch = scen._free_branch(repo, branch)
        sha = scen.push(branch, kind=kind, repo=repo, author=author)
        return self._result(Markup('Pushed %s on <code>%s</code>, no PR: runbot is not told.') % (sha[:10], branch))

    @api.model
    def do_ready(self, branch=None, repo=None):
        if branch:
            pr = self._pr(branch, repo)
        else:
            pr = self._focus()
            if not pr or not pr.draft or pr.state != 'open':
                pr = self.env['psx.sim.gh.pr'].search([('state', '=', 'open'), ('draft', '=', True)], limit=1)
        if not pr or not pr.draft:
            raise UserError('No open draft pull request.')
        pr.action_ready_for_review()
        return self._result(Markup('PR #%s marked ready for review.') % pr.number, pr)

    @api.model
    def do_merge(self, branch=None, repo=None):
        try:
            pr = self._pr(branch, repo)
        except UserError:
            merged = branch and self._repo(repo).pr_ids.filtered(lambda p: p.head_branch == branch and p.merged)
            if not merged:
                raise
            # Run again: that PR is merged already. Open one from <branch>-N, let runbot fetch it
            # (its "opened" event fetches 19.0 too), then merge it: the merge itself is not fetched.
            self.do_open_pr(branch, repo=repo, author=merged[:1].author)
            pr = self._focus()
            self._wait_fetched(pr, pr.head_sha, timeout=60)
        pr.action_merge()
        return self._result(Markup('PR #%s merged into <code>%s</code>.') % (pr.number, pr.base_branch), pr)

    @api.model
    def do_push_webhook(self, on=True, repo=None):
        repo = self._repo(repo)
        repo.hook_events = 'pull_request_push' if on else 'pull_request'
        return self._result(Markup('%s now sends: %s.') % (repo.full_name, dict(repo._fields['hook_events'].selection)[repo.hook_events]))

    @api.model
    def do_internal_merge(self):
        scen = self._scen()
        internal = scen._sim_repo('psae-internal')
        branch = scen._free_branch(internal, '19.0-shared-partner-fix')
        scen.push(branch, kind='feature', repo=internal, author='sara-ps')
        pr = internal._open_pr(branch, title='[IMP] psae_base: shared partner fix', author='sara-ps')
        # let the "opened" event's fetch happen first: the merge itself must not be fetched
        self._wait_fetched(pr, pr.head_sha, timeout=60)
        pr.action_merge()
        return self._result(Markup('psae-internal PR #%s opened and merged: 19.0 is now %s on GitHub.') % (pr.number, internal._sha('19.0')[:10]))

    @api.model
    def do_request_fetch(self, project=None, then_force_base=False):
        """The exported "Request fetch" server action (bundle Action menu, backend). With
        ``project``: on that project's 19.0 bundle only, as a developer runs it (it creates
        hook times for the repos of the selected bundle's branches). Without: on the 19.0
        bundles of the client and of psae-internal together."""
        names = [project] if project else [self._client().name, 'psae-internal']
        bundles = self.env['runbot.bundle'].search([('name', '=', '19.0'), ('project_id.name', 'in', names)])
        if not bundles:
            raise UserError(f'No 19.0 bundle for {", ".join(names)}.')
        action = self.env['ir.actions.server'].search([('name', '=', 'Request fetch')], limit=1)
        if action:
            action.with_context(active_model='runbot.bundle', active_id=bundles[:1].id, active_ids=bundles.ids).run()
        else:
            bundles.branch_ids.remote_id.repo_id._set_hook_time(time.time())
        repos = bundles.branch_ids.remote_id.repo_id
        message = f'Request fetch run on the 19.0 bundle of {", ".join(bundles.project_id.mapped("name"))}: runbot fetches {", ".join(repos.mapped("name"))}.'
        if then_force_base:
            self._icp().set_param('psx_sim.force_base_after_fetch', str(time.time()))
            message += ' A new batch on the client 19.0 starts once the fetch is done.'
        return self._result(message)

    @api.model
    def do_force_bundle(self, branch=None, repo=None, auto_rebase=False, use_base_commits=False):
        """The bundle Actions menu of a dev bundle, as frontend.py::Runbot.force_bundle does it:
        "Start a new batch", "... with simulated autorebase", "... without the branch commits".
        The batch is prepared and processed at once (no process delay), as by the route."""
        pr = self._pr(branch, repo)
        bundle = self._rb_branch(pr).bundle_id
        if not bundle:
            raise UserError('runbot has no bundle for this PR yet.')
        batch = bundle._force() or bundle.last_batch
        batch._log('Batch forced by %s', self.env.user.name)
        batch._prepare(auto_rebase=auto_rebase, use_base_commits=use_base_commits)
        batch._process()
        what = 'with simulated autorebase' if auto_rebase else 'without the branch commits' if use_base_commits else 'new batch'
        return self._result(Markup('Bundle <code>%s</code>: %s, <a href="/runbot/batch/%s" target="_blank">batch %s</a>.') % (bundle.name, what, batch.id, batch.id), pr)

    @api.model
    def do_autorebase(self, branch=None, repo=None):
        """Tools only (config experiments, no storyboard step): "Start a batch with simulated
        autorebase" on the bundle of ``branch``, or of the PR in focus."""
        return self.do_force_bundle(branch, repo, auto_rebase=True)

    @api.model
    def do_rebase_push(self, branch=None, repo=None):
        """What a developer does to move the base of a PR (Part 3, S18): ``git rebase`` of the
        branch on the current head of its base branch on GitHub, force pushed; the open PR gets
        ``pull_request`` "synchronize", so runbot fetches it and a new batch opens.

        Same code path as the build-reuse checks (scenario.py::PsxSimScenario.rewrite, mode
        rebase): onto an unchanged 19.0 the trees are the same and the builds are matched; onto
        a newer 19.0 they are new trees and new builds. The rebased commits keep their message and
        author; the committer is the PR's author."""
        pr = self._pr(branch, repo)
        before = pr.head_sha
        after = self._scen().rewrite(pr.head_branch, 'rebase', repo=pr.repo_id, base=pr.base_branch, author=pr.author)
        base_sha = pr.repo_id._sha(pr.base_branch)
        if after == before:
            message = Markup('<code>%s</code> already starts from the head of <code>%s</code> (%s): nothing to push.') % (
                pr.head_branch, pr.base_branch, base_sha[:10])
        else:
            message = Markup('<code>%s</code> rebased on <code>%s</code> %s and pushed (%s); PR #%s gets "synchronize".') % (
                pr.head_branch, pr.base_branch, base_sha[:10], after[:10], pr.number)
        return self._result(message, pr)

    @api.model
    def do_ignore_test(self, branch=None, tag=None, scope='bundle', off=False, repo=None):
        """S31: exclude one known standard test with PS-Default's ignored_tests variable.

        ``bundle``: a custom trigger line on the PR's bundle for the project's ci/psxrunbot
        trigger, as added in the bundle form ("Trigger customisation", start mode Auto); the
        trigger's own dynamic_vars are copied in, because the line replaces them (shallow
        merge, batch.py::Batch._prepare). Then a new batch: "ci/psxrunbot (custom)".
        ``project``: the same variable in the Config data of the project's trigger; new
        batches on the client 19.0 and on the PR's bundle: plain ci/psxrunbot.
        ``off``: delete the line, or take the tag out of the trigger's Config data."""
        tag = tag or storyboard.STANDARD_TEST_TAG
        client = self._client()
        trigger = self.env['runbot.trigger'].search([('project_id.name', '=', client.name), ('ci_context', '=', 'ci/psxrunbot')], limit=1)
        if not trigger:
            raise UserError(f'No ci/psxrunbot trigger on {client.name}.')
        own = dict((trigger.config_data or {}).get('dynamic_vars') or {})

        def with_tag(dynamic_vars, add):
            tags = [t for t in (dynamic_vars.get('ignored_tests') or '').split(',') if t and t != tag]
            if add:
                tags.append(tag)
            values = dict(dynamic_vars)
            if tags:
                values['ignored_tests'] = ','.join(tags)
            else:
                values.pop('ignored_tests', None)
            return values

        if scope == 'project':
            data = dict(trigger.config_data or {})
            dynamic_vars = with_tag(own, not off)
            if dynamic_vars:
                data['dynamic_vars'] = dynamic_vars
            else:
                data.pop('dynamic_vars', None)
            trigger.config_data = data
            if off:
                return self._result(Markup('ignored_tests: <code>%s</code> removed from the Config data of %s.') % (tag, trigger.name))
            self.do_force_base(client.name)
            pr = self._pr(branch, repo) if branch else None
            bundle = self._rb_branch(pr).bundle_id if pr else self.env['runbot.bundle']
            if bundle:
                batch = bundle._force()
                if batch:
                    batch._log('Batch forced by %s', self.env.user.name)
            return self._result(Markup('ignored_tests <code>%s</code> set in the Config data of %s; new batches on %s 19.0%s.') % (
                tag, trigger.name, client.name, Markup(' and <code>%s</code>') % bundle.name if bundle else ''), pr)
        if scope != 'bundle':
            raise UserError(f'Unknown scope {scope}: use bundle or project.')
        pr = self._pr(branch, repo)
        bundle = self._rb_branch(pr).bundle_id
        if not bundle:
            raise UserError('runbot has no bundle for this PR yet.')
        line = bundle.trigger_custom_ids.filtered(lambda c: c.trigger_id == trigger)
        if off:
            if not line:
                raise UserError(f'No custom line for {trigger.name} on {bundle.name}.')
            line.unlink()
            batch = bundle._force()
            if batch:
                batch._log('Batch forced by %s', self.env.user.name)
            return self._result(Markup('Custom line deleted from bundle <code>%s</code>; new batch started.') % bundle.name, pr)
        config_data = {'dynamic_vars': with_tag(own, True)}
        if line:
            line.config_data = config_data
        else:
            self.env['runbot.bundle.trigger.custom'].create({'bundle_id': bundle.id, 'trigger_id': trigger.id, 'config_data': config_data})
        batch = bundle._force()
        if batch:
            batch._log('Batch forced by %s', self.env.user.name)
        return self._result(Markup('Custom line on <code>%s</code> for %s: <code>%s</code>; new batch started.') % (
            bundle.name, trigger.name, json.dumps(config_data)), pr)

    @api.model
    def do_force_base(self, project=None):
        bundle = self._base_bundle(project)
        if not bundle:
            raise UserError('No 19.0 bundle for this project.')
        batch = bundle._force()
        if batch:
            batch._log('Batch forced by %s', self.env.user.name)
        return self._result(Markup('New batch on <a href="/runbot/bundle/%s" target="_blank">%s 19.0</a>.') % (bundle.id, bundle.project_id.name))

    @api.model
    def _force_dev_after_base(self, project, pr):
        """Once the next 19.0 batch of ``project`` is ready, start a new batch on the PR's bundle
        (what a developer does after "Start a new batch" on the 19.0 bundle)."""
        bundle = self._rb_branch(pr).bundle_id if pr else self.env['runbot.bundle']
        if bundle:
            self._icp().set_param('psx_sim.force_after_base', json.dumps(
                {'project': project, 'bundle': bundle.id, 'base_batch': self._base_bundle(project).last_batch.id}))

    @api.model
    def do_add_internal(self, project='psae-saltmarsh', branch=None, repo=None):
        """S21 fix: psae-internal added by hand to ci/psxrunbot and ci/coverage of the project
        (Runbot > Settings > Triggers), "Start a new batch" on its 19.0 bundle, then on the PR's
        bundle once that base batch is ready."""
        self._scen().add_dependency(project, ci_context=['ci/psxrunbot', 'ci/coverage'])
        pr = self._pr(branch, repo or project) if branch else None
        self._force_dev_after_base(project, pr)
        self.do_force_base(project)
        return self._result(Markup('psae-internal added to ci/psxrunbot and ci/coverage of %s; new batch on its 19.0 bundle%s.') % (
            project, Markup(', then on <code>%s</code>') % pr.head_branch if pr else ''), pr)

    @api.model
    def do_dependency_moved(self, branch=None, repo=None):
        """S19, first half: a psae-internal PR is merged (not fetched: pull_request webhook only),
        then "Start a new batch" on the client 19.0 bundle: it still pins the old psae-internal commit."""
        result = self.do_internal_merge()
        self.do_force_base()
        if branch:
            self._set_focus(self._pr(branch, repo))
        result['message'] += ' New batch on the client 19.0: it still pins the old psae-internal commit.'
        return result

    @api.model
    def do_fetch_dependency(self, project='psae-internal', branch=None, repo=None):
        """S19, second half: Request fetch on the 19.0 bundle of psae-internal, a new batch on the
        client 19.0 bundle once fetched, then a new batch on the PR's bundle once that one is ready."""
        pr = self._pr(branch, repo) if branch else None
        self._force_dev_after_base(self._client().name, pr)
        result = self.do_request_fetch(project=project, then_force_base=True)
        if pr:
            result['message'] += f' Then a new batch on {pr.head_branch}.'
        return result

    @api.model
    def do_missing_webhook(self, repo='psae-palmgate', branch='19.0-showroom-orders', author='yusuf-ps'):
        """S32: a PR on an old repo whose GitHub webhook is missing: nothing is delivered."""
        sim_repo = self._repo(repo)
        if sim_repo.hook_events != 'none':
            raise UserError(f'{sim_repo.full_name} has a webhook: go to the start of part 7.')
        return self.do_open_pr(branch, repo=repo, author=author)

    @api.model
    def do_restore_webhook(self, repo='psae-palmgate', branch='19.0-showroom-orders'):
        """S32 fix: the setup tool re-run (it recreates the webhook), then a push on the PR so an event is sent."""
        scen = self._scen()
        scen.setup_tool(repo)
        pr = self._pr(branch, repo)
        scen.push(pr.head_branch, kind='feature', repo=pr.repo_id, author=pr.author)
        return self._result(Markup('Setup tool re-run on %s (webhook back); a commit pushed on PR #%s sends "synchronize".') % (pr.repo_id.name, pr.number), pr)

    @api.model
    def do_whatif_repo_modules(self, repo='odoo', modules='*'):
        res = self.env['psx.sim.config'].whatif_repo_modules(repo, modules)
        rows = Markup('').join(Markup('<li>%s: %s modules selected, %s with the change%s</li>') % (
            p['project'], p['before'], p['after'], Markup(' (+ %s)') % ', '.join(p['added'][:8]) if p['added'] else '') for p in res['projects'])
        return self._result(Markup('What if "Modules to install" of the %s repo were <code>%s</code> (now <code>%s</code>), rolled back:<ul>%s</ul>') % (
            repo, modules, res['before'] or 'empty', rows))

    @api.model
    def _run_rd_cron(self):
        cron = self.env['ir.cron'].search([('name', '=', 'Update RD repos (hook repos)')], limit=1)
        if cron:
            cron.ir_actions_server_id.run()
        else:
            self.env['runbot.repo'].search([('name', 'in', ('odoo', 'enterprise'))])._set_hook_time(time.time())

    @api.model
    def _odoo_is_broken(self):
        """True when the head of odoo/odoo 19.0 is the breaking commit of do_odoo_breaks."""
        log = self._scen()._sim_repo('odoo/odoo')._log('refs/heads/19.0', limit=1)
        return bool(log) and 'apply route discount on confirmation' in log[0]['subject']

    @api.model
    def do_odoo_breaks(self):
        scen = self._scen()
        if self._odoo_is_broken():
            raise UserError('odoo/odoo 19.0 already carries the failing test: use "odoo/odoo reverts" first.')
        sha = scen.push('19.0', kind='test_fail', repo=scen._sim_repo('odoo/odoo'))
        self._run_rd_cron()
        return self._result(Markup('odoo/odoo 19.0 is now %s (a failing test); "Update RD repos" cron run.') % sha[:10])

    @api.model
    def do_odoo_fix(self, branch=None):
        scen = self._scen()
        if not self._odoo_is_broken():
            raise UserError('odoo/odoo 19.0 is not broken right now: nothing to revert.')
        sha = scen.revert_last('19.0', repo=scen._sim_repo('odoo/odoo'))
        self._run_rd_cron()
        self._icp().set_param('psx_sim.force_base_after_fetch', str(time.time()))
        return self._result(Markup('odoo/odoo 19.0 is now %s (revert); cron run. A new batch on the client 19.0 starts once it is fetched.') % sha[:10])

    @api.model
    def do_parse_logs(self, branch=None):
        builds = self.env['runbot.build'].search([('local_result', 'in', ('ko', 'killed', 'warn')), ('build_error_link_ids', '=', False)])
        builds._parse_logs()
        return self._result(Markup('"Parse build logs" run on %s build(s). <a href="/runbot/errors" target="_blank">Build errors</a>') % len(builds))

    @api.model
    def do_skip_clock(self):
        moved = self._scen().skip_clock()
        if not moved:
            raise UserError('No build is running a step right now: wait for the post-install child to start.')
        return self._result(f'Clock moved forward for {len(moved)} running build(s).')

    @api.model
    def do_naming_rule(self, branch=None, off=False):
        scen = self._scen()
        client = self._client()
        if off:
            scen.set_branch_naming_rule(client, regex=False)
            return self._result('Naming rule removed.')
        rb_repo = scen.set_branch_naming_rule(client)
        pr = None
        if branch:
            branch = scen._free_branch(client, branch)
            pr = scen.open_pr(branch, kind='feature', repo=client, author='omar-dw')
        return self._result(Markup('Forbidden regex set on %s: <code>%s</code>.%s') % (
            rb_repo.name, rb_repo.forbidden_regex, Markup(' PR #%s opened from <code>%s</code>.') % (pr.number, branch) if pr else ''), pr)

    @api.model
    def do_new_repo(self, short, title, with_module=True):
        scen = self._scen()
        name = f'psae-{short}'
        if self.env['psx.sim.gh.repo'].search([('name', '=', name)]):
            raise UserError(f'{name} already exists: reset to run this step again.')
        repo = self.env['psx.sim.seed'].create_client_repo(short, title, with_module=with_module)
        project = scen.setup_tool(repo)
        return self._result(Markup('Setup tool run for <b>%s</b>: project, repo, remote, triggers; 19.0 ref created; empty POST sent. '
                                   '<a href="/runbot/%s" target="_blank">runbot project</a>') % (repo.full_name, project.id))

    @api.model
    def do_setup_tool(self, repo):
        project = self._scen().setup_tool(repo)
        return self._result(Markup('Setup tool re-run for %s.') % project.name)

    @api.model
    def do_dependency(self, project, add=True):
        scen = self._scen()
        if add:
            scen.add_dependency(project)
            message = Markup('psae-internal added to ci/psxrunbot of %s (hand edit).') % project
        else:
            scen.setup_tool(project, notify=False)
            message = Markup('Setup tool re-run on %s: dependencies are odoo and enterprise again.') % project
        self.do_force_base(project)
        return self._result(message + ' New base batch started.')

    @api.model
    def do_test_modules(self, branch=None, mode='custom', modules=None):
        pr = self._pr(branch)
        bundle = self._rb_branch(pr).bundle_id
        if not bundle:
            raise UserError('runbot has no bundle for this PR yet.')
        scen = self._scen()
        scen.set_test_modules(bundle, mode='clear')
        if mode != 'clear':
            scen.set_test_modules(bundle, mode=mode, modules=modules)
        batch = bundle._force()
        if batch:
            batch._log('Batch forced by %s', self.env.user.name)
        what = {'custom': 'custom trigger line with config data', 'modules': f'bundle "Modules to install" = {modules}', 'clear': 'customisation removed'}[mode]
        return self._result(Markup('Bundle <code>%s</code>: %s; new batch started.') % (bundle.name, what), pr)

    @api.model
    def do_pause_builder(self, on=True):
        sim = self.env['psx.sim']
        held = sim._held()
        sim._set_held(held | {'builds'} if on else held - {'builds'})
        return self._result('Builder paused: new builds stay pending.' if on else 'Builder resumed.')

    @api.model
    def do_pending_demo(self, branch):
        self.do_pause_builder(True)
        return self.do_open_pr(branch, kind='feature', author='lina-dw')

    @api.model
    def do_decommission_demo(self, repo, branch):
        """Step 1 of 2: open a PR with the builder held. The console (or
        ``decommission_when_building``) decommissions once builds exist."""
        if self._scen()._runbot_repo(self._scen()._sim_repo(repo).name).mode == 'disabled':
            raise UserError('This repository is already decommissioned: run "Undo: run the setup tool again" first.')
        self.do_pause_builder(True)
        result = self.do_open_pr(branch, kind='feature', repo=repo, author='yusuf-ps')
        self._icp().set_param('psx_sim.decommission_pending', self._scen()._sim_repo(repo).name)
        result['message'] += ' The repo is decommissioned once its builds exist and their pending checks are on GitHub (builder held).'
        return result

    @api.model
    def do_decommission(self, repo):
        project = self._scen().decommission(repo)
        return self._result(Markup('%s decommissioned (repo disabled, remote flags and token cleared, triggers archived, builds killed, project hidden).') % project.name)

    @api.model
    def do_transfer_demo(self, repo, new_owner, branch=None):
        scen = self._scen()
        sim_repo = scen.transfer(repo, new_owner)
        message = Markup('Repository transferred: it is now <b>%s</b>.') % sim_repo.full_name
        pr = sim_repo.pr_ids.filtered(lambda p: p.state == 'open' and (not branch or p.head_branch == branch))[:1]
        if pr:
            scen.push(pr.head_branch, kind='feature', repo=sim_repo, author=pr.author)
            message += Markup(' A commit was pushed on PR #%s: look at the webhook delivery.') % pr.number
        return self._result(message, pr or None)

    # deferred follow-ups (run from the polled state, real engine in between) ----------------------
    @api.model
    def _run_pending_followups(self):
        """Things a step asked to happen "once the engine got there". Each one
        is an ordinary user action (force a batch, decommission) done at the
        right moment. Called from the leader loop only (runbot_patches.py), so there
        is a single writer."""
        icp = self._icp()
        sim = self.env['psx.sim']
        held = sim._held()
        changed = False
        # webhooks left queued (restored snapshot, delivery that never ran): GitHub retries too
        if 'webhook' not in held:
            limit = fields.Datetime.now() - datetime.timedelta(seconds=5)
            stale = self.env['psx.sim.gh.event'].search([('state', '=', 'queued'), ('create_date', '<', limit)])
            if stale:
                stale._deliver()
                changed = True
        since = self._p('psx_sim.force_base_after_fetch')
        if since:
            repos = self.env['runbot.repo'].search([('mode', '!=', 'disabled')])
            pending = repos.filtered(lambda r: r.hook_time and (not r.last_processed_hook_time or r.hook_time > r.last_processed_hook_time))
            if not pending and 'fetch' not in held:
                icp.set_param('psx_sim.force_base_after_fetch', '')
                self.do_force_base()
                changed = True
        after_base = self._p('psx_sim.force_after_base')
        if after_base:
            spec = json.loads(after_base)
            base = self._base_bundle(spec['project'])
            bundle = self.env['runbot.bundle'].browse(spec['bundle']).exists()
            if not bundle or not base:
                icp.set_param('psx_sim.force_after_base', '')
            elif base.last_batch.id != spec['base_batch'] and base.last_batch.state in ('ready', 'done') \
                    and not self._p('psx_sim.force_base_after_fetch'):
                icp.set_param('psx_sim.force_after_base', '')
                batch = bundle._force()
                if batch:
                    batch._log('Batch forced by %s', self.env.user.name)
                changed = True
        late = self._p('psx_sim.push_after_batch')
        if late:
            spec = json.loads(late)
            batch = self.env['runbot.batch'].browse(spec['batch']).exists()
            pr = self.env['psx.sim.gh.pr'].browse(spec['pr']).exists()
            if not batch or not pr or pr.state != 'open':
                icp.set_param('psx_sim.push_after_batch', '')
            elif batch.state != 'preparing':
                icp.set_param('psx_sim.push_after_batch', '')
                self._scen().push(pr.head_branch, kind=spec['kind'], repo=pr.repo_id, author=spec.get('author'))
                changed = True
        name = self._p('psx_sim.decommission_pending')
        if name:
            rb_repo = self._scen()._runbot_repo(name)
            builds = self.env['runbot.build'].search([('params_id.project_id.name', '=', name), ('global_state', 'in', ('pending', 'waiting', 'testing'))])
            unsent = self.env['runbot.commit.status'].search_count([('build_id', 'in', builds.ids), ('to_process', '=', True)])
            done = False
            if rb_repo.mode == 'disabled':
                done = True  # already decommissioned by hand: nothing left to do
            elif builds and not unsent:
                # the pending statuses are on GitHub: the point of the demo is that they stay pending
                self._scen().decommission(name)
                done = True
            if done:
                icp.set_param('psx_sim.decommission_pending', '')
                if not self.step_mode():
                    sim._set_held(sim._held() - {'builds'})
                changed = True
        return changed

    # timeline ------------------------------------------------------------------------------------
    @api.model
    def timeline(self):
        """Where the PR in focus is, stage by stage, from the real records."""
        sim = self.env['psx.sim']
        held = sim._held()
        pr = self._focus()
        stages = [{'key': k, 'label': STAGE_LABELS[k], 'state': 'waiting', 'detail': '', 'rows': [], 'held': k in held} for k in STAGES]
        by_key = {s['key']: s for s in stages}
        result = {'pr': None, 'stages': stages, 'checks': [], 'held': sorted(held), 'step_mode': self.step_mode(), 'overall': 'none'}
        if not pr:
            return result
        now = fields.Datetime.now()
        result['pr'] = {
            'repo': pr.repo_id.full_name, 'number': pr.number, 'title': pr.title, 'url': pr.url, 'head': pr.head_branch, 'base': pr.base_branch,
            'sha': (pr.head_sha or '')[:10], 'state': 'merged' if pr.merged else ('draft' if pr.draft and pr.state == 'open' else pr.state),
            'author': pr.author,
        }
        # 1. webhook
        events = self.env['psx.sim.gh.event'].search([('pr_id', '=', pr.id)], limit=6)
        st = by_key['webhook']
        st['rows'] = [{'text': e.summary, 'badge': e.state, 'extra': f'HTTP {e.response_code}' if e.response_code else ''} for e in events]
        last = events[:1]
        if last:
            if last.state == 'queued':
                st['state'] = 'held' if 'webhook' in held else 'active'
                st['detail'] = 'GitHub has the event; not delivered yet'
            elif last.state == 'delivered':
                st['state'] = 'done'
                st['detail'] = f'pull_request {last.action} delivered, HTTP {last.response_code}'
            elif last.state == 'failed':
                st['state'] = 'failed'
                st['detail'] = f'delivery failed, HTTP {last.response_code or "-"}: {(last.response_body or "")[:80]}'
            else:
                st['state'] = 'done'
                st['detail'] = 'not sent: the repository does not subscribe to this event'
        # 2. fetch
        st = by_key['fetch']
        branch = self._rb_branch(pr)
        rb_repo = pr.repo_id.remote_id.repo_id
        fetched = bool(branch and branch.head_name == pr.head_sha)
        if rb_repo:
            hook = rb_repo.hook_time
            waiting = bool(hook and (not rb_repo.last_processed_hook_time or hook > rb_repo.last_processed_hook_time))
            st['rows'].append({'text': f'repo {rb_repo.name}: mode {rb_repo.mode}, ' + ('hook time recorded, fetch due' if waiting else 'no fetch due'), 'badge': '', 'extra': ''})
        else:
            waiting = False
            st['rows'].append({'text': f'no runbot remote is named {pr.repo_id.ssh_url}', 'badge': 'failed', 'extra': ''})
        if branch:
            st['rows'].append({'text': f'runbot branch {branch.dname or branch.name}: head {(branch.head_name or "")[:10]}, '
                                       f'{"alive" if branch.alive else "closed"}{", draft" if branch.draft else ""}', 'badge': '', 'extra': ''})
        if fetched:
            st['state'] = 'done'
            st['detail'] = f'runbot has refs/pull/{pr.number} at {pr.head_sha[:10]}'
        elif waiting:
            st['state'] = 'held' if 'fetch' in held else 'active'
            st['detail'] = 'hook time recorded; the leader fetches on its next turn'
        elif by_key['webhook']['state'] == 'done':
            st['detail'] = 'no hook time recorded for this event: no fetch' if last and last.action not in ('opened', 'synchronize', 'reopened') else 'waiting for the leader'
        # 3. batch
        st = by_key['batch']
        bundle = branch.bundle_id
        batch = self.env['runbot.batch']
        if bundle:
            batch = self.env['runbot.batch'].search([('bundle_id', '=', bundle.id), ('commit_link_ids.commit_id.name', '=', pr.head_sha)], order='id desc', limit=1)
            result['bundle'] = {'id': bundle.id, 'name': bundle.name, 'base': bundle.base_id.name, 'dummy': bundle == bundle.project_id.dummy_bundle_id}
            if result['bundle']['dummy']:
                st['detail'] = 'PR is in the Dummy bundle: no batch'
        if batch and fetched:
            result['batch'] = {'id': batch.id, 'state': batch.state}
            st['rows'] = [{'text': log.message, 'badge': log.level if log.level != 'INFO' else '', 'extra': ''} for log in batch.log_ids.sorted('id')][-6:]
            if batch.state == 'preparing':
                delay = bundle.project_id.process_delay
                left = max(0, int(delay - (now - batch.last_update).total_seconds()))
                st['state'] = 'held' if 'batch' in held else 'active'
                st['detail'] = f'batch {batch.id} preparing: grouping pushes, {left} s left of {delay} s' if left else f'batch {batch.id} preparing: process delay elapsed'
            else:
                st['state'] = 'done'
                st['detail'] = f'batch {batch.id} {batch.state}: {len(batch.slot_ids)} slot(s)'
        # 4. builds
        st = by_key['builds']
        builds = self.env['runbot.build']
        if batch and batch.state != 'preparing' and fetched:
            for slot in batch.slot_ids.sorted(lambda s: s.trigger_id.sequence or s.trigger_id.id):
                build = slot.build_id
                builds |= build
                if build:
                    children = self.env['runbot.build'].search_count([('id', 'child_of', build.id)]) - 1
                    state = build.global_result if build.global_state in ('done', 'running') else build.global_state
                    text = f'{slot.trigger_id.name}: {build.params_id.config_id.name}, build {build.id} ({slot.link_type})' + (f', {children} child build(s)' if children else '')
                else:
                    state = 'skipped' if slot.skipped else ('manual' if slot.trigger_id.manual else 'no build')
                    text = f'{slot.trigger_id.name}: {slot.params_id.config_id.name}, no build'
                st['rows'].append({'text': text, 'badge': state or '', 'extra': f'/runbot/build/{build.id}' if build else ''})
            running = builds.filtered(lambda b: b.global_state not in ('done', 'running'))
            if not batch.slot_ids:
                st['state'] = 'done'
                st['detail'] = 'no slot: no active trigger for this bundle'
            elif running:
                paused = 'builds' in held
                st['state'] = 'held' if paused else 'active'
                st['detail'] = f'{len(builds) - len(running)}/{len(builds)} build(s) finished' + (' (builder paused: pending)' if paused else '')
            else:
                st['state'] = 'done'
                st['detail'] = f'{len(builds)} build(s) finished' if builds else 'no build'
        # 5. checks
        st = by_key['checks']
        statuses = self.env['runbot.commit.status'].search([('commit_id.name', '=', pr.head_sha), ('commit_id.repo_id', '=', rb_repo.id)]) if rb_repo and pr.head_sha else self.env['runbot.commit.status']
        unsent = statuses.filtered('to_process')
        github = {s.context: s for s in pr.status_ids}
        latest = {}
        for status in statuses.sorted('id', reverse=True):
            latest.setdefault(status.context, status)
        contexts = sorted(set(latest) | set(github))
        for context in contexts:
            gh = github.get(context)
            rb = latest.get(context)
            result['checks'].append({
                'context': context,
                'github': gh.state if gh else None,
                'description': (gh.description if gh else (rb.description if rb else '')) or '',
                'url': (gh.target_url if gh else '') or '',
                'runbot': rb.state if rb else None,
                'unsent': bool(rb and rb.to_process),
            })
        if unsent:
            st['state'] = 'held' if 'checks' in held else 'active'
            delay = int(sim._param('psx_sim.status_delay') or 120)
            st['detail'] = f'{len(unsent)} status(es) created by runbot, not sent yet (sent once the build is {delay} s old)'
        elif github:
            states = [s.state for s in github.values()]
            if any(s == 'pending' for s in states):
                st['state'] = 'active'
                st['detail'] = 'pending on GitHub: waiting for the builds'
            else:
                st['state'] = 'done'
                st['detail'] = 'all green' if all(s == 'success' for s in states) else 'some checks failed'
        elif statuses:
            st['detail'] = 'statuses exist in runbot but were never sent (no build, or Send status off)'
        states = [c['github'] for c in result['checks'] if c['github']]
        result['overall'] = 'none' if not states else 'failure' if any(s in ('error', 'failure') for s in states) else 'pending' if 'pending' in states else 'success'
        return result

    # step mode ----------------------------------------------------------------------------------------
    @api.model
    def step_mode(self):
        return self._p('psx_sim.step_mode') == '1'

    @api.model
    def set_step_mode(self, on):
        self._icp().set_param('psx_sim.step_mode', '1' if on else '')
        self._icp().set_param('psx_sim.released', '')
        self.env['psx.sim']._set_held(STAGES if on else ())
        return on

    @api.model
    def toggle_hold(self, stage):
        sim = self.env['psx.sim']
        held = sim._held()
        if stage not in STAGES:
            raise ValueError(f'Unknown stage: {stage}')
        sim._set_held(held ^ {stage})
        return sorted(sim._held())

    @api.model
    def _waiting_stages(self):
        """Stages with work waiting anywhere in the engine (not only for the PR
        in focus): a base batch, another repository, a forced batch."""
        waiting = set()
        if self.env['psx.sim.gh.event'].search_count([('state', '=', 'queued')]):
            waiting.add('webhook')
        for repo in self.env['runbot.repo'].search([('mode', '!=', 'disabled')]):
            if repo.hook_time and (not repo.last_processed_hook_time or repo.hook_time > repo.last_processed_hook_time):
                waiting.add('fetch')
                break
        if self.env['runbot.batch'].search_count([('state', '=', 'preparing')]):
            waiting.add('batch')
        if self.env['runbot.commit.status'].search_count([('to_process', '=', True), ('build_id', '!=', False)]):
            waiting.add('checks')
        if self.env['runbot.build'].search_count([('global_state', 'in', ('pending', 'waiting', 'testing'))]):
            waiting.add('builds')
        return waiting

    @api.model
    def _released(self):
        return [s for s in self._p('psx_sim.released').split(',') if s in STAGES]

    @api.model
    def next_stage(self):
        """Release the next held stage that has work waiting (the PR in focus
        first, then anything else in the engine). In step mode the stage is
        held again once it has happened (see ``_rehold``). Returns the stage,
        ``'wait:<stage>'`` while the previous one is still happening, or ''."""
        self._rehold()
        sim = self.env['psx.sim']
        held = sim._held()
        if self.step_mode():
            still = [s for s in self._released() if s not in held]
            if still:
                return f'wait:{still[0]}'
        by_key = {s['key']: s for s in self.timeline()['stages']}
        waiting = self._waiting_stages()
        target = next((k for k in STAGE_ORDER if by_key[k]['state'] == 'held'), None)
        if not target:
            target = next((k for k in STAGE_ORDER if k in held and k in waiting), None)
        if not target:
            return ''
        sim._release(target)
        if self.step_mode():
            self._icp().set_param('psx_sim.released', ','.join(dict.fromkeys(self._released() + [target])))
        return target

    @api.model
    def _rehold(self):
        """Step mode: close again each stage released by "Next stage" once it
        has happened everywhere, so the next one waits for the trainer."""
        released = self._released()
        if not released or not self.step_mode():
            return False
        waiting = self._waiting_stages()
        settled = [s for s in released if s not in waiting]
        if settled:
            sim = self.env['psx.sim']
            sim._set_held(sim._held() | set(settled))
            self._icp().set_param('psx_sim.released', ','.join(s for s in released if s not in settled))
        return bool(settled)

    # speed, engine, users ---------------------------------------------------------------------------
    @api.model
    def set_speed(self, preset=None, step_seconds=None, process_delay=None, status_delay=None, slots=None):
        if preset:
            if preset not in SPEED_PRESETS:
                raise UserError(f'Unknown speed preset {preset}')
            step_seconds, process_delay, status_delay = SPEED_PRESETS[preset]
        icp = self._icp()
        if step_seconds is not None:
            icp.set_param('psx_sim.step_seconds', str(float(step_seconds)))
        if process_delay is not None:
            icp.set_param('psx_sim.process_delay', str(int(process_delay)))
            self.env['runbot.project'].with_context(active_test=False).search([]).write({'process_delay': int(process_delay)})
        if status_delay is not None:
            icp.set_param('psx_sim.status_delay', str(int(status_delay)))
        if slots is not None:
            self.env['runbot.host'].search([('is_builder', '=', True)]).write({'nb_worker': max(0, int(slots))})
        return self.speed()

    @api.model
    def speed(self):
        sim = self.env['psx.sim']
        builder = self.env['runbot.host'].search([('is_builder', '=', True)], limit=1)
        values = {
            'step_seconds': float(sim._param('psx_sim.step_seconds')),
            'process_delay': int(sim._param('psx_sim.process_delay')),
            'status_delay': int(sim._param('psx_sim.status_delay')),
            'slots': builder.nb_worker,
        }
        key = (values['step_seconds'], values['process_delay'], values['status_delay'])
        values['preset'] = next((name for name, v in SPEED_PRESETS.items() if v == key), 'custom')
        return values

    @api.model
    def engine(self):
        now = fields.Datetime.now()
        hosts = []
        for host in self.env['runbot.host'].search([]):
            age = (now - host.last_end_loop).total_seconds() if host.last_end_loop else None
            alive = age is not None and age < 60
            hosts.append({
                'name': host.name,
                'role': ', '.join(r for r, f in (('leader', host.is_leader), ('builder', host.is_builder)) if f) or '-',
                'state': 'paused' if host.paused else ('running' if alive else 'not running'),
                'age': None if age is None else int(age), 'slots': host.nb_worker,
            })
        Build = self.env['runbot.build']
        return {
            'hosts': hosts,
            'builds': {s: Build.search_count([('local_state', '=', s)]) for s in ('pending', 'testing', 'running')},
        }

    @api.model
    def open_prs(self, limit=20):
        out = []
        for pr in self.env['psx.sim.gh.pr'].search([('state', '=', 'open')], limit=limit):
            states = [s.state for s in pr.status_ids]
            overall = 'none' if not states else 'failure' if any(s in ('error', 'failure') for s in states) else 'pending' if 'pending' in states else 'success'
            out.append({'repo': pr.repo_id.full_name, 'number': pr.number, 'title': pr.title, 'head': pr.head_branch, 'base': pr.base_branch,
                        'draft': pr.draft, 'author': pr.author, 'url': pr.url, 'overall': overall,
                        'checks': ', '.join(f'{s.context}: {s.state}' for s in pr.status_ids.sorted('context'))})
        return out

    @api.model
    def pr_action(self, repo, number, action, kind='feature'):
        """Developer actions on any PR: focus, ready, draft, merge, close, reopen, push."""
        pr = self.env['psx.sim.gh.pr'].search([('repo_id.full_name', '=', repo), ('number', '=', int(number))], limit=1)
        if not pr:
            raise UserError(f'No pull request {repo}#{number}')
        actions = {'ready': 'action_ready_for_review', 'draft': 'action_convert_to_draft', 'merge': 'action_merge',
                   'close': 'action_close', 'reopen': 'action_reopen'}
        if action == 'push':
            sha = self._scen().push(pr.head_branch, kind=kind, repo=pr.repo_id, author=pr.author)
            message = Markup('Pushed %s (%s) on PR #%s.') % (sha[:10], kind, pr.number)
        elif action == 'focus':
            message = Markup('Showing PR #%s.') % pr.number
        elif action in actions:
            getattr(pr, actions[action])()
            message = Markup('PR #%s: %s.') % (pr.number, action)
        else:
            raise UserError(f'Unknown action {action}')
        return self._result(message, pr)

    @api.model
    def developer_push(self, repo, branch, kind='feature', base='19.0', open_pr=True, draft=False, title=None, author=None):
        """Free form: any change on any branch of any simulated repository."""
        for label, name in (('branch', branch), ('base branch', base)):
            if not name or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._/-]*', name) or '..' in name or name.endswith(('/', '.', '.lock')):
                raise UserError(f'"{name}" is not a valid {label} name: use letters, digits, ".", "_", "-" and "/", no spaces.')
        scen = self._scen()
        sim_repo = scen._sim_repo(repo)
        pr = sim_repo.pr_ids.filtered(lambda p: p.state == 'open' and p.head_branch == branch)[:1]
        if open_pr and not pr:
            pr = scen.open_pr(branch, kind=kind, title=title, draft=draft, repo=sim_repo, base=base, author=author)
            return self._result(Markup('Pushed %s on <code>%s</code> and opened PR #%s.') % (kind, branch, pr.number), pr)
        sha = scen.push(branch, kind=kind, repo=sim_repo, base=base, author=author)
        if pr:
            return self._result(Markup('Pushed %s on <code>%s</code>: PR #%s gets "synchronize".') % (sha[:10], branch, pr.number), pr)
        return self._result(Markup('Pushed %s on <code>%s</code> without PR: runbot is not told.') % (sha[:10], branch))

    @api.model
    def users(self):
        current = self.env.user.login
        out = [{'login': 'admin', 'name': 'Admin', 'level': 'ADMIN', 'current': current == 'admin'}]
        levels = {'dev': 'YOU', 'lead': 'ADVANCED'}
        for login, name, _group in DEMO_USERS:
            out.append({'login': login, 'name': name, 'level': levels.get(login, ''), 'current': current == login})
        return out

    @api.model
    def set_screenshot_mode(self, on):
        self._icp().set_param('psx_sim.screenshot_mode', '1' if on else '')
        return bool(on)

    @api.model
    def screenshot_mode(self):
        return self._p('psx_sim.screenshot_mode') == '1'

    # prepared states -----------------------------------------------------------------------------------
    @api.model
    def _snapshot_dir(self):
        return os.path.join(ADDON_REPO, 'var', 'snapshots', self.env.cr.dbname)

    @api.model
    def _snapshots(self):
        path = self._snapshot_dir()
        if not os.path.isdir(path):
            return []
        return sorted(f[:-7] for f in os.listdir(path) if f.endswith('.tar.gz'))

    @api.model
    def _psxsim(self, *args):
        script = os.path.join(ADDON_REPO, 'psxsim')
        log = open(self.env['psx.sim']._path('log', 'console-psxsim.log'), 'a')
        env = dict(os.environ, PSXSIM_DB=self.env.cr.dbname)
        subprocess.Popen([script, *args], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True, env=env, cwd=ADDON_REPO)

    @api.model
    def _snapshot_db_exists(self, name):
        self.env.cr.execute('SELECT 1 FROM pg_database WHERE datname = %s', [f'{self.env.cr.dbname}__snap_{name}'])
        return bool(self.env.cr.fetchone())

    @api.model
    def goto(self, name='seed'):
        """Restore a prepared state (part1..part7, seed, or a saved snapshot).
        The simulator restarts: the console reloads when it is back."""
        if name not in self._snapshots():
            hint = './psxsim prepare' if re.match(r'^part\d$', name) else f'./psxsim snapshot {name}'
            raise UserError(f'Prepared state "{name}" does not exist. Run {hint} first.')
        if not self._snapshot_db_exists(name):
            raise UserError(f'Prepared state "{name}" is incomplete (its database is missing). Run ./psxsim prepare again.')
        self._psxsim('reset', name)
        return {'restarting': True, 'name': name}

    @api.model
    def snapshot(self, name):
        name = re.sub(r'[^\w-]', '_', name or '')
        if not name:
            raise UserError('Give the snapshot a name.')
        if name == 'seed' or re.match(r'^part\d$', name):
            raise UserError(f'"{name}" is a prepared state: choose another name (or use ./psxsim snapshot {name} on purpose).')
        self._psxsim('snapshot', name)
        return {'restarting': True, 'name': name, 'saving': True}

    # everything the console shows, in one call -------------------------------------------------------------
    @api.model
    def state(self):
        # follow-ups and step mode re-holds are done by the leader loop (one writer, no conflicts)
        return {
            'timeline': self.timeline(),
            'engine': self.engine(),
            'open_prs': self.open_prs(),
            'speed': self.speed(),
            'users': self.users(),
            'screenshot_mode': self.screenshot_mode(),
            'snapshots': self._snapshots(),
        }

    # scripted use ----------------------------------------------------------------------------------------------
    @api.model
    def wait(self, timeout=600, poll=2, verbose=False):
        """Block (odoo shell, scripts) until the engine is idle: webhooks
        delivered, fetches done, no batch preparing, no build pending or
        running, statuses sent. Returns True when idle. Commits first."""
        self.env.cr.commit()
        deadline = time.time() + timeout
        idle_since = None
        while time.time() < deadline:
            self.env.cr.rollback()
            self.env.invalidate_all()
            busy = self._busy()
            if verbose and busy:
                print(f'  waiting: {busy}', flush=True)
            if not busy:
                idle_since = idle_since or time.time()
                if time.time() - idle_since >= 2 * poll:
                    return True
            else:
                idle_since = None
            time.sleep(poll)
        return False

    @api.model
    def _busy(self):
        held = self.env['psx.sim']._held()
        if self.env['psx.sim.gh.event'].search_count([('state', '=', 'queued')]) and 'webhook' not in held:
            return 'webhooks queued'
        if 'fetch' not in held:
            for repo in self.env['runbot.repo'].search([('mode', '!=', 'disabled')]):
                if repo.hook_time and (not repo.last_processed_hook_time or repo.hook_time > repo.last_processed_hook_time):
                    return f'fetch due on {repo.name}'
        if 'batch' not in held and self.env['runbot.batch'].search_count([('state', '=', 'preparing')]):
            return 'batch preparing'
        if self.env['runbot.batch'].search_count([('state', '=', 'ready')]) and 'builds' not in held:
            return 'batch building'
        if 'builds' not in held and self.env['runbot.build'].search_count([('global_state', 'in', ('pending', 'waiting', 'testing'))]):
            return 'builds running'
        if 'checks' not in held and self.env['runbot.commit.status'].search_count([('to_process', '=', True), ('build_id', '!=', False)]):
            return 'statuses to send'
        if self._p('psx_sim.force_base_after_fetch') or self._p('psx_sim.decommission_pending') or self._p('psx_sim.push_after_batch') or self._p('psx_sim.force_after_base'):
            return 'follow-up pending'
        return ''
