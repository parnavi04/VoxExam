# exam_timer.py — Exam Timer Thread + Audio Alerts
# Uses time.monotonic() for drift-free elapsed tracking.

import time
import logging

from config import (
    EXAM_DURATION_MINUTES,
    TIMER_ALERT_MINUTES,
    TIMER_CHECK_INTERVAL_S,
    EARCON_TIMER,
)
from state import app_state
from audio_engine import enqueue, play_earcon

logger = logging.getLogger(__name__)


def exam_timer_thread() -> None:
    logger.info("[ExamTimer] Thread started. Duration: %d min.", EXAM_DURATION_MINUTES)

    start_time      = time.monotonic()
    total_seconds   = app_state.exam_duration_minutes * 60
    fired_alerts: set[int] = set()   # tracks which minute-marks already alerted

    while not app_state.stop_event.is_set():
        now     = time.monotonic()
        elapsed = now - start_time
        remaining_s = total_seconds - elapsed
        remaining_m = remaining_s / 60

        # Update shared state
        with app_state.state_lock:
            app_state.elapsed_seconds = int(elapsed)

        # ── Fire threshold alerts ─────────────────────────────────────────────
        for alert_m in TIMER_ALERT_MINUTES:
            if alert_m in fired_alerts:
                continue
            # Fire when remaining drops to within 30s of the threshold
            if remaining_m <= alert_m + 0.5 and remaining_m > alert_m - 0.5:
                _fire_alert(alert_m)
                fired_alerts.add(alert_m)

        # ── Time's up ─────────────────────────────────────────────────────────
        if remaining_s <= 0:
            _time_up()
            break

        time.sleep(TIMER_CHECK_INTERVAL_S)

    logger.info("[ExamTimer] Thread exiting.")


def _fire_alert(minutes_remaining: int) -> None:
    play_earcon(EARCON_TIMER)
    if minutes_remaining == 5:
        msg = (
            f"{minutes_remaining} minutes remaining. "
            "Please review your answers."
        )
    else:
        msg = f"{minutes_remaining} minutes remaining."
    enqueue(msg)
    logger.info("[ExamTimer] Alert fired: %d min remaining.", minutes_remaining)


def _time_up() -> None:
    play_earcon(EARCON_TIMER)
    enqueue("Time is up. Your exam will now be submitted.")
    logger.info("[ExamTimer] Time up.")
    # Give the TTS queue a moment to drain before stopping
    time.sleep(5)
    app_state.stop_event.set()
