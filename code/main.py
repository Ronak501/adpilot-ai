import argparse, json, csv
from inventory import price_slots
from audit import audit
from hybrid import enrich, alternatives
from decision import contextualize, test_target
from collections import defaultdict
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from engine import (ROOT,requests,samples,rows,briefs,query_performance,compare_ads,placement,
                    optimize_budget,analyze_ab_test,inspect_creative,propose_experiment)

class State(TypedDict,total=False):
    q:dict
    fraction:float
    brief:str
    items:list
    trace:list
    left:float
    plan:dict
    checks:dict

def get_client_brief(state):
    q=state['q']
    return dict(brief=briefs[q['campaign_id']],trace=['get_client_brief ? '+q['campaign_id']+' · cutoff '+q['as_of']])

def retrieve(state):
    items=query_performance(state['q'])
    for x in items: compare_ads(state['q'],x)
    return dict(items=items,trace=state['trace']+[f"query_performance + compare_ads ? {len(items)} deliveries for maturity and eligibility"])

def compare_markets(state):
    items=state['items']
    left=optimize_budget(state['q'],items,state.get('fraction',1))
    return dict(items=items,left=left,trace=state['trace']+[f"optimize_budget ? Ranked placements across {len(set(x['s']['region'] for x in items))} markets · reserve USD {left:g}"])

def refs(items):
    result={}
    for x in items:
        d=x['d']
        result[d['delivery_id']]=f"{x['s']['region']} · {d['ad_id']} · USD {d['spend_usd']}"
        result[d['ad_id']]=x['a']['ad_copy'] or x['a']['cta'] or 'Catalog'
        if x.get('visual_reference'): result[d['ad_id']]+=' ? '+x['visual_reference']
        if x['audit']: result[x['audit']['report_id']]=f"Live-mode misroutes {x['audit']['numerator']}/{x['audit']['denominator']}"
        for z in x['reference']: result[z['report_id']]=f"{z['event']}: {z['count']}. {z['measurement_definition'] or ''}"
        if x['o']: result[x['o']['report_id']]=f"{x['o']['event']} count {x['o']['count']}"
        if x['g']: result[x['g']['report_id']]=f"{x['g']['metric']} {x['g']['numerator']}/{x['g']['denominator']}"
        for t in x['tests']: result[t['comparison_id']]=t['held_fixed']
        for v in x['segments']: result[v['segment_report_id']]=f"{v['cta_clicks']} CTA clicks from {v['playbacks_at_start']} starting plays"
        for l in x['limits']: result[l['limit_id']]=l['reason']
    return [dict(source_id=k,detail=v) for k,v in result.items()]

def recommend(state):
    items,q,left=state['items'],state['q'],state['left']
    funded=[x for x in items if x['amount']]
    comparisons=analyze_ab_test(items)
    candidates=[x for x in items if x['a']['ad_source']=='campaign' and x['s']['eligible']]
    creative=[]
    target=test_target(q,items)
    if candidates:
        base=target or max(funded or candidates,key=lambda x:(bool(x['segments']),x['amount'],x['score']))
        creative=[contextualize(q,base,inspect_creative(base))]
        if target is False:
            creative[0].update(element='current copy',proposed_change='Retain the existing version. The specified settled-zero trigger is absent.')
        trial=propose_experiment(q,creative[0],left)
        trial.update(price_slots(q,items,left))
        if target is not False and base.get('crop') is None: comparisons.append(trial)
    notes=[]
    for x in items:
        if x['reference']:
            counts=', '.join(f"{z['count']} {z['event']}" for z in x['reference'])
            notes.append(f"{x['d']['delivery_id']} reports {counts}. This funnel extract lacks matched {q['success_event']} and {q['secondary_metric']} evidence. Do not use it to forecast qualifying efficiency.")
    if funded:
        lead=max(funded,key=lambda x:x['score'])
        notes.append(f"Prioritize {lead['a']['ad_id']} in {lead['s']['region']} under {q['objective']} after eligibility and limits. Historical rates may change with scale.")
        if lead['confidence']['level']=='sensitive':
            notes.append('The secondary estimate is sensitive to sampling variation. Recheck the next settled cohort before scaling further.')
    for x in items:
        if x.get('bounds'):
            b=x['bounds']
            notes.append(f"Request handoff for {x['d']['delivery_id']}: best {b['best_pct']}%, worst {b['worst_pct']}%, additional misroutes tolerated {b['additional_tolerated']}. Reconsider after adjudication.")
        if x.get('arm_summary') and x['amount']:
            notes.append('Use the pooled assigned arm for ranking, not the highest-performing batch.')
    if 'signed seven-day reconciliation' in q['question'].lower():
        notes.append('Count only the latest signed seven-day household reconciliation. Operational submissions can duplicate households.')
    if any(x['audit'] for x in items):
        notes.extend(f"{x['a']['ad_id']} live-mode misroutes {x['audit']['numerator']}/{x['audit']['denominator']}." for x in items if x['audit'])
    for x in items:
        if x.get('visual_reference'):
            notes.append(f"{x['a']['ad_id']} {x['visual_reference']} ({'matches' if x['cleared'] else 'conflicts with'} signed clearance).")
    for x in items:
        m=x['metric']
        why=f"Fund USD {x['amount']:g}" if x['amount'] else x['reason'] if x['reason']!='Eligible' else 'Hold after ranking and caps'
        notes.append(f"{x['s']['region']} {x['a']['ad_id']} ({x['d']['delivery_id']}) · {why}. {q['objective']} {m['primary']['value'] if m['primary']['value'] is not None else m['primary']['status']}, {q['secondary_metric']} {str(round(m['secondary']['value'],2))+'%' if m['secondary']['value'] is not None else m['secondary']['status']}.")
    if candidates and 'selection' in trial:
        notes.append(f"Test decision: {trial['selection']}. USD {trial['estimated_cost_usd']} vs USD {left} available. Result {trial['result_date']} vs {trial['deadline']}. Inventory {trial['available_per_arm']} vs {trial['required_per_arm']} required per arm.")
    plan=dict(case_id=q['case_id'],allocations_json=[dict(**placement(x),allocation_usd=x['amount']) for x in funded],
              unallocated_budget_usd=left,decision_metrics_json=[x['metric'] for x in items],
              creative_recommendations_json=creative,comparisons_json=comparisons,evidence_refs_json=refs(items),
              rationale=' '.join(notes)+f" Reserve USD {left:g}. Revisit when additional settled evidence or approved capacity becomes available.")
    return dict(plan=plan,trace=state['trace']+[f"Reviewed {sum(c['status']=='analyzed' for c in comparisons)} recorded comparisons and {sum(c['status']=='proposed' for c in comparisons)} proposed tests" ])

