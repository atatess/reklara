"""Shared code for the benchmark jobs. Runs in the Colab runtime and on a laptop.

Test sets
  T1  Board findings: the rows in data/dataset/*.jsonl as they are.
  T2  The ad's own words: the same rows, with the Board's findings replaced by the ad copy
      the Board quotes. Decisions without quoted copy are dropped.
"""
from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path

import numpy as np

RULES5 = ["genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum"]
SERVED = ["ortulu_reklam", "indirim_fiyat", "sunum"]
AMENDMENT = "2026-07-01"


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------- data

def case_index(cases):
    """decision id -> parsed case, numbered the way dataset.build_examples numbers respondents."""
    out, seen = {}, {}
    for c in cases:
        n = seen[c["case_id"]] = seen.get(c["case_id"], 0) + 1
        out[c["case_id"] if n == 1 else f"{c['case_id']}#{n}"] = c
    return out


def decisions(rows, cases_by_id):
    """One record per Board decision, with its label for every rule."""
    out = {}
    for r in rows:
        did, rule = r["id"].rsplit(":", 1)
        if rule not in RULES5:
            continue
        c = cases_by_id.get(did, {})
        d = out.setdefault(did, {
            "id": did, "case_id": r["case_id"], "meeting": r.get("meeting"), "date": r.get("meeting_date") or "",
            "medium": r.get("medium") or "", "desc": r.get("ad_description") or "", "find": r.get("ad_text") or "",
            "quotes": c.get("ad_quotes") or [], "ruling": c.get("decision") or "", "articles": c.get("articles") or [],
            "y": {}})
        d["y"][rule] = r["label"]
    return list(out.values())


def t2_rows(rows, cases_by_id):
    """Rows with the findings swapped for the quoted ad copy."""
    out = []
    for r in rows:
        did, rule = r["id"].rsplit(":", 1)
        quotes = (cases_by_id.get(did) or {}).get("ad_quotes") or []
        if rule in RULES5 and quotes:
            out.append(dict(r, ad_text="\n".join(quotes), decision_id=did))
    return out


# ---------------------------------------------------------------- retrieval

def _doc(d, style):
    head = f"{d['medium']}\n{d['desc']}\n"
    if style == "quotes":
        return head + "\n".join(d["quotes"])
    if style == "findings":
        return head + d["find"]
    return head + "\n".join(d["quotes"]) + "\n" + d["find"]


class Retriever:
    """Character 3 to 5-gram TF-IDF over training decisions. Settings fixed before any run."""

    def __init__(self, index):
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.index = index
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2, lowercase=True)
        self.matrix = self.vec.fit_transform([_doc(d, "all") for d in index])
        self.cleared = np.array([d["y"].get("genel") == 0 for d in index])

    def similarities(self, texts):
        return (self.vec.transform(texts) @ self.matrix.T).toarray()

    def context(self, text, k=5, min_cleared=2):
        """The k closest decisions, at least `min_cleared` of them cleared by the Board."""
        sims = self.similarities([text])[0]
        order = np.argsort(-sims)
        top = [int(i) for i in order[:k]]
        missing = min_cleared - int(self.cleared[top].sum())
        if missing > 0:
            extra = [int(i) for i in order if self.cleared[i] and int(i) not in top][:missing]
            keep = [i for i in top if self.cleared[i]]
            keep_violations = [i for i in top if not self.cleared[i]][: k - len(keep) - len(extra)]
            top = sorted(keep + keep_violations + extra, key=lambda i: -sims[i])
        return [dict(self.index[i], sim=float(sims[i])) for i in top]

    def vote(self, text, rule, k=10):
        sims = self.similarities([text])[0]
        near = [(sims[i], self.index[i]["y"][rule]) for i in np.argsort(-sims)[:k] if rule in self.index[i]["y"]]
        weight = sum(s for s, _ in near)
        return sum(s * y for s, y in near) / weight if weight > 0 else 0.5


def query_text(row):
    return f"{row.get('medium') or ''}\n{row.get('ad_description') or ''}\n{row.get('ad_text') or ''}"


