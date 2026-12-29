"""Read-only template measurements for the deterministic v1 message endpoints."""
import time
from collections import Counter

from pydantic import BaseModel, Field

from app.compression_pipeline import CompressionSegment
from app.experiment_profiles import resolve_experiment_profile
from app.message_compression import ToolResultCompressionPolicy, _tool_content_skip_reason
from app.record_templates import MAX_BYTES, _EXACT, try_template_sections
from app.responses_compression import _estimate_item, _is_input_text_part, _is_message_item

MAX_SOURCES = 32


class TemplateShadow(BaseModel):
    version: int = 1
    reason: str = "no_candidate"
    estimator: str = "service"
    baseline_tokens: int
    candidate_tokens: int
    opportunity_tokens: int = 0
    numeric_sections: int = 0
    fields_sections: int = 0
    matched: int = 0
    literals: int = 0
    verified: bool = False
    elapsed_ms: float = 0
    reasons: dict[str, int] = Field(default_factory=dict)


def measure_templates(request, result, service, profile, *, baseline_tokens, responses,
                      fail_open, user_enabled):
    settings = request.compression_settings
    if not settings or not settings.record_templates_shadow:
        return None
    start = time.perf_counter()
    report = TemplateShadow(baseline_tokens=baseline_tokens, candidate_tokens=baseline_tokens)
    try:
        if settings.mode != "deterministic" or fail_open:
            report.reason = "baseline_unavailable"
        elif (profile.force_keep_tokens or profile.force_drop_phrases or settings.tool_result_policy
              or settings.input_format != "auto" or settings.protection_mode != "hybrid"):
            report.reason = "protected"
        else:
            original = request.input if responses else request.messages
            baseline = result.input if responses else result.messages
            if isinstance(original, str):
                original = [{"role": "user", "content": original}]
                baseline = [{"role": "user", "content": baseline}]
            budget = settings.latency_budget_ms
            deadline = None if budget is None else start + (budget - result.elapsed_ms) / 1000
            _measure(report, original, baseline, service, profile, deadline, responses,
                     responses and isinstance(request.input, list), user_enabled)
            if report.reason in {"timeout", "tokenizer_unavailable", "round_trip_failed"}:
                report = TemplateShadow(reason=report.reason, baseline_tokens=baseline_tokens,
                                        candidate_tokens=baseline_tokens)
    except Exception:
        # Never return a partial win, log an exception containing data or affect the baseline.
        report = TemplateShadow(reason="error", baseline_tokens=baseline_tokens, candidate_tokens=baseline_tokens)
    report.elapsed_ms = round((time.perf_counter() - start) * 1000, 3)
    return report


