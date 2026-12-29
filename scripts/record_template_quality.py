"""Paired, answer-key-based QA on synthetic records. No inference unless --run is set."""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import codex_benchmark as cb
from scripts import semantic_review as sr
from scripts.benchmark_sources import sha256, write_json

RULES = (
    "Return a JSON object with a string for each question key. Use the exact field text "
    "including leading and trailing zeros, without units. For an empty field use EMPTY, "
    "for a missing record or field use MISSING. For lists use commas without spaces. "
    "For counts use decimal digits. Use document order, including exceptional records. "
    "Do not explain."
)


def events(seed, size, mixed):
    """Two ledgers can share transaction numbers but have different values and column order."""
    rng = random.Random(seed)
    ids = [f"{i:06d}" for i in rng.sample(range(1000, 99000), size)]
    anomaly = rng.randrange(4, size - 4)
    rare = sorted(rng.sample([i for i in range(size) if abs(i-anomaly) > 2], 4))
    durations = [f"{rng.randrange(10, 950)}.{rng.randrange(10)}0" for _ in ids]
    codes = ["503" if i == anomaly else "202" if i in rare else "200" for i in range(size)]
    source = "# Intake\n" + "\n".join(
        f"Intake operation for transaction {key} returned status {codes[i]} after {durations[i]} ms"
        for i, key in enumerate(ids)
    )
    questions = {
        "incident": ("Which intake transaction returned 503?", ids[anomaly]),
        "neighbor": ("Which intake transaction immediately followed the 503?", ids[anomaly+1]),
        "count": ("How many intake transactions returned 202?", str(len(rare))),
        "ordered": ("List the intake transaction IDs returning 202 in document order.",
                    ",".join(ids[i] for i in rare)),
        "duration": (f"What was the intake duration in ms for {ids[rare[1]]}?", durations[rare[1]]),
        "absent": ("Which intake transaction returned 418?", "MISSING"),
    }
    if mixed:
        routes = [dict(route=i, worker=f"worker-{rng.randrange(1000, 9999)}") for i in range(20)]
        routes[7]["worker"] = f"worker-{seed}"
        source += "\n" + json.dumps(routes, indent=2) + "\n# Settlement\n"
        rng.shuffle(ids)
        times = [str(rng.randrange(100, 900)) for _ in ids]
        source += "\n".join(
            f"Settlement confirmation took {times[i]} ms for transaction {key} on route {i%20}"
            for i, key in enumerate(ids)
        )
        i = ids.index(questions["incident"][1])
        questions.update(
            cross_section=("What was the settlement duration for the intake 503 transaction?", times[i]),
            route_join=("Which worker handled settlement of the intake 503 transaction?",
                        routes[i % 20]["worker"]),
        )
    return source, questions


def tickets(seed, size, mixed):
    rng = random.Random(seed)
    ids = [f"T-{i:05d}" for i in rng.sample(range(1000, 9999), size)]
    denied, empty, extra, target = rng.sample(range(2, size - 2), 4)
    zones = [rng.choice(["West", "North East", "Coast", "Hill"]) for _ in ids]
    times = [str(rng.randrange(1, 750)) for _ in ids]
    deferred = sorted(rng.sample([i for i in range(size) if i != denied], 3))
    records = []
    for i, key in enumerate(ids):
        state = "denied" if i == denied else "pending review" if i in deferred else "approved"
        owner = "" if i == empty else f"team {rng.randrange(10, 80)}"
        records.append(
            f"Ticket reference: {key}\nAssigned service zone: {zones[i]}\n"
            f"Access decision: {state}\nResponsible team: {owner}\n"
            f"Elapsed minutes: {times[i]}" + ("\nEscalation reason: late arrival" if i == extra else "")
        )
    source = "\n\n".join(records)
    questions = {
        "incident": ("Which ticket had access denied?", ids[denied]),
        "neighbor": ("Which ticket immediately preceded the denied ticket?", ids[denied-1]),
        "ordered": ("List all pending review ticket references in document order.",
                    ",".join(ids[i] for i in deferred)),
        "count": ("How many tickets had a pending review decision?", str(len(deferred))),
        "duration": (f"What were the elapsed minutes for {ids[target]}?", times[target]),
        "empty": (f"What is the responsible team for {ids[empty]}?", "EMPTY"),
        "missing": (f"What is the escalation reason for {ids[target]}?", "MISSING"),
        "exception": ("Which ticket was escalated for late arrival?", ids[extra]),
    }
    if mixed:
        # A separate scope uses a new layout for the same keys.
        shuffled = ids.copy()
        rng.shuffle(shuffled)
        reviewers = [f"reviewer {rng.randrange(100, 999)}" for _ in shuffled]
        source += "\n\n# Audit\n\n" + "\n\n".join(
            f"Audit contact: {reviewers[i]}\nRelated ticket: {key}\n"
            f"Verification location: office {rng.randrange(10, 50)}"
            for i, key in enumerate(shuffled)
        )
        questions["cross_section"] = ("Who is the audit contact for the denied ticket?",
                                      reviewers[shuffled.index(ids[denied])])
    return source, questions


