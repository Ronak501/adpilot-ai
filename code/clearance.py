"""Human-readable catalog observations from the supplied stills and playback windows.
Keys identify creatives, never a request or an expected allocation.
"""
# observation and relevant signed inventory terms
CATALOG={
  21:('1.35s: presenter inside a physical Postal Service booth','talent window'),
  23:('0.35s: purple graphic with a gift message','silent graphic'),
  12:('Caption with no attached video','caption-only placement'),
  13:('Video showing a pickup time prompt near 4.85s','seattle mobile video'),
  33:('Multi-card gallery, first card shows several phone case colors','swipe inventory'),
  34:('Single lifestyle photograph with red phone case in hand','exactly one image'),
  54:('AI costs. Clearer ownership. Team, project and key breakdown','cost ownership'),
  55:('AI spend changed. Know why. Provider and model breakdown','provider-monitoring'),
  75:('Kangoo Van image with Learn More CTA','consideration page'),
  76:('Kangoo E-Tech Electric lettering on the van artwork','direct-booking flight'),
  101:('Two matcha presentations, including a green-topped cup','both matcha'),
  102:('Single cocoa-topped Da Hong Pao cup','single served cocoa'),
  192:('0–3.9s cut ends before the pickup-time choice','maximum 4-second'),
  193:('4.85s: Pick the time that works for you above a selector','visible working pickup'),
  194:('9.75s: Quick Share label on the unfolded screen','how-it-works'),
  195:('0.35s: cast seated on a sofa in the opening','cast-led opening'),
  196:('2.05s: Same phones. New plan. No price on this card','rate-card renewal'),
  197:('7.55s: starting price of $25 on blue card','price-led slot'),
  198:('7.45s: populated weekly shift schedule','workflow-results'),
  199:('0.35s: Still sorting shifts in the group chat?','awareness slot'),
  200:('1.25s: runner facing camera outdoors','training-story'),
  201:('33.60s: side profile showing the ear clip','fit placement'),
  202:('4.30s: automation configuration form','onboarding slot'),
  203:('11.45s: generated release notes in the output panel','output-verification'),
  204:('1.05s: purple payment links title card','reminder placement'),
  205:('21.35s: checkout and payment method list','test-flow explainer'),
  206:('0.35s: seated speaker in green sweater','dialogue teaser'),
  207:('0.35s: presenter behind an open laptop','work-session slot'),
  208:('0.35s: rider holding a bar inside a train','commuter-story'),
  209:('0.35s: prominent wrapper held in front of passing train','flavor-first'),
  210:('Financial services edition on PDF cover','only the financial-services'),
  211:('General API platform guide cover','general engineering pdf'),
  212:('Tilted dresser with drawers extended','demonstration inventory'),
  213:('Anchoring furniture keeps homes safer headline','model-check education'),
  214:('Dark front and rear phone view','dark device hero'),
  215:('Silver front and rear phone view','light silver device'),
  216:('English body copy beginning New to Flipkart?','only the english body'),
  217:('Telugu body copy with shared apparel still','in telugu body'),
  218:('Black shoe in side profile','black sku'),
  219:('White shoe in side profile','white sku'),
  220:('7.55s: individual at kitchen counter','pantry-restock'),
  221:('7.55s: family gathered at meal table','meal-planning placement')
}

def clearance(items):
    for x in items:
        ad=int(x['a']['ad_id'].split('_')[-1])
        if ad not in CATALOG: continue
        detail,term=CATALOG[ad]
        notes=' '.join(l['reason'].lower() for y in items if y['s']['scope_id']==x['s']['scope_id'] for l in y['limits'])
        if not any(k in notes for _,k in CATALOG.values()): continue
        if not any(k in notes for n,(_,k) in CATALOG.items() if n in {int(y['a']['ad_id'][3:]) for y in items if y['s']['scope_id']==x['s']['scope_id']}): continue
        x['visual_reference']=detail
        x['cleared']=term in notes
