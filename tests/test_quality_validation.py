import copy
import json
from pathlib import Path

import pytest

from scripts import quality_validation as q
from scripts.benchmark_sources import write_json


def review(verdict='correct',issues=None,quotes=None):
    return {'answer_id':'a001','verdict':verdict,'score':q.sr.SCORES[verdict],
            'rationale':'Task-based assessment.','source_quotes':quotes or [],'issues':issues or []}


def issue(kind='factual_error',answer='after the exam',source='The proposal was distributed before the exam.'):
    return {'type':kind,'claim':'The distribution timing is wrong.','answer_quote':answer,'source_quote':source}


def test_defaults_and_blinded_payload_keep_controls():
    report=fixture_report()
    m=q.freeze_validation(report)
    assert (m['model'],m['reasoning_effort'])==q.PRIMARY==('gpt-6.1-terra','low')
    assert (m['secondary_model'],m['secondary_reasoning_effort'])==q.SECONDARY==('gpt-6.1-sol','low')
    p=json.loads(m['jobs'][0]['prompt'].split('\nPAYLOAD:\n')[1])
    assert set(p)=={'source_context','question','reference_answers','answers'}
    assert q.source_text(p)==report['cases'][0]['variants'][0]['after_text']
    assert all(set(a)=={'answer_id','answer'} for a in p['answers'])
    assert m['pairs'][0]['identical_input']
    assert m['signals'][0]['lexical_drop']
    assert m['source_report_sha256']==q.canonical_hash(report)


def test_fabricated_quote_is_unscored_and_forces_escalation():
    r=q.grounded(review('incorrect',[issue(source='Invented source sentence.')]),'The proposal was distributed before the exam.','after the exam')
    assert r['score'] is None
    assert r['raw_verdict']=='incorrect'
    assert not r['evidence_checks']['quotes_match_source']
    assert q.needs_secondary([r],{'confirm_all':False,'lexical_drop':False})


def test_span_citations_extract_exact_transcript_text_and_reject_invented_ids():
    ctx="Speaker: Um , the proposal was distributed before the exam .\n"
    j=q.job('case',{'source_context':ctx,'question':'When?','reference_answers':['before'],'answers':[{'answer_id':'a001','answer':'after the exam'}]})
    payload=json.loads(j['prompt'].split('\nPAYLOAD:\n')[1])
    assert q.source_text(payload)==ctx
    r={'answer_id':'a001','verdict':'incorrect','score':0.,'rationale':'Wrong timing.','source_span_ids':['s00001'],
       'issues':[{'type':'factual_error','claim':'Wrong timing.','answer_quote':'after the exam','source_span_ids':['s00001']}]}
    checked=q.grounded(r,ctx,'after the exam',q.source_spans(payload))
    assert checked['verdict']=='incorrect'
    assert checked['source_quotes']==[ctx.rstrip('\n')]
    r['issues'][0]['source_span_ids']=['invented']
    assert q.grounded(r,ctx,'after the exam',q.source_spans(payload))['verdict']=='uncertain'


def test_missing_quote_or_answer_phrase_cannot_confirm_error():
    r=q.grounded(review('incorrect',[issue(answer='not in the answer')]),issue()['source_quote'],'after the exam')
    assert r['verdict']=='uncertain'
    r=q.grounded(review('incorrect'),issue()['source_quote'],'after the exam')
    assert r['verdict']=='uncertain'


def test_optional_summary_coverage_and_ambiguity_remain_unknown():
    for kind in ['coverage_concern','source_ambiguity']:
        r=q.grounded(review('partially_correct',[issue(kind=kind)]),issue()['source_quote'],'after the exam')
        assert r['score'] is None


