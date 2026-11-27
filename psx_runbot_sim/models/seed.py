"""Seed content: small, client-shaped fake source repositories.

All names are invented. Module code is plausible Odoo code; tests are real
test classes that the simulated Odoo lists statically (see
tools/sim_container.py). Scenario annotations ("# sim: ...") are only added by
scenario changes, never in the seed, so the starting state is green.
"""
import logging
import os
import textwrap

from odoo import api, models

_logger = logging.getLogger(__name__)


def _d(text):
    return textwrap.dedent(text).lstrip('\n')


def manifest(name, depends, data=(), summary='', category='Customizations', author='Odoo PS', version='19.0.1.0.0', license='OEEL-1'):
    data_lines = ''.join(f"\n        '{d}'," for d in data)
    deps = ', '.join(f"'{d}'" for d in depends)
    return (
        "{\n"
        f"    'name': '{name}',\n"
        f"    'summary': '{summary}',\n"
        f"    'version': '{version}',\n"
        f"    'category': '{category}',\n"
        f"    'author': '{author}',\n"
        f"    'depends': [{deps}],\n"
        f"    'data': [{data_lines}\n    ],\n"
        f"    'license': '{license}',\n"
        "}\n"
    )


def std_test(module, klass, tests, post_install=False, model='res.partner'):
    tag = "@tagged('post_install', '-at_install')\n" if post_install else ''
    body = ''
    for name, line in tests:
        body += f"\n    def {name}(self):\n        {line}\n"
    return (
        "from odoo.tests import TransactionCase, tagged\n\n\n"
        f"{tag}class {klass}(TransactionCase):\n"
        "\n    @classmethod\n    def setUpClass(cls):\n        super().setUpClass()\n"
        f"        cls.partner = cls.env['res.partner'].create({{'name': 'Test {module}'}})\n"
        f"{body}"
    )


ODOO_MODULES = {
    # module: (depends, has tests)
    'base': ([], False),
    'web': (['base'], True),
    'mail': (['base', 'web'], True),
    'product': (['mail'], True),
    'account': (['product'], True),
    'sale': (['account'], True),
    'stock': (['product'], True),
    'purchase': (['account', 'stock'], True),
    'hr': (['mail'], True),
    'point_of_sale': (['account', 'stock'], True),
}
ENTERPRISE_MODULES = {
    'web_enterprise': (['web'], True),
    'account_accountant': (['account'], True),
    'stock_barcode': (['stock'], True),
    'sale_subscription': (['sale'], True),
}


# second client (green) and a client whose repository gets decommissioned
EXTRA_CLIENTS = [('saltmarsh', 'Saltmarsh Trading FZE'), ('oldquay', 'Old Quay Marine Services')]
DECOMMISSIONED = 'psae-oldquay'
# login, name, runbot group (training plan: YOU / ADVANCED / ADMIN)
DEMO_USERS = [
    ('dev', 'Dana Developer (basic access)', 'runbot.group_user'),
    ('lead', 'Layla Lead (advanced user)', 'runbot.group_runbot_advanced_user'),
]


