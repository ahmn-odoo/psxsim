"""Gallery assembler and checks (./psxsim gallery). Standard library only.

  python3 gallery_build.py build --raw var/gallery/raw --out var/gallery [--combined [--no-parts]] PART ...
  python3 gallery_build.py check --raw var/gallery/raw --out var/gallery [--combined [--no-parts]] [--gitleaks BIN] PART ...
  python3 gallery_build.py compare OLD.html NEW.html

build: turns the pages captured by tools/scripts/gallery.py (raw/<part>/manifest.json and one JSON per page) into
one self-contained HTML file per part (<out>/<part>.html) and, with --combined, one file holding the parts given
(<out>/gallery.html) with navigation between the parts. Every page is shown in an iframe built from the captured
DOM; links between captured pages of a part go to the embedded copy, every other link is inactive, and only the
storyboard's external links (storyboard.RD_ERRORS) stay live. Payloads: gzip and base64, opened in the browser
with DecompressionStream (no server, no network): one shared payload with each stylesheet and font once, one per
part (decoded when the part is opened), each backend screenshot once.

The only change made to captured content is mechanical and the same everywhere: the simulator's GitHub
organisation is kept by default (--org-alias renames it, see ORG_FROM) and links are rewritten as above. Nothing else is edited.

check: the name check (deny list: real names, hosts, logins, identity file, NOT TAUGHT words) and the secret scan
(gitleaks when installed, plus a documented regex scan) on the decoded content of each built file. Fails (exit 1)
on any hit.

compare: two builds of the same part, decoded, with the values that change from one run to the next masked
(commit hashes, times, durations, ages, the capture date). Prints what still differs.
"""
import argparse
import base64
import difflib
import gzip
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, '..', 'models'))
import storyboard  # noqa: E402  (pure data module of the addon)

ORG_FROM = 'odoo-ps'
LOCAL_HOSTS = {'localhost:8099', '127.0.0.1:8099', 'runbot-leader.sim'}
EXTERNAL_OK = {url for _label, url in storyboard.RD_ERRORS}
BANNER = 'Simulator snapshot, {date}. Not psxrunbot.'

# invented names (README naming table) and shared names the session teaches: allowed
INVENTED_PSAE = {'psae-dunewave', 'psae-saltmarsh', 'psae-oldquay', 'psae-sandgate', 'psae-palmgate', 'psae-corallane',
                 'psae-northpier', 'psae-internal', 'psae-security', 'psae-security-route'}


# ---------------------------------------------------------------------------------------------------------------------
# links
def canonical(href, base_path):
    """('page', path) for a simulator page, ('ext', url) for an allowed external link, (None, why) otherwise."""
    href = html.unescape(href or '').strip()
    if not href or href.startswith(('#', 'javascript:', 'mailto:')):
        return None, 'anchor'
    parts = urllib.parse.urlsplit(href)
    if parts.scheme in ('http', 'https'):
        if href in EXTERNAL_OK:
            return 'ext', href
        if parts.netloc in LOCAL_HOSTS:
            path, query = parts.path, parts.query
        elif parts.netloc == 'github.com':
            m = re.match(r'^/([^/]+)/([^/]+)/pull/(\d+)', parts.path)
            if m:  # a PR on GitHub: the simulated GitHub PR page, if captured
                return 'page', f'/sim/github/{m.group(1)}/{m.group(2)}/pull/{m.group(3)}'
            return None, 'github'
        else:
            return None, 'external'
    elif parts.scheme:
        return None, 'scheme'
    else:
        joined = urllib.parse.urljoin('http://x' + base_path, href)
        jp = urllib.parse.urlsplit(joined)
        path, query = jp.path, jp.query
    q = urllib.parse.parse_qs(query, keep_blank_values=True)
    mode = q.pop('filter_mode', ['sticky'])[0]  # project page: "Sticky only" is the default view
    # only the default view of a page counts as the captured page (category 1 is "Default", an empty search is none)
    if any(k not in ('category', 'search') for k in q) or q.get('category', ['1']) != ['1'] or any(v for v in q.get('search', [''])):
        return None, 'query'
    path = re.sub(r'^/runbot/batch/\d+/build/(\d+)$', r'/runbot/build/\1', path)
    path = re.sub(r'^/runbot/[a-z0-9.-]+-(\d+)$', r'/runbot/\1', path)  # project slug
    path = re.sub(r'^/runbot/bundle/[a-z0-9.-]+-(\d+)$', r'/runbot/bundle/\1', path)
    path = path.rstrip('/') or '/'
    return 'page', path + (f'?filter_mode={mode}' if mode != 'sticky' and re.match(r'^/runbot/\d+$', path) else '')


TAG_A = re.compile(r'<a\b([^>]*)>', re.I)
ATTR = re.compile(r'\s([\w:.-]+)(?:="([^"]*)")?')
ON_ATTR = re.compile(r'\son[a-z]+="[^"]*"', re.I)
FORM = re.compile(r'<form\b([^>]*)>', re.I)
HIDDEN_INPUT = re.compile(r'<input\b[^>]*\btype="hidden"[^>]*>', re.I)  # CSRF tokens of the forms: not shipped


def rewrite_links(body, base_path, resolve, stats):
    def one(m):
        attrs = [(k, v) for k, v in ATTR.findall(m.group(1))]
        href = next((v for k, v in attrs if k.lower() == 'href'), None)
        if href is None:
            return m.group(0)
        attrs = [(k, v) for k, v in attrs if k.lower() not in ('href', 'target', 'rel')]
        kind, value = canonical(href, base_path)
        if kind == 'ext':
            stats['external'] += 1
            attrs += [('href', html.escape(value, quote=True)), ('target', '_blank'), ('rel', 'noopener noreferrer'), ('data-gx-ext', '1')]
        else:
            target = resolve(value) if kind == 'page' else None
            if target:
                stats['internal'] += 1
                attrs += [('href', '#'), ('data-gx', target)]
            else:
                if value != 'anchor':
                    stats['inactive'] += 1
                    cls = next((v for k, v in attrs if k == 'class'), '')
                    attrs = [(k, v) for k, v in attrs if k != 'class'] + [('class', (cls + ' gx-off').strip()), ('title', 'Not in the gallery')]
                else:
                    attrs += [('href', '#')]
        return '<a' + ''.join(f' {k}="{v}"' if v is not None else f' {k}' for k, v in attrs) + '>'
    body = ON_ATTR.sub('', body)
    body = HIDDEN_INPUT.sub('', body)
    body = FORM.sub(lambda m: '<form' + re.sub(r'\s(action|method)="[^"]*"', '', m.group(1)) + ' data-gx-form="1">', body)
    return TAG_A.sub(one, body)


