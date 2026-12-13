"""Compute trial feasibility from the signed quotes visible at decision time."""
import re
from datetime import date, timedelta
from math import ceil
from calendar import month_name

def read_day(value,q):
    if '-' in value:
        return date.fromisoformat(value)
    month,day=value.split()
    return date(int(q['as_of'][:4]),list(month_name).index(month),int(day))

def price_slots(q,items,left):
    quotes={l['reason']:l['limit_id'] for x in items for l in x['limits']
            if 'after delivery' in l['reason'] and 'per arm' in l['reason']}
    deadline=re.search(r'\b((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}|\d{4}-\d\d-\d\d)',q['question'])
    if not deadline or not quotes: return {}
    end=read_day(deadline[1],q)
    slots=[]
    for text,lid in quotes.items():
        start=re.search(r'(?:slot is |begins |Start )([A-Z][a-z]+ \d{1,2}|\d{4}-\d\d-\d\d)',text)
        if not start: continue
        begin=read_day(start[1],q)
        delay=re.search(r'allow (\w+) (?:more )?days after delivery',text,re.I)
        if not delay: continue
        lag={'one':1,'two':2,'three':3,'four':4}.get(delay[1])
        if lag is None: continue
        def add(label,cost,n,stock,daily):
            if not daily: return
            days=ceil(n/daily)
            result=begin+timedelta(days=days+lag)
            slots.append(dict(slot=label,source_id=lid,estimated_cost_usd=cost,
                available_for_test_usd=left,fits_budget=cost<=left,required_per_arm=n,
                available_per_arm=stock,fits_inventory=n<=stock,delivery_days=days,
                reporting_days=lag,result_date=result.isoformat(),fits_deadline=result<=end,
                deadline=end.isoformat(),feasible=cost<=left and n<=stock and result<=end))
        if 'Both slots' in text:
            for name,cost,n,rest in re.findall(r'(\w+) costs \$(\d+) total, needs (\d+)([^.]+)',text):
                stock=re.search(r'(\d+) (?:available|approved unique)',rest)
                daily=re.search(r'(\d+) per arm per day',rest)
                if stock and daily: add(name,int(cost),int(n),int(stock[1]),int(daily[1]))
        else:
            values=re.search(r'\$(\d+).*?(?:book|takes) (\d+).*?with (\d+) available.*?(?:and |assign )(\d+) (?:assigned )?per arm',text)
            fee=re.search(r'setup is \$(\d+)',text)
            if values:
                price,n,stock,daily=map(int,values.groups())
                add('signed',2*price+(int(fee[1]) if fee else 0),n,stock,daily)
    if not slots: return {}
    best=max(slots,key=lambda s:(s['feasible'],s['required_per_arm'] if s['feasible'] else -s['estimated_cost_usd']))
    return dict(**best,options=slots,selection=best['slot'] if best['feasible'] else 'defer')
