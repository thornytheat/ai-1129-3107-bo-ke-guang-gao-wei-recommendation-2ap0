from fastapi.testclient import TestClient

from podslots.api import app
from podslots.settings import case_records

client=TestClient(app)


def test_openapi_document_exposes_business_domains():
    routes=client.get('/openapi.json').json()['paths']
    assert {'/api/v1/brief_parser', '/api/v1/episode_inventory', '/api/v1/audience_overlap', '/api/v1/sponsor_exclusion', '/api/v1/campaign_pacing', '/api/v1/placement_audit'}<=routes.keys()
    assert client.get('/docs').status_code==200


def test_case_and_post_serve_same_receipt():
    sample=client.get('/api/v1/cases/primary/result')
    actual=client.post('/api/v1/search',json=case_records()[0]['request'])
    assert sample.status_code==actual.status_code==200
    assert sample.json()==actual.json()
    assert sample.json()['results']


def test_typed_error_is_http_422():
    payload=case_records()[0]['request'].copy(); payload['criteria']={}
    response=client.post('/api/v1/search',json=payload)
    assert response.status_code==422
    assert response.json()['code']=='REQUEST_INVALID'
    assert set(response.json()['fields'])=={'audience', 'budget', 'category', 'hours', 'max_repeats', 'percent', 'spent'}


def test_unknown_case_returns_404():
    response=client.get('/api/v1/cases/unknown/result')
    assert response.status_code==404


def test_evaluate_keeps_empty_truth_count():
    response=client.get('/api/v1/evaluate?cutoff=2')
    assert response.status_code==200
    assert response.json()['cases']==3
    assert response.json()['empty_truth']==1


def test_rebooking_route_and_audit_receipt():
    from copy import deepcopy
    payload=deepcopy(case_records()[0]['request']); payload['withdrawals']=[{'id':'A-12'}]
    routes=client.get('/openapi.json').json()['paths']
    assert '/api/v1/rebooking' in routes
    response=client.post('/api/v1/rebooking',json=payload)
    assert response.status_code==200
    body=response.json()
    assert 'A-12' not in [line['id'] for line in body['replacements']]
    assert body['replacement_total_cents']+body['cancellation_total_cents']<=body['original_remaining_cents']+body['released_cents']
    assert 'rebooking' in client.post('/api/v1/search',json=payload).json()


def test_confirm_then_replay_round_trip():
    from copy import deepcopy
    payload=deepcopy(case_records()[0]['request']); payload['withdrawals']=[{'id':'A-12'}]
    confirmed=client.post('/api/v1/rebooking/confirm',json=payload)
    assert confirmed.status_code==200
    assert confirmed.json()['confirmed'] is True
    replayed=client.post('/api/v1/rebooking/replay',json=payload)
    assert replayed.status_code==200
    assert replayed.json()['state']=='replay'
    assert replayed.json()['replacements']==confirmed.json()['replacements']
    assert replayed.json()['replacement_total_cents']==confirmed.json()['replacement_total_cents']


def test_replay_without_confirmation_is_404():
    from copy import deepcopy
    payload=deepcopy(case_records()[0]['request'])
    payload['text']='从未确认的单据'
    payload['withdrawals']=[{'id':'A-32'}]
    response=client.post('/api/v1/rebooking/replay',json=payload)
    assert response.status_code==404
