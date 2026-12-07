import os
import time
import sqlite3
import threading
from datetime import datetime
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
REFER_BONUS = 3.0
DAILY_BONUS = 0.50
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
    last_checkin INTEGER DEFAULT 0,
    joined_at INTEGER DEFAULT 0,
    last_active INTEGER DEFAULT 0,
    earn_refer REAL DEFAULT 0.0,
    earn_daily REAL DEFAULT 0.0,
    earn_app REAL DEFAULT 0.0,
    earn_review REAL DEFAULT 0.0,
    earn_promo REAL DEFAULT 0.0,
    total_withdrawn REAL DEFAULT 0.0
)
""")

# Safely add new columns if upgrading from older DB
new_cols = [
    ("first_name", "TEXT DEFAULT 'User'"),
    ("last_checkin", "INTEGER DEFAULT 0"),
    ("joined_at", "INTEGER DEFAULT 0"),
    ("last_active", "INTEGER DEFAULT 0"),
    ("earn_refer", "REAL DEFAULT 0.0"),
    ("earn_daily", "REAL DEFAULT 0.0"),
    ("earn_app", "REAL DEFAULT 0.0"),
    ("earn_review", "REAL DEFAULT 0.0"),
    ("earn_promo", "REAL DEFAULT 0.0"),
    ("total_withdrawn", "REAL DEFAULT 0.0")
]
for col_name, col_type in new_cols:
    try:
        cursor.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")
    except Exception:
        pass

cursor.execute("CREATE TABLE IF NOT EXISTS tasks (user_id INTEGER PRIMARY KEY, status TEXT DEFAULT 'none')")
cursor.execute("CREATE TABLE IF NOT EXISTS review_tasks (user_id INTEGER PRIMARY KEY, status TEXT DEFAULT 'none')")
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
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("💰 Balance", "🔗 Refer & Earn")
    markup.row("📅 Daily Bonus", "🏆 Leaderboard")
    markup.row(f"🎁 App Task (₹{fmt_rs(TASK_REWARD)})", f"🗺️ Map Reviews (₹{fmt_rs(REVIEW_REWARD)})")
    markup.row("🎟️ Promo Code", "📊 My Profile")
    markup.row("💸 Withdraw")
    return markup

# --- ADMIN PANEL & COMMANDS ---
@bot.message_handler(commands=['admin'])
def admin_help(message):
    if message.from_user.id != ADMIN_ID:
        return
    rev_status = "ON ✅" if get_setting("review_active", "0") == "1" else "OFF ❌"
    bot.send_message(
        ADMIN_ID,
        f"👑 <b>ADMIN CONTROL PANEL</b>\n\n"
        f"🗺️ Map Reviews Status: <b>{rev_status}</b>\n\n"
        f"📊 <b>1. Bot & Monthly Users Insights:</b>\n"
        f"<code>/insights</code>\n\n"
        f"🎟️ <b>2. Create Lifafa / Promo Code:</b>\n"
        f"<code>/addcode CODE AMOUNT LIMIT</code>\n"
        f"<i>Example (7 users ko ₹2):</i> <code>/addcode REAL7 2 7</code>\n\n"
        f"🗑️ <b>3. Delete / Stop Promo Code:</b>\n"
        f"<code>/delcode CODE</code>\n\n"
        f"🏆 <b>4. Send Prizes to Top 10 Leaderboard:</b>\n"
        f"<code>/paytop10</code>\n\n"
        f"📢 <b>5. Broadcast Update to All Users:</b>\n"
        f"<code>/broadcast Naya feature aa gaya hai!</code>\n\n"
        f"💬 <b>6. Personal Msg / Gift Card to User:</b>\n"
        f"<code>/msg USER_ID Aapka Gift Card Code: XXXX</code>\n\n"
        f"🗺️ <b>7. Map Reviews ON / OFF:</b>\n"
        f"<code>/setreview https://maps.app.goo.gl/link</code>\n"
        f"<code>/offreview</code>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['insights'])
def bot_insights(message):
    if message.from_user.id != ADMIN_ID:
        return
    now = int(time.time())
    day_ago = now - 86400
    month_ago = now - (30 * 86400)

    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM users WHERE last_active >= ? OR joined_at >= ?", (month_ago, month_ago))
    monthly_users = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM users WHERE joined_at >= ?", (day_ago,))
    today_joined = cursor.fetchone()[0]

    cursor.execute("SELECT SUM(balance), SUM(total_withdrawn) FROM users")
    sums = cursor.fetchone()
    total_wallet = sums[0] or 0.0
    total_paid = sums[1] or 0.0

    cursor.execute("SELECT code, amount, used_count, max_uses FROM promo_codes")
    promos = cursor.fetchall()
    promo_text = "\n".join([f"• <code>{c}</code>: ₹{fmt_rs(a)} ({u}/{m} claimed)" for c, a, u, m in promos]) or "None"

    bot.send_message(
        ADMIN_ID,
        f"📈 <b>BOT INSIGHTS & ANALYTICS</b>\n\n"
        f"👥 <b>Total Registered Users:</b> {total_users}\n"
        f"🗓️ <b>Monthly Active Users (30 Days):</b> {monthly_users}\n"
        f"🆕 <b>New Users Today (24h):</b> {today_joined}\n\n"
        f"💰 <b>Users Wallet Balance (Pending):</b> ₹{fmt_rs(total_wallet)}\n"
        f"💸 <b>Total Withdrawn / Paid:</b> ₹{fmt_rs(total_paid)}\n\n"
        f"🎟️ <b>Active Lifafa Codes:</b>\n{promo_text}",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['addcode'])
def add_promo_code(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 4:
        bot.send_message(ADMIN_ID, "❌ Sahi format use karein:\n<code>/addcode CODE AMOUNT LIMIT</code>\nExample: <code>/addcode REAL7 2 7</code>", parse_mode="HTML")
        return

    code = parts[1].upper().strip()
    try:
        amount = float(parts[2])
        limit = int(parts[3])
    except ValueError:
        bot.send_message(ADMIN_ID, "❌ Amount aur Limit numbers mein likhein. Example: <code>/addcode REAL7 2 7</code>", parse_mode="HTML")
        return

    cursor.execute("INSERT OR REPLACE INTO promo_codes (code, amount, max_uses, used_count) VALUES (?, ?, ?, 0)", (code, amount, limit))
    cursor.execute("DELETE FROM promo_claims WHERE code = ?", (code,))
    conn.commit()

    bot.send_message(
        ADMIN_ID,
        f"✅ <b>New Lifafa / Promo Code Created!</b>\n\n"
        f"🎟️ <b>Code:</b> <code>{code}</code>\n"
        f"💰 <b>Reward:</b> ₹{fmt_rs(amount)}\n"
        f"👥 <b>Limit:</b> First {limit} Users\n\n"
        f"<i>Ab is code ko apne channel @Realearner8 par post kar dein!</i>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['delcode'])
def delete_promo_code(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        bot.send_message(ADMIN_ID, "❌ Format: <code>/delcode CODE</code>", parse_mode="HTML")
        return
    code = parts[1].upper().strip()
    cursor.execute("DELETE FROM promo_codes WHERE code = ?", (code,))
    conn.commit()
    bot.send_message(ADMIN_ID, f"🗑️ Promo code <code>{code}</code> delete kar diya gaya hai.", parse_mode="HTML")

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
        report.append(f"#{idx+1} {fname} ({rcount} refs) → <b>+₹{prize}</b>")
        try:
            bot.send_message(
                uid,
                f"🏆 <b>CONGRATULATIONS!</b>\n\n"
                f"Aap Top Referrers Leaderboard mein <b>Rank #{idx+1}</b> par aaye hain!\n"
                f"Aapke wallet mein <b>₹{prize}</b> bonus add kar diya gaya hai!",
                parse_mode="HTML"
            )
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
        bot.send_message(ADMIN_ID, "❌ Example: <code>/broadcast Naya feature aa gaya hai!</code>", parse_mode="HTML")
        return

    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    sent, failed = 0, 0
    bot.send_message(ADMIN_ID, f"⏳ {len(users)} users ko update message bheja ja raha hai...")

    for (uid,) in users:
        try:
            bot.send_message(uid, f"📢 <b>NEW UPDATE!</b>\n\n{text}", parse_mode="HTML", reply_markup=main_menu())
            sent += 1
        except Exception:
            failed += 1

    bot.send_message(ADMIN_ID, f"✅ <b>Broadcast Complete!</b>\n• Delivered: {sent}\n• Failed: {failed}", parse_mode="HTML")

@bot.message_handler(commands=['msg'])
def direct_user_msg(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Format: <code>/msg USER_ID Message</code>", parse_mode="HTML")
        return

    target_id = int(parts[1])
    reply_text = parts[2]
    try:
        bot.send_message(target_id, f"📩 <b>Message from Admin:</b>\n\n{reply_text}", parse_mode="HTML")
        bot.send_message(ADMIN_ID, f"✅ Message user <code>{target_id}</code> ko bhej diya gaya hai!", parse_mode="HTML")
    except Exception as e:
        bot.send_message(ADMIN_ID, f"❌ Message nahi ja saka: {e}")

@bot.message_handler(commands=['setreview'])
def set_review_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    link = message.text.replace("/setreview", "", 1).strip()
    if not link.startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Example: <code>/setreview https://maps.app.goo.gl/xyz</code>", parse_mode="HTML")
        return
    set_setting("review_active", "1")
    set_setting("review_link", link)
    cursor.execute("DELETE FROM review_tasks")
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>Map Reviews Task ON ho gaya hai!</b>\nLink: {link}", parse_mode="HTML", disable_web_page_preview=True)

@bot.message_handler(commands=['offreview'])
def off_review_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("review_active", "0")
    bot.send_message(ADMIN_ID, "🛑 <b>Map Reviews Task OFF kar diya gaya hai.</b>", parse_mode="HTML")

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
            f"👋 <b>Welcome {fname}!</b>\n\nBot use karne aur paise kamane ke liye pehle hamare <b>Channel aur Group dono</b> ko join karein:\n\n1️⃣ https://t.me/Realearner8\n2️⃣ https://t.me/Realearner80",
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
                bot.send_message(ref_by, f"🎉 <b>New Referral!</b>\nAapke friend ne channel aur group dono join kar liye hain. Aapke wallet mein <b>₹{fmt_rs(REFER_BONUS)}</b> add ho gaye hain!", parse_mode="HTML")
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
        bot.send_message(user_id, "✅ Verification Successful! Ab aap refer karke aur tasks complete karke kama sakte hain.", reply_markup=main_menu())
    else:
        bot.answer_callback_query(call.id, "❌ Aapne abhi tak Channel aur Group dono join nahi kiye hain!", show_alert=True)

# --- 1. DAILY CHECK-IN BONUS (₹0.50 + COUNTDOWN TIMER) ---
@bot.message_handler(func=lambda m: m.text == "📅 Daily Bonus")
def daily_checkin(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    now = int(time.time())
    cursor.execute("SELECT last_checkin FROM users WHERE user_id = ?", (user_id,))
    last_time = cursor.fetchone()[0] or 0
    cooldown = 86400  # 24 Hours in seconds

    if now - last_time >= cooldown:
        cursor.execute(
            "UPDATE users SET balance = balance + ?, earn_daily = earn_daily + ?, last_checkin = ? WHERE user_id = ?",
            (DAILY_BONUS, DAILY_BONUS, now, user_id)
        )
        conn.commit()
        new_bal = get_balance(user_id)
        bot.send_message(
            user_id,
            f"🎉 <b>Daily Check-in Successful!</b>\n\n"
            f"💰 Aapko aaj ka <b>₹{fmt_rs(DAILY_BONUS)}</b> bonus mil gaya hai!\n"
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
            f"🕒 <b>Bacha Hua Time:</b> {hrs} ghante, {mins} minute, {secs} second\n\n"
            f"💡 <i>Tab tak aap Refer & Earn ya Tasks complete karke aur zyada kama sakte hain!</i>",
            parse_mode="HTML"
        )

# --- 2. TOP 10 LEADERBOARD ---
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
            safe_name = fname.replace("<", "").replace(">", "")[:15]
            lines.append(f"{medals[idx]} <b>{safe_name}</b> — {rcount} Refs | 🎁 Prize: <b>₹{prize}</b>")

    lines.append("\n📌 <b>Leaderboard Prize List (Rank 1 to 10):</b>")
    lines.append("1st: ₹30 | 2nd: ₹20 | 3rd: ₹15 | 4th: ₹10 | 5th: ₹8")
    lines.append("6th: ₹6 | 7th: ₹5 | 8th: ₹4 | 9th: ₹3 | 10th: ₹2")
    lines.append("\n🔥 <i>Zyada se zyada dosto ko refer karein aur Top 10 mein aakar extra cash prize jeetein!</i>")

    bot.send_message(user_id, "\n".join(lines), parse_mode="HTML")

# --- 3. PROMO CODE / LIFAFA CLAIM ---
@bot.message_handler(func=lambda m: m.text == "🎟️ Promo Code")
def ask_promo_code(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    msg = bot.send_message(
        user_id,
        "🎟️ <b>Promo Code / Lifafa Claim</b>\n\n"
        "Hamare channel (@Realearner8) par diya gaya <b>Secret Promo Code</b> likh kar bhejein:",
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, redeem_promo_code)

def redeem_promo_code(message):
    user_id = message.from_user.id
    code = (message.text or "").strip().upper()

    if code in ["💰 BALANCE", "🔗 REFER & EARN", "📅 DAILY BONUS", "🏆 LEADERBOARD", "🎟️ PROMO CODE", "📊 MY PROFILE", "💸 WITHDRAW", "/START"] or "APP TASK" in code or "MAP REVIEWS" in code:
        bot.send_message(user_id, "❌ Promo code cancel kar diya gaya.", reply_markup=main_menu())
        return

    cursor.execute("SELECT amount, max_uses, used_count FROM promo_codes WHERE code = ?", (code,))
    promo = cursor.fetchone()

    if not promo:
        bot.send_message(user_id, "❌ <b>Invalid Promo Code!</b> Yeh code galat hai ya expire ho chuka hai.", parse_mode="HTML", reply_markup=main_menu())
        return

    amount, max_uses, used_count = promo

    cursor.execute("SELECT 1 FROM promo_claims WHERE user_id = ? AND code = ?", (user_id, code))
    if cursor.fetchone():
        bot.send_message(user_id, "⚠️ Aap yeh Promo Code pehle hi claim kar chuke hain!", parse_mode="HTML", reply_markup=main_menu())
        return

    if used_count >= max_uses:
        bot.send_message(user_id, f"😢 <b>Lifafa Over!</b> Is code ki limit ({max_uses} users) poori ho chuki hai. Agli baar jaldi try karein!", parse_mode="HTML", reply_markup=main_menu())
        return

    cursor.execute("INSERT INTO promo_claims (user_id, code) VALUES (?, ?)", (user_id, code))
    cursor.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?", (code,))
    cursor.execute("UPDATE users SET balance = balance + ?, earn_promo = earn_promo + ? WHERE user_id = ?", (amount, amount, user_id))
    conn.commit()

    new_bal = get_balance(user_id)
    bot.send_message(
        user_id,
        f"🎉 <b>Lifafa Claimed Successfully!</b>\n\n"
        f"🎟️ Code: <code>{code}</code>\n"
        f"💰 Reward Added: <b>+₹{fmt_rs(amount)}</b>\n"
        f"💳 <b>New Balance:</b> ₹{fmt_rs(new_bal)}",
        parse_mode="HTML",
        reply_markup=main_menu()
    )

# --- 4. MY PROFILE & EARNING BREAKDOWN ---
@bot.message_handler(func=lambda m: m.text == "📊 My Profile")
def my_profile(message):
    user_id = message.from_user.id
    fname = message.from_user.first_name or "User"
    ensure_user(user_id, fname)
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("""
        SELECT balance, earn_refer, earn_daily, earn_app, earn_review, earn_promo, total_withdrawn
        FROM users WHERE user_id = ?
    """, (user_id,))
    row = cursor.fetchone()
    bal, e_ref, e_day, e_app, e_rev, e_pro, t_wd = row
    total_refs, active_refs, left_refs = get_referral_stats(user_id)

    bot.send_message(
        user_id,
        f"📊 <b>MY PROFILE & EARNING REPORT</b>\n\n"
        f"👤 <b>Name:</b> {fname}\n"
        f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
        f"💰 <b>Current Balance:</b> ₹{fmt_rs(bal)}\n\n"
        f"👥 <b>Referral Summary:</b>\n"
        f"• Total Referred: {total_refs}\n"
        f"• ✅ Active Members: {active_refs}\n"
        f"• ❌ Left Channel/Group: {left_refs}\n\n"
        f"💵 <b>Kis Task se Kitna Kamaya:</b>\n"
        f"• 🔗 Refer & Earn: ₹{fmt_rs(e_ref)}\n"
        f"• 📅 Daily Check-in: ₹{fmt_rs(e_day)}\n"
        f"• 🎁 ProRewards App Task: ₹{fmt_rs(e_app)}\n"
        f"• 🗺️ Map Reviews Task: ₹{fmt_rs(e_rev)}\n"
        f"• 🎟️ Promo Codes / Lifafa: ₹{fmt_rs(e_pro)}\n\n"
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
        bot.send_message(
            user_id,
            "⏳ <b>Abhi Google Map Reviews task available nahi hai!</b>\n\n"
            "✅ Aapki request Admin ko bhej di gayi hai. Jaise hi naya review task aayega, aapko notification mil jayega!",
            parse_mode="HTML"
        )
        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(
            ADMIN_ID,
            f"🔔 <b>NEW MAP REVIEW DEMAND REQUEST</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n\n"
            f"💡 <i>Task ON karne ke liye bhejein:</i>\n"
            f"<code>/setreview YOUR_MAPS_LINK</code>",
            parse_mode="HTML"
        )
        return

    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    status = row[0] if row else "none"

    if status == "approved":
        bot.send_message(user_id, f"✅ Aap yeh Map Review task complete kar chuke hain aur aapko <b>₹{fmt_rs(REVIEW_REWARD)}</b> mil chuke hain!", parse_mode="HTML")
        return
    elif status == "pending":
        bot.send_message(user_id, "⏳ Aapka review screenshot pehle hi submit ho chuka hai aur Admin verification ke liye pending hai!", parse_mode="HTML")
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📍 Open Google Maps & Review", url=rev_link))
    markup.add(InlineKeyboardButton("📸 Submit Review Screenshot", callback_data="submit_review"))

    bot.send_message(
        user_id,
        f"🗺️ <b>Google Map Review Task — Earn ₹{fmt_rs(REVIEW_REWARD)}!</b>\n\n"
        f"1️⃣ Niche diye gaye button se Google Maps link kholein.\n"
        f"2️⃣ <b>5-Star Rating</b> aur ek accha sa positive review post karein.\n"
        f"3️⃣ Apne posted review ka <b>Screenshot</b> lein aur niche <b>📸 Submit Review Screenshot</b> button dabakar bhej dein.\n\n"
        f"✅ Admin check karte hi aapke wallet mein <b>₹{fmt_rs(REVIEW_REWARD)}</b> add ho jayenge!",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "submit_review")
def ask_review_screenshot(call):
    user_id = call.from_user.id
    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] in ["pending", "approved"]:
        bot.answer_callback_query(call.id, "Aap pehle hi screenshot bhej chuke hain!", show_alert=True)
        return

    msg = bot.send_message(user_id, "📸 Ab apne <b>Google Map Review ka Screenshot (Photo)</b> yahan bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_review_screenshot)

def receive_review_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ <b>Sirf Photo/Screenshot bhejein!</b> Dubara try karne ke liye <b>🗺️ Map Reviews</b> button dabayein.", parse_mode="HTML", reply_markup=main_menu())
        return

    photo_id = message.photo[-1].file_id
    cursor.execute("INSERT OR REPLACE INTO review_tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()

    bot.send_message(user_id, f"✅ <b>Review Screenshot Submit Ho Gaya!</b>\nAdmin verify karte hi aapke wallet mein <b>₹{fmt_rs(REVIEW_REWARD)}</b> add ho jayenge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(REVIEW_REWARD)})", callback_data=f"r_approve_{user_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"r_reject_{user_id}")
    )
    bot.send_photo(
        ADMIN_ID,
        photo_id,
        caption=(
            f"🗺️ <b>NEW MAP REVIEW PROOF</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"💰 <b>Reward:</b> ₹{fmt_rs(REVIEW_REWARD)}"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("r_"))
def admin_review_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    parts = call.data.split("_")
    action = parts[1]
    target_user = int(parts[2])

    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (target_user,))
    row = cursor.fetchone()
    if not row or row[0] != "pending":
        bot.answer_callback_query(call.id, "Yeh review pehle hi process ho chuka hai!", show_alert=True)
        return

    if action == "approve":
        ensure_user(target_user)
        cursor.execute("UPDATE review_tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_review = earn_review + ? WHERE user_id = ?", (REVIEW_REWARD, REVIEW_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n✅ <b>STATUS: APPROVED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 <b>Badhai Ho!</b>\nAapka Google Map Review approve ho gaya hai aur aapke wallet mein <b>₹{fmt_rs(REVIEW_REWARD)}</b> add kar diye gaye hain!", parse_mode="HTML")
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE review_tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n❌ <b>STATUS: REJECTED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, "❌ <b>Map Review Rejected!</b>\nAapka review live nahi dikh raha ya screenshot sahi nahi hai. Sahi screenshot dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- APP TASK ---
@bot.message_handler(func=lambda m: m.text and "App Task" in m.text)
def app_task(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    status = row[0] if row else "none"

    if status == "approved":
        bot.send_message(user_id, f"✅ Aap yeh App Task pehle hi complete kar chuke hain aur aapko <b>₹{fmt_rs(TASK_REWARD)}</b> mil chuke hain!", parse_mode="HTML")
        return
    elif status == "pending":
        bot.send_message(user_id, "⏳ Aapka screenshot pehle hi submit ho chuka hai aur Admin verification ke liye pending hai!", parse_mode="HTML")
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📲 Download ProRewards App", url=APP_LINK))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data="submit_task"))

    bot.send_message(
        user_id,
        f"🎁 <b>Special Task — Turant ₹{fmt_rs(TASK_REWARD)} Kamayein!</b>\n\n"
        f"1️⃣ Niche diye gaye button se <b>ProRewards</b> app download karein.\n\n"
        f"2️⃣ Signup karte waqt hamara Referral Code zaroor daalein (tap karke copy karein):\n🔑 <code>{APP_REF_CODE}</code>\n\n"
        f"3️⃣ Register karne ke baad app ka <b>Screenshot</b> lein aur niche <b>📸 Submit Screenshot</b> button dabakar bhej dein.\n\n"
        f"✅ Admin check karte hi aapke wallet mein <b>₹{fmt_rs(TASK_REWARD)}</b> add ho jayenge!",
        reply_markup=markup,
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.callback_query_handler(func=lambda call: call.data == "submit_task")
def ask_task_screenshot(call):
    user_id = call.from_user.id
    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] in ["pending", "approved"]:
        bot.answer_callback_query(call.id, "Aap pehle hi screenshot bhej chuke hain!", show_alert=True)
        return

    msg = bot.send_message(user_id, "📸 Ab apna <b>ProRewards App ka Screenshot (Photo)</b> yahan bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_task_screenshot)

def receive_task_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ <b>Sirf Photo/Screenshot bhejein!</b> Dubara try karne ke liye menu mein <b>🎁 App Task</b> button dabayein.", parse_mode="HTML", reply_markup=main_menu())
        return

    photo_id = message.photo[-1].file_id
    cursor.execute("INSERT OR REPLACE INTO tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()

    bot.send_message(user_id, f"✅ <b>Screenshot Submit Ho Gaya!</b>\nAdmin verify karte hi aapke wallet mein <b>₹{fmt_rs(TASK_REWARD)}</b> add ho jayenge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(TASK_REWARD)})", callback_data=f"t_approve_{user_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"t_reject_{user_id}")
    )
    bot.send_photo(
        ADMIN_ID,
        photo_id,
        caption=(
            f"📸 <b>NEW APP TASK PROOF</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"🔑 <b>Expected Code:</b> <code>{APP_REF_CODE}</code>\n"
            f"💰 <b>Reward:</b> ₹{fmt_rs(TASK_REWARD)}"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("t_"))
def admin_task_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    parts = call.data.split("_")
    action = parts[1]
    target_user = int(parts[2])

    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (target_user,))
    row = cursor.fetchone()
    if not row or row[0] != "pending":
        bot.answer_callback_query(call.id, "Yeh task pehle hi process ho chuka hai!", show_alert=True)
        return

    if action == "approve":
        ensure_user(target_user)
        cursor.execute("UPDATE tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_app = earn_app + ? WHERE user_id = ?", (TASK_REWARD, TASK_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n✅ <b>STATUS: APPROVED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 <b>Badhai Ho!</b>\nAapka ProRewards App Task approve ho gaya hai aur aapke wallet mein <b>₹{fmt_rs(TASK_REWARD)}</b> add kar diye gaye hain!", parse_mode="HTML")
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n❌ <b>STATUS: REJECTED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, "❌ <b>Task Rejected!</b>\nAapka screenshot sahi nahi tha ya referral code (<code>PRJDA1YS</code>) use nahi kiya gaya. Sahi screenshot dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- BALANCE, REFER & WITHDRAW ---
@bot.message_handler(func=lambda m: m.text == "💰 Balance")
def check_balance(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    total, active, left = get_referral_stats(user_id)
    bot.send_message(
        user_id,
        f"💰 <b>Aapka Current Balance:</b> ₹{fmt_rs(bal)}\n"
        f"👥 <b>Total Referrals:</b> {total} (Active: {active})\n\n"
        f"💸 <b>Minimum Withdraw:</b> ₹{fmt_rs(MIN_WITHDRAW)}\n"
        f"⚠️ <b>Withdraw Fee:</b> ₹{fmt_rs(WITHDRAW_FEE)}\n"
        f"⏳ <b>Processing Time:</b> 3 to 4 Days",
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
        f"📢 <b>Channel:</b> https://t.me/Realearner8\n"
        f"👥 <b>Group:</b> https://t.me/Realearner80\n\n"
        f"🔗 <b>Aapka Personal Referral Link (Ise Share Karein):</b>\n<code>{link}</code>\n\n"
        f"⚠️ <i>Note: Jab aapka friend is link se bot start karke Channel aur Group dono join karega, tabhi ₹{fmt_rs(REFER_BONUS)} add honge!</i>",
        reply_markup=markup,
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.message_handler(func=lambda m: m.text == "💸 Withdraw")
def withdraw_step1(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    if bal < MIN_WITHDRAW:
        bot.send_message(
            user_id,
            f"❌ <b>Insufficient Balance!</b>\n"
            f"Withdraw karne ke liye kam se kam <b>₹{fmt_rs(MIN_WITHDRAW)}</b> hone chahiye.\n"
            f"Aapka balance: <b>₹{fmt_rs(bal)}</b>\n"
            f"<i>(Note: Har withdraw par ₹{fmt_rs(WITHDRAW_FEE)} fee kategi aur payment 3-4 din mein milegi)</i>",
            parse_mode="HTML"
        )
    else:
        final_payout = round(bal - WITHDRAW_FEE, 2)
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📲 UPI Transfer", callback_data="wd_UPI"))
        markup.add(InlineKeyboardButton("🛒 Amazon Gift Card", callback_data="wd_Amazon Gift Card"))
        markup.add(InlineKeyboardButton("▶️ Google Play Redeem Code", callback_data="wd_Google Play Code"))
        bot.send_message(
            user_id,
            f"✅ <b>Aapka Balance:</b> ₹{fmt_rs(bal)}\n"
            f"💸 <b>Withdraw Fee:</b> ₹{fmt_rs(WITHDRAW_FEE)}\n"
            f"💵 <b>Aapko Milega:</b> ₹{fmt_rs(final_payout)}\n"
            f"⏳ <b>Time:</b> 3 to 4 Days\n\n"
            f"Payment method chunein:",
            reply_markup=markup,
            parse_mode="HTML"
        )

@bot.callback_query_handler(func=lambda call: call.data.startswith("wd_"))
def withdraw_method(call):
    method = call.data.split("_", 1)[1]
    user_id = call.from_user.id
    bot.delete_message(user_id, call.message.message_id)
    prompt = "Apna <b>UPI ID</b> (jaise <code>name@okaxis</code>) likh kar bhejein:" if method == "UPI" else f"Apna <b>Email ID</b> likh kar bhejein (jahan <b>{method}</b> bhejna hai):"
    msg = bot.send_message(user_id, prompt, parse_mode="HTML")
    bot.register_next_step_handler(msg, process_withdraw, method)

def process_withdraw(message, method):
    user_id = message.from_user.id
    details = (message.text or "").strip()

    blocked = ["💰 Balance", "🔗 Refer & Earn", "📅 Daily Bonus", "🏆 Leaderboard", "🎟️ Promo Code", "📊 My Profile", "💸 Withdraw", "/start"]
    if details in blocked or "App Task" in details or "Map Reviews" in details or len(details) < 5:
        msg = bot.send_message(user_id, "❌ <b>Invalid Details!</b> Kripya button dabane ke bajay apna sahi <b>UPI ID ya Email</b> type karke bhejein:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_withdraw, method)
        return

    bal = get_balance(user_id)

    if bal >= MIN_WITHDRAW:
        final_payout = round(bal - WITHDRAW_FEE, 2)
        total, active, left = get_referral_stats(user_id)
        cursor.execute("UPDATE users SET balance = 0.0, total_withdrawn = total_withdrawn + ? WHERE user_id = ?", (bal, user_id))
        conn.commit()

        bot.send_message(
            user_id,
            f"✅ <b>Withdraw Request Submitted!</b>\n\n"
            f"💰 Total Balance: ₹{fmt_rs(bal)}\n"
            f"💸 Fee: ₹{fmt_rs(WITHDRAW_FEE)}\n"
            f"💵 <b>Net Payout:</b> ₹{fmt_rs(final_payout)}\n"
            f"💳 Method: {method}\n"
            f"📝 Details: <code>{details}</code>\n\n"
            f"⏳ <b>Aapki payment 3 se 4 din (3-4 days) mein bhej di jayegi!</b>",
            parse_mode="HTML",
            reply_markup=main_menu()
        )

        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(
            ADMIN_ID,
            f"🔔 <b>NEW WITHDRAW REQUEST</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"💰 <b>Requested:</b> ₹{fmt_rs(bal)} (Fee: ₹{fmt_rs(WITHDRAW_FEE)})\n"
            f"💵 <b>Payable Amount:</b> ₹{fmt_rs(final_payout)}\n"
            f"💳 <b>Method:</b> {method}\n"
            f"📝 <b>Details:</b> <code>{details}</code>\n\n"
            f"📊 <b>Referral Audit (Real vs Fake):</b>\n"
            f"• Total Referrals: {total}\n"
            f"• ✅ Active (Still in Channel & Group): {active}\n"
            f"• ❌ Left (Fake/Unjoined): {left}\n\n"
            f"💬 <i>Bot se seedha payment/code bhejne ke liye copy karein:</i>\n"
            f"<code>/msg {user_id} Aapka ₹{fmt_rs(final_payout)} {method} bhej diya gaya hai: </code>",
            parse_mode="HTML"
        )

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
import os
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
REFER_BONUS = 3
MIN_WITHDRAW = 10
WITHDRAW_FEE = 2

# --- PRO-REWARDS TASK SETTINGS ---
APP_LINK = "https://play.google.com/store/apps/details?id=io.prorewards.twa&pcampaignid=web_share"
APP_REF_CODE = "PRJDA1YS"
TASK_REWARD = 5

# --- MAP REVIEWS TASK SETTINGS ---
REVIEW_REWARD = 5

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# --- DATABASE SETUP ---
conn = sqlite3.connect("users.db", check_same_thread=False)
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER DEFAULT 0,
    referred_by INTEGER,
    is_verified INTEGER DEFAULT 0
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    user_id INTEGER PRIMARY KEY,
    status TEXT DEFAULT 'none'
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS review_tasks (
    user_id INTEGER PRIMARY KEY,
    status TEXT DEFAULT 'none'
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)
""")
conn.commit()

