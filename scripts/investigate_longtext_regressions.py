"""Bounded, outcome-selected follow-up; never changes the main benchmark."""
from __future__ import annotations
import argparse
import copy
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import codex_benchmark as cb
from scripts.benchmark_sources import canonical_hash,sha256,write_json
from scripts.expanded_longtext_benchmark import WORK,repair_review_exports
from scripts.quality_validation import read,freeze
from scripts.render_benchmark_report import build_report_data

OUT=WORK/'diagnostics/targeted-regressions'
TAILS=['5021490f86fe35b2f55ffaa25a755dabfe084d68d55c55e5','cef9105b35619a56715bd8971c08f04183c9884ea5315029']
SETTINGS=[('terra-medium','gpt-6.1-terra','medium'),('terra-high','gpt-6.1-terra','high'),('sol-high','gpt-6.1-sol','high')]


def prepare():
    import requests
    import tiktoken
    source=cb.load_manifest(WORK/'prepared/manifest.json')
    records=[copy.deepcopy(r) for r in source['cases'] if r['case']['id'].split('/')[-1] in TAILS]
    assert len(records)==2
    design={'schema':'targeted-regression-followup.v1','source_manifest_sha256':source['manifest_sha256'],
        'case_ids':[r['case']['id'] for r in records],'selection':'Two accepted-compression news cases with corroborated factual declines; outcome-selected exploration, outside main-cohort estimates.',
        'compression_levels':[.5,.45,.3],'repeats':3,'answer_settings':SETTINGS,
        'design':'Terra medium: original and 0.50/0.45/0.30; Terra high and Sol high: matched original and frozen 0.50. Fresh answers in every arm. 48 answer calls, four new compression calls.',
        'judge_policy':'Same source-aware Terra-low/Sol-low validation. One blinded combined candidate batch per original question; all models share each answer judgment. Final comparisons match each model to its own original-input controls.',
        'screening_anchor':'The combined validator uses fresh Terra-medium original answers as its escalation anchor only. Cross-model diagnostic deltas are recomputed against model-specific originals.',
        'main_attempt_file_hashes':{d:sha256((WORK/'shards'/d/'run/attempts.jsonl').read_text(encoding='utf-8')) for d in ['hotpotqa','multi_news','musique','qasper','qmsum']}}
    freeze(OUT/'design.json',design)
    health_path=OUT/'health.json'
    if not health_path.exists():
        try:
            response=requests.get('https://compress.usagetap.com/health',timeout=180,allow_redirects=False)
            if response.status_code!=200:raise ValueError(f'HTTP {response.status_code}')
            body=response.json()
            health={k:body.get(k) for k in ['deployment_version','deployment_timestamp','model']}
            old=source['settings']['remote_deployment']
            if any(health[k]!=old[k] for k in health):raise ValueError('Deployment changed')
            write_json(health_path,health)
        except BaseException as exc:
            write_json(OUT/'STOP-compressor.json',{'phase':'health','exception_type':type(exc).__name__,'no_retry':True})
            raise ValueError('Public compressor health/deployment issue; stopped without retry or fallback') from None
    encoding=tiktoken.get_encoding(source['settings']['encoding'])
    os.environ['COMPRESSION_API_KEY']=(ROOT/'compress-usagetap-key.local.txt').read_text(encoding='utf-8').strip()
    try:
        for level in [.45,.30]:
            args=argparse.Namespace(aggressiveness=level,full_mode='model_force',compress_url=cb.PUBLIC_COMPRESS_URL,demo_session=False,compression_key_env='COMPRESSION_API_KEY',compression_timeout=300)
            compressor=cb.Compressor(args)
            for record in records:
                path=OUT/'prepared'/f'{record["case_key"]}-{level:.2f}.json'
                if path.exists():continue
                print(f'Compress follow-up {level:.2f}: {record["case"]["id"]}',flush=True)
                try: output,details=compressor(record['case']['context'],'full')
                except BaseException as exc:
                    write_json(OUT/'STOP-compressor.json',{'case_id':record['case']['id'],'level':level,'exception_type':type(exc).__name__,'no_retry':True})
                    raise ValueError('Public compressor request failed; stopped without retry or fallback') from None
                tokens=cb.count_tokens(output,encoding)
                if tokens>record['original_context_tokens']:
                    output=record['case']['context'];tokens=record['original_context_tokens'];details['benchmark_rollback']='larger_with_benchmark_encoding'
                prompt=cb.render_prompt(record['case'],output)
                freeze(path,{'condition':f'a{level:.2f}','context':output,'context_sha256':sha256(output),'context_tokens':tokens,'prompt':prompt,'prompt_sha256':sha256(prompt),'prompt_tokens':cb.count_tokens(prompt,encoding),'compression':details,'aggressiveness':level})
    finally: os.environ.pop('COMPRESSION_API_KEY',None)
    for record in records:
        vv={v['condition']:v for v in record['variants']}
        half=vv['full'];half['condition']='a0.50';half['aggressiveness']=.5
        record['variants']=[vv['unchanged'],half,*[read(OUT/'prepared'/f'{record["case_key"]}-{level:.2f}.json') for level in [.45,.30]]]
    for tag,model,effort in SETTINGS:
        selected=copy.deepcopy(records)
        if tag!='terra-medium':
            for r in selected:r['variants']=[v for v in r['variants'] if v['condition'] in ['unchanged','a0.50']]
        manifest={'schema':cb.SCHEMA,'settings':{**source['settings'],'aggressiveness':'per_variant','conditions':[v['condition'] for v in selected[0]['variants']],'source_manifest_sha256':source['manifest_sha256']},'source_sha256':canonical_hash([r['case'] for r in selected]),'cases':selected}
        manifest['manifest_sha256']=canonical_hash(manifest);freeze(OUT/tag/'manifest.json',manifest)


