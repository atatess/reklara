"""Run a benchmark job on the tiny random Glimmer checkpoint (CPU) to catch bugs before using the GPU.

    HF_HOME=.hf_cache python scripts/bench/dryrun.py scripts/bench/jobs/010_stage1.py
"""
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/bench/lib"), str(ROOT)]
from uyum import model as M

TINY = "optimum-intel-internal-testing/tiny-random-muse-glimmer"
tmp = Path(os.environ["BENCH_DRY_DIR"]) if os.environ.get("BENCH_DRY_DIR") else Path(tempfile.mkdtemp(prefix="bench-dry-"))   # reuse a folder to chain jobs
(tmp / "out").mkdir(parents=True, exist_ok=True)
model, processor = M.load(TINY, device_map="cpu")
model = model.float()
adapters = {}
for name in ("v1", "v2"):   # two random adapters, so the adapter code path runs
    wrapped = M.add_lora(model)
    wrapped.save_pretrained(tmp / name)
    model = wrapped.unload()
    adapters[name] = tmp / name


def use_bundle(name, sha256=None):
    link = tmp / "bundle"
    if not link.exists():
        link.mkdir()
        (link / "data").symlink_to(ROOT / "data", target_is_directory=True) if False else None
    return ROOT


NS = {"__name__": "__bench__", "RUN": tmp, "OUT": tmp / "out", "JOBS": tmp, "use_bundle": use_bundle, "DRY": True,
      "PROBE_LAYER": 1, "S2_PER_RULE": 6, "S2_CAP": 10, "S2_TIMED": 2, "S3_CAP": 8, "S3_MAX_ANSWER": 12, "S3_BATCH": 3, "S4_CAP": 8, "S4_MAX_ANSWER": 12, "ADAPTERS": adapters, "ADAPTER_CACHE": str(tmp / "adapters"), "model": model, "processor": processor}
NS["NS"] = NS
NS.update(json.loads(os.environ.get("BENCH_DRY_SET", "{}")))      # job settings, as `tools.py submit --set` passes them
source = Path(sys.argv[1]).read_text(encoding="utf-8").replace("{{BUNDLE}}", "local").replace("{{BUNDLE_SHA}}", "")
exec(compile(source, sys.argv[1], "exec"), NS)
print("dry run ok; outputs in", tmp / "out", [p.name for p in (tmp / "out").iterdir()])
