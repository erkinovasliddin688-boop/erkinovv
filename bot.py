import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import BOT_TOKEN, MAX_FILE_SIZE
from utils import detect_platform, extract_url
from downloader import (
    download_youtube,
    download_tiktok,
    download_instagram,
    download_pinterest,
    cleanup_files,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


WELCOME_TEXT = (
    "👋 Salom, {name}!\n\n"
    "🆔 <b>Sizning ma'lumotlaringiz:</b>\n"
    "├ ID: <code>{user_id}</code>\n"
    "├ Username: @{username}\n"
    "└ Ism: {full_name}\n\n"
    "🤖 <b>Men nima qila olaman:</b>\n"
    "▶️ <b>YouTube</b> — video linkini yubor, video + audio (mp3) qilib beraman\n"
    "🎵 <b>TikTok</b> — video linkini yubor, videosini yuboraman\n"
    "📸 <b>Instagram</b> — post, reels yoki story linkini yubor, to'liq yuklab beraman\n"
    "📌 <b>Pinterest</b> — pin linkini yubor, rasmini yuboraman\n\n"
    "Shunchaki linkni menga yuboring! 🚀"
)


@dp.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    text = WELCOME_TEXT.format(
        name=user.first_name or "foydalanuvchi",
        user_id=user.id,
        username=user.username or "yo'q",
        full_name=user.full_name,
    )
    await message.answer(text)


async def _check_size_and_warn(message: Message, path: str) -> bool:
    """Fayl hajmi limitdan oshsa, xabar berib False qaytaradi."""
    size = os.path.getsize(path)
    if size > MAX_FILE_SIZE:
        await message.answer(
            "⚠️ Fayl hajmi 50MB dan katta, Telegram orqali yuborib bo'lmaydi."
        )
        return False
    return True


@dp.message(F.text)
async def handle_link(message: Message):
    text = message.text
    url = extract_url(text)

    if not url:
        await message.answer(
            "🔗 Iltimos, YouTube, TikTok, Instagram yoki Pinterest linkini yuboring."
        )
        return

    platform = detect_platform(url)

    if not platform:
        await message.answer(
            "❌ Bu link tanilmadi. Faqat YouTube, TikTok, Instagram va Pinterest "
            "linklarini qo'llab-quvvatlayman."
        )
        return

    status_msg = await message.answer("⏳ Yuklab olinmoqda, biroz kuting...")

    try:
        if platform == "youtube":
            await process_youtube(message, url)
        elif platform == "tiktok":
            await process_tiktok(message, url)
        elif platform == "instagram":
            await process_instagram(message, url)
        elif platform == "pinterest":
            await process_pinterest(message, url)
    except Exception as e:
        logger.exception(f"Xatolik: {e}")
        await message.answer(
            "❌ Yuklab olishda xatolik yuz berdi. Link to'g'riligini tekshiring "
            "yoki keyinroq qayta urinib ko'ring."
        )
    finally:
        await status_msg.delete()


async def process_youtube(message: Message, url: str):
    data = download_youtube(url)
    video_path = data.get("video")
    audio_path = data.get("audio")

    if video_path and await _check_size_and_warn(message, video_path):
        await message.answer_video(
            FSInputFile(video_path), caption=f"🎬 {data.get('title') or ''}"
        )

    if audio_path and await _check_size_and_warn(message, audio_path):
        await message.answer_audio(
            FSInputFile(audio_path), caption=f"🎵 {data.get('title') or ''}"
        )

    cleanup_files(video_path, audio_path)


async def process_tiktok(message: Message, url: str):
    data = download_tiktok(url)
    video_path = data.get("video")

    if video_path and await _check_size_and_warn(message, video_path):
        await message.answer_video(
            FSInputFile(video_path), caption=f"🎵 {data.get('title') or ''}"
        )

    cleanup_files(video_path)


async def process_instagram(message: Message, url: str):
    # Agar cookies.txt fayli bo'lsa, story va private postlar ham ishlaydi
    cookies_path = os.path.join(os.path.dirname(__file__), "cookies.txt")
    cookies_file = cookies_path if os.path.exists(cookies_path) else None

    data = download_instagram(url, cookies_file=cookies_file)
    files = data.get("files", [])

    if not files:
        await message.answer(
            "❌ Hech narsa topilmadi. Agar bu story bo'lsa, botga login cookie "
            "kerak bo'lishi mumkin (README.md ga qarang)."
        )
        return

    for path in files:
        if not await _check_size_and_warn(message, path):
            continue
        if path.lower().endswith((".mp4", ".mov", ".webm")):
            await message.answer_video(FSInputFile(path))
        else:
            await message.answer_photo(FSInputFile(path))

    cleanup_files(*files)


async def process_pinterest(message: Message, url: str):
    data = download_pinterest(url)
    image_path = data.get("image")

    if not image_path:
        await message.answer("❌ Rasm topilmadi.")
        return

    if await _check_size_and_warn(message, image_path):
        await message.answer_photo(FSInputFile(image_path))

    cleanup_files(image_path)


async def start_health_server():
    """
    AlwaysData (va shunga o'xshash hostinglar) 'User program' turidagi
    saytlar uchun dastur biror portni tinglashini talab qiladi.
    Bot o'zi polling rejimida ishlagani uchun (port kerak emas),
    shunchaki hostingning tekshiruvi o'tishi uchun kichik HTTP server ochamiz.
    Agar PORT muhit o'zgaruvchisi berilmagan bo'lsa (masalan lokal kompyuterda
    ishga tushirilsa), bu server umuman ishga tushmaydi.
    """
    port = os.environ.get("PORT")
    if not port:
        return  # Lokal muhitda (PORT berilmagan) shart emas

    host = os.environ.get("IP", "0.0.0.0")

    from aiohttp import web

    async def handle(request):
        return web.Response(text="Bot ishlab turibdi ✅")

    app = web.Application()
    app.router.add_get("/", handle)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, int(port))
    await site.start()
    logger.info(f"Health-check server {host}:{port} da ishga tushdi")


async def main():
    logger.info("Bot ishga tushdi...")
    await start_health_server()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
