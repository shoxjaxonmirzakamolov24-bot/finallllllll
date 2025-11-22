#!/usr/bin/env python3
"""
Telegram bot: translate PDF (EN, RU -> UZ) and return TXT.
Uses googletrans (no API key required).

Fixes included:
- Safe cleanup of temp files (avoid UnboundLocalError).
- Fallback to original chunk if googletrans fails for a chunk.
- Clearer log messages and user feedback.
- Slightly smaller translation chunk size to reduce googletrans failures.
- Added basic poppler/tesseract notes in README.
"""
import os
import asyncio
import logging
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import List, Optional

import pdfplumber
from pdf2image import convert_from_path
import pytesseract

from telegram import Update, InputFile
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

# googletrans is a free (unofficial) client for Google Translate web API
try:
    from googletrans import Translator as GoogleTranslator
    GTRAN_AVAILABLE = True
except Exception:
    GTRAN_AVAILABLE = False

# --- Configuration (from env) ---
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")  # required
MAX_FILE_BYTES = int(os.environ.get("MAX_FILE_BYTES", 10 * 1024 * 1024))  # 10 MB default
TARGET_LANG = "uz"  # translate to Uzbek

# PDF->image conversion settings (pdf2image uses poppler; ensure it's installed)
PDF_DPI = int(os.environ.get("PDF_DPI", 200))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# --- Translator wrapper (uses googletrans, no API key needed) ---
class Translator:
    def __init__(self):
        if not GTRAN_AVAILABLE:
            raise RuntimeError("googletrans kutubxonasi o'rnatilmagan. pip install googletrans==4.0.0-rc1")
        self.client = GoogleTranslator()

    def translate_chunks(self, chunks: List[str], target: str = TARGET_LANG) -> List[str]:
        out = []
        for idx, c in enumerate(chunks):
            if not c:
                out.append("")
                continue
            try:
                # googletrans can occasionally fail on very long strings; we've chunked earlier.
                resp = self.client.translate(c, dest=target)
                translated = getattr(resp, "text", "") or ""
                if not translated:
                    # fallback to original chunk if translation empty
                    logger.warning("Empty translation for chunk %s, using original as fallback.", idx)
                    out.append(c)
                else:
                    out.append(translated)
            except Exception as e:
                logger.exception("googletrans translation error on chunk %s: %s", idx, e)
                # Fallback: return original chunk so we don't lose data
                out.append(c)
        return out


# --- Utility functions ---
def chunk_text_by_chars(text: str, max_chars: int = 3000) -> List[str]:
    """Simple chunker by characters that tries to split on newlines or spaces."""
    if not text:
        return []
    chunks = []
    idx = 0
    L = len(text)
    while idx < L:
        end = min(idx + max_chars, L)
        # try to break at last newline or space before end
        split_at = text.rfind("\n", idx, end)
        if split_at <= idx:
            split_at = text.rfind(" ", idx, end)
        if split_at <= idx:
            split_at = end
        chunk = text[idx:split_at].strip()
        if chunk:
            chunks.append(chunk)
        idx = split_at
    return chunks


def extract_text_from_pdf(path: str) -> str:
    """Extract text with pdfplumber. If none present, return empty string."""
    text_parts = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                try:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
                except Exception:
                    # continue on page-level errors
                    logger.exception("Error extracting text from a page.")
    except Exception as e:
        logger.exception("pdfplumber failed: %s", e)
    return "\n".join(text_parts).strip()


