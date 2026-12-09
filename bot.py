import io
import json
import logging
import os
import re
from datetime import datetime, timezone

import requests
from openai import OpenAI
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("readers-odyssey")

def required(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value

OPENAI_KEY = required("OPENAI_API_KEY")
BOT_TOKEN = required("TELEGRAM_BOT_TOKEN")
MONGO_URI = required("MONGODB_URI")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-1003302064648")
TEXT_MODEL = os.getenv("OPENAI_MODEL", "gpt-6.2-astra")
IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare")
CHANNEL = "Reader's Odyssey | Horror & Mystery"

ai = OpenAI(api_key=OPENAI_KEY)
mongo = MongoClient(MONGO_URI, serverSelectionTimeoutMS=15000)
db = mongo[os.getenv("MONGODB_DATABASE", "readers_odyssey")]
history = db["published_history"]
history.create_index([("event_key", ASCENDING)], unique=True)

def tg(method, **kwargs):
    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
        data=kwargs, timeout=90
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API error: {payload}")
    return payload["result"]

def create_article():
    recent = list(history.find({}, {"_id": 0, "event_key": 1, "title": 1})
                   .sort("created_at", -1).limit(100))
    prompt = f"""
You are an editorial researcher for {CHANNEL}.
Create one new, fact-checked true dark-history story in natural Burmese.
Do not repeat any event in this list: {json.dumps(recent, ensure_ascii=False)}.
Also avoid these previous topics: Great Molasses Flood, Mary Celeste,
Dancing Plague of 1518, Radium Girls, Franklin Expedition, Tunguska Event,
Great Smog of London.
Use web search to verify dates, names and claims from reliable sources.
Clearly label theories as theories. Do not invent quotations or facts.
Return only valid JSON with keys:
event_key (unique lowercase ASCII slug), title (Burmese),
body (Burmese, 350-550 words, readable paragraphs),
image_title (English, max 6 words),
image_prompt (visual scene description, no lettering),
sources (at least 2 full URLs), hashtags (array).
"""
    response = ai.responses.create(
        model=TEXT_MODEL,
        tools=[{"type": "web_search"}],
        input=prompt
    )
    raw = response.output_text.strip()
    raw = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw, flags=re.I)
    data = json.loads(raw)
    for key in ("event_key", "title", "body", "image_title", "image_prompt", "sources", "hashtags"):
        if not data.get(key):
            raise ValueError(f"Missing generated field: {key}")
    if len(data["sources"]) < 2:
        raise ValueError("Research output must contain at least two sources")
    return data

def create_cover(prompt, title):
    result = ai.images.generate(
        model=IMAGE_MODEL,
        prompt=(
            "Vertical 4:5 cinematic historical mystery cover, realistic editorial "
            "photography, dramatic atmosphere, deep black and crimson palette. "
            f"Include exact readable English title: {title}. "
            "Include exact watermark: Reader's Odyssey. No other text. " + prompt
        ),
        size="1024x1536"
    )
    import base64
    return base64.b64decode(result.data[0].b64_json)

def publish():
    article = create_article()
    key = article["event_key"].strip().lower()
    try:
        history.insert_one({
            "event_key": key, "title": article["title"],
            "status": "preparing", "created_at": datetime.now(timezone.utc)
        })
    except DuplicateKeyError:
        log.warning("Duplicate event skipped: %s", key)
        return

    try:
        image_bytes = create_cover(article["image_prompt"], article["image_title"])
        caption = (
            f"<b>{article['title']}</b>\n\n{article['body']}\n\n"
            "<b>Sources:</b>\n" +
            "\n".join(f"• {u}" for u in article["sources"][:4]) +
            "\n\n" + " ".join(article["hashtags"])
        )
        # Telegram photo caption limit is 1024 characters.
        short_caption = caption if len(caption) <= 1024 else caption[:1000] + "…"
        tg("sendPhoto", chat_id=CHAT_ID,
           photo=("cover.png", io.BytesIO(image_bytes)),
           caption=short_caption, parse_mode="HTML")
        if len(caption) > 1024:
            tg("sendMessage", chat_id=CHAT_ID, text=caption[1000:],
               disable_web_page_preview=True)
        history.update_one({"event_key": key}, {"$set": {
            "status": "published", "published_at": datetime.now(timezone.utc)
        }})
        log.info("Published %s", key)
    except Exception:
        history.update_one({"event_key": key}, {"$set": {"status": "failed"}})
        raise

if __name__ == "__main__":
    if os.getenv("CHECK_CONNECTIONS") == "1":
        mongo.admin.command("ping")
        log.info("MongoDB connected; Telegram bot: %s", tg("getMe")["username"])
    else:
        publish()
