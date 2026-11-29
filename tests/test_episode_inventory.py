from copy import deepcopy
from datetime import timedelta

from podslots.episode_inventory.service import snapshot,snapshot_receipt,reconcile_snapshots
from podslots.brief_parser.service import parse
from podslots.settings import case_records,source_records


def moment():
    return parse(case_records()[0]['request']).as_of


def test_future_record_is_invisible():
    # TRAP-42
    rows=source_records()
    current=snapshot(rows,moment())
    no_future=snapshot([r for r in rows if not r.get('future_fixture')],moment())
    assert current==no_future


def test_forthcoming_correction():
    current=snapshot(source_records(),moment())
    future=snapshot(source_records(),moment()+timedelta(hours=3))
    assert 'A-12' in reconcile_snapshots(current,future)['updated']
    assert future.stamp!=current.stamp


def test_conflicting_revisions_are_isolated():
    # TRAP-25
    report=snapshot_receipt(snapshot(source_records(),moment()))
    assert {'id':'A-12-CONFLICT','reason':'同一修订存在冲突'} in report['issues']
    assert all(entry['id']!='A-12-CONFLICT' for entry in report['records'])


def test_exact_effective_end_belongs_to_next_window():
    # TRAP-23
    row=deepcopy(source_records()[0])
    row['effective_to']=moment().isoformat()
    assert snapshot([row],moment()).rows==()
    assert len(snapshot([row],moment()-timedelta(seconds=1)).rows)==1


def test_duplicate_event_does_not_change_stamp():
    events=source_records(); with_duplicate=events+[events[0]]
    assert snapshot(events,moment())==snapshot(with_duplicate,moment())


def test_latest_retired_record_does_not_reactivate_previous():
    row=deepcopy(source_records()[0]); retired={**row,'status':'retired','revision':row['revision']+1}
    report=snapshot_receipt(snapshot([row,retired],moment()))
    assert report['records']==[]
    assert report['issues']==[{'id':row['id'],'reason':'已下架'}]


def test_malformed_facts_isolated():
    report=snapshot_receipt(snapshot(source_records(),moment()))
    assert {'id':'A-12-REVIEW','reason':'业务字段缺失或类型异常'} in report['issues']
    assert report['visible']>=8
