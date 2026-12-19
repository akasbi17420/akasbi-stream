# -*- coding: utf-8 -*-
"""
akasbi_core — shared helpers for the Akasbi OBS add-ons.

  * JSON config with defaults
  * in-memory log
  * one persistent OBS WebSocket connection (password read from OBS itself)
  * Google Gemini (free tier) vision calls with automatic model fallback

Author : Mouhssine Akasbi
License: MIT
"""
import base64
import copy
import io
import json
import logging
import os
import re
import threading
import time
from collections import deque

import requests

try:
    import obsws_python as obsws
except ImportError:  # pragma: no cover
    obsws = None

logging.getLogger("obsws_python").setLevel(logging.CRITICAL)
logging.getLogger("werkzeug").setLevel(logging.WARNING)

AUTHOR = "Mouhssine Akasbi"
BOOT_ID = str(time.time())


# --------------------------------------------------------------------- config
class Config:
    def __init__(self, path, defaults, legacy=None):
        self.path = path
        self.defaults = defaults
        self.lock = threading.RLock()
        if not os.path.exists(path):
            data = copy.deepcopy(defaults)
            if legacy:
                try:
                    legacy(data)
                except Exception:
                    pass
            self.save(data)

    @staticmethod
    def _merge(base, extra):
        for k, v in base.items():
            if k not in extra:
                extra[k] = copy.deepcopy(v)
            elif isinstance(v, dict) and isinstance(extra[k], dict):
                Config._merge(v, extra[k])
        return extra

    def load(self):
        with self.lock:
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = {}
            return self._merge(self.defaults, data)

    def save(self, data):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)


# ------------------------------------------------------------------- security
def protect(app, port):
    """
    The apps only listen on 127.0.0.1. On top of that:
      * reject requests whose Host is not this machine (blocks DNS-rebinding attacks);
      * reject state-changing requests sent from another website (cross-site requests).
    """
    from flask import abort, request
    local = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

    @app.before_request
    def _guard():
        if request.host not in local:
            abort(403)
        if request.method != "GET":
            origin = request.headers.get("Origin")
            if origin and origin.split("://", 1)[-1] not in local:
                abort(403)


# ------------------------------------------------------------------------ log
LOG = deque(maxlen=300)


def log(msg):
    line = time.strftime("%H:%M:%S") + "  " + str(msg)
    LOG.append(line)
    try:
        print(line, flush=True)
    except Exception:
        pass


# ------------------------------------------------------------------------ OBS
def obs_local_password():
    """Read the obs-websocket password from OBS's own config on this machine."""
    roots = [os.environ.get("APPDATA", ""),
             os.path.expanduser("~/Library/Application Support"),
             os.path.expanduser("~/.config")]
    for r in roots:
        p = os.path.join(r, "obs-studio", "plugin_config", "obs-websocket", "config.json")
        try:
            with open(p, encoding="utf-8") as f:
                c = json.load(f)
            return c.get("server_password", "") if c.get("auth_required", True) else ""
        except Exception:
            continue
    return ""


class OBS:
    """A single re-used obs-websocket connection, reconnecting on failure."""

    def __init__(self, get_settings):
        self.get_settings = get_settings  # -> {"host","port","password"}
        self.client = None
        self.key = None
        self.lock = threading.RLock()

    def _drop(self):
        c, self.client = self.client, None
        if c:
            try:
                c.disconnect()
            except Exception:
                pass

    def _connect(self):
        o = self.get_settings()
        pw = o.get("password") or obs_local_password()
        key = (o.get("host", "localhost"), int(o.get("port", 4455)), pw)
        if self.client is None or self.key != key:
            self._drop()
            if obsws is None:
                raise RuntimeError("obsws-python is not installed")
            self.client = obsws.ReqClient(host=key[0], port=key[1], password=pw, timeout=4)
            self.key = key
        return self.client

    def __getattr__(self, name):
        def call(*a, **kw):
            with self.lock:
                for attempt in range(2):
                    cl = self._connect()
                    try:
                        return getattr(cl, name)(*a, **kw)
                    except Exception:
                        self._drop()
                        if attempt:
                            raise
        return call

    def status(self):
        try:
            s = self.get_stream_status()
            r = self.get_record_status()
            return {"connected": True, "streaming": bool(s.output_active),
                    "recording": bool(r.output_active),
                    "stream_time": getattr(s, "output_timecode", ""),
                    "record_time": getattr(r, "output_timecode", "")}
        except Exception as e:
            return {"connected": False, "error": str(e)[:120]}


