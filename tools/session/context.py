#!/usr/bin/env python3
"""The context size of the Claude Code session that runs this script, from its own transcript, against a bound.

Usage: context.py [--bound TOKENS]. Prints `context <n> tokens; bound <b>: continue|end`, and exits 0 to continue, 3 to end.
The transcript is ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl; its last assistant turn gives the context: input,
cache read and cache write tokens. Without a session id or transcript it prints `unknown` and exits 2: the caller then
applies its rule without the size, never as `continue` (AE-01 CA-6)."""
import argparse
import glob
import json
import os
import sys


def context_of(path):
    last = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            m = e.get("message") or {}
            u = m.get("usage") if isinstance(m, dict) else None
            if e.get("type") == "assistant" and u and not e.get("isSidechain"):
                last = u
    if not last:
        return None
    return last.get("input_tokens", 0) + last.get("cache_read_input_tokens", 0) + last.get("cache_creation_input_tokens", 0)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bound", type=int, default=int(os.environ.get("SYR_CONTEXT_BOUND", "250000")))
    a = ap.parse_args(argv)
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    files = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{sid}.jsonl")) if sid else []
    n = context_of(max(files, key=os.path.getmtime)) if files else None
    if n is None:
        print(f"context unknown (no transcript for session {sid!r}); bound {a.bound}")
        return 2
    print(f"context {n} tokens; bound {a.bound}: {'end' if n >= a.bound else 'continue'}")
    return 3 if n >= a.bound else 0


if __name__ == "__main__":
    sys.exit(main())
