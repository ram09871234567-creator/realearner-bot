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

# --- MAIN MENU ---
def main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("💰 Balance", "🔗 Refer & Earn")
    markup.row("💸 Withdraw")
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
        bot.send_message(user_id, "✅ Verification Successful! Ab aap refer karke ₹3/refer kama sakte hain.", reply_markup=main_menu())
    else:
        bot.answer_callback_query(call.id, "❌ Aapne abhi tak Channel aur Group dono join nahi kiye hain!", show_alert=True)

# --- MENU BUTTON HANDLERS ---
@bot.message_handler(func=lambda m: m.text == "💰 Balance")
def check_balance(message):
    user_id = message.from_user.id
    if not is_joined_all(user_id):
        return start(message)
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    bal = cursor.fetchone()[0]
    bot.send_message(user_id, f"💰 **Aapka Current Balance:** ₹{bal}\n\n💸 Minimum Withdraw: ₹{MIN_WITHDRAW}", parse_mode="Markdown")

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
        f"⚠️ *Note: Jab aapka friend is link se bot start karke upar diye gaye Channel aur Group dono join karega, tabhi aapke wallet mein ₹{REFER_BONUS} add honge!*",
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
        bot.send_message(user_id, f"❌ **Insufficient Balance!**\nWithdraw karne ke liye kam se kam **₹{MIN_WITHDRAW}** hone chahiye.\nAapka balance: **₹{bal}**", parse_mode="Markdown")
    else:
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📲 UPI Transfer", callback_data="wd_UPI"))
        markup.add(InlineKeyboardButton("🎁 Gift Card", callback_data="wd_GiftCard"))
        bot.send_message(user_id, f"✅ Aapka Balance **₹{bal}** hai.\nPayment method chunein:", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith("wd_"))
def withdraw_method(call):
    method = call.data.split("_")[1]
    user_id = call.from_user.id
    bot.delete_message(user_id, call.message.message_id)
    prompt = "Apna **UPI ID** (jaise `name@okaxis`) likh kar bhejein:" if method == "UPI" else "Apna **Email ID** (jahan Gift Card code bhejna hai) likh kar bhejein:"
    msg = bot.send_message(user_id, prompt, parse_mode="Markdown")
    bot.register_next_step_handler(msg, process_withdraw, method)

def process_withdraw(message, method):
    user_id = message.from_user.id
    details = message.text.strip()
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    bal = cursor.fetchone()[0]

    if bal >= MIN_WITHDRAW:
        cursor.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
        conn.commit()
        bot.send_message(user_id, f"✅ **Withdraw Request Submitted!**\n\n💰 Amount: ₹{bal}\n💳 Method: {method}\n📝 Details: `{details}`\n\n24 ghante mein payment bhej di jayegi!", parse_mode="Markdown", reply_markup=main_menu())
        bot.send_message(
            ADMIN_ID,
            f"🔔 **NEW WITHDRAW REQUEST**\n\n👤 User: {message.from_user.first_name} (`{user_id}`)\n💰 Amount: ₹{bal}\n💳 Method: {method}\n📝 Details: `{details}`",
            parse_mode="Markdown"
        )

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    bot.infinity_polling()
