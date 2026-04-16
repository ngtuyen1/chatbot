from dotenv import load_dotenv
load_dotenv()
from flask import Flask, render_template, request, jsonify, session
from openai import OpenAI
import google.generativeai as genai
import edge_tts
import asyncio
import os
import time
import re
import feedparser

app = Flask(__name__)
app.secret_key = "ultra_secret_key_123"

# 🤖 GEMINI (ONLINE)
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
gemini_model = genai.GenerativeModel("gemini-1.5-flash")

# 🤖 OLLAMA (OFFLINE)
ollama_client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama"
)

# 🧠 SYSTEM PROMPT (rút gọn cho nhanh)
SYSTEM_PROMPT = "Bạn là trợ lý AI cho học sinh. Trả lời ngắn gọn, dễ hiểu."

# 🧠 MEMORY
def get_history():
    if "history" not in session:
        session["history"] = []
    return session["history"]

def save_history(history):
    session["history"] = history[-6:]   # 🔥 giảm để tăng tốc

# 🇻🇳 RSS
RSS_FEEDS = [
    "https://vnexpress.net/rss/tin-moi-nhat.rss",
    "https://tuoitre.vn/rss/tin-moi-nhat.rss",
    "https://vndoc.com/rss/home.rss",
    "https://thanhnien.vn/rss/home.rss"
]

# ⚡ CACHE
news_cache = {"data": "", "time": 0}

def search_web(query):
    try:
        global news_cache

        if time.time() - news_cache["time"] < 300:
            return news_cache["data"]

        results = []
        query = query.lower()

        for url in RSS_FEEDS:
            feed = feedparser.parse(url)

            for entry in feed.entries[:10]:
                title = entry.title.lower()

                if any(word in title for word in query.split()):
                    results.append(f"{entry.title} ({feed.feed.get('title','')})")

        text = "\n".join(results[:5])

        news_cache["data"] = text
        news_cache["time"] = time.time()

        return text

    except Exception as e:
        print("SEARCH ERROR:", e)
        return ""

def is_news_query(text):
    keywords = ["tổng thống", "tin tức", "mới nhất", "hôm nay", "news", "2026"]
    return any(k in text.lower() for k in keywords)

# 🧠 AUTO AI
def get_ai_reply(messages, user_input):
    # 👉 GEMINI
    try:
        prompt = SYSTEM_PROMPT + "\n\n" + user_input
        res = gemini_model.generate_content(prompt)

        if res and res.text:
            print("👉 Gemini")
            return res.text
    except Exception as e:
        print("Gemini lỗi:", e)

    # 👉 OLLAMA fallback
    try:
        res = ollama_client.chat.completions.create(
            model="gemma2:2b",
            messages=messages,
            max_tokens=150
        )
        print("👉 Ollama")
        return res.choices[0].message.content
    except Exception as e:
        print("Ollama lỗi:", e)

    return "Hệ thống đang bận, bạn thử lại sau."

# 🧹 TEXT
def fix_text(text):
    text = re.sub(r'([.,!?])', r'\1 ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def clean_tts_text(text):
    text = re.sub(r'[^\w\sÀ-Ỹà-ỹ.,!?-]', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

# 🔊 TTS (có thể tắt để tăng tốc)
def create_voice(text, filename):
    voice = "vi-VN-HoaiMyNeural"

    async def run():
        communicate = edge_tts.Communicate(text, voice=voice)
        await communicate.save(os.path.join("static", filename))

    asyncio.run(run())

# 🏠 HOME
@app.route("/")
def home():
    return render_template("index.html")

# 💬 CHAT
@app.route("/chat", methods=["POST"])
def chat():
    data = request.json
    user_input = data.get("message", "")
    voice_enabled = data.get("voice_enabled", False)  # 🔥 mặc định tắt

    history = get_history()

    web_info = ""
    if len(user_input) > 10 and is_news_query(user_input):
        web_info = search_web(user_input)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if web_info:
        messages.append({"role": "system", "content": f"Tin mới:\n{web_info}"})

    messages.extend(history)
    messages.append({"role": "user", "content": user_input})

    # 🚀 AI
    reply = get_ai_reply(messages, user_input)
    reply = fix_text(reply)

    # 🧠 memory
    history.append({"role": "user", "content": user_input})
    history.append({"role": "assistant", "content": reply})
    save_history(history)

    # 🔊 voice (optional)
    audio_url = ""
    if voice_enabled:
        filename = f"voice_{int(time.time()*1000)}.mp3"
        clean = clean_tts_text(reply)
        create_voice(clean, filename)
        audio_url = f"/static/{filename}"

    return jsonify({
        "reply": reply,
        "audio": audio_url
    })

# 🚀 RUN
if __name__ == "__main__":
    if not os.path.exists("static"):
        os.makedirs("static")

port = int(os.environ.get("PORT", 5000))
app.run(host="0.0.0.0", port=port, debug=False)