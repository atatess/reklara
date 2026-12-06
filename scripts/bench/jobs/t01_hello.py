# Channel rehearsal: no model. Checks the bundle, sklearn and a write to out/.
import platform, time, json
BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
cases = B.case_index(B.read_jsonl(BUNDLE_DIR / "data/cases.jsonl"))
rows = B.t2_rows(B.read_jsonl(BUNDLE_DIR / "data/dataset/calib.jsonl"), cases)
print("python", platform.python_version(), "| T2 calibration rows", len(rows), flush=True)
for i in range(4):
    print("tick", i, time.strftime("%H:%M:%S"), flush=True)
    time.sleep(10)
(OUT / "t01_hello.json").write_text(json.dumps({"rows": len(rows), "at": time.time()}))
