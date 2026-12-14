import os
import time
import html
import random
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
ESCROW_GROUP = {"username": "@Realearnerescrow", "link": "https://t.me/Realearnerescrow", "label": "🛡️ Join Escrow Group (@Realearnerescrow)"}
DEFAULT_WHATSAPP_LINK = "https://chat.whatsapp.com/GlExsHXbvaKD8RpVai5P4W?s=cl&p=a&iam=2"

ADMIN_ID = 6674128951
DEFAULT_UPI = "9350609552@fam"
DEFAULT_CONTACT = "@realearner2"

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

# --- AUTO FOOTER ON EVERY USER MESSAGE ---
_orig_send_message = bot.send_message
_orig_send_photo = bot.send_photo

def _append_footer(text, chat_id):
    if not text or chat_id == ADMIN_ID:
        return text
    contact = get_setting("contact_user", DEFAULT_CONTACT)
    footer = f"\n\n━━━━━━━━━━━━━━\n📩 <b>Kisi bhi help ya query ke liye {html.escape(contact)} ko message karein</b>"
    if footer.strip() not in text:
        return text + footer
    return text

def patched_send_message(chat_id, text, *args, **kwargs):
    if kwargs.get("parse_mode") == "HTML" and chat_id != ADMIN_ID:
        text = _append_footer(text, chat_id)
    return _orig_send_message(chat_id, text, *args, **kwargs)

def patched_send_photo(chat_id, photo, *args, **kwargs):
    if kwargs.get("parse_mode") == "HTML" and kwargs.get("caption") and chat_id != ADMIN_ID:
        kwargs["caption"] = _append_footer(kwargs["caption"], chat_id)
    return _orig_send_photo(chat_id, photo, *args, **kwargs)

bot.send_message = patched_send_message
bot.send_photo = patched_send_photo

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
        last_spin BIGINT DEFAULT 0,
        sl_done INTEGER DEFAULT 0,
        double_done INTEGER DEFAULT 0,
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
    for col, ctype in [("last_spin", "BIGINT DEFAULT 0"), ("double_done", "INTEGER DEFAULT 0")]:
        try:
            db_query(f"ALTER TABLE users ADD COLUMN {col} {ctype}")
        except Exception:
            pass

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
    db_query("""
    CREATE TABLE IF NOT EXISTS account_stock (
        id SERIAL PRIMARY KEY,
        category TEXT,
        price REAL,
        credentials TEXT,
        sold INTEGER DEFAULT 0
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS buy_requests (
        id SERIAL PRIMARY KEY,
        user_id BIGINT,
        stock_id INTEGER,
        category TEXT,
        price REAL,
        status TEXT DEFAULT 'pending'
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS double_requests (
        id SERIAL PRIMARY KEY,
        user_id BIGINT,
        give_amt REAL,
        get_amt REAL,
        status TEXT DEFAULT 'pending'
    )
    """)
    db_query("""
    CREATE TABLE IF NOT EXISTS milestone_claims (
        user_id BIGINT,
        refs_target INTEGER,
        PRIMARY KEY (user_id, refs_target)
    )
    """)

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

def get_escrow_link():
    return get_setting("escrow_link", ESCROW_GROUP["link"])

def get_whatsapp_link():
    return get_setting("whatsapp_link", DEFAULT_WHATSAPP_LINK)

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

def get_double_config():
    try:
        give_amt = float(get_setting("double_give", "1"))
        get_amt = float(get_setting("double_get", "2"))
    except ValueError:
        give_amt, get_amt = 1.0, 2.0
    return give_amt, get_amt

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
    return "Realearner8 Bot is Live!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# --- STRICT MEMBERSHIP CHECK (@Realearner8 + @Realearnerescrow) ---
def is_joined_all(user_id):
    # 1. Verify Main Channel (@Realearner8)
    try:
        st_ch = bot.get_chat_member(MAIN_CHANNEL["username"], user_id).status
        if st_ch not in ['member', 'administrator', 'creator']:
            return False
    except Exception:
        return False

    # 2. Verify Escrow Group (@Realearnerescrow) - Default ON
    if get_setting("check_escrow", "1") == "1":
        try:
            st_esc = bot.get_chat_member(ESCROW_GROUP["username"], user_id).status
            if st_esc not in ['member', 'administrator', 'creator']:
                return False
        except Exception:
            return False

    # 3. Verify Main Group (@Realearner80) - Optional toggle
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
    g_amt, r_amt = get_double_config()
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("💰 Balance", "🔗 Refer & Earn")
    markup.row("📅 Daily Bonus", "🎡 Lucky Spin")
    markup.row(f"🔗 Shortlink Task (₹{sl_rew})", f"💸 Give ₹{fmt_rs(g_amt)} Get ₹{fmt_rs(r_amt)}")
    markup.row("🎁 App Tasks", "🗺️ Map Reviews")
    markup.row("💼 Buy / Sell Accounts", "⚡ VIP Pass (Instant)")
    markup.row("🎟️ Promo Code", "🏆 Leaderboard")
    markup.row("🎯 Refer Milestones", "📊 My Profile")
    markup.row("🌐 Official Groups & Escrow", "💸 Withdraw")
    markup.row("🆘 Support / Help")
    return markup

# --- ADMIN PANEL & COMMANDS ---
@bot.message_handler(commands=['admin'])
def admin_help(message):
    if message.from_user.id != ADMIN_ID:
        return
    sl_status = f"ON ✅ (₹{fmt_rs(get_sl_reward())})" if get_setting("sl_active", "0") == "1" else "OFF ❌"
    esc_status = "ON ✅" if get_setting("check_escrow", "1") == "1" else "OFF ❌"
    grp_status = "ON ✅" if get_setting("check_group", "0") == "1" else "OFF ❌"
    dbl_status = "ON ✅" if get_setting("double_active", "1") == "1" else "OFF ❌"
    spin_status = "ON ✅" if get_setting("spin_active", "1") == "1" else "OFF ❌"
    contact_u = get_setting("contact_user", DEFAULT_CONTACT)
    upi_id = get_setting("admin_upi", DEFAULT_UPI)

    bot.send_message(
        ADMIN_ID,
        f"👑 <b>ADMIN CONTROL PANEL (☁️ CLOUD DB)</b>\n\n"
        f"🔒 <b>Join Verification:</b>\n"
        f"• Escrow (@Realearnerescrow): <b>{esc_status}</b> → <code>/checkescrow on</code> | <code>off</code>\n"
        f"• Main Group (@Realearner80): <b>{grp_status}</b> → <code>/checkgroup on</code> | <code>off</code>\n\n"
        f"👤 <b>User & Links Tools:</b>\n"
        f"• Check User: <code>/userinfo USER_ID</code>\n"
        f"• Add/Cut Bal: <code>/addbal USER_ID 50</code> (or <code>-50</code>)\n"
        f"• Footer Contact ({contact_u}): <code>/setcontact @realearner2</code>\n"
        f"• WhatsApp/Escrow URL: <code>/setwhatsapp LINK</code> | <code>/setescrow LINK</code>\n\n"
        f"💼 <b>1. Sell Rates (User Sells to You):</b>\n"
        f"• <code>/setrate gmail 10</code> | <code>/setrate cloud 150</code>\n"
        f"• <code>/setrate whatsapp 40</code> | <code>/setrate telegram 30</code>\n"
        f"• Off: <code>/offrate gmail</code> (or cloud/whatsapp/telegram)\n\n"
        f"🛒 <b>2. Buy Stock (User Buys from You):</b>\n"
        f"• Add: <code>/addstock Category | Price | Details</code>\n"
        f"• List/Del: <code>/liststock</code> | <code>/delstock ID</code>\n\n"
        f"💸 <b>3. Give ₹1 Get ₹2 ({dbl_status}):</b> <code>/setdouble 1 2</code> | <code>/offdouble</code>\n\n"
        f"🎁 <b>4. Apps & Reviews:</b>\n"
        f"• App: <code>/addapp Name | Link | Code | 5 | Inst</code> | <code>/listapps</code> | <code>/delapp ID</code>\n"
        f"• Review: <code>/addreview Title | Link | 5 | Comment</code> | <code>/listreviews</code> | <code>/delreview ID</code>\n\n"
        f"⚡ <b>5. VIP, Shortlink, Spin & More:</b>\n"
        f"• VIP: Reply QR with <code>/setvipqr</code> | <code>/setvipprice 1</code> | <code>/setupi {upi_id}</code>\n"
        f"• Shortlink ({sl_status}): <code>/setlink LINK CODE</code> | <code>/setlinkreward 0.50</code> | <code>/offlink</code>\n"
        f"• Spin ({spin_status}): <code>/setspin on</code> | <code>off</code>\n"
        f"• Lifafa: <code>/addcode REAL7 2 7</code> | <code>/insights</code> | <code>/paytop10</code> | <code>/broadcast MSG</code>",
        parse_mode="HTML"
    )

