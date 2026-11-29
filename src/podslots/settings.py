from dataclasses import dataclass
import json
from pathlib import Path

TITLE='播客广告位推荐'
ROLE='媒介排期员'
FORM='广告投放单'
SCENARIO='听众偏差、节奏预算、档期与竞品隔离'
OFFLINE_ROOT=Path(__file__).resolve().parents[2]
SAMPLE_DATA=OFFLINE_ROOT/'sample_data'
CATALOG_FILE=SAMPLE_DATA/'播客商业插播档案.json'
CASE_FILE=SAMPLE_DATA/'reference_requests.json'
WORKBENCH=OFFLINE_ROOT/'workbench'


def read_json(filename):
    def reject(number):
        raise ValueError('非法台账数值 '+number)
    return json.loads(Path(filename).read_text(encoding='utf-8-sig'),parse_constant=reject)


@dataclass(frozen=True)
class SourceBundle:
    records: Path
    requests: Path

    def facts(self):
        contents=read_json(self.records)
        if isinstance(contents,list):
            return contents
        raise ValueError(f'台账 {self.records.name} 应为条目列表')

    def cases(self):
        payload=read_json(self.requests)
        if not isinstance(payload,list):
            raise ValueError('请求档案应为列表')
        keys=[entry.get('key') for entry in payload if isinstance(entry,dict)]
        if len(keys)!=len(payload) or any(not key for key in keys) or len(set(keys))!=len(keys):
            raise ValueError('请求档案存在重复或空标识')
        return payload


def source_records(path=None):
    return SourceBundle(Path(path) if path else CATALOG_FILE,CASE_FILE).facts()


def case_records():
    return SourceBundle(CATALOG_FILE,CASE_FILE).cases()
