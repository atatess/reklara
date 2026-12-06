"""Job runner for the Colab benchmark session. Run it inside the Colab kernel:

    from google.colab import drive; drive.mount('/content/drive')
    exec(open('/content/drive/MyDrive/uyum_runs/bench-1205/runner.py').read())

Set os.environ['BENCH_QUEUE'] first to give a second runtime its own jobs-<queue>/ folder.

It polls jobs/ for <name>.py with a <name>.ready marker (the script's SHA-256) and runs each
job once, in one shared namespace, so a loaded model stays in memory between jobs. Each job
gets <name>.log and then <name>.done or <name>.failed. heartbeat.json is rewritten every
30 seconds. A file named STOP in jobs/ ends the loop.

Drive for Desktop mirrors the run folder, so jobs are dropped in and results read from a
laptop without touching the notebook.
"""
import collections, contextlib, hashlib, json, os, shutil, subprocess, sys, threading, time, traceback, zipfile
from pathlib import Path

RUN = Path(os.environ.get("BENCH_RUN", "/content/drive/MyDrive/uyum_runs/bench-1205"))
QUEUE = os.environ.get("BENCH_QUEUE", "")           # a second runtime gets its own queue, e.g. "h100"
SUFFIX = f"-{QUEUE}" if QUEUE else ""
JOBS, OUT = RUN / f"jobs{SUFFIX}", RUN / "out"
JOBS.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

BENCH_NS = globals().get("BENCH_NS") or {"__name__": "__bench__"}   # survives a runner restart
if globals().get("BENCH_STOP") is not None:
    globals()["BENCH_STOP"].set()                                   # stop the previous heartbeat
BENCH_STOP = threading.Event()
STATE = {"job": None, "job_started": None, "started": time.time(), "note": "", "ran": []}
TAIL = collections.deque(maxlen=14)


def write_atomic(path, text):
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class Tee:
    """Send job output to the cell and, in short appends, to a log file on Drive."""

    def __init__(self, stream, path):
        self.stream, self.path, self.pending, self.partial = stream, Path(path), [], ""
        self.lock, self.last = threading.Lock(), time.time()

    def write(self, msg):
        try:
            self.stream.write(msg)
        except Exception:
            pass
        with self.lock:
            self.pending.append(msg)
            text = self.partial + msg.replace("\r", "\n")
            *lines, self.partial = text.split("\n")
            for line in lines:
                if line.strip():
                    TAIL.append(line[:300])
        if time.time() - self.last > 5:
            self.flush_file()
        return len(msg)

    def flush(self):
        try:
            self.stream.flush()
        except Exception:
            pass

    def flush_file(self):
        with self.lock:
            text, self.pending, self.last = "".join(self.pending), [], time.time()
        if text:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(text)

    def isatty(self):
        return False


TEE = {"current": None}


def heartbeat():
    while not BENCH_STOP.is_set():
        try:
            gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15).stdout.strip()
        except Exception as error:
            gpu = repr(error)
        now = time.time()
        beat = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "epoch": now,
                "uptime_min": round((now - STATE["started"]) / 60, 1), "job": STATE["job"],
                "job_min": round((now - STATE["job_started"]) / 60, 1) if STATE["job_started"] else None,
                "note": STATE["note"], "ran": STATE["ran"][-12:], "gpu": gpu, "queue": QUEUE,
                "disk_free_gb": round(shutil.disk_usage("/content").free / 2**30, 1), "tail": list(TAIL)}
        try:
            write_atomic(RUN / f"heartbeat{SUFFIX}.json", json.dumps(beat, ensure_ascii=False, indent=1))
            if TEE["current"] is not None:
                TEE["current"].flush_file()
        except Exception as error:   # Drive hiccups must not kill the heartbeat
            STATE["note"] = f"heartbeat write failed: {error!r}"
        BENCH_STOP.wait(30)


def use_bundle(name, sha256=None, wait=600):
    """Unpack a code and data bundle from the run folder and put it first on sys.path."""
    source, deadline = RUN / name, time.time() + wait
    while True:
        digest = hashlib.sha256(source.read_bytes()).hexdigest() if source.exists() else None
        if digest and (sha256 is None or digest == sha256):
            break
        if time.time() > deadline:
            raise RuntimeError(f"{name}: hash {digest}, expected {sha256}")
        time.sleep(10)                                              # Drive is still syncing it
    target = Path("/content/bench") / digest[:12]
    if not target.exists():
        with zipfile.ZipFile(source) as z:
            z.extractall(target)
    for module in [m for m in sys.modules if m.split(".")[0] in ("uyum", "benchlib")]:
        del sys.modules[module]
    sys.path[:] = [p for p in sys.path if not p.startswith("/content/bench/")]
    sys.path.insert(0, str(target))
    print(f"bundle {name} {digest[:12]} at {target}", flush=True)
    return target


BENCH_NS.update(RUN=RUN, OUT=OUT, JOBS=JOBS, use_bundle=use_bundle, write_atomic=write_atomic, NS=BENCH_NS)


def pending():
    names = sorted(p.name[:-6] for p in JOBS.glob("*.ready"))
    return [n for n in names if not (JOBS / f"{n}.done").exists() and not (JOBS / f"{n}.failed").exists()]


def run_job(name):
    script, want = JOBS / f"{name}.py", (JOBS / f"{name}.ready").read_text().strip()
    source = script.read_bytes() if script.exists() else b""
    if hashlib.sha256(source).hexdigest() != want:
        STATE["note"] = f"waiting for {name}.py to match its marker"
        return False
    STATE.update(job=name, job_started=time.time(), note="")
    tee = TEE["current"] = Tee(sys.stdout, JOBS / f"{name}.log")
    t0, ok, error = time.time(), True, ""
    with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
        print(f"===== {name} start {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}", flush=True)
        try:
            exec(compile(source.decode("utf-8"), str(script), "exec"), BENCH_NS)
        except BaseException as exc:   # includes a manual interrupt from the notebook
            ok, error = False, f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
        print(f"===== {name} {'done' if ok else 'FAILED'} in {(time.time() - t0) / 60:.1f} min", flush=True)
    tee.flush_file()
    TEE["current"] = None
    result = {"job": name, "ok": ok, "minutes": round((time.time() - t0) / 60, 2), "error": error,
              "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    write_atomic(JOBS / f"{name}.{'done' if ok else 'failed'}", json.dumps(result, ensure_ascii=False))
    STATE["ran"].append(f"{name}: {'ok' if ok else 'FAILED'} {result['minutes']} min")
    STATE.update(job=None, job_started=None)
    return True


threading.Thread(target=heartbeat, daemon=True).start()
print(f"runner up at {time.strftime('%H:%M:%S UTC', time.gmtime())}; watching {JOBS}", flush=True)
while not (JOBS / "STOP").exists():
    try:
        queue = pending()
    except OSError as error:
        STATE["note"], queue = f"listing jobs failed: {error!r}", []
    if queue:
        run_job(queue[0])
    time.sleep(5)
BENCH_STOP.set()
print("runner stopped by STOP file", flush=True)