# ---------------------------------------------------------------------------------------------------------------------
# build
def load_part(raw_dir):
    manifest = json.load(open(os.path.join(raw_dir, 'manifest.json')))
    for pid, page in manifest['pages'].items():
        page['raw'] = json.load(open(os.path.join(raw_dir, pid + '.json')))
        png = os.path.join(raw_dir, pid + '.png')
        page['png'] = open(png, 'rb').read() if os.path.exists(png) else None
    return manifest


def rename(text, org_to):
    return text.replace(ORG_FROM, org_to) if org_to and text else text


def fonts_and_sheets(raw_dir, names):
    """Stylesheets with their @font-face rules moved to one shared font sheet (woff2 inlined once)."""
    css_dir = os.path.join(raw_dir, 'css')
    sheets, fonts = {}, {}
    for name in names:
        text = open(os.path.join(css_dir, name)).read()

        def face(m):
            block = m.group(0)
            ref = re.search(r'url\(gx-font:([0-9a-f]+)\)', block)
            if not ref:
                return ''
            data = base64.b64encode(open(os.path.join(css_dir, ref.group(1) + '.woff2'), 'rb').read()).decode()
            family = re.search(r'font-family:\s*([^;]+);', block).group(1).strip()
            rest = re.sub(r'src:[^;]+;', '', block[block.index('{') + 1:-1])
            fonts[(family, ref.group(1))] = '@font-face{src:url(data:font/woff2;base64,%s) format("woff2");%s}' % (data, rest)
            return ''
        sheets[name] = re.sub(r'@font-face\s*\{[^}]*\}', face, text)
    return sheets, ''.join(fonts[k] for k in sorted(fonts))


def shorten_log(text, limit=1500):
    lines = text.splitlines()
    if len(lines) <= limit:
        return text
    keep = set(range(150)) | set(range(len(lines) - 150, len(lines)))
    for i, line in enumerate(lines):
        if re.search(r'ERROR|WARNING|CRITICAL|Traceback|FAIL', line):
            keep |= set(range(max(0, i - 3), min(len(lines), i + 4)))
    out, skipped = [], 0
    for i, line in enumerate(lines):
        if i in keep:
            if skipped:
                out.append(f'[log shortened by the gallery: {skipped} lines left out]')
                skipped = 0
            out.append(line)
        else:
            skipped += 1
    if skipped:
        out.append(f'[log shortened by the gallery: {skipped} lines left out]')
    return '\n'.join(out)


def part_data(raw_dir, org_to):
    """One part, ready for a file: (data, sheets, fonts, images, stats, manifest). The stylesheets, the fonts and the
    images are returned apart so that a file holding several parts stores each of them once."""
    m = load_part(raw_dir)
    org_to = m.get('org_to') if org_to is None else org_to
    date = m['date']
    # order of page groups: steps in storyboard order, stages inside a step
    groups = []
    for si, step in enumerate(m['steps']):
        if step['stages']:
            for gi, stage in enumerate(step['stages']):
                groups.append(((si, gi), step, stage, stage['pages']))
        if step['pages']:
            groups.append(((si, 99), step, None, step['pages']))
    where = {}
    index = {}
    for order, step, stage, pids in groups:
        for pid in pids:
            page = m['pages'][pid]
            where[pid] = (order, step, stage)
            for url in {page['url'], page['raw'].get('final_url') or page['url']}:
                kind, path = canonical(url, '/')
                if kind == 'page':
                    index.setdefault(path, []).append((order, pid))

    def resolver(order):
        def resolve(path):
            cands = index.get(path)
            if not cands:
                return None
            same_group = [c for c in cands if c[0] == order]
            if same_group:
                return same_group[0][1]
            same_step = [c for c in cands if c[0][0] == order[0]]
            if same_step:
                before = [c for c in same_step if c[0] <= order]
                return (max(before) if before else min(same_step))[1]
            before = [c for c in cands if c[0] < order]
            return (max(before) if before else min(cands))[1]
        return resolve

    stats = {'internal': 0, 'inactive': 0, 'external': 0}
    sheet_names = sorted({s for p in m['pages'].values() if p['type'] == 'frontend' for s in p['raw']['sheets']})
    sheets, fonts = fonts_and_sheets(raw_dir, sheet_names)
    docs, images, pages = {}, {}, {}
    for pid, page in sorted(m['pages'].items()):
        order, step, stage = where[pid]
        raw = page['raw']
        captured = f'Captured after step {step["number"]}' + (f', stage "{stage["label"]}"' if stage else '') + '.'
        doc = {'t': page['type']}
        if page['type'] == 'frontend':
            base_path = urllib.parse.urlsplit(raw.get('final_url') or page['url']).path
            doc.update(css=raw['sheets'], h=raw['html_attrs'], b=raw['body_attrs'], s=[rename(s, org_to) for s in raw['head_styles']],
                       x=rename(rewrite_links(raw['body'], base_path, resolver(order), stats), org_to))
        elif page['type'] == 'backend':
            digest = hashlib.sha1(page['png']).hexdigest()[:16]
            images[digest] = base64.b64encode(page['png']).decode()
            doc.update(img=digest)
        else:
            doc.update(x=rename(shorten_log(raw['text']), org_to))
        key = hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:16]
        docs[key] = doc
        pages[pid] = {'doc': key, 'note': captured, 'label': rename(page['label'], org_to), 'kind': page['kind'], 'type': page['type'],
                      'title': rename(page.get('title') or '', org_to)}
    for link in (l for step in m['steps'] for l in step.get('links', [])):
        if link['url'] in EXTERNAL_OK:
            stats['external'] += 1
    steps = []
    for step in m['steps']:
        steps.append({k: (rename(v, org_to) if isinstance(v, str) else v) for k, v in step.items() if k not in ('stages',)}
                     | {'stages': [{k: (rename(v, org_to) if isinstance(v, str) else v) for k, v in s.items()} for s in step['stages']],
                        'notes': [rename(n, org_to) for n in step['notes']], 'links': step.get('links', [])})
    data = {'part': m['part'], 'number': m['number'], 'title': m['title'], 'article': m['article'], 'intro': m['intro'],
            'date': date, 'steps': steps, 'pages': pages, 'docs': docs,
            'skipped': m['skipped'], 'org_to': org_to, 'org_renamed': bool(org_to), 'banner': BANNER.format(date=date),
            'part1_note': m['part'] == 'part2'}
    return data, sheets, fonts, images, stats, m


