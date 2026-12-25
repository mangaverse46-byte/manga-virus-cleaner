import asyncio
import logging
import os
import tempfile
from pathlib import Path

import cv2
import easyocr
import fitz
import numpy as np
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.types import BotCommand, FSInputFile, Message
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN غير موجود. أضفه إلى ملف .env")

MAX_IMAGE_SIZE = 15 * 1024 * 1024
MAX_PDF_SIZE = 20 * 1024 * 1024
MAX_PDF_PAGES = 30
MAX_OUTPUT_SIZE = 45 * 1024 * 1024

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


async def clean_pdf(input_path: str, output_path: str, status: Message) -> tuple[int, int]:
    """تنظيف صفحات PDF صفحةً صفحة ثم تجميعها في ملف PDF جديد."""
    source_pdf = fitz.open(input_path)
    output_pdf = fitz.open()
    total_pages = len(source_pdf)
    total_detections = 0

    try:
        if total_pages == 0:
            raise ValueError("ملف PDF لا يحتوي على صفحات.")
        if total_pages > MAX_PDF_PAGES:
            raise ValueError(
                f"عدد الصفحات {total_pages}، والحد المسموح {MAX_PDF_PAGES} صفحة."
            )

        for index, page in enumerate(source_pdf):
            page_path = os.path.join(os.path.dirname(output_path), f"page_{index + 1}.png")
            cleaned_path = os.path.join(
                os.path.dirname(output_path), f"cleaned_{index + 1}.png"
            )

            # دقة 1.5x توازن بين وضوح النص واستهلاك الذاكرة.
            pixmap = page.get_pixmap(
                matrix=fitz.Matrix(1.5, 1.5),
                alpha=False,
            )
            pixmap.save(page_path)

            count = await asyncio.to_thread(
                remove_text,
                page_path,
                cleaned_path,
            )
            total_detections += count

            output_page = output_pdf.new_page(
                width=page.rect.width,
                height=page.rect.height,
            )
            output_page.insert_image(
                output_page.rect,
                filename=cleaned_path,
            )

            await status.edit_text(
                f"🧹 تنظيف ملف PDF...\n"
                f"📄 الصفحات: {index + 1}/{total_pages}\n"
                f"🔎 النصوص المكتشفة: {total_detections}"
            )

            os.remove(page_path)
            os.remove(cleaned_path)

        output_pdf.save(output_path, garbage=4, deflate=True)
        return total_pages, total_detections
    finally:
        source_pdf.close()
        output_pdf.close()


@router.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "👋 أهلاً بك في Manga Virus Cleaner\n\n"
        "أرسل صورة مانغا أو مانهوا، أو ملف PDF يحتوي على صفحات مانغا.\n"
        "سأحاول إزالة الكتابة الإنجليزية وإرجاع الصورة أو PDF بعد التنظيف.\n\n"
        f"📄 حد PDF: {MAX_PDF_PAGES} صفحة و20 MB.\n"
        "⚠️ هذه نسخة أولية وقد لا تنظف الخلفيات المعقدة بشكل مثالي."
    )


@router.message(F.photo | F.document)
async def handle_media(message: Message):
    is_pdf = False

    if message.photo:
        file_id = message.photo[-1].file_id
        filename = "input.jpg"
        output_name = "MangaVirus_Cleaned.png"
    else:
        document = message.document
        mime = (document.mime_type or "").lower()
        original_name = document.file_name or "upload"
        suffix = Path(original_name).suffix.lower()
        is_pdf = mime == "application/pdf" or suffix == ".pdf"

        if is_pdf:
            if document.file_size and document.file_size > MAX_PDF_SIZE:
                await message.answer("❌ الحد الأقصى لحجم PDF هو 20 MB.")
                return
            filename = "input.pdf"
            output_name = "MangaVirus_Cleaned.pdf"
        elif mime.startswith("image/"):
            if document.file_size and document.file_size > MAX_IMAGE_SIZE:
                await message.answer("❌ الحد الأقصى لحجم الصورة هو 15 MB.")
                return
            filename = "input" + (suffix or ".png")
            output_name = "MangaVirus_Cleaned.png"
        else:
            await message.answer("❌ أرسل صورة أو ملف PDF فقط.")
            return

        file_id = document.file_id

    status = await message.answer(
        "⏳ جاري تنزيل ملف PDF..." if is_pdf else "⏳ جاري تنزيل الصورة..."
    )

    try:
        with tempfile.TemporaryDirectory(prefix="manga_virus_cleaner_") as temp_dir:
            input_path = os.path.join(temp_dir, filename)
            output_path = os.path.join(temp_dir, output_name)

            telegram_file = await bot.get_file(file_id)
            await bot.download_file(
                telegram_file.file_path,
                destination=input_path,
            )

            if is_pdf:
                pages, count = await clean_pdf(input_path, output_path, status)
                if os.path.getsize(output_path) > MAX_OUTPUT_SIZE:
                    raise ValueError(
                        "حجم PDF الناتج تجاوز 45 MB. جرّب ملفاً بعدد صفحات أقل."
                    )

                await message.answer_document(
                    FSInputFile(output_path, filename=output_name),
                    caption=(
                        "✅ انتهى تنظيف ملف PDF\n"
                        f"📄 عدد الصفحات: {pages}\n"
                        f"🔎 مناطق النص المكتشفة: {count}\n"
                        "Manga Virus Cleaner"
                    ),
                )
            else:
                await status.edit_text("🧹 جاري إزالة الكتابة...")
                count = await asyncio.to_thread(
                    remove_text,
                    input_path,
                    output_path,
                )
                await message.answer_document(
                    FSInputFile(output_path, filename=output_name),
                    caption=(
                        "✅ انتهت معالجة الصورة\n"
                        f"🔎 مناطق النص المكتشفة: {count}\n"
                        "Manga Virus Cleaner"
                    ),
                )

            await status.delete()

    except Exception as error:
        logging.exception("فشل في معالجة الملف")
        error_text = str(error)
        if isinstance(error, ValueError):
            await status.edit_text(f"❌ {error_text}")
        else:
            await status.edit_text(
                "❌ تعذرت معالجة الملف. تأكد أنه PDF أو صورة سليمة، "
                "ثم حاول مرة أخرى."
            )


@router.message()
async def fallback(message: Message):
    await message.answer("📄 أرسل صورة أو ملف PDF حتى أبدأ التنظيف.")


async def main():
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="start", description="بدء البوت"),
    ])
    logging.info("Manga Virus Cleaner is running")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