class PsxSimSeed(models.AbstractModel):
    _name = 'psx.sim.seed'
    _description = 'psxrunbot simulator seed content'

    # file sets ------------------------------------------------------------
    @api.model
    def _odoo_files(self):
        import odoo.release
        odoo_src = os.path.dirname(os.path.dirname(os.path.abspath(odoo.release.__file__)))
        with open(os.path.join(odoo_src, 'odoo', 'tools', 'config.py'), encoding='utf-8') as f:
            real_config = f.read()  # runbot reads available options from this file (build.py::_parse_config)
        files = {
            'odoo-bin': _d('''
                #!/usr/bin/env python3

                # set server timezone in UTC before time module imported
                __import__('os').environ['TZ'] = 'UTC'
                import odoo

                if __name__ == "__main__":
                    odoo.cli.main()
            '''),
            'odoo/__init__.py': '"""Odoo (simulated sources, psx_runbot_sim)."""\n',
            'odoo/release.py': "version_info = (19, 0, 0, 'final', 0, '')\nversion = '19.0'\nserie = '19.0'\n",
            'odoo/tools/__init__.py': '',
            'odoo/tools/config.py': real_config,
            'requirements.txt': 'babel==2.10.3\ndocutils==0.20.1\nlxml==5.2.1\npsycopg2==2.9.9\nrequests==2.31.0\nwerkzeug==3.0.1\n',
            'README.md': '# Odoo\n\nSimulated Odoo sources for the psxrunbot simulator (manifests and tests only).\n',
        }
        for module, (depends, has_tests) in ODOO_MODULES.items():
            base = 'odoo/addons' if module == 'base' else 'addons'
            files.update(self._module_files(base, module, depends, has_tests, author='Odoo S.A.', license='LGPL-3', category='Hidden'))
        return files

    @api.model
    def _enterprise_files(self):
        files = {'README.md': '# Odoo Enterprise\n\nSimulated sources.\n'}
        for module, (depends, has_tests) in ENTERPRISE_MODULES.items():
            files.update(self._module_files('', module, depends, has_tests, author='Odoo S.A.', license='OEEL-1', category='Hidden'))
        return files

    @api.model
    def _module_files(self, base, module, depends, has_tests, author='Odoo PS', license='OEEL-1', category='Customizations'):
        prefix = f'{base}/{module}' if base else module
        title = module.replace('_', ' ').title()
        files = {
            f'{prefix}/__init__.py': 'from . import models\n',
            f'{prefix}/__manifest__.py': manifest(title, depends, author=author, license=license, category=category, summary=f'{title}'),
            f'{prefix}/models/__init__.py': '',
        }
        if module == 'web':
            files[f'{prefix}/tests/test_js.py'] = _d('''
                from odoo.tests import HttpCase, tagged


                @tagged('post_install', '-at_install')
                class WebSuite(HttpCase):

                    def test_unit_desktop(self):
                        self.browser_js('/web/tests?headless&loglevel=2&preset=desktop&timeout=15000', "", "", login='admin', timeout=1800)

                    def test_unit_mobile(self):
                        self.browser_js('/web/tests?headless&loglevel=2&preset=mobile&tag=-headless', "", "", login='admin', timeout=1800)
            ''')
        if has_tests:
            klass = ''.join(p.title() for p in module.split('_'))
            files[f'{prefix}/tests/__init__.py'] = 'from . import test_flows\nfrom . import test_ui\n' + ('from . import test_js\n' if module == 'web' else '')
            files[f'{prefix}/tests/test_flows.py'] = std_test(module, f'Test{klass}Flows', [
                ('test_create', "self.assertTrue(self.partner.id)"),
                ('test_name_search', "self.assertIn(self.partner, self.env['res.partner'].search([('name', 'ilike', 'Test')]))"),
                ('test_access', "self.assertTrue(self.env.user.has_group('base.group_user'))"),
            ])
            files[f'{prefix}/tests/test_ui.py'] = std_test(module, f'Test{klass}Ui', [
                ('test_01_tour', "self.assertTrue(True)"),
                ('test_02_report', "self.assertTrue(self.partner.display_name)"),
            ], post_install=True)
        return files

    @api.model
    def _precommit_config(self):
        return _d('''
            exclude: ^(.*/static/lib/|.*\\.po$)
            repos:
              - repo: https://github.com/pre-commit/pre-commit-hooks
                rev: v5.0.0
                hooks:
                  - id: trailing-whitespace
                  - id: end-of-file-fixer
                  - id: check-yaml
                  - id: check-xml
                  - id: check-merge-conflict
                  - id: debug-statements
              - repo: https://github.com/astral-sh/ruff-pre-commit
                rev: v0.8.4
                hooks:
                  - id: ruff
        ''')

    @api.model
    def _psae_internal_files(self):
        files = {
            '.pre-commit-config.yaml': self._precommit_config(),
            'README.md': '# psae-internal\n\nShared modules of the Dubai office, used by every client project.\n',
            'psae_base/__init__.py': 'from . import models\n',
            'psae_base/__manifest__.py': manifest('PSAE Base', ['base', 'mail'], data=['security/ir.model.access.csv'], summary='Common tools for PSAE projects', author='Odoo PS'),
            'psae_base/models/__init__.py': 'from . import res_company\n',
            'psae_base/models/res_company.py': _d('''
                from odoo import fields, models


                class ResCompany(models.Model):
                    _inherit = 'res.company'

                    psae_trade_license = fields.Char('Trade License Number')
            '''),
            'psae_base/security/ir.model.access.csv': 'id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink\n',
            'psae_base/tests/__init__.py': 'from . import test_company\n',
            'psae_base/tests/test_company.py': std_test('psae_base', 'TestPsaeCompany', [
                ('test_trade_license', "self.assertFalse(self.env.company.psae_trade_license)"),
            ]),
            'pos_psae_receipt/__init__.py': 'from . import models\n',
            'pos_psae_receipt/__manifest__.py': manifest('PSAE POS Receipt', ['point_of_sale', 'psae_base'], summary='Arabic/English POS receipt'),
            'pos_psae_receipt/models/__init__.py': '',
            'pos_psae_receipt/tests/__init__.py': 'from . import test_receipt\n',
            'pos_psae_receipt/tests/test_receipt.py': std_test('pos_psae_receipt', 'TestPosReceipt', [
                ('test_receipt_layout', "self.assertTrue(self.partner)"),
            ], post_install=True),
            'account_psae_vat/__init__.py': 'from . import models\n',
            'account_psae_vat/__manifest__.py': manifest('PSAE VAT Report', ['psae_base', 'account'], summary='UAE VAT return helpers'),
            'account_psae_vat/models/__init__.py': '',
            'account_psae_vat/tests/__init__.py': 'from . import test_vat_report\n',
            'account_psae_vat/tests/test_vat_report.py': std_test('account_psae_vat', 'TestVatReport', [
                ('test_report_lines', "self.assertTrue(self.partner)"),
                ('test_report_totals', "self.assertEqual(1 + 1, 2)"),
            ], post_install=True),
            'zkteco_biopro_attendance/__init__.py': '',
            'zkteco_biopro_attendance/__manifest__.py': manifest('Biometric Attendance Connector', ['hr'], summary='Third-party device connector, excluded by the trigger module filter', author='Third party', license='LGPL-3'),
        }
        return files

    @api.model
    def _client_files(self, short):
        """Client repo: <short>_sale, <short>_stock, <short>_hr."""
        S = short
        files = {
            '.pre-commit-config.yaml': self._precommit_config(),
            'README.md': f'# psae-{S}\n\nCustom developments for {S.title()} Logistics LLC (invented client).\n\n'
                         'Branches: `19.0` is the staging branch, `main` is production.\n'
                         'Develop on `19.0-<topic>` branches and open a pull request into `19.0`.\n',
            f'{S}_sale/__init__.py': 'from . import models\n',
            f'{S}_sale/__manifest__.py': manifest(f'{S.title()} Sales', ['sale', 'psae_base'], data=['views/sale_order_views.xml'], summary='Sales customizations'),
            f'{S}_sale/models/__init__.py': 'from . import sale_order\n',
            f'{S}_sale/models/sale_order.py': _d(f'''
                from odoo import api, fields, models


                class SaleOrder(models.Model):
                    _inherit = 'sale.order'

                    {S}_route_code = fields.Char('Route Code', help='Delivery route used by the dispatch team')
                    {S}_is_export = fields.Boolean('Export Order')

                    @api.onchange('partner_id')
                    def _onchange_partner_route_code(self):
                        for order in self:
                            order.{S}_route_code = order.partner_id.ref or False
            '''),
            f'{S}_sale/views/sale_order_views.xml': _d(f'''
                <?xml version="1.0" encoding="utf-8"?>
                <odoo>
                    <record id="view_order_form_inherit_{S}" model="ir.ui.view">
                        <field name="name">sale.order.form.inherit.{S}</field>
                        <field name="model">sale.order</field>
                        <field name="inherit_id" ref="sale.view_order_form"/>
                        <field name="arch" type="xml">
                            <field name="payment_term_id" position="after">
                                <field name="{S}_route_code"/>
                                <field name="{S}_is_export"/>
                            </field>
                        </field>
                    </record>
                </odoo>
            '''),
            f'{S}_sale/tests/__init__.py': 'from . import test_sale_order\n',
            f'{S}_sale/tests/test_sale_order.py': _d(f'''
                from odoo.tests import TransactionCase, tagged


                class Test{S.title()}SaleOrder(TransactionCase):

                    @classmethod
                    def setUpClass(cls):
                        super().setUpClass()
                        cls.partner = cls.env['res.partner'].create({{'name': 'Al Noor Trading', 'ref': 'RT-07'}})

                    def test_route_code_from_partner(self):
                        order = self.env['sale.order'].new({{'partner_id': self.partner.id}})
                        order._onchange_partner_route_code()
                        self.assertEqual(order.{S}_route_code, 'RT-07')

                    def test_export_flag_default(self):
                        order = self.env['sale.order'].new({{'partner_id': self.partner.id}})
                        self.assertFalse(order.{S}_is_export)


                @tagged('post_install', '-at_install')
                class Test{S.title()}SaleFlow(TransactionCase):

                    def test_confirm_order(self):
                        partner = self.env['res.partner'].create({{'name': 'Gulf Star Foods'}})
                        self.assertTrue(partner.id)
            '''),
            f'{S}_stock/__init__.py': 'from . import models\n',
            f'{S}_stock/__manifest__.py': manifest(f'{S.title()} Inventory', ['stock', f'{S}_sale'], summary='Warehouse customizations'),
            f'{S}_stock/models/__init__.py': 'from . import stock_picking\n',
            f'{S}_stock/models/stock_picking.py': _d(f'''
                from odoo import fields, models


                class StockPicking(models.Model):
                    _inherit = 'stock.picking'

                    {S}_seal_number = fields.Char('Container Seal Number')
            '''),
            f'{S}_stock/tests/__init__.py': 'from . import test_picking\n',
            f'{S}_stock/tests/test_picking.py': _d(f'''
                from odoo.tests import TransactionCase, tagged


                @tagged('post_install', '-at_install')
                class Test{S.title()}Picking(TransactionCase):

                    def test_seal_number(self):
                        self.assertIn('{S}_seal_number', self.env['stock.picking']._fields)

                    def test_picking_type(self):
                        self.assertTrue(self.env['stock.picking.type'].search([], limit=1))
            '''),
            f'{S}_hr/__init__.py': 'from . import models\n',
            f'{S}_hr/__manifest__.py': manifest(f'{S.title()} Employees', ['hr', 'psae_base'], summary='Employee data for the UAE'),
            f'{S}_hr/models/__init__.py': 'from . import hr_employee\n',
            f'{S}_hr/models/hr_employee.py': _d(f'''
                from odoo import fields, models


                class HrEmployee(models.Model):
                    _inherit = 'hr.employee'

                    {S}_emirates_id = fields.Char('Emirates ID')
                    {S}_visa_expiry = fields.Date('Visa Expiry')
            '''),
        }
        return files

    @api.model
    def _small_client_files(self, short, title, with_module=True):
        """A client repo as it looks right after its creation: README and
        pre-commit config on ``main``, optionally one module that only depends
        on standard modules (the setup tool does not add psae-internal)."""
        files = {
            '.pre-commit-config.yaml': self._precommit_config(),
            'README.md': f'# psae-{short}\n\nCustom developments for {title} (invented client).\n\n'
                         'Branches: `19.0` is the staging branch, `main` is production.\n',
        }
        if with_module:
            module = f'{short}_sale'
            files.update(self._module_files('', module, ['sale'], True))
        return files

    @api.model
    def create_client_repo(self, short, title, with_module=True):
        """New client repository on the simulated GitHub: default branch
        ``main``, no version branch yet (the setup tool creates it)."""
        Repo = self.env['psx.sim.gh.repo']
        sim = self.env['psx.sim']
        name = f'psae-{short}'
        repo = Repo.search([('name', '=', name)], limit=1)
        if not repo:
            repo = Repo.create({'owner': 'odoo-ps', 'name': name, 'hook_events': 'pull_request', 'default_branch': 'main',
                                'sequence': 20 + len(Repo.search([]))})
        if not repo._sha('main'):
            repo._commit('main', self._small_client_files(short, title, with_module), message='[ADD] project skeleton',
                         author=sim._developer('yusuf-ps'), notify=False)
        return repo

    @api.model
    def _create_extra_clients(self, notify=True):
        """Second client project and a project that will be decommissioned,
        both created through the setup tool path."""
        scen = self.env['psx.sim.scenario']
        for short, title in EXTRA_CLIENTS:
            repo = self.create_client_repo(short, title)
            scen.setup_tool(repo, notify=notify)
        return self.env['psx.sim.gh.repo'].search([('name', 'in', [f'psae-{s}' for s, _t in EXTRA_CLIENTS])])

    @api.model
    def _create_users(self):
        """The three access levels of the training plan. Local demo accounts:
        password = login."""
        Users = self.env['res.users'].with_context(no_reset_password=True)
        ps_group = self.env['res.groups'].search([('name', '=', 'PS (simulated Runbot/PS group)')], limit=1)
        for login, name, group in DEMO_USERS:
            user = Users.search([('login', '=', login)], limit=1)
            groups = [self.env.ref('base.group_user').id, self.env.ref(group).id] + ps_group.ids
            if not user:
                user = Users.create({'login': login, 'name': name, 'password': login, 'email': f'{login}@example.com',
                                     'group_ids': [(6, 0, groups)]})
            else:
                user.write({'group_ids': [(4, g) for g in groups]})
        self._disable_odoobot()
        return Users.search([('login', 'in', [u[0] for u in DEMO_USERS])])

    @api.model
    def _disable_odoobot(self):
        """No OdooBot onboarding for the demo users and admin: its welcome chat pops up on the first backend
        visit (noise in screenshots), and its message_post runs on that first page load."""
        Users = self.env['res.users']
        if 'odoobot_state' in Users._fields:
            Users.search([('login', 'in', ['admin'] + [u[0] for u in DEMO_USERS])]).odoobot_state = 'disabled'

    @api.model
    def _upgrade_seeded_db(self):
        """Run on each install and upgrade of the addon (data/sim_data.xml): brings a database or snapshot
        seeded by older code to what init creates now (./psxsim goto/reset upgrade the addon when it changed)."""
        if not self.env['ir.config_parameter'].sudo().get_param('psx_sim.client_project'):
            return  # not seeded yet: init does it all
        self._disable_odoobot()
        rnd = self.env.ref('runbot.main_project', raise_if_not_found=False)
        if rnd and rnd.group_ids == self.env.ref('runbot.group_user'):
            # runbot's default, kept by loaders before 2026-11-20 (the loader maps any exported group to the
            # PS group, so this is never the export's value): R&D has no required group on psxrunbot
            rnd.group_ids = [(5, 0, 0)]

    # repositories -----------------------------------------------------------
    @api.model
    def _create_repositories(self, client_short):
        """Create the simulated GitHub repositories with their history."""
        Repo = self.env['psx.sim.gh.repo']
        sim = self.env['psx.sim']
        specs = [
            ('odoo', 'odoo', 'none', self._odoo_files(), 'Odoo S.A.'),
            ('odoo', 'enterprise', 'none', self._enterprise_files(), 'Odoo S.A.'),
            ('odoo-ps', 'psae-internal', 'pull_request', self._psae_internal_files(), None),
            ('odoo-ps', f'psae-{client_short}', 'pull_request', self._client_files(client_short), None),
        ]
        repos = Repo
        for seq, (owner, name, hooks, files, author) in enumerate(specs):
            repo = Repo.search([('owner', '=', owner), ('name', '=', name)])
            if not repo:
                repo = Repo.create({'owner': owner, 'name': name, 'hook_events': hooks, 'sequence': seq,
                                    'next_number': 1 if owner == 'odoo-ps' else 180000})
            repos |= repo
            if repo._sha('19.0'):
                continue
            dev = ('Odoo Bot', 'odoobot@example.com', 'odoo-bot') if author else sim._developer('sara-ps')
            repo._commit('19.0', files, message='[ADD] initial import' if author else '[ADD] project skeleton', author=dev, notify=False)
            if owner == 'odoo-ps':
                # a bit of history so merge bases and diffs look real
                readme = files['README.md'] + '\n## Modules\n\n' + '\n'.join(
                    f'- `{m}`' for m in sorted({p.split('/')[0] for p in files if '/' in p and not p.startswith('.')})) + '\n'
                repo._commit('19.0', {'README.md': readme}, message='[IMP] README: list modules', author=sim._developer('yusuf-ps'), notify=False)
            if name == f'psae-{client_short}':
                # production branch: release PRs go from 19.0 into main
                sha = repo._sha('19.0')
                sim._git(repo._bare_path(), 'update-ref', 'refs/heads/main', sha)
        return repos