def pack(obj):
    return base64.b64encode(gzip.compress(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode(), mtime=0)).decode()


def write_file(path, title, parts):
    """One self-contained file holding one or several parts. Payloads (gzip, base64): one shared (stylesheets and
    fonts, each once) and one per part (opened when the part is shown). Images once each, by digest."""
    sheets, fonts, images = {}, {}, {}
    for data, part_sheets, part_fonts, part_images in parts:
        for name, css in part_sheets.items():
            if sheets.get(name, css) != css:  # same asset bundle, other content (captured on other code): keep both
                renamed = f'{name}~{data["part"]}'
                for doc in data['docs'].values():
                    if name in doc.get('css', []):
                        doc['css'] = [renamed if n == name else n for n in doc['css']]
                name = renamed
            sheets[name] = css
        for rule in re.findall(r'@font-face\{[^}]*\}', part_fonts):
            fonts.setdefault(hashlib.sha1(rule.encode()).hexdigest(), rule)
        images.update(part_images)
    shared = {'css': sheets, 'fonts': ''.join(fonts[k] for k in sorted(fonts))}
    payloads = {data['part']: pack(data) for data, *_rest in parts}
    index = [{'part': d['part'], 'number': d['number'], 'title': d['title'], 'date': d['date']} for d, *_rest in parts]
    with open(path, 'w') as f:
        f.write(render(title, index, pack(shared), payloads, images))
    return path


def build_part(raw_dir, out_dir, org_to):
    data, sheets, fonts, images, stats, m = part_data(raw_dir, org_to)
    os.makedirs(out_dir, exist_ok=True)
    title = f'psxrunbot training, Part {data["number"]}: {data["title"]} (simulator gallery)'
    path = write_file(os.path.join(out_dir, f'{m["part"]}.html'), title, [(data, sheets, fonts, images)])
    return path, stats, m


COMBINED = 'gallery.html'


def build_combined(raw_root, out_dir, parts, org_to):
    """Every part in one file (the combined file of the gallery plan: a fallback during the session, the reference after it), with navigation
    between the parts. Stylesheets, fonts and images shared by several parts are stored once."""
    built, stats_all, pages = [], {'internal': 0, 'inactive': 0, 'external': 0}, 0
    for part in parts:
        data, sheets, fonts, images, stats, m = part_data(os.path.join(raw_root, part), org_to)
        built.append((data, sheets, fonts, images))
        pages += len(m['pages'])
        for k in stats_all:
            stats_all[k] += stats[k]
    os.makedirs(out_dir, exist_ok=True)
    path = write_file(os.path.join(out_dir, COMBINED), 'psxrunbot training, Parts 2 to 7 (simulator gallery)', built)
    return path, stats_all, pages


# ---------------------------------------------------------------------------------------------------------------------
# the viewer (one file, no external resource)
VIEWER_CSS = r"""
:root{--bg:#f6f7f9;--panel:#fff;--ink:#1d2330;--muted:#5d6675;--line:#dde1e7;--accent:#5b3f8c;--warn:#fff4c2;--warnline:#e5c94a}
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;color:var(--ink);background:var(--bg);display:flex;flex-direction:column}
header{background:var(--panel);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline}
header h1{font-size:16px;margin:0;letter-spacing:.02em}
header .article{color:var(--muted)}
header .banner{margin-left:auto;background:var(--warn);border:1px solid var(--warnline);border-radius:4px;padding:2px 8px;font-weight:600}
header button{font:inherit;background:none;border:1px solid var(--line);border-radius:4px;padding:2px 8px;cursor:pointer}
#about{display:none;background:var(--panel);border-bottom:1px solid var(--line);padding:10px 16px;max-height:40vh;overflow:auto}
#about.open{display:block}#about h2{font-size:13px;margin:8px 0 4px}
.wrap{flex:1;display:flex;min-height:0}
nav{width:280px;flex:none;overflow:auto;background:var(--panel);border-right:1px solid var(--line);padding:8px 0}
nav h2{font-size:12px;color:var(--muted);margin:4px 14px 6px;letter-spacing:.05em}
nav a{display:flex;padding:6px 14px;color:var(--ink);text-decoration:none;border-left:3px solid transparent}
nav a:hover{background:#f0eef5}nav a.cur{border-left-color:var(--accent);background:#efeaf7;font-weight:600}
nav .n{flex:none;min-width:2.2em;color:var(--muted)}
.opt{font-size:11px;color:var(--muted);border:1px solid var(--line);border-radius:3px;padding:0 4px;margin-left:4px}
main{flex:1;display:flex;flex-direction:column;min-width:0;min-height:0}
#head{padding:10px 16px 4px;background:var(--panel);max-height:30vh;overflow:auto}
#pick{padding:0 16px 6px;background:var(--panel);border-bottom:1px solid var(--line)}
#head h2{font-size:12px;margin:0;color:var(--muted);letter-spacing:.05em}
#head .label{font-size:17px;font-weight:600;margin:2px 0 6px}
#head p{margin:4px 0}#head ul{margin:4px 0 4px 18px;padding:0}
.kp{background:#efeaf7;border-left:3px solid var(--accent);padding:4px 8px;margin:6px 0}
.kp b{font-size:11px;letter-spacing:.05em;margin-right:6px}
.scope{font-size:11px;font-weight:700;border-radius:3px;padding:1px 6px;color:#fff;background:#2a9d8f;margin-left:6px}
code{background:#f0f1f4;border-radius:3px;padding:0 3px;font-size:12.5px}
.stages,.tabs{display:flex;flex-wrap:wrap;gap:4px;margin:6px 0 2px}
.stages button,.tabs button{font:inherit;font-size:13px;border:1px solid var(--line);background:#fff;border-radius:4px;padding:3px 9px;cursor:pointer}
.stages button.cur,.tabs button.cur{background:var(--accent);border-color:var(--accent);color:#fff}
.tabs button.log{font-size:12px;color:var(--muted)}.tabs button.log.cur{color:#fff}
.stagecap{color:var(--muted);margin:2px 0 0}
.bar{display:flex;gap:8px;align-items:center;padding:4px 16px;background:var(--panel);border-bottom:1px solid var(--line);font-size:12px;color:var(--muted)}
.bar button{font:inherit;border:1px solid var(--line);background:#fff;border-radius:4px;padding:1px 8px;cursor:pointer}
iframe{flex:1;border:0;width:100%;background:#fff;min-height:0}
#loading{padding:40px;color:var(--muted)}
#parts{display:flex;flex-wrap:wrap;gap:4px;padding:6px 16px;background:var(--panel);border-bottom:1px solid var(--line)}
#parts button{font:inherit;font-size:13px;border:1px solid var(--line);background:#fff;border-radius:4px;padding:3px 9px;cursor:pointer}
#parts button.cur{background:var(--accent);border-color:var(--accent);color:#fff}
#parts span{font-size:12px;color:var(--muted);align-self:center;margin-right:6px;letter-spacing:.05em}
.links a{margin-right:10px}
"""

