{
    'name': 'psxrunbot simulator',
    'summary': 'Make a local runbot behave like psxrunbot: simulated GitHub, webhooks and containers',
    'description': """
Local psxrunbot simulator for training demos, documentation screenshots and
config experiments. The runbot addon is not modified: GitHub (API, git
hosting, webhooks), the Docker daemon and nginx are simulated; everything in
between is real runbot engine code. See README.md and REPORT.md.
""",
    'version': '19.0.2.0.0',
    'category': 'Website',
    'author': 'Odoo PS (simulator)',
    'license': 'LGPL-3',
    'depends': ['runbot'],
    'data': [
        'security/ir.model.access.csv',
        'data/sim_data.xml',
        'views/git_config_templates.xml',
        'views/sim_github_views.xml',
        'views/sim_github_templates.xml',
        'views/trainer_templates.xml',
        'views/menus.xml',
    ],
    'assets': {
        'runbot.assets_frontend': [
            'psx_runbot_sim/static/src/js/github_links.js',
            'psx_runbot_sim/static/src/js/sim_chip.js',
        ],
    },
    'installable': True,
    'application': True,
}