@bot.message_handler(commands=['checkescrow'])
def toggle_escrow_check(message):
    if message.from_user.id != ADMIN_ID:
        return
    arg = message.text.replace("/checkescrow", "", 1).strip().lower()
    if arg in ["on", "off"]:
        set_setting("check_escrow", "1" if arg == "on" else "0")
        bot.send_message(ADMIN_ID, f"✅ Escrow Group (@Realearnerescrow) verification <b>{arg.upper()}</b>.", parse_mode="HTML")

@bot.message_handler(commands=['checkgroup'])
def toggle_group_check(message):
    if message.from_user.id != ADMIN_ID:
        return
    arg = message.text.replace("/checkgroup", "", 1).strip().lower()
    if arg in ["on", "off"]:
        set_setting("check_group", "1" if arg == "on" else "0")
        bot.send_message(ADMIN_ID, f"✅ Main Group (@Realearner80) verification <b>{arg.upper()}</b>.", parse_mode="HTML")

@bot.message_handler(commands=['setwhatsapp'])
def set_whatsapp_link_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    link = message.text.replace("/setwhatsapp", "", 1).strip()
    if link.startswith("http"):
        set_setting("whatsapp_link", link)
        bot.send_message(ADMIN_ID, f"✅ WhatsApp Group link updated!\n{link}", disable_web_page_preview=True)

@bot.message_handler(commands=['setescrow'])
def set_escrow_link_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    link = message.text.replace("/setescrow", "", 1).strip()
    if link.startswith("http"):
        set_setting("escrow_link", link)
        bot.send_message(ADMIN_ID, f"✅ Escrow Group link updated!\n{link}", disable_web_page_preview=True)

@bot.message_handler(commands=['setcontact'])
def set_footer_contact(message):
    if message.from_user.id != ADMIN_ID:
        return
    val = message.text.replace("/setcontact", "", 1).strip()
    if val:
        set_setting("contact_user", val)
        bot.send_message(ADMIN_ID, f"✅ Footer contact updated to: <b>{html.escape(val)}</b>", parse_mode="HTML")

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

@bot.message_handler(commands=['addbal'])
def add_user_balance_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 3 or not parts[1].isdigit():
        bot.send_message(ADMIN_ID, "❌ Format: <code>/addbal USER_ID AMOUNT</code>", parse_mode="HTML")
        return
    target_uid = int(parts[1])
    try:
        amt = float(parts[2])
    except ValueError:
        return
    ensure_user(target_uid)
    db_query("UPDATE users SET balance = GREATEST(0, balance + %s) WHERE user_id = %s", (amt, target_uid))
    new_bal = get_balance(target_uid)
    bot.send_message(ADMIN_ID, f"✅ Updated <code>{target_uid}</code> by <b>₹{fmt_rs(amt)}</b>\n💳 New Balance: <b>₹{fmt_rs(new_bal)}</b>", parse_mode="HTML")
    if amt > 0:
        try:
            bot.send_message(target_uid, f"🎉 <b>Balance Added!</b>\nAdmin ne aapke wallet mein <b>₹{fmt_rs(amt)}</b> add kar diye hain!\n💳 <b>New Balance:</b> ₹{fmt_rs(new_bal)}", parse_mode="HTML")
        except Exception:
            pass

# --- BUY / SELL RATES & STOCK ADMIN COMMANDS ---
@bot.message_handler(commands=['setrate'])
def set_sell_rate_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 3:
        bot.send_message(ADMIN_ID, "❌ Use: <code>/setrate gmail 10</code> (Categories: gmail, cloud, whatsapp, telegram)", parse_mode="HTML")
        return
    cat = parts[1].lower().strip()
    if cat not in ["gmail", "cloud", "whatsapp", "telegram"]:
        bot.send_message(ADMIN_ID, "❌ Valid categories: <code>gmail</code>, <code>cloud</code>, <code>whatsapp</code>, <code>telegram</code>", parse_mode="HTML")
        return
    try:
        rate = float(parts[2])
    except ValueError:
        return
    set_setting(f"sell_{cat}_active", "1")
    set_setting(f"sell_{cat}_rate", fmt_rs(rate))
    bot.send_message(ADMIN_ID, f"✅ <b>{cat.upper()} Buying ON!</b> Rate: <b>₹{fmt_rs(rate)}</b>", parse_mode="HTML")

@bot.message_handler(commands=['offrate'])
def off_sell_rate_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2:
        cat = parts[1].lower().strip()
        set_setting(f"sell_{cat}_active", "0")
        bot.send_message(ADMIN_ID, f"🛑 <b>{cat.upper()} Buying OFF.</b>", parse_mode="HTML")

