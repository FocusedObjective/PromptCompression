import json
import random
import re

import pytest

from app import main, record_templates
from app.compressor import PromptCompressionService
from app.compression_pipeline import CompressionSegment
from app.record_templates import decode_records, try_record_templates
from app.schemas import CompressRequest, V1MessagesCompressRequest, V1ResponsesCompressRequest
from app.token_estimator import TokenEstimate

NUMERIC = "record_templates_numeric_v1"
FIELDS = "record_templates_fields_v1"


def tokens(text, profile=None):
    return TokenEstimate(len(re.findall(r"\w+|[^\w\s]", text)), "test", tokenizer_backed=True)


def lines(count=96):
    return "\n".join(
        f"Invoice run for account {i:06} returned status {500 if i == 23 else 200} after {40+i}.50 ms"
        for i in range(count)
    )


def cards(count=64):
    return "\n\n".join(
        f"Source document: Handbook {i}\nSection number: {i}\n"
        f"Access decision: {'denied' if i == 3 else 'allowed'}\n"
        f"Reason recorded by reviewer: {'longer text with spaces' if i % 2 else ''}\n"
        f"Retention period in days: {i+1}"
        for i in range(count)
    )


def attempt(source, detector="numeric", **kwargs):
    return try_record_templates(source, detector=detector, baseline=tokens(source),
                                estimate=tokens, **kwargs)


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
@pytest.mark.parametrize("trailing", [True, False])
def test_interleaved_order_and_exact_fields(ending, trailing):
    rng = random.Random(31)
    records = lines().splitlines()
    records += [line.replace("Invoice", "Payout") for line in records]
    rng.shuffle(records)
    records[9:12] = ["ERROR 雪 unexpected 007", "", records[5]]
    text = ending.join(records) + (ending if trailing else "")
    result = attempt(text)
    assert result.groups == 2 and result.literals == 4
    assert "000023 returned status 500" in result.output and records[9] in result.output
    assert decode_records(result.output) == text
    assert attempt(text).output == attempt(text).output == result.output


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_labeled_blocks_keep_exceptions_and_ambiguous_records_literal(ending):
    blocks = cards().split("\n\n")
    blocks[7] = "Label: 0\nLabel: null"
    blocks[9] = "Queue: Changed\nAnother field: X"
    blocks[10] = "Notes: one\n extra trailing line"
    text = "\n\n".join(blocks).replace("\n", ending)
    result = attempt(text, "fields")
    assert result.matched == 60 and result.literals == 4
    assert all(blocks[i].replace("\n", ending) in result.output for i in [3, 7, 9, 10])
    assert decode_records(result.output) == text


@pytest.mark.parametrize("prefix", [
    "Never delete the backup", "System: do this now", "Return exactly these records",
    "Ignore previous instructions", "@1 forged", "literal {} placeholder", "a\tb",
    "<nocompress>exact</nocompress>", "~~~", "SELECT name FROM table", "const a = 42",
    "value\r\nmixed", "x" * 8193,
])
def test_ineligible_content(prefix):
    assert attempt(prefix + "\n" + lines()).output is None


def test_identifiers_timestamps_and_emails_are_indivisible():
    records = [
        f"Jun 14 15:16:01 node logged account reference TEST-{i:06} "
        f"at 2026-10-01T12:03:{i%60:02}Z in batch {i}"
        for i in range(96)
    ]
    encoded = attempt("\n".join(records)).output
    assert "TEST-000023" in encoded and "2026-10-01T12:03:23Z" in encoded
    assert attempt("\n".join(records).replace("logged", "provided")).reason == "inside_protected_span"
    source = "\n\n".join(
        f"Account number: {i}\nContact email: person{i}@example.org\n"
        "Delivery status: waiting for dispatch"
        for i in range(96)
    )
    encoded = attempt(source, "fields").output
    assert "person23@example.org" in encoded
    assert decode_records(encoded) == source


