"""Decision brief from frozen benchmark evidence; makes no model calls."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'outputs/longtext-expanded-benchmark-20261108/report.json'
OUT=ROOT/'outputs/longtext-benchmark-brief-20261108'


def build():
    report=json.loads(SOURCE.read_text(encoding='utf-8'))
    stats={}
    for scope in ['all','accepted']:
        ids={c['id'] for c in report['cases'] if scope=='all' or c['compression_disposition']=='accepted'}
        rows=[r for r in report['ledger'] if r['condition']=='full' and r['case_id'] in ids]
        before=sum(r['before_total_usd'] for r in rows)
        after=sum(r['after_including_compression_usd'] for r in rows)
        stats[scope]={'questions':len(ids),'paired_requests':len(rows),'before_usd':before,'after_usd':after,
                      'compression_fees_usd':sum(r['compression_usd'] for r in rows),
                      'net_saving_fraction':1-after/before,'after_per_100_baseline':100*after/before}
    all_stats=stats['all'];accepted=stats['accepted']
    website=ROOT/'outputs/longtext-benchmark-website-20261109/calculations.json'
    structured=json.loads(website.read_text(encoding='utf-8'))['metrics']['structured_json']
    json_full=structured['conditions']['full']
    decisions=report['expanded_analysis']['by_scope']
    protected=decisions['guard_rejected']['tasks']+decisions['intentional_skip']['tasks']
    failures=len(report['expanded_analysis']['accepted_quality']['corroborated_decline_cases'])
    quality=report['expanded_analysis']['accepted_quality']
    followup_path=ROOT/'outputs/longtext-aggressiveness-015-20261109/results.json'
    followup=json.loads(followup_path.read_text(encoding='utf-8'))
    comparisons=[]
    for level in [.30,.25,.15]:
        rows=[r for r in followup['rows'] if r['aggressiveness']==level]
        assert len(rows)==2
        vx=next(r for r in rows if '/cef9105b' in r['case_id'])
        mali=next(r for r in rows if '/5021490f' in r['case_id'])
        comparisons.append({'aggressiveness':level,'vx_context_saved':vx['context_reduction'],
                            'vx_correct':vx['correct'],'mali_correct':mali['correct'],
                            'candidate_correct':sum(r['correct'] for r in rows),
                            'candidate_answers':6,'unresolved':sum(r['uncertain'] for r in rows),
                            'accepted_cases':sum(not r['fallback'] for r in rows),
                            'protected_cases':sum(r['fallback'] for r in rows)})
        assert mali['fallback'] and mali['context_reduction']==0 and not vx['fallback']
    assert all(r['candidate_correct']==6 and r['unresolved']==0 for r in comparisons)
    receipt={'source_file':str(SOURCE),'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
             'price_date':report['pricing']['as_of'],'model':report['model'],'scopes':stats,
             'protected_or_skipped_questions':protected,'factual_regression_cases':failures,
             'quality':quality,'followup_source_file':str(followup_path),
             'followup_source_sha256':hashlib.sha256(followup_path.read_bytes()).hexdigest(),
             'followup_comparisons':comparisons,'structured_json':structured,
             'structured_summary_source':str(website),'structured_summary_sha256':hashlib.sha256(website.read_bytes()).hexdigest(),
             'framing':'Lead with net savings and answer correctness versus original-input controls. Source damage is a secondary diagnostic, not an observed answer regression by itself. Unresolved judgments are not passes. Fallbacks remain separate from accepted compression.',
             'basis':'Frozen application-prompt API-equivalent ledger, observed output usage, uncached scenario, compression allowance exhausted, compression fee per request. Offline judging costs excluded from production costs. Not a subscription invoice or a controlled estimate of compression-only causality.'}
    body='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{color-scheme:light dark;--ink:var(--foreground,light-dark(#172638,#e3eaf4));--muted-ink:var(--muted-foreground,light-dark(#56667a,#a8b5c9));--track:var(--card,light-dark(#eef2f7,#202936));--before:var(--chart-1,light-dark(#3862cb,#81a6ff));--after:var(--chart-2,light-dark(#17755e,#6ed7ad))}*{box-sizing:border-box}html,body{margin:0;background:transparent}body{color:var(--ink);font:15px/1.55 var(--font-sans,system-ui,sans-serif)}h1,h2,p{margin:0}h1{font-size:24px;line-height:1.25;font-weight:500}h2{font-size:17px;font-weight:500;margin:22px 0 7px}p{margin:10px 0}.lead{font-size:18px}.muted{color:var(--muted-ink)}.chart{margin:16px 0}.row{display:grid;grid-template-columns:105px minmax(0,1fr) 60px;align-items:center;gap:12px;margin:12px 0}.track{height:24px;background:var(--track)}.bar{height:24px;background:var(--before)}.after{background:var(--after)}.number{text-align:right;font-variant-numeric:tabular-nums}.note{font-size:12px;color:var(--muted-ink);margin-top:22px}@media(max-width:420px){h1{font-size:22px}.row{grid-template-columns:85px minmax(0,1fr) 58px;gap:8px}}
</style><style>table{border-collapse:collapse;width:100%;font-size:14px;margin:12px 0}th,td{text-align:left;padding:8px 5px;border-bottom:1px solid var(--border,light-dark(#dae1e9,#334155))}th{font-weight:500}.num{text-align:right;font-variant-numeric:tabular-nums}details{margin-top:20px}summary{cursor:pointer;font-weight:500}details p{font-size:14px}.subnote{font-size:13px;color:var(--muted-ink)}</style></head><body><main>
<h1>JSON and long text: savings and correct answers</h1>
<p class="lead"><strong>JSON: 31.3% lower modeled cost, 43.6% fewer context tokens, and 30/30 correct answers.</strong> All 10 inputs round-trip exactly; both newer source-aware reviewers agreed with the official scorer.</p>
<p>Compared with already-minified JSON, the full service saves another 16.4% in context tokens and 3.7% in net modeled cost. These results come from the existing 10-task JSON cohort and are kept separate from the expanded long-text results below.</p>
<div class="chart" role="img" aria-label="Per 100 dollars of original JSON model cost, the full-service scenario costs 68.7 dollars after fees."><div class="row"><span>JSON before</span><div class="track"><div class="bar" style="width:100%"></div></div><span class="number">$100</span></div><div class="row"><span>After + fees</span><div class="track"><div class="bar after" style="width:68.7%"></div></div><strong class="number">$68.7</strong></div></div>
<p class="lead">The 100-task long-text run at 0.50 cost about <strong>__OVERALL__% less</strong>, but <strong>__FAILURES__ news inputs had confirmed answer regressions</strong>. Gentler settings produced correct answers in the targeted follow-ups below.</p>
<h2>Long text: modest savings, with answer regressions</h2>
<div class="chart" role="img" aria-label="For every 100 dollars of baseline model cost, the compressed workload cost about __AFTER__ dollars, including compression fees."><div class="row"><span>Before</span><div class="track"><div class="bar" style="width:100%"></div></div><span class="number">$100</span></div><div class="row"><span>After + fees</span><div class="track"><div class="bar after" style="width:__AFTER__%"></div></div><strong class="number">$__AFTER__</strong></div></div>
<p>Across 100 questions, modeled cost fell about __OVERALL__% including compression fees. On the <strong>__ACCEPTED__ inputs with accepted compression</strong>, it fell about <strong>__CONDITIONAL__%</strong>. The other __PROTECTED__ inputs were protected by fallback or intentionally skipped; their savings remain in the overall result and outside the accepted-compression average.</p>
<p>The accepted inputs had <strong>__DECLINES__ matched answer regressions across __FAILURES__ questions</strong>. Another __UNRESOLVED__ of __PAIRS__ answer comparisons remained unresolved; these do not count as passes.</p>
<h2>Gentler settings: correct answers in the tested repeats</h2>
<p>All three settings produced <strong>6/6 answers judged correct</strong>, matching the correct original-input controls. Savings below are <strong>context tokens on the VX case</strong>, not total running-cost savings.</p>
<div class="chart" role="img" aria-label="VX context tokens saved: 18.4 percent at aggressiveness 0.30, 15.3 percent at 0.25, and 9.7 percent at 0.15. Each setting produced three correct VX answers.">__FOLLOWUP_BARS__</div>
<table><thead><tr><th>Level</th><th class="num">VX correct</th><th class="num">Mali correct</th></tr></thead><tbody>__FOLLOWUP_ROWS__</tbody></table>
<p><strong>Knowing when to preserve the source is part of the value.</strong> Mali used protected original text at every gentler setting: correct answers, zero context savings. VX used accepted compression.</p>
<p class="subnote">These are two selected regression cases, with three repeats per case and setting. They support broader testing of 0.30; they do not establish a default or predict savings across the full workload.</p>
<h2>What decides success</h2>
<p><strong>Save money without adding incorrect or materially incomplete answers.</strong> Compare answers with original-input controls, keep unresolved judgments visible, and report accepted-compression savings alongside the overall result.</p>
<details><summary>Source damage and deeper analysis</summary>
<p>Source damage helps explain failures and identify fragile inputs. It is a secondary diagnostic: damaged wording alone does not count as an observed answer-quality regression.</p>
<p>At 0.50, lost causal wording in Mali and a changed quantity in VX were linked to factual answer errors. Stronger answer models did not reliably repair those errors.</p>
<p>At 0.30 and 0.25, the VX source still said “one two women,” but all three answers correctly described one woman becoming ill. At 0.15, “one of two women” was clearer. That is better source preservation; these repeats showed no additional answer-quality gain.</p>
</details>
<details><summary>Measurement and evidence</summary>
<p>The full study uses 100 long-text questions and three answer repeats per condition at 0.50. Cost estimates use frozen Terra prices dated __DATE__, observed output usage and compression fees. They are API-equivalent estimates, not subscription invoice savings. Offline evaluation costs are excluded from running costs.</p>
<p>The targeted 0.30, 0.25 and 0.15 follow-ups use Terra medium with three original-input controls and three candidate answers per case. Source-aware Terra-low and Sol-low reviewers judged the answers. Historical results remain frozen; these follow-ups do not replace the full study.</p>
</details>
</main></body></html>'''
    replacements={'__OVERALL__':f"{100*all_stats['net_saving_fraction']:.0f}",'__AFTER__':f"{all_stats['after_per_100_baseline']:.0f}",
                  '__ACCEPTED__':str(accepted['questions']),'__CONDITIONAL__':f"{100*accepted['net_saving_fraction']:.0f}",
                  '__PROTECTED__':str(protected),'__FAILURES__':str(failures),'__DATE__':report['pricing']['as_of'],
                  '__DECLINES__':str(quality['corroborated_decline_pairs']),'__UNRESOLVED__':str(quality['unresolved_pairs']),
                  '__PAIRS__':str(quality['eligible_pairs'])}
    replacements['__FOLLOWUP_BARS__']=''.join(f'<div class="row"><span>Level {r["aggressiveness"]:.2f}</span><div class="track"><div class="bar after" style="width:{100*r["vx_context_saved"]:.4f}%"></div></div><strong class="number">{100*r["vx_context_saved"]:.1f}%</strong></div>' for r in comparisons)
    replacements['__FOLLOWUP_ROWS__']=''.join(f'<tr><td>{r["aggressiveness"]:.2f}</td><td class="num">{r["vx_correct"]}/3</td><td class="num">{r["mali_correct"]}/3</td></tr>' for r in comparisons)
    for key,value in replacements.items():body=body.replace(key,value)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'brief.html').write_text(body,encoding='utf-8')
    (OUT/'calculations.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(OUT/'brief.html')


if __name__=='__main__':build()