def validate_plan(state):
    q,p,items=state['q'],state['plan'],state['items']
    fresh=query_performance(q)
    checks={'Brief':state['brief']==briefs[q['campaign_id']],
            'Source records':bool(fresh) and refs(fresh)==p['evidence_refs_json'],
            'Budget':p['unallocated_budget_usd']>=0 and abs(sum(a['allocation_usd'] for a in p['allocations_json'])+p['unallocated_budget_usd']-float(q['budget_usd']))<.005,
            'Scope and caps':True,'Settled outcomes':True,'Secondary limit':True,
            'Metrics':len(items)==len(fresh)==len(p['decision_metrics_json']),
            'Recorded comparisons':analyze_ab_test(items)==[c for c in p['comparisons_json'] if c['status']=='analyzed'],
            'Creative reference':bool(p['creative_recommendations_json']) and all(any(x['a']['ad_id']==c['ad_variant_id'] and inspect_creative(x)['reference']==c['reference'] for x in fresh) for c in p['creative_recommendations_json'])}
    used=defaultdict(float)
    for x in fresh: compare_ads(q,x)
    optimize_budget(q,fresh,state.get('fraction',1))
    for x,m in zip(fresh,p['decision_metrics_json']):
        checks['Metrics'] &= x['metric']==m
    checks['Allocation replay']=[dict(**placement(x),allocation_usd=x['amount']) for x in fresh if x['amount']]==p['allocations_json']
    checks['Trace consistency']=fresh==items
    checks['Test design']=all(c.get('varied') and c.get('held_fixed') and len(set(c['arms']))>=2 and
        (c['status']=='analyzed' or (q['secondary_metric'] in c.get('decision_rule','') and q['objective'] in c['decision_rule']
        and ('per arm' not in q['question'] or 'estimated_cost_usd' in c))) for c in p['comparisons_json'])
    checks['Recommendation consistency']=recommend(state)['plan']==p
    funded=[x for x in items if x['amount']]
    checks['Scope and caps'] &= [dict(**placement(x),allocation_usd=x['amount']) for x in funded]==p['allocations_json']
    for x in funded:
        s=x['s']
        used[s['scope_id']]+=x['amount']
        checks['Scope and caps'] &= bool(s['eligible'] and x['a']['ad_source']=='campaign' and x['a']['campaign_id']==q['campaign_id'] and 0<x['amount']<=x['cap'] and (s['max_spend_usd'] is None or used[s['scope_id']]<=s['max_spend_usd']+.001))
        checks['Settled outcomes'] &= bool(x['o'].get('count') and (x['o']['settles_on'] or '')<=q['as_of'])
        g=x['g']
        if x.get('bounds'):
            checks['Secondary limit'] &= x['bounds']['worst_pct']<=float(q['secondary_limit_pct'])
            continue
        checks['Secondary limit'] &= bool(g and g['denominator'] and g['numerator'] is not None and (g['settles_on'] or '')<=q['as_of'] and
            (g['numerator']*100-float(q['secondary_limit_pct'])*g['denominator'])*(1 if q['secondary_operator']=='<=' else -1)<=1e-8)
    checks['Placement clearance']=all(x.get('cleared',True) for x in funded)
    checks['Live routing']=all(q['secondary_metric']!='first_attempt_assigned_test_link_share' or
        (x['audit'].get('numerator')==0 and (x['audit'].get('settles_on') or '')<=q['as_of']) for x in funded)
    checks['Slot feasibility']=all(opt['feasible']==(opt['estimated_cost_usd']<=p['unallocated_budget_usd']
        and opt['result_date']<=opt['deadline'] and opt['required_per_arm']<=opt['available_per_arm'])
        for trial in p['comparisons_json'] for opt in trial.get('options',[]))
    return dict(checks=checks,trace=state['trace']+[f"validate_plan ? Passed {sum(checks.values())}/{len(checks)} structural checks"])

