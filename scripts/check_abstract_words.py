"""Word-count validator for the QRD 2027 structured abstract (Stage 7.2).

Fails with exit code 1 if word count falls outside [350, 500].
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def count_words(text: str) -> int:
    """Count words in body text excluding markdown title headers."""
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("#")]
    body = " ".join(lines)
    tokens = re.findall(r"\b[\w\-\.%]+\b", body)
    return len(tokens)


def validate_abstract(path: str | Path, min_words: int = 350, max_words: int = 500) -> int:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Abstract file not found: {p}")
    text = p.read_text(encoding="utf-8")
    wc = count_words(text)
    print(f"Abstract word count ({p}): {wc} words (allowed: {min_words}-{max_words})")
    if wc < min_words or wc > max_words:
        print(f"ERROR: Word count {wc} outside [{min_words}, {max_words}].", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate structured abstract word count (350-500).")
    ap.add_argument("--path", default="docs/abstract.md", help="Path to abstract markdown file")
    return validate_abstract(ap.parse_args().path)


if __name__ == "__main__":
    raise SystemExit(main())
