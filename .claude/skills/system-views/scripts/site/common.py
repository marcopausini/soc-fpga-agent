"""Helpers every page kind shares: text, git, the page frame (head, top bar, theme switch, revision box)."""
import datetime
import html
import json
import re
import subprocess
from pathlib import Path

import yaml

PRES = {}                       # the project's presentation file (configure); names, order, layout hints, check targets
PROJ = 'Project'
THREAD = None
MODULE = None
APP = None


def configure(project):
    """Read <project>/.projections/presentation.yaml (specification §3 rule 2) before any page module is imported."""
    global PRES, PROJ, THREAD, MODULE, APP
    p = Path(project) / '.projections' / 'presentation.yaml'
    PRES = load(p) if p.exists() else {}
    PROJ = (PRES.get('project') or {}).get('name', 'Project')
    THREAD = PRES.get('thread')
    MODULE = PRES.get('module')
    APP = PRES.get('app_element')
    return PRES


def pres(*keys, default=None):
    """A value of the presentation file by its key path, or the default."""
    v = PRES
    for k in keys:
        v = v.get(k) if isinstance(v, dict) else None
        if v is None:
            return default
    return v


def esc(s):
    return html.escape('' if s is None else str(s), quote=True)


def load(p):
    with open(p, encoding='utf-8') as f:
        return yaml.safe_load(f)


def git(repo, *args):
    try:
        return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError:
        return ''


def plain(s):
    """Markdown inline to plain text, white space collapsed (for titles, tooltips and clipped texts)."""
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', str(s or ''))
    return re.sub(r'\s+', ' ', s.replace('`', '').replace('**', '')).strip()


def short(s, n=220):
    s = plain(s)
    return s if len(s) <= n else s[:n - 1].rsplit(' ', 1)[0] + ' …'


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def vstr(v):
    """A YAML value as text: dicts per satellite type become 'asic: x · fpga: y'."""
    if isinstance(v, dict):
        return ' · '.join(f'{k.upper()} {vv}' for k, vv in v.items())
    if isinstance(v, list):
        return ', '.join(map(str, v))
    return '' if v is None else str(v)


# ----------------------------------------------------------------------------- page frame

def built_time():
    return datetime.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z')


def page_head(title, css_href='assets/site.css', theme='dark', prefix=''):
    """<html data-theme-default>: the page's theme until the reader picks one (assets/theme.js keeps the choice)."""
    return f'''<!DOCTYPE html>
<html lang="en" data-theme-default="{theme}" data-theme="{theme}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="stylesheet" href="{css_href}">
<script src="{prefix}assets/theme.js"></script>
</head>'''


def theme_switch():
    return ('<button type="button" class="theme" id="theme" aria-pressed="false" title="Switch the theme">'
            '<span class="th th-l">Light</span><span class="th th-d">Dark</span></button>')


def topbar(active, modules, index='index.html', system='system.html', req='requirements.html',
           module_href=lambda m: f'modules/{m}.html', software='software.html'):
    """The top bar of the three overview pages; `active` is 'index', 'system' or 'requirements'."""
    def tab(key, href, label):
        if key == active:
            return f'<a class="tb on" href="{href}" aria-current="page">{label}</a>'
        return f'<a class="tb" href="{href}">{label}</a>'
    return ('<nav class="topbar" aria-label="Pages"><a class="home mono" href="index.html">' + esc(PROJ) + '</a>'
            + tab('index', index, 'Life cycle') + tab('system', system, 'System explorer')
            + tab('requirements', req, 'Requirements')
            + tab('software', software, 'Software')          # WI-050 S2: between requirements and modules (Q2, Q6)
            + '<span class="crumb">Modules</span>'
            + ''.join(f'<a class="tb mono" href="{esc(module_href(m))}">{m}</a>' for m in modules)
            + '<span class="tb-fill"></span>' + theme_switch() + '</nav>')


def stale_banner():
    """Hidden until assets/site.js (or the page script) finds a newer revision in assets/latest-rev.js."""
    return ('<div class="stale" id="stale" hidden role="status"><b>The work products have moved on since this page was built.</b> '
            '<span id="stale-detail"></span> Rebuild the pages to see the current state.</div>')


def write_latest_rev(out, P):
    """The newest revision, for the revision banner; a commit hook can rewrite this one line without a rebuild."""
    (out / 'assets' / 'latest-rev.js').write_text(
        f'window.VIEWS_HEAD = {json.dumps({"rev": P.rev, "date": P.rev_date})};\n', encoding='utf-8')


def freshness(P):
    """The build time and the warning that the working tree held uncommitted changes."""
    dirty = (f'<span class="warn">working tree: {len(P.dirty)} uncommitted change(s) read</span>' if P.dirty else '')
    return built_time(), dirty