# --- HELPER FUNCTIONS ---
def get_setting(key, default=""):
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    return row[0] if row else default

def set_setting(key, value):
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()

def ensure_user(user_id, ref_id=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if not cursor.fetchone():
        if ref_id == user_id:
            ref_id = None
        cursor.execute("INSERT INTO users (user_id, balance, referred_by, is_verified) VALUES (?, 0, ?, 0)", (user_id, ref_id))
        conn.commit()

def get_balance(user_id):
    ensure_user(user_id)
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    return row[0] if row else 0

# --- KEEP ALIVE WEB SERVER ---
@app.route('/')
def home():
    return "Realearner8 Bot is Running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# --- CHECK BOTH CHANNEL & GROUP MEMBERSHIP ---
def is_joined_all(user_id):
    for ch in CHANNELS:
        try:
            status = bot.get_chat_member(ch["username"], user_id).status
            if status not in ['member', 'administrator', 'creator']:
                return False
        except Exception:
            return False
    return True

# --- CHECK REAL VS FAKE REFERRALS ---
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

# --- MAIN MENU ---
def main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("💰 Balance", "🔗 Refer & Earn")
    markup.row(f"🎁 App Task (Earn ₹{TASK_REWARD})", f"🗺️ Map Reviews (Earn ₹{REVIEW_REWARD})")
    markup.row("💸 Withdraw")
    return markup

# --- ADMIN COMMANDS ---
@bot.message_handler(commands=['admin'])
def admin_help(message):
    if message.from_user.id != ADMIN_ID:
        return
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    rev_status = "ON ✅" if get_setting("review_active", "0") == "1" else "OFF ❌"
    bot.send_message(
        ADMIN_ID,
        f"👑 <b>ADMIN CONTROL PANEL</b>\n\n"
        f"👥 Total Bot Users: <b>{total_users}</b>\n"
        f"🗺️ Map Reviews Status: <b>{rev_status}</b>\n\n"
        f"📌 <b>Commands:</b>\n"
        f"1️⃣ <b>Broadcast Update to All Users:</b>\n<code>/broadcast Naya feature aa gaya hai!</code>\n\n"
        f"2️⃣ <b>Send Personal Msg / Payment to User:</b>\n<code>/msg USER_ID Aapka Gift Card Code: XXXX</code>\n\n"
        f"3️⃣ <b>Turn ON Map Review Task:</b>\n<code>/setreview https://maps.app.goo.gl/link</code>\n\n"
        f"4️⃣ <b>Turn OFF Map Review Task:</b>\n<code>/offreview</code>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['broadcast'])
def broadcast_msg(message):
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.replace("/broadcast", "", 1).strip()
    if not text:
        bot.send_message(ADMIN_ID, "❌ Command ke saath message bhi likhein.\nExample: <code>/broadcast Naya Map Reviews feature add ho gaya hai!</code>", parse_mode="HTML")
        return

    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    sent, failed = 0, 0
    bot.send_message(ADMIN_ID, f"⏳ {len(users)} users ko update message bheja ja raha hai...")

    for (uid,) in users:
        try:
            bot.send_message(uid, f"📢 <b>NEW UPDATE!</b>\n\n{text}", parse_mode="HTML", reply_markup=main_menu())
            sent += 1
        except Exception:
            failed += 1

    bot.send_message(ADMIN_ID, f"✅ <b>Broadcast Complete!</b>\n• Delivered: {sent}\n• Blocked/Failed: {failed}", parse_mode="HTML")

@bot.message_handler(commands=['msg'])
def direct_user_msg(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Sahi format use karein:\n<code>/msg USER_ID Aapka payment/code yahan likhein</code>", parse_mode="HTML")
        return

    target_id = int(parts[1])
    reply_text = parts[2]
    try:
        bot.send_message(target_id, f"📩 <b>Message from Admin:</b>\n\n{reply_text}", parse_mode="HTML")
        bot.send_message(ADMIN_ID, f"✅ Message user <code>{target_id}</code> ko successfully bhej diya gaya hai!", parse_mode="HTML")
    except Exception as e:
        bot.send_message(ADMIN_ID, f"❌ Message nahi ja saka (User ne bot block kiya ho sakta hai). Error: {e}")

@bot.message_handler(commands=['setreview'])
def set_review_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    link = message.text.replace("/setreview", "", 1).strip()
    if not link.startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Sahi Google Maps link daalein.\nExample: <code>/setreview https://maps.app.goo.gl/xyz</code>", parse_mode="HTML")
        return
    set_setting("review_active", "1")
    set_setting("review_link", link)
    cursor.execute("DELETE FROM review_tasks")  # Reset for new review round
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>Map Reviews Task ON ho gaya hai!</b>\nLink: {link}", parse_mode="HTML", disable_web_page_preview=True)

@bot.message_handler(commands=['offreview'])
def off_review_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("review_active", "0")
    bot.send_message(ADMIN_ID, "🛑 <b>Map Reviews Task OFF kar diya gaya hai.</b> Ab button dabane par users ki demand request aapke paas aayegi.", parse_mode="HTML")

# --- /START COMMAND ---
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    args = message.text.split()
    ref_id = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    ensure_user(user_id, ref_id)

    if not is_joined_all(user_id):
        markup = InlineKeyboardMarkup()
        for ch in CHANNELS:
            markup.add(InlineKeyboardButton(ch["label"], url=ch["link"]))
        markup.add(InlineKeyboardButton("✅ Joined Both / Check", callback_data="check_join"))
        bot.send_message(
            user_id,
            f"👋 <b>Welcome {message.from_user.first_name}!</b>\n\nBot use karne aur paise kamane ke liye pehle hamare <b>Channel aur Group dono</b> ko join karein:\n\n1️⃣ https://t.me/Realearner8\n2️⃣ https://t.me/Realearner80",
            reply_markup=markup,
            parse_mode="HTML",
            disable_web_page_preview=True
        )
    else:
        verify_and_reward(user_id)
        bot.send_message(user_id, "✅ Welcome! Niche diye gaye menu se earning shuru karein:", reply_markup=main_menu())

# --- VERIFY JOIN & GIVE ₹3 REFER BONUS ---
def verify_and_reward(user_id):
    ensure_user(user_id)
    cursor.execute("SELECT referred_by, is_verified FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[1] == 0:
        ref_by = row[0]
        cursor.execute("UPDATE users SET is_verified = 1 WHERE user_id = ?", (user_id,))
        if ref_by:
            ensure_user(ref_by)
            cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (REFER_BONUS, ref_by))
            try:
                bot.send_message(ref_by, f"🎉 <b>New Referral!</b>\nAapke friend ne channel aur group dono join kar liye hain. Aapke wallet mein <b>₹{REFER_BONUS}</b> add ho gaye hain!", parse_mode="HTML")
            except Exception:
                pass
        conn.commit()

@bot.callback_query_handler(func=lambda call: call.data == "check_join")
def check_join_callback(call):
    user_id = call.from_user.id
    if is_joined_all(user_id):
        bot.delete_message(user_id, call.message.message_id)
        verify_and_reward(user_id)
        bot.send_message(user_id, "✅ Verification Successful! Ab aap refer karke aur tasks complete karke kama sakte hain.", reply_markup=main_menu())
    else:
        bot.answer_callback_query(call.id, "❌ Aapne abhi tak Channel aur Group dono join nahi kiye hain!", show_alert=True)

# --- MAP REVIEWS TASK HANDLER ---
@bot.message_handler(func=lambda m: m.text and "Map Reviews" in m.text)
def map_reviews_handler(message):
    user_id = message.from_user.id
    ensure_user(user_id)
    if not is_joined_all(user_id):
        return start(message)

    is_active = get_setting("review_active", "0")
    rev_link = get_setting("review_link", "")

    if is_active != "1" or not rev_link:
        bot.send_message(
            user_id,
            "⏳ <b>Abhi Google Map Reviews task available nahi hai!</b>\n\n"
            "✅ Aapki request Admin ko bhej di gayi hai. Jaise hi naya review task aayega, aapko notification mil jayega!",
            parse_mode="HTML"
        )
        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(
            ADMIN_ID,
            f"🔔 <b>NEW MAP REVIEW DEMAND REQUEST</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n\n"
            f"💡 <i>Is user ne Map Reviews task maanga hai. Task chalu karne ke liye bhejein:</i>\n"
            f"<code>/setreview YOUR_MAPS_LINK</code>",
            parse_mode="HTML"
        )
        return

    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    status = row[0] if row else "none"

    if status == "approved":
        bot.send_message(user_id, f"✅ Aap yeh Map Review task complete kar chuke hain aur aapko <b>₹{REVIEW_REWARD}</b> mil chuke hain!", parse_mode="HTML")
        return
    elif status == "pending":
        bot.send_message(user_id, "⏳ Aapka review screenshot pehle hi submit ho chuka hai aur Admin verification ke liye pending hai!", parse_mode="HTML")
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📍 Open Google Maps & Review", url=rev_link))
    markup.add(InlineKeyboardButton("📸 Submit Review Screenshot", callback_data="submit_review"))

    bot.send_message(
        user_id,
        f"🗺️ <b>Google Map Review Task — Earn ₹{REVIEW_REWARD}!</b>\n\n"
        f"1️⃣ Niche diye gaye button se Google Maps link kholein.\n"
        f"2️⃣ <b>5-Star Rating</b> aur ek accha sa positive review post karein.\n"
        f"3️⃣ Apne posted review ka <b>Screenshot</b> lein aur niche <b>📸 Submit Review Screenshot</b> button dabakar bhej dein.\n\n"
        f"✅ Admin check karte hi aapke wallet mein <b>₹{REVIEW_REWARD}</b> add ho jayenge!",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "submit_review")
def ask_review_screenshot(call):
    user_id = call.from_user.id
    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] in ["pending", "approved"]:
        bot.answer_callback_query(call.id, "Aap pehle hi screenshot bhej chuke hain!", show_alert=True)
        return

    msg = bot.send_message(user_id, "📸 Ab apne <b>Google Map Review ka Screenshot (Photo)</b> yahan bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_review_screenshot)

def receive_review_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ <b>Sirf Photo/Screenshot bhejein!</b> Dubara try karne ke liye <b>🗺️ Map Reviews</b> button dabayein.", parse_mode="HTML", reply_markup=main_menu())
        return

    photo_id = message.photo[-1].file_id
    cursor.execute("INSERT OR REPLACE INTO review_tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()

    bot.send_message(user_id, f"✅ <b>Review Screenshot Submit Ho Gaya!</b>\nAdmin verify karte hi aapke wallet mein <b>₹{REVIEW_REWARD}</b> add ho jayenge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{REVIEW_REWARD})", callback_data=f"r_approve_{user_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"r_reject_{user_id}")
    )
    bot.send_photo(
        ADMIN_ID,
        photo_id,
        caption=(
            f"🗺️ <b>NEW MAP REVIEW PROOF</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"💰 <b>Reward:</b> ₹{REVIEW_REWARD}"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("r_"))
def admin_review_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    parts = call.data.split("_")
    action = parts[1]
    target_user = int(parts[2])

    cursor.execute("SELECT status FROM review_tasks WHERE user_id = ?", (target_user,))
    row = cursor.fetchone()
    if not row or row[0] != "pending":
        bot.answer_callback_query(call.id, "Yeh review pehle hi process ho chuka hai!", show_alert=True)
        return

    if action == "approve":
        ensure_user(target_user)
        cursor.execute("UPDATE review_tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (REVIEW_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n✅ <b>STATUS: APPROVED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 <b>Badhai Ho!</b>\nAapka Google Map Review approve ho gaya hai aur aapke wallet mein <b>₹{REVIEW_REWARD}</b> add kar diye gaye hain!", parse_mode="HTML")
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE review_tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n❌ <b>STATUS: REJECTED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, "❌ <b>Map Review Rejected!</b>\nAapka review live nahi dikh raha ya screenshot sahi nahi hai. Sahi screenshot dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- APP TASK HANDLER ---
@bot.message_handler(func=lambda m: m.text and "App Task" in m.text)
def app_task(message):
    user_id = message.from_user.id
    ensure_user(user_id)
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    status = row[0] if row else "none"

    if status == "approved":
        bot.send_message(user_id, f"✅ Aap yeh App Task pehle hi complete kar chuke hain aur aapko <b>₹{TASK_REWARD}</b> mil chuke hain!", parse_mode="HTML")
        return
    elif status == "pending":
        bot.send_message(user_id, "⏳ Aapka screenshot pehle hi submit ho chuka hai aur Admin verification ke liye pending hai!", parse_mode="HTML")
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📲 Download ProRewards App", url=APP_LINK))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data="submit_task"))

    bot.send_message(
        user_id,
        f"🎁 <b>Special Task — Turant ₹{TASK_REWARD} Kamayein!</b>\n\n"
        f"1️⃣ Niche diye gaye button se <b>ProRewards</b> app download karein.\n\n"
        f"2️⃣ Signup karte waqt hamara Referral Code zaroor daalein (tap karke copy karein):\n🔑 <code>{APP_REF_CODE}</code>\n\n"
        f"3️⃣ Register karne ke baad app ka <b>Screenshot</b> lein aur niche <b>📸 Submit Screenshot</b> button dabakar bhej dein.\n\n"
        f"✅ Admin check karte hi aapke wallet mein <b>₹{TASK_REWARD}</b> add ho jayenge!",
        reply_markup=markup,
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.callback_query_handler(func=lambda call: call.data == "submit_task")
def ask_task_screenshot(call):
    user_id = call.from_user.id
    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] in ["pending", "approved"]:
        bot.answer_callback_query(call.id, "Aap pehle hi screenshot bhej chuke hain!", show_alert=True)
        return

    msg = bot.send_message(user_id, "📸 Ab apna <b>ProRewards App ka Screenshot (Photo)</b> yahan bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_task_screenshot)

def receive_task_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ <b>Sirf Photo/Screenshot bhejein!</b> Dubara try karne ke liye menu mein <b>🎁 App Task</b> button dabayein.", parse_mode="HTML", reply_markup=main_menu())
        return

    photo_id = message.photo[-1].file_id
    cursor.execute("INSERT OR REPLACE INTO tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()

    bot.send_message(user_id, f"✅ <b>Screenshot Submit Ho Gaya!</b>\nAdmin verify karte hi aapke wallet mein <b>₹{TASK_REWARD}</b> add ho jayenge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{TASK_REWARD})", callback_data=f"t_approve_{user_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"t_reject_{user_id}")
    )
    bot.send_photo(
        ADMIN_ID,
        photo_id,
        caption=(
            f"📸 <b>NEW APP TASK PROOF</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"🔑 <b>Expected Code:</b> <code>{APP_REF_CODE}</code>\n"
            f"💰 <b>Reward:</b> ₹{TASK_REWARD}"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("t_"))
def admin_task_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    parts = call.data.split("_")
    action = parts[1]
    target_user = int(parts[2])

    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (target_user,))
    row = cursor.fetchone()
    if not row or row[0] != "pending":
        bot.answer_callback_query(call.id, "Yeh task pehle hi process ho chuka hai!", show_alert=True)
        return

    if action == "approve":
        ensure_user(target_user)
        cursor.execute("UPDATE tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (TASK_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n✅ <b>STATUS: APPROVED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 <b>Badhai Ho!</b>\nAapka ProRewards App Task approve ho gaya hai aur aapke wallet mein <b>₹{TASK_REWARD}</b> add kar diye gaye hain!", parse_mode="HTML")
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n❌ <b>STATUS: REJECTED</b>", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, "❌ <b>Task Rejected!</b>\nAapka screenshot sahi nahi tha ya referral code (<code>PRJDA1YS</code>) use nahi kiya gaya. Sahi screenshot dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- MENU BUTTON HANDLERS ---
@bot.message_handler(func=lambda m: m.text == "💰 Balance")
def check_balance(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    total, active, left = get_referral_stats(user_id)
    bot.send_message(
        user_id,
        f"💰 <b>Aapka Current Balance:</b> ₹{bal}\n"
        f"👥 <b>Total Referrals:</b> {total} (Active: {active})\n\n"
        f"💸 <b>Minimum Withdraw:</b> ₹{MIN_WITHDRAW}\n"
        f"⚠️ <b>Withdraw Fee:</b> ₹{WITHDRAW_FEE}\n"
        f"⏳ <b>Processing Time:</b> 3 to 4 Days",
        parse_mode="HTML"
    )

@bot.message_handler(func=lambda m: m.text == "🔗 Refer & Earn")
def refer_link(message):
    user_id = message.from_user.id
    ensure_user(user_id)
    if not is_joined_all(user_id):
        return start(message)
    bot_username = bot.get_me().username
    link = f"https://t.me/{bot_username}?start={user_id}"

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📢 Official Channel", url="https://t.me/Realearner8"))
    markup.add(InlineKeyboardButton("👥 Official Group", url="https://t.me/Realearner80"))

    bot.send_message(
        user_id,
        f"🎁 <b>Har Valid Refer par ₹{REFER_BONUS} Kamayein!</b>\n\n"
        f"📢 <b>Channel:</b> https://t.me/Realearner8\n"
        f"👥 <b>Group:</b> https://t.me/Realearner80\n\n"
        f"🔗 <b>Aapka Personal Referral Link (Ise Share Karein):</b>\n<code>{link}</code>\n\n"
        f"⚠️ <i>Note: Jab aapka friend is link se bot start karke Channel aur Group dono join karega, tabhi ₹{REFER_BONUS} add honge!</i>",
        reply_markup=markup,
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.message_handler(func=lambda m: m.text == "💸 Withdraw")
def withdraw_step1(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    if bal < MIN_WITHDRAW:
        bot.send_message(
            user_id,
            f"❌ <b>Insufficient Balance!</b>\n"
            f"Withdraw karne ke liye kam se kam <b>₹{MIN_WITHDRAW}</b> hone chahiye.\n"
            f"Aapka balance: <b>₹{bal}</b>\n"
            f"<i>(Note: Har withdraw par ₹{WITHDRAW_FEE} fee kategi aur payment 3-4 din mein milegi)</i>",
            parse_mode="HTML"
        )
    else:
        final_payout = bal - WITHDRAW_FEE
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📲 UPI Transfer", callback_data="wd_UPI"))
        markup.add(InlineKeyboardButton("🛒 Amazon Gift Card", callback_data="wd_Amazon Gift Card"))
        markup.add(InlineKeyboardButton("▶️ Google Play Redeem Code", callback_data="wd_Google Play Code"))
        bot.send_message(
            user_id,
            f"✅ <b>Aapka Balance:</b> ₹{bal}\n"
            f"💸 <b>Withdraw Fee:</b> ₹{WITHDRAW_FEE}\n"
            f"💵 <b>Aapko Milega:</b> ₹{final_payout}\n"
            f"⏳ <b>Time:</b> 3 to 4 Days\n\n"
            f"Payment method chunein:",
            reply_markup=markup,
            parse_mode="HTML"
        )

@bot.callback_query_handler(func=lambda call: call.data.startswith("wd_"))
def withdraw_method(call):
    method = call.data.split("_", 1)[1]
    user_id = call.from_user.id
    bot.delete_message(user_id, call.message.message_id)
    prompt = "Apna <b>UPI ID</b> (jaise <code>name@okaxis</code>) likh kar bhejein:" if method == "UPI" else f"Apna <b>Email ID</b> likh kar bhejein (jahan <b>{method}</b> bhejna hai):"
    msg = bot.send_message(user_id, prompt, parse_mode="HTML")
    bot.register_next_step_handler(msg, process_withdraw, method)

def process_withdraw(message, method):
    user_id = message.from_user.id
    details = (message.text or "").strip()

    if details in ["💰 Balance", "🔗 Refer & Earn", "💸 Withdraw", "/start"] or "App Task" in details or "Map Reviews" in details or len(details) < 5:
        msg = bot.send_message(user_id, "❌ <b>Invalid Details!</b> Kripya button dabane ke bajay apna sahi <b>UPI ID ya Email</b> type karke bhejein:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_withdraw, method)
        return

    bal = get_balance(user_id)

    if bal >= MIN_WITHDRAW:
        final_payout = bal - WITHDRAW_FEE
        total, active, left = get_referral_stats(user_id)
        cursor.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
        conn.commit()

        bot.send_message(
            user_id,
            f"✅ <b>Withdraw Request Submitted!</b>\n\n"
            f"💰 Total Balance: ₹{bal}\n"
            f"💸 Fee: ₹{WITHDRAW_FEE}\n"
            f"💵 <b>Net Payout:</b> ₹{final_payout}\n"
            f"💳 Method: {method}\n"
            f"📝 Details: <code>{details}</code>\n\n"
            f"⏳ <b>Aapki payment 3 se 4 din (3-4 days) mein bhej di jayegi!</b>",
            parse_mode="HTML",
            reply_markup=main_menu()
        )

        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(
            ADMIN_ID,
            f"🔔 <b>NEW WITHDRAW REQUEST</b>\n\n"
            f"👤 <b>User:</b> {message.from_user.first_name} ({username})\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"💰 <b>Requested:</b> ₹{bal} (Fee: ₹{WITHDRAW_FEE})\n"
            f"💵 <b>Payable Amount:</b> ₹{final_payout}\n"
            f"💳 <b>Method:</b> {method}\n"
            f"📝 <b>Details:</b> <code>{details}</code>\n\n"
            f"📊 <b>Referral Audit (Real vs Fake):</b>\n"
            f"• Total Referrals: {total}\n"
            f"• ✅ Active (Still in Channel & Group): {active}\n"
            f"• ❌ Left (Fake/Unjoined): {left}\n\n"
            f"💬 <i>Bot se seedha payment/code bhejne ke liye copy karein:</i>\n"
            f"<code>/msg {user_id} Aapka ₹{final_payout} {method} bhej diya gaya hai: </code>",
            parse_mode="HTML"
        )

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
