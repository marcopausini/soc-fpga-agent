"""Shared helpers of the rtl-engineer scripts: project configuration, module specification, work-product
paths, width expressions, verdicts and the check log.

Exit status of every check: 0 pass, 2 fail, 1 broken tool or error, 3 stopped by a loop limit, 4 stopped on an
open issue the activity may not start on (an open µarch issue without a ruling).
No project, vendor or company content here: the project names its paths in `pl/config.yaml`.
"""
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / "assets"
PASS, FAIL, BROKEN, STOPPED, OPEN_ISSUE = 0, 2, 1, 3, 4
ISSUE_RE = re.compile(r"^ISS-\d+$")


class Broken(Exception):
    """A tool, licence or input out of reach: reported as a broken tool (exit 1), never as a pass."""


class OpenIssue(Exception):
    """An open issue the activity may not start on: a stop of the procedure (exit 4), not a broken tool."""


def load_yaml(path):
    with open(path) as fh:
        return yaml.safe_load(fh)


def schema(name):
    return json.loads((ASSETS / "schemas" / f"{name}.schema.json").read_text())


def validate(data, name):
    """Errors of `data` against the skill's schema `name`, as strings `<path>: <message>`."""
    import jsonschema
    v = jsonschema.Draft202012Validator(schema(name))
    return [f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(data), key=lambda e: list(e.absolute_path))]


class Project:
    """A project and one of its modules: configuration, specification and work-product folders."""

    def __init__(self, root, module, config=None):
        self.root = Path(root).resolve()
        self.module = module
        cfg_path = Path(config) if config else self.root / "pl" / "config.yaml"
        if not cfg_path.is_file():
            raise Broken(f"no project configuration {cfg_path}")
        self.cfg = load_yaml(cfg_path) or {}
        errs = validate(self.cfg, "config")
        if errs:
            raise Broken("pl/config.yaml: " + "; ".join(errs))
        self.mcfg = (self.cfg.get("modules") or {}).get(module)
        if self.mcfg is None:
            raise Broken(f"module {module} not in pl/config.yaml modules")
        self.dir = self.root / "pl" / module

    # ---- work products
    def wp(self, *parts):
        return self.dir.joinpath(*parts)

    @property
    def checks(self):
        d = self.wp("checks")
        d.mkdir(parents=True, exist_ok=True)
        return d

    # ---- specification, possibly at a fixed revision of the project
    def spec_file(self, rel):
        s = self.mcfg["spec"]
        path = f"{s['dir'].rstrip('/')}/{rel}"
        if s.get("ref"):
            r = subprocess.run(["git", "-C", str(self.root), "show", f"{s['ref']}:{path}"],
                               capture_output=True, text=True)
            if r.returncode:
                return None
            return r.stdout
        p = self.root / path
        return p.read_text() if p.is_file() else None

    def spec_list(self, rel_dir):
        s = self.mcfg["spec"]
        path = f"{s['dir'].rstrip('/')}/{rel_dir}"
        if s.get("ref"):
            r = subprocess.run(["git", "-C", str(self.root), "ls-tree", "--name-only", f"{s['ref']}:{path}"],
                               capture_output=True, text=True)
            return sorted(r.stdout.split()) if r.returncode == 0 else []
        p = self.root / path
        return sorted(x.name for x in p.iterdir()) if p.is_dir() else []

    def spec(self):
        txt = self.spec_file("spec.yaml")
        return yaml.safe_load(txt) if txt else None

    def testplan(self):
        txt = self.spec_file("testplan.yaml")
        return yaml.safe_load(txt) if txt else None

    def spec_md(self):
        return self.spec_file("spec.md") or ""

    def regs(self):
        out = {}
        for name in self.spec_list("regs"):
            if name.endswith((".yaml", ".yml")):
                out[name] = yaml.safe_load(self.spec_file(f"regs/{name}") or "")
        return out

    def uarch(self):
        p = self.wp("uarch", "uarch.yaml")
        return load_yaml(p) if p.is_file() else None

    def controls(self):
        p = self.wp("controls.yaml")
        return load_yaml(p) if p.is_file() else None

    # ---- tools
    def tool(self, name, exe=None):
        """Path of a tool named in `tools:`; an install root gives `<root>/bin/<exe>` or `<root>/tools/bin/<exe>`; a
        root that holds dated releases (`<root>/<name>_<date>/bin/<exe>`) gives the newest one (name it in the
        configuration to pin another)."""
        t = (self.cfg.get("tools") or {}).get(name)
        if not t:
            raise Broken(f"tool {name} not named in pl/config.yaml tools")
        p = Path(os.path.expandvars(str(t)))
        if p.is_dir():
            def under(root):
                for sub in ("bin", "tools/bin"):
                    cand = root / sub / (exe or name)
                    if cand.exists():
                        return str(cand)
                return None
            found = under(p)
            if found:
                return found
            nat = lambda d: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", d.name)]  # noqa: E731
            releases = sorted((d for d in p.iterdir() if d.is_dir() and under(d)), key=nat)
            if releases:
                found = under(releases[-1])
                print(f"tool {name}: release {releases[-1].name} of {p} (newest of {len(releases)})")
                return found
            raise Broken(f"tool {name}: no {exe or name} under {p}")
        found = shutil.which(str(t))
        if not found:
            raise Broken(f"tool {name}: {t} not found")
        return found

    def _role(self, name):
        v = (self.cfg.get("rules") or {}).get(name)
        if not v:
            raise Broken(f"rules.{name}: not in pl/config.yaml")
        entry, _, path = (v[0] if isinstance(v, list) else v).partition(":")
        c = (self.cfg.get("company") or {}).get(entry)
        if not c:
            raise Broken(f"rules.{name}: company entry {entry} not in pl/config.yaml")
        return Path(os.path.expandvars(c["path"])), path

    def role(self, name):
        """Path of a company role (`rules.<name>`: `<company entry>:<path>`; a list gives its first item)."""
        root, path = self._role(name)
        return root / path

    def role_root(self, name):
        """The checkout a role lies in."""
        return self._role(name)[0]

    def fill(self, template, **kw):
        """A command template of the configuration with {module}, {project}, {pl}, {tools[<name>]}, {rules[<role>]}
        and the given fields."""
        base = {"module": self.module, "project": str(self.root), "pl": str(self.dir)}
        base.update({k: str(v) for k, v in kw.items()})
        base["tools"] = {k: os.path.expandvars(str(v)) for k, v in (self.cfg.get("tools") or {}).items()}
        base["rules"] = {}
        for k in self.cfg.get("rules") or {}:
            try:
                base["rules"][k] = str(self.role(k))
            except Broken:
                pass
        try:
            return template.format(**base)
        except (KeyError, IndexError) as ex:
            raise Broken(f"command template '{template}': placeholder {ex} not available here")


