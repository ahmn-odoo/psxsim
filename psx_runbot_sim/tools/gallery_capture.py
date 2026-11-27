"""Gallery capture worker (./psxsim gallery): a headless Chrome session that saves
simulator pages as the gallery needs them. Runs in the gallery tools venv
(var/gallery-tools/venv, Playwright), not in the Odoo venv: tools/scripts/gallery.py
starts it from the Odoo shell and sends it one JSON request per line on stdin;
it answers one JSON line per request on stdout.

Requests: {"id", "url", "type"} with type
- "frontend": a server-rendered page (runbot, simulated GitHub). Saved as the DOM
  Chrome rendered, without scripts, templates and stylesheet links; the stylesheets
  are saved once each (raw/css/), fonts kept as files for the assembler to inline.
- "backend": an Odoo backend view (client-rendered): saved as a PNG screenshot, plus
  its visible text for the name check. The GitHub organisation is renamed in the
  DOM before the screenshot when an alias is given (same rename as the assembler).
- "text": a step log, saved as text.

Nothing here talks to anything but the simulator on 127.0.0.1.
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse

from playwright.sync_api import sync_playwright

CLEAN_JS = r"""
async () => {
    const sheets = [...document.querySelectorAll('link[rel~="stylesheet"]')].map(l => l.href);
    document.querySelectorAll('script, template, noscript, link, iframe, #psx_sim_chip').forEach(e => e.remove());
    document.querySelectorAll('meta:not([charset])').forEach(e => e.remove());
    // images: keep small same-origin ones inline, drop the others
    for (const img of [...document.querySelectorAll('img')]) {
        const src = img.getAttribute('src') || '';
        if (src.startsWith('data:')) continue;
        try {
            const r = await fetch(img.src, {credentials: 'same-origin'});
            const blob = await r.blob();
            if (!r.ok || blob.size > 60000) { img.remove(); continue; }
            img.setAttribute('src', await new Promise(res => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(blob); }));
        } catch (e) { img.remove(); }
    }
    const attrs = el => Object.fromEntries([...el.attributes].map(a => [a.name, a.value]));
    return {
        title: document.title,
        html_attrs: attrs(document.documentElement),
        body_attrs: attrs(document.body),
        head_styles: [...document.head.querySelectorAll('style')].map(s => s.textContent),
        body: document.body.innerHTML,
        sheets: sheets,
        links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
    };
}
"""

RENAME_JS = r"""
([from, to]) => {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walker.nextNode())) {
        if (n.nodeValue.includes(from)) n.nodeValue = n.nodeValue.split(from).join(to);
    }
    document.querySelectorAll('input, textarea').forEach(i => { if ((i.value || '').includes(from)) i.value = i.value.split(from).join(to); });
    document.querySelectorAll('[title]').forEach(e => { const t = e.getAttribute('title'); if (t.includes(from)) e.setAttribute('title', t.split(from).join(to)); });
}
"""

FONT_EXT = ('.woff2', '.woff', '.ttf', '.otf', '.eot', '.svg')
VIEWPORT = {'width': 1400, 'height': 900}
FULL_HEIGHT_JS = r"""
() => {
    let bottom = document.documentElement.scrollHeight;
    for (const el of document.querySelectorAll('.o_action_manager *')) {
        if (el.scrollHeight > el.clientHeight + 4 && ['auto', 'scroll'].includes(getComputedStyle(el).overflowY)) {
            bottom = Math.max(bottom, el.getBoundingClientRect().top + el.scrollHeight + 24);
        }
    }
    return Math.ceil(bottom);
}
"""


class Worker:
    def __init__(self, base, out, db, login, password, org_from, org_to, channel):
        self.base, self.out, self.org_from, self.org_to = base.rstrip('/'), out, org_from, org_to
        os.makedirs(os.path.join(out, 'css'), exist_ok=True)
        self.pw = sync_playwright().start()
        kw = {'channel': channel} if channel else {}
        self.browser = self.pw.chromium.launch(headless=True, **kw)
        self.ctx = self.browser.new_context(viewport=dict(VIEWPORT), device_scale_factor=1, locale='en-US',
                                            timezone_id='UTC')
        self.page = self.ctx.new_page()
        resp = self.page.request.post(f'{self.base}/web/session/authenticate',
                                      data={'jsonrpc': '2.0', 'params': {'db': db, 'login': login, 'password': password}})
        if resp.status != 200 or 'error' in resp.json():
            raise SystemExit(f'gallery capture: login as {login} failed')
        self.sheets = {}
        self._load_sheet_index()

    def _load_sheet_index(self):
        path = os.path.join(self.out, 'css', 'index.json')
        if os.path.exists(path):
            self.sheets = json.load(open(path))

    def _save_sheet_index(self):
        with open(os.path.join(self.out, 'css', 'index.json'), 'w') as f:
            json.dump(self.sheets, f, indent=1, sort_keys=True)

    def sheet(self, href):
        """Save a stylesheet once, keyed by its asset bundle name (the hash in the URL changes with the code)."""
        path = urllib.parse.urlsplit(href).path
        m = re.search(r'/web/assets/[^/]+/[^/]+/([^/]+)$', path)
        name = m.group(1) if m else re.sub(r'[^\w.-]', '_', path.strip('/'))
        if name in self.sheets:
            return name
        css = self.page.request.get(href).text()
        assets = {}

        def grab(match):
            raw = match.group(2)
            if raw.startswith('data:'):
                return match.group(0)
            target = urllib.parse.urljoin(href, raw)
            clean = urllib.parse.urlsplit(target).path
            if not clean.lower().endswith(FONT_EXT):
                return 'none'  # background images and the like: nothing leaves the gallery file
            if not clean.lower().endswith('.woff2'):
                return 'url(about:invalid)'  # one font format is enough (woff2), drop the others
            if target not in assets:
                data = self.page.request.get(target).body()
                digest = hashlib.sha1(data).hexdigest()[:16]
                with open(os.path.join(self.out, 'css', digest + '.woff2'), 'wb') as f:
                    f.write(data)
                assets[target] = digest
            return f'url(gx-font:{assets[target]})'
        css = re.sub(r'url\((["\']?)([^"\')]+)\1\)', grab, css)
        with open(os.path.join(self.out, 'css', name), 'w') as f:
            f.write(css)
        self.sheets[name] = sorted(set(assets.values()))
        self._save_sheet_index()
        return name

    def frontend(self, req):
        resp = self.page.goto(self.base + req['url'], wait_until='networkidle', timeout=60000)
        status = resp.status if resp else 0
        data = self.page.evaluate(CLEAN_JS)
        data['sheets'] = [self.sheet(h) for h in data['sheets']]
        data.update(url=req['url'], final_url=self.page.url.replace(self.base, ''), status=status, type='frontend')
        with open(os.path.join(self.out, req['id'] + '.json'), 'w') as f:
            json.dump(data, f)
        return {'ok': status == 200, 'status': status, 'title': data['title'], 'links': data['links'], 'final_url': data['final_url']}

    def backend(self, req):
        resp = self.page.goto(self.base + req['url'], wait_until='load', timeout=60000)
        status = resp.status if resp else 0
        self.page.wait_for_selector('.o_form_view, .o_list_view, .o_kanban_view', timeout=30000)
        self.page.wait_for_function("!document.querySelector('.o_loading_indicator') && !document.querySelector('.o_blockUI')", timeout=30000)
        time.sleep(0.8)  # chatter and avatars
        if self.org_to:
            self.page.evaluate(RENAME_JS, [self.org_from, self.org_to])
        self.page.mouse.move(0, 0)
        menu_items = []
        if req.get('menu') == 'actions':
            # the form's Action menu (the gear of the control panel): server actions bound to the model, Request fetch
            self.page.locator('.o_cp_action_menus button').first.click()
            menu = self.page.locator('.o-dropdown--menu').first
            menu.wait_for(state='visible', timeout=10000)
            self.page.mouse.move(1000, 600)  # off the gear: no "Actions" tooltip over the menu
            time.sleep(0.8)
            menu_items = [t.strip() for t in menu.inner_text().splitlines() if t.strip()]
        # the backend scrolls inside its own containers, not the page: make the window as tall as their content so that
        # the screenshot shows the whole form (the bundle's "Trigger customisation" lines are below the fold)
        height = self.page.evaluate(FULL_HEIGHT_JS)
        if height > VIEWPORT['height']:
            self.page.set_viewport_size({'width': VIEWPORT['width'], 'height': min(height, 6000)})
            time.sleep(0.6)
        self.page.screenshot(path=os.path.join(self.out, req['id'] + '.png'), full_page=True)
        if height > VIEWPORT['height']:
            self.page.set_viewport_size(VIEWPORT)
        text = self.page.inner_text('body')
        title = self.page.title()
        with open(os.path.join(self.out, req['id'] + '.json'), 'w') as f:
            json.dump({'url': req['url'], 'final_url': self.page.url.replace(self.base, ''), 'status': status, 'type': 'backend',
                       'title': title, 'text': text, 'menu': req.get('menu'), 'menu_items': menu_items}, f)
        return {'ok': status == 200, 'status': status, 'title': title, 'links': [], 'final_url': req['url'], 'menu_items': menu_items}

    def text(self, req):
        resp = self.page.request.get(self.base + req['url'])
        body = resp.text()
        with open(os.path.join(self.out, req['id'] + '.json'), 'w') as f:
            json.dump({'url': req['url'], 'final_url': req['url'], 'status': resp.status, 'type': 'text',
                       'title': req['url'].rsplit('/', 1)[-1], 'text': body}, f)
        return {'ok': resp.status == 200, 'status': resp.status, 'title': '', 'links': [], 'final_url': req['url']}

    def close(self):
        self.browser.close()
        self.pw.stop()


def main():
    args = json.loads(sys.argv[1])
    worker = Worker(**args)
    print(json.dumps({'ready': True}), flush=True)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        if req.get('cmd') == 'quit':
            break
        try:
            res = getattr(worker, req['type'])(req)
        except Exception as e:  # noqa: BLE001  reported to the caller, which fails the capture
            res = {'ok': False, 'error': f'{type(e).__name__}: {str(e)[:300]}'}
        print(json.dumps(res), flush=True)
    worker.close()


if __name__ == '__main__':
    main()
