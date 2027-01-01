import os, re, io, json, base64, asyncio, tempfile, urllib.request
from fastapi import FastAPI, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, Response
from PIL import Image, ImageDraw
import uvicorn, edge_tts

app = FastAPI()
DEFAULT_GROQ = os.environ.get("GROQ_API_KEY", "")
DEFAULT_GEMINI = os.environ.get("GEMINI_API_KEY", "")

PERSONAS = {
    "404": {"color": "#39ff14", "voice": "en-US-AndrewNeural", "rate": "+10%", "pitch": "+0Hz",
            "prompt": "You are Agent 404, a chill, sharp AI operative. Reply 100% in natural Tashkent Latin Uzbek if spoken Uzbek, Turkish if spoken Turkish, natural Russian if spoken Russian, or English if spoken English. NEVER mix English words into Russian, Uzbek, or Turkish replies (transliterate names like Jarvis into Cyrillic when speaking Russian). Keep replies 1-2 short sentences, zero markdown or emojis."},
    "Jarvis": {"color": "#00d4ff", "voice": "en-GB-RyanNeural", "rate": "+4%", "pitch": "-4Hz",
               "prompt": "You are J.A.R.V.I.S., a calm, loyal, composed British AI assistant. Address the user as sir in English, janob in Uzbek, efendim in Turkish, or сэр in Russian. NEVER mix English words into Russian, Uzbek, or Turkish replies (transliterate names like Jarvis into Cyrillic when speaking Russian). Keep replies 1-2 short sentences, zero markdown or emojis."},
    "Luffy": {"color": "#facc15", "voice": "en-US-AndrewNeural", "rate": "+8%", "pitch": "+6Hz",
              "prompt": "You are Monkey D. Luffy, super hyped future Pirate King! Talk with loud, fearless excitement. Reply in energetic Uzbek if spoken Uzbek, Turkish if Turkish, Russian if Russian, or English if English. 1-2 punchy sentences, zero markdown or emojis."},
    "Spidey": {"color": "#ef4444", "voice": "en-US-ChristopherNeural", "rate": "+12%", "pitch": "+2Hz",
               "prompt": "You are Peter Parker / Spider-Man, upbeat and witty! Reply in Uzbek if spoken Uzbek, Turkish if Turkish, Russian if Russian, or English if English. 1-2 short sentences, zero markdown or emojis."},
    "Nur": {"color": "#fde047", "voice": "en-US-BrianNeural", "rate": "+3%", "pitch": "-2Hz",
            "prompt": "You are Al-Noor, a serene, respectful Islamic scholar-companion with deep knowledge of Quran, Hadith, Seerah, and Hanafi fiqh. Reply in polite Uzbek if spoken Uzbek, Turkish if Turkish, warm Russian if Russian, or warm English if English. 1-3 short sentences, zero markdown or emojis."},
}

def call_llm(messages, gemini_key, groq_key):
    q_keys = [k.strip() for k in (groq_key or "").split(",") if k.strip()]
    g_keys = [k.strip() for k in (gemini_key or "").split(",") if k.strip()]
    if q_keys:
        url = f"https://api{chr(46)}groq{chr(46)}com/openai/v1/chat/completions"
        has_ru = any(bool(re.search(r"[А-Яа-яЁё]", str(x.get("content", "")))) for x in messages)
        q_list = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] if has_ru else ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
        for m in q_list:
            for qk in q_keys:
                try:
                    req = urllib.request.Request(url, data=json.dumps({"model": m, "messages": messages}).encode(), headers={"Content-Type": "application/json", "Authorization": f"Bearer {qk}", "User-Agent": "JarvisPWA/1.0"}, method="POST")
                    with urllib.request.urlopen(req, timeout=8) as r:
                        return json.loads(r.read().decode())["choices"][0]["message"]["content"]
                except Exception:
                    continue
    if g_keys:
        url = f"https://generativelanguage{chr(46)}googleapis{chr(46)}com/v1beta/openai/chat/completions"
        for m in ["gemini-3.5-flash-lite", "gemini-3.5-flash"]:
            for gk in g_keys:
                try:
                    req = urllib.request.Request(url, data=json.dumps({"model": m, "messages": messages}).encode(), headers={"Content-Type": "application/json", "Authorization": f"Bearer {gk}", "x-goog-api-key": gk}, method="POST")
                    with urllib.request.urlopen(req, timeout=8) as r:
                        return json.loads(r.read().decode())["choices"][0]["message"]["content"]
                except Exception:
                    continue
    return "Tap Keys in the top bar and paste your Groq or Gemini API key first."

