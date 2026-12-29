"""Run and package the expanded, source-aware LongBench compression evaluation.

Generation and review use the existing subscription-authenticated CLI helpers.
Each dataset has its own resumable run; at most three such runs execute together.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import zipfile
from collections import Counter
from statistics import mean
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import codex_benchmark as cb
from scripts.benchmark_sources import canonical_hash, read_jsonl, sha256, write_json
from scripts.quality_validation import freeze, read
from scripts.render_benchmark_report import attach_semantic_review, build_report_data, render_report

DATASETS = ["hotpotqa", "multi_news", "musique", "qasper", "qmsum"]
WORK = ROOT / "data/public-benchmarks/longtext-expanded-20261108"
OUT = ROOT / "outputs/longtext-expanded-benchmark-20261108"


def protocol(work: Path) -> dict:
    cases = read_jsonl(work / "cases.jsonl")
    counts = Counter(c["dataset"] for c in cases)
    if counts != {"longbench/" + d: 20 for d in DATASETS}:
        raise ValueError("Expected the frozen 100-task, five-dataset sample")
    value = {
        "schema": "expanded-longtext-protocol.v1",
        "cases_sha256": canonical_hash(cases),
        "tasks": len(cases), "distinct_source_inputs": len({sha256(c['context']) for c in cases}),
        "dataset_counts": dict(counts), "sample_seed": 42, "repeats": 3,
        "conditions": ["unchanged", "deterministic_only", "full"],
        "answer_calls": 900, "compression_operations": 200,
        "answer_model": "gpt-6.1-terra", "answer_reasoning_effort": "medium",
        "primary_judge": ["gpt-6.1-terra", "low"],
        "secondary_judge": ["gpt-6.1-sol", "low"],
        "compression_aggressiveness": 0.5, "compression_mode": "model_force",
        "compression_endpoint": cb.PUBLIC_COMPRESS_URL,
        "selection": "20 seeded questions per dataset from the same pinned LongBench revision; no outcome-based selection, no truncation, all guard/pass-through cases retained.",
        "scheduling": "Five disjoint dataset runs; seeded shuffled order within each run; at most three CLI calls in flight. All compression finishes before answer generation. Wall times include contention and are not controlled serving latency.",
        "quality": "Official QA F1/ROUGE-L retained. Terra-low screens blinded saved answers with stable source IDs; Sol-low receives flagged full-question batches. Negative findings require source evidence; disagreements remain unresolved. Identical-input controls distinguish generation variance.",
        "regressions": "Inspect source, both answers and judge citations for every corroborated semantic drop or suspected information loss. Keep lexical-only changes separate. Follow-up compression 0.45/0.30 or stronger answer settings are exploratory, separate from the frozen main cohort.",
        "uncertainty": "Questions and distinct source documents, not repeated calls, define sample size; shared-context questions are dependent. No equivalence or non-inferiority claim follows from a null observed decline.",
        "costs": "Frozen dated API-equivalent price scenarios; measured subscription calls are not an API invoice. Validation and diagnostic follow-ups are separate evaluation overhead.",
        "stop_policy": "No automatic retries, model substitutions, public-compressor route changes or authentication fallbacks. Failures preserve artifacts and stop the pipeline.",
    }
    freeze(work / "protocol.json", value)
    return value


def split_manifest(manifest: dict) -> dict[str, dict]:
    """Disjoint, byte-preserving partitions; every case appears exactly once."""
    shards = {}
    for dataset in sorted({r['case']['dataset'] for r in manifest['cases']}):
        shard = {k: copy.deepcopy(v) for k, v in manifest.items() if k != 'manifest_sha256'}
        shard['cases'] = [copy.deepcopy(r) for r in manifest['cases'] if r['case']['dataset'] == dataset]
        shard['source_sha256'] = canonical_hash([r['case'] for r in shard['cases']])
        shard['manifest_sha256'] = canonical_hash(shard)
        shards[dataset.split('/')[-1]] = shard
    return shards


def freeze_shards(work: Path):
    protocol(work)
    manifest = cb.load_manifest(work / 'prepared/manifest.json')
    if canonical_hash([r['case'] for r in manifest['cases']]) != protocol(work)['cases_sha256']:
        raise ValueError('Prepared cohort differs from the frozen source selection')
    for name, shard in split_manifest(manifest).items():
        freeze(work / 'shards' / name / 'manifest.json', shard)
        cb.load_manifest(work / 'shards' / name / 'manifest.json')


def repair_review_exports(directory: Path):
    """Re-export mixed primary-only/escalated rows without touching judgments."""
    review_path = directory/'semantic-review.json'
    review = read(review_path)
    if not review.get('complete') or review['statuses'] != {'ok':review['review_calls']}:
        raise ValueError('Export repair requires complete successful validation')
    before = hashlib.sha256(review_path.read_bytes()).hexdigest()
    for name, rows in [('semantic-review.csv',review['results']),('pair-assessments.csv',review['pair_assessments'])]:
        flat = [{k:v for k,v in row.items() if k not in {'primary_review','secondary_review'} and not isinstance(v,(dict,list))} for row in rows]
        fields = list(dict.fromkeys(k for row in flat for k in row))
        with (directory/name).open('w',encoding='utf-8',newline='') as handle:
            writer = csv.DictWriter(handle,fieldnames=fields)
            writer.writeheader(); writer.writerows(flat)
    if hashlib.sha256(review_path.read_bytes()).hexdigest() != before:
        raise ValueError('Export repair changed source judgments')
    write_json(directory/'csv-export-repair.json',{
        'reason':'The original CSV writer inferred columns from its first row; a later primary-only row added secondary_review=None and raised an extra-field error.',
        'semantic_review_sha256_unchanged':before, 'model_calls':0,
        'repair':'Export the union of scalar columns and keep nested judge objects exclusively in the unchanged JSON.'})


def run_pipeline(work: Path, workers: int, resume_interrupted: bool = False):
    """Separate output directories permit bounded concurrency without shared writes."""
    freeze_shards(work)
    pending = [(d, 'answers') for d in DATASETS]
    running = []
    try:
        while pending or running:
            while pending and len(running) < workers:
                name, stage = pending.pop(0)
                directory = work / 'shards' / name
                if stage == 'answers':
                    command = [sys.executable, str(ROOT/'scripts/codex_benchmark.py'), 'run', '--manifest', str(directory/'manifest.json'), '--out', str(directory/'run'), '--model', 'gpt-6.1-terra', '--reasoning-effort', 'medium', '--repeats', '3', '--seed', '42']
                    if resume_interrupted and name == 'multi_news':
                        command.append('--retry-failed')
                else:
                    data = build_report_data([directory/'run'], ROOT/'data/benchmark_pricing_terra.json')
                    if (directory/'answers.json').exists():
                        data['generated_at'] = read(directory/'answers.json')['generated_at']
                    freeze(directory/'answers.json', data)
                    if (directory/'review/semantic-review.json').exists() and read(directory/'review/semantic-review.json').get('complete'):
                        repair_review_exports(directory/'review')
                        print(f'Reused complete {name} validation; CSV exports verified', flush=True)
                        continue
                    command = [sys.executable, str(ROOT/'scripts/semantic_review.py'), '--report', str(directory/'answers.json'), '--out', str(directory/'review')]
                # Append logs on an explicitly resumed pipeline; successful calls are reused.
                log = (directory/(stage+'.log')).open('a', encoding='utf-8')
                flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0
                process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, creationflags=flags, start_new_session=os.name != 'nt')
                running.append((name, stage, process, log))
                print(f'Started {name}: {stage}', flush=True)
            finished = [item for item in running if item[2].poll() is not None]
            for name, stage, process, log in finished:
                log.close()
                running.remove((name, stage, process, log))
                if process.returncode:
                    directory = work/'shards'/name
                    export_bug = stage == 'review' and "dict contains fields not in fieldnames: 'secondary_review'" in (directory/'review.log').read_text(encoding='utf-8')
                    if export_bug and (directory/'review/semantic-review.json').exists() and read(directory/'review/semantic-review.json').get('complete'):
                        repair_review_exports(directory/'review')
                        print(f'Repaired {name} CSV export; all source judgments unchanged', flush=True)
                    else:
                        raise RuntimeError(f'{name} {stage} failed; inspect {work / "shards" / name / (stage+".log")}; no automatic retry')
                print(f'Completed {name}: {stage}', flush=True)
                if stage == 'answers':
                    pending.insert(0, (name, 'review'))
            if running:
                time.sleep(1)
    finally:
        for name, stage, process, log in running:
            cb.terminate_process_tree(process)
            log.close()


def combine_reviews(reviews: list[dict]) -> dict:
    if not reviews or any(not r.get('complete') for r in reviews):
        raise ValueError('All component validations must be complete')
    result = copy.deepcopy(reviews[0])
    for key in ['results', 'pair_assessments', 'uncompressed_controls', 'secondary_cases', 'source_manifest_hashes']:
        result[key] = [row for r in reviews for row in r[key]]
    if len(set(result['source_manifest_hashes'])) != len(result['source_manifest_hashes']):
        raise ValueError('Overlapping component manifests')
    keys = [(r['case_id'], r['condition'], r['repeat']) for r in result['results']]
    if len(keys) != len(set(keys)):
        raise ValueError('Overlapping component answer mappings')
    for key in ['schema', 'model', 'reasoning_effort', 'secondary_model', 'secondary_reasoning_effort', 'pricing', 'secondary_pricing']:
        if any(r[key] != result[key] for r in reviews):
            raise ValueError('Incompatible validation policies or prices')
    for key in ['review_calls', 'expected_review_calls', 'unique_answer_reviews', 'expected_unique_answers', 'mapped_results', 'expected_results', 'cli_api_equivalent_usd', 'cost_coverage']:
        result[key] = sum(r[key] for r in reviews)
    for key in ['statuses', 'validation_status_counts', 'pair_assessment_counts']:
        result[key] = dict(sum((Counter(r[key]) for r in reviews), Counter()))
    result['component_manifest_sha256'] = [r['manifest_sha256'] for r in reviews]
    result['manifest_sha256'] = canonical_hash(result['component_manifest_sha256'])
    result['calibration'] = {f'{i+1}/{stage}': value for i, r in enumerate(reviews) for stage, value in r['calibration'].items()}
    if not all(x['passed'] for x in result['calibration'].values()):
        raise ValueError('Component calibration failed')
    return result


def paired_source_interval(cases: list[dict], draws: int = 4000) -> dict:
    """Bootstrap source clusters, retaining dependent questions and all repeats."""
    clusters = {}
    question_deltas = []
    for case in cases:
        original = next(v for v in case['variants'] if v['condition'] == 'unchanged')
        full = next(v for v in case['variants'] if v['condition'] == 'full')
        baseline = {r['repeat']: r for r in original['calls']}
        delta = mean(r['score'] - baseline[r['repeat']]['score'] for r in full['calls'])
        question_deltas.append(delta)
        clusters.setdefault(case['original_context_sha256'], []).append(delta)
    groups = list(clusters.values())
    if not groups:
        return {'questions':0, 'source_clusters':0, 'paired_official_delta':None,
                'bootstrap_95_percent_interval':None, 'bootstrap_draws':draws, 'seed':42}
    rng = random.Random(42)
    sampled = sorted(mean(d for group in rng.choices(groups, k=len(groups)) for d in group) for _ in range(draws))
    return {'questions': len(cases), 'source_clusters': len(groups),
            'paired_official_delta': mean(question_deltas),
            'bootstrap_95_percent_interval': [sampled[int(draws*.025)], sampled[min(draws-1,int(draws*.975))]],
            'bootstrap_draws': draws, 'seed': 42,
            'interpretation': 'Exploratory source-cluster percentile bootstrap of per-question mean paired official-score changes. Repeats are retained within questions, not treated as independent documents. Intervals are not adjusted for multiple datasets and do not establish semantic equivalence.'}


def investigation_candidates(data: dict, review: dict) -> list[dict]:
    """Retain full source/answer links for semantic drops and unresolved pairs."""
    cases = {c['id']: c for c in data['cases']}
    candidates = []
    for pair in review['pair_assessments']:
        if pair['condition'] != 'full' or not (pair['corroborated_answer_score_drop'] or pair['assessment'] == 'unresolved_validation'):
            continue
        case = cases[pair['case_id']]
        def answer(condition):
            return next(r for v in case['variants'] if v['condition'] == condition for r in v['calls'] if r['repeat'] == pair['repeat'])
        candidates.append({**pair, 'question': case['question'], 'references': case['references'],
                           'before': answer('unchanged'), 'after': answer('full'),
                           'original_context_sha256': case['original_context_sha256'],
                           'audit_status': 'requires source inspection; no automatic causal attribution'})
    return candidates


def integrity_summary(cases: list[dict]) -> dict:
    categories = Counter()
    guarded = []
    for case in cases:
        variants = {v['condition']: v for v in case['variants']}
        full = variants['full']
        warnings = full['compression'].get('warnings') or []
        failures = [w.removeprefix('output_rejected_integrity_') for w in warnings if w.startswith('output_rejected_integrity_')]
        if not failures:
            continue
        categories.update(failures)
        guarded.append({'case_id':case['id'], 'reported_failure_classes':failures,
                        'returned_original_text':full['after_text'] == variants['unchanged']['after_text'],
                        'returned_deterministic_text':full['after_text'] == variants['deterministic_only']['after_text'],
                        'fallback_recorded':full['compression'].get('token_savings',{}).get('fallback_used')})
    return {'tasks':len(cases), 'guarded_cases':len(guarded), 'reported_failure_categories':dict(categories),
            'original_text_fallbacks':sum(c['returned_original_text'] for c in guarded),
            'deterministic_text_fallbacks':sum(c['returned_deterministic_text'] for c in guarded),
            'cases':guarded,
            'diagnostic_limit':'The retained API diagnostics report the first failing class, not the rejected candidate or exact offending values. Category counts are not exhaustive counts of all failures. Exact-preservation guards can be stricter than semantic necessity; individual true losses versus conservative matches cannot be established from these diagnostics.'}


def compression_disposition(case: dict) -> str:
    full = next(v for v in case['variants'] if v['condition'] == 'full')
    details = full['compression']
    warnings = details.get('warnings') or []
    if any(w.startswith('output_rejected_integrity_') for w in warnings):
        return 'guard_rejected'
    savings = details.get('token_savings') or {}
    if savings.get('model_ran') is False and any(w.startswith('llmlingua_skipped_') for w in warnings):
        return 'intentional_skip'
    if savings.get('model_ran') is True and not savings.get('fallback_used'):
        return 'accepted'
    return 'other'


def scope_analysis(cases: list[dict]) -> dict:
    out = {}
    for scope in ['all', 'accepted', 'guard_rejected', 'intentional_skip', 'other']:
        group = [c for c in cases if scope == 'all' or c['compression_disposition'] == scope]
        before = sum(c['original_context_tokens'] for c in group)
        after = sum(next(v['context_tokens'] for v in c['variants'] if v['condition'] == 'full') for c in group)
        out[scope] = {'tasks':len(group), 'source_inputs':len({c['original_context_sha256'] for c in group}),
                      'original_context_tokens':before, 'full_context_tokens':after,
                      'weighted_context_reduction':1-after/before if before else None,
                      'by_dataset':{d:paired_source_interval([c for c in group if c['dataset'] == 'longbench/'+d]) for d in DATASETS}}
    return out


def frozen_report_data(work: Path) -> dict:
    """Reuse the exact reports validated by the judges; verify every raw answer."""
    parts=[]
    for name in DATASETS:
        directory=work/'shards'/name
        part=read(directory/'answers.json')
        validation_manifest=read(directory/'review/manifest.json')
        if canonical_hash(part)!=validation_manifest['source_report_sha256']:
            raise ValueError('Cached answer report differs from the validator source')
        manifest=cb.load_manifest(directory/'run/manifest.json')
        if {r['manifest_sha256'] for r in part['runs']}!={manifest['manifest_sha256']}:
            raise ValueError('Cached report manifest mismatch')
        latest={r['job_id']:r for r in cb.load_attempts(directory/'run/attempts.jsonl')}
        for case in part['cases']:
            record=next(r for r in manifest['cases'] if r['case']['id']==case['id'])
            for variant in case['variants']:
                prepared=next(v for v in record['variants'] if v['condition']==variant['condition'])
                if variant['after_text']!=prepared['context'] or variant['context_tokens']!=prepared['context_tokens']:
                    raise ValueError('Cached context differs from the frozen manifest')
                for call in variant['calls']:
                    result=latest[cb.job_id(record,prepared,call['repeat'])]
                    raw=(directory/'run'/result['artifact_dir'].replace('\\','/')/'answer.txt').read_text(encoding='utf-8')
                    if call['status']!='ok' or result['status']!='ok' or call['answer']!=raw or call['score']!=result['score'] or sha256(raw)!=result['answer_sha256']:
                        raise ValueError('Cached answer or score differs from raw evidence')
        parts.append(part)
    data=copy.deepcopy(parts[0])
    for key in ['cases','runs','ledger','projection_ledger','review_notes']:
        data[key]=[row for part in parts for row in part[key]]
    if len({c['id'] for c in data['cases']})!=len(data['cases']):raise ValueError('Duplicate cached tasks')
    for part in parts:
        for key in ['model','effort','encoding','pricing','pricing_projections']:
            if part[key]!=data[key]:raise ValueError('Incompatible cached report settings')
    data['cohort']={'tasks':len(data['cases']),'distinct_source_contexts':len({c['original_context_sha256'] for c in data['cases']}),'by_workload':dict(Counter(c['kind'] for c in data['cases']))}
    data['experiment']={key:sum(part['experiment'][key] for part in parts) for key in ['attempts','attempts_without_usage','cli_envelope_api_equivalent_usd']}
    data['experiment']['usage']={key:sum(part['experiment']['usage'].get(key,0) for part in parts) for key in parts[0]['experiment']['usage']}
    data['generated_at']=cb.utc_now()
    data['evidence_verification']={'validated_source_reports':5,'raw_answer_and_score_checks':sum(len(v['calls']) for c in data['cases'] for v in c['variants']),'all_matched':True}
    return data


def build(work: Path, out: Path):
    data = frozen_report_data(work)
    statuses = Counter(r['status'] for c in data['cases'] for v in c['variants'] for r in v['calls'])
    if statuses != {'ok': 900}:
        raise ValueError(f'Incomplete main cohort: {statuses}')
    review = combine_reviews([read(work/'shards'/d/'review/semantic-review.json') for d in DATASETS])
    out.mkdir(parents=True, exist_ok=True)
    write_json(out/'semantic-review.json', review)
    repair_review_exports(out)
    usage=[{**row,'dataset_run':name} for name in DATASETS for row in read(work/'shards'/name/'review/review-usage.json')]
    if abs(sum(r['api_equivalent_usd'] for r in usage)-review['cli_api_equivalent_usd'])>1e-10:
        raise ValueError('Combined review costs do not reconcile')
    write_json(out/'review-usage.json',usage)
    attach_semantic_review(data, out/'semantic-review.json')
    for case in data['cases']:
        case['compression_disposition'] = compression_disposition(case)
    data['expanded_protocol'] = read(work/'protocol.json')
    data['expanded_analysis'] = {
        'by_dataset': {dataset: paired_source_interval([c for c in data['cases'] if c['dataset'] == 'longbench/'+dataset]) for dataset in DATASETS},
        'full_compression_pair_assessments': dict(Counter(p['assessment'] for p in review['pair_assessments'] if p['condition'] == 'full')),
        'unique_answer_statuses': dict(Counter(r['validation_status'] for r in {(r['case_id'], r['answer_id']): r for r in review['results']}.values())),
        'integrity': integrity_summary(data['cases']),
        'by_scope': scope_analysis(data['cases']),
        'primary_scope': 'accepted',
        'analysis_policy': read(work/'analysis-policy.json'),
    }
    if (work/'source-audits.json').exists():
        data['source_audits'] = read(work/'source-audits.json')
        write_json(out/'source-audits.json', data['source_audits'])
    if (work/'diagnostics/csv-export-interruption/recovery.json').exists():
        data['expanded_analysis']['harness_recovery'] = read(work/'diagnostics/csv-export-interruption/recovery.json')
    followup=work/'diagnostics/targeted-regressions/summary.json'
    if followup.exists():
        data['regression_followup']=read(followup)
        write_json(out/'followup-summary.json',data['regression_followup'])
    accepted_ids={c['id'] for c in data['cases'] if c['compression_disposition']=='accepted'}
    accepted_pairs=[p for p in review['pair_assessments'] if p['condition']=='full' and p['case_id'] in accepted_ids]
    data['expanded_analysis']['accepted_quality']={
        'eligible_pairs':len(accepted_pairs),
        'unresolved_pairs':sum(p['before_semantic_score'] is None or p['after_semantic_score'] is None for p in accepted_pairs),
        'corroborated_decline_pairs':sum(p['corroborated_answer_score_drop'] for p in accepted_pairs),
        'corroborated_decline_cases':sorted({p['case_id'] for p in accepted_pairs if p['corroborated_answer_score_drop']})}
    write_json(out/'integrity-guards.json', data['expanded_analysis']['integrity'])
    write_json(out/'regression-review.json', investigation_candidates(data, review))
    write_json(out/'analysis.json', data['expanded_analysis'])
    render_report(data, out/'report.html')
    from scripts.render_benchmark_summary import build as build_summary
    build_summary(out)
    write_json(out/'protocol.json', data['expanded_protocol'])
    for name,source in [('cases.jsonl',work/'cases.jsonl'),('manifest.json',work/'prepared/manifest.json'),('analysis-policy.json',work/'analysis-policy.json'),('validator-export-repair.json',work/'validator-export-repair.json')]:
        if source.exists():shutil.copyfile(source,out/name)
    print(f'Built {out / "report.html"}', flush=True)


def package(work: Path, out: Path):
    if not read(out/'semantic-review.json')['complete']:
        raise ValueError('Cannot package an incomplete validation as final')
    shutil.copytree(work, out/'raw', dirs_exist_ok=True)
    for name in ['expanded_longtext_benchmark.py','investigate_longtext_regressions.py','render_benchmark_summary.py','check_benchmark_report.mjs','codex_benchmark.py','benchmark_sources.py','benchmark_scoring.py','score_toon_benchmark.mjs','semantic_review.py','quality_validation.py','benchmark_costs.py','render_benchmark_report.py','benchmark_report.html']:
        dest = out/'reproduce/scripts'/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/'scripts'/name, dest)
    for name in ['benchmark_pricing_terra.json','benchmark_pricing_sol.json','benchmark_pricing_luna.json','benchmark_pricing_projections.json']:
        dest = out/'reproduce/data'/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/'data'/name, dest)
    shutil.copyfile(ROOT/'requirements-benchmark.txt', out/'reproduce/requirements-benchmark.txt')
    shutil.copyfile(ROOT/'requirements.txt', out/'reproduce/requirements.txt')
    (out/'reproduce/requirements-remote-benchmark.txt').write_text('requests==2.34.2\ntiktoken==0.13.0\nrouge==1.0.1\n',encoding='utf-8')
    for name in ['test_codex_benchmark.py','test_benchmark_report.py','test_semantic_review.py','test_quality_validation.py','test_expanded_longtext_benchmark.py']:
        dest = out/'reproduce/tests'/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'tests'/name,dest)
    (out/'README.txt').write_text(
        'Expanded long-text compression benchmark\n\n'
        '100 LongBench questions across five datasets, 97 distinct source inputs, three repeats per condition.\n'
        'Answer generation: Terra medium. Validation: source-aware Terra low with Sol low escalation.\n'
        'Official QA F1/ROUGE-L and every saved answer remain inspectable.\n\n'
        'The initial report view measures accepted model compressions against matching original controls.\n'
        'Protected fallbacks and intentional skips have separate views; all-input results remain visible.\n'
        'Scope membership uses preparation decisions, never answer quality. Read analysis-policy.json in raw/.\n\n'
        'report.html: portable interactive report, quality coverage, source audits, strikeouts and cost controls.\n'
        'report.json: full source texts, prompts, observed answers and judgments, costs and all decision groups.\n'
        'analysis.json, source-audits.json, integrity-guards.json: calculations and deeper evidence.\n'
        'semantic-review.json: complete combined validation; individual raw/ shard folders retain all citations and calls.\n'
        'raw/: frozen inputs, runs, logs, validator calibration, source audits and exact code snapshots.\n'
        'A CSV export bug interrupted one answer and one review. The two jobs were explicitly replaced; all original artifacts are preserved. Their interrupted usage is unavailable.\n'
        'Costs are dated API-equivalent scenarios, not subscription charges; review overhead is separate.\n\n'
        'Rebuild the report offline, from this directory, after installing reproduce/requirements-remote-benchmark.txt:\n'
        'python reproduce/scripts/expanded_longtext_benchmark.py build --work raw --out rebuilt\n'
        'This makes no compression, answer-generation or judge calls.\n'
        'For fresh answer replication, use reproduce/scripts/codex_benchmark.py run with a frozen raw/shards/<dataset>/manifest.json and a new output directory. Subscription-authenticated Codex CLI is required.\n'
        'The raw/frozen-code folder preserves the exact generation/scoring/validation implementations used.\n'
        'checksums.json covers every packaged member other than itself; archive-validation.json records the verified archive hash. No credential is exported.\n',encoding='utf-8')
    secret = (ROOT/'compress-usagetap-key.local.txt').read_bytes().strip()
    if not secret:
        raise ValueError('Credential scanner requires the local credential for exact matching')
    patterns = [re.compile(rb'sk-(?:proj-)?[A-Za-z0-9_-]{20,}'), re.compile(rb'Bearer\s+[A-Za-z0-9_.-]{20,}')]
    def scan(content):
        if secret in content or any(p.search(content) for p in patterns):
            raise ValueError('Export credential scan failed')
    files = sorted(p for p in out.rglob('*') if p.is_file() and p.name not in ['checksums.json','archive-validation.json','all-results.zip'])
    checksums = {}
    for p in files:
        content = p.read_bytes(); scan(content)
        checksums[p.relative_to(out).as_posix()] = hashlib.sha256(content).hexdigest()
    write_json(out/'checksums.json', checksums)
    with zipfile.ZipFile(out/'all-results.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for p in [*files, out/'checksums.json']:
            z.write(p, p.relative_to(out).as_posix())
    with zipfile.ZipFile(out/'all-results.zip') as z:
        if z.testzip() is not None:
            raise ValueError('Archive integrity failure')
        for name in z.namelist():
            content = z.read(name); scan(content)
            if name != 'checksums.json' and hashlib.sha256(content).hexdigest() != checksums[name]:
                raise ValueError('Archive checksum mismatch')
    write_json(out/'archive-validation.json', {'members':len(files)+1,'credential_scan':'passed on files and decompressed archive members','checksums':'verified','archive_sha256':hashlib.sha256((out/'all-results.zip').read_bytes()).hexdigest()})


def status(work: Path):
    datasets = {}
    for name in DATASETS:
        directory = work/'shards'/name
        attempts = cb.load_attempts(directory/'run/attempts.jsonl')
        latest = {r['job_id']: r for r in attempts}
        review_calls = [read(p) for stage in ['primary','secondary','calibration'] for p in (directory/'review'/stage).glob('*/result.json')]
        datasets[name] = {'answers': dict(Counter(r['status'] for r in latest.values())),
                          'expected_answers': 180,
                          'reviews': dict(Counter(r['status'] for r in review_calls)),
                          'primary_question_batches': len(list((directory/'review/primary').glob('*/result.json'))),
                          'secondary_question_batches': len(list((directory/'review/secondary').glob('*/result.json')))}
    print(json.dumps({'prepared_cases':len(list((work/'prepared/prepared').glob('*.json'))), 'datasets':datasets}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['protocol','freeze','run','build','package','status'])
    parser.add_argument('--work', type=Path, default=WORK)
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--workers', type=int, choices=[1,2,3], default=3)
    parser.add_argument('--resume-interrupted', action='store_true', help='Explicit recovery after the diagnosed CSV coordinator failure; replay the interrupted MultiNews answer only')
    args = parser.parse_args()
    if args.phase == 'protocol': protocol(args.work)
    elif args.phase == 'freeze': freeze_shards(args.work)
    elif args.phase == 'run': run_pipeline(args.work, args.workers, args.resume_interrupted)
    elif args.phase == 'build': build(args.work, args.out)
    elif args.phase == 'status': status(args.work)
    else: package(args.work, args.out)


if __name__ == '__main__':
    main()
