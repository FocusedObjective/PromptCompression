"""Compact, source-backed companion for hosts with inline HTML size limits."""
import json
import argparse
import sys
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
OUT=ROOT/'outputs/longtext-expanded-benchmark-20261108'
from scripts.quality_validation import read


def build(out=OUT):
    report=read(out/'report.json');analysis=report['expanded_analysis'];review=report['semantic_review'];groups={}
    for scope,stats in analysis['by_scope'].items():
        ids={c['id'] for c in report['cases'] if scope=='all' or c['compression_disposition']==scope}
        rows=[]
        for dataset in sorted({c['dataset'] for c in report['cases'] if c['id'] in ids}):
            selected={c['id'] for c in report['cases'] if c['id'] in ids and c['dataset']==dataset}
            pairs=[p for p in review['pair_assessments'] if p['condition']=='full' and p['case_id'] in selected]
            scored=[p for p in pairs if p['before_semantic_score'] is not None and p['after_semantic_score'] is not None]
            rows.append({'dataset':dataset.split('/')[-1],'questions':len(selected),'eligible':len(pairs),'resolved':len(scored),
                'before':mean(p['before_semantic_score'] for p in scored) if scored else None,'after':mean(p['after_semantic_score'] for p in scored) if scored else None})
        groups[scope]={'tasks':stats['tasks'],'reduction':stats['weighted_context_reduction'],'rows':rows}
    follow=[r for r in report['regression_followup']['rows'] if r['setting']=='terra-medium' and r['condition'] in ['a0.50','a0.30']]
    data={'groups':groups,'follow':follow,'quality':analysis['accepted_quality']}
    template='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{color-scheme:light dark;--ink:var(--foreground,light-dark(#172638,#e3eaf4));--muted-ink:var(--muted-foreground,light-dark(#56667a,#a8b5c9));--track:var(--card,light-dark(#eef2f7,#202936));--line:var(--border,light-dark(#dae1e9,#334155));--accepted:var(--chart-2,light-dark(#17755e,#6ed7ad));--fallback:var(--chart-1,light-dark(#3862cb,#81a6ff));--skipped:var(--chart-3,light-dark(#ab6c13,#e6bb70))}*{box-sizing:border-box}html,body{margin:0;background:transparent}body{color:var(--ink);font:14px/1.5 var(--font-sans,system-ui,sans-serif)}h2,h3,p{margin:0}h2{font-size:22px;font-weight:500}h3{font-size:17px;font-weight:500;margin:20px 0 8px}p{margin:8px 0}small,.muted{color:var(--muted-ink)}.coverage{display:flex;height:20px;margin:12px 0 8px;border-radius:4px;overflow:hidden}.coverage span{display:block}.legend{display:flex;gap:16px;flex-wrap:wrap}.legend i{display:inline-block;width:10px;height:10px;margin-right:5px}.controls{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:18px 0}select{font:inherit;color:var(--ink);background:var(--track);border:1px solid var(--line);border-radius:5px;padding:8px}.bar-row{display:grid;grid-template-columns:minmax(130px,1fr) minmax(100px,2fr) 64px;gap:10px;align-items:center;margin:10px 0}.track{height:20px;background:var(--track)}.fill{height:20px;background:var(--accepted);transition:width .2s}.reference .fill{background:var(--fallback)}.num{text-align:right;font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px 7px;border-bottom:1px solid var(--line);vertical-align:top}th{font-weight:500;color:var(--muted-ink)}.quality-note{font-size:12px;color:var(--muted-ink)}@media(max-width:420px){.bar-row{grid-template-columns:110px minmax(70px,1fr) 52px;gap:7px}h2{font-size:20px}th,td{padding:7px 5px}}@media(prefers-reduced-motion:reduce){.fill{transition:none}}
