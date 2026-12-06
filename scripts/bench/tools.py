"""Laptop side of the Colab benchmark session.

    python scripts/bench/tools.py init                 # run folder, runner and launcher notebook
    python scripts/bench/tools.py bundle               # zip code and data into the run folder
    python scripts/bench/tools.py submit jobs/x.py     # queue a job (replaces {{BUNDLE}} markers)
    python scripts/bench/tools.py submit jobs/x.py --as y --set 'S3_PARTS=["think"]'   # same job, other name and settings
    python scripts/bench/tools.py status               # heartbeat age and job states

Add --queue NAME to submit or status for a second runtime started with BENCH_QUEUE=NAME.

The run folder lives on Drive (Drive for Desktop path below), which the Colab runtime mounts.
"""
import hashlib, json, sys, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
RUN = Path("G:/My Drive/uyum_runs/bench-1205")
BUNDLE_FILES = ["uyum/*.py", "data/dataset/train.jsonl", "data/dataset/calib.jsonl", "data/dataset/test.jsonl",
                "data/cases.jsonl", "data/regulation/articles.json"]
BOOT = ("from google.colab import drive; drive.mount('/content/drive'); "
        "exec(open('/content/drive/MyDrive/uyum_runs/bench-1205/runner.py').read())")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def init():
    (RUN / "jobs").mkdir(parents=True, exist_ok=True)
    (RUN / "out").mkdir(exist_ok=True)
    (RUN / "runner.py").write_bytes((HERE / "runner.py").read_bytes())
    notebook = {"nbformat": 4, "nbformat_minor": 0,
                "metadata": {"accelerator": "GPU", "colab": {"gpuType": "G4", "machine_shape": "hm", "provenance": []},
                             "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                             "language_info": {"name": "python"}},
                "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                           "source": [BOOT]}]}
    (HERE / "bench-1205.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    print("run folder", RUN, "| runner", sha(RUN / "runner.py")[:12])


def bundle():
    """Deterministic zip, named by content hash so a stale Drive copy cannot be picked up."""
    files = []
    for pattern in BUNDLE_FILES:
        files += sorted(ROOT.glob(pattern))
    files += sorted((HERE / "lib").glob("*.py")) + sorted(f for f in (HERE / "data").rglob("*") if f.is_file())
    tmp = RUN / "bundle.tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            inside = HERE if HERE in f.parents else ROOT
            arc = f.relative_to(inside).as_posix()
            arc = arc.removeprefix("lib/") if inside == HERE and arc.startswith("lib/") else arc
            arc = "bench_data/" + arc.removeprefix("data/") if inside == HERE and arc.startswith("data/") else arc
            info = zipfile.ZipInfo(arc, (2026, 12, 5, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())
    digest = sha(tmp)
    name = f"bundle-{digest[:12]}.zip"
    if (RUN / name).exists():
        tmp.unlink()
    else:
        tmp.rename(RUN / name)
    (HERE / "bundle.json").write_text(json.dumps({"name": name, "sha256": digest}), encoding="utf-8")
    print(name, digest, f"{(RUN / name).stat().st_size / 2**20:.1f} MB", len(files), "files")


RESET = 'for _k in [k for k in list(NS) if k[:3] in ("S2_", "S3_", "S4_")]: NS.pop(_k)      # settings left by earlier jobs\n'


def submit(path, queue="", name=None, settings=None):
    """Queue a job. `settings` go into the shared namespace, where the job reads them with NS.get."""
    path = Path(path)
    text = RESET + (f"NS.update({settings!r})\n" if settings else "") + path.read_text(encoding="utf-8")
    if "{{BUNDLE" in text:
        b = json.loads((HERE / "bundle.json").read_text())
        text = text.replace("{{BUNDLE}}", b["name"]).replace("{{BUNDLE_SHA}}", b["sha256"])
    data = text.encode("utf-8")
    jobs = RUN / ("jobs" + (f"-{queue}" if queue else ""))
    jobs.mkdir(exist_ok=True)
    target = jobs / f"{name or path.stem}.py"
    for suffix in (".done", ".failed", ".log", ".ready"):
        if target.with_suffix(suffix).exists():
            raise SystemExit(f"{target.stem} was already submitted; pick a new name")
    target.write_bytes(data)
    target.with_suffix(".ready").write_text(hashlib.sha256(data).hexdigest())
    print("queued", target.stem, settings or "")


def status(queue=""):
    suffix = f"-{queue}" if queue else ""
    beat = RUN / f"heartbeat{suffix}.json"
    if beat.exists():
        b = json.loads(beat.read_text(encoding="utf-8"))
        print(f"heartbeat {time.time() - b['epoch']:.0f}s old | up {b['uptime_min']} min | job {b['job']} "
              f"({b['job_min']} min) | gpu {b['gpu']} | disk free {b['disk_free_gb']} GB | {b['note']}")
        for line in b["tail"]:
            print("   ", line)
    else:
        print("no heartbeat yet")
    for ready in sorted((RUN / f"jobs{suffix}").glob("*.ready")):
        state = next((s for s in ("done", "failed") if ready.with_suffix("." + s).exists()), "queued/running")
        print(f"  {ready.stem}: {state}")


if __name__ == "__main__":
    command, args = sys.argv[1], sys.argv[2:]
    queue = args.pop(args.index("--queue") + 1) if "--queue" in args else ""
    name = args.pop(args.index("--as") + 1) if "--as" in args else None
    settings = {}
    while "--set" in args:
        key, value = args.pop(args.index("--set") + 1).split("=", 1)
        settings[key] = json.loads(value)
        args.remove("--set")
    args = [a for a in args if a not in ("--queue", "--as")]
    if command == "init":
        init()
    elif command == "bundle":
        bundle()
    elif command == "status":
        status(queue)
    else:
        submit(args[0], queue, name, settings)
