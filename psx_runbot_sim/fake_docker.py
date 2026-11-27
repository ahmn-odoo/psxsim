"""Fake Docker SDK client.

psx_runbot_sim replaces the Docker *daemon*, not runbot's container code:
``docker.from_env``, ``docker.client.from_env`` and ``docker.APIClient`` are
swapped for the classes below when the addon is loaded. runbot/container.py,
runbot/docker_manager.py and runbot_builder/tools.py then run unmodified.

``containers.run`` starts ``tools/sim_container.py`` as a detached process that
interprets the command runbot built (see that file). The container registry
lives in files under ``<sim root>/containers`` so that every process (web,
leader, builder) sees the same containers.
"""
import hashlib
import json
import logging
import os
import signal
import subprocess
import sys
import time

import docker
import docker.errors

_logger = logging.getLogger(__name__)

RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools', 'sim_container.py')
CONFIG = {
    'root': os.environ.get('PSX_SIM_ROOT'),
    'step_seconds': 6.0,
    'odoo_path': None,
    'runbot_static': None,
}
_children = {}  # name -> Popen, to reap our own children
_original = {}


def _root():
    if not CONFIG['root']:
        raise docker.errors.DockerException('psx_runbot_sim: simulator root is not configured (psx_sim.root)')
    path = os.path.join(CONFIG['root'], 'containers')
    os.makedirs(path, exist_ok=True)
    return path


def _state_path(name):
    return os.path.join(_root(), f'{name}.json')


def _proc_alive(pid, name=None):
    proc = _children.get(name)
    if proc is not None and proc.pid == pid:
        return proc.poll() is None
    try:
        with open(f'/proc/{pid}/stat') as f:
            state = f.read().rsplit(')', 1)[1].split()[0]
        return state not in ('Z', 'X')
    except (OSError, IndexError):
        return False


def _image_id(tag):
    return 'sha256:' + hashlib.sha256(tag.encode()).hexdigest()


class FakeContainer:
    def __init__(self, name, data):
        self.name = name
        self.data = data
        self.id = hashlib.sha256(f"{name}{data.get('started')}".encode()).hexdigest()
        self.short_id = self.id[:12]

    @property
    def status(self):
        return 'running' if _proc_alive(self.data['pid'], self.name) else 'exited'

    @property
    def attrs(self):
        return {'Id': self.id, 'Name': '/' + self.name, 'State': _container_state(self.name, self.data)}

    def stop(self, timeout=10):
        pid = self.data['pid']
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        deadline = time.time() + max(timeout, 1)
        while time.time() < deadline and _proc_alive(pid, self.name):
            time.sleep(0.1)
        if _proc_alive(pid, self.name):
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        _forget(self.name)

    def kill(self, signal=None):
        self.stop(timeout=0)

    def remove(self, force=False):
        _forget(self.name)

    def reload(self):
        pass


def _extra_state(name):
    path = os.path.join(_root(), f'{name}.state.json')
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f)
        except ValueError:
            return {}
    return {}


def _container_state(name, data):
    extra = _extra_state(name)
    alive = _proc_alive(data['pid'], name)
    return {
        'Status': 'running' if alive else 'exited',
        'Running': alive,
        'OOMKilled': bool(extra.get('oom')),
        'Pid': data['pid'],
        'ExitCode': extra.get('exit_code', 0),
        'StartedAt': data.get('started_iso', ''),
    }


def _forget(name):
    for suffix in ('.json', '.state.json', '.spec.json'):
        path = os.path.join(_root(), name + suffix)
        if os.path.exists(path):
            os.remove(path)
    _children.pop(name, None)


def _load(name):
    path = _state_path(name)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


