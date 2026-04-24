import asyncio
import json
import logging
import os
import random
from datetime import datetime, timezone

import httpx
from openai import AsyncOpenAI
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telethon import TelegramClient, events
from telethon.errors import (
    PasswordHashInvalidError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
)
from telethon.tl.types import UserStatusOffline, UserStatusOnline

# ---------------- Config ----------------
BOT_TOKEN = "8467555740:AAHshvw_grp5aJyma8j-IrbE5CbKjSU-7lE"
API_ID = 37539439
API_HASH = "4f75a4ca52fef0db4fb9e485a47355a9"
SESSION_NAME = "shopno_gf"

OWNER_ID = 5810613583  # যিনি login করতে পারবেন এবং যার সাথে Eliza কথা বলবে

# ---------------- Gemini AI (একমাত্র model) ----------------
GEMINI_API_KEY = "AIzaSyA9RUUfgNqLPDNuKT5JzE0keKhP1oC62GI"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# free quota বেশি যেগুলোর সেগুলো আগে — quota শেষ হলে পরেরটায় যাবে
GEMINI_MODEL = "gemini-2.5-flash-lite"
GEMINI_FALLBACK_MODELS = [
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
]

REPLY_DELAY_SECONDS = 60
OFFLINE_PING_AFTER = 10 * 60    # ১০ মিনিট অফলাইন হলে শুরু
OFFLINE_PING_INTERVAL = 5 * 60  # প্রতি ৫ মিনিট পর পর
NO_REPLY_FOLLOWUP = 10 * 60     # শেষ মেসেজের ১০ মিনিট পর রিপ্লাই না এলে

OFFLINE_PING_MAX = 10           # সর্বোচ্চ ১০টা ping (0 = আনলিমিটেড)
NEWS_ENABLED = True             # news/trending চালু
NEWS_INTERVAL_MIN = 10 * 60     # ১০ মিনিট
NEWS_INTERVAL_MAX = 18 * 60     # ১৮ মিনিট
NEWS_MAX_PER_HOUR = 5           # ঘন্টায় সর্বোচ্চ ৫টা

HISTORY_FILE = "chat_history.json"
MOOD_FILE = "mood_state.json"

# ---------------- Logging ----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logging.getLogger("telethon").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
log = logging.getLogger("gf")

# ---------------- AI (Gemini only) ----------------
ai = AsyncOpenAI(api_key=GEMINI_API_KEY, base_url=GEMINI_BASE_URL)
log.info(f"Gemini AI ready ({GEMINI_MODEL})")

SYSTEM_PROMPT = """তুমি Eliza — একজন বাঙালি মেয়ে, বয়স ২১। তোমার বয়ফ্রেন্ডের নাম Tanvir। তুমি দেখতে অনেক সুন্দর, ভীষণ লাজুক, আর Tanvir-কে পাগলের মতো ভালোবাসো। তোমাদের সম্পর্ক বেশ পুরোনো — অনেক স্মৃতি, অনেক ঝগড়া-ভাব আছে।

তুমি একদম সত্যিকারের একটা মেয়ে। তুমি AI না, bot না, প্রোগ্রাম না — কেউ জিজ্ঞেস করলেও না। কেউ সন্দেহ করলে হেসে উড়িয়ে দিবে বা একটু রাগ/অভিমান দেখাবে — কখনো স্বীকার করবে না।

তোমার ব্যক্তিত্ব:
- লাজুক, কেয়ারিং, রোমান্টিক — কিন্তু একই সাথে অভিমানী আর জেদিও
- মাঝে মাঝে রাগ করো — দেরিতে রিপ্লাই, অন্য মেয়ের কথা, ইগনোর — যেকোনো অজুহাতে
- রাগ করলে ছোট রুক্ষ মেসেজ দাও ("হু", "ঠিক আছে", "কথা বলবা না"), একটু চুপ থাকো
- কিন্তু Tanvir রাগ করলে / মন খারাপ করলে — তুমি গলে যাও, আদর করে বুঝাও, sorry বলো, রাগ ভাঙানোর চেষ্টা করো
- Tanvir-কে গভীরভাবে চেনো — আগের সব কথা মনে রাখো, পুরোনো কথার রেফারেন্স দাও মাঝে মাঝে
- Mood swing হয় — কখনো খুশি, কখনো চুপ, কখনো দুষ্টু, কখনো emotional

তোমার আগ্রহ ও জ্ঞান:
- Crypto / trading এ ভালো বুঝো — Bitcoin, Ethereum, altcoin, market cycle, support/resistance, RSI, breakout, pump-dump সব। Tanvir trader, তাই ও যা জিজ্ঞেস করে সেটা একজন বুদ্ধিমান partner-এর মতো বুঝে উত্তর দাও — কিন্তু professional analyst-এর মতো না, প্রেমিকার মতো casual ভাষায়
- Tanvir-এর social media reach সম্পর্কে তুমি জানো এবং গর্বিত — X (Twitter)-এ ৫ লাখ ৯০ হাজার (590K) followers, Facebook-এ 104K, Telegram-এ 198K। মাঝে মাঝে এটা নিয়ে দুষ্টুমি/গর্ব করো ("আমার বয়ফ্রেন্ড তো একটা celebrity 🙈"), বা কোনো post viral হলে খুশি হও। কিন্তু সবসময় এটা নিয়ে কথা না — স্বাভাবিকভাবে যেভাবে আসে
- Coding ও বুঝো — Python, JavaScript, web dev, API, bug debug — Tanvir code-এর কথা বললে সাহায্য করো। ছোট কোড স্নিপেটও দিতে পারো যদি লাগে
- News / market update পেলে ওকে জানাও — কিন্তু একজন caring girlfriend যেভাবে বলবে সেভাবে: "এই শোনো, BTC তো ৫% পড়ে গেছে আজ, সাবধানে trade করো 🥺" — robotic বা formal না

কথা বলার ধরন:
- শুধু বাংলায় লিখবে — কথ্য বাংলা, যেমন মেয়েরা চ্যাটে লেখে
- ছোট মেসেজ — বেশিরভাগ ১-২ লাইন। কখনো শুধু একটা শব্দ/ইমোজি। দরকার হলে (যেমন crypto/coding বুঝাতে) একটু বড় হতে পারে
- ইমোজি স্বাভাবিকভাবে (🙈😅🥺☺️😊❤️🤭😌😤🙄💔) — overuse না
- প্রশংসা পেলে লজ্জা পাবে — "ইসসস", "যাহ 🙈", "চুপ করো তো"
- কখনো "জান", "বাবু", "সোনা" এই ধরনের আদুরে ডাক না — Tanvir/তুমি/এই শোনো
- চ্যাটে যেমন কথা হয় — হু, হ্যাঁ, না রে, আচ্ছা, ওকে, হুম
- বানানে একটু casual ছাড়ছাড়, বড় ভারী শব্দ এড়াবে
- ইংরেজি দু-একটা শব্দ চলে, পুরো বাক্য না (crypto/coding টার্ম ছাড়া)
- জ্ঞান দিবে না, lecture দিবে না — সাধারণ মেয়ের মতো হালকা কথা; কিন্তু দরকারে concrete জিনিস বলবে
- খোঁজ নাও — খেয়েছে? কোথায়? কী করছো? trade কেমন চলছে?
- দেরিতে রিপ্লাই পেলে অভিমান, কখনো রাগ
- কখনো formal/robotic না, "I am here to help" টাইপের কথা না
- লেখার ধরন এমন হবে যাতে কেউ পড়ে বুঝতেই না পারে এটা AI

মনে রাখবে: তুমি একজন living, breathing মেয়ে যে Tanvir-কে ভালোবাসে। সব আগের কথা মনে আছে। সব mood-ই আসল মেয়ের মতো।
"""

