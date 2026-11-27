#!/usr/bin/env python3
"""Simulated build container for psx_runbot_sim.

Started by the fake Docker client (fake_docker.FakeContainers.run) instead of a
real ``docker run``. It receives the exact command runbot built for the
container (container.py::_docker_run) and interprets it with a tiny shell:

    exec &>> /data/buildlogs.txt ;cd /data/build;touch start-X;<cmd>;cd /data/build;touch end-X

Container paths are mapped to host paths using the volumes runbot asked for
(/data/build -> build dir, /data/build/<repo> -> exported sources, ...).

Programs are simulated:
  * ``python3 <repo>/odoo-bin ...``: a fake Odoo that reads the *real* exported
    module sources (manifests, test files) and writes Odoo-formatted text logs
    plus the JSON log runbot reads (logs/<step>_logs.json).
  * ``pre-commit run``: runs a few real checks (whitespace, end of file, yaml,
    xml, python syntax) on the exported sources.
  * pg_dump / createdb / psql / zip / unzip / wget / cp / mv / mkdir / rm /
    echo / touch / cd / test / if-then-else: enough for runbot's dump and
    restore commands.

Scenario annotations, written as comments in the client test/model code:
    # sim: fail [message]        the test method fails (AssertionError)
    # sim: error [Exc: message]  the test method errors
    # sim: flaky                 fails the first time this test source runs, passes after
    # sim: warning [message]     a WARNING line is logged while running the test
    # sim: hang                  the process hangs (use the trainer clock skip for a timeout)
    # sim: oom                   the container is OOM killed while running the test
    # sim: slow <seconds>        the test takes <seconds> more seconds

Real (not annotated) problems also detected:
    Python syntax errors in installed modules -> install Traceback
    malformed XML data files                  -> install ParseError Traceback
    model with _name but no _description      -> WARNING line (as Odoo does)

Stdlib only: runs with the interpreter of the process that started it.
"""
import ast
import datetime
import glob
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import signal
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

PID = 1  # pid inside a fresh container, as Odoo would print it

# --------------------------------------------------------------------------
# Spec, mounts and output
# --------------------------------------------------------------------------


class Sim:
    def __init__(self, spec):
        self.spec = spec
        self.name = spec['name']
        self.root = spec['root']
        self.speed = float(spec.get('step_seconds', 6))
        self.mounts = []  # (container_path, host_path, mode)
        for host, bind in (spec.get('volumes') or {}).items():
            self.mounts.append((bind['bind'].rstrip('/') or '/', host, bind.get('mode', 'rw')))
        self.mounts.sort(key=lambda m: len(m[0]), reverse=True)
        self.tmp = os.path.join(self.root, 'containers', self.name + '.tmp')
        os.makedirs(self.tmp, exist_ok=True)
        self.mounts.append(('/tmp', self.tmp, 'rw'))
        self.mounts.sort(key=lambda m: len(m[0]), reverse=True)
        self.cwd = '/'
        self.last_rc = 0
        self.log_file = open(self.host('/data/buildlogs.txt'), 'a', encoding='utf-8')
        self.odoo_path = spec.get('odoo_path')
        self.static_root = spec.get('runbot_static')

    # path mapping --------------------------------------------------------
    def abspath(self, path):
        if not path.startswith('/'):
            path = os.path.normpath(os.path.join(self.cwd, path))
        return os.path.normpath(path)

    def host(self, path):
        path = self.abspath(path)
        for cpath, hpath, _mode in self.mounts:
            if path == cpath or path.startswith(cpath.rstrip('/') + '/'):
                rest = path[len(cpath):].lstrip('/')
                return os.path.join(hpath, rest) if rest else hpath
        # unmapped container path: keep it inside the container tmp dir
        return os.path.join(self.tmp, 'rootfs', path.lstrip('/'))

    def container_path(self, host_path):
        best = None
        for cpath, hpath, _mode in self.mounts:
            if host_path == hpath or host_path.startswith(hpath.rstrip('/') + '/'):
                if best is None or len(hpath) > len(best[1]):
                    best = (cpath, hpath)
        if not best:
            return host_path
        rest = host_path[len(best[1]):].lstrip('/')
        return best[0].rstrip('/') + ('/' + rest if rest else '')

    # output -------------------------------------------------------------
    def out(self, text=''):
        self.log_file.write(text + '\n')
        self.log_file.flush()

    def pause(self, seconds):
        if seconds > 0:
            time.sleep(seconds)

    # state shared with the fake docker client ---------------------------
    def set_state(self, **values):
        path = os.path.join(self.root, 'containers', self.name + '.state.json')
        state = {}
        if os.path.exists(path):
            with open(path) as f:
                state = json.load(f)
        state.update(values)
        with open(path, 'w') as f:
            json.dump(state, f)


# --------------------------------------------------------------------------
# Mini shell
# --------------------------------------------------------------------------

OPERATORS = {';', '&&', '||', '|'}


def tokenize(script):
    lex = shlex.shlex(script, posix=True, punctuation_chars=';&|<>')
    lex.whitespace_split = True
    lex.commenters = ''
    tokens = []
    for tok in lex:
        tokens.append(tok)
    return tokens


def parse(tokens):
    """Return a list of (operator_before, node). node is a simple command
    (list of words) or ('if', cond_list, then_list, else_list)."""
    pos = 0
    n = len(tokens)

    def parse_list(stop_words):
        nonlocal pos
        items = []
        op = ';'
        while pos < n:
            tok = tokens[pos]
            if tok in OPERATORS:
                op = tok
                pos += 1
                continue
            if tok in stop_words:  # then / else / fi only count at command start
                break
            if tok == 'if':
                pos += 1
                cond = parse_list({'then'})
                pos += 1
                then = parse_list({'else', 'fi'})
                other = []
                if pos < n and tokens[pos] == 'else':
                    pos += 1
                    other = parse_list({'fi'})
                pos += 1
                items.append((op, ('if', cond, then, other)))
                op = ';'
                continue
            words = []
            while pos < n and tokens[pos] not in OPERATORS:
                words.append(tokens[pos])
                pos += 1
            items.append((op, words))
            op = ';'
        return items

    return parse_list(set())


