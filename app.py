# -*- coding: utf-8 -*-
"""
Akasbi Stream — OBS companion for multi-platform live streaming.

  * Multistream: OBS -> local FFmpeg relay -> Facebook Page + YouTube + any RTMP(S)
  * "Log in with Facebook": creates the live video on your Page and gets the stream key
  * Writes the live title & description from the event poster (Google Gemini, free tier)
  * Pre-flight checklist + "record at the same time" reminder

Author : Mouhssine Akasbi
License: MIT — https://github.com/akasbi17420/akasbi-stream
"""
import base64
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

import requests
from flask import Flask, jsonify, render_template, request

import akasbi_core as core
from akasbi_core import log

APP_NAME = "Akasbi Stream"
VERSION = "1.0.0"
PORT = int(os.environ.get("AKASBI_STREAM_PORT", 8765))
BASE = os.path.dirname(os.path.abspath(__file__))
GRAPH = "https://graph.facebook.com/v26.0"
FB_SCOPES = "pages_show_list,pages_read_engagement,pages_manage_posts,publish_video"
REDIRECT = f"http://localhost:{PORT}/fb/callback"

DEFAULTS = {
    "ui_lang": "ar",
    "obs": {"host": "localhost", "port": 4455, "password": ""},
    "facebook": {"enabled": True, "app_id": "", "app_secret": "", "config_id": "",
                 "user_name": "", "pages": [], "page_id": "", "page_token": ""},
    "gemini": {"api_key": "", "model": ""},
    "destinations": [
        {"name": "YouTube", "enabled": False, "url": "rtmp://a.rtmp.youtube.com/live2", "key": ""},
        {"name": "Custom RTMP", "enabled": False, "url": "", "key": ""},
    ],
    "relay_port": 1935,
    "ffmpeg_path": "",
}


def _legacy(data):
    """One-time import of settings from the earlier 'BathMulti' prototype, if present."""
    import json
    old = os.path.join(os.path.dirname(BASE), "BathMulti", "config.json")
    with open(old, encoding="utf-8") as f:
        o = json.load(f)
    for k in ("obs", "facebook", "gemini", "destinations", "ffmpeg_path"):
        if k in o:
            data[k] = o[k]
    data["relay_port"] = o.get("local_port", 1935)


CFG = core.Config(os.path.join(BASE, "config.json"), DEFAULTS, _legacy)
OBS = core.OBS(lambda: CFG.load()["obs"])
app = Flask(__name__)
core.protect(app, PORT)
STATE = {"ffmpeg": None, "fb_live_id": None, "live_since": None, "targets": []}
LOCK = threading.Lock()
OAUTH = {"state": None}

# Short server messages in the 3 UI languages
MSG = {
    "need_page": {"ar": "سجّل الدخول بفيسبوك واختر صفحة", "fr": "Connectez-vous à Facebook et choisissez une Page",
                  "en": "Log in with Facebook and choose a Page"},
    "need_app": {"ar": "أدخل App ID و App Secret (مرة واحدة)", "fr": "Saisissez l'App ID et l'App Secret (une seule fois)",
                 "en": "Enter the App ID and App Secret (one time)"},
    "no_target": {"ar": "لا توجد أي وجهة مفعّلة", "fr": "Aucune destination activée", "en": "No destination enabled"},
    "already": {"ar": "البث جارٍ بالفعل", "fr": "Direct déjà en cours", "en": "Already live"},
    "live": {"ar": "أنت في البث المباشر ✓", "fr": "Vous êtes en direct ✓", "en": "You are live ✓"},
    "ended": {"ar": "انتهى البث", "fr": "Direct terminé", "en": "Stream ended"},
    "no_ffmpeg": {"ar": "لم يتم العثور على FFmpeg", "fr": "FFmpeg introuvable", "en": "FFmpeg not found"},
    "relay_fail": {"ar": "تعذّر تشغيل FFmpeg — هل المنفذ مستعمل؟", "fr": "FFmpeg n'a pas démarré — port occupé ?",
                   "en": "FFmpeg did not start — is the port in use?"},
    "no_poster": {"ar": "اختر الملصق أولاً", "fr": "Choisissez d'abord l'affiche", "en": "Choose the poster first"},
    "obs_ok": {"ar": "متصل ✓", "fr": "Connecté ✓", "en": "Connected ✓"},
    "login_open": {"ar": "فُتحت نافذة فيسبوك في المتصفح — وافق ثم ارجع", "fr": "Fenêtre Facebook ouverte — validez puis revenez",
                   "en": "Facebook window opened — approve, then come back"},
    "no_pages": {"ar": "لم أجد أي صفحة — اختر الصفحات في نافذة فيسبوك", "fr": "Aucune Page — sélectionnez vos Pages dans la fenêtre Facebook",
                 "en": "No Page found — select your Pages in the Facebook window"},
}


