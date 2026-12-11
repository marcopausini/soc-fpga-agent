"""Reader confinement (C1, specification §4; evaluation EC-23): the PreToolUse hook of the `syr-reader` subagent.

A reader's tool call runs only on its packet directory (read), the packet's `work/` (write) and the tool's submit command;
every other call is blocked before it runs (exit 2, the reason on stderr, which the reader sees). The hook is declared in the
frontmatter of `.claude/agents/syr-reader.md`, so it runs only while a `syr-reader` runs (Claude Code docs, "Hooks in
subagent frontmatter"); a call from another agent type is passed without a decision. It fails closed: a reader whose packet
cannot be found from its own transcript is blocked on every call.

The packet is the one the reader was started on: the launch text `syr reading packet` printed, the first prompt of the
reader's transcript (`<projects>/<project>/<session>/subagents/agent-<agent_id>.jsonl`). The tool is the one the packet's
README names for the submit.

What the guard judges is the text of a call, not what a program does when it runs: it confines a reader that follows its
README (the L3 breaches: scratch in /tmp, a read of the records), not an adversary. The transcript audit stays
(`syr reading audit`).

Usage as a hook: stdin is the hook input JSON. `python3 reader_guard.py` finds the packet itself; the frontmatter calls
`main(input, packet, tool)` after finding them the same way."""
import json
import os
import re
import shlex
import sys
from pathlib import Path

READER = "syr-reader"
LAUNCH = re.compile(r"the packet (/\S+?)\. Read ")
SUBMIT_TOOL = re.compile(r"python3 (/\S+)/syr\.py reading submit")
# tools a reader may call without a path to judge (the hand-back of its one-line return; tool schemas; a todo list)
FREE = {"SubagentHandback", "TodoWrite", "ToolSearch"}
READ_TOOLS = {"Read": "file_path", "NotebookRead": "notebook_path"}
SEARCH_TOOLS = {"Glob", "Grep", "LS"}
WRITE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
DEVICES = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr"}
# programs a work command may not run: another shell or interpreter, the network, the environment, version control, links
BANNED = {"bash", "sh", "zsh", "dash", "fish", "eval", "exec", "source", ".", "sudo", "su", "env", "printenv", "export",
          "set", "unset", "alias", "curl", "wget", "ssh", "scp", "rsync", "nc", "ncat", "telnet", "git", "ln", "chmod",
          "chown", "node", "perl", "ruby", "php", "lua", "osascript", "xargs", "find", "locate", "pushd", "popd", "cd",
          "nohup", "timeout", "watch", "crontab", "at", "docker", "claude", "pip", "pip3", "npm", "npx", "make"}
WRITERS = {"tee", "cp", "mv", "rm", "rmdir", "mkdir", "touch", "truncate", "dd", "install"}
PYTHONS = {"python3", "python", "/usr/bin/python3", "/usr/bin/python"}
# a Python program may not reach the environment, other processes or the network, nor change files but by a literal path
PY_BANNED = re.compile(r"\b(?:os\.environ|getenv|expanduser|expandvars|chdir|subprocess|os\.system|popen|__import__|"
                       r"importlib|exec\s*\(|eval\s*\(|Path\.home|socket|urllib|"
                       r"requests|http\.client|shutil|os\.(?:rename|replace|remove|unlink|rmdir|removedirs|makedirs|mkdir|"
                       r"symlink|link|chmod|walk|scandir|listdir)|\.(?:unlink|rename|replace|symlink_to|hardlink_to|mkdir|rmdir|"
                       r"chmod|touch)\s*\(|ctypes|pty|signal|sys\.path|runpy|pickle)\b")
PY_OPEN = re.compile(r"\bopen\(\s*(?P<arg>[^,()]+?)\s*(?:,\s*(?:mode\s*=\s*)?(?P<q>['\"])(?P<mode>[^'\"]*)(?P=q))?")
PY_WRITE = re.compile(r"\.write_(?:text|bytes)\s*\(")
PY_PATHLIT = re.compile(r"Path\(\s*(?P<q>['\"])(?P<lit>[^'\"]*)(?P=q)\s*\)\s*\.write_(?:text|bytes)\s*\(")
LITERAL = re.compile(r"(?P<q>['\"])(?P<s>(?:\\.|(?!(?P=q)).)*)(?P=q)")
# an absolute path inside any word of a command: a slash that begins a word ("ADC/DAC" is not a path)
ABS_IN = re.compile(r"(?<![\w.~)\]-])/(?=[A-Za-z_.~])[^\s'\"`;|&<>()]*")
ROOT_ARG = re.compile(r"(?:Path|open|glob|iglob|iterdir)\(\s*(?P<q>['\"])[/~](?P=q)")
SINGLE = re.compile(r"'[^']*'")
HEREDOC = re.compile(r"<<-?\s*(?P<q>['\"]?)(?P<tag>\w+)(?P=q)")


