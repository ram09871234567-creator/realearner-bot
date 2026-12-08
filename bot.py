import os
import time
import html
import sqlite3
import threading
from flask import Flask
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup

# --- SETTINGS ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
CHANNELS = [
    {"username": "@Realearner8", "link": "https://t.me/Realearner8", "label": "📢 Join Channel (@Realearner8)"},
    {"username": "@Realearner80", "link": "https://t.me/Realearner80", "label": "👥 Join Group (@Realearner80)"}
]
ADMIN_ID = 6674128951
DEFAULT_UPI = "9350609552@fam"

REFER_BONUS = 3.0
DAILY_BONUS = 0.50
VIP_DAILY_BONUS = 1.00
DEFAULT_VIP_PRICE = 1.0
DEFAULT_SL_REWARD = 0.50
MIN_WITHDRAW = 10.0
WITHDRAW_FEE = 2.0

# --- LEADERBOARD PRIZES (RANK 1 TO 10) ---
LEADERBOARD_PRIZES = [30, 20, 15, 10, 8, 6, 5, 4, 3, 2]

# --- PRO-REWARDS & MAP REVIEWS SETTINGS ---
APP_LINK = "https://play.google.com/store/apps/details?id=io.prorewards.twa&pcampaignid=web_share"
APP_REF_CODE = "PRJDA1YS"
TASK_REWARD = 5.0
REVIEW_REWARD = 5.0

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# --- DATABASE SETUP ---
conn = sqlite3.connect("users.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    first_name TEXT DEFAULT 'User',
    balance REAL DEFAULT 0.0,
    referred_by INTEGER,
    is_verified INTEGER DEFAULT 0,
    is_vip INTEGER DEFAULT 0,
    last_checkin INTEGER DEFAULT 0,
    last_shortlink INTEGER DEFAULT 0,
    joined_at INTEGER DEFAULT 0,
    last_active INTEGER DEFAULT 0,
    earn_refer REAL DEFAULT 0.0,
    earn_daily REAL DEFAULT 0.0,
    earn_app REAL DEFAULT 0.0,
    earn_review REAL DEFAULT 0.0,
    earn_promo REAL DEFAULT 0.0,
    earn_sell REAL DEFAULT 0.0,
    earn_shortlink REAL DEFAULT 0.0,
    total_withdrawn REAL DEFAULT 0.0
)
""")

new_cols = [
    ("first_name", "TEXT DEFAULT 'User'"),
    ("is_vip", "INTEGER DEFAULT 0"),
    ("last_checkin", "INTEGER DEFAULT 0"),
    ("last_shortlink", "INTEGER DEFAULT 0"),
    ("joined_at", "INTEGER DEFAULT 0"),
    ("last_active", "INTEGER DEFAULT 0"),
    ("earn_refer", "REAL DEFAULT 0.0"),
    ("earn_daily", "REAL DEFAULT 0.0"),
    ("earn_app", "REAL DEFAULT 0.0"),
    ("earn_review", "REAL DEFAULT 0.0"),
    ("earn_promo", "REAL DEFAULT 0.0"),
    ("earn_sell", "REAL DEFAULT 0.0"),
    ("earn_shortlink", "REAL DEFAULT 0.0"),
    ("total_withdrawn", "REAL DEFAULT 0.0")
]
for col_name, col_type in new_cols:
    try:
        cursor.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")
    except Exception:
        pass

cursor.execute("CREATE TABLE IF NOT EXISTS tasks (user_id INTEGER PRIMARY KEY, status TEXT DEFAULT 'none')")
cursor.execute("CREATE TABLE IF NOT EXISTS review_tasks (user_id INTEGER PRIMARY KEY, status TEXT DEFAULT 'none')")
cursor.execute("CREATE TABLE IF NOT EXISTS vip_requests (user_id INTEGER PRIMARY KEY, status TEXT DEFAULT 'none')")
cursor.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
cursor.execute("""
CREATE TABLE IF NOT EXISTS promo_codes (
    code TEXT PRIMARY KEY,
    amount REAL,
    max_uses INTEGER,
    used_count INTEGER DEFAULT 0
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS promo_claims (
    user_id INTEGER,
    code TEXT,
    PRIMARY KEY (user_id, code)
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS sell_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    acc_type TEXT,
    rate REAL,
    details TEXT,
    status TEXT DEFAULT 'pending'
)
""")
conn.commit()

# --- HELPER FUNCTIONS ---
def fmt_rs(val):
    val = round(float(val), 2)
    return f"{int(val)}" if val.is_integer() else f"{val:.2f}"

def get_setting(key, default=""):
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    return row[0] if row else default

def set_setting(key, value):
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()

def get_sl_reward():
    try:
        return float(get_setting("sl_reward", str(DEFAULT_SL_REWARD)))
    except ValueError:
        return DEFAULT_SL_REWARD

def get_vip_price():
    try:
        return float(get_setting("vip_price", str(DEFAULT_VIP_PRICE)))
    except ValueError:
        return DEFAULT_VIP_PRICE

def ensure_user(user_id, first_name="User", ref_id=None):
    now = int(time.time())
    cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    if not cursor.fetchone():
        if ref_id == user_id:
            ref_id = None
        cursor.execute(
            "INSERT INTO users (user_id, first_name, balance, referred_by, is_verified, joined_at, last_active) VALUES (?, ?, 0.0, ?, 0, ?, ?)",
            (user_id, first_name, ref_id, now, now)
        )
    else:
        if first_name and first_name != "User":
            cursor.execute("UPDATE users SET first_name = ?, last_active = ? WHERE user_id = ?", (first_name, now, user_id))
        else:
            cursor.execute("UPDATE users SET last_active = ? WHERE user_id = ?", (now, user_id))
    conn.commit()

def get_balance(user_id):
    ensure_user(user_id)
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return round(float(row[0]), 2) if row else 0.0

def is_user_vip(user_id):
    ensure_user(user_id)
    cursor.execute("SELECT is_vip FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return (row[0] == 1) if row else False

# --- KEEP ALIVE WEB SERVER ---
@app.route('/')
def home():
    return "Realearner8 Bot is Running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# --- CHECK CHANNEL & GROUP MEMBERSHIP ---
def is_joined_all(user_id):
    for ch in CHANNELS:
        try:
            status = bot.get_chat_member(ch["username"], user_id).status
            if status not in ['member', 'administrator', 'creator']:
                return False
        except Exception:
            return False
    return True

def get_referral_stats(referrer_id):
    cursor.execute("SELECT user_id FROM users WHERE referred_by = ? AND is_verified = 1", (referrer_id,))
    refs = cursor.fetchall()
    total = len(refs)
    active = 0
    for (ref_uid,) in refs:
        if is_joined_all(ref_uid):
            active += 1
    left = total - active
    return total, active, left

def get_top_referrers(limit=10):
    cursor.execute("""
        SELECT u.user_id, u.first_name, COUNT(r.user_id) as ref_count
        FROM users u
        JOIN users r ON u.user_id = r.referred_by
        WHERE r.is_verified = 1
        GROUP BY u.user_id
        ORDER BY ref_count DESC
        LIMIT ?
    """, (limit,))
    return cursor.fetchall()

# --- MAIN MENU ---
def main_menu():
    sl_rew = fmt_rs(get_sl_reward())
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("💰 Balance", "🔗 Refer & Earn")
    markup.row("📅 Daily Bonus", f"🔗 Shortlink Task (₹{sl_rew})")
    markup.row(f"🎁 App Task (₹{fmt_rs(TASK_REWARD)})", f"🗺️ Map Reviews (₹{fmt_rs(REVIEW_REWARD)})")
    markup.row("💼 Sell Gmail / Cloud", "⚡ VIP Pass (Instant)")
    markup.row("🎟️ Promo Code", "🏆 Leaderboard")
    markup.row("📊 My Profile", "💸 Withdraw")
    markup.row("🆘 Support / Help")
    return markup

# --- ADMIN PANEL & COMMANDS ---
@bot.message_handler(commands=['admin'])
def admin_help(message):
    if message.from_user.id != ADMIN_ID:
        return
    rev_status = "ON ✅" if get_setting("review_active", "0") == "1" else "OFF ❌"
    sl_status = f"ON ✅ (₹{fmt_rs(get_sl_reward())})" if get_setting("sl_active", "0") == "1" else "OFF ❌"
    gmail_status = f"ON ✅ (₹{get_setting('gmail_rate', '10')})" if get_setting("gmail_active", "0") == "1" else "OFF ❌"
    cloud_status = f"ON ✅ (₹{get_setting('cloud_rate', '150')})" if get_setting("cloud_active", "0") == "1" else "OFF ❌"
    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    vip_pr = fmt_rs(get_vip_price())

    bot.send_message(
        ADMIN_ID,
        f"👑 <b>ADMIN CONTROL PANEL</b>\n\n"
        f"🔗 Shortlink Task: <b>{sl_status}</b>\n"
        f"⚡ VIP Pass: <b>₹{vip_pr}</b> | UPI: <code>{upi_id}</code>\n"
        f"🗺️ Map Reviews: <b>{rev_status}</b>\n"
        f"📧 Gmail: <b>{gmail_status}</b> | ☁️ Cloud: <b>{cloud_status}</b>\n\n"
        f"🔗 <b>1. Shortlink Task Controls:</b>\n"
        f"• ON: <code>/setlink https://gplinks.co/qONfI EARN88</code>\n"
        f"• Change Reward: <code>/setlinkreward 0.50</code>\n"
        f"• OFF: <code>/offlink</code>\n\n"
        f"⚡ <b>2. VIP Pass Controls:</b>\n"
        f"• Change Price: <code>/setvipprice 1</code>\n"
        f"• Change UPI: <code>/setupi 9350609552@fam</code>\n\n"
        f"💼 <b>3. Gmail & Cloud Sell Controls:</b>\n"
        f"• <code>/setgmail 10</code> | <code>/offgmail</code>\n"
        f"• <code>/setcloud 150</code> | <code>/offcloud</code>\n\n"
        f"📊 <b>4. Insights:</b> <code>/insights</code>\n"
        f"🎟️ <b>5. Lifafa Code:</b> <code>/addcode REAL7 2 7</code> | <code>/delcode REAL7</code>\n"
        f"🏆 <b>6. Pay Top 10:</b> <code>/paytop10</code>\n"
        f"📢 <b>7. Broadcast:</b> <code>/broadcast Message</code>\n"
        f"💬 <b>8. User Msg:</b> <code>/msg USER_ID Message</code>\n"
        f"🗺️ <b>9. Map Reviews:</b> <code>/setreview LINK</code> | <code>/offreview</code>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['setlink'])
def set_shortlink_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) != 3 or not parts[1].startswith("http"):
        bot.send_message(
            ADMIN_ID,
            "❌ Sahi format use karein:\n<code>/setlink https://gplinks.co/qONfI EARN88</code>",
            parse_mode="HTML"
        )
        return
    link = parts[1].strip()
    secret_code = parts[2].strip().upper()
    set_setting("sl_active", "1")
    set_setting("sl_link", link)
    set_setting("sl_code", secret_code)
    bot.send_message(
        ADMIN_ID,
        f"✅ <b>Shortlink Task ON ho gaya hai!</b>\n\n"
        f"🔗 Link: {link}\n"
        f"🔑 Secret Code: <code>{secret_code}</code>\n"
        f"💰 User Reward: ₹{fmt_rs(get_sl_reward())}",
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.message_handler(commands=['setlinkreward'])
def set_shortlink_reward(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        bot.send_message(ADMIN_ID, "❌ Example: <code>/setlinkreward 0.50</code>", parse_mode="HTML")
        return
    try:
        rew = float(parts[1])
    except ValueError:
        bot.send_message(ADMIN_ID, "❌ Number mein likhein. Example: <code>/setlinkreward 0.50</code>", parse_mode="HTML")
        return
    set_setting("sl_reward", fmt_rs(rew))
    bot.send_message(ADMIN_ID, f"✅ <b>Shortlink Reward Updated!</b> Ab users ko <b>₹{fmt_rs(rew)}</b> milenge.", parse_mode="HTML", reply_markup=main_menu())

@bot.message_handler(commands=['offlink'])
def off_shortlink_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("sl_active", "0")
    bot.send_message(ADMIN_ID, "🛑 <b>Shortlink Task OFF kar diya gaya hai.</b>", parse_mode="HTML")

@bot.message_handler(commands=['setvipprice'])
def set_vip_price_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        bot.send_message(ADMIN_ID, "❌ Example: <code>/setvipprice 1</code>", parse_mode="HTML")
        return
    try:
        pr = float(parts[1])
    except ValueError:
        return
    set_setting("vip_price", fmt_rs(pr))
    bot.send_message(ADMIN_ID, f"✅ <b>VIP Pass Price Updated!</b> New Price: <b>₹{fmt_rs(pr)}</b>", parse_mode="HTML")

@bot.message_handler(commands=['setupi'])
def set_admin_upi(message):
    if message.from_user.id != ADMIN_ID:
        return
    upi = message.text.replace("/setupi", "", 1).strip()
    if "@" not in upi:
        bot.send_message(ADMIN_ID, "❌ Sahi UPI ID daalein. Example: <code>/setupi 9350609552@fam</code>", parse_mode="HTML")
        return
    set_setting("admin_upi", upi)
    bot.send_message(ADMIN_ID, f"✅ <b>VIP Pass UPI ID Updated!</b>\nNew UPI: <code>{upi}</code>", parse_mode="HTML")

@bot.message_handler(commands=['setgmail'])
def set_gmail_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        bot.send_message(ADMIN_ID, "❌ Example: <code>/setgmail 10</code>", parse_mode="HTML")
        return
    try:
        rate = float(parts[1])
    except ValueError:
        return
    set_setting("gmail_active", "1")
    set_setting("gmail_rate", fmt_rs(rate))
    bot.send_message(ADMIN_ID, f"✅ <b>Gmail Buying ON!</b> Rate: ₹{fmt_rs(rate)}", parse_mode="HTML")

@bot.message_handler(commands=['offgmail'])
def off_gmail_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("gmail_active", "0")
    bot.send_message(ADMIN_ID, "🛑 <b>Gmail Buying OFF.</b>", parse_mode="HTML")

@bot.message_handler(commands=['setcloud'])
def set_cloud_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        bot.send_message(ADMIN_ID, "❌ Example: <code>/setcloud 150</code>", parse_mode="HTML")
        return
    try:
        rate = float(parts[1])
    except ValueError:
        return
    set_setting("cloud_active", "1")
    set_setting("cloud_rate", fmt_rs(rate))
    bot.send_message(ADMIN_ID, f"✅ <b>Google Cloud Buying ON!</b> Rate: ₹{fmt_rs(rate)}", parse_mode="HTML")

@bot.message_handler(commands=['offcloud'])
def off_cloud_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("cloud_active", "0")
    bot.send_message(ADMIN_ID, "🛑 <b>Google Cloud Buying OFF.</b>", parse_mode="HTML")

@bot.message_handler(commands=['insights'])
def bot_insights(message):
    if message.from_user.id != ADMIN_ID:
        return
    now = int(time.time())
    day_ago = now - 86400
    month_ago = now - (30 * 86400)

    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_vip = 1")
    vip_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE last_active >= ? OR joined_at >= ?", (month_ago, month_ago))
    monthly_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE joined_at >= ?", (day_ago,))
    today_joined = cursor.fetchone()[0]
    cursor.execute("SELECT SUM(balance), SUM(total_withdrawn) FROM users")
    sums = cursor.fetchone()
    total_wallet = sums[0] or 0.0
    total_paid = sums[1] or 0.0

    bot.send_message(
        ADMIN_ID,
        f"📈 <b>BOT INSIGHTS & ANALYTICS</b>\n\n"
        f"👥 <b>Total Registered Users:</b> {total_users}\n"
        f"⚡ <b>VIP Pass Members:</b> {vip_users}\n"
        f"🗓️ <b>Monthly Active Users (30 Days):</b> {monthly_users}\n"
        f"🆕 <b>New Users Today (24h):</b> {today_joined}\n\n"
        f"💰 <b>Users Wallet Balance:</b> ₹{fmt_rs(total_wallet)}\n"
        f"💸 <b>Total Withdrawn / Paid:</b> ₹{fmt_rs(total_paid)}",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['addcode'])
def add_promo_code(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 4:
        bot.send_message(ADMIN_ID, "❌ Example: <code>/addcode REAL7 2 7</code>", parse_mode="HTML")
        return
    code = parts[1].upper().strip()
    try:
        amount = float(parts[2])
        limit = int(parts[3])
    except ValueError:
        return
    cursor.execute("INSERT OR REPLACE INTO promo_codes (code, amount, max_uses, used_count) VALUES (?, ?, ?, 0)", (code, amount, limit))
    cursor.execute("DELETE FROM promo_claims WHERE code = ?", (code,))
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>Lifafa Created:</b> <code>{code}</code> (₹{fmt_rs(amount)} for {limit} users)", parse_mode="HTML")

@bot.message_handler(commands=['delcode'])
def delete_promo_code(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        return
    code = parts[1].upper().strip()
    cursor.execute("DELETE FROM promo_codes WHERE code = ?", (code,))
    conn.commit()
    bot.send_message(ADMIN_ID, f"🗑️ Code <code>{code}</code> deleted.", parse_mode="HTML")

@bot.message_handler(commands=['paytop10'])
def pay_top_10(message):
    if message.from_user.id != ADMIN_ID:
        return
    top_users = get_top_referrers(10)
    if not top_users:
        bot.send_message(ADMIN_ID, "❌ Abhi leaderboard mein koi referrer nahi hai.")
        return
    report = ["🏆 <b>TOP 10 PRIZES DISTRIBUTED!</b>\n"]
    for idx, (uid, fname, rcount) in enumerate(top_users):
        prize = LEADERBOARD_PRIZES[idx]
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (prize, uid))
        report.append(f"#{idx+1} {html.escape(fname)} ({rcount} refs) → <b>+₹{prize}</b>")
        try:
            bot.send_message(uid, f"🏆 <b>CONGRATULATIONS!</b>\nLeaderboard Rank #{idx+1} jeetne par aapko <b>₹{prize}</b> mile hain!", parse_mode="HTML")
        except Exception:
            pass
    conn.commit()
    bot.send_message(ADMIN_ID, "\n".join(report), parse_mode="HTML")

@bot.message_handler(commands=['broadcast'])
def broadcast_msg(message):
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.replace("/broadcast", "", 1).strip()
    if not text:
        return
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    sent, failed = 0, 0
    for (uid,) in users:
        try:
            bot.send_message(uid, f"📢 <b>NEW UPDATE!</b>\n\n{text}", parse_mode="HTML", reply_markup=main_menu())
            sent += 1
        except Exception:
            failed += 1
    bot.send_message(ADMIN_ID, f"✅ Broadcast Complete! Delivered: {sent} | Failed: {failed}")

@bot.message_handler(commands=['msg'])
def direct_user_msg(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        return
    target_id = int(parts[1])
    try:
        bot.send_message(target_id, f"📩 <b>Message from Admin:</b>\n\n{parts[2]}", parse_mode="HTML")
        bot.send_message(ADMIN_ID, f"✅ Sent to <code>{target_id}</code>", parse_mode="HTML")
    except Exception as e:
        bot.send_message(ADMIN_ID, f"❌ Error: {e}")

@bot.message_handler(commands=['setreview'])
def set_review_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    link = message.text.replace("/setreview", "", 1).strip()
    if not link.startswith("http"):
        return
    set_setting("review_active", "1")
    set_setting("review_link", link)
    cursor.execute("DELETE FROM review_tasks")
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>Map Reviews ON!</b> Link: {link}", parse_mode="HTML", disable_web_page_preview=True)

@bot.message_handler(commands=['offreview'])
def off_review_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("review_active", "0")
    bot.send_message(ADMIN_ID, "🛑 <b>Map Reviews OFF.</b>", parse_mode="HTML")

# --- /START COMMAND ---
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    fname = message.from_user.first_name or "User"
    args = message.text.split()
    ref_id = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    ensure_user(user_id, fname, ref_id)

    if not is_joined_all(user_id):
        markup = InlineKeyboardMarkup()
        for ch in CHANNELS:
            markup.add(InlineKeyboardButton(ch["label"], url=ch["link"]))
        markup.add(InlineKeyboardButton("✅ Joined Both / Check", callback_data="check_join"))
        bot.send_message(
            user_id,
            f"👋 <b>Welcome {html.escape(fname)}!</b>\n\nBot use karne aur paise kamane ke liye pehle hamare <b>Channel aur Group dono</b> ko join karein:\n\n1️⃣ https://t.me/Realearner8\n2️⃣ https://t.me/Realearner80",
            reply_markup=markup,
            parse_mode="HTML",
            disable_web_page_preview=True
        )
    else:
        verify_and_reward(user_id)
        bot.send_message(user_id, "✅ Welcome! Niche diye gaye menu se earning shuru karein:", reply_markup=main_menu())

def verify_and_reward(user_id):
    ensure_user(user_id)
    cursor.execute("SELECT referred_by, is_verified FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[1] == 0:
        ref_by = row[0]
        cursor.execute("UPDATE users SET is_verified = 1 WHERE user_id = ?", (user_id,))
        if ref_by:
            ensure_user(ref_by)
            cursor.execute("UPDATE users SET balance = balance + ?, earn_refer = earn_refer + ? WHERE user_id = ?", (REFER_BONUS, REFER_BONUS, ref_by))
            try:
                bot.send_message(ref_by, f"🎉 <b>New Referral!</b>\nAapke friend ne join kar liya hai. Aapke wallet mein <b>₹{fmt_rs(REFER_BONUS)}</b> add ho gaye hain!", parse_mode="HTML")
            except Exception:
                pass
        conn.commit()

@bot.callback_query_handler(func=lambda call: call.data == "check_join")
def check_join_callback(call):
    user_id = call.from_user.id
    fname = call.from_user.first_name or "User"
    ensure_user(user_id, fname)
    if is_joined_all(user_id):
        bot.delete_message(user_id, call.message.message_id)
        verify_and_reward(user_id)
        bot.send_message(user_id, "✅ Verification Successful! Ab aap earning shuru kar sakte hain.", reply_markup=main_menu())
    else:
        bot.answer_callback_query(call.id, "❌ Aapne abhi tak Channel aur Group dono join nahi kiye hain!", show_alert=True)

# --- SUPPORT / HELP HANDLER ---
@bot.message_handler(func=lambda m: m.text == "🆘 Support / Help")
def support_help_menu(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("💬 Message Admin / Support", callback_data="contact_admin"))
    markup.add(InlineKeyboardButton("📢 Official Channel", url="https://t.me/Realearner8"))
    markup.add(InlineKeyboardButton("👥 Official Group", url="https://t.me/Realearner80"))

    bot.send_message(
        user_id,
        "🆘 <b>HELP & SUPPORT CENTER</b>\n\n"
        "❓ <b>Aksar Puche Jane Wale Sawal (FAQ):</b>\n\n"
        "1️⃣ <b>Refer Bonus kab milta hai?</b>\n"
        "• Jab aapka friend aapke link se bot start karke Channel aur Group dono join karta hai, tab ₹3 add hote hain.\n\n"
        "2️⃣ <b>Shortlink Task kaise karein?</b>\n"
        "• Link open karke <i>'Continue with ads →'</i> dabayein, 15 second timer wait karke <i>CONTINUE</i> dabate jayein aur aakhiri page ka Secret Code bot mein daalein.\n\n"
        "3️⃣ <b>Withdraw mein kitna time lagta hai?</b>\n"
        "• Standard users ko <b>3 se 4 din</b> mein payment milti hai, aur <b>VIP Pass</b> members ko <b>10 minute</b> mein Instant milti hai.\n\n"
        "👇 <i>Koi bhi dikkat ya sawal ho toh niche button dabakar seedha Admin ko message bhejein:</i>",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "contact_admin")
def ask_support_msg(call):
    user_id = call.from_user.id
    msg = bot.send_message(
        user_id,
        "✍️ Apna <b>Sawal, Problem ya Screenshot</b> niche likh kar bhejein (seedha Admin ko pahunch jayega):",
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, forward_to_admin)

def forward_to_admin(message):
    user_id = message.from_user.id
    text = (message.text or message.caption or "").strip()

    blocked = ["💰 Balance", "🔗 Refer & Earn", "📅 Daily Bonus", "🏆 Leaderboard", "💼 Sell Gmail / Cloud", "⚡ VIP Pass (Instant)", "🎟️ Promo Code", "📊 My Profile", "💸 Withdraw", "🆘 Support / Help", "/start"]
    if text in blocked:
        bot.send_message(user_id, "❌ Support message cancel kar diya gaya.", reply_markup=main_menu())
        return

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("↩️ Reply to User", callback_data=f"sup_reply_{user_id}"))

    if message.photo:
        bot.send_photo(
            ADMIN_ID,
            message.photo[-1].file_id,
            caption=(
                f"🆘 <b>NEW SUPPORT MESSAGE (PHOTO)</b>\n\n"
                f"👤 <b>User:</b> {html.escape(message.from_user.first_name)} ({username})\n"
                f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
                f"📝 <b>Message:</b> {html.escape(text) if text else 'No caption'}"
            ),
            reply_markup=markup,
            parse_mode="HTML"
        )
    elif text:
        bot.send_message(
            ADMIN_ID,
            f"🆘 <b>NEW SUPPORT MESSAGE</b>\n\n"
            f"👤 <b>User:</b> {html.escape(message.from_user.first_name)} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n\n"
            f"💬 <b>Message:</b>\n{html.escape(text)}",
            reply_markup=markup,
            parse_mode="HTML"
        )
    else:
        bot.send_message(user_id, "❌ Kripya text message ya photo bhejein.", reply_markup=main_menu())
        return

    bot.send_message(user_id, "✅ <b>Aapka message Admin ko bhej diya gaya hai!</b> Jald hi aapko yahin bot mein reply milega.", parse_mode="HTML", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: call.data.startswith("sup_reply_"))
def admin_support_reply_prompt(call):
    if call.from_user.id != ADMIN_ID:
        return
    target_user = int(call.data.split("_")[2])
    msg = bot.send_message(ADMIN_ID, f"✍️ User <code>{target_user}</code> ko bhejne ke liye apna reply likhein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, send_admin_support_reply, target_user)

def send_admin_support_reply(message, target_user):
    reply_txt = (message.text or "").strip()
    if not reply_txt:
        bot.send_message(ADMIN_ID, "❌ Reply cancel (sirf text bhejein).")
        return
    try:
        bot.send_message(target_user, f"📩 <b>Support Reply from Admin:</b>\n\n{html.escape(reply_txt)}", parse_mode="HTML")
        bot.send_message(ADMIN_ID, f"✅ Reply user <code>{target_user}</code> ko bhej diya gaya hai!", parse_mode="HTML")
    except Exception as e:
        bot.send_message(ADMIN_ID, f"❌ Reply nahi ja saka: {e}")

# --- 1. SHORTLINK TASK (CLEAR STEPS + DIRECT CLICK EARNING) ---
@bot.message_handler(func=lambda m: m.text and "Shortlink Task" in m.text)
def shortlink_task_handler(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    if get_setting("sl_active", "0") != "1" or not get_setting("sl_link", ""):
        bot.send_message(user_id, "⏳ <b>Abhi Shortlink Task available nahi hai!</b> Baad mein dubara check karein.", parse_mode="HTML")
        return

    now = int(time.time())
    cursor.execute("SELECT last_shortlink FROM users WHERE user_id = ?", (user_id,))
    last_sl = cursor.fetchone()[0] or 0
    cooldown = 86400

    if now - last_sl < cooldown:
        rem = cooldown - (now - last_sl)
        hrs = rem // 3600
        mins = (rem % 3600) // 60
        bot.send_message(
            user_id,
            f"⏳ <b>Aaj ka Shortlink Task complete ho chuka hai!</b>\n\n"
            f"🕒 Agla link kholne mein <b>{hrs} ghante {mins} minute</b> bache hain.",
            parse_mode="HTML"
        )
        return

    sl_link = get_setting("sl_link")
    sl_rew = fmt_rs(get_sl_reward())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🔗 Open Shortlink & Get Code", url=sl_link))
    markup.add(InlineKeyboardButton("🔑 Enter Secret Code", callback_data="enter_sl_code"))

    bot.send_message(
        user_id,
        f"🔗 <b>Daily Shortlink Task — Earn ₹{sl_rew}!</b>\n\n"
        f"📌 <b>Link Open Karne ke Aasaan Steps:</b>\n"
        f"1️⃣ Niche <b>🔗 Open Shortlink & Get Code</b> button dabayein.\n"
        f"2️⃣ Pehle page par <b>'Continue with ads →'</b> par click karein (₹5 pay nahi karna hai).\n"
        f"3️⃣ Agle page par <b>15 second wait</b> karein aur timer khatam hone par <b>CONTINUE / DOWNLOAD</b> button dabayein (2–3 baar aisa karein).\n"
        f"4️⃣ Aakhiri page (Pastelink) par aapko <b>Secret Code</b> likha dikhega.\n"
        f"5️⃣ Bot mein wapas aakar <b>🔑 Enter Secret Code</b> dabayein aur code bhej kar turant <b>₹{sl_rew}</b> claim karein!",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "enter_sl_code")
def ask_shortlink_code(call):
    user_id = call.from_user.id
    msg = bot.send_message(user_id, "🔑 Shortlink ke aakhiri page par mila <b>Secret Code</b> likh kar bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, verify_shortlink_code)

def verify_shortlink_code(message):
    user_id = message.from_user.id
    entered = (message.text or "").strip().upper()
    correct_code = get_setting("sl_code", "").strip().upper()

    if not correct_code or entered != correct_code:
        bot.send_message(user_id, "❌ <b>Galat Secret Code!</b> Link ko poora open karke sahi code daalein.", parse_mode="HTML", reply_markup=main_menu())
        return

    now = int(time.time())
    cursor.execute("SELECT last_shortlink FROM users WHERE user_id = ?", (user_id,))
    last_sl = cursor.fetchone()[0] or 0
    if now - last_sl < 86400:
        bot.send_message(user_id, "⚠️ Aap aaj ka reward pehle hi claim kar chuke hain!", reply_markup=main_menu())
        return

    rew = get_sl_reward()
    cursor.execute(
        "UPDATE users SET balance = balance + ?, earn_shortlink = earn_shortlink + ?, last_shortlink = ? WHERE user_id = ?",
        (rew, rew, now, user_id)
    )
    conn.commit()
    new_bal = get_balance(user_id)
    bot.send_message(
        user_id,
        f"🎉 <b>Shortlink Task Verified!</b>\n\n"
        f"💰 Reward Added: <b>+₹{fmt_rs(rew)}</b>\n"
        f"💳 <b>New Balance:</b> ₹{fmt_rs(new_bal)}",
        parse_mode="HTML",
        reply_markup=main_menu()
    )

# --- 2. VIP PASS (DIRECT ₹1 UPI PAYMENT TO ADMIN) ---
@bot.message_handler(func=lambda m: m.text == "⚡ VIP Pass (Instant)")
def vip_pass_menu(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    if is_user_vip(user_id):
        bot.send_message(
            user_id,
            "👑 <b>Aap Pehle Hi VIP Member Hain!</b>\n\n"
            "✅ Aapka Daily Check-in Bonus: <b>₹1.00 / day</b>\n"
            "✅ Aapke sabhi Withdrawals: <b>10 Minute Instant Priority</b>",
            parse_mode="HTML"
        )
        return

    cursor.execute("SELECT status FROM vip_requests WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] == "pending":
        bot.send_message(user_id, "⏳ Aapka VIP payment screenshot pehle hi submit ho chuka hai aur Admin verification ke liye pending hai!", parse_mode="HTML")
        return

    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    vip_pr = fmt_rs(get_vip_price())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📸 Submit Payment Screenshot", callback_data="buy_vip_ss"))

    bot.send_message(
        user_id,
        f"⚡ <b>VIP PASS UPGRADE — Sirf ₹{vip_pr} (Lifetime)</b>\n\n"
        f"🌟 <b>VIP Member ke Fayde:</b>\n"
        f"1️⃣ <b>Instant Withdraw (10 Mins):</b> Normal users ko 3-4 din lagte hain, VIP ko 10 minute mein payment milti hai!\n"
        f"2️⃣ <b>Double Daily Bonus:</b> Roz ₹0.50 ki jagah <b>₹{fmt_rs(VIP_DAILY_BONUS)}</b> Daily Bonus milega!\n\n"
        f"💳 <b>Kaise Buy Karein:</b>\n"
        f"Niche di gayi UPI ID par sirf <b>₹{vip_pr}</b> pay karein (tap karke copy karein):\n"
        f"👉 <code>{upi_id}</code>\n\n"
        f"Payment karne ke baad niche <b>📸 Submit Payment Screenshot</b> button dabakar screenshot bhej dein.",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "buy_vip_ss")
def ask_vip_screenshot(call):
    user_id = call.from_user.id
    vip_pr = fmt_rs(get_vip_price())
    msg = bot.send_message(user_id, f"📸 Apne <b>₹{vip_pr} UPI Payment ka Screenshot (Photo)</b> yahan bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_vip_screenshot)

def receive_vip_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ <b>Sirf Payment Screenshot (Photo) bhejein!</b> Dubara try karne ke liye <b>⚡ VIP Pass</b> dabayein.", parse_mode="HTML", reply_markup=main_menu())
        return

    photo_id = message.photo[-1].file_id
    cursor.execute("INSERT OR REPLACE INTO vip_requests (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()

    bot.send_message(user_id, "✅ <b>Payment Screenshot Submit Ho Gaya!</b>\nAdmin payment check karte hi aapka <b>VIP Pass</b> activate kar denge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    vip_pr = fmt_rs(get_vip_price())
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton("✅ Activate VIP", callback_data=f"v_approve_{user_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"v_reject_{user_id}")
    )
    bot.send_photo(
        ADMIN_ID,
        photo_id,
        caption=(
            f"⚡ <b>NEW VIP PASS PAYMENT (₹{vip_pr})</b>\n\n"
            f"👤 <b>User:</b> {html.escape(message.from_user.first_name)} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n\n"
            f"<i>Apne UPI app mein ₹{vip_pr} check karke Approve karein:</i>"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("v_"))
def admin_vip_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    parts = call.data.split("_")
    action = parts[1]
    target_user = int(parts[2])

    cursor.execute("SELECT status FROM vip_requests WHERE user_id = ?", (target_user,))
    row = cursor.fetchone()
    if not row or row[0] != "pending":
        bot.answer_callback_query(call.id, "Yeh request pehle hi process ho chuki hai!", show_alert=True)
        return

    if action == "approve":
        ensure_user(target_user)
        cursor.execute("UPDATE vip_requests SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET is_vip = 1 WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n✅ <b>STATUS: VIP ACTIVATED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(
                target_user,
                "👑 <b>BADHAI HO! AAPKA VIP PASS ACTIVATE HO GAYA HAI!</b>\n\n"
                "✅ Ab aapko roz <b>₹1.00 Daily Bonus</b> milega.\n"
                "✅ Aapke sabhi withdrawals <b>10 Minute mein Instant</b> process honge!",
                parse_mode="HTML"
            )
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE vip_requests SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n❌ <b>STATUS: REJECTED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, "❌ <b>VIP Payment Rejected!</b>\nAapka payment receive nahi hua ya screenshot fake tha.", parse_mode="HTML")
        except Exception:
            pass

# --- DAILY CHECK-IN BONUS ---
@bot.message_handler(func=lambda m: m.text == "📅 Daily Bonus")
def daily_checkin(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    vip = is_user_vip(user_id)
    bonus = VIP_DAILY_BONUS if vip else DAILY_BONUS
    now = int(time.time())
    cursor.execute("SELECT last_checkin FROM users WHERE user_id = ?", (user_id,))
    last_time = cursor.fetchone()[0] or 0
    cooldown = 86400

    if now - last_time >= cooldown:
        cursor.execute(
            "UPDATE users SET balance = balance + ?, earn_daily = earn_daily + ?, last_checkin = ? WHERE user_id = ?",
            (bonus, bonus, now, user_id)
        )
        conn.commit()
        new_bal = get_balance(user_id)
        badge = "👑 VIP Bonus" if vip else "Standard Bonus"
        bot.send_message(
            user_id,
            f"🎉 <b>Daily Check-in Successful! ({badge})</b>\n\n"
            f"💰 Aapko aaj ka <b>₹{fmt_rs(bonus)}</b> bonus mil gaya hai!\n"
            f"💳 <b>New Balance:</b> ₹{fmt_rs(new_bal)}\n\n"
            f"⏰ Agla bonus claim karne ke liye <b>24 ghante</b> baad wapas aayein.",
            parse_mode="HTML"
        )
    else:
        rem = cooldown - (now - last_time)
        hrs = rem // 3600
        mins = (rem % 3600) // 60
        secs = rem % 60
        bot.send_message(
            user_id,
            f"⏳ <b>Aaj ka Daily Bonus pehle hi claim ho chuka hai!</b>\n\n"
            f"🕒 <b>Bacha Hua Time:</b> {hrs} ghante, {mins} minute, {secs} second",
            parse_mode="HTML"
        )

# --- SELL GMAIL & GOOGLE CLOUD HANDLER ---
@bot.message_handler(func=lambda m: m.text == "💼 Sell Gmail / Cloud")
def sell_accounts_menu(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    g_active = get_setting("gmail_active", "0") == "1"
    g_rate = get_setting("gmail_rate", "10")
    c_active = get_setting("cloud_active", "0") == "1"
    c_rate = get_setting("cloud_rate", "150")

    markup = InlineKeyboardMarkup()
    g_label = f"📧 Sell Gmail Account (₹{g_rate})" if g_active else "📧 Sell Gmail (OFF ❌)"
    c_label = f"☁️ Sell Google Cloud (₹{c_rate})" if c_active else "☁️ Sell Google Cloud (OFF ❌)"
    markup.add(InlineKeyboardButton(g_label, callback_data="sell_gmail"))
    markup.add(InlineKeyboardButton(c_label, callback_data="sell_cloud"))

    bot.send_message(
        user_id,
        "💼 <b>Sell Gmail & Google Cloud Accounts</b>\n\n"
        f"• 📧 <b>Gmail Rate:</b> {'₹' + g_rate + ' (Available ✅)' if g_active else 'Abhi Band Hai ❌'}\n"
        f"• ☁️ <b>Google Cloud Rate:</b> {'₹' + c_rate + ' (Available ✅)' if c_active else 'Abhi Band Hai ❌'}\n\n"
        "Niche se category chunein:",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data in ["sell_gmail", "sell_cloud"])
def sell_select_type(call):
    user_id = call.from_user.id
    if call.data == "sell_gmail":
        if get_setting("gmail_active", "0") != "1":
            bot.answer_callback_query(call.id, "❌ Abhi Gmail buying band hai!", show_alert=True)
            return
        rate = float(get_setting("gmail_rate", "10"))
        acc_type = "Gmail Account"
        guide = f"📧 <b>Sell Gmail (₹{fmt_rs(rate)})</b>\nFresh Gmail aur Password niche likh kar bhejein (2FA OFF honi chahiye):"
    else:
        if get_setting("cloud_active", "0") != "1":
            bot.answer_callback_query(call.id, "❌ Abhi Google Cloud buying band hai!", show_alert=True)
            return
        rate = float(get_setting("cloud_rate", "150"))
        acc_type = "Google Cloud Account"
        guide = f"☁️ <b>Sell Google Cloud (₹{fmt_rs(rate)})</b>\nBilling active account ka Email aur Password niche likh kar bhejein:"

    bot.delete_message(user_id, call.message.message_id)
    msg = bot.send_message(user_id, guide, parse_mode="HTML")
    bot.register_next_step_handler(msg, process_sell_submission, acc_type, rate)

def process_sell_submission(message, acc_type, rate):
    user_id = message.from_user.id
    details = (message.text or "").strip()

    blocked = ["💰 Balance", "🔗 Refer & Earn", "📅 Daily Bonus", "🏆 Leaderboard", "💼 Sell Gmail / Cloud", "⚡ VIP Pass (Instant)", "🎟️ Promo Code", "📊 My Profile", "💸 Withdraw", "🆘 Support / Help", "/start"]
    if details in blocked or "App Task" in details or "Map Reviews" in details or "Shortlink Task" in details or len(details) < 8:
        bot.send_message(user_id, "❌ Submission Cancel!", reply_markup=main_menu())
        return

    cursor.execute("INSERT INTO sell_submissions (user_id, acc_type, rate, details, status) VALUES (?, ?, ?, ?, 'pending')", (user_id, acc_type, rate, details))
    sub_id = cursor.lastrowid
    conn.commit()

    bot.send_message(user_id, f"✅ <b>{acc_type} Submit Ho Gaya!</b> (Order #{sub_id})\nCheck hote hi ₹{fmt_rs(rate)} wallet mein add honge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rate)})", callback_data=f"s_approve_{sub_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"s_reject_{sub_id}")
    )
    bot.send_message(
        ADMIN_ID,
        f"💼 <b>NEW ACCOUNT SELL (#{sub_id})</b>\n"
        f"📦 {acc_type} | ₹{fmt_rs(rate)}\n"
        f"👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n\n"
        f"<pre>{html.escape(details)}</pre>",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("s_"))
def admin_sell_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    parts = call.data.split("_")
    action = parts[1]
    sub_id = int(parts[2])

    cursor.execute("SELECT user_id, acc_type, rate, status FROM sell_submissions WHERE id = ?", (sub_id,))
    row = cursor.fetchone()
    if not row or row[3] != "pending":
        bot.answer_callback_query(call.id, "Already processed!", show_alert=True)
        return

    target_user, acc_type, rate, _ = row
    if action == "approve":
        ensure_user(target_user)
        cursor.execute("UPDATE sell_submissions SET status = 'approved' WHERE id = ?", (sub_id,))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_sell = earn_sell + ? WHERE user_id = ?", (rate, rate, target_user))
        conn.commit()
        bot.edit_message_text(call.message.html_text + "\n\n✅ <b>APPROVED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 Aapka <b>{acc_type}</b> (#{sub_id}) approve ho gaya hai! <b>+₹{fmt_rs(rate)}</b> added.", parse_mode="HTML")
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE sell_submissions SET status = 'rejected' WHERE id = ?", (sub_id,))
        conn.commit()
        bot.edit_message_text(call.message.html_text + "\n\n❌ <b>REJECTED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"❌ Aapka <b>{acc_type}</b> (#{sub_id}) reject ho gaya hai.", parse_mode="HTML")
        except Exception:
            pass

# --- TOP 10 LEADERBOARD ---
@bot.message_handler(func=lambda m: m.text == "🏆 Leaderboard")
def show_leaderboard(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    top_users = get_top_referrers(10)
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    lines = ["🏆 <b>TOP 10 REFERRERS LEADERBOARD</b>\n"]
    if not top_users:
        lines.append("Abhi tak kisi ne referral nahi banaya hai. Pehle refer karke <b>Rank #1 (₹30 Prize)</b> hasil karein!\n")
    else:
        for idx, (uid, fname, rcount) in enumerate(top_users):
            prize = LEADERBOARD_PRIZES[idx]
            lines.append(f"{medals[idx]} <b>{html.escape(fname)[:15]}</b> — {rcount} Refs | 🎁 <b>₹{prize}</b>")

    lines.append("\n📌 <b>Prizes:</b> 1st: ₹30 | 2nd: ₹20 | 3rd: ₹15 | 4th: ₹10 | 5th: ₹8 | 6th: ₹6 | 7th: ₹5 | 8th: ₹4 | 9th: ₹3 | 10th: ₹2")
    bot.send_message(user_id, "\n".join(lines), parse_mode="HTML")

# --- PROMO CODE / LIFAFA CLAIM ---
@bot.message_handler(func=lambda m: m.text == "🎟️ Promo Code")
def ask_promo_code(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    msg = bot.send_message(user_id, "🎟️ Channel (@Realearner8) par diya gaya <b>Secret Promo Code</b> likh kar bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, redeem_promo_code)

def redeem_promo_code(message):
    user_id = message.from_user.id
    code = (message.text or "").strip().upper()
    cursor.execute("SELECT amount, max_uses, used_count FROM promo_codes WHERE code = ?", (code,))
    promo = cursor.fetchone()
    if not promo:
        bot.send_message(user_id, "❌ <b>Invalid Promo Code!</b>", parse_mode="HTML", reply_markup=main_menu())
        return
    amount, max_uses, used_count = promo
    cursor.execute("SELECT 1 FROM promo_claims WHERE user_id = ? AND code = ?", (user_id, code))
    if cursor.fetchone():
        bot.send_message(user_id, "⚠️ Aap yeh code pehle hi claim kar chuke hain!", reply_markup=main_menu())
        return
    if used_count >= max_uses:
        bot.send_message(user_id, f"😢 <b>Lifafa Over!</b> ({max_uses} users limit poori ho chuki hai)", parse_mode="HTML", reply_markup=main_menu())
        return

    cursor.execute("INSERT INTO promo_claims (user_id, code) VALUES (?, ?)", (user_id, code))
    cursor.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?", (code,))
    cursor.execute("UPDATE users SET balance = balance + ?, earn_promo = earn_promo + ? WHERE user_id = ?", (amount, amount, user_id))
    conn.commit()
    bot.send_message(user_id, f"🎉 <b>Lifafa Claimed!</b> +₹{fmt_rs(amount)} added!", parse_mode="HTML", reply_markup=main_menu())

# --- MY PROFILE ---
@bot.message_handler(func=lambda m: m.text == "📊 My Profile")
def my_profile(message):
    user_id = message.from_user.id
    fname = message.from_user.first_name or "User"
    ensure_user(user_id, fname)
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("""
        SELECT balance, is_vip, earn_refer, earn_daily, earn_app, earn_review, earn_promo, earn_sell, earn_shortlink, total_withdrawn
        FROM users WHERE user_id = ?
    """, (user_id,))
    bal, vip, e_ref, e_day, e_app, e_rev, e_pro, e_sell, e_sl, t_wd = cursor.fetchone()
    total_refs, active_refs, left_refs = get_referral_stats(user_id)
    status_txt = "👑 VIP Member (Instant Withdraw)" if vip == 1 else "Standard Member"

    bot.send_message(
        user_id,
        f"📊 <b>MY PROFILE & EARNING REPORT</b>\n\n"
        f"👤 <b>Name:</b> {html.escape(fname)}\n"
        f"🎖️ <b>Account Status:</b> {status_txt}\n"
        f"💰 <b>Current Balance:</b> ₹{fmt_rs(bal)}\n\n"
        f"👥 <b>Referrals:</b> {total_refs} (Active: {active_refs} | Left: {left_refs})\n\n"
        f"💵 <b>Earning Breakdown:</b>\n"
        f"• 🔗 Refer & Earn: ₹{fmt_rs(e_ref)}\n"
        f"• 📅 Daily Check-in: ₹{fmt_rs(e_day)}\n"
        f"• 🔗 Shortlink Task: ₹{fmt_rs(e_sl)}\n"
        f"• 🎁 ProRewards App: ₹{fmt_rs(e_app)}\n"
        f"• 🗺️ Map Reviews: ₹{fmt_rs(e_rev)}\n"
        f"• 💼 Gmail / Cloud Sell: ₹{fmt_rs(e_sell)}\n"
        f"• 🎟️ Promo Codes: ₹{fmt_rs(e_pro)}\n\n"
        f"🏦 <b>Total Withdrawn:</b> ₹{fmt_rs(t_wd)}",
        parse_mode="HTML"
    )

# --- MAP REVIEWS TASK ---
@bot.message_handler(func=lambda m: m.text and "Map Reviews" in m.text)
def map_reviews_handler(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    is_active = get_setting("review_active", "0")
    rev_link = get_setting("review_link", "")

    if is_active != "1" or not rev_link:
        bot.send_message(user_id, "⏳ <b>Abhi Map Reviews available nahi hain!</b> Request Admin ko bhej di gayi hai.", parse_mode="HTML")
        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(ADMIN_ID, f"🔔 <b>MAP REVIEW DEMAND:</b> {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>", parse_mode="HTML")
        return

    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] in ["approved", "pending"]:
        bot.send_message(user_id, "✅ Aap pehle hi review submit kar chuke hain!")
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📍 Open Google Maps", url=rev_link))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data="submit_review"))
    bot.send_message(user_id, f"🗺️ <b>Map Review Task (₹{fmt_rs(REVIEW_REWARD)})</b>\n5-Star review dekar screenshot submit karein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "submit_review")
def ask_review_screenshot(call):
    msg = bot.send_message(call.from_user.id, "📸 Review ka Screenshot bhejein:")
    bot.register_next_step_handler(msg, receive_review_screenshot)

def receive_review_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    cursor.execute("INSERT OR REPLACE INTO review_tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()
    bot.send_message(user_id, "✅ Review Screenshot Submitted!", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(REVIEW_REWARD)})", callback_data=f"r_approve_{user_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"r_reject_{user_id}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"🗺️ <b>MAP REVIEW PROOF</b> | <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("r_"))
def admin_review_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, uid_str = call.data.split("_")
    target_user = int(uid_str)
    if action == "approve":
        cursor.execute("UPDATE review_tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_review = earn_review + ? WHERE user_id = ?", (REVIEW_REWARD, REVIEW_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 Map Review Approved! +₹{fmt_rs(REVIEW_REWARD)} added.")
        except Exception:
            pass
    else:
        cursor.execute("UPDATE review_tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

# --- APP TASK ---
@bot.message_handler(func=lambda m: m.text and "App Task" in m.text)
def app_task(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] in ["approved", "pending"]:
        bot.send_message(user_id, "✅ Aap pehle hi App Task submit kar chuke hain!")
        return
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📲 Download ProRewards", url=APP_LINK))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data="submit_task"))
    bot.send_message(user_id, f"🎁 <b>ProRewards Task (₹{fmt_rs(TASK_REWARD)})</b>\nCode: <code>{APP_REF_CODE}</code> use karke screenshot bhejein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "submit_task")
def ask_task_screenshot(call):
    msg = bot.send_message(call.from_user.id, "📸 App ka Screenshot bhejein:")
    bot.register_next_step_handler(msg, receive_task_screenshot)

def receive_task_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    cursor.execute("INSERT OR REPLACE INTO tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()
    bot.send_message(user_id, "✅ App Screenshot Submitted!", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(TASK_REWARD)})", callback_data=f"t_approve_{user_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"t_reject_{user_id}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"📸 <b>APP TASK PROOF</b> | <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("t_"))
def admin_task_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, uid_str = call.data.split("_")
    target_user = int(uid_str)
    if action == "approve":
        cursor.execute("UPDATE tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_app = earn_app + ? WHERE user_id = ?", (TASK_REWARD, TASK_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 ProRewards Task Approved! +₹{fmt_rs(TASK_REWARD)} added.")
        except Exception:
            pass
    else:
        cursor.execute("UPDATE tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

# --- BALANCE, REFER & WITHDRAW ---
@bot.message_handler(func=lambda m: m.text == "💰 Balance")
def check_balance(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    vip = is_user_vip(user_id)
    total, active, left = get_referral_stats(user_id)
    time_txt = "⚡ 10 Mins (VIP Instant)" if vip else "3 to 4 Days"
    bot.send_message(
        user_id,
        f"💰 <b>Aapka Current Balance:</b> ₹{fmt_rs(bal)}\n"
        f"👥 <b>Total Referrals:</b> {total} (Active: {active})\n\n"
        f"💸 <b>Minimum Withdraw:</b> ₹{fmt_rs(MIN_WITHDRAW)}\n"
        f"⚠️ <b>Withdraw Fee:</b> ₹{fmt_rs(WITHDRAW_FEE)}\n"
        f"⏳ <b>Processing Time:</b> {time_txt}",
        parse_mode="HTML"
    )

@bot.message_handler(func=lambda m: m.text == "🔗 Refer & Earn")
def refer_link(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    bot_username = bot.get_me().username
    link = f"https://t.me/{bot_username}?start={user_id}"
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📢 Official Channel", url="https://t.me/Realearner8"))
    markup.add(InlineKeyboardButton("👥 Official Group", url="https://t.me/Realearner80"))
    bot.send_message(
        user_id,
        f"🎁 <b>Har Valid Refer par ₹{fmt_rs(REFER_BONUS)} Kamayein!</b>\n\n"
        f"🔗 <b>Aapka Referral Link:</b>\n<code>{link}</code>",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.message_handler(func=lambda m: m.text == "💸 Withdraw")
def withdraw_step1(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    vip = is_user_vip(user_id)
    time_txt = "⚡ 10 Mins (VIP Instant)" if vip else "3 to 4 Days"

    if bal < MIN_WITHDRAW:
        bot.send_message(user_id, f"❌ Minimum Withdraw ₹{fmt_rs(MIN_WITHDRAW)} hai. Aapka balance: ₹{fmt_rs(bal)}")
    else:
        final_payout = round(bal - WITHDRAW_FEE, 2)
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📲 UPI Transfer", callback_data="wd_UPI"))
        markup.add(InlineKeyboardButton("🛒 Amazon Gift Card", callback_data="wd_Amazon Gift Card"))
        markup.add(InlineKeyboardButton("▶️ Google Play Redeem Code", callback_data="wd_Google Play Code"))
        bot.send_message(
            user_id,
            f"✅ <b>Balance:</b> ₹{fmt_rs(bal)} | <b>Fee:</b> ₹{fmt_rs(WITHDRAW_FEE)}\n"
            f"💵 <b>Net Payout:</b> ₹{fmt_rs(final_payout)}\n"
            f"⏳ <b>Time:</b> {time_txt}\n\nPayment method chunein:",
            reply_markup=markup,
            parse_mode="HTML"
        )

@bot.callback_query_handler(func=lambda call: call.data.startswith("wd_"))
def withdraw_method(call):
    method = call.data.split("_", 1)[1]
    user_id = call.from_user.id
    bot.delete_message(user_id, call.message.message_id)
    prompt = "Apna <b>UPI ID</b> likh kar bhejein:" if method == "UPI" else f"Apna <b>Email ID</b> likh kar bhejein ({method} ke liye):"
    msg = bot.send_message(user_id, prompt, parse_mode="HTML")
    bot.register_next_step_handler(msg, process_withdraw, method)

def process_withdraw(message, method):
    user_id = message.from_user.id
    details = (message.text or "").strip()
    if len(details) < 5 or details.startswith("/"):
        bot.send_message(user_id, "❌ Invalid Details! Dubara Withdraw button dabayein.", reply_markup=main_menu())
        return

    bal = get_balance(user_id)
    vip = is_user_vip(user_id)
    if bal >= MIN_WITHDRAW:
        final_payout = round(bal - WITHDRAW_FEE, 2)
        total, active, left = get_referral_stats(user_id)
        cursor.execute("UPDATE users SET balance = 0.0, total_withdrawn = total_withdrawn + ? WHERE user_id = ?", (bal, user_id))
        conn.commit()

        time_msg = "⚡ <b>VIP Priority:</b> 10 minute mein payment mil jayegi!" if vip else "⏳ Payment <b>3 to 4 days</b> mein bhej di jayegi!"
        vip_tag = "👑 VIP INSTANT WITHDRAW" if vip else "🔔 NEW WITHDRAW REQUEST"

        bot.send_message(
            user_id,
            f"✅ <b>Withdraw Request Submitted!</b>\n"
            f"💵 Net Payout: ₹{fmt_rs(final_payout)} ({method})\n"
            f"📝 Details: <code>{html.escape(details)}</code>\n\n{time_msg}",
            parse_mode="HTML",
            reply_markup=main_menu()
        )

        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(
            ADMIN_ID,
            f"{vip_tag}\n\n"
            f"👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n"
            f"💵 <b>Payable:</b> ₹{fmt_rs(final_payout)} | <b>Method:</b> {method}\n"
            f"📝 <b>Details:</b> <code>{html.escape(details)}</code>\n"
            f"📊 Refs: Total {total} | Active {active} | Left {left}\n\n"
            f"<code>/msg {user_id} Aapka ₹{fmt_rs(final_payout)} {method} bhej diya gaya hai: </code>",
            parse_mode="HTML"
        )

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
