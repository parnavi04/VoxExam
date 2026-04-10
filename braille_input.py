# braille_input.py — Braille HID Keyboard Decoder
# Braille keyboards present as standard USB HID keyboards.
# They send simultaneous key combinations (chords) for each Braille cell.
# This module listens, decodes, buffers and submits answers.

import time
import threading
import logging

import keyboard   # pip install keyboard  (requires admin on Windows)

from config import BRAILLE_KEY_MAP, BRAILLE_CHORD_WINDOW_MS, EARCON_GESTURE
from state import app_state
from audio_engine import enqueue, play_earcon

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION A — Grade-1 Braille → ASCII/Unicode lookup table
# ═══════════════════════════════════════════════════════════════════════════════
# Dot patterns encoded as frozenset of dot numbers (1-6).
# Only printable Grade-1 entries listed; extend as needed.

_BRAILLE_TABLE: dict[frozenset, str] = {
    # Letters A-J  (dots in first column)
    frozenset({1}):         "a",
    frozenset({1,2}):       "b",
    frozenset({1,4}):       "c",
    frozenset({1,4,5}):     "d",
    frozenset({1,5}):       "e",
    frozenset({1,2,4}):     "f",
    frozenset({1,2,4,5}):   "g",
    frozenset({1,2,5}):     "h",
    frozenset({2,4}):       "i",
    frozenset({2,4,5}):     "j",
    # Letters K-T
    frozenset({1,3}):       "k",
    frozenset({1,2,3}):     "l",
    frozenset({1,3,4}):     "m",
    frozenset({1,3,4,5}):   "n",
    frozenset({1,3,5}):     "o",
    frozenset({1,2,3,4}):   "p",
    frozenset({1,2,3,4,5}): "q",
    frozenset({1,2,3,5}):   "r",
    frozenset({2,3,4}):     "s",
    frozenset({2,3,4,5}):   "t",
    # Letters U-Z
    frozenset({1,3,6}):     "u",
    frozenset({1,2,3,6}):   "v",
    frozenset({2,4,5,6}):   "w",
    frozenset({1,3,4,6}):   "x",
    frozenset({1,3,4,5,6}): "y",
    frozenset({1,3,5,6}):   "z",
    # Common punctuation
    frozenset({2}):         ",",
    frozenset({2,5}):       ":",
    frozenset({2,3}):       ";",
    frozenset({2,5,6}):     ".",
    frozenset({2,3,5}):     "!",
    frozenset({2,3,5,6}):   "?",
    frozenset({3,6}):       "-",
    frozenset({3,5}):       "/",
    # Space (dot 0 = no dots)
    frozenset():            " ",
    # Special commands
    frozenset({1,2,3,4,5,6}): "__SUBMIT__",     # all 6 dots = submit answer
    frozenset({7}):           "__BACKSPACE__",  # dot 7 (extended) = backspace
    frozenset({8}):           "__ENTER__",      # dot 8 = enter/confirm
}


def _dots_to_char(dot_set: frozenset) -> str:
    return _BRAILLE_TABLE.get(dot_set, "?")


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION B — Chord collector
# ═══════════════════════════════════════════════════════════════════════════════

class _ChordCollector:
    """
    Accumulates keypresses within a short time window, then decodes the chord.
    """

    def __init__(self) -> None:
        self._pressed: set[str]  = set()
        self._timer:   threading.Timer | None = None
        self._lock     = threading.Lock()

    def on_key_down(self, event: keyboard.KeyboardEvent) -> None:
        key = event.name.lower()
        if key not in BRAILLE_KEY_MAP:
            return

        with self._lock:
            self._pressed.add(key)
            if self._timer:
                self._timer.cancel()
            # Start/restart the decode window
            self._timer = threading.Timer(
                BRAILLE_CHORD_WINDOW_MS / 1000,
                self._decode_chord
            )
            self._timer.daemon = True
            self._timer.start()

    def _decode_chord(self) -> None:
        with self._lock:
            keys   = set(self._pressed)
            self._pressed.clear()
            self._timer = None

        if not keys:
            return

        dot_set = frozenset(BRAILLE_KEY_MAP[k] for k in keys if k in BRAILLE_KEY_MAP)
        char    = _dots_to_char(dot_set)

        logger.debug("[BrailleInput] Keys=%s  Dots=%s  Char=%r", keys, dot_set, char)
        _handle_char(char)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION C — Character handler
