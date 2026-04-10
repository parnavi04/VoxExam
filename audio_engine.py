# audio_engine.py — TTS Rendering + Earcon Playback + Playback Control
# Runs as a dedicated daemon thread consuming app_state.tts_queue.
# ALL audio output goes through here — never play audio from other modules.

import subprocess
import threading
import io
import os
import logging
import numpy as np
import sounddevice as sd
import soundfile as sf

from config import (
    PIPER_EXE, PIPER_VOICE_EN, PIPER_VOICE_MR,
    TTS_SPEED_MIN, TTS_SPEED_MAX, TTS_SPEED_STEP,
    TTS_QUEUE_MAX_SIZE,
    EARCON_QUESTION, EARCON_OPTION, EARCON_TIMER,
    EARCON_GESTURE, EARCON_ERROR,
)
from state import app_state

logger = logging.getLogger(__name__)

# ── Audio lock: ensures only ONE audio stream plays at a time ─────────────────
_audio_lock = threading.Lock()

# ── Fallback TTS flag ─────────────────────────────────────────────────────────
_piper_available = True


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION A — Low-level audio helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _play_array(audio: np.ndarray, samplerate: int) -> None:
    """Play a numpy audio array, blocking until finished."""
    with _audio_lock:
        sd.play(audio, samplerate=samplerate)
        sd.wait()


def play_earcon(earcon_path: str) -> None:
    """Play a WAV earcon synchronously. Silently skips if file missing."""
    if not os.path.isfile(earcon_path):
        logger.warning("Earcon not found: %s", earcon_path)
        return
    try:
        data, sr = sf.read(earcon_path, dtype="float32")
        _play_array(data, sr)
    except Exception as exc:
        logger.error("Earcon playback error: %s", exc)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION B — Piper TTS wrapper
# ═══════════════════════════════════════════════════════════════════════════════

