# gesture_engine.py — Webcam → MediaPipe → Gesture Classifier → Commands
# Runs as a dedicated daemon thread.

import time
import logging
import math
from collections import deque

import cv2
import mediapipe as mp
import numpy as np

from config import (
    WEBCAM_INDEX, WEBCAM_WIDTH, WEBCAM_HEIGHT, WEBCAM_FPS,
    GESTURE_HOLD_DURATION_S, GESTURE_COOLDOWN_S,
    GESTURE_HISTORY_FRAMES, GESTURE_WAVE_FRAMES, GESTURE_CIRCLE_FRAMES,
    NO_HAND_TIMEOUT_S,
    EARCON_GESTURE,
)
from state import app_state
import audio_engine as ae

logger = logging.getLogger(__name__)

# ── MediaPipe landmark indices ─────────────────────────────────────────────────
# Fingertip landmarks
TIP   = {"thumb": 4, "index": 8, "middle": 12, "ring": 16, "pinky": 20}
# MCP (knuckle) landmarks
MCP   = {"thumb": 2, "index": 5, "middle": 9,  "ring": 13, "pinky": 17}
# PIP landmarks (for fist detection)
PIP   = {"index": 6, "middle": 10, "ring": 14, "pinky": 18}
WRIST = 0


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION A — Gesture classifier
# ═══════════════════════════════════════════════════════════════════════════════

def _lm(landmarks, idx) -> tuple[float, float]:
    """Return (x, y) of landmark at index. y increases downward."""
    p = landmarks.landmark[idx]
    return p.x, p.y


def _is_finger_extended(landmarks, finger: str) -> bool:
    """True if fingertip is above (lower y) its MCP joint."""
    _, tip_y = _lm(landmarks, TIP[finger])
    _, mcp_y = _lm(landmarks, MCP[finger])
    return tip_y < mcp_y


def _is_finger_curled(landmarks, finger: str) -> bool:
    """True if fingertip is below (higher y) its PIP joint — finger curled."""
    if finger not in PIP:
        return False
    _, tip_y = _lm(landmarks, TIP[finger])
    _, pip_y = _lm(landmarks, PIP[finger])
    return tip_y > pip_y


def classify_gesture(landmarks, history: deque) -> str:
    """
    Classify current landmarks + position history into a gesture string.
    Returns one of: OPEN_PALM, CLOSED_FIST, INDEX_SWIPE_RIGHT,
                    TWO_FINGERS_UP, TWO_FINGERS_DOWN, THUMBS_UP,
                    CIRCLE_MOTION, HAND_WAVE, NONE
    """
    ext = {f: _is_finger_extended(landmarks, f) for f in TIP}
    curl = {f: _is_finger_curled(landmarks, f) for f in PIP}

    # ── OPEN_PALM: all 5 fingers extended ────────────────────────────────────
    if all(ext.values()):
        return "OPEN_PALM"

    # ── CLOSED_FIST: all non-thumb fingers curled ─────────────────────────────
    if all(curl[f] for f in ["index", "middle", "ring", "pinky"]):
        # thumb can be either
        return "CLOSED_FIST"

    # ── THUMBS_UP: thumb up, all others curled ────────────────────────────────
    _, thumb_tip_y = _lm(landmarks, TIP["thumb"])
    _, thumb_mcp_y = _lm(landmarks, MCP["thumb"])
    thumb_up = thumb_tip_y < thumb_mcp_y
    others_curled = all(curl[f] for f in ["index", "middle", "ring", "pinky"])
    if thumb_up and others_curled:
        return "THUMBS_UP"

    # ── TWO_FINGERS_UP: index + middle extended, ring + pinky curled ──────────
    two_up_shape = (
        ext["index"] and ext["middle"]
        and not ext["ring"] and not ext["pinky"]
    )
    if two_up_shape:
        _, idx_y   = _lm(landmarks, TIP["index"])
        _, wrist_y = _lm(landmarks, WRIST)
        if idx_y < wrist_y:
            return "TWO_FINGERS_UP"
        else:
            return "TWO_FINGERS_DOWN"

    # ── INDEX_SWIPE_RIGHT: only index extended, swipe delta ──────────────────
    if (ext["index"]
            and not ext["middle"]
            and not ext["ring"]
            and not ext["pinky"]
            and len(history) >= GESTURE_HISTORY_FRAMES):
        xs = [p[0] for p in list(history)[-GESTURE_HISTORY_FRAMES:]]
        delta_x = xs[-1] - xs[0]
        if delta_x > 0.12:   # normalised coordinates; ~80px on 640w
            return "INDEX_SWIPE_RIGHT"

    # ── HAND_WAVE: middle MCP oscillates side to side ────────────────────────
    if len(history) >= GESTURE_WAVE_FRAMES:
        xs = [p[0] for p in list(history)[-GESTURE_WAVE_FRAMES:]]
        reversals = sum(
            1 for i in range(1, len(xs) - 1)
            if (xs[i] - xs[i-1]) * (xs[i+1] - xs[i]) < 0
        )
        if reversals > 3:
            return "HAND_WAVE"

    # ── CIRCLE_MOTION: index tip traces a circle over 30 frames ──────────────
    if len(history) >= GESTURE_CIRCLE_FRAMES:
        pts = np.array(list(history)[-GESTURE_CIRCLE_FRAMES:])
        cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
        radii  = np.sqrt((pts[:, 0] - cx)**2 + (pts[:, 1] - cy)**2)
        if radii.mean() > 0.05 and radii.std() < 0.03:   # consistent radius
            return "CIRCLE_MOTION"

    return "NONE"


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION B — Command dispatch
# ═══════════════════════════════════════════════════════════════════════════════