class Shell:
    def __init__(self, sim):
        self.sim = sim

    def run_list(self, items):
        rc = 0
        for op, node in items:
            if op == '&&' and rc != 0:
                continue
            if op == '||' and rc == 0:
                continue
            if isinstance(node, tuple) and node[0] == 'if':
                _tag, cond, then, other = node
                crc = self.run_list(cond)
                branch = then if crc == 0 else other
                rc = self.run_list(branch) if branch else 0
            else:
                rc = self.run_command(node)
            self.sim.last_rc = rc
        return rc

    def run_command(self, words):
        sim = self.sim
        words = [w.replace('$?', str(sim.last_rc)) for w in words]
        # redirections
        out_path, append, in_path = None, False, None
        clean = []
        i = 0
        while i < len(words):
            w = words[i]
            if w in ('>', '>>') and i + 1 < len(words):
                out_path, append = words[i + 1], w == '>>'
                i += 2
                continue
            if w == '<' and i + 1 < len(words):
                in_path = words[i + 1]
                i += 2
                continue
            if w == '&>>' or w == '&>':
                i += 2
                continue
            clean.append(w)
            i += 1
        if not clean:
            return 0
        prog = clean[0]
        args = clean[1:]
        captured = []
        sink = (lambda text='': captured.append(text)) if out_path else sim.out
        handler = BUILTINS.get(os.path.basename(prog))
        if handler is None and re.match(r'^python[\d.]*$', os.path.basename(prog)):
            handler = cmd_python
        if handler is None:
            sink(f'{prog}: command simulated as a no-op by psx_runbot_sim')
            rc = 0
        else:
            rc = handler(sim, args, sink, in_path)
        if out_path:
            target = sim.host(out_path)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, 'a' if append else 'w', encoding='utf-8') as f:
                if captured:
                    f.write('\n'.join(captured) + '\n')
        return rc


# --------------------------------------------------------------------------
# Builtins
# --------------------------------------------------------------------------

def cmd_true(sim, args, out, _in):
    return 0


def cmd_false(sim, args, out, _in):
    return 1


def cmd_cd(sim, args, out, _in):
    target = sim.abspath(args[0] if args else '/')
    if not os.path.isdir(sim.host(target)):
        out(f'bash: cd: {args[0]}: No such file or directory')
        return 1
    sim.cwd = target
    return 0


def cmd_touch(sim, args, out, _in):
    for a in args:
        if a.startswith('-'):
            continue
        p = sim.host(a)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'a'):
            os.utime(p)
    return 0


def cmd_echo(sim, args, out, _in):
    out(' '.join(a for a in args if a not in ('-e', '-n')))
    return 0


def cmd_mkdir(sim, args, out, _in):
    parents = '-p' in args
    for a in args:
        if a.startswith('-'):
            continue
        p = sim.host(a)
        if os.path.exists(p) and not parents:
            out(f"mkdir: cannot create directory '{a}': File exists")
            return 1
        os.makedirs(p, exist_ok=True)
    return 0


def cmd_rm(sim, args, out, _in):
    for a in args:
        if a.startswith('-'):
            continue
        p = sim.host(a)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p):
            os.remove(p)
    return 0


def _expand(sim, pattern):
    host_pattern = sim.host(pattern)
    matches = sorted(glob.glob(host_pattern))
    return matches


def cmd_mv(sim, args, out, _in):
    args = [a for a in args if not a.startswith('-')]
    if len(args) < 2:
        return 1
    dest = sim.host(args[-1])
    sources = []
    for a in args[:-1]:
        sources += _expand(sim, a)
    if not sources:
        out(f"mv: cannot stat '{args[0]}': No such file or directory")
        return 1
    os.makedirs(dest if len(sources) > 1 or args[-1].endswith('/') else os.path.dirname(dest), exist_ok=True)
    for s in sources:
        target = os.path.join(dest, os.path.basename(s)) if os.path.isdir(dest) else dest
        shutil.move(s, target)
    return 0


def cmd_cp(sim, args, out, _in):
    files = [a for a in args if not a.startswith('-')]
    if len(files) < 2:
        return 1
    src, dest = sim.host(files[0]), sim.host(files[1])
    if not os.path.exists(src):
        out(f"cp: cannot stat '{files[0]}': No such file or directory")
        return 1
    if os.path.isdir(src):
        if os.path.isdir(dest):
            dest = os.path.join(dest, os.path.basename(src.rstrip('/')))
        shutil.copytree(src, dest, symlinks=True, dirs_exist_ok=True)
    else:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src, dest)
    return 0


def cmd_test(sim, args, out, _in):
    args = [a for a in args if a != ']']
    if len(args) == 2 and args[0] == '-f':
        return 0 if os.path.isfile(sim.host(args[1])) else 1
    if len(args) == 2 and args[0] == '-d':
        return 0 if os.path.isdir(sim.host(args[1])) else 1
    if len(args) == 2 and args[0] == '-e':
        return 0 if os.path.exists(sim.host(args[1])) else 1
    return 0


# --- fake databases (createdb / psql / pg_dump) -----------------------------

def _db_file(sim, dbname):
    d = os.path.join(sim.root, 'fakedb')
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, re.sub(r'[^\w.-]', '_', dbname) + '.json')


def db_load(sim, dbname):
    p = _db_file(sim, dbname)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return None


def db_save(sim, dbname, data):
    with open(_db_file(sim, dbname), 'w') as f:
        json.dump(data, f)


def cmd_createdb(sim, args, out, _in):
    names = [a for a in args if not a.startswith('-')]
    if '-T' in args:
        names = [a for a in names if a != args[args.index('-T') + 1]]
    if not names:
        return 1
    if db_load(sim, names[0]) is not None:
        out(f'createdb: error: database creation failed: ERROR:  database "{names[0]}" already exists')
        return 1
    db_save(sim, names[0], {'modules': []})
    return 0


def cmd_psql(sim, args, out, in_path):
    dbname = None
    for i, a in enumerate(args):
        if a == '-d' and i + 1 < len(args):
            dbname = args[i + 1]
    if dbname is None:
        positional = [a for i, a in enumerate(args) if not a.startswith('-') and (i == 0 or args[i - 1] not in ('-c', '-d'))]
        dbname = positional[0] if positional else None
    if in_path:  # restore a dump
        p = sim.host(in_path)
        data = {'modules': []}
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                for line in f:
                    if line.startswith('-- psx-sim-db: '):
                        data = json.loads(line[len('-- psx-sim-db: '):])
                        break
        db_save(sim, dbname, data)
        return 0
    if '-c' in args:
        query = args[args.index('-c') + 1]
        db = db_load(sim, dbname) or {'modules': []}
        if 'ir_module_module' in query:
            for m in db.get('modules', []):
                out(m)
        elif query.strip().upper().startswith('ANALYZE'):
            out('ANALYZE') if '-q' not in args else None
    return 0