PAGE_CSS = r"""
.gx-banner{position:sticky;top:0;z-index:100000;background:#fff4c2;border-bottom:1px solid #e5c94a;color:#1d2330;
 font:600 12px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;padding:2px 10px}
.gx-banner span{font-weight:400;margin-left:8px}
a.gx-off{opacity:.55;cursor:not-allowed!important;text-decoration:underline dotted!important}
a[data-gx]{cursor:pointer}
form[data-gx-form] button,form[data-gx-form] input[type=submit]{opacity:.55;cursor:not-allowed!important}
.gx-log{margin:0;padding:10px;font:12px/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;white-space:pre-wrap;word-break:break-word}
.gx-img{display:block;max-width:100%;height:auto}
"""

PAGE_JS = r"""
document.addEventListener('click', function (ev) {
  var t = ev.target.closest('[data-bs-toggle="dropdown"]');
  if (t) {
    ev.preventDefault();
    var box = t.closest('.dropdown, .btn-group, .dropup, .nav-item') || t.parentElement;
    var menu = box && box.querySelector('.dropdown-menu');
    document.querySelectorAll('.dropdown-menu.show').forEach(function (m) { if (m !== menu) m.classList.remove('show'); });
    if (menu) menu.classList.toggle('show');
    return;
  }
  var c = ev.target.closest('[data-bs-toggle="collapse"]');
  if (c) {
    ev.preventDefault();
    var sel = c.getAttribute('data-bs-target') || c.getAttribute('href');
    var el = sel && sel.charAt(0) === '#' ? document.querySelector(sel) : null;
    if (el) el.classList.toggle('show');
    return;
  }
  var a = ev.target.closest('a');
  if (!a) return;
  if (a.hasAttribute('data-gx-ext')) return;
  ev.preventDefault();
  if (a.hasAttribute('data-gx')) parent.postMessage({gx: a.getAttribute('data-gx')}, '*');
}, true);
document.addEventListener('submit', function (ev) { ev.preventDefault(); }, true);
"""