# ---- spec helpers ---------------------------------------------------------------------------------------

def params_of(spec, override=None):
    """Parameter values: the specification's where concrete (int), the given ones over them."""
    out = {}
    for p in spec.get("parameters") or []:
        v = p.get("value")
        if isinstance(v, int):
            out[p["id"]] = v
    out.update(override or {})
    return out


def width(expr, params):
    """Evaluate a width such as `6 x W_TD`, `W_TD+2`, `32`; None when a name has no value."""
    if isinstance(expr, int):
        return expr
    s = str(expr).replace(" x ", "*").replace("×", "*")
    names = set(re.findall(r"[A-Za-z_]\w*", s))
    if any(n not in params for n in names):
        return None
    if not re.fullmatch(r"[\w\s+\-*/()]+", s):
        return None
    return int(eval(s, {"__builtins__": {}}, dict(params)))  # noqa: S307 - arithmetic on names only


def sv_width(expr):
    """The SystemVerilog form of a width expression."""
    return str(expr).replace(" x ", "*").replace("×", "*")


def budget_limit(spec, prov, bid):
    """The limit of budget `bid` (DSP, LUT, FF, BRAM, LATENCY): the specification's number, else the provisional
    value the project authority ruled (`modules.<m>.provisional`); None when neither gives one."""
    for b in spec.get("budgets") or []:
        if str(b.get("id", "")).upper() == bid and isinstance(b.get("value"), (int, float)) and not isinstance(b.get("value"), bool):
            return b["value"]
    for k, d in (prov or {}).items():
        if k.upper() == bid and isinstance(d, dict) and isinstance(d.get("value"), (int, float)):
            return d["value"]
    return None


def spec_keys(md, prefix=None):
    """The keys of the ID'd rows of spec.md: {key: row text}."""
    out = {}
    for line in md.splitlines():
        m = re.match(r"^\|\s*([A-Z][A-Z0-9]*-[A-Z]?\d+)\s*\|(.*)$", line)
        if m and (prefix is None or m.group(1).startswith(prefix)):
            out[m.group(1)] = m.group(2)
    return out


