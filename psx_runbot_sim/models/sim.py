"""Simulator core: settings, paths and git helpers."""
import logging
import os
import subprocess

from odoo import api, models, tools

from .. import fake_docker

_logger = logging.getLogger(__name__)

ADDON_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEFAULTS = {
    'psx_sim.status_delay': '3',        # psxrunbot: 120 s, hard-coded in commit.py::CommitStatus._send_to_process
    'psx_sim.step_seconds': '6',        # simulated duration of one container step
    'psx_sim.process_delay': '10',      # demo value for runbot.project.process_delay (psxrunbot: 60)
}

STAGES = ('webhook', 'fetch', 'batch', 'builds', 'checks')
STAGE_LABELS = {
    'webhook': 'Webhook', 'fetch': 'Fetch', 'batch': 'Batch', 'builds': 'Builds', 'checks': 'Checks',
}

DEVELOPERS = [
    # invented people, used as commit authors and PR authors
    ('Lina Haddad', 'lina.haddad@example.com', 'lina-dw'),
    ('Omar Farouk', 'omar.farouk@example.com', 'omar-dw'),
    ('Sara Nouri', 'sara.nouri@example.com', 'sara-ps'),
    ('Yusuf Kaya', 'yusuf.kaya@example.com', 'yusuf-ps'),
]


class PsxSim(models.AbstractModel):
    _name = 'psx.sim'
    _description = 'psxrunbot simulator'

    # settings ---------------------------------------------------------------
    @api.model
    def _param(self, key):
        """Read a simulator setting straight from the table. ``get_param`` is
        cached per process, and the leader and builder loops (runbot_builder)
        do not check the cache invalidation signal: a setting changed from the
        console would never reach them."""
        self.env['ir.config_parameter'].flush_model()
        self.env.cr.execute('SELECT value FROM ir_config_parameter WHERE key = %s', [key])
        row = self.env.cr.fetchone()
        return row[0] if row and row[0] not in (None, '') else DEFAULTS.get(key)

    @api.model
    def _root(self):
        root = self.env['ir.config_parameter'].sudo().get_param('psx_sim.root')
        if not root:
            root = os.path.join(ADDON_REPO, 'var', self.env.cr.dbname)
        os.makedirs(root, exist_ok=True)
        return root

    @api.model
    def _path(self, *parts):
        return os.path.join(self._root(), *parts)

    @api.model
    def _refresh_runtime_config(self):
        """Push settings to the fake Docker client of this process."""
        import odoo.release
        fake_docker.CONFIG.update({
            'root': self._root(),
            'step_seconds': float(self._param('psx_sim.step_seconds') or 6),
            'odoo_path': os.path.dirname(os.path.dirname(os.path.abspath(odoo.release.__file__))),
            'runbot_static': self.env['runbot.runbot']._root(),
        })

    # stage holds (trainer step mode) ------------------------------------------
    @api.model
    def _held(self):
        """Stages currently held by the trainer. A hold only delays: the engine
        code runs unchanged once the stage is released."""
        value = self._param('psx_sim.hold') or ''
        return {s for s in value.split(',') if s in STAGES}

    @api.model
    def _set_held(self, stages):
        stages = set(stages)
        unknown = stages - set(STAGES)
        if unknown:
            raise ValueError(f'Unknown stage(s): {", ".join(sorted(unknown))}')
        before = self._held()
        self.env['ir.config_parameter'].sudo().set_param('psx_sim.hold', ','.join(s for s in STAGES if s in stages))
        builders = self.env['runbot.host'].sudo().search([('is_builder', '=', True)])
        if ('builds' in stages) != ('builds' in before) or any(h.paused != ('builds' in stages) for h in builders):
            builders.write({'paused': 'builds' in stages})
            builders.flush_recordset()  # before any git work of the caller: a conflict with the builder loop must retry cleanly
        if 'webhook' in before and 'webhook' not in stages:
            self.env['psx.sim.gh.event'].sudo().search([('state', '=', 'queued')])._deliver_after_commit()

    @api.model
    def _release(self, stage):
        if stage not in STAGES:
            raise ValueError(f'Unknown stage: {stage}')
        self._set_held(self._held() - {stage})

    @api.model
    def _hook_url(self):
        url = self.env['ir.config_parameter'].sudo().get_param('psx_sim.hook_url')
        return url or f"http://127.0.0.1:{tools.config['http_port']}/runbot/hook"

    # git --------------------------------------------------------------------
    @api.model
    def _git(self, path, *args, author=None, check=True):
        env = dict(os.environ)
        name, email, _login = author or DEVELOPERS[0]
        env.update({
            'GIT_AUTHOR_NAME': name, 'GIT_AUTHOR_EMAIL': email,
            'GIT_COMMITTER_NAME': name, 'GIT_COMMITTER_EMAIL': email,
            'GIT_ALLOW_PROTOCOL': 'file', 'GIT_TERMINAL_PROMPT': '0',
            'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
        })
        cmd = ['git', '-C', path, '-c', 'init.defaultBranch=19.0', '-c', 'commit.gpgsign=false', *args]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        if check and proc.returncode:
            raise RuntimeError(f'git {" ".join(args)} failed in {path}:\n{proc.stdout}\n{proc.stderr}')
        return proc.stdout.strip()

    @api.model
    def _developer(self, login=None):
        for dev in DEVELOPERS:
            if dev[2] == login:
                return dev
        return DEVELOPERS[0]
