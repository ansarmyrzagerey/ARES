"""
Fraud analysis: when risk score exceeds threshold, decide ALLOW/CHALLENGE/LOCK/SUSPEND.

Per FR-4: LLM-based preferred; rule-based fallback when no API key or on failure.
Actions are validated against a strict schema (no free-form).
"""
import json
import logging
import os
from pathlib import Path

from django.conf import settings

from .models import RiskAssessmentLog

logger = logging.getLogger(__name__)

Decision = str  # Literal["ALLOW", "CHALLENGE", "LOCK", "SUSPEND"]

VALID_DECISIONS = frozenset({"ALLOW", "CHALLENGE", "LOCK", "SUSPEND"})

# Path to prompts (project root / docs / prompts)
PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "docs" / "prompts"


def _load_prompt(name: str) -> str:
    """Load prompt from docs/prompts/."""
    path = PROMPTS_DIR / name
    if path.exists():
        return path.read_text().strip()
    return ""


def _log_fraud_decision(
    user,
    score: int,
    factors: dict,
    result: "FraudAnalysisResult",
    llm_used: bool = False,
    llm_request: dict | None = None,
    llm_response: dict | None = None,
) -> None:
    """Log the fraud analysis decision for auditing."""
    RiskAssessmentLog.objects.create(
        user=user,
        score=score,
        factors_json=factors,
        decision=result.decision,
        reason=result.reason[:255],
        llm_used=llm_used,
        llm_request_json=llm_request,
        llm_response_json=llm_response,
    )
    logger.info(
        "Fraud analysis: user=%s score=%d decision=%s reason=%s llm_used=%s",
        user.username,
        score,
        result.decision,
        result.reason,
        llm_used,
    )


class FraudAnalysisResult:
    def __init__(self, decision: str, reason: str, risk_factors: list[str]):
        self.decision = decision
        self.reason = reason
        self.risk_factors = risk_factors


def _llm_analyze(user, score: int, factors: dict) -> FraudAnalysisResult | None:
    """
    Call OpenAI for fraud analysis. Returns FraudAnalysisResult or None on failure.
    """
    api_key = (getattr(settings, "OPENAI_API_KEY", "") or os.environ.get("OPENAI_API_KEY", "") or "").strip()
    if not api_key:
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)

        system_prompt = _load_prompt("fraud-analysis-system.txt")
        user_prompt = _load_prompt("fraud-analysis-user.txt")

        # If prompts are missing, skip LLM and fall back to rule-based analysis.
        if not system_prompt or not user_prompt:
            logger.warning("Fraud analysis prompts missing; falling back to rule-based analysis.")
            return None
        user_prompt = user_prompt.format(
            score=score,
            username=user.username,
            new_ip=factors.get("new_ip", False),
            failed_attempts=factors.get("failed_attempts", 0),
        )

        request_payload = {
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 150,
        }

        response = client.chat.completions.create(**request_payload)
        content = (response.choices[0].message.content or "").strip()
        usage = getattr(response, "usage", None)
        raw_response = {
            "content": content,
            "model": getattr(response, "model", ""),
            "usage": {"prompt_tokens": getattr(usage, "prompt_tokens", 0), "completion_tokens": getattr(usage, "completion_tokens", 0)} if usage else None,
        }

        # Parse JSON from response (handle markdown code blocks)
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(
                line for line in lines if not line.strip().startswith("```")
            )
        data = json.loads(content)

        decision = (data.get("decision") or "").upper().strip()
        if decision not in VALID_DECISIONS:
            logger.warning("LLM returned invalid decision %r, falling back to rule-based", decision)
            return None

        reason = (data.get("reason") or "")[:200]
        risk_factors = data.get("risk_factors") or []
        if isinstance(risk_factors, list):
            risk_factors = [str(f) for f in risk_factors]
        else:
            risk_factors = []

        result = FraudAnalysisResult(
            decision=decision,
            reason=reason or f"LLM decision: {decision}",
            risk_factors=risk_factors,
        )
        result._raw_llm_response = raw_response  # For logging
        return result
    except Exception as e:
        logger.exception("LLM fraud analysis failed: %s", e)
        return None


def rule_based_analyze(score: int, factors: dict) -> FraudAnalysisResult:
    """
    Deterministic rule-based fraud analysis (no LLM).
    Use when OPENAI_API_KEY not set or LLM fails.
    """
    risk_factors = []
    if factors.get("new_ip"):
        risk_factors.append("new_ip")
    if factors.get("failed_attempts", 0) > 0:
        risk_factors.append("failed_attempts")

    if score >= 75:
        return FraudAnalysisResult(
            decision="LOCK",
            reason=f"Risk score {score} exceeds lock threshold (75); factors: {risk_factors}",
            risk_factors=risk_factors,
        )
    if score >= 40:  # 40-74: CHALLENGE (covers 4 failed attempts with known IP, before brute-force lock at 5)
        return FraudAnalysisResult(
            decision="CHALLENGE",
            reason=f"Risk score {score} requires challenge; factors: {risk_factors}",
            risk_factors=risk_factors,
        )
    return FraudAnalysisResult(
        decision="ALLOW",
        reason=f"Risk score {score} below threshold",
        risk_factors=risk_factors,
    )


def analyze(user, score: int, factors: dict) -> FraudAnalysisResult:
    """
    Run fraud analysis. Uses LLM when OPENAI_API_KEY is set; else rule-based.
    Logs request and response when LLM is used.
    """
    api_key = (getattr(settings, "OPENAI_API_KEY", "") or os.environ.get("OPENAI_API_KEY", "") or "").strip()
    # For automated tests we want deterministic, rule-based behavior. When
    # PYTEST_CURRENT_TEST is present, skip LLM usage even if an API key exists.
    if os.environ.get("PYTEST_CURRENT_TEST"):
        api_key = ""
    llm_request_log = None
    llm_response_log = None

    if api_key:
        result = _llm_analyze(user, score, factors)
        if result is not None:
            system_prompt = _load_prompt("fraud-analysis-system.txt") or "(inline)"
            user_prompt = _load_prompt("fraud-analysis-user.txt") or "(inline)"
            user_prompt_filled = user_prompt.format(
                score=score,
                username=user.username,
                new_ip=factors.get("new_ip", False),
                failed_attempts=factors.get("failed_attempts", 0),
            )
            llm_request_log = {
                "system_prompt": system_prompt[:2000],  # Truncate for storage
                "user_prompt": user_prompt_filled,
                "factors": factors,
                "score": score,
            }
            raw = getattr(result, "_raw_llm_response", {})
            llm_response_log = {
                "decision": result.decision,
                "reason": result.reason,
                "risk_factors": result.risk_factors,
                "raw_content": raw.get("content", ""),
                "model": raw.get("model", ""),
                "usage": raw.get("usage"),
            }
            _log_fraud_decision(
                user, score, factors, result,
                llm_used=True,
                llm_request=llm_request_log,
                llm_response=llm_response_log,
            )
            return result

    result = rule_based_analyze(score, factors)
    _log_fraud_decision(user, score, factors, result, llm_used=False)
    return result
