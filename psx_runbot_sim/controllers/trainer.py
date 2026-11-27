"""Trainer console (/sim/trainer) and demo user switch (/sim/as/<login>).

The page is a thin shell: every button calls a public method of
psx.sim.trainer through /sim/trainer/call, and the live panels are filled from
/sim/trainer/state every two seconds.
"""
import logging
import os

from werkzeug.exceptions import Forbidden, NotFound

from odoo import http
from odoo.exceptions import AccessDenied, UserError
from odoo.http import request

from ..models.seed import DEMO_USERS

_logger = logging.getLogger(__name__)

# methods the console may call (all on psx.sim.trainer)
CALLABLE = {
    'run_step', 'next_stage', 'set_step_mode', 'toggle_hold', 'set_speed', 'pr_action', 'developer_push', 'goto', 'snapshot',
    'set_screenshot_mode', 'do_pause_builder', 'do_request_fetch', 'do_parse_logs', 'do_skip_clock', 'do_force_base',
    'do_odoo_breaks', 'do_odoo_fix', 'do_decommission', 'do_setup_tool', 'do_rebase_push', 'do_autorebase',
}
CONFIG_CALLABLE = {'drift', 'whatif', 'fetch_preview'}
SWITCH_LOGINS = {'admin'} | {u[0] for u in DEMO_USERS}
TRAINER_JS = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'src', 'js', 'trainer.js')


class SimTrainer(http.Controller):

    def _is_admin(self):
        return request.env.user.has_group('runbot.group_runbot_admin')

    @http.route('/sim/trainer', type='http', auth='user', website=True, sitemap=False)
    def console(self, **kw):
        trainer = request.env['psx.sim.trainer'].sudo()
        values = {'users': trainer.users(), 'is_admin': self._is_admin(), 'screenshot_mode': trainer.screenshot_mode(),
                  'runbot_home': trainer.runbot_home()}
        if not self._is_admin():
            # a demo user landed here: only offer the way back
            return request.render('psx_runbot_sim.trainer_switch_only', values)
        scen = request.env['psx.sim.scenario']
        values.update({
            'js_version': int(os.path.getmtime(TRAINER_JS)),
            'parts': trainer.storyboard_state(),
            'repos': request.env['psx.sim.gh.repo'].search([]),
            'changes': scen.CHANGES,
            'projects': request.env['runbot.project'].search([]).mapped('name'),
            'runbot_repos': request.env['runbot.repo'].search([]).mapped('name'),
        })
        return request.render('psx_runbot_sim.trainer_console', values)

    @http.route('/sim/trainer/state', type='jsonrpc', auth='user', sitemap=False)
    def state(self, **kw):
        if not self._is_admin():
            # the browser session was switched to a demo user: tell the console instead of failing silently
            return {'switched': request.env.user.login}
        trainer = request.env['psx.sim.trainer']
        state = trainer.state()
        state['parts'] = trainer.storyboard_state()
        return state

    @http.route('/sim/trainer/call', type='jsonrpc', auth='user', sitemap=False)
    def call(self, method, args=None, model='trainer', **kw):
        if not self._is_admin():
            raise Forbidden()
        allowed, model_name = (CONFIG_CALLABLE, 'psx.sim.config') if model == 'config' else (CALLABLE, 'psx.sim.trainer')
        if method not in allowed:
            raise NotFound()
        try:
            # the console stands in for the engine and the server actions, as the prepare and test scripts do
            # (they run as superuser): sudo, the user stays the runbot admin who clicked (batch logs, authors)
            return {'ok': True, 'result': getattr(request.env[model_name].sudo(), method)(**(args or {}))}
        except UserError as e:
            request.env.cr.rollback()
            return {'ok': False, 'error': str(e.args[0] if e.args else e)}

    @http.route('/sim/chip', type='jsonrpc', auth='public', sitemap=False)
    def chip(self, **kw):
        """Data for the small user chip shown on runbot pages (hidden in screenshot mode)."""
        trainer = request.env['psx.sim.trainer'].sudo()
        user = request.env.user
        if trainer.screenshot_mode() or user._is_public() or user.login not in SWITCH_LOGINS:
            return {'show': False}
        return {'show': True, 'users': trainer.with_user(user).sudo().users(), 'login': user.login}

    @http.route('/sim/as/<string:login>', type='http', auth='user', sitemap=False)
    def switch_user(self, login, redirect='/runbot', **kw):
        """Log in as one of the three demo users (training plan: YOU, ADVANCED,
        ADMIN) without the login form. Local demo accounts only: password =
        login, and the server only listens on 127.0.0.1."""
        if login not in SWITCH_LOGINS or request.env.user.login not in SWITCH_LOGINS:
            raise NotFound()
        if not redirect.startswith('/') or redirect.startswith('//'):
            redirect = '/runbot'
        if request.env.user.login != login:
            try:
                request.session.authenticate(request.env, {'type': 'password', 'login': login, 'password': login})
            except AccessDenied:
                _logger.warning('psx_runbot_sim: cannot switch to %s (password changed?)', login)
                raise NotFound()
        return request.redirect(redirect)