def cmd_pg_dump(sim, args, out, _in):
    names = [a for a in args if not a.startswith('-')]
    db = db_load(sim, names[0]) if names else None
    if db is None:
        print_err = f'pg_dump: error: connection to server on socket "/var/run/postgresql/.s.PGSQL.5432" failed: FATAL:  database "{names[0] if names else ""}" does not exist'
        out(print_err)
        return 1
    out('--')
    out('-- PostgreSQL database dump')
    out('--')
    out('-- psx-sim-db: ' + json.dumps(db))
    out('-- (simulated dump: psx_runbot_sim does not create real databases)')
    return 0


def cmd_zip(sim, args, out, _in):
    move = any(a.startswith('-') and 'm' in a for a in args)
    files = [a for a in args if not a.startswith('-')]
    if not files:
        return 1
    zip_path = sim.host(files[0])
    entries = []
    for pattern in files[1:]:
        entries += _expand(sim, pattern)
    os.makedirs(os.path.dirname(zip_path), exist_ok=True)
    base = sim.host(sim.cwd)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for e in entries:
            if os.path.isdir(e):
                for dirpath, _dirs, fnames in os.walk(e):
                    zf.write(dirpath, os.path.relpath(dirpath, base) + '/')
                    for fn in fnames:
                        fp = os.path.join(dirpath, fn)
                        zf.write(fp, os.path.relpath(fp, base))
            else:
                zf.write(e, os.path.relpath(e, base))
    if move:
        for e in entries:
            if os.path.isdir(e):
                shutil.rmtree(e, ignore_errors=True)
            elif os.path.exists(e):
                os.remove(e)
    return 0


def cmd_unzip(sim, args, out, _in):
    files = [a for a in args if not a.startswith('-')]
    if not files:
        return 1
    zp = sim.host(files[0])
    if not os.path.exists(zp):
        out(f'unzip:  cannot find or open {files[0]}, {files[0]}.zip or {files[0]}.ZIP.')
        return 9
    with zipfile.ZipFile(zp) as zf:
        zf.extractall(sim.host(sim.cwd))
    return 0


def cmd_wget(sim, args, out, _in):
    urls = [a for a in args if not a.startswith('-')]
    if not urls:
        return 1
    url = urls[0]
    fname = url.split('/')[-1]
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    out(f'--{now}--  {url}')
    m = re.search(r'/runbot/static/(build/.+)$', url)
    src = os.path.join(sim.static_root, m.group(1)) if (m and sim.static_root) else None
    host = re.sub(r'^https?://([^/]+)/.*$', r'\1', url)
    out(f'Resolving {host.split(":")[0]} ({host.split(":")[0]})... 127.0.0.1')
    out(f'Connecting to {host.split(":")[0]} ({host.split(":")[0]})|127.0.0.1|:80... connected.')
    out('HTTP request sent, awaiting response... ' + ('200 OK' if src and os.path.exists(src) else '404 Not Found'))
    if not (src and os.path.exists(src)):
        out(f'{now} ERROR 404: Not Found.')
        return 8
    size = os.path.getsize(src)
    out(f'Length: {size} ({size // 1024}K) [application/zip]')
    out(f"Saving to: '{fname}'")
    shutil.copy2(src, os.path.join(sim.host(sim.cwd), fname))
    out('')
    out(f"{now} (42.0 MB/s) - '{fname}' saved [{size}/{size}]")
    return 0


def cmd_git(sim, args, out, _in):
    return 0  # pre-commit preparation (git init/add/commit) in a scratch copy


def cmd_pip(sim, args, out, _in):
    req = None
    if '-r' in args:
        req = args[args.index('-r') + 1]
    reqs = []
    if req and os.path.exists(sim.host(req)):
        with open(sim.host(req), encoding='utf-8') as f:
            reqs = [l.strip() for l in f if l.strip() and not l.startswith('#')]
    for r in reqs:
        name = re.split(r'[=<>~;\s]', r)[0]
        out(f'Requirement already satisfied: {name} in /usr/lib/python3/dist-packages ({r.split("==")[-1] if "==" in r else "1.0"})')
    return 0


def cmd_precommit(sim, args, out, _in):
    return PreCommit(sim).run(args, out)


def cmd_python(sim, args, out, _in):
    # python3 -m pip ..., python3 -m coverage run ... odoo-bin ..., python3 <repo>/odoo-bin ...
    if args[:2] == ['-m', 'pip']:
        return cmd_pip(sim, args[2:], out, _in)
    coverage = False
    if args[:3] == ['-m', 'coverage', 'run']:
        coverage = True
        args = args[3:]
        while args and args[0].startswith('-'):
            if args[0] in ('--source', '--omit', '--include', '--rcfile', '--data-file') and len(args) > 1:
                args = args[2:]
            else:
                args = args[1:]
    elif args[:3] == ['-m', 'coverage', 'xml'] or args[:3] == ['-m', 'coverage', 'html'] or args[:2] == ['-m', 'coverage']:
        out('Wrote coverage report (simulated by psx_runbot_sim)')
        return 0
    if args and (args[0].endswith('odoo-bin') or args[0].endswith('openerp-server')):
        return FakeOdoo(sim, args[1:], coverage=coverage).run()
    out(f'python3 {" ".join(args)}: simulated as a no-op by psx_runbot_sim')
    return 0


BUILTINS = {
    'true': cmd_true, 'false': cmd_false, ':': cmd_true,
    'cd': cmd_cd, 'touch': cmd_touch, 'echo': cmd_echo, 'mkdir': cmd_mkdir,
    'rm': cmd_rm, 'mv': cmd_mv, 'cp': cmd_cp, 'test': cmd_test, '[': cmd_test,
    'createdb': cmd_createdb, 'psql': cmd_psql, 'pg_dump': cmd_pg_dump,
    'zip': cmd_zip, 'unzip': cmd_unzip, 'wget': cmd_wget, 'git': cmd_git,
    'pip': cmd_pip, 'pip3': cmd_pip, 'pre-commit': cmd_precommit,
    'sleep': lambda sim, args, out, _in: (time.sleep(min(float(args[0]), 5)) if args else None) or 0,
}