def fixtures():
    for detector, builder in (("numeric", events), ("fields", tickets)):
        for seed, size, mixed in [(701, 64, False), (839, 160, False),
                                  (907, 64, True), (1021, 160, True)]:
            source, questions = builder(seed, size, mixed)
            yield f"{detector}-{seed}", detector, size, mixed, source, questions


def prepare():
    from app.compressor import PromptCompressionService
    from app.record_templates import decode_records

    service = PromptCompressionService()
    cases = []
    for name, detector, size, mixed, source, questions in fixtures():
        def compress(profile):
            return service.compress(source, 0.25, mode="deterministic", experiment_profile=profile)

        baseline = compress("baseline")
        proposal = compress(f"record_templates_{detector}_v1")
        analytics = proposal.diagnostics.analytics
        transform = next(t for t in analytics.deterministic_transforms if t.transform == "record_templates")
        if not transform.applied_count or analytics.model_called:
            raise ValueError(f"{name} not a valid template test: {transform.reason}")
        # Only the mixed ledgers also encode JSON. For tickets, templates
        # restore even the trailing space that baseline trims on empty fields.
        reference = baseline.compressed_text if mixed and detector == "numeric" else source
        if decode_records(proposal.compressed_text) != reference:
            raise ValueError(f"{name} does not restore the selected data")
        if mixed and transform.record_counts["sections"] < 2:
            raise ValueError(f"{name} lacks separate template scopes")
        if mixed and detector == "numeric" and not any(s.kind == "toon" for s in proposal.output_sections):
            raise ValueError(f"{name} lacks TOON control")
        variants = {"original": source, "baseline": baseline.compressed_text, "templates": proposal.compressed_text}
        question = "\n".join(f"{key}: {q}" for key, (q, _) in questions.items())
        prompts = {k: cb.render_prompt({"instruction": RULES, "question": question}, text)
                   for k, text in variants.items()}
        cases.append(dict(id=name, detector=detector, size=size, mixed=mixed,
                          sections=transform.record_counts["sections"], prompts=prompts,
                          expected={k: a for k, (_, a) in questions.items()}))
    return cases


def schema(keys):
    return {"type": "object", "additionalProperties": False, "required": list(keys),
            "properties": {k: {"type": "string"} for k in keys}}


def validate(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys) or not all(
        isinstance(v, str) for v in value.values()
    ):
        raise ValueError("Invalid answer shape")
    return value


def compare(expected, original, compressed):
    validate(original, expected)
    validate(compressed, expected)
    return {k: ("retained" if compressed[k] == v else "regression") if original[k] == v
            else ("gain" if compressed[k] == v else "both_wrong") for k, v in expected.items()}


def summarize(cases, responses):
    rows = []
    for case in cases:
        name = case["id"]
        answers = {key: responses.get(sha256(prompt)) for key, prompt in case["prompts"].items()}
        if any(value is None for value in answers.values()):
            continue
        for control in ("original", "baseline"):
            labels = compare(case["expected"], answers[control], answers["templates"])
            for key, label in labels.items():
                rows.append(dict(case=name, detector=case["detector"], question=key, control=control,
                                 expected=case["expected"][key], reference=answers[control][key],
                                 templates=answers["templates"][key], outcome=label))
    return rows


def run(args, cases):
    executable, env = cb.resolve_codex("codex"), cb.child_environment()
    version = cb.preflight(executable, env)
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    jobs = {}
    for case in cases:
        for prompt in case["prompts"].values():
            jobs[sha256(prompt)] = dict(case_id=case["id"], prompt=prompt,
                                        prompt_sha256=sha256(prompt), answer_ids=list(case["expected"]))
    order = list(jobs)
    random.Random(732).shuffle(order)
    manifest = dict(model=args.model, effort=args.reasoning_effort, runner=version,
                    order=order, cases=cases)
    path = out / "manifest.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != manifest:
        raise ValueError("Changed inputs or model. Use a fresh directory.")
    write_json(path, manifest)
    responses = {}
    for i, key in enumerate(order, 1):
        directory = out / key
        if directory.exists():
            result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        else:
            print(f"{args.model} {i}/{len(order)} {jobs[key]['case_id']}", flush=True)
            result = sr.execute_review(args, executable, env, jobs[key], directory,
                                       schema_factory=schema, validator=validate)
        if result["status"] != "ok" or result["prompt_sha256"] != key:
            raise ValueError(f"Unscored call {key}: {result['status']} {result['errors']}")
        responses[key] = result["reviews"]
    rows = summarize(cases, responses)
    write_json(out / "scores.json", rows)
    for control in ("original", "baseline"):
        print(control, Counter(row["outcome"] for row in rows if row["control"] == control))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Invoke the subscription benchmark runner")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--case", action="append", help="Restrict a follow-up to a fixture ID. Repeatable.")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    if args.run and not args.out:
        parser.error("--run requires --out")
    cases = prepare()
    if args.case:
        cases = [case for case in cases if case["id"] in args.case]
        if len(cases) != len(set(args.case)):
            parser.error("Unknown fixture ID")
    for case in cases:
        print(case["id"], case["sections"], "sections", len(case["expected"]), "questions",
              len(set(case["prompts"].values())), "distinct prompts")
    if args.run:
        run(args, cases)


if __name__ == "__main__":
    main()