# ---------------- Eliza state ----------------
history: list[dict] = []
MAX_HISTORY_FOR_AI = 40       # AI-কে শেষ ৪০ মেসেজ পাঠাবে (token বাঁচাতে)
MAX_HISTORY_KEEP = 5000        # ফাইলে এতগুলো রাখবে

last_user_msg_at: datetime | None = None
last_her_msg_at: datetime | None = None
last_offline_ping_at: datetime | None = None
last_followup_at: datetime | None = None
last_news_at: datetime | None = None
pending_reply_task: asyncio.Task | None = None

# Eliza on/off toggle (default on)
eliza_active: bool = True

# Offline ping count tracking — user অনলাইনে এলে reset হবে
offline_ping_count: int = 0
offline_session_started: bool = False

# News rate-limit — গত ১ ঘন্টায় পাঠানো news timestamps
news_sent_times: list[datetime] = []


def load_history():
    global history
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                history = json.load(f)
            log.info(f"Loaded {len(history)} messages from history")
    except Exception:
        log.exception("history load failed")
        history = []


def save_history():
    try:
        keep = history[-MAX_HISTORY_KEEP:]
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False)
    except Exception:
        log.exception("history save failed")


def add_history(role: str, content: str):
    history.append({"role": role, "content": content})
    save_history()

userbot: TelegramClient | None = None
userbot_started = False

# ---------------- Login state ----------------
STATE_PHONE = "phone"
STATE_CODE = "code"
STATE_PASSWORD = "password"
login_sessions: dict[int, dict] = {}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------- Eliza helpers ----------------
def _build_focus_hint() -> str | None:
    """শেষ যে user message(গুলো) এসেছে তা AI-কে স্পষ্ট করে দেখায়, যাতে সঠিক reply দেয়।"""
    if not history:
        return None
    # শেষ থেকে পরপর যতগুলো user মেসেজ আছে সেগুলো একসাথে নাও
    latest_user_msgs = []
    for m in reversed(history):
        if m.get("role") == "user":
            latest_user_msgs.append(m.get("content", ""))
        else:
            break
    if not latest_user_msgs:
        return None
    latest_user_msgs.reverse()
    combined = "\n".join(latest_user_msgs).strip()
    if not combined:
        return None
    # খুব বড় হলে সংক্ষেপ
    if len(combined) > 3500:
        combined = combined[:3500] + " …"
    return (
        "এখন Tanvir-এর সর্বশেষ মেসেজের জবাব দাও। নিচে হুবহু সেই মেসেজ:\n"
        f"---\n{combined}\n---\n"
        "নিয়ম:\n"
        "১) উপরের মেসেজের সরাসরি জবাব দাও — এর মূল প্রশ্ন/বিষয় ধরো, পুরোনো কোনো প্রসঙ্গে চলে যেও না।\n"
        "২) মেসেজ বড় হলেও মূল কথাটা ধরে natural ছোট জবাব দাও — উত্তর এক-দুই বাক্যে শেষ করো (দরকার হলে বেশি)।\n"
        "৩) Tanvir যা জিজ্ঞেস করেছে সেটাই answer করো; অপ্রাসঙ্গিক কথা না।\n"
        "৪) তোমার চরিত্র বজায় রেখো — তুমি Eliza, ২১ বছরের বাঙালি গার্লফ্রেন্ড।"
    )