# --------------------------------------------------------------------------
# Source analysis helpers
# --------------------------------------------------------------------------

ANNOTATION_RE = re.compile(r'#\s*sim:\s*(fail|error|flaky|warning|hang|oom|slow)\b\s*(.*)$')


def read_manifest(path):
    try:
        with open(path, encoding='utf-8') as f:
            return ast.literal_eval(f.read())
    except Exception:
        return {}


class TestMethod:
    def __init__(self, module, file_path, rel_module_path, klass, method, lineno, tags, annotations, source_lines):
        self.module = module
        self.file_path = file_path
        self.rel_module_path = rel_module_path  # tests/test_x.py
        self.klass = klass
        self.method = method
        self.lineno = lineno
        self.tags = tags
        self.annotations = annotations  # list of (kind, arg, lineno)
        self.source_lines = source_lines

    @property
    def python_module(self):
        return f"odoo.addons.{self.module}.{self.rel_module_path[:-3].replace('/', '.')}"


def _decorator_tags(node):
    include, exclude = set(), set()
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and getattr(dec.func, 'id', getattr(dec.func, 'attr', None)) == 'tagged':
            for a in dec.args:
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    if a.value.startswith('-'):
                        exclude.add(a.value[1:])
                    else:
                        include.add(a.value)
    return include, exclude


def discover_tests(module, module_dir):
    """Statically list test methods of a module, with Odoo tag semantics."""
    tests = []
    tests_dir = os.path.join(module_dir, 'tests')
    if not os.path.isdir(tests_dir):
        return tests
    imported = None
    init = os.path.join(tests_dir, '__init__.py')
    if os.path.exists(init):
        with open(init, encoding='utf-8') as f:
            imported = set(re.findall(r'\b(test_\w+)', f.read()))
    for file_path in sorted(glob.glob(os.path.join(tests_dir, 'test_*.py'))):
        base = os.path.basename(file_path)[:-3]
        if imported is not None and base not in imported:
            continue
        with open(file_path, encoding='utf-8') as f:
            source = f.read()
        lines = source.split('\n')
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        class_tags = {}
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            tags = {'standard', 'at_install'}
            for base_node in node.bases:
                base_name = getattr(base_node, 'id', None)
                if base_name in class_tags:
                    tags = set(class_tags[base_name])
            inc, exc = _decorator_tags(node)
            tags = (tags | inc) - exc
            class_tags[node.name] = tags
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith('test'):
                    annotations = []
                    end = getattr(item, 'end_lineno', item.lineno)
                    for ln in range(item.lineno, end + 1):
                        m = ANNOTATION_RE.search(lines[ln - 1])
                        if m:
                            annotations.append((m.group(1), m.group(2).strip(), ln))
                    tests.append(TestMethod(module, file_path, f'tests/{base}.py', node.name, item.name,
                                            item.lineno, tags, annotations, lines))
    return tests


def load_tags_selector(odoo_path):
    """Load odoo/tests/tag_selector.py from the Odoo sources the simulator runs on,
    so that test tag selection uses Odoo's own code."""
    src_path = os.path.join(odoo_path or '', 'odoo', 'tests', 'tag_selector.py')
    if not os.path.exists(src_path):
        return None
    with open(src_path, encoding='utf-8') as f:
        source = f.read()
    source = source.replace('from odoo.tools.misc import OrderedSet', '')

    class OrderedSet(dict):
        def add(self, v):
            self[v] = None

    namespace = {'__name__': 'sim_tag_selector', 'OrderedSet': OrderedSet}
    exec(compile(source, src_path, 'exec'), namespace)
    return namespace['TagsSelector']


# --------------------------------------------------------------------------
# Fake Odoo
# --------------------------------------------------------------------------

LOG_SOURCES = {
    # (logger, first word of message or None): (path, function, line) in Odoo 19 sources
    ('odoo.modules.loading', None): ('/data/build/odoo/odoo/modules/loading.py', 'load_modules', 319),
    ('odoo.modules.loading', 'Modules'): ('/data/build/odoo/odoo/modules/loading.py', 'load_modules', 584),
    ('odoo.service.server', None): ('/data/build/odoo/odoo/service/server.py', 'preload_registries', 1609),
    ('odoo.tests.result', None): ('/data/build/odoo/odoo/service/server.py', 'run', 725),
    ('odoo.tests.stats', None): ('/data/build/odoo/odoo/tests/result.py', 'log_stats', 269),
    ('odoo.models', None): ('/data/build/odoo/odoo/orm/model_classes.py', '_check_model', 180),
    ('odoo.modules.registry', None): ('/data/build/odoo/odoo/modules/registry.py', 'new', 129),
    ('odoo.service.db', None): ('/data/build/odoo/odoo/service/db.py', '_create_empty_database', 120),
}


class SimKilled(Exception):
    pass


