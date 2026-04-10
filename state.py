# state.py — VoxExam Shared Application State
# Instantiated ONCE in this module and imported everywhere.
# All threads read/write through this single object.
# Always acquire state_lock before modifying fields.

from dataclasses import dataclass, field
from threading import Event, Lock
import queue


@dataclass
class AppState:
    # ── Playback control ──────────────────────────────────────────────────────
    is_paused: bool = False
    tts_speed: float = 1.0          # Range: 0.5 → 2.0
    current_language: str = "en"    # "en" | "mr"

    # ── Current content ───────────────────────────────────────────────────────
    current_question_text: str = ""
    current_options: list = field(default_factory=list)
    last_ocr_text: str = ""
    ocr_confidence: float = 0.0
    last_question_number: int = -1  # prevents re-reading same question

    # ── Session ───────────────────────────────────────────────────────────────
    exam_duration_minutes: int = 90
    elapsed_seconds: int = 0
    is_exam_active: bool = False
    is_override_active: bool = False

    # ── Thread coordination ───────────────────────────────────────────────────
    tts_queue: queue.Queue = field(default_factory=queue.Queue)
    stop_event: Event = field(default_factory=Event)
    # pause_event: cleared = paused, set = playing
    pause_event: Event = field(default_factory=lambda: _make_set_event())
    state_lock: Lock = field(default_factory=Lock)

    # ── Answer buffer (Braille input) ─────────────────────────────────────────
    answer_buffer: str = ""
    awaiting_answer_confirm: bool = False


def _make_set_event() -> Event:
    """Returns an Event that starts in the 'set' (unblocked) state."""
    e = Event()
    e.set()
    return e


# ── Singleton ─────────────────────────────────────────────────────────────────
# Import this in every module:  from state import app_state
app_state = AppState()
