"""Bounded, request-local record templates for deterministic experiments."""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace

from app.compression_pipeline import CompressionSegment
from app.protected_spans import (
    MACHINE_CRITICAL_SPAN_KINDS,
    critical_clause_spans,
    protected_spans_for_text,
)
from app.token_estimator import TokenEstimate

MAX_BYTES = 256 * 1024
MAX_RECORDS = 2000
MAX_RECORD_BYTES = 8192
MAX_GROUPS = 128
MAX_FIELDS = 32
MAX_SECTIONS = 64
MIN_SAVED = 128
MIN_RATIO = 0.10

_HEADER = "Record templates v1. Separator (JSON): "
_GUIDE = "Each @id row fills {} in its JSON template with tab-separated values in order. Other records are literal."
_START = "\nRecords in order:\n"
_END = "\nEnd record templates."
_NUMBER = re.compile(r"([0-9]+(?:[.:,/-][0-9]+)*)")
_FIELD = re.compile(r"([A-Za-z][A-Za-z0-9 ._-]{0,62}:(?: +|$))(.*)")
_KEY_VALUE = re.compile(r"[A-Za-z_][\w.-]*: +.*")
_UNSAFE = re.compile(
    r"(?im)^[ \t]*(?:@|#!|---|# |(?:system|developer|assistant|user|tool|instructions?|prompt)\s*:|"
    r"(?:def|class|import|from|function|const|let|var|select|insert|update|drop|create|alter|"
    r"return|use|output|ignore|follow|send|write|respond|give|keep|preserve|repeat|print)\b)"
    r"|^[ \t]*[A-Za-z_][\w.\-]*\s*=|[<>{}\x60|\x00]|~~~|=>|:=|&&|===|!=="
    r"|\b(?:never|must|should|shall|unless|cannot|only|except|verbatim|exactly|instructions?|"
    r"do not|don['’]t|ignore previous|delete|remove|tool_call_id|function_call)\b"
)
_EXCEPTION = re.compile(
    r"\b(?:error|fatal|failed|fail|denied|panic|exception|warn|warning)\b"
    r"|\bstatus(?: code)?[ :=]+[45][0-9]{2}\b", re.I,
)
_EXACT = re.compile(
    r"\b(?:verbatim|(?:return|output|copy|reproduce|repeat) exactly|"
    r"(?:keep|preserve) (?:all|every|the original)|do not (?:compress|rewrite)|"
    r"do not (?:edit|alter|modify|change) (?:any|this|the|all|these|my|our))\b", re.I,
)
# These delimiters in a prose segment mean the preprocessor could not establish
# a safe end to a protected block. Never try to infer one from its contents.
_UNRESOLVED_BLOCK = re.compile(
    r"(?:\x60{3}|~{3}|</?[A-Za-z][\w:-]*(?:\s[^<>]*)?/?>|"
    r"(?m:^[ \t]*(?:#!|(?:async +)?def |class |function |SELECT .+ FROM )))", re.I,
)


@dataclass(frozen=True)
class TemplateResult:
    reason: str
    output: str | None = None
    estimate: TokenEstimate | None = None
    groups: int = 0
    matched: int = 0
    literals: int = 0
    elapsed_ms: float = 0.0
    sections: int = 0


def decode_records(encoded: str) -> str:
    """Decode standalone v1 data or independently scoped blocks in mixed text."""
    if _END not in encoded:
        return _decode_block(encoded)
    pieces = []
    cursor = 0
    while (start := encoded.find(_HEADER, cursor)) >= 0:
        end = encoded.index(_END, start)
        pieces.append(encoded[cursor:start])
        pieces.append(_decode_block(encoded[start:end]))
        cursor = end + len(_END)
    if not pieces:
        raise ValueError("Missing template header")
    pieces.append(encoded[cursor:])
    return "".join(pieces)


