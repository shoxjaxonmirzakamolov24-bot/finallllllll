# Telegram PDF -> Uzbek TXT Translator Bot

Bu bot PDF fayllarni (10 MBgacha) ingliz va rus tillaridan o‘zbek tiliga tarjima qilib, natijani .txt fayl sifatida qaytaradi.

## Asosiy xususiyatlar
- PDF dan matn ajratish (pdfplumber)
- Agar PDF skan qilingan bo‘lsa, OCR bilan fallback (pytesseract + pdf2image)
- Matnni bo‘lib tarjima qilish (Google Cloud Translate misoli)
- Telegram orqali yuklash va natijani .txt qilib qaytarish

## Kerakli muhit o'zgaruvchilari
- TELEGRAM_BOT_TOKEN — Telegram bot token (BotFather orqali oling)
- TRANSLATE_PROVIDER — (ixtiyoriy) `google` (default)
- GOOGLE_APPLICATION_CREDENTIALS — (agar Google Translate ishlatilsa) service account JSON fayli
- MAX_FILE_BYTES — (ixtiyoriy) maksimal fayl hajmi baytlarda (default 10MB)

## O'rnatish
1. Python 3.9+ o'rnating.
2. Tesseract OCR o'rnating agar OCR kerak bo'lsa (Linux/Windows/Mac uchun o‘rnatish yo‘riqnomalari internetda bor).
3. Kerakli paketlarni o‘rnating:
   pip install -r requirements.txt
4. Muhit o'zgaruvchilarni o‘rnating.
5. Botni ishga tushiring:
   python bot.py

## Tarjimon provayderlari
- Bu misolda Google Cloud Translate ishlatilgan. Agar boshqadan (DeepL, OpenAI yoki self-host LibreTranslate) foydalanmoqchi bo‘lsangiz `Translator` sinfini moslab o‘zgartiring.

## Eslatma va takliflar
- Tesseract uchun til paketi (rus, ingliz, o‘zbek) o‘rnatilgan bo‘lishi kerak.
- Katta hujjatlarni (ko‘p betli) tarjima qilish vaqt oladi — hosting va timeoutlarni inobatga oling.
- Sekuriteta: Google service account faylini xavfsiz saqlang, va bot tokenni hech qayerga push qilmang.