VIEWER_JS = r"""
(async function () {
  const unpack = async id => {
    const raw = document.getElementById(id).textContent.trim();
    const bytes = Uint8Array.from(atob(raw), c => c.charCodeAt(0));
    return JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text());
  };
  const $ = s => document.querySelector(s);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const md = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
  const INDEX = JSON.parse(document.getElementById('gx-index').textContent);
  const S = await unpack('gx-shared');
  const multi = INDEX.length > 1;
  const cache = {};
  const frame = $('#frame');
  let D = null, P = -1, home = {}, cur = {step: -1, stage: -1, page: null};
  if (multi) {
    $('#parts').innerHTML = '<span>PARTS</span>' + INDEX.map((x, k) => '<button data-k="' + k + '">Part ' + x.number + ': ' + esc(x.title) + '</button>').join('');
    $('#parts').querySelectorAll('button').forEach(b => b.onclick = () => goPart(+b.dataset.k, 0));
  } else {
    $('#parts').remove();
  }

  async function openPart(k) {
    if (P === k) return;
    D = cache[k] || (cache[k] = await unpack('gx-part-' + INDEX[k].part));
    P = k;
    cur = {step: -1, stage: -1, page: null};
    // where each page lives: step index, stage index (-1: the step's own pages)
    home = {};
    D.steps.forEach((st, i) => {
      st.stages.forEach((sg, j) => sg.pages.forEach(p => { home[p] = home[p] || [i, j]; }));
      st.pages.forEach(p => { home[p] = home[p] || [i, -1]; });
    });
    if (multi) $('#parts').querySelectorAll('button').forEach(b => b.classList.toggle('cur', +b.dataset.k === k));
    $('#title').textContent = 'PART ' + D.number + ': ' + D.title.toUpperCase();
    $('#article').textContent = 'Article: ' + D.article;
    $('#banner').textContent = D.banner;
    let about = '<h2>ABOUT THIS GALLERY</h2>';
    if (multi) about += '<p>This file holds Parts ' + INDEX.map(x => x.number).join(', ') + ' of the session, one after the other: pick a part above the steps.</p>';
    about += '<p>' + md(D.intro) + '</p>' +
      '<p>Every page was captured from the psxrunbot simulator (the runbot software with invented names, run locally) while the ' +
      'storyboard of the session was played, on ' + esc(D.date) + '. It is not psxrunbot: builds take seconds instead of minutes, ' +
      'ages such as "5 minutes ago" are frozen at capture time, and the GitHub pages are simulated.</p>' +
      '<p>Click a link inside a page to open the captured copy of its target. Greyed links with a dotted underline lead to pages ' +
      'that are not in the gallery. When a link leads to a page captured at another step, the step changes and the yellow bar says when it was captured.</p>';
    if (D.org_renamed) about += '<p>The GitHub organisation of the client repos is shown as <code>' + esc(D.org_to) + '</code>.</p>';
    if (D.part1_note) about += '<p>Part 1 ("What is psxrunbot") has no demo: its pages are in step 14, "The finished PR, page by page".</p>';
    if (D.skipped.length) about += '<h2>STEPS NOT SHOWN</h2><ul>' + D.skipped.map(s => '<li>Step ' + s.number + ', ' + esc(s.label) + ': ' + esc(s.why) + '</li>').join('') + '</ul>';
    $('#about').innerHTML = about;
    $('#nav').innerHTML = '<h2>STEPS</h2>' + D.steps.map((st, i) =>
      '<a href="#" data-i="' + i + '"><span class="n">' + st.number + '</span><span>' + esc(st.label) + (st.optional ? '<span class="opt">optional</span>' : '') + '</span></a>').join('');
    document.querySelectorAll('#nav a').forEach(a => a.onclick = ev => { ev.preventDefault(); const i = +a.dataset.i; go(i, first(i), null); });
  }

  const first = i => D.steps[i].stages.length ? 0 : -1;
  const bannerHtml = note => '<div class="gx-banner">' + esc(D.banner) + '<span>' + esc(note) + '</span></div>';
  const linksHtml = st => (st.links || []).map(l => '<a href="' + esc(l.url) + '" target="_blank" rel="noopener noreferrer" data-gx-ext="1">' + esc(l.label) + '</a>').join(' ');

  function docHtml(pid) {
    const p = D.pages[pid], d = D.docs[p.doc];
    const banner = bannerHtml(p.note + ' ' + p.label);
    const tail = '<script>' + PAGE_JS + '<\/script>';
    if (d.t === 'frontend') {
      const attrs = o => Object.entries(o || {}).map(([k, v]) => ' ' + k + '="' + esc(v) + '"').join('');
      return '<!doctype html><html' + attrs(d.h) + '><head><meta charset="utf-8"><title>' + esc(p.title) + '</title><style>' + S.fonts + '</style>' +
        d.css.map(n => '<style>' + S.css[n] + '</style>').join('') + d.s.map(s => '<style>' + s + '</style>').join('') +
        '<style>' + PAGE_CSS + '</style></head><body' + attrs(d.b) + '>' + banner + d.x + tail + '</body></html>';
    }
    const head = '<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0;background:#fff}' + PAGE_CSS + '</style></head><body>' + banner;
    if (d.t === 'backend') {
      const img = document.getElementById('gx-img-' + d.img).textContent.trim();
      return head + '<img class="gx-img" alt="' + esc(p.label) + '" src="data:image/png;base64,' + img + '">' + tail + '</body></html>';
    }
    return head + '<pre class="gx-log">' + esc(d.x) + '</pre>' + tail + '</body></html>';
  }

  function emptyHtml(st) {
    return '<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0;background:#fff;font:14px/1.5 system-ui,sans-serif}' + PAGE_CSS +
      '.gx-none{padding:20px}</style></head><body>' + bannerHtml('Step ' + st.number + ': no page of the simulator.') +
      '<div class="gx-none"><p>This step uses the R&amp;D runbot, the real site, which is not part of this gallery. Live links:</p><p class="links">' +
      linksHtml(st) + '</p></div><script>' + PAGE_JS + '<\/script></body></html>';
  }

  function show(i, j, pid, push) {
    const st = D.steps[i];
    const group = j >= 0 ? st.stages[j] : null;
    const list = group ? group.pages : st.pages;
    if (!pid) pid = list[0] || (st.stages[0] && st.stages[0].pages[0]) || null;
    if (cur.step !== i) {
      document.querySelectorAll('#nav a').forEach(a => a.classList.toggle('cur', +a.dataset.i === i));
      let h = '<h2>STEP ' + st.number + '</h2><div class="label">' + esc(st.label) + (st.scope ? '<span class="scope">' + esc(st.scope) + '</span>' : '') +
        (st.optional ? '<span class="opt">optional</span>' : '') + '</div><p>' + md(st.caption) + '</p>';
      if (st.notes.length) h += '<ul>' + st.notes.map(n => '<li>' + md(n) + '</li>').join('') + '</ul>';
      if ((st.links || []).length) h += '<p class="links">Live links, outside the gallery: ' + linksHtml(st) + '</p>';
      if (st.key_point) h += '<div class="kp"><b>KEY POINT</b>' + md(st.key_point) + '</div>';
      $('#head').innerHTML = h;
      $('#pick').innerHTML = (st.stages.length ? '<div class="stages" id="stages"></div><p class="stagecap" id="stagecap"></p>' : '') +
        '<div class="tabs" id="tabs"></div><div class="tabs" id="logtabs"></div>';
    }
    if (st.stages.length) {
      $('#stages').innerHTML = st.stages.map((sg, k) => '<button data-k="' + k + '" class="' + (k === j ? 'cur' : '') + '">' + (k + 1) + '. ' + esc(sg.label) + '</button>').join('') +
        (st.pages.length ? '<button data-k="-1" class="' + (j < 0 ? 'cur' : '') + '">More pages</button>' : '');
      $('#stagecap').innerHTML = group ? md(group.caption) : '';
      $('#stages').querySelectorAll('button').forEach(b => b.onclick = () => go(i, +b.dataset.k, null));
    }
    const main = list.filter(p => D.pages[p].kind !== 'log'), logs = list.filter(p => D.pages[p].kind === 'log');
    const tab = p => '<button data-p="' + p + '" class="' + (D.pages[p].kind === 'log' ? 'log ' : '') + (p === pid ? 'cur' : '') + '">' + esc(D.pages[p].label) + '</button>';
    $('#tabs').innerHTML = main.map(tab).join('');
    $('#logtabs').innerHTML = logs.length ? '<span style="font-size:12px;color:#5d6675;align-self:center">STEP LOGS</span>' + logs.map(tab).join('') : '';
    document.querySelectorAll('#tabs button, #logtabs button').forEach(b => b.onclick = () => go(i, j, b.dataset.p));
    if (pid && pid !== cur.page) frame.srcdoc = docHtml(pid);
    if (!pid && (cur.step !== i || cur.page)) frame.srcdoc = emptyHtml(st);
    cur = {step: i, stage: j, page: pid};
    $('#pos').textContent = (multi ? 'Part ' + D.number + ', step ' : 'Step ') + st.number + ' of the session' + (pid ? ', page ' + (list.indexOf(pid) + 1) + ' of ' + list.length : '');
    const h = '#' + (multi ? 'part=' + D.number + '&' : '') + 's=' + i + '&g=' + j + (pid ? '&p=' + pid : '');
    if (push && location.hash !== h) history.pushState(null, '', h);
  }
  function go(i, j, pid) { show(i, j, pid, true); }
  async function goPart(k, i, last) {
    await openPart(k);
    i = last ? D.steps.length - 1 : i;
    go(i, first(i), null);
  }
  async function fromHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    const k = Math.max(0, INDEX.findIndex(x => String(x.number) === q.get('part')));
    await openPart(k);
    const pid = q.get('p');
    if (pid && home[pid]) {
      const g = q.has('g') ? +q.get('g') : home[pid][1];
      return show(q.has('s') ? +q.get('s') : home[pid][0], g, pid, false);
    }
    const i = Math.min(+(q.get('s') || 0), D.steps.length - 1);
    show(i, first(i), null, false);
  }
  window.addEventListener('message', ev => {
    const pid = ev.data && ev.data.gx;
    if (pid && home[pid]) go(home[pid][0], home[pid][1], pid);
  });
  window.addEventListener('popstate', fromHash);
  window.addEventListener('hashchange', fromHash);
  $('#aboutbtn').onclick = () => $('#about').classList.toggle('open');
  $('#prev').onclick = () => {
    if (cur.step > 0) go(cur.step - 1, first(cur.step - 1), null);
    else if (P > 0) goPart(P - 1, 0, true);
  };
  $('#next').onclick = () => {
    if (cur.step < D.steps.length - 1) go(cur.step + 1, first(cur.step + 1), null);
    else if (P < INDEX.length - 1) goPart(P + 1, 0);
  };
  $('#loading').remove();
  await fromHash();
})().catch(e => { const l = document.getElementById('loading'); if (l) l.textContent = 'This gallery needs a recent browser (Chrome, Edge, Firefox or Safari from 2023 on): ' + e; });
"""