@bot.message_handler(commands=['addstock'])
def add_account_stock(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addstock", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 3:
        bot.send_message(ADMIN_ID, "❌ Format:\n<code>/addstock Category | Price | Email/Number & Pass</code>", parse_mode="HTML")
        return
    cat, pr_str, creds = parts[0], parts[1], parts[2]
    try:
        pr = float(pr_str)
    except ValueError:
        return
    row = db_query(
        "INSERT INTO account_stock (category, price, credentials, sold) VALUES (%s, %s, %s, 0) RETURNING id",
        (cat, pr, creds),
        fetch="one"
    )
    bot.send_message(ADMIN_ID, f"✅ <b>Stock Added!</b> ID: <b>#{row[0]}</b>\n📦 {html.escape(cat)} — <b>₹{fmt_rs(pr)}</b>", parse_mode="HTML")

@bot.message_handler(commands=['liststock'])
def list_account_stock(message):
    if message.from_user.id != ADMIN_ID:
        return
    rows = db_query("SELECT id, category, price FROM account_stock WHERE sold = 0 ORDER BY id", fetch="all") or []
    if not rows:
        bot.send_message(ADMIN_ID, "Abhi koi unsold stock nahi hai.")
        return
    lines = ["🛒 <b>AVAILABLE ACCOUNT STOCK:</b>\n"]
    for sid, cat, pr in rows:
        lines.append(f"• ID <b>#{sid}</b>: {html.escape(cat)} — ₹{fmt_rs(pr)}")
    lines.append("\nDelete: <code>/delstock ID</code>")
    bot.send_message(ADMIN_ID, "\n".join(lines), parse_mode="HTML")

@bot.message_handler(commands=['delstock'])
def delete_account_stock(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2 and parts[1].isdigit():
        db_query("DELETE FROM account_stock WHERE id = %s", (int(parts[1]),))
        bot.send_message(ADMIN_ID, f"🗑️ Stock #{parts[1]} deleted.")

# --- GIVE ₹1 GET ₹2 ADMIN COMMANDS ---
@bot.message_handler(commands=['setdouble'])
def set_double_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 3:
        bot.send_message(ADMIN_ID, "❌ Format: <code>/setdouble 1 2</code>", parse_mode="HTML")
        return
    try:
        g, r = float(parts[1]), float(parts[2])
    except ValueError:
        return
    set_setting("double_active", "1")
    set_setting("double_give", fmt_rs(g))
    set_setting("double_get", fmt_rs(r))
    db_query("UPDATE users SET double_done = 0")
    bot.send_message(ADMIN_ID, f"✅ <b>Give ₹{fmt_rs(g)} Get ₹{fmt_rs(r)} Offer ON!</b>", parse_mode="HTML", reply_markup=main_menu())

@bot.message_handler(commands=['offdouble'])
def off_double_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("double_active", "0")
    bot.send_message(ADMIN_ID, "🛑 Double Money Offer OFF.")

@bot.message_handler(commands=['setspin'])
def toggle_spin(message):
    if message.from_user.id != ADMIN_ID:
        return
    arg = message.text.replace("/setspin", "", 1).strip().lower()
    if arg in ["on", "off"]:
        set_setting("spin_active", "1" if arg == "on" else "0")
        bot.send_message(ADMIN_ID, f"✅ Lucky Spin <b>{arg.upper()}</b>.", parse_mode="HTML")

@bot.message_handler(commands=['setvipqr'])
def set_vip_qr_photo(message):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.reply_to_message or not message.reply_to_message.photo:
        bot.send_message(ADMIN_ID, "❌ QR Code photo bhej kar us par <b>Reply</b> karke <code>/setvipqr</code> likhein!", parse_mode="HTML")
        return
    set_setting("vip_qr_file_id", message.reply_to_message.photo[-1].file_id)
    bot.send_message(ADMIN_ID, "✅ <b>VIP Pass QR Screenshot Set!</b>", parse_mode="HTML")

# --- MANAGE APPS & REVIEWS ---
@bot.message_handler(commands=['addapp'])
def add_app_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addapp", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 5 or not parts[1].startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Format: <code>/addapp App Name | Link | Code | 5 | Instructions</code>", parse_mode="HTML")
        return
    try:
        rew = float(parts[3])
    except ValueError:
        return
    row = db_query(
        "INSERT INTO app_offers (name, link, ref_code, reward, instructions, active) VALUES (%s, %s, %s, %s, %s, 1) RETURNING id",
        (parts[0], parts[1], parts[2], rew, parts[4]),
        fetch="one"
    )
    bot.send_message(ADMIN_ID, f"✅ App Task Added! ID: #{row[0]}", parse_mode="HTML")

@bot.message_handler(commands=['listapps'])
def list_app_offers(message):
    if message.from_user.id != ADMIN_ID:
        return
    rows = db_query("SELECT id, name, ref_code, reward FROM app_offers WHERE active = 1 ORDER BY id", fetch="all") or []
    txt = ["📱 <b>ACTIVE APP TASKS:</b>\n"] + [f"• #{aid}: {html.escape(n)} (₹{fmt_rs(r)} | <code>{html.escape(c)}</code>)" for aid, n, c, r in rows]
    bot.send_message(ADMIN_ID, "\n".join(txt) if rows else "No active apps.", parse_mode="HTML")

@bot.message_handler(commands=['delapp'])
def delete_app_offer(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2 and parts[1].isdigit():
        db_query("UPDATE app_offers SET active = 0 WHERE id = %s", (int(parts[1]),))
        bot.send_message(ADMIN_ID, f"🗑️ App #{parts[1]} removed.")

@bot.message_handler(commands=['addreview'])
def add_review_order(message):
    if message.from_user.id != ADMIN_ID:
        return
    raw = message.text.replace("/addreview", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 4 or not parts[1].startswith("http"):
        bot.send_message(ADMIN_ID, "❌ Format: <code>/addreview Title | Link | 5 | Comment text</code>", parse_mode="HTML")
        return
    try:
        rew = float(parts[2])
    except ValueError:
        return
    row = db_query(
        "INSERT INTO review_orders (title, link, reward, comment_text, active) VALUES (%s, %s, %s, %s, 1) RETURNING id",
        (parts[0], parts[1], rew, parts[3]),
        fetch="one"
    )
    bot.send_message(ADMIN_ID, f"✅ Map Review Added! Order #{row[0]}", parse_mode="HTML")

@bot.message_handler(commands=['listreviews'])
def list_review_orders(message):
    if message.from_user.id != ADMIN_ID:
        return
    rows = db_query("SELECT id, title, reward FROM review_orders WHERE active = 1 ORDER BY id", fetch="all") or []
    txt = ["🗺️ <b>ACTIVE REVIEWS:</b>\n"] + [f"• #{oid}: {html.escape(t)} (₹{fmt_rs(r)})" for oid, t, r in rows]
    bot.send_message(ADMIN_ID, "\n".join(txt) if rows else "No active reviews.", parse_mode="HTML")

@bot.message_handler(commands=['delreview'])
def delete_review_order(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2 and parts[1].isdigit():
        db_query("UPDATE review_orders SET active = 0 WHERE id = %s", (int(parts[1]),))
        bot.send_message(ADMIN_ID, f"🗑️ Review #{parts[1]} removed.")

@bot.message_handler(commands=['setlink'])
def set_shortlink_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) == 3 and parts[1].startswith("http"):
        set_setting("sl_active", "1")
        set_setting("sl_link", parts[1].strip())
        set_setting("sl_code", parts[2].strip().upper())
        db_query("UPDATE users SET sl_done = 0")
        bot.send_message(ADMIN_ID, f"✅ <b>New Shortlink ON!</b> Code: <code>{parts[2].strip().upper()}</code>", parse_mode="HTML")

@bot.message_handler(commands=['setlinkreward'])
def set_shortlink_reward(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2:
        try:
            set_setting("sl_reward", fmt_rs(float(parts[1])))
            bot.send_message(ADMIN_ID, "✅ Shortlink Reward Updated!", reply_markup=main_menu())
        except ValueError:
            pass

@bot.message_handler(commands=['offlink'])
def off_shortlink_task(message):
    if message.from_user.id != ADMIN_ID:
        return
    set_setting("sl_active", "0")
    bot.send_message(ADMIN_ID, "🛑 Shortlink OFF.")

@bot.message_handler(commands=['setvipprice'])
def set_vip_price_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) == 2:
        try:
            set_setting("vip_price", fmt_rs(float(parts[1])))
            bot.send_message(ADMIN_ID, "✅ VIP Price Updated!")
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
        f"📈 <b>BOT INSIGHTS</b>\n\n👥 Total: <b>{total_users}</b> | ⚡ VIP: <b>{vip_users}</b>\n🗓️ Monthly: <b>{monthly_users}</b> | 🆕 Today: <b>{today_joined}</b>\n💰 Wallet Total: <b>₹{fmt_rs(sums[0] or 0)}</b> | 💸 Paid: <b>₹{fmt_rs(sums[1] or 0)}</b>",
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
        db_query("DELETE FROM promo_codes WHERE code = %s", (parts[1].upper().strip(),))
        bot.send_message(ADMIN_ID, "🗑️ Code deleted.")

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

# --- /START COMMAND (ALL CHANNELS & GROUPS + STRICT VERIFY) ---
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    fname = message.from_user.first_name or "User"
    args = message.text.split()
    ref_id = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    ensure_user(user_id, fname, ref_id)

    if not is_joined_all(user_id):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📢 Join Main Channel (@Realearner8)", url=MAIN_CHANNEL["link"]))
        markup.add(InlineKeyboardButton("🛡️ Join Escrow Group (@Realearnerescrow)", url=get_escrow_link()))
        markup.add(InlineKeyboardButton("👥 Join Main Group (@Realearner80)", url=MAIN_GROUP["link"]))
        markup.add(InlineKeyboardButton("💬 Join WhatsApp Group", url=get_whatsapp_link()))
        markup.add(InlineKeyboardButton("✅ Joined All / Verify", callback_data="check_join"))
        bot.send_message(
            user_id,
            f"👋 <b>Welcome {html.escape(fname)}!</b>\n\n"
            f"Bot use karne aur paise kamane ke liye pehle hamare <b>Channel aur Escrow Group</b> ko join karna zaroori hai:\n\n"
            f"1️⃣ <b>Channel:</b> {MAIN_CHANNEL['link']}\n"
            f"2️⃣ <b>Escrow Group:</b> {get_escrow_link()}\n"
            f"3️⃣ <b>Main Group:</b> {MAIN_GROUP['link']}\n"
            f"4️⃣ <b>WhatsApp Group:</b> {get_whatsapp_link()}\n\n"
            f"👇 Join karne ke baad niche <b>✅ Joined All / Verify</b> dabayein:",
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
    ensure_user(user_id, call.from_user.first_name or "User")
    if is_joined_all(user_id):
        bot.delete_message(user_id, call.message.message_id)
        verify_and_reward(user_id)
        bot.send_message(user_id, "✅ Verification Successful! Ab aap earning shuru kar sakte hain.", reply_markup=main_menu())
    else:
        bot.answer_callback_query(call.id, "❌ Pehle @Realearner8 Channel aur @Realearnerescrow Group dono join karein!", show_alert=True)

# --- OFFICIAL GROUPS & ESCROW COMMUNITY HUB ---
@bot.message_handler(func=lambda m: m.text == "🌐 Official Groups & Escrow")
def official_groups_hub(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)

    escrow_url = get_escrow_link()
    wa_url = get_whatsapp_link()

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📢 Official Telegram Channel (@Realearner8)", url=MAIN_CHANNEL["link"]))
    markup.add(InlineKeyboardButton("🛡️ Trusted Escrow Group (@Realearnerescrow)", url=escrow_url))
    markup.add(InlineKeyboardButton("👥 Official Telegram Group (@Realearner80)", url=MAIN_GROUP["link"]))
    markup.add(InlineKeyboardButton("💬 Join WhatsApp Earning Group", url=wa_url))

    bot.send_message(
        user_id,
        "🌐 <b>OFFICIAL COMMUNITIES & ESCROW GROUP</b>\n\n"
        "• 📢 <b>Channel:</b> Daily earning updates, promo codes aur payment proofs.\n"
        "• 🛡️ <b>Escrow Group (@Realearnerescrow):</b> Safe & 100% trusted buyer-seller deals ke liye.\n"
        "• 💬 <b>WhatsApp Group:</b> Fast task updates aur direct chat ke liye.\n\n"
        "👇 Niche buttons par tap karke sabhi groups join karein:",
        reply_markup=markup,
        parse_mode="HTML",
        disable_web_page_preview=True
    )

# --- 1. BUY / SELL ACCOUNTS (GMAIL, CLOUD, WHATSAPP, TELEGRAM) ---
@bot.message_handler(func=lambda m: m.text == "💼 Buy / Sell Accounts")
def buy_sell_hub(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("💰 Sell Accounts (Paise Kamayein)", callback_data="hub_sell"))
    markup.add(InlineKeyboardButton("🛒 Buy Accounts (Accounts Khareedein)", callback_data="hub_buy"))
    markup.add(InlineKeyboardButton("🛡️ Safe Deal via Escrow Group", url=get_escrow_link()))
    markup.add(InlineKeyboardButton("💬 Join WhatsApp Group", url=get_whatsapp_link()))

    bot.send_message(
        user_id,
        "💼 <b>ACCOUNT BUY & SELL MARKETPLACE</b>\n\n"
        "• <b>Sell Accounts:</b> Apne fresh Gmail, Google Cloud, WhatsApp ya Telegram accounts bech kar turant wallet mein paise paayein.\n"
        "• <b>Buy Accounts:</b> Ready Gmail, Cloud, WhatsApp ya Telegram accounts khareedein.\n"
        "• <b>Escrow Deal:</b> P2P safe deal ke liye hamara <b>@Realearnerescrow</b> group join karein.\n\n"
        "👇 Niche se option chunein:",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data == "hub_sell")
def open_sell_menu(call):
    user_id = call.from_user.id
    cats = [
        ("gmail", "📧 Gmail Account", "10"),
        ("cloud", "☁️ Google Cloud", "150"),
        ("whatsapp", "💬 WhatsApp Account", "40"),
        ("telegram", "✈️ Telegram Account", "30")
    ]
    markup = InlineKeyboardMarkup()
    for key, label, def_r in cats:
        act = get_setting(f"sell_{key}_active", "1") == "1"
        rate = get_setting(f"sell_{key}_rate", def_r)
        btn_txt = f"{label} — ₹{rate}" if act else f"{label} (OFF ❌)"
        markup.add(InlineKeyboardButton(btn_txt, callback_data=f"sellcat_{key}"))

    bot.edit_message_text(
        "💰 <b>SELL ACCOUNTS TO ADMIN</b>\n\nKaunsa account bechna chahte hain? Category chunein:",
        user_id,
        call.message.message_id,
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("sellcat_"))
def select_sell_category(call):
    user_id = call.from_user.id
    cat = call.data.split("_")[1]
    if get_setting(f"sell_{cat}_active", "1") != "1":
        bot.answer_callback_query(call.id, "❌ Abhi is account ki buying band hai!", show_alert=True)
        return

    defaults = {"gmail": ("Gmail Account", "10"), "cloud": ("Google Cloud Account", "150"), "whatsapp": ("WhatsApp Account", "40"), "telegram": ("Telegram Account", "30")}
    acc_name, def_r = defaults.get(cat, ("Account", "10"))
    rate = float(get_setting(f"sell_{cat}_rate", def_r))

    guides = {
        "gmail": "Fresh Gmail ID aur Password bhejein (2FA OFF honi chahiye).",
        "cloud": "Billing active Google Cloud account ka Email aur Password bhejein.",
        "whatsapp": "Apna WhatsApp Mobile Number (Country code ke saath, jaise +91...) bhejein—Admin OTP maang kar verify karenge.",
        "telegram": "Apna Telegram Mobile Number (+91...) bhejein—Admin login OTP ke liye contact karenge."
    }

    bot.delete_message(user_id, call.message.message_id)
    msg = bot.send_message(
        user_id,
        f"✍️ <b>Sell {acc_name} (Rate: ₹{fmt_rs(rate)})</b>\n\n📌 {guides.get(cat, '')}\nNiche details likh kar bhejein:",
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_sell_submission, acc_name, rate)

def process_sell_submission(message, acc_type, rate):
    user_id = message.from_user.id
    details = (message.text or "").strip()
    if len(details) < 6 or details.startswith("/"):
        bot.send_message(user_id, "❌ Submission Cancel!", reply_markup=main_menu())
        return
    row = db_query(
        "INSERT INTO sell_submissions (user_id, acc_type, rate, details, status) VALUES (%s, %s, %s, %s, 'pending') RETURNING id",
        (user_id, acc_type, rate, details),
        fetch="one"
    )
    sub_id = row[0]
    bot.send_message(user_id, f"✅ <b>{acc_type} (#{sub_id}) Submitted!</b>\nVerify hote hi ₹{fmt_rs(rate)} wallet mein add ho jayenge.", parse_mode="HTML", reply_markup=main_menu())

    username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rate)})", callback_data=f"s_approve_{sub_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"s_reject_{sub_id}")
    )
    bot.send_message(
        ADMIN_ID,
        f"💼 <b>NEW SELL #{sub_id} ({acc_type} — ₹{fmt_rs(rate)})</b>\n"
        f"👤 {html.escape(message.from_user.first_name)} ({username}) | <code>{user_id}</code>\n"
        f"<pre>{html.escape(details)}</pre>\n"
        f"<i>OTP maangne ke liye:</i> <code>/msg {user_id} Apna OTP bhejein: </code>",
        reply_markup=markup,
        parse_mode="HTML"
    )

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
            bot.send_message(target_user, f"🎉 <b>{acc_type} (#{sub_id}) Approved!</b> +₹{fmt_rs(rate)} added to wallet!", parse_mode="HTML")
        except Exception:
            pass
    else:
        db_query("UPDATE sell_submissions SET status = 'rejected' WHERE id = %s", (sub_id,))
        bot.edit_message_text(call.message.html_text + "\n❌ REJECTED", ADMIN_ID, call.message.message_id, parse_mode="HTML")
        try:
            bot.send_message(target_user, f"❌ <b>{acc_type} (#{sub_id}) Rejected!</b>", parse_mode="HTML")
        except Exception:
            pass

