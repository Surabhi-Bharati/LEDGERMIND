from __future__ import annotations
from typing import Any

def _safe_amount(value: Any) -> float:
    try:
        amount = float(value or 0)
        return amount if amount >= 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def _normalise_ids(finding: dict) -> set[str]:
    values = finding.get("payment_ids", [])
    if not isinstance(values, (list, tuple, set)):
        values = []
    return {str(value).strip() for value in values if str(value).strip()}


def get_severity_score(severity: str) -> int:
    return {
        "critical": 25,
        "high": 20,
        "medium": 12,
        "low": 4,
    }.get(str(severity).strip().lower(), 4)


def get_detection_score(finding: dict) -> tuple[int, str]:
    detection_type = str(finding.get("type", "")).lower()
    title = str(finding.get("title", "")).lower()
    method = str(finding.get("detection_method", "")).lower()
    text = detection_type + " " + title

    if "duplicate" in text:
        return 25, "Exact duplicate-payment pattern identified."
    if "split" in text:
        return 23, "Possible payment splitting pattern identified."
    if "overbilling" in text:
        return 22, "Payment exceeds the recorded purchase-order amount."
    if "mismatch" in text:
        return 20, "Invoice and purchase-order amounts differ."
    if "repeated" in text or "invoice reference" in text or "invoice_amount_variation" in text:
        return 18, "Repeated invoice reference or amount variation identified."
    if "rapid" in text:
        return 15, "Rapid payment activity identified."
    if "vendor" in text and "anomal" in text:
        return 13, "Unusual vendor payment pattern identified."
    if "global" in text or "amount anomaly" in text or "unusual_amount" in text:
        return 10, "Unusual transaction amount identified."
    if "weekend" in text:
        return 3, "Payment timing is a low-strength contextual indicator."
    if "isolation forest" in method or "ml anomaly" in text:
        return 8, (
            "Unsupervised ML identified an unusual pattern; this is a "
            "screening signal, not confirmation of fraud."
        )
    return 6, "A detection rule identified activity for review."


def get_exposure_score(amount: Any) -> tuple[int, str]:
    amount = _safe_amount(amount)

    if amount >= 500000:
        return 15, "High recorded amount associated with this finding (₹5,00,000 or more)."
    if amount >= 100000:
        return 12, "Recorded amount associated with this finding is ₹1,00,000 or more."
    if amount >= 50000:
        return 9, "Recorded amount associated with this finding is ₹50,000 or more."
    if amount >= 10000:
        return 5, "Recorded amount associated with this finding is ₹10,000 or more."
    if amount > 0:
        return 2, "A positive recorded amount is associated with this finding."
    return 0, "No amount is recorded for this finding."


def get_evidence_score(finding: dict) -> tuple[int, str]:
    finding_type = str(finding.get("type", "")).lower()
    method = str(finding.get("detection_method", "")).lower()
    evidence = finding.get("evidence", [])
    evidence_count = len(evidence) if isinstance(evidence, (list, tuple)) else 0

    if "isolation forest" in method or "ml anomaly" in finding_type:
        if finding.get("vendor_baseline_supported") is False:
            return 2, (
                "ML anomaly signal has insufficient vendor history; "
                "vendor-specific evidence is not treated as established."
            )
        if finding.get("screening_mode") == "experimental_small_dataset":
            return 3, (
                "ML screening was run on a small dataset; supporting evidence "
                "is limited and requires cautious interpretation."
            )
        return 5, (
            "ML anomaly signal is available, but it is not calibrated "
            "as a fraud probability."
        )

    if "duplicate" in finding_type:
        base = 13
        reason = "Matching vendor, invoice reference and amount provide direct comparison evidence."
    elif "overbilling" in finding_type or "mismatch" in finding_type:
        base = 12
        reason = "Recorded payment, invoice or purchase-order values can be compared."
    elif "split" in finding_type:
        base = 12
        reason = "Payment grouping and approval-limit evidence are available."
    elif "rapid" in finding_type or "repeated" in finding_type:
        base = 9
        reason = "Repeated or time-proximity evidence is available."
    elif "weekend" in finding_type:
        base = 2
        reason = "Date-based context is available but is not strong evidence on its own."
    else:
        base = 6
        reason = "Rule-based evidence is available for analyst review."

    # A longer evidence list is not automatically stronger evidence.
    # This small bounded adjustment rewards a minimally documented finding only.
    documentation_bonus = 1 if evidence_count >= 4 else 0
    return min(15, base + documentation_bonus), reason


