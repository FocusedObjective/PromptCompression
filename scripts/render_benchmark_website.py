"""Build the complete website report from frozen evidence; make no service calls."""
from __future__ import annotations

import copy
import csv
import hashlib
import html
import json
import re
import shutil
import sys
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.render_benchmark_report import render_report, attach_semantic_review
from scripts.benchmark_costs import api_cost

OUT = ROOT / 'outputs/longtext-benchmark-website-20261109'
MAIN = ROOT / 'outputs/longtext-expanded-benchmark-20261108'
JSON_SOURCE = ROOT / 'outputs/terra-full-benchmark-20261108-195352'
JSON_WORK = ROOT / 'data/public-benchmarks/structured-json-inclusion-20261109'
FOLLOWUPS = {level: ROOT / f'outputs/longtext-aggressiveness-{tag}-20261109'
             for level, tag in [(.25, '025'), (.15, '015')]}
LABELS = {'hotpotqa': 'HotpotQA', 'multi_news': 'MultiNews', 'musique': 'MuSiQue',
          'qasper': 'Qasper', 'qmsum': 'QMSum'}
PRESERVATION_LABELS = {
    'output_rejected_integrity_protected_span': ('Protected content', 'Content covered by exact-preservation rules failed a check; use fallback text.'),
    'output_rejected_integrity_identifier': ('Identifiers', 'An identifier-like value failed exact preservation; retain the safe version.'),
    'output_rejected_integrity_constraint': ('Constraints', 'A requirement or critical clause failed exact preservation; retain its wording.'),
    'output_rejected_integrity_url': ('Links', 'A URL or link failed exact preservation; retain the safe version.'),
    'output_rejected_integrity_inline_code': ('Code', 'Inline or fenced code failed exact preservation; retain the safe version.'),
    'llmlingua_skipped_exact_output_context': ('Exact-output policy', 'An exact-output phrase triggered a conservative policy skip; the model did not run.'),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def summarize(cases, ledger, condition='full'):
    """Keep unresolved pairs visible and include quality failures in savings."""
    ids = {c['id'] for c in cases}
    costs = [r for r in ledger if r['condition'] == condition and r['case_id'] in ids]
    if any(r['after_including_compression_usd'] is None for r in costs):
        raise ValueError('Unknown compression charge cannot become a savings claim')
    pairs = []
    before_context = after_context = 0
    for case in cases:
        original = next(v for v in case['variants'] if v['condition'] == 'unchanged')
        candidate = next(v for v in case['variants'] if v['condition'] == condition)
        before_context += original['context_tokens']
        after_context += candidate['context_tokens']
        for call in candidate['calls']:
            baseline = next(r for r in original['calls'] if r['repeat'] == call['repeat'])
            if call['status'] != 'ok' or baseline['status'] != 'ok':
                raise ValueError('Incomplete answer coverage')
            pairs.append((case['id'], baseline['semantic_review']['score'], call['semantic_review']['score']))
    if len(costs) != len(pairs):
        raise ValueError('Cost and quality denominators differ')
    resolved = [(case, b, a) for case, b, a in pairs if b is not None and a is not None]
    before = sum(r['before_total_usd'] for r in costs)
    after = sum(r['after_including_compression_usd'] for r in costs)
    return {'tasks': len(cases), 'pairs': len(pairs), 'resolved': len(resolved),
            'unresolved': len(pairs) - len(resolved),
            'correct_before': sum(b == 1 for _, b, a in resolved),
            'correct_after': sum(a == 1 for _, b, a in resolved),
            'regressions': sum(a < b for _, b, a in resolved),
            'regression_cases': sorted({case for case, b, a in resolved if a < b}),
            'before_usd': before, 'after_usd': after,
            'compression_usd': sum(r['compression_usd'] for r in costs),
            'net_saved_usd': before - after,
            'net_saved_fraction': 1 - after / before if before else None,
            'context_before': before_context, 'context_after': after_context,
            'context_saved_fraction': 1 - after_context / before_context if before_context else None}


def followup_rows(main):
    rows = []
    historical = main['regression_followup']['rows']
    for level in [.50, .45, .30]:
        selected = [r for r in historical if r['setting'] == 'terra-medium' and r['aggressiveness'] == level]
        assert len(selected) == 2
        assert all(r['semantic_before'] == 1 and r['resolved_pairs'] == 3 for r in selected)
        accepted = [r for r in selected if not any(w.startswith('output_rejected_integrity_') for w in r['compression_warnings'])]
        def savings(group):
            before = sum(r['before_api_equivalent_usd'] for r in group)
            after = sum(r['after_api_equivalent_usd'] for r in group)
            return 1 - after / before if before else None
        vx = next(r for r in selected if '/cef9105b' in r['case_id'])
        verdicts = Counter(v for r in selected for v in r['candidate_verdicts'])
        rows.append({'level': level, 'overall_cost_saved': savings(selected), 'accepted_cost_saved': savings(accepted),
                     'vx_context_saved': vx['context_reduction'], 'correct_before': 6, 'correct_after': verdicts['correct'],
                     'partial': verdicts['partially_correct'], 'unresolved': verdicts['uncertain'],
                     'answers': 6, 'accepted_cases': len(accepted), 'protected_cases': 2 - len(accepted), 'period': 'initial targeted follow-up'})
    for level, directory in FOLLOWUPS.items():
        data = read(directory / 'detailed-report.json')
        comparison = read(directory / 'results.json')
        selected = [r for r in comparison['rows'] if r['aggressiveness'] == level]
        accepted_ids = {r['case_id'] for r in selected if not r['fallback']}
        full = summarize(data['cases'], data['ledger'])
        accepted = summarize([c for c in data['cases'] if c['id'] in accepted_ids], data['ledger'])
        vx = next(r for r in selected if '/cef9105b' in r['case_id'])
        rows.append({'level': level, 'overall_cost_saved': full['net_saved_fraction'],
                     'accepted_cost_saved': accepted['net_saved_fraction'], 'vx_context_saved': vx['context_reduction'],
                     'correct_before': full['correct_before'], 'correct_after': full['correct_after'],
                     'partial': sum(r['partial'] for r in selected), 'unresolved': full['unresolved'],
                     'answers': full['pairs'], 'accepted_cases': len(accepted_ids), 'protected_cases': len(selected)-len(accepted_ids),
                     'period': 'later targeted follow-up'})
    return rows


def preservation_decisions(cases):
    """One first-recorded reason per preserved input, not per answer repeat."""
    records = []
    for case in cases:
        decision = case['compression_disposition']
        if decision not in {'guard_rejected', 'intentional_skip'}:
            continue
        variant = next(v for v in case['variants'] if v['condition'] == 'full')
        prefix = 'output_rejected_integrity_' if decision == 'guard_rejected' else 'llmlingua_skipped_'
        reasons = [w for w in variant['compression'].get('warnings', []) or [] if w.startswith(prefix)]
        if not reasons:
            raise ValueError('Preservation decision has no recorded reason')
        reason = reasons[0]
        label, description = PRESERVATION_LABELS.get(reason, ('Other recorded reason', 'The service recorded a preservation decision.'))
        records.append({'case_id': case['id'], 'decision': decision, 'recorded_reason': reason, 'label': label, 'description': description})
    counts = Counter(r['recorded_reason'] for r in records)
    grouped = [{'recorded_reason': reason, 'label': PRESERVATION_LABELS.get(reason, ('Other recorded reason', ''))[0],
                'inputs': count, 'decision': next(r['decision'] for r in records if r['recorded_reason'] == reason)}
               for reason, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
    return {'total_inputs': len(records), 'by_reason': grouped, 'inputs': records,
            'counting': 'First recorded reason per input; guard fallbacks and explicit policy skips remain distinct. Rejected drafts are not retained, so these are not counts of proven answer errors prevented.'}


def structured_summary(data):
    conditions = {name: summarize(data['cases'], data['ledger'], name) for name in ['json_minified', 'deterministic_only', 'full']}
    full = conditions['full']; mini = conditions['json_minified']
    return {'tasks': len(data['cases']), 'distinct_inputs': len({c['original_context_sha256'] for c in data['cases']}),
            'conditions': conditions, 'net_cost_saved_vs_minified': 1-full['after_usd']/mini['after_usd'],
            'context_saved_vs_minified': 1-full['context_after']/mini['context_after'],
            'official_correct_full': sum(call['score'] == 1 for c in data['cases'] for v in c['variants'] if v['condition'] == 'full' for call in v['calls']),
            'official_correct_by_condition': {name: sum(call['score'] == 1 for c in data['cases'] for v in c['variants'] if v['condition'] == name for call in v['calls']) for name in conditions},
            'model_stage_skipped_inputs': sum(next(v for v in c['variants'] if v['condition'] == 'full')['compression']['token_savings']['model_ran'] is False for c in data['cases']),
            'basis': 'Existing ten-task structured JSON cohort, revalidated separately. Not pooled with expanded long text. Structural savings remain included when the lossy model stage is skipped.'}


def metrics(data):
    groups = {scope: summarize([c for c in data['cases'] if scope == 'all' or c['compression_disposition'] == scope], data['ledger'])
              for scope in ['all', 'accepted', 'guard_rejected', 'intentional_skip']}
    accepted = groups['accepted']
    frozen = data['expanded_analysis']['accepted_quality']
    assert (accepted['pairs'], accepted['unresolved'], accepted['regressions'], accepted['regression_cases']) == (
        frozen['eligible_pairs'], frozen['unresolved_pairs'], frozen['corroborated_decline_pairs'], frozen['corroborated_decline_cases'])
    datasets = {name: summarize([c for c in data['cases'] if c['dataset'] == 'longbench/' + name], data['ledger']) for name in LABELS}
    return {'groups': groups, 'datasets': datasets, 'followups': followup_rows(data), 'preservation': preservation_decisions(data['cases'])}


def esc(value):
    return html.escape(str(value), quote=True)


def pct(value):
    if value is None:
        return '—'
    return f'{100 * value:.2f}%' if 0 < abs(value) < .0005 else f'{100 * value:.1f}%'


def usd(value):
    return f'${value:.4f}'


def table(headers, rows, caption=''):
    return (f'<div class="table-scroll" tabindex="0" role="region" aria-label="{esc(caption or headers[0] + " comparison")}"><table>{f"<caption>{esc(caption)}</caption>" if caption else ""}'
            + '<thead><tr>' + ''.join(f'<th scope="col">{esc(h)}</th>' for h in headers)
            + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in row) + '</tr>' for row in rows)
            + '</tbody></table></div>')


