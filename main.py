import os
import asyncio
import re

from telethon import TelegramClient, events
from telethon.sessions import StringSession
from telethon.tl.types import InputMediaPoll, Poll, PollAnswer, TextWithEntities
from telethon.tl.functions.messages import SendMediaRequest

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, BotCommand
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, CallbackQueryHandler, filters, ContextTypes

from supabase import create_client

# ==================== SOZLAMALAR ====================
API_ID    = 25772687
API_HASH  = 'eec5dd5c6709ff3dfb469042e441c514'
PHONE     = '+998907544475'
BOT_TOKEN = '8267979230:AAHms3VkVezwRbUM_UX_mtT5-VtYHOyqcbU'
BEPUL_LIMIT = 20  # Standart qiymat (DB dan o'qiladi)
# ====================================================

SESSION_STRING = "1ApWapzMBu3yAjulLhXZYpx8RTcI19NHOMIHhqsUMv_h11VLRGLVqOIjZhXZaoKNoMWndSJnZ6WyGfXcrwwcbt_2zWHNxoZUUkAKo95d_Rut6hYuxVjtnn76hPYTkz6l2SGALFq4HasHP5xbp0hflBt0cN5zS_Pj1ieEHi52wpGKyMq_MhwAiJt5T8ARtcD9u3FlLR_Ir1S5t3j3H7WlfIBmQISHR98keIIr_2knvijtZj4CHPs4e1hZgQkkixyrLEMV41XKDIJt-mZ1HIu9AUS6JumHqEviun6HCL4_iSXruIpbrJs7VfTjdtW7GhgSRyAfNw2iuJgxwuIha37rs8qDL1OHpTxw="
SUPABASE_URL = "https://nfqinizjgnuuidyvgxzw.supabase.co/rest/v1/"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im5mcWluaXpqZ251dWlkeXZneHp3Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3Nzk2NDI4NDksImV4cCI6MjA5NTIxODg0OX0.bJpxcB3FmjlYCKME-cgmddqMKrklQ4Muiycu2bmSsGI"

telethon_client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# ==================== SUPABASE ====================
def db_get(key):
    try:
        res = supabase.table('data').select('value').eq('key', key).execute()
        if res.data:
            return res.data[0]['value']
        return None
    except Exception as e:
        print(f"db_get xato [{key}]: {e}")
        return None

def db_set(key, value):
    try:
        supabase.table('data').upsert({'key': key, 'value': value}).execute()
    except Exception as e:
        print(f"db_set xato [{key}]: {e}")

def get_admins():
    val = db_get('admins')
    return val if isinstance(val, list) else []

def set_admins(admins):
    db_set('admins', admins)

def get_channels():
    val = db_get('channels')
    return val if isinstance(val, list) else []

def set_channels(channels):
    db_set('channels', channels)

def get_narx():
    val = db_get('narx_per_savol')
    try:
        return int(val) if val else 1000
    except:
        return 1000

def get_bepul_limit():
    val = db_get('bepul_limit')
    try:
        return int(val) if val else BEPUL_LIMIT
    except:
        return BEPUL_LIMIT

def set_narx(narx):
    db_set('narx_per_savol', narx)

def get_payments():
    val = db_get('pending_payments')
    return val if isinstance(val, dict) else {}

def set_payments(payments):
    db_set('pending_payments', payments)

def get_users():
    val = db_get('users')
    return val if isinstance(val, dict) else {}

def set_users(users):
    db_set('users', users)

def get_user(user_id):
    users = get_users()
    return users.get(str(user_id))

def save_user(user_id, name):
    users = get_users()
    if str(user_id) not in users:
        users[str(user_id)] = {'name': name, 'test_soni': 0}
    else:
        users[str(user_id)]['name'] = name
    set_users(users)
    return users[str(user_id)]

def add_test_count(user_id):
    """Foydalanuvchi test tuzganini qayd etadi"""
    users = get_users()
    if str(user_id) not in users:
        users[str(user_id)] = {'name': 'Nomsiz', 'test_soni': 0}
    users[str(user_id)]['test_soni'] = users[str(user_id)].get('test_soni', 0) + 1
    set_users(users)

def get_test_count(user_id):
    user = get_user(user_id)
    if not user:
        return 0
    return user.get('test_soni', 0)

def is_bepul(user_id):
    """Bepul limit tugaganmi?"""
    if is_admin(user_id):
        return True
    return get_test_count(user_id) < get_bepul_limit()

def qolgan_bepul(user_id):
    count = get_test_count(user_id)
    remaining = get_bepul_limit() - count
    return max(0, remaining)

def is_admin(user_id):
    return user_id in get_admins()

# ==================== TELETHON ====================
savol_index             = 0
savollar_navbat         = []
done_yuborildi          = False
holat                   = 'boshlash'
kutilayotgan_user_id    = None
tanlangan_vaqt          = '10 soniya'
tanlangan_aralashtirish = 'Barchasini aralashtirir'

navbat         = []
ish_ketayapti  = False
uzun_savollar  = []  # Uzun bo'lib o'tkazib yuborilgan savollar
_bot_app       = None
_telethon_loop = None

# ==================== YORDAMCHI ====================
def parse_savollar(text):
    savollar = []
    blocks = text.strip().split('#')
    for block in blocks:
        if not block.strip():
            continue
        lines = [l.strip() for l in block.strip().split('\n') if l.strip()]
        if len(lines) < 3:
            continue
        savol_matni = lines[0]
        javoblar = []
        togri_index = 0
        for line in lines[1:]:
            if line.startswith('*'):
                togri_index = len(javoblar)
                javoblar.append(line[1:].strip())
            else:
                javoblar.append(line.strip())
        if savol_matni and len(javoblar) >= 2:
            savollar.append({
                "savol": savol_matni,
                "javoblar": javoblar,
                "togri": togri_index
            })
    return savollar

async def check_channels(bot, user_id):
    channels = get_channels()
    if not channels:
        return True, []
    not_subscribed = []
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel['id'], user_id)
            if member.status in ['left', 'kicked', 'restricted']:
                not_subscribed.append(channel)
        except Exception as e:
            print(f"Kanal tekshiruvda xato {channel['id']}: {e}")
            not_subscribed.append(channel)
    return len(not_subscribed) == 0, not_subscribed

