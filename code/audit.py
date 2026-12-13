"""Read-only independent verification. Does not import planner, prompts, or scores."""
import csv, json, math, re, sqlite3
from pathlib import Path
from collections import defaultdict, Counter
from functools import lru_cache
from decimal import Decimal

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'dataset'
with (DATA/'output.csv').open(encoding='utf-8-sig') as file:
    HEADER=next(csv.reader(file))
FIELDS={'allocations_json':('ad_variant_id','scope','allocation_usd'),
        'decision_metrics_json':('ad_variant_id','scope','primary','secondary'),
        'creative_recommendations_json':('ad_variant_id','element','reference','proposed_change'),
        'comparisons_json':('arms','status','comparison_id','varied','held_fixed'),
        'evidence_refs_json':('source_id','detail')}
STATUS={'confirmed','pending','unavailable','partial_window','projected'}

@lru_cache
def table(name):
    db=sqlite3.connect((DATA/(name+'.sqlite')).as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    groups=defaultdict(list)
    field={'case_scopes':'case_id','delivery_report':'scope_id','ads':'ad_id','ad_limits':'scope_id'}.get(name,'delivery_id')
    for row in db.execute('SELECT * FROM '+name):
        groups[row[field]].append(dict(row))
    db.close()
    return groups

def cents(v):
    return Decimal(str(v))*100

def valid_money(v):
    return type(v) in (float,int) and math.isfinite(v) and v>=0 and cents(v)%1==0

def schema(p):
    if set(p)!=set(HEADER) or not valid_money(p['unallocated_budget_usd']) or not isinstance(p['rationale'],str) or not p['rationale'].strip(): return False
    for col,fields in FIELDS.items():
        if not isinstance(p[col],list): return False
        for entry in p[col]:
            if not isinstance(entry,dict) or not all(k in entry for k in fields): return False
            if 'scope' in fields and (not isinstance(entry['scope'],dict) or not entry['scope'].get('scope_id')): return False
            if col=='allocations_json' and (not valid_money(entry['allocation_usd']) or not entry['allocation_usd']): return False
            if col=='decision_metrics_json':
                for k in ('primary','secondary'):
                    obj=entry[k]
                    if not isinstance(obj,dict) or not {'name','unit','value','status'}<=obj.keys() or obj['status'] not in STATUS: return False
                    if obj['value'] is not None and (type(obj['value']) not in (int,float) or not math.isfinite(obj['value'])): return False
                if not {'operator','limit','meets_limit'}<=entry['secondary'].keys(): return False
            if col=='comparisons_json':
                if any(not isinstance(entry[k],list) or not entry[k] or not all(isinstance(a,str) and a for a in entry[k]) for k in ('arms','held_fixed','varied')): return False
                if len(set(entry['arms']))<2 or entry['status'] not in ('analyzed','proposed'): return False
                if entry['status']=='proposed' and (entry['comparison_id'] is not None or not entry.get('decision_rule')): return False
                if entry['status']=='analyzed' and (not entry['comparison_id'] or not entry.get('finding')): return False
    return True

def audit(r):
    p,q=r['plan'],r['q']
    errors=set()
    flags=set()
    if not schema(p): return ['schema'],[]
    if p['case_id']!=q['case_id']: errors.add('case id')
    date=q['as_of']
    if sum(cents(a['allocation_usd']) for a in p['allocations_json'])+cents(p['unallocated_budget_usd'])!=cents(q['budget_usd']): errors.add('budget')
    refs={a['source_id'] for a in p['evidence_refs_json']}
    ids=set()
    metrics={m.get('delivery_id'):m for m in p['decision_metrics_json']}
    traced={x['d']['delivery_id']:x for x in r['items']}
    legal=set()
    arms=defaultdict(set)
    deliveries=set()
    scope_used=Counter()
    booked=set()
    for a in p['allocations_json']:
        key=(a['scope']['scope_id'],a['ad_variant_id'])
        if key in booked: errors.add('duplicate allocation')
        booked.add(key)
        scope_used[key[0]]+=cents(a['allocation_usd'])
    for s in table('case_scopes')[q['case_id']]:
        sid=s['scope_id']
        if s['max_spend_usd'] is not None and scope_used[sid]>cents(s['max_spend_usd']): errors.add('scope cap')
        for d in table('delivery_report')[sid]:
            if d['delivery_date']>date: continue
            did=d['delivery_id']
            deliveries.add(did)
            ad=d['ad_id']
            a=table('ads')[ad][0]
            ids.update([ad,did])
            def visible(name):
                return sorted([z for z in table(name)[did] if z['reported_on']<=date],key=lambda z:z['reported_on'])
            outcomes=[z for z in visible('outcome_reports') if z['stage']=='outcome' and z['event']==q['success_event']]
            if 'signed seven-day reconciliation' in q['question'].lower():
                outcomes=[z for z in outcomes if (z['measurement_definition'] or '').startswith('Signed seven-day')]
            secondary=[z for z in visible('secondary_reports') if z['metric']==q['secondary_metric']]
            o=outcomes[-1] if outcomes else {}
            g=secondary[-1] if secondary else {}
            if did in q['question'].split():
                ids.update(z['report_id'] for z in visible('outcome_reports') if z['stage']=='funnel')
            for z in (o,g):
                if z: ids.add(z['report_id'])
            for z in visible('secondary_reports'):
                if z['metric']=='live_mode_misrouting_rate': ids.add(z['report_id'])
            limits=[l for l in table('ad_limits')[sid] if l['ad_id']==ad and max(l['effective_on'],l['reported_on'])<=date]
            if limits:
                latest=max((l['effective_on'],l['reported_on']) for l in limits)
                limits=[l for l in limits if (l['effective_on'],l['reported_on'])==latest]
            ids.update(l['limit_id'] for l in limits)
            ids.update(z['segment_report_id'] for z in visible('video_segment_metrics'))
            for t in visible('ab_tests'):
                ids.add(t['comparison_id'])
                arms[t['comparison_id']].add(t['arm_id'])
            if did not in metrics or did not in traced:
                errors.add('missing delivery')
                continue
            x=traced[did]
            if (d,s,a,o,g,limits)!=(x['d'],x['s'],x['a'],x['o'],x['g'],x['limits']): errors.add('source mismatch')
            if any(z and z['report_id'] not in refs for z in (o,g)) or did not in refs: errors.add('missing citation')
            m=metrics[did]
            if m['ad_variant_id']!=ad or m['scope']['scope_id']!=sid: errors.add('metric scope')
            n=o.get('count') if (o.get('settles_on') or '')<=date else None
            if n!=m.get('qualifying_outcomes') or m.get('spend_usd')!=d['spend_usd']: errors.add('count or spend')
            if m['primary']['name']!=q['objective'] or m['secondary']['name']!=q['secondary_metric']: errors.add('wrong objective')
            if q['objective']=='cost_per_outcome':
                expected=d['spend_usd']/n if n and d['spend_usd'] else None
                if expected!=m['primary']['value']: errors.add('unit cost')
            elif q['objective']=='net_value' and q['outcome_value_usd'] and n:
                if round(n*float(q['outcome_value_usd'])-d['spend_usd'],2)!=m['primary']['value']: errors.add('net value')
            den=g.get('denominator')
            num=g.get('numerator')
            rate=100*num/den if den and num is not None and (g['settles_on'] or '')<=date else None
            if m['secondary']['value']!=rate: errors.add('secondary arithmetic')
            threshold=float(q['secondary_limit_pct'])
            meets=None if rate is None else rate<=threshold if q['secondary_operator']=='<=' else rate>=threshold
            if g.get('metric')=='live_mode_misrouting_rate' and rate is None and 'worst-case' in q['question']:
                observed=int(re.search(r'records (\d+) misroutes',q['question'])[1])
                meets=(observed+2)<=threshold
                if m['secondary'].get('bounds',{}).get('worst_pct')!=observed+2: errors.add('missing bounds')
            if m['secondary']['meets_limit']!=meets or m['secondary']['operator']!=q['secondary_operator'] or m['secondary']['limit']!=threshold: errors.add('limit classification')
            if (sid,ad) not in booked: continue
            amount=next(z['allocation_usd'] for z in p['allocations_json'] if z['ad_variant_id']==ad and z['scope']['scope_id']==sid)
            if not s['eligible'] or a['ad_source']!='campaign' or a['campaign_id']!=q['campaign_id']: errors.add('ineligible')
            if not n or not meets: errors.add('unsettled or limit violation')
            if any(l['max_spend_usd'] is not None and amount>l['max_spend_usd'] for l in limits): errors.add('ad cap')
            if any(l['remaining_capacity'] is not None and n and cents(amount)*n>cents(d['spend_usd'])*l['remaining_capacity'] for l in limits): errors.add('capacity')
            if q['objective']=='max_confirmed_outcomes' and 'No partial' in q['question']:
                if len(booked)>1 or not any(l['max_spend_usd']==amount for l in limits): errors.add('whole block')
                if n and int(cents(amount)*n/cents(d['spend_usd']))!=m['primary']['value']: errors.add('forecast')
            if 'must run in full because production is locked' in q['question']: errors.add('address conflict')
            if 'Placement approval requires' in q['question']: flags.add('verify rendered cue')
            if x.get('cleared') is False: errors.add('clearance')
            legal.add((sid,ad))
    if booked!=legal: errors.add('unknown placement')
    if deliveries!=set(metrics) or len(metrics)!=len(p['decision_metrics_json']): errors.add('delivery coverage')
    if refs-ids: errors.add('unverified source')
    seen={c['comparison_id']:set(c['arms']) for c in p['comparisons_json'] if c['status']=='analyzed'}
    if seen!=arms: errors.add('arm IDs')
    for c in p['comparisons_json']:
        if c['status']=='proposed':
            if 'estimated_cost_usd' in c and c['fits_budget']!=(c['estimated_cost_usd']<=p['unallocated_budget_usd']): errors.add('trial cost')
            if 'only if the current cohort has a settled count of zero' in q['question']:
                ad=re.search(r'test for (ad_\d+)',q['question'])[1]
                if not any(m['ad_variant_id']==ad and m['qualifying_outcomes']==0 for m in metrics.values()) or ad not in c['arms'][0]: errors.add('zero trigger')
    if any(c['element'] in ('image caption contrast','opening frame','caption typography') for c in p['creative_recommendations_json']): flags.add('generic visual edit')
    if any(c['ad_variant_id'] and c['ad_variant_id'] not in refs for c in p['creative_recommendations_json']): errors.add('uncited creative')
    if not r.get('trace'): errors.add('no tool trace')
    if re.search(r'guaranteed (?:\d+|lift)|proven causal',json.dumps(p),re.I): errors.add('unsupported claim')
    return sorted(errors),sorted(flags)

def read_run(folder):
    with (folder/'code/evaluation/traces.jsonl').open(encoding='utf8') as f:
        return [json.loads(line) for line in f]

if __name__=='__main__':
    for folder in (ROOT/'.adpilot/v1-original',ROOT):
        if not folder.exists(): continue
        results=[audit(r) for r in read_run(folder)]
        print(folder.name,sum(not e for e,f in results),Counter(z for e,f in results for z in e),Counter(z for e,f in results for z in f))