def _decode_block(encoded: str) -> str:
    header, body = encoded.split(_START, 1)
    first, guide, *definitions = header.split("\n")
    if not first.startswith(_HEADER) or guide != _GUIDE or not definitions:
        raise ValueError("Invalid record header")
    sep = json.loads(first[len(_HEADER):])
    if sep not in ("\n", "\r\n", "\n\n", "\r\n\r\n"):
        raise ValueError("Invalid separator")
    templates = {}
    for i, definition in enumerate(definitions, 1):
        key, value = definition.split(" ", 1)
        template = json.loads(value)
        if key != f"@{i}" or not isinstance(template, str):
            raise ValueError("Invalid template")
        templates[key] = template.split("{}")
    records = []
    for row in body.split(sep):
        if not row.startswith("@"):
            records.append(row)
            continue
        key, *values = row.split("\t")
        pieces = templates.get(key)
        if not pieces or len(pieces) != len(values) + 1:
            raise ValueError("Invalid template row")
        records.append(pieces[0] + "".join(v + p for v, p in zip(values, pieces[1:])))
    return sep.join(records)


def _parts(record: str, detector: str, newline: str) -> list[str] | None:
    """Return alternating exact fragments and candidate fields, ending with a fragment."""
    if not record.strip() or _EXCEPTION.search(record):
        return None
    spans = protected_spans_for_text(record, allowed_kinds=MACHINE_CRITICAL_SPAN_KINDS)
    if any(span.kind not in {"identifier", "uuid", "timestamp", "email", "url"} for span in spans):
        return None
    if detector == "numeric":
        if not re.search(r"[A-Za-z]{3}", record):
            return None
        # Never split an ID, URL or timestamp into unrelated numeric columns.
        # Keep fixed words in the fragments, including nonnumeric identifiers.
        parts = []
        start = 0
        for span in spans:
            if not re.search(r"[0-9]", span.text):
                continue
            parts.extend(_NUMBER.split(record[start:span.start]))
            parts.append(span.text)
            start = span.end
        parts.extend(_NUMBER.split(record[start:]))
        return parts
    parts = [""]
    labels = set()
    for line in record.split(newline):
        field = _FIELD.fullmatch(line)
        if not field:
            return None
        label, value = field.groups()
        normalized = label.rstrip().casefold()
        if normalized in labels:
            return None
        labels.add(normalized)
        parts[-1] += (newline if len(parts) > 1 else "") + label
        parts.extend((value, ""))
    return parts if len(labels) >= 2 else None


