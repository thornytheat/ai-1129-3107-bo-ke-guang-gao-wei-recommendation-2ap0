from collections import Counter
from dataclasses import asdict
import hashlib
import json

from .contracts import PlacementFunnel
from .metrics import aggregate, judgments, measure


def trace(request,snapshot,recall,eligible,ordered):
    counts=PlacementFunnel(len(snapshot.rows),len(recall.results),len(eligible.admitted),len(ordered.ordered),len(snapshot.isolated))
    counts.verify()
    if eligible.considered!=counts.recalled:
        raise ValueError('资格裁决未覆盖全部候选')
    if len(ordered.alternatives)+counts.shown!=counts.admitted:
        raise ValueError('展示结果和备选未覆盖全部放行记录')
    keys=[ad_slot.key for ad_slot in ordered.ordered]
    if len(set(keys))!=len(keys) or set(keys)-{ad_slot.key for ad_slot in eligible.admitted}:
        raise ValueError('结果存在重复或未放行记录')
    causes=Counter(ad_slot.reasons[0] for ad_slot in eligible.rejected)
    if len(causes)>0 and sum(causes.values())!=len(eligible.rejected):
        raise ValueError('首要拒因未覆盖全部驳回记录')
    identity={'request':[request.text,request.campaign_brief,request.as_of.isoformat(),request.top_k],
              'catalog':snapshot.stamp,'selection':keys,'causes':sorted(causes.items())}
    blob=json.dumps(identity,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    return {'pacing_approval_id':hashlib.sha256(blob).hexdigest()[:16],'status':counts.status,
            'counts':asdict(counts),'first_causes':dict(causes.most_common()),
            'not_recalled':counts.available-counts.recalled,'not_shown':counts.admitted-counts.shown,
            'selection_order':keys,'snapshot_stamp':snapshot.stamp}


def evaluate_results(run_by_case,case_rows,cutoff):
    scores=[]
    for entry in case_rows:
        key=entry['key']; result=run_by_case[key]
        target=judgments(entry['label'],entry['judgments'])
        picked=[placement_bid['id'] for placement_bid in result['results']]
        scores.append(measure(picked,result['baseline'],target,cutoff))
    return aggregate(scores)