def requirements(md):
    """Requirements of spec.md: {key: {'text', 'kind', 'verification'}} from rows `| X-Rn | text | kind | method | basis |`."""
    out = {}
    for line in md.splitlines():
        m = re.match(r"^\|\s*([A-Z][A-Z0-9]*-R\d+)\s*\|(.*)\|\s*$", line)
        if m:
            cells = [c.strip() for c in m.group(2).split("|")]
            out[m.group(1)] = {"text": cells[0] if cells else "", "kind": cells[1] if len(cells) > 1 else "",
                               "verification": cells[2] if len(cells) > 2 else ""}
    return out


AXI4LITE = [("awaddr", "in", "ADDR"), ("awprot", "in", 3), ("awvalid", "in", 1), ("awready", "out", 1),
            ("wdata", "in", "DATA"), ("wstrb", "in", "STRB"), ("wvalid", "in", 1), ("wready", "out", 1),
            ("bresp", "out", 2), ("bvalid", "out", 1), ("bready", "in", 1),
            ("araddr", "in", "ADDR"), ("arprot", "in", 3), ("arvalid", "in", 1), ("arready", "out", 1),
            ("rdata", "out", "DATA"), ("rresp", "out", 2), ("rvalid", "out", 1), ("rready", "in", 1)]


def expected_ports(spec, uarch=None):
    """The module's ports from the specification: interface ports, AXI4-Lite bundles expanded (address width
    from the µarch's `bundles`, else parameter `<PORT>_ADDR_W`), then one input per clock and per reset
    (port name and polarity from the µarch's `resets`), each only where no interface port has that name. Returns ([ (name, dir, width expr) ], errors)."""
    bundles = {b["port"]: b for b in (uarch or {}).get("bundles") or []}
    rports = {r["id"]: r.get("port", r["id"]) for r in (uarch or {}).get("resets") or []}
    ports, errs, seen = [], [], {}

    def add(name, d, w):
        if name in seen:
            if seen[name] != (d, str(w)):
                errs.append(f"port {name}: two definitions {seen[name]} and {(d, str(w))}")
            return
        seen[name] = (d, str(w))
        ports.append((name, d, w))

    for itf in spec.get("interfaces") or []:
        lite = "axi4-lite" in str(itf.get("protocol", "")).lower()
        for p in itf.get("ports") or []:
            if lite and "bundle" in str(p.get("format", "")).lower():
                b = bundles.get(p["name"], {})
                dw = b.get("data_width", p.get("width", 32))
                aw = b.get("addr_width", f"{p['name'].upper()}_ADDR_W")
                sub = p["direction"] == "in"  # a subordinate bundle: the address is an input
                for sig, d, w in AXI4LITE:
                    if not sub:
                        d = "out" if d == "in" else "in"
                    w = {"ADDR": aw, "DATA": dw, "STRB": f"({dw})/8" if not isinstance(dw, int) else dw // 8}.get(w, w)
                    add(f"{p['name']}_{sig}", d, w)
            else:
                add(p["name"], p["direction"], p.get("width", 1))
    for c in spec.get("clocks") or []:
        if c["id"] not in seen:
            add(c["id"], "in", 1)
    for r in spec.get("resets") or []:
        n = rports.get(r["id"], r["id"])
        if n not in seen:
            add(n, "in", 1)
    return ports, errs


def clock_of_interface(itf, clocks):
    """The first clock id of the spec's `clocks` list that appears as a word in the interface's protocol text."""
    text = str(itf.get("protocol", ""))
    return next((c["id"] for c in clocks or [] if re.search(rf"\b{re.escape(c['id'])}\b", text)), None)


def issue_status(project, iss):
    """Status (lower case) of issue `iss` on the project's issues list; None when no row `| ISS-n |` or no Status column."""
    p = project.root / project.cfg["issues"]["file"]
    if not p.is_file():
        return None
    status, row = None, None
    for line in p.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and any(c.lower() == "status" for c in cells):
            status = [c.lower() for c in cells].index("status")
        if cells and cells[0] == iss and status is not None and status < len(cells):
            row = cells[status].lower()
    return row


# ---- results -------------------------------------------------------------------------------------------

def formal_read(pr, names, top):
    """The script lines of the Yosys front end that SymbiYosys runs (`tools.yosys_reader`: `slang`, the default, or
    `verilog`): the same in the D-15 check of PLM 2 and in the formal job of RTL 2."""
    if (pr.cfg.get("tools") or {}).get("yosys_reader", "slang") == "slang":
        return [f"plugin -i slang", f"read_slang {' '.join(names)} --top {top}"]
    return [f"read -formal {' '.join(names)}"]


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def held_entries(project):
    """Entries of `pl/<m>/held.yaml`, the one record of what an open issue holds (`held: [...]`, each with `issue`):
    with `check` and `match`, a failure of that check whose text contains `match` (the issue open; never a check of
    the RTL exit criteria); with `basis`, an open µarch issue whose provisional answer the project authority ruled,
    the basis citing the ruling (`rtl.py` does not stop on it). The former `ruled.yaml` is refused: merged here."""
    if project.wp("ruled.yaml").is_file():
        raise Broken("ruled.yaml: merged into held.yaml (entries `issue`, `basis`); move its entries and remove it")
    hp = project.wp("held.yaml")
    entries = ((load_yaml(hp) or {}).get("held") or []) if hp.is_file() else []
    for e in entries:
        ok = isinstance(e, dict) and ISSUE_RE.match(str(e.get("issue", "")))
        has_check = ok and (e.get("check") or e.get("match"))
        has_basis = ok and str(e.get("basis") or "").strip()
        if not ok or not (has_check or has_basis) or (has_check and not (e.get("check") and e.get("match"))):
            raise Broken(f"held.yaml: an entry needs issue and either check with match, or basis: {e}")
        if has_check:
            if e["check"] in ("rtl-check", "impl", "variants"):
                raise Broken(f"held.yaml: check {e['check']} cannot be held (RTL exit criteria: every check passes)")
            if issue_status(project, e["issue"]) != "open":
                raise Broken(f"held.yaml: {e['issue']} is not open on the issues list")
    return entries


def write_result(project, check, verdict, failures, extra=None):
    """Write checks/<check>.json and print the verdict; return the exit status."""
    held = []
    entries = [e for e in held_entries(project) if e.get("check")]
    if entries:
        if verdict == "fail":
            keep = []
            for f in failures:
                e = next((e for e in entries if e["check"] == check and e["match"] in f), None)
                (held.append(f"{f} [held by {e['issue']}]") if e else keep.append(f))
            failures = keep
            if not failures:
                verdict = "pass"
    data = {"check": check, "module": project.module, "time": now(), "verdict": verdict,
            "failures": failures, "held_by_issue": held}
    data.update(extra or {})
    (project.checks / f"{check}.json").write_text(json.dumps(data, indent=1, default=str) + "\n")
    print(f"{check}: {verdict}" + (f" ({len(failures)} failures)" if failures else "") + (f" ({len(held)} held by issues)" if held else ""))
    for f in failures[:30]:
        print(f"  - {f}")
    return {"pass": PASS, "partial": PASS, "fail": FAIL, "broken": BROKEN, "stopped": STOPPED, "open_issue": OPEN_ISSUE}[verdict]


def log_line(project, activity, verdicts, failures):
    """One line of the check log: time, activity, verdict per check, failure count."""
    p = project.checks / "check-log.md"
    if not p.exists():
        p.write_text("# Check log\n\n| Time | Activity | Verdicts | Failures |\n|---|---|---|---|\n")
    v = ", ".join(f"{k} {val}" for k, val in verdicts.items())
    with p.open("a") as fh:
        fh.write(f"| {now()} | {activity} | {v} | {failures} |\n")


def log_rows(project, activity):
    p = project.checks / "check-log.md"
    if not p.exists():
        return []
    rows = []
    for line in p.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[1] == activity and cells[3].isdigit():
            rows.append(int(cells[3]))
    return rows


def run(cmd, cwd=None, log=None, env=None, dry=False, timeout=None):
    """Run a command (list or shell string). Returns the exit status; None when dry."""
    shown = cmd if isinstance(cmd, str) else " ".join(shlex.quote(c) for c in cmd)
    print(f"$ {shown}" + (f"   (in {cwd})" if cwd else ""))
    if dry:
        return None
    e = dict(os.environ)
    e.setdefault("PYTHONDONTWRITEBYTECODE", "1")  # no __pycache__ in a pinned reference model's path
    e.update(env or {})
    with (open(log, "w") if log else open(os.devnull, "w")) as fh:
        try:
            r = subprocess.run(cmd, cwd=cwd, stdout=fh, stderr=subprocess.STDOUT, env=e,
                               shell=isinstance(cmd, str), timeout=timeout)
        except FileNotFoundError as ex:
            raise Broken(str(ex))
        except subprocess.TimeoutExpired:
            return 124
    return r.returncode


def main_guard(fn):
    """Run a command function; a Broken becomes exit 1 with its reason."""
    try:
        sys.exit(fn())
    except OpenIssue as ex:
        print(f"stopped: {ex}", file=sys.stderr)
        sys.exit(OPEN_ISSUE)
    except Broken as ex:
        print(f"broken tool: {ex}", file=sys.stderr)
        sys.exit(BROKEN)
