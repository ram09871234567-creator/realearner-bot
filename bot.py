import os
import time
import html
import threading
import psycopg2
from flask import Flask
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup

# --- SETTINGS ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
DATABASE_URL = os.environ.get("DATABASE_URL")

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

# --- CLOUD POSTGRESQL CONNECTION (NEON) ---
db_lock = threading.Lock()
conn = None

def get_conn():
    global conn
    if conn is None or conn.closed != 0:
        conn = psycopg2.connect(DATABASE_URL, sslmode="require")
        conn.autocommit = True
    return conn

def db_query(sql, params=(), fetch=None):
    with db_lock:
        for attempt in range(2):
            try:
                c = get_conn()
                with c.cursor() as cur:
                    cur.execute(sql, params)
                    if fetch == "one":
                        return cur.fetchone()
                    elif fetch == "all":
                        return cur.fetchall()
                    return None
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                global conn
                conn = None
                if attempt == 1:
                    raise

def init_db():
    db_query("""
    CREATE TABLE IF NOT EXISTS users (
        user_id BIGINT PRIMARY KEY,
        first_name TEXT DEFAULT 'User',
        balance REAL DEFAULT 0.0,
        referred_by BIGINT,
        is_verified INTEGER DEFAULT 0,
        is_vip INTEGER DEFAULT 0,
        last_checkin BIGINT DEFAULT 0,
        sl_done INTEGER DEFAULT 0,
        joined_at BIGINT DEFAULT 0,
        last_active BIGINT DEFAULT 0,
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

    db_query("""
    CREATE TABLE IF NOT EXISTS app_offers (
        id SERIAL PRIMARY KEY,
        name TEXT,
        link TEXT,
        ref_code TEXT,
        reward REAL,
        instructions TEXT,
        active INTEGER DEFAULT 1
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS user_app_claims (
        user_id BIGINT,
        app_id INTEGER,
        status TEXT DEFAULT 'none',
        PRIMARY KEY (user_id, app_id)
    )
    """)

    db_query("""
    CREATE TABLE IF NOT EXISTS review_orders (
        id SERIAL PRIMARY KEY,
        title TEXT,
        link TEXT,
        reward REAL,
        comment_text TEXT,
        active INTEGER DEFAULT 1
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS user_review_claims (
        user_id BIGINT,
        order_id INTEGER,
        status TEXT DEFAULT 'none',
        PRIMARY KEY (user_id, order_id)
    )
    """)

    db_query("CREATE TABLE IF NOT EXISTS vip_requests (user_id BIGINT PRIMARY KEY, status TEXT DEFAULT 'none')")
    db_query("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    db_query("""
    CREATE TABLE IF NOT EXISTS promo_codes (
        code TEXT PRIMARY KEY,
        amount REAL,
        max_uses INTEGER,
        used_count INTEGER DEFAULT 0
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS promo_claims (
        user_id BIGINT,
        code TEXT,
        PRIMARY KEY (user_id, code)
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS sell_submissions (
        id SERIAL PRIMARY KEY,
        user_id BIGINT,
        acc_type TEXT,
        rate REAL,
        details TEXT,
        status TEXT DEFAULT 'pending'
    )
    """)

    # Insert Default Apps (ProRewards & KOIN) if empty
    row = db_query("SELECT COUNT(*) FROM app_offers", fetch="one")
    if row and row[0] == 0:
        db_query(
            "INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (%s, %s, %s, %s, %s, 1)",
            (
                "ProRewards App",
                "https://play.google.com/store/apps/details?id=io.prorewards.twa&pcampaignid=web_share",
                "PRJDA1YS",
                5.0,
                "1. Download ProRewards app.\n2. Signup karte waqt Referral Code zaroor daalein.\n3. Register karke dashboard ka screenshot bhejein."
            )
        )
        db_query(
            "INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (%s, %s, %s, %s, %s, 1)",
            (
                "KOIN App",
                "https://play.google.com/store/apps/details?id=com.koinapp.co",
                "F85AB4BD",
                5.0,
                "1. Download KOIN app.\n2. Enter my referral code: F85AB4BD\n3. Complete any one task on app & send screenshot to get reward!"
            )
        )

init_db()

# --- HELPER FUNCTIONS ---
def fmt_rs(val):
    val = round(float(val), 2)
    return f"{int(val)}" if val.is_integer() else f"{val:.2f}"

def get_setting(key, default=""):
    row = db_query("SELECT value FROM settings WHERE key = %s", (key,), fetch="one")
    return row[0] if row else default

def set_setting(key, value):
    db_query(
        "INSERT INTO settings (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
        (key, value)
    )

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
    row = db_query("SELECT user_id FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if not row:
        if ref_id == user_id:
            ref_id = None
        db_query(
            "INSERT INTO users (user_id, first_name, balance, referred_by, is_verified, joined_at, last_active) VALUES (%s, %s, 0.0, %s, 0, %s, %s)",
            (user_id, first_name, ref_id, now, now)
        )
    else:
        if first_name and first_name != "User":
            db_query("UPDATE users SET first_name = %s, last_active = %s WHERE user_id = %s", (first_name, now, user_id))
        else:
            db_query("UPDATE users SET last_active = %s WHERE user_id = %s", (now, user_id))

def get_balance(user_id):
    ensure_user(user_id)
    row = db_query("SELECT balance FROM users WHERE user_id = %s", (user_id,), fetch="one")
    return round(float(row[0]), 2) if row else 0.0

def is_user_vip(user_id):
    ensure_user(user_id)
    row = db_query("SELECT is_vip FROM users WHERE user_id = %s", (user_id,), fetch="one")
    return (row[0] == 1) if row else False

# --- KEEP ALIVE WEB SERVER ---
@app.route('/')
def home():
    return "Realearner8 Bot is Running on Cloud DB!"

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
    refs = db_query("SELECT user_id FROM users WHERE referred_by = %s AND is_verified = 1", (referrer_id,), fetch="all") or []
    total = len(refs)
    active = 0
    for (ref_uid,) in refs:
        if is_joined_all(ref_uid):
            active += 1
    left = total - active
    return total, active, left

def get_top_referrers(limit=10):
    return db_query("""
        SELECT u.user_id, u.first_name, COUNT(r.user_id) as ref_count
        FROM users u
        JOIN users r ON u.user_id = r.referred_by
        WHERE r.is_verified = 1
        GROUP BY u.user_id, u.first_name
        ORDER BY ref_count DESC
        LIMIT %s
    """, (limit,), fetch="all") or []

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
        f"👑 <b>ADMIN CONTROL PANEL (☁️ CLOUD DB ACTIVE)</b>\n\n"
        f"💸 <b>0. Add / Restore User Balance:</b>\n"
        f"• <code>/addbal USER_ID AMOUNT</code> (Ex: <code>/addbal 8273200545 60</code>)\n\n"
        f"👥 <b>1. Group Check ({grp_status}):</b> <code>/checkgroup off</code> | <code>on</code>\n\n"
        f"🎁 <b>2. Manage App Tasks:</b>\n"
        f"• Add: <code>/addapp Name | Link | Code | 5 | Instructions</code>\n"
        f"• List/Del: <code>/listapps</code> | <code>/delapp ID</code>\n\n"
        f"🗺️ <b>3. Manage Map Reviews:</b>\n"
        f"• Add: <code>/addreview Title | Link | 5 | Comment text</code>\n"
        f"• List/Del: <code>/listreviews</code> | <code>/delreview ID</code>\n\n"
        f"⚡ <b>4. VIP Pass (₹{vip_pr} | QR: {qr_status} | {upi_id}):</b>\n"
        f"• Reply to QR photo with <code>/setvipqr</code> | <code>/setvipprice 1</code> | <code>/setupi 9350609552@fam</code>\n\n"
        f"🔗 <b>5. Shortlink ({sl_status}):</b>\n"
        f"• <code>/setlink LINK CODE</code> | <code>/setlinkreward 0.50</code> | <code>/offlink</code>\n\n"
        f"💼 <b>6. Sell Gmail/Cloud:</b> <code>/setgmail 10</code> | <code>/setcloud 150</code>\n"
        f"🎟️ <b>7. Lifafa:</b> <code>/addcode REAL7 2 7</code> | <code>/delcode REAL7</code>\n"
        f"📊 <b>8. More:</b> <code>/insights</code> | <code>/paytop10</code> | <code>/broadcast MSG</code> | <code>/msg ID MSG</code>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['addbal'])
def add_user_balance_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 3 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Format: <code>/addbal USER_ID AMOUNT</code>\nExample: <code>/addbal 8273200545 60</code>", parse_mode="HTML")
        return
    target_uid = int(parts[1])
    try:
        amt = float(parts[2])
    except ValueError:
        bot.send_message(ADMIN_ID, "❌ Amount number mein likhein.")
        return

    ensure_user(target_uid)
    db_query("UPDATE users SET balance = balance + %s WHERE user_id = %s", (amt, target_uid))
    new_bal = get_balance(target_uid)
    bot.send_message(ADMIN_ID, f"✅ Added <b>₹{fmt_rs(amt)}</b> to <code>{target_uid}</code>\n💳 User New Balance: <b>₹{fmt_rs(new_bal)}</b>", parse_mode="HTML")
    try:
        bot.send_message(target_uid, f"🎉 <b>Balance Added!</b>\nAdmin ne aapke wallet mein <b>₹{fmt_rs(amt)}</b> add kar diye hain!\n💳 <b>New Balance:</b> ₹{fmt_rs(new_bal)}", parse_mode="HTML")
    except Exception:
        pass

@bot.message_handler(commands=['checkgroup'])
def toggle_group_check(message):
    if message.from_user.id != ADMIN_ID:
        return
    arg = message.text.replace("/checkgroup", "", 1).strip().lower()
    if arg in ["on", "off"]:
        set_setting("check_group", "1" if arg == "on" else "0")
        bot.send_message(ADMIN_ID, f"✅ Group verification <b>{arg.upper()}</b>.", parse_mode="HTML")

@bot.message_handler(commands=['setvipqr'])
def set_vip_qr_photo(message):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.reply_to_message or not message.reply_to_message.photo:
        bot.send_message(ADMIN_ID, "❌ Apni <b>FamX QR Code photo</b> bhej kar us par <b>Reply</b> karke <code>/setvipqr</code> likhein!", parse_mode="HTML")
        return
    file_id = message.reply_to_message.photo[-1].file_id
    set_setting("vip_qr_file_id", file_id)
    bot.send_message(ADMIN_ID, "✅ <b>VIP Pass QR Screenshot Set Ho Gaya Hai!</b>", parse_mode="HTML")

# --- MANAGE MULTI-APP TASKS ---
@bot.message_handler(commands=['addapp'])
def add_app_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addapp", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 5 or not parts[1].startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Format:\n<code>/addapp App Name | App Link | Ref Code | Reward | Instructions</code>", parse_mode="HTML")
        return
    name, link, code, rew_str, inst = parts[0], parts[1], parts[2], parts[3], parts[4]
    try:
        rew = float(rew_str)
    except ValueError:
        return
    row = db_query(
        "INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (%s, %s, %s, %s, %s, 1) RETURNING id",
        (name, link, code, rew, inst),
        fetch="one"
    )
    bot.send_message(ADMIN_ID, f"✅ <b>New App Task Added!</b> (ID: #{row[0]})\n📱 <b>{html.escape(name)}</b> (₹{fmt_rs(rew)})", parse_mode="HTML")

@bot.message_handler(commands=['listapps'])
def list_app_offers(message):
    if message.from_user.id != ADMIN_ID:
        return
    rows = db_query("SELECT id, name, ref_code, reward FROM app_offers WHERE active = 1 ORDER BY id", fetch="all") or []
    if not rows:
        bot.send_message(ADMIN_ID, "Abhi koi active App Task nahi hai.")
        return
    txt = ["📱 <b>ACTIVE APP TASKS:</b>\n"]
    for aid, name, code, rew in rows:
        txt.append(f"• ID <b>#{aid}</b>: {html.escape(name)} (₹{fmt_rs(rew)} | Code: <code>{html.escape(code)}</code>)")
    txt.append("\nDelete: <code>/delapp ID</code>")
    bot.send_message(ADMIN_ID, "\n".join(txt), parse_mode="HTML")

@bot.message_handler(commands=['delapp'])
def delete_app_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2 and parts[1].isdigit():
        db_query("UPDATE app_offers SET active = 0 WHERE id = %s", (int(parts[1]),))
        bot.send_message(ADMIN_ID, f"🗑️ App Task #{parts[1]} removed.")

# --- MANAGE MULTI-ORDER MAP REVIEWS ---
@bot.message_handler(commands=['addreview'])
def add_review_order(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addreview", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 4 or not parts[1].startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Format:\n<code>/addreview Place Name | Maps Link | Reward | Comment text</code>", parse_mode="HTML")
        return
    title, link, rew_str, comment_txt = parts[0], parts[1], parts[2], parts[3]
    try:
        rew = float(rew_str)
    except ValueError:
        return
    row = db_query(
        "INSERT INTO review_orders (title, link, reward, comment_text, active) VALUES (%s, %s, %s, %s, 1) RETURNING id",
        (title, link, rew, comment_txt),
        fetch="one"
    )
    bot.send_message(ADMIN_ID, f"✅ <b>New Map Review Order Added!</b>\n🆔 Order #{row[0]}: <b>{html.escape(title)}</b> (₹{fmt_rs(rew)})", parse_mode="HTML")

@bot.message_handler(commands=['listreviews'])
def list_review_orders(message):
    if message.from_user.id != ADMIN_ID:
        return
    rows = db_query("SELECT id, title, reward FROM review_orders WHERE active = 1 ORDER BY id", fetch="all") or []
    if not rows:
        bot.send_message(ADMIN_ID, "Abhi koi active Map Review order nahi hai.")
        return
    txt = ["🗺️ <b>ACTIVE MAP REVIEW ORDERS:</b>\n"]
    for oid, title, rew in rows:
        txt.append(f"• Order <b>#{oid}</b>: {html.escape(title)} (₹{fmt_rs(rew)})")
    txt.append("\nDelete: <code>/delreview ID</code>")
    bot.send_message(ADMIN_ID, "\n".join(txt), parse_mode="HTML")

@bot.message_handler(commands=['delreview'])
def delete_review_order(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2 and parts[1].isdigit():
        db_query("UPDATE review_orders SET active = 0 WHERE id = %s", (int(parts[1]),))
        bot.send_message(ADMIN_ID, f"🗑️ Map Review Order #{parts[1]} removed.")

# --- OTHER ADMIN COMMANDS ---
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
    db_query("UPDATE users SET sl_done = 0")
    bot.send_message(ADMIN_ID, f"✅ <b>New Shortlink ON!</b>\nLink: {parts[1].strip()}\nCode: <code>{parts[2].strip().upper()}</code>", parse_mode="HTML", disable_web_page_preview=True)

@bot.message_handler(commands=['setlinkreward'])
def set_shortlink_reward(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2:
        try:
            rew = float(parts[1])
            set_setting("sl_reward", fmt_rs(rew))
            bot.send_message(ADMIN_ID, f"✅ Shortlink Reward: <b>₹{fmt_rs(rew)}</b>", parse_mode="HTML", reply_markup=main_menu())
        except ValueError:
            pass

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
    if len(parts) == 2:
        try:
            pr = float(parts[1])
            set_setting("vip_price", fmt_rs(pr))
            bot.send_message(ADMIN_ID, f"✅ VIP Pass Price: <b>₹{fmt_rs(pr)}</b>", parse_mode="HTML")
        except ValueError:
            pass

@bot.message_handler(commands=['setupi'])
def set_admin_upi(message):
    if message.from_user.id != ADMIN_ID:
        return
    upi = message.text.replace("/setupi", "", 1).strip()
    if "@" in upi:
        set_setting("admin_upi", upi)
        bot.send_message(ADMIN_ID, f"✅ VIP UPI Updated: <code>{upi}</code>", parse_mode="HTML")

@bot.message_handler(commands=['setgmail'])
def set_gmail_buying(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2:
        try:
            rate = float(parts[1])
            set_setting("gmail_active", "1")
            set_setting("gmail_rate", fmt_rs(rate))
            bot.send_message(ADMIN_ID, f"✅ Gmail Buying ON (₹{fmt_rs(rate)})")
        except ValueError:
            pass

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
    if len(parts) == 2:
        try:
            rate = float(parts[1])
            set_setting("cloud_active", "1")
            set_setting("cloud_rate", fmt_rs(rate))
            bot.send_message(ADMIN_ID, f"✅ Cloud Buying ON (₹{fmt_rs(rate)})")
        except ValueError:
            pass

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
    total_users = db_query("SELECT COUNT(*) FROM users", fetch="one")[0]
    vip_users = db_query("SELECT COUNT(*) FROM users WHERE is_vip = 1", fetch="one")[0]
    monthly_users = db_query("SELECT COUNT(*) FROM users WHERE last_active >= %s OR joined_at >= %s", (now - 30*86400, now - 30*86400), fetch="one")[0]
    today_joined = db_query("SELECT COUNT(*) FROM users WHERE joined_at >= %s", (now - 86400,), fetch="one")[0]
    sums = db_query("SELECT SUM(balance), SUM(total_withdrawn) FROM users", fetch="one")
    bot.send_message(
        ADMIN_ID,
        f"📈 <b>BOT INSIGHTS (☁️ CLOUD DB)</b>\n\n"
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
    if len(parts) == 4:
        code = parts[1].upper().strip()
        try:
            amount, limit = float(parts[2]), int(parts[3])
            db_query(
                "INSERT INTO promo_codes (code, amount, max_uses, used_count) VALUES (%s, %s, %s, 0) ON CONFLICT (code) DO UPDATE SET amount = EXCLUDED.amount, max_uses = EXCLUDED.max_uses, used_count = 0",
                (code, amount, limit)
            )
            db_query("DELETE FROM promo_claims WHERE code = %s", (code,))
            bot.send_message(ADMIN_ID, f"✅ Lifafa Created: <code>{code}</code> (₹{fmt_rs(amount)} for {limit} users)", parse_mode="HTML")
        except ValueError:
            pass

@bot.message_handler(commands=['delcode'])
def delete_promo_code(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2:
        code = parts[1].upper().strip()
        db_query("DELETE FROM promo_codes WHERE code = %s", (code,))
        bot.send_message(ADMIN_ID, f"🗑️ Code <code>{code}</code> deleted.", parse_mode="HTML")
@bot.message_handler(commands=['userinfo'])
def user_info_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Format: <code>/userinfo USER_ID</code>", parse_mode="HTML")
        return
    uid = int(parts[1])
    row = db_query("SELECT first_name, balance, is_vip, total_withdrawn FROM users WHERE user_id = %s", (uid,), fetch="one")
    if not row:
        bot.send_message(ADMIN_ID, "❌ User database mein nahi mila.")
        return
    total, active, left = get_referral_stats(uid)
    bot.send_message(
        ADMIN_ID,
        f"🔍 <b>USER RECORD ({uid})</b>\n"
        f"👤 Name: {html.escape(row[0])}\n"
        f"💰 Balance: <b>₹{fmt_rs(row[1])}</b> | 👑 VIP: {'Yes' if row[2]==1 else 'No'}\n"
        f"👥 Refs: Total {total} (Active: {active}) | 🏦 Withdrawn: ₹{fmt_rs(row[3])}",
        parse_mode="HTML"
    )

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
        db_query("UPDATE users SET balance = balance + %s WHERE user_id = %s", (prize, uid))
        report.append(f"#{idx+1} {html.escape(fname)} ({rcount} refs) → <b>+₹{prize}</b>")
        try:
            bot.send_message(uid, f"🏆 <b>CONGRATULATIONS!</b> Leaderboard Rank #{idx+1} jeetne par aapko <b>₹{prize}</b> mile hain!", parse_mode="HTML")
        except Exception:
            pass
    bot.send_message(ADMIN_ID, "\n".join(report), parse_mode="HTML")

@bot.message_handler(commands=['broadcast'])
def broadcast_msg(message):
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.replace("/broadcast", "", 1).strip()
    if not text:
        return
    users = db_query("SELECT user_id FROM users", fetch="all") or []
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
    row = db_query("SELECT referred_by, is_verified FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if row and row[1] == 0:
        ref_by = row[0]
        db_query("UPDATE users SET is_verified = 1 WHERE user_id = %s", (user_id,))
        if ref_by:
            ensure_user(ref_by)
            db_query("UPDATE users SET balance = balance + %s, earn_refer = earn_refer + %s WHERE user_id = %s", (REFER_BONUS, REFER_BONUS, ref_by))
            try:
                bot.send_message(ref_by, f"🎉 <b>New Referral!</b>\nAapke friend ne join kar liya hai. Aapke wallet mein <b>₹{fmt_rs(REFER_BONUS)}</b> add ho gaye hain!", parse_mode="HTML")
            except Exception:
                pass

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

# --- 1. MULTI-APP TASKS ---
@bot.message_handler(func=lambda m: m.text == "🎁 App Tasks")
def list_user_apps(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    apps = db_query("SELECT id, name, reward FROM app_offers WHERE active = 1 ORDER BY id", fetch="all") or []
    if not apps:
        bot.send_message(user_id, "⏳ Abhi koi App Task available nahi hai!")
        return

    markup = InlineKeyboardMarkup()
    for aid, name, rew in apps:
        st_row = db_query("SELECT status FROM user_app_claims WHERE user_id = %s AND app_id = %s", (user_id, aid), fetch="one")
        st = st_row[0] if st_row else "none"
        badge = "✅ Done" if st == "approved" else ("⏳ Pending" if st == "pending" else f"₹{fmt_rs(rew)}")
        markup.add(InlineKeyboardButton(f"📱 {name} ({badge})", callback_data=f"viewapp_{aid}"))

    bot.send_message(user_id, "🎁 <b>AVAILABLE APP TASKS</b>\n\nApp chunein aur complete karke reward kamayein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("viewapp_"))
def view_single_app(call):
    user_id = call.from_user.id
    aid = int(call.data.split("_")[1])
    row = db_query("SELECT name, link, ref_code, reward, instructions, active FROM app_offers WHERE id = %s", (aid,), fetch="one")
    if not row or row[5] != 1:
        bot.answer_callback_query(call.id, "Yeh App Task ab band ho chuka hai!", show_alert=True)
        return

    name, link, code, rew, inst, _ = row
    st_row = db_query("SELECT status FROM user_app_claims WHERE user_id = %s AND app_id = %s", (user_id, aid), fetch="one")
    st = st_row[0] if st_row else "none"

    if st in ["approved", "pending"]:
        bot.answer_callback_query(call.id, "✅ Aap yeh task pehle hi submit/complete kar chuke hain!", show_alert=True)
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"📲 Download {name}", url=link))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data=f"subapp_{aid}"))

    bot.send_message(
        user_id,
        f"🎉 <b>{html.escape(name)} — Earn ₹{fmt_rs(rew)}!</b>\n\n"
        f"📋 <b>How it works:</b>\n{html.escape(inst)}\n\n"
        f"🔑 <b>Referral Code (Tap to Copy):</b> <code>{html.escape(code)}</code>\n\n"
        f"👇 Complete karne ke baad niche <b>📸 Submit Screenshot</b> dabakar proof bhejein:",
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

    row = db_query("SELECT name, ref_code, reward FROM app_offers WHERE id = %s", (aid,), fetch="one")
    if not row:
        return
    name, code, rew = row

    db_query(
        "INSERT INTO user_app_claims (user_id, app_id, status) VALUES (%s, %s, 'pending') ON CONFLICT (user_id, app_id) DO UPDATE SET status = 'pending'",
        (user_id, aid)
    )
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

    row = db_query("SELECT name, reward FROM app_offers WHERE id = %s", (aid,), fetch="one")
    name, rew = (row[0], row[1]) if row else ("App Task", 5.0)

    if action == "approve":
        db_query("UPDATE user_app_claims SET status = 'approved' WHERE user_id = %s AND app_id = %s", (target_user, aid))
        db_query("UPDATE users SET balance = balance + %s, earn_app = earn_app + %s WHERE user_id = %s", (rew, rew, target_user))
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 <b>{html.escape(name)} Approved!</b> +₹{fmt_rs(rew)} added!", parse_mode="HTML")
        except Exception:
            pass
    else:
        db_query("UPDATE user_app_claims SET status = 'none' WHERE user_id = %s AND app_id = %s", (target_user, aid))
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"❌ <b>{html.escape(name)} Rejected!</b> Sahi screenshot dubara submit karein.", parse_mode="HTML")
        except Exception:
            pass

# --- 2. MULTI-ORDER MAP REVIEWS ---
@bot.message_handler(func=lambda m: m.text == "🗺️ Map Reviews")
def list_user_reviews(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    orders = db_query("SELECT id, title, reward FROM review_orders WHERE active = 1 ORDER BY id", fetch="all") or []
    if not orders:
        bot.send_message(user_id, "⏳ <b>Abhi koi Google Map Review order available nahi hai!</b>\nRequest Admin ko bhej di gayi hai!", parse_mode="HTML")
        bot.send_message(ADMIN_ID, f"🔔 <b>MAP REVIEW DEMAND:</b> {html.escape(message.from_user.first_name)} | <code>{user_id}</code>", parse_mode="HTML")
        return

    markup = InlineKeyboardMarkup()
    for oid, title, rew in orders:
        st_row = db_query("SELECT status FROM user_review_claims WHERE user_id = %s AND order_id = %s", (user_id, oid), fetch="one")
        st = st_row[0] if st_row else "none"
        badge = "✅ Done" if st == "approved" else ("⏳ Pending" if st == "pending" else f"₹{fmt_rs(rew)}")
        markup.add(InlineKeyboardButton(f"📍 {title[:30]} ({badge})", callback_data=f"viewrev_{oid}"))

    bot.send_message(user_id, "🗺️ <b>LIVE GOOGLE MAP REVIEW ORDERS</b>\n\nOrder chunein aur diya gaya comment paste karke screenshot submit karein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("viewrev_"))
def view_single_review(call):
    user_id = call.from_user.id
    oid = int(call.data.split("_")[1])
    row = db_query("SELECT title, link, reward, comment_text, active FROM review_orders WHERE id = %s", (oid,), fetch="one")
    if not row or row[4] != 1:
        bot.answer_callback_query(call.id, "Yeh order band ho chuka hai!", show_alert=True)
        return

    title, link, rew, comment_txt, _ = row
    st_row = db_query("SELECT status FROM user_review_claims WHERE user_id = %s AND order_id = %s", (user_id, oid), fetch="one")
    st = st_row[0] if st_row else "none"

    if st in ["approved", "pending"]:
        bot.answer_callback_query(call.id, "✅ Aap yeh review order pehle hi submit/complete kar chuke hain!", show_alert=True)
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

    row = db_query("SELECT title, reward, comment_text FROM review_orders WHERE id = %s", (oid,), fetch="one")
    if not row:
        return
    title, rew, comment_txt = row

    db_query(
        "INSERT INTO user_review_claims (user_id, order_id, status) VALUES (%s, %s, 'pending') ON CONFLICT (user_id, order_id) DO UPDATE SET status = 'pending'",
        (user_id, oid)
    )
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
            f"🗺️ <b>REVIEW PROOF: {html.escape(title[:40])} (#{oid})</b>\n"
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

    row = db_query("SELECT title, reward FROM review_orders WHERE id = %s", (oid,), fetch="one")
    title, rew = (row[0], row[1]) if row else ("Map Review", 5.0)

    if action == "approve":
        db_query("UPDATE user_review_claims SET status = 'approved' WHERE user_id = %s AND order_id = %s", (target_user, oid))
        db_query("UPDATE users SET balance = balance + %s, earn_review = earn_review + %s WHERE user_id = %s", (rew, rew, target_user))
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 <b>Review Approved!</b> +₹{fmt_rs(rew)} added!", parse_mode="HTML")
        except Exception:
            pass
    else:
        db_query("UPDATE user_review_claims SET status = 'none' WHERE user_id = %s AND order_id = %s", (target_user, oid))
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, "❌ <b>Review Rejected!</b> Sahi comment ke saath dubara submit karein.", parse_mode="HTML")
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

    row = db_query("SELECT sl_done FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if row and (row[0] or 0) == 1:
        bot.send_message(user_id, "✅ <b>Aap yeh Shortlink Task pehle hi complete kar chuke hain!</b>", parse_mode="HTML")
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
        bot.send_message(user_id, "❌ <b>Galat Secret Code!</b>", parse_mode="HTML", reply_markup=main_menu())
        return
    row = db_query("SELECT sl_done FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if row and (row[0] or 0) == 1:
        bot.send_message(user_id, "⚠️ Aap yeh task pehle hi claim kar chuke hain!", reply_markup=main_menu())
        return
    rew = get_sl_reward()
    db_query("UPDATE users SET balance = balance + %s, earn_shortlink = earn_shortlink + %s, sl_done = 1 WHERE user_id = %s", (rew, rew, user_id))
    bot.send_message(user_id, f"🎉 <b>Shortlink Verified!</b> +₹{fmt_rs(rew)} added!", parse_mode="HTML", reply_markup=main_menu())

# --- 4. VIP PASS (WITH QR SCREENSHOT) ---
@bot.message_handler(func=lambda m: m.text == "⚡ VIP Pass (Instant)")
def vip_pass_menu(message):
    user_id = message.from_user.id
    ensure_user(user_id, message.from_user.first_name or "User")
    if not is_joined_all(user_id):
        return start(message)

    if is_user_vip(user_id):
        bot.send_message(user_id, "👑 <b>Aap Pehle Hi VIP Member Hain!</b>\n✅ Daily Bonus: ₹1.00 | ✅ Withdraw: 10 Mins Instant", parse_mode="HTML")
        return

    row = db_query("SELECT status FROM vip_requests WHERE user_id = %s", (user_id,), fetch="one")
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
        f"💳 QR Code par scan karke ya is UPI ID par <b>₹{vip_pr}</b> pay karein:\n"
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
    db_query(
        "INSERT INTO vip_requests (user_id, status) VALUES (%s, 'pending') ON CONFLICT (user_id) DO UPDATE SET status = 'pending'",
        (user_id,)
    )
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
        db_query("UPDATE vip_requests SET status = 'approved' WHERE user_id = %s", (target_user,))
        db_query("UPDATE users SET is_vip = 1 WHERE user_id = %s", (target_user,))
        bot.edit_message_caption(call.message.caption + "\n✅ VIP ACTIVATED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, "👑 <b>BADHAI HO! Aapka VIP Pass activate ho gaya hai!</b>", parse_mode="HTML")
        except Exception:
            pass
    else:
        db_query("UPDATE vip_requests SET status = 'none' WHERE user_id = %s", (target_user,))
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
    row = db_query("SELECT last_checkin FROM users WHERE user_id = %s", (user_id,), fetch="one")
    last_time = (row[0] or 0) if row else 0
    if now - last_time >= 86400:
        db_query("UPDATE users SET balance = balance + %s, earn_daily = earn_daily + %s, last_checkin = %s WHERE user_id = %s", (bonus, bonus, now, user_id))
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
    row = db_query(
        "INSERT INTO sell_submissions (user_id, acc_type, rate, details, status) VALUES (%s, %s, %s, %s, 'pending') RETURNING id",
        (user_id, acc_type, rate, details),
        fetch="one"
    )
    sub_id = row[0]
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
    row = db_query("SELECT user_id, acc_type, rate, status FROM sell_submissions WHERE id = %s", (sub_id,), fetch="one")
    if not row or row[3] != "pending":
        return
    target_user, acc_type, rate, _ = row
    if action == "approve":
        db_query("UPDATE sell_submissions SET status = 'approved' WHERE id = %s", (sub_id,))
        db_query("UPDATE users SET balance = balance + %s, earn_sell = earn_sell + %s WHERE user_id = %s", (rate, rate, target_user))
        bot.edit_message_text(call.message.html_text + "\n✅ APPROVED", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"🎉 {acc_type} (#{sub_id}) Approved! +₹{fmt_rs(rate)} added.")
        except Exception:
            pass
    else:
        db_query("UPDATE sell_submissions SET status = 'rejected' WHERE id = %s", (sub_id,))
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
    promo = db_query("SELECT amount, max_uses, used_count FROM promo_codes WHERE code = %s", (code,), fetch="one")
    if not promo:
        bot.send_message(user_id, "❌ Invalid Promo Code!", reply_markup=main_menu())
        return
    amount, max_uses, used_count = promo
    claimed = db_query("SELECT 1 FROM promo_claims WHERE user_id = %s AND code = %s", (user_id, code), fetch="one")
    if claimed or used_count >= max_uses:
        bot.send_message(user_id, "⚠️ Code already claimed or limit over!", reply_markup=main_menu())
        return
    db_query("INSERT INTO promo_claims (user_id, code) VALUES (%s, %s)", (user_id, code))
    db_query("UPDATE promo_codes SET used_count = used_count + 1 WHERE code = %s", (code,))
    db_query("UPDATE users SET balance = balance + %s, earn_promo = earn_promo + %s WHERE user_id = %s", (amount, amount, user_id))
    bot.send_message(user_id, f"🎉 Lifafa Claimed! +₹{fmt_rs(amount)} added!", reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "📊 My Profile")
def my_profile(message):
    user_id = message.from_user.id
    fname = message.from_user.first_name or "User"
    ensure_user(user_id, fname)
    if not is_joined_all(user_id):
        return start(message)
    bal, vip, e_ref, e_day, e_app, e_rev, e_pro, e_sell, e_sl, t_wd = db_query(
        "SELECT balance, is_vip, earn_refer, earn_daily, earn_app, earn_review, earn_promo, earn_sell, earn_shortlink, total_withdrawn FROM users WHERE user_id = %s",
        (user_id,),
        fetch="one"
    )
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
        db_query("UPDATE users SET balance = 0.0, total_withdrawn = total_withdrawn + %s WHERE user_id = %s", (bal, user_id))
        bot.send_message(user_id, f"✅ <b>Withdraw Submitted!</b>\nNet: ₹{fmt_rs(final_payout)} ({method})\n⏳ {'⚡ 10 mins (VIP)' if vip else '3 to 4 days'}", parse_mode="HTML", reply_markup=main_menu())
        bot.send_message(ADMIN_ID, f"{'👑 VIP WITHDRAW' if vip else '🔔 WITHDRAW'}\n👤 {html.escape(message.from_user.first_name)} | <code>{user_id}</code>\n💵 ₹{fmt_rs(final_payout)} ({method}): <code>{html.escape(details)}</code>\n📊 Refs: {total} (Active: {active})\n<code>/msg {user_id} Aapka ₹{fmt_rs(final_payout)} {method} bhej diya gaya hai: </code>", parse_mode="HTML")

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
