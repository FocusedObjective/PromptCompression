"""Deliver bounded Shadow results before the HTTP request can be suspended."""
import logging
import os
import re
import time

import requests

# Dispatch before this process imported the app is evidence of startup.
# The wait also includes transit, routing, queueing and request validation.
_BOOT_MS = round(time.time() * 1000)
log = logging.getLogger(__name__)


def _measurement(response, context, started, handler_ms, now):
    before = response.original_input_tokens
    saved = max(0, min(before, response.tokens_saved, before - response.output_tokens))
    ratio = 100 * saved / before if before else 0
    elapsed = now - started
    over = elapsed > context["maximum_latency_ms"]
    stats = getattr(response, "item_stats", None) or getattr(response, "message_stats", [])
    skips = list(dict.fromkeys(s.skipped_reason for s in stats if s.skipped_reason))[:10]
    fail = response.fail_open_used
    if fail:
        saved = ratio = 0
    reason = ("latency_budget_exceeded" if over else "transformation_failed" if fail else
              ("compressor_skipped" if skips else "no_savings") if not saved else
              "below_minimum_savings" if ratio < context["minimum_savings_percentage"] else None)
    data = {
        "status": "SHADOW",
        "shadowEvaluationPercentage": context["shadow_evaluation_percentage"],
        "minimumInputTokens": context["minimum_input_tokens"],
        "minimumSavingsPercentage": context["minimum_savings_percentage"],
        "maximumLatencyMs": context["maximum_latency_ms"],
        "decision": "fallback" if over or fail else "skipped" if reason else "bypassed",
        "methodsAttempted": ["deterministic"], "methodsApplied": ["deterministic"] if saved else [],
        "candidateMeasured": bool(saved), "originalTokens": before, "resultTokens": before - saved,
        "savedTokens": saved, "reductionPercentage": ratio, "compressionLatencyMs": elapsed,
        "compressionComputeCostUsd": 0, "financialsEstimated": True,
        "shadowTiming": {"startup": started + 500 < _BOOT_MS,
                         "beforeHandlerMs": max(0, handler_ms - started),
                         "handlerMs": now - handler_ms},
    }
    if reason:
        data["reasonCode"] = reason
    if skips:
        data["skipReasons"] = skips
    if context.get("configuration_updated_at"):
        data["configurationUpdatedAt"] = context["configuration_updated_at"]
    if response.template_shadow is not None:
        data.update(recordTemplatesShadow=True, templateShadow=response.template_shadow.model_dump())
    return data


def publish_shadow(request, response, handler_ms):
    callback = getattr(request, "runtime_result_callback", None)
    if not isinstance(callback, dict) or not request.compression_settings:
        return
    try:
        # Never use an incoming URL as a destination or forward Gateway auth.
        base = os.getenv("USAGETAP_API_BASE_URL", "https://api.usagetap.com").rstrip("/")
        url = base + "/runtime_compression_result"
        if not base.startswith("https://") or callback.get("url") != url:
            return
        context = callback.get("measurement_context", {})
        started = callback.get("started_at_ms")
        now = round(time.time() * 1000)
        if (request.compression_settings.mode != "deterministic" or context.get("status") != "SHADOW"
                or not isinstance(started, int) or not 0 <= now - started <= 600000
                or not re.fullmatch(r"[\w-]{1,200}", callback.get("call_id", ""), re.ASCII)
                or not re.fullmatch(r"[\w-]{1,1024}\.[\w-]{43}", callback.get("token", ""), re.ASCII)):
            return
        data = _measurement(response, context, started, handler_ms, now)
        result = requests.post(
            url, headers={"Authorization": "Bearer " + callback["token"],
                          "Accept": "application/vnd.usagetap.v1+json"},
            json={"callId": callback["call_id"], "runtimeCompression": data},
            timeout=(1, 3), allow_redirects=False,
        )
        if not 200 <= result.status_code < 300:
            log.warning("Shadow callback HTTP %s", result.status_code)
    except Exception:
        # Never log request data, credentials or exception text. Gateway can
        # still persist its local result when delivery fails.
        log.warning("Shadow callback unavailable")