</style></head><body><main id="benchmark-summary"><h2>Knowing what not to compress</h2><p class="muted">100 long-text questions · 97 source inputs · 900 main answers · 48 regression follow-up answers</p>
<div class="coverage" role="img" aria-label="43 accepted model compressions, 56 protected fallbacks, one intentional skip"><span style="width:43%;background:var(--accepted)"></span><span style="width:56%;background:var(--fallback)"></span><span style="width:1%;background:var(--skipped)"></span></div><div class="legend"><span><i style="background:var(--accepted)"></i>43 accepted</span><span><i style="background:var(--fallback)"></i>56 protected fallbacks</span><span><i style="background:var(--skipped)"></i>1 intentional skip</span></div>
<div class="controls"><label for="summary-scope">Compression decision</label><select id="summary-scope"><option value="accepted">Accepted model compression</option><option value="all">All inputs</option><option value="guard_rejected">Protected fallbacks</option><option value="intentional_skip">Intentional skip</option></select></div>
<h3>Context tokens saved</h3><div class="bar-row"><span id="scope-name"></span><div class="track"><div class="fill" id="scope-bar"></div></div><strong class="num" id="scope-value"></strong></div><div class="bar-row reference" id="reference-row"><span>All 100 inputs</span><div class="track"><div class="fill" id="overall-bar"></div></div><span class="num" id="overall-value"></span></div><p class="quality-note">Bars use a 0–100% scale. Savings are weighted by original context tokens; group membership comes from preparation decisions, not answer quality.</p>
<h3>Source-aware quality</h3><p id="scope-coverage" aria-live="polite"></p><div class="scroll"><table><thead><tr><th>Benchmark</th><th class="num">Questions</th><th class="num">Before</th><th class="num">After</th><th class="num">Resolved pairs</th></tr></thead><tbody id="summary-quality"></tbody></table></div><p class="quality-note">Terra-low screening with Sol-low escalation. Scores: 1 correct, 0.5 partly correct, 0 incorrect. Means use matched resolved pairs; unresolved pairs are unscored and can contain errors. Repeats are not independent documents.</p>
<h3>Two accepted news inputs exposed factual regressions</h3><p>A quantifier changed from one woman to both women, and a salary-payment cause was misattributed. The accepted-input comparison contains three corroborated declining call pairs and 20 unresolved pairs out of 129.</p>
<h3>Deeper checks: compress less, or preserve the source</h3><div class="scroll"><table><thead><tr><th>Case</th><th>Setting</th><th>Decision</th><th class="num">Tokens saved</th><th class="num">Fully correct</th></tr></thead><tbody id="summary-followup"></tbody></table></div><p class="quality-note">Fresh Terra-medium answers, three repeats per row; matched original-input controls were correct in all three repeats. These are two outcome-selected cases. Higher effort and Sol-high did not reliably fix the 0.50 errors. The complete report retains all settings, uncertainty, costs, source audits and original scores.</p>
</main><script id="summary-data" type="application/json">__DATA__</script><script>
const D=JSON.parse(document.getElementById('summary-data').textContent),$=id=>document.getElementById(id),pct=x=>(100*x).toFixed(1)+'%',names={accepted:'Accepted outputs',all:'All inputs',guard_rejected:'Protected fallbacks',intentional_skip:'Intentional skip'};
function update(){const scope=$('summary-scope').value,g=D.groups[scope];$('scope-name').textContent=names[scope];$('scope-bar').style.width=pct(g.reduction||0);$('scope-value').textContent=pct(g.reduction||0);$('reference-row').hidden=scope==='all';$('overall-bar').style.width=pct(D.groups.all.reduction);$('overall-value').textContent=pct(D.groups.all.reduction);const eligible=g.rows.reduce((s,r)=>s+r.eligible,0),resolved=g.rows.reduce((s,r)=>s+r.resolved,0);$('scope-coverage').textContent=g.tasks+' questions; '+resolved+' of '+eligible+' matched pairs resolved, '+(eligible-resolved)+' unresolved.';$('summary-quality').innerHTML=g.rows.map(r=>`<tr><td>${r.dataset}</td><td class="num">${r.questions}</td><td class="num">${r.before==null?'—':r.before.toFixed(3)}</td><td class="num">${r.after==null?'—':r.after.toFixed(3)}</td><td class="num">${r.resolved} / ${r.eligible}</td></tr>`).join('')}
$('summary-followup').innerHTML=D.follow.map(r=>`<tr><td>${r.case_id.includes('/5021490f')?'Mali salaries':'VX quantifier'}</td><td>${r.aggressiveness.toFixed(2)}</td><td>${r.compression_warnings.length?'Protected fallback':'Accepted'}</td><td class="num">${pct(r.context_reduction)}</td><td class="num">${r.candidate_verdicts.filter(v=>v==='correct').length} / 3</td></tr>`).join('');$('summary-scope').addEventListener('change',update);update();
</script></body></html>'''
    (out/'summary.html').write_text(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,default=OUT);build(parser.parse_args().out)