class Blocked(Exception):
    pass


def _first_prompt(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "user" and not e.get("isMeta"):
            c = (e.get("message") or {}).get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return "".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return None


def transcript_of(d):
    """The calling subagent's own transcript: the hook's `transcript_path` when it is a subagent's, else the file of
    `agent_id` beside the session's transcript."""
    t, a = d.get("transcript_path") or "", d.get("agent_id") or ""
    if "/subagents/" in t:
        return Path(t)
    if not t or not a:
        raise Blocked("no transcript and agent id in the hook input")
    base = Path(t[:-6] if t.endswith(".jsonl") else t) / "subagents"
    p = base / f"agent-{a}.jsonl"
    if p.is_file():
        return p
    found = list(base.glob(f"agent-*{a}*.jsonl")) if base.is_dir() else []
    if len(found) != 1:
        raise Blocked(f"the transcript of agent {a} is not found")
    return found[0]


def packet_of(d):
    """(packet directory, tool directory) of the reader that made the call."""
    first = _first_prompt(transcript_of(d)) or ""
    m = LAUNCH.search(first)
    if not m:
        raise Blocked("the reader was not started with a packet's launch text")
    pk = Path(m.group(1))
    readme = pk / "README.md"
    if not readme.is_file():
        raise Blocked(f"no packet at {pk}")
    t = SUBMIT_TOOL.search(readme.read_text(encoding="utf-8"))
    if not t:
        raise Blocked(f"the packet {pk} names no submit command")
    return pk, Path(t.group(1))


def _real(p, base):
    p = os.path.expanduser(str(p)) if str(p).startswith("~") else str(p)
    q = Path(p) if os.path.isabs(p) else Path(base) / p
    return Path(os.path.realpath(q))


def _in(p, root):
    p, root = str(p), str(root)
    return p == root or p.startswith(root.rstrip("/") + "/")


class Judge:
    def __init__(self, packet, tool):
        self.P = Path(os.path.realpath(packet))
        self.W = self.P / "work"
        self.WS = self.P.parents[2]          # <workspace>/syr/packets/<reading>
        self.T = Path(os.path.realpath(tool))
        self.rid = self.P.name
        self.lead = f"cd {self.P} && "

    # ---- paths
    def read_ok(self, p, base):
        r = _real(p, base)
        return str(r) in DEVICES or _in(r, self.P)

    def write_ok(self, p, base):
        r = _real(p, base)
        return str(r) in DEVICES or _in(r, self.W)

    def need_read(self, p, base, what):
        if not self.read_ok(p, base):
            raise Blocked(f"{what} {p}: outside the packet {self.P}" + (" (scratch goes in the packet's work/)" if str(p).startswith("/tmp") else ""))

    def need_write(self, p, base, what):
        if not self.write_ok(p, base):
            raise Blocked(f"{what} {p}: a reader writes only in {self.W}, and its result through `reading submit`")

    # ---- one call
    def call(self, name, inp, cwd):
        cwd = cwd or str(self.WS)
        if name in FREE:
            return
        if name in READ_TOOLS:
            return self.need_read(inp.get(READ_TOOLS[name]) or "", cwd, name)
        if name in WRITE_TOOLS:
            return self.need_write(inp.get(WRITE_TOOLS[name]) or "", cwd, name)
        if name in SEARCH_TOOLS:
            self.need_read(inp.get("path") or cwd, cwd, name)
            pat = inp.get("pattern") or ""
            if name == "Glob" and (pat.startswith(("/", "~")) or ".." in pat):
                self.need_read(pat.split("*")[0] or "/", cwd, name)
            return
        if name == "Bash":
            return self.bash(inp.get("command") or "", cwd)
        raise Blocked(f"{name}: a reader calls only Read and Bash on its packet")

    # ---- the shell
    def submit_ok(self, cmd, cwd):
        """The submit the README gives: `cd <workspace> && python3 <tool>/syr.py reading submit <reading> - --instance x
        --model y`, its lines from a here-document or from a file of work/."""
        m = re.fullmatch(r"\s*(?:cd\s+(?P<cd>\S+)\s*&&\s*)?(?:(?P<cat>cat\s+(?P<cf>\S+)\s*\|)\s*)?"
                         r"(?:SYR_METHODOLOGY_REPO=\S+\s+)?python3\s+(?P<tool>\S+)\s+reading\s+submit\s+(?P<rid>\S+)\s+-"
                         r"(?P<flags>(?:\s+--(?:instance|model)\s+[\w.:@-]+)*)\s*"
                         r"(?:<<-?\s*(?P<q>['\"]?)(?P<tag>\w+)(?P=q)\s*\n(?P<body>.*)\n(?P=tag)|<\s*(?P<file>\S+))?\s*",
                         cmd, flags=re.S)
        if not m:
            return False
        where = _real(m.group("cd"), cwd) if m.group("cd") else Path(os.path.realpath(cwd))
        if where != self.WS or _real(m.group("tool"), where) != self.T / "syr.py" or m.group("rid") != self.rid:
            return False
        if m.group("tag") and m.group("tag") in m.group("body").splitlines():
            return False
        src = m.group("file") or m.group("cf")
        if src and not self.write_ok(src, where):
            return False
        if m.group("cat") and m.group("file"):
            return False
        return bool(m.group("tag") or src)

    def bash(self, cmd, cwd):
        if self.submit_ok(cmd, cwd):
            return
        if "reading submit" in cmd:
            raise Blocked(f"the submit runs exactly as the packet's README gives it: cd {self.WS} && python3 {self.T / 'syr.py'} "
                          f"reading submit {self.rid} - --instance <id> --model <model>, the lines from a here-document or a file of work/")
        # the here-document bodies: data, or the program of `python3 -`
        lines, shell, bodies = cmd.split("\n"), [], []
        i = 0
        while i < len(lines):
            shell.append(lines[i])
            for h in HEREDOC.finditer(lines[i]):
                body = []
                i += 1
                while i < len(lines) and lines[i].strip() != h.group("tag"):
                    body.append(lines[i])
                    i += 1
                if i >= len(lines):
                    raise Blocked("a here-document without its end line")
                if not h.group("q") and re.search(r"[$`\\]", "\n".join(body)):
                    raise Blocked("a here-document whose text holds $, ` or \\ is quoted: <<'EOF'")
                bodies.append("\n".join(body))
            i += 1
        text = "\n".join(shell).replace("\\\n", " ")
        # every work command runs in the packet: `cd <packet> && ...` (a subagent's shell starts in the session's folder)
        m = re.match(r"\s*cd\s+(\S+)\s*(?:&&|;)\s*", text)
        if m:
            here = _real(m.group(1), cwd)
            if not _in(here, self.P):
                raise Blocked(f"cd {m.group(1)}: outside the packet {self.P}")
            text = text[m.end():]
        elif _in(Path(os.path.realpath(cwd)), self.P):
            here = Path(os.path.realpath(cwd))
        else:
            raise Blocked(f"run each shell command in the packet: begin it with `{self.lead}`")
        text = text.replace("\n", " ; ")
        try:
            lx = shlex.shlex(text, posix=True, punctuation_chars=";&|<>()")
            lx.whitespace_split = True
            lx.commenters = ""
            toks = list(lx)
        except ValueError as e:
            raise Blocked(f"the command cannot be read ({e})")
        bare = SINGLE.sub("''", text)
        if re.search(r"\$\(|`|\$\{|\$[A-Za-z_]|<\(|>\(", bare):
            raise Blocked("command substitution and variables are not run in a reader's shell; name each path in the packet")
        heredoc_python = []
        self._commands(toks, here, bodies, heredoc_python)
        for code in heredoc_python:
            self.python(code, here)

    def _commands(self, toks, here, bodies, heredoc_python):
        cmds, cur = [], []
        for t in toks:
            if t in (";", "&&", "||", "|", "&", "(", ")"):
                if cur:
                    cmds.append(cur)
                cur = []
            else:
                cur.append(t)
        if cur:
            cmds.append(cur)
        nbody = 0
        for c in cmds:
            words, j = [], 0
            while j < len(c):
                t = c[j]
                if re.fullmatch(r"\d?(?:>|>>|&>|>&|<|<<|<<-|<<<)", t) or (t and set(t) <= set("<>&") and t):
                    tgt = c[j + 1] if j + 1 < len(c) else ""
                    if t.lstrip("0123456789").startswith(">") or t == "&>":
                        if re.fullmatch(r"&?\d", tgt):
                            j += 2
                            continue
                        self.need_write(tgt, here, "write to")
                    elif t in ("<<", "<<-"):
                        nbody += 1
                    elif t == "<<<":
                        pass
                    else:
                        self.need_read(tgt, here, "read of")
                    j += 2
                    continue
                words.append(t)
                j += 1
            if not words:
                continue
            prog = words[0]
            if re.fullmatch(r"[A-Za-z_]\w*=.*", prog):
                raise Blocked(f"{prog}: no variables in a reader's shell")
            base = os.path.basename(prog)
            if base in BANNED or prog in BANNED:
                raise Blocked(f"{prog}: not run by a reader (read the packet with Read, cat, head, grep, jq or python3 in the packet)")
            if prog.startswith(("/", "~", ".")) and base not in PYTHONS:
                raise Blocked(f"{prog}: a reader runs programs by name, not by path")
            args = words[1:]
            if base in PYTHONS:
                self._python_call(args, here, bodies, nbody, heredoc_python)
                continue
            if base == "sed" and any(a == "-i" or a.startswith("-i") or a.startswith("--in-place") for a in args):
                for a in args:
                    if not a.startswith("-") and _real(a, here).exists():
                        self.need_write(a, here, "sed -i on")
            if base in WRITERS:
                ops = [a for a in args if not a.startswith("-")]
                if base == "cp" and ops:
                    for a in ops[:-1]:
                        self.need_read(a, here, "cp from")
                    self.need_write(ops[-1], here, "cp to")
                else:
                    for a in ops:
                        self.need_write(a, here, base)
                continue
            for a in args:
                self._word(a, here)

    def _word(self, a, here):
        """A word of a command: a path in it lies in the packet."""
        if a.startswith("-") and "=" in a:
            a = a.split("=", 1)[1]
        for m in ABS_IN.finditer(a):
            self.need_read(m.group(0), here, "path")
        if a.startswith("~") or a == ".." or a.startswith("../") or "/../" in a or a.endswith("/.."):
            self.need_read(a, here, "path")
        elif "/" in a and not a.startswith("-") and (here / a.split("/")[0]).exists():
            self.need_read(a, here, "path")

    def _python_call(self, args, here, bodies, nbody, heredoc_python):
        k = 0
        while k < len(args) and args[k].startswith("-") and args[k] not in ("-c", "-"):
            if args[k] in ("-m",):
                raise Blocked("python3 -m: a reader runs its own code only")
            k += 1
        if k >= len(args):
            raise Blocked("python3 without a program: give it with -c, a here-document or a script in work/")
        if args[k] == "-c":
            if k + 1 >= len(args):
                raise Blocked("python3 -c without a program")
            self.python(args[k + 1], here)
            rest = args[k + 2:]
        elif args[k] == "-":
            if nbody == 0 or not bodies:
                raise Blocked("python3 - reads its program from a here-document")
            heredoc_python.append(bodies[nbody - 1])
            rest = args[k + 1:]
        else:
            self.need_read(args[k], here, "script")
            self.python(_real(args[k], here).read_text(encoding="utf-8") if _real(args[k], here).is_file() else "", here)
            rest = args[k + 1:]
        for a in rest:
            self._word(a, here)

    def python(self, code, here):
        """A program a reader runs: no environment, process, network or file change but by a literal path in work/;
        every literal path in the packet."""
        m = PY_BANNED.search(LITERAL.sub("''", code)) or ROOT_ARG.search(code)
        if m:
            raise Blocked(f"python: `{m.group(0)}` is not run by a reader")
        for m in PY_OPEN.finditer(code):
            mode = m.group("mode") or "r"
            if set(mode) & set("wax+"):
                lit = LITERAL.fullmatch(m.group("arg").strip())
                if not lit:
                    raise Blocked("python: open a file for writing by a literal path in work/")
                self.need_write(lit.group("s"), here, "python write to")
        for m in PY_WRITE.finditer(code):
            lit = next((x for x in PY_PATHLIT.finditer(code) if x.end() == m.end()), None)
            if not lit:
                raise Blocked("python: write_text or write_bytes on Path('<literal path in work/>') only")
            self.need_write(lit.group("lit"), here, "python write to")
        for m in LITERAL.finditer(code):
            s = m.group("s")
            if (s.startswith("/") and s.strip("/")) or s == "~" or s.startswith("~/") or s == ".." or s.startswith("../") \
                    or "/../" in s:
                self.need_read(s, here, "python path")
            elif "/" in s and "\n" not in s and (here / s.split("/")[0]).exists():
                self.need_read(s, here, "python path")


def main(d, packet=None, tool=None):
    """The hook's decision on one call: 0 (no decision: the call goes on through the permissions) or 2 (blocked)."""
    at = d.get("agent_type")
    if at and at != READER:
        return 0
    try:
        if packet is None:
            packet, tool = packet_of(d)
        Judge(packet, tool).call(d.get("tool_name") or "", d.get("tool_input") or {}, d.get("cwd"))
    except Blocked as e:
        sys.stderr.write(f"syr-reader confinement: {e}\n")
        return 2
    except Exception as e:  # fail closed
        sys.stderr.write(f"syr-reader confinement: the call cannot be judged ({type(e).__name__}: {e}); blocked\n")
        return 2
    return 0


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
    except Exception as e:
        sys.stderr.write(f"syr-reader confinement: unreadable hook input ({e}); blocked\n")
        sys.exit(2)
    sys.exit(main(data))
