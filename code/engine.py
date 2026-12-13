import csv, re, sqlite3, math
from copy import deepcopy
from collections import defaultdict
from clearance import clearance
from decision import placement_rules, routing_bounds, rank_arms, combine_arm, confidence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'dataset'

def rows(file):
    with (DATA / file).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

requests = rows('marketing_requests.csv')
samples = rows('sample_marketing_requests.csv')
briefs = {}
for file in (DATA/'campaign_briefs').glob('*.md'):
    body = file.read_text(encoding='utf8')
    briefs[re.search(r'campaign_\d+',body)[0]] = body

def index(table, *keys):
    result = defaultdict(list)
    with sqlite3.connect((DATA/(table+'.sqlite')).as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute('SELECT * FROM '+table):
            result[tuple(row[k] for k in keys)].append(dict(row))
    db.close()
    return result

scopes = index('case_scopes','case_id')
ads = index('ads','ad_id')
delivery = index('delivery_report','scope_id')
limits = index('ad_limits','scope_id','ad_id')
outcomes, secondary, tests, segments = [index(t,'delivery_id') for t in
    ('outcome_reports','secondary_reports','ab_tests','video_segment_metrics')]

def visible(table,key,q):
    return sorted([r for r in table.get(key,[]) if r['reported_on'] <= q['as_of']
                   and r.get('effective_on','') <= q['as_of']],key=lambda r:r['reported_on'])

def check_data_maturity(row,q,key):
    if not row: return 'unavailable'
    if (row['settles_on'] or '') > q['as_of']:
        return 'pending' if row[key] is None else 'partial_window'
    if row[key] is None or not row.get('denominator',1): return 'unavailable'
    return 'confirmed'

def query_performance(q):
    result=[]
    for s in scopes[q['case_id'],]:
        for d in delivery.get((s['scope_id'],),[]):
            if d['delivery_date']>q['as_of']: continue
            a=ads[d['ad_id'],][0]
            k=(d['delivery_id'],)
            o=[r for r in visible(outcomes,k,q) if r['event']==q['success_event'] and r['stage']=='outcome']
            if 'signed seven-day reconciliation' in q['question'].lower():
                o=[r for r in o if 'signed seven-day reconciliation' in (r['measurement_definition'] or '').lower()]
            g=[r for r in visible(secondary,k,q) if r['metric']==q['secondary_metric']]
            l=visible(limits,(s['scope_id'],a['ad_id']),q)
            if l:
                latest=max((r['effective_on'],r['reported_on']) for r in l)
                l=[r for r in l if (r['effective_on'],r['reported_on'])==latest]
            audit=[v for v in visible(secondary,k,q) if v['metric']=='live_mode_misrouting_rate']
            reference=[z for z in visible(outcomes,k,q) if z['stage']=='funnel'] if d['delivery_id'] in q['question'].split() else []
            result.append(dict(reference=reference,audit=audit[-1] if audit else {},s=s,d=d,a=a,o=o[-1] if o else {},g=g[-1] if g else {},
                               limits=l,tests=visible(tests,k,q),segments=visible(segments,k,q)))
    result=deepcopy(result)
    clearance(result)
    placement_rules(q,result)
    return result

def placement(x):
    return dict(ad_variant_id=x['a']['ad_id'],scope=dict(scope_id=x['s']['scope_id']))

def compare_ads(q,x):
    s,d,a,o,g=(x[k] for k in 'sdaog')
    p=check_data_maturity(o,q,'count')
    h=check_data_maturity(g,q,'numerator')
    n=o.get('count') if p=='confirmed' else None
    rate=100*g['numerator']/g['denominator'] if h=='confirmed' else None
    op=q['secondary_operator']
    limit=float(q['secondary_limit_pct'])
    passed=None if rate is None else rate<=limit if op=='<=' else rate>=limit
    bounds=routing_bounds(q,x)
    if bounds:
        x['bounds']=bounds
        passed=bounds['worst_pct']<=limit
        h='partial_window'
    minimum=re.search(r'at least (\d+) confirmed outcomes',q['question'],re.I)
    spend=d['spend_usd']
    cost=spend/n if n and spend else None
    cap=min([float(q['budget_usd'])]+[r['max_spend_usd'] for r in [s]+x['limits'] if r['max_spend_usd'] is not None])
    capacity=min([r['remaining_capacity'] for r in x['limits'] if r['remaining_capacity'] is not None],default=None)
    if capacity is not None and cost: cap=min(cap,math.floor(100*capacity*cost)/100)
    objective=q['objective']
    value=cost
    score=1/cost if cost else 0
    status=p if p!='confirmed' or cost else 'unavailable'
    if objective!='cost_per_outcome':
        forecast=math.floor(cap*n/spend+1e-9) if cost else None
        value=forecast
        if objective=='net_value':
            terms=' '.join(r['reason'] for r in x['limits'])
            match=re.search(r'\$([\d.]+) per qualifying \w+ for '+a['ad_id']+r'\b',q['question']) or re.search(r'contribution (?:is )?\$([\d.]+)',terms,re.I)
            unit=q['outcome_value_usd'] or (match[1] if match else None)
            value=round(forecast*(float(unit)-float(q['incentive_cost_usd'] or 0))-cap,2) if unit and cost else None
        score=value or 0
        status='projected' if value is not None else p if p!='confirmed' else 'unavailable'
        if objective=='net_value' and q['outcome_value_usd'] and cost:
            value=round(n*float(q['outcome_value_usd'])-spend,2)
            score=value/spend
            status='confirmed'
    audit=x['audit']
    needs_audit=q['secondary_metric']=='first_attempt_assigned_test_link_share'
    reason=next((msg for condition,msg in [
        (not x.get('cleared',True),'Creative fails placement clearance'),
        (needs_audit and (check_data_maturity(audit,q,'numerator')!='confirmed' or audit['numerator']!=0),'Live-mode audit missing or failed'),
        (not s['eligible'] or a['ad_source']!='campaign' or a['campaign_id']!=q['campaign_id'],'Outside eligible campaign'),
        (minimum and n is not None and n<int(minimum[1]),'Insufficient confirmed outcomes'),
        (not cap,'No approved capacity'),(not cost,'Outcome '+p if n!=0 else 'Zero qualifying outcomes'),
        (passed is None,'Secondary metric '+h),(passed is False,'Outside secondary limit'),
        (score<=0,'No supported positive return')] if condition),'Eligible')
    x.update(cost=cost,score=score,cap=cap,reason=reason,amount=0,
        metric=dict(**placement(x),delivery_id=d['delivery_id'],
        spend_usd=spend,qualifying_outcomes=n,primary=dict(name=objective,value=value,unit='count' if objective=='max_confirmed_outcomes' else 'USD',status=status),
        secondary=dict(name=q['secondary_metric'],value=rate,unit='percent',status=h,operator=op,limit=limit,meets_limit=passed)))

def optimize_budget(q,items,fraction=1):
    if not 0<=fraction<=1: raise ValueError('Invalid fraction')
    rank_arms(items)
    for x in items:
        x['confidence']=confidence(q,x)
        if x.get('bounds'): x['metric']['secondary']['bounds']=x['bounds']
    budget=float(q['budget_usd'])
    left=round(budget*fraction,2)
    used=defaultdict(float)
    booked=set()
    block=bool(re.search('no partial|full-budget alternatives|one complete block|one more .* block',q['question'],re.I))
    for x in sorted(items,key=lambda x:-x['score']):
        s=x['s']
        key=(s['scope_id'],x['a']['ad_id'])
        if x['reason']!='Eligible' or key in booked: continue
        room=(s['max_spend_usd'] if s['max_spend_usd'] is not None else budget)-used[key[0]]
        amount=round(min(left,room,x['cap']),2)
        if amount<=0 or block and amount<x['cap']: continue
        x['amount']=amount
        booked.add(key)
        used[key[0]]+=amount
        left=round(left-amount,2)
        if block: break
    return round(budget-sum(used.values()),2)

def analyze_ab_test(items):
    groups=defaultdict(list)
    for x in items:
        for t in x['tests']: groups[t['comparison_id']].append((t,x))
    result=[]
    for cid,pairs in groups.items():
        findings=[]
        for t,x in pairs:
            m=x['metric']
            findings.append(f"{t['arm_id']} {x['d']['delivery_id']} spent {x['d']['spend_usd']} for {x['o'].get('count')} outcomes. {m['primary']['name']} {m['primary']['value']} ({m['primary']['status']}), secondary {m['secondary']['value']}% ({m['secondary']['status']}, passes {m['secondary']['meets_limit']}, {x['reason']}).")
        for arm in dict.fromkeys(t['arm_id'] for t,x in pairs):
            batch=[x for t,x in pairs if t['arm_id']==arm]
            pool=combine_arm(batch)
            if isinstance(pool,dict):
                findings.append(f"{arm} combined: USD {pool['spend']} / {pool['outcomes']} qualifying, cost {pool['cost']}, secondary {pool['numerator']}/{pool['denominator']} ({pool['rate']:.2f}%), passes {pool['passes']}.")
            elif pool: findings.append(arm+' '+pool)
        findings.append('Assignment: '+pairs[-1][0]['assignment_method'])
        if len(pairs)==2:
            first,last=[x for _,x in pairs]
            metrics=[x['metric'] for x in (first,last)]
            if all(m['primary']['value'] is not None and m['secondary']['value'] is not None for m in metrics):
                delta=metrics[1]['primary']['value']-metrics[0]['primary']['value']
                secondary_delta=metrics[1]['secondary']['value']-metrics[0]['secondary']['value']
                findings.append(f"Second minus first arm: {delta:+.3f} {metrics[0]['primary']['unit']} primary and {secondary_delta:+.2f} percentage points secondary.")
            else: findings.append('Do not call a winner until both outcome and guardrail reports are complete.')
            if first['s']['language']!=last['s']['language']:
                findings.append('Different audience languages confound any translation effect.')
            if first['a']['media_path']!=last['a']['media_path'] and first['a']['ad_copy']!=last['a']['ad_copy']:
                findings.append('Media and wording both changed. This comparison cannot isolate either one.')
        findings.append('Rollout: '+(', '.join(dict.fromkeys(x['a']['ad_id'] for _,x in pairs if x['amount'])) or 'neither observed arm')+'.')
        findings.append('Interpret the result for the served packages. Attribute lift to a single edit only with randomized, otherwise identical exposure.')
        result.append(dict(status='analyzed',comparison_id=cid,arms=list(dict.fromkeys(t['arm_id'] for t,x in pairs)),
            varied=list(dict.fromkeys(t['changed_element'] for t,x in pairs)),held_fixed=[pairs[0][0]['held_fixed']],finding=' '.join(findings)))
    return result

def inspect_creative(x):
    a=x['a']
    ref=a['ad_copy'] or a['cta'] or a['ad_id']
    change='Test leading with the action “'+(a['cta'] or 'Learn more')+'” before the existing copy.'
    element='opening copy'
    if x['segments']:
        v=max(x['segments'],key=lambda v:(v['cta_clicks'] or 0)/max(1,v['playbacks_at_start'] or 0))
        ref=f"{v['segment_start_ms']/1000:g}–{v['segment_end_ms']/1000:g}s · {v['segment_report_id']}"
        change='Test this segment first. Its CTA clicks per starting playback motivate the test, but do not establish conversion lift.'
        element='video opening'
    extra={}
    if a['media_path']:
        from media_analysis import measure
        path=(DATA/a['media_path'].splitlines()[0]).resolve()
        ms=v['segment_start_ms'] if x['segments'] else 0
        if path.is_relative_to((DATA/'media').resolve()) and path.is_file():
            info=measure(path,ms)
            if info:
                extra['visual_measurement']=info
                ref+=f" · {a['media_path']} at {ms}ms, mean grayscale top/middle/bottom {info['gray_levels']} of 255"
                if not x['segments']:
                    element='opening frame' if path.suffix=='.mp4' else 'image caption contrast'
                    shade='dark' if info['gray_levels'][2]>127 else 'light'
                    change=f"Test a {shade} high-contrast caption in the lower third using the original wording. Check legibility against the local background before launch."
    if x.get('visual_reference'):
        ref=x['visual_reference']
        element='caption typography'
        change='Keep the approved cue, offer, wording, CTA and media window. Test a larger caption at the same position after clearance.'
    return dict(ad_variant_id=a['ad_id'],element=element,reference=ref,proposed_change=change,**extra)

def propose_experiment(q,creative,left):
    test=dict(status='proposed',comparison_id=None,arms=['Current '+creative['ad_variant_id'],creative['proposed_change']],
        varied=[creative['element']],held_fixed=['audience','market','placement','offer','equal randomized spend','reporting window'],
        decision_rule=f"Switch only after both arms settle if the edit {'lowers' if q['objective']=='cost_per_outcome' else 'raises'} {q['objective']} and {q['secondary_metric']} {q['secondary_operator']} {q['secondary_limit_pct']}%.")
    test.update(hypothesis=f"Changing {creative['element']} may improve {q['success_event']} without breaching {q['secondary_metric']}.",
                stopping_rule="Randomize eligible subjects 1:1. Fix sample size before delivery. Stop enrollment at that size and wait for both reporting windows. Retain control if inconclusive.")
    price=re.search(r'\$([\d.]+) (?:of media )?per arm',q['question'])
    if price:
        fee=re.search(r'one-time \$([\d.]+)',q['question'])
        total=2*float(price[1])+(float(fee[1]) if fee else 0)
        test.update(estimated_cost_usd=total,available_for_test_usd=left,fits_budget=total<=left)
    return test