def M(key):
    lang = CFG.load().get("ui_lang", "ar")
    return MSG[key].get(lang) or MSG[key]["en"]


# ------------------------------------------------------------------ Facebook
def fb_err(data):
    er = data.get("error", {})
    msg = er.get("error_user_msg") or er.get("message", str(data))
    return RuntimeError(f"Facebook: {msg} (code {er.get('code')}/{er.get('error_subcode', '-')})")


def fb_create_live(cfg, title, description):
    fb = cfg["facebook"]
    if not fb.get("page_id") or not fb.get("page_token"):
        raise RuntimeError(M("need_page"))
    data = requests.post(f"{GRAPH}/{fb['page_id']}/live_videos", data={
        "status": "LIVE_NOW", "title": title[:254], "description": description,
        "access_token": fb["page_token"]}, timeout=20).json()
    if "error" in data:
        raise fb_err(data)
    log(f"Facebook: live video created ({data['id']})")
    return data["id"], data.get("secure_stream_url") or data.get("stream_url")


def fb_end_live(cfg, live_id):
    try:
        r = requests.post(f"{GRAPH}/{live_id}", data={
            "end_live_video": "true", "access_token": cfg["facebook"]["page_token"]}, timeout=20)
        log("Facebook: live ended " + ("✓" if r.ok else r.text[:150]))
    except Exception as e:
        log(f"Facebook: could not end live: {e}")


def fb_login_url(cfg):
    fb = cfg["facebook"]
    if not fb.get("app_id") or not fb.get("app_secret"):
        raise RuntimeError(M("need_app"))
    OAUTH["state"] = base64.urlsafe_b64encode(os.urandom(12)).decode()
    q = {"client_id": fb["app_id"], "redirect_uri": REDIRECT, "state": OAUTH["state"],
         "response_type": "code", "auth_type": "rerequest"}
    if fb.get("config_id"):
        q["config_id"] = fb["config_id"]
    else:
        q["scope"] = FB_SCOPES
    return "https://www.facebook.com/v26.0/dialog/oauth?" + requests.compat.urlencode(q)


def fb_finish_login(code):
    cfg = CFG.load()
    fb = cfg["facebook"]
    t = requests.get(f"{GRAPH}/oauth/access_token", params={
        "client_id": fb["app_id"], "client_secret": fb["app_secret"],
        "redirect_uri": REDIRECT, "code": code}, timeout=20).json()
    if "error" in t:
        raise fb_err(t)
    # long-lived user token -> Page tokens derived from it do not expire
    ll = requests.get(f"{GRAPH}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": fb["app_id"],
        "client_secret": fb["app_secret"], "fb_exchange_token": t["access_token"]}, timeout=20).json()
    user_token = ll.get("access_token", t["access_token"])
    me = requests.get(f"{GRAPH}/me", params={"fields": "name", "access_token": user_token}, timeout=15).json()
    acc = requests.get(f"{GRAPH}/me/accounts", params={
        "fields": "id,name,access_token", "limit": 100, "access_token": user_token}, timeout=20).json()
    if "error" in acc:
        raise fb_err(acc)
    pages = [{"id": p["id"], "name": p["name"], "token": p["access_token"]}
             for p in acc.get("data", []) if p.get("access_token")]
    if not pages:
        raise RuntimeError(M("no_pages"))
    fb["pages"], fb["user_name"] = pages, me.get("name", "")
    chosen = next((p for p in pages if p["id"] == fb.get("page_id")), pages[0])
    fb["page_id"], fb["page_token"] = chosen["id"], chosen["token"]
    CFG.save(cfg)
    log(f"Facebook: logged in as {fb['user_name']} — {len(pages)} page(s)")
    return fb["user_name"], pages


# ------------------------------------------------------------------ Poster -> description
POSTER_PROMPT = """This is the poster of an event that will be streamed live on Facebook.
Read it carefully (title, organisers, speakers, date, time, place) and write:
1) a short live title (under 100 characters);
2) a post description in the SAME language as the poster (formal Arabic if the poster is Arabic),
   3 to 6 lines: one introductory sentence, speakers and their affiliations if shown,
   date/time/place, an invitation to follow the live, then 3 to 5 relevant hashtags.
Never invent information that is not on the poster.
Answer with JSON only: {"title": "...", "description": "..."}"""


