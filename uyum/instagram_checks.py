"""Plumbing between Instagram DMs, Muse Ember and `/check` (MET-30).

Ember (`uyum.channels.voice`) runs the conversation. This module remembers each chat, downloads the
media, calls `/check` and hands the findings back to Ember. A seller's messages are gathered until
they pause, then answered once. The code itself writes only what must not depend on the model: the
fallback, the limit message, notes on what was not checked, and a plain result if Ember gives none.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, RLock
from urllib.parse import urlsplit

import httpx
from PIL import Image

from . import discount as D
from . import fixtext as F
from .budget import Budget
from .channels import voice
from .instagram import MAX_TEXT_BYTES, SHARE_TYPES, Attachment, Event, GraphError, split_text
from .instagram_login import CONNECT
from .instagram_media import Asset, Inspector, MAX_IMAGE_BYTES, MAX_VIDEO_BYTES, MediaUnavailable
from .policy import SEVERITY, overall
from .rules import RULES

PREVIEW_ONLY = "Paylaşımın yalnızca önizlemesi görüldü; gönderinin tamamı olmayabilir."
REEL_NO_VIDEO = "Paylaşımda video dosyası yok; video izlenmedi."
NO_CAPTION = "Gönderinin açıklama metni alınamadı."
MAX_ATTACHMENTS = 20
QUIET_SECONDS = 5.0              # a seller's messages are answered once they pause this long
SAME_SEND_MS = 3_000             # files with no text, sent this soon after the ad's own files or caption, are its
CHECK_USD, EMBER_USD = 0.002, 0.0005   # counted for a call that fails without reporting its cost
TOO_MANY = f"Bir reklamda en fazla {MAX_ATTACHMENTS} dosyaya bakılır; fazlası alınmadı."
OVER_LIMIT = "Günlük inceleme sınırı doldu; kalan içerik incelenmedi."
LIMIT_REPLY = "Bugünlük sınırımıza ulaştık. Yarın tekrar yazar mısın?"
CHAT_TTL = 60 * 60
MAX_CHATS = 500
MAX_HISTORY = 20
CDN_DOMAINS = ("lookaside.fbsbx.com", "cdninstagram.com", "fbcdn.net")
MEDIA_TYPES = ("image", "video", *SHARE_TYPES)
BANDS = {"publish": "Belirgin bir sorun bulunmadı", "escalate": "Kontrol edilmeli", "fix": "Düzeltilmeli"}
ARTICLES_PATH = Path(__file__).resolve().parents[1] / "data/regulation/articles.json"
log = logging.getLogger(__name__)


class OverLimit(Exception):
    """A limit was reached before anything in the ad was checked."""


@dataclass
class Chat:
    history: list[tuple[str, str]] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    caption: str = ""
    question: str = ""
    evidence: dict[str, str] = field(default_factory=dict)
    discount: dict = field(default_factory=dict)
    record: dict | None = None
    last_result: dict | None = None
    gaps: list[str] = field(default_factory=list)
    requested_slide: int | None = None
    supplements: dict[int, Attachment] = field(default_factory=dict)
    queued_at: float = 0.
    outbox: deque = field(default_factory=deque)
    checked: bool = False
    ad_sent: int = 0                 # send time of the ad's latest file or caption, in ms; other messages don't count
    seen_at: float = 0
    pending: list = field(default_factory=list)   # events waiting for the seller to pause
    arrived: int = 0
    lock: Lock = field(default_factory=Lock)


@dataclass
class Reply:
    bubbles: list[str]
    buttons: list[tuple[str, str]] | None = None

    @property
    def text(self):
        return "\n\n".join(self.bubbles)


@lru_cache(maxsize=1)
def _headings() -> dict[str, str]:
    if not ARTICLES_PATH.exists():
        return {}
    data = json.loads(ARTICLES_PATH.read_text(encoding="utf-8"))
    return {number: " ".join(a["title"].split()) for number, a in data.items()}


def with_heading(article: str) -> str:
    """"Madde 14/1" -> "Madde 14/1 – İndirimli satış reklamları"."""
    m = re.search(r"(\d+(?:/[A-ZÇ](?![a-zçğıöşü]))?)", article)
    heading = _headings().get(m.group(1)) if m else None
    return f"{article} – {heading}" if heading else article


def add_discount(form: dict, new: dict | None) -> dict:
    """`form` with Ember's new discount facts, skipping any the Article 14 form cannot read."""
    form = dict(form)
    for name, value in (new or {}).items():
        if value is None or value == "" or value == []:
            continue
        try:
            if name in ("price_before", "discounted_price", "lowest_price_10d", "discount_percent"):
                value = float(value)
            elif name == "stock_quantity":
                value = int(value)
            elif name == "excluded":
                value = [str(x) for x in value] if isinstance(value, list) else [str(value)]
            D.DiscountForm.from_dict({name: value})
        except (ValueError, TypeError):
            continue
        form[name] = value
    return form


