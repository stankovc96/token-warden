#!/usr/bin/env python3
"""The nightly job: runs each step that is switched on in config.json. 0 tokens unless lesson_proposals is on.
Started by the scheduler, or by catchup.py at session start when a run was missed. A lock file stops two
runs at once; last_nightly records when it last finished.

  nightly.py            run now (the scheduler calls this)
  nightly.py --dry-run  show which steps would run
"""
import datetime, os, pathlib, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from config import get  # noqa: E402
from ledger import HOME  # noqa: E402

LOG = HOME / "retro.log"
LOCK = HOME / "nightly.lock"
LAST_RUN = HOME / "last_nightly"
LOCK_STALE_S = 15 * 60  # a crashed run's lock is ignored after this


def take_lock():
    HOME.mkdir(parents=True, exist_ok=True)
    try:
        if time.time() - LOCK.stat().st_mtime > LOCK_STALE_S:
            LOCK.unlink()
    except FileNotFoundError:
        pass
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode()); os.close(fd)
        return True
    except FileExistsError:
        return False


def steps():
    s = []
    if get("nightly_learning"):
        s.append(["retro.py"] + (["--propose"] if get("lesson_proposals") else []))
    s.append(["models.py", "check"] + (["--fetch"] if get("price_check_fetch") else []))
    if get("catalog_refresh") and datetime.date.today().weekday() == 6:  # Sundays
        s.append(["recommend.py", "--refresh"])
    if get("html_report"):
        s.append(["report.py", "--detailed"])
    if get("markdown_report") and get("obsidian_dir"):
        s.append(["report.py", "--md", get("obsidian_dir")])
    return s


def main():
    plan = steps()
    if "--dry-run" in sys.argv:
        for st in plan:
            print("would run: " + " ".join(st))
        return
    if not take_lock():
        print("another nightly run is in progress"); return
    try:
        run(plan)
        LAST_RUN.write_text(str(time.time()))
    finally:
        try:
            LOCK.unlink()
        except FileNotFoundError:
            pass


def run(plan):
    with LOG.open("a", encoding="utf-8") as log:
        log.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} nightly\n")
        for st in plan:
            p = subprocess.run([sys.executable, str(HERE / st[0]), *st[1:]], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", cwd=HERE)
            log.write(f"$ {' '.join(st)}\n{p.stdout}{p.stderr}")
            if p.returncode:
                log.write(f"(exit {p.returncode})\n")


if __name__ == "__main__":
    main()
