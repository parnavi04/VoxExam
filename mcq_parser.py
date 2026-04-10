# mcq_parser.py — MCQ Structure Detector
# Input : raw OCR text string
# Output: dict with question_number, question_text, options

import re
from typing import Optional


# ── Regex patterns ────────────────────────────────────────────────────────────
_QNUM_PATTERN    = re.compile(
    r"(?:Q\s*\.?\s*|Question\s*)(\d+)\s*[.:\)]\s*", re.IGNORECASE
)

# FIX APPLIED HERE: 
# Changed \s+ to \s* to allow for missing spaces after the parenthesis (OCR center-align bug)
# Added \s* before the punctuation to catch "A )" misreads.
_OPTION_PATTERN  = re.compile(
    r"(?<!\w)([A-Da-d])\s*[\.:\)]\s*"
)
_OPTION_LABELS   = ["A", "B", "C", "D"]


def parse_mcq(ocr_text: str) -> dict:
    """
    Parse raw OCR text into a structured MCQ dict.

    Returns:
        {
            "question_number": int | None,
            "question_text":   str,
            "options":         {"A": str, "B": str, ...}  # may be empty
        }
    """
    text = _clean(ocr_text)

    # ── 1. Extract question number ────────────────────────────────────────────
    q_match = _QNUM_PATTERN.search(text)
    question_number: Optional[int] = None
    body_start = 0

    if q_match:
        question_number = int(q_match.group(1))
        body_start = q_match.end()

    body = text[body_start:].strip()

    # ── 2. Find option markers ────────────────────────────────────────────────
    option_matches = list(_OPTION_PATTERN.finditer(body))

    if not option_matches:
        # No MCQ structure found — return raw text
        return {
            "question_number": question_number,
            "question_text":   body,
            "options":         {}
        }

    # ── 3. Extract question text (before first option marker) ─────────────────
    first_opt_pos   = option_matches[0].start()
    question_text   = body[:first_opt_pos].strip()

    # ── 4. Extract options ────────────────────────────────────────────────────
    options: dict[str, str] = {}
    for i, match in enumerate(option_matches):
        label      = match.group(1).upper()
        text_start = match.end()
        text_end   = option_matches[i + 1].start() if i + 1 < len(option_matches) else len(body)
        options[label] = body[text_start:text_end].strip()

    return {
        "question_number": question_number,
        "question_text":   question_text,
        "options":         options
    }


def _clean(text: str) -> str:
    """Normalise OCR noise before parsing."""
    # Collapse multiple whitespace / newlines
    text = re.sub(r"[ \t]+",  " ", text)
    text = re.sub(r"\n{2,}",  "\n", text)
    # Fix common OCR mistakes: '0' → 'O', '1' → 'I' in option labels
    text = re.sub(r"(?<!\w)([0O])\s*[\.:\)]\s*", r"O. ", text)
    return text.strip()


# ── Self-test ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    samples = [
        "Q.14. Which of the following is a valid IP address?\nA) 192.168.1.1\nB) 300.168.1.1\nC) 192.168.1\nD) All of the above",
        "Question 3: What does CPU stand for?\na. Central Processing Unit\nb. Computer Personal Unit\nc. Core Processing Unit\nd. Central Protocol Unit",
        "Q 7) Which key is used to undo?\nA. Ctrl+Z\nB. Ctrl+Y\nC. Ctrl+X\nD. Ctrl+V",
        "This screen is just a loading message with no question.",
        "Q.1. The first computer was invented by ___.\nA) Charles Babbage\nB) Bill Gates\nC) Alan Turing\nD) Steve Jobs",
        # Added stress test for the OCR missing spaces bug
        "Question 9: Missing space test\nA)Apple\nB) Banana\nC )Cherry\nD)Date"
    ]

    for i, s in enumerate(samples, 1):
        result = parse_mcq(s)
        print(f"\n--- Sample {i} ---")
        print(f"  Q#       : {result['question_number']}")
        print(f"  Question : {result['question_text']}")
        for k, v in result["options"].items():
            print(f"  Option {k} : {v}")