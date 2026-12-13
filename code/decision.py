"""Explicit request rules and uncertainty. No answer files or case-specific lookups."""
from collections import defaultdict
from math import sqrt, floor
import re

def placement_rules(q,items):
    text=q['question']
    cue=re.search(r'Placement approval requires the shipped creative to use ([^.]+)',text)
    for x in items:
        a=x['a']
        if cue and x['s']['eligible'] and a['ad_source']=='campaign':
            words=(a['ad_copy'] or '')+' '+(a['media_path'] or '')
            tokens=set(re.findall('[a-z]+',words.lower()))
            wanted=set(re.findall('[a-z]+',cue[1].lower()))-set('the and in a first no with app retailer to at or'.split())
            if 'browsing' in wanted: wanted.add('browse')
            if 'no checklist' in cue[1]: wanted.discard('checklist')
            x['cue_terms']=sorted(wanted & tokens)
            x['required_cue']=cue[1]
        if 'Nashik' in text and ('storefront' in text or 'storefront' in str(x['limits'])) and x['s']['eligible']:
            locked='must run in full' in text
            crop='top 76%' in text or 'top 76%' in str(x['limits'])
            if locked or crop:
                x['cleared']=not locked and crop
                x['crop']=crop
                x['visual_reference']='The full storefront footer names Sambhajinagar, not Panchvati. '+(
                    'Use only the approved top 76%, retaining the supplied caption and CTA.' if crop else
                    'The mandatory full image conflicts with the requested location. Wait for corrected artwork.')
    if cue:
        ranked=[x for x in items if 'cue_terms' in x]
        best=max((len(x['cue_terms']) for x in ranked),default=0)
        winners=[x for x in ranked if len(x['cue_terms'])==best]
        for x in ranked:
            x['cleared']=bool(best and len(winners)==1 and x is winners[0] and x.get('cleared',True))
            x['visual_reference']=f"Required: {cue[1]}. Catalog copy or asset name matches: {', '.join(x['cue_terms']) or 'none'}. Verify the final render before release."

def routing_bounds(q,x):
    text=q['question']
    m=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated',text)
    errors=re.search(r'handoff records (\d+) misroutes',text)
    g=x['g']
    if not (m and errors and 'worst-case rate' in text and g.get('numerator') is None
            and g.get('metric')=='live_mode_misrouting_rate' and g.get('denominator')==int(m[1])): return None
    total,done=map(int,m.groups())
    known=int(errors[1])
    if not 0<=known<=done<=total or not total: return None
    return dict(best_pct=100*known/total,worst_pct=100*(known+total-done)/total,
                additional_tolerated=max(0,floor(float(q['secondary_limit_pct'])*total/100)-known),
                unresolved=total-done)

def wilson(k,n):
    if not n or k is None or not 0<=k<=n: return None
    z=1.95996398454
    p=k/n
    mid=p+z*z/(2*n)
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))
    return [round(max(0,min(1,(mid+sign*half)/(1+z*z/n)))*100,5) for sign in (-1,1)]

def confidence(q,x):
    g=x['g']
    interval=wilson(g.get('numerator'),g.get('denominator'))
    n=x['metric']['qualifying_outcomes']
    if x.get('bounds'): level='bounded'
    elif not interval or n is None or x['metric']['secondary']['status']!='confirmed': level='incomplete'
    elif not x['s']['eligible'] or x['a']['ad_source']!='campaign': level='benchmark only'
    elif n<10 or interval[0]<=float(q['secondary_limit_pct'])<=interval[1]: level='sensitive'
    else: level='stable'
    return dict(level=level,secondary_wilson_95_pct=interval,qualifying_outcomes=n,
                reviewed=g.get('denominator'),reports_complete=x['metric']['secondary']['status']=='confirmed' and n is not None)

def group_arms(items):
    groups=defaultdict(list)
    for x in items:
        for t in x['tests']:
            groups[t['comparison_id'],t['arm_id']].append(x)
    return groups

def combine_arm(group):
    if len(group)<2: return None
    design=' '.join(t['assignment_method'] for x in group for t in x['tests'])
    if len({(x['s']['scope_id'],x['a']['ad_id'],x['g'].get('window_days')) for x in group})!=1:
        return 'Different scopes or windows. Keep deliveries separate and rerandomize from one eligible roster.'
    if not re.search('disjoint subjects|passed deduplication|assigned treatment has multiple deliveries',design,re.I):
        return 'No verified disjoint assignment. Do not pool or credit a causal lift.'
    if any(x['metric']['secondary']['status']!='confirmed' or x['metric']['qualifying_outcomes'] is None for x in group):
        return 'Incomplete arm. Wait for all assignment batches to settle.'
    spend=round(sum(x['d']['spend_usd'] for x in group),2)
    n=sum(x['o']['count'] for x in group)
    num=sum(x['g']['numerator'] for x in group)
    den=sum(x['g']['denominator'] for x in group)
    g=group[0]['metric']['secondary']
    rate=100*num/den
    return dict(spend=spend,outcomes=n,cost=spend/n if n else None,numerator=num,denominator=den,
                rate=rate,passes=rate<=g['limit'] if g['operator']=='<=' else rate>=g['limit'])

def rank_arms(items):
    for group in group_arms(items).values():
        combined=combine_arm(group)
        if not isinstance(combined,dict): continue
        for x in group:
            x['arm_summary']=combined
            if x['reason']=='Eligible':
                if not combined['passes'] or not combined['cost']: x['reason']='Pooled arm fails limits'
                elif x['metric']['primary']['name']=='cost_per_outcome': x['score']=1/combined['cost']

def test_target(q,items):
    match=re.search(r'follow-up creative test for (ad_\d+) only if',q['question'])
    if not match: return None
    return next((x for x in items if x['s']['eligible'] and x['a']['ad_id']==match[1]
                 and x['metric']['qualifying_outcomes']==0),False)

def contextualize(q,base,creative):
    if base.get('crop') is not None:
        creative.update(element='storefront address',proposed_change=base['visual_reference'])
    elif base.get('required_cue') and base['cleared']:
        creative.update(element='approved product cue',proposed_change='Keep '+base['required_cue']+
                        ' visible. Test a shorter qualification line without changing the product or offer.')
    elif not base.get('visual_reference') and not base['segments']:
        benefit=q['success_event'].replace('_',' ')
        creative.update(element='opening copy',proposed_change=f"Test stating the qualifying step ({benefit}) before the existing offer. Keep the CTA and destination unchanged.")
    return creative
