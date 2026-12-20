"""Identifier links: resolves an identifier of the work products to the link the page set holds (relative path + #id)."""
import re
from collections import OrderedDict

from common import esc, short, plain, as_list, MODULE, pres

SRCID = pres('project', 'id_pattern')   # stated-requirement identifiers of the project's source

TOKEN = re.compile(
    r'(?<![\w.\-#/])('
    r'ISS-\d+|SD-\d+|OS-\d+|RC-\d+|' + (SRCID + '|' if SRCID else '') + r'[A-Z]{2,4}-[A-Z]?\d+'
    r'|[a-z][a-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*'
    r'|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Z][A-Z0-9_]*)?'
    r'|[0-9][A-Z0-9]{5}'
    r')(?![\w\-])')


def kind_word(r):
    """A requirement record as the module page names it."""
    return {'stated': 'stated', 'sub': 'subrequirement', 'reworded': 'subrequirement'}.get(r['kind'], r['kind'])


class Links:
    """Resolves an identifier to its link, as the page set will hold it (relative path + #id)."""

    def __init__(self, D, page, local=None, shown_scen=(), home_issues=()):
        self.D = D
        self.page = page
        self.local = local or {}
        self.shown_scen = set(shown_scen)
        self.home_issues = set(home_issues)
        self.used_issues = OrderedDict()
        if page == 'module':
            self.req_page, self.sys_page, self.idx, self.src = '../requirements.html', '../system.html', '../index.html', '../../'
            self.mod = lambda m: f'{m}.html'
        else:
            self.req_page, self.sys_page, self.idx, self.src = 'requirements.html', 'system.html', 'index.html', '../'
            self.mod = lambda m: f'modules/{m}.html'

    def module_href(self, m, anchor=None):
        a = anchor or m
        if self.page == 'module' and m == MODULE:
            return '#' + a
        return f'{self.mod(m)}#{a}'

    def element_href(self, e):
        if e in self.D.specs:
            return self.module_href(e)
        return f'{self.sys_page}#{e}'

    def resolve(self, tok):
        D = self.D
        if tok in D.issues:
            iss = D.issues[tok]
            if self.page == 'module':
                self.used_issues[tok] = True
                return '#' + tok, 'issue', f"{tok} ({iss['status']}): {short(plain(iss['question']), 160)}"
            if tok in self.home_issues:
                return '#' + tok, 'issue', f"{tok} ({iss['status']}): {short(plain(iss['question']), 160)}"
            return f"{self.src}{iss['file']}#{tok}", 'issue', f"{tok} ({iss['status']}), in {iss['file']}"
        if tok in self.local:
            return '#' + tok, self.local[tok], ''
        if self.page == 'module' and f'{MODULE}.{tok}' in D.methods:
            return f'#{MODULE}.{tok}', 'method', D.methods[f'{MODULE}.{tok}'].get('purpose', '')
        if tok in D.sd:
            return f'{self.sys_page}#{tok}', 'decision', 'system decision: ' + D.sd[tok]['question']
        if tok in D.scenarios:
            if self.page == 'module' and tok in self.shown_scen:
                return '#' + tok, 'scenario', D.scenarios[tok]['name']
            return f'{self.sys_page}#{tok}', 'scenario', D.scenarios[tok]['name']
        if tok in D.rc:
            return f'{self.src}arch/recovery/{D.rc[tok]}#{tok}', 'recovery', f'recovery candidate, arch/recovery/{D.rc[tok]}'
        if tok in D.keys:
            m, sec = D.keys[tok]
            return self.module_href(m, tok), 'key', f'{m} specification, {sec}'
        if tok in D.methods:
            el = D.methods[tok]['element']
            if el in D.specs:
                return self.module_href(el, tok), 'method', D.methods[tok].get('purpose', '')
            return f'{self.sys_page}#{tok}', 'method', D.methods[tok].get('purpose', '')
        if tok in D.elements:
            return self.element_href(tok), 'element', D.elements[tok]['name']
        if tok in D.ifaces:
            return f'{self.sys_page}#{tok}', 'interface', '; '.join(map(str, D.ifaces[tok].get('items') or []))
        if tok in D.clocks or tok in D.resets:
            c = D.clocks.get(tok) or D.resets.get(tok)
            return f'{self.sys_page}#{tok}', 'clock', c.get('note', '')
        if tok in D.ptree:
            return f'{self.sys_page}#{tok}', 'element', D.ptree[tok]['name']
        if tok in D.req:
            r = D.req[tok]
            return f'{self.req_page}#{tok}', 'req', f"{kind_word(r)} {('of ' + r['sid']) if r['sid'] else ''}: {short(r['text_w'], 160)}"
        if tok in D.sid2id:
            return f'{self.req_page}#{tok}', 'req', 'stated requirement ' + tok
        if tok in D.passages:
            return f'{self.req_page}#{tok}', 'req', 'source passage §' + str(D.passages[tok].get('section'))
        return None

    def a(self, tok, text=None, cls=''):
        r = self.resolve(tok)
        if not r:
            return f'<span class="id">{esc(text or tok)}</span>'
        href, kind, title = r
        return (f'<a class="id k-{kind} {cls}" href="{esc(href)}"'
                + (f' title="{esc(title)}"' if title else '') + f'>{esc(text or tok)}</a>')

    def linkify(self, s):
        """Prose (with Markdown inline code) to HTML; every known identifier becomes a link."""
        s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', str(s or '')).replace('**', '')
        out = []
        for i, part in enumerate(s.split('`')):
            frag = self._link_text(part)
            out.append(f'<code>{frag}</code>' if i % 2 else frag)
        return ''.join(out)

    def _link_text(self, s):
        out, pos = [], 0
        for m in TOKEN.finditer(s):
            tok = m.group(1)
            r = self.resolve(tok)
            if not r:
                continue
            out.append(esc(s[pos:m.start(1)]))
            out.append(self.a(tok))
            pos = m.end(1)
        out.append(esc(s[pos:]))
        return ''.join(out)

    def ids(self, items, sep=' '):
        return sep.join(self.a(str(t)) for t in as_list(items))


