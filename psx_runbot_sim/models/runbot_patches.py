"""The few runbot methods the simulator overrides. Each one is listed in
REPORT.md (design summary) with the reason. Everything else is stock runbot.
"""
import datetime
import json
import logging
import os
import re

import markupsafe
import requests

from odoo import api, fields, models
from odoo.tools import file_open

_logger = logging.getLogger(__name__)


def _http_error(status, path, message='Not Found'):
    response = requests.Response()
    response.status_code = status
    response.url = f'https://api.github.com{path}'
    response._content = json.dumps({'message': message, 'documentation_url': 'https://docs.github.com/rest'}).encode()
    response.reason = message
    return requests.HTTPError(f'{status} Client Error: {message} for url: {response.url}', response=response)


class SimGithubApi(models.AbstractModel):
    _name = 'psx.sim.gh.api'
    _description = 'Simulated GitHub REST API'

    @api.model
    def _handle(self, path, payload=None):
        m = re.match(r'^/repos/([^/]+)/([^/]+)/(.*)$', path)
        if not m:
            raise _http_error(404, path)
        owner, name, rest = m.groups()
        repo = self.env['psx.sim.gh.repo'].search([('owner', '=', owner), ('name', '=', name)], limit=1)
        if not repo:
            raise _http_error(404, path)
        Pr = self.env['psx.sim.gh.pr']
        if (m := re.match(r'^pulls/(\d+)$', rest)) and payload is None:
            pr = Pr.search([('repo_id', '=', repo.id), ('number', '=', int(m.group(1)))])
            if not pr:
                raise _http_error(404, path)
            return pr._api_json()
        if re.match(r'^pulls(\?.*)?$', rest) and payload is None:
            return [pr._api_json() for pr in Pr.search([('repo_id', '=', repo.id)], order='write_date desc')]
        if (m := re.match(r'^statuses/([0-9a-f]{40})$', rest)) and payload is not None:
            status = self.env['psx.sim.gh.status'].create({
                'repo_id': repo.id,
                'sha': m.group(1),
                'context': payload.get('context') or 'default',
                'state': payload.get('state'),
                'description': payload.get('description'),
                'target_url': payload.get('target_url'),
            })
            return {'id': status.id, 'state': status.state, 'context': status.context, 'description': status.description, 'target_url': status.target_url}
        if (m := re.match(r'^issues/(\d+)/comments$', rest)) and payload is not None:
            pr = Pr.search([('repo_id', '=', repo.id), ('number', '=', int(m.group(1)))])
            if not pr:
                raise _http_error(404, path)
            comment = self.env['psx.sim.gh.comment'].create({'pr_id': pr.id, 'body': payload.get('body')})
            return {'id': comment.id, 'body': comment.body}
        if re.match(r'^pulls/(\d+)/requested_reviewers$', rest) and payload is not None:
            return {}
        raise _http_error(404, path)


class Remote(models.Model):
    _inherit = 'runbot.remote'

    def _github_generator(self, url, payload=None, ignore_errors=False, nb_tries=2, recursive=False, session=None):
        """SIM PATCH (edge): answer GitHub API calls from the simulated GitHub
        instead of https://api.<repo_domain>. Same contract as the original:
        first remote that answers wins, HTTPError raised unless ignore_errors."""
        for remote in self:
            if remote.owner and remote.repo_name and remote.repo_domain:
                path = url.replace(':owner', remote.owner).replace(':repo', remote.repo_name)
                try:
                    result = self.env['psx.sim.gh.api'].sudo()._handle(path, payload)
                except requests.HTTPError:
                    if ignore_errors:
                        _logger.exception('Ignored github error %s %r', path, payload)
                        continue
                    raise
                _logger.info('psx_runbot_sim: GitHub API %s %s', 'POST' if payload else 'GET', path)
                yield result
                return


class Repo(models.Model):
    _inherit = 'runbot.repo'

    def _update_batches(self, force=False, ignore=None):
        """SIM PATCH (middle, delay only): while the trainer holds the "fetch"
        stage the leader does not look at the repositories. Hook times stay
        recorded, so the first turn after the release fetches as usual. Batch
        processing in the same leader turn is not affected."""
        if 'fetch' in self.env['psx.sim']._held():
            return False
        return super()._update_batches(force=force, ignore=ignore)

    def _psx_sim_git_url_rewrite(self):
        """Rendered by the git_config template extension: redirect GitHub URLs
        to the simulated GitHub bare repositories."""
        base = 'file://' + self.env['psx.sim']._path('github') + '/'
        return markupsafe.Markup(
            f'\n[url "{base}"]\n\tinsteadOf = git@github.com:\n\tinsteadOf = https://github.com/\n'
        )