def try_record_templates(
    source: str,
    *,
    detector: str,
    baseline: TokenEstimate,
    estimate: Callable[[str], TokenEstimate],
    deadline: float | None = None,
    partial: bool = False,
) -> TemplateResult:
    start = time.perf_counter()
    groups = matched = 0
    records: list[str] = []

    def result(reason: str, output: str | None = None, count: TokenEstimate | None = None) -> TemplateResult:
        return TemplateResult(reason, output, count, groups, matched, len(records) - matched,
                              (time.perf_counter() - start) * 1000)

    def expired() -> bool:
        return deadline is not None and time.perf_counter() >= deadline

    if expired():
        return result("timeout")
    if not baseline.tokenizer_backed:
        return result("tokenizer_unavailable")
    if len(source) > MAX_BYTES or len(source.encode()) > MAX_BYTES:
        return result("limit")
    if detector not in ("fields", "numeric") or "\n" not in source:
        return result("no_candidate")
    newline = "\r\n" if "\r\n" in source else "\n"
    remainder = source.replace(newline, "")
    if ("\r" in remainder or "\n" in remainder or "\t" in source
            or _START in source or _HEADER in source or _END in source):
        return result("invalid_ambiguous_syntax")
    sep = newline if detector == "numeric" else newline * 2
    if source.count(sep) > MAX_RECORDS:
        return result("limit")
    if _UNSAFE.search(source):
        return result("inside_protected_span")
    records = source.split(sep)
    # A final separator is not an extra record.
    suffix = sep if records[-1] == "" else ""
    if suffix:
        records.pop()
    if len(records) > MAX_RECORDS:
        return result("limit")
    if detector == "numeric":
        lines = [line for line in records if line.strip()]
        if len({line.count(",") for line in lines}) == 1 and "," in lines[0]:
            return result("unsupported_structure")
        if sum(bool(_KEY_VALUE.fullmatch(line)) for line in lines) >= 2:
            return result("unsupported_structure")

    families = defaultdict(list)
    oversized = False
    for i, record in enumerate(records):
        if expired():
            return result("timeout")
        if len(record.encode()) > MAX_RECORD_BYTES:
            return result("limit")
        if critical_clause_spans(record):
            return result("inside_protected_span")
        parts = _parts(record, detector, newline)
        if not parts or len(parts) == 1:
            continue
        if len(parts) // 2 > MAX_FIELDS:
            # Keep a wide outlier literal without allocating columns for it.
            oversized = True
            continue
        families[tuple(parts[::2])].append((i, parts[1::2]))

    definitions = []
    rows = records.copy()
    for fragments, members in families.items():
        if expired():
            return result("timeout")
        if len(members) < 3:
            continue
        columns = list(zip(*(values for _, values in members)))
        varying = [i for i, col in enumerate(columns) if len(set(col)) > 1]
        if not varying:
            continue
        template = fragments[0] + "".join(
            ("{}" if i in varying else col[0]) + fragments[i+1]
            for i, col in enumerate(columns)
        )
        if len(template) - 2 * len(varying) < 12:
            continue
        if groups >= MAX_GROUPS:
            return result("limit")
        key = f"@{groups+1}"
        definition = key + " " + json.dumps(template, ensure_ascii=False)
        replacements = [
            (i, "\t".join([key, *(values[j] for j in varying)])) for i, values in members
        ]
        if len(definition) + sum(len(row) for _, row in replacements) >= sum(
            len(records[i]) for i, _ in members
        ):
            continue
        definitions.append(definition)
        groups += 1
        matched += len(members)
        for i, row in replacements:
            rows[i] = row
    if not groups:
        return result("limit" if oversized and not partial else "no_candidate")

    header = "\n".join([_HEADER + json.dumps(sep), _GUIDE, *definitions])
    encoded = header + _START + sep.join(rows) + suffix
    if partial:
        encoded += _END
    try:
        if decode_records(encoded).encode() != source.encode():
            return result("round_trip_failed")
    except ValueError:
        return result("round_trip_failed")
    if expired():
        return result("timeout")
    proposal = estimate(encoded)
    if expired():
        return result("timeout")
    if not proposal.tokenizer_backed or proposal.estimator != baseline.estimator:
        return result("tokenizer_unavailable")
    saved = baseline.count - proposal.count
    if saved <= 0:
        return result("no_token_savings", count=proposal)
    if not partial and saved < max(MIN_SAVED, baseline.count * MIN_RATIO):
        return result("below_threshold", count=proposal)
    return result("applied", encoded, proposal)


def _eligible_ranges(text: str, detector: str, sep: str, *, left: bool, right: bool, protected=None):
    """Find whole-record runs. Leave boundary separators in the literal gaps."""
    start = end = None
    cursor = 0
    for record in text.split(sep):
        stop = cursor + len(record)
        boundary = (
            (protected is not None and protected(record))
            or (cursor == 0 and not left) or (stop == len(text) and not right)
            or "\t" in record or len(record.encode()) > MAX_RECORD_BYTES
            or (detector == "numeric" and _KEY_VALUE.fullmatch(record))
            or _UNSAFE.search(record) or critical_clause_spans(record)
        )
        if boundary:
            if start is not None:
                yield start, end
                start = end = None
        elif record.strip() and (detector == "fields" or re.search(r"[0-9]", record)):
            if start is None:
                start = cursor
            end = stop
        cursor = stop + len(sep)
    if start is not None:
        yield start, end


