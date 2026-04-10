# VoxExam — Complete Windows Setup Guide

## Prerequisites: What You Need to Install First

### 1. Python 3.10 or 3.11 (64-bit)
Download from: https://www.python.org/downloads/
During install: ✅ Check "Add Python to PATH"

### 2. Tesseract OCR for Windows
Download: https://github.com/UB-Mannheim/tesseract/wiki
- Run the installer as Administrator
- Default install path: `C:\Users\Lenovo\Tesseract Folder\tesseract.exe`
- **During install, expand "Additional language data" and check:**
  - ✅ English (eng)
  - ✅ Marathi (mar)

### 3. Piper TTS Binary
Download: https://github.com/rhasspy/piper/releases/latest
- Look for: `piper_windows_amd64.zip`
- Extract and place `piper.exe` inside the `voxexam/` project folder

### 4. Piper Voice Models (offline — download once)
Place both files in `voxexam/assets/voices/`:

**English voice:**
https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
→ Save as: `assets/voices/en_US-lessac-medium.onnx`

Also download the `.onnx.json` config file alongside it.

**Hindi voice (Fallback for Marathi):**
https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx
→ Save as: `assets/voices/hi_IN-pratham-medium.onnx`

Also download the `.onnx.json` config file alongside it.

---

## Project File Structure (after full setup)

```
voxexam/
├── voxexam_main.py
├── config.py
├── state.py
├── mcq_parser.py
├── audio_engine.py
├── screen_pipeline.py
├── gesture_engine.py
├── braille_input.py
├── exam_timer.py
├── generate_earcons.py
├── test_mcq_parser.py
├── requirements.txt
├── piper.exe               ← download from GitHub
├── assets/
│   ├── voices/
│   │   ├── en_US-lessac-medium.onnx
│   │   ├── en_US-lessac-medium.onnx.json
│   │   ├── hi_IN-pratham-medium.onnx
│   │   └── hi_IN-pratham-medium.onnx.json
│   └── earcons/            ← auto-generated (see Step 3)
│       ├── question_start.wav
│       ├── option_break.wav
│       ├── timer_alert.wav
│       ├── gesture_confirm.wav
│       └── error.wav
```

---

## Step-by-Step Deployment

### Step 1 — Install Python packages
Open Command Prompt **as Administrator** and run:
```
cd path\to\voxexam
pip install -r requirements.txt
```

### Step 2 — Run MCQ parser tests (sanity check)
```
python test_mcq_parser.py
```
All 10 tests should pass before proceeding.

### Step 3 — Generate earcon WAV files
```
python generate_earcons.py
```
This creates all 5 WAV files in `assets/earcons/`.

### Step 4 — Test Piper TTS manually
```
echo "VoxExam is ready." | piper.exe --model assets/voices/en_US-lessac-medium.onnx --output_file test_tts.wav
```
Then play `test_tts.wav` to verify the voice model works.

### Step 5 — Test Tesseract OCR manually
```
python -c "import pytesseract; print(pytesseract.get_tesseract_version())"
```
Should print the Tesseract version number.

### Step 6 — Test webcam (MediaPipe)
```
python -c "import cv2; cap=cv2.VideoCapture(0); print('Webcam OK:', cap.isOpened()); cap.release()"
```
Should print: `Webcam OK: True`

### Step 7 — Launch VoxExam
```
python voxexam_main.py
```
> ⚠️ Must be run as Administrator (required for `keyboard` library hotkey hooks on Windows)

---

## Gesture Reference Card

| Gesture | Action |
|---|---|
| ✋ Open Palm | Pause reading |
| ✊ Closed Fist | Resume reading |
| ☝️ Index swipe right | Repeat last question |
| ✌️ Two fingers up | Speed up TTS |
| ✌️ Two fingers down | Slow down TTS |
| 👍 Thumbs up | Confirm answer |
| 🔄 Circle motion | Re-read full question + options |
| 👋 Hand wave | Switch language (English ↔ Marathi) |

## Braille Key Mapping (standard 6-key Perkins layout)

```
Left hand:           Right hand:
  F = dot 1            J = dot 4
  D = dot 2            K = dot 5
  S = dot 3            L = dot 6
```

Special chords:
- **All 6 keys together** → Submit answer
- After submitting: **Thumbs Up gesture** → Confirm & send

## Invigilator Override
Press **Ctrl+Shift+P** at any time to pause/resume the entire system.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `tesseract is not installed` error | Verify `TESSERACT_CMD` path in `config.py` matches your install |
| Piper TTS silent | Ensure `piper.exe` is in the project root AND `.onnx.json` files are present |
| Webcam not opening | Try `WEBCAM_INDEX = 1` in `config.py` |
| `keyboard` requires admin | Right-click Command Prompt → "Run as administrator" |
| Low OCR confidence warnings | The exam window may be too small; maximise the browser/app window |
| Marathi TTS not working | Download `hi_IN-pratham-medium.onnx.json` alongside the `.onnx` file |