class CommitStatus(models.Model):
    _inherit = 'runbot.commit.status'

    def _send_to_process(self):
        """SIM PATCH (middle): the original waits until the build is 2 minutes
        old before sending its status (hard-coded). The delay is a setting here
        (psx_sim.status_delay, seconds)."""
        if 'checks' in self.env['psx.sim']._held():
            return  # trainer hold (delay only)
        delay = int(self.env['psx.sim']._param('psx_sim.status_delay') or 120)
        commits_status = self.search([
            ('to_process', '=', True),
            ('build_id.create_date', '<', datetime.datetime.now() - datetime.timedelta(seconds=delay)),
        ], order='create_date DESC, id DESC')
        if commits_status:
            _logger.info('Sending %s commit status', len(commits_status))
            commits_status._send()


class Runbot(models.AbstractModel):
    _inherit = 'runbot.runbot'

    def _reload_nginx(self):
        """SIM PATCH (edge): render nginx.conf exactly like runbot does, but do
        not start or signal nginx (none is needed: psxrunbot configs have no
        run step, and log files are served by Odoo itself)."""
        settings = {
            'port': self.env['ir.config_parameter'].sudo().get_param('psx_sim.http_port') or 8069,
            'runbot_static': self._root() + os.sep,
            'base_url': self.get_base_url(),
            'nginx_dir': self._path('nginx'),
            're_escape': re.escape,
            'host_name': self.env['runbot.host']._get_current_name(),
        }
        settings['builds'] = self.env['runbot.build'].search([('local_state', '=', 'running'), ('host', '=', settings['host_name'])])
        nginx_config = self.env['ir.ui.view']._render_template('runbot.nginx_config', settings)
        os.makedirs(settings['nginx_dir'], exist_ok=True)
        path = self._path('nginx', 'nginx.conf')
        content = ''
        if os.path.isfile(path):
            with file_open(path, 'r') as f:
                content = f.read()
        if content != str(nginx_config):
            with open(path, 'w') as f:
                f.write(str(nginx_config))
            _logger.info('psx_runbot_sim: nginx.conf rendered (nginx is not started by the simulator)')

    def _scheduler_loop_turn(self, host, sleep=5):
        self.env['psx.sim']._refresh_runtime_config()
        return super()._scheduler_loop_turn(host, sleep=sleep)

    def _fetch_loop_turn(self, host, pull_info_failures, default_sleep=1):
        self.env['psx.sim']._refresh_runtime_config()
        try:
            # trainer follow-ups and step mode re-holds must not depend on an open console tab
            trainer = self.env['psx.sim.trainer']
            if trainer._run_pending_followups() | trainer._rehold():
                self.env.cr.commit()
        except Exception:  # noqa: BLE001 never let a trainer convenience stop the leader
            _logger.exception('psx_runbot_sim: trainer follow-up failed')
            self.env.cr.rollback()
        return super()._fetch_loop_turn(host, pull_info_failures, default_sleep=default_sleep)


class Host(models.Model):
    _inherit = 'runbot.host'

    def _static_url(self):
        """SIM PATCH (edge): runbot builds https:// links unless runbot.use_ssl is
        falsy, which an ir.config_parameter value cannot be (get_param returns
        ``value or default``). The simulator serves plain http on localhost."""
        url = super()._static_url()
        return url.replace('https://', 'http://', 1)

    def _bootstrap(self):
        self.env['psx.sim']._refresh_runtime_config()
        return super()._bootstrap()


class Batch(models.Model):
    _inherit = 'runbot.batch'

    def _process(self):
        """SIM PATCH (middle, delay only): while the trainer holds the "batch"
        stage, batches still in the throttle phase ("preparing") are left
        alone, as if their process delay had not elapsed yet."""
        if 'batch' in self.env['psx.sim']._held():
            self = self.filtered(lambda b: b.state != 'preparing')
        return super(Batch, self)._process()


class BuildResult(models.Model):
    _inherit = 'runbot.build'

    def _local_pg_dropdb(self, dbname):
        """SIM PATCH (edge): simulated builds have no PostgreSQL database
        (tools/sim_container.py keeps a file registry). The stock method would
        DROP any local database named like a build (^\\d{5,}-.+$) once the
        matching build is past its gc date: never let it touch this machine's
        databases."""
        _logger.info('psx_runbot_sim: not dropping local database %s (simulated builds have no real database)', dbname)