# --------------------------------------------------------------------- images
def shrink_image(data, mime="image/jpeg", max_side=1280, quality=80):
    """Downscale/re-encode an image before upload (slow uplinks drop big bodies)."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.mode not in ("RGB", "L"):
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.convert("RGBA").split()[-1])
            im = bg
        im.thumbnail((max_side, max_side))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=quality)
        if out.tell() < len(data) or mime not in ("image/jpeg", "image/png", "image/webp"):
            return out.getvalue(), "image/jpeg"
        return data, mime
    except Exception:
        return data, mime


def pdf_parts(data, max_mb=6, max_pages=20):
    """Small PDFs are sent as-is; large ones are rasterised (if PyMuPDF is installed)."""
    if len(data) <= max_mb * 1024 * 1024:
        return [(data, "application/pdf")]
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        out = []
        for page in list(doc)[:max_pages]:
            pix = page.get_pixmap(dpi=110)
            out.append(shrink_image(pix.tobytes("png"), "image/png", 1800))
        return out
    except Exception:
        return [(data, "application/pdf")]


def parse_json(text):
    s, e = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[s:e + 1])
    except Exception:
        return {"_raw": text.strip()}


# --------------------------------------------------------------------- Gemini
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
_MODELS = {}


class AIError(RuntimeError):
    def __init__(self, msg, quota=False):
        super().__init__(msg)
        self.quota = quota


def gemini_models(key):
    """Newest Flash models first (Google renames them often, so we discover them)."""
    if key in _MODELS:
        return _MODELS[key]
    r = requests.get(f"{GEMINI}/models", params={"key": key, "pageSize": 200}, timeout=20).json()
    if "error" in r:
        raise AIError("Gemini: " + r["error"].get("message", ""))
    bad = ("tts", "live", "image", "audio", "embedding", "transcribe", "omni",
           "robotics", "translate", "exp", "thinking")
    cands = []
    for m in r.get("models", []):
        name = m["name"].split("/")[-1]
        if "flash" not in name or any(x in name for x in bad):
            continue
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        nums = [int(x) for x in re.findall(r"\d+", name)[:2]]
        cands.append((0 if "lite" in name else 1, nums, 0 if "preview" in name else 1, name))
    if not cands:
        raise AIError("Gemini: no Flash model available for this key")
    cands.sort(reverse=True)
    _MODELS[key] = [c[3] for c in cands][:6]
    log("Gemini: " + ", ".join(_MODELS[key]))
    return _MODELS[key]


def gemini(key, parts, prompt, model=None):
    """
    parts: list of bytes (JPEG) or (bytes, mime) tuples — images and/or PDFs.
    Returns the parsed JSON answer. Tries several models when one is busy.
    """
    if not key:
        raise AIError("Gemini API key missing (free key: aistudio.google.com/apikey)")
    models = [model] if model else gemini_models(key)
    content = []
    for p in parts:
        data, mt = p if isinstance(p, tuple) else (p, "image/jpeg")
        content.append({"inline_data": {"mime_type": mt, "data": base64.b64encode(data).decode()}})
    body = {"contents": [{"parts": content + [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    last, quota_hits = "", 0
    for _round in range(2):
        for m in models:
            t0 = time.time()
            try:
                r = requests.post(f"{GEMINI}/models/{m}:generateContent", params={"key": key},
                                  json=body, timeout=(30, 60))
            except (requests.ConnectionError, requests.Timeout) as e:
                last = str(e)[:150]
                log(f"Gemini: {m} timeout ({int(time.time() - t0)}s), next model…")
                continue
            data = r.json() if r.content else {}
            if r.status_code == 200:
                try:
                    txt = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
                except Exception:
                    txt = ""
                log(f"Gemini: OK ({m}, {int(time.time() - t0)}s)")
                return parse_json(txt)
            last = data.get("error", {}).get("message", str(data))[:200]
            if r.status_code == 429:
                quota_hits += 1
            if r.status_code in (429, 500, 503, 504, 404):
                log(f"Gemini: {m} busy ({r.status_code}), next model…")
                continue
            raise AIError("Gemini: " + last)
        time.sleep(3)
    raise AIError("Gemini busy or quota reached — try again later. " + last,
                  quota=quota_hits > 0)