def generate():
    def run(setting):
        tag,model,effort=setting
        args=cb.parser().parse_args(['run','--manifest',str(OUT/tag/'manifest.json'),'--out',str(OUT/tag/'run'),'--model',model,'--reasoning-effort',effort,'--repeats','3','--seed','42'])
        cb.run(args)
    # Main QMSum review can remain in flight: at most two diagnostic calls here.
    with ThreadPoolExecutor(max_workers=2) as pool:
        for offset in range(0,len(SETTINGS),2):
            futures=[pool.submit(run,s) for s in SETTINGS[offset:offset+2]]
            for future in futures:future.result()


def combined_report():
    reports={}
    for tag,model,effort in SETTINGS:
        price=ROOT/'data'/('benchmark_pricing_sol.json' if model.endswith('-sol') else 'benchmark_pricing_terra.json')
        reports[tag]=build_report_data([OUT/tag/'run'],price)
    cases=[]
    for first in reports['terra-medium']['cases']:
        case={k:copy.deepcopy(first[k]) for k in ['id','question','references','metric']};case['variants']=[]
        for tag,_,_ in SETTINGS:
            c=next(c for c in reports[tag]['cases'] if c['id']==first['id'])
            for v in c['variants']:
                label='unchanged' if tag=='terra-medium' and v['condition']=='unchanged' else tag+':'+v['condition']
                case['variants'].append({'condition':label,'after_text':v['after_text'],'calls':[{k:r[k] for k in ['status','repeat','score','answer']} for r in v['calls']]})
        cases.append(case)
    hashes=list(dict.fromkeys(r['manifest_sha256'] for report in reports.values() for r in report['runs']))
    source={'cases':cases,'runs':[{'manifest_sha256':h} for h in hashes]}
    freeze(OUT/'combined-answers.json',source)
    return reports,source