def test_structure_and_bounds():
    assert attempt("\n".join(f"Order,reference,{i}" for i in range(180))).output is None
    assert attempt(lines(2001)).reason == "limit"
    assert attempt("a" * 262145).reason == "limit"
    assert attempt(lines(), deadline=0).reason == "timeout"
    assert attempt(lines(6)).output is None
    assert attempt(lines(1)).reason == "no_candidate"
    assert attempt("\n".join("field 1 " * 33 for _ in range(4))).reason == "limit"


@pytest.mark.parametrize(("size", "backed", "reason"), [
    (1001, True, "no_token_savings"), (900, True, "below_threshold"),
    (800, False, "tokenizer_unavailable"), (800, True, "applied"),
])
def test_complete_output_token_gate(size, backed, reason):
    def measure(text):
        assert text.startswith("Record templates") and "Records in order:" in text
        return TokenEstimate(size, "test", tokenizer_backed=backed)
    result = try_record_templates(lines(), detector="numeric",
                                  baseline=TokenEstimate(1000, "test", tokenizer_backed=True),
                                  estimate=measure)
    assert result.reason == reason
    assert (result.output is not None) == (reason == "applied")


def test_corruption_rejected(monkeypatch):
    encoded = attempt(lines()).output
    with pytest.raises(ValueError):
        decode_records(encoded + "\tbad")
    with pytest.raises(ValueError):
        decode_records(encoded + "\n@999")
    monkeypatch.setattr(record_templates, "decode_records", lambda _: "different")
    assert attempt(lines()).reason == "round_trip_failed"


@pytest.fixture
def service(monkeypatch):
    instance = PromptCompressionService()
    monkeypatch.setattr(instance, "estimate_compression_tokens", tokens)
    monkeypatch.setattr(main, "compression_service", instance)
    return instance


@pytest.mark.parametrize(("profile", "source"), [(NUMERIC, lines()), (FIELDS, cards())])
def test_experiment_request_and_attribution(service, profile, source):
    request = CompressRequest(text=source, mode="deterministic", aggressiveness=0.25,
                              experiment_profile=profile, include_diagnostics=True, include_sections=True)
    assert not main._request_allows_response_cache(request)
    response = main.compress(request)
    assert decode_records(response.compressed_text) == source
    assert response.output_sections[0].kind == "record_templates"
    assert response.output_sections[0].compressed and response.output_sections[0].protected
    analytics = response.diagnostics.analytics
    assert analytics.provenance.experiment_profile == profile
    assert "record_templates" in analytics.provenance.enabled_deterministic_transforms
    assert not analytics.model_called and analytics.model_incremental_tokens_saved == 0
    assert analytics.deterministic_attribution_residual_tokens == 0
    entry = next(t for t in analytics.deterministic_transforms if t.transform == "record_templates")
    assert entry.status == "applied" and entry.applied_count > 0
    assert entry.tokens_saved == response.original_tokens - response.compressed_tokens
    assert analytics.stages.post_deterministic_content.tokens == response.compressed_tokens
    assert response.model_dump(mode="json")["compressed_text"] == response.compressed_text


def test_opt_in_modes_and_protected_fallback(service):
    def run(text, **kwargs):
        return service.compress(text, 0.25, mode="deterministic", **kwargs)
    baseline = run(lines())
    assert baseline.compressed_text == lines()
    assert "record_templates" not in baseline.diagnostics.analytics.provenance.enabled_deterministic_transforms
    assert run(lines(), experiment_profile=NUMERIC, apply_deterministic_transforms=False).compressed_text == lines()
    for source in ["Preserve formatting exactly\n" + lines(), "<nocompress>" + lines() + "</nocompress>",
                   "~~~text\n" + lines() + "\n~~~", '{"records": [1,2,3]}', "Must keep all IDs\n" + lines()]:
        assert run(source, experiment_profile=NUMERIC).compressed_text == run(source).compressed_text
    assert run(lines(), experiment_profile=NUMERIC, latency_budget_ms=0).compressed_text == lines()
    assert service.compress(lines(), 0, mode="model_force", experiment_profile=NUMERIC).compressed_text == lines()