# ==================== TELETHON HANDLERS ====================
async def click_reply_button(message, text):
    if not message.buttons:
        return False
    for row in message.buttons:
        for button in row:
            if text.lower() in button.text.lower():
                await button.click()
                return True
    return False

@telethon_client.on(events.NewMessage(from_users='QuizBot'))
async def quizbot_handler(event):
    global savol_index, done_yuborildi, holat, kutilayotgan_user_id
    global tanlangan_vaqt, tanlangan_aralashtirish, ish_ketayapti
    msg = event.message.message
    print(f"📨 QuizBot [{holat}]: {msg[:80]}")

    if holat == 'cancel':
        await asyncio.sleep(1)
        await telethon_client.send_message('QuizBot', '/newquiz')
        holat = 'sarlavha'
        return

    if holat == 'sarlavha' and any(x in msg.lower() for x in ['sarlavha', 'title', 'nom', 'name']):
        await asyncio.sleep(1)
        await telethon_client.send_message('QuizBot', 'Test')
        holat = 'tavsif'

    elif holat == 'tavsif' and any(x in msg.lower() for x in ['tavsif', 'description']):
        await asyncio.sleep(1)
        await telethon_client.send_message('QuizBot', '/skip')
        holat = 'savollar'

    elif holat == 'savollar' and any(x in msg.lower() for x in ['savol', 'question', "so'rovnoma", 'soʻrovnoma']):
        if savol_index < len(savollar_navbat):
            # Uzun savollarni o'tkazib yuborish
            while savol_index < len(savollar_navbat):
                s = savollar_navbat[savol_index]
                if len(s['savol']) > 255 or not s['savol'].strip():
                    print(f"⚠️ {savol_index+1}-savol uzun, o'tkazib yuborildi")
                    uzun_savollar.append(s)
                    savol_index += 1
                    # QuizBot ga keyingi savol so'ratish uchun davom etish
                    if savol_index < len(savollar_navbat):
                        await asyncio.sleep(0.5)
                        await telethon_client.send_message('QuizBot', '/skip')
                    continue
                break

            if savol_index < len(savollar_navbat):
                await yuborish_savol(savol_index)
                savol_index += 1

        if savol_index >= len(savollar_navbat) and not done_yuborildi:
            done_yuborildi = True
            holat = 'vaqt'
            await asyncio.sleep(2)
            await telethon_client.send_message('QuizBot', '/done')

    elif holat == 'vaqt' and 'vaqt' in msg.lower():
        await asyncio.sleep(1)
        success = await click_reply_button(event.message, tanlangan_vaqt)
        if not success:
            try:
                await event.message.click(0)
            except Exception as e:
                print(e)
        holat = 'aralashtirish'

    elif holat == 'aralashtirish' and 'aralash' in msg.lower():
        await asyncio.sleep(1)
        success = await click_reply_button(event.message, tanlangan_aralashtirish)
        if not success:
            try:
                await event.message.click(0)
            except Exception as e:
                print(e)
        holat = 'tayyor'

    elif holat == 'tayyor' and 't.me/QuizBot?start=' in msg:
        link_match = re.search(r't\.me/QuizBot\?start=\S+', msg)
        if link_match:
            link = 'https://' + link_match.group()
            print(f"🔗 Link: {link}")
            if kutilayotgan_user_id and _bot_app:
                try:
                    # Test sonini oshirish
                    add_test_count(kutilayotgan_user_id)
                    qolgan = qolgan_bepul(kutilayotgan_user_id)
                    bepul_text = f"\n🎁 Bepul testlar qoldi: {qolgan} ta" if not is_admin(kutilayotgan_user_id) and qolgan >= 0 else ""

                    # Uzun savollar haqida xabar
                    uzun_xabar = ""
                    if uzun_savollar:
                        uzun_xabar = f"\n\n⚠️ {len(uzun_savollar)} ta savol juda uzun bo'lgani uchun o'tkazib yuborildi (max 255 belgi):\n"
                        for i, us in enumerate(uzun_savollar, 1):
                            uzun_xabar += f"\n{i}. {us['savol'][:80]}..."

                    await _bot_app.bot.send_message(
                        chat_id=kutilayotgan_user_id,
                        text=f"🎉 Testingiz tayyor!\n\n"
                             f"📊 {len(savollar_navbat) - len(uzun_savollar)} ta savol\n"
                             f"⏱ {tanlangan_vaqt}\n"
                             f"🔀 {tanlangan_aralashtirish}\n"
                             f"🔗 {link}"
                             f"{bepul_text}"
                             f"{uzun_xabar}"
                    )
                except Exception as e:
                    print(e)
            holat = 'boshlash'
            kutilayotgan_user_id = None
            ish_ketayapti = False
            await keyingi_navbat()

async def keyingi_navbat():
    if navbat and not ish_ketayapti:
        keyingi = navbat.pop(0)
        for i, item in enumerate(navbat):
            try:
                await _bot_app.bot.send_message(
                    chat_id=item['user_id'],
                    text=f"🔄 Navbatingiz yangilandi. Taxminan {(i+1)*3} daqiqa."
                )
            except:
                pass
        await boshlash_quiz(
            keyingi['savollar'], keyingi['user_id'],
            keyingi['vaqt'], keyingi['aralashtirish']
        )

async def yuborish_savol(index):
    global uzun_savollar
    s = savollar_navbat[index]
    savol_matni = s['savol']

    # Savol matni bo'sh bo'lsa
    if not savol_matni.strip():
        print(f"⚠️ {index+1}-savol matni bo'sh")
        return

    # Savol matni 255 belgidan uzun bo'lsa — saqlash va o'tkazib yuborish
    if len(savol_matni) > 255:
        print(f"⚠️ {index+1}-savol juda uzun ({len(savol_matni)} belgi), o'tkazib yuborildi")
        uzun_savollar.append(s)
        return

    # Javob matnlari 100 belgidan uzun bo'lsa qisqartirish
    answers = [
        PollAnswer(text=TextWithEntities(text=j[:100], entities=[]), option=bytes([i]))
        for i, j in enumerate(s['javoblar'])
    ]

    poll = InputMediaPoll(
        poll=Poll(
            id=0,
            question=TextWithEntities(text=savol_matni, entities=[]),
            answers=answers,
            quiz=True,
            public_voters=True
        ),
        correct_answers=[bytes([s['togri']])]
    )
    await asyncio.sleep(1)
    await telethon_client(SendMediaRequest(peer='QuizBot', media=poll, message=''))
    print(f"✅ {index+1}-savol yuborildi: {savol_matni[:50]}")

