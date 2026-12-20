#!/usr/bin/env python3
"""Build the pages of the system-views skill (soc-fpga-engineering agent/system-views/specification.md §2).

  index.html               life-cycle overview            lifecycle.py
  system.html              system explorer                system.py   (layout and routing: geometry.py)
  requirements.html        requirements                   requirements.py
  software.html            software                       software.py (reads data/software.json of software_reader.py)
  modules/<module>.html    one page per module            module.py
  assets/                  site.css, site.js, theme.js, page scripts (copied) and latest-rev.js (written)
  data/                    derived data of the build (software.json and findings); never a source

usage: python3 build.py --project <project repository> [--out <folder>] [--methodology <methodology.md>] [--auto-card]
Names, drawing order, layout hints and check targets: <project>/.projections/presentation.yaml (§3 rule 2).
Every fact on a page comes from a work product named in its basis note; nothing is typed in by hand.
"""
import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import common                                    # noqa: E402


def write(out, rel, text, log):
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    log.append(f'{rel}: {p.stat().st_size / 1024:.0f} KB')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True, help='the project repository')
    ap.add_argument('--out', help='the folder the pages are written to (default: <project>/.projections/site)')
    ap.add_argument('--methodology', help='methodology.md (default: soc-fpga-engineering/ beside the project)')
    ap.add_argument('--auto-card', action='store_true', help='system explorer: lay out the card level automatically')
    a = ap.parse_args()
    project = Path(a.project).resolve()
    out = Path(a.out) if a.out else project / '.projections' / 'site'
    common.configure(project)                    # before the page modules: they read the presentation file at import

    import software_reader                       # noqa: E402
    import lifecycle, module, requirements, system, software   # noqa: E402,E401
    from loader import Project                   # noqa: E402

    P = Project(project, a.methodology)
    log = []
    out.mkdir(parents=True, exist_ok=True)
    data = out / 'data'
    software_reader.run(project, data)
    software.DATA, software.FINDINGS = data / 'software.json', data / 'findings-software-page.md'
    shutil.copytree(HERE / 'assets', out / 'assets', dirs_exist_ok=True)
    common.write_latest_rev(out, P)
    write(out, 'index.html', lifecycle.build_index(P), log)
    for m in P.modules:                          # one page per module with arch/modules/<m>/spec.yaml
        write(out, f'modules/{m}.html', module.build_module(P, m), log)
    page, note = requirements.build_requirements(P)
    write(out, 'requirements.html', page, log)
    page, sys_log = system.build_system(P, a.auto_card)
    write(out, 'system.html', page, log)
    page, sw_note = software.build_software(sorted(P.specs), P=P)
    write(out, 'software.html', page, log)
    print('\n'.join(log))
    print(note)
    print(sw_note)
    print('\n'.join(sys_log))


if __name__ == '__main__':
    main()
