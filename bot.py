import os
import time
import html
import shutil
import sqlite3
import threading
from flask import Flask
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup

# --- SETTINGS ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
MAIN_CHANNEL = {"username": "@Realearner8", "link": "https://t.me/Realearner8", "label": "📢 Join Channel (@Realearner8)"}
MAIN_GROUP = {"username": "@Realearner80", "link": "https://t.me/Realearner80", "label": "👥 Join Group (@Realearner80)"}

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

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# --- DATABASE SETUP ---
DB_PATH = "users.db"
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()

def init_db():
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        first_name TEXT DEFAULT 'User',
        balance REAL DEFAULT 0.0,
        referred_by INTEGER,
        is_verified INTEGER DEFAULT 0,
        is_vip INTEGER DEFAULT 0,
        last_checkin INTEGER DEFAULT 0,
        sl_done INTEGER DEFAULT 0,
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
        ("sl_done", "INTEGER DEFAULT 0"),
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

    # Multi-App Tasks Tables
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS app_offers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        link TEXT,
        ref_code TEXT,
        reward REAL,
        instructions TEXT,
        active INTEGER DEFAULT 1
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_app_claims (
        user_id INTEGER,
        app_id INTEGER,
        status TEXT DEFAULT 'none',
        PRIMARY KEY (user_id, app_id)
    )
    """)

    # Multi-Order Map Reviews Tables
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS review_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        link TEXT,
        reward REAL,
        comment_text TEXT,
        active INTEGER DEFAULT 1
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_review_claims (
        user_id INTEGER,
        order_id INTEGER,
        status TEXT DEFAULT 'none',
        PRIMARY KEY (user_id, order_id)
    )
    """)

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

    # Insert Default Apps (ProRewards & KOIN) if table is empty
    cursor.execute("SELECT COUNT(*) FROM app_offers")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            "INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (?, ?, ?, ?, ?, 1)",
            (
                "ProRewards App",
                "https://play.google.com/store/apps/details?id=io.prorewards.twa&pcampaignid=web_share",
                "PRJDA1YS",
                5.0,
                "1. Download ProRewards app.\n2. Signup karte waqt Referral Code zaroor daalein.\n3. Register karke dashboard ka screenshot bhejein."
            )
        )
        cursor.execute(
            "INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (?, ?, ?, ?, ?, 1)",
            (
                "KOIN App",
                "https://play.google.com/store/apps/details?id=com.koinapp.co",
                "F85AB4BD",
                5.0,
                "1. Download KOIN app.\n2. Enter my referral code: F85AB4BD\n3. Complete any one task on app & send screenshot to get reward!"
            )
        )

    conn.commit()

init_db()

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

# --- CHECK CHANNEL & OPTIONAL GROUP MEMBERSHIP ---
def is_joined_all(user_id):
    try:
        st_ch = bot.get_chat_member(MAIN_CHANNEL["username"], user_id).status
        if st_ch not in ['member', 'administrator', 'creator']:
            return False
    except Exception:
        return False

    if get_setting("check_group", "0") == "1":
        try:
            st_gr = bot.get_chat_member(MAIN_GROUP["username"], user_id).status
            if st_gr not in ['member', 'administrator', 'creator']:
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
    markup.row("🎁 App Tasks", "🗺️ Map Reviews")
    markup.row("💼 Sell Gmail / Cloud", "⚡ VIP Pass (Instant)")
    markup.row("🎟️ Promo Code", "🏆 Leaderboard")
    markup.row("📊 My Profile", "💸 Withdraw")
    markup.row("🆘 Support / Help")
    return markup

# --- BACKUP & RESTORE COMMANDS ---
@bot.message_handler(commands=['backup'])
def backup_database(message):
    if message.from_user.id != ADMIN_ID:
        return
    conn.commit()
    try:
        shutil.copyfile(DB_PATH, "backup_users.db")
        with open("backup_users.db", "rb") as f:
            bot.send_document(
                ADMIN_ID,
                f,
                caption="💾 <b>DATABASE BACKUP FILE</b>\n<i>Code update karne ke baad is file par reply karke <code>/restore</code> likhein!</i>",
                parse_mode="HTML"
            )
    except Exception as e:
        bot.send_message(ADMIN_ID, f"❌ Backup error: {e}")

@bot.message_handler(commands=['restore'])
def restore_database(message):
    global conn, cursor
    if message.from_user.id != ADMIN_ID:
        return
    if not message.reply_to_message or not message.reply_to_message.document:
        bot.send_message(ADMIN_ID, "❌ Apni backup <code>users.db</code> file par <b>Reply</b> karke <code>/restore</code> bhejein.", parse_mode="HTML")
        return
    try:
        file_info = bot.get_file(message.reply_to_message.document.file_id)
        downloaded = bot.download_file(file_info.file_path)
        conn.close()
        with open(DB_PATH, "wb") as f:
            f.write(downloaded)
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        cursor = conn.cursor()
        init_db()
        cursor.execute("SELECT COUNT(*) FROM users")
        count = cursor.fetchone()[0]
        bot.send_message(ADMIN_ID, f"✅ <b>Database Restored!</b> Total Users: <b>{count}</b>", parse_mode="HTML", reply_markup=main_menu())
    except Exception as e:
        bot.send_message(ADMIN_ID, f"❌ Restore error: {e}")