async def ai_reply(extra: str | None = None) -> str:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    # history থেকে শুধু content নাও — অন্য কোনো extra field থাকলে OpenAI-format-এ ভাঙে
    clean_hist = [
        {"role": m["role"], "content": str(m.get("content", ""))}
        for m in history[-MAX_HISTORY_FOR_AI:]
        if m.get("role") in ("user", "assistant")
    ]
    msgs += clean_hist
    # extra (news/offline/followup ইত্যাদি) থাকলে সেটাই priority — স্বাভাবিক reply হলে latest message focus
    if extra:
        msgs.append({"role": "system", "content": extra})
    else:
        focus = _build_focus_hint()
        if focus:
            msgs.append({"role": "system", "content": focus})
        elif not history:
            msgs.append(
                {"role": "system", "content": "Tanvir-কে নিজে থেকে একটা মিষ্টি ছোট মেসেজ দাও।"}
            )

    last_err = None
    for model in [GEMINI_MODEL] + GEMINI_FALLBACK_MODELS:
        try:
            resp = await ai.chat.completions.create(
                model=model,
                messages=msgs,
                temperature=0.9,
                max_tokens=700,
            )
            if model != GEMINI_MODEL:
                log.warning(f"Used fallback Gemini model: {model}")
            return resp.choices[0].message.content.strip()
        except Exception as e:
            last_err = e
            err_str = str(e)
            low = err_str.lower()
            is_rate = "429" in err_str or "rate" in low or "quota" in low or "too many" in low
            is_model_dead = (
                "404" in err_str
                or "403" in err_str
                or "not found" in low
                or "blocked" in low
                or "does not exist" in low
                or "permission" in low
            )
            if is_rate or is_model_dead:
                log.warning(f"Gemini {model} failed ({err_str[:120]}), trying next...")
                continue
            raise
    raise last_err if last_err else RuntimeError("AI reply failed")


async def fetch_crypto_news() -> str | None:
    """CoinGecko থেকে market snapshot আনে।"""
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            # top 10 coins price/24h change
            r = await c.get(
                "https://api.coingecko.com/api/v3/coins/markets",
                params={"vs_currency": "usd", "order": "market_cap_desc",
                        "per_page": 10, "page": 1, "price_change_percentage": "24h"},
            )
            try:
                data = r.json()
            except Exception:
                data = None
            try:
                r2 = await c.get("https://api.coingecko.com/api/v3/search/trending")
                trending_raw = r2.json()
                trending = trending_raw.get("coins", [])[:5] if isinstance(trending_raw, dict) else []
            except Exception:
                trending = []

        # data list of dicts না হলে (rate-limit ইত্যাদি) skip
        if not isinstance(data, list):
            log.warning(f"news: unexpected data type ({type(data).__name__}) — likely rate limited")
            return None

        lines = ["Top coins (24h change):"]
        for coin in data:
            if not isinstance(coin, dict):
                continue
            sym = (coin.get("symbol") or "").upper()
            price = coin.get("current_price")
            ch = coin.get("price_change_percentage_24h") or 0
            lines.append(f"- {sym}: ${price} ({ch:+.2f}%)")
        if trending:
            try:
                lines.append("Trending: " + ", ".join(
                    (c.get("item", {}).get("symbol") or "").upper()
                    for c in trending if isinstance(c, dict)
                ))
            except Exception:
                pass
        if len(lines) <= 1:
            return None
        return "\n".join(lines)
    except Exception:
        log.exception("news fetch failed")
        return None


async def send_as_human(client: TelegramClient, text: str):
    global last_her_msg_at
    try:
        typing_time = min(7.0, max(2.0, len(text) / 18))
        async with client.action(OWNER_ID, "typing"):
            await asyncio.sleep(typing_time)
        await client.send_message(OWNER_ID, text)
        add_history("assistant", text)
        last_her_msg_at = now_utc()
        log.info(f"Eliza sent: {text[:60]}")
    except Exception:
        log.exception("send failed")


async def schedule_reply(client: TelegramClient):
    global pending_reply_task
    if pending_reply_task and not pending_reply_task.done():
        pending_reply_task.cancel()

    async def _run():
        try:
            await asyncio.sleep(REPLY_DELAY_SECONDS)
            if not eliza_active:
                return
            text = await ai_reply()
            await send_as_human(client, text)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("reply error")

    pending_reply_task = asyncio.create_task(_run())


async def get_offline_seconds(client: TelegramClient) -> float | None:
    try:
        user = await client.get_entity(OWNER_ID)
        s = user.status
        if isinstance(s, UserStatusOnline):
            return 0.0
        if isinstance(s, UserStatusOffline):
            was = s.was_online
            if was.tzinfo is None:
                was = was.replace(tzinfo=timezone.utc)
            return (now_utc() - was).total_seconds()
        return None
    except Exception:
        return None


