import asyncio
import logging
import os
import tempfile
from pathlib import Path

import cv2
import easyocr
import numpy as np
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.types import BotCommand, FSInputFile, Message
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN غير موجود. أضفه إلى ملف .env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()

# تحميل نموذج OCR مرة واحدة عند تشغيل البوت.
# أول تشغيل يحتاج إنترنت لتنزيل النموذج.
reader = easyocr.Reader(["en"], gpu=False)


def remove_text(input_path: str, output_path: str) -> int:
    """اكتشاف النص الإنجليزي ثم إزالته باستخدام OpenCV Inpainting."""
    image = cv2.imread(input_path)
    if image is None:
        raise ValueError("تعذر فتح الصورة أو أن صيغتها غير مدعومة.")

    detections = reader.readtext(image, detail=1, paragraph=False)
    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    detected_count = 0

    for box, text, confidence in detections:
        if confidence < 0.25:
            continue

        points = np.array(box, dtype=np.int32)
        cv2.fillPoly(mask, [points], 255)
        detected_count += 1

    # توسيع القناع قليلاً لتقليل بقايا حواف الحروف.
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.dilate(mask, kernel, iterations=2)

    cleaned = cv2.inpaint(
        image,
        mask,
        inpaintRadius=5,
        flags=cv2.INPAINT_TELEA,
    )

    if not cv2.imwrite(output_path, cleaned):
        raise RuntimeError("فشل حفظ الصورة الناتجة.")

    return detected_count


@router.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "👋 أهلاً بك في Manga Virus Cleaner\n\n"
        "أرسل صورة مانغا أو مانهوا، وسأحاول إزالة الكتابة الإنجليزية "
        "منها وإرجاع الصورة بعد التنظيف.\n\n"
        "⚠️ هذه نسخة أولية وقد لا تنظف الخلفيات المعقدة بشكل مثالي."
    )


@router.message(F.photo | F.document)
async def handle_image(message: Message):
    if message.photo:
        file_id = message.photo[-1].file_id
        filename = "input.jpg"
    else:
        document = message.document
        mime = (document.mime_type or "").lower()

        if not mime.startswith("image/"):
            await message.answer("❌ أرسل ملف صورة فقط.")
            return

        if document.file_size and document.file_size > 15 * 1024 * 1024:
            await message.answer("❌ الحد الأقصى لحجم الصورة هو 15 MB.")
            return

        file_id = document.file_id
        suffix = Path(document.file_name or "image.png").suffix or ".png"
        filename = "input" + suffix

    status = await message.answer("⏳ جاري تنزيل الصورة وتحليل النصوص...")

    try:
        with tempfile.TemporaryDirectory(prefix="manga_virus_cleaner_") as temp_dir:
            input_path = os.path.join(temp_dir, filename)
            output_path = os.path.join(temp_dir, "MangaVirus_Cleaned.png")

            telegram_file = await bot.get_file(file_id)
            await bot.download_file(
                telegram_file.file_path,
                destination=input_path,
            )

            await status.edit_text("🧹 جاري إزالة الكتابة...")
            count = await asyncio.to_thread(
                remove_text,
                input_path,
                output_path,
            )

            await message.answer_document(
                FSInputFile(
                    output_path,
                    filename="MangaVirus_Cleaned.png",
                ),
                caption=(
                    "✅ انتهت معالجة الصورة\n"
                    f"🔎 مناطق النص المكتشفة: {count}\n"
                    "Manga Virus Cleaner"
                ),
            )
            await status.delete()

    except Exception:
        logging.exception("فشل في معالجة الصورة")
        await status.edit_text(
            "❌ تعذرت معالجة الصورة. جرّب صورة أخرى أو راجع سجل التشغيل."
        )


@router.message()
async def fallback(message: Message):
    await message.answer("🖼 أرسل صورة مانغا أو مانهوا حتى أبدأ التنظيف.")


async def main():
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="start", description="بدء البوت"),
    ])
    logging.info("Manga Virus Cleaner is running")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
