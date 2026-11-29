from collections import Counter
from dataclasses import replace
from math import isfinite

from .contracts import SponsorPlacement, Selection
from .scoring import utility, postprocess

BUSINESS_MIX=0.82
REPEAT_COST=0.03


def scored(brand_check,request):
    strength,new_evidence=utility(brand_check.business_row,request.campaign_brief,brand_check.evidence)
    if not isfinite(strength) or not 0<=strength<=1+1e-10:
        raise ValueError(f'业务得分超出范围 {brand_check.key}')
    combined=BUSINESS_MIX*strength+(1-BUSINESS_MIX)*brand_check.relevance
    return SponsorPlacement(brand_check.key,brand_check.title,brand_check.group,brand_check.revision,combined,
                  brand_check.relevance,strength,{**brand_check.evidence,**new_evidence})


def marginal(placement_bid,counts):
    repeats=counts[placement_bid.group]
    return placement_bid.score/(1+REPEAT_COST*repeats)


def select(request,eligible):
    remaining=[scored(brand_check,request) for brand_check in eligible.admitted]
    groups=Counter()
    ordered=[]
    while remaining:
        best=min(remaining,key=lambda placement_bid:(-marginal(placement_bid,groups),-placement_bid.utility,placement_bid.key))
        score=marginal(best,groups)
        ordered.append(replace(best,score=score,evidence={**best.evidence,'same_source_before':groups[best.group]}))
        groups[best.group]+=1
        remaining.remove(best)
    top=tuple(ordered[:request.top_k]); alternatives=tuple(ordered[request.top_k:])
    brand_check=postprocess(top,request.campaign_brief)
    return Selection(top,alternatives,brand_check)


def text_baseline(eligible,recall,top_k):
    allowed={placement_bid.key for placement_bid in eligible.admitted}
    return [key for key in recall.channels.get('text',()) if key in allowed][:top_k]


TRADEOFF_FIELDS = (('conservative_completion', 'lower_completion_limit'),
 ('charge_cents', 'buying_cost'))


def shortlist_tradeoffs(selection):
    cards=[]
    offering=selection.ordered
    for idea in offering:
        entry={'candidate':idea.key,'group':idea.group}
        for key, label in TRADEOFF_FIELDS:
            entry[label]=idea.evidence[key]
        entry['rank_score']=round(idea.score,6)
        entry['business_weight']=round(idea.utility,6)
        cards.append(entry)
    if not offering:
        return {'leading':None,'score_margin':None,'review_options':[]}
    lead,*remaining=offering
    margin=max(0,lead.score-remaining[0].score) if remaining else None
    return {'leading':lead.key,'score_margin':round(margin,6) if margin is not None else None,
            'review_options':cards,'fallback_sources':sorted({placement_bid.group for placement_bid in remaining if placement_bid.group!=lead.group})}