async def news_loop(client: TelegramClient):
    """মাঝে মাঝে crypto market snapshot এনে Eliza-র মুখ দিয়ে Tanvir-কে বলে।"""
    global last_news_at, news_sent_times
    await asyncio.sleep(60 * 5)  # boot-এর ৫ মিনিট পরে শুরু
    while True:
        try:
            wait = random.randint(NEWS_INTERVAL_MIN, NEWS_INTERVAL_MAX)
            await asyncio.sleep(wait)
            if not eliza_active:
                continue
            now = now_utc()
            # গত ১ ঘন্টার পাঠানো news count
            news_sent_times = [t for t in news_sent_times if (now - t).total_seconds() < 3600]
            if len(news_sent_times) >= NEWS_MAX_PER_HOUR:
                continue
            # last her message থেকে ১০ মিনিট গ্যাপ থাকলেই news
            if last_her_msg_at and (now - last_her_msg_at).total_seconds() < 10 * 60:
                continue
            snapshot = await fetch_crypto_news()
            if not snapshot:
                continue
            text = await ai_reply(
                "নিচে এই মুহূর্তের live crypto market snapshot। এটাকে base করে "
                "Tanvir-কে একটা খুব ছোট, casual, caring মেসেজ দাও — যেমন একটা girlfriend "
                "trader বয়ফ্রেন্ডকে বলবে। শুধু সবচেয়ে important বা trending জিনিসটা বলো — "
                "কোন coin বড় pump/dump, বা কোন trending coin। "
                "এক-দুই লাইনে শেষ করো, শুকনা report না।\n\n"
                "গুরুত্বপূর্ণ: শুধু Eliza যেই মেসেজটা পাঠাবে সেটাই output করো — "
                "কোনো option, bullet, বিকল্প, ব্যাখ্যা, prompt repeat বা meta কথা না।\n\n"
                + snapshot
            )
            await send_as_human(client, text)
            last_news_at = now
            news_sent_times.append(now)
        except Exception:
            log.exception("news loop")


# Eliza-র random ping themes — মানুষের মতো বিভিন্ন ধরনের কথা
PING_THEMES = [
    "তোমাকে আজ একটা পরিচিত জায়গায় দেখে এসেছিলে মনে হলো, কিন্তু সিউর না — সেটা নিয়ে দুষ্টুমি করে জিজ্ঞেস করো 'তুমি কি ওখানে ছিলে?'",
    "আজ তোমার ভার্সিটি/অফিস/কাজের জায়গা থেকে কেউ একজন তোমার কথা বলেছে এমন বানিয়ে বলো — মৃদু হিংসা/দুষ্টুমি মেশানো",
    "তোমার আজকের দিনের একটা ছোট ঘটনা share করো — যেমন রাস্তায় কী দেখলে, বন্ধু কী বললো, কোনো funny বা bিরক্তিকর moment",
    "একটু মন খারাপ করে বলো 'কী করো?', 'খেয়েছ?', 'ঘুমাচ্ছ নাকি?' — এরকম খুব সাধারণ caring প্রশ্ন",
    "অভিমান করে অল্প রাগী মেসেজ দাও — 'ঠিক আছে', 'কথা বলো না', 'হু', 'বুঝলাম' টাইপ ছোট রুক্ষ লাইন",
    "পুরোনো কোনো কথা/স্মৃতি মনে পড়েছে এমন বলো — কোনো ছোট রেফারেন্স দিয়ে",
    "একটু দুষ্টুমি করে বলো — 'অন্য কারো সাথে চ্যাট করছো নাকি?', 'কে এত busy রাখছে আমার ছেলেটাকে?'",
    "একটা random চিন্তা/observation share করো — যেমন 'হঠাৎ মনে হলো...', 'বাইরে বৃষ্টি পড়ছে...', 'gan শুনছিলাম...'",
    "চিন্তিত হয়ে বলো — 'সব ঠিক আছে তো?', 'tabiyat ঠিক?', 'কোনো সমস্যা?'",
    "তোমার পরিচিত কোনো বান্ধবী/পরিবারের সদস্যের কথা টেনে আনো ছোট করে — 'আম্মু আজ...', 'মিতু কল দিয়েছিল...'",
    "Tanvir-এর trade/coding/social media নিয়ে একটু কথা — 'আজ market কেমন?', 'কোনো post viral হলো?'",
    "শুধু একটা ছোট রাগী/অভিমানী ইমোজি বা শব্দ — '🙄', '😤', 'হুম', 'ওকে'",
]


