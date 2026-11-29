from .contracts import RequestError,SponsorBrief
from .parsing import instant,tokenize,typed,fragments,parse_withdrawals,MAX_TEXT

FIELD_RULES={'category': ('text', '品牌类目'),
 'audience': ('tags', '目标听众'),
 'budget': ('int', '余款分'),
 'percent': ('int', '已过投期百分比'),
 'spent': ('int', '已花费分'),
 'max_repeats': ('int', '听众曝光上限'),
 'hours': ('int', '可等待小时')}
BUSINESS_LIMITS={'budget': (1, 100000000), 'percent': (0, 100), 'max_repeats': (1, 40), 'hours': (1, 720)}


def check_criteria(answers):
    errors={}; values={}
    for code in sorted(set(answers)|set(FIELD_RULES)):
        declared=FIELD_RULES.get(code)
        if declared is None:
            errors[code]='未知业务条件'
            continue
        if code not in answers:
            errors[code]='缺少'+declared[1]
            continue
        try:
            value=typed(answers[code],declared[0])
            limits=BUSINESS_LIMITS.get(code)
            if limits and not limits[0]<=value<=limits[1]:
                raise ValueError(f'超出 {limits[0]} 到 {limits[1]}')
            values[code]=value
        except ValueError as problem:
            errors[code]=declared[1]+str(problem)
    return values,errors


def parse(payload):
    if not isinstance(payload,dict):
        raise RequestError(dict(request='请求应为对象'))
    issues={}
    listening_slot=payload.get('text','')
    amount=payload.get('top_k',8)
    submitted=payload.get('criteria')
    if type(listening_slot) is not str or len(listening_slot)>MAX_TEXT:
        issues.update(text='检索词格式不符')
    if type(amount) is not int or amount not in range(1,31):
        issues.update(top_k='应为 1 至 30 的整数')
    try:
        at=instant(payload.get('as_of'))
    except ValueError as error:
        issues['as_of']=str(error)
    if not isinstance(submitted,dict):
        raise RequestError(dict(issues,campaign_brief='业务条件应为对象'))
    checks,errors=check_criteria(submitted)
    withdraws,withdraw_error=parse_withdrawals(payload.get('withdrawals'))
    if withdraw_error:
        issues['withdrawals']=withdraw_error
    if issues or errors:
        raise RequestError(issues|errors)
    verify_business_fields(checks)
    return SponsorBrief(listening_slot,at,checks,tokenize(listening_slot),amount,withdraws)


def describe_request(details):
    proof=[]
    for term in details.terms:
        proof.append(dict(term=term.term,offset=[term.start,term.end],excerpt=term.excerpt(details.text)))
    withdraws=[dict(id=item.key,at=item.at.isoformat() if item.at else None) for item in details.withdrawals]
    return dict(text=details.text,as_of=details.as_of.isoformat(),campaign_brief=details.campaign_brief,top_k=details.top_k,
                terms=proof,withdrawals=withdraws)

def verify_business_fields(business):
    invalid={}
    if not business['audience']:
        invalid['audience']='投放必须指定至少一类听众'
    if invalid:
        raise RequestError(invalid)
