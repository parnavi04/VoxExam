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
    GESTURE_HOLD_DURATION_S, GESTURE_COOLDOWN_S, NO_HAND_TIMEOUT_S,
    EARCON_GESTURE,
)
from state import app_state
import audio_engine as ae

logger = logging.getLogger(__name__)

# ── MediaPipe landmark indices ─────────────────────────────────────────────────
TIP   = {"thumb": 4, "index": 8, "middle": 12, "ring": 16, "pinky": 20}
MCP   = {"thumb": 2, "index": 5, "middle": 9,  "ring": 13, "pinky": 17}
PIP   = {"index": 6, "middle": 10, "ring": 14, "pinky": 18}


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION A — Ultra-Fast Static Gesture Classifier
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

def classify_gesture(landmarks) -> str:
    """
    Classify 5 strict static gestures. Returns NONE if no match.
    """
    ext = {f: _is_finger_extended(landmarks, f) for f in TIP}

    # 1. OPEN_PALM (Pause): All fingers extended
    if all(ext.values()):
        return "OPEN_PALM"

    # 2. VICTORY_SIGN (Repeat Question): Index & Middle extended, Ring & Pinky curled
    if ext["index"] and ext["middle"] and not ext["ring"] and not ext["pinky"]:
        return "VICTORY_SIGN"

    # 3. INDEX_FINGER_UP (Language): Only index extended, others curled
    if ext["index"] and not ext["middle"] and not ext["ring"] and not ext["pinky"]:
        return "INDEX_FINGER_UP"

    # 4. OK_SIGN (Confirm): Thumb and Index touching, Middle/Ring/Pinky extended
    tx, ty = _lm(landmarks, TIP["thumb"])
    ix, iy = _lm(landmarks, TIP["index"])
    dist = math.hypot(tx - ix, ty - iy)
    if dist < 0.05 and ext["middle"] and ext["ring"] and ext["pinky"]:
        return "OK_SIGN"

    # 5. THUMBS_UP (Resume): Thumb pointing up, all other fingers curled
    _, thumb_tip_y = _lm(landmarks, TIP["thumb"])
    _, thumb_mcp_y = _lm(landmarks, MCP["thumb"])
    if (thumb_tip_y < thumb_mcp_y) and not ext["index"] and not ext["middle"] and not ext["ring"] and not ext["pinky"]:
        return "THUMBS_UP"

    return "NONE"


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION B — Command dispatch
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION B — Command dispatch
# ═══════════════════════════════════════════════════════════════════════════════

_GESTURE_COMMANDS = {
    "OPEN_PALM":       ae.pause_tts,
    "THUMBS_UP":       ae.resume_tts,
    "INDEX_FINGER_UP": ae.switch_language,
    "OK_SIGN":         ae.confirm_answer,
    "VICTORY_SIGN":    ae.reread_full,
}

def _dispatch(gesture: str) -> None:
    if gesture not in _GESTURE_COMMANDS:
        return
    
    # ── FIXED: Stop putting redundant text at the back of the queue ──
    # The functions themselves (in audio_engine) handle any necessary 
    # announcements, and the earcon provides instant audio feedback.
    fn = _GESTURE_COMMANDS[gesture]
    ae.play_earcon(EARCON_GESTURE)
    fn()
    
    logger.info("[GestureEngine] Dispatched: %s", gesture)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION C — Main gesture thread
# ═══════════════════════════════════════════════════════════════════════════════

def gesture_engine_thread() -> None:
    logger.info("[GestureEngine] Thread started. (Strict 5-Gesture Mode)")

    cap = cv2.VideoCapture(WEBCAM_INDEX)
    if not cap.isOpened():
        logger.error("[GestureEngine] Cannot open webcam %d.", WEBCAM_INDEX)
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

    gesture_buffer: deque = deque(maxlen=int(GESTURE_HOLD_DURATION_S * WEBCAM_FPS))
    last_fired:   str   = "NONE"
    last_fire_ts: float = 0.0

    try:
        while not app_state.stop_event.is_set():
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.05)
                continue

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)

            # ── TEMPORARY DEBUG WINDOW ──
            # Look at this window to see exactly how the camera sees your hands!
            cv2.imshow("VoxExam Camera Debug", frame)
            cv2.waitKey(1)
            # ────────────────────────────

            if not result.multi_hand_landmarks:
                gesture_buffer.clear()
                continue

            lm = result.multi_hand_landmarks[0]
            gesture = classify_gesture(lm)
            gesture_buffer.append(gesture)

            if len(gesture_buffer) < gesture_buffer.maxlen:
                continue
            if not all(g == gesture for g in gesture_buffer):
                continue
            
            if gesture == "NONE":
                last_fired = "NONE"
                continue

            now = time.monotonic()
            if now - last_fire_ts < GESTURE_COOLDOWN_S:
                continue
                
            if gesture == last_fired and gesture in ["OPEN_PALM", "THUMBS_UP", "INDEX_FINGER_UP", "OK_SIGN", "VICTORY_SIGN"]:
                continue

            _dispatch(gesture)
            last_fired   = gesture
            last_fire_ts = now
            gesture_buffer.clear()

    finally:
        cap.release()
        hands.close()
        logger.info("[GestureEngine] Thread exiting.")