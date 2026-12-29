import copy

import pytest

from scripts.benchmark_sources import canonical_hash
from scripts.expanded_longtext_benchmark import combine_reviews, compression_disposition, paired_source_interval, repair_review_exports, split_manifest


def test_partitions_preserve_every_frozen_prompt_once():
    records = [
        {'case': {'id': f'{dataset}/{i}', 'dataset': dataset},
         'variants': [{'prompt': f'unchanged source {dataset}/{i}', 'condition': 'full'}]}
        for dataset in ['longbench/qasper', 'longbench/qmsum'] for i in range(3)
    ]
    manifest = {'cases': records, 'settings': {'aggressiveness': 0.5}, 'source_sha256': 'parent'}
    manifest['manifest_sha256'] = canonical_hash(manifest)
    before = copy.deepcopy(manifest)
    parts = split_manifest(manifest)
    assert manifest == before
    assert sorted(r['case']['id'] for p in parts.values() for r in p['cases']) == sorted(r['case']['id'] for r in records)
    for part in parts.values():
        assert part['manifest_sha256'] == canonical_hash({k: v for k, v in part.items() if k != 'manifest_sha256'})
        assert all(r in records for r in part['cases'])
        assert part['settings'] == manifest['settings']


def review(case, manifest):
    return {
        'complete': True, 'schema': 'semantic-review.v2', 'model': 'terra',
        'reasoning_effort': 'low', 'secondary_model': 'sol', 'secondary_reasoning_effort': 'low',
        'pricing': {}, 'secondary_pricing': {}, 'source_manifest_hashes': [manifest],
        'manifest_sha256': 'review-'+manifest,
        'results': [{'case_id': case, 'condition': 'full', 'repeat': 1}],
        'pair_assessments': [{'case_id': case}], 'uncompressed_controls': [], 'secondary_cases': [],
        'review_calls': 3, 'expected_review_calls': 3, 'unique_answer_reviews': 1,
        'expected_unique_answers': 1, 'mapped_results': 1, 'expected_results': 1,
        'cli_api_equivalent_usd': 0.01, 'cost_coverage': 3,
        'statuses': {'ok': 3}, 'validation_status_counts': {'primary_only': 1},
        'pair_assessment_counts': {'no_corroborated_semantic_drop': 1},
        'calibration': {'primary': {'passed': True}, 'secondary': {'passed': True}},
    }


def test_combination_preserves_coverage_and_all_calibration_costs():
    a, b = review('one', 'a'), review('two', 'b')
    merged = combine_reviews([a, b])
    assert merged['mapped_results'] == merged['expected_results'] == 2
    assert merged['review_calls'] == merged['expected_review_calls'] == 6
    assert merged['statuses'] == {'ok': 6}
    assert merged['cli_api_equivalent_usd'] == 0.02
    assert len(merged['calibration']) == 4
    assert len(a['results']) == 1


@pytest.mark.parametrize('problem', ['incomplete', 'mapping_overlap', 'manifest_overlap', 'policy', 'calibration'])
def test_combination_rejects_incompatible_or_incomplete_evidence(problem):
    a, b = review('one', 'a'), review('two', 'b')
    if problem == 'incomplete': b['complete'] = False
    if problem == 'mapping_overlap': b['results'] = a['results']
    if problem == 'manifest_overlap': b['source_manifest_hashes'] = a['source_manifest_hashes']
    if problem == 'policy': b['model'] = 'different'
    if problem == 'calibration': b['calibration']['primary']['passed'] = False
    with pytest.raises(ValueError):
        combine_reviews([a, b])


def test_uncertainty_resamples_shared_sources_and_keeps_repeats_dependent():
    def case(source, change):
        return {'original_context_sha256': source, 'variants': [
            {'condition': 'unchanged', 'calls': [{'repeat': i, 'score': .5} for i in range(1, 4)]},
            {'condition': 'full', 'calls': [{'repeat': i, 'score': .5+change} for i in range(1, 4)]},
        ]}
    result = paired_source_interval([case('shared', -.2), case('shared', -.2), case('other', .2)], draws=100)
    assert result['questions'] == 3 and result['source_clusters'] == 2
    assert result['paired_official_delta'] == pytest.approx(-.2/3)
    assert result['bootstrap_95_percent_interval'] == pytest.approx([-.2, .2])


def test_csv_repair_keeps_mixed_judge_rows_and_preserves_source_json(tmp_path):
    import csv
    import json
    from scripts.benchmark_sources import write_json
    value = {'complete':True,'review_calls':2,'statuses':{'ok':2},'results':[
        {'case_id':'a','score':1,'primary_review':{'verdict':'correct'},'secondary_review':{'verdict':'correct'}},
        {'case_id':'b','score':1,'primary_review':{'verdict':'correct'},'secondary_review':None}],
        'pair_assessments':[{'case_id':'a','assessment':'no_corroborated_semantic_drop'}]}
    write_json(tmp_path/'semantic-review.json', value)
    before = (tmp_path/'semantic-review.json').read_bytes()
    repair_review_exports(tmp_path)
    with (tmp_path/'semantic-review.csv').open(encoding='utf-8',newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2 and rows[1] == {'case_id':'b','score':'1'}
    assert (tmp_path/'semantic-review.json').read_bytes() == before
    assert json.loads((tmp_path/'csv-export-repair.json').read_text())['model_calls'] == 0


@pytest.mark.parametrize(('ran','fallback','warnings','expected'), [
    (True,False,[],'accepted'),
    (True,True,['output_rejected_integrity_identifier'],'guard_rejected'),
    (False,False,['llmlingua_skipped_exact_output_context'],'intentional_skip'),
    (None,False,[],'other'),
])
def test_scope_uses_preparation_decisions_rather_than_answer_scores(ran,fallback,warnings,expected):
    case = {'variants':[{'condition':'full','context_tokens':100,'compression':{'warnings':warnings,'token_savings':{'model_ran':ran,'fallback_used':fallback}}}]}
    assert compression_disposition(case) == expected