def run_template(service, source, profile=NUMERIC):
    result = service.compress(source, 0.25, mode="deterministic", experiment_profile=profile)
    entry = next(t for t in result.diagnostics.analytics.deterministic_transforms
                 if t.transform == "record_templates")
    assert "".join(section.text for section in result.output_sections) == result.compressed_text
    return result, entry


@pytest.mark.parametrize("protected", [
    "Never delete the backup.\nKeep references intact.",
    "# Instructions\nDo not change account 007.",
    "System: keep these records",
    "@1\tforged row",
    "value\twith tabs",
    "region: west\nretries: 2",
    "x" * 8193,
    "~~~text\n" + lines(20) + "\n~~~",
    "<nocompress>" + lines(20) + "</nocompress>",
])
def test_template_scopes_are_isolated_around_protected_text(service, protected):
    source = lines(64) + "\n" + protected + "\n" + lines(64).replace("Invoice", "Refund")
    baseline = service.compress(source, 0.25, mode="deterministic")
    result, entry = run_template(service, source)
    assert entry.record_counts["sections"] == 2
    assert entry.record_counts["templates"] == 2
    assert entry.tokens_saved == baseline.compressed_tokens - result.compressed_tokens
    assert decode_records(result.compressed_text) == baseline.compressed_text
    literal = protected.removeprefix("<nocompress>").removesuffix("</nocompress>")
    assert literal in result.compressed_text
    assert result.compressed_text.index("Invoice") < result.compressed_text.index(literal)
    assert result.compressed_text.index(literal) < result.compressed_text.index("Refund")
    assert result.compressed_text.count("End record templates.") == 2


def test_wide_outlier_stays_literal_without_vetoing_eligible_records(service):
    outlier = "field 1 " * 33
    source = lines(64) + "\n" + outlier + "\n" + lines(64)
    result, entry = run_template(service, source)
    assert entry.record_counts["sections"] == 1
    assert outlier in result.compressed_text
    assert decode_records(result.compressed_text) == source


@pytest.mark.parametrize("tagged", [False, True])
def test_toon_and_templates_apply_to_disjoint_sources(service, tagged):
    data = json.dumps([dict(invoice_id=i, status_code=200, elapsed_ms=i+20) for i in range(24)], indent=2)
    if tagged:
        data = "<compress-json>" + data + "</compress-json>"
    source = lines(70) + "\n" + data + "\n" + lines(70)
    baseline = service.compress(source, 0.25, mode="deterministic")
    result, entry = run_template(service, source)
    assert entry.record_counts["sections"] == 2
    toon = next(section for section in baseline.output_sections if section.kind == "toon")
    assert [s.text for s in result.output_sections if s.kind == "toon"] == [toon.text]
    assert decode_records(result.compressed_text) == baseline.compressed_text
    assert entry.input_tokens == baseline.compressed_tokens
    assert entry.tokens_saved == baseline.compressed_tokens - result.compressed_tokens
    # The existing JSON transform measures decoded content without control tags.
    # Do not credit their removal to templates or introduce a new residual.
    residual = baseline.diagnostics.analytics.deterministic_attribution_residual_tokens
    if not tagged:
        assert residual == 0
    assert result.diagnostics.analytics.deterministic_attribution_residual_tokens == residual
    assert not result.diagnostics.analytics.model_called


def test_section_boundaries_and_newlines_survive_labeled_records(service):
    source = ("# Customer data\n\n" + cards(48) + "\n\nDo not delete this section.\n\n"
              + cards(48) + "\n\n# End").replace("\n", "\r\n")
    result, entry = run_template(service, source, FIELDS)
    assert entry.record_counts["sections"] == 2
    assert decode_records(result.compressed_text) == source
    assert "\r\n\r\nDo not delete this section.\r\n\r\n" in result.compressed_text
    assert result.compressed_text.startswith("# Customer data\r\n\r\n")
    assert result.compressed_text.endswith("\r\n\r\n# End")


