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

PENDING_REQ = {}         # req_id -> {"user_id": int, "chat_id": int, "query": str, "ts": float}
REQ_BY_QUERY = {}        # norm_query -> list[req_id]
REQ_LOCK = threading.Lock()


def _norm_q(q: str) -> str:
    return " ".join((q or "").lower().split())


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
    nq = _norm_q(query)

    with REQ_LOCK:
        PENDING_REQ[req_id] = {
            "user_id": m.from_user.id,
            "chat_id": m.chat.id,
            "query": query,
            "ts": time.time(),
        }
        REQ_BY_QUERY.setdefault(nq, []).append(req_id)

    # Group mein sirf movie/series ka clean naam — dost ke bot ke trigger ke liye
    bot.send_message(PRIVATE_GROUP_ID, query)
    bot.reply_to(m, f"✅ Request received (<code>{req_id}</code>). Preparing your files...")


@bot.message_handler(commands=["reqs"])
def cmd_reqs(m):
    if ADMIN_ID and m.from_user.id != ADMIN_ID:
        return
    with REQ_LOCK:
        items = list(PENDING_REQ.items())[-10:]
    if not items:
        bot.reply_to(m, "No pending requests.")
        return
    lines = [f"<code>{rid}</code> → <b>{d['query']}</b>" for rid, d in reversed(items)]
    bot.reply_to(m, "📋 <b>Recent Requests</b>\n" + "\n".join(lines))


@bot.message_handler(commands=["deliver"])
def cmd_deliver(m):
    if ADMIN_ID and m.from_user.id != ADMIN_ID:
        return
    if not m.reply_to_message:
        bot.reply_to(m, "Reply to the file/message in group with: <code>/deliver req_id</code> (or <code>/deliver movie name</code>)")
        return

    parts = (m.text or "").split(maxsplit=1)
    req = None
    req_id = ""

    with REQ_LOCK:
        if len(parts) >= 2:
            key = parts[1].strip()
            if key in PENDING_REQ:
                req_id = key
                req = PENDING_REQ[key]
            else:
                q_ids = REQ_BY_QUERY.get(_norm_q(key)) or []
                if q_ids:
                    req_id = q_ids[-1]
                    req = PENDING_REQ.get(req_id)
        else:
            # Fallback: latest pending request
            if PENDING_REQ:
                req_id = next(reversed(PENDING_REQ))
                req = PENDING_REQ[req_id]

    if not req:
        bot.reply_to(m, "❌ Request not found.")
        return

    try:
        bot.copy_message(
            chat_id=req["chat_id"],
            from_chat_id=m.chat.id,
            message_id=m.reply_to_message.message_id,
            protect_content=True,
        )
        bot.reply_to(m, f"✅ Delivered <b>{req['query']}</b> (<code>{req_id}</code>).")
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
