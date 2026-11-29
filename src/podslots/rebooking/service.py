"""撤档改签清单的公开服务。

清单生成分三步：
1. 逐条处理撤档：定位占位档位、判断是否临播撤掉尚能投放、计算取消费与释放费用；
2. 在撤档释放的费用与节奏余款内挑选补位档，尽量追回原定触达；
3. 冻结上游证据指纹，交由确认台账判断是否需要失效重算或按快照回放。
"""

from dataclasses import replace

from .contracts import RebookingPlan, ReplacementLine, WithdrawalLine
from .planning import (best_subset, cancellation_fee, expected_reach, fingerprint, is_deliverable,
                       notice_hours, planned_charge)
from ._util import digest

STATUS={'current':'无需重算','recomputed':'上游更新，清单已失效重算','replay':'已确认清单回放'}


def _lookup(view):
    return {row.key:row for row in view.rows}


def _withdrawn_keys(request):
    return {item.key for item in request.withdrawals}


def withdrawal_line(row,withdrawal,request,allotted):
    facts=row.facts
    booked=allotted.get(row.key)
    deliverable=is_deliverable(facts,request.campaign_brief)
    lead=notice_hours(facts,withdrawal,request.as_of)
    charge=booked['charge_cents'] if booked else planned_charge(facts)
    near_air=bool(booked) and deliverable and lead<=24
    fee=cancellation_fee(charge,lead) if near_air else 0
    reach=expected_reach(facts,request.campaign_brief)
    if not booked:
        reason='未占位，无需处理'
    elif not deliverable:
        reason='档位本身已不可投放，无取消费'
    elif near_air:
        reason=f'临播撤掉尚能投放的档位，按提前 {lead:.1f} 小时收取消费'
    else:
        reason='提前撤档，无取消费'
    return WithdrawalLine(row.key,row.title,row.group,booked is not None,deliverable,lead,near_air,
                          charge,reach,fee,reason)


def candidate_pool(eligibility,withdrawn,brief,held_groups):
    """补位池：仍可投放的放行档位，排除撤档、竞品冲突、已占位组别。"""
    pool=[]
    for decision in eligibility.admitted:
        if decision.key in withdrawn or decision.group in held_groups:
            continue
        if any('竞品' in reason for reason in decision.reasons):
            continue
        row=decision.business_row
        if not is_deliverable(row,brief):
            continue
        pool.append({'key':decision.key,'title':decision.title,'group':decision.group,
                     'revision':decision.revision,'cost':decision.evidence['charge_cents'],
                     'reach':expected_reach(row,brief)})
    return sorted(pool,key=lambda item:item['key'])


def compute(request,view,eligibility,selection,stamp,state='current',notes=()):
    rows=_lookup(view)
    allotted={item['slot']:item for item in selection.additional['allocation']}
    cancellations=[]
    for withdrawal in request.withdrawals:
        row=rows.get(withdrawal.key)
        if row is None:
            cancellations.append(WithdrawalLine(withdrawal.key,'','',False,False,0.0,False,0,0,0,
                                                '快照中无此档位，忽略'))
            continue
        cancellations.append(withdrawal_line(row,withdrawal,request,allotted))
    cancellations=tuple(cancellations)

    cancelled={line.key for line in cancellations if line.booked}
    cancellation_total=sum(line.cancellation_fee_cents for line in cancellations)
    released=sum(line.released_cents for line in cancellations)
    original_remaining=selection.additional['next_pacing_amount_cents']
    available=original_remaining+released
    replacement_budget=max(0,available-cancellation_total)
    pacing_remaining=available-cancellation_total
    target=sum(line.expected_reach for line in cancellations if line.booked)

    booked_now=[item for item in selection.additional['allocation'] if item['slot'] not in cancelled]
    retained=tuple(item['slot'] for item in booked_now)
    held_groups={item['show'] for item in booked_now}
    pool=candidate_pool(eligibility,_withdrawn_keys(request),request.campaign_brief,held_groups)
    selected,recovered,spent=best_subset(pool,replacement_budget,target)
    position={item['key']:item for item in pool}
    replacements=tuple(ReplacementLine(position[key]['key'],position[key]['title'],position[key]['group'],
                                       position[key]['revision'],position[key]['cost'],position[key]['reach'])
                       for key in selected)
    pacing_remaining-=spent
    if cancellation_total+spent>original_remaining+released:
        raise ValueError('补位费和取消费之和超出节奏余款')

    plan_id=digest({'fingerprint':stamp,'cancelled':sorted(cancelled),'replacements':list(selected)})[:16]
    status='无需改签' if not request.withdrawals else STATUS[state]
    return RebookingPlan(fingerprint=stamp,state=state,status=status,plan_id=plan_id,as_of=request.as_of.isoformat(),
                         cancellations=cancellations,replacements=replacements,retained=retained,
                         original_remaining_cents=original_remaining,released_cents=released,
                         pacing_remaining_cents=pacing_remaining,cancellation_total_cents=cancellation_total,
                         replacement_total_cents=spent,replacement_budget_cents=replacement_budget,
                         target_reach=target,recovered_reach=recovered,shortfall_reach=max(0,target-recovered),
                         notes=tuple(notes))


