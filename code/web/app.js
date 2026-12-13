const $=s=>document.querySelector(s), page=$('article'), brand=$('#brand'), pick=$('#case')
const money=n=>n.toLocaleString('en-US',{style:'currency',currency:'USD',maximumFractionDigits:2,minimumFractionDigits:0})
const esc=v=>String(v??'—').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const fmt=n=>typeof n==='number'?+n.toFixed(2):'—', human=s=>esc(s).replaceAll('_',' ')
const names=['Overview','Campaign Explorer','AI Strategist','Budget Optimizer','Creative Studio','Evaluation Lab']
const paths=['M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0M15 15l6 6','M12 2l3 7 7 3-7 3-3 7-3-7-7-3 7-3z','M4 20V10M12 20V3M20 20V7','M3 4h18v16H3z M3 17l6-6 5 5 3-3 4 4 M15 8h2','M12 2l8 3v7q0 6-8 10-8-4-8-10V5z M8 12l3 3 5-6']
let data,r,tab=0,pct=100,serial=0,history=[]
const cards=items=>'<div class="kpi">'+items.map(([t,v])=>'<div class="card"><small>'+t+'</small><b>'+v+'</b></div>').join('')+'</div>'
const rows=(head,body)=>'<table><tr>'+head.split('|').map(h=>'<th>'+h+'</th>').join('')+'</tr>'+body.map(row=>'<tr>'+row.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')+'</table>'
const box=(title,body)=>'<section><h2>'+title+'</h2>'+body+'</section>'
const line=(a,b)=>'<div class="line"><span>'+a+'</span><b>'+b+'</b></div>'
const action=(i,label)=>'<button onclick="go('+i+')">'+label+' →</button>'
const sum=(a,k)=>a.reduce((n,x)=>n+x[k],0)
const tag=x=>'<em class="'+(x.amount?'':'hold')+'">'+(x.amount?money(x.amount):x.reason==='Eligible'?'Reserve':esc(x.reason))+'</em>'
const selected=()=>data.cases.filter(x=>!brand.value||x.campaign===brand.value)
function options(){
 pick.innerHTML=selected().map(x=>'<option value="'+x.id+'">'+x.id+' · '+esc(x.brand)+'</option>').join('')
}
async function refresh(){
 const id=++serial
 const res=await fetch('/api/plan/'+pick.value+'?percent='+pct)
 if(id!==serial)return
 if(!res.ok){page.textContent='Could not load this case.';return}
 r=await res.json()
 if(id===serial)render()
}
function reset(){pct=100;history=[];refresh()}
brand.onchange=()=>{options();reset()}
pick.onchange=()=>{if(tab===0)tab=1;reset()}
function openCampaign(id){brand.value=id;options();tab=1;reset();scrollTo(0,0)}
function go(i){tab=i;render();scrollTo(0,0)}
function overview(){
 const a=selected(),total=sum(a,'budget'),reserve=sum(a,'reserve')
 const groups=[...new Set(a.map(x=>x.campaign))].map(id=>{
 let list=a.filter(x=>x.campaign===id),b=sum(list,'budget')
 return {id,name:list[0].brand,n:list.length,b,f:b-sum(list,'reserve')}
 }).sort((a,b)=>b.b-a.b)
 const bars=groups.slice(0,6).map((x,i)=>{
 let w=262*x.b/groups[0].b
 return '<g transform="translate(0 '+(i*43+6)+')"><text y="16" fill="#425d65">'+esc(x.name.slice(0,16))+'</text><rect x="145" width="'+w+'" height="21" fill="#dfebef" rx="4"/><rect x="145" width="'+w*x.f/x.b+'" height="21" fill="#119979" rx="4"/><text text-anchor="end" x="498" y="16">'+money(x.f)+'</text></g>'
 }).join('')
 return '<p>Baseline decisions across independent scenarios. Totals are illustrative, not a shared budget.</p>'+cards([['Campaigns',groups.length],['Scenario budgets',money(total)],['Recommended',money(total-reserve)],['Unallocated',money(reserve)]])+
 '<div class="split">'+box('Largest campaign totals','<small>◼ Available &nbsp; <span style="color:#087158">◼ Recommended</span></small><svg class="chart" viewBox="0 0 505 265" font-size="14">'+bars+'</svg>')+
 box('Agent recommendations','<small>'+pick.value+' · '+esc(r.q.campaign_id)+' · '+pct+'% ceiling</small>'+r.items.slice(0,4).map(x=>line(esc(x.s.region)+' · '+x.a.ad_id,tag(x))).join('')+action(3,'Explore allocation'))+'</div>'+
 box('Campaigns · '+a.length+' decisions',rows('Client|Cases|Available|Recommended|Reserve|Allocation',groups.map(x=>['<button onclick="openCampaign(\''+x.id+'\')">'+esc(x.name)+' ↗</button>',x.n,money(x.b),money(x.f),money(x.b-x.f),'<progress max="'+x.b+'" value="'+x.f+'"></progress>'])))
}
function explorer(){
 return box('Client request',esc(r.q.question)+'<details><summary>Read campaign brief</summary><pre>'+esc(r.brief)+'</pre></details>')+
 box('Delivery evidence',rows('Ad|Market|Channel|Clicks|Spend|Outcomes|Cost / outcome|Secondary %|Decision',r.items.map(x=>[x.a.ad_id,esc(x.s.region),human(x.s.channel),x.d.clicks,money(x.d.spend_usd),x.metric.qualifying_outcomes??x.metric.primary.status,x.cost?money(x.cost):'—',fmt(x.metric.secondary.value),tag(x)]))+action(3,'Simulate budget'))+
 box('Source records',r.plan.evidence_refs_json.map(e=>line(esc(e.source_id),esc(e.detail))).join(''))
}
function optimizer(){
 let b=+r.q.budget_usd
 return box('Rollout ceiling · <span id="pct">'+pct+'%</span>','<input aria-label="Rollout ceiling" type="range" min="0" max="100" value="'+pct+'" oninput="$(\'#pct\').textContent=this.value+\'%\'" onchange="pct=+this.value;history=[];refresh()"><small>Release to recompute. Unused funds stay in reserve. The baseline CSV stays unchanged.</small>')+
 cards([['Available',money(b)],['Funded',money(b-r.left)],['Reserve',money(r.left)],['Projected outcomes',fmt(r.items.reduce((n,x)=>n+(x.amount?x.amount/x.cost:0),0))]])+
 box('Placement plan',rows('Ad|Market|Historical unit cost|Cap|Decision',r.items.map(x=>[x.a.ad_id,esc(x.s.region),x.cost?money(x.cost):'—',money(x.cap),tag(x)]))+'<p>Projection assumes historical efficiency stays constant. Fractional outcomes represent expectations.</p>'+esc(r.plan.rationale)+'<div class="actions">'+action(2,'Ask strategist')+'<button onclick="download()">Download plan ↓</button></div>')
}
function download(){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(r.plan,null,2)],{type:'application/json'}));a.download=pick.value+'-plan.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
function studio(){
 let ads=[...new Map(r.items.map(x=>[x.a.ad_id,x.a])).values()]
 return '<div class="grid">'+ads.map(a=>{
 let url=esc((a.media_path||'').split('\n')[0])
 return box(a.ad_id+' · '+esc(a.brand),(a.media_path?url.endsWith('.mp4')?'<video controls preload="metadata" src="/'+url+'"></video>':'<img alt="Campaign creative" src="/'+url+'">':'<em>Text only</em>')+'<p>'+esc(a.ad_copy)+'</p><b>'+esc(a.cta)+'</b>')
 }).join('')+'</div>'+r.plan.creative_recommendations_json.map(c=>box('Hypothesis · '+c.ad_variant_id,esc(c.proposed_change)+'<p>'+esc(c.reference)+'</p>')).join('')+
 r.plan.comparisons_json.map(c=>box(c.comparison_id||'Proposed experiment',esc(c.arms.join(' vs '))+'<p>'+esc(c.finding||c.decision_rule)+'</p>Hold fixed · '+esc(c.held_fixed.join(', '))+(c.estimated_cost_usd?line('Test cost',money(c.estimated_cost_usd)+(c.fits_budget?' · fits':' · exceeds reserve')):''))).join('')
}
function lab(){
 let a=selected(),m=Object.values(data.matches)
 return '<p>Baseline checks measure consistency and feasibility. They do not score qualitative reasoning or establish optimality.</p>'+cards([['Scored cases',a.length],['Structural passes',a.filter(x=>Object.values(x.checks).every(Boolean)).length],['Sample matches',m.filter(Boolean).length+' / '+m.length],['Local model calls',0]])+
 '<div class="split">'+box('Selected case · '+pct+'% ceiling',Object.entries(r.checks).map(([k,v])=>line(k,v?'✓ Pass':'Review')).join(''))+box('Execution timeline',r.trace.map((s,i)=>line('0'+(i+1),esc(s))).join(''))+'</div>'+box('Evidence sensitivity',r.items.map(x=>line(x.d.delivery_id+' ? '+esc(x.s.region),esc(x.confidence?.level)+' ? '+(x.confidence?.secondary_wilson_95_pct?.map(fmt).join('?')||'unavailable'))).join('')+'<small>95% Wilson intervals for observed secondary percentages. These intervals describe sampling uncertainty only.</small>')+box('What if the baseline changes?',r.counterfactuals?line('10% more budget ? reserve',money(r.counterfactuals.expanded.reserve))+line('One point tighter ? reserve',money(r.counterfactuals.tighter.reserve))+'<details><summary>Conditional placements and pending reports</summary><pre>'+esc(JSON.stringify(r.counterfactuals,null,2))+'</pre></details>':'Reload the server to see scenarios.')+box('Decision trace','<details><summary>View retrieved evidence and plan</summary><pre>'+esc(JSON.stringify(r.items,null,2))+esc(JSON.stringify(r.plan,null,2))+'</pre></details>'+action(2,'Review with strategist'))
}
function strategist(){
 return box('Ask about '+pick.value,'<p>Local answers use the current decision trace. Ask about an ad ID, budget, evidence, test or limits.</p><div class="actions">'+['Why this budget?','Which reports are pending?','What should we test?'].map(t=>'<button onclick="ask(this.textContent)">'+t+'</button>').join('')+'</div>'+history.map(([q,a])=>'<b>'+esc(q)+'</b><div class="answer">'+esc(a)+'</div>').join('')+
 '<form onsubmit="event.preventDefault();ask(this.elements[0].value)"><input required aria-label="Question" placeholder="Why hold this ad?"><button class="primary">Ask →</button></form>'+(data.model?'<p>Optional Gemini review sends this case and up to two media files to Google. API charges may apply.</p><button onclick="ask($(\'form input\').value||\'Audit this plan\',true)">Send for Gemini review</button>':'<p>Gemini review is disabled. Local mode uses rule-based answers.</p>'))
}
async function ask(q,model=false){
 let a=r.plan.rationale,ad=q.match(/ad_\d+/i)?.[0],token=serial
 if(model){
 let res=await fetch('/api/review/'+pick.value,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,percent:pct})})
 let result=await res.json();a=result.answer||result.detail
 }else if(ad)a=r.items.filter(x=>x.a.ad_id===ad).map(x=>x.s.region+' · '+x.d.delivery_id+' · '+x.reason+' · '+money(x.amount)+' funded. '+x.a.ad_copy).join('\n')||'No matching ad in this case.'
 else if(/test|creative/i.test(q))a=r.plan.comparisons_json.map(c=>c.arms.join(' vs ')+' · '+(c.decision_rule||c.finding)).join('\n')
 else if(/pending|incomplete/i.test(q))a=r.items.filter(x=>[x.metric.primary,x.metric.secondary].some(m=>['pending','partial_window','unavailable'].includes(m.status))).map(x=>x.d.delivery_id+' · '+x.reason).join('\n')||'No incomplete metrics flagged.'
 else if(/limit|guardrail/i.test(q))a=r.q.secondary_metric+' '+r.q.secondary_operator+' '+r.q.secondary_limit_pct+'%\n'+a
 else if(/evidence|source/i.test(q))a=r.plan.evidence_refs_json.map(e=>e.source_id+' · '+e.detail).join('\n')
 if(token===serial){history.push([q,a]);render()}
}
function render(){
 $('nav').innerHTML=names.map((n,i)=>'<button class="'+(i===tab?'on':'')+'" onclick="go('+i+')"><svg width="19" height="19" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.7"><path d="'+paths[i]+'"/></svg>'+n+'</button>').join('')
 page.innerHTML='<h1>'+names[tab]+'</h1>'+(tab?'<p>'+r.q.as_of+' · '+human(r.q.objective)+' · '+human(r.q.secondary_metric)+' '+esc(r.q.secondary_operator)+' '+r.q.secondary_limit_pct+'% · '+pct+'% ceiling</p>':'')+[overview,explorer,strategist,optimizer,studio,lab][tab]()
}
fetch('/api/overview').then(res=>res.json()).then(d=>{
 data=d;brand.innerHTML='<option value="">All campaigns</option>'+[...new Map(d.cases.map(x=>[x.campaign,x.brand]))].sort((a,b)=>a[1].localeCompare(b[1])).map(([id,b])=>'<option value="'+id+'">'+esc(b)+'</option>').join('')
 options();return refresh()
}).catch(e=>page.textContent='Dashboard error: '+e.message)
