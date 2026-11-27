"""Developer actions and scenario changes.

A *change* is a function returning the files a developer would commit for a
given situation (green feature, failing test, ...). Scenario control lives in
the repository tree: the simulated container reads it (see
tools/sim_container.py), so build reuse, rebuilds and base/dev differences
behave as on psxrunbot.
"""
import datetime
import logging
import os
import re
import textwrap
import time

from odoo import api, fields, models
from odoo.exceptions import UserError

from .seed import manifest
from .sim import DEVELOPERS

_logger = logging.getLogger(__name__)


def _d(text):
    return textwrap.dedent(text).lstrip('\n')


def _test_file(S, klass, method, body, post_install=False):
    tag = "@tagged('post_install', '-at_install')\n" if post_install else ''
    return (
        "from odoo.tests import TransactionCase, tagged\n\n\n"
        f"{tag}class {klass}(TransactionCase):\n\n"
        f"    def {method}(self):\n"
        + textwrap.indent(_d(body), ' ' * 8)
    )


class PsxSimScenario(models.AbstractModel):
    _name = 'psx.sim.scenario'
    _description = 'psxrunbot simulator scenarios'

    CHANGES = [
        ('feature', 'Green feature (new field + test)'),
        ('test_fail', 'Failing test (AssertionError)'),
        ('test_error', 'Test error (exception in a test)'),
        ('install_traceback', 'Install Traceback (Python syntax error)'),
        ('xml_error', 'Install Traceback (broken XML view)'),
        ('warning', 'WARNING line (model without _description)'),
        ('security', 'Security finding (ci/security)'),
        ('precommit', 'pre-commit failure (whitespace, print)'),
        ('flaky', 'Flaky test (fails once, passes on rebuild)'),
        ('hang', 'Test that hangs (time exceeded after clock skip)'),
        ('oom', 'Out of memory in a test'),
        ('limit', 'Too many commits: 60 commits from 19.0 (Limit reached)'),
        ('notes', 'Delivery notes built with Markup (base for the security variants)'),
        ('markup', 'Correct Markup("<b>%s</b>") % value (red on good code, PY014)'),
        ('security_removed', 'Remove a Markup( line, change a line next to another one (green)'),
        ('security_comment', 'A comment line containing Markup( (red)'),
        ('no_mergebase', 'Branch whose history does not contain 19.0 (No mergebase found)'),
        ('no_precommit', 'Remove .pre-commit-config.yaml (ci/precommit skips, green)'),
        ('needs_internal', 'New module that depends on psae_base (psae-internal)'),
        ('empty', 'Empty commit (same tree)'),
        ('fix', 'Fix: remove scenario problems from the branch'),
    ]

    # helpers -------------------------------------------------------------------
    @api.model
    def _client_repo(self):
        name = self.env['ir.config_parameter'].sudo().get_param('psx_sim.client_project') or 'psae-dunewave'
        repo = self.env['psx.sim.gh.repo'].search([('owner', '=', 'odoo-ps'), ('name', '=', name)], limit=1)
        if not repo:
            raise UserError(f'Simulated repository odoo-ps/{name} not found. Run the seed first.')
        return repo

    @api.model
    def _free_branch(self, repo, name):
        """``name`` if no such branch exists in the simulated repository, else
        ``name-2``, ``name-3``... Names stay fixed for screenshots (no PR
        counter), and a step run twice in one session still works."""
        branches = set(repo._branches())
        used = branches | set(repo.pr_ids.mapped('head_branch'))
        if name not in used:
            return name
        n = 2
        while f'{name}-{n}' in used:
            n += 1
        return f'{name}-{n}'

    @api.model
    def _short(self, repo):
        return repo.name.replace('psae-', '').replace('-', '_')

    @api.model
    def change_files(self, kind, repo, branch, seq=1):
        """Files to commit for a change kind. ``seq`` keeps successive changes distinct."""
        S = self._short(repo)
        topic = re.sub(r'\W+', '_', branch.split('-', 1)[-1]).strip('_').lower() or 'topic'
        mod = f'{S}_sale' if repo.name != 'psae-internal' else 'psae_base'
        if repo.owner == 'odoo':
            mod = 'addons/sale'
        files = {}
        message = ''
        if kind == 'feature':
            files[f'{mod}/models/{topic}.py'] = _d(f'''
                from odoo import fields, models


                class SaleOrder(models.Model):
                    _inherit = 'sale.order'

                    x_{topic}_ref_{seq} = fields.Char('Reference {seq}')
            ''')
            files[f'{mod}/tests/test_{topic}.py'] = _test_file(S, f'Test{topic.title().replace("_", "")}', f'test_{topic}_{seq}', f'''
                order = self.env['sale.order'].new({{}})
                self.assertFalse(order.x_{topic}_ref_{seq})
            ''')
            message = f'[IMP] {mod}: {topic.replace("_", " ")} ({seq})'
        elif kind == 'test_fail':
            files[f'{mod}/tests/test_{topic}.py'] = _test_file(S, 'TestDiscountRules', 'test_discount_on_confirm', '''
                order_total = 100.0 * 1.2
                self.assertEqual(order_total, 100.0, "Discount should be applied on confirmation")  # sim: fail 120.0 != 100.0 : Discount should be applied on confirmation
            ''')
            message = f'[FIX] {mod}: apply route discount on confirmation'
        elif kind == 'test_error':
            files[f'{mod}/tests/test_{topic}.py'] = _test_file(S, 'TestDispatchExport', 'test_export_csv', '''
                partner = self.env['res.partner'].search([('ref', '=', 'RT-07')])
                self.assertTrue(partner.name)  # sim: error ValueError: Expected singleton: res.partner(14, 15)
            ''', post_install=True)
            message = f'[IMP] {mod}: export dispatch CSV'
        elif kind == 'install_traceback':
            files[f'{mod}/models/{topic}.py'] = _d(f'''
                from odoo import api, fields, models


                class SaleOrder(models.Model):
                    _inherit = 'sale.order'

                    {S}_priority = fields.Selection([('normal', 'Normal'), ('urgent', 'Urgent')], default='normal')

                    @api.depends('order_line')
                    def _compute_{S}_priority(self)
                        for order in self:
                            order.{S}_priority = 'urgent' if len(order.order_line) > 10 else 'normal'
            ''')
            message = f'[IMP] {mod}: order priority'
        elif kind == 'xml_error':
            files[f'{mod}/views/sale_order_views.xml'] = _d(f'''
                <?xml version="1.0" encoding="utf-8"?>
                <odoo>
                    <record id="view_order_form_inherit_{S}" model="ir.ui.view">
                        <field name="name">sale.order.form.inherit.{S}</field>
                        <field name="model">sale.order</field>
                        <field name="inherit_id" ref="sale.view_order_form"/>
                        <field name="arch" type="xml">
                            <field name="payment_term_id" position="after">
                                <field name="{S}_route_code"/>
                                <field name="{S}_is_export">
                            </field>
                        </field>
                    </record>
                </odoo>
            ''')
            message = f'[IMP] {mod}: show export flag'
        elif kind == 'warning':
            files[f'{mod}/models/{topic}.py'] = _d(f'''
                from odoo import fields, models


                class {S.title()}DeliveryZone(models.Model):
                    _name = '{S}.delivery.zone'

                    name = fields.Char(required=True)
                    emirate = fields.Selection([('dxb', 'Dubai'), ('auh', 'Abu Dhabi'), ('shj', 'Sharjah')])
            ''')
            message = f'[ADD] {mod}: delivery zones'
        elif kind == 'security':
            files[f'{mod}/controllers/portal.py'] = _d(f'''
                from markupsafe import Markup

                from odoo import http
                from odoo.http import request


                class {S.title()}Portal(http.Controller):

                    @http.route('/{S}/route_report', type='http', auth='user', csrf=False)
                    def route_report(self, **kw):
                        values = request.params.copy()
                        domain = eval(kw.get('domain', '[]'))
                        orders = request.env['sale.order'].sudo().search(domain)
                        values['orders'] = orders
                        values['title'] = Markup('<h1>%s</h1>' % kw.get('title', 'Route report'))
                        return request.render('{mod}.route_report', values)
            ''')
            files[f'{mod}/controllers/__init__.py'] = 'from . import portal\n'
            message = f'[ADD] {mod}: route report for dispatchers'
        elif kind == 'precommit':
            files[f'{mod}/models/{topic}.py'] = (
                "from odoo import models   \n\n\n"
                "class SaleOrder(models.Model):\n"
                "    _inherit = 'sale.order'\n\n"
                "    def action_confirm(self):\n"
                "        print('confirming', self.ids)\n"
                "        return super().action_confirm()"
            )
            message = f'[IMP] {mod}: log confirmations'
        elif kind == 'flaky':
            # the slot reference differs per push: the simulated container keys "fails once" on the test source,
            # so every flaky push fails once (Part 2 run twice in a row, or after delivery-slots)
            files[f'{mod}/tests/test_{topic}.py'] = _test_file(S, 'TestRouteScheduler', 'test_schedule_next_slot', f'''
                slot_ref = '{topic}-{seq}'
                slot = self.env['sale.order'].search([], limit=1)
                self.assertTrue(slot or True)  # sim: flaky AssertionError: False is not true : no slot found before 10:00 (timezone dependent)
            ''', post_install=True)
            message = f'[IMP] {mod}: schedule next delivery slot'
        elif kind == 'hang':
            files[f'{mod}/tests/test_{topic}.py'] = _test_file(S, 'TestBulkImport', 'test_import_10k_orders', '''
                for _i in range(10000):
                    self.env['sale.order'].search_count([])  # sim: hang
            ''', post_install=True)
            message = f'[IMP] {mod}: bulk import test'
        elif kind == 'oom':
            files[f'{mod}/tests/test_{topic}.py'] = _test_file(S, 'TestReportMemory', 'test_print_all_orders', '''
                orders = self.env['sale.order'].search([])
                pdfs = [orders._render_pdf() for _i in range(500)]  # sim: oom
            ''', post_install=True)
            message = f'[IMP] {mod}: print all orders test'
        elif kind == 'limit':
            # one commit of the 60 pushed by ``push`` (kind limit): clean data, one file each
            files[f'{mod}/data/partners/partner_{seq:03d}.xml'] = (
                '<?xml version="1.0" encoding="utf-8"?>\n<odoo>\n'
                f'    <record id="partner_import_{seq:03d}" model="res.partner">\n'
                f'        <field name="name">Imported customer {seq:03d}</field>\n'
                '    </record>\n</odoo>\n'
            )
            message = f'[ADD] {mod}: customer master data ({seq})'
        elif kind == 'notes':
            files[f'{mod}/models/sale_order_notes.py'] = self._notes_file(S)
            message = f'[ADD] {mod}: delivery notes on orders'
        elif kind == 'security_removed':
            # removes the export note (one Markup( line goes) and renames the route note method:
            # its Markup( line stays as it was, so it is context in the diff, not an added line
            text = self._notes_file(S)
            text = text.replace(f'    def _{S}_route_note(self):', f'    def _{S}_delivery_route_note(self):')
            start = text.index(f'    def _{S}_export_note(self):')
            text = text[:start].rstrip('\n') + '\n'
            files[f'{mod}/models/sale_order_notes.py'] = text
            message = f'[REF] {mod}: drop the export note'
        elif kind == 'security_comment':
            text = self._notes_file(S)
            anchor = "        return Markup('<p>Route <b>%s</b></p>')"
            text = text.replace(anchor, "        # Markup('<p>...</p>') % value escapes the value: safe\n" + anchor)
            files[f'{mod}/models/sale_order_notes.py'] = text
            message = f'[IMP] {mod}: explain the route note'
        elif kind == 'markup':
            files[f'{mod}/models/{topic}.py'] = _d(f'''
                from markupsafe import Markup

                from odoo import models


                class SaleOrder(models.Model):
                    _inherit = 'sale.order'

                    def _{S}_receipt_title(self):
                        self.ensure_one()
                        return Markup('<b>%s</b>') % self.name
            ''')
            message = f'[IMP] {mod}: bold order name on the receipt'
        elif kind == 'no_mergebase':
            files[f'{mod}/models/{topic}.py'] = _d(f'''
                from odoo import fields, models


                class StockPicking(models.Model):
                    _inherit = 'stock.picking'

                    x_{topic}_backport = fields.Boolean('Backported fix')
            ''')
            message = f'[FIX] {mod}: backport picking fix'
        elif kind == 'no_precommit':
            message = '[REM] pre-commit: remove the config'
        elif kind == 'needs_internal':
            new = f'{S}_loyalty'
            files.update({
                f'{new}/__init__.py': 'from . import models\n',
                f'{new}/__manifest__.py': manifest(f'{S.title()} Loyalty', ['sale', 'psae_base'], summary='Loyalty points on orders'),
                f'{new}/models/__init__.py': 'from . import sale_order\n',
                f'{new}/models/sale_order.py': _d(f'''
                    from odoo import fields, models


                    class SaleOrder(models.Model):
                        _inherit = 'sale.order'

                        x_{S}_loyalty_points = fields.Integer('Loyalty points')
                '''),
                f'{new}/tests/__init__.py': 'from . import test_loyalty\n',
                f'{new}/tests/test_loyalty.py': _test_file(S, 'TestLoyalty', 'test_points_default', '''
                    order = self.env['sale.order'].new({})
                    self.assertEqual(order.x_%s_loyalty_points, 0)
                ''' % S),
            })
            message = f'[ADD] {new}: loyalty points'
        elif kind == 'fix':
            message = f'[FIX] {mod}: address review comments'
        elif kind == 'empty':
            message = f'[REV] {mod}: trigger CI'
        else:
            raise UserError(f'Unknown change {kind}')
        return files, message

    @api.model
    def _notes_file(self, S):
        """Client code with Markup( lines, merged into 19.0 in the Part 5 prepared state: the
        security variants (removed, unchanged, in a comment) are changes of this file."""
        return _d(f'''
            from markupsafe import Markup

            from odoo import models


            class SaleOrder(models.Model):
                _inherit = 'sale.order'

                def _{S}_route_note(self):
                    self.ensure_one()
                    return Markup('<p>Route <b>%s</b></p>') % (self.{S}_route_code or '')

                def _{S}_export_note(self):
                    self.ensure_one()
                    return Markup('<p>Export order</p>') if self.{S}_is_export else Markup('')
        ''')

    # developer actions -------------------------------------------------------------
    @api.model
    def push(self, branch, kind='feature', repo=None, base=None, author=None, seq=None):
        """Commit a change on ``branch`` and push it (no PR)."""
        repo = repo or self._client_repo()
        if kind == 'limit':
            # 60 small commits from 19.0: over the commit limit of ci/security (50), under the file limit
            sha = None
            for i in range(1, 61):
                files, message = self.change_files('limit', repo, branch, seq=i)
                sha = repo._commit(branch, files, message=message, author=author, base=base)
            return sha
        if kind == 'no_mergebase':
            return self._push_unrelated(branch, repo, author=author, base=base)
        if kind == 'no_precommit':
            files, message = self.change_files(kind, repo, branch)
            return repo._commit(branch, {}, message=message, author=author, base=base, delete=['.pre-commit-config.yaml'])
        if seq is None:
            seq = len(repo._log(f'refs/heads/{branch}', limit=500)) if repo._sha(branch) else 1
        files, message = self.change_files(kind, repo, branch, seq=seq)
        ref = f'refs/heads/{branch}' if repo._sha(branch) else f'refs/heads/{base or repo.default_branch}'
        files = self._register_imports(repo, ref, files)
        delete = ()
        if kind == 'fix':
            added, modified = self._scenario_paths(repo, branch, base or repo.default_branch)
            delete = added
            files.update({path: self._read(repo, f'refs/heads/{base or repo.default_branch}', path) for path in modified})
        sha = repo._commit(branch, files, message=message, author=author, base=base, delete=delete, empty=(kind in ('empty', 'fix')))
        return sha

    @api.model
    def _push_unrelated(self, branch, repo, author=None, base=None):
        """A branch whose history does not contain 19.0: one root commit with the files of 19.0
        plus a change (a branch made from a reset or recreated copy of the repo)."""
        sim = self.env['psx.sim']
        work = repo._work_path()
        dev = sim._developer(author)
        base = base or repo.default_branch
        sim._git(work, 'fetch', '-q', '--prune', 'origin')
        sim._git(work, 'checkout', '-q', '-f', '--orphan', branch, f'origin/{base}')
        files, message = self.change_files('no_mergebase', repo, branch)
        files = self._register_imports(repo, f'refs/heads/{base}', files)
        for path, content in files.items():
            full = os.path.join(work, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as f:
                f.write(content)
        sim._git(work, 'add', '-A')
        sim._git(work, 'commit', '-q', '-m', message, author=dev)
        sim._git(work, 'push', '-q', '--force', 'origin', f'{branch}:refs/heads/{branch}')
        after = sim._git(work, 'rev-parse', 'HEAD')
        repo._after_push(branch, None, after, dev)
        return after

    @api.model
    def revert_last(self, branch, repo=None, author=None):
        """git revert of the last commit of ``branch``, pushed (e.g. odoo fixes a broken commit)."""
        repo = repo or self._client_repo()
        sim = self.env['psx.sim']
        work = repo._work_path()
        dev = sim._developer(author)
        before = repo._sha(branch)
        sim._git(work, 'fetch', '-q', '--prune', 'origin')
        sim._git(work, 'checkout', '-q', '-f', '-B', branch, f'origin/{branch}')
        sim._git(work, 'revert', '--no-edit', 'HEAD', author=dev)
        sim._git(work, 'push', '-q', 'origin', f'{branch}:refs/heads/{branch}')
        after = sim._git(work, 'rev-parse', 'HEAD')
        repo._after_push(branch, before, after, dev)
        return after

    @api.model
    def rewrite(self, branch, mode='reword', repo=None, base='19.0', author=None):
        """What a developer does to "kick" the CI without a code change, force pushed:

        * ``reword``: ``git commit --amend`` with a new message (same tree);
        * ``rebase``: ``git rebase --force-rebase origin/<base>``: new commit hashes;
          same trees when the branch already starts from the head of ``base``,
          new trees when ``base`` moved since the branch was created.

        Open PRs on ``branch`` get a ``synchronize`` event, as on GitHub."""
        repo = repo or self._client_repo()
        sim = self.env['psx.sim']
        work = repo._work_path()
        dev = sim._developer(author)
        before = repo._sha(branch)
        if not before:
            raise UserError(f'No branch {branch} in {repo.full_name}.')
        sim._git(work, 'fetch', '-q', '--prune', 'origin')
        sim._git(work, 'checkout', '-q', '-f', '-B', branch, f'origin/{branch}')
        if mode == 'reword':
            subject = sim._git(work, 'log', '-1', '--format=%s')
            sim._git(work, 'commit', '-q', '--amend', '--allow-empty', '-m', f'{subject} (reworded)', author=dev)
        elif mode == 'rebase':
            sim._git(work, 'rebase', '-q', '--force-rebase', f'origin/{base}', author=dev)
        else:
            raise UserError(f'Unknown rewrite {mode}: use reword or rebase.')
        sim._git(work, 'push', '-q', '--force', 'origin', f'{branch}:refs/heads/{branch}')
        after = sim._git(work, 'rev-parse', 'HEAD')
        repo._after_push(branch, before, after, dev)
        return after

    @api.model
    def _read(self, repo, ref, path):
        if not self._exists(repo, ref, path):
            return ''
        import subprocess
        return subprocess.run(['git', '-C', repo._bare_path(), 'show', f'{ref}:{path}'], capture_output=True, text=True).stdout

    @api.model
    def _exists(self, repo, ref, path):
        import subprocess
        return subprocess.run(['git', '-C', repo._bare_path(), 'cat-file', '-e', f'{ref}:{path}'], capture_output=True).returncode == 0

    @api.model
    def _register_imports(self, repo, ref, files):
        """A developer adding tests/test_x.py or models/x.py also imports it in
        the package __init__.py (otherwise Odoo would not load it)."""
        files = dict(files)
        for path in list(files):
            parts = path.split('/')
            if len(parts) < 3 or not parts[-1].endswith('.py') or parts[-1] == '__init__.py':
                continue
            package = '/'.join(parts[:-1])
            if parts[-2] not in ('tests', 'models', 'controllers') or self._exists(repo, ref, path):
                continue
            init_path = f'{package}/__init__.py'
            init = files.get(init_path) or (self._read(repo, ref, init_path) if self._exists(repo, ref, init_path) else '')
            line = f'from . import {parts[-1][:-3]}'
            if line not in init:
                files[init_path] = (init.rstrip('\n') + '\n' if init.strip() else '') + line + '\n'
            module_init_path = '/'.join(parts[:-2]) + '/__init__.py'
            module_init = files.get(module_init_path) or (self._read(repo, ref, module_init_path) if self._exists(repo, ref, module_init_path) else '')
            if parts[-2] != 'tests' and f'from . import {parts[-2]}' not in module_init:
                files[module_init_path] = (module_init.rstrip('\n') + '\n' if module_init.strip() else '') + f'from . import {parts[-2]}\n'
        return files

    @api.model
    def _scenario_paths(self, repo, branch, base):
        """Files added and modified on the branch compared to its base (reverted by the 'fix' change)."""
        sim = self.env['psx.sim']
        added = sim._git(repo._bare_path(), 'diff', '--name-only', '--diff-filter=A', f'refs/heads/{base}...refs/heads/{branch}', check=False)
        modified = sim._git(repo._bare_path(), 'diff', '--name-only', '--diff-filter=M', f'refs/heads/{base}...refs/heads/{branch}', check=False)
        return [p for p in added.splitlines() if p], [p for p in modified.splitlines() if p]

    # trainer actions on the engine ----------------------------------------------------
    @api.model
    def skip_clock(self, seconds=None):
        """Pretend time passed for running steps, so that runbot's own timeout
        check (build.py::BuildResult._schedule: job_time > min(cpu_limit, runbot_timeout))
        fires. SIM: this is a fake in the middle (job_start is moved back)."""
        builds = self.env['runbot.build'].search([('local_state', '=', 'testing'), ('job_start', '!=', False)])
        timeout = int(self.env['ir.config_parameter'].sudo().get_param('runbot.runbot_timeout', 10000))
        moved = self.env['runbot.build']
        for build in builds:
            limit = min(build.cpu_limit or build.active_step.cpu_limit or timeout, timeout)
            delta = seconds or (limit + 60)
            vals = {'job_start': build.job_start - datetime.timedelta(seconds=delta)}
            if build.docker_start:
                vals['docker_start'] = build.docker_start - datetime.timedelta(seconds=delta)
            build.write(vals)
            build._log('psx_sim', f'Simulator: clock moved forward by {delta}s for this build (trainer action)', level='INFO')
            moved |= build
        return moved

    @api.model
    def wait_checks(self, prs, contexts=('ci/psxrunbot', 'ci/security', 'ci/precommit'), timeout=300, poll=2, verbose=True):
        """Block (in an odoo shell) until every PR has a final status for ``contexts``."""
        start = time.time()
        pr_keys = [(pr.repo_id.id, pr.number) for pr in prs]
        result = {}
        while time.time() - start < timeout:
            self.env.cr.rollback()
            self.env.invalidate_all()
            result = {}
            done = True
            for repo_id, number in pr_keys:
                pr = self.env['psx.sim.gh.pr'].search([('repo_id', '=', repo_id), ('number', '=', number)])
                states = {s.context: s.state for s in pr.status_ids}
                result[number] = states
                if not all(states.get(c) in ('success', 'error', 'failure') for c in contexts):
                    done = False
            if done:
                break
            time.sleep(poll)
        if verbose:
            for number, states in result.items():
                print(f'  PR #{number}: ' + ', '.join(f'{c}={states.get(c, "-")}' for c in contexts), flush=True)
        return result

    @api.model
    def open_pr(self, branch, kind='feature', title=None, draft=False, repo=None, base=None, author=None):
        """Push a change on a new branch and open a PR: what a developer does."""
        repo = repo or self._client_repo()
        self.push(branch, kind=kind, repo=repo, base=base, author=author)
        _files, message = self.change_files(kind, repo, branch)
        title = title or re.sub(r'\s*\(\d+\)$', '', message)
        return repo._open_pr(branch, base=base, title=title, draft=draft, author=author)