def card(label, value, note):
    return f'<article class="metric"><span>{esc(label)}</span><strong>{esc(value)}</strong><small>{esc(note)}</small></article>'


def normalized_cost_chart(groups):
    parts = []
    for label, stats in groups:
        after = 100 * stats['after_usd'] / stats['before_usd']
        parts.append(f'<div class="cost-group"><h3>{esc(label)}</h3>' + ''.join(
            f'<div class="bar-row"><span>{name}</span><div class="bar-track"><div class="bar {kind}" style="width:{value:.4f}%"></div></div><b>${value:.1f}</b></div>'
            for name, value, kind in [('Original', 100, 'before'), ('After + fees', after, 'after')]) + '</div>')
    description = '; '.join(f'{label}: ${100 * s["after_usd"] / s["before_usd"]:.1f} after fees per $100 original cost' for label, s in groups)
    return '<div class="cost-chart" role="img" aria-label="' + esc(description) + '">' + ''.join(parts) + '</div>'


def build():
    data = read(MAIN / 'report.json')
    stats = metrics(data)
    json_data = read(JSON_WORK / 'answers.json')
    generation_time = json_data['generated_at']
    attach_semantic_review(json_data, JSON_WORK / 'review/semantic-review.json')
    json_data['generated_at'] = generation_time
    json_data['quality_revalidation'] = {'tasks': len(json_data['cases']), 'secondary_question_batches': len(json_data['semantic_review']['secondary_cases'])}
    json_calls = [call for case in json_data['cases'] for variant in case['variants'] for call in variant['calls']]
    json_data['experiment'] = {'attempts': len(json_calls), 'attempts_without_usage': sum(not call.get('usage') for call in json_calls),
        'usage': {key: sum((call.get('usage') or {}).get(key, 0) for call in json_calls) for key in ['input_tokens','cached_input_tokens','cache_write_input_tokens','output_tokens','reasoning_output_tokens']},
        'cli_envelope_api_equivalent_usd': sum(api_cost(call['usage']['input_tokens'], call['usage']['output_tokens'], json_data['pricing'], cached_tokens=call['usage'].get('cached_input_tokens',0), write_30m_tokens=call['usage'].get('cache_write_input_tokens',0))['total'] for call in json_calls)}
    json_stats = structured_summary(json_data); stats['structured_json'] = json_stats
    roundtrip = read(JSON_WORK / 'roundtrip.json')
    assert roundtrip['status'] == 'passed' and roundtrip['cases'] == json_stats['tasks'] == 10
    json_stats['roundtrip'] = roundtrip
    json_stats['revalidation'] = {key: json_data['semantic_review'][key] for key in ['review_calls','mapped_results','unique_answer_reviews','validation_status_counts','complete']}
    jf = json_stats['conditions']['full']; jm = json_stats['conditions']['json_minified']
    assert jf['correct_after'] == jf['resolved'] == jf['pairs'] == 30 and jf['unresolved'] == 0
    groups = stats['groups']; full = groups['all']; accepted = groups['accepted']
    assert full['tasks'] == 100 and accepted['tasks'] == 43
    assert full['pairs'] == 300 and accepted['resolved'] == 109
    OUT.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).with_name('benchmark_website.html').read_text(encoding='utf-8')
    cards = ''.join([card('Net cost saved · all inputs', pct(full['net_saved_fraction']), '100 questions; fees included'),
                     card('Net cost saved · accepted', pct(accepted['net_saved_fraction']), '43 accepted inputs, including quality failures'),
                     card('Context tokens saved · all inputs', pct(full['context_saved_fraction']), 'All decisions included'),
                     card('Context tokens saved · accepted', pct(accepted['context_saved_fraction']), 'Context reduction is separate from cost savings'),
                     card('Accepted model compressions', '43/100', '56 protected fallbacks; 1 intentional skip'),
                     card('Correct answers · accepted', f'{accepted["correct_after"]}/{accepted["resolved"]}', f'Original: {accepted["correct_before"]}/{accepted["resolved"]}; resolved pairs only'),
                     card('Answer regressions · accepted', str(accepted['regressions']), f'Across {len(accepted["regression_cases"])} questions, at aggressiveness 0.50'),
                     card('Unresolved comparisons · accepted', f'{accepted["unresolved"]}/{accepted["pairs"]}', 'Kept visible; never counted as passes')])
    json_cards = ''.join([card('Net cost saved · JSON', pct(jf['net_saved_fraction']), 'Compared with original formatted JSON; fees included'),
                          card('Context tokens saved · JSON', pct(jf['context_saved_fraction']), '16.4% fewer than already-minified JSON'),
                          card('Correct answers · JSON', f'{json_stats["official_correct_full"]}/{jf["pairs"]}', 'Official scorer and both source-aware reviewers agree'),
                          card('Lossless JSON inputs', f'{roundtrip["cases"]}/{json_stats["tasks"]}', 'All transformed representations reconstruct the original data')])
    cost_rows = [[label, str(groups[key]['tasks']), usd(groups[key]['before_usd']), usd(groups[key]['after_usd']), usd(groups[key]['compression_usd']), pct(groups[key]['net_saved_fraction'])]
                 for key, label in [('all', 'Entire workload'), ('accepted', 'Accepted compression'), ('guard_rejected', 'Protected fallback'), ('intentional_skip', 'Intentional skip')]]
    for row in cost_rows: row[0] = 'Long text · ' + row[0].lower()
    cost_rows.insert(0, ['JSON · full service', '10', usd(jf['before_usd']), usd(jf['after_usd']), usd(jf['compression_usd']), pct(jf['net_saved_fraction'])])
    json_condition_table = table(['Representation', 'Net cost saved vs original', 'Context saved vs original', 'Correct · official', 'Correct · source-aware', 'Unresolved'],
        [[label, pct(json_stats['conditions'][key]['net_saved_fraction']), pct(json_stats['conditions'][key]['context_saved_fraction']), f'{json_stats["official_correct_by_condition"][key]}/{json_stats["conditions"][key]["pairs"]}',
          f'{json_stats["conditions"][key]["correct_after"]}/{json_stats["conditions"][key]["resolved"]}', str(json_stats['conditions'][key]['unresolved'])]
         for key, label in [('json_minified', 'Minified JSON'), ('deterministic_only', 'Structural compression only'), ('full', 'Full service')]])
    json_rows = []
    for c in json_data['cases']:
        s = summarize([c], json_data['ledger']); mini = next(v for v in c['variants'] if v['condition']=='json_minified')
        json_rows.append([f'<a href="json-explore.html?case={quote(c["id"],safe="")}">{esc(c["dataset"].split("/")[-1])} · {esc(c["id"].split("/")[-1])}</a>',
                          pct(s['net_saved_fraction']), pct(s['context_saved_fraction']), pct(1-s['context_after']/mini['context_tokens']),
                          f'{s["correct_after"]}/{s["pairs"]}', 'Verified'])
    json_table = table(['JSON example', 'Net cost saved', 'Context saved vs original', 'Context saved vs minified', 'Correct', 'Round-trip'], json_rows)
    example = next(c for c in json_data['cases'] if c['id']=='toon/analytics/q75')
    example_before = next(v['after_text'] for v in example['variants'] if v['condition']=='unchanged')
    example_after = next(v['after_text'] for v in example['variants'] if v['condition']=='full')
    assert all(next(v['after_text'] for v in c['variants'] if v['condition']=='full') == next(v['after_text'] for v in c['variants'] if v['condition']=='deterministic_only') for c in json_data['cases'])
    json_example = f'<div class="json-example"><div><h3>Original JSON</h3><pre>{esc(example_before)}</pre></div><div><h3>Compressed representation</h3><pre>{esc(example_after)}</pre></div></div>'
    quality_rows = [[label, f'{groups[key]["correct_before"]}/{groups[key]["resolved"]}', f'{groups[key]["correct_after"]}/{groups[key]["resolved"]}', str(groups[key]['unresolved']), str(groups[key]['regressions'])]
                    for key, label in [('accepted', 'Accepted compression'), ('guard_rejected', 'Protected fallback'), ('intentional_skip', 'Intentional skip'), ('all', 'Entire workload')]]
    decision_rows = [[label, str(groups[key]['tasks']), pct(groups[key]['context_saved_fraction']), pct(groups[key]['net_saved_fraction']), note]
                     for key, label, note in [('accepted', 'Compress', 'Quality failures remain in this group.'), ('guard_rejected', 'Preserve via fallback', 'Rejected drafts were never used for answers.'), ('intentional_skip', 'Intentionally skip', 'Preserve the source; no compression expected.')]]
    preservation = stats['preservation']
    assert preservation['total_inputs'] == groups['guard_rejected']['tasks'] + groups['intentional_skip']['tasks']
    frozen_categories = data['expanded_analysis']['integrity']['reported_failure_categories']
    assert {r['recorded_reason'].removeprefix('output_rejected_integrity_'): r['inputs'] for r in preservation['by_reason'] if r['decision'] == 'guard_rejected'} == frozen_categories
    reason_rows = [[esc(r['label']), str(r['inputs']), 'Guard fallback' if r['decision'] == 'guard_rejected' else 'Policy skip', esc(PRESERVATION_LABELS.get(r['recorded_reason'], ('', 'Recorded preservation decision.'))[1])]
                   for r in preservation['by_reason']]
    max_count = max(r['inputs'] for r in preservation['by_reason'])
    reason_bars = '<div class="reason-chart" role="img" aria-label="Preservation reasons: protected content 25, identifiers 25, constraints 3, links 2, code 1, exact-output policy 1.">' + ''.join(
        f'<div class="reason-row"><span>{esc(r["label"])}</span><div class="bar-track"><div class="bar after" style="width:{100*r["inputs"]/max_count:.3f}%"></div></div><b>{r["inputs"]}</b></div>'
        for r in preservation['by_reason']) + '</div>'
    reason_by_case = {r['case_id']: r for r in preservation['inputs']}
    dataset_rows = []
    for name, s in stats['datasets'].items():
        ac = sum(c['compression_disposition'] == 'accepted' for c in data['cases'] if c['dataset'] == 'longbench/' + name)
        dataset_rows.append([LABELS[name], str(s['tasks']), str(ac), pct(s['net_saved_fraction']), pct(s['context_saved_fraction']),
                             f'{s["correct_before"]}/{s["resolved"]} → {s["correct_after"]}/{s["resolved"]}', str(s['unresolved']), str(s['regressions'])])
    followup_table = table(['Level', 'Net cost saved · both cases', 'Net cost saved · accepted', 'VX context saved', 'Correct before → after', 'Protected inputs'],
        [[f'{r["level"]:.2f}', pct(r['overall_cost_saved']), pct(r['accepted_cost_saved']), pct(r['vx_context_saved']),
          f'{r["correct_before"]}/6 → {r["correct_after"]}/6', f'{r["protected_cases"]}/2'] for r in stats['followups']],
        'Targeted follow-ups: two previously failing news inputs, three answers per case and setting')
    followup_bars = '<div class="followup-bars" role="img" aria-label="Correct-answer follow-ups: net cost savings on the accepted VX input were 7.2 percent at 0.30, 6.6 percent at 0.25 and 2.1 percent at 0.15.">' + ''.join(
        f'<div class="followup-row"><span>Level {r["level"]:.2f}</span><div class="bar-track"><div class="bar after" style="width:{100*r["accepted_cost_saved"]:.4f}%"></div></div><b>{pct(r["accepted_cost_saved"])}</b><span>{r["correct_after"]}/6 correct</span></div>'
        for r in stats['followups'] if r['level'] <= .30) + '</div>'
    audits = ''.join(f'<details><summary>{esc(LABELS.get(a["case_id"].split("/")[1], "Source audit"))} · {esc(a["case_id"].split("/")[-1][:8])}</summary><p>{esc(a["conclusion"])}</p>'
                    + (f'<blockquote>Compressed: {esc(a["compressed_evidence"])}</blockquote>' if a.get('compressed_evidence') else '')
                    + ''.join(f'<blockquote>Original: {esc(e["quote"])}</blockquote>' for e in a.get('source_evidence', []))
                    + f'<p><a href="explore.html?case={quote(a["case_id"], safe="")}">Inspect this input and its answers</a></p></details>' for a in data.get('source_audits', []))
    stronger = [r for r in data['regression_followup']['rows'] if r['setting'] != 'terra-medium']
    stronger_table = table(['Case', 'Answer model / effort', 'Level', 'Correct', 'Partly correct', 'Unresolved'],
        [['Mali' if '/5021490f' in r['case_id'] else 'VX', esc(r['setting']), f'{r["aggressiveness"]:.2f}', str(r['candidate_verdicts'].count('correct')),
          str(r['candidate_verdicts'].count('partially_correct')), str(r['candidate_verdicts'].count('uncertain'))] for r in stronger])
    case_rows = []
    for case in sorted(data['cases'], key=lambda c: (c['dataset'], c['id'])):
        s = summarize([case], data['ledger']); code = case['id'].split('/')[-1][:8]
        case_rows.append([f'<a href="explore.html?case={quote(case["id"], safe="")}">{esc(LABELS[case["dataset"].split("/")[-1]])} · {esc(code)}</a>',
                          esc({'accepted': 'Accepted', 'guard_rejected': 'Fallback', 'intentional_skip': 'Skip'}[case['compression_disposition']]),
                          esc(reason_by_case[case['id']]['label']) if case['id'] in reason_by_case else '—',
                          pct(s['net_saved_fraction']), pct(s['context_saved_fraction']), f'{s["correct_before"]}/{s["resolved"]} → {s["correct_after"]}/{s["resolved"]}' if s['resolved'] else 'No resolved pairs', str(s['unresolved']), str(s['regressions'])])
    replacements = {'__CARDS__': cards, '__JSON_CARDS__': json_cards, '__JSON_CONDITIONS__': json_condition_table,
                    '__JSON_CASES__': json_table, '__JSON_EXAMPLE__': json_example,
                    '__COST_CHART__': normalized_cost_chart([('JSON · 10 inputs', jf), ('Long text · all 100 inputs', full), ('Long text · 43 accepted inputs', accepted)]),
                    '__COST_TABLE__': table(['Scope', 'Inputs', 'Original cost', 'After + fees', 'Compression fees', 'Net cost saved'], cost_rows),
                    '__QUALITY_TABLE__': table(['Scope', 'Correct · original', 'Correct · candidate', 'Unresolved pairs', 'Observed regressions'], quality_rows),
                    '__DECISION_TABLE__': table(['Decision', 'Inputs', 'Context saved', 'Net cost saved', 'Interpretation'], decision_rows),
                    '__PRESERVATION_REASONS__': reason_bars + table(['Recorded reason', 'Inputs', 'Decision', 'Why preserve'], reason_rows),
                    '__DATASET_TABLE__': table(['Benchmark', 'Questions', 'Accepted', 'Net cost saved', 'Context saved', 'Correct · original → candidate', 'Unresolved', 'Regressions'], dataset_rows),
                    '__FOLLOWUP_TABLE__': followup_table, '__FOLLOWUP_BARS__': followup_bars, '__AUDITS__': audits,
                    '__STRONGER_TABLE__': stronger_table,
                    '__CASE_TABLE__': table(['Input / answers', 'Decision', 'Preservation reason', 'Net cost saved', 'Context saved', 'Correct · original → candidate', 'Unresolved', 'Regressions'], case_rows)}
    for marker, content in replacements.items():
        template = template.replace(marker, content)
    assert not re.search(r'__[A-Z_]+__', template)
    (OUT / 'index.html').write_text(template, encoding='utf-8')
    # All original source text, answers and judgments remain available in the explorer.
    explorer = copy.deepcopy(data)
    explorer['website_followups'] = {str(level): read(directory / 'detailed-report.json') for level, directory in FOLLOWUPS.items()}
    explorer['website_summary'] = stats
    render_report(explorer, OUT / 'explore.html')
    rendered = (OUT / 'explore.html').read_text(encoding='utf-8')
    rendered = rendered.replace('<header><div class="eyebrow">', '<nav class="section"><a href="index.html">← Full report: TL;DR, savings and correct answers</a></nav><header><div class="eyebrow">', 1)
    rendered = rendered.replace('<div id="regression-followup"></div>', '<div id="regression-followup"></div><div id="website-later-followups"></div>', 1)
    rendered = rendered.replace('selectCase();reset();for(const id', "if(typeof URLSearchParams!=='undefined'&&window.location){const requested=new URLSearchParams(window.location.search).get('case'),index=D.cases.findIndex(c=>c.id===requested);if(index>=0)$('case-select').value=String(index)}selectCase();reset();for(const id", 1)
    # Append the later studies to the existing deeper evidence viewer without changing any scores.
    marker = "if(D.regression_followup)$('model-projection-note')"
    addition = "if(D.website_followups){$('website-later-followups').innerHTML=Object.entries(D.website_followups).map(([level,run])=>`<details><summary>Complete ${esc(level)} follow-up answers and reviews</summary>${run.cases.map(c=>`<h3>${esc(c.id)}</h3>${c.variants.map(v=>`<h4>${esc(names[v.condition])}</h4><div class=\"scroll\"><table><thead><tr><th>Repeat</th><th>Actual answer</th><th>Answer correctness and source evidence</th></tr></thead><tbody>${v.calls.map(r=>`<tr><td>${r.repeat}</td><td class=\"answer\">${esc(r.answer)}</td>${semanticAnswerCell(r)}</tr>`).join('')}</tbody></table></div>`).join('')}`).join('')}</details>`).join('')}\n"
    assert marker in rendered
    rendered = rendered.replace(marker, addition + marker, 1)
    (OUT / 'explore.html').write_text(rendered, encoding='utf-8')
    render_report(json_data, OUT / 'json-explore.html')
    rendered_json = (OUT / 'json-explore.html').read_text(encoding='utf-8')
    rendered_json = rendered_json.replace('<header><div class="eyebrow">', '<nav class="section"><a href="index.html#json">← Full report: structured JSON results</a></nav><header><div class="eyebrow">', 1)
    rendered_json = rendered_json.replace('selectCase();reset();for(const id', "if(typeof URLSearchParams!=='undefined'&&window.location){const requested=new URLSearchParams(window.location.search).get('case'),index=D.cases.findIndex(c=>c.id===requested);if(index>=0)$('case-select').value=String(index)}selectCase();reset();for(const id", 1)
    (OUT / 'json-explore.html').write_text(rendered_json, encoding='utf-8')
    shutil.copytree(JSON_WORK, OUT / 'json-quality-evidence', dirs_exist_ok=True)
    sources = [MAIN / 'report.json', MAIN / 'all-results.zip', JSON_SOURCE / 'report.json', JSON_SOURCE / 'all-results.zip', JSON_WORK / 'review/semantic-review.json', JSON_WORK / 'roundtrip.json'] + [p / name for p in FOLLOWUPS.values() for name in ['detailed-report.json', 'results.json', 'all-results.zip']]
    receipt = {'schema': 'benchmark-website-readout.v1', 'evidence_cutoff': '2026-11-09', 'pricing_as_of': data['pricing']['as_of'],
               'metrics': stats, 'source_sha256': {str(p.relative_to(ROOT)): digest(p) for p in sources},
               'policy': 'JSON and long text have separate cohort denominators and savings. Structural savings remain included when the JSON model stage is skipped. Long-text savings include all accepted inputs, including answer regressions. Unresolved pairs stay explicit. Source damage is secondary. Follow-ups are exploratory, never pooled into the main cohort.'}
    (OUT / 'calculations.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    with (OUT / 'preservation-decisions.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['case_id', 'decision', 'recorded_reason', 'label', 'description'])
        writer.writeheader(); writer.writerows(preservation['inputs'])
    (OUT / 'README.txt').write_text('Full JSON and long-text benchmark report for website inclusion\n\nOpen index.html for the full report. It prominently separates the existing 10-task JSON cohort from the expanded 100-task long-text cohort; no pooled savings average is used. Includes TL;DR, cost and token summaries, answer correctness, decision reasons, targeted follow-ups and complete input ledgers.\nexplore.html contains every long-text source, answer, original score and source-aware judgment, plus the 0.25/0.15 follow-ups. json-explore.html contains all 10 structured JSON examples, all four representations, 120 existing answers and the new source-aware revalidation. Both explorers retain strike-through viewers. json-quality-evidence/ retains all 22 new judge calls and exact round-trip results; there were no new compression or answer-generation calls. Input links select the corresponding case.\nUpload the directory together; no server, API credential, build step or remote data fetch is needed. Styles adapt to light/dark mode and narrow screens.\ncalculations.json retains exact metrics and evidence hashes; explore.json and CSV files retain the full underlying evidence. Original archives remain unchanged.\nCosts are frozen API-equivalent scenarios dated 2026-11-08, not subscription invoices. No broad quality-preservation claim is made from the selected two-case follow-ups.\n', encoding='utf-8')
    reproduction = OUT / 'reproduce'; reproduction.mkdir(exist_ok=True)
    for name in ['render_benchmark_website.py', 'benchmark_website.html', 'benchmark_report.html', 'render_benchmark_report.py', 'check_benchmark_report.mjs', 'verify_json_roundtrip.mjs', 'quality_validation.py', 'semantic_review.py']:
        shutil.copyfile(ROOT / 'scripts' / name, reproduction / name)
    return OUT