def review():
    combined_report()
    path=OUT/'review.log'
    with path.open('a',encoding='utf-8') as log:
        result=subprocess.run([sys.executable,str(ROOT/'scripts/semantic_review.py'),'--report',str(OUT/'combined-answers.json'),'--out',str(OUT/'review')],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    if result.returncode:
        if "dict contains fields not in fieldnames: 'secondary_review'" in path.read_text(encoding='utf-8') and (OUT/'review/semantic-review.json').exists() and read(OUT/'review/semantic-review.json').get('complete'):
            repair_review_exports(OUT/'review')
        else:raise ValueError('Follow-up validator stopped; no retry or model substitution')


def build():
    reports,source=combined_report();validation=read(OUT/'review/semantic-review.json')
    assert validation['complete']
    lookup={(r['case_id'],r['condition'],r['repeat']):r for r in validation['results']};rows=[]
    for tag,model,effort in SETTINGS:
        report=reports[tag]
        for c in report['cases']:
            original=next(v for v in c['variants'] if v['condition']=='unchanged')
            base_label='unchanged' if tag=='terra-medium' else tag+':unchanged'
            for v in c['variants']:
                if v['condition']=='unchanged':continue
                paired=[(lookup[(c['id'],base_label,r['repeat'])],lookup[(c['id'],tag+':'+v['condition'],r['repeat'])]) for r in v['calls']]
                scored=[(a,b) for a,b in paired if a['score'] is not None and b['score'] is not None]
                ledger=[r for r in report['ledger'] if r['case_id']==c['id'] and r['condition']==v['condition']]
                rows.append({'case_id':c['id'],'setting':tag,'model':model,'effort':effort,'condition':v['condition'],'aggressiveness':float(v['condition'][1:]),'context_before':original['context_tokens'],'context_after':v['context_tokens'],'context_reduction':1-v['context_tokens']/original['context_tokens'],
                    'official_before':mean(r['score'] for r in original['calls']),'official_after':mean(r['score'] for r in v['calls']),
                    'semantic_before':mean(a['score'] for a,b in scored) if scored else None,'semantic_after':mean(b['score'] for a,b in scored) if scored else None,'resolved_pairs':len(scored),'eligible_pairs':3,
                    'candidate_verdicts':[b['verdict'] for a,b in paired],'candidate_validation_statuses':[b['validation_status'] for a,b in paired],
                    'before_api_equivalent_usd':sum(r['before_total_usd'] for r in ledger),'after_api_equivalent_usd':sum(r['after_including_compression_usd'] for r in ledger),'output_tokens':sum(r['usage']['output_tokens'] for r in v['calls']),'reasoning_output_tokens':sum(r['usage']['reasoning_output_tokens'] for r in v['calls']) if all('reasoning_output_tokens' in r['usage'] for r in v['calls']) else None,
                    'mean_end_to_end_ms':mean(r['estimated_end_to_end_ms'] for r in v['calls']),'compression_warnings':v['compression'].get('warnings') or []})
    design=read(OUT/'design.json')
    for d,h in design['main_attempt_file_hashes'].items():assert sha256((WORK/'shards'/d/'run/attempts.jsonl').read_text(encoding='utf-8'))==h
    interpretation=read(OUT/'interpretation.json') if (OUT/'interpretation.json').exists() else {}
    write_json(OUT/'summary.json',{'design':design,'rows':rows,'answer_calls':48,'new_compression_calls':4,'validation_calls':validation['review_calls'],'validation_api_equivalent_usd':validation['cli_api_equivalent_usd'],'main_observations_unchanged':True,'findings':interpretation.get('findings',[]),'recommendation':interpretation.get('recommendation',''),'interpretation':'Outcome-selected diagnostic subset; no tuned result replaces the main cohort. Semantic comparisons use matched originals from the same model/effort/repeat. Quote checking and two-judge agreement are evidence, not ground truth.'})
    for tag,report in reports.items():write_json(OUT/tag/'report.json',report)
    print('Built targeted follow-up; main observations unchanged',flush=True)


def main():
    global WORK,OUT
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=['prepare','run','review','build','all']);parser.add_argument('--work',type=Path,default=WORK);args=parser.parse_args()
    WORK=args.work;OUT=WORK/'diagnostics/targeted-regressions'
    if args.phase in ['prepare','all']:prepare()
    if args.phase in ['run','all']:generate()
    if args.phase in ['review','all']:review()
    if args.phase in ['build','all']:build()

if __name__=='__main__':main()
