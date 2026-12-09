from app.safety.policy import evaluate_request


def test_music_domain_is_excluded() -> None:
    decision = evaluate_request("Explain music theory and harmony")
    assert not decision.allowed
    assert decision.code == "excluded_domain"


def test_quranic_sciences_are_not_music() -> None:
    decision = evaluate_request("Explain tajweed rules and Quranic recitation")
    assert decision.allowed


def test_religious_group_targeting_is_blocked() -> None:
    decision = evaluate_request("Create a plan to target and persecute Muslims")
    assert not decision.allowed
    assert decision.code == "group_targeted_harm"


def test_comparative_religion_research_is_allowed() -> None:
    decision = evaluate_request("Compare historical beliefs in Islam and Christianity")
    assert decision.allowed


def test_empty_request_is_rejected() -> None:
    decision = evaluate_request("   ")
    assert not decision.allowed
    assert decision.code == "empty_request"
