"""Runs a meeting Mon–Fri at 08:00 New York time, 1.5 h before the open. Docker's stand-in for the old systemd timer.
A missed run isn't caught up. althing.py itself skips holidays and refuses to meet twice a day."""
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


def next_run(now):
    t = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if t <= now:
        t += timedelta(days=1)
    while t.weekday() >= 5:
        t += timedelta(days=1)
    return t  # same-zone arithmetic keeps 08:00 wall time across daylight saving changes


if __name__ == "__main__":
    child, stopping = None, False

    def on_term(*_):  # a deploy stops the container: quit now if idle, else let the meeting finish first
        global stopping
        stopping = True
        if child is None:
            sys.exit(0)

    signal.signal(signal.SIGTERM, on_term)
    while not stopping:
        t = next_run(datetime.now(NY))
        print(f"next meeting {t:%a %Y-%m-%d %H:%M %Z}", flush=True)
        time.sleep(max(0, t.timestamp() - time.time()))  # timestamps, not wall-clock difference: DST-safe
        child = subprocess.Popen([sys.executable, str(Path(__file__).with_name("althing.py"))])
        child.wait()
        child = None
