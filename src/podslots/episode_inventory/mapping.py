from collections import defaultdict
from dataclasses import asdict
from collections.abc import Mapping
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math

from .contracts import Isolation, AdSlot, AiringInventory

SCHEMA = {'topics': ['text'],
 'neighbors': ['text'],
 'frequency': 'int',
 'cpm': 'int',
 'listeners': 'int',
 'hours': 'int',
 'completion': 'number',
 'samples': 'int'}


def utc(value):
    if not isinstance(value,str):
        raise ValueError('记录缺少带时区时间')
    when=datetime.fromisoformat(value.replace('Z','+00:00'))
    if when.utcoffset() is None:
        raise ValueError('记录时间无时区')
    return when


def canonical(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def matches(value,spec):
    families={bool:'bool',int:'int',float:'number',str:'text'}
    if isinstance(spec,str):
        leaf=families.get(type(value))
        if spec=='number' and leaf in ('number','int'):
            return math.isfinite(value) and 0<=value<=1_000_000_000
        if leaf!=spec:
            return False
        return True if spec=='bool' else 0<=value<=10**9 if spec=='int' else bool(value.strip()) and len(value)<=640
    if not isinstance(value,list):
        return False
    if isinstance(spec,tuple):
        pairs=list(zip(value,spec))
        return len(pairs)==len(spec)==len(value) and all(matches(v,t) for v,t in pairs)
    return len(value)<=48 and not any(not matches(placement_bid,spec[0]) for placement_bid in value)


def record(identity,version,registered,began,expires):
    facts=version.get('facts')
    if not isinstance(facts,Mapping) or any(not matches(facts.get(k),t) for k,t in SCHEMA.items()):
        raise ValueError('业务字段缺失或类型异常')
    details={key:facts[key] for key in SCHEMA}
    notices=verify_facts(details)
    if notices:
        raise ValueError('、'.join(notices))
    copy=[version.get(k) for k in ('title','index_text','group')]
    if not all(matches(field,'text') for field in copy):
        raise ValueError('需提供记录标题、检索主题和来源')
    return AdSlot(identity,version['revision'],registered,began,expires,version['status'],*copy,details)





def active_interval(event,when):
    announced=utc(event['published_at'])
    if announced>when:
        return None
    start=utc(event['effective_from'])
    end=utc(event['effective_to']) if event.get('effective_to') is not None else None
    if end and end<=start:
        raise ValueError('生效区间倒置')
    rev=event.get('revision')
    if type(rev) is not int or rev<=0 or event.get('status') not in {'live','retired'}:
        raise ValueError('修订或状态无效')
    return (rev,announced,start,end) if start<=when and not (end and when>=end) else None


def materialize(events, when):
    history={}
    disputed=set()
    for raw in events:
        identity=raw.get('id') if isinstance(raw,dict) else None
        if not matches(identity,'text'):
            disputed.add(('未标识记录','标识缺失'))
            continue
        try:
            window=active_interval(raw,when)
            if not window:
                continue
            signature=canonical(raw)
            if identity not in history or history[identity][0][:2]<window[:2]:
                history[identity]=(window,{signature:raw})
            elif history[identity][0][:2]==window[:2]:
                history[identity][1][signature]=raw
        except (KeyError,TypeError,ValueError) as problem:
            disputed.add((identity,str(problem)))
    live=[]
    for identity,(calendar,versions) in sorted(history.items()):
        if len(versions)!=1:
            disputed.add((identity,'同一修订存在冲突'))
            continue
        signed,entered,starts,ends=calendar
        accepted=next(iter(versions.values()))
        if accepted['status']=='retired':
            disputed.add((identity,'已下架'))
            continue
        try:
            live.append(record(identity,accepted,entered,starts,ends))
        except ValueError as issue:
            disputed.add((identity,str(issue)))
    table=[(line.key,line.revision,line.title,line.group,line.index_text,line.facts) for line in live]
    stamp=hashlib.sha256(canonical(table).encode('utf-8')).hexdigest()
    return AiringInventory(tuple(live),tuple(Isolation(*problem) for problem in sorted(disputed)),stamp)


def verify_facts(ad_slot):
    checks=[(0<=ad_slot['completion']<=1,'完听率超范围'),
            (ad_slot['listeners']>0,'预估听众应大于零'),
            (ad_slot['cpm']>0,'千次曝光单价应大于零')]
    return [label for allowed,label in checks if not allowed]