def findings(results: list[dict], caption: str, form: dict, unread: list[str]) -> dict:
    """What `/check` found, in words Ember can use. No probabilities.

    Per rule the most severe result over all images wins, and `yer` says which image it came from.
    `notlar` are the caveats of every rule, passing ones included.
    """
    rules, severity, notes, example = {}, {}, [], None
    for result in results:
        where = result.get("yer")
        if result.get("review_reason") and not result.get("rules"):
            name = result["review_reason"]
            if SEVERITY[result["decision"]] > severity.get(name, -1):
                severity[name] = SEVERITY[result["decision"]]
                entry = {"neden": name, "bant": BANDS[result["decision"]], "yer": where}
                rules[name] = {k: v for k, v in entry.items() if v}
        for r in result.get("rules", []):
            if r.get("note") and r["note"] not in notes:
                notes.append(r["note"])
            if r["decision"] == "publish":
                continue
            checks = r.get("discount", {})
            entry = {"kural": r.get("rule"), "baslik": r.get("title"), "bant": BANDS[r["decision"]], "yer": where,
                     "dayanak": r.get("support"), "aciklama": r.get("explanation"), "duzenleme": r.get("edit"),
                     "neden": r.get("reason") or r.get("review_reason"), "soru": r.get("question"),
                     "maddeler": [with_heading(x) for x in r.get("articles", [])],
                     "eksikler": [c["message"] for c in checks.get("checks", []) if c["ok"] is False],
                     "eksik_bilgi": checks.get("missing", []),
                     "emsaller": r.get("similar_decisions", [])}
            name = r.get("rule")
            if SEVERITY[r["decision"]] > severity.get(name, -1):
                severity[name] = SEVERITY[r["decision"]]
                rules[name] = {k: v for k, v in entry.items() if v}
            fix = r.get("fix") or {}
            if not example and fix.get("recheck", {}).get("passes"):
                example = fix["caption"]
    if not example and form:
        fixed = F.discount_fix(caption, dict(form))
        if fixed and fixed["recheck"]["passes"]:
            example = fixed["caption"]
    decision = overall(r["decision"] for r in results) if results else None
    return {"bant": BANDS[decision] if decision else "İncelenemedi", "bulgular": list(rules.values()),
            "ornek_metin": example, "notlar": notes, "okunamayan": unread,
            "gozlem": next((r["reason"] for res in results for r in res.get("rules", [])
                            if r["decision"] == "publish" and r.get("reason")), None)}


def plain_result(found: dict) -> str:
    """The result without Ember, for when the check ran but the reply could not be written."""
    lines = [found["bant"] + "."]
    ordered = sorted(found.get("bulgular", []), key=lambda r: r.get("bant") != BANDS["fix"])
    for item in ordered[:1]:
        what = next(iter(item.get("eksikler", [])), "") or item.get("aciklama") or item.get("neden")
        if what:
            lines.append(what)
        support = item.get("dayanak") or []
        if support:
            lines.append(f"{support[0]['location']} içinde “{support[0]['quote']}”.")
    if not found.get("bulgular") and found.get("gozlem"):
        lines.append(found["gozlem"])
    return " ".join(lines)


