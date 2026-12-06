"""Run every code cell of notebooks/uyum_g4.ipynb inside the current kernel.

For a Colab notebook that already holds the GPU runtime: unzip the bundle to
/content/uyum, set the UYUM_* environment variables, then

    exec(open("/content/uyum/run_g4.py").read())

A failed cell stops the run, but the keep-alive cell (the last one) always runs.
"""
import gc, json, os, time
from pathlib import Path

_ip = get_ipython()
_ns = _ip.user_ns
for _name in ("checker", "probe", "model", "processor"):
    _ns.pop(_name, None)   # free the previous run's model before loading again
import sys
for _name in [m for m in sys.modules if m == "uyum" or m.startswith("uyum.")]:
    del sys.modules[_name]   # pick up a re-uploaded bundle
gc.collect()
try:
    import torch
    torch.cuda.empty_cache()
except Exception:
    pass

_root = Path(os.environ.get("UYUM_PROJECT", "/content/uyum"))
_cells = ["".join(c["source"]) for c in json.load(open(_root / "notebooks/uyum_g4.ipynb"))["cells"]
          if c["cell_type"] == "code"]
_t0, _ok = time.time(), True
for _i, _src in enumerate(_cells[:-1]):
    print(f"\n===== cell {_i + 1}/{len(_cells)} | {time.strftime('%H:%M:%S')} | +{(time.time() - _t0) / 60:.1f} min =====", flush=True)
    if not _ip.run_cell(_src).success:
        _ok = False
        print(f"\n!!!!! UYUM RUN FAILED at cell {_i + 1}", flush=True)
        break
print(f"\n===== UYUM RUN {'DONE' if _ok else 'STOPPED'} | {time.strftime('%H:%M:%S')} | {(time.time() - _t0) / 60:.1f} min =====", flush=True)
_ip.run_cell(_cells[-1])
