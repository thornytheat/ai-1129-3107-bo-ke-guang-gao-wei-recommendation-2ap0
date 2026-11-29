from collections.abc import Callable
from typing import Annotated,Literal

from fastapi import Body,Depends,FastAPI,HTTPException,Query
from fastapi.responses import JSONResponse

from .brief_parser.contracts import RequestError,SponsorBrief
from .brief_parser.service import FIELD_RULES,parse
from .flow import run_search,replay
from .rebooking.service import RebookingLedger
from .settings import TITLE,ROLE,FORM,SCENARIO,case_records,source_records

app=FastAPI(title=TITLE,description=SCENARIO,version='1.0.0',redoc_url=None)
Category=Literal['request','snapshot','recall','eligibility','ranking','audit','rebooking']
LEDGER=RebookingLedger()


@app.exception_handler(RequestError)
def issue(_:object,error:RequestError):
    return JSONResponse(content=dict(code='REQUEST_INVALID',fields=error.errors),status_code=422)


@app.get('/healthz')
def health():
    entries=source_records()
    return {'status':'ok','records_loaded':len(entries),'service':TITLE}


@app.get('/api/v1/schema')
def input_spec():
    fields=[]
    for code,description in FIELD_RULES.items():
        kind,caption=description
        fields.append(dict(name=code,type=kind,label=caption))
    return {'fields':fields,'form':FORM,'title':TITLE}


def cases_by_key():
    return {case['key']:case for case in case_records()}


@app.get('/api/v1/cases')
def list_forms(data:Annotated[dict,Depends(cases_by_key)]):
    return [dict(request=sample['request'],key=ref,label=sample['label']) for ref,sample in data.items()]


def active_feed():
    return source_records()


def requested_run(form:Annotated[dict,Body()],feed:Annotated[list,Depends(active_feed)]):
    return run_search(form,feed,ledger=LEDGER)


def presentation(phase):
    def expose(run=Depends(requested_run)):
        return run.stage(phase)
    expose.__name__=f'show_{phase}'
    return expose


for column,phase in (('brief_parser', 'request'), ('episode_inventory', 'snapshot'), ('audience_overlap', 'recall'), ('sponsor_exclusion', 'eligibility'), ('campaign_pacing', 'ranking'), ('placement_audit', 'audit'), ('rebooking', 'rebooking'), ('search', 'audit')):
    app.post('/api/v1/'+column,operation_id=column)(presentation(phase))


def _stages(form,feed):
    chain=run_search(form,feed,ledger=LEDGER)
    return chain.request,chain.view,chain.eligibility,chain.selection


@app.post('/api/v1/rebooking/confirm')
def confirm_rebooking(form:Annotated[dict,Body()],feed:Annotated[list,Depends(active_feed)]):
    return LEDGER.confirm(*_stages(form,feed)).as_receipt()


def parsed(form:Annotated[dict,Body()]):
    return parse(form)


@app.post('/api/v1/rebooking/replay')
def replay_rebooking(order:Annotated[SponsorBrief,Depends(parsed)]):
    try:
        return LEDGER.replay(order).as_receipt()
    except KeyError as problem:
        raise HTTPException(status_code=404,detail=str(problem.args[0] if problem.args else problem)) from problem


@app.get('/api/v1/cases/{key}/result')
def trace_case(key:str,stage:Category='audit',data:dict=Depends(cases_by_key)):
    form=data.get(key)
    if form is None:
        raise HTTPException(status_code=404,detail=f'无法找到样例 {key}')
    outcome=run_search(form['request'],source_records())
    return outcome.stage(stage)


@app.get('/api/v1/evaluate')
def batch_score(cutoff:Annotated[int,Query(ge=1,le=30)]=5):
    benchmark=case_records()
    return replay(benchmark,source_records(),cutoff)