# ------------------------------------------------------------------ FFmpeg relay
def ffmpeg_bin(cfg):
    p = cfg.get("ffmpeg_path") or ""
    if p and os.path.exists(p):
        return p
    local = os.path.join(BASE, "ffmpeg", "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    return local if os.path.exists(local) else shutil.which("ffmpeg")


def hide_keys(text, urls):
    for u in urls:
        tail = u.rsplit("/", 1)[-1]
        if len(tail) > 6:
            text = text.replace(tail, tail[:4] + "••••")
    return text


def start_relay(cfg, urls):
    ff = ffmpeg_bin(cfg)
    if not ff:
        raise RuntimeError(M("no_ffmpeg"))
    port = int(cfg.get("relay_port", 1935))
    slaves = "|".join(f"[f=flv:onfail=ignore:flvflags=no_duration_filesize]{u.replace('|', '%7C')}"
                      for u in urls)
    cmd = [ff, "-hide_banner", "-loglevel", "warning", "-listen", "1",
           "-i", f"rtmp://127.0.0.1:{port}/live/obs", "-map", "0", "-c", "copy", "-f", "tee", slaves]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                         creationflags=flags, text=True, encoding="utf-8", errors="replace")

    def reader():
        for line in p.stderr:
            if line.strip():
                log("FFmpeg: " + hide_keys(line.strip(), urls))
        log(f"FFmpeg: stopped (code={p.wait()})")
    threading.Thread(target=reader, daemon=True).start()
    time.sleep(1.5)
    if p.poll() is not None:
        raise RuntimeError(M("relay_fail"))
    log(f"FFmpeg: waiting for OBS on rtmp://127.0.0.1:{port}/live")
    return p


def cleanup(cfg):
    p = STATE["ffmpeg"]
    if p and p.poll() is None:
        try:
            p.wait(timeout=6)
        except subprocess.TimeoutExpired:
            p.terminate()
    if STATE["fb_live_id"]:
        fb_end_live(cfg, STATE["fb_live_id"])
    STATE.update(ffmpeg=None, fb_live_id=None, live_since=None, targets=[])


# ------------------------------------------------------------------ routes
@app.route("/")
def index():
    return render_template("index.html", version=VERSION, author=core.AUTHOR)


@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    if request.method == "GET":
        return jsonify(CFG.load())
    new, cur = request.get_json() or {}, CFG.load()
    nf, cf = new.setdefault("facebook", {}), cur["facebook"]
    nf["pages"], nf["user_name"] = cf.get("pages", []), cf.get("user_name", "")
    p = next((p for p in nf["pages"] if p["id"] == nf.get("page_id")), None)
    if p:
        nf["page_token"] = p["token"]
    CFG.save(core.Config._merge(DEFAULTS, new))
    return jsonify(ok=True)


@app.route("/api/lang", methods=["POST"])
def api_lang():
    cfg = CFG.load()
    cfg["ui_lang"] = (request.get_json() or {}).get("lang", "ar")
    CFG.save(cfg)
    return jsonify(ok=True)


@app.route("/api/status")
def api_status():
    p = STATE["ffmpeg"]
    return jsonify(boot=core.BOOT_ID, obs=OBS.status(), relay=bool(p and p.poll() is None),
                   live=STATE["live_since"] is not None, live_since=STATE["live_since"],
                   targets=STATE["targets"], log=list(core.LOG)[-80:])


@app.route("/api/test/obs", methods=["POST"])
def api_test_obs():
    try:
        return jsonify(ok=True, msg=f"{M('obs_ok')} OBS {OBS.get_version().obs_version}")
    except Exception as e:
        return jsonify(ok=False, msg=f"OBS: {e}")


@app.route("/api/test/facebook", methods=["POST"])
def api_test_fb():
    fb = CFG.load()["facebook"]
    try:
        r = requests.get(f"{GRAPH}/{fb['page_id']}", params={"fields": "name,followers_count",
                         "access_token": fb["page_token"]}, timeout=15).json()
        if "error" in r:
            raise fb_err(r)
        return jsonify(ok=True, msg=f"{r.get('name')} ✓ ({r.get('followers_count', '?')} followers)")
    except Exception as e:
        return jsonify(ok=False, msg=str(e))


@app.route("/api/fb/login", methods=["POST"])
def api_fb_login():
    try:
        url = fb_login_url(CFG.load())
        webbrowser.open(url)
        return jsonify(ok=True, msg=M("login_open"))
    except Exception as e:
        return jsonify(ok=False, msg=str(e))