# --- BUY ACCOUNTS (FROM STOCK) ---
@bot.callback_query_handler(func=lambda call: call.data == "hub_buy")
def open_buy_menu(call):
    user_id = call.from_user.id
    rows = db_query("SELECT id, category, price FROM account_stock WHERE sold = 0 ORDER BY id", fetch="all") or []
    if not rows:
        bot.answer_callback_query(call.id, "⏳ Abhi stock empty hai! Escrow group (@Realearnerescrow) check karein.", show_alert=True)
        return

    markup = InlineKeyboardMarkup()
    for sid, cat, pr in rows:
        markup.add(InlineKeyboardButton(f"🛒 {cat} — ₹{fmt_rs(pr)}", callback_data=f"buystock_{sid}"))

    bot.edit_message_text(
        "🛒 <b>BUY READY ACCOUNTS</b>\n\nNiche available stock mein se account chunein:",
        user_id,
        call.message.message_id,
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("buystock_"))
def select_buy_stock(call):
    user_id = call.from_user.id
    sid = int(call.data.split("_")[1])
    row = db_query("SELECT category, price, sold FROM account_stock WHERE id = %s", (sid,), fetch="one")
    if not row or row[2] == 1:
        bot.answer_callback_query(call.id, "❌ Yeh account bik chuka hai!", show_alert=True)
        return

    cat, pr, _ = row
    bal = get_balance(user_id)
    markup = InlineKeyboardMarkup()
    if bal >= pr:
        markup.add(InlineKeyboardButton("💳 Pay via Wallet (Instant Delivery)", callback_data=f"buywallet_{sid}"))
    markup.add(InlineKeyboardButton(f"📲 Pay ₹{fmt_rs(pr)} via UPI", callback_data=f"buyupi_{sid}"))

    bot.send_message(
        user_id,
        f"🛒 <b>Order Summary: {html.escape(cat)}</b>\n\n"
        f"💵 <b>Price:</b> ₹{fmt_rs(pr)}\n"
        f"💰 <b>Your Wallet Balance:</b> ₹{fmt_rs(bal)}\n\n"
        f"Payment method chunein:",
        reply_markup=markup,
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("buywallet_"))
def buy_via_wallet(call):
    user_id = call.from_user.id
    sid = int(call.data.split("_")[1])
    row = db_query("SELECT category, price, credentials, sold FROM account_stock WHERE id = %s", (sid,), fetch="one")
    if not row or row[3] == 1:
        bot.answer_callback_query(call.id, "❌ Yeh account abhi bik gaya!", show_alert=True)
        return

    cat, pr, creds, _ = row
    bal = get_balance(user_id)
    if bal < pr:
        bot.answer_callback_query(call.id, "❌ Wallet balance kam hai!", show_alert=True)
        return

    db_query("UPDATE users SET balance = balance - %s WHERE user_id = %s", (pr, user_id))
    db_query("UPDATE account_stock SET sold = 1 WHERE id = %s", (sid,))
    bot.delete_message(user_id, call.message.message_id)
    bot.send_message(
        user_id,
        f"🎉 <b>Purchase Successful! ({html.escape(cat)})</b>\n\n"
        f"🔑 <b>Account Details:</b>\n<pre>{html.escape(creds)}</pre>\n\n"
        f"<i>Kripya turant login karke password/security change kar lein.</i>",
        parse_mode="HTML"
    )
    bot.send_message(ADMIN_ID, f"🛒 <b>STOCK SOLD (WALLET):</b> #{sid} ({html.escape(cat)} — ₹{fmt_rs(pr)}) to <code>{user_id}</code>", parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("buyupi_"))