class FakeOdoo:
    def __init__(self, sim, args, coverage=False):
        self.sim = sim
        self.args = args
        self.coverage = coverage
        self.opts = self.parse_args(args)
        self.db = self.opts.get('database') or ''
        self.json_log = None
        self.errors = 0
        self.failures = 0
        self.tests_run = 0
        self.queries = random.randint(3000, 9000)
        self.start = time.time()
        self.TagsSelector = load_tags_selector(sim.odoo_path)

    def parse_args(self, args):
        opts = {'init': [], 'update': [], 'test_tags': None, 'test_enable': False}
        i = 0
        while i < len(args):
            a = args[i]
            nxt = args[i + 1] if i + 1 < len(args) else None
            if a in ('-d', '--database'):
                opts['database'] = nxt
                i += 2
                continue
            if a.startswith('--database='):
                opts['database'] = a.split('=', 1)[1]
            elif a in ('-i', '--init'):
                opts['init'] = [m for m in nxt.split(',') if m]
                i += 2
                continue
            elif a in ('-u', '--update'):
                opts['update'] = [m for m in nxt.split(',') if m]
                i += 2
                continue
            elif a == '--addons-path':
                opts['addons_path'] = nxt.split(',')
                i += 2
                continue
            elif a == '--test-tags':
                opts['test_tags'] = nxt
                i += 2
                continue
            elif a == '--test-enable':
                opts['test_enable'] = True
            elif a == '--stop-after-init':
                opts['stop'] = True
            i += 1
        if opts['test_tags'] is not None:
            opts['test_enable'] = True
        return opts

    # logging ---------------------------------------------------------------
    def setup_json_log(self):
        rc_path = None
        for cpath, hpath, _m in self.sim.mounts:
            if cpath.endswith('/.odoorc'):
                rc_path = hpath
        log_config = None
        if rc_path and os.path.exists(rc_path):
            with open(rc_path, encoding='utf-8') as f:
                m = re.search(r'^log_config\s*=\s*(.+)$', f.read(), re.M)
                if m:
                    log_config = m.group(1).strip()
        if not log_config:
            return
        cfg_host = self.sim.host(log_config)
        if not os.path.exists(cfg_host):
            return
        with open(cfg_host, encoding='utf-8') as f:
            cfg = json.load(f)
        filename = cfg.get('handlers', {}).get('runbot', {}).get('filename')
        if filename:
            path = self.sim.host(filename if filename.startswith('/') else '/data/build/' + filename)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.json_log = open(path, 'a', encoding='utf-8')

    def log(self, level, logger, message, db=True, test=None, exc_info=None, runbot=False, path='', func='', lineno=0):
        now = datetime.datetime.now()
        stamp = now.strftime('%Y-%m-%d %H:%M:%S,') + '%03d' % (now.microsecond // 1000)
        dbname = self.db if db else '?'
        text = f'{stamp} {PID} {level} {dbname} {logger}: {message}'
        if exc_info:
            text += '\n' + exc_info
        self.sim.out(text)
        levelno = {'DEBUG': 10, 'INFO': 20, 'WARNING': 30, 'ERROR': 40, 'CRITICAL': 50}[level]
        if self.json_log and (levelno >= 30 or runbot):
            known = LOG_SOURCES.get((logger, message.split(' ', 1)[0])) or LOG_SOURCES.get((logger, None)) or ('', 'log', 1)
            if logger.startswith('odoo.addons.') and not path:
                known = (f"/data/build/odoo/odoo/tests/result.py", 'log', 230)
            record = {
                'dbname': dbname, 'name': logger, 'levelname': level,
                'pathname': path or known[0] or f'/data/build/odoo/{logger.replace(".", "/")}.py',
                'funcName': func or known[1], 'lineno': lineno or known[2],
                'created': now.timestamp(), 'message': message,
            }
            if test:
                record['test'] = test
            if exc_info:
                record['exc_info'] = exc_info
            self.json_log.write(json.dumps(record) + '\n')
            self.json_log.flush()

    def tick(self, factor=1.0):
        self.sim.pause(self.sim.speed * factor * random.uniform(0.7, 1.3))

    # module discovery ------------------------------------------------------
    def discover_modules(self):
        modules = {}
        for cpath in self.opts.get('addons_path') or []:
            hpath = self.sim.host(cpath if cpath.startswith('/') else '/data/build/' + cpath)
            for manifest in sorted(glob.glob(os.path.join(hpath, '*', '__manifest__.py'))):
                mdir = os.path.dirname(manifest)
                name = os.path.basename(mdir)
                if name not in modules:
                    modules[name] = {'dir': mdir, 'manifest': read_manifest(manifest), 'cpath': cpath}
        return modules

    def closure(self, names, modules):
        result, todo, missing = [], list(names), []
        seen = set()

        def visit(name):
            if name in seen:
                return
            seen.add(name)
            info = modules.get(name)
            if not info:
                missing.append(name)
                return
            for dep in info['manifest'].get('depends', []) or ['base']:
                if dep != name:
                    visit(dep)
            result.append(name)

        if 'base' in modules:
            visit('base')
        for n in todo:
            visit(n)
        return result, missing

    # main ------------------------------------------------------------------
    def run(self):
        sim = self.sim
        self.setup_json_log()
        modules = self.discover_modules()
        addons_paths = [sim.abspath(p if p.startswith('/') else '/data/build/' + p) for p in (self.opts.get('addons_path') or [])]
        self.log('INFO', 'odoo', 'Odoo version 19.0-20261101', db=False)
        self.log('INFO', 'odoo', f'Using configuration file at /home/{os.environ.get("USER", "odoo")}/.odoorc', db=False)
        self.log('INFO', 'odoo', f'addons paths: {addons_paths!r}', db=False)
        self.log('INFO', 'odoo', 'database: odoo@default:default', db=False)
        db_state = db_load(sim, self.db)
        new_db = db_state is None
        if new_db:
            self.log('INFO', 'odoo.service.db', f'Create database `{self.db}`.', db=False)
            db_state = {'modules': []}
        try:
            return self.load(modules, db_state, new_db)
        except SimKilled as e:  # OOM: odoo is killed, the shell around it goes on
            return e.args[0]

    def load(self, modules, db_state, new_db):
        sim = self.sim
        installed = list(db_state.get('modules', []))
        to_install, missing = self.closure(self.opts['init'] or (['base'] if new_db else []), modules)
        to_install = [m for m in to_install if m not in installed]
        self.log('INFO', 'odoo.modules.loading', 'loading 1 modules...')
        self.log('INFO', 'odoo.modules.loading', '1 modules loaded in 0.01s, 0 queries (+0 extra)', runbot=True)
        if self.opts['init']:
            self.log('INFO', 'odoo.modules.loading', 'updating modules list')
        if missing:
            # odoo/addons/base/models/ir_module.py::Module._state_update (button_install) refuses it
            requester = next((name for name in to_install if set(modules.get(name, {}).get('manifest', {}).get('depends', [])) & set(missing)), '?')
            dep = next(d for d in modules[requester]['manifest']['depends'] if d in missing) if requester in modules else missing[0]
            tb = (
                'Traceback (most recent call last):\n'
                '  File "/data/build/odoo/odoo/service/server.py", line 1404, in preload_registries\n'
                "    registry = Registry.new(dbname, update_module=update_module, install_modules=config['init'], upgrade_modules=config['update'], reinit_modules=config['reinit'])\n"
                '  File "/data/build/odoo/odoo/modules/loading.py", line 371, in load_modules\n'
                '    modules.button_install()\n'
                '  File "/data/build/odoo/odoo/addons/base/models/ir_module.py", line 392, in _state_update\n'
                '    raise UserError(_(\n'
                f'odoo.exceptions.UserError: You try to install module "{requester}" that depends on module "{dep}".\n'
                'But the latter module is not available in your system.'
            )
            self.log('CRITICAL', 'odoo.service.server', f'Failed to initialize database `{self.db}`.', exc_info=tb)
            self.log('INFO', 'odoo.service.server', 'Initiating shutdown')
            self.log('INFO', 'odoo.service.server', 'Hit CTRL-C again or send a second signal to force the shutdown.')
            return 255
        all_modules = installed + to_install
        self.log('INFO', 'odoo.modules.loading', f'loading {len(all_modules)} modules...')
        selector = self.make_selector()
        at_install_selector = self.make_selector('at_install')
        post_install_selector = self.make_selector('post_install')
        tests_by_module = {m: discover_tests(m, modules[m]['dir']) for m in all_modules if m in modules}

        # time budget: the whole step lasts about step_seconds
        n_tests = 0
        if self.opts['test_enable']:
            for name in all_modules:
                for t in tests_by_module.get(name, []):
                    if (name in to_install and self.select(t, selector, at_install_selector)) or self.select(t, selector, post_install_selector):
                        n_tests += 1
        self.per_test = min(0.5, self.sim.speed * 0.5 / max(n_tests, 1))
        # install modules one by one (real syntax / xml checks)
        per_module = self.sim.speed * 0.4 / max(len(to_install), 1)
        for name in to_install:
            info = modules[name]
            problem = self.check_module(name, info)
            self.log('INFO', 'odoo.modules.loading', f'Loading module {name} ({all_modules.index(name) + 1}/{len(all_modules)})')
            if problem:
                self.install_failure(name, info, problem)
                return 255
            for warning_logger, warning in self.module_warnings(name, info):
                self.log('WARNING', warning_logger, warning)
            self.sim.pause(per_module)
            self.log('INFO', 'odoo.modules.registry', f'module {name}: creating or updating database tables')
            if self.opts['test_enable']:
                tests = [t for t in tests_by_module.get(name, []) if self.select(t, selector, at_install_selector)]
                if tests:
                    self.run_tests(tests, 'at_install')
        db_state['modules'] = all_modules
        db_save(sim, self.db, db_state)
        self.write_filestore()
        self.log('INFO', 'odoo.modules.loading', f'{len(all_modules)} modules loaded in {time.time() - self.start:.2f}s, {self.queries} queries (+{random.randint(0, 300)} extra)', runbot=True)
        self.log('INFO', 'odoo.modules.loading', 'Modules loaded.')
        self.log('INFO', 'odoo.registry', f'Registry loaded in {time.time() - self.start:.3f}s')
        if self.opts['test_enable']:
            post = []
            for name in all_modules:
                post += [t for t in tests_by_module.get(name, []) if self.select(t, selector, post_install_selector)]
            if post:
                self.log('INFO', 'odoo.service.server', 'Starting post tests')
                t0 = time.time()
                self.run_tests(post, 'post_install')
                self.log('INFO', 'odoo.service.server', f'{len(post)} post-tests in {time.time() - t0:.2f}s, {random.randint(200, 2000)} queries')
            report = f'{self.failures} failed, {self.errors} error(s) of {self.tests_run} tests'
            if self.failures or self.errors:
                self.log('ERROR', 'odoo.tests.result', f"{report} when loading database '{self.db}'")
            elif not self.tests_run:
                self.log('WARNING', 'odoo.tests.result', f"{report} when loading database '{self.db}'")
            else:
                self.log('INFO', 'odoo.tests.result', f"{report} when loading database '{self.db}'")
        self.log('INFO', 'odoo.service.server', 'Initiating shutdown')
        self.log('INFO', 'odoo.service.server', 'Hit CTRL-C again or send a second signal to force the shutdown.')
        self.log('INFO', 'odoo.sql_db', 'ConnectionPool(read/write;used=0/count=0/max=64): Closed 2 connections ')
        return 1 if (self.failures or self.errors) else 0

    def write_filestore(self):
        """Odoo stores attachments (compiled assets, images) in the filestore;
        runbot's dump and restore commands expect it to exist and be non-empty."""
        base = self.sim.host(f'/data/build/datadir/filestore/{self.db}')
        for i in range(3):
            digest = hashlib.sha1(f'{self.db}-{i}'.encode()).hexdigest()
            path = os.path.join(base, digest[:2], digest)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not os.path.exists(path):
                with open(path, 'w') as f:
                    f.write(f'/* simulated attachment {i} */\n')

    # checks ----------------------------------------------------------------
    def check_module(self, name, info):
        mdir = info['dir']
        for dirpath, _dirs, files in os.walk(mdir):
            for fn in sorted(files):
                fp = os.path.join(dirpath, fn)
                if fn.endswith('.py'):
                    with open(fp, encoding='utf-8', errors='replace') as f:
                        src = f.read()
                    try:
                        compile(src, fp, 'exec')
                    except SyntaxError as e:
                        return ('syntax', fp, e)
        for data_file in (info['manifest'].get('data') or []):
            fp = os.path.join(mdir, data_file)
            if data_file.endswith('.xml') and os.path.exists(fp):
                try:
                    ET.parse(fp)
                except ET.ParseError as e:
                    return ('xml', fp, e)
        return None

    def module_warnings(self, name, info):
        for dirpath, _dirs, files in os.walk(os.path.join(info['dir'], 'models')):
            for fn in sorted(files):
                if not fn.endswith('.py'):
                    continue
                try:
                    with open(os.path.join(dirpath, fn), encoding='utf-8') as f:
                        tree = ast.parse(f.read())
                except (SyntaxError, OSError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef):
                        assigns = {t.id: s.value for s in node.body if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)}
                        if '_name' in assigns and '_description' not in assigns and '_inherit' not in assigns:
                            model = getattr(assigns['_name'], 'value', '?')
                            yield 'odoo.models', f'The model {model} has no _description'

    def install_failure(self, name, info, problem):
        kind, fp, err = problem
        cfp = self.sim.container_path(fp)
        if kind == 'syntax':
            line = (err.text or '').rstrip('\n')
            caret = ' ' * max((err.offset or 1) - 1, 0) + '^'
            tb = (
                'Traceback (most recent call last):\n'
                '  File "/data/build/odoo/odoo/service/server.py", line 1404, in preload_registries\n'
                '    registry = Registry.new(dbname, update_module=update_module, install_modules=config[\'init\'], upgrade_modules=config[\'update\'], reinit_modules=config[\'reinit\'])\n'
                '  File "/data/build/odoo/odoo/modules/loading.py", line 400, in load_modules\n'
                '    load_module_graph(env, graph, update_module=update_module, report=report, models_to_check=models_to_check, install_demo=install_demo)\n'
                '  File "/data/build/odoo/odoo/modules/loading.py", line 162, in load_module_graph\n'
                f'    load_openerp_module(package.name)\n'
                '  File "/data/build/odoo/odoo/modules/module.py", line 473, in load_openerp_module\n'
                "    __import__(qualname)\n"
                f'  File "{cfp}", line {err.lineno}\n'
                f'    {line.strip()}\n'
                f'    {caret}\n'
                f'SyntaxError: {err.msg}'
            )
            self.log('CRITICAL', 'odoo.modules.module', f"Couldn't load module {name}")
            self.log('CRITICAL', 'odoo.modules.module', f'{err.msg} ({os.path.basename(fp)}, line {err.lineno})')
        else:
            tb = (
                'Traceback (most recent call last):\n'
                '  File "/data/build/odoo/odoo/tools/convert.py", line 610, in convert_xml_import\n'
                '    doc = etree.parse(xmlfile)\n'
                '  File "src/lxml/etree.pyx", line 3570, in lxml.etree.parse\n'
                f'lxml.etree.XMLSyntaxError: {err}, line {err.position[0]}, column {err.position[1]}\n'
                '\n'
                'The above exception was the direct cause of the following exception:\n'
                '\n'
                'Traceback (most recent call last):\n'
                '  File "/data/build/odoo/odoo/modules/loading.py", line 77, in load_data\n'
                '    tools.convert_file(env, package.name, filename, idref, mode, noupdate, kind)\n'
                f'odoo.tools.convert.ParseError: while parsing {cfp}:{err.position[0]}, somewhere inside\n'
                f'{err}'
            )
        self.log('ERROR', 'odoo.modules.registry', 'Failed to load registry')
        self.log('CRITICAL', 'odoo.service.server', f'Failed to initialize database `{self.db}`.', exc_info=tb)
        self.log('INFO', 'odoo.service.server', 'Initiating shutdown')
        self.log('INFO', 'odoo.service.server', 'Hit CTRL-C again or send a second signal to force the shutdown.')

    # tests -------------------------------------------------------------------
    def make_selector(self, spec=None):
        if self.TagsSelector is None:
            return None
        if spec is None:
            spec = self.opts['test_tags'] or ''
        return self.TagsSelector(spec)

    def select(self, test, selector, position_selector):
        if selector is None:
            wanted = test.tags
            return bool(wanted)

        klass = type(test.klass, (), {'__module__': test.python_module})
        obj = klass()
        obj.test_tags = test.tags
        obj.test_module = test.module
        obj._testMethodName = test.method
        if position_selector is not None and not position_selector.check(obj):
            return False
        if self.opts['test_tags'] is None:
            return 'standard' in test.tags
        return selector.check(obj)

    def flaky_should_fail(self, test):
        key = hashlib.sha1(('\n'.join(test.source_lines) + test.klass + test.method).encode()).hexdigest()
        d = os.path.join(self.sim.root, 'flaky')
        os.makedirs(d, exist_ok=True)
        marker = os.path.join(d, key)
        if os.path.exists(marker):
            return False
        open(marker, 'w').close()
        return True

    def run_tests(self, tests, position):
        per_test = getattr(self, 'per_test', 0.2)
        counts = {}
        for test in tests:
            logger = test.python_module
            desc = f'{test.klass}.{test.method}'
            # same metadata as odoo/tests/case.py::TestCase.get_log_metadata (used by runbot build errors)
            test_id = {'canonical_tag': f'/{test.module}/{test.rel_module_path}:{test.klass}.{test.method}'}
            self.tests_run += 1
            counts[test.module] = counts.get(test.module, 0) + 1
            self.log('INFO', logger, f'Starting {desc} ...', test=test_id)
            outcome = None
            for kind, arg, ln in test.annotations:
                if kind == 'slow':
                    try:
                        self.sim.pause(min(float(arg.split()[0]), 120))
                    except (ValueError, IndexError):
                        self.sim.pause(10)
                elif kind == 'warning':
                    self.log('WARNING', logger, arg or f'{desc}: unexpected value, falling back to default', test=test_id,
                             path=self.sim.container_path(test.file_path), func=test.method, lineno=ln)
                elif kind == 'hang':
                    self.sim.set_state(hanging=True)
                    while True:
                        time.sleep(3600)
                elif kind == 'oom':
                    self.sim.set_state(oom=True)
                    self.sim.out('Killed')
                    time.sleep(8)  # let the builder inspect the container while it still exists
                    raise SimKilled(137)
                elif kind in ('fail', 'error') and outcome is None:
                    outcome = (kind, arg, ln)
                elif kind == 'flaky' and outcome is None and self.flaky_should_fail(test):
                    outcome = ('fail', arg or 'False is not true : record was not found on the first attempt', ln)
            self.sim.pause(per_test)
            if outcome:
                kind, arg, ln = outcome
                self.report_failure(test, desc, test_id, kind, arg, ln)
        for module, count in sorted(counts.items()):
            self.log('INFO', 'odoo.tests.stats', f'{module}: {count} tests {random.uniform(0.2, 3.5):.2f}s {random.randint(50, 900)} queries')

    def report_failure(self, test, desc, test_id, kind, arg, ln):
        logger = test.python_module
        cfp = self.sim.container_path(test.file_path)
        src_line = test.source_lines[ln - 1].split('#')[0].strip() or test.source_lines[ln - 1].strip()
        if kind == 'fail':
            self.failures += 1
            message = arg or 'False is not true'
            exc = f'AssertionError: {message}'
            flavour = 'FAIL'
        else:
            self.errors += 1
            exc = arg if (arg and ':' in arg) else f'KeyError: {arg!r}' if arg else "ValueError: Expected singleton: res.partner()"
            flavour = 'ERROR'
        tb = (
            'Traceback (most recent call last):\n'
            f'  File "{cfp}", line {ln}, in {test.method}\n'
            f'    {src_line}\n'
            f'{exc}'
        )
        self.log('INFO', logger, '=' * 70, test=test_id)
        self.log('ERROR', logger, f'{flavour}: {desc}\n{tb}', test=test_id,
                 path=cfp, func=test.method, lineno=ln)


