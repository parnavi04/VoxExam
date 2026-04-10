# config.py — VoxExam Global Configuration
# All tunable constants in one place.
# Every module imports from here. Do NOT hardcode values elsewhere.

# ── Screenshot & OCR ──────────────────────────────────────────────────────────
SCREENSHOT_INTERVAL_MS      = 500
OCR_CONFIDENCE_THRESHOLD    = 60.0
OCR_RETRY_DELAY_MS          = 300
OCR_RETRY_MAX_ATTEMPTS      = 3

# ── Gesture Engine ────────────────────────────────────────────────────────────
GESTURE_HOLD_DURATION_S     = 0.5
GESTURE_COOLDOWN_S          = 1.0
GESTURE_HISTORY_FRAMES      = 10   # for swipe detection
GESTURE_WAVE_FRAMES         = 20   # for wave detection
GESTURE_CIRCLE_FRAMES       = 30   # for circle detection

# ── TTS / Audio ───────────────────────────────────────────────────────────────
TTS_DEFAULT_SPEED           = 1.0
TTS_SPEED_STEP              = 0.25
TTS_SPEED_MIN               = 0.5
TTS_SPEED_MAX               = 2.0
TTS_QUEUE_MAX_SIZE          = 3    # flush if queue grows beyond this

# ── Timer ─────────────────────────────────────────────────────────────────────
TIMER_ALERT_MINUTES         = [30, 10, 5]
EXAM_DURATION_MINUTES       = 90
TIMER_CHECK_INTERVAL_S      = 30

# ── Webcam ────────────────────────────────────────────────────────────────────
WEBCAM_INDEX                = 0
WEBCAM_WIDTH                = 640
WEBCAM_HEIGHT               = 480
WEBCAM_FPS                  = 30
NO_HAND_TIMEOUT_S           = 5.0   # speak warning after this many seconds

# ── Tesseract OCR ─────────────────────────────────────────────────────────────
TESSERACT_LANG_EN           = "eng"
TESSERACT_LANG_MR           = "mar"
# Windows default Tesseract install path
TESSERACT_CMD               = r"C:\Users\Lenovo\Tesseract Folder\tesseract.exe"

# ── Piper TTS Voice Models ────────────────────────────────────────────────────
PIPER_VOICE_EN              = "assets/voices/en_US-lessac-medium.onnx"
PIPER_VOICE_MR              = "assets/voices/hi_IN-pratham-medium.onnx" # Using Hindi Fallback
# Windows Piper binary path (place piper.exe in project root or system PATH)
PIPER_EXE                   = r"piper\piper.exe"

# ── Earcon WAV Paths ──────────────────────────────────────────────────────────
EARCON_QUESTION             = "assets/earcons/question_start.wav"
EARCON_OPTION               = "assets/earcons/option_break.wav"
EARCON_TIMER                = "assets/earcons/timer_alert.wav"
EARCON_GESTURE              = "assets/earcons/gesture_confirm.wav"
EARCON_ERROR                = "assets/earcons/error.wav"

# ── Invigilator Override ──────────────────────────────────────────────────────
INVIGILATOR_HOTKEY          = "ctrl+shift+p"

# ── OCR Image Preprocessing ───────────────────────────────────────────────────
OCR_SCALE_THRESHOLD_PX      = 1280   # scale up if image width < this
OCR_SCALE_FACTOR            = 2
OCR_BINARIZE_THRESHOLD      = 128
OCR_MIN_TEXT_LENGTH         = 20     # skip if OCR result shorter than this

# ── Braille Input ─────────────────────────────────────────────────────────────
BRAILLE_CHORD_WINDOW_MS     = 50     # ms to collect simultaneous keypresses
# Standard 6-dot Braille key mapping (Perkins-style on QWERTY)
BRAILLE_KEY_MAP             = {
    "f": 1,   # dot 1
    "d": 2,   # dot 2
    "s": 3,   # dot 3
    "j": 4,   # dot 4
    "k": 5,   # dot 5
    "l": 6,   # dot 6
}
