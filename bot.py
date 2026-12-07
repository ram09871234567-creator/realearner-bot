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
TASK_REWARD = 5  # Task approve hone par user ko milne wala bonus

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

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        if ref_id == user_id:
            ref_id = None
        cursor.execute("INSERT INTO users (user_id, balance, referred_by, is_verified) VALUES (?, 0, ?, 0)", (user_id, ref_id))
        conn.commit()

    if not is_joined_all(user_id):
        markup = InlineKeyboardMarkup()
        for ch in CHANNELS:
            markup.add(InlineKeyboardButton(ch["label"], url=ch["link"]))
        markup.add(InlineKeyboardButton("✅ Joined Both / Check", callback_data="check_join"))
        bot.send_message(
            user_id,
            f"👋 **Welcome {message.from_user.first_name}!**\n\nBot use karne aur paise kamane ke liye pehle hamare **Channel aur Group dono** ko join karein:\n\n1️⃣ https://t.me/Realearner8\n2️⃣ https://t.me/Realearner80",
            reply_markup=markup,
            parse_mode="Markdown",
            disable_web_page_preview=True
        )
    else:
        verify_and_reward(user_id)
        bot.send_message(user_id, "✅ Welcome! Niche diye gaye menu se earning shuru karein:", reply_markup=main_menu())

