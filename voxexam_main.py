# voxexam_main.py — VoxExam Entry Point & Thread Orchestrator
# Run with:  python voxexam_main.py
# Requires: admin/elevated privileges on Windows (for keyboard hook + webcam)

import sys
import logging
import threading
import time

import keyboard   # pip install keyboard

from config import INVIGILATOR_HOTKEY
from state import app_state
from audio_engine import (
    audio_engine_thread,
    enqueue, play_earcon,
    pause_tts, resume_tts,
)
from screen_pipeline  import screen_pipeline_thread
from gesture_engine   import gesture_engine_thread
from braille_input    import braille_input_thread
from exam_timer       import exam_timer_thread

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("VoxExam")

BANNER = r"""
╔══════════════════════════════════════════════╗
║   __   __            ___                     ║
║   \ \ / /___  __  __| __|_ __  __ _ _ __    ║
║    \ V / _ \|\ \/ /| _|\ \/ /  _` | '  \   ║
║     \_/\___/  >  < |___/_/\_\__,_|_|_|_|   ║
║                                              ║
║   Screenless Exam Assistance System v1.0     ║
║   MSCIT — Maharashtra State Certificate IT  ║
╚══════════════════════════════════════════════╝
"""


# ═══════════════════════════════════════════════════════════════════════════════
# Startup helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _warm_up_tesseract() -> None:
    """Run a dummy OCR call so first real call has no cold-start lag."""
    try:
        import pytesseract
        from PIL import Image
        import numpy as np
        pytesseract.pytesseract.tesseract_cmd = __import__("config").TESSERACT_CMD
        dummy = Image.fromarray(np.ones((50, 200), dtype=np.uint8) * 255)
        pytesseract.image_to_string(dummy)
        logger.info("[Main] Tesseract warmed up.")
    except Exception as exc:
        logger.warning("[Main] Tesseract warm-up failed: %s", exc)


def _verify_webcam() -> bool:
    """Check that the webcam opens successfully."""
    try:
        import cv2
        cap = cv2.VideoCapture(__import__("config").WEBCAM_INDEX)
        ok  = cap.isOpened()
        cap.release()
        return ok
    except Exception:
        return False


# ═══════════════════════════════════════════════════════════════════════════════
# Invigilator override
# ═══════════════════════════════════════════════════════════════════════════════

def _invigilator_toggle() -> None:
    """Toggle system pause — registered as a global hotkey."""
    with app_state.state_lock:
        override = app_state.is_override_active

    if not override:
        with app_state.state_lock:
            app_state.is_override_active = True
        pause_tts()
        enqueue("System paused by invigilator.")
        logger.info("[Main] Invigilator override: PAUSED.")
    else:
        with app_state.state_lock:
            app_state.is_override_active = False
        resume_tts()
        enqueue("System resumed.")
        logger.info("[Main] Invigilator override: RESUMED.")


# ═══════════════════════════════════════════════════════════════════════════════
# Main entry point
# ═══════════════════════════════════════════════════════════════════════════════

def main() -> None:
    print(BANNER)

    # ── Pre-flight checks ─────────────────────────────────────────────────────
    logger.info("[Main] Running pre-flight checks...")

    _warm_up_tesseract()

    if not _verify_webcam():
        logger.warning("[Main] Webcam not detected. Gesture control will be unavailable.")
    else:
        logger.info("[Main] Webcam OK.")

    # ── Register invigilator hotkey ───────────────────────────────────────────
    keyboard.add_hotkey(INVIGILATOR_HOTKEY, _invigilator_toggle)
    logger.info("[Main] Invigilator hotkey registered: %s", INVIGILATOR_HOTKEY)

    # ── Start threads ─────────────────────────────────────────────────────────
    threads = [
        threading.Thread(target=audio_engine_thread,  name="AudioEngine",   daemon=True),
        threading.Thread(target=screen_pipeline_thread, name="ScreenPipeline", daemon=True),
        threading.Thread(target=gesture_engine_thread, name="GestureEngine",  daemon=True),
        threading.Thread(target=braille_input_thread,  name="BrailleInput",   daemon=True),
        threading.Thread(target=exam_timer_thread,     name="ExamTimer",      daemon=True),
    ]

    for t in threads:
        t.start()
        logger.info("[Main] Started thread: %s", t.name)

    # ── Announce ready ────────────────────────────────────────────────────────
    time.sleep(1.0)   # give AudioEngine thread time to spin up
    with app_state.state_lock:
        app_state.is_exam_active = True

    enqueue(
        "VoxExam ready. Exam mode is now active. "
        "Raise your open palm to pause at any time. "
        "Show a closed fist to resume. "
        "Good luck!"
    )
    logger.info("[Main] Exam session started.")

    # ── Keep main thread alive ────────────────────────────────────────────────
    try:
        while not app_state.stop_event.is_set():
            time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("[Main] KeyboardInterrupt received.")

    # ── Graceful shutdown ─────────────────────────────────────────────────────
    logger.info("[Main] Shutting down...")
    enqueue("Exam session ended. Thank you.")
    time.sleep(3)   # let final TTS drain

    app_state.stop_event.set()

    for t in threads:
        t.join(timeout=2.0)
        if t.is_alive():
            logger.warning("[Main] Thread %s did not exit cleanly.", t.name)

    # Clear session data from memory
    with app_state.state_lock:
        app_state.answer_buffer         = ""
        app_state.current_question_text = ""
        app_state.current_options       = []
        app_state.last_ocr_text         = ""

    logger.info("[Main] VoxExam exited cleanly.")
    sys.exit(0)


if __name__ == "__main__":
    main()
