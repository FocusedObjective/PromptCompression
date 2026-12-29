"""Test a gentler setting on two confirmed news regressions; preserve earlier studies."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import codex_benchmark as cb
from scripts.benchmark_sources import canonical_hash,sha256,write_json
from scripts.quality_validation import read,freeze
from scripts.render_benchmark_report import build_report_data,attach_semantic_review,render_report

AGGRESSIVENESS=.25
BASE=ROOT/'data/public-benchmarks/longtext-expanded-20261108'
WORK=ROOT/'data/public-benchmarks/longtext-aggressiveness-025-20261109'
OUT=ROOT/'outputs/longtext-aggressiveness-025-20261109'


def prepare():
    import tiktoken
    import requests
    prior=BASE/'diagnostics/targeted-regressions'
    source=cb.load_manifest(prior/'terra-medium/manifest.json')
    if (WORK/'STOP-health.json').exists() or (WORK/'STOP-compressor.json').exists():
        raise ValueError('A service request previously failed; no automatic retry')
    if not (WORK/'health-status.json').exists():
        try:
            response=requests.get(cb.PUBLIC_COMPRESS_URL.rsplit('/',1)[0]+'/health',timeout=180)
            freeze(WORK/'health-status.json',{'http_status':response.status_code})
            response.raise_for_status()
            payload=response.json()
            freeze(WORK/'health.json',{k:payload[k] for k in ['deployment_version','deployment_timestamp','model']})
        except Exception as exc:
            write_json(WORK/'STOP-health.json',{'exception_type':type(exc).__name__,'no_retry':True})
            raise ValueError('Compressor health failed; no retry') from None
    health=read(WORK/'health.json')
    if read(WORK/'health-status.json')['http_status']!=200:raise ValueError('Compressor health did not pass; no retry')
    if any(health[k]!=source['settings']['remote_deployment'][k] for k in health):raise ValueError('Compressor deployment changed')
    records=copy.deepcopy(source['cases']);assert len(records)==2
    if AGGRESSIVENESS!=.25:
        freeze(WORK/'snapshots/quarter-results.json',read(ROOT/'outputs/longtext-aggressiveness-025-20261109/results.json'))
    for name in ['summary.json','review/semantic-review.json']:
        freeze(WORK/'snapshots'/Path(name).name,read(prior/name))
    freeze(WORK/'design.json',{'aggressiveness':AGGRESSIVENESS,'case_ids':[r['case']['id'] for r in records],
        'model':'gpt-6.1-terra','reasoning_effort':'medium','repeats':3,'new_compression_calls':2,'new_answer_calls':12,
        'controls':'Fresh original and requested-aggressiveness answers for each case; same source, question, prompt template, model and effort. Compression frozen once per input.',
        'quality':'Same source-aware Terra-low/Sol-low policy, with both judges checking all batches. Earlier level scores remain frozen comparisons.',
        'selection':'Two outcome-selected news cases with corroborated factual regressions, outside the main-cohort estimates.',
        'prior_manifest_sha256':source['manifest_sha256'],'prior_archive_sha256':hashlib.file_digest((ROOT/'outputs/longtext-expanded-benchmark-20261108/all-results.zip').open('rb'),'sha256').hexdigest()})
    encoding=tiktoken.get_encoding(source['settings']['encoding'])
    os.environ['COMPRESSION_API_KEY']=(ROOT/'compress-usagetap-key.local.txt').read_text(encoding='utf-8').strip()
    try:
        args=argparse.Namespace(aggressiveness=AGGRESSIVENESS,full_mode='model_force',compress_url=cb.PUBLIC_COMPRESS_URL,demo_session=False,compression_key_env='COMPRESSION_API_KEY',compression_timeout=300)
        compressor=cb.Compressor(args)
        for record in records:
            path=WORK/'prepared'/f'{record["case_key"]}.json'
            original=next(v for v in record['variants'] if v['condition']=='unchanged')
            if not path.exists():
                print(f'Compress {AGGRESSIVENESS:.2f}: {record["case"]["id"]}',flush=True)
                try:output,details=compressor(record['case']['context'],'full')
                except BaseException as exc:
                    write_json(WORK/'STOP-compressor.json',{'case_id':record['case']['id'],'exception_type':type(exc).__name__,'no_retry':True})
                    raise ValueError('Public compressor failed; no retry or fallback') from None
                tokens=cb.count_tokens(output,encoding)
                if tokens>record['original_context_tokens']:
                    output=record['case']['context'];tokens=record['original_context_tokens'];details['benchmark_rollback']='larger_with_benchmark_encoding'
                prompt=cb.render_prompt(record['case'],output)
                freeze(path,{'condition':'full','context':output,'context_sha256':sha256(output),'context_tokens':tokens,'prompt':prompt,'prompt_sha256':sha256(prompt),'prompt_tokens':cb.count_tokens(prompt,encoding),'compression':details})
            record['variants']=[original,read(path)]
    finally:os.environ.pop('COMPRESSION_API_KEY',None)
    manifest={'schema':cb.SCHEMA,'settings':{**source['settings'],'aggressiveness':AGGRESSIVENESS,'conditions':['unchanged','full'],'source_manifest_sha256':source['manifest_sha256']},'source_sha256':canonical_hash([r['case'] for r in records]),'cases':records}
    manifest['manifest_sha256']=canonical_hash(manifest);freeze(WORK/'manifest.json',manifest)


def generate():
    args=cb.parser().parse_args(['run','--manifest',str(WORK/'manifest.json'),'--out',str(WORK/'run'),'--model','gpt-6.1-terra','--reasoning-effort','medium','--repeats','3','--seed','42'])
    cb.run(args)


def review():
    data=build_report_data([WORK/'run'],ROOT/'data/benchmark_pricing_terra.json')
    if (WORK/'answers.json').exists():data['generated_at']=read(WORK/'answers.json')['generated_at']
    freeze(WORK/'answers.json',data)
    with (WORK/'review.log').open('a',encoding='utf-8') as log:
        result=subprocess.run([sys.executable,str(ROOT/'scripts/semantic_review.py'),'--report',str(WORK/'answers.json'),'--out',str(WORK/'review'),'--confirm-all'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    if result.returncode:raise ValueError('Reviewer stopped; no automatic retry or substitution')


def build():
    data=read(WORK/'answers.json');validation=read(WORK/'review/semantic-review.json');assert validation['complete']
    attach_semantic_review(data,WORK/'review/semantic-review.json')
    old=read(WORK/'snapshots/summary.json');old_review=read(WORK/'snapshots/semantic-review.json');rows=[]
    for c in data['cases']:
        for level in [.50,.30]:
            previous=next(r for r in old['rows'] if r['case_id']==c['id'] and r['setting']=='terra-medium' and r['aggressiveness']==level)
            saved=sorted([r for r in old_review['results'] if r['case_id']==c['id'] and r['condition']==f'terra-medium:a{level:.2f}'],key=lambda r:r['repeat'])
            assert [r['verdict'] for r in saved]==previous['candidate_verdicts']
            rows.append({'case_id':c['id'],'aggressiveness':level,'context_reduction':previous['context_reduction'],'correct':previous['candidate_verdicts'].count('correct'),'partial':previous['candidate_verdicts'].count('partially_correct'),'uncertain':previous['candidate_verdicts'].count('uncertain'),'fallback':any(w.startswith('output_rejected_integrity_') for w in previous['compression_warnings']),'period':'historical'})
        if AGGRESSIVENESS!=.25:
            previous=next(r for r in read(WORK/'snapshots/quarter-results.json')['rows'] if r['case_id']==c['id'] and r['aggressiveness']==.25)
            rows.append({**previous,'period':'previous_followup'})
        vv={v['condition']:v for v in c['variants']};calls=vv['full']['calls'];baseline=vv['unchanged']['calls']
        rows.append({'case_id':c['id'],'aggressiveness':AGGRESSIVENESS,'context_reduction':1-vv['full']['context_tokens']/vv['unchanged']['context_tokens'],'correct':sum(r['semantic_review']['verdict']=='correct' for r in calls),'partial':sum(r['semantic_review']['verdict']=='partially_correct' for r in calls),'uncertain':sum(r['semantic_review']['score'] is None for r in calls),'fallback':any(w.startswith('output_rejected_integrity_') for w in vv['full']['compression'].get('warnings',[]) or []),'period':'fresh','baseline_correct':sum(r['semantic_review']['verdict']=='correct' for r in baseline),'official_before':mean(r['score'] for r in baseline),'official_after':mean(r['score'] for r in calls)})
    OUT.mkdir(parents=True,exist_ok=True);notes=read(WORK/'source-audit.json') if (WORK/'source-audit.json').exists() else []
    write_json(OUT/'results.json',{'design':read(WORK/'design.json'),'rows':rows,'source_audit':notes,'review_calls':validation['review_calls'],'historical_results_unchanged':True})
    render_report(data,OUT/'detailed-report.html')
    def esc(value):
        import html
        return html.escape(str(value))
    displayed=[r for r in rows if AGGRESSIVENESS==.25 or r['aggressiveness']!=.50]
    table=''.join(f'<tr><td>{"Mali salaries" if "/5021490f" in r["case_id"] else "VX quantifier"}</td><td>{r["aggressiveness"]:.2f}</td><td>{"Protected fallback" if r["fallback"] else "Accepted compression"}</td><td class="num">{100*r["context_reduction"]:.1f}%</td><td class="num">{r["correct"]}/3</td><td class="num">{r["partial"]}</td><td class="num">{r["uncertain"]}</td></tr>' for r in displayed)
    body='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>:root{color-scheme:light dark;--ink:var(--foreground,light-dark(#172638,#e3eaf4));--muted-ink:var(--muted-foreground,light-dark(#56667a,#a8b5c9));--line:var(--border,light-dark(#dae1e9,#334155));--fill:var(--chart-2,light-dark(#17755e,#6ed7ad))}html,body{margin:0;background:transparent}body{font:14px/1.5 var(--font-sans,system-ui,sans-serif);color:var(--ink)}h2,h3,p{margin:0}h2{font-size:22px;font-weight:500}h3{font-size:17px;font-weight:500;margin:18px 0 7px}p{margin:9px 0}.muted{color:var(--muted-ink)}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:8px 7px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{font-weight:500;color:var(--muted-ink)}.num{text-align:right;font-variant-numeric:tabular-nums}.bar-row{display:grid;grid-template-columns:100px 48px minmax(40px,1fr) 52px;gap:9px;align-items:center;margin:8px 0}.bar{height:16px;background:var(--fill)}small{color:var(--muted-ink)}</style></head><body><h2>Trying aggressiveness __LEVEL__</h2><p>Same two news cases, Terra medium, three fresh original-input and three __LEVEL__ compressed-input answers per case. Source-aware Terra-low and Sol-low validation.</p><h3>Context saved</h3>__BARS__<div class="scroll"><table><thead><tr><th>Case</th><th>Level</th><th>Decision</th><th class="num">Context saved</th><th class="num">Correct</th><th class="num">Partial</th><th class="num">Unresolved</th></tr></thead><tbody>__ROWS__</tbody></table></div>__NOTES__<p><small>Earlier levels use frozen follow-up results; __LEVEL__ uses fresh matched controls. All counts are out of three repeats. Protected fallbacks are separate from accepted compressions. These two selected cases do not establish full-cohort quality or savings.</small></p></body></html>'''
    bars=''.join(f'<div class="bar-row"><span>{"Mali salaries" if "/5021490f" in r["case_id"] else "VX quantifier"}</span><span>{r["aggressiveness"]:.2f}</span><div><div class="bar" style="width:{100*r["context_reduction"]:.3f}%"></div></div><span>{100*r["context_reduction"]:.1f}%</span></div>' for r in displayed)
    text=''.join(f'<h3>{esc(n["label"])}</h3><p>{esc(n["finding"])}</p>' for n in notes)
    (OUT/'report.html').write_text(body.replace('__LEVEL__',f'{AGGRESSIVENESS:.2f}').replace('__BARS__',bars).replace('__ROWS__',table).replace('__NOTES__',text),encoding='utf-8')


def package():
    assert (WORK/'source-audit.json').exists()
    shutil.copytree(WORK,OUT/'raw',dirs_exist_ok=True)
    for name in ['benchmark_aggressiveness_followup.py','codex_benchmark.py','benchmark_sources.py','benchmark_scoring.py','score_toon_benchmark.mjs','semantic_review.py','quality_validation.py','render_benchmark_report.py','benchmark_report.html','benchmark_costs.py','check_benchmark_report.mjs']:
        path=OUT/'reproduce/scripts'/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'scripts'/name,path)
    for name in ['benchmark_pricing_terra.json','benchmark_pricing_sol.json','benchmark_pricing_projections.json']:
        path=OUT/'reproduce/data'/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'data'/name,path)
    (OUT/'reproduce/requirements-remote-benchmark.txt').write_text('requests==2.34.2\ntiktoken==0.13.0\nrouge==1.0.1\n',encoding='utf-8')
    (OUT/'README.txt').write_text(f'Aggressiveness {AGGRESSIVENESS:.2f} follow-up\n\nTwo outcome-selected LongBench news cases with confirmed factual regressions.\nTwo new public compression requests, 12 fresh Terra-medium answers, three repeats per original/compressed condition.\nSame source-aware Terra-low/Sol-low validation, with both judges checking both questions.\nEarlier comparisons remain frozen; no main-cohort result was overwritten.\n\nreport.html: short comparison. detailed-report.html/.json: complete new-run evidence and cost scenarios.\nresults.json: comparison rows and source audit. raw/: frozen inputs, answers, events, judge prompts, citations, calibration and prior review snapshots.\nreproduce/: implementation and price-card snapshots.\nall-results.zip contains every file listed in checksums.json, plus checksums.json itself.\nNo compression credential is included.\n',encoding='utf-8')
    secret=(ROOT/'compress-usagetap-key.local.txt').read_bytes().strip();patterns=[re.compile(rb'sk-(?:proj-)?[A-Za-z0-9_-]{20,}'),re.compile(rb'Bearer\s+[A-Za-z0-9_.-]{20,}')]
    files=[p for p in OUT.rglob('*') if p.is_file() and p.name not in ['all-results.zip','checksums.json','archive-validation.json']]
    def scan(content):
        if secret in content or any(p.search(content) for p in patterns):raise ValueError('Export credential scan failed')
    checks={p.relative_to(OUT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    for p in files:scan(p.read_bytes())
    write_json(OUT/'checksums.json',checks)
    with zipfile.ZipFile(OUT/'all-results.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in [*files,OUT/'checksums.json']:z.write(p,p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(OUT/'all-results.zip') as z:
        assert z.testzip() is None
        for name in z.namelist():
            content=z.read(name);scan(content)
            if name!='checksums.json':assert hashlib.sha256(content).hexdigest()==checks[name]
    with (OUT/'all-results.zip').open('rb') as handle:archive_sha=hashlib.file_digest(handle,'sha256').hexdigest()
    write_json(OUT/'archive-validation.json',{'members':len(files)+1,'credential_scan':'passed on files and decompressed members','checksums':'verified','archive_sha256':archive_sha})


def main():
    global AGGRESSIVENESS,WORK,OUT
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','run','review','build','package','all']);p.add_argument('--aggressiveness',type=float,choices=[.15,.25],default=.25);a=p.parse_args()
    AGGRESSIVENESS=a.aggressiveness;tag=f'{round(100*AGGRESSIVENESS):03d}'
    WORK=ROOT/f'data/public-benchmarks/longtext-aggressiveness-{tag}-20261109'
    OUT=ROOT/f'outputs/longtext-aggressiveness-{tag}-20261109'
    if a.phase in ['prepare','all']:prepare()
    if a.phase in ['run','all']:generate()
    if a.phase in ['review','all']:review()
    if a.phase in ['build','all']:build()
    if a.phase=='package':package()

if __name__=='__main__':main()