@app.route("/fb/callback")
def fb_callback():
    def page(ok, text):
        return render_template("callback.html", ok=ok, text=text, author=core.AUTHOR)
    if request.args.get("error"):
        return page(False, request.args.get("error_description", "cancelled"))
    if not OAUTH["state"] or request.args.get("state") != OAUTH["state"]:
        return page(False, "Invalid request — start again from Akasbi Stream.")
    OAUTH["state"] = None
    try:
        name, pages = fb_finish_login(request.args.get("code", ""))
        return page(True, f"{name} — " + ", ".join(p["name"] for p in pages))
    except Exception as e:
        log(str(e))
        return page(False, str(e))


@app.route("/api/fb/pages")
def api_fb_pages():
    fb = CFG.load()["facebook"]
    return jsonify(user=fb.get("user_name", ""), selected=fb.get("page_id", ""),
                   pages=[{"id": p["id"], "name": p["name"]} for p in fb.get("pages", [])])


@app.route("/api/fb/select", methods=["POST"])
def api_fb_select():
    pid = (request.get_json() or {}).get("id")
    cfg = CFG.load()
    fb = cfg["facebook"]
    p = next((p for p in fb.get("pages", []) if p["id"] == pid), None)
    if not p:
        return jsonify(ok=False, msg="?")
    fb["page_id"], fb["page_token"] = p["id"], p["token"]
    CFG.save(cfg)
    log(f"Facebook: page → {p['name']}")
    return jsonify(ok=True, msg=f"{p['name']} ✓")


@app.route("/api/describe", methods=["POST"])
def api_describe():
    f = request.files.get("poster")
    if not f:
        return jsonify(ok=False, msg=M("no_poster"))
    cfg = CFG.load()
    try:
        data, mime = f.read(), f.mimetype or "image/jpeg"
        part = (data, "application/pdf") if mime == "application/pdf" else core.shrink_image(data, mime)
        res = core.gemini(cfg["gemini"]["api_key"], [part], POSTER_PROMPT, cfg["gemini"].get("model"))
        return jsonify(ok=True, title=res.get("title", ""), description=res.get("description", res.get("_raw", "")))
    except Exception as e:
        return jsonify(ok=False, msg=str(e))


@app.route("/api/golive", methods=["POST"])
def api_golive():
    body = request.get_json() or {}
    cfg = CFG.load()
    with LOCK:
        if STATE["live_since"]:
            return jsonify(ok=False, msg=M("already"))
        urls, names = [], []
        try:
            if cfg["facebook"].get("enabled"):
                lid, url = fb_create_live(cfg, body.get("title", ""), body.get("description", ""))
                STATE["fb_live_id"] = lid
                urls.append(url)
                names.append("Facebook")
            for d in cfg["destinations"]:
                if d.get("enabled") and d.get("url") and d.get("key"):
                    urls.append(d["url"].rstrip("/") + "/" + d["key"].strip())
                    names.append(d["name"])
            if not urls:
                return jsonify(ok=False, msg=M("no_target"))
            STATE["ffmpeg"] = start_relay(cfg, urls)
            port = int(cfg.get("relay_port", 1935))
            OBS.set_stream_service_settings("rtmp_custom", {
                "server": f"rtmp://127.0.0.1:{port}/live", "key": "obs", "use_auth": False})
            OBS.start_stream()
            log("OBS: streaming → " + ", ".join(names))
            if body.get("record") and not OBS.get_record_status().output_active:
                OBS.start_record()
                log("OBS: recording ●")
            STATE["live_since"], STATE["targets"] = time.time(), names
            return jsonify(ok=True, msg=M("live"), targets=names)
        except Exception as e:
            log(f"Error: {e}")
            cleanup(cfg)
            return jsonify(ok=False, msg=str(e))


@app.route("/api/stop", methods=["POST"])
def api_stop():
    body = request.get_json() or {}
    cfg = CFG.load()
    with LOCK:
        try:
            if OBS.get_stream_status().output_active:
                OBS.stop_stream()
            if body.get("stop_record") and OBS.get_record_status().output_active:
                OBS.stop_record()
        except Exception as e:
            log(f"OBS: {e}")
        cleanup(cfg)
    return jsonify(ok=True, msg=M("ended"))


@app.route("/api/record/start", methods=["POST"])
def api_record_start():
    try:
        OBS.start_record()
        log("OBS: recording ●")
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, msg=str(e))


if __name__ == "__main__":
    CFG.load()
    log(f"{APP_NAME} {VERSION} — http://127.0.0.1:{PORT}  ({core.AUTHOR})")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
