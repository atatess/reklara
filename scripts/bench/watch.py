"""Wait for benchmark jobs, and raise the alarm if the Colab runtime goes quiet.

    python scripts/bench/watch.py 010_stage1 [more job names] [--stale 300]

Exits 0 when every named job has finished, 1 if one failed, 2 if the heartbeat is older than
--stale seconds (Drive sync adds about a minute, so keep it above 240).
"""
import json, sys, time
from pathlib import Path

RUN = Path("G:/My Drive/uyum_runs/bench-1205")
args = sys.argv[1:]
stale = int(args.pop(args.index("--stale") + 1)) if "--stale" in args else 300
names = [a for a in args if a != "--stale"]
while True:
    try:
        beat = json.loads((RUN / "heartbeat.json").read_text(encoding="utf-8"))
        age = time.time() - beat["epoch"]
    except (OSError, ValueError):
        beat, age = {}, 0
    state = {n: "failed" if (RUN / f"jobs/{n}.failed").exists() else "done" if (RUN / f"jobs/{n}.done").exists() else "pending" for n in names}
    if age > stale:
        print(f"STALE heartbeat: {age:.0f}s old, last job {beat.get('job')}, states {state}")
        sys.exit(2)
    if "failed" in state.values() or all(s == "done" for s in state.values()):
        print(f"{state} | heartbeat {age:.0f}s old | gpu {beat.get('gpu')}")
        for line in beat.get("tail", [])[-6:]:
            print("   ", line[:200])
        sys.exit(1 if "failed" in state.values() else 0)
    time.sleep(20)
