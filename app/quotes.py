"""The quote check: a reason is only kept if its evidence really appears in the posting.

This is what stops answers like "the posting says Mumbai" when it says Hyderabad.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

FUZZY_MIN = 0.95  # tolerate tiny differences (a dropped comma), never a changed word or number


def _norm(text: str) -> str:
    text = text.lower()
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-")):
        text = text.replace(a, b)
    text = re.sub(r"[^\w\s%+#./-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", text)


PLACES = ["mumbai", "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "delhi", "new delhi", "gurugram",
          "gurgaon", "noida", "kolkata", "ahmedabad", "jaipur", "kochi", "chandigarh", "indore", "remote", "hybrid",
          "on-site", "onsite", "london", "singapore", "dubai", "san francisco", "new york", "seattle"]


def claim_ok(claim: str, *sources: str) -> bool:
    """A claim may not introduce a place or a number that none of the sources contain."""
    c, s = _norm(claim), " ".join(_norm(x) for x in sources)
    for place in PLACES:
        if re.search(rf"\b{re.escape(place)}\b", c) and not re.search(rf"\b{re.escape(place)}\b", s):
            if not (place in ("bengaluru", "bangalore") and re.search(r"\b(bengaluru|bangalore)\b", s)):
                return False
    source_numbers = set(_numbers(s))
    if not all(n in source_numbers for n in _numbers(c)):
        return False
    # "3 years" must match a stated duration ("3 years", "1-3 years", "3+ yrs"), not any stray 3.
    years_in_sources = set()
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:-|to)?\s*(\d+(?:\.\d+)?)?\s*\+?\s*(?:years?|yrs?)", s):
        years_in_sources.update(x for x in m.groups() if x)
    return all(n in years_in_sources for n in re.findall(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", c))


def quote_in(quote: str, source: str) -> bool:
    q, s = _norm(quote), _norm(source)
    if len(q) < 8:  # too short to prove anything
        return False
    if q in s:
        return True
    # Fuzzy fallback over windows of the same word count; numbers must still match exactly.
    q_words, s_words = q.split(), s.split()
    n = len(q_words)
    for i in range(max(len(s_words) - n + 1, 0)):
        window = " ".join(s_words[i:i + n])
        if SequenceMatcher(None, q, window).ratio() >= FUZZY_MIN and _numbers(window) == _numbers(q):
            return True
    return False
