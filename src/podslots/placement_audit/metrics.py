from collections import Counter
from itertools import islice
from math import fsum,log2
from .contracts import Judgment


def judgments(name, levels):
    if not isinstance(levels,dict):
        raise ValueError('相关记录应为对象')
    for grade in levels.values():
        if type(grade) is not int or grade<0 or grade>3:
            raise ValueError('分档在 0 到 3 之间')
    return Judgment({**levels},name)


def score_profile(grade_feed):
    return fsum(((1<<value)-1)/log2(rank+1) for rank,value in enumerate(grade_feed,1))


def measure(ranked,lexical,label,k):
    if k<1:
        raise ValueError('截取位置必须为正')
    seen={name:tuple(islice(dict.fromkeys(slots),k)) for name,slots in [('experiment',ranked),('control',lexical)]}
    tags=label.graded
    histogram=Counter(tags.values())
    positive=sum(total for level,total in histogram.items() if level)
    if not positive:
        return dict(case=label.label,status='无正例',nDCG=None,baseline_nDCG=None,recall=None,precision=None,unjudged=len(seen['experiment']))
    goal=tuple(islice((level for level in sorted(histogram,reverse=True) for _ in range(histogram[level])),k))
    max_score=score_profile(goal)
    trial=seen['experiment']
    metrics={podcast_show:score_profile(tags.get(doc,0) for doc in batch)/max_score for podcast_show,batch in seen.items()}
    matched=len(set(trial)&label.positives)
    return {'case':label.label,'status':'已评估','nDCG':metrics['experiment'],'baseline_nDCG':metrics['control'],
            'recall':matched/positive,'precision':matched/max(1,len(trial)), 'unjudged':len(set(trial)-tags.keys())}


def aggregate(reports):
    totals=Counter()
    used=0
    for result in reports:
        if result['nDCG'] is None:
            continue
        used+=1
        for key in ('nDCG','baseline_nDCG','recall','precision'):
            totals[key]+=result[key]
    avg={name:(totals[name]/used if used else None) for name in ('nDCG','baseline_nDCG','recall','precision')}
    return dict(cases=len(reports),judged=used,empty_truth=len(reports)-used,averages=avg,per_case=reports)