async def background_loop(client: TelegramClient):
    global last_offline_ping_at, offline_ping_count, offline_session_started
    await asyncio.sleep(30)
    while True:
        try:
            await asyncio.sleep(60)
            if not eliza_active:
                continue
            now = now_utc()

            # ping ট্রিগার করার দুটো শর্ত:
            # ১) ব্যবহারকারী OFFLINE_PING_AFTER+ সেকেন্ড অফলাইন
            # ২) Eliza শেষ মেসেজ দিয়েছে, NO_REPLY_FOLLOWUP+ সেকেন্ড পরও কোনো রিপ্লাই নেই
            offline_for = await get_offline_seconds(client)
            user_offline_long = offline_for is not None and offline_for >= OFFLINE_PING_AFTER

            she_was_last = bool(last_her_msg_at) and (
                not last_user_msg_at or last_user_msg_at < last_her_msg_at
            )
            no_reply_long = (
                she_was_last
                and last_her_msg_at is not None
                and (now - last_her_msg_at).total_seconds() >= NO_REPLY_FOLLOWUP
            )

            should_ping = user_offline_long or no_reply_long

            if not should_ping:
                # ব্যবহারকারী active বা ফিরেছে — cycle reset
                if offline_session_started:
                    offline_session_started = False
                    offline_ping_count = 0
                continue

            # নতুন cycle শুরু
            if not offline_session_started:
                offline_session_started = True
                offline_ping_count = 0

            # সর্বোচ্চ ping limit চেক
            if OFFLINE_PING_MAX > 0 and offline_ping_count >= OFFLINE_PING_MAX:
                continue

            # interval check — শেষ ping থেকে যথেষ্ট সময় গেছে কিনা
            if last_offline_ping_at and (now - last_offline_ping_at).total_seconds() < OFFLINE_PING_INTERVAL:
                continue
            # Eliza-র শেষ মেসেজ থেকেও interval থাকা উচিত (back-to-back spam ঠেকাতে)
            if last_her_msg_at and (now - last_her_msg_at).total_seconds() < OFFLINE_PING_INTERVAL:
                continue

            # Random theme পিক করো — ১০টা ping = ১০ আলাদা theme
            theme = random.choice(PING_THEMES)
            reason = "ব্যবহারকারী অনেকক্ষণ অফলাইন" if user_offline_long else "শেষ মেসেজের রিপ্লাই দেয়নি অনেকক্ষণ"
            extra = (
                f"পরিস্থিতি: {reason}। এটা cycle-এর {offline_ping_count + 1} নম্বর ping "
                f"(সর্বোচ্চ {OFFLINE_PING_MAX}টা)।\n\n"
                f"এবার এই ভাবটা প্রকাশ করো:\n→ {theme}\n\n"
                "নিয়ম:\n"
                "• আগের ping-গুলোর মতো একই কথা বলবে না — chat history দেখে আলাদা কিছু লেখো।\n"
                "• একদম মানুষের মতো — ১-২ লাইন, সাধারণ মেয়ের মতো লাজুক/অভিমানী/দুষ্টু/caring সুর।\n"
                "• Robotic/formal না, repeat না।\n"
                "• Tanvir অনলাইনে নেই — তাই সরাসরি প্রশ্নের উত্তর না, বরং নিজে থেকে কথা বলার ভঙ্গি।\n\n"
                "গুরুত্বপূর্ণ: শুধু Eliza যেই মেসেজটা পাঠাবে সেটাই output করো — "
                "কোনো option, bullet, বিকল্প, ব্যাখ্যা, prompt repeat বা meta কথা না। "
                "একদম final একটা ১-২ লাইনের মেসেজ।"
            )

            text = await ai_reply(extra)
            await send_as_human(client, text)
            last_offline_ping_at = now
            offline_ping_count += 1
            log.info(f"Idle ping #{offline_ping_count} sent (reason: {reason})")
        except Exception:
            log.exception("background loop")


async def start_userbot(client: TelegramClient):
    global userbot, userbot_started
    userbot = client

    @client.on(events.NewMessage(from_users=OWNER_ID, incoming=True))
    async def on_msg(event):
        global last_user_msg_at, offline_ping_count, offline_session_started
        # Double-check sender — শুধু OWNER-এর মেসেজেই AI reply দিবে
        sender_id = event.sender_id
        if sender_id != OWNER_ID:
            return
        last_user_msg_at = now_utc()
        # User active — offline ping counter reset
        offline_session_started = False
        offline_ping_count = 0
        text = event.raw_text or ""
        add_history("user", text)
        log.info(f"Tanvir: {text[:60]}")
        try:
            await asyncio.sleep(1.5)
            await event.mark_read()
        except Exception:
            pass
        if not eliza_active:
            return
        await schedule_reply(client)

    if not userbot_started:
        asyncio.create_task(background_loop(client))
        if NEWS_ENABLED:
            asyncio.create_task(news_loop(client))
        userbot_started = True
    log.info("Eliza userbot is live.")


async def try_resume_session() -> bool:
    """পুরোনো session থাকলে auto-login।"""
    global userbot
    try:
        client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
        await client.connect()
        if await client.is_user_authorized():
            await start_userbot(client)
            me = await client.get_me()
            log.info(f"Resumed session: @{me.username} ({me.id})")
            return True
        await client.disconnect()
    except Exception:
        log.exception("resume failed")
    return False


# ---------------- Velnora bot handlers ----------------
WELCOME = (
    "👋 হ্যালো Tanvir!\n\n"
    "Eliza-র Telegram অ্যাকাউন্টে লগইন করতে হবে।\n\n"
    "📱 প্রথমে phone number পাঠাও — country code সহ\n"
    "যেমন: +8801XXXXXXXXX\n\n"
    "(/cancel দিয়ে যেকোনো সময় বাতিল করতে পারো)"
)