def test_independent_judges_must_agree_on_the_issue():
    ctx=issue()['source_quote'];a=q.grounded(review('partially_correct',[issue()]),ctx,'after the exam')
    b=q.grounded(review('correct'),ctx,'after the exam')
    assert q.combine(a,b,True)['score'] is None
    assert q.combine(a,a,True)['validation_status']=='corroborated_answer_issue'
    assert q.combine(b,None,True)['validation_status']=='pending_secondary'
    assert q.combine(b,None,False)['validation_status']=='primary_only'
    c=q.grounded(review('partially_correct',[issue(answer='the exam')]),ctx,'after the exam')
    assert q.combine(a,c,True)['validation_status']=='corroborated_answer_issue'


def test_identical_verdicts_on_different_issues_are_not_consensus():
    ctx=issue()['source_quote']
    a=q.grounded(review('partially_correct',[issue(answer='after')]),ctx,'after the exam Friday')
    b=q.grounded(review('partially_correct',[issue(answer='Friday')]),ctx,'after the exam Friday')
    assert q.combine(a,b,True)['score'] is None


def test_correct_expanded_answer_keeps_official_score_but_not_quality_penalty():
    r=q.grounded(review(),issue()['source_quote'],'Before the exam, as the source states.')
    assert r['score']==1
    assert q.needs_secondary([r],{'confirm_all':False,'lexical_drop':True})
    assert not q.needs_secondary([r],{'confirm_all':False,'lexical_drop':False})


def test_calibration_rejects_all_correct_and_false_wording_penalties():
    bad=[{**review(),'answer_id':f'a{i:03d}'} for i in range(1,5)]
    assert not q.calibration_ok(bad)
    good=[{**review('correct' if i<3 else 'incorrect'),'answer_id':f'a{i:03d}'} for i in range(1,5)]
    assert q.calibration_ok(good)
    good[1]['verdict']='partially_correct'
    assert not q.calibration_ok(good)


def fixture_report(changed=False):
    ctx='The proposal was distributed before the exam.'
    return {'runs':[{'manifest_sha256':'source'}],'cases':[{'id':'case','question':'When was the proposal distributed?','references':['before the exam'],
        'variants':[{'condition':'unchanged','after_text':ctx,'calls':[{'status':'ok','repeat':1,'score':1.,'answer':'before the exam'}]},
                    {'condition':'full','after_text':'The exam happened.' if changed else ctx,'calls':[{'status':'ok','repeat':1,'score':.2,'answer':'after the exam'}]}]}]}


def fake_outputs(tmp_path,report):
    m=q.freeze_validation(report);j=m['jobs'][0]
    payload=json.loads(j['prompt'].split('\nPAYLOAD:\n')[1]);rr=[]
    for a in payload['answers']:
        r=review('partially_correct',[issue()]) if a['answer']=='after the exam' else review()
        r['answer_id']=a['answer_id'];rr.append(r)
    cal=q.calibration_job();calrows=[]
    for a in json.loads(cal['prompt'].split('\nPAYLOAD:\n')[1])['answers']:
        r=review('correct' if a['answer_id'] in ['a001','a002'] else 'incorrect',[] if a['answer_id'] in ['a001','a002'] else [{'type':'factual_error','claim':'Wrong timing.','answer_quote':a['answer'],'source_quote':'Maya distributed her proposal on Monday.'}]);r['answer_id']=a['answer_id'];calrows.append(r)
    for stage in ['primary','secondary']:
        for directory,job,rows in [(tmp_path/stage/j['job_id'],j,rr),(tmp_path/'calibration'/stage,cal,calrows)]:
            write_json(directory/'result.json',{'status':'ok','case_id':job['case_id'],'prompt_sha256':job['prompt_sha256'],'reviews':rows,'usage':{'input_tokens':10,'cached_input_tokens':0,'output_tokens':2},'cli_elapsed_ms':1})
    return m


def prices():
    return {q.PRIMARY[0]:q.read(q.ROOT/'data/benchmark_pricing_terra.json'),q.SECONDARY[0]:q.read(q.ROOT/'data/benchmark_pricing_sol.json')}