builder=StateGraph(State)
prev=START
for node in (get_client_brief,retrieve,compare_markets,recommend,validate_plan):
    builder.add_node(node)
    builder.add_edge(prev,node.__name__)
    prev=node.__name__
builder.add_edge(prev,END)
agent=builder.compile()

def run(q,fraction=1):
    return agent.invoke(dict(q=q,fraction=fraction))

def allocation_key(entries):
    return sorted((a['ad_variant_id'],a['scope']['scope_id'],a['allocation_usd']) for a in entries)

def benchmark():
    expected={r['case_id']:json.loads(r['allocations_json']) for r in rows('sample_output.csv')}
    return {q['case_id']:allocation_key(run(q)['plan']['allocations_json'])==allocation_key(expected[q['case_id']]) for q in samples}

def batch(reviewer=None,mode='v3'):
    report=ROOT/'code/evaluation'
    report.mkdir(exist_ok=True)
    matches=benchmark()
    print('Exact sample allocations',sum(matches.values()),len(matches),flush=True)
    results=[run(q) for q in requests]
    for r in results:
        r['counterfactuals']=alternatives(r)
        r['trace'].append('Sensitivity: +10% budget and one percentage point tighter secondary limit')
        r['tools']=[dict(name='get_client_brief',id=r['q']['campaign_id']),
            dict(name='query_performance',ids=[x['d']['delivery_id'] for x in r['items']]),
            dict(name='compare_ads',confidence=[x['confidence']['level'] for x in r['items']]),
            dict(name='optimize_budget',reserve=r['left']),
            dict(name='analyze_ab_test',ids=[c['comparison_id'] for c in r['plan']['comparisons_json'] if c['comparison_id']]),
            dict(name='validate_plan',checks=dict(r['checks']))]
    assert len({r['q']['case_id'] for r in results})==len(requests)
    if reviewer:
        results=[enrich(r,reviewer,mode) for r in results]
    for r in results:
        errors,flags=audit(r)
        r['review_flags']=flags
        r['checks']['Independent audit']=not errors
        if errors or not all(r['checks'].values()):
            raise ValueError((r['q']['case_id'],errors,r['checks']))
        r['trace'].append('Independent audit checked final plan against source tables')
    with (ROOT/'output.csv').open('w',encoding='utf8',newline='') as f,(report/'traces.jsonl').open('w',encoding='utf8') as log:
        w=csv.DictWriter(f,fieldnames=list(results[0]['plan']))
        w.writeheader()
        for r in results:
            w.writerow({k:json.dumps(v,ensure_ascii=False,allow_nan=False) if k.endswith('_json') else v for k,v in r['plan'].items()})
            log.write(json.dumps({k:v for k,v in r.items() if k!='brief'},ensure_ascii=False)+'\n')
    lines=['# Structural evaluation','',f'Exact sample allocation matches: {sum(matches.values())}/{len(matches)}. Qualitative fit and optimality require review.','']
    for r in results:
        failed=[k for k,v in r['checks'].items() if not v]
        if reviewer and r['gemini'].get('fallback'): failed.append('candidate reverted')
        if r['review_flags']: failed.extend(r['review_flags'])
        lines.append(f"- {r['q']['case_id']} | "+('REVIEW '+', '.join(failed) if failed else 'PASS structural checks')+' | '+' → '.join(r['trace']))
    (report/'evaluation.md').write_text('\n'.join(lines),encoding='utf8')
    (report/'usage_report.md').write_text(f'# Usage\n\nLocal deterministic LangGraph run over {len(results)} requests. No model providers. 0 calls, 0 input and output tokens, 0 total tokens, 0 tokens/request. Estimated model cost $0 total and $0/request. Excludes development and optional interactive review.',encoding='utf8')
    if reviewer:
        (report/'usage_report.md').write_text(reviewer.usage(len(results)),encoding='utf8')
    print('Structural passes',sum(all(r['checks'].values()) for r in results),'funded cases',sum(bool(r['plan']['allocations_json']) for r in results))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--gemini-usd',type=float)
    parser.add_argument('--mode',choices=['v2','v3'],default='v3')
    args=parser.parse_args()
    if args.gemini_usd is None: batch()
    else:
        from gemini import Reviewer
        batch(Reviewer(args.gemini_usd),args.mode)