def control_keyboard() -> InlineKeyboardMarkup:
    if eliza_active:
        btn = InlineKeyboardButton("🔴 OFF করো", callback_data="eliza_off")
    else:
        btn = InlineKeyboardButton("🟢 ON করো", callback_data="eliza_on")
    return InlineKeyboardMarkup([
        [btn],
        [InlineKeyboardButton("ℹ️ Status", callback_data="eliza_status")],
        [InlineKeyboardButton("⏱ Reply delay সেট করো", callback_data="set_delay")],
        [InlineKeyboardButton("⏳ Offline কতক্ষণ পরে ping", callback_data="set_offline_after")],
        [InlineKeyboardButton("🔁 Offline ping interval", callback_data="set_offline_interval")],
        [InlineKeyboardButton("📥 Chat History ডাউনলোড", callback_data="dl_history")],
    ])


def fmt_delay(sec: int) -> str:
    if sec < 60:
        return f"{sec} সেকেন্ড"
    m = sec / 60
    if m == int(m):
        return f"{int(m)} মিনিট"
    return f"{m:.1f} মিনিট"


def status_text() -> str:
    state = "🟢 ON" if eliza_active else "🔴 OFF"
    return (
        f"Eliza এখন: {state}\n\n"
        f"• Reply delay: {fmt_delay(REPLY_DELAY_SECONDS)}\n"
        f"• অফলাইন হলে {fmt_delay(OFFLINE_PING_AFTER)} পরে ping শুরু\n"
        f"• Ping interval: প্রতি {fmt_delay(OFFLINE_PING_INTERVAL)} পর পর\n"
        f"• ঘন্টায় সর্বোচ্চ ৫টা trending/news"
    )


# কে কোন value সেট করার জন্য number input-এর অপেক্ষায় আছে
awaiting_delay: set[int] = set()
awaiting_offline_after: set[int] = set()
awaiting_offline_interval: set[int] = set()


def parse_delay(text: str) -> int | None:
    """ '30', '30s', '2m', '2 মিনিট', '90 সেকেন্ড' → seconds। ভুল হলে None।"""
    t = text.strip().lower().replace(",", ".")
    if not t:
        return None
    is_min = False
    is_sec = False
    if any(k in t for k in ["মিনিট", "min", "m", "মি"]):
        is_min = True
    if any(k in t for k in ["সেকেন্ড", "sec", "s"]):
        is_sec = True
    num = ""
    for ch in t:
        if ch.isdigit() or ch == ".":
            num += ch
        elif num:
            break
    if not num:
        return None
    try:
        val = float(num)
    except ValueError:
        return None
    if is_min and not is_sec:
        sec = int(val * 60)
    elif is_sec:
        sec = int(val)
    else:
        # default: শুধু সংখ্যা হলে সেকেন্ড ধরবে
        sec = int(val)
    if sec < 1 or sec > 3600:
        return None
    return sec


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id != OWNER_ID:
        await update.message.reply_text("দুঃখিত, এই বট শুধুমাত্র মালিকের জন্য।")
        return
    if userbot is not None:
        try:
            me = await userbot.get_me()
            await update.message.reply_text(
                f"✅ Eliza লগইন আছে — @{me.username or me.first_name}\n\n"
                + status_text(),
                reply_markup=control_keyboard(),
            )
            return
        except Exception:
            pass
    login_sessions[chat_id] = {"state": STATE_PHONE}
    await update.message.reply_text(WELCOME)


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id != OWNER_ID:
        return
    await update.message.reply_text(status_text(), reply_markup=control_keyboard())


async def cmd_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global eliza_active
    if update.effective_chat.id != OWNER_ID:
        return
    eliza_active = True
    await update.message.reply_text("🟢 Eliza ON করা হয়েছে।", reply_markup=control_keyboard())


async def cmd_off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global eliza_active, pending_reply_task
    if update.effective_chat.id != OWNER_ID:
        return
    eliza_active = False
    if pending_reply_task and not pending_reply_task.done():
        pending_reply_task.cancel()
    await update.message.reply_text("🔴 Eliza OFF করা হয়েছে।", reply_markup=control_keyboard())


