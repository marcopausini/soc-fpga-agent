"""Shared fixtures of the explorer tests: a copy of the made-up fixture of evaluation §3 per test, the generation of a
page from one of its inputs files, the data of the page read back, and a browser page when the browser of the
`human-projection` setup is exported (`AEO_BROWSER`)."""
import json
import os
import re
import shutil
from pathlib import Path

import pytest
import yaml

from explorer.page import build

FIXTURE = Path(__file__).resolve().parent / "fixture"
DATA_RX = re.compile(r"const DATA = (.*?);</script>", re.S)


def page_data(page):
    return json.loads(DATA_RX.search(Path(page).read_text(encoding="utf-8")).group(1))


class Fx:
    """A copy of the fixture in a temporary folder, with helpers to change its files and generate a page."""

    def __init__(self, root):
        self.root = root
        self.arch = root / "project" / "architecture" / "irrigation"

    def path(self, rel):
        return self.root / rel

    def load(self, rel):
        return yaml.safe_load(self.path(rel).read_text(encoding="utf-8"))

    def dump(self, rel, data):
        self.path(rel).write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")

    def build(self, inputs="inputs-g1.yaml", name=None):
        out = self.root / "out" / ((name or Path(inputs).stem) + ".html")
        rep = build(self.root / inputs, out, out.with_suffix(".json"))
        return out, rep, page_data(out)


@pytest.fixture
def fx(tmp_path):
    root = tmp_path / "fx"
    shutil.copytree(FIXTURE, root)
    return Fx(root)


def _browser_ok():
    exe = os.environ.get("AEO_BROWSER")
    return bool(exe and Path(exe).exists())


needs_browser = pytest.mark.skipif(not _browser_ok(), reason="no browser: export it with check_page.py --env")


@pytest.fixture(scope="session")
def browser():
    if not _browser_ok():
        pytest.skip("no browser: export it with check_page.py --env")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ["AEO_BROWSER"], args=["--no-sandbox"])
        yield br
        br.close()


@pytest.fixture
def open_page(browser):
    pages = []

    def _open(path, w=1440, h=900):
        pg = browser.new_page(viewport={"width": w, "height": h})
        pg.errors = []
        pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(Path(path).resolve().as_uri())
        pg.wait_for_timeout(80)
        pages.append(pg)
        return pg
    yield _open
    for p in pages:
        assert not p.errors, p.errors
        p.close()
