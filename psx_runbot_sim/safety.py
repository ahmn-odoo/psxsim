"""Process-wide guards, installed as soon as the addon is imported.

* git may only use the file:// transport (GIT_ALLOW_PROTOCOL), so a remote
  that is not rewritten to the simulated GitHub fails instead of reaching
  github.com.
* requests may only reach localhost: GitHub API calls that bypass
  Remote._github_generator (manual buttons such as "Check token") and any other
  outgoing HTTP call made by Odoo fail with a clear error.
* the Docker SDK entry points are replaced by the simulator (fake_docker).
"""
import logging
import os
import urllib.parse

import requests
import requests.adapters

from . import fake_docker

_logger = logging.getLogger(__name__)

LOCAL_HOSTS = {'127.0.0.1', 'localhost', '::1', '[::1]'}

os.environ['GIT_ALLOW_PROTOCOL'] = 'file'
os.environ['GIT_TERMINAL_PROMPT'] = '0'
os.environ['GIT_SSH_COMMAND'] = 'false'


class BlockedRequest(requests.exceptions.ConnectionError):
    pass


_original_send = requests.adapters.HTTPAdapter.send


def _guarded_send(self, request, *args, **kwargs):
    host = urllib.parse.urlsplit(request.url).hostname or ''
    if host not in LOCAL_HOSTS:
        _logger.warning('psx_runbot_sim: blocked outgoing request to %s', request.url)
        raise BlockedRequest(f'psx_runbot_sim: outgoing request to {host} blocked (simulator is local only)', request=request)
    return _original_send(self, request, *args, **kwargs)


if requests.adapters.HTTPAdapter.send is not _guarded_send:
    requests.adapters.HTTPAdapter.send = _guarded_send

fake_docker.install()


def _run_token_watchdog():
    """psxsim gives every process generation a token. When a newer generation
    starts (psxsim start/reset), older processes still alive (closed terminal,
    lost supervisor) exit by themselves instead of competing for builds."""
    import threading
    import time
    token = os.environ.get('PSXSIM_RUN_TOKEN')
    root = os.environ.get('PSX_SIM_ROOT')
    if not token or not root:
        return
    path = os.path.join(root, 'run', 'token')

    def watch():
        while True:
            time.sleep(3)
            try:
                with open(path) as f:
                    current = f.read().strip()
            except OSError:
                continue
            if current and current != token:
                _logger.warning('psx_runbot_sim: a newer simulator generation started, exiting this process')
                os._exit(0)

    threading.Thread(target=watch, name='psxsim-watchdog', daemon=True).start()


_run_token_watchdog()
