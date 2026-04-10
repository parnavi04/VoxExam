# test_mcq_parser.py — Unit tests for MCQ parser
# Run with:  python test_mcq_parser.py

from mcq_parser import parse_mcq


TESTS = [
    {
        "name": "Standard dot notation",
        "input": "Q.14. Which of the following is a valid IP address?\nA. 192.168.1.1\nB. 300.168.1.1\nC. 192.168.1\nD. All of the above",
        "expect_qnum": 14,
        "expect_options_count": 4,
    },
    {
        "name": "Lowercase options with parenthesis",
        "input": "Question 3: What does CPU stand for?\na) Central Processing Unit\nb) Computer Personal Unit\nc) Core Processing Unit\nd) Central Protocol Unit",
        "expect_qnum": 3,
        "expect_options_count": 4,
    },
    {
        "name": "Q with space + bracket",
        "input": "Q 7) Which key is used to undo in MS Word?\nA) Ctrl+Z\nB) Ctrl+Y\nC) Ctrl+X\nD) Ctrl+V",
        "expect_qnum": 7,
        "expect_options_count": 4,
    },
    {
        "name": "No MCQ structure (loading screen)",
        "input": "Please wait... Loading your exam.",
        "expect_qnum": None,
        "expect_options_count": 0,
    },
    {
        "name": "Short text (spinner guard)",
        "input": "Loading",
        "expect_qnum": None,
        "expect_options_count": 0,
    },
    {
        "name": "Q1 standard",
        "input": "Q.1. The first mechanical computer was invented by ___.\nA) Charles Babbage\nB) Bill Gates\nC) Alan Turing\nD) Steve Jobs",
        "expect_qnum": 1,
        "expect_options_count": 4,
    },
    {
        "name": "Noisy OCR with extra spaces",
        "input": "Q .  5 )  What  is  RAM  ?\nA.  Random  Access  Memory\nB.  Read  Access  Memory\nC.  Run  At  Memory\nD.  None",
        "expect_qnum": 5,
        "expect_options_count": 4,
    },
    {
        "name": "Only question, no options",
        "input": "Q.10. Define Operating System.",
        "expect_qnum": 10,
        "expect_options_count": 0,
    },
    {
        "name": "Question 20 with colon",
        "input": "Question 20: Which of these is NOT an input device?\nA. Keyboard\nB. Monitor\nC. Mouse\nD. Scanner",
        "expect_qnum": 20,
        "expect_options_count": 4,
    },
    {
        "name": "Mixed case options",
        "input": "Q.30. The binary equivalent of decimal 5 is:\nA) 100\nB) 101\nC) 110\nD) 111",
        "expect_qnum": 30,
        "expect_options_count": 4,
    },
]


def run_tests() -> None:
    passed = 0
    failed = 0

    for t in TESTS:
        result = parse_mcq(t["input"])

        ok_qnum    = result["question_number"] == t["expect_qnum"]
        ok_options = len(result["options"])    == t["expect_options_count"]

        status = "PASS" if (ok_qnum and ok_options) else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        print(f"  [{status}]  {t['name']}")
        if status == "FAIL":
            print(f"         → Q#  expected={t['expect_qnum']}  got={result['question_number']}")
            print(f"         → Opts expected={t['expect_options_count']}  got={len(result['options'])}")
            print(f"         → Parsed: {result}")

    print(f"\n  Results: {passed}/{len(TESTS)} passed, {failed} failed.")


if __name__ == "__main__":
    print("\n── MCQ Parser Unit Tests ──────────────────────────────\n")
    run_tests()