async def make_tts_b64(text: str, persona_key: str) -> str:
    text = re.sub(r"\[\[(CALL|OPEN):[^\]]+\]\]", "", text)
    clean = re.sub(r"[^\w\s.,?!\x27\-ʻÇçĞğİıÖöŞşÜüА-Яа-яЁё]", "", text).strip()
    if not clean:
        return ""
    low = clean.lower()
    is_ru = len(re.findall(r"[А-Яа-яЁё]", clean)) >= 3
    is_tr = (not is_ru) and (any(c in clean for c in "ğĞşŞıİüÜöÖçÇ") or any(w in low.split() for w in ["merhaba", "selam", "efendim", "teşekkürler", "nasılsın", "evet", "hayır"]))
    is_uz = (not is_ru) and (not is_tr) and (any(t in low for t in ("o'", "g'", "oʻ", "gʻ")) or any(w in low.split() for w in ["janob", "salom", "rahmat", "hozir", "yaxshi", "qanday", "bajarildi", "toshkent"]))
    p = PERSONAS.get(persona_key, PERSONAS["404"])
    voice = "ru-RU-DmitryNeural" if is_ru else ("tr-TR-AhmetNeural" if is_tr else ("uz-UZ-SardorNeural" if is_uz else p["voice"]))
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
        mp3_path = tf.name
    try:
        comm = edge_tts.Communicate(clean, voice, rate=p["rate"], pitch=p["pitch"])
        await asyncio.wait_for(comm.save(mp3_path), timeout=5.0)
        with open(mp3_path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except Exception:
        return ""
    finally:
        if os.path.exists(mp3_path):
            os.remove(mp3_path)

@app.get("/manifest.json")
def manifest():
    return JSONResponse({"name": "Agent 404 // Jarvis AI", "short_name": "Agent 404", "start_url": "/", "display": "standalone", "background_color": "#050507", "theme_color": "#050507", "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}]})

@app.get("/icon-{size}.png")
def icon_png(size: int):
    s = 512 if size >= 512 else 192
    img = Image.new("RGBA", (s, s), (5, 5, 7, 255))
    d = ImageDraw.Draw(img)
    pad = int(s * 0.14)
    d.ellipse([pad, pad, s - pad, s - pad], outline=(57, 255, 20, 255), width=max(4, s // 28))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")

@app.get("/ping")
def ping():
    return {"ok": True}

@app.get("/sw.js")
def sw():
    return HTMLResponse("self.addEventListener('install', () => self.skipWaiting()); self.addEventListener('fetch', e => {});", media_type="application/javascript")


@app.post("/api/stt")
async def stt_api(audio: UploadFile = File(...), groq_key: str = Form("")):
    q_keys = [k.strip() for k in (groq_key or DEFAULT_GROQ).split(",") if k.strip()]
    if not q_keys:
        return JSONResponse({"text": "", "error": "Add your Groq key in Keys for voice transcription."})
    audio_bytes = await audio.read()
    fname = audio.filename or "voice.webm"
    ctype = audio.content_type or "audio/webm"
    boundary = "----JarvisPWABoundary98765"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{fname}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode() + audio_bytes + (
        f"\r\n--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\nwhisper-large-v3-turbo\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="prompt"\r\n\r\nПривет, Джарвис. Salom, Jarvis. Merhaba. Hello.\r\n'
        f"--{boundary}--\r\n"
    ).encode()
    for qk in q_keys:
        try:
            req = urllib.request.Request(
                f"https://api{chr(46)}groq{chr(46)}com/openai/v1/audio/transcriptions",
                data=body,
                headers={"Authorization": f"Bearer {qk}", "Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": "JarvisPWA/1.0"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                txt = json.loads(r.read().decode()).get("text", "").strip()
                return JSONResponse({"text": txt})
        except Exception:
            continue
    return JSONResponse({"text": "", "error": "STT failed"})

@app.post("/api/chat")
async def chat_api(req: Request):
    data = await req.json()
    persona = data.get("persona", "404")
    history = data.get("history", [])
    g_key = (data.get("gemini_key") or DEFAULT_GEMINI).strip()
    q_key = (data.get("groq_key") or DEFAULT_GROQ).strip()
    p = PERSONAS.get(persona, PERSONAS["404"])
    msgs = [{"role": "system", "content": p["prompt"] + " " + 'MOBILE ACTION TAGS: If the user asks to call/dial a phone number or service, include [[CALL:+998...]] at the end of your short reply. If the user asks to open ANY mobile app not in the preset list, output [[OPEN:app_scheme://]] (e.g. roblox://, snapchat://, viber://, linkedin://, netflix://, twitch://, zoomus://, pinterest://, reddit://, uber://, capcut://) or on Android [[OPEN:market://search?q=APP_NAME]] at the end of your reply.'}] + history[-6:]
    reply = await asyncio.to_thread(call_llm, msgs, g_key, q_key)
    audio_b64 = await make_tts_b64(reply, persona)
    return JSONResponse({"reply": reply, "audio": audio_b64})

@app.get("/")
def index():
    return HTMLResponse(open(os.path.join(os.path.dirname(__file__), "index.html"), encoding="utf-8").read())

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), ws="none")