async def boshlash_quiz(savollar, user_id, vaqt='10 soniya', aralashtirish='Barchasini aralashtirir'):
    global savol_index, savollar_navbat, done_yuborildi, holat
    global kutilayotgan_user_id, tanlangan_vaqt, tanlangan_aralashtirish, ish_ketayapti

    global uzun_savollar
    uzun_savollar           = []
    savollar_navbat         = savollar
    savol_index             = 0
    done_yuborildi          = False
    holat                   = 'cancel'
    kutilayotgan_user_id    = user_id
    tanlangan_vaqt          = vaqt
    tanlangan_aralashtirish = aralashtirish
    ish_ketayapti           = True

    await telethon_client.send_message('QuizBot', '/cancel')
    await asyncio.sleep(2)
    if holat == 'cancel':
        await telethon_client.send_message('QuizBot', '/newquiz')
        holat = 'sarlavha'

# ==================== USER STATES ====================
user_states    = {}
user_data_temp = {}

def get_state(user_id):
    return user_states.get(user_id, 'start')

def set_state(user_id, state):
    user_states[user_id] = state

# ==================== BOT HANDLERS ====================
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    name    = update.effective_user.full_name

    # Foydalanuvchini DB ga saqlash (yangi bo'lsa)
    save_user(user_id, name)

    if is_admin(user_id):
        user_data_temp[user_id] = {}
        set_state(user_id, 'start')
        await show_admin_panel(update, context)
        return

    users = get_users()
    jami  = len(users)

    # Kanal tekshiruvi
    subscribed, not_subscribed = await check_channels(context.bot, user_id)
    if not subscribed:
        buttons = []
        for ch in not_subscribed:
            buttons.append([InlineKeyboardButton(f"📢 {ch['name']}", url=ch['link'])])
        buttons.append([InlineKeyboardButton("✅ Obuna bo'ldim", callback_data="check_subscription")])
        await update.message.reply_text(
            f"👋 Salom, {name}!\n\n"
            f"👤 {jami:,} ta foydalanuvchi bizga ishonadi!\n\n"
            "📢 Davom etish uchun quyidagi kanallarga obuna bo'ling:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        set_state(user_id, 'waiting_subscription')
        return

    await ask_for_questions(update, context, user_id)

async def ask_for_questions(update, context, user_id):
    qolgan = qolgan_bepul(user_id)
    users  = get_users()
    jami   = len(users)

    if qolgan > 0:
        bepul_info = f"🎁 Sizda {qolgan} ta bepul test qolgan!"
    else:
        narx = get_narx()
        bepul_info = f"💰 Bepul limitingiz tugadi. Har bir savol {narx:,} so'm."

    await context.bot.send_message(
        chat_id=user_id,
        text=f"👤 {jami:,} ta foydalanuvchi | {bepul_info}\n\n"
             "📝 Savollarni quyidagi formatda yuboring:\n\n"
             "#Savol matni\n"
             "javob1\n"
             "javob2\n"
             "*to'g'ri javob\n"
             "javob3\n\n"
             "Bir yoki bir nechta xabarda yuborishingiz mumkin.",
        reply_markup=ReplyKeyboardRemove()
    )
    set_state(user_id, 'collecting_questions')
    if user_id not in user_data_temp:
        user_data_temp[user_id] = {}
    user_data_temp[user_id]['messages'] = []

async def show_admin_panel(update, context):
    narx     = get_narx()
    admins   = get_admins()
    channels = get_channels()
    payments = get_payments()
    users    = get_users()

    # Pastda doim ko'rinadigan tugmalar
    reply_keyboard = ReplyKeyboardMarkup([
        ["👥 Adminlar",        "📢 Kanallar"],
        ["💰 Narx",            "🎁 Bepul limit"],
        ["📋 To'lovlar",       "👤 Foydalanuvchilar"],
        ["📝 Test tuzish"],
    ], resize_keyboard=True, is_persistent=True)

    text = (
        f"👨‍💼 Admin panel\n\n"
        f"💰 Narx: {narx:,} so'm / savol\n"
        f"🎁 Bepul limit: {get_bepul_limit()} ta test\n"
        f"👥 Adminlar: {len(admins)} ta\n"
        f"📢 Kanallar: {len(channels)} ta\n"
        f"👤 Foydalanuvchilar: {len(users)} ta\n"
        f"⏳ Kutayotgan to'lovlar: {len(payments)} ta"
    )
    if update.message:
        await update.message.reply_text(text, reply_markup=reply_keyboard)
    else:
        await update.callback_query.edit_message_text(text)
        await context.bot.send_message(
            chat_id=update.callback_query.from_user.id,
            text="👇 Tugmalardan birini tanlang:",
            reply_markup=reply_keyboard
        )

# ==================== XABAR HANDLER ====================
async def xabar_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text    = update.message.text
    state   = get_state(user_id)

    # Admin reply keyboard tugmalari
    if is_admin(user_id) and state not in ['admin_rejecting', 'admin_collecting_questions',
                                            'admin_adding_admin', 'admin_setting_price',
                                            'admin_adding_channel', 'admin_setting_bepul_limit']:
        if text == "👥 Adminlar":
            admins = get_admins()
            admins_text = "\n".join([f"• {a}" for a in admins]) if admins else "Adminlar yo'q"
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("➕ Admin qo'shish",  callback_data="admin_add_admin")],
                [InlineKeyboardButton("➖ Admin o'chirish", callback_data="admin_remove_admin")],
            ])
            await update.message.reply_text(f"👥 Adminlar:\n{admins_text}", reply_markup=keyboard)
            return
        elif text == "📢 Kanallar":
            channels = get_channels()
            channels_text = "\n".join([f"• {c['name']}" for c in channels]) if channels else "Kanallar yo'q"
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("➕ Kanal qo'shish",  callback_data="admin_add_channel")],
                [InlineKeyboardButton("➖ Kanal o'chirish", callback_data="admin_remove_channel")],
            ])
            await update.message.reply_text(f"📢 Kanallar:\n{channels_text}", reply_markup=keyboard)
            return
        elif text == "💰 Narx":
            narx = get_narx()
            await update.message.reply_text(f"💰 Hozirgi narx: {narx:,} so'm / savol\n\nYangi narxni yuboring:")
            set_state(user_id, 'admin_setting_price')
            return
        elif text == "🎁 Bepul limit":
            await update.message.reply_text(f"🎁 Hozirgi bepul limit: {get_bepul_limit()} ta test\n\nYangi limitni yuboring:")
            set_state(user_id, 'admin_setting_bepul_limit')
            return
        elif text == "📋 To'lovlar":
            payments = get_payments()
            if not payments:
                await update.message.reply_text("📋 Kutayotgan to'lovlar yo'q.")
                return
            for pay_id, payment in payments.items():
                keyboard = InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"admin_approve_{pay_id}")],
                    [InlineKeyboardButton("❌ Rad etish",  callback_data=f"admin_reject_{pay_id}")]
                ])
                try:
                    await context.bot.send_photo(
                        chat_id=user_id,
                        photo=payment['photo_id'],
                        caption=f"💰 To'lov\n👤 {payment['user_name']}\n📊 {payment['savol_soni']} savol\n💵 {payment['narx']:,} so'm",
                        reply_markup=keyboard
                    )
                except:
                    await update.message.reply_text(
                        f"💰 To'lov\n👤 {payment['user_name']}\n📊 {payment['savol_soni']} savol\n💵 {payment['narx']:,} so'm",
                        reply_markup=keyboard
                    )
            return
        elif text == "👤 Foydalanuvchilar":
            users = get_users()
            if not users:
                await update.message.reply_text("👤 Hali foydalanuvchi yo'q.")
                return
            t = f"👤 Jami: {len(users)} ta\n\n"
            for i, (uid, udata) in enumerate(list(users.items())[:20], 1):
                t += f"{i}. {udata.get('name', 'Nomsiz')} — {udata.get('test_soni', 0)} ta test\n"
            if len(users) > 20:
                t += f"\n...va yana {len(users)-20} ta"
            await update.message.reply_text(t)
            return
        elif text == "📝 Test tuzish":
            user_data_temp[user_id] = {'messages': []}
            await update.message.reply_text(
                "📝 Savollarni yuboring:\n\n"
                "#Savol matni\njavob1\njavob2\n*to'g'ri javob\n\n"
                "Tayyor bo'lgach ✅ tugmasini bosing."
            )
            set_state(user_id, 'admin_collecting_questions')
            return

    # Admin rad etish xabari
    if state == 'admin_rejecting':
        temp = user_data_temp.get(user_id, {})
        target_user_id = temp.get('rejecting_user_id')
        if target_user_id:
            if text.strip() == '/skip':
                msg = "❌ To'lovingiz tasdiqlanmadi.\n\nTo'lov cheki noto'g'ri yoki miqdor kam.\nQayta urinib ko'ring yoki admin bilan bog'laning."
            else:
                msg = f"❌ To'lovingiz tasdiqlanmadi.\n\n💬 Admin xabari: {text}"
            try:
                await context.bot.send_message(chat_id=target_user_id, text=msg)
                await update.message.reply_text("✅ Xabar yuborildi!")
            except Exception as e:
                await update.message.reply_text(f"❌ Xabar yuborishda xato: {e}")
        set_state(user_id, 'admin')
        await show_admin_panel(update, context)
        return

    # Admin test tuzish
    if state == 'admin_collecting_questions':
        if user_id not in user_data_temp:
            user_data_temp[user_id] = {'messages': []}
        if 'messages' not in user_data_temp[user_id]:
            user_data_temp[user_id]['messages'] = []

        user_data_temp[user_id]['messages'].append(text)
        barcha_matn = '\n'.join(user_data_temp[user_id]['messages'])
        savollar = parse_savollar(barcha_matn)

        if not savollar:
            await update.message.reply_text("⚠️ Savol topilmadi. Format:\n#Savol\njavob1\njavob2\n*to'g'ri javob")
            return

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"✅ Testni boshlash ({len(savollar)} savol)", callback_data=f"admin_test_start_{user_id}")],
            [InlineKeyboardButton("🗑️ Tozalash", callback_data="admin_test_clear")]
        ])
        await update.message.reply_text(
            f"📋 {len(savollar)} ta savol topildi.\n\nYana qo'shishingiz yoki boshlashingiz mumkin:",
            reply_markup=keyboard
        )
        return

    if state == 'admin_adding_admin':
        try:
            new_admin_id = int(text.strip())
            admins = get_admins()
            if new_admin_id not in admins:
                admins.append(new_admin_id)
                set_admins(admins)
                await update.message.reply_text(f"✅ Admin qo'shildi: {new_admin_id}")
            else:
                await update.message.reply_text("⚠️ Bu foydalanuvchi allaqachon admin!")
        except:
            await update.message.reply_text("❌ Noto'g'ri format! Faqat ID raqam yuboring.")
        set_state(user_id, 'admin')
        await show_admin_panel(update, context)
        return

    if state == 'admin_setting_price':
        try:
            narx = int(text.strip())
            set_narx(narx)
            await update.message.reply_text(f"✅ Narx yangilandi: {narx:,} so'm / savol")
        except:
            await update.message.reply_text("❌ Noto'g'ri format! Faqat raqam yuboring.")
        set_state(user_id, 'admin')
        await show_admin_panel(update, context)
        return

    if state == 'admin_adding_channel':
        lines = text.strip().split('\n')
        if len(lines) >= 2:
            channel_link = lines[0].strip()
            channel_name = lines[1].strip()
            channel_id   = lines[2].strip() if len(lines) >= 3 else channel_link
            channels = get_channels()
            channels.append({'id': channel_id, 'name': channel_name, 'link': channel_link})
            set_channels(channels)
            await update.message.reply_text(f"✅ Kanal qo'shildi: {channel_name}")
        else:
            await update.message.reply_text("❌ Format:\nhttps://t.me/kanal\nKanal nomi\n@kanal_username")
        set_state(user_id, 'admin')
        await show_admin_panel(update, context)
        return

    if state == 'admin_setting_bepul_limit':
        try:
            yangi_limit = int(text.strip())
            db_set('bepul_limit', yangi_limit)
            await update.message.reply_text(f"✅ Bepul limit yangilandi: {yangi_limit} ta test")
        except:
            await update.message.reply_text("❌ Noto'g'ri format! Faqat raqam yuboring.")
        set_state(user_id, 'admin')
        await show_admin_panel(update, context)
        return

    # Foydalanuvchi savollar yig'ish
    if state == 'collecting_questions':
        if user_id not in user_data_temp:
            user_data_temp[user_id] = {'messages': []}
        if 'messages' not in user_data_temp[user_id]:
            user_data_temp[user_id]['messages'] = []

        user_data_temp[user_id]['messages'].append(text)
        barcha_matn = '\n'.join(user_data_temp[user_id]['messages'])
        savollar    = parse_savollar(barcha_matn)

        if not savollar:
            await update.message.reply_text("⚠️ Savol topilmadi. Format:\n#Savol\njavob1\njavob2\n*to'g'ri javob")
            return

        # Savol uzunligini tekshirish
        uzun_savollar = [s for s in savollar if len(s['savol']) > 255]
        if uzun_savollar:
            xabar = f"⚠️ {len(uzun_savollar)} ta savol juda uzun (255 belgidan oshmasligi kerak):\n\n"
            for s in uzun_savollar[:3]:
                xabar += f"❌ {s['savol'][:60]}... ({len(s['savol'])} belgi)\n"
            xabar += "\nIltimos, savol matnini qisqartiring!"
            await update.message.reply_text(xabar)
            return

        # Bepul yoki to'lovli
        if is_bepul(user_id):
            qolgan = qolgan_bepul(user_id)
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(f"✅ Boshlash ({len(savollar)} savol) — BEPUL 🎁", callback_data=f"confirm_questions_{user_id}")],
                [InlineKeyboardButton("🗑️ Tozalash", callback_data="clear_questions")]
            ])
            await update.message.reply_text(
                f"📋 {len(savollar)} ta savol topildi.\n"
                f"🎁 Bu test bepul! ({qolgan} ta bepul test qolgan)\n\n"
                "Yana qo'shishingiz yoki boshlashingiz mumkin:",
                reply_markup=keyboard
            )
        else:
            narx = len(savollar) * get_narx()
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(f"✅ Tasdiqlash ({len(savollar)} savol = {narx:,} so'm)", callback_data=f"confirm_questions_{user_id}")],
                [InlineKeyboardButton("🗑️ Tozalash", callback_data="clear_questions")]
            ])
            await update.message.reply_text(
                f"📋 {len(savollar)} ta savol topildi.\n"
                f"💰 To'lov miqdori: {narx:,} so'm\n\n"
                "Yana qo'shishingiz yoki tasdiqlashingiz mumkin:",
                reply_markup=keyboard
            )
        return

    if state == 'waiting_payment_photo':
        await update.message.reply_text("📸 Iltimos, to'lov chekini rasm sifatida yuboring.")
        return

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    state   = get_state(user_id)

    if state == 'waiting_payment_photo':
        photo         = update.message.photo[-1]
        payment_id    = f"pay_{user_id}_{photo.file_id[:10]}"
        temp          = user_data_temp.get(user_id, {})
        savollar_text = temp.get('savollar_text', '')
        savollar      = parse_savollar(savollar_text)
        narx          = len(savollar) * get_narx()

        payments = get_payments()
        payments[payment_id] = {
            'user_id':       user_id,
            'user_name':     update.effective_user.full_name,
            'savollar_text': savollar_text,
            'narx':          narx,
            'savol_soni':    len(savollar),
            'photo_id':      photo.file_id,
            'vaqt':          temp.get('vaqt', '10 soniya'),
            'aralashtirish': temp.get('aralashtirish', 'Barchasini aralashtirir')
        }
        set_payments(payments)

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ To'lovni tasdiqladim", callback_data=f"payment_confirm_user_{payment_id}")]
        ])
        await update.message.reply_text(
            "📸 Rasm qabul qilindi!\n\n"
            "Tasdiqlash tugmasini bosing — adminlar ko'rib chiqadi:",
            reply_markup=keyboard
        )
        set_state(user_id, 'waiting_admin_confirm')