def get_recurrence_score(finding: dict) -> tuple[int, str]:
    payment_count = len(_normalise_ids(finding))
    if payment_count <= 1:
        return 0, "No multi-payment recurrence bonus applied."

    points = min(8, (payment_count - 1) * 2)
    return points, (
        f"The finding references {payment_count} related payments. "
        "This is a bounded recurrence contribution."
    )


def get_risk_level(score: int) -> str:
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def _overlap_context(
    finding: dict,
    all_findings: list[dict],
    current_index: int
) -> dict:
    current_ids = _normalise_ids(finding)
    if not current_ids:
        return {
            "overlapping_finding_count": 0,
            "overlapping_finding_types": [],
            "overlap_note": "No payment IDs available for overlap analysis.",
        }

    overlapping = []
    for index, other in enumerate(all_findings):
        if index == current_index:
            continue
        if current_ids.intersection(_normalise_ids(other)):
            overlapping.append(other)

    types = sorted({
        str(item.get("type", "Unknown"))
        for item in overlapping
    })

    return {
        "overlapping_finding_count": len(overlapping),
        "overlapping_finding_types": types,
        "overlap_note": (
            "Other findings reference at least one of the same payments. "
            "Overlapping alerts are shown as context and do not automatically "
            "increase this score."
            if overlapping
            else "No other finding references the same payment IDs."
        ),
    }


def calculate_risk_score(
    finding: dict,
    all_findings: list[dict] | None = None,
    current_index: int = 0
) -> dict:
    all_findings = all_findings or [finding]

    severity_points = get_severity_score(finding.get("severity", "Low"))
    detection_points, detection_reason = get_detection_score(finding)
    exposure_points, exposure_reason = get_exposure_score(
        finding.get("amount_at_risk", 0)
    )
    evidence_points, evidence_reason = get_evidence_score(finding)
    recurrence_points, recurrence_reason = get_recurrence_score(finding)

    total_score = max(
        0,
        min(
            100,
            severity_points
            + detection_points
            + exposure_points
            + evidence_points
            + recurrence_points
        )
    )

    risk_level = get_risk_level(total_score)
    overlap = _overlap_context(finding, all_findings, current_index)

    explanation = [
        f"Severity contribution: {severity_points} points.",
        detection_reason,
        exposure_reason,
        evidence_reason,
        recurrence_reason,
        overlap["overlap_note"],
        (
            f"Final prioritisation score: {total_score}/100 ({risk_level}). "
            "This is not a probability of fraud or a confirmed loss estimate."
        ),
    ]

    return {
        **finding,
        "risk_score": total_score,
        "risk_level": risk_level,
        "score_explanation": explanation,
        "risk_score_components": {
            "severity": severity_points,
            "detection_pattern": detection_points,
            "recorded_amount": exposure_points,
            "evidence_quality": evidence_points,
            "recurrence": recurrence_points,
            "total": total_score,
        },
        "overlapping_finding_count": overlap["overlapping_finding_count"],
        "overlapping_finding_types": overlap["overlapping_finding_types"],
        "overlap_note": overlap["overlap_note"],
        "requires_human_review": True,
    }


def apply_risk_scores(findings: list[dict]) -> list[dict]:
    """
    Score each finding independently and attach overlap context.

    Overlapping alerts do not receive an automatic corroboration bonus:
    two detectors may be describing the same underlying transaction fact.
    """
    scored_findings = [
        calculate_risk_score(
            finding,
            all_findings=findings,
            current_index=index
        )
        for index, finding in enumerate(findings)
    ]

    scored_findings.sort(
        key=lambda item: (
            item["risk_score"],
            _safe_amount(item.get("amount_at_risk", 0))
        ),
        reverse=True
    )

    for rank, finding in enumerate(scored_findings, start=1):
        finding["priority_rank"] = rank

    return scored_findings
