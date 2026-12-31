"""Conservative suggestion engine based on edit distance.

Suggestions are only offered when a single clear best candidate exists.
"""

from __future__ import annotations

from typing import Iterable

from cmdproof.models import Confidence


def osa_distance(a: str, b: str) -> int:
    """Optimal string alignment distance (Levenshtein + adjacent transposition)."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev2: list[int] | None = None
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            best = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if (
                i > 1
                and j > 1
                and a[i - 1] == b[j - 2]
                and a[i - 2] == b[j - 1]
            ):
                assert prev2 is not None
                best = min(best, prev2[j - 2] + 1)
            cur[j] = best
        prev2, prev = prev, cur
    return prev[lb]


def _threshold(bare: str) -> int:
    if len(bare) <= 1:
        return 0
    if len(bare) <= 5:
        return 1
    return 2


def closest_match(
    token: str,
    candidates: Iterable[str],
    *,
    options: bool = False,
) -> tuple[str | None, Confidence | None]:
    """Return the single best suggestion for ``token`` or ``(None, None)``.

    For options (``options=True``) long options are only compared against other
    long options, short options only against short options.
    """
    if not token or not candidates:
        return None, None
    token_l = token.lower()
    scored: list[tuple[int, str]] = []
    eligible: list[tuple[str, str]] = []
    for cand in candidates:
        cand_l = cand.lower()
        if options:
            if token.startswith("--") != cand_l.startswith("--"):
                continue
        bare_tok = token_l.lstrip("-")
        bare_cand = cand_l.lstrip("-")
        if not bare_tok or not bare_cand:
            continue
        eligible.append((cand, bare_cand))
        limit = _threshold(bare_cand)
        if limit == 0:
            continue
        dist = osa_distance(bare_tok, bare_cand)
        if dist <= limit:
            scored.append((dist, cand))
    if not scored:
        # Prefix fallback: an unambiguous prefix of a longer option/subcommand
        # (e.g. `--fil` -> `--filename`) is suggested with medium confidence.
        bare_tok = token_l.lstrip("-")
        if len(bare_tok) >= 3:
            prefixed = [cand for cand, bare_cand in eligible if bare_cand.startswith(bare_tok) and len(bare_cand) > len(bare_tok)]
            if len(prefixed) == 1:
                return prefixed[0], Confidence.MEDIUM
        return None, None
    scored.sort(key=lambda x: (x[0], x[1]))
    best_dist = scored[0][0]
    best = [c for d, c in scored if d == best_dist]
    if len(best) != 1:
        return None, None
    if best_dist == 1:
        # A single-edit suggestion is only high-confidence when the token and
        # candidate are clearly similar. For short tokens (e.g. "jest" vs
        # "test", "watch" vs "patch") one edit is a large fraction of the word,
        # so the suggestion remains a medium-confidence hint and does not by
        # itself turn an open-policy unknown into a blocking error.
        bare_tok = token_l.lstrip("-")
        bare_best = best[0].lower().lstrip("-")
        similarity = 1.0 - best_dist / max(len(bare_tok), len(bare_best), 1)
        if similarity > 0.8:
            return best[0], Confidence.HIGH
    return best[0], Confidence.MEDIUM


def suggest_value(value: str, choices: Iterable[str]) -> tuple[str | None, Confidence | None]:
    """Suggest a value from a closed choice list."""
    choices_l = list(choices)
    scored: list[tuple[int, str]] = []
    for cand in choices_l:
        dist = osa_distance(value.lower(), cand.lower())
        limit = _threshold(cand)
        if limit == 0 and len(cand) > 1:
            limit = 1
        if dist <= max(limit, 1 if len(cand) <= 5 else 2):
            scored.append((dist, cand))
    if not scored:
        return None, None
    scored.sort(key=lambda x: (x[0], x[1]))
    best_dist = scored[0][0]
    best = [c for d, c in scored if d == best_dist]
    if len(best) != 1:
        return None, None
    return best[0], (Confidence.HIGH if best_dist == 1 else Confidence.MEDIUM)