def _clip(s, n):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def _ruling_reason(d):
    """The Board's reasoning, without the boilerplate that follows it."""
    text = d["ruling"]
    for marker in ("Dolayısıyla inceleme konusu", "Buna göre, reklam veren", "Buna göre,"):
        cut = text.find(marker)
        if cut > 80:
            text = text[:cut]
            break
    return _clip(text.replace("Yapılan incelemeler sonucunda;", "").strip(), 380)


def context_block(neighbours):
    lines = ["BENZER KURUL KARARLARI",
             "Aşağıdakiler geçmiş Reklam Kurulu kararlarıdır ve yalnızca bağlam içindir. "
             "Değerlendirilecek reklam bunlardan biri değildir; kendi içeriğine göre karar ver."]
    for n, d in enumerate(neighbours, 1):
        violated = d["y"].get("genel") == 1
        old = " (1 Temmuz 2026 değişikliğinden önce)" if d["date"] and d["date"] < AMENDMENT else ""
        said = _clip(d["find"] or "\n".join(d["quotes"]) or d["desc"], 480)
        outcome = ("İHLAL" + (f" (Madde {', '.join(d['articles'][:8])})" if d["articles"] else "")) if violated else "İHLAL YOK"
        lines += [f"[{n}] Karar tarihi {d['date']}{old} | Mecra: {d['medium'] or '-'}",
                  f"Reklam: {said}",
                  f"Kurul kararı: {outcome}. {_ruling_reason(d)}"]
    return "\n".join(lines)


# ---------------------------------------------------------------- prompts

def user_text(example, context=None):
    """prompt.user_text, with the retrieved decisions between the rule and the ad."""
    from uyum.prompt import AD_CHAR_LIMIT, NO, YES, _clip as clip
    from uyum.rules import rule_card

    lines = ["KURAL", rule_card(example["rule"]), ""]
    if context:
        lines += [context, ""]
    lines.append("REKLAM")
    if example.get("medium"):
        lines.append(f"Mecra: {example['medium']}")
    if example.get("ad_description"):
        lines.append(f"Tanım: {clip(example['ad_description'], 600)}")
    if example.get("ad_text"):
        lines.append(f"İçerik: {clip(example['ad_text'], AD_CHAR_LIMIT)}")
    if example.get("ocr_text"):
        lines.append(f"Görselden okunan metin: {clip(example['ocr_text'], AD_CHAR_LIMIT)}")
    if example.get("image"):
        lines.append("Reklam görseli ektedir.")
    lines += ["", f"SORU: Bu reklam yukarıdaki kuralı ihlal ediyor mu? Yalnızca {YES} ya da {NO} yaz."]
    return "\n".join(lines)


def render(processor, example, reasoning="low", prefix=True):
    """Chat prompt for a verdict. `example["context"]` adds retrieved decisions."""
    from uyum.model import ANSWER_PREFIX
    from uyum.prompt import SYSTEM

    content = [{"type": "image"}] if example.get("image") else []
    content.append({"type": "text", "text": user_text(example, example.get("context"))})
    text = processor.apply_chat_template(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        add_generation_prompt=True, tokenize=False, reasoning_strength=reasoning)
    return text + (ANSWER_PREFIX if prefix else "")


# ---------------------------------------------------------------- model arms

def load_adapters(model, paths):
    """Attach several LoRA adapters to one base model. Use `arm` to pick one or none."""
    from peft import PeftModel

    names = list(paths)
    wrapped = PeftModel.from_pretrained(model, str(paths[names[0]]), adapter_name=names[0])
    for name in names[1:]:
        wrapped.load_adapter(str(paths[name]), adapter_name=name)
    wrapped.eval()
    return wrapped


@contextlib.contextmanager
def arm(model, name):
    """name: 'base' or an adapter name. Works on a plain model when name is 'base'."""
    if not hasattr(model, "disable_adapter"):
        if name != "base":
            raise ValueError("no adapters are attached")
        yield model
    elif name == "base":
        with model.disable_adapter():
            yield model
    else:
        model.set_adapter(name)
        yield model


