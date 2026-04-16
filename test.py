from flask import Flask, render_template, request, jsonify
from openai import OpenAI
import edge_tts
import asyncio
import os
import time
import re

app = Flask(__name__)

# 👉 Ollama
client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama"
)

SYSTEM_PROMPT = """
Bạn là một bạn học sinh nam tiểu học.

QUAN TRỌNG:
- LUÔN viết tiếng Việt có dấu cách đầy đủ giữa các từ.
- KHÔNG dùng emoji hoặc ký tự đặc biệt.
- Không viết dính chữ.
- Trả lời dễ hiểu, ngắn gọn.
- Xưng "mình", gọi "bạn".
"""


# 🔧 FIX CHỮ BỊ DÍNH
def fix_text(text):
    text = re.sub(r'([.,!?])', r'\1 ', text)
    text = re.sub(r'([a-zàáạảãâầấậẩẫăằắặẳẵđ])([A-Z])', r'\1 \2', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


# 🎤 CLEAN TEXT CHO TTS (QUAN TRỌNG NHẤT)
def clean_tts_text(text):
    # bỏ emoji + icon + ký tự lạ
    text = re.sub(r'[^\w\sÀ-Ỹà-ỹ.,!?-]', '', text)

    # bỏ khoảng trắng dư
    text = re.sub(r'\s+', ' ', text)

    return text.strip()


# 🎤 TẠO GIỌNG NÓI
def create_voice(text, voice_type, filename):
    if voice_type == "male":
        voice = "vi-VN-NamMinhNeural"
        rate = "+10%"
        pitch = "+5Hz"

    elif voice_type == "female":
        voice = "vi-VN-HoaiMyNeural"
        rate = "+5%"
        pitch = "+0Hz"

    else:
        voice = "vi-VN-HoaiMyNeural"
        rate = "+20%"
        pitch = "+10Hz"

    path = os.path.join("static", filename)

    async def run():
        communicate = edge_tts.Communicate(
            text,
            voice=voice,
            rate=rate,
            pitch=pitch
        )
        await communicate.save(path)

    asyncio.run(run())


# 🏠 HOME
@app.route("/")
def home():
    return render_template("index.html")


# 💬 CHAT API
@app.route("/chat", methods=["POST"])
def chat():
    try:
        data = request.json
        user_input = data.get("message", "")
        voice_type = data.get("voice", "student")

        # 🤖 AI
        response = client.chat.completions.create(
            model="gemma2:2b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_input}
            ]
        )

        reply = response.choices[0].message.content

        # 🔧 fix chữ
        reply = fix_text(reply)

        # 🎤 clean trước khi đọc
        tts_text = clean_tts_text(reply)

        # 🎧 file audio
        filename = f"voice_{int(time.time()*1000)}.mp3"

        create_voice(tts_text, voice_type, filename)

        return jsonify({
            "reply": reply,
            "audio": f"/static/{filename}"
        })

    except Exception as e:
        print("❌ Lỗi chatbot:", e)
        return jsonify({
            "reply": "Mình bị lỗi rồi 😅 bạn thử lại nhé!",
            "audio": ""
        })


# 🚀 RUN
if __name__ == "__main__":
    if not os.path.exists("static"):
        os.makedirs("static")

    app.run(host="0.0.0.0", port=5000, debug=True)