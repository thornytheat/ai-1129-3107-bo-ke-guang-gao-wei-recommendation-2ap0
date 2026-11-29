from copy import deepcopy

import pytest

from podslots.brief_parser.contracts import RequestError
from podslots.brief_parser.service import parse
from podslots.flow import run_search
from podslots.settings import case_records,source_records
from podslots.rebooking.planning import cancellation_fee
from podslots.rebooking.service import FileStore,RebookingLedger


def request_with(withdrawals):
    payload=deepcopy(case_records()[0]['request'])
    payload['withdrawals']=withdrawals
    return payload


def test_cancellation_fee_tiers():
    assert cancellation_fee(1000,3)==1000
    assert cancellation_fee(1000,6)==1000
    assert cancellation_fee(1000,12)==500
    assert cancellation_fee(1000,48)==0
    assert cancellation_fee(0,2)==0


def test_withdrawal_releases_charge_and_rebooks_within_pacing():
    receipt=run_search(request_with([{'id':'A-12'}]),source_records()).rebooking.as_receipt()
    cancelled={line['id']:line for line in receipt['cancellations']}
    assert cancelled['A-12']['booked'] is True
    assert cancelled['A-12']['near_air'] is True
    assert cancelled['A-12']['cancellation_fee_cents']==23520
    assert receipt['released_cents']==47040
    assert receipt['cancellation_total_cents']==23520
    # 补位费和取消费之和不超过节奏余款（含释放额度）
    assert receipt['replacement_total_cents']+receipt['cancellation_total_cents']<=receipt['original_remaining_cents']+receipt['released_cents']
    assert receipt['pacing_remaining_cents']>=0
    assert 'A-12' not in [line['id'] for line in receipt['replacements']]
    assert 'A-12' not in receipt['retained']


def test_deliverable_withdrawal_before_hold_has_no_fee():
    receipt=run_search(request_with([{'id':'A-32','at':'2026-11-28T00:00:00+08:00'}]),source_records()).rebooking.as_receipt()
    line=next(item for item in receipt['cancellations'] if item['id']=='A-32')
    assert line['booked'] is True
    assert line['near_air'] is False
    assert line['cancellation_fee_cents']==0


def test_withdrawn_and_competitor_slots_never_rebooked():
    receipt=run_search(request_with([{'id':'A-12'}]),source_records()).rebooking.as_receipt()
    rebooked={line['id'] for line in receipt['replacements']}
    # A-19 是竞品冲突档，A-12 已撤档，二者都不得排入
    assert 'A-19' not in rebooked
    assert 'A-12' not in rebooked
    unbooked=run_search(request_with([{'id':'A-19'}]),source_records()).rebooking.as_receipt()
    assert 'A-19' not in {line['id'] for line in unbooked['replacements']}


def test_withdrawn_but_unallocated_slot_still_cannot_be_rebooked():
    # A-17 在原始分配外，仍被撤档登记为不可投放，不得作为补位
    payload=request_with([{'id':'A-12'},{'id':'A-17','at':'2026-11-20T00:00:00+08:00'}])
    receipt=run_search(payload,source_records()).rebooking.as_receipt()
    assert 'A-17' not in {line['id'] for line in receipt['replacements']}


def test_rebooked_group_is_not_duplicated():
    receipt=run_search(request_with([{'id':'A-12'}]),source_records()).rebooking.as_receipt()
    groups=[line['group'] for line in receipt['replacements']]
    assert len(groups)==len(set(groups))


def test_upstream_change_invalidates_unconfirmed_plan():
    payload=request_with([{'id':'A-12'}])
    order=parse(payload)
    feed=source_records()
    updated=deepcopy(feed)
    for row in updated:
        if row['id']=='A-17':
            row['revision']=2
            row['published_at']='2026-11-29T10:30:00+08:00'
            row['facts']={**row['facts'],'neighbors':['鞋履']}
    ledger=RebookingLedger()
    first=run_search(payload,feed,ledger=ledger).rebooking
    second=run_search(payload,updated,ledger=ledger).rebooking
    assert first.state=='current'
    assert second.state=='recomputed'
    assert any('失效' in note for note in second.notes)
    assert 'A-17' not in {line.key for line in second.replacements}


def test_late_record_cannot_rewrite_confirmed_plan():
    payload=request_with([{'id':'A-12'}])
    order=parse(payload)
    feed=source_records()
    ledger=RebookingLedger()
    confirm_view=_view(payload,feed)
    confirmed=ledger.confirm(order,*confirm_view)
    late=deepcopy(feed)
    for row in late:
        if row['id']=='A-17':
            row['revision']=2
            row['published_at']='2026-11-29T12:00:00+08:00'
            row['facts']={**row['facts'],'neighbors':['鞋履']}
    replay=run_search(payload,late,ledger=ledger).rebooking
    assert replay.state=='replay'
    assert replay.confirmed is True
    assert replay.snapshot()==confirmed.snapshot()
    assert replay.snapshot()['fingerprint']==confirmed.fingerprint


def test_replay_reproduces_slots_and_costs_after_source_removed():
    payload=request_with([{'id':'A-12'}])
    store=FileStore(__import__('tempfile').mkdtemp())
    ledger=RebookingLedger(store)
    order=parse(payload)
    feed=source_records()
    confirmed=ledger.confirm(order,*_view(payload,feed))
    # 重开进程（空内存）后仍能按已确认快照回放
    reopened=RebookingLedger(store)
    replayed=reopened.replay(order)
    assert replayed.snapshot()==confirmed.snapshot()
    assert replayed.replay is True


def test_replay_without_confirmation_is_an_error():
    ledger=RebookingLedger()
    order=parse(request_with([{'id':'A-12'}]))
    with pytest.raises(KeyError):
        ledger.replay(order)


def test_no_withdrawal_reports_clean_plan():
    receipt=run_search(deepcopy(case_records()[0]['request']),source_records()).rebooking.as_receipt()
    assert receipt['cancellations']==[]
    assert receipt['replacements']==[]
    assert receipt['status']=='无需改签'


def test_withdrawals_field_is_validated():
    payload=deepcopy(case_records()[0]['request'])
    payload['withdrawals']=[{'id':'A-12'},{'id':'A-12'}]
    with pytest.raises(RequestError) as error:
        parse(payload)
    assert 'withdrawals' in error.value.errors
    payload['withdrawals']=[{'id':'A-12','at':'not-a-time'}]
    with pytest.raises(RequestError) as error:
        parse(payload)
    assert 'withdrawals' in error.value.errors


def test_rebooking_is_deterministic_across_input_order():
    payload=request_with([{'id':'A-12'},{'id':'A-32'}])
    forward=run_search(payload,source_records()).rebooking.as_receipt()
    backward=run_search(payload,source_records()[::-1]).rebooking.as_receipt()
    assert forward==backward


def _view(payload,feed):
    from podslots.episode_inventory.service import snapshot
    from podslots.audience_overlap.service import retrieve
    from podslots.sponsor_exclusion.service import assess
    from podslots.campaign_pacing.service import select
    order=parse(payload)
    view=snapshot(feed,order.as_of)
    recalled=retrieve(order,view)
    qualified=assess(order,view,recalled)
    return view,qualified,select(order,qualified)
