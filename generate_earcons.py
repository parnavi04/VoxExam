# generate_earcons.py — One-time utility to create placeholder earcon WAV files
# Run ONCE before first launch:  python generate_earcons.py
# Requires: numpy, soundfile  (both already in requirements.txt)

import os
import numpy as np
import soundfile as sf

SAMPLE_RATE = 22050

def _tone(frequency: float, duration_s: float, amplitude: float = 0.4) -> np.ndarray:
    """Generate a pure sine-wave tone."""
    t = np.linspace(0, duration_s, int(SAMPLE_RATE * duration_s), endpoint=False)
    wave = amplitude * np.sin(2 * np.pi * frequency * t)
    # Fade in/out to avoid clicks
    fade = int(SAMPLE_RATE * 0.01)
    wave[:fade]  *= np.linspace(0, 1, fade)
    wave[-fade:] *= np.linspace(1, 0, fade)
    return wave.astype(np.float32)


def _two_tone(f1: float, f2: float, each_s: float = 0.1) -> np.ndarray:
    return np.concatenate([_tone(f1, each_s), _tone(f2, each_s)])


EARCONS = {
    "assets/earcons/question_start.wav":  _two_tone(880, 1100, 0.12),
    "assets/earcons/option_break.wav":    _tone(660, 0.08),
    "assets/earcons/timer_alert.wav":     _two_tone(440, 880, 0.15),
    "assets/earcons/gesture_confirm.wav": _tone(1200, 0.06),
    "assets/earcons/error.wav":           _two_tone(220, 200, 0.15),
}


def main() -> None:
    os.makedirs("assets/earcons",  exist_ok=True)
    os.makedirs("assets/voices",   exist_ok=True)

    for path, data in EARCONS.items():
        sf.write(path, data, SAMPLE_RATE)
        print(f"  ✓  {path}")

    print("\nEarcon WAV files generated successfully.")
    print("\nNext steps:")
    print("  1. Download Piper TTS binary for Windows from:")
    print("     https://github.com/rhasspy/piper/releases")
    print("     → Place piper.exe in the project root folder.")
    print()
    print("  2. Download voice models and place in assets/voices/:")
    print("     • en_US-lessac-medium.onnx")
    print("       https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium")
    print("     • hi_IN-pratham-medium.onnx (Hindi fallback for Marathi)")
    print("       https://huggingface.co/rhasspy/piper-voices/tree/main/hi/hi_IN/pratham/medium")
    print()
    print("  3. Install Tesseract OCR for Windows:")
    print("     https://github.com/UB-Mannheim/tesseract/wiki")
    print("     → Default install path: C:\\Users\\Lenovo\\Tesseract Folder\\tesseract.exe")
    print("     → During install, select 'Marathi' language data.")
    print()
    print("  4. Install Python dependencies:")
    print("     pip install -r requirements.txt")
    print()
    print("  5. Run VoxExam (as Administrator):")
    print("     python voxexam_main.py")


if __name__ == "__main__":
    main()
