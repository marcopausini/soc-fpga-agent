"""The lock of the running driver process (SYRA.R214): `<calls>/lock`, held from the start of a command to its exit.

A command exits 1 before any call or write where the lock file names another running driver process; a lock file
whose process no longer runs is taken over and named in the summary (`Lock.taken_over`). The lock file is JSON:
process id, host, project, command, start time. A process is taken as running when the lock names this host and
a process of that id exists; a lock of another host is taken as running (it cannot be checked from here).
"""
import datetime
import json
import os
import socket
from pathlib import Path

from syr.common import Refused

NAME = "lock"


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (TypeError, ValueError, OverflowError):
        return False
    return True


class Lock:
    def __init__(self, calls_dir, project, command):
        self.path = Path(calls_dir) / NAME
        self.project = str(project)
        self.command = command
        self.taken_over = None  # the stale lock's record, for the summary
        self.held = False

    def acquire(self):
        me = {"pid": os.getpid(), "host": socket.gethostname(), "project": self.project, "command": self.command,
              "started": datetime.datetime.now().isoformat(timespec="seconds")}
        if self.path.is_file():
            try:
                other = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                other = {}
            if other.get("pid") != me["pid"] or other.get("host") != me["host"]:
                running = other.get("host") != me["host"] or alive(other.get("pid"))
                if running and other:
                    raise Refused(f"another driver process runs: {self.path} names process {other.get('pid')} on "
                                  f"{other.get('host')} ({other.get('command')}, project {other.get('project')}, since "
                                  f"{other.get('started')}) (SYRA.R214); nothing written",
                                  [f"lock {self.path}", json.dumps(other)])
                self.taken_over = other or {"record": "unreadable lock file"}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(me) + "\n", encoding="utf-8")
        self.held = True
        return self

    def release(self):
        if not self.held:
            return
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if d.get("pid") == os.getpid():
                self.path.unlink()
        except (OSError, ValueError):
            pass
        self.held = False

    def summary_line(self):
        """The line of the summary that names a lock taken over (SYRA.R214), or None."""
        if not self.taken_over:
            return None
        o = self.taken_over
        return (f"Lock taken over: {self.path} named process {o.get('pid')} on {o.get('host')} ({o.get('command')}, "
                f"since {o.get('started')}), which no longer runs")

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()
        return False
