"""Unit tests of the simulated container (stdlib only):
    python3 psx_runbot_sim/tools/test_sim_container.py
"""
import importlib.util
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('sim_container', os.path.join(HERE, 'sim_container.py'))
sc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sc)

ODOO = os.environ.get('PSXSIM_ODOO', '/home/odoo/odoo-dev/odoo-19.0')

TEST_A = '''from odoo.tests import TransactionCase, tagged


class TestA(TransactionCase):

    def test_ok(self):
        self.assertTrue(True)

    def test_ko(self):
        self.assertEqual(1, 2)  # sim: fail 1 != 2


@tagged('post_install', '-at_install')
class TestPost(TransactionCase):

    def test_post(self):
        self.assertTrue(True)
'''


class TestSimContainer(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.build = os.path.join(self.tmp, 'build')
        self.src = os.path.join(self.tmp, 'src')
        os.makedirs(os.path.join(self.build, 'logs'))
        os.makedirs(os.path.join(self.src, 'mod_a', 'tests'))
        os.makedirs(os.path.join(self.src, 'base'))
        self.write('mod_a/__manifest__.py', "{'name': 'A', 'depends': ['base']}\n")
        self.write('base/__manifest__.py', "{'name': 'Base', 'depends': []}\n")
        self.write('mod_a/tests/__init__.py', 'from . import test_a\n')
        self.write('mod_a/tests/test_a.py', TEST_A)
        self.log = os.path.join(self.build, 'logs', 'step.txt')
        open(self.log, 'w').close()

    def write(self, rel, content):
        with open(os.path.join(self.src, rel), 'w') as f:
            f.write(content)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def sim(self, script):
        spec = {
            'name': 'c1', 'root': os.path.join(self.tmp, 'root'), 'step_seconds': 0.01, 'odoo_path': ODOO,
            'runbot_static': self.tmp,
            'volumes': {
                self.build: {'bind': '/data/build', 'mode': 'rw'},
                self.log: {'bind': '/data/buildlogs.txt', 'mode': 'rw'},
                self.src: {'bind': '/data/build/src', 'mode': 'ro'},
            },
        }
        os.makedirs(os.path.join(spec['root'], 'containers'), exist_ok=True)
        s = sc.Sim(spec)
        rc = sc.Shell(s).run_list(sc.parse(sc.tokenize(script)))
        s.log_file.close()
        with open(self.log) as f:
            return rc, f.read()

    def test_shell_operators(self):
        _rc, out = self.sim('echo a && false && echo b ; echo c || echo d ; false || echo e ; if [ -f nope ]; then echo f; else echo g; fi')
        self.assertEqual(out.split(), ['a', 'c', 'e', 'g'])

    def test_exit_status_and_touch(self):
        self.sim('cd /data/build;touch start-c1;false ; echo $? > /data/build/logs/rc.txt;touch end-c1')
        self.assertTrue(os.path.exists(os.path.join(self.build, 'end-c1')))
        with open(os.path.join(self.build, 'logs', 'rc.txt')) as f:
            self.assertEqual(f.read().strip(), '1')

    def test_fake_odoo_install_and_tests(self):
        _rc, out = self.sim('python3 src/odoo-bin --addons-path src -d db1 -i mod_a --test-enable --test-tags -post_install --stop-after-init')
        self.assertIn('Loading module mod_a', out)
        self.assertIn('FAIL: TestA.test_ko', out)
        self.assertIn('AssertionError: 1 != 2', out)
        self.assertNotIn('TestPost.test_post', out)  # post_install excluded by the tags
        self.assertIn("1 failed, 0 error(s) of 2 tests when loading database 'db1'", out)
        self.assertIn('Modules loaded.', out)
        self.assertIn('Initiating shutdown', out)

    def test_fake_odoo_post_install_on_restored_db(self):
        self.sim('python3 src/odoo-bin --addons-path src -d db2 -i mod_a --stop-after-init')
        _rc, out = self.sim('python3 src/odoo-bin --addons-path src -d db2 --test-enable --test-tags /mod_a:TestPost --stop-after-init')
        self.assertIn('Starting TestPost.test_post', out)
        self.assertIn('0 failed, 0 error(s) of 1 tests', out)

    def test_zero_tests_is_a_warning(self):
        self.sim('python3 src/odoo-bin --addons-path src -d db3 -i mod_a --stop-after-init')
        _rc, out = self.sim('python3 src/odoo-bin --addons-path src -d db3 --test-tags :Nope.test_x --stop-after-init')
        self.assertRegex(out, r'WARNING db3 odoo.tests.result: 0 failed, 0 error\(s\) of 0 tests')

    def test_syntax_error_traceback(self):
        self.write('mod_a/broken.py', 'def f(:\n    pass\n')
        _rc, out = self.sim('python3 src/odoo-bin --addons-path src -d db4 -i mod_a --stop-after-init')
        self.assertIn('Traceback (most recent call last):', out)
        self.assertIn('SyntaxError', out)
        self.assertNotIn('Modules loaded.', out)


if __name__ == '__main__':
    unittest.main()