class FakeContainers:
    def run(self, image, command=None, name=None, volumes=None, environment=None, detach=False, **kwargs):
        name = name or f'sim-{int(time.time() * 1000)}'
        existing = _load(name)
        if existing and _proc_alive(existing['pid'], name):
            raise docker.errors.APIError(f'Conflict. The container name "/{name}" is already in use')
        spec = {
            'name': name,
            'image': image,
            'command': command,
            'volumes': volumes or {},
            'environment': environment or [],
            'mem_limit': kwargs.get('mem_limit'),
            'network_mode': kwargs.get('network_mode'),
            'root': CONFIG['root'],
            'step_seconds': CONFIG['step_seconds'],
            'odoo_path': CONFIG['odoo_path'],
            'runbot_static': CONFIG['runbot_static'],
        }
        spec_path = os.path.join(_root(), f'{name}.spec.json')
        with open(spec_path, 'w') as f:
            json.dump(spec, f)
        state_extra = os.path.join(_root(), f'{name}.state.json')
        if os.path.exists(state_extra):
            os.remove(state_extra)
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'LANG', 'USER', 'PSX_SIM_ROOT', 'PSXSIM_RUN_TOKEN')}
        proc = subprocess.Popen(
            [sys.executable, '-I', RUNNER, spec_path],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(os.path.join(_root(), f'{name}.stderr'), 'w'),
            start_new_session=True, close_fds=True, env=env,
        )
        _children[name] = proc
        data = {'pid': proc.pid, 'image': image, 'started': time.time(),
                'started_iso': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        with open(_state_path(name), 'w') as f:
            json.dump(data, f)
        _logger.info('psx_runbot_sim: started simulated container %s (pid %s, image %s)', name, proc.pid, image)
        return FakeContainer(name, data)

    def get(self, name):
        name = name.lstrip('/')
        data = _load(name)
        if not data:
            raise docker.errors.NotFound(f'No such container: {name}')
        if not _proc_alive(data['pid'], name):
            # auto_remove=True: an exited container disappears (after a grace
            # period, so a process that just started is never forgotten)
            if time.time() - data.get('started', 0) > 10:
                _forget(name)
            raise docker.errors.NotFound(f'No such container: {name}')
        return FakeContainer(name, data)

    def list(self, all=False, filters=None, **kwargs):
        result = []
        for fn in sorted(os.listdir(_root())):
            if not fn.endswith('.json') or fn.endswith(('.state.json', '.spec.json')):
                continue
            name = fn[:-5]
            try:
                result.append(self.get(name))
            except docker.errors.NotFound:
                continue
        return result


class FakeImage:
    def __init__(self, tag):
        self.tags = [tag]
        self.id = _image_id(tag)
        self.short_id = self.id[:19]
        self.attrs = {'Id': self.id, 'RepoTags': self.tags, 'Size': 1_234_567_890}

    def tag(self, repository, tag=None, **kwargs):
        self.tags.append(f'{repository}:{tag}' if tag else repository)
        return True


class FakeImages:
    def get(self, name):
        return FakeImage(name)

    def list(self, *args, **kwargs):
        return []

    def remove(self, *args, **kwargs):
        return None

    def prune(self, *args, **kwargs):
        return {'ImagesDeleted': None, 'SpaceReclaimed': 0}

    def pull(self, repository, tag=None, **kwargs):
        return FakeImage(f'{repository}:{tag}' if tag else repository)


class FakeNetworks:
    def list(self, *args, **kwargs):
        return []

    def get(self, *args, **kwargs):
        raise docker.errors.NotFound('No such network')


class FakeAPIClient:
    """Low level client (docker.APIClient) and DockerClient.api."""

    def __init__(self, *args, **kwargs):
        pass

    def build(self, path=None, tag=None, **kwargs):
        image_id = _image_id(tag or path or '')
        yield json.dumps({'stream': 'Step 1/1 : FROM ubuntu:noble (simulated by psx_runbot_sim)\n'})
        yield json.dumps({'stream': f'Successfully built {image_id[7:19]}\n'})
        yield json.dumps({'stream': f'Successfully tagged {tag}\n'})

    def pull(self, repository, tag=None, stream=False, **kwargs):
        yield json.dumps({'status': f'Pulling from {repository} (simulated)'})
        yield json.dumps({'status': f'Digest: {_image_id(repository)}'})

    def push(self, repository, tag=None, stream=False, **kwargs):
        yield json.dumps({'status': f'The push refers to repository [{repository}] (simulated)'})

    def inspect_container(self, name):
        data = _load(name.lstrip('/'))
        if not data:
            raise docker.errors.NotFound(f'No such container: {name}')
        return {'Id': name, 'Name': '/' + name, 'State': _container_state(name, data)}

    def version(self, *args, **kwargs):
        return {'Version': '27.0.0-psx-sim', 'ApiVersion': '1.45'}

    def close(self):
        pass


class FakeDockerClient:
    def __init__(self, *args, **kwargs):
        self.containers = FakeContainers()
        self.images = FakeImages()
        self.networks = FakeNetworks()
        self.api = FakeAPIClient()

    def ping(self):
        return True

    def version(self):
        return self.api.version()

    def close(self):
        pass


def _from_env(*args, **kwargs):
    return FakeDockerClient()


def install():
    """Swap the Docker SDK entry points for the fake ones (idempotent)."""
    if _original:
        return
    _original['from_env'] = docker.from_env
    _original['client.from_env'] = docker.client.from_env
    _original['APIClient'] = docker.APIClient
    _original['DockerClient'] = docker.DockerClient
    docker.from_env = _from_env
    docker.client.from_env = _from_env
    docker.APIClient = FakeAPIClient
    docker.DockerClient = FakeDockerClient
    _logger.info('psx_runbot_sim: Docker SDK replaced by the simulator (no Docker daemon is used)')
