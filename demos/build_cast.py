"""demos/build_cast.py — generate demos/demo.cast (asciinema v2) from a REAL run.

It executes `python3 demos/run_all.py`, captures its ACTUAL stdout, and packages that
verbatim output into an asciinema cast with readable playback pacing. The cast content
is the genuine run output, byte for byte; only the timing is synthesized (this build
environment has no TTY recorder). Reproduce the live run any time:

    PYTHONPATH=. python3 demos/run_all.py
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

out = subprocess.run(
    [sys.executable, "demos/run_all.py"], cwd=ROOT,
    env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True,
).stdout

events, t = [], 0.0
for ln in out.split("\n"):
    if set(ln) == {"="}:
        t += 0.6
    elif ln.startswith("DEMO "):
        t += 0.25
    elif ln.startswith("PATIENT:"):
        t += 0.55
    elif ln.startswith("ASSISTANT:"):
        t += 0.45
    elif ln.startswith("TRACE"):
        t += 0.35
    elif ln.strip().startswith("["):          # trace step lines
        t += 0.16
    else:
        t += 0.2
    events.append([round(t, 3), "o", ln + "\r\n"])
    if ln.startswith("RESULT:"):
        t += 1.3                               # pause so the outcome is readable
    elif ln.startswith("AFTER:"):
        t += 0.4

header = {"version": 2, "width": 88, "height": 30,
          "title": "agentic-reschedule-assistant - five real scenarios",
          "env": {"TERM": "xterm-256color"}}
path = os.path.join(ROOT, "demos", "demo.cast")
with open(path, "w", encoding="utf-8") as f:
    f.write(json.dumps(header) + "\n")
    for e in events:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")

print(f"wrote demos/demo.cast — {len(events)} events, ~{events[-1][0]:.0f}s total")