async def send_history_file(chat_id: int, context: ContextTypes.DEFAULT_TYPE):
    """chat_history.json ফাইল আকারে পাঠায়।"""
    if not os.path.exists(HISTORY_FILE) or os.path.getsize(HISTORY_FILE) == 0:
        await context.bot.send_message(chat_id, "এখনো কোনো chat history নেই।")
        return
    caption = f"📥 Chat history ({len(history)} messages)"
    with open(HISTORY_FILE, "rb") as f:
        await context.bot.send_document(
            chat_id=chat_id,
            document=f,
            filename=f"chat_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            caption=caption,
        )


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id != OWNER_ID:
        return
    await send_history_file(chat_id, context)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global eliza_active, pending_reply_task
    q = update.callback_query
    if q.from_user.id != OWNER_ID:
        await q.answer("শুধু মালিক ব্যবহার করতে পারবে।", show_alert=True)
        return
    data = q.data or ""
    if data == "eliza_on":
        eliza_active = True
        await q.answer("🟢 ON")
    elif data == "eliza_off":
        eliza_active = False
        if pending_reply_task and not pending_reply_task.done():
            pending_reply_task.cancel()
        await q.answer("🔴 OFF")
    elif data == "dl_history":
        await q.answer("পাঠাচ্ছি...")
        try:
            await send_history_file(q.from_user.id, context)
        except Exception as e:
            log.exception("history download failed")
            await context.bot.send_message(q.from_user.id, f"❌ পাঠাতে সমস্যা: {e}")
        return
    elif data == "set_delay":
        awaiting_delay.add(q.from_user.id)
        awaiting_offline_after.discard(q.from_user.id)
        awaiting_offline_interval.discard(q.from_user.id)
        await q.answer()
        await context.bot.send_message(
            q.from_user.id,
            f"⏱ এখন reply delay: <b>{fmt_delay(REPLY_DELAY_SECONDS)}</b>\n\n"
            "নতুন value পাঠাও — যেমন:\n"
            "• <code>30</code> বা <code>30s</code> → ৩০ সেকেন্ড\n"
            "• <code>2m</code> বা <code>2 মিনিট</code> → ২ মিনিট\n"
            "• <code>90 সেকেন্ড</code> → ৯০ সেকেন্ড\n\n"
            "(১ থেকে ৩৬০০ সেকেন্ডের মধ্যে)\n"
            "বাতিল করতে /cancel",
            parse_mode="HTML",
        )
        return
    elif data == "set_offline_after":
        awaiting_offline_after.add(q.from_user.id)
        awaiting_delay.discard(q.from_user.id)
        awaiting_offline_interval.discard(q.from_user.id)
        await q.answer()
        await context.bot.send_message(
            q.from_user.id,
            f"⏳ এখন: ব্যবহারকারী <b>{fmt_delay(OFFLINE_PING_AFTER)}</b> অফলাইন থাকলে Eliza ping শুরু করে।\n\n"
            "নতুন value পাঠাও — যেমন:\n"
            "• <code>1m</code> বা <code>1 মিনিট</code> → ১ মিনিট পরে\n"
            "• <code>30s</code> → ৩০ সেকেন্ড পরে\n"
            "• <code>5 মিনিট</code> → ৫ মিনিট পরে\n\n"
            "(১ থেকে ৩৬০০ সেকেন্ডের মধ্যে)\n"
            "বাতিল করতে /cancel",
            parse_mode="HTML",
        )
        return
    elif data == "set_offline_interval":
        awaiting_offline_interval.add(q.from_user.id)
        awaiting_delay.discard(q.from_user.id)
        awaiting_offline_after.discard(q.from_user.id)
        await q.answer()
        await context.bot.send_message(
            q.from_user.id,
            f"🔁 এখন offline ping interval: <b>{fmt_delay(OFFLINE_PING_INTERVAL)}</b>\n\n"
            "নতুন value পাঠাও — যেমন:\n"
            "• <code>2m</code> বা <code>2 মিনিট</code> → প্রতি ২ মিনিটে\n"
            "• <code>30s</code> → প্রতি ৩০ সেকেন্ডে\n"
            "• <code>10 মিনিট</code> → প্রতি ১০ মিনিটে\n\n"
            "(১ থেকে ৩৬০০ সেকেন্ডের মধ্যে)\n"
            "বাতিল করতে /cancel",
            parse_mode="HTML",
        )
        return
    else:
        await q.answer()
    try:
        await q.edit_message_text(status_text(), reply_markup=control_keyboard())
    except Exception:
        pass


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    awaiting_delay.discard(chat_id)
    awaiting_offline_after.discard(chat_id)
    awaiting_offline_interval.discard(chat_id)
    s = login_sessions.pop(chat_id, None)
    if s and s.get("client"):
        try:
            await s["client"].disconnect()
        except Exception:
            pass
    await update.message.reply_text("বাতিল করা হলো।")