def ocr_pdf_to_text(path: str) -> str:
    """OCR every page using pdf2image + pytesseract."""
    text_parts = []
    try:
        images = convert_from_path(path, dpi=PDF_DPI)
        for i, img in enumerate(images):
            try:
                # Ensure Tesseract has the languages installed you need (rus, eng, uzb)
                txt = pytesseract.image_to_string(img, lang="rus+eng+uzb")
                if txt:
                    text_parts.append(txt)
            except Exception:
                logger.exception("Tesseract OCR failed on page %s", i)
    except Exception as e:
        logger.exception("OCR conversion failed: %s", e)
    return "\n".join(text_parts).strip()


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salom! Men PDF fayllarni ingliz va rus tillaridan o‘zbek tiliga tarjima qilaman.\n"
        "Fayl hajmi 10 MBgacha bo‘lishi kerak. PDF yuboring."
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("PDF yuboring, men uni matnga aylantirib tarjima qilib qaytaraman (.txt).")


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    if not doc:
        await update.message.reply_text("Iltimos, PDF fayl yuboring.")
        return

    if not doc.file_name.lower().endswith(".pdf"):
        await update.message.reply_text("Faqat .pdf fayllarini qabul qilaman.")
        return

    if doc.file_size and doc.file_size > MAX_FILE_BYTES:
        await update.message.reply_text(f"Fayl hajmi juda katta. Maksimum {MAX_FILE_BYTES} baytgacha ruxsat etiladi.")
        return

    await update.message.reply_text("Fayl qabul qilindi. Yuklanmoqda va tahlil qilinmoqda...")

    tf_path: Optional[str] = None
    out_path: Optional[str] = None

    try:
        tf = NamedTemporaryFile(delete=False, suffix=".pdf")
        file_obj = await context.bot.get_file(doc.file_id)
        # download_to_drive is async in PTB v20
        await file_obj.download_to_drive(custom_path=tf.name)
        tf_path = tf.name
        tf.close()
        logger.info("Downloaded file to %s", tf_path)
    except Exception as e:
        logger.exception("Download failed: %s", e)
        await update.message.reply_text("Faylni yuklashda xatolik yuz berdi.")
        # cleanup if partial file exists
        if tf_path:
            Path(tf_path).unlink(missing_ok=True)
        return

    # Extract text
    extracted = extract_text_from_pdf(tf_path)
    if not extracted:
        await update.message.reply_text("To‘g‘ridan-to‘g‘ri matn topilmadi. OCR bajarilmoqda (agar skan qilingan bo‘lsa)...")
        extracted = ocr_pdf_to_text(tf_path)

    if not extracted:
        await update.message.reply_text("Matnni ajratib bo‘lmadi (bo‘sh yoki noto‘g‘ri format).")
        Path(tf_path).unlink(missing_ok=True)
        return

    # Prepare translator
    try:
        translator = Translator()
    except Exception as e:
        logger.exception("Translator init failed: %s", e)
        await update.message.reply_text(
            "Tarjima servisini ishga tushirib bo‘lmadi. Server konfiguratsiyasini tekshiring (googletrans o'rnatilganligini tekshiring)."
        )
        Path(tf_path).unlink(missing_ok=True)
        return

    # Chunk and translate
    await update.message.reply_text("Tarjima ishlari boshlanmoqda...")
    chunks = chunk_text_by_chars(extracted, max_chars=3000)
    translated_parts = []
    try:
        loop = asyncio.get_running_loop()
        translated_parts = await loop.run_in_executor(None, translator.translate_chunks, chunks, TARGET_LANG)
    except Exception as e:
        logger.exception("Translation failed: %s", e)
        await update.message.reply_text("Tarjima paytida xatolik yuz berdi.")
        Path(tf_path).unlink(missing_ok=True)
        return

    final_text = "\n\n".join([p for p in translated_parts if p]).strip()
    if not final_text:
        await update.message.reply_text("Tarjima natijasi bo‘sh chiqdi.")
        Path(tf_path).unlink(missing_ok=True)
        return

    # Save and send
    try:
        out_tf = NamedTemporaryFile(delete=False, suffix=".txt", mode="w", encoding="utf-8")
        out_tf.write(final_text)
        out_tf.flush()
        out_path = out_tf.name
        out_tf.close()

        await update.message.reply_text("Tarjima yakunlandi. Natija fayl sifatida yuborilmoqda...")
        await update.message.reply_document(document=InputFile(out_path), filename=(doc.file_name.rsplit(".", 1)[0] + "_uz.txt"))
    except Exception as e:
        logger.exception("Send result failed: %s", e)
        await update.message.reply_text("Natijani yuborishda xatolik yuz berdi.")
    finally:
        # safe cleanup
        if tf_path:
            Path(tf_path).unlink(missing_ok=True)
        if out_path:
            Path(out_path).unlink(missing_ok=True)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN muhit o'zgaruvchisi o'rnatilmagan.")

    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    logger.info("Bot ishga tushdi...")
    app.run_polling()


if __name__ == "__main__":
    main()