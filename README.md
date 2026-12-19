# Akasbi Stream

**Multi-platform live streaming companion for OBS Studio** — stream to a Facebook Page, YouTube and any RTMP(S) server at the same time, let AI write your live description from the event poster, and never forget to record.

[العربية](#العربية) · [Français](#français) · [English](#english)

![Akasbi Stream — live tab](docs/screenshot-live-ar.png)

> Designed by **Mouhssine Akasbi**.
> Free & open source under the MIT license.

---

## English

### Features
- **Multistream** – OBS sends one stream to a local FFmpeg relay, which forwards it to Facebook, YouTube and any other RTMP/RTMPS destination. If one platform drops, the others keep going.
- **Log in with Facebook** – choose one of your Pages from a list; the app creates the live video, gets the stream key and publishes your title/description automatically. Page tokens do not expire.
- **AI description from the poster** – drop the event poster (image or PDF); Google Gemini (free tier) writes a title and a post in the poster's own language (Arabic, French, English…).
- **Pre-flight checklist** – "record at the same time" is ticked by default; a red banner appears if you are live without recording.
- **Inside OBS** – runs as a dock panel; an OBS script starts the app automatically with OBS.
- **3 languages** – العربية / Français / English.

```
OBS ──► FFmpeg (your computer) ──┬──► Facebook Page (stream key fetched automatically)
                                  ├──► YouTube
                                  └──► any RTMP(S) server
```

### Requirements
- OBS Studio 28 or newer (obs-websocket is built in)
- Python 3.10+ (Windows: tick **Add Python to PATH** when installing)
- FFmpeg (Windows: downloaded automatically on first start · macOS: `brew install ffmpeg`)
- A free Gemini API key: <https://aistudio.google.com/apikey> (only for the poster feature)

### Install
1. Download this repository (Code ▸ Download ZIP) and unzip it, e.g. in `Documents/akasbi-stream`.
2. OBS ▸ **Tools ▸ WebSocket Server Settings** ▸ tick **Enable WebSocket server** ▸ Apply.
   (The password is read automatically from OBS — no need to copy it.)
3. OBS ▸ **Tools ▸ Scripts** ▸ **+** ▸ choose `akasbi_stream_obs.lua`.
   The app now starts with OBS (first start installs the libraries — about one minute).
4. OBS ▸ **Docks ▸ Custom Browser Docks** ▸ name `Akasbi Stream`, URL `http://127.0.0.1:8765` ▸ Apply.

You can also start it by hand: `start_windows.bat` (Windows) or `start_mac.command` (macOS/Linux), then open <http://127.0.0.1:8765>.

### Facebook setup (one time)
1. <https://developers.facebook.com> ▸ **My Apps ▸ Create App** (type *Business*), add **Facebook Login for Business**.
2. **App settings ▸ Basic**: copy the **App ID** and **App Secret** into *Settings ▸ Facebook app setup*.
3. Click **Log in with Facebook**, choose **Edit settings** and tick the Pages you want, then pick the Page in the list.
   While the app is in *development mode*, `http://localhost` redirects are allowed automatically.

> Facebook's own rules: a Page/profile must be **at least 60 days old** and the Page needs **100+ followers** to go live. The app shows Facebook's exact message when a live is refused.

### Security & privacy
All keys and tokens stay in `config.json` on your computer (it is in `.gitignore` — never share it). The app only listens on `127.0.0.1`. Posters are sent to Google Gemini only when you click the button; on the free tier Google may use them to improve its products.

**Security notes**
- The app listens on `127.0.0.1:8765` only — it is not reachable from your network.
- Requests coming from other websites (cross-site) or through a foreign host name (DNS-rebinding) are refused.
- Secrets (API keys, App Secret, Page tokens) live only in your local `config.json`, which is excluded by `.gitignore`. Never send this file to anyone.

### Troubleshooting
| Problem | Fix |
|---|---|
| Dock is blank | Docks ▸ untick/tick *Akasbi Stream* (the app may still be starting) |
| "FFmpeg did not start" | another program uses port 1935 → change *Local relay port* |
| Gemini "busy" / 429 | free quota or high demand — the app tries several models; retry later |

---

## العربية

**Akasbi Stream** إضافة مجانية لـ OBS تتيح **البث المباشر على عدة منصات في نفس الوقت** (صفحة فيسبوك، يوتيوب، وأي خادم RTMP)، و**كتابة وصف البث تلقائياً من الملصق** بالذكاء الاصطناعي، مع **تذكير بالتسجيل** حتى لا تنساه.

**المميزات:** تسجيل الدخول بفيسبوك واختيار الصفحة من قائمة · إنشاء البث وجلب مفتاح البث تلقائياً · وصف من الملصق (صورة أو PDF) بلغة الملصق · قائمة تحقق قبل البث وشريط أحمر إذا كنت تبث دون تسجيل · تعمل داخل OBS كلوحة جانبية · ثلاث لغات.

**التثبيت:** حمّل المستودع وفك الضغط ← في OBS: *Outils ▸ Paramètres du serveur WebSocket* وفعّل الخادم ← *Outils ▸ Scripts ▸ +* واختر `akasbi_stream_obs.lua` ← *Docks ▸ Docks Internet personnalisés* بالرابط `http://127.0.0.1:8765`.

**فيسبوك (مرة واحدة):** أنشئ تطبيقاً على developers.facebook.com وانسخ App ID وApp Secret في الإعدادات، ثم اضغط «تسجيل الدخول بفيسبوك» واختر صفحاتك.
تنبيه: فيسبوك يشترط أن يكون عمر الحساب/الصفحة 60 يوماً على الأقل وأن يكون للصفحة 100 متابع على الأقل.

**الأمان:** كل المفاتيح تبقى في ملف `config.json` على جهازك فقط — لا تشاركه.

---

## Français

**Akasbi Stream** est un compagnon gratuit pour OBS : **diffusion simultanée** (Page Facebook, YouTube, tout serveur RTMP), **description du direct rédigée par l'IA à partir de l'affiche**, et **rappel d'enregistrement**.

**Fonctions :** connexion Facebook et choix de la Page · création du direct et récupération de la clé automatiquement · description depuis l'affiche (image ou PDF) dans la langue de l'affiche · check-list avant le direct · intégré à OBS comme dock · interface en 3 langues.

**Installation :** téléchargez et décompressez ← OBS : *Outils ▸ Paramètres du serveur WebSocket* (activer) ← *Outils ▸ Scripts ▸ +* : `akasbi_stream_obs.lua` ← *Docks ▸ Docks Internet personnalisés* : `http://127.0.0.1:8765`.

**Facebook (une fois) :** créez une app sur developers.facebook.com, collez l'App ID et l'App Secret dans les réglages, puis « Se connecter avec Facebook ».
Règles Facebook : compte/Page d'au moins 60 jours et 100 abonnés minimum pour diffuser.

---

## License
MIT © 2026 Mouhssine Akasbi. See [LICENSE](LICENSE).
Companion project: **[Akasbi LowerThirds](https://github.com/akasbi17420/akasbi-lowerthirds)** — AI lower thirds for conferences.