_GESTURE_COMMANDS = {
    "OPEN_PALM":         (ae.pause_tts,      "Paused."),
    "CLOSED_FIST":       (ae.resume_tts,     "Resumed."),
    "INDEX_SWIPE_RIGHT": (ae.repeat_last,    "Repeating."),
    "TWO_FINGERS_UP":    (ae.speed_up,       "Speed up."),
    "TWO_FINGERS_DOWN":  (ae.speed_down,     "Speed down."),
    "THUMBS_UP":         (ae.confirm_answer, "Confirmed."),
    "CIRCLE_MOTION":     (ae.reread_full,    "Re-reading question."),
    "HAND_WAVE":         (ae.switch_language,"Language switched."),
}


def _dispatch(gesture: str) -> None:
    if gesture not in _GESTURE_COMMANDS:
        return
    fn, announcement = _GESTURE_COMMANDS[gesture]
    ae.play_earcon(EARCON_GESTURE)
    fn()
    ae.enqueue(announcement)
    logger.info("[GestureEngine] Dispatched: %s", gesture)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION C — Main gesture thread
# ═══════════════════════════════════════════════════════════════════════════════

def gesture_engine_thread() -> None:
    logger.info("[GestureEngine] Thread started.")

    cap = cv2.VideoCapture(WEBCAM_INDEX)
    if not cap.isOpened():
        logger.error("[GestureEngine] Cannot open webcam %d.", WEBCAM_INDEX)
        ae.enqueue("Warning: Webcam not available. Gesture control disabled.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  WEBCAM_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, WEBCAM_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS,          WEBCAM_FPS)

    mp_hands = mp.solutions.hands
    hands    = mp_hands.Hands(
        static_image_mode=False,
        max_num_hands=1,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.5,
    )

    # ── State for hold-filter and cooldown ────────────────────────────────────
    gesture_buffer:  deque = deque(maxlen=int(GESTURE_HOLD_DURATION_S * WEBCAM_FPS))
    position_history: deque = deque(maxlen=GESTURE_CIRCLE_FRAMES)

    last_fired:    str   = "NONE"
    last_fire_ts:  float = 0.0
    no_hand_since: float = time.monotonic()

    try:
        while not app_state.stop_event.is_set():
            ret, frame = cap.read()
            if not ret:
                logger.warning("[GestureEngine] Frame read failed.")
                time.sleep(0.05)
                continue

            # Convert BGR → RGB for MediaPipe
            rgb   = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)

            if not result.multi_hand_landmarks:
                # No hand in frame
                elapsed_no_hand = time.monotonic() - no_hand_since
                if elapsed_no_hand >= NO_HAND_TIMEOUT_S:
                    ae.enqueue("Hand not visible. Gesture control unavailable.")
                    no_hand_since = time.monotonic() + 60   # suppress for 60s
                gesture_buffer.clear()
                continue

            no_hand_since = time.monotonic()   # reset timer
            lm = result.multi_hand_landmarks[0]

            # Track index TIP (landmark 8) for wave/swipe/circle
            ix, iy = _lm(lm, TIP["index"])
            position_history.append((ix, iy))

            # We pass position_history to classifier
            gesture = classify_gesture(lm, position_history)
            gesture_buffer.append(gesture)

            # ── Hold-filter: gesture must persist for N frames ────────────────
            if len(gesture_buffer) < gesture_buffer.maxlen:
                continue
            if not all(g == gesture for g in gesture_buffer):
                continue
            if gesture == "NONE":
                continue

            # ── Cooldown check ────────────────────────────────────────────────
            now = time.monotonic()
            if now - last_fire_ts < GESTURE_COOLDOWN_S:
                continue

            # ── Fire ─────────────────────────────────────────────────────────
            _dispatch(gesture)
            last_fired   = gesture
            last_fire_ts = now
            gesture_buffer.clear()

    finally:
        cap.release()
        hands.close()
        logger.info("[GestureEngine] Thread exiting.")
