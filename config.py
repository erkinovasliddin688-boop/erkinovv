import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError(
        "BOT_TOKEN topilmadi! .env faylida BOT_TOKEN=... qiymatini kiriting."
    )

# Vaqtinchalik fayllar saqlanadigan papka
DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Telegram Bot API orqali yuborish mumkin bo'lgan max fayl hajmi (baytlarda)
# Oddiy Bot API bilan 50MB dan katta fayl yuborib bo'lmaydi
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