def _measure(report, original, baseline, service, profile, deadline, responses, serialized, user_enabled):
    def estimate(text):
        return service.estimate_compression_tokens(text, profile)

    def expired():
        return deadline is not None and time.perf_counter() >= deadline

    if len(original) != len(baseline):
        report.reason = "unsupported_structure"
        return
    policy = ToolResultCompressionPolicy()
    preprocessor = service._preprocessor_for_experiment(resolve_experiment_profile("baseline"), profile)
    counts = Counter()
    sources = []
    remaining = MAX_BYTES
    # Work from original text. Match by position only when message and part shapes agree.
    for item, output in zip(original, baseline):
        if expired():
            report.reason = "timeout"
            return
        if not _is_message_item(item):
            continue
        role = item["role"].lower()
        is_tool = role == "tool" and not responses
        content = item.get("content")
        if role not in {"user", "system", "developer"} and not is_tool:
            continue
        target = output.get("content")
        parts = [content] if isinstance(content, str) else content
        targets = [target] if isinstance(target, str) else target
        if not isinstance(parts, list) or not isinstance(targets, list) or len(parts) != len(targets):
            counts["unsupported_structure"] += 1
            continue
        if is_tool and not isinstance(content, str):
            counts["protected"] += 1
            continue
        for index, (part, after) in enumerate(zip(parts, targets)):
            if isinstance(content, str) and isinstance(target, str):
                text, normal = content, target
            elif (isinstance(part, dict) and isinstance(after, dict) and part.get("type") == after.get("type")
                  and (not responses or _is_input_text_part(part))
                  and part.get("type") in {"text", "input_text"}
                  and isinstance(part.get("text"), str) and isinstance(after.get("text"), str)):
                text, normal = part["text"], after["text"]
            else:
                continue
            if expired():
                report.reason = "timeout"
                return
            if len(text) > remaining:
                report.reason = "limit"
                return
            remaining -= len(text.encode())
            if remaining < 0:
                report.reason = "limit"
                return
            if not is_tool and (service._request_requires_exact_output(text) or _EXACT.search(text)):
                report.reason = "protected"
                return
            if not is_tool and (role != "user" or not user_enabled):
                counts["protected"] += 1
                continue
            if is_tool and (text != normal or _tool_content_skip_reason(text)):
                counts["tool_protected"] += 1
                continue
            if "\n" not in text:
                counts["no_candidate"] += 1
                continue
            if len(sources) >= MAX_SOURCES:
                report.reason = "limit"
                return
            sources.append((text, normal, is_tool, output, index))

    accepted = 0
    updated = {}
    for text, normal, tool, output, index in sources:
        if expired():
            report.reason = "timeout"
            return
        raw = estimate(text)
        standard = raw if normal == text else estimate(normal)
        if not raw.tokenizer_backed or not standard.tokenizer_backed or raw.estimator != standard.estimator:
            report.reason = "tokenizer_unavailable"
            return
        if tool and raw.count < policy.min_tokens:
            counts["tool_below_min_tokens"] += 1
            continue
        if "<compress-json" in text.casefold():
            counts["protected"] += 1
            continue
        segments = ([CompressionSegment(text, True, "prose", text)] if tool
                    else preprocessor.prepare(text))
        # Compare alternatives on one source. Never sum competing encodings.
        options = []
        for detector in ("numeric", "fields"):
            if detector == "fields" and (":" not in text or "\n\n" not in text.replace("\r\n", "\n")):
                continue
            attempt, _ = try_template_sections(
                segments, detector=detector, baseline=min(raw, standard, key=lambda v: v.count),
                estimate=estimate, deadline=deadline,
            )
            if attempt.reason in {"round_trip_failed", "timeout", "tokenizer_unavailable"}:
                report.reason = attempt.reason
                return
            options.append((detector, attempt))
        wins = [(name, a) for name, a in options if a.output is not None]
        if not wins:
            counts[next((a.reason for _, a in options if a.reason != "no_candidate"), "no_candidate")] += 1
            continue
        detector, best = min(wins, key=lambda pair: pair[1].estimate.count)
        gain = standard.count - best.estimate.count
        if serialized:
            # Responses accounts for the JSON representation of each entire item,
            # including escaping, rather than the unwrapped text alone.
            before = updated.get(id(output), output)
            replacement = best.output
            if isinstance(before["content"], list):
                replacement = list(before["content"])
                replacement[index] = {**replacement[index], "text": best.output}
            after = {**before, "content": replacement}
            gain = _estimate_item(before, estimate).count - _estimate_item(after, estimate).count
            if gain <= 0:
                counts["no_token_savings"] += 1
                continue
            updated[id(output)] = after
        report.opportunity_tokens += gain
        report.matched += best.matched
        report.literals += best.literals
        if detector == "numeric":
            report.numeric_sections += best.sections
        else:
            report.fields_sections += best.sections
        if tool and gain > raw.count * policy.max_reduction:
            counts["tool_reduction_limit_exceeded"] += 1
            continue
        accepted += gain
        counts["candidate"] += 1

    if expired():
        report.reason = "timeout"
        return
    if report.opportunity_tokens > report.baseline_tokens or accepted > report.baseline_tokens:
        raise ValueError("Inconsistent baseline")
    report.reasons = dict(counts)
    report.verified = report.opportunity_tokens > 0
    report.candidate_tokens = report.baseline_tokens - accepted
    report.reason = ("candidate" if accepted else "tool_reduction_limit_exceeded" if report.verified
                     else counts.most_common(1)[0][0] if counts else "no_eligible_source")