def test_identical_context_error_is_generation_variance_not_compression_loss(tmp_path):
    report=fixture_report();before=copy.deepcopy(report);m=fake_outputs(tmp_path,report)
    result=q.export(tmp_path,m,report,prices())
    assert result['complete']
    assert result['pair_assessments'][0]['corroborated_answer_score_drop']
    assert result['pair_assessments'][0]['assessment']=='identical_input_generation_variance'
    assert not result['pair_assessments'][0]['compression_caused_loss_verified']
    assert report==before


def test_removed_literal_evidence_is_suspected_not_verified_loss(tmp_path):
    report=fixture_report(True);m=fake_outputs(tmp_path,report)
    result=q.export(tmp_path,m,report,prices())
    assert result['pair_assessments'][0]['assessment']=='suspected_information_loss_requires_source_review'
    assert not result['pair_assessments'][0]['compression_caused_loss_verified']


def test_missing_calibration_blocks_complete_even_with_all_answer_reviews(tmp_path):
    report=fixture_report();m=fake_outputs(tmp_path,report)
    (tmp_path/'calibration/primary/result.json').unlink()
    assert not q.export(tmp_path,m,report,prices())['complete']


def test_missing_control_repeat_rejected():
    report=fixture_report();report['cases'][0]['variants'][1]['calls'][0]['repeat']=2
    with pytest.raises(ValueError,match='matched original'):
        q.freeze_validation(report)


def test_default_entrypoint_freezes_new_models_without_authentication(tmp_path,monkeypatch):
    source=tmp_path/'source.json';write_json(source,fixture_report())
    target=tmp_path/'review'
    monkeypatch.setattr('sys.argv',['semantic_review.py','--report',str(source),'--out',str(target),'--prepare-only'])
    monkeypatch.setattr(q.cb,'resolve_codex',lambda _:pytest.fail('prepare-only must not authenticate'))
    q.sr.main()
    m=q.read(target/'manifest.json')
    assert m['model']=='gpt-6.1-terra' and m['secondary_model']=='gpt-6.1-sol'
    assert m['reasoning_effort']==m['secondary_reasoning_effort']=='low'


def test_renderer_preserves_both_judges_and_rejects_incomplete_validation(tmp_path):
    from scripts.render_benchmark_report import attach_semantic_review
    report=fixture_report();m=fake_outputs(tmp_path/'validation',report)
    validated=q.export(tmp_path/'validation',m,report,prices())
    path=tmp_path/'review.json';write_json(path,validated)
    attach_semantic_review(report,path)
    call=report['cases'][0]['variants'][1]['calls'][0]
    assert call['score']==.2
    assert call['semantic_review']['validation_status']=='corroborated_answer_issue'
    assert call['semantic_review']['primary_review'] and call['semantic_review']['secondary_review']
    validated['complete']=False;write_json(path,validated)
    with pytest.raises(ValueError,match='complete'):
        attach_semantic_review(fixture_report(),path)


def test_csv_export_accepts_escalated_first_row_followed_by_primary_only(tmp_path):
    import csv
    report=fixture_report();fake_outputs(tmp_path,report)
    other=copy.deepcopy(report['cases'][0]);other['id']='primary-only-case'
    other['variants'][1]['calls'][0].update(answer='before the exam',score=1.)
    report['cases'].append(other)
    manifest=q.freeze_validation(report);job=manifest['jobs'][1]
    value=review();value['answer_id']=job['answer_ids'][0]
    write_json(tmp_path/'primary'/job['job_id']/'result.json',{'status':'ok','case_id':job['case_id'],'prompt_sha256':job['prompt_sha256'],'reviews':[value],'usage':{'input_tokens':10,'output_tokens':2},'cli_elapsed_ms':1})
    result=q.export(tmp_path,manifest,report,prices())
    assert result['complete']
    with (tmp_path/'semantic-review.csv').open(encoding='utf-8',newline='') as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==4
    assert len([r for r in rows if r['validation_status']=='primary_only'])==2
    assert all('secondary_review' not in r for r in rows)