def download(client: httpx.Client, url: str | None, target: Path, limit: int) -> None:
    """Read a bounded attachment from Meta's CDN, including same-provider redirects."""
    deadline = time.monotonic() + 25
    for _ in range(4):
        try:
            parts = urlsplit(url or "")
            host = parts.hostname or ""
            if (parts.scheme != "https" or parts.port not in (None, 443) or parts.username is not None
                    or not any(host == domain or host.endswith("." + domain) for domain in CDN_DOMAINS)):
                raise MediaUnavailable
            with client.stream("GET", url, follow_redirects=False) as response:
                if response.next_request is not None:
                    url = str(response.next_request.url)
                    continue
                response.raise_for_status()
                length = response.headers.get("content-length", "")
                if length.isdecimal() and int(length) > limit:
                    raise MediaUnavailable
                total = 0
                with target.open("wb") as output:
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > limit or time.monotonic() > deadline:
                            raise MediaUnavailable
                        output.write(chunk)
                if total:
                    return
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as exc:
            raise MediaUnavailable from exc
        raise MediaUnavailable
    raise MediaUnavailable


class InstagramChecks:
    def __init__(self, checker: httpx.Client, media: httpx.Client, whisper_model: Path | None = None,
                 ember=voice.reply, quiet: float = QUIET_SECONDS, budget: Budget | None = None,
                 inspector=None, login=None):
        self.checker, self.media = checker, media
        self.inspector = inspector or Inspector(whisper=whisper_model)
        self.login, self.ember, self.quiet = login, ember, quiet
        self.budget = budget or Budget()
        self.chats: OrderedDict[tuple[str, str], Chat] = OrderedDict()
        self.lock = RLock()

    def _chat(self, key):
        with self.lock:
            now = time.monotonic()
            for k, c in list(self.chats.items()):
                if k != key and not c.pending and not c.lock.locked() and (
                        now - c.seen_at > CHAT_TTL or len(self.chats) >= MAX_CHATS and not c.outbox):
                    del self.chats[k]
            chat = self.chats.pop(key, None)
            if chat is None or now - chat.seen_at > CHAT_TTL and not chat.pending and not chat.lock.locked():
                chat = Chat()
            chat.seen_at = now
            self.chats[key] = chat
            return chat

    def add(self, event: Event):
        if event.ticket or not event.from_user or event.is_self or not event.sender:
            return
        if not (event.text or event.attachments or event.is_unsupported or event.quick_reply or event.postback):
            return
        with self.lock:
            chat = self._chat((event.recipient, event.sender))
            chat.pending.append(event)
            chat.arrived += 1
            chat.queued_at = time.monotonic()
            event.ticket = chat.arrived

    def reply(self, event):
        return self.deliver(event, None)

    @staticmethod
    def _typing(graph, sender, on):
        try:
            graph.typing(sender, on)
        except Exception as exc:
            log.info("instagram_typing error=%s", type(exc).__name__)

    @staticmethod
    def _send(graph, sender, chat):
        while chat.outbox:
            message, buttons = chat.outbox[0]
            for attempt in range(2):
                try:
                    graph.send_text(sender, message, buttons)
                    break
                except (GraphError, httpx.TransportError) as exc:
                    if attempt or isinstance(exc, GraphError) and exc.status < 500 and exc.status != 429:
                        raise
                    time.sleep(.25)
            chat.outbox.popleft()  # acknowledge only this Send API operation

    def deliver(self, event, graph, duplicate=False):
        if not duplicate:
            self.add(event)
            if not event.ticket:
                return None
        chat = self._chat((event.recipient, event.sender))
        sent, last_buttons = [], None
        with chat.lock:  # includes the quiet window, review and final Send API acknowledgment
            if not chat.pending and not chat.outbox:
                return None
            if graph:
                self._typing(graph, event.sender, True)
            try:
                if graph:
                    self._send(graph, event.sender, chat)
                while True:
                    with self.lock:
                        if not chat.pending:
                            break
                        wait = chat.queued_at + self.quiet - time.monotonic()
                        if wait <= 0:
                            batch, chat.pending = sorted(chat.pending, key=lambda e: e.timestamp), []
                    if wait > 0:
                        time.sleep(wait)
                        continue
                    for group in self._groups(batch):
                        try:
                            reply = self._turn(chat, group)
                        except Exception as exc:
                            log.warning("instagram_turn error=%s", type(exc).__name__)
                            reply = Reply([voice.FALLBACK])
                        last_buttons = reply.buttons
                        parts = [p for bubble in reply.bubbles for p in split_text(bubble)]
                        sent.extend(parts)
                        if graph:
                            chat.outbox.extend((p, reply.buttons if i == len(parts)-1 else None)
                                               for i, p in enumerate(parts))
                    if graph:
                        self._send(graph, event.sender, chat)
                return Reply(sent, last_buttons) if sent else None
            finally:
                if graph:
                    self._typing(graph, event.sender, False)

    @staticmethod
    def _groups(batch):
        """Keep separate posts in send order; a burst of draft slides and text is one review."""
        group = []
        for event in batch:
            shares = [a for a in event.attachments if a.type in SHARE_TYPES]
            if shares:
                for share in shares:
                    if group and any(e.attachments for e in group):
                        yield group
                        group = []
                    group.append(replace(event, attachments=[share]))
                files = [a for a in event.attachments if a.type not in SHARE_TYPES]
                if files:
                    group.append(replace(event, text="", attachments=files))
            else:
                group.append(event)
        if group:
            yield group

    def _turn(self, chat, events):
        sender = events[0].sender
        key = events[0].recipient, sender
        text = "\n".join(e.text.strip() for e in events if e.text and e.text.strip())
        if not self.budget.take("turn", sender):
            return Reply([LIMIT_REPLY])
        if self.login:
            if text.casefold() == CONNECT.casefold() or any(e.quick_reply == "IG_CONNECT" for e in events):
                return Reply(["İşletme veya içerik üreticisi hesabındaki gönderileri okumama izin vermek için "
                              "Bağlantıyı açıp tek bir profesyonel Instagram hesabı seçebilirsin. " + self.login.begin(key)])
            if text.lower().startswith("bağla "):
                if not self.login.confirm(key, text.split()[-1]):
                    return Reply(["Bu bağlantı kodu geçersiz veya süresi dolmuş."])
                if not any(a.type in SHARE_TYPES for a in chat.attachments):
                    return Reply(["Hesabın bağlandı. İncelemem için bir gönderini paylaşabilirsin."])
                chat.record, chat.checked = None, False
                text = chat.question or "Bağlanan hesaptaki gönderiyi incele."
        media = [a for e in events for a in e.attachments if a.type in MEDIA_TYPES]
        shared = any(a.type in SHARE_TYPES for a in media)
        supplement = chat.requested_slide if len(media) == 1 and not shared and not text else None
        if supplement:
            chat.supplements[supplement] = media[0]
            chat.record, chat.checked, chat.requested_slide = None, False, None
            text = chat.question
        elif media:
            times = [e.timestamp for e in events if e.attachments]
            same = not text and 0 <= min(times)-chat.ad_sent <= SAME_SEND_MS
            if shared or (chat.attachments or chat.caption or chat.last_result) and not same:
                chat.caption, chat.evidence, chat.discount = "", {}, {}
                chat.history, chat.attachments, chat.gaps, chat.last_result = [], [], [], None
                chat.supplements, chat.requested_slide = {}, None
            elif same and any(a.type in SHARE_TYPES for a in chat.attachments):
                chat.gaps = []
            chat.record, chat.checked = None, False
            chat.question = text
            chat.attachments.extend(media)
            if len(chat.attachments) > MAX_ATTACHMENTS:
                chat.attachments = chat.attachments[:MAX_ATTACHMENTS]
                chat.gaps.append(TOO_MANY)
            if shared:
                chat.caption = next((a.title for a in media if a.title), "")
            chat.ad_sent = max(times)
        names = [a.type for e in events for a in e.attachments]
        if any(e.is_unsupported for e in events):
            names.append("desteklenmeyen içerik")
        before = list(chat.history)
        chat.history.append(("satici", " ".join(filter(None, (", ".join(names), text)))))
        step = self._ember(text, names, before, None, self._state(chat))
        if not media and step.get("yeni_gonderi") and step.get("aciklama_mi"):
            chat.attachments, chat.gaps, chat.record, chat.last_result = [], [], None, None
            chat.supplements, chat.requested_slide = {}, None
            chat.caption, chat.discount, chat.evidence, chat.checked = "", {}, {}, False
            before, chat.history = [], [("satici", text)]
        if step.get("yeniden_oku") and chat.attachments:
            chat.record, chat.checked = None, False
        is_shared_post = any(a.type in SHARE_TYPES for a in chat.attachments)
        # A seller may supply a missing caption on a later turn. A message attached to
        # a native share is always kept separate from its published caption.
        caption_input = not shared and (not is_shared_post or not chat.caption)
        if caption_input and step.get("aciklama_mi") and text and text != chat.caption:
            # A caption-only submission after a text-only review starts a fresh draft.
            if not chat.attachments and chat.checked:
                chat.record, chat.discount, chat.evidence, chat.last_result = None, {}, {}, None
                before = []
                chat.history = [("satici", text)]
            chat.caption, chat.checked = text, False
            if chat.record:
                chat.record["gaps"] = [g for g in chat.record["gaps"] if g != NO_CAPTION]
            chat.ad_sent = max(e.timestamp for e in events)
        self._record(chat, step)
        buttons = None
        needs_check = bool(media or (chat.attachments or chat.caption) and (
            step.get("eylem") == "kontrol_et" or not chat.checked or step.get("kanit") or step.get("indirim")))
        followup = chat.last_result and (step.get("sonuca_dayanir") or "?" in text)
        if needs_check:
            try:
                found = self.check(chat, key, text)
            except OverLimit:
                return Reply([OVER_LIMIT])
            chat.checked, chat.last_result = True, found
        if needs_check or followup:
            found = chat.last_result
            step = self._ember(text, names, before, found, self._state(chat))
            bubbles = self._verdict(step, found)
            requested = step.get("istenen_slayt")
            chat.requested_slide = (requested if type(requested) is int and 1 <= requested <= MAX_ATTACHMENTS
                                    and found["okunamayan"] and any("?" in p for p in bubbles) else None)
            if self.login and shared and found["okunamayan"]:
                buttons = [(CONNECT, "IG_CONNECT")]
        else:
            bubbles = step.get("mesajlar") or [step.get("mesaj") or voice.FALLBACK]
        chat.history.append(("bot", "\n\n".join(bubbles)))
        del chat.history[:-MAX_HISTORY]
        return Reply(bubbles, buttons)

    def _ember(self, *args):
        try:
            step = self.ember(*args)
        except Exception:
            step = {"mesaj": voice.FALLBACK, "error": True}
        self.budget.spend(step.get("cost") or (EMBER_USD if "error" in step else 0))
        return step

    @staticmethod
    def _record(chat, step):
        evidence = step.get("kanit") or {}
        if evidence.get("kural") in RULES and str(evidence.get("metin") or "").strip():
            chat.evidence[evidence["kural"]] = str(evidence["metin"]).strip()
        chat.discount = add_discount(chat.discount, step.get("indirim"))

    @staticmethod
    def _state(chat):
        return {"medya": [a.type for a in chat.attachments], "aciklama": chat.caption,
                "incelendi": chat.checked, "beyanlar": dict(chat.evidence), "indirim": dict(chat.discount),
                "son_inceleme": chat.last_result}

    @staticmethod
    def _verdict(step, found):
        gaps = found["okunamayan"]
        parts = step.get("mesajlar") or [step.get("mesaj") or ""]
        if "error" in step or not parts[0]:
            parts = [plain_result(found)]
        if len(parts) > 2 and not (parts[2].endswith("?") and (gaps or any(
                item.get("soru") or item.get("eksik_bilgi") for item in found["bulgular"]))):
            parts = parts[:2]
        source_text = [found.get("aciklama", ""), found.get("ornek_metin") or ""]
        source_text += [o["quote"] for o in found["inceleme"]["observations"]]
        def grounded(message):
            quotes = re.findall(r'["“]([^"”]+)["”]', message)
            return all(any(q.casefold() in source.casefold() for source in source_text) for q in quotes)

        if not grounded(parts[0]):
            parts = [plain_result(found), *parts[1:]]
        body = parts[0].replace(voice.DISCLAIMER, "").strip()
        def exceeds_scope(message):
            return re.search(r"yayınlayabilir|uygundur|tamamında|tamamen uygun|yazmıyor|görünmüyor|"
                             r"belirtilmemiş|hiçbir sorun|kesinlikle|olmadığı|\byok\b", message.casefold())
        if gaps:
            # Scope is decided by the media reader. A partial review can identify a witnessed
            # fact or a computed contradiction, but cannot establish absence from the whole post.
            observations = found["inceleme"]["observations"]
            cited = [o for o in observations if o["quote"].casefold() in body.casefold()]
            visible = [o for o in observations if o["source"] == "visible" and o["verified"]]
            observation = next(iter(cited or visible or observations), None)
            if observation:
                body = f"{observation['location']} içinde “{observation['quote']}” ifadesini okuyabildim."
                if observation["source"] != "visible":
                    body = f"{observation['location']} için kaydedilen ifade “{observation['quote']}”."
            elif found.get("aciklama"):
                body = f"Açıklamada “{found['aciklama'][:100]}” ifadesini okuyabildim."
            else:
                body = "Gönderinin tamamı hakkında karar veremiyorum."
            contradiction = next((m for r in found["bulgular"] for m in r.get("eksikler", [])), None)
            if contradiction:
                body += " " + contradiction
            body = found["kapsam"] + ". " + body
        # A verdict and its qualification travel together even when a later send fails.
        notes = list(dict.fromkeys(gaps + found["notlar"]))
        footer = "\n" + voice.DISCLAIMER
        prefix = (found["kapsam"] + ". ") if gaps else ""
        suffix = ("\n" + "\n".join(notes)) if notes else ""
        if len((body + suffix + footer).encode()) > MAX_TEXT_BYTES:
            # Keep the scope and the most material gap ahead of the model's prose.
            scope_note = (notes[0][:160] + " ") if notes else ""
            body = prefix + scope_note + body.removeprefix(prefix)
            body = split_text(body, MAX_TEXT_BYTES-len(footer.encode())-4)[0] + "…"
            suffix = ""
        extra = [p.replace(voice.DISCLAIMER, "").strip() for p in parts[1:3]]
        followups = [split_text(p)[0] for p in extra if p and grounded(p) and not (gaps and exceeds_scope(p))]
        rewrite = found.get("ornek_metin")
        if step.get("ornek_goster") and rewrite and len(rewrite.encode()) <= MAX_TEXT_BYTES:
            followups = [rewrite, *[p for p in followups if p.endswith("?")][:1]]
        elif extra and not followups:
            edit = next((r["duzenleme"] for r in found["bulgular"] if r.get("duzenleme")
                         and grounded(r["duzenleme"]) and not (gaps and exceeds_scope(r["duzenleme"]))), None)
            if edit:
                followups.append(split_text(edit)[0])
        return [body + suffix + footer, *followups]

    def check(self, chat, key, question):
        if not self.budget.take("check", key[1]):
            raise OverLimit
        parts = []
        if (chat.record is None or not chat.caption and not chat.record["observations"] and chat.attachments):
            attachments = chat.attachments
            gaps = list(chat.gaps)
            share = next((a for a in attachments if a.type in SHARE_TYPES), None)
            origin = "paylaşım" if share else "taslak"
            files = [a for a in attachments if a.type not in SHARE_TYPES]
            if share and files:
                attachments = files
                origin = "taslak"
            if share and not files and self.login:
                own = self.login.resolve(key, share)
                if own:
                    if own.caption is not None:
                        chat.caption = own.caption
                    gaps.extend(own.gaps)
                    if own.assets:
                        attachments = own.assets
                        origin = "bağlı hesap"
            if share and not chat.caption:
                gaps.append(NO_CAPTION)
            with TemporaryDirectory(prefix="instagram-check-") as folder:
                assets, size = [], 0
                indexed = dict(enumerate(attachments, 1))
                indexed.update(chat.supplements)
                if len(indexed) < max(indexed, default=0):
                    gaps.append("Ara slaytların tamamı alınamadı.")
                for i, item in sorted(indexed.items()):
                    path = Path(folder) / f"asset-{i}"
                    for url in item.candidates():
                        try:
                            download(self.media, url, path, min(MAX_IMAGE_BYTES if item.type == "image" else
                                                               MAX_VIDEO_BYTES, MAX_VIDEO_BYTES - size))
                            asset = Asset.read(i, path, preview=item.type in SHARE_TYPES)
                            if asset.kind == "video":
                                asset.preview = False
                            elif item.type == "video" and asset.kind == "image":
                                asset.preview = True
                                gaps.append(REEL_NO_VIDEO)
                            assets.append(asset)
                            size += path.stat().st_size
                            if asset.preview and asset.kind == "image":
                                gaps.append(PREVIEW_ONLY)
                                if item.type in ("reel", "ig_reel"):
                                    gaps.append(REEL_NO_VIDEO)
                            break
                        except (MediaUnavailable, OSError, ValueError, Image.DecompressionBombError):
                            continue
                    else:
                        gaps.append(f"{i}. dosya okunamadı.")
                if not assets:
                    gaps.insert(0, "Yalnızca açıklama metni incelendi." if chat.caption else "Gönderi içeriği alınamadı.")
                chat.record, parts, cost = self.inspector.read(assets, chat.caption, question, gaps)
                for entry in chat.record["coverage"]:
                    entry["origin"] = "satıcının ilettiği slayt" if entry["asset"] in chat.supplements else origin
                self.budget.spend(cost)
        record = chat.record
        payload = {"text": chat.caption, "instagram_post": {"record": record, "parts": parts, "question": question},
                   "medium": "Instagram", "discount": chat.discount or None, "evidence": chat.evidence}
        results = []
        if chat.caption or record["observations"] or parts:
            try:
                response = self.checker.post("check", json=payload)
                response.raise_for_status()
                result = response.json()
                if result["decision"] not in BANDS:
                    raise ValueError("Unexpected checker decision")
            except Exception:
                self.budget.spend(CHECK_USD)
                raise
            self.budget.spend(result.get("cost_usd"))
            results.append(result)
        visible = [o["quote"] for o in record["observations"] if o["source"] == "visible" and o.get("verified")]
        gaps = record["gaps"]
        found = findings(results, chat.caption, chat.discount if not gaps and not visible else {}, gaps)
        found["notlar"] = ["Bu kanaldaki son 10 günün en düşük fiyatı doğrulanmadı."
                           if n == D.UNVERIFIED_PRICE else n for n in found["notlar"]]
        found["inceleme"] = record
        found["kapsam"] = ("Yalnızca açıklama metnini inceleyebildim" if chat.caption and not record["observations"] and not any(
            c["mode"] != "okunamadı" for c in record["coverage"]) else
            "Değerlendirmem görebildiğim bölümle sınırlı" if gaps else "Gönderilen içerik")
        if gaps and found["bant"] == BANDS["publish"]:
            found["bant"] = BANDS["escalate"]
        found["aciklama"] = chat.caption
        return found
