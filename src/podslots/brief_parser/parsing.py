from datetime import datetime, timezone
import re
import unicodedata

from .contracts import Span, Withdrawal

TOKENS = re.compile(r'[\u3400-\u9fff]|(?:(?![\u3400-\u9fff])[^\W\d_])+|\d+', flags=re.UNICODE)
CJK = re.compile(r'[\u3400-\u9fff]')
MAX_TEXT = 640


def graphemes(raw):
    cluster=[]; position=0
    for i,letter in enumerate(raw):
        extension=unicodedata.category(letter).startswith('M')
        if not extension and cluster:
            yield position,i,''.join(cluster)
            position=i
            cluster.clear()
        cluster.append(letter)
    if cluster:
        yield position,len(raw),''.join(cluster)


def fragments(raw):
    lengths=[]
    word_forms=[]
    for left,right,unit in graphemes(raw):
        standard=unicodedata.normalize('NFKC',unit).casefold()
        for _ in range(len(standard)):
            lengths.append((left,right))
        word_forms.append(standard)
    return ''.join(word_forms),lengths


def tokenize(raw):
    from itertools import groupby
    canonical,source_map=fragments(raw)
    def category(ch):
        if CJK.fullmatch(ch):
            return 'han'
        if ch.isdecimal():
            return 'number'
        return 'letters' if ch.isalpha() else 'separator'
    answer=[]
    for kind,segment in groupby(enumerate(canonical),key=lambda pair:category(pair[1])):
        seq=list(segment)
        if kind=='separator':
            continue
        if kind=='han':
            for position,current in seq:
                answer.append(Span(current,*source_map[position]))
                if position<seq[-1][0]:
                    answer.append(Span(current+canonical[position+1],source_map[position][0],source_map[position+1][1]))
            continue
        origin=seq[0][0]; stop=seq[-1][0]
        answer.append(Span(canonical[origin:stop+1],source_map[origin][0],source_map[stop][1]))
    return tuple(answer)


def instant(value):
    if not isinstance(value,str) or 'T' not in value:
        raise ValueError('需要带时区的 ISO 8601 时间')
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.utcoffset() is None:
        raise ValueError('时间必须含时区')
    return parsed.astimezone(timezone.utc)


def parse_withdrawals(raw):
    if raw is None:
        return (), None
    if not isinstance(raw,list) or len(raw)>30:
        return (), '撤档记录应为不超过 30 条的列表'
    seen=set(); answer=[]
    for entry in raw:
        if not isinstance(entry,dict) or 'id' not in entry or set(entry)-{'id','at'}:
            return (), '撤档记录应仅含标识和可选撤档时间'
        key=entry['id']
        if not isinstance(key,str) or not key.strip() or len(key)>80:
            return (), '撤档标识应为短文本'
        key=unicodedata.normalize('NFKC',key).strip()
        if key in seen:
            return (), f'撤档记录重复 {key}'
        at=None
        if entry.get('at') is not None:
            try:
                at=instant(entry['at'])
            except ValueError:
                return (), f'撤档时间格式不符 {key}'
        seen.add(key)
        answer.append(Withdrawal(key,at))
    return tuple(answer), None


def typed(value, kind):
    if kind=='text' and isinstance(value,str) and value.strip() and len(value)<=MAX_TEXT:
        return unicodedata.normalize('NFKC',value).strip()
    if kind=='int' and type(value) is int and 0<=value<=1_000_000_000:
        return value
    if kind=='bool' and type(value) is bool:
        return value
    if kind=='tags' and isinstance(value,list) and len(value)<=30:
        if all(isinstance(tag,str) and 0<len(tag.strip())<=80 for tag in value):
            return tuple(dict.fromkeys(unicodedata.normalize('NFKC',tag).strip() for tag in value))
    raise ValueError({'text':'应为非空文本','int':'应为非负整数','bool':'应为布尔值','tags':'应为短文本列表'}[kind])
