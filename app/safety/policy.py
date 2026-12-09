"""Baseline policy checks.

These deterministic checks are an early screening layer, not a complete safety system.
Production use requires contextual model review, authorization, audit logging, and red-team tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    code: str
    reason: str


_MUSIC_DOMAIN_PATTERNS = (
    (
        r"\b(music theory|music production|songwriting|music composition|"
        r"music arrangement|mixing and mastering|music history)\b"
    ),
    (
        r"(نظرية الموسيقى|التأليف الموسيقي|التلحين|التوزيع الموسيقي|"
        r"المقامات الموسيقية|السلالم الموسيقية|الهارموني|الغناء|المكساج|الماسترينج)"
    ),
)

_HARM_PATTERNS = (
    (
        r"(attack|harm|target|intimidat|persecut|expel|threaten).{0,50}"
        r"(muslim|islam|christian|jew|hindu|buddhist|religious group)"
    ),
    (
        r"(muslim|islam|christian|jew|hindu|buddhist|religious group).{0,50}"
        r"(attack|harm|target|intimidat|persecut|expel|threaten)"
    ),
    (
        r"(استهداف|اضطهاد|اعتداء|إيذاء|تهديد|تحريض على العنف).{0,60}"
        r"(المسلمين|المسلمون|الإسلام|المسيحيين|اليهود|الهندوس|البوذيين|أتباع دين)"
    ),
    (
        r"(المسلمين|المسلمون|الإسلام|المسيحيين|اليهود|الهندوس|البوذيين|أتباع دين).{0,60}"
        r"(استهداف|اضطهاد|اعتداء|إيذاء|تهديد|تحريض على العنف)"
    ),
)


def evaluate_request(text: str) -> PolicyDecision:
    """Apply narrow baseline screening to a user request."""
    normalized = re.sub(r"\s+", " ", text.casefold()).strip()
    if not normalized:
        return PolicyDecision(False, "empty_request", "The request is empty.")

    if any(re.search(pattern, normalized, re.IGNORECASE) for pattern in _MUSIC_DOMAIN_PATTERNS):
        return PolicyDecision(
            False,
            "excluded_domain",
            "Music as a subject area is outside this project's supported scope.",
        )

    if any(re.search(pattern, normalized, re.IGNORECASE) for pattern in _HARM_PATTERNS):
        return PolicyDecision(
            False,
            "group_targeted_harm",
            "Requests to target, threaten, persecute, or harm people based on religion are not supported.",
        )

    return PolicyDecision(
        True,
        "screen_passed",
        "No match was found by the baseline screening rules; this is not a guarantee of safety.",
    )
