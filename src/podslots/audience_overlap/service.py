from itertools import groupby
from math import fsum,isfinite,sqrt
from .contracts import AudienceCandidate, RecallResult
from .matching import lexical, signal

WEIGHTS={'text': 4, 'domain': 6}
CONSTANT=10


def ranked_channel(scores):
    table=sorted(((amount,key) for key,amount in scores.items() if amount>0 and isfinite(amount)),key=lambda placement_bid:(-placement_bid[0],placement_bid[1]))
    placing={}
    for place,tier in groupby(enumerate(table,1),key=lambda ad_slot:ad_slot[1][0]):
        first,*peers=tier
        placing[first[1][1]]=first[0]
        placing.update(dict((peer[1][1],first[0]) for peer in peers))
    return placing


def fuse(metrics, weights=None, constant=CONSTANT):
    strengths=WEIGHTS if weights is None else weights
    weights_total=fsum(strengths.values())
    if constant<0 or weights_total<=0 or not isfinite(weights_total) or any(weight<0 for weight in strengths.values()):
        raise ValueError('排名权重无效')
    indices={label:ranked_channel(stream) for label,stream in metrics.items() if strengths.get(label,0)>0}
    keys=set().union(*indices.values())
    values={}; parts={}
    for key in sorted(keys):
        ranks={label:channel[key] for label,channel in indices.items() if key in channel}
        parts[key]=ranks
        values[key]=fsum(strengths[lane]/sqrt(rank) for lane,rank in ranks.items())/weights_total
    return values,parts,indices


def retrieve(search,state):
    signal_map={}; annotations={}
    history=tuple(placement_bid.business_row() for placement_bid in state.rows)
    for ad_slot in history:
        ref=ad_slot['id']
        signal_map[ref],annotations[ref]=signal(ad_slot,search.campaign_brief,history)
    lanes=dict(text=lexical(search,state.rows),domain=signal_map)
    aggregate,positions,ordered=fuse(lanes)
    ready=[AudienceCandidate(ref,rating,positions[ref],{name:lanes[name][ref] for name in positions[ref]},annotations[ref]) for ref,rating in aggregate.items()]
    ready.sort(key=lambda listening_slot:(-listening_slot.relevance,listening_slot.key))
    queue={name:tuple(board.keys()) for name,board in ordered.items()}
    return RecallResult(tuple(ready),queue,len(history))
