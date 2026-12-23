import os
import time
import uuid
import threading
from flask import Flask
import telebot

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PRIVATE_GROUP_ID = int(os.getenv("PRIVATE_GROUP_ID", "-1005669047831"))
ADMIN_ID = int(os.getenv("ADMIN_ID", "0").strip() or "0")
PORT = int(os.getenv("PORT", "10000"))

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required")

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
app = Flask(__name__)

# req_id -> {"user_id": int, "chat_id": int, "query": str, "ts": float}
PENDING_REQ = {}
REQ_LOCK = threading.Lock()


@app.get("/")
def health():
    return "ok", 200


@bot.message_handler(commands=["start"])
def cmd_start(m):
    bot.reply_to(
        m,
        "🎬 <b>Movies Demand Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "Send any <b>Movie</b> or <b>Web Series</b> name to request it.\n"
        "• Source/group names stay hidden\n"
        "• Direct delivery in your DM",
    )


@bot.message_handler(func=lambda m: m.chat.type == "private" and bool(m.text) and not m.text.startswith("/"))
def on_demand(m):
    query = m.text.strip()
    req_id = uuid.uuid4().hex[:8]
    with REQ_LOCK:
        PENDING_REQ[req_id] = {
            "user_id": m.from_user.id,
            "chat_id": m.chat.id,
            "query": query,
            "ts": time.time(),
        }

    bot.send_message(
        PRIVATE_GROUP_ID,
        f"🆕 <b>REQ#{req_id}</b>\n🎬 <b>{query}</b>\n👤 User: <code>{m.from_user.id}</code>",
    )
    bot.reply_to(m, f"✅ Request received (<code>{req_id}</code>). Preparing your files...")


@bot.message_handler(commands=["deliver"])
def cmd_deliver(m):
    if ADMIN_ID and m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2 or not m.reply_to_message:
        bot.reply_to(m, "Reply to the file/message in group with: <code>/deliver req_id</code>")
        return

    req_id = parts[1].strip()
    with REQ_LOCK:
        req = PENDING_REQ.get(req_id)
    if not req:
        bot.reply_to(m, "❌ Request ID not found or expired.")
        return

    try:
        # copy_message keeps group and friend's bot name hidden
        bot.copy_message(
            chat_id=req["chat_id"],
            from_chat_id=m.chat.id,
            message_id=m.reply_to_message.message_id,
            protect_content=True,
        )
        bot.reply_to(m, f"✅ Delivered <code>{req_id}</code> (source hidden).")
    except Exception as e:
        bot.reply_to(m, f"⚠️ Delivery failed: <code>{e}</code>")


def run_bot():
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception:
            time.sleep(3)


if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT)
