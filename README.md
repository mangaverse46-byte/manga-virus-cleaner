# Manga Virus Cleaner

بوت Telegram بلغة Python لإزالة النصوص المكتشفة من صور المانغا والمانهوا باستخدام EasyOCR وOpenCV Inpainting.

## المميزات
- استقبال الصور من Telegram.
- اكتشاف النص الإنجليزي بواسطة EasyOCR.
- إزالة مناطق النص باستخدام OpenCV Inpainting.
- معالجة الصورة محلياً دون خدمة ترجمة أو API خارجي.

## المتطلبات
- Python 3.10 أو أحدث.
- اتصال إنترنت عند أول تشغيل لتنزيل نموذج EasyOCR.
- ذاكرة RAM مناسبة؛ تحميل OCR أول مرة قد يستغرق بعض الوقت.

## التثبيت والتشغيل

أنشئ بيئة افتراضية وثبّت المتطلبات:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

افتح ملف `.env` وضع توكن البوت:

```env
BOT_TOKEN=YOUR_TELEGRAM_BOT_TOKEN
```

شغّل البوت:

```bash
python bot.py
```

## ملاحظات مهمة
- هذه نسخة أولية؛ تكتشف النصوص الإنجليزية في الصورة كلها، وليس داخل الفقاعات فقط.
- Inpainting قد يترك آثاراً عند وجود رسومات أو تفاصيل معقدة خلف النص.
- لا يترجم النص؛ وظيفته الحالية إزالة النص المكتشف فقط.
- لا تضع توكن Telegram داخل GitHub. استخدم ملف `.env` محلياً.
