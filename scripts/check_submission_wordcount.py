"""Verify `SUBMISSION.md` is <= 800 words (T-1003)."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    path = Path(__file__).resolve().parent.parent / "SUBMISSION.md"
    words = path.read_text(encoding="utf-8").split()
    count = len(words)
    print(f"SUBMISSION.md word count: {count} / 800")
    if count > 800:
        print("ERROR: SUBMISSION.md exceeds 800-word limit", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
