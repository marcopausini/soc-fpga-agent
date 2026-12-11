#!/usr/bin/env python3
"""The context size of a Claude Code session or subagent, from its own transcript, against a bound.

Usage: context.py [--bound TOKENS] [--agent TOKEN | --transcript PATH] [--projects DIR].
Prints `context <n> tokens; bound <b>: continue|end`, and exits 0 to continue, 3 to end.

- Without --agent: the session's transcript, <projects>/*/<CLAUDE_CODE_SESSION_ID>.jsonl; its last assistant turn that is
  not a subagent's gives the context: input, cache read and cache write tokens.
- With --agent TOKEN: the transcript of the subagent that runs this script. A subagent inherits its parent's
  CLAUDE_CODE_SESSION_ID and has no id of its own in its environment, so it is found by a token its launch prompt holds:
  the one file <projects>/*/<session>/subagents/agent-*.jsonl whose first user prompt contains TOKEN. Its last assistant
  turn gives the context (every entry of a subagent's transcript is a sidechain).
- With --transcript PATH: that file, read as a subagent's when it lies under `subagents/`.

Without a session id, with no transcript, or with several subagent transcripts holding the token, it prints `unknown` and
exits 2: the caller then applies its rule without the size, never as `continue`; with --agent it never falls back to the
session's transcript, which is another context (AE-01 CA-6; WI-010: the bound applies to the writer subagent)."""
import argparse
import glob
import json
import os
import sys


def _content_text(m):
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return ""


def first_prompt(path):
    """The text of the first user entry of a transcript (a subagent's launch prompt)."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if e.get("type") == "user":
                    return _content_text(e.get("message") or {})
    except OSError:
        return None
    return None


def context_of(path, sidechain=False):
    """Input, cache read and cache write tokens of the last assistant turn; `sidechain` reads a subagent's transcript, whose
    entries are all sidechain entries; a session's transcript skips them."""
    last = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            m = e.get("message") or {}
            u = m.get("usage") if isinstance(m, dict) else None
            if e.get("type") == "assistant" and u and (sidechain or not e.get("isSidechain")):
                last = u
    if not last:
        return None
    return last.get("input_tokens", 0) + last.get("cache_read_input_tokens", 0) + last.get("cache_creation_input_tokens", 0)


def agent_transcripts(projects, sid, token):
    """The subagent transcripts of session `sid` whose first user prompt holds `token`."""
    files = glob.glob(os.path.join(projects, "*", sid, "subagents", "agent-*.jsonl"))
    return sorted(p for p in files if token in (first_prompt(p) or ""))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bound", type=int, default=int(os.environ.get("SYR_CONTEXT_BOUND", "250000")))
    ap.add_argument("--agent", help="a token the subagent's launch prompt holds (the skill gives each writer its own)")
    ap.add_argument("--transcript", help="read this transcript")
    ap.add_argument("--projects", default=os.path.expanduser("~/.claude/projects"))
    a = ap.parse_args(argv)
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if a.transcript:
        path, side, what = a.transcript, "/subagents/" in a.transcript.replace(os.sep, "/"), a.transcript
    elif a.agent:
        if not sid:
            print(f"context unknown (no session id; agent {a.agent!r}); bound {a.bound}")
            return 2
        found = agent_transcripts(a.projects, sid, a.agent)
        if len(found) != 1:
            print(f"context unknown ({len(found)} subagent transcripts of session {sid!r} hold {a.agent!r}); bound {a.bound}")
            return 2
        path, side, what = found[0], True, f"agent {a.agent}"
    else:
        files = glob.glob(os.path.join(a.projects, "*", f"{sid}.jsonl")) if sid else []
        path = max(files, key=os.path.getmtime) if files else None
        side, what = False, f"session {sid}"
    n = context_of(path, side) if path and os.path.isfile(path) else None
    if n is None:
        print(f"context unknown (no transcript with a turn for {what!r}); bound {a.bound}")
        return 2
    print(f"context {n} tokens; bound {a.bound}: {'end' if n >= a.bound else 'continue'}")
    return 3 if n >= a.bound else 0


if __name__ == "__main__":
    sys.exit(main())