# ==================== CALLBACK HANDLER ====================
async def tugma_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ish_ketayapti
    query   = update.callback_query
    user_id = query.from_user.id
    await query.answer()
    d = query.data

    # Obuna tekshirish
    if d == "check_subscription":
        subscribed, not_subscribed = await check_channels(context.bot, user_id)
        if subscribed:
            await query.edit_message_text("✅ Obuna tasdiqlandi! Davom etamiz.")
            await ask_for_questions(update, context, user_id)
        else:
            buttons = []
            for ch in not_subscribed:
                buttons.append([InlineKeyboardButton(f"📢 {ch['name']}", url=ch['link'])])
            buttons.append([InlineKeyboardButton("✅ Obuna bo'ldim", callback_data="check_subscription")])
            try:
                await query.edit_message_text(
                    "❌ Hali obuna bo'lmagansiz! Obuna bo'lib qayta bosing:",
                    reply_markup=InlineKeyboardMarkup(buttons)
                )
            except Exception as e:
                print(f"edit xato: {e}")
        return

    # Savollarni tozalash
    if d == "clear_questions":
        if user_id in user_data_temp:
            user_data_temp[user_id]['messages'] = []
        await query.edit_message_text("🗑️ Tozalandi. Savollarni qayta yuboring.")
        set_state(user_id, 'collecting_questions')
        return

    # Savollarni tasdiqlash
    if d.startswith("confirm_questions_"):
        target_id     = int(d.split("_")[-1])
        temp          = user_data_temp.get(target_id, {})
        savollar_text = '\n'.join(temp.get('messages', []))
        savollar      = parse_savollar(savollar_text)

        if not savollar:
            await query.edit_message_text("❌ Savol topilmadi!")
            return

        user_data_temp[target_id]['savollar_text'] = savollar_text

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("10 soniya", callback_data=f"vaqt_10 soniya_{target_id}"),
                InlineKeyboardButton("15 soniya", callback_data=f"vaqt_15 soniya_{target_id}"),
                InlineKeyboardButton("30 soniya", callback_data=f"vaqt_30 soniya_{target_id}"),
            ],
            [
                InlineKeyboardButton("45 soniya", callback_data=f"vaqt_45 soniya_{target_id}"),
                InlineKeyboardButton("1 daqiqa",  callback_data=f"vaqt_1 daqiqa_{target_id}"),
                InlineKeyboardButton("2 daqiqa",  callback_data=f"vaqt_2 daqiqa_{target_id}"),
            ],
        ])

        bepul = is_bepul(target_id)
        narx  = len(savollar) * get_narx()
        narx_text = "🎁 BEPUL" if bepul else f"💰 {narx:,} so'm"

        await query.edit_message_text(
            f"✅ {len(savollar)} ta savol | {narx_text}\n\n⏱ Vaqtni tanlang:",
            reply_markup=keyboard
        )
        return

    # Vaqt tanlash
    if d.startswith("vaqt_"):
        parts     = d.split("_", 2)
        vaqt      = parts[1]
        target_id = int(parts[2])
        if target_id not in user_data_temp:
            user_data_temp[target_id] = {}
        user_data_temp[target_id]['vaqt'] = vaqt

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔀 Barchasini aralashtirir", callback_data=f"aral_Barchasini aralashtirir_{target_id}")],
            [InlineKeyboardButton("📋 Aralashtirilmasin",       callback_data=f"aral_Aralashtirilmasin_{target_id}")],
            [InlineKeyboardButton("❓ Faqat savollar",          callback_data=f"aral_Faqat savollar_{target_id}")],
            [InlineKeyboardButton("💬 Faqat javoblar",          callback_data=f"aral_Faqat javoblar_{target_id}")],
        ])
        await query.edit_message_text(
            f"✅ Vaqt: {vaqt}\n\n🔀 Aralashtirish turini tanlang:",
            reply_markup=keyboard
        )
        return

    # Aralashtirish tanlash
    if d.startswith("aral_"):
        parts         = d.split("_", 2)
        aralashtirish = parts[1]
        target_id     = int(parts[2])
        if target_id not in user_data_temp:
            user_data_temp[target_id] = {}
        user_data_temp[target_id]['aralashtirish'] = aralashtirish

        temp     = user_data_temp.get(target_id, {})
        savollar = parse_savollar(temp.get('savollar_text', ''))
        vaqt     = temp.get('vaqt', '10 soniya')
        bepul    = is_bepul(target_id)
        narx     = len(savollar) * get_narx()

        if bepul:
            # To'lovsiz — to'g'ridan test yaratish
            await query.edit_message_text(
                f"🚀 Test yaratilmoqda...\n\n"
                f"📊 {len(savollar)} ta savol\n"
                f"⏱ {vaqt}\n"
                f"🔀 {aralashtirish}\n"
                f"🎁 BEPUL"
            )
            if ish_ketayapti:
                navbat.append({
                    'user_id':       target_id,
                    'savollar':      savollar,
                    'vaqt':          vaqt,
                    'aralashtirish': aralashtirish
                })
                taxminiy = len(navbat) * 3
                await context.bot.send_message(
                    chat_id=target_id,
                    text=f"⏳ Navbat: {len(navbat)}-o'rinda. Taxminan {taxminiy} daqiqa."
                )
            else:
                asyncio.run_coroutine_threadsafe(
                    boshlash_quiz(savollar, target_id, vaqt, aralashtirish),
                    _telethon_loop
                )
        else:
            # To'lov kerak
            await query.edit_message_text(
                f"✅ Sozlamalar saqlandi!\n\n"
                f"📊 {len(savollar)} ta savol\n"
                f"⏱ {vaqt}\n"
                f"🔀 {aralashtirish}\n"
                f"💰 To'lov miqdori: {narx:,} so'm\n\n"
                
                f"9860 1201 5142 2819\n"
                f":💻 Azizbek Nosirov\n\n"
                
                f"📸 To'lovni amalga oshiring va chek rasmini yuboring.\n"
                f"Click/Payme/Uzum yoki boshqa usulda to'lang."
            )
            set_state(target_id, 'waiting_payment_photo')
        return

    # Foydalanuvchi to'lovni tasdiqladi
    if d.startswith("payment_confirm_user_"):
        payment_id = d.replace("payment_confirm_user_", "")
        payments   = get_payments()
        payment    = payments.get(payment_id)

        if not payment:
            await query.edit_message_text("❌ To'lov topilmadi!")
            return

        for admin_id in get_admins():
            try:
                keyboard = InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"admin_approve_{payment_id}")],
                    [InlineKeyboardButton("❌ Rad etish",  callback_data=f"admin_reject_{payment_id}")]
                ])
                await context.bot.send_photo(
                    chat_id=admin_id,
                    photo=payment['photo_id'],
                    caption=f"💰 Yangi to'lov!\n\n"
                            f"👤 {payment['user_name']}\n"
                            f"📊 {payment['savol_soni']} ta savol\n"
                            f"💵 {payment['narx']:,} so'm",
                    reply_markup=keyboard
                )
            except Exception as e:
                print(f"Admin ga xabar yuborishda xato: {e}")

        await query.edit_message_text(
            "✅ To'lov adminlarga yuborildi!\n\n"
            "⏳ Admin tasdiqlashini kuting. Odatda 5-30 daqiqa ichida."
        )
        return

    # Admin tasdiqlash
    if d.startswith("admin_approve_"):
        if not is_admin(user_id): return
        payment_id = d.replace("admin_approve_", "")
        payments   = get_payments()
        payment    = payments.get(payment_id)

        if not payment:
            await query.edit_message_caption("❌ Bu to'lov allaqachon ko'rib chiqilgan!")
            return

        target_user_id = payment['user_id']
        savollar       = parse_savollar(payment['savollar_text'])
        vaqt           = payment.get('vaqt', '10 soniya')
        aralashtirish  = payment.get('aralashtirish', 'Barchasini aralashtirir')

        await query.edit_message_caption(
            query.message.caption + f"\n\n✅ {query.from_user.full_name} tasdiqladi"
        )
        await context.bot.send_message(
            chat_id=target_user_id,
            text="✅ To'lovingiz tasdiqlandi! Test yaratilmoqda..."
        )
        del payments[payment_id]
        set_payments(payments)

        if ish_ketayapti:
            navbat.append({
                'user_id':       target_user_id,
                'savollar':      savollar,
                'vaqt':          vaqt,
                'aralashtirish': aralashtirish
            })
            taxminiy = len(navbat) * 3
            await context.bot.send_message(
                chat_id=target_user_id,
                text=f"⏳ Navbat: {len(navbat)}-o'rinda. Taxminan {taxminiy} daqiqa."
            )
        else:
            asyncio.run_coroutine_threadsafe(
                boshlash_quiz(savollar, target_user_id, vaqt, aralashtirish),
                _telethon_loop
            )
        return

    # Admin rad etish
    if d.startswith("admin_reject_"):
        if not is_admin(user_id): return
        payment_id = d.replace("admin_reject_", "")
        payments   = get_payments()
        payment    = payments.get(payment_id)

        if not payment:
            await query.edit_message_caption("❌ Bu to'lov allaqachon ko'rib chiqilgan!")
            return

        user_data_temp[user_id] = user_data_temp.get(user_id, {})
        user_data_temp[user_id]['rejecting_user_id'] = payment['user_id']

        await query.edit_message_caption(
            query.message.caption + f"\n\n⏳ {query.from_user.full_name} rad etmoqda..."
        )
        await context.bot.send_message(
            chat_id=user_id,
            text="✍️ Foydalanuvchiga xabar yozing (rad etish sababi):\n\n"
                 "Yoki /skip yuboring — standart xabar ketadi."
        )
        set_state(user_id, 'admin_rejecting')
        del payments[payment_id]
        set_payments(payments)
        return

    # ---- Admin panel ----
    if d == "admin_admins":
        if not is_admin(user_id): return
        admins      = get_admins()
        admins_text = "\n".join([f"• {a}" for a in admins]) if admins else "Adminlar yo'q"
        keyboard    = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Admin qo'shish",  callback_data="admin_add_admin")],
            [InlineKeyboardButton("➖ Admin o'chirish", callback_data="admin_remove_admin")],
            [InlineKeyboardButton("🔙 Orqaga",          callback_data="admin_back")]
        ])
        await query.edit_message_text(f"👥 Adminlar:\n{admins_text}", reply_markup=keyboard)
        return

    if d == "admin_add_admin":
        if not is_admin(user_id): return
        await query.edit_message_text(
            "👤 Yangi admin Telegram ID sini yuboring:\n\n"
            "ID ni bilish uchun @userinfobot ga /start yubora oladi."
        )
        set_state(user_id, 'admin_adding_admin')
        return

    if d == "admin_remove_admin":
        if not is_admin(user_id): return
        admins = get_admins()
        if not admins:
            await query.edit_message_text("Adminlar yo'q!")
            return
        buttons = [[InlineKeyboardButton(f"❌ {a}", callback_data=f"remove_admin_{a}")] for a in admins]
        buttons.append([InlineKeyboardButton("🔙 Orqaga", callback_data="admin_admins")])
        await query.edit_message_text("O'chirmoqchi bo'lgan adminni tanlang:", reply_markup=InlineKeyboardMarkup(buttons))
        return

    if d.startswith("remove_admin_"):
        if not is_admin(user_id): return
        remove_id = int(d.split("_")[-1])
        admins    = get_admins()
        if remove_id in admins:
            admins.remove(remove_id)
            set_admins(admins)
        await query.edit_message_text(f"✅ Admin o'chirildi: {remove_id}")
        await show_admin_panel(update, context)
        return

    if d == "admin_channels":
        if not is_admin(user_id): return
        channels      = get_channels()
        channels_text = "\n".join([f"• {c['name']}" for c in channels]) if channels else "Kanallar yo'q"
        keyboard      = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Kanal qo'shish",  callback_data="admin_add_channel")],
            [InlineKeyboardButton("➖ Kanal o'chirish", callback_data="admin_remove_channel")],
            [InlineKeyboardButton("🔙 Orqaga",          callback_data="admin_back")]
        ])
        await query.edit_message_text(f"📢 Kanallar:\n{channels_text}", reply_markup=keyboard)
        return

    if d == "admin_add_channel":
        if not is_admin(user_id): return
        await query.edit_message_text(
            "📢 Kanal ma'lumotlarini yuboring (3 qator):\n\n"
            "https://t.me/kanal\nKanal nomi\n@kanal_username"
        )
        set_state(user_id, 'admin_adding_channel')
        return

    if d == "admin_remove_channel":
        if not is_admin(user_id): return
        channels = get_channels()
        if not channels:
            await query.edit_message_text("Kanallar yo'q!")
            return
        buttons = [[InlineKeyboardButton(f"❌ {c['name']}", callback_data=f"remove_channel_{i}")] for i, c in enumerate(channels)]
        buttons.append([InlineKeyboardButton("🔙 Orqaga", callback_data="admin_channels")])
        await query.edit_message_text("O'chirmoqchi bo'lgan kanalni tanlang:", reply_markup=InlineKeyboardMarkup(buttons))
        return

    if d.startswith("remove_channel_"):
        if not is_admin(user_id): return
        idx      = int(d.split("_")[-1])
        channels = get_channels()
        if idx < len(channels):
            removed = channels.pop(idx)
            set_channels(channels)
            await query.edit_message_text(f"✅ Kanal o'chirildi: {removed['name']}")
        await show_admin_panel(update, context)
        return

    if d == "admin_price":
        if not is_admin(user_id): return
        narx = get_narx()
        await query.edit_message_text(
            f"💰 Hozirgi narx: {narx:,} so'm / savol\n\n"
            "Yangi narxni yuboring (faqat raqam):"
        )
        set_state(user_id, 'admin_setting_price')
        return

    if d == "admin_bepul_limit":
        if not is_admin(user_id): return
        await query.edit_message_text(
            f"🎁 Hozirgi bepul limit: {get_bepul_limit()} ta test\n\n"
            "Yangi limitni yuboring (faqat raqam):\n"
            "Masalan: 20 (dastlabki 20 ta test bepul)"
        )
        set_state(user_id, 'admin_setting_bepul_limit')
        return

    if d == "admin_payments":
        if not is_admin(user_id): return
        payments = get_payments()
        if not payments:
            await query.edit_message_text(
                "📋 Kutayotgan to'lovlar yo'q.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="admin_back")]])
            )
            return
        await query.edit_message_text(f"📋 {len(payments)} ta kutayotgan to'lov:")
        for pay_id, payment in payments.items():
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"admin_approve_{pay_id}")],
                [InlineKeyboardButton("❌ Rad etish",  callback_data=f"admin_reject_{pay_id}")]
            ])
            try:
                await context.bot.send_photo(
                    chat_id=user_id,
                    photo=payment['photo_id'],
                    caption=f"💰 To'lov\n👤 {payment['user_name']}\n📊 {payment['savol_soni']} savol\n💵 {payment['narx']:,} so'm",
                    reply_markup=keyboard
                )
            except Exception as e:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"💰 To'lov\n👤 {payment['user_name']}\n📊 {payment['savol_soni']} savol\n💵 {payment['narx']:,} so'm",
                    reply_markup=keyboard
                )
        return

    if d == "admin_users":
        if not is_admin(user_id): return
        users = get_users()
        if not users:
            await query.edit_message_text(
                "👤 Hali foydalanuvchi yo'q.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="admin_back")]])
            )
            return
        text = f"👤 Jami foydalanuvchilar: {len(users)} ta\n\n"
        for i, (uid, udata) in enumerate(list(users.items())[:20], 1):
            test_soni = udata.get('test_soni', 0)
            text += f"{i}. {udata.get('name', 'Nomsiz')} — {test_soni} ta test\n"
        if len(users) > 20:
            text += f"\n...va yana {len(users)-20} ta"
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="admin_back")]])
        )
        return

    if d == "admin_create_test":
        if not is_admin(user_id): return
        user_data_temp[user_id] = {'messages': []}
        await query.edit_message_text(
            "📝 Savollarni yuboring:\n\n"
            "#Savol matni\n"
            "javob1\n"
            "javob2\n"
            "*to'g'ri javob\n\n"
            "Tayyor bo'lgach ✅ tugmasini bosing."
        )
        set_state(user_id, 'admin_collecting_questions')
        return

    if d == "admin_test_clear":
        if not is_admin(user_id): return
        if user_id in user_data_temp:
            user_data_temp[user_id]['messages'] = []
        await query.edit_message_text("🗑️ Tozalandi. Savollarni qayta yuboring.")
        set_state(user_id, 'admin_collecting_questions')
        return

    if d.startswith("admin_test_start_"):
        if not is_admin(user_id): return
        target_id     = int(d.split("_")[-1])
        temp          = user_data_temp.get(target_id, {})
        savollar_text = "\n".join(temp.get("messages", []))
        savollar      = parse_savollar(savollar_text)

        if not savollar:
            await query.edit_message_text("❌ Savol topilmadi!")
            return

        user_data_temp[target_id]["savollar_text"] = savollar_text
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("10 soniya", callback_data=f"admin_tvaqt_10 soniya_{target_id}"),
                InlineKeyboardButton("15 soniya", callback_data=f"admin_tvaqt_15 soniya_{target_id}"),
                InlineKeyboardButton("30 soniya", callback_data=f"admin_tvaqt_30 soniya_{target_id}"),
            ],
            [
                InlineKeyboardButton("1 daqiqa",  callback_data=f"admin_tvaqt_1 daqiqa_{target_id}"),
                InlineKeyboardButton("2 daqiqa",  callback_data=f"admin_tvaqt_2 daqiqa_{target_id}"),
                InlineKeyboardButton("5 daqiqa",  callback_data=f"admin_tvaqt_5 daqiqa_{target_id}"),
            ],
        ])
        await query.edit_message_text(
            f"✅ {len(savollar)} ta savol\n\n⏱ Vaqtni tanlang:",
            reply_markup=keyboard
        )
        return

    if d.startswith("admin_tvaqt_"):
        if not is_admin(user_id): return
        parts     = d.split("_", 3)
        vaqt      = parts[2]
        target_id = int(parts[3])
        if target_id not in user_data_temp:
            user_data_temp[target_id] = {}
        user_data_temp[target_id]["vaqt"] = vaqt

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔀 Barchasini aralashtirir", callback_data=f"admin_taral_Barchasini aralashtirir_{target_id}")],
            [InlineKeyboardButton("📋 Aralashtirilmasin",       callback_data=f"admin_taral_Aralashtirilmasin_{target_id}")],
            [InlineKeyboardButton("❓ Faqat savollar",          callback_data=f"admin_taral_Faqat savollar_{target_id}")],
        ])
        await query.edit_message_text(
            f"✅ Vaqt: {vaqt}\n\n🔀 Aralashtirish turini tanlang:",
            reply_markup=keyboard
        )
        return

    if d.startswith("admin_taral_"):
        if not is_admin(user_id): return
        parts         = d.split("_", 3)
        aralashtirish = parts[2]
        target_id     = int(parts[3])
        if target_id not in user_data_temp:
            user_data_temp[target_id] = {}
        user_data_temp[target_id]["aralashtirish"] = aralashtirish

        temp     = user_data_temp.get(target_id, {})
        savollar = parse_savollar(temp.get("savollar_text", ""))
        vaqt     = temp.get("vaqt", "10 soniya")

        await query.edit_message_text(
            f"🚀 Test yaratilmoqda...\n\n"
            f"📊 {len(savollar)} ta savol\n"
            f"⏱ {vaqt}\n"
            f"🔀 {aralashtirish}"
        )
        set_state(target_id, "admin")

        if ish_ketayapti:
            navbat.append({
                "user_id":       target_id,
                "savollar":      savollar,
                "vaqt":          vaqt,
                "aralashtirish": aralashtirish
            })
        else:
            asyncio.run_coroutine_threadsafe(
                boshlash_quiz(savollar, target_id, vaqt, aralashtirish),
                _telethon_loop
            )
        return

    if d == "admin_back":
        if not is_admin(user_id): return
        await show_admin_panel(update, context)
        return

# ==================== COMMANDS ====================
async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    admins  = get_admins()
    if not admins:
        admins.append(user_id)
        set_admins(admins)
        await update.message.reply_text("✅ Siz birinchi admin sifatida qo'shildingiz!")
    if is_admin(user_id):
        await show_admin_panel(update, context)
    else:
        await update.message.reply_text("❌ Siz admin emassiz!")

async def bot_ishga_tushur():
    global _bot_app, BEPUL_LIMIT

    app = ApplicationBuilder().token(BOT_TOKEN).job_queue(None).build()
    _bot_app = app

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CallbackQueryHandler(tugma_handler))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, xabar_handler))

    await app.initialize()
    await app.start()
    await app.bot.set_my_commands([
        BotCommand("start", "Botni ishga tushirish"),
    ])
    await app.updater.start_polling()
    print("🤖 Bot tayyor!")

async def main():
    global _telethon_loop
    _telethon_loop = asyncio.get_event_loop()
    await telethon_client.start(phone=PHONE)
    print("✅ Telethon ulandi")
    asyncio.ensure_future(bot_ishga_tushur())
    await telethon_client.run_until_disconnected()

with telethon_client:
    telethon_client.loop.run_until_complete(main())