def _encode(processor, examples, reasoning, device, prefix=True):
    from uyum.model import _load_image

    texts = [render(processor, e, reasoning, prefix) for e in examples]
    kwargs = dict(text=texts, add_special_tokens=False, return_tensors="pt", padding=True)
    if any(e.get("image") for e in examples):
        kwargs["images"] = [[_load_image(e["image"])] if e.get("image") else [] for e in examples]
    return processor(**kwargs).to(device)


def score(model, processor, examples, batch_size=8, layers=None, reasoning="low", label=""):
    """EVET minus HAYIR margin per example at the answer position, plus hidden features if asked."""
    import torch
    from uyum import model as M

    yes, no = M.answer_token_ids(processor)
    device = next(model.parameters()).device
    order = sorted(range(len(examples)), key=lambda i: len(examples[i].get("ad_text") or "") + len(examples[i].get("context") or ""))
    margins = np.empty(len(examples), dtype=np.float32)
    feats = {layer: [None] * len(examples) for layer in (layers or [])}
    tokens, t0 = 0, time.time()
    with torch.inference_mode():
        for start in range(0, len(order), batch_size):
            idx = order[start: start + batch_size]
            enc = _encode(processor, [examples[i] for i in idx], reasoning, device)
            tokens += int(enc["attention_mask"].sum())
            out, selected = M._score_forward(model, enc, layers)
            last = out.logits[:, -1, :].float()
            m = (last[:, yes] - last[:, no]).cpu().numpy()
            for j, i in enumerate(idx):
                margins[i] = m[j]
                for layer in feats:
                    feats[layer][i] = selected[layer][j].float().cpu().numpy()
            done = start + len(idx)
            if done == len(order) or (start // batch_size) % 40 == 0:
                rate = done / max(time.time() - t0, 1e-6)
                print(f"  {label} {done}/{len(order)}  {rate:.1f} rows/s  eta {(len(order) - done) / rate / 60:.1f} min", flush=True)
    stats = {"rows": len(examples), "seconds": round(time.time() - t0, 1), "mean_prompt_tokens": round(tokens / max(len(examples), 1), 1)}
    feats = {layer: np.stack(v) for layer, v in feats.items()}
    return margins, feats, stats


def time_checks(model, processor, ads, warm=3, reasoning="low"):
    """One request at a time. `ads` is a list of lists: the routed rule rows of one ad.

    Each check is timed from prompt building to the margin on the CPU. Returns per-check and
    per-ad seconds. The first `warm` ads are run and discarded.
    """
    import torch
    from uyum import model as M

    yes, no = M.answer_token_ids(processor)
    device = next(model.parameters()).device
    checks, per_ad = [], []
    cuda = torch.cuda.is_available()
    sync = torch.cuda.synchronize if cuda else (lambda: None)
    if cuda:
        torch.cuda.reset_peak_memory_stats()
    with torch.inference_mode():
        for n, ad in enumerate(ads):
            total = 0.0
            for row in ad:
                sync()
                t = time.perf_counter()
                enc = _encode(processor, [row], reasoning, device)
                out = model(**enc, logits_to_keep=1, use_cache=False)
                last = out.logits[0, -1, :].float()
                margin = float(last[yes] - last[no])
                sync()
                dt = time.perf_counter() - t
                total += dt
                if n >= warm:
                    checks.append({"rule": row["rule"], "seconds": dt, "prompt_tokens": int(enc["input_ids"].shape[1]), "margin": margin})
            if n >= warm:
                per_ad.append(total)
    return {"checks": checks, "per_ad_seconds": per_ad,
            "peak_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1) if cuda else 0.0}


def summarize_timing(t):
    c = np.array([x["seconds"] for x in t["checks"]])
    a = np.array(t["per_ad_seconds"])
    return {"ads": len(a), "checks": len(c), "check_p50": round(float(np.median(c)), 3), "check_p95": round(float(np.percentile(c, 95)), 3),
            "ad_p50": round(float(np.median(a)), 3), "ad_p95": round(float(np.percentile(a, 95)), 3),
            "prompt_tokens_mean": round(float(np.mean([x["prompt_tokens"] for x in t["checks"]])), 0), "peak_gb": t["peak_gb"]}


def auroc_table(rows, columns):
    """columns: {name: scores}. Prints and returns AUROC per rule."""
    from uyum import metrics

    out = {}
    print(f"{'rule':16}{'pos':>5}{'neg':>5}" + "".join(f"{name:>10}" for name in columns))
    for rule in RULES5:
        idx = [i for i, r in enumerate(rows) if r["rule"] == rule]
        if not idx:
            continue
        y = np.array([rows[i]["label"] for i in idx])
        out[rule] = {name: metrics.auroc(y, np.asarray(s)[idx]) for name, s in columns.items()}
        print(f"{rule:16}{int(y.sum()):>5}{int((1 - y).sum()):>5}" + "".join(f"{out[rule][name]:>10.3f}" for name in columns))
    return out


# ---------------------------------------------------------------- thinking verdicts

class VerdictReader:
    """Logits processor for `generate`. Lets the model reason, then reads the verdict.

    The prompt ends at `<|start|>assistant`. The model writes ` to=self<|message|>…<|eom|>` and then
    `<|start|>assistant to=user<|message|>`. The logits right after that header are the answer
    logits, the same position the no-thinking readout uses. A row that reasons past `cap` tokens
    gets the header forced. A finished row is fed the end token so the batch can stop.
    """

    def __init__(self, tok, yes, no, prompt_len, cap):
        self.tok, self.yes, self.no, self.prompt_len, self.cap = tok, yes, no, prompt_len, cap
        ids = lambda s: tok.encode(s, add_special_tokens=False)
        (self.start,), (self.message,), (self.eot,) = ids("<|start|>"), ids("<|message|>"), ids("<|eot|>")
        self.close = ids("<|eom|><|start|>assistant to=user<|message|>")   # ends the reasoning, opens the answer
        self.end = tok.eos_token_id
        self.rows = None

    def at_answer(self, gen):
        if not gen or gen[-1] != self.message:
            return False
        cut = max((i for i, t in enumerate(gen) if t == self.start), default=-1)
        head = gen[cut + 1:]
        return head.count(self.message) == 1 and "to=user" in self.tok.decode(head)

    def __call__(self, input_ids, scores):
        import torch

        if self.rows is None:
            self.rows = [{"state": "think", "forced": [], "margin": None, "first": None, "think_tokens": 0,
                          "cap_hit": False, "early_end": False, "answer_mass": None} for _ in range(input_ids.shape[0])]
        for i, row in enumerate(self.rows):
            force = None
            if row["state"] == "done":
                force = self.end
            else:
                gen = input_ids[i, self.prompt_len:].tolist()
                if self.at_answer(gen):
                    logp = torch.log_softmax(scores[i].float(), dim=-1)
                    row.update(state="done", margin=float(scores[i, self.yes] - scores[i, self.no]),
                               first=int(scores[i].argmax()), think_tokens=len(gen),
                               answer_mass=float(logp[self.yes].exp() + logp[self.no].exp()))
                    continue                                    # the answer token itself is free
                if row["forced"]:
                    force = row["forced"].pop(0)
                elif len(gen) >= self.cap:
                    row["cap_hit"], row["forced"] = True, list(self.close)
                    force = row["forced"].pop(0)
                elif int(scores[i].argmax()) in (self.end, self.eot):   # stopped without an answer
                    row["early_end"], row["forced"] = True, list(self.close)
                    force = row["forced"].pop(0)
            if force is not None:
                scores[i, :] = float("-inf")
                scores[i, force] = 0.0
        return scores


def _split_on_oom(run, idx):
    """Run one batch. If the GPU runs out of memory, halve the batch and run the halves."""
    import gc
    import torch

    try:
        run(idx)
        return
    except torch.cuda.OutOfMemoryError:
        if len(idx) == 1:
            raise
    gc.collect()
    torch.cuda.empty_cache()
    print(f"  out of GPU memory at batch size {len(idx)}; splitting", flush=True)
    _split_on_oom(run, idx[: len(idx) // 2])
    _split_on_oom(run, idx[len(idx) // 2:])


def think(model, processor, examples, reasoning="medium", cap=512, batch_size=8, label=""):
    """Verdict after the model's own reasoning. Returns one dict per example:
    margin, first (answer token text), think_tokens, cap_hit, early_end, answer_mass, text."""
    import torch
    from transformers import LogitsProcessorList
    from uyum import model as M

    tok = processor.tokenizer
    yes, no = M.answer_token_ids(processor)
    device = next(model.parameters()).device
    order = sorted(range(len(examples)), key=lambda i: len(examples[i].get("ad_text") or "") + len(examples[i].get("context") or ""))
    results, t0, new_tokens = [None] * len(examples), time.time(), [0]

    def run(idx):
        enc = _encode(processor, [examples[i] for i in idx], reasoning, device, prefix=False)
        reader = VerdictReader(tok, yes, no, enc["input_ids"].shape[1], cap)
        out = model.generate(**enc, max_new_tokens=cap + len(reader.close) + 3, do_sample=False,
                             logits_processor=LogitsProcessorList([reader]),
                             eos_token_id=reader.end, pad_token_id=tok.pad_token_id)
        for j, i in enumerate(idx):
            row = reader.rows[j]
            gen = [t for t in out[j, reader.prompt_len:].tolist() if t not in (reader.end, tok.pad_token_id)]
            new_tokens[0] += len(gen)
            results[i] = {"margin": row["margin"], "first": tok.decode([row["first"]]) if row["first"] is not None else None,
                          "think_tokens": row["think_tokens"], "cap_hit": row["cap_hit"], "early_end": row["early_end"],
                          "answer_mass": row["answer_mass"], "text": tok.decode(gen)}

    with torch.inference_mode():
        for start in range(0, len(order), batch_size):
            idx = order[start: start + batch_size]
            _split_on_oom(run, idx)
            done = start + len(idx)
            if label and (done == len(order) or (start // batch_size) % 5 == 0):
                rate = done / max(time.time() - t0, 1e-6)
                print(f"  {label} {done}/{len(order)}  {rate:.2f} rows/s  {new_tokens[0] / max(time.time() - t0, 1e-6):.0f} tok/s  "
                      f"eta {(len(order) - done) / rate / 60:.1f} min", flush=True)
    return results


def time_think(model, processor, ads, warm=1, reasoning="medium", cap=512):
    """Like time_checks, for thinking verdicts: one request at a time, prompt building to verdict."""
    import torch

    cuda = torch.cuda.is_available()
    sync = torch.cuda.synchronize if cuda else (lambda: None)
    checks, per_ad = [], []
    for n, ad in enumerate(ads):
        total = 0.0
        for row in ad:
            sync()
            t = time.perf_counter()
            r = think(model, processor, [row], reasoning, cap, batch_size=1)[0]
            sync()
            dt = time.perf_counter() - t
            total += dt
            if n >= warm:
                checks.append({"rule": row["rule"], "seconds": dt, "think_tokens": r["think_tokens"], "cap_hit": r["cap_hit"],
                               "margin": r["margin"], "prompt_tokens": 0})
        if n >= warm:
            per_ad.append(total)
    return {"checks": checks, "per_ad_seconds": per_ad, "peak_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1) if cuda else 0.0}


# ---------------------------------------------------------------- computed disclosure check

def disclosure_check(caption, image_text, brand):
    """Article 23/A as far as the writing alone can show it. No model.

    The label must be "Reklam" or "Tanıtım", come with the advertiser's name, and sit at the very
    start of the caption, before other tags. A story with no caption carries the label in the image.
    Size, contrast and placement inside an image cannot be judged from text.
    """
    import re
    from uyum.discount import _lower

    cap, img, name = _lower(caption or "").strip(), _lower(image_text or ""), _lower(brand or "").lstrip("@")
    label = re.compile(r"(?<!\w)#?(reklam|tanıtım)(?!\w)")
    in_cap, in_img = label.search(cap), label.search(img)
    present = bool(in_cap or in_img)
    named = bool(name) and (name in cap or name in img)
    if in_cap:
        first = in_cap.start() <= 40 and "#" not in cap[:in_cap.start()]
    else:
        first = bool(in_img)
    checks = [
        {"id": "label_present", "ok": present, "article": "23/A",
         "message": "\"Reklam\" ya da \"Tanıtım\" ifadesi var." if present else
                    "Paylaşıma \"Reklam\" ya da \"Tanıtım\" yazın; başka etiketler (#işbirliği, #ad, #sponsored) yeterli değil."},
        {"id": "advertiser_named", "ok": named, "article": "23/A",
         "message": "Reklam verenin adı yazıyor." if named else
                    "İfadeyle birlikte reklam verenin adını yazın (ör. \"Reklam | @marka ile iş birliği\")."}]
    if present:
        checks.append({"id": "label_first", "ok": first, "article": "23/A",
                       "message": "İfade en başta, diğer etiketlerden önce." if first else
                                  "İfadeyi metnin en başına, diğer etiketlerden önce alın; \"daha fazla\"ya basmadan görünmeli."})
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


# ---------------------------------------------------------------- replies

REPLY_SYSTEM = (
    "Sen, Türkiye'de sosyal medyada satış yapan küçük işletmelere ve içerik üreticilerine yardım eden bir reklam "
    "mevzuatı asistanısın. Kullanıcı, paylaşmadan önce gönderisini sana yollar. Gönderiyi yalnızca sana verilen "
    "kurallara göre incelersin (Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği). Kural metninde olmayan bir "
    "maddeye ya da karara atıf yapma. Bilmediğin bir olguyu tahmin etme; gerekiyorsa tek bir soru sor. "
    "Yanıtın yalnızca istenen JSON olsun.")

REPLY_TASK = """GÖREV
Gönderiyi yalnızca yukarıdaki kurallara göre incele. Aşağıdaki alanlarla tek bir JSON nesnesi yaz, başka hiçbir şey yazma:
{"verdict": "sorun_yok" ya da "duzeltilmeli" ya da "bilgi_gerekli",
 "issues": [{"rule": "<köşeli parantezdeki kural kimliği>", "article": "<madde numarası, ör. 14 ya da 23/A>", "quote": "<gönderiden sorunlu ifade, en fazla 8 kelime; eksik bir bilgi söz konusuysa boş>", "problem": "<sorun, tek kısa cümle>", "fix": "<yapılacak değişiklik, tek kısa cümle>"}],
 "question": "<karar ya da düzeltme için eksik bir bilgi varsa kullanıcıya tek soru; yoksa boş>",
 "caption": "<düzeltilmiş açıklama metni, kopyalanmaya hazır; sorun yoksa boş>"%s}
- Sorun yoksa "issues" boş liste, "verdict" "sorun_yok" olsun. Sorun uydurma.
- Soru yalnızca gönderiden anlaşılamayan bir olgu içindir (ör. önceki fiyat, stok, iş birliği olup olmadığı). Görselde ne yazdığını sorma; görsel sende.
- Sorun yalnızca görseldeki yazıdaysa "fix" alanında görselde neyin değişeceğini yaz.
- Düzeltilmiş metinde bilmediğin fiyat, tarih ya da miktarı uydurma; köşeli parantezli yer tutucu bırak (ör. [önceki fiyat])."""

PRECEDENT_FIELD = ',\n "precedent": "<dayandığın benzer kararın numarası, ör. [2]; yoksa boş>"'


def reply_user_text(post, rules, context=None):
    """post: medium, description, caption, image (path or None)."""
    from uyum.rules import rule_card

    lines = ["KURALLAR"]
    for rule in rules:
        lines += [f"[{rule}] {rule_card(rule)}", ""]
    if context:
        lines += [context, ""]
    lines.append("GÖNDERİ")
    if post.get("medium"):
        lines.append(f"Mecra: {post['medium']}")
    if post.get("description"):
        lines.append(f"Bilgi: {post['description']}")
    lines.append(f"Açıklama metni: {post['caption']}" if post.get("caption") else "Açıklama metni yok.")
    if post.get("image"):
        lines.append("Gönderinin görseli ektedir. Görseldeki yazıları da değerlendir.")
    lines += ["", REPLY_TASK % (PRECEDENT_FIELD if context else "")]
    return "\n".join(lines)


def render_reply(processor, job, reasoning="low", prefix=True):
    from uyum.model import ANSWER_PREFIX

    post = job["post"]
    content = [{"type": "image"}] if post.get("image") else []
    content.append({"type": "text", "text": reply_user_text(post, job["rules"], job.get("context"))})
    text = processor.apply_chat_template(
        [{"role": "system", "content": REPLY_SYSTEM}, {"role": "user", "content": content}],
        add_generation_prompt=True, tokenize=False, reasoning_strength=reasoning)
    return text + (ANSWER_PREFIX if prefix else "")


class ReplyGuide(VerdictReader):
    """Like VerdictReader, but the answer is generated too. Notes when the first answer token arrives."""

    def __init__(self, tok, prompt_len, cap, thinking):
        super().__init__(tok, 0, 1, prompt_len, cap)
        self.thinking, self.t_first = thinking, None

    def __call__(self, input_ids, scores):
        if self.rows is None:
            self.rows = [{"state": "think" if self.thinking else "answer", "forced": [], "think_tokens": 0, "cap_hit": False,
                          "early_end": False, "t_answer": None if self.thinking else time.perf_counter()} for _ in range(input_ids.shape[0])]
        for i, row in enumerate(self.rows):
            if row["state"] == "answer":
                continue
            gen = input_ids[i, self.prompt_len:].tolist()
            if self.at_answer(gen):
                row.update(state="answer", think_tokens=len(gen), t_answer=time.perf_counter())
                continue
            if row["forced"]:
                force = row["forced"].pop(0)
            elif len(gen) >= self.cap:
                row["cap_hit"], row["forced"] = True, list(self.close)
                force = row["forced"].pop(0)
            elif int(scores[i].argmax()) in (self.end, self.eot):
                row["early_end"], row["forced"] = True, list(self.close)
                force = row["forced"].pop(0)
            else:
                continue
            scores[i, :] = float("-inf")
            scores[i, force] = 0.0
        return scores


def reply(model, processor, jobs, thinking=False, cap=512, max_answer=600, batch_size=8, label="", reasoning=None):
    """Generate the reply JSON. jobs: {"post": {...}, "rules": [...], "context": str or None}.

    Returns per job: text (the answer), think_text, think_tokens, answer_tokens, prompt_tokens, cap_hit,
    seconds and first_answer_seconds (both are for the whole batch, so time with batch_size=1)."""
    import torch
    from transformers import LogitsProcessorList
    from uyum.model import _load_image

    tok = processor.tokenizer
    device = next(model.parameters()).device
    reasoning = reasoning or ("medium" if thinking else "low")
    order = sorted(range(len(jobs)), key=lambda i: (jobs[i]["post"].get("image") or "", len(jobs[i]["post"].get("caption") or "") + len(jobs[i].get("context") or "")))
    results, t0 = [None] * len(jobs), time.time()

    def run(idx):
        batch = [jobs[i] for i in idx]
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        t = time.perf_counter()
        kwargs = dict(text=[render_reply(processor, j, reasoning, prefix=not thinking) for j in batch],
                      add_special_tokens=False, return_tensors="pt", padding=True)
        if any(j["post"].get("image") for j in batch):
            kwargs["images"] = [[_load_image(j["post"]["image"])] if j["post"].get("image") else [] for j in batch]
        enc = processor(**kwargs).to(device)
        guide = ReplyGuide(tok, enc["input_ids"].shape[1], cap, thinking)
        out = model.generate(**enc, max_new_tokens=max_answer + (cap + len(guide.close) if thinking else 0), do_sample=False,
                             logits_processor=LogitsProcessorList([guide]), eos_token_id=[guide.eot, guide.end], pad_token_id=tok.pad_token_id)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        seconds = time.perf_counter() - t
        for j, i in enumerate(idx):
            row = guide.rows[j]
            gen = [x for x in out[j, guide.prompt_len:].tolist() if x not in (guide.end, guide.eot, tok.pad_token_id)]
            think_ids, answer_ids = gen[:row["think_tokens"]], gen[row["think_tokens"]:]
            results[i] = {"text": tok.decode(answer_ids).strip(), "think_text": tok.decode(think_ids) if think_ids else "",
                          "think_tokens": len(think_ids), "answer_tokens": len(answer_ids), "cap_hit": row["cap_hit"],
                          "prompt_tokens": int(enc["attention_mask"][j].sum()), "seconds": seconds,
                          "first_answer_seconds": (row["t_answer"] - t) if row["t_answer"] else None}

    with torch.inference_mode():
        for start in range(0, len(order), batch_size):
            idx = order[start: start + batch_size]
            _split_on_oom(run, idx)
            done = start + len(idx)
            if label:
                rate = done / max(time.time() - t0, 1e-6)
                print(f"  {label} {done}/{len(order)}  {rate:.2f} replies/s  eta {(len(order) - done) / rate / 60:.1f} min", flush=True)
    return results


def parse_reply(text):
    """The JSON object in a reply, or None. Tolerates code fences and text around the object.

    The model sometimes stops before the last closing bracket. Those replies are closed here and
    come back with repaired=True, so a caller can count them apart."""
    text = (text or "").strip()
    a, b = text.find("{"), text.rfind("}")
    if a < 0:
        return None
    obj, repaired = None, False
    for candidate, fixed in [(text[a: b + 1], False)] + [(text[a:] + tail, True) for tail in ("}", '"}', "]}", "}]}", '"}]}')]:
        try:
            obj, repaired = json.loads(candidate), fixed
            break
        except json.JSONDecodeError:
            continue
    if not isinstance(obj, dict) or not ({"verdict", "issues"} & set(obj)):
        return None
    issues = [i for i in (obj.get("issues") or []) if isinstance(i, dict)] if isinstance(obj.get("issues"), list) else []
    clean = lambda v: " ".join(str(v or "").split())
    return {"verdict": clean(obj.get("verdict")), "question": clean(obj.get("question")), "caption": str(obj.get("caption") or "").strip(),
            "precedent": clean(obj.get("precedent")), "repaired": repaired,
            "issues": [dict({k: clean(i.get(k)) for k in ("article", "quote", "problem", "fix")}, rule=clean(i.get("rule")).strip("[] "))
                       for i in issues]}


OK_MESSAGE = "✅ Baktığım kurallarda bir sorun görmedim, bu hâliyle paylaşabilirsin.\nKontrol edilenler: %s."


def render_dm(reply, titles):
    """The chat messages a seller would get, each at most 1,000 bytes. titles: the checked rules, in words."""
    if reply is None:
        return ["Bu gönderiyi şu an değerlendiremedim. Lütfen tekrar gönder."]
    if not reply["issues"] and not reply["question"]:
        return [OK_MESSAGE % ", ".join(titles)]
    head = []
    if reply["issues"]:
        head.append(f"⚠️ Paylaşmadan önce {len(reply['issues'])} düzeltme öneriyorum:")
        for n, i in enumerate(reply["issues"], 1):
            head.append(f"{n}. {i['problem']}" + (f" (Madde {i['article']})" if i["article"] else ""))
            if i["quote"]:
                head.append(f"   “{i['quote']}”")
            if i["fix"]:
                head.append(f"   → {i['fix']}")
    if reply["question"]:
        head.append(f"❓ {reply['question']}")
    tail = ["✍️ Önerilen metin:", reply["caption"]] if reply["caption"] else []
    one = "\n".join(head + tail)
    if len(one.encode("utf-8")) <= 1000 or not tail:
        return [one]
    return ["\n".join(head), "\n".join(tail)]