# --- ADMIN PANEL & COMMANDS ---
@bot.message_handler(commands=['admin'])
def admin_help(message):
    if message.from_user.id != ADMIN_ID:
        return
    sl_status = f"ON ✅ (₹{fmt_rs(get_sl_reward())})" if get_setting("sl_active", "0") == "1" else "OFF ❌"
    grp_status = "ON ✅" if get_setting("check_group", "0") == "1" else "OFF (Channel Only) ✅"
    qr_status = "SET ✅" if get_setting("vip_qr_file_id", "") else "NOT SET ❌"
    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    vip_pr = fmt_rs(get_vip_price())

    bot.send_message(
        ADMIN_ID,
        f"👑 <b>ADMIN CONTROL PANEL</b>\n\n"
        f"💾 <b>Backup/Restore:</b> <code>/backup</code> | Reply <code>/restore</code>\n"
        f"👥 <b>Group Check ({grp_status}):</b> <code>/checkgroup off</code> | <code>on</code>\n\n"
        f"🎁 <b>1. Manage App Tasks (ProRewards, KOIN, etc.):</b>\n"
        f"• Add App: <code>/addapp Name | Link | Code | 5 | Instructions</code>\n"
        f"• List/Delete: <code>/listapps</code> | <code>/delapp ID</code>\n\n"
        f"🗺️ <b>2. Manage Map Reviews (Unlimited Orders + Comments):</b>\n"
        f"• Add Order: <code>/addreview Title | Link | 5 | Comment text</code>\n"
        f"• List/Delete: <code>/listreviews</code> | <code>/delreview ID</code>\n\n"
        f"⚡ <b>3. VIP Pass (₹{vip_pr} | QR: {qr_status} | {upi_id}):</b>\n"
        f"• Set QR Photo: Reply to QR image with <code>/setvipqr</code>\n"
        f"• Price/UPI: <code>/setvipprice 1</code> | <code>/setupi 9350609552@fam</code>\n\n"
        f"🔗 <b>4. Shortlink (One-Time Per User - {sl_status}):</b>\n"
        f"• New Link (Resets for all): <code>/setlink LINK CODE</code>\n"
        f"• Reward/OFF: <code>/setlinkreward 0.50</code> | <code>/offlink</code>\n\n"
        f"💼 <b>5. Sell Gmail/Cloud:</b> <code>/setgmail 10</code> | <code>/setcloud 150</code>\n"
        f"🎟️ <b>6. Lifafa:</b> <code>/addcode REAL7 2 7</code> | <code>/delcode REAL7</code>\n"
        f"📊 <b>7. More:</b> <code>/insights</code> | <code>/paytop10</code> | <code>/broadcast MSG</code> | <code>/msg ID MSG</code>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['checkgroup'])
def toggle_group_check(message):
    if message.from_user.id != ADMIN_ID:
        return
    arg = message.text.replace("/checkgroup", "", 1).strip().lower()
    if arg in ["on", "off"]:
        set_setting("check_group", "1" if arg == "on" else "0")
        bot.send_message(ADMIN_ID, f"✅ Group verification <b>{arg.upper()}</b>.", parse_mode="HTML")

# --- SET VIP QR PHOTO ---
@bot.message_handler(commands=['setvipqr'])
def set_vip_qr_photo(message):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.reply_to_message or not message.reply_to_message.photo:
        bot.send_message(ADMIN_ID, "❌ Pehle apni <b>FamX QR Code photo</b> bot ko bhejein, phir us photo par <b>Reply</b> karke <code>/setvipqr</code> likhein!", parse_mode="HTML")
        return
    file_id = message.reply_to_message.photo[-1].file_id
    set_setting("vip_qr_file_id", file_id)
    bot.send_message(ADMIN_ID, "✅ <b>VIP Pass QR Screenshot Set Ho Gaya Hai!</b> Ab VIP Pass kholne par users ko yahi QR photo dikhega.", parse_mode="HTML")

# --- MANAGE MULTI-APP TASKS ---
@bot.message_handler(commands=['addapp'])
def add_app_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addapp", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 5 or not parts[1].startswith("http"):
        bot.send_message(
            ADMIN_ID,
            "❌ Format:\n<code>/addapp App Name | App Link | Ref Code | Reward | Instructions</code>\n\n"
            "Example:\n<code>/addapp KOIN App | https://play.google.com/store/apps/details?id=com.koinapp.co | F85AB4BD | 5 | Complete any 1 task on app</code>",
            parse_mode="HTML"
        )
        return
    name, link, code, rew_str, inst = parts[0], parts[1], parts[2], parts[3], parts[4]
    try:
        rew = float(rew_str)
    except ValueError:
        bot.send_message(ADMIN_ID, "❌ Reward number mein likhein.")
        return
    cursor.execute("INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (?, ?, ?, ?, ?, 1)", (name, link, code, rew, inst))
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>New App Task Added!</b>\n🆔 ID: #{cursor.lastrowid}\n📱 App: <b>{html.escape(name)}</b> (₹{fmt_rs(rew)})\n🔑 Code: <code>{html.escape(code)}</code>", parse_mode="HTML")

@bot.message_handler(commands=['listapps'])
def list_app_offers(message):
    if message.from_user.id != ADMIN_ID:
        return
    cursor.execute("SELECT id, name, ref_code, reward FROM app_offers WHERE active = 1")
    rows = cursor.fetchall()
    if not rows:
        bot.send_message(ADMIN_ID, "Abhi koi active App Task nahi hai.")
        return
    txt = ["📱 <b>ACTIVE APP TASKS:</b>\n"]
    for aid, name, code, rew in rows:
        txt.append(f"• ID <b>#{aid}</b>: {html.escape(name)} (₹{fmt_rs(rew)} | Code: <code>{html.escape(code)}</code>)")
    txt.append("\nDelete karne ke liye: <code>/delapp ID</code>")
    bot.send_message(ADMIN_ID, "\n".join(txt), parse_mode="HTML")

@bot.message_handler(commands=['delapp'])
def delete_app_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Format: <code>/delapp 1</code>", parse_mode="HTML")
        return
    cursor.execute("UPDATE app_offers SET active = 0 WHERE id = ?", (int(parts[1]),))
    conn.commit()
    bot.send_message(ADMIN_ID, f"🗑️ App Task #{parts[1]} remove kar diya gaya hai.")

# --- MANAGE MULTI-ORDER MAP REVIEWS ---
@bot.message_handler(commands=['addreview'])
def add_review_order(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addreview", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 4 or not parts[1].startswith("http"):
        bot.send_message(
            ADMIN_ID,
            "❌ Format:\n<code>/addreview Place Name | Maps Link | Reward | Comment jo paste karna hai</code>\n\n"
            "Example:\n<code>/addreview Famous Astrologer | https://maps.app.goo.gl/xyz | 5 | Good interaction, polite communication & simple explanations.</code>",
            parse_mode="HTML"
        )
        return
    title, link, rew_str, comment_txt = parts[0], parts[1], parts[2], parts[3]
    try:
        rew = float(rew_str)
    except ValueError:
        bot.send_message(ADMIN_ID, "❌ Reward number mein likhein.")
        return
    cursor.execute("INSERT INTO review_orders (title, link, reward, comment_text, active) VALUES (?, ?, ?, ?, 1)", (title, link, rew, comment_txt))
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>New Map Review Order Added!</b>\n🆔 Order #{cursor.lastrowid}: <b>{html.escape(title)}</b> (₹{fmt_rs(rew)})", parse_mode="HTML")

@bot.message_handler(commands=['listreviews'])
def list_review_orders(message):
    if message.from_user.id != ADMIN_ID:
        return
    cursor.execute("SELECT id, title, reward FROM review_orders WHERE active = 1")
    rows = cursor.fetchall()
    if not rows:
        bot.send_message(ADMIN_ID, "Abhi koi active Map Review order nahi hai.")
        return
    txt = ["🗺️ <b>ACTIVE MAP REVIEW ORDERS:</b>\n"]
    for oid, title, rew in rows:
        txt.append(f"• Order <b>#{oid}</b>: {html.escape(title)} (₹{fmt_rs(rew)})")
    txt.append("\nDelete karne ke liye: <code>/delreview ID</code>")
    bot.send_message(ADMIN_ID, "\n".join(txt), parse_mode="HTML")

@bot.message_handler(commands=['delreview'])
def delete_review_order(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Format: <code>/delreview 1</code>", parse_mode="HTML")
        return
    cursor.execute("UPDATE review_orders SET active = 0 WHERE id = ?", (int(parts[1]),))
    conn.commit()
    bot.send_message(ADMIN_ID, f"🗑️ Map Review Order #{parts[1]} remove kar diya gaya hai.")

# --- SHORTLINK (ONE-TIME PER USER), VIP, SELL, PROMO, INSIGHTS COMMANDS ---
@bot.message_handler(commands=['setlink'])
def set_shortlink_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) != 3 or not parts[1].startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Format: <code>/setlink https://gplinks.co/qONfI EARN88</code>", parse_mode="HTML")
        return
    set_setting("sl_active", "1")
    set_setting("sl_link", parts[1].strip())
    set_setting("sl_code", parts[2].strip().upper())
    # Reset one-time completion when admin sets a brand new link
    cursor.execute("UPDATE users SET sl_done = 0")
    conn.commit()
    bot.send_message(ADMIN_ID, f"✅ <b>New Shortlink ON!</b> (Sabhi users 1 baar complete kar sakte hain)\nLink: {parts[1].strip()}\nCode: <code>{parts[2].strip().upper()}</code>", parse_mode="HTML", disable_web_page_preview=True)

@bot.message_handler(commands=['setlinkreward'])
def set_shortlink_reward(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        return
    try:
        rew = float(parts[1])
    except ValueError:
        return
    set_setting("sl_reward", fmt_rs(rew))
    bot.send_message(ADMIN_ID, f"✅ Shortlink Reward: <b>₹{fmt_rs(rew)}</b>", parse_mode="HTML", reply_markup=main_menu())

@bot.message_handler(commands=['offlink'])
def off_shortlink_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("sl_active", "0")
    bot.send_message(ADMIN_ID, "🛑 Shortlink Task OFF.")

@bot.message_handler(commands=['setvipprice'])
def set_vip_price_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        return
    try:
        pr = float(parts[1])
    except ValueError:
        return
    set_setting("vip_price", fmt_rs(pr))
    bot.send_message(ADMIN_ID, f"✅ VIP Pass Price: <b>₹{fmt_rs(pr)}</b>", parse_mode="HTML")

@bot.message_handler(commands=['setupi'])
def set_admin_upi(message):
    if message.from_user.id != ADMIN_ID:
        return
    upi = message.text.replace("/setupi", "", 1).strip()
    if "@" not in upi:
        return
    set_setting("admin_upi", upi)
    bot.send_message(ADMIN_ID, f"✅ VIP UPI Updated: <code>{upi}</code>", parse_mode="HTML")

@bot.message_handler(commands=['setgmail'])
def set_gmail_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        return
    try:
        rate = float(parts[1])
    except ValueError:
        return
    set_setting("gmail_active", "1")
    set_setting("gmail_rate", fmt_rs(rate))
    bot.send_message(ADMIN_ID, f"✅ Gmail Buying ON (₹{fmt_rs(rate)})")

@bot.message_handler(commands=['offgmail'])
def off_gmail_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("gmail_active", "0")
    bot.send_message(ADMIN_ID, "🛑 Gmail Buying OFF.")

@bot.message_handler(commands=['setcloud'])
def set_cloud_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        return
    try:
        rate = float(parts[1])
    except ValueError:
        return
    set_setting("cloud_active", "1")
    set_setting("cloud_rate", fmt_rs(rate))
    bot.send_message(ADMIN_ID, f"✅ Cloud Buying ON (₹{fmt_rs(rate)})")

@bot.message_handler(commands=['offcloud'])
def off_cloud_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("cloud_active", "0")
    bot.send_message(ADMIN_ID, "🛑 Cloud Buying OFF.")

@bot.message_handler(commands=['insights'])
def bot_insights(message):
    if message.from_user.id != ADMIN_ID:
        return
    now = int(time.time())
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_vip = 1")
    vip_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE last_active >= ? OR joined_at >= ?", (now - 30*86400, now - 30*86400))
    monthly_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE joined_at >= ?", (now - 86400,))
    today_joined = cursor.fetchone()[0]
    cursor.execute("SELECT SUM(balance), SUM(total_withdrawn) FROM users")
    sums = cursor.fetchone()
    bot.send_message(
        ADMIN_ID,
        f"📈 <b>BOT INSIGHTS</b>\n\n"
        f"👥 Total Users: <b>{total_users}</b> | ⚡ VIP: <b>{vip_users}</b>\n"
        f"🗓️ Monthly Active: <b>{monthly_users}</b> | 🆕 Today: <b>{today_joined}</b>\n"
        f"💰 Total Wallet Balance: <b>₹{fmt_rs(sums[0] or 0)}</b>\n"
        f"💸 Total Withdrawn: <b>₹{fmt_rs(sums[1] or 0)}</b>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['addcode'])
def add_promo_code(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 4:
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
    bot.send_message(ADMIN_ID, f"✅ Lifafa Created: <code>{code}</code> (₹{fmt_rs(amount)} for {limit} users)", parse_mode="HTML")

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
        bot.send_message(ADMIN_ID, "❌ No referrers yet.")
        return
    report = ["🏆 <b>TOP 10 PRIZES DISTRIBUTED!</b>\n"]
    for idx, (uid, fname, rcount) in enumerate(top_users):
        prize = LEADERBOARD_PRIZES[idx]
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (prize, uid))
        report.append(f"#{idx+1} {html.escape(fname)} ({rcount} refs) → <b>+₹{prize}</b>")
        try:
            bot.send_message(uid, f"🏆 <b>CONGRATULATIONS!</b> Leaderboard Rank #{idx+1} jeetne par aapko <b>₹{prize}</b> mile hain!", parse_mode="HTML")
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
    bot.send_message(ADMIN_ID, f"✅ Broadcast Done! Sent: {sent} | Failed: {failed}")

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
        markup.add(InlineKeyboardButton(MAIN_CHANNEL["label"], url=MAIN_CHANNEL["link"]))
        markup.add(InlineKeyboardButton(MAIN_GROUP["label"], url=MAIN_GROUP["link"]))
        markup.add(InlineKeyboardButton("✅ Joined Both / Check", callback_data="check_join"))
        bot.send_message(
            user_id,
            f"👋 <b>Welcome {html.escape(fname)}!</b>\n\nBot use karne aur paise kamane ke liye pehle hamare <b>Channel aur Group dono</b> ko join karein:\n\n1️⃣ {MAIN_CHANNEL['link']}\n2️⃣ {MAIN_GROUP['link']}",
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
        bot.answer_callback_query(call.id, "❌ Pehle Channel (@Realearner8) join karein!", show_alert=True)

# --- 1. MULTI-APP TASKS (PROREWARDS + KOIN + UNLIMITED) ---
@bot.message_handler(func=lambda m: m.text == "🎁 App Tasks")
def list_user_apps(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("SELECT id, name, reward FROM app_offers WHERE active = 1")
    apps = cursor.fetchall()
    if not apps:
        bot.send_message(user_id, "⏳ Abhi koi App Task available nahi hai!")
        return

    markup = InlineKeyboardMarkup()
    for aid, name, rew in apps:
        cursor.execute("SELECT status FROM user_app_claims WHERE user_id = ? AND app_id = ?", (user_id, aid))
        st_row = cursor.fetchone()
        st = st_row[0] if st_row else "none"
        badge = "✅ Done" if st == "approved" else ("⏳ Pending" if st == "pending" else f"₹{fmt_rs(rew)}")
        markup.add(InlineKeyboardButton(f"📱 {name} ({badge})", callback_data=f"viewapp_{aid}"))

    bot.send_message(
        user_id,
        "🎁 <b>AVAILABLE APP TASKS</b>\n\nNiche diye gaye sabhi apps download karke aur tasks complete karke alag-alag reward kamayein! App chunein:",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("viewapp_"))
def view_single_app(call):
    user_id = call.from_user.id
    aid = int(call.data.split("_")[1])
    cursor.execute("SELECT name, link, ref_code, reward, instructions, active FROM app_offers WHERE id = ?", (aid,))
    row = cursor.fetchone()
    if not row or row[5] != 1:
        bot.answer_callback_query(call.id, "Yeh App Task ab band ho chuka hai!", show_alert=True)
        return

    name, link, code, rew, inst, _ = row
    cursor.execute("SELECT status FROM user_app_claims WHERE user_id = ? AND app_id = ?", (user_id, aid))
    st_row = cursor.fetchone()
    st = st_row[0] if st_row else "none"

    if st == "approved":
        bot.answer_callback_query(call.id, f"✅ Aap yeh task complete kar chuke hain (₹{fmt_rs(rew)} mil chuke hain)!", show_alert=True)
        return
    elif st == "pending":
        bot.answer_callback_query(call.id, "⏳ Aapka screenshot verification ke liye pending hai!", show_alert=True)
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"📲 Download {name}", url=link))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data=f"subapp_{aid}"))

    bot.send_message(
        user_id,
        f"🎉 <b>{html.escape(name)} — Earn ₹{fmt_rs(rew)}!</b>\n\n"
        f"📋 <b>How it works:</b>\n{html.escape(inst)}\n\n"
        f"🔑 <b>Referral Code (Tap to Copy):</b> <code>{html.escape(code)}</code>\n\n"
        f"👇 Complete karne ke baad niche <b>📸 Submit Screenshot</b> button dabakar proof bhejein:",
        reply_markup=markup,
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("subapp_"))
def ask_app_screenshot(call):
    user_id = call.from_user.id
    aid = int(call.data.split("_")[1])
    msg = bot.send_message(user_id, "📸 App ka <b>Completed Task / Dashboard Screenshot (Photo)</b> bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_app_screenshot, aid)

def receive_app_screenshot(message, aid):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein! Dubara <b>🎁 App Tasks</b> par click karein.", parse_mode="HTML", reply_markup=main_menu())
        return

    cursor.execute("SELECT name, ref_code, reward FROM app_offers WHERE id = ?", (aid,))
    row = cursor.fetchone()
    if not row:
        return
    name, code, rew = row

    cursor.execute("INSERT OR REPLACE INTO user_app_claims (user_id, app_id, status) VALUES (?, ?, 'pending')", (user_id, aid))
    conn.commit()
    bot.send_message(user_id, f"✅ <b>{html.escape(name)} Screenshot Submitted!</b> Verify hote hi ₹{fmt_rs(rew)} wallet mein add honge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rew)})", callback_data=f"appdec_approve_{user_id}_{aid}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"appdec_reject_{user_id}_{aid}")
    )
    bot.send_photo(
        ADMIN_ID,
        message.photo[-1].file_id,
        caption=f"📱 <b>APP PROOF: {html.escape(name)}</b>\n👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n🔑 Code: <code>{html.escape(code)}</code> | ₹{fmt_rs(rew)}",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("appdec_"))
def admin_app_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, uid_str, aid_str = call.data.split("_")
    target_user, aid = int(uid_str), int(aid_str)

    cursor.execute("SELECT name, reward FROM app_offers WHERE id = ?", (aid,))
    row = cursor.fetchone()
    name, rew = (row[0], row[1]) if row else ("App Task", 5.0)

    if action == "approve":
        cursor.execute("UPDATE user_app_claims SET status = 'approved' WHERE user_id = ? AND app_id = ?", (target_user, aid))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_app = earn_app + ? WHERE user_id = ?", (rew, rew, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 <b>{html.escape(name)} Approved!</b> +₹{fmt_rs(rew)} added!", parse_mode="HTML")
        except Exception:
            pass
    else:
        cursor.execute("UPDATE user_app_claims SET status = 'none' WHERE user_id = ? AND app_id = ?", (target_user, aid))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"❌ <b>{html.escape(name)} Rejected!</b> Sahi screenshot dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- 2. MULTI-ORDER MAP REVIEWS (SMM STAR PRIME STYLE WITH COMMENT) ---
@bot.message_handler(func=lambda m: m.text == "🗺️ Map Reviews")
def list_user_reviews(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("SELECT id, title, reward FROM review_orders WHERE active = 1")
    orders = cursor.fetchall()
    if not orders:
        bot.send_message(user_id, "⏳ <b>Abhi koi Google Map Review order available nahi hai!</b>\nRequest Admin ko bhej di gayi hai, jald hi naye orders add honge!", parse_mode="HTML")
        bot.send_message(ADMIN_ID, f"🔔 <b>MAP REVIEW DEMAND:</b> {html.escape(message.from_user.first_name)} | <code>{user_id}</code>", parse_mode="HTML")
        return

    markup = InlineKeyboardMarkup()
    for oid, title, rew in orders:
        cursor.execute("SELECT status FROM user_review_claims WHERE user_id = ? AND order_id = ?", (user_id, oid))
        st_row = cursor.fetchone()
        st = st_row[0] if st_row else "none"
        badge = "✅ Done" if st == "approved" else ("⏳ Pending" if st == "pending" else f"₹{fmt_rs(rew)}")
        markup.add(InlineKeyboardButton(f"📍 {title} ({badge})", callback_data=f"viewrev_{oid}"))

    bot.send_message(
        user_id,
        "🗺️ <b>LIVE GOOGLE MAP REVIEW ORDERS</b>\n\nNiche diye gaye orders mein 5-Star review aur diya gaya comment post karke screenshot submit karein:",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("viewrev_"))
def view_single_review(call):
    user_id = call.from_user.id
    oid = int(call.data.split("_")[1])
    cursor.execute("SELECT title, link, reward, comment_text, active FROM review_orders WHERE id = ?", (oid,))
    row = cursor.fetchone()
    if not row or row[4] != 1:
        bot.answer_callback_query(call.id, "Yeh order complete/band ho chuka hai!", show_alert=True)
        return

    title, link, rew, comment_txt, _ = row
    cursor.execute("SELECT status FROM user_review_claims WHERE user_id = ? AND order_id = ?", (user_id, oid))
    st_row = cursor.fetchone()
    st = st_row[0] if st_row else "none"

    if st == "approved":
        bot.answer_callback_query(call.id, "✅ Aap yeh review order complete kar chuke hain!", show_alert=True)
        return
    elif st == "pending":
        bot.answer_callback_query(call.id, "⏳ Aapka screenshot verification ke liye pending hai!", show_alert=True)
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📍 Open Google Maps Link", url=link))
    markup.add(InlineKeyboardButton("📸 Submit Review Screenshot", callback_data=f"subrev_{oid}"))

    bot.send_message(
        user_id,
        f"🗺️ <b>Order #{oid}: {html.escape(title)} — Earn ₹{fmt_rs(rew)}!</b>\n\n"
        f"1️⃣ Niche button se Google Maps link kholein aur <b>5-Star Rating</b> dein.\n"
        f"2️⃣ Niche diya gaya <b>Comment</b> copy karke review mein paste karein (tap to copy):\n\n"
        f"<code>{html.escape(comment_txt)}</code>\n\n"
        f"3️⃣ Review post karne ke baad uska <b>Screenshot</b> lein aur <b>📸 Submit Review Screenshot</b> dabakar bhej dein!",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("subrev_"))
def ask_rev_screenshot(call):
    user_id = call.from_user.id
    oid = int(call.data.split("_")[1])
    msg = bot.send_message(user_id, "📸 Apne <b>Posted Google Review ka Screenshot (Photo)</b> bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_rev_screenshot, oid)

def receive_rev_screenshot(message, oid):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein! Dubara <b>🗺️ Map Reviews</b> dabayein.", parse_mode="HTML", reply_markup=main_menu())
        return

    cursor.execute("SELECT title, reward, comment_text FROM review_orders WHERE id = ?", (oid,))
    row = cursor.fetchone()
    if not row:
        return
    title, rew, comment_txt = row

    cursor.execute("INSERT OR REPLACE INTO user_review_claims (user_id, order_id, status) VALUES (?, ?, 'pending')", (user_id, oid))
    conn.commit()
    bot.send_message(user_id, f"✅ <b>Review Screenshot Submitted!</b> Verify hote hi ₹{fmt_rs(rew)} wallet mein add honge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rew)})", callback_data=f"revdec_approve_{user_id}_{oid}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"revdec_reject_{user_id}_{oid}")
    )
    bot.send_photo(
        ADMIN_ID,
        message.photo[-1].file_id,
        caption=(
            f"🗺️ <b>REVIEW PROOF: {html.escape(title)} (#{oid})</b>\n"
            f"👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n"
            f"💬 Expected Comment: <i>{html.escape(comment_txt[:100])}</i>"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("revdec_"))
def admin_rev_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, uid_str, oid_str = call.data.split("_")
    target_user, oid = int(uid_str), int(oid_str)

    cursor.execute("SELECT title, reward FROM review_orders WHERE id = ?", (oid,))
    row = cursor.fetchone()
    title, rew = (row[0], row[1]) if row else ("Map Review", 5.0)

    if action == "approve":
        cursor.execute("UPDATE user_review_claims SET status = 'approved' WHERE user_id = ? AND order_id = ?", (target_user, oid))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_review = earn_review + ? WHERE user_id = ?", (rew, rew, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 <b>Review Approved ({html.escape(title)})!</b> +₹{fmt_rs(rew)} added!", parse_mode="HTML")
        except Exception:
            pass
    else:
        cursor.execute("UPDATE user_review_claims SET status = 'none' WHERE user_id = ? AND order_id = ?", (target_user, oid))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"❌ <b>Review Rejected ({html.escape(title)})!</b> Sahi comment ke saath dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- 3. SHORTLINK TASK (STRICTLY ONE-TIME PER USER) ---
@bot.message_handler(func=lambda m: m.text and "Shortlink Task" in m.text)
def shortlink_task_handler(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    if get_setting("sl_active", "0") != "1" or not get_setting("sl_link", ""):
        bot.send_message(user_id, "⏳ <b>Abhi Shortlink Task available nahi hai!</b>", parse_mode="HTML")
        return

    cursor.execute("SELECT sl_done FROM users WHERE user_id = ?", (user_id,))
    if (cursor.fetchone()[0] or 0) == 1:
        bot.send_message(
            user_id,
            "✅ <b>Aap yeh Shortlink Task pehle hi complete kar chuke hain!</b>\n\n"
            "<i>(Note: Ek user ek shortlink task sirf ek hi baar complete kar sakta hai. Jab naya link aayega tab dubara milega!)</i>",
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
        f"🔗 <b>Shortlink Task — Earn ₹{sl_rew} (One-Time)!</b>\n\n"
        f"📌 <b>Steps:</b>\n"
        f"1️⃣ Niche <b>🔗 Open Shortlink & Get Code</b> dabayein.\n"
        f"2️⃣ Pehle page par <b>'Continue with ads →'</b> par click karein.\n"
        f"3️⃣ Agle page par <b>15 second wait</b> karein aur sabse niche <b>CONTINUE / GET LINK</b> dabayein.\n"
        f"4️⃣ Aakhiri page par mila <b>Secret Code</b> yahan <b>🔑 Enter Secret Code</b> dabakar bhejein!",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "enter_sl_code")
def ask_shortlink_code(call):
    msg = bot.send_message(call.from_user.id, "🔑 Shortlink ke aakhiri page par mila <b>Secret Code</b> likh kar bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, verify_shortlink_code)

def verify_shortlink_code(message):
    user_id = message.from_user.id
    entered = (message.text or "").strip().upper()
    correct_code = get_setting("sl_code", "").strip().upper()
    if not correct_code or entered != correct_code:
        bot.send_message(user_id, "❌ <b>Galat Secret Code!</b> Link poora open karke sahi code daalein.", parse_mode="HTML", reply_markup=main_menu())
        return
    cursor.execute("SELECT sl_done FROM users WHERE user_id = ?", (user_id,))
    if (cursor.fetchone()[0] or 0) == 1:
        bot.send_message(user_id, "⚠️ Aap yeh task pehle hi claim kar chuke hain!", reply_markup=main_menu())
        return
    rew = get_sl_reward()
    cursor.execute("UPDATE users SET balance = balance + ?, earn_shortlink = earn_shortlink + ?, sl_done = 1 WHERE user_id = ?", (rew, rew, user_id))
    conn.commit()
    bot.send_message(user_id, f"🎉 <b>Shortlink Verified!</b> +₹{fmt_rs(rew)} added!", parse_mode="HTML", reply_markup=main_menu())

# --- 4. VIP PASS (WITH QR SCREENSHOT SUPPORT) ---
@bot.message_handler(func=lambda m: m.text == "⚡ VIP Pass (Instant)")
def vip_pass_menu(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    if is_user_vip(user_id):
        bot.send_message(user_id, "👑 <b>Aap Pehle Hi VIP Member Hain!</b>\n✅ Daily Bonus: ₹1.00 | ✅ Withdraw: 10 Mins Instant", parse_mode="HTML")
        return

    cursor.execute("SELECT status FROM vip_requests WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[0] == "pending":
        bot.send_message(user_id, "⏳ Aapka VIP payment screenshot verification ke liye pending hai!")
        return

    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    vip_pr = fmt_rs(get_vip_price())
    qr_file_id = get_setting("vip_qr_file_id", "")

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📸 Submit Payment Screenshot", callback_data="buy_vip_ss"))

    caption_txt = (
        f"⚡ <b>VIP PASS UPGRADE — Sirf ₹{vip_pr} (Lifetime)</b>\n\n"
        f"1️⃣ <b>Instant Withdraw (10 Mins)</b>\n"
        f"2️⃣ <b>Double Daily Bonus (₹{fmt_rs(VIP_DAILY_BONUS)}/day)</b>\n\n"
        f"💳 Upar diye gaye QR Code par scan karke ya is UPI ID par <b>₹{vip_pr}</b> pay karein:\n"
        f"👉 <code>{upi_id}</code>\n\n"
        f"Payment ke baad niche button dabakar screenshot bhejein:"
    )

    if qr_file_id:
        bot.send_photo(user_id, qr_file_id, caption=caption_txt, reply_markup=markup, parse_mode="HTML")
    else:
        bot.send_message(user_id, caption_txt, reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "buy_vip_ss")
def ask_vip_screenshot(call):
    vip_pr = fmt_rs(get_vip_price())
    msg = bot.send_message(call.from_user.id, f"📸 Apne <b>₹{vip_pr} UPI Payment ka Screenshot</b> bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_vip_screenshot)

def receive_vip_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    cursor.execute("INSERT OR REPLACE INTO vip_requests (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()
    bot.send_message(user_id, "✅ Payment Screenshot Submitted! Admin verify karte hi VIP activate ho jayega.", reply_markup=main_menu())
    vip_pr = fmt_rs(get_vip_price())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ Activate VIP", callback_data=f"v_approve_{user_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"v_reject_{user_id}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"⚡ <b>VIP PASS PAYMENT (₹{vip_pr})</b> | <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("v_"))
def admin_vip_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, uid_str = call.data.split("_")
    target_user = int(uid_str)
    if action == "approve":
        cursor.execute("UPDATE vip_requests SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET is_vip = 1 WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n✅ VIP ACTIVATED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, "👑 <b>BADHAI HO! Aapka VIP Pass activate ho gaya hai!</b>", parse_mode="HTML")
        except Exception:
            pass
    else:
        cursor.execute("UPDATE vip_requests SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

# --- SUPPORT, DAILY BONUS, SELL, LEADERBOARD, PROMO, PROFILE, WITHDRAW ---
@bot.message_handler(func=lambda m: m.text == "🆘 Support / Help")
def support_help_menu(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("💬 Message Admin / Support", callback_data="contact_admin"))
    markup.add(InlineKeyboardButton("📢 Official Channel", url=MAIN_CHANNEL["link"]))
    markup.add(InlineKeyboardButton("👥 Official Group", url=MAIN_GROUP["link"]))
    bot.send_message(user_id, "🆘 <b>HELP & SUPPORT CENTER</b>\n\nKoi bhi problem ho toh niche button dabakar seedha Admin ko message bhejein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "contact_admin")
def ask_support_msg(call):
    msg = bot.send_message(call.from_user.id, "✍️ Apna <b>Sawal, Problem ya Screenshot</b> niche bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, forward_to_admin)

def forward_to_admin(message):
    user_id = message.from_user.id
    text = (message.text or message.caption or "").strip()
    if text.startswith("/"):
        return
    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("↩️ Reply to User", callback_data=f"sup_reply_{user_id}"))
    if message.photo:
        bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"🆘 <b>SUPPORT (PHOTO)</b>\n👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n📝 {html.escape(text)}", reply_markup=markup, parse_mode="HTML")
    elif text:
        bot.send_message(ADMIN_ID, f"🆘 <b>SUPPORT MESSAGE</b>\n👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n\n💬 {html.escape(text)}", reply_markup=markup, parse_mode="HTML")
    else:
        bot.send_message(user_id, "❌ Sirf text ya photo bhejein.", reply_markup=main_menu())
        return
    bot.send_message(user_id, "✅ Message Admin ko bhej diya gaya hai! Jald hi reply milega.", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: call.data.startswith("sup_reply_"))
def admin_support_reply_prompt(call):
    if call.from_user.id != ADMIN_ID:
        return
    target_user = int(call.data.split("_")[2])
    msg = bot.send_message(ADMIN_ID, f"✍️ User <code>{target_user}</code> ko reply likhein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, send_admin_support_reply, target_user)

def send_admin_support_reply(message, target_user):
    reply_txt = (message.text or "").strip()
    if reply_txt:
        try:
            bot.send_message(target_user, f"📩 <b>Support Reply from Admin:</b>\n\n{html.escape(reply_txt)}", parse_mode="HTML")
            bot.send_message(ADMIN_ID, f"✅ Reply sent to <code>{target_user}</code>", parse_mode="HTML")
        except Exception as e:
            bot.send_message(ADMIN_ID, f"❌ Error: {e}")

@bot.message_handler(func=lambda m: m.text == "📅 Daily Bonus")
def daily_checkin(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    vip = is_user_vip(user_id)
    bonus = VIP_DAILY_BONUS if vip else DAILY_BONUS
    now = int(time.time())
    cursor.execute("SELECT last_checkin FROM users WHERE user_id = ?", (user_id,))
    last_time = cursor.fetchone()[0] or 0
    if now - last_time >= 86400:
        cursor.execute("UPDATE users SET balance = balance + ?, earn_daily = earn_daily + ?, last_checkin = ? WHERE user_id = ?", (bonus, bonus, now, user_id))
        conn.commit()
        bot.send_message(user_id, f"🎉 <b>Daily Bonus Claimed!</b> +₹{fmt_rs(bonus)} added!\n💳 Balance: ₹{fmt_rs(get_balance(user_id))}", parse_mode="HTML")
    else:
        rem = 86400 - (now - last_time)
        bot.send_message(user_id, f"⏳ Bacha Hua Time: <b>{rem//3600}h {(rem%3600)//60}m {(rem%60)}s</b>", parse_mode="HTML")

@bot.message_handler(func=lambda m: m.text == "💼 Sell Gmail / Cloud")
def sell_accounts_menu(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    g_active = get_setting("gmail_active", "0") == "1"
    g_rate = get_setting("gmail_rate", "10")
    c_active = get_setting("cloud_active", "0") == "1"
    c_rate = get_setting("cloud_rate", "150")
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"📧 Sell Gmail (₹{g_rate})" if g_active else "📧 Sell Gmail (OFF ❌)", callback_data="sell_gmail"))
    markup.add(InlineKeyboardButton(f"☁️ Sell Google Cloud (₹{c_rate})" if c_active else "☁️ Sell Google Cloud (OFF ❌)", callback_data="sell_cloud"))
    bot.send_message(user_id, "💼 <b>Sell Gmail & Google Cloud Accounts</b>\nCategory chunein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data in ["sell_gmail", "sell_cloud"])
def sell_select_type(call):
    user_id = call.from_user.id
    if call.data == "sell_gmail":
        if get_setting("gmail_active", "0") != "1":
            bot.answer_callback_query(call.id, "❌ Abhi Gmail buying band hai!", show_alert=True)
            return
        rate, acc_type = float(get_setting("gmail_rate", "10")), "Gmail Account"
    else:
        if get_setting("cloud_active", "0") != "1":
            bot.answer_callback_query(call.id, "❌ Abhi Cloud buying band hai!", show_alert=True)
            return
        rate, acc_type = float(get_setting("cloud_rate", "150")), "Google Cloud Account"
    bot.delete_message(user_id, call.message.message_id)
    msg = bot.send_message(user_id, f"✍️ Apna <b>{acc_type}</b> Email aur Password likh kar bhejein (Rate: ₹{fmt_rs(rate)}):", parse_mode="HTML")
    bot.register_next_step_handler(msg, process_sell_submission, acc_type, rate)

def process_sell_submission(message, acc_type, rate):
    user_id = message.from_user.id
    details = (message.text or "").strip()
    if len(details) < 8 or details.startswith("/"):
        bot.send_message(user_id, "❌ Cancel!", reply_markup=main_menu())
        return
    cursor.execute("INSERT INTO sell_submissions (user_id, acc_type, rate, details, status) VALUES (?, ?, ?, ?, 'pending')", (user_id, acc_type, rate, details))
    sub_id = cursor.lastrowid
    conn.commit()
    bot.send_message(user_id, f"✅ {acc_type} (#{sub_id}) Submitted! Verify hote hi ₹{fmt_rs(rate)} milenge.", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rate)})", callback_data=f"s_approve_{sub_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"s_reject_{sub_id}"))
    bot.send_message(ADMIN_ID, f"💼 <b>SELL #{sub_id} ({acc_type} - ₹{fmt_rs(rate)})</b>\n🆔 <code>{user_id}</code>\n<pre>{html.escape(details)}</pre>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("s_"))
def admin_sell_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, sub_id_str = call.data.split("_")
    sub_id = int(sub_id_str)
    cursor.execute("SELECT user_id, acc_type, rate, status FROM sell_submissions WHERE id = ?", (sub_id,))
    row = cursor.fetchone()
    if not row or row[3] != "pending":
        return
    target_user, acc_type, rate, _ = row
    if action == "approve":
        cursor.execute("UPDATE sell_submissions SET status = 'approved' WHERE id = ?", (sub_id,))
        cursor.execute("UPDATE users SET balance = balance + ?, earn_sell = earn_sell + ? WHERE user_id = ?", (rate, rate, target_user))
        conn.commit()
        bot.edit_message_text(call.message.html_text + "\n✅ APPROVED", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 {acc_type} (#{sub_id}) Approved! +₹{fmt_rs(rate)} added.")
        except Exception:
            pass
    else:
        cursor.execute("UPDATE sell_submissions SET status = 'rejected' WHERE id = ?", (sub_id,))
        conn.commit()
        bot.edit_message_text(call.message.html_text + "\n❌ REJECTED", ADMIN_ID, call.message.message_id, parse_mode="HTML")

@bot.message_handler(func=lambda m: m.text == "🏆 Leaderboard")
def show_leaderboard(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    top_users = get_top_referrers(10)
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    lines = ["🏆 <b>TOP 10 REFERRERS LEADERBOARD</b>\n"]
    for idx, (uid, fname, rcount) in enumerate(top_users):
        lines.append(f"{medals[idx]} <b>{html.escape(fname)[:15]}</b> — {rcount} Refs | 🎁 <b>₹{LEADERBOARD_PRIZES[idx]}</b>")
    if not top_users:
        lines.append("Abhi koi referrer nahi hai. Rank #1 par aakar ₹30 jeetein!\n")
    lines.append("\n📌 <b>Prizes:</b> 1st: ₹30 | 2nd: ₹20 | 3rd: ₹15 | 4th: ₹10 | 5th: ₹8 | 6th: ₹6 | 7th: ₹5 | 8th: ₹4 | 9th: ₹3 | 10th: ₹2")
    bot.send_message(user_id, "\n".join(lines), parse_mode="HTML")

@bot.message_handler(func=lambda m: m.text == "🎟️ Promo Code")
def ask_promo_code(message):
    if not is_joined_all(message.from_user.id):
        return start(message)
    msg = bot.send_message(message.from_user.id, "🎟️ Channel (@Realearner8) par diya gaya <b>Promo Code</b> likhein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, redeem_promo_code)

def redeem_promo_code(message):
    user_id = message.from_user.id
    code = (message.text or "").strip().upper()
    cursor.execute("SELECT amount, max_uses, used_count FROM promo_codes WHERE code = ?", (code,))
    promo = cursor.fetchone()
    if not promo:
        bot.send_message(user_id, "❌ Invalid Promo Code!", reply_markup=main_menu())
        return
    amount, max_uses, used_count = promo
    cursor.execute("SELECT 1 FROM promo_claims WHERE user_id = ? AND code = ?", (user_id, code))
    if cursor.fetchone() or used_count >= max_uses:
        bot.send_message(user_id, "⚠️ Code already claimed or limit over!", reply_markup=main_menu())
        return
    cursor.execute("INSERT INTO promo_claims (user_id, code) VALUES (?, ?)", (user_id, code))
    cursor.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?", (code,))
    cursor.execute("UPDATE users SET balance = balance + ?, earn_promo = earn_promo + ? WHERE user_id = ?", (amount, amount, user_id))
    conn.commit()
    bot.send_message(user_id, f"🎉 Lifafa Claimed! +₹{fmt_rs(amount)} added!", reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "📊 My Profile")
def my_profile(message):
    user_id = message.from_user.id
    fname = message.from_user.first_name or "User"
    ensure_user(user_id, fname)
    if not is_joined_all(user_id):
        return start(message)
    cursor.execute("SELECT balance, is_vip, earn_refer, earn_daily, earn_app, earn_review, earn_promo, earn_sell, earn_shortlink, total_withdrawn FROM users WHERE user_id = ?", (user_id,))
    bal, vip, e_ref, e_day, e_app, e_rev, e_pro, e_sell, e_sl, t_wd = cursor.fetchone()
    total_refs, active_refs, left_refs = get_referral_stats(user_id)
    bot.send_message(
        user_id,
        f"📊 <b>MY PROFILE</b> ({'👑 VIP' if vip==1 else 'Standard'})\n\n"
        f"💰 <b>Balance:</b> ₹{fmt_rs(bal)} | 🏦 <b>Withdrawn:</b> ₹{fmt_rs(t_wd)}\n"
        f"👥 <b>Referrals:</b> {total_refs} (Active: {active_refs} | Left: {left_refs})\n\n"
        f"💵 <b>Earnings:</b>\n"
        f"• Refer: ₹{fmt_rs(e_ref)} | Daily: ₹{fmt_rs(e_day)}\n"
        f"• Shortlink: ₹{fmt_rs(e_sl)} | App Tasks: ₹{fmt_rs(e_app)}\n"
        f"• Reviews: ₹{fmt_rs(e_rev)} | Sell: ₹{fmt_rs(e_sell)} | Promo: ₹{fmt_rs(e_pro)}",
        parse_mode="HTML"
    )

@bot.message_handler(func=lambda m: m.text == "💰 Balance")
def check_balance(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    vip = is_user_vip(user_id)
    total, active, left = get_referral_stats(user_id)
    bot.send_message(
        user_id,
        f"💰 <b>Balance:</b> ₹{fmt_rs(bal)} | 👥 <b>Refs:</b> {total} (Active: {active})\n"
        f"💸 <b>Min Withdraw:</b> ₹{fmt_rs(MIN_WITHDRAW)} (Fee: ₹{fmt_rs(WITHDRAW_FEE)})\n"
        f"⏳ <b>Time:</b> {'⚡ 10 Mins (VIP)' if vip else '3 to 4 Days'}",
        parse_mode="HTML"
    )

@bot.message_handler(func=lambda m: m.text == "🔗 Refer & Earn")
def refer_link(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    link = f"https://t.me/{bot.get_me().username}?start={user_id}"
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📢 Official Channel", url=MAIN_CHANNEL["link"]))
    markup.add(InlineKeyboardButton("👥 Official Group", url=MAIN_GROUP["link"]))
    bot.send_message(user_id, f"🎁 <b>Har Valid Refer par ₹{fmt_rs(REFER_BONUS)} Kamayein!</b>\n\n🔗 <b>Aapka Link:</b>\n<code>{link}</code>", reply_markup=markup, parse_mode="HTML")

@bot.message_handler(func=lambda m: m.text == "💸 Withdraw")
def withdraw_step1(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    bal = get_balance(user_id)
    if bal < MIN_WITHDRAW:
        bot.send_message(user_id, f"❌ Minimum Withdraw ₹{fmt_rs(MIN_WITHDRAW)} hai. Aapka balance: ₹{fmt_rs(bal)}")
        return
    final_payout = round(bal - WITHDRAW_FEE, 2)
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📲 UPI Transfer", callback_data="wd_UPI"))
    markup.add(InlineKeyboardButton("🛒 Amazon Gift Card", callback_data="wd_Amazon Gift Card"))
    markup.add(InlineKeyboardButton("▶️ Google Play Redeem Code", callback_data="wd_Google Play Code"))
    bot.send_message(user_id, f"✅ Balance: ₹{fmt_rs(bal)} | Net Payout: <b>₹{fmt_rs(final_payout)}</b>\nMethod chunein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("wd_"))
def withdraw_method(call):
    method = call.data.split("_", 1)[1]
    bot.delete_message(call.from_user.id, call.message.message_id)
    msg = bot.send_message(call.from_user.id, f"Apna <b>{'UPI ID' if method=='UPI' else 'Email ID'}</b> likh kar bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, process_withdraw, method)

def process_withdraw(message, method):
    user_id = message.from_user.id
    details = (message.text or "").strip()
    if len(details) < 5 or details.startswith("/"):
        bot.send_message(user_id, "❌ Invalid Details!", reply_markup=main_menu())
        return
    bal = get_balance(user_id)
    vip = is_user_vip(user_id)
    if bal >= MIN_WITHDRAW:
        final_payout = round(bal - WITHDRAW_FEE, 2)
        total, active, left = get_referral_stats(user_id)
        cursor.execute("UPDATE users SET balance = 0.0, total_withdrawn = total_withdrawn + ? WHERE user_id = ?", (bal, user_id))
        conn.commit()
        bot.send_message(user_id, f"✅ <b>Withdraw Submitted!</b>\nNet: ₹{fmt_rs(final_payout)} ({method})\n⏳ {'⚡ 10 mins (VIP)' if vip else '3 to 4 days'}", parse_mode="HTML", reply_markup=main_menu())
        bot.send_message(ADMIN_ID, f"{'👑 VIP WITHDRAW' if vip else '🔔 WITHDRAW'}\n👤 {html.escape(message.from_user.first_name)} | <code>{user_id}</code>\n💵 ₹{fmt_rs(final_payout)} ({method}): <code>{html.escape(details)}</code>\n📊 Refs: {total} (Active: {active})\n<code>/msg {user_id} Aapka ₹{fmt_rs(final_payout)} {method} bhej diya gaya hai: </code>", parse_mode="HTML")

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