def buy_via_upi(call):
    user_id = call.from_user.id
    sid = int(call.data.split("_")[1])
    row = db_query("SELECT category, price, sold FROM account_stock WHERE id = %s", (sid,), fetch="one")
    if not row or row[2] == 1:
        bot.answer_callback_query(call.id, "❌ Yeh account bik chuka hai!", show_alert=True)
        return
    cat, pr, _ = row
    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    msg = bot.send_message(
        user_id,
        f"📲 <b>Buy {html.escape(cat)} via UPI (₹{fmt_rs(pr)})</b>\n\n"
        f"Is UPI ID par <b>₹{fmt_rs(pr)}</b> pay karein:\n👉 <code>{upi_id}</code>\n\n"
        f"Payment karne ke baad <b>Screenshot (Photo)</b> yahan bhejein:",
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, receive_buy_upi_ss, sid, cat, pr)

def receive_buy_upi_ss(message, sid, cat, pr):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    req = db_query(
        "INSERT INTO buy_requests (user_id, stock_id, category, price, status) VALUES (%s, %s, %s, %s, 'pending') RETURNING id",
        (user_id, sid, cat, pr),
        fetch="one"
    )
    rid = req[0]
    bot.send_message(user_id, "✅ Payment Screenshot Submitted! Verify hote hi account details mil jayengi.", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ Approve & Deliver", callback_data=f"bdec_approve_{rid}"), InlineKeyboardButton("❌ Reject", callback_data=f"bdec_reject_{rid}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"🛒 <b>BUY ORDER #{rid} ({html.escape(cat)} — ₹{fmt_rs(pr)})</b>\n👤 <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("bdec_"))
def admin_buy_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, rid_str = call.data.split("_")
    rid = int(rid_str)
    req = db_query("SELECT user_id, stock_id, category, status FROM buy_requests WHERE id = %s", (rid,), fetch="one")
    if not req or req[3] != "pending":
        return
    target_user, sid, cat, _ = req
    if action == "approve":
        st_row = db_query("SELECT credentials FROM account_stock WHERE id = %s", (sid,), fetch="one")
        creds = st_row[0] if st_row else "Contact Admin"
        db_query("UPDATE buy_requests SET status = 'approved' WHERE id = %s", (rid,))
        db_query("UPDATE account_stock SET sold = 1 WHERE id = %s", (sid,))
        bot.edit_message_caption(call.message.caption + "\n✅ DELIVERED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 <b>Order Approved! ({html.escape(cat)})</b>\n\n🔑 <b>Account Details:</b>\n<pre>{html.escape(creds)}</pre>", parse_mode="HTML")
        except Exception:
            pass
    else:
        db_query("UPDATE buy_requests SET status = 'rejected' WHERE id = %s", (rid,))
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

# --- 2. GIVE ₹1 GET ₹2 (DOUBLE MONEY OFFER) ---
@bot.message_handler(func=lambda m: m.text and "Give ₹" in m.text and "Get ₹" in m.text)
def double_money_menu(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)

    if get_setting("double_active", "1") != "1":
        bot.send_message(user_id, "⏳ <b>Abhi Give ₹1 Get ₹2 offer band hai!</b>", parse_mode="HTML")
        return

    row = db_query("SELECT double_done FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if row and (row[0] or 0) == 1:
        bot.send_message(user_id, "✅ <b>Aap yeh Double Money offer pehle hi claim kar chuke hain!</b>", parse_mode="HTML")
        return

    g_amt, r_amt = get_double_config()
    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    qr_file_id = get_setting("vip_qr_file_id", "")

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📸 Submit Payment Screenshot", callback_data="sub_double_ss"))

    txt = (
        f"💸 <b>LIMITED OFFER: GIVE ₹{fmt_rs(g_amt)} GET ₹{fmt_rs(r_amt)}!</b>\n\n"
        f"1️⃣ Niche di gayi UPI ID (ya QR Code) par sirf <b>₹{fmt_rs(g_amt)}</b> pay karein:\n"
        f"👉 <code>{upi_id}</code>\n\n"
        f"2️⃣ Payment ka screenshot submit karein — verify hote hi aapke wallet mein <b>₹{fmt_rs(r_amt)}</b> (Double) add ho jayenge!"
    )
    if qr_file_id:
        bot.send_photo(user_id, qr_file_id, caption=txt, reply_markup=markup, parse_mode="HTML")
    else:
        bot.send_message(user_id, txt, reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "sub_double_ss")
def ask_double_ss(call):
    g_amt, _ = get_double_config()
    msg = bot.send_message(call.from_user.id, f"📸 Apne <b>₹{fmt_rs(g_amt)} Payment ka Screenshot</b> bhejein:", parse_mode="HTML")
    bot.register_next_step_handler(msg, receive_double_ss)

def receive_double_ss(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    g_amt, r_amt = get_double_config()
    req = db_query(
        "INSERT INTO double_requests (user_id, give_amt, get_amt, status) VALUES (%s, %s, %s, 'pending') RETURNING id",
        (user_id, g_amt, r_amt),
        fetch="one"
    )
    did = req[0]
    bot.send_message(user_id, f"✅ Screenshot Submitted! Verify hote hi ₹{fmt_rs(r_amt)} wallet mein add honge.", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(r_amt)})", callback_data=f"ddec_approve_{did}"), InlineKeyboardButton("❌ Reject", callback_data=f"ddec_reject_{did}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"💸 <b>GIVE ₹{fmt_rs(g_amt)} GET ₹{fmt_rs(r_amt)} (#{did})</b>\n👤 <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("ddec_"))
def admin_double_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, did_str = call.data.split("_")
    did = int(did_str)
    req = db_query("SELECT user_id, get_amt, status FROM double_requests WHERE id = %s", (did,), fetch="one")
    if not req or req[2] != "pending":
        return
    target_user, r_amt, _ = req
    if action == "approve":
        db_query("UPDATE double_requests SET status = 'approved' WHERE id = %s", (did,))
        db_query("UPDATE users SET balance = balance + %s, double_done = 1 WHERE user_id = %s", (r_amt, target_user))
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 <b>Double Offer Approved!</b> Aapke wallet mein <b>+₹{fmt_rs(r_amt)}</b> add ho gaye hain!", parse_mode="HTML")
        except Exception:
            pass
    else:
        db_query("UPDATE double_requests SET status = 'rejected' WHERE id = %s", (did,))
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

# --- 3. DAILY LUCKY SPIN WHEEL ---
@bot.message_handler(func=lambda m: m.text == "🎡 Lucky Spin")
def lucky_spin_handler(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    if get_setting("spin_active", "1") != "1":
        bot.send_message(user_id, "⏳ Abhi Lucky Spin band hai!")
        return

    now = int(time.time())
    row = db_query("SELECT last_spin FROM users WHERE user_id = %s", (user_id,), fetch="one")
    last_sp = (row[0] or 0) if row else 0
    if now - last_sp < 86400:
        rem = 86400 - (now - last_sp)
        bot.send_message(user_id, f"⏳ Aaj ka Spin complete ho chuka hai! Agla spin <b>{rem//3600}h {(rem%3600)//60}m</b> baad milega.", parse_mode="HTML")
        return

    prizes = [0.10, 0.20, 0.25, 0.50, 1.0, 2.0]
    weights = [35, 30, 20, 10, 4, 1]
    won = random.choices(prizes, weights=weights, k=1)[0]

    db_query("UPDATE users SET balance = balance + %s, earn_daily = earn_daily + %s, last_spin = %s WHERE user_id = %s", (won, won, now, user_id))
    bot.send_message(
        user_id,
        f"🎡 <b>LUCKY SPIN RESULT!</b>\n\n🎉 Badhai ho! Aapne jeeta hai: <b>+₹{fmt_rs(won)}</b>\n💳 <b>New Balance:</b> ₹{fmt_rs(get_balance(user_id))}",
        parse_mode="HTML"
    )

# --- 4. REFERRAL MILESTONES ---
@bot.message_handler(func=lambda m: m.text == "🎯 Refer Milestones")
def refer_milestones_menu(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)

    total, active, _ = get_referral_stats(user_id)
    milestones = [(5, 5.0), (15, 20.0), (30, 50.0)]
    markup = InlineKeyboardMarkup()
    lines = [f"🎯 <b>REFERRAL MILESTONES</b>\n\n👥 Aapke Active Referrals: <b>{active}</b>\n"]

    for target, bonus in milestones:
        claimed = db_query("SELECT 1 FROM milestone_claims WHERE user_id = %s AND refs_target = %s", (user_id, target), fetch="one")
        if claimed:
            lines.append(f"✅ <b>{target} Active Refs</b> → ₹{fmt_rs(bonus)} (Claimed)")
        elif active >= target:
            lines.append(f"🎁 <b>{target} Active Refs</b> → ₹{fmt_rs(bonus)} (Ready!)")
            markup.add(InlineKeyboardButton(f"🎁 Claim ₹{fmt_rs(bonus)} ({target} Refs)", callback_data=f"mclaim_{target}_{int(bonus)}"))
        else:
            lines.append(f"🔒 <b>{target} Active Refs</b> → ₹{fmt_rs(bonus)} ({target - active} more needed)")

    bot.send_message(user_id, "\n".join(lines), reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("mclaim_"))
def claim_milestone_cb(call):
    user_id = call.from_user.id
    _, t_str, b_str = call.data.split("_")
    target, bonus = int(t_str), float(b_str)
    _, active, _ = get_referral_stats(user_id)
    if active < target:
        bot.answer_callback_query(call.id, "❌ Abhi active referrals poore nahi hue hain!", show_alert=True)
        return
    claimed = db_query("SELECT 1 FROM milestone_claims WHERE user_id = %s AND refs_target = %s", (user_id, target), fetch="one")
    if claimed:
        bot.answer_callback_query(call.id, "⚠️ Pehle hi claim ho chuka hai!", show_alert=True)
        return
    db_query("INSERT INTO milestone_claims (user_id, refs_target) VALUES (%s, %s)", (user_id, target))
    db_query("UPDATE users SET balance = balance + %s, earn_refer = earn_refer + %s WHERE user_id = %s", (bonus, bonus, user_id))
    bot.answer_callback_query(call.id, f"🎉 +₹{fmt_rs(bonus)} Claimed!", show_alert=True)
    bot.delete_message(user_id, call.message.message_id)

# --- 5. MULTI-APP TASKS, MAP REVIEWS, SHORTLINK, VIP, SUPPORT, DAILY, LEADERBOARD, PROMO, PROFILE, WITHDRAW ---
@bot.message_handler(func=lambda m: m.text == "🎁 App Tasks")
def list_user_apps(message):
    user_id = message.from_user.id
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
    bot.send_message(user_id, "🎁 <b>AVAILABLE APP TASKS</b>\n\nApp chunein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("viewapp_"))
def view_single_app(call):
    user_id = call.from_user.id
    aid = int(call.data.split("_")[1])
    row = db_query("SELECT name, link, ref_code, reward, instructions, active FROM app_offers WHERE id = %s", (aid,), fetch="one")
    if not row or row[5] != 1:
        return
    name, link, code, rew, inst, _ = row
    st_row = db_query("SELECT status FROM user_app_claims WHERE user_id = %s AND app_id = %s", (user_id, aid), fetch="one")
    if st_row and st_row[0] in ["approved", "pending"]:
        bot.answer_callback_query(call.id, "✅ Already submitted!", show_alert=True)
        return
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"📲 Download {name}", url=link))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data=f"subapp_{aid}"))
    bot.send_message(user_id, f"🎉 <b>{html.escape(name)} — Earn ₹{fmt_rs(rew)}!</b>\n\n{html.escape(inst)}\n\n🔑 Code: <code>{html.escape(code)}</code>", reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith("subapp_"))
