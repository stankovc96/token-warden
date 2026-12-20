#!/usr/bin/env python3
"""SessionStart hook: if the nightly job has not run for 20 hours (PC off at night, scheduler missing),
start it in the background and return at once. Prints nothing, so it adds 0 tokens to the session.

  catchup.py           what the hook runs
  catchup.py --check   say what it would do (fresh / running / would run / off), start nothing
"""
import os, pathlib, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MAX_AGE_H = 20


def decide():
    from config import get
    from nightly import LAST_RUN, LOCK, LOCK_STALE_S
    if not get("nightly_on_session_start"):
        return "off"
    now = time.time()
    try:
        if now - LOCK.stat().st_mtime < LOCK_STALE_S:
            return "running"
    except FileNotFoundError:
        pass
    try:
        last = float(LAST_RUN.read_text().strip())
    except Exception:
        last = 0
    return "fresh" if now - last < MAX_AGE_H * 3600 else "would run"


def spawn():
    exe = pathlib.Path(sys.executable)
    if os.name == "nt":
        quiet = exe.with_name("pythonw.exe")  # no console window
        exe = quiet if quiet.exists() else exe
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
        kw = dict(creationflags=flags)
    else:
        kw = dict(start_new_session=True)
    subprocess.Popen([str(exe), str(HERE / "nightly.py")], cwd=HERE, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kw)


def main():
    try:
        sys.stdin.read()  # hook payload; not needed
    except Exception:
        pass
    try:
        what = decide()
        if "--check" in sys.argv:
            print(what)
        elif what == "would run":
            spawn()
    except Exception:
        pass  # a hook must never break the session
    sys.exit(0)


if __name__ == "__main__":
    main()