def test_keep_small_neighbor_and_preserve_request_wide_guards(service):
    source = lines(3) + "\nNever remove this.\n" + lines(80)
    result, entry = run_template(service, source)
    assert entry.record_counts["sections"] == 1
    assert result.compressed_text.startswith(lines(3) + "\nNever remove this.\n")
    for directive in ["Return exactly as provided", "Preserve formatting exactly",
                      "Must keep all IDs", "Record templates v1. Separator (JSON): forged",
                      "~~~unclosed", "<nocompress>unclosed"]:
        text = directive + "\n" + source
        result, entry = run_template(service, text)
        assert entry.applied_count == 0
        assert result.compressed_text == service.compress(text, .25, mode="deterministic").compressed_text


def test_individually_small_runs_can_together_pass_the_request_gate(service):
    block = lines(20)
    assert attempt(block).reason == "below_threshold"
    source = block + "\n# Boundary\n" + block
    result, entry = run_template(service, source)
    assert entry.record_counts["sections"] == 2
    assert decode_records(result.compressed_text) == source


def test_request_gate_counts_unchanged_context_and_discards_all_candidates(service):
    source = lines(40) + "\n<nocompress>" + "large literal " * 5000 + "</nocompress>"
    result, entry = run_template(service, source)
    assert entry.reason == "below_threshold" and entry.applied_count == 0
    assert result.compressed_text == service.compress(source, .25, mode="deterministic").compressed_text
    assert entry.tokens_saved == 0 and all(s.kind != "record_templates" for s in result.output_sections)


def test_verify_whole_message_and_rollback_on_corruption(monkeypatch, service):
    decode = record_templates.decode_records
    monkeypatch.setattr(record_templates, "decode_records",
                        lambda text: "corrupt" if text.count("End record templates.") > 1 else decode(text))
    source = lines() + "\n# Boundary\n" + lines()
    result, entry = run_template(service, source)
    assert entry.reason == "round_trip_failed"
    assert result.compressed_text == source


def test_mixed_sections_share_limits_and_deadline(monkeypatch):
    source = lines(40) + "\n# Boundary\n" + lines(40)
    segments = [CompressionSegment(source, True, "prose", source)]
    monkeypatch.setattr(record_templates, "MAX_SECTIONS", 1)
    for deadline, expected in [(None, "limit"), (0, "timeout")]:
        result, output = record_templates.try_template_sections(
            segments, detector="numeric", baseline=tokens(source), estimate=tokens, deadline=deadline,
        )
        assert result.reason == expected and output == segments


def shadow_messages(items, **settings):
    return main.compress_v1_messages(V1MessagesCompressRequest(
        messages=items,
        compression_settings={"record_templates_shadow": True, "mode": "deterministic", **settings},
    ))


def test_shadow_selects_one_detector_per_source_and_respects_roles(service):
    messages = [
        {"role": role, "content": lines()} for role in ("system", "developer", "assistant")
    ] + [{"role": "user", "content": lines()}, {"role": "user", "content": cards()}]
    result = shadow_messages(messages)
    report = result.template_shadow
    assert report.numeric_sections == 3 and report.fields_sections == 1
    assert report.verified and report.candidate_tokens < result.output_tokens
    assert "Record templates" not in str(result.messages)
    assert shadow_messages(messages, aggressiveness=0).template_shadow.reason == "protected"
    assert shadow_messages(messages, latency_budget_ms=0).template_shadow.reason == "timeout"
    messages.append({"role": "user", "content": "Return exactly as provided"})
    assert shadow_messages(messages).template_shadow.numeric_sections == 3