def _restore_withdrawal(line):
    return WithdrawalLine(line['id'],line['title'],line['group'],line['booked'],line['deliverable'],
                          line['lead_hours'],line['near_air'],line['charge_cents'],line['expected_reach'],
                          line['cancellation_fee_cents'],line['reason'])


def replay_snapshot(record,current_stamp):
    """按已确认快照复现清单：当初选定的档位、费用与余款原样返回。"""
    snapshot=record['snapshot']
    cancellations=tuple(_restore_withdrawal(line) for line in snapshot['cancellations'])
    replacements=tuple(ReplacementLine(line['id'],line['title'],line['group'],line['revision'],
                                       line['charge_cents'],line['expected_reach'],line.get('evidence',{}))
                       for line in snapshot['replacements'])
    drift=current_stamp!=snapshot['fingerprint']
    notes=('已确认清单按快照回放，上游后续变更未改写',) if drift else ()
    return RebookingPlan(fingerprint=snapshot['fingerprint'],state='replay',status=STATUS['replay'],
                         plan_id=snapshot['plan_id'],as_of=snapshot['as_of'],cancellations=cancellations,
                         replacements=replacements,retained=tuple(snapshot['retained']),
                         original_remaining_cents=snapshot['original_remaining_cents'],
                         released_cents=snapshot['released_cents'],
                         pacing_remaining_cents=snapshot['pacing_remaining_cents'],
                         cancellation_total_cents=snapshot['cancellation_total_cents'],
                         replacement_total_cents=snapshot['replacement_total_cents'],
                         replacement_budget_cents=snapshot['replacement_budget_cents'],
                         target_reach=snapshot['target_reach'],recovered_reach=snapshot['recovered_reach'],
                         shortfall_reach=snapshot['shortfall_reach'],confirmed=True,
                         confirmed_at=record.get('confirmed_at'),replay=True,notes=notes)


def request_key(request):
    """投放单身份：同一份投放单在补位过程中保持稳定，不含上游档期。"""
    return digest({'text':request.text,'as_of':request.as_of.isoformat(),'criteria':request.campaign_brief,
                   'top_k':request.top_k,
                   'withdrawals':[[item.key,item.at.isoformat() if item.at else None] for item in request.withdrawals]})


class MemoryStore:
    """进程内确认台账。"""

    def __init__(self):
        self._records={}

    def get(self,key):
        return self._records.get(key)

    def put(self,key,record):
        self._records[key]=record

    def drop(self,key):
        self._records.pop(key,None)


class FileStore:
    """落盘的确认台账，供 CLI 跨进程确认与回放。"""

    def __init__(self,root):
        from pathlib import Path
        self.root=Path(root)

    def _path(self,key):
        return self.root/f'{key}.json'

    def get(self,key):
        import json
        path=self._path(key)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding='utf-8'))

    def put(self,key,record):
        import json
        self.root.mkdir(parents=True,exist_ok=True)
        self._path(key).write_text(json.dumps(record,ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')

    def drop(self,key):
        path=self._path(key)
        if path.exists():
            path.unlink()


class RebookingLedger:
    """改签清单的确认台账。

    - 未确认清单只挂在草稿区，上游指纹变化即失效并重算；
    - 已确认清单保存快照，之后的上游更新（含迟到记录）都不再改写，回放原样返回。
    """

    def __init__(self,store=None):
        self.store=store or MemoryStore()
        self._drafts={}

    def propose(self,request,view,eligibility,selection):
        key=request_key(request)
        stamp=fingerprint(request,view,eligibility,selection)
        record=self.store.get(key)
        if record is not None:
            return replay_snapshot(record,stamp)
        draft=self._drafts.get(key)
        if draft is not None and draft['fingerprint']!=stamp:
            plan=compute(request,view,eligibility,selection,stamp,state='recomputed',
                         notes=('上游档期或竞品记录已更新，未确认清单失效并重算',))
        else:
            plan=compute(request,view,eligibility,selection,stamp,state='current')
        self._drafts[key]={'fingerprint':stamp,'plan':plan}
        return plan

    def confirm(self,request,view,eligibility,selection):
        key=request_key(request)
        stamp=fingerprint(request,view,eligibility,selection)
        record=self.store.get(key)
        if record is not None:
            return replay_snapshot(record,stamp)
        plan=compute(request,view,eligibility,selection,stamp,state='current')
        confirmed_at=plan.as_of
        self.store.put(key,{'snapshot':plan.snapshot(),'confirmed_at':confirmed_at})
        self._drafts.pop(key,None)
        return replace(plan,confirmed=True,confirmed_at=confirmed_at)

    def replay(self,request):
        record=self.store.get(request_key(request))
        if record is None:
            raise KeyError('该投放单没有已确认的改签清单')
        return replay_snapshot(record,record['snapshot']['fingerprint'])

    def confirmed(self,request):
        return self.store.get(request_key(request)) is not None