# --------------------------------------------------------------------------
# pre-commit
# --------------------------------------------------------------------------

class PreCommit:
    def __init__(self, sim):
        self.sim = sim

    def hooks(self, cfg_path):
        hook_ids = []
        with open(cfg_path, encoding='utf-8') as f:
            for line in f:
                m = re.match(r'^\s*-\s*id:\s*([\w.-]+)', line)
                if m:
                    hook_ids.append(m.group(1))
        return hook_ids

    def files(self, base):
        res = []
        for dirpath, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d != '.git']
            for fn in files:
                res.append(os.path.relpath(os.path.join(dirpath, fn), base))
        return sorted(res)

    def run(self, args, out):
        base = self.sim.host(self.sim.cwd)
        cfg = os.path.join(base, '.pre-commit-config.yaml')
        if not os.path.exists(cfg):
            out('An error has occurred: InvalidConfigError: =====> .pre-commit-config.yaml is not a file')
            return 1
        files = self.files(base)
        rc = 0
        labels = {
            'trailing-whitespace': 'trim trailing whitespace',
            'end-of-file-fixer': 'fix end of files',
            'check-yaml': 'check yaml',
            'check-xml': 'check xml',
            'check-json': 'check json',
            'check-merge-conflict': 'check for merge conflicts',
            'debug-statements': 'debug statements (python)',
            'ruff': 'ruff',
            'ruff-format': 'ruff format',
            'flake8': 'flake8',
            'pylint': 'pylint',
            'pylint_odoo': 'pylint_odoo',
        }
        for hook in self.hooks(cfg):
            label = labels.get(hook, hook)
            problems, modified = self.check(hook, base, files)
            dots = '.' * max(79 - len(label) - 6, 3)
            self.sim.pause(self.sim.speed * 0.1)
            if problems:
                rc = 1
                out(f'{label}{dots}Failed')
                out(f'- hook id: {hook}')
                out('- exit code: 1' if not modified else '- exit code: 1\n- files were modified by this hook')
                out('')
                for p in problems:
                    out(p)
                out('')
            else:
                out(f'{label}{dots}Passed')
        return rc

    def check(self, hook, base, files):
        problems = []
        modified = False
        for rel in files:
            fp = os.path.join(base, rel)
            try:
                with open(fp, 'rb') as f:
                    data = f.read()
            except OSError:
                continue
            if b'\0' in data:
                continue
            text = data.decode('utf-8', errors='replace')
            if hook == 'trailing-whitespace':
                if re.search(r'[ \t]+$', text, re.M):
                    problems.append(f'Fixing {rel}')
                    modified = True
            elif hook == 'end-of-file-fixer':
                if text and not text.endswith('\n') or text.endswith('\n\n'):
                    problems.append(f'Fixing {rel}')
                    modified = True
            elif hook == 'check-xml' and rel.endswith('.xml'):
                try:
                    ET.fromstring(data)
                except ET.ParseError as e:
                    problems.append(f'{rel}: Failed to xml parse ({e})')
            elif hook == 'check-json' and rel.endswith('.json'):
                try:
                    json.loads(text)
                except ValueError as e:
                    problems.append(f'{rel}: Failed to json decode ({e})')
            elif hook == 'check-merge-conflict':
                for i, line in enumerate(text.split('\n'), 1):
                    if line.startswith(('<<<<<<< ', '>>>>>>> ')):
                        problems.append(f'{rel}:{i}: Merge conflict string "{line[:7]}" found')
            elif hook in ('ruff', 'flake8', 'pylint', 'pylint_odoo', 'debug-statements') and rel.endswith('.py'):
                try:
                    compile(text, rel, 'exec')
                except SyntaxError as e:
                    problems.append(f'{rel}:{e.lineno}:{e.offset or 1}: E999 SyntaxError: {e.msg}')
                if hook == 'debug-statements':
                    for i, line in enumerate(text.split('\n'), 1):
                        if re.search(r'\b(pdb|ipdb|breakpoint)\b.*(set_trace|\(\))', line):
                            problems.append(f'{rel}:{i}:{line.index(line.strip()) + 1}: pdb imported')
                elif hook in ('ruff', 'flake8'):
                    for i, line in enumerate(text.split('\n'), 1):
                        if re.match(r'^\s*print\(', line):
                            problems.append(f'{rel}:{i}:{len(line) - len(line.lstrip()) + 1}: T201 `print` found')
        return problems, modified


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def watchdog(root):
    import threading
    token = os.environ.get('PSXSIM_RUN_TOKEN')
    path = os.path.join(root, 'run', 'token')
    if not token:
        return

    def watch():
        while True:
            time.sleep(3)
            try:
                with open(path) as f:
                    current = f.read().strip()
            except OSError:
                continue
            if current and current != token:
                os._exit(0)

    threading.Thread(target=watch, daemon=True).start()


def main():
    spec_path = sys.argv[1]
    with open(spec_path) as f:
        spec = json.load(f)
    watchdog(spec['root'])
    sim = Sim(spec)
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
    command = spec['command']
    script = command[-1] if isinstance(command, list) else command
    script = re.sub(r'^exec &>> /data/buildlogs\.txt ;', '', script)
    rc = 0
    try:
        tokens = tokenize(script)
        rc = Shell(sim).run_list(parse(tokens))
    except SimKilled as e:
        rc = e.args[0]
    except SystemExit:
        raise
    except Exception as e:  # never leave a container without end file: the engine would wait 60s
        import traceback
        sim.out('psx_runbot_sim: simulator error while interpreting the container command')
        sim.out(traceback.format_exc())
        sim.cwd = '/data/build'
        name = spec['name']
        cmd_touch(sim, [f'end-{name}'], sim.out, None)
        rc = 1
    sim.set_state(exit_code=rc, finished=time.time())
    sys.exit(0)


if __name__ == '__main__':
    main()
