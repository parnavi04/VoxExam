# screen_pipeline.py — Screenshot → OCR → MCQ Parser → TTS Queue
# Runs as a dedicated daemon thread.

import time
import logging
import difflib

import mss
import pytesseract
from PIL import Image, ImageFilter

from config import (
    SCREENSHOT_INTERVAL_MS,
    OCR_CONFIDENCE_THRESHOLD,
    OCR_RETRY_DELAY_MS,
    OCR_RETRY_MAX_ATTEMPTS,
    OCR_SCALE_THRESHOLD_PX,
    OCR_SCALE_FACTOR,
    OCR_BINARIZE_THRESHOLD,
    OCR_MIN_TEXT_LENGTH,
    TESSERACT_CMD,
    TESSERACT_LANG_EN,
    TESSERACT_LANG_MR,
    EARCON_QUESTION,
    EARCON_OPTION,
    EARCON_ERROR,
)
from state import app_state
from mcq_parser import parse_mcq
from audio_engine import enqueue, play_earcon

logger = logging.getLogger(__name__)

# Point pytesseract at the Windows Tesseract binary
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION A — Image capture
# ═══════════════════════════════════════════════════════════════════════════════

def _capture_screen() -> Image.Image:
    """Capture the primary monitor and return a PIL Image."""
    with mss.mss() as sct:
        monitor = sct.monitors[1]   # monitor[0] is "all monitors" aggregate
        raw = sct.grab(monitor)
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION B — Image preprocessing (improves OCR accuracy)
# ═══════════════════════════════════════════════════════════════════════════════

def _preprocess(img: Image.Image) -> Image.Image:
    """
    Grayscale → sharpen → optional 2x upscale → binarize.
    Better preprocessing = higher Tesseract confidence.
    """
    img = img.convert("L")                      # grayscale
    img = img.filter(ImageFilter.SHARPEN)

    if img.width < OCR_SCALE_THRESHOLD_PX:
        new_w = img.width  * OCR_SCALE_FACTOR
        new_h = img.height * OCR_SCALE_FACTOR
        img = img.resize((new_w, new_h), Image.LANCZOS)

    # Binary threshold
    img = img.point(lambda px: 0 if px < OCR_BINARIZE_THRESHOLD else 255, "L")
    return img


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION C — OCR with confidence check & retry
# ═══════════════════════════════════════════════════════════════════════════════

def _ocr_with_confidence(img: Image.Image) -> tuple[str, float]:
    """
    Run Tesseract and compute average per-word confidence.
    Reconstructs newlines properly using Tesseract line data.
    """
    lang = TESSERACT_LANG_EN if app_state.current_language == "en" else TESSERACT_LANG_MR

    data = pytesseract.image_to_data(
        img, 
        lang=lang, 
        config='--psm 6', 
        output_type=pytesseract.Output.DICT
    )
    
    lines = []
    current_line = []
    last_line_num = -1
    confidences = []

    # Iterate through extracted text blocks and reconstruct proper lines
    for i, w in enumerate(data["text"]):
        word = w.strip()
        if word:
            line_num = data["line_num"][i]
            conf = data["conf"][i]
            
            if conf != -1:
                confidences.append(conf)

            if line_num != last_line_num:
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = []
                last_line_num = line_num
            
            current_line.append(word)

    if current_line:
        lines.append(" ".join(current_line))

    text = "\n".join(lines)
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return text, avg_conf


def _run_ocr(img: Image.Image) -> tuple[str, float] | None:
    """
    Attempt OCR up to OCR_RETRY_MAX_ATTEMPTS times.
    Returns (text, confidence) or None on persistent failure.
    """
    for attempt in range(1, OCR_RETRY_MAX_ATTEMPTS + 1):
        text, conf = _ocr_with_confidence(img)
        if conf >= OCR_CONFIDENCE_THRESHOLD:
            with app_state.state_lock:
                app_state.ocr_confidence = conf
            return text, conf
        logger.debug("OCR attempt %d: conf=%.1f < threshold", attempt, conf)
        time.sleep(OCR_RETRY_DELAY_MS / 1000)

    return None


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION D — Change detection
# ═══════════════════════════════════════════════════════════════════════════════

def _is_new_content(new_text: str) -> bool:
    """Return True if new_text differs enough from the last OCR result."""
    ratio = difflib.SequenceMatcher(None, app_state.last_ocr_text, new_text).ratio()
    return ratio < 0.90


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION E — Main pipeline thread
# ═══════════════════════════════════════════════════════════════════════════════

def screen_pipeline_thread() -> None:
    logger.info("[ScreenPipeline] Thread started.")

    while not app_state.stop_event.is_set():
        time.sleep(SCREENSHOT_INTERVAL_MS / 1000)

        if not app_state.is_exam_active:
            continue

        # 1. Capture
        try:
            raw_img = _capture_screen()
        except Exception as exc:
            logger.error("[ScreenPipeline] Capture error: %s", exc)
            continue

        # 2. Preprocess
        processed = _preprocess(raw_img)

        # 3. OCR
        result = _run_ocr(processed)
        if result is None:
            logger.warning("[ScreenPipeline] Persistent low confidence — skipping.")
            enqueue("Screen content unclear. Please adjust the display.", earcon=EARCON_ERROR)
            continue

        ocr_text, confidence = result

        # 4. Minimum text length guard (loading spinners, etc.)
        if len(ocr_text.strip()) < OCR_MIN_TEXT_LENGTH:
            logger.debug("[ScreenPipeline] Text too short (%d chars), skipping.", len(ocr_text))
            continue

        # 5. Change detection
        if not _is_new_content(ocr_text):
            continue

        with app_state.state_lock:
            app_state.last_ocr_text = ocr_text

        # 6. Parse MCQ
        parsed = parse_mcq(ocr_text)

        # ─── DEBUG PRINTS ADDED HERE ─────────────────────────────────
        print("\n" + "═"*60)
        print("========== RAW TESSERACT TEXT ==========")
        print(ocr_text)
        print("========== PARSED DICTIONARY ==========")
        print(parsed)
        print("═"*60 + "\n")
        # ─────────────────────────────────────────────────────────────

        q_num  = parsed.get("question_number")

        # 7. Duplicate question guard
        if q_num is not None and q_num == app_state.last_question_number:
            logger.debug("[ScreenPipeline] Same question #%d, skipping.", q_num)
            continue

        if q_num is not None:
            with app_state.state_lock:
                app_state.last_question_number = q_num

        # 8. Update shared state
        options_list = list(parsed["options"].items())   # [("A", "text"), ...]
        with app_state.state_lock:
            app_state.current_question_text = parsed["question_text"]
            app_state.current_options       = options_list

        # 9. Build TTS script
        _enqueue_question(q_num, parsed["question_text"], options_list)

        logger.info("[ScreenPipeline] New content queued — Q#%s, conf=%.1f", q_num, confidence)


def _enqueue_question(
    q_num: int | None,
    question_text: str,
    options: list[tuple[str, str]],
) -> None:
    """Build and enqueue the full TTS script for a question."""
    header = f"Question {q_num}. " if q_num else ""
    enqueue(header + question_text, earcon=EARCON_QUESTION)

    for label, opt_text in options:
        enqueue(f"Option {label}: {opt_text}", earcon=EARCON_OPTION)