def try_template_sections(
    segments: list[CompressionSegment],
    *,
    detector: str,
    baseline: TokenEstimate,
    estimate: Callable[[str], TokenEstimate],
    deadline: float | None,
    protected: Callable[[str], bool] | None = None,
) -> tuple[TemplateResult, list[CompressionSegment]]:
    """Compete with the existing pipeline, reusing its non-prose outputs verbatim."""
    start = time.perf_counter()
    groups = matched = literals = sections = attempts = records = 0
    output: list[CompressionSegment] = []
    reference: list[str] = []
    reason = "inside_protected_span"

    def expired() -> bool:
        return deadline is not None and time.perf_counter() >= deadline

    def finish(reason: str, text=None, count=None):
        result = TemplateResult(
            reason, text, count, groups, matched, literals,
            (time.perf_counter() - start) * 1000, sections,
        )
        return result, output if text is not None else segments

    def prose(segment: CompressionSegment) -> bool:
        return segment.compressible and segment.kind == "prose"

    # The input budget is shared across runs. Never scan serialized JSON, TOON,
    # code, protected blocks or earlier aliases for template opportunities.
    sources = [
        s.source_text if prose(s) and s.source_text is not None else s.text
        for s in segments
    ]
    if sum(len(s) for s in sources) > MAX_BYTES or sum(len(s.encode()) for s in sources) > MAX_BYTES:
        return finish("limit")
    if any(_HEADER in text or _END in text for text in sources):
        return finish("invalid_ambiguous_syntax")

    for index, (segment, source) in enumerate(zip(segments, sources)):
        if expired():
            return finish("timeout")
        if protected is None and prose(segment) and _EXACT.search(source):
            return finish("inside_protected_span")
        if not prose(segment) or "\n" not in source or _UNRESOLVED_BLOCK.search(source):
            output.append(segment)
            reference.append(segment.text)
            continue
        if (protected is not None and not attempts and not protected(source)
                and not _UNSAFE.search(source) and not critical_clause_spans(source)):
            # A scanned prose span without a run is not evidence of protection.
            reason = "no_candidate"
        newline = "\r\n" if "\r\n" in source else "\n"
        sep = newline if detector == "numeric" else newline * 2
        records += source.count(sep) + int(not source.endswith(sep))
        if records > MAX_RECORDS:
            return finish("limit")
        ranges = _eligible_ranges(
            source, detector, sep, protected=protected,
            left=index == 0 or segments[index-1].text.endswith("\n"),
            right=index == len(segments)-1 or segments[index+1].text.startswith(("\r\n", "\n")),
        )
        cursor = 0
        for a, b in ranges:
            if expired():
                return finish("timeout")
            block = source[a:b]
            if block.count(sep) < 2:
                continue
            attempts += 1
            if attempts > MAX_SECTIONS:
                return finish("limit")
            # Preserve the original standalone representation when the whole
            # input is eligible. Mixed inputs need an explicit end marker.
            whole = len(segments) == 1 and a == 0 and source[b:] in ("", sep)
            if whole:
                block = source
                b = len(source)
            candidate = try_record_templates(
                block, detector=detector, baseline=baseline if whole else estimate(block),
                estimate=estimate, deadline=deadline, partial=not whole,
            )
            if candidate.reason in {"timeout", "round_trip_failed", "tokenizer_unavailable", "limit"}:
                return finish(candidate.reason)
            if candidate.output is None:
                reason = candidate.reason
                continue
            groups += candidate.groups
            if groups > MAX_GROUPS:
                return finish("limit")
            sections += 1
            matched += candidate.matched
            literals += candidate.literals
            if a > cursor:
                output.append(replace(segment, text=source[cursor:a], source_text=source[cursor:a]))
            output.append(CompressionSegment(candidate.output, False, "record_templates", block))
            cursor = b
            if whole:
                return finish("applied", candidate.output, candidate.estimate)
        if cursor:
            reference.append(source)
            if cursor < len(source):
                output.append(replace(segment, text=source[cursor:], source_text=source[cursor:]))
        else:
            reference.append(segment.text)
            output.append(segment)

    if not sections:
        return finish(reason)
    assembled = "".join(s.text for s in output)
    try:
        if decode_records(assembled).encode() != "".join(reference).encode():
            return finish("round_trip_failed")
    except ValueError:
        return finish("round_trip_failed")
    if expired():
        return finish("timeout")
    total = estimate(assembled)
    if expired():
        return finish("timeout")
    if not total.tokenizer_backed or total.estimator != baseline.estimator:
        return finish("tokenizer_unavailable")
    saved = baseline.count - total.count
    if saved < max(MIN_SAVED, baseline.count * MIN_RATIO):
        return finish("below_threshold" if saved > 0 else "no_token_savings", count=total)
    return finish("applied", assembled, total)