def render(title, index, shared, payloads, images):
    img_tags = ''.join(f'<script type="text/plain" id="gx-img-{k}">{v}</script>\n' for k, v in sorted(images.items()))
    part_tags = ''.join(f'<script type="application/octet-stream" id="gx-part-{k}">{v}</script>\n' for k, v in payloads.items())
    viewer_js = VIEWER_JS.replace('PAGE_JS', json.dumps(PAGE_JS)).replace('PAGE_CSS', json.dumps(PAGE_CSS))
    first = index[0]
    index_json = json.dumps(index, sort_keys=True).replace('</', '<\\/')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{VIEWER_CSS}</style></head>
<body>
<header><h1 id="title">PART {first['number']}</h1><span class="article" id="article"></span><button id="aboutbtn">About this gallery</button>
<span class="banner" id="banner">{html.escape(BANNER.format(date=first['date']))}</span></header>
<div id="about"></div>
<div id="parts"></div>
<div class="wrap"><nav id="nav"></nav><main><div id="head"><div id="loading">Loading the gallery...</div></div><div id="pick"></div>
<div class="bar"><button id="prev">Previous step</button><button id="next">Next step</button><span id="pos"></span></div>
<iframe id="frame" title="Captured page"></iframe></main></div>
<script type="application/json" id="gx-index">{index_json}</script>
<script type="application/octet-stream" id="gx-shared">{shared}</script>
{part_tags}{img_tags}<script>{viewer_js}</script>
</body></html>
"""


# ---------------------------------------------------------------------------------------------------------------------
# decode a built file (for the checks and the comparison)
def decode(path):
    """({'parts': [part data, ...], 'css', 'fonts'}, images, the file outside the payloads). Reads the format of
    milestone 1 too (one payload with the stylesheets inside), for the comparison with an older build."""
    text = open(path).read()
    unb = lambda b: json.loads(gzip.decompress(base64.b64decode(b)))  # noqa: E731
    images = dict(re.findall(r'<script type="text/plain" id="gx-img-([0-9a-f]+)">([^<]*)</script>', text))
    shell = re.sub(r'<script type="(?:application/octet-stream|text/plain)" id="gx-[^"]*">[^<]*</script>', '', text)
    old = re.search(r'<script type="application/octet-stream" id="gx-data">([^<]*)</script>', text)
    if old:
        data = unb(old.group(1))
        shared = {'css': data.pop('css'), 'fonts': data.pop('fonts')}
        parts = [data]
    else:
        shared = unb(re.search(r'<script type="application/octet-stream" id="gx-shared">([^<]*)</script>', text).group(1))
        parts = [unb(b) for b in re.findall(r'<script type="application/octet-stream" id="gx-part-[\w-]+">([^<]*)</script>', text)]
    return {'parts': parts, 'css': shared['css'], 'fonts': shared['fonts']}, images, shell


# ---------------------------------------------------------------------------------------------------------------------
# checks
def deny_list():
    """[(category, regex)]. Real names are read at check time from the export file and the PSXSIM_NAME_DOCS folders (both local,
    never shipped), so this file holds none. Plus fixed entries named by the gallery plan."""
    entries = [
        ('psxrunbot host', r'psxrunbot\.odoo\.com'),
        ('psrunbot host', r'psrunbot[\w.-]*'),
        # runbot@odoo.com (the git identity of the exported precommit step) is allowed: Ahmad, 2026-11-26
        ('odoo.com login or address', r'(?<![\w.+-])(?!runbot@odoo\.com)[\w.+-]+@odoo\.com'),
        ('identity file', r'id_ed25519|id_rsa\b|identity_file\s*[:=]\s*\S+'),
        ('NOT TAUGHT: top-level install_module_pattern', r'install_module_pattern'),
        ('NOT TAUGHT: branch protection', r'branch protection'),
        ('NOT TAUGHT: developers are runbot administrators', r'runbot administrator|\bAdministrator\b'),
    ]
    names = set()
    export = os.path.join(REPO, 'psxrunbot_config.json')
    if os.path.exists(export):
        exp = json.load(open(export))
        for key in ('projects', 'repos'):
            names |= {r.get('name') for r in exp.get(key, []) if r.get('name')}
        names |= {h.get('name') for h in exp.get('hosts', []) if h.get('name')}
        for r in exp.get('remotes', []):
            m = re.match(r'^git@github\.com:([^/]+)/', r.get('name') or '')
            if m:
                names.add(m.group(1))
        names |= set(re.findall(r'psae-[a-z0-9][a-z0-9-]*', json.dumps(exp)))
    # extra folders of private notes to read psae- names from: PSXSIM_NAME_DOCS (os.pathsep separated)
    folders = [f for f in os.environ.get('PSXSIM_NAME_DOCS', '').split(os.pathsep) if f] + [REPO]
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if f.endswith('.md'):
                names |= set(re.findall(r'psae-[a-z0-9][a-z0-9-]*', open(os.path.join(folder, f)).read()))
    names -= {'odoo', 'enterprise', 'R&D', 'psae-internal', 'odoo/odoo', 'odoo/enterprise', ORG_FROM}  # odoo-ps is kept: Ahmad, 2026-11-26
    names = {n.rstrip('-') for n in names if n.rstrip('-') not in INVENTED_PSAE and n.rstrip('-') != 'psae'}
    for n in sorted(names):
        entries.append(('real name from the export or the internal docs', r'(?<![\w-])' + re.escape(n) + r'(?![\w-])'))
    return entries


SECRET_REGEXES = [  # documented fallback and second opinion next to gitleaks
    ('GitHub token', r'\bgh[pousr]_[A-Za-z0-9]{30,}'),
    ('GitHub fine-grained token', r'github_pat_[A-Za-z0-9_]{20,}'),
    ('AWS access key', r'\bAKIA[0-9A-Z]{16}\b'),
    ('Slack token', r'\bxox[abposr]-[A-Za-z0-9-]{10,}'),
    ('private key', r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    ('password in a URI', r'\b[a-z][a-z0-9+.-]*://[^/\s:@"\'<>]+:[^/\s@"\'<>]+@'),
    ('assigned secret', r'(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d)\b\s*[:=]\s*["\'][^"\'\s]{8,}["\']'),
]

STYLE_REGEXES = [('em dash', '—'), ('en dash', '–'), ('double hyphen used as a dash', r'\s--\s'),
                 ('emoji', '[\U0001F300-\U0001FAFF☀-➿]')]
CAPTION_ONLY = [('simulated autorebase in a caption', r'(?i)auto-?rebase'), ('ASK question in a caption', r'\bASK\b'),
                ('trainer console in a caption', r'(?i)trainer console|tools panel'), ('S15 or S17', r'\bS1[57]\b')]


def texts_of(data, raw_dir, prefix=''):
    """(where, text) of everything a reader of one part can see or read, decoded."""
    out = []
    for step in data['steps']:
        out.append((f'{prefix}step {step["number"]} caption', '\n'.join(
            [step['label'], step['caption'], step['key_point']] + step['notes'] + [s['label'] + ' ' + s['caption'] for s in step['stages']]
            + [link['label'] for link in step.get('links', [])])))
    out.append((f'{prefix}gallery intro', data['intro'] + ' ' + json.dumps(data['skipped'])))
    for pid, page in sorted(data['pages'].items()):
        doc = data['docs'][page['doc']]
        out.append((f'{prefix}page {pid} {page["label"]} (label)', page['label'] + ' ' + page['title']))
        if doc.get('x'):
            out.append((f'{prefix}page {pid} {page["label"]}', doc['x']))
        if doc['t'] == 'backend' and raw_dir:
            # a screenshot: the visible text of the page it was taken from, after the same rename
            raw = json.load(open(os.path.join(raw_dir, pid + '.json')))
            out.append((f'{prefix}page {pid} {page["label"]} (screenshot text)', raw['text']))
    return out


def check_file(path, raw_root, gitleaks, scan_dir):
    """Every check on one built file (one part, or the combined file with every part in it)."""
    lib, images, shell = decode(path)
    multi = len(lib['parts']) > 1
    problems = []
    texts = [('file outside the payload', shell)]
    for data in lib['parts']:
        texts += texts_of(data, os.path.join(raw_root, data['part']), f'{data["part"]} ' if multi else '')
    deny = deny_list()
    for where, text in texts:
        for category, rx in deny:
            for m in re.finditer(rx, text, flags=re.I if 'NOT TAUGHT' not in category or 'Administrator' not in rx else 0):
                hit = m.group(0)
                shown = hit if not category.startswith('real name') else hit[:6] + '***'
                problems.append(f'NAME CHECK {category}: "{shown}" in {where}')
        for category, rx in SECRET_REGEXES:
            for m in re.finditer(rx, text):
                problems.append(f'SECRET SCAN (regex) {category} in {where}: {m.group(0)[:12]}***')
        if where.endswith('caption') or where.endswith('gallery intro'):
            for category, rx in STYLE_REGEXES + CAPTION_ONLY:
                if re.search(rx, text):
                    problems.append(f'TEXT STYLE {category} in {where}')
    # links: every internal link goes to a captured page of the same part, only the storyboard's external links stay live
    for data in lib['parts']:
        prefix = f'{data["part"]} ' if multi else ''
        for step in data['steps']:
            for link in step.get('links', []):
                if link['url'] not in EXTERNAL_OK:
                    problems.append(f'LINK CHECK {prefix}step {step["number"]}: live link {link["url"][:80]}')
        for pid, page in data['pages'].items():
            doc = data['docs'][page['doc']]
            for target in re.findall(r'data-gx="([^"]+)"', doc.get('x') or ''):
                if target not in data['pages']:
                    problems.append(f'LINK CHECK {prefix}page {pid}: link to a page that is not in the file ({target})')
            for href in re.findall(r'\shref="([^"#][^"]*)"', doc.get('x') or ''):
                if html.unescape(href) not in EXTERNAL_OK:
                    problems.append(f'LINK CHECK {prefix}page {pid}: live link {href[:80]}')
            for src in re.findall(r'\ssrc="(?!data:)([^"]+)"', doc.get('x') or ''):
                problems.append(f'LINK CHECK {prefix}page {pid}: resource loaded from outside the file {src[:80]}')
            if re.search(r'url\(\s*(?!["\']?(?:data:|about:invalid))', doc.get('x') or ''):
                problems.append(f'LINK CHECK {prefix}page {pid}: url() to outside the file')
            if doc['t'] == 'backend' and doc['img'] not in images:
                problems.append(f'LINK CHECK {prefix}page {pid}: image {doc["img"]} not in the file')
            for name in doc.get('css', []):
                if name not in lib['css']:
                    problems.append(f'LINK CHECK {prefix}page {pid}: stylesheet {name} not in the file')
    for name, css in list(lib['css'].items()) + [('fonts', lib['fonts'])]:
        if re.search(r'url\(\s*(?!["\']?(?:data:|about:invalid))', css):
            problems.append(f'LINK CHECK stylesheet {name}: url() to outside the file')
    if re.search(r'(?:src|href)="https?://', shell):
        problems.append('LINK CHECK viewer: loads something from outside the file')
    # secret scan with gitleaks on the decoded content and on the file itself
    leaks = None
    if gitleaks:
        os.makedirs(scan_dir, exist_ok=True)
        for f in os.listdir(scan_dir):
            os.remove(os.path.join(scan_dir, f))
        for i, (where, text) in enumerate(texts):
            with open(os.path.join(scan_dir, f'{i:04d}.txt'), 'w') as f:
                f.write(text)
        leaks = []
        for source in (scan_dir, path):
            report = os.path.join(os.path.dirname(scan_dir), os.path.basename(scan_dir) + '.gitleaks.json')
            proc = subprocess.run([gitleaks, 'dir', source, '--no-banner', '--redact', '--report-format', 'json', '--report-path', report,
                                   '--exit-code', '3', '--max-target-megabytes', '64', '--log-level', 'warn'], capture_output=True, text=True)
            if proc.returncode not in (0, 3):
                problems.append(f'SECRET SCAN gitleaks failed on {source}: {proc.stderr[-300:]}')
                continue
            found = json.load(open(report)) if os.path.exists(report) and os.path.getsize(report) else []
            for leak in found:
                problems.append(f'SECRET SCAN (gitleaks) {leak.get("RuleID")} in {leak.get("File")}')
            leaks.append((source, len(found)))
    return problems, leaks, lib


# ---------------------------------------------------------------------------------------------------------------------
# compare two builds
MASKS = [
    (r'\b[0-9a-f]{7,40}\b', '<sha>'),
    (r'csrf_token" value="[^"]*"', 'csrf_token" value="<csrf>"'),
    (r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:[.,]\d+)?', '<datetime>'),
    (r'\d{2}:\d{2}:\d{2}', '<time>'),
    (r'\d{4}-\d{2}-\d{2}', '<date>'),
    (r'\b\d+(?:\.\d+)?\s?(?:ms|s|sec|seconds?|minutes?|min|hours?|h|days?)\b', '<duration>'),
    (r'\b(?:a|an|\d+) (?:second|minute|hour|day)s? ago\b', '<age>'),
    (r'\b\d+(?:\.\d+)?s\b', '<duration>'),
    (r'in \d+(?:\.\d+)?s\b', 'in <duration>'),
    (r'\b\d+m\b', '<duration>'),  # build age in minutes on a build page ("26m")
    (r'\b\d+ queries \(\+\d+ extra\)', '<queries>'),
    (r'\b\d+ queries\b', '<n> queries'),  # the simulated container draws query counts at random (REPORT section 6)
    (r'Length: \d+ \(\w+\)', 'Length: <size>'),  # size of the simulated database dump
    (r'saved \[\d+/\d+\]', 'saved [<size>]'),
    (r'loaded in \d+\.\d+s', 'loaded in <duration>'),
    (r'(?:Yesterday|Today) at \d+:\d+ [AP]M', '<when>'),
]


def masked(text):
    for rx, rep in MASKS:
        text = re.sub(rx, rep, text)
    return text


def comparable(path):
    lib, images, _shell = decode(path)
    multi = len(lib['parts']) > 1
    out = {}
    for data in lib['parts']:
        prefix = f'{data["part"]} ' if multi else ''
        out[f'{prefix}steps'] = masked(json.dumps(data['steps'], sort_keys=True, indent=0))
        for pid, page in sorted(data['pages'].items()):
            doc = data['docs'][page['doc']]
            body = doc.get('x') or f'<image {page["label"]}>'
            out[f'{prefix}{pid} {page["label"]}'] = masked(body)
    return out, lib


def compare(a, b):
    ca, da = comparable(a)
    cb, db = comparable(b)
    diffs = []
    for key in sorted(set(ca) | set(cb)):
        if ca.get(key) != cb.get(key):
            if key not in ca or key not in cb:
                diffs.append((key, ['only in one build']))
                continue
            lines = [l for l in difflib.unified_diff(ca[key].splitlines(), cb[key].splitlines(), lineterm='', n=0) if not l.startswith(('---', '+++', '@@'))]
            diffs.append((key, lines))
    return diffs, (da, db)


def summary(lib):
    pages = sum(len(d['pages']) for d in lib['parts'])
    dates = sorted({d['date'] for d in lib['parts']})
    return pages, ', '.join(dates)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('build', 'check'):
        s = sub.add_parser(name)
        s.add_argument('--raw', required=True)
        s.add_argument('--out', required=True)
        s.add_argument('--gitleaks')
        s.add_argument('--org-alias')
        s.add_argument('--combined', action='store_true', help=f'also the combined file ({COMBINED}) of the parts given')
        s.add_argument('--no-parts', action='store_true', help='only the combined file, not the per-part files')
        s.add_argument('parts', nargs='+')
    c = sub.add_parser('compare')
    c.add_argument('old')
    c.add_argument('new')
    args = p.parse_args()
    if args.cmd == 'build':
        if not args.no_parts:
            for part in args.parts:
                path, stats, m = build_part(os.path.join(args.raw, part), args.out, args.org_alias)
                print(f'BUILT {part} {path} {os.path.getsize(path) / 1e6:.2f} MB, {len(m["steps"])} steps, {len(m["pages"])} pages, links: '
                      f'{stats["internal"]} inside the gallery, {stats["inactive"]} inactive, {stats["external"]} external')
                for f in m.get('failures', []):
                    print(f'CAPTURE FAILURE {part}: {f}')
        if args.combined:
            path, stats, pages = build_combined(args.raw, args.out, args.parts, args.org_alias)
            print(f'BUILT combined {path} {os.path.getsize(path) / 1e6:.2f} MB, {len(args.parts)} parts, {pages} pages, links: '
                  f'{stats["internal"]} inside the gallery, {stats["inactive"]} inactive, {stats["external"]} external')
        return 0
    if args.cmd == 'check':
        failed = 0
        files = [] if args.no_parts else [(part, os.path.join(args.out, f'{part}.html')) for part in args.parts]
        if args.combined:
            files.append(('combined', os.path.join(args.out, COMBINED)))
        for name, path in files:
            problems, leaks, _lib = check_file(path, args.raw, args.gitleaks, os.path.join(args.out, 'scan', name))
            for line in problems:
                print(f'CHECK FAIL {name} {line}')
            print(f'NAME CHECK {name}: {len(deny_list())} deny entries, ' + ('PASS' if not any(l.startswith('NAME CHECK') for l in problems) else 'FAIL'))
            if leaks is None:
                print(f'SECRET SCAN {name}: gitleaks not installed, regex scan only: ' + ('PASS' if not any(l.startswith('SECRET') for l in problems) else 'FAIL'))
            else:
                print(f'SECRET SCAN {name}: gitleaks on {len(leaks)} sources ({sum(n for _s, n in leaks)} finding(s)) and regex scan: '
                      + ('PASS' if not any(l.startswith('SECRET') for l in problems) else 'FAIL'))
            print(f'LINK CHECK {name}: ' + ('PASS' if not any(l.startswith('LINK') for l in problems) else 'FAIL'))
            print(f'TEXT STYLE {name}: ' + ('PASS' if not any(l.startswith('TEXT') for l in problems) else 'FAIL'))
            failed += bool(problems)
        return 1 if failed else 0
    diffs, (da, db) = compare(args.old, args.new)
    (pa, dta), (pb, dtb) = summary(da), summary(db)
    print(f'COMPARE {args.old} ({dta}) and {args.new} ({dtb}): {pa} and {pb} pages, '
          f'{len(diffs)} page(s) differ after masking hashes, times, durations and ages')
    for key, lines in diffs:
        print(f'  {key}: {len(lines)} line(s)')
        for line in lines[:6]:
            print('     ' + line[:200])
    return 0


if __name__ == '__main__':
    sys.exit(main())