def ask_app_screenshot(call):
    aid = int(call.data.split("_")[1])
    msg = bot.send_message(call.from_user.id, "📸 App ka Screenshot bhejein:")
    bot.register_next_step_handler(msg, receive_app_screenshot, aid)

def receive_app_screenshot(message, aid):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    row = db_query("SELECT name, ref_code, reward FROM app_offers WHERE id = %s", (aid,), fetch="one")
    if not row:
        return
    name, code, rew = row
    db_query("INSERT INTO user_app_claims (user_id, app_id, status) VALUES (%s, %s, 'pending') ON CONFLICT (user_id, app_id) DO UPDATE SET status = 'pending'", (user_id, aid))
    bot.send_message(user_id, f"✅ {html.escape(name)} Submitted!", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rew)})", callback_data=f"appdec_approve_{user_id}_{aid}"), InlineKeyboardButton("❌ Reject", callback_data=f"appdec_reject_{user_id}_{aid}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"📱 <b>{html.escape(name)}</b> | <code>{user_id}</code> | Code: <code>{html.escape(code)}</code>", reply_markup=markup, parse_mode="HTML")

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
            bot.send_message(target_user, f"🎉 {html.escape(name)} Approved! +₹{fmt_rs(rew)} added!")
        except Exception:
            pass
    else:
        db_query("UPDATE user_app_claims SET status = 'none' WHERE user_id = %s AND app_id = %s", (target_user, aid))
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

