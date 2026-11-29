"""改签模块内部的小工具。"""

import hashlib
import json


def canonical(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def digest(data):
    return hashlib.sha256(canonical(data).encode('utf-8')).hexdigest()
