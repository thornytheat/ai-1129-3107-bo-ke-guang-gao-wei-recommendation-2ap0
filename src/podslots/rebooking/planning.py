"""撤档改签的纯计算。

不读写外部状态：给定投放单、快照、资格裁决与排序结果，产出改签决策依据。
所有金额单位为分，触达为按业务证据折算的整数人次。
"""

from math import ceil
from ._util import digest
from ..audience_overlap.matching import wilson

# 临播梯度取消费：撤档时距首播 <= 6 小时按全额，<= 24 小时按半额，其余不收费。
URGENT_NOTICE_HOURS = 6
NEAR_AIR_NOTICE_HOURS = 24
URGENT_FEE_PERCENT = 100
NEAR_AIR_FEE_PERCENT = 50


def notice_hours(facts, withdrawal, as_of):
    """撤档时距首播的提前量（小时）。"""
    lead=float(facts['hours'])
    if withdrawal.at is not None:
        lead+=max(0.0,(as_of-withdrawal.at).total_seconds()/3600)
    return max(0.0,lead)


def is_deliverable(facts, request):
    """档期是否仍能在投放窗内交付（不看预算与竞品，只看排期可投）。"""
    return facts['hours']<=request['hours'] and facts['frequency']<request['max_repeats']


def fee_percent(hours):
    if hours<=URGENT_NOTICE_HOURS:
        return URGENT_FEE_PERCENT
    if hours<=NEAR_AIR_NOTICE_HOURS:
        return NEAR_AIR_FEE_PERCENT
    return 0


def cancellation_fee(charge, hours):
    """按撤档提前量取整到分，向上取整，取消费不超过该档位刊例费。"""
    percent=fee_percent(hours)
    if charge<=0 or percent<=0:
        return 0
    return min(charge,ceil(charge*percent/100))


def planned_charge(facts):
    return (facts['cpm']*facts['listeners']+999)//1000


def expected_reach(facts, request):
    """预估触达：听众规模 × 目标听众覆盖 × 保守完听率。"""
    audience=set(request['audience'])
    topics=set(facts['topics'])
    coverage=len(audience&topics)/max(1,len(audience))
    completion=wilson(facts['completion'],facts['samples'])
    return int(round(facts['listeners']*coverage*completion))


def best_subset(items, budget, target):
    """在预算内挑选组别不重复的补位档，尽量追回目标触达。

    以“追回触达（封顶到目标）最大、花费最小、标识字典序最小”为序。候选不超过
    16 个时穷举，否则按触达单价贪心，保证确定性。
    """
    if budget<=0 or not items or target<=0:
        return (), 0, 0
    if len(items)<=16:
        best=None
        total=len(items)
        for mask in range(1<<total):
            cost=reach=0; groups=set(); chosen=[]; valid=True
            for position,item in enumerate(items):
                if not mask>>position & 1:
                    continue
                if item['group'] in groups:
                    valid=False
                    break
                groups.add(item['group'])
                cost+=item['cost']; reach+=item['reach']; chosen.append(item['key'])
                if cost>budget:
                    valid=False
                    break
            if not valid:
                continue
            score=(min(reach,target),-cost)
            mark=(score,tuple(chosen))
            if best is None or score>best[0] or (score==best[0] and mark[1]<best[1]):
                best=(score,tuple(chosen),reach,cost)
        if best is None:
            return (),0,0
        return best[1],best[2],best[3]
    ordered=sorted(items,key=lambda item:(-(item['reach']/max(1,item['cost'])),item['cost'],item['key']))
    chosen=[]; groups=set(); reach=cost=0
    for item in ordered:
        if item['group'] in groups or cost+item['cost']>budget:
            continue
        groups.add(item['group']); chosen.append(item['key']); reach+=item['reach']; cost+=item['cost']
    return tuple(chosen),reach,cost


def fingerprint(request, view, eligibility, selection):
    """依据的上游证据指纹：档期快照、资格裁决（含竞品）、原始分配与投放单。"""
    decisions=[[item.key,item.revision,item.allowed,list(item.reasons)] for item in
               sorted((*eligibility.admitted,*eligibility.rejected),key=lambda row:row.key)]
    identity={'as_of':request.as_of.isoformat(),'criteria':request.campaign_brief,'top_k':request.top_k,
              'withdrawals':[[item.key,item.at.isoformat() if item.at else None] for item in request.withdrawals],
              'snapshot':view.stamp,'decisions':decisions,
              'allocation':selection.additional['allocation'],
              'limit':selection.additional['initial_allocation_limit_cents']}
    return digest(identity)
