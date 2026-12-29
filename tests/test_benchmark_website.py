import copy

import pytest

from scripts.render_benchmark_website import preservation_decisions, structured_summary, summarize


def case(identifier, before_scores, after_scores):
    def variant(condition, tokens, scores):
        return {'condition': condition, 'context_tokens': tokens,
                'calls': [{'repeat': repeat, 'status': 'ok', 'semantic_review': {'score': score}}
                          for repeat, score in enumerate(scores, 1)]}
    return {'id': identifier, 'variants': [variant('unchanged', 100, before_scores), variant('full', 60, after_scores)]}


def ledger(identifier, count, after=.6):
    return [{'case_id': identifier, 'condition': 'full', 'before_total_usd': 1,
             'after_including_compression_usd': after, 'compression_usd': .1} for _ in range(count)]


def test_answer_failures_remain_in_the_savings_population():
    cases = [case('bad', [1], [0]), case('good', [1], [1])]
    costs = ledger('bad', 1, .2) + ledger('good', 1, .8)
    result = summarize(cases, costs)
    assert result['net_saved_fraction'] == .5
    assert result['correct_after'] == 1
    assert result['regressions'] == 1
    assert result['regression_cases'] == ['bad']


def test_unresolved_either_side_is_visible_and_excluded_from_correct_fractions():
    result = summarize([case('x', [1, None, 1], [None, 1, 1])], ledger('x', 3))
    assert (result['pairs'], result['resolved'], result['unresolved']) == (3, 1, 2)
    assert (result['correct_before'], result['correct_after'], result['regressions']) == (1, 1, 0)


def test_an_error_already_in_the_control_is_not_an_added_error():
    result = summarize([case('x', [0], [0])], ledger('x', 1))
    assert result['correct_after'] == 0
    assert result['regressions'] == 0


def test_scope_is_defined_by_supplied_cases_and_never_mutates_evidence():
    cases = [case('accepted', [1], [.5])]
    costs = ledger('accepted', 1) + ledger('fallback', 1, 1)
    original = copy.deepcopy((cases, costs))
    result = summarize(cases, costs)
    assert result['tasks'] == result['pairs'] == 1
    assert result['net_saved_fraction'] == pytest.approx(.4)
    assert (cases, costs) == original


def test_unknown_compression_charge_does_not_become_free_savings():
    with pytest.raises(ValueError, match='Unknown compression charge'):
        summarize([case('x', [1], [1])], ledger('x', 1, None))


def test_cost_and_quality_coverage_must_match():
    with pytest.raises(ValueError, match='denominators differ'):
        summarize([case('x', [1, 1], [1, 1])], ledger('x', 1))


def test_preservation_reasons_count_inputs_once_and_separate_skips_from_fallbacks():
    guarded = case('guarded', [1, 1, 1], [1, 1, 1])
    guarded['compression_disposition'] = 'guard_rejected'
    guarded['variants'][1]['compression'] = {'warnings': ['output_rejected_integrity_identifier', 'output_rejected_integrity_protected_span']}
    skipped = case('skipped', [1], [1])
    skipped['compression_disposition'] = 'intentional_skip'
    skipped['variants'][1]['compression'] = {'warnings': ['llmlingua_skipped_exact_output_context']}
    original = copy.deepcopy([guarded, skipped])
    result = preservation_decisions([guarded, skipped])
    assert result['total_inputs'] == 2
    assert {r['recorded_reason']: r['inputs'] for r in result['by_reason']} == {
        'output_rejected_integrity_identifier': 1, 'llmlingua_skipped_exact_output_context': 1}
    assert {r['decision'] for r in result['inputs']} == {'guard_rejected', 'intentional_skip'}
    assert [guarded, skipped] == original


def test_missing_preservation_reason_is_not_invented():
    guarded = case('unknown', [1], [1])
    guarded['compression_disposition'] = 'guard_rejected'
    guarded['variants'][1]['compression'] = {'warnings': []}
    with pytest.raises(ValueError, match='no recorded reason'):
        preservation_decisions([guarded])


def test_json_stage_skip_keeps_structural_savings_and_minified_baseline_separate():
    c = case('json', [1], [1]); c['original_context_sha256'] = 'same-source'
    full = c['variants'][1]; full['compression'] = {'token_savings': {'model_ran': False}}
    mini = copy.deepcopy(full); mini.update(condition='json_minified', context_tokens=80)
    deterministic = copy.deepcopy(full); deterministic['condition'] = 'deterministic_only'
    c['variants'].extend([mini, deterministic])
    for v in c['variants']:
        for call in v['calls']:call['score'] = 1
    costs = ledger('json', 1, .6)
    for condition, after in [('json_minified', .8), ('deterministic_only', .6)]:
        costs.append({**costs[0], 'condition': condition, 'after_including_compression_usd': after})
    result = structured_summary({'cases': [c], 'ledger': costs})
    assert result['model_stage_skipped_inputs'] == 1
    assert result['conditions']['full']['net_saved_fraction'] == pytest.approx(.4)
    assert result['net_cost_saved_vs_minified'] == pytest.approx(.25)
    assert result['context_saved_vs_minified'] == pytest.approx(.25)
    assert result['official_correct_full'] == 1