def package(directory):
    evidence = directory / 'evidence'; evidence.mkdir(exist_ok=True)
    archives = {'main-study.zip': MAIN / 'all-results.zip',
                'json-source-study.zip': JSON_SOURCE / 'all-results.zip',
                'aggressiveness-025.zip': FOLLOWUPS[.25] / 'all-results.zip',
                'aggressiveness-015.zip': FOLLOWUPS[.15] / 'all-results.zip'}
    for name, source in archives.items():
        target = evidence / name
        if not target.exists() or digest(target) != digest(source):
            shutil.copyfile(source, target)
        assert digest(target) == digest(source)
    files = sorted(p for p in directory.rglob('*') if p.is_file() and p.name not in ['website-report.zip', 'checksums.json', 'validation.json'])
    secret = (ROOT / 'compress-usagetap-key.local.txt').read_bytes().strip()
    secret_patterns = [re.compile(rb'sk-(?:proj-)?[A-Za-z0-9_-]{20,}'), re.compile(rb'Bearer\s+[A-Za-z0-9_.-]{20,}')]
    def scan(content):
        if secret in content or any(pattern.search(content) for pattern in secret_patterns):
            raise ValueError('Website export credential scan failed')
    for path in files:
        if path.suffix == '.zip':
            with zipfile.ZipFile(path) as archive:
                assert archive.testzip() is None
                for name in archive.namelist():
                    scan(archive.read(name))
        else:
            scan(path.read_bytes())
    checks = {p.relative_to(directory).as_posix(): digest(p) for p in files}
    (directory / 'checksums.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
    with zipfile.ZipFile(directory / 'website-report.zip', 'w') as archive:
        for path in [*files, directory / 'checksums.json']:
            archive.write(path, path.relative_to(directory).as_posix(), compress_type=zipfile.ZIP_STORED if path.suffix == '.zip' else zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(directory / 'website-report.zip') as archive:
        assert archive.testzip() is None
        for name, expected in checks.items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == expected
    return {'members': len(files) + 1, 'credential_scan': 'passed, including decompressed original evidence archives',
            'checksums': 'verified', 'original_archives': 'copied byte-for-byte',
            'website_archive_sha256': digest(directory / 'website-report.zip')}


if __name__ == '__main__':
    directory = build()
    validation = package(directory)
    (directory / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n', encoding='utf-8')
    print(directory)
