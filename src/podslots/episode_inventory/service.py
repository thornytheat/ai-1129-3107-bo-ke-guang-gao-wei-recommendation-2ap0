from .mapping import materialize


def snapshot(source,reference_time):
    if isinstance(source,(list,tuple)) and len(source)<=5000:
        projection=materialize(source,reference_time)
        projection.assert_unique()
        return projection
    raise ValueError('业务台账超过 5000 条或格式错误')


def snapshot_receipt(view):
    metadata=[(ad_slot.key,ad_slot.revision,ad_slot.title,ad_slot.group,ad_slot.published.isoformat()) for ad_slot in view.rows]
    cols=('id','revision','title','group','published_at')
    invalid=[dict(zip(('id','reason'),(declined.key,declined.reason))) for declined in view.isolated]
    return {'stamp':view.stamp,'visible':len(metadata),'isolated':len(invalid),'issues':invalid,
            'records':[dict(zip(cols,line)) for line in metadata]}


def reconcile_snapshots(older,newer):
    was={ad_slot.key:ad_slot for ad_slot in older.rows}
    became={ad_slot.key:ad_slot for ad_slot in newer.rows}
    states=dict(added=[],removed=[],updated=[],stable=[],old_stamp=older.stamp,new_stamp=newer.stamp)
    for identity in sorted(was.keys()|became.keys()):
        before,after=was.get(identity),became.get(identity)
        if before is None:
            states['added'].append(identity)
        elif after is None:
            states['removed'].append(identity)
        elif before==after:
            states['stable'].append(identity)
        else:
            states['updated'].append(identity)
    return states
