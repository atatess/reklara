"""Run the eight Turkish evidence questions against a local llama.cpp server.

Start llama-server with Glimmer, its mmproj, and the converted G4 adapter
(--lora … --lora-init-without-apply --jinja -np 1). See the pilot README.
"""
import argparse
import base64
import csv
import hashlib
import json
import mimetypes
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "data/ads/platform_tr_20261204"
INSTRUCTION = ("Yalnızca verilen reklam görseline veya makine tarafından okunan metne dayan. "
               "Soruyu Türkçe ve kısa yanıtla. Yanıtı okuyamıyorsan yalnızca OKUNAMIYOR yaz. Tahmin etme.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"

    def request(endpoint, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url + endpoint, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as response:
            return json.load(response)

    with (PILOT / "curated.csv").open(encoding="utf-8-sig", newline="") as f:
        ads = {row["id"]: row for row in csv.DictReader(f)}
    audit = json.loads((PILOT / "ocr_evidence_baseline.json").read_text(encoding="utf-8"))
    checks = {row["id"]: row for row in audit["checks"]}
    questions = json.loads((PILOT / "visual_checks.json").read_text(encoding="utf-8"))
    adapters = request("/lora-adapters")
    if len(adapters) != 1 or adapters[0]["id"] != 0:
        raise ValueError("Expected the G4 adapter in server slot 0")
    props = request("/props")
    prefix = "Yanıt: "
    assistant = {"role": "assistant", "content": prefix}
    example = request("/apply-template", {"messages": [{"role": "user", "content": "Soru?"}, assistant]})
    if not example["prompt"].endswith("to=user<|message|>" + prefix):
        raise ValueError("The server must support Glimmer direct-answer prefilling")
    settings = {"temperature": 0, "seed": 42, "max_tokens": 128, "stream": False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        for variant, scale in (("base", 0.0), ("g4", 1.0)):
            request("/lora-adapters", [{"id": 0, "scale": scale}])
            if request("/lora-adapters")[0]["scale"] != scale:
                raise RuntimeError("Server did not acknowledge adapter scale")
            for q in questions:
                item = q["id"]
                row = ads[item]
                path = PILOT / row["image_path"]
                image = path.read_bytes()
                assert hashlib.sha256(image).hexdigest() == row["sha256"] == checks[item]["image_sha256"]
                uri = f"data:{mimetypes.guess_type(path)[0]};base64," + base64.b64encode(image).decode()
                ocr = "\n\n".join([row["ocr_text"], *(b["text"] for b in checks[item]["tiles"])])
                for arm in ("ocr", "pixels", "ocr_pixels"):
                    content = []
                    if arm != "ocr":
                        content.append({"type": "image_url", "image_url": {"url": uri}})
                    prompt = INSTRUCTION
                    if arm != "pixels":
                        prompt += "\n\nReklamın OCR metni:\n" + ocr
                    prompt += "\n\nSoru: " + q["question"]
                    content.append({"type": "text", "text": prompt})
                    start = time.perf_counter()
                    result = request("/v1/chat/completions", {
                        **settings, "lora": [{"id": 0, "scale": scale}],
                        "messages": [{"role": "user", "content": content}, assistant],
                    })
                    choice = result["choices"][0]
                    record = dict(id=item, question=q["question"], variant=variant, arm=arm,
                                  answer=choice["message"].get("content"), finish=choice["finish_reason"],
                                  model=result.get("model"), server_build=props.get("build_info"),
                                  image_sha256=row["sha256"], prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                                  settings=settings, answer_prefix=prefix, scale=scale, usage=result["usage"],
                                  seconds=round(time.perf_counter()-start, 2))
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    out.flush()
                    print(variant, item, arm, record["answer"], flush=True)


if __name__ == "__main__":
    main()