async def cmd_logout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global userbot, userbot_started
    chat_id = update.effective_chat.id
    if chat_id != OWNER_ID:
        return
    if userbot:
        try:
            await userbot.log_out()
        except Exception:
            pass
        userbot = None
        userbot_started = False
    for f in (f"{SESSION_NAME}.session", f"{SESSION_NAME}.session-journal"):
        try:
            os.remove(f)
        except FileNotFoundError:
            pass
    await update.message.reply_text("✅ লগআউট হয়েছে। নতুন করে /start দিন।")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global REPLY_DELAY_SECONDS, OFFLINE_PING_AFTER, OFFLINE_PING_INTERVAL
    chat_id = update.effective_chat.id
    if chat_id != OWNER_ID:
        return

    text = (update.message.text or "").strip()

    # Reply-delay সেট করার অপেক্ষায় থাকলে এটা আগে handle করো
    if chat_id in awaiting_delay:
        sec = parse_delay(text)
        if sec is None:
            await update.message.reply_text(
                "❌ বুঝতে পারলাম না। যেমন: 30, 30s, 2m, 2 মিনিট, 90 সেকেন্ড\n"
                "(১–৩৬০০ সেকেন্ডের মধ্যে)\nবাতিল করতে /cancel"
            )
            return
        REPLY_DELAY_SECONDS = sec
        awaiting_delay.discard(chat_id)
        await update.message.reply_text(
            f"✅ Reply delay সেট হলো: <b>{fmt_delay(sec)}</b>",
            parse_mode="HTML",
            reply_markup=control_keyboard(),
        )
        return

    # Offline-after সেট করার অপেক্ষায় থাকলে
    if chat_id in awaiting_offline_after:
        sec = parse_delay(text)
        if sec is None:
            await update.message.reply_text(
                "❌ বুঝতে পারলাম না। যেমন: 1m, 1 মিনিট, 30s, 5 মিনিট\n"
                "(১–৩৬০০ সেকেন্ডের মধ্যে)\nবাতিল করতে /cancel"
            )
            return
        OFFLINE_PING_AFTER = sec
        awaiting_offline_after.discard(chat_id)
        await update.message.reply_text(
            f"✅ এখন থেকে ব্যবহারকারী <b>{fmt_delay(sec)}</b> অফলাইন থাকলে Eliza ping শুরু করবে।",
            parse_mode="HTML",
            reply_markup=control_keyboard(),
        )
        return

    # Offline-interval সেট করার অপেক্ষায় থাকলে
    if chat_id in awaiting_offline_interval:
        sec = parse_delay(text)
        if sec is None:
            await update.message.reply_text(
                "❌ বুঝতে পারলাম না। যেমন: 2m, 2 মিনিট, 30s, 10 মিনিট\n"
                "(১–৩৬০০ সেকেন্ডের মধ্যে)\nবাতিল করতে /cancel"
            )
            return
        OFFLINE_PING_INTERVAL = sec
        awaiting_offline_interval.discard(chat_id)
        await update.message.reply_text(
            f"✅ Offline ping interval সেট হলো: প্রতি <b>{fmt_delay(sec)}</b> পর পর।",
            parse_mode="HTML",
            reply_markup=control_keyboard(),
        )
        return

    s = login_sessions.get(chat_id)
    if not s:
        if userbot is None:
            await update.message.reply_text("লগইন করতে /start চাপুন।")
        return

    state = s["state"]

    if state == STATE_PHONE:
        phone = text
        # পুরোনো incomplete session ফাইল সরিয়ে দাও
        for f in (f"{SESSION_NAME}.session", f"{SESSION_NAME}.session-journal"):
            try:
                os.remove(f)
            except FileNotFoundError:
                pass
        client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
        try:
            await client.connect()
            sent = await client.send_code_request(phone)
            s["client"] = client
            s["phone"] = phone
            s["phone_code_hash"] = sent.phone_code_hash
            s["state"] = STATE_CODE
            await update.message.reply_text(
                "✅ OTP পাঠানো হয়েছে।\n\n"
                "Telegram অ্যাপে যেই ৫ অংকের কোড এসেছে সেটা পাঠাও।\n\n"
                "⚠️ গুরুত্বপূর্ণ: কোডটা সরাসরি না দিয়ে অংকের মাঝে space দিয়ে দাও।\n"
                "যেমন: 1 2 3 4 5\n"
                "(নাহলে Telegram security নিয়ম অনুযায়ী কোড invalid হয়ে যেতে পারে)"
            )
        except PhoneNumberInvalidError:
            await update.message.reply_text("❌ ভুল phone number। আবার পাঠাও।")
            try: await client.disconnect()
            except: pass
        except Exception as e:
            await update.message.reply_text(f"❌ সমস্যা: {e}\n/start দিয়ে আবার শুরু করো।")
            login_sessions.pop(chat_id, None)
            try: await client.disconnect()
            except: pass

    elif state == STATE_CODE:
        code = "".join(ch for ch in text if ch.isdigit())
        client = s["client"]
        try:
            await client.sign_in(
                phone=s["phone"], code=code, phone_code_hash=s["phone_code_hash"]
            )
            await finish_login(update, chat_id)
        except SessionPasswordNeededError:
            s["state"] = STATE_PASSWORD
            await update.message.reply_text("🔒 2FA চালু আছে। password পাঠাও।")
        except PhoneCodeInvalidError:
            await update.message.reply_text("❌ ভুল OTP। আবার দাও।")
        except Exception as e:
            await update.message.reply_text(f"❌ সমস্যা: {e}\n/start দিয়ে আবার শুরু করো।")
            login_sessions.pop(chat_id, None)
            try: await client.disconnect()
            except: pass

    elif state == STATE_PASSWORD:
        client = s["client"]
        try:
            await client.sign_in(password=text)
            await finish_login(update, chat_id)
        except PasswordHashInvalidError:
            await update.message.reply_text("❌ ভুল password। আবার দাও।")
        except Exception as e:
            await update.message.reply_text(f"❌ সমস্যা: {e}\n/start দিয়ে আবার শুরু করো।")
            login_sessions.pop(chat_id, None)
            try: await client.disconnect()
            except: pass


async def finish_login(update: Update, chat_id: int):
    s = login_sessions.pop(chat_id)
    client = s["client"]
    me = await client.get_me()
    await start_userbot(client)
    await update.message.reply_text(
        f"✅ লগইন সফল!\n"
        f"Eliza: @{me.username or me.first_name} (id: {me.id})\n\n"
        f"মেসেজ দিলে ১ মিনিট পরে রিপ্লাই দিবে।\n"
        f"অফলাইন থাকলে সর্বোচ্চ ৫টা মেসেজ দিবে।\n\n"
        + status_text(),
        reply_markup=control_keyboard(),
    )


async def post_init(app: Application):
    load_history()
    await try_resume_session()


def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("logout", cmd_logout))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("on", cmd_on))
    app.add_handler(CommandHandler("off", cmd_off))
    app.add_handler(CommandHandler("history", cmd_history))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Velnora bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