def _piper_render(text: str, language: str, speed: float) -> tuple[np.ndarray, int]:
    """
    Render text to audio using the Piper TTS binary.
    Returns (audio_array_float32, samplerate).
    """
    voice = PIPER_VOICE_EN if language == "en" else PIPER_VOICE_MR
    length_scale = str(round(1.0 / max(speed, 0.1), 3))   # Piper: higher = slower

    # ── FIXED: Clean the text before sending to Piper ──
    # Tesseract leaves raw '\n' newlines inside the sentences.
    # Piper chokes on these and crashes silently. We must flatten the text.
    clean_text = text.replace("\n", " ").replace("\r", " ").strip()
    clean_text = " ".join(clean_text.split())  # Removes accidental double spaces

    cmd = [
        PIPER_EXE,
        "--model", voice,
        "--output_raw",
        "--length_scale", length_scale,
    ]

    result = subprocess.run(
        cmd,
        input=clean_text.encode("utf-8"),
        capture_output=True,
        timeout=30,
    )

    if result.returncode != 0:
        # Added error ignoring just in case Piper spits out weird Windows characters
        err_msg = result.stderr.decode('utf-8', errors='ignore')
        raise RuntimeError(f"Piper error: {err_msg}")

    # Piper --output_raw gives 16-bit PCM @ 22050 Hz mono
    raw = np.frombuffer(result.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    return raw, 22050


def _fallback_tts(text: str) -> None:
    """Use pyttsx3 as a fallback when Piper is unavailable."""
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", int(175 * app_state.tts_speed))
        engine.say(text)
        engine.runAndWait()
    except Exception as exc:
        logger.error("Fallback TTS error: %s", exc)


def render_and_play(text: str, language: str | None = None, speed: float | None = None) -> None:
    """
    Render text via Piper and play it. Falls back to pyttsx3 on failure.
    Blocks until audio finishes.
    """
    global _piper_available
    lang  = language or app_state.current_language
    spd   = speed    or app_state.tts_speed

    if not text.strip():
        return

    if _piper_available:
        try:
            audio, sr = _piper_render(text, lang, spd)
            _play_array(audio, sr)
            return
        except Exception as exc:
            logger.error("Piper TTS failed, switching to fallback: %s", exc)
            _piper_available = False
            play_earcon(EARCON_ERROR)
            _fallback_tts("Piper TTS unavailable. Switching to basic voice.")

    _fallback_tts(text)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION C — TTS queue consumer thread
# ═══════════════════════════════════════════════════════════════════════════════

def audio_engine_thread() -> None:
    """
    Main audio thread. Continuously consumes app_state.tts_queue.
    Each queue item is a dict:
        {"text": str, "language": str, "speed": float, "earcon": str|None}
    """
    logger.info("[AudioEngine] Thread started.")

    while not app_state.stop_event.is_set():
        try:
            item = app_state.tts_queue.get(timeout=0.2)
        except Exception:
            continue  # timeout — loop again

        # ── Block if paused ───────────────────────────────────────────────────
        app_state.pause_event.wait()

        if app_state.stop_event.is_set():
            break

        # ── Play leading earcon if specified ──────────────────────────────────
        if item.get("earcon"):
            play_earcon(item["earcon"])

        # ── Render & play TTS ─────────────────────────────────────────────────
        render_and_play(
            text=item["text"],
            language=item.get("language", app_state.current_language),
            speed=item.get("speed", app_state.tts_speed),
        )

        app_state.tts_queue.task_done()

    logger.info("[AudioEngine] Thread exiting.")


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION D — Public control API (called by gesture_engine / main)
# ═══════════════════════════════════════════════════════════════════════════════

def enqueue(text: str, earcon: str | None = None, priority: bool = False) -> None:
    """Add a TTS item to the queue. Safely prevents infinite growth without wiping active questions."""
    
    # ── FIXED: Do not flush the entire queue on overflow. ──
    # Instead, if the queue gets absurdly large (e.g., stuck), just drop 
    # the single oldest item to make room, rather than destroying the whole block.
    # We use a hardcoded safe limit (50) to easily accommodate the Q + 4 Options burst.
    if app_state.tts_queue.qsize() >= 50:
        try:
            app_state.tts_queue.get_nowait()
            app_state.tts_queue.task_done()
        except Exception:
            pass

    app_state.tts_queue.put({
        "text":     text,
        "language": app_state.current_language,
        "speed":    app_state.tts_speed,
        "earcon":   earcon,
    })

def _flush_queue() -> None:
    """Discard all pending items in the TTS queue."""
    while not app_state.tts_queue.empty():
        try:
            app_state.tts_queue.get_nowait()
            app_state.tts_queue.task_done()
        except Exception:
            break
    logger.debug("[AudioEngine] Queue flushed.")


def pause_tts() -> None:
    with app_state.state_lock:
        app_state.is_paused = True
        app_state.pause_event.clear()
    sd.stop()
    logger.info("[AudioEngine] Paused.")


def resume_tts() -> None:
    with app_state.state_lock:
        app_state.is_paused = False
        app_state.pause_event.set()
    logger.info("[AudioEngine] Resumed.")


def repeat_last() -> None:
    """Re-queue the current question text."""
    text = app_state.current_question_text
    if text:
        enqueue(text, earcon=EARCON_QUESTION)
        logger.info("[AudioEngine] Repeating last question.")


def reread_full() -> None:
    """Re-queue full question + all options."""
    _flush_queue()
    text = app_state.current_question_text
    options = app_state.current_options
    if text:
        enqueue(text, earcon=EARCON_QUESTION)
        for label, opt_text in options:
            enqueue(f"Option {label}: {opt_text}", earcon=EARCON_OPTION)
    logger.info("[AudioEngine] Re-reading full question.")


def speed_up() -> None:
    with app_state.state_lock:
        new_speed = min(app_state.tts_speed + TTS_SPEED_STEP, TTS_SPEED_MAX)
        app_state.tts_speed = new_speed
    enqueue(f"Speed increased to {new_speed:.1f}x.")
    logger.info("[AudioEngine] Speed → %.2f", new_speed)


def speed_down() -> None:
    with app_state.state_lock:
        new_speed = max(app_state.tts_speed - TTS_SPEED_STEP, TTS_SPEED_MIN)
        app_state.tts_speed = new_speed
    enqueue(f"Speed decreased to {new_speed:.1f}x.")
    logger.info("[AudioEngine] Speed → %.2f", new_speed)


def switch_language() -> None:
    with app_state.state_lock:
        if app_state.current_language == "en":
            app_state.current_language = "mr"
            msg = "भाषा बदलली. आता मराठी."   # "Language changed. Now Marathi."
        else:
            app_state.current_language = "en"
            msg = "Language switched to English."
    enqueue(msg)
    logger.info("[AudioEngine] Language → %s", app_state.current_language)


def confirm_answer() -> None:
    """Called by gesture engine on THUMBS_UP — delegate to braille_input confirmation flow."""
    # braille_input listens for this flag
    with app_state.state_lock:
        if app_state.awaiting_answer_confirm:
            app_state.awaiting_answer_confirm = False
            enqueue("Answer confirmed.")
        else:
            enqueue("No answer pending.")