# ═══════════════════════════════════════════════════════════════════════════════

def _handle_char(char: str) -> None:
    if char == "__SUBMIT__":
        _initiate_submission()

    elif char == "__BACKSPACE__":
        with app_state.state_lock:
            if app_state.answer_buffer:
                app_state.answer_buffer = app_state.answer_buffer[:-1]
        enqueue("Deleted.")

    elif char == "__ENTER__":
        _initiate_submission()

    elif char == "?":
        enqueue("Unknown character.")

    else:
        with app_state.state_lock:
            app_state.answer_buffer += char
        enqueue(char)   # echo each letter so student hears it


def _initiate_submission() -> None:
    """Read back the buffer and ask for confirmation."""
    answer = app_state.answer_buffer.strip()
    if not answer:
        enqueue("Answer buffer is empty.")
        return

    with app_state.state_lock:
        app_state.awaiting_answer_confirm = True

    enqueue(f"Your answer is: {answer}. Thumbs up to confirm, or type again to change.")
    logger.info("[BrailleInput] Submission initiated: %r", answer)


def _submit_answer_to_exam() -> None:
    """
    Called after double-confirmation.
    Simulate keyboard input to the exam window using pyautogui.
    """
    import pyautogui

    answer = app_state.answer_buffer.strip()
    if not answer:
        return

    try:
        pyautogui.typewrite(answer, interval=0.05)
        pyautogui.press("enter")
    except Exception as exc:
        logger.error("[BrailleInput] pyautogui error: %s", exc)

    with app_state.state_lock:
        app_state.answer_buffer = ""
        app_state.awaiting_answer_confirm = False

    enqueue("Answer submitted.")
    play_earcon("assets/earcons/question_start.wav")
    logger.info("[BrailleInput] Answer submitted: %r", answer)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION D — Confirmation watcher (listens for thumbs-up from gesture engine)
# ═══════════════════════════════════════════════════════════════════════════════

def _confirmation_watcher_thread() -> None:
    """
    Polls awaiting_answer_confirm. When audio_engine clears the flag
    (after confirm_answer() was called by THUMBS_UP gesture), this
    thread actually submits the answer.
    """
    while not app_state.stop_event.is_set():
        time.sleep(0.2)
        with app_state.state_lock:
            waiting   = app_state.awaiting_answer_confirm
            confirmed = not waiting and bool(app_state.answer_buffer)

        if confirmed:
            # audio_engine.confirm_answer() already cleared the flag —
            # now we do the actual submission
            _submit_answer_to_exam()


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION E — Main Braille input thread
# ═══════════════════════════════════════════════════════════════════════════════

def braille_input_thread() -> None:
    logger.info("[BrailleInput] Thread started.")

    # Start the confirmation watcher as a sub-thread
    watcher = threading.Thread(target=_confirmation_watcher_thread, daemon=True)
    watcher.start()

    collector = _ChordCollector()

    # Register key-down listener for all Braille keys
    for key in BRAILLE_KEY_MAP:
        keyboard.on_press_key(key, collector.on_key_down, suppress=False)

    logger.info("[BrailleInput] Listening for Braille chords on keys: %s",
                list(BRAILLE_KEY_MAP.keys()))

    # Keep thread alive until stop signal
    while not app_state.stop_event.is_set():
        time.sleep(0.5)

    keyboard.unhook_all()
    logger.info("[BrailleInput] Thread exiting.")
