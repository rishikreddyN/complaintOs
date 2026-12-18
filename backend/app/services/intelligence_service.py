"""Evidence-first historical complaint analysis using Hindsight Recall and Reflect."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from app.database.queries import (
    fetch_investigations_for_complaint,
    fetch_resolutions_for_complaint,
    get_complaint_by_id,
)
from app.schemas.intelligence import (
    ComplaintIntelligenceResponse,
    EvidenceReference,
    HistoricalPattern,
    IntelligenceRecommendation,
    OrganizationalInsightsResponse,
    PatternResponse,
)
from app.services.hindsight_service import recall_complaint_experiences, reflect_organizational_insight

COMPLAINT_ID_PATTERN = re.compile(r"\bC\d{3,}\b")
_reflection_cache: dict[str, str] = {}


def _memory_id(memory: Any) -> str | None:
    value = getattr(memory, "id", None) or getattr(memory, "memory_id", None)
    return str(value) if value is not None else None


def _evidence(results: list[Any]) -> list[EvidenceReference]:
    evidence: list[EvidenceReference] = []
    for memory in results:
        text = str(getattr(memory, "text", "") or "").strip()
        if not text:
            continue
        evidence.append(EvidenceReference(
            memory_id=_memory_id(memory),
            complaint_ids=sorted(set(COMPLAINT_ID_PATTERN.findall(text))),
            text=text,
            memory_type=getattr(memory, "type", None),
        ))
    return evidence


def _load_historical_context(evidence: list[EvidenceReference], client: Any | None) -> list[dict[str, Any]]:
    contexts: list[dict[str, Any]] = []
    seen: set[str] = set()
    for reference in evidence:
        for complaint_id in reference.complaint_ids:
            if complaint_id in seen:
                continue
            seen.add(complaint_id)
            complaint = get_complaint_by_id(complaint_id, client=client)
            if not complaint:
                continue
            contexts.append({
                "complaint": complaint,
                "investigations": fetch_investigations_for_complaint(complaint["id"], client=client),
                "resolutions": fetch_resolutions_for_complaint(complaint["id"], client=client),
            })
    return contexts


def _make_patterns(evidence: list[EvidenceReference], contexts: list[dict[str, Any]]) -> list[HistoricalPattern]:
    patterns: list[HistoricalPattern] = []
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    supporting: dict[tuple[str, str], list[str]] = defaultdict(list)
    for context in contexts:
        complaint = context["complaint"]
        complaint_id = complaint["complaint_id"]
        for dimension in ("category", "product", "payment_method", "location"):
            value = complaint.get(dimension)
            if value:
                grouped[dimension][value] += 1
                supporting[(dimension, value)].append(complaint_id)
        for investigation in context["investigations"]:
            cause = investigation.get("confirmed_cause") or investigation.get("suspected_cause")
            if cause:
                dimension = "cause"
                grouped[dimension][cause] += 1
                supporting[(dimension, cause)].append(complaint_id)
        for resolution in context["resolutions"]:
            outcome = resolution.get("outcome")
            if outcome:
                dimension = "outcome"
                grouped[dimension][outcome] += 1
                supporting[(dimension, outcome)].append(complaint_id)

    for dimension, counter in grouped.items():
        for label, count in counter.most_common():
            ids = sorted(set(supporting[(dimension, label)]))
            related_evidence = [ref.memory_id for ref in evidence if set(ids) & set(ref.complaint_ids)]
            verified = "verified"
            if dimension == "cause":
                verified = "verified" if any(
                    investigation.get("confirmed_cause") == label
                    for context in contexts for investigation in context["investigations"]
                ) else "suspected"
            patterns.append(HistoricalPattern(
                dimension=dimension,
                label=label,
                count=count,
                complaint_ids=ids,
                evidence_memory_ids=related_evidence,
                observation=f"Observed {count} recalled complaint record(s) associated with {dimension.replace('_', ' ')} '{label}'.",
                verification=verified,
            ))
    return patterns


def _recommendations(patterns: list[HistoricalPattern], contexts: list[dict[str, Any]]) -> list[IntelligenceRecommendation]:
    attempts: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for context in contexts:
        for resolution in context["resolutions"]:
            attempts.append((context["complaint"], resolution))
    if not attempts:
        return [IntelligenceRecommendation(
            action="Collect additional evidence before selecting an intervention.",
            reason="No recalled historical resolution is available for an evidence-backed recommendation.",
            supporting_complaint_ids=sorted({c["complaint_id"] for c in (context["complaint"] for context in contexts)}),
            historical_outcomes=sorted({r.get("outcome", "unknown") for context in contexts for r in context["resolutions"]}),
            confidence="low",
            cause_verification="insufficient_evidence",
        )]
    by_action: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for complaint, resolution in attempts:
        by_action[resolution.get("action_taken", "Unspecified historical action")].append((complaint, resolution))
    action, action_attempts = max(
        by_action.items(),
        key=lambda item: (sum(row[1].get("outcome") == "successful" for row in item[1]), len(item[1])),
    )
    ids = sorted({complaint["complaint_id"] for complaint, _ in action_attempts})
    outcomes = sorted({
        f"{resolution.get('outcome', 'unknown')} (verified={resolution.get('outcome_verified', False)}, recurrence={resolution.get('recurrence_observed', 'unknown')})"
        for _, resolution in action_attempts
    })
    successful_count = sum(resolution.get("outcome") == "successful" for _, resolution in action_attempts)
    caution_outcomes = {resolution.get("outcome") for _, resolution in action_attempts} & {"failed", "temporary"}
    recurrence_seen = any(resolution.get("recurrence_observed") is True for _, resolution in action_attempts)
    verified_successes = sum(
        resolution.get("outcome") == "successful" and resolution.get("outcome_verified") is True
        for _, resolution in action_attempts
    )
    verified_cause = any(
        investigation.get("confirmed_cause")
        for complaint, _ in action_attempts
        for context in contexts
        if context["complaint"]["complaint_id"] == complaint["complaint_id"]
        for investigation in context["investigations"]
    )
    reason = f"Historical records show this action was attempted {len(action_attempts)} time(s), with {successful_count} successful outcome(s)."
    if caution_outcomes:
        reason += f" The same evidence also contains {', '.join(sorted(caution_outcomes))} outcome(s), so this is not guaranteed."
    if recurrence_seen:
        reason += " Recurrence was observed after at least one attempt."
    confidence = "high" if successful_count >= 3 and verified_successes == successful_count and not recurrence_seen and not caution_outcomes else "medium" if successful_count else "low"
    return [IntelligenceRecommendation(
        action=action,
        reason=reason + " This is historical precedent, not proof of causation.",
        supporting_complaint_ids=ids,
        historical_outcomes=outcomes,
        confidence=confidence,
        cause_verification="verified" if verified_cause else "suspected" if any(context["investigations"] for context in contexts) else "unverified",
    )]


def _recall_query(complaint: dict[str, Any]) -> str:
    fields = [
        complaint.get("category"), complaint.get("product"), complaint.get("payment_method"),
        complaint.get("location"), complaint.get("description"),
    ]
    return "Historical ComplaintOS experiences relevant to: " + ", ".join(str(field) for field in fields if field)


def analyze_complaint(complaint_id: str, *, database_client: Any | None = None) -> ComplaintIntelligenceResponse:
    complaint = get_complaint_by_id(complaint_id, client=database_client)
    if complaint is None:
        raise LookupError("Complaint not found")
    recall = recall_complaint_experiences(_recall_query(complaint))
    evidence = _evidence(recall.get("results", []))
    contexts = _load_historical_context(evidence, database_client)
    patterns = _make_patterns(evidence, contexts)
    recommendations = _recommendations(patterns, contexts) if evidence else [IntelligenceRecommendation(
        action="No recommendation yet.",
        reason="Hindsight returned no relevant historical complaint experience.",
        supporting_complaint_ids=[], historical_outcomes=[], confidence="low", cause_verification="insufficient_evidence",
    )]
    reflection = None
    reflection_status = "not_requested"
    cache_key = _recall_query(complaint)
    if len(evidence) >= 3 and cache_key not in _reflection_cache:
        reflected = reflect_organizational_insight(cache_key)
        reflection_status = reflected.get("status", "error")
        if reflected.get("text"):
            _reflection_cache[cache_key] = reflected["text"]
            reflection = reflected["text"]
    elif cache_key in _reflection_cache:
        reflection_status = "reflected"
        reflection = _reflection_cache[cache_key]
    recall_status = recall.get("status", "error")
    response_status = "analyzed" if evidence else "insufficient_evidence" if recall_status == "recalled" else "unavailable"
    return ComplaintIntelligenceResponse(
        complaint_id=complaint_id,
        status=response_status,
        recall_status=recall_status,
        evidence=evidence,
        patterns=patterns,
        recommendations=recommendations,
        reflection=reflection,
        reflection_status=reflection_status,
    )


def get_patterns() -> PatternResponse:
    recall = recall_complaint_experiences("Recurring complaint categories, products, payment methods, locations, causes, and intervention outcomes")
    evidence = _evidence(recall.get("results", []))
    contexts = _load_historical_context(evidence, None)
    recall_status = recall.get("status", "error")
    status = "available" if evidence else "empty" if recall_status == "recalled" else recall_status
    return PatternResponse(status=status, patterns=_make_patterns(evidence, contexts), evidence=evidence)


def get_insights() -> OrganizationalInsightsResponse:
    query = "High-level organizational insight from recurring customer complaint experiences and historical outcomes"
    if query in _reflection_cache:
        return OrganizationalInsightsResponse(status="available", insights=[{"text": _reflection_cache[query], "evidence": "cached Hindsight Reflect result"}])
    recall = recall_complaint_experiences(query)
    evidence = _evidence(recall.get("results", []))
    if not evidence:
        recall_status = recall.get("status", "error")
        return OrganizationalInsightsResponse(status="empty" if recall_status == "recalled" else recall_status, insights=[])
    reflected = reflect_organizational_insight(query)
    if reflected.get("text"):
        _reflection_cache[query] = reflected["text"]
        return OrganizationalInsightsResponse(status="available", insights=[{"text": reflected["text"], "evidence": [item.model_dump() for item in evidence]}])
    return OrganizationalInsightsResponse(status=reflected.get("status", "error"), insights=[])