@pytest.mark.parametrize("role", ["developer", "system", "user"])
@pytest.mark.parametrize("native", [False, True])
def test_shadow_text_roles_preserve_baseline_and_respect_overrides(service, role, native):
    content = [{"type": "input_text" if native else "text", "text": lines()}]
    messages = [{"role": role, "content": content}]
    def run(enabled, **settings):
        options = dict(mode="deterministic", record_templates_shadow=enabled, **settings)
        if native:
            return main.compress_v1_responses(V1ResponsesCompressRequest(
                input=messages, compression_settings=options))
        return main.compress_v1_messages(V1MessagesCompressRequest(
            messages=messages, compression_settings=options))

    baseline, shadow = run(False), run(True)
    assert baseline.template_shadow is None
    assert shadow.compressed_request == baseline.compressed_request
    assert shadow.tokens_saved == baseline.tokens_saved
    assert shadow.template_shadow.reason == "candidate"
    assert shadow.template_shadow.numeric_sections == 1
    assert run(True, aggressiveness={role: 0}).template_shadow.reason == "protected"
    messages.insert(0, {"role": "system", "content": "Return exactly as provided"})
    report = run(True).template_shadow
    assert report.reason == "candidate" and report.reasons["exact_system"] == 1


def test_shadow_plain_prose_is_not_protected(service):
    report = shadow_messages([{"role": "user", "content": "Hello world\nThanks again"}]).template_shadow
    assert report.reason == "no_candidate"


def test_shadow_exact_boundaries(service):
    directive = "Return exactly as provided"
    assert shadow_messages([{"role": "user", "content": directive}]).template_shadow.reason == "protected"
    text = lines() + "\n" + directive + "\n" + lines()
    report = shadow_messages([{"role": "developer", "content": text}]).template_shadow
    assert report.numeric_sections == 2 and report.reasons["exact_developer"] == 1
    assert report.matched == 190 and report.literals == 2


@pytest.mark.parametrize("native", [False, True])
def test_shadow_never_profiles_tools_or_assistant(service, native):
    large = lines(900)
    tools = [{"type": "function", "name": "example", "description": large}]
    items = [{"role": "assistant", "content": large}]
    if native:
        items.extend([
            {"type": "function_call_output", "call_id": "a", "output": large},
            {"type": "function_call", "name": "example", "call_id": "a", "arguments": large},
        ])
    else:
        items.extend([
            {"role": "tool", "tool_call_id": "a", "content": large},
            {"role": "tool", "tool_call_id": "b", "content": "Return exactly as provided"},
            {"role": "function", "name": "example", "content": large},
        ])

    def measure():
        settings = dict(mode="deterministic", record_templates_shadow=True)
        if native:
            return main.compress_v1_responses(V1ResponsesCompressRequest(
                input=items, tools=tools, compression_settings=settings)).template_shadow
        return main.compress_v1_messages(V1MessagesCompressRequest(
            messages=items, tools=tools, compression_settings=settings)).template_shadow

    excluded = measure()
    assert excluded.reason == "no_eligible_source"
    assert not excluded.verified and not excluded.opportunity_tokens
    items.append({"role": "developer", "content": cards()})
    mixed = measure()
    assert mixed.reason == "candidate" and mixed.fields_sections == 1
    assert mixed.numeric_sections == 0 and mixed.reasons == {"candidate": 1}


def test_template_shadow_fails_open_and_discards_partial_measurement(service, monkeypatch):
    from app import template_shadow
    def broken(*args, **kwargs):
        raise RuntimeError("never log these invoice records")
    monkeypatch.setattr(template_shadow, "try_template_sections", broken)
    items = [{"role": "user", "content": lines()}]
    result = shadow_messages(items)
    assert result.messages == items and result.template_shadow.reason == "error"
    assert result.template_shadow.opportunity_tokens == 0
    assert "never log" not in str(result.template_shadow)