# --- VERIFY JOIN & GIVE ₹3 REFER BONUS ---
def verify_and_reward(user_id):
    cursor.execute("SELECT referred_by, is_verified FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row and row[1] == 0:
        ref_by = row[0]
        cursor.execute("UPDATE users SET is_verified = 1 WHERE user_id = ?", (user_id,))
        if ref_by:
            cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (REFER_BONUS, ref_by))
            try:
                bot.send_message(ref_by, f"🎉 **New Referral!**\nAapke friend ne channel aur group dono join kar liye hain. Aapke wallet mein **₹{REFER_BONUS}** add ho gaye hain!", parse_mode="Markdown")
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
@bot.message_handler(func=lambda m: m.text and m.text.startswith("🎁 App Task"))
def app_task(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)

    cursor.execute("SELECT status FROM tasks WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    status = row[0] if row else "none"

    if status == "approved":
        bot.send_message(user_id, f"✅ Aap yeh App Task pehle hi complete kar chuke hain aur aapko **₹{TASK_REWARD}** mil chuke hain!", parse_mode="Markdown")
        return
    elif status == "pending":
        bot.send_message(user_id, "⏳ Aapka screenshot pehle hi submit ho chuka hai aur Admin verification ke liye pending hai!", parse_mode="Markdown")
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📲 Download ProRewards App", url=APP_LINK))
    markup.add(InlineKeyboardButton("📸 Submit Screenshot", callback_data="submit_task"))

    bot.send_message(
        user_id,
        f"🎁 **Special Task — Turant ₹{TASK_REWARD} Kamayein!**\n\n"
        f"1️⃣ Niche diye gaye link se **ProRewards** app download karein:\n👉 {APP_LINK}\n\n"
        f"2️⃣ Signup karte waqt hamara Referral Code zaroor daalein (tap karke copy karein):\n🔑 `{APP_REF_CODE}`\n\n"
        f"3️⃣ Register karne ke baad dashboard/profile ka **Screenshot** lein aur niche **📸 Submit Screenshot** button dabakar bhej dein.\n\n"
        f"✅ Admin check karte hi aapke wallet mein **₹{TASK_REWARD}** add ho jayenge!",
        reply_markup=markup,
        parse_mode="Markdown",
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

    msg = bot.send_message(user_id, "📸 Ab apna **ProRewards App ka Screenshot (Photo)** yahan bhejein:")
    bot.register_next_step_handler(msg, receive_task_screenshot)

def receive_task_screenshot(message):
    user_id = message.from_user.id
    if not message.photo:
        bot.send_message(user_id, "❌ **Sirf Photo/Screenshot bhejein!** Task dubara kholne ke liye menu mein **🎁 App Task** button dabayein.", parse_mode="Markdown", reply_markup=main_menu())
        return

    photo_id = message.photo[-1].file_id
    cursor.execute("INSERT OR REPLACE INTO tasks (user_id, status) VALUES (?, 'pending')", (user_id,))
    conn.commit()

    bot.send_message(user_id, "✅ **Screenshot Submit Ho Gaya!**\nAdmin verify karte hi aapke wallet mein **₹5** add ho jayenge.", parse_mode="Markdown", reply_markup=main_menu())

    # Send Screenshot to Admin with Approve/Reject Buttons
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
            f"📸 **NEW APP TASK PROOF**\n\n"
            f"👤 **User:** {message.from_user.first_name} ({username})\n"
            f"🆔 **User ID:** `{user_id}`\n"
            f"🔑 **Expected Code:** `{APP_REF_CODE}`\n"
            f"💰 **Reward:** ₹{TASK_REWARD}"
        ),
        reply_markup=markup,
        parse_mode="Markdown"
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
        cursor.execute("UPDATE tasks SET status = 'approved' WHERE user_id = ?", (target_user,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (TASK_REWARD, target_user))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n✅ **STATUS: APPROVED**", ADMIN_ID, call.message.message_id, parse_mode="Markdown")
        try:
            bot.send_message(target_user, f"🎉 **Badhai Ho!**\nAapka ProRewards App Task approve ho gaya hai aur aapke wallet mein **₹{TASK_REWARD}** add kar diye gaye hain!", parse_mode="Markdown")
        except Exception:
            pass
    elif action == "reject":
        cursor.execute("UPDATE tasks SET status = 'none' WHERE user_id = ?", (target_user,))
        conn.commit()
        bot.edit_message_caption(call.message.caption + "\n\n❌ **STATUS: REJECTED**", ADMIN_ID, call.message.message_id, parse_mode="Markdown")
        try:
            bot.send_message(target_user, "❌ **Task Rejected!**\nAapka screenshot sahi nahi tha ya referral code (`PRJDA1YS`) use nahi kiya gaya. Sahi screenshot dubara submit karein.", parse_mode="Markdown")
        except Exception:
            pass

# --- MENU BUTTON HANDLERS ---
@bot.message_handler(func=lambda m: m.text == "💰 Balance")
def check_balance(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    bal = cursor.fetchone()[0]
    total, active, left = get_referral_stats(user_id)
    bot.send_message(
        user_id,
        f"💰 **Aapka Current Balance:** ₹{bal}\n"
        f"👥 **Total Referrals:** {total} (Active: {active})\n\n"
        f"💸 **Minimum Withdraw:** ₹{MIN_WITHDRAW}\n"
        f"⚠️ **Withdraw Fee:** ₹{WITHDRAW_FEE}",
        parse_mode="Markdown"
    )

@bot.message_handler(func=lambda m: m.text == "🔗 Refer & Earn")
def refer_link(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    bot_username = bot.get_me().username
    link = f"https://t.me/{bot_username}?start={user_id}"

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📢 Official Channel", url="https://t.me/Realearner8"))
    markup.add(InlineKeyboardButton("👥 Official Group", url="https://t.me/Realearner80"))

    bot.send_message(
        user_id,
        f"🎁 **Har Valid Refer par ₹{REFER_BONUS} Kamayein!**\n\n"
        f"📢 **Channel:** https://t.me/Realearner8\n"
        f"👥 **Group:** https://t.me/Realearner80\n\n"
        f"🔗 **Aapka Personal Referral Link (Ise Share Karein):**\n`{link}`\n\n"
        f"⚠️ *Note: Jab aapka friend is link se bot start karke Channel aur Group dono join karega, tabhi ₹{REFER_BONUS} add honge!*",
        reply_markup=markup,
        parse_mode="Markdown",
        disable_web_page_preview=True
    )

@bot.message_handler(func=lambda m: m.text == "💸 Withdraw")
def withdraw_step1(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    bal = cursor.fetchone()[0]
    if bal < MIN_WITHDRAW:
        bot.send_message(
            user_id,
            f"❌ **Insufficient Balance!**\n"
            f"Withdraw karne ke liye kam se kam **₹{MIN_WITHDRAW}** hone chahiye.\n"
            f"Aapka balance: **₹{bal}**\n"
            f"*(Note: Har withdraw par ₹{WITHDRAW_FEE} fee kategi)*",
            parse_mode="Markdown"
        )
    else:
        final_payout = bal - WITHDRAW_FEE
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📲 UPI Transfer", callback_data="wd_UPI"))
        markup.add(InlineKeyboardButton("🛒 Amazon Gift Card", callback_data="wd_Amazon Gift Card"))
        markup.add(InlineKeyboardButton("▶️ Google Play Redeem Code", callback_data="wd_Google Play Code"))
        bot.send_message(
            user_id,
            f"✅ **Aapka Balance:** ₹{bal}\n"
            f"💸 **Withdraw Fee:** ₹{WITHDRAW_FEE}\n"
            f"💵 **Aapko Milega:** ₹{final_payout}\n\n"
            f"Payment method chunein:",
            reply_markup=markup,
            parse_mode="Markdown"
        )

@bot.callback_query_handler(func=lambda call: call.data.startswith("wd_"))
def withdraw_method(call):
    method = call.data.split("_", 1)[1]
    user_id = call.from_user.id
    bot.delete_message(user_id, call.message.message_id)
    prompt = "Apna **UPI ID** (jaise `name@okaxis`) likh kar bhejein:" if method == "UPI" else f"Apna **Email ID** likh kar bhejein (jahan **{method}** bhejna hai):"
    msg = bot.send_message(user_id, prompt, parse_mode="Markdown")
    bot.register_next_step_handler(msg, process_withdraw, method)

def process_withdraw(message, method):
    user_id = message.from_user.id
    details = (message.text or "").strip()

    if details in ["💰 Balance", "🔗 Refer & Earn", "💸 Withdraw", "/start"] or details.startswith("🎁 App Task") or len(details) < 5:
        msg = bot.send_message(user_id, "❌ **Invalid Details!** Kripya button dabane ke bajay apna sahi **UPI ID ya Email** type karke bhejein:", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_withdraw, method)
        return

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    bal = cursor.fetchone()[0]

    if bal >= MIN_WITHDRAW:
        final_payout = bal - WITHDRAW_FEE
        total, active, left = get_referral_stats(user_id)
        cursor.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
        conn.commit()

        bot.send_message(
            user_id,
            f"✅ **Withdraw Request Submitted!**\n\n"
            f"💰 Total Balance: ₹{bal}\n"
            f"💸 Fee: ₹{WITHDRAW_FEE}\n"
            f"💵 **Net Payout:** ₹{final_payout}\n"
            f"💳 Method: {method}\n"
            f"📝 Details: `{details}`\n\n"
            f"24 ghante mein payment bhej di jayegi!",
            parse_mode="Markdown",
            reply_markup=main_menu()
        )

        username = f"@{message.from_user.username}" if message.from_user.username else "No Username"
        bot.send_message(
            ADMIN_ID,
            f"🔔 **NEW WITHDRAW REQUEST**\n\n"
            f"👤 **User:** {message.from_user.first_name} ({username})\n"
            f"🆔 **User ID:** `{user_id}`\n"
            f"💰 **Requested:** ₹{bal} (Fee: ₹{WITHDRAW_FEE})\n"
            f"💵 **Payable Amount:** ₹{final_payout}\n"
            f"💳 **Method:** {method}\n"
            f"📝 **Details:** `{details}`\n\n"
            f"📊 **Referral Audit (Real vs Fake):**\n"
            f"• Total Referrals: {total}\n"
            f"• ✅ Active (Still in Channel & Group): {active}\n"
            f"• ❌ Left (Fake/Unjoined): {left}",
            parse_mode="Markdown"
        )

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
