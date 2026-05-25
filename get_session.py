from telethon.sync import TelegramClient
from telethon.sessions import StringSession

# API_ID   = 39784972        # my.telegram.org dan olgan
# API_HASH = 'e80197d1e000c95e12ee141d38871eff'    # my.telegram.org dan olgan

API_ID    = 25772687
API_HASH  = 'eec5dd5c6709ff3dfb469042e441c514'
# PHONE     = '+998907544475'
# BOT_TOKEN = '8267979230:AAHms3VkVezwRbUM_UX_mtT5-VtYHOyqcbU'

with TelegramClient(StringSession(), API_ID, API_HASH) as client:
    print()
    print(client.session.save())
    print()