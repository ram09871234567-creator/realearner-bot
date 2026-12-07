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
conn.commit()

# --- ENSURE USER EXISTS IN DB (FIXES NONETYPE CRASH) ---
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
    markup.row(f"🎁 App Task (Earn ₹{TASK_REWARD})", "💸 Withdraw")
    return markup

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
        bot.send_message(user_id, "✅ Verification Successful! Ab aap refer karke aur task complete karke kama sakte hain.", reply_markup=main_menu())
    else:
        bot.answer_callback_query(call.id, "❌ Aapne abhi tak Channel aur Group dono join nahi kiye hain!", show_alert=True)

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
        f"⚠️ <b>Withdraw Fee:</b> ₹{WITHDRAW_FEE}",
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
            f"<i>(Note: Har withdraw par ₹{WITHDRAW_FEE} fee kategi)</i>",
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
            f"💵 <b>Aapko Milega:</b> ₹{final_payout}\n\n"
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

    if details in ["💰 Balance", "🔗 Refer & Earn", "💸 Withdraw", "/start"] or "App Task" in details or len(details) < 5:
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
            f"24 ghante mein payment bhej di jayegi!",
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
            f"• ❌ Left (Fake/Unjoined): {left}",
            parse_mode="HTML"
        )

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
