"""Benchmark without modifying output.csv. One process per configuration."""
import argparse, csv, json, time, statistics
from collections import Counter
from audit import audit, read_run, ROOT
from main import run, samples, requests, rows, allocation_key
from hybrid import enrich
from gemini import Reviewer

OUT=ROOT/'code/evaluation'
OLD=ROOT/'.adpilot/v1-original'

def metrics(records,latencies,correct,usd):
    reviews=[audit(r) for r in records]
    return dict(samples=correct,scored=len(records),clean=sum(not e for e,f in reviews),
                cited=sum(not set(e).intersection({'unverified source','source mismatch','missing citation'}) for e,f in reviews),
                limits=sum(not set(e).intersection({'unsettled or limit violation','limit classification'}) for e,f in reviews),
                p50_ms=round(1000*statistics.median(latencies),2),
                p95_ms=round(1000*statistics.quantiles(latencies,n=100)[94],2),usd=round(usd,6))

def measure(mode,budget):
    reviewer=Reviewer(budget) if mode in ('v2','v3') else None
    expected={s['case_id']:allocation_key(json.loads(s['allocations_json'])) for s in rows('sample_output.csv')}
    def evaluate(q):
        r=run(q)
        return enrich(r,reviewer,mode) if reviewer else r
    correct=sum(allocation_key(evaluate(q)['plan']['allocations_json'])==expected[q['case_id']] for q in samples)
    costs=sum(c['usd'] for c in reviewer.calls.values()) if reviewer else 0
    records=[]
    times=[]
    for q in requests:
        start=time.perf_counter()
        records.append(evaluate(q))
        times.append(time.perf_counter()-start)
    usd=sum(c['usd'] for c in reviewer.calls.values())-costs if reviewer else 0
    return records,metrics(records,times,correct,usd)

def report(records,new):
    old=read_run(OLD)
    before={r['q']['case_id']:r for r in old}
    original=metrics(old,json.loads((OLD/'scored.json').read_text()),int((OLD/'sample_matches.txt').read_text()),0)
    changes=0
    with (OUT/'audit.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['case_id','baseline_errors','baseline_flags','current_errors','current_flags','allocation_changed','review_topic'])
        for r in records:
            prev=before[r['q']['case_id']]
            changed=allocation_key(prev['plan']['allocations_json'])!=allocation_key(r['plan']['allocations_json'])
            changes+=int(changed)
            w.writerow([r['q']['case_id'],*[' | '.join(v) for v in (*audit(prev),*audit(r))],changed,
                        'Compare signed terms, cohort identity and creative evidence' if changed else ''])
    lines=['# Campaign benchmark','',
           'Development sample accuracy is exact equality of sorted (ad, scope, USD) tuples on 37 worked examples. The examples informed development. There are no supplied labels for the 500 scored decisions.','',
           '| Run | Worked allocations /37 | Audit clean /500 | Source checks /500 | Secondary checks /500 | Median ms | P95 ms | Inference USD |',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,result in [('V1 archived',original),('V1 revised',new)]:
        lines.append('| '+name+' | '+' | '.join(str(result[k]) for k in ('samples','clean','cited','limits','p50_ms','p95_ms','usd'))+' |')
    lines+=['| V2 text planner | unavailable | — | — | — | — | — | — |',
            '| V3 multimodal + judge | unavailable | — | — | — | — | — | — |','',
            f'{changes} scored allocation tuples changed at the case level. See audit.csv for every case. Retain revised V1 for this export because worked matches were preserved and fewer cases triggered independent checks. No live comparison to V2 or V3 was possible. The configured Google credential was rejected. Mocked responses were used only in tests.','',
            'Each timed run used a fresh process, samples first, then 500 scored decisions in file order. Per-case latency excludes initial indexing, post-run audit, report writing and sensitivity projections. Media measurement caches warm during execution. One local pass, not a service latency guarantee.','',
            'Source checks compare trace records and cited IDs with separately loaded SQLite tables. Secondary checks cover arithmetic classification and funded observations. Audit checks overlap. A pass does not validate every natural-language claim or imply an official score. Creative relevance, novel eligibility language, statistical power and causal validity need independent review. No percentage is claimed for them.','',
            'The baseline used operational rather than signed counts, omitted uncertainty bounds, recommended tests without checking settled-zero triggers and funded a locked conflicting storefront. Older creative notes were derived from supplied media, not answer labels. Production logic does not branch on case IDs. The reference CSV is used only in sample benchmarking.']
    (OUT/'benchmark.md').write_text('\n'.join(lines)+'\n',encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=['v1','v2','v3'],default='v1')
    parser.add_argument('--gemini-usd',type=float,default=0)
    parser.add_argument('--compare-archive',action='store_true')
    args=parser.parse_args()
    records,result=measure(args.mode,args.gemini_usd)
    print(json.dumps(result))
    if args.compare_archive and args.mode=='v1': report(records,result)
