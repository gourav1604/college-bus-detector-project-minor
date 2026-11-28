from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable, Optional, Tuple


_NON_ALNUM_RE = re.compile(r"[^A-Z0-9]")

# Conservative single-character OCR confusion map
_OCR_CONFUSION_PAIRS = {
    "0": "O",
    "O": "0",
    "1": "I",
    "I": "1",
    "L": "1",
    "5": "S",
    "S": "5",
    "8": "B",
    "B": "8",
    "2": "Z",
    "Z": "2",
    "6": "G",
    "G": "6",
}


def normalize_plate(raw_plate: Optional[str]) -> str:
    """Normalize a number plate into uppercase alphanumeric form (e.g. 'mp-04 ab 1234' -> 'MP04AB1234')."""
    if not raw_plate:
        return ""
    return _NON_ALNUM_RE.sub("", raw_plate.upper().strip())


def format_plate_display(raw_plate: str) -> str:
    """Standardize spacing/casing for clean display while keeping original structure when reasonable."""
    cleaned = re.sub(r"\s+", " ", raw_plate.upper().strip())
    return cleaned


def is_valid_plate_candidate(normalized_plate: str) -> bool:
    """Basic sanity check that OCR output looks plausibly like a vehicle registration plate."""
    if len(normalized_plate) < 5 or len(normalized_plate) > 14:
        return False
    has_alpha = any(ch.isalpha() for ch in normalized_plate)
    has_digit = any(ch.isdigit() for ch in normalized_plate)
    return has_alpha and has_digit


def _confusion_distance(a: str, b: str) -> Optional[float]:
    """Compute weighted edit cost if two plates differ primarily by common OCR confusions."""
    if len(a) != len(b):
        return None
    mismatches = 0.0
    for ca, cb in zip(a, b):
        if ca == cb:
            continue
        if _OCR_CONFUSION_PAIRS.get(ca) == cb or _OCR_CONFUSION_PAIRS.get(cb) == ca:
            mismatches += 0.35
        else:
            mismatches += 1.0
    return mismatches


@dataclass(frozen=True)
class PlateMatchResult:
    bus_id: Optional[int]
    bus_code: Optional[str]
    registered_plate: Optional[str]
    normalized_plate: str
    match_method: str  # EXACT | OCR_FUZZY | UNMATCHED
    similarity: float


def match_plate_to_registry(
    ocr_raw_text: Optional[str],
    buses: Iterable[Tuple[int, str, str, str]],
) -> PlateMatchResult:
    """Match an OCR plate candidate against active registered buses: (id, bus_code, registration_number, normalized_plate).

    Matching priority:
    1. Exact normalized match -> EXACT
    2. Ambiguity-aware match (at most ~1.0 confusion penalty and >=0.85 similarity) -> OCR_FUZZY
    3. Otherwise -> UNMATCHED (never invent a match!)
    """
    norm = normalize_plate(ocr_raw_text)
    if not norm:
        return PlateMatchResult(None, None, None, "", "UNMATCHED", 0.0)

    bus_list = list(buses)
    for bus_id, bus_code, reg_no, bus_norm in bus_list:
        if bus_norm == norm:
            return PlateMatchResult(bus_id, bus_code, reg_no, norm, "EXACT", 1.0)

    best_match: Optional[Tuple[int, str, str, float]] = None
    second_best_score = 0.0

    for bus_id, bus_code, reg_no, bus_norm in bus_list:
        if not bus_norm:
            continue
        dist = _confusion_distance(norm, bus_norm)
        if dist is not None and dist <= 1.05:
            score = 1.0 - (dist / max(len(bus_norm), 1))
        else:
            ratio = SequenceMatcher(None, norm, bus_norm).ratio()
            if abs(len(norm) - len(bus_norm)) <= 1 and ratio >= 0.88:
                score = ratio
            else:
                continue

        if best_match is None or score > best_match[3]:
            if best_match is not None:
                second_best_score = max(second_best_score, best_match[3])
            best_match = (bus_id, bus_code, reg_no, score)
        else:
            second_best_score = max(second_best_score, score)

    # Guard against ambiguous fuzzy collisions between two similarly named plates
    if best_match is not None and (best_match[3] - second_best_score) >= 0.05 and best_match[3] >= 0.85:
        return PlateMatchResult(
            bus_id=best_match[0],
            bus_code=best_match[1],
            registered_plate=best_match[2],
            normalized_plate=norm,
            match_method="OCR_FUZZY",
            similarity=round(best_match[3], 3),
        )

    return PlateMatchResult(None, None, None, norm, "UNMATCHED", 0.0)