@bot.message_handler(func=lambda m: m.text == "🗺️ Map Reviews")
def list_user_reviews(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    orders = db_query("SELECT id, title, reward FROM review_orders WHERE active = 1 ORDER BY id", fetch="all") or []
    if not orders:
        bot.send_message(user_id, "⏳ Abhi koi Map Review order available nahi hai!")
        return
    markup = InlineKeyboardMarkup()
    for oid, title, rew in orders:
        st_row = db_query("SELECT status FROM user_review_claims WHERE user_id = %s AND order_id = %s", (user_id, oid), fetch="one")
        st = st_row[0] if st_row else "none"
        badge = "✅ Done" if st == "approved" else ("⏳ Pending" if st == "pending" else f"₹{fmt_rs(rew)}")
        markup.add(InlineKeyboardButton(f"📍 {title[:30]} ({badge})", callback_data=f"viewrev_{oid}"))
    bot.send_message(user_id, "🗺️ <b>LIVE MAP REVIEW ORDERS</b>\n\nOrder chunein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("viewrev_"))
def view_single_review(call):
    user_id = call.from_user.id
    oid = int(call.data.split("_")[1])
    row = db_query("SELECT title, link, reward, comment_text, active FROM review_orders WHERE id = %s", (oid,), fetch="one")
    if not row or row[4] != 1:
        return
    title, link, rew, comment_txt, _ = row
    st_row = db_query("SELECT status FROM user_review_claims WHERE user_id = %s AND order_id = %s", (user_id, oid), fetch="one")
    if st_row and st_row[0] in ["approved", "pending"]:
        bot.answer_callback_query(call.id, "✅ Already submitted!", show_alert=True)
        return
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📍 Open Google Maps Link", url=link))
    markup.add(InlineKeyboardButton("📸 Submit Review Screenshot", callback_data=f"subrev_{oid}"))
    bot.send_message(user_id, f"🗺️ <b>Order #{oid}: {html.escape(title)} (₹{fmt_rs(rew)})</b>\n\n📋 <b>Comment (Tap to Copy):</b>\n<code>{html.escape(comment_txt)}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("subrev_"))
def ask_rev_screenshot(call):
    oid = int(call.data.split("_")[1])
    msg = bot.send_message(call.from_user.id, "📸 Review ka Screenshot bhejein:")
    bot.register_next_step_handler(msg, receive_rev_screenshot, oid)

def receive_rev_screenshot(message, oid):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    row = db_query("SELECT title, reward FROM review_orders WHERE id = %s", (oid,), fetch="one")
    if not row:
        return
    title, rew = row
    db_query("INSERT INTO user_review_claims (user_id, order_id, status) VALUES (%s, %s, 'pending') ON CONFLICT (user_id, order_id) DO UPDATE SET status = 'pending'", (user_id, oid))
    bot.send_message(user_id, "✅ Review Screenshot Submitted!", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(f"✅ Approve (+₹{fmt_rs(rew)})", callback_data=f"revdec_approve_{user_id}_{oid}"), InlineKeyboardButton("❌ Reject", callback_data=f"revdec_reject_{user_id}_{oid}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"🗺️ <b>REVIEW #{oid} ({html.escape(title[:30])})</b> | <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("revdec_"))
def admin_rev_decision(call):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, uid_str, oid_str = call.data.split("_")
    target_user, oid = int(uid_str), int(oid_str)
    row = db_query("SELECT reward FROM review_orders WHERE id = %s", (oid,), fetch="one")
    rew = row[0] if row else 5.0
    if action == "approve":
        db_query("UPDATE user_review_claims SET status = 'approved' WHERE user_id = %s AND order_id = %s", (target_user, oid))
        db_query("UPDATE users SET balance = balance + %s, earn_review = earn_review + %s WHERE user_id = %s", (rew, rew, target_user))
        bot.edit_message_caption(call.message.caption + "\n✅ APPROVED", ADMIN_ID, call.message.message_id)
        try:
            bot.send_message(target_user, f"🎉 Review Approved! +₹{fmt_rs(rew)} added!")
        except Exception:
            pass
    else:
        db_query("UPDATE user_review_claims SET status = 'none' WHERE user_id = %s AND order_id = %s", (target_user, oid))
        bot.edit_message_caption(call.message.caption + "\n❌ REJECTED", ADMIN_ID, call.message.message_id)

@bot.message_handler(func=lambda m: m.text and "Shortlink Task" in m.text)
def shortlink_task_handler(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    if get_setting("sl_active", "0") != "1" or not get_setting("sl_link", ""):
        bot.send_message(user_id, "⏳ Abhi Shortlink Task available nahi hai!")
        return
    row = db_query("SELECT sl_done FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if row and (row[0] or 0) == 1:
        bot.send_message(user_id, "✅ Aap yeh Shortlink Task pehle hi complete kar chuke hain!")
        return
    sl_link = get_setting("sl_link")
    sl_rew = fmt_rs(get_sl_reward())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🔗 Open Shortlink & Get Code", url=sl_link))
    markup.add(InlineKeyboardButton("🔑 Enter Secret Code", callback_data="enter_sl_code"))
    bot.send_message(user_id, f"🔗 <b>Shortlink Task — Earn ₹{sl_rew} (One-Time)!</b>\n\nLink open karke aakhiri page ka Secret Code yahan daalein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "enter_sl_code")
def ask_shortlink_code(call):
    msg = bot.send_message(call.from_user.id, "🔑 Secret Code likh kar bhejein:")
    bot.register_next_step_handler(msg, verify_shortlink_code)

def verify_shortlink_code(message):
    user_id = message.from_user.id
    entered = (message.text or "").strip().upper()
    if entered != get_setting("sl_code", "").strip().upper():
        bot.send_message(user_id, "❌ Galat Secret Code!", reply_markup=main_menu())
        return
    row = db_query("SELECT sl_done FROM users WHERE user_id = %s", (user_id,), fetch="one")
    if row and (row[0] or 0) == 1:
        bot.send_message(user_id, "⚠️ Already claimed!", reply_markup=main_menu())
        return
    rew = get_sl_reward()
    db_query("UPDATE users SET balance = balance + %s, earn_shortlink = earn_shortlink + %s, sl_done = 1 WHERE user_id = %s", (rew, rew, user_id))
    bot.send_message(user_id, f"🎉 Shortlink Verified! +₹{fmt_rs(rew)} added!", reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "⚡ VIP Pass (Instant)")
def vip_pass_menu(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    if is_user_vip(user_id):
        bot.send_message(user_id, "👑 <b>Aap Pehle Hi VIP Member Hain!</b>\n✅ Daily Bonus: ₹1.00 | ✅ Withdraw: 10 Mins Instant", parse_mode="HTML")
        return
    upi_id = get_setting("admin_upi", DEFAULT_UPI)
    vip_pr = fmt_rs(get_vip_price())
    qr_file_id = get_setting("vip_qr_file_id", "")
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📸 Submit Payment Screenshot", callback_data="buy_vip_ss"))
    txt = f"⚡ <b>VIP PASS UPGRADE — Sirf ₹{vip_pr}</b>\n\n1️⃣ Instant Withdraw (10 Mins)\n2️⃣ Double Daily Bonus (₹1/day)\n\n💳 UPI ID: <code>{upi_id}</code>"
    if qr_file_id:
        bot.send_photo(user_id, qr_file_id, caption=txt, reply_markup=markup, parse_mode="HTML")
    else:
        bot.send_message(user_id, txt, reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "buy_vip_ss")
def ask_vip_screenshot(call):
    msg = bot.send_message(call.from_user.id, "📸 VIP Payment ka Screenshot bhejein:")
    bot.register_next_step_handler(msg, receive_vip_screenshot)

def receive_vip_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ Sirf Photo bhejein!", reply_markup=main_menu())
        return
    db_query("INSERT INTO vip_requests (user_id, status) VALUES (%s, 'pending') ON CONFLICT (user_id) DO UPDATE SET status = 'pending'", (user_id,))
    bot.send_message(user_id, "✅ Payment Screenshot Submitted!", reply_markup=main_menu())
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ Activate VIP", callback_data=f"v_approve_{user_id}"), InlineKeyboardButton("❌ Reject", callback_data=f"v_reject_{user_id}"))
    bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"⚡ <b>VIP PAYMENT</b> | <code>{user_id}</code>", reply_markup=markup, parse_mode="HTML")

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

@bot.message_handler(func=lambda m: m.text == "🆘 Support / Help")
def support_help_menu(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("💬 Message Admin / Support", callback_data="contact_admin"))
    markup.add(InlineKeyboardButton("🛡️ Escrow Group (@Realearnerescrow)", url=get_escrow_link()))
    markup.add(InlineKeyboardButton("💬 Join WhatsApp Group", url=get_whatsapp_link()))
    markup.add(InlineKeyboardButton("📢 Official Channel", url=MAIN_CHANNEL["link"]))
    bot.send_message(user_id, "🆘 <b>HELP & SUPPORT CENTER</b>\n\nNiche button dabakar seedha Admin ko message bhejein ya hamare groups join karein:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "contact_admin")
def ask_support_msg(call):
    msg = bot.send_message(call.from_user.id, "✍️ Apna Sawal ya Screenshot bhejein:")
    bot.register_next_step_handler(msg, forward_to_admin)

def forward_to_admin(message):
    user_id = message.from_user.id
    text = (message.text or message.caption or "").strip()
    if text.startswith("/"):
        return
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("↩️ Reply to User", callback_data=f"sup_reply_{user_id}"))
    if message.photo:
        bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"🆘 <b>SUPPORT</b> | <code>{user_id}</code>\n{html.escape(text)}", reply_markup=markup, parse_mode="HTML")
    elif text:
        bot.send_message(ADMIN_ID, f"🆘 <b>SUPPORT</b> | <code>{user_id}</code>\n\n{html.escape(text)}", reply_markup=markup, parse_mode="HTML")
    bot.send_message(user_id, "✅ Message Admin ko bhej diya gaya hai!", reply_markup=main_menu())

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
            bot.send_message(target_user, f"📩 <b>Support Reply:</b>\n\n{html.escape(reply_txt)}", parse_mode="HTML")
            bot.send_message(ADMIN_ID, "✅ Reply sent!")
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
        bot.send_message(user_id, f"🎉 <b>Daily Bonus Claimed!</b> +₹{fmt_rs(bonus)} added!", parse_mode="HTML")
    else:
        rem = 86400 - (now - last_time)
        bot.send_message(user_id, f"⏳ Bacha Hua Time: <b>{rem//3600}h {(rem%3600)//60}m</b>", parse_mode="HTML")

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
        f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
        f"💰 <b>Balance:</b> ₹{fmt_rs(bal)} | 🏦 <b>Withdrawn:</b> ₹{fmt_rs(t_wd)}\n"
        f"👥 <b>Referrals:</b> {total_refs} (Active: {active_refs} | Left: {left_refs})\n\n"
        f"💵 <b>Earnings:</b>\n"
        f"• Refer: ₹{fmt_rs(e_ref)} | Daily/Spin: ₹{fmt_rs(e_day)}\n"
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
    markup.add(InlineKeyboardButton("🛡️ Escrow Group", url=get_escrow_link()))
    markup.add(InlineKeyboardButton("💬 WhatsApp Group", url=get_whatsapp_link()))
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
