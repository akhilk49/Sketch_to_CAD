"""Offline repair-loop control-flow tests with a simulated Claude client; not evidence of AI accuracy."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.ai_repair import repair_session, repair_status, _context
from sketch_to_cad.claude_provider import ClaudeRepairProvider
from sketch_to_cad.script_prompt import normalize_script_response
from test_claude_provider import FAKE_KEY, FakeStatusError, message
from sketch_to_cad.interpretation import read_drawing
from sketch_to_cad.review_workflow import create_session, confirm_session, generate_session, review_session, revise_session
from sketch_to_cad.showcase import create_app

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'examples/drawings/computer_mouse_concept.png'
BASE="result=cq.Workplane('XY').box(20,30,10,centered=(True,True,False))"
REPAIRED=BASE+".faces('>Z').workplane().hole(2)"


def raw_response(code=BASE):
    return {'summary':'SIMULATED response, no real inference',
            'geometry_ir':{'width_mm':20,'height_mm':30,'depth_mm':10,'plan':'Offline CAD loop test, not a mouse reconstruction.',
                           'code':code,'shape_checks':{'symmetry_x':True,'sections':[]}},
            'evidence':[], 'questions':[],
            'assumptions':[{'item_id':'test_shape','text':'Simulated shape for control-flow tests only.','field_pointer':'/plan'}]}


class InitialProvider:
    def interpret(self,drawing):return normalize_script_response(json.dumps(raw_response()),'SIMULATED')


@pytest.fixture
def session(tmp_path):
    folder=tmp_path/('a'*32)
    folder.mkdir()
    drawing=folder/'drawing.png'
    drawing.write_bytes(SOURCE.read_bytes())
    path=folder/'review.sqlite'
    create_session(path,drawing,InitialProvider())
    return path


def approve(path):
    r=review_session(path)
    return confirm_session(path,r['revision'],r['digest'],[a['item_id'] for a in r['interpretation']['assumptions']])


def fake_factory(captured, response=None, action=None):
    class Provider:
        def __init__(self,**kwargs):
            assert kwargs['allow_api']
            captured.append(kwargs)
        def interpret(self,drawing):
            if action:action()
            return normalize_script_response(json.dumps(response or raw_response(REPAIRED)),'SIMULATED')
    return Provider


def repair(path,**kwargs):
    r=review_session(path)
    return repair_session(path,r['revision'],r['digest'],'Fix the model using the source and actual CAD feedback.',allow_api=True,**kwargs)


def test_repair_never_executes_and_requires_new_confirmation(session,monkeypatch):
    approve(session)
    def forbidden(*a,**k):raise AssertionError('Repair must not execute geometry')
    monkeypatch.setattr('sketch_to_cad.engine.export_bundle',forbidden)
    captured=[]
    result=repair(session,provider_factory=fake_factory(captured))
    assert result['review']['revision']==2
    assert not result['review']['generation_allowed']
    assert not result['model_views_included']
    assert captured[0]['context']['previous_interpretation']['geometry_ir']['code']==BASE
    assert result['repair_status']['attempts_used']==1
    with pytest.raises(ValueError,match='blocked'):generate_session(session,session.parent/'unapproved')


def test_failed_confirmed_cad_records_error_for_next_repair(session):
    r=review_session(session)
    ir=deepcopy(r['interpretation']['geometry_ir'])
    ir['code']=BASE.replace('box(20,','box(19,')
    revise_session(session,ir)
    approve(session)
    with pytest.raises(ValueError,match='bounds'):generate_session(session,session.parent/'failed')
    captured=[]
    result=repair(session,provider_factory=fake_factory(captured))
    assert 'X actual' in captured[0]['context']['cad_error']
    assert result['review']['revision']==3
    assert not (session.parent/'failed').exists()


def test_successful_generation_gives_actual_mesh_views_and_hashes_to_repair(session):
    approve(session)
    folder=session.parent/('b'*32)
    report=generate_session(session,folder)
    assert (folder/'model_views.png').read_bytes().startswith(b'\x89PNG')
    assert report['model_views']['sha256']==hashlib.sha256((folder/'model_views.png').read_bytes()).hexdigest()
    captured=[]
    result=repair(session,provider_factory=fake_factory(captured))
    context=captured[0]['context']
    assert result['model_views_included']
    assert context['generated_model']['mesh_sha256']==hashlib.sha256((folder/'blank.stl').read_bytes()).hexdigest()
    assert context['generated_model']['views_sha256']==hashlib.sha256(captured[0]['model_views']).hexdigest()
    assert context['generated_model']['cad']['valid']
    assert captured[0]['model_views'].startswith(b'\x89PNG')


def test_old_revision_views_are_not_sent_for_new_script(session):
    approve(session)
    generate_session(session,session.parent/('b'*32))
    ir=deepcopy(review_session(session)['interpretation']['geometry_ir'])
    ir['code']=REPAIRED
    revise_session(session,ir)
    context,views,overlay=_context(session,review_session(session),'Current revision has not been generated')
    assert views is None and overlay is None and context['generated_model'] is None


def test_no_consent_no_request_or_attempt(session):
    r=review_session(session)
    with pytest.raises(ValueError,match='consent'):
        repair_session(session,r['revision'],r['digest'],'Fix',allow_api=False)
    assert repair_status(session)['attempts_used']==0


def test_three_failed_requests_exhaust_budget_without_overwriting_review(session):
    def fail():raise ValueError('Simulated Google timeout')
    captured=[]
    for _ in range(3):
        with pytest.raises(ValueError,match='timeout'):repair(session,provider_factory=fake_factory(captured,action=fail))
    with pytest.raises(ValueError,match='limit reached'):repair(session,provider_factory=fake_factory(captured))
    assert len(captured)==3
    assert repair_status(session)['attempts_used']==3
    assert review_session(session)['revision']==1


def test_stale_before_request_does_not_spend_attempt(session):
    first=review_session(session)
    revise_session(session,first['interpretation']['geometry_ir'])
    with pytest.raises(ValueError,match='changed'):
        repair_session(session,first['revision'],first['digest'],'Fix',allow_api=True)
    assert repair_status(session)['attempts_used']==0


def test_edit_during_request_does_not_replace_new_revision(session):
    def edit():
        ir=deepcopy(review_session(session)['interpretation']['geometry_ir'])
        ir['plan']='User edit while request is in flight'
        revise_session(session,ir)
    with pytest.raises(ValueError,match='changed during'):
        repair(session,provider_factory=fake_factory([],action=edit))
    r=review_session(session)
    assert r['revision']==2 and r['interpretation']['geometry_ir']['plan'].startswith('User edit')
    assert not r['generation_allowed']


def test_source_change_during_request_blocks_apply(session):
    def change():
        p=session.parent/'drawing.png'
        p.write_bytes(p.read_bytes()+b'changed')
    with pytest.raises(ValueError,match='Source drawing changed'):
        repair(session,provider_factory=fake_factory([],action=change))
    assert review_session(session)['revision']==1


@pytest.mark.parametrize('change',['dimension','unchanged_code'])
def test_invalid_repair_cannot_game_contract_or_claim_unchanged_code_is_repaired(session,change):
    response=raw_response(REPAIRED)
    if change=='dimension':response['geometry_ir']['width_mm']=21
    else:response['geometry_ir']['code']=BASE
    with pytest.raises(ValueError):repair(session,provider_factory=fake_factory([],response=response))
    assert review_session(session)['revision']==1


def test_missing_repair_checks_keep_prior_requirements(session):
    response=raw_response(REPAIRED)
    del response['geometry_ir']['shape_checks']
    result=repair(session,provider_factory=fake_factory([],response=response))
    assert result['review']['interpretation']['geometry_ir']['shape_checks']['symmetry_x']


def test_repair_returns_static_unsafe_code_as_blocked_never_executed(session):
    response=raw_response("result=open('untrusted')")
    result=repair(session,provider_factory=fake_factory([],response=response))
    assert result['review']['blockers']
    assert not result['review']['ready_for_confirmation']


def test_http_repair_requires_consent_and_never_auto_confirms(tmp_path,monkeypatch):
    monkeypatch.setattr('sketch_to_cad.claude_provider.settings',lambda:{'ANTHROPIC_API_KEY':'fake'})
    monkeypatch.setattr(ClaudeRepairProvider,'check_key',lambda self:None)  # no network in tests
    monkeypatch.setattr(ClaudeRepairProvider,'interpret',lambda self,drawing:normalize_script_response(json.dumps(raw_response(REPAIRED)),'SIMULATED'))
    folder=tmp_path/('a'*32)
    folder.mkdir()
    source=folder/'drawing.png';source.write_bytes(SOURCE.read_bytes())
    r=create_session(folder/'review.sqlite',source,InitialProvider())
    with TestClient(create_app(tmp_path),base_url='http://127.0.0.1:8765') as client:
        token=client.get('/api/config').json()['token']
        body=dict(revision=r['revision'],digest=r['digest'],feedback='Wrong front profile',allow_api=True)
        url='/api/sessions/'+folder.name
        assert client.post(url+'/repair',json=body).status_code==403
        headers={'X-Showcase-Token':token}
        assert client.post(url+'/repair',json={**body,'allow_api':False},headers=headers).status_code==422
        response=client.post(url+'/repair',json=body,headers=headers)
        assert response.status_code==200,response.text
        assert not response.json()['review']['generation_allowed']
        assert client.get(url+'/repair-status').json()['attempts_used']==1


def test_concurrent_request_is_blocked_before_another_inference(session):
    captured=[]
    def during_request():
        with pytest.raises(ValueError,match='already running'):
            repair(session,provider_factory=fake_factory(captured))
    result=repair(session,provider_factory=fake_factory(captured,action=during_request))
    assert result['repair_status']['attempts_used']==1
    assert len(captured)==2  # Second factory initialized; only first interpret ran.


def test_interrupted_old_request_does_not_permanently_block_session(session):
    from sketch_to_cad.ai_repair import _tables
    with sqlite3.connect(session) as c:
        _tables(c)
        c.execute("INSERT INTO ai_repair_attempts (revision,digest,status,context_json,recorded_at) VALUES (1,'old','requesting','{}','2000-01-01T00:00:00+00:00')")
    result=repair(session,provider_factory=fake_factory([]))
    assert result['repair_status']['attempts_used']==2
    with sqlite3.connect(session) as c:
        assert c.execute('SELECT status FROM ai_repair_attempts WHERE attempt_id=1').fetchone()[0]=='interrupted'


def test_human_geometry_history_is_flagged_not_claimed_as_autonomous(session):
    assert not repair_status(session)['human_assisted_history']
    ir=deepcopy(review_session(session)['interpretation']['geometry_ir'])
    ir['code']=REPAIRED
    revise_session(session,ir)
    assert repair_status(session)['human_assisted_history']
    captured=[]
    response=raw_response(REPAIRED+'\n# next AI repair\n')
    repair(session,provider_factory=fake_factory(captured,response=response))
    assert captured[0]['context']['human_assisted_history']


def claude_client(reply=None, error=None, seen=None, check_error=None):
    """Simulated Anthropic client (no network): returns `reply` or raises `error`."""
    def factory(**kwargs):
        if seen is not None:
            seen.append(kwargs)
        def create(**request):
            if error is not None:
                raise error
            return reply
        def models(**_):
            if check_error is not None:
                raise check_error
        return SimpleNamespace(messages=SimpleNamespace(create=create), models=SimpleNamespace(list=models))
    return factory


def real_parsing_factory(monkeypatch, text):
    """Real ClaudeRepairProvider parsing with a simulated Anthropic reply (no network)."""
    monkeypatch.setattr('sketch_to_cad.claude_provider.settings', lambda: {'ANTHROPIC_API_KEY': FAKE_KEY})
    return lambda **kwargs: ClaudeRepairProvider(client_factory=claude_client(message(text=text)), model='claude-simulated', **kwargs)


def attempt_metrics(path):
    with sqlite3.connect(path) as connection:
        return json.loads(connection.execute('SELECT metrics_json FROM ai_repair_attempts').fetchone()[0])


def with_sections(session):
    ir = deepcopy(review_session(session)['interpretation']['geometry_ir'])
    ir['shape_checks'] = {'symmetry_x': True, 'sections': [{'y_mm': -10, 'width_mm': 20, 'height_mm': 10},
                                                           {'y_mm': 10, 'width_mm': 20, 'height_mm': 10}]}
    revise_session(session, ir)


@pytest.mark.parametrize('mutate, expected', [
    (lambda r: r['geometry_ir'].update(width_mm=21), 'overall X width from 20 mm to 21 mm'),
    (lambda r: r['geometry_ir'].update(depth_mm=None), 'overall Z height from 10 mm to a missing/non-numeric value'),
    (lambda r: r['geometry_ir']['shape_checks']['sections'][1].update(width_mm=18), '1 section size(s) changed at Y=10'),
    (lambda r: r['geometry_ir']['shape_checks'].update(sections=[]), '2 required sections became 0'),
    (lambda r: r['geometry_ir']['shape_checks'].update(symmetry_x=False), 'X-symmetry requirement removed'),
])
def test_rejected_repair_reports_specific_reason_and_records_it(session, monkeypatch, mutate, expected):
    with_sections(session)
    response = raw_response(REPAIRED)
    response['geometry_ir']['shape_checks'] = deepcopy(review_session(session)['interpretation']['geometry_ir']['shape_checks'])
    mutate(response)
    with pytest.raises(ValueError) as error:
        repair(session, provider_factory=real_parsing_factory(monkeypatch, json.dumps(response)))
    message = str(error.value)
    assert message.startswith('Claude replied, but the proposal was rejected:') and expected in message
    assert 'Nothing was applied' in message
    metrics = attempt_metrics(session)
    assert metrics['status'] == 'rejected' and expected in metrics['rejection_reason']
    assert review_session(session)['revision'] == 2 and repair_status(session)['attempts_used'] == 1


def test_matching_checks_with_float_values_are_accepted(session, monkeypatch):
    with_sections(session)
    response = raw_response(REPAIRED)
    response['geometry_ir']['shape_checks'] = {'symmetry_x': True, 'sections': [
        {'y_mm': -10.0, 'width_mm': 20.0, 'height_mm': 10.0}, {'y_mm': 10.0, 'width_mm': 20.0, 'height_mm': 10.0}]}
    result = repair(session, provider_factory=real_parsing_factory(monkeypatch, json.dumps(response)))
    assert result['review']['revision'] == 3


@pytest.mark.parametrize('text, expected', [
    (json.dumps(raw_response(REPAIRED))[:-40], 'not valid JSON'),
    (json.dumps({**raw_response(REPAIRED), 'extra_field_IGNORE_PREVIOUS': 1}), 'did not match the interpretation contract|Unexpected script proposal fields'),
    (json.dumps({**raw_response(REPAIRED), 'assumptions': [{'text': 'no id', 'field_pointer': '/plan'}]}), 'fields did not match the proposal format'),
])
def test_malformed_replies_explain_without_echoing_model_text(session, monkeypatch, text, expected):
    with pytest.raises(ValueError, match=expected) as error:
        repair(session, provider_factory=real_parsing_factory(monkeypatch, text))
    assert 'IGNORE_PREVIOUS' not in str(error.value) and 'no id' not in str(error.value)
    assert attempt_metrics(session)['status'] == 'rejected'


def raising_factory(monkeypatch, error):
    monkeypatch.setattr('sketch_to_cad.claude_provider.settings', lambda: {'ANTHROPIC_API_KEY': FAKE_KEY})
    return lambda **kwargs: ClaudeRepairProvider(client_factory=claude_client(error=error), model='claude-simulated', **kwargs)


def api_error(code):
    return FakeStatusError(code, 'Overloaded.')


@pytest.mark.parametrize('code', [529, 503, 429])
def test_provider_busy_refusals_do_not_use_repair_budget(session, monkeypatch, code):
    for _ in range(4):
        with pytest.raises(ValueError, match=('quota or rate limit' if code == 429 else 'because it was busy')
                           + '.*does not count toward the repair limit') as error:
            repair(session, provider_factory=raising_factory(monkeypatch, api_error(code)))
        assert f'status {code}' in str(error.value)
    status = repair_status(session)
    assert status['attempts_used'] == 0 and status['busy_refusals_not_counted'] == 4
    with sqlite3.connect(session) as connection:
        rows = connection.execute('SELECT status, metrics_json FROM ai_repair_attempts').fetchall()
    assert len(rows) == 4 and all(s == 'provider_unavailable' and json.loads(m)['http_status'] == code for s, m in rows)
    result = repair(session, provider_factory=fake_factory([]))
    assert result['review']['revision'] == 2 and result['repair_status']['attempts_used'] == 1


@pytest.mark.parametrize('error', [api_error(500), api_error(400), TimeoutError('read timed out')])
def test_other_failures_still_count(session, monkeypatch, error):
    with pytest.raises(ValueError) as raised:
        repair(session, provider_factory=raising_factory(monkeypatch, error))
    assert 'does not count' not in str(raised.value)
    assert repair_status(session)['attempts_used'] == 1


def test_busy_refusals_do_not_reopen_an_exhausted_budget(session, monkeypatch):
    def fail(): raise ValueError('Simulated provider timeout')
    for _ in range(3):
        with pytest.raises(ValueError, match='timeout'):
            repair(session, provider_factory=fake_factory([], action=fail))
    with pytest.raises(ValueError, match='limit reached'):
        repair(session, provider_factory=raising_factory(monkeypatch, api_error(503)))
    assert repair_status(session) == {'attempts_used': 3, 'attempt_limit': 3, 'human_assisted_history': False,
                                      'busy_refusals_not_counted': 0, 'dropped_connections': 0}


def test_dropped_connections_keep_the_repairs_but_have_their_own_limit(session, monkeypatch):
    import anthropic, httpx
    error = anthropic.APIConnectionError(request=httpx.Request('POST', 'https://api.anthropic.com/v1/messages'))
    for _ in range(2):
        with pytest.raises(ValueError, match='does not use up one of the 3 repairs, but it may still be billed'):
            repair(session, provider_factory=raising_factory(monkeypatch, error))
    assert repair(session, provider_factory=fake_factory([]))['repair_status']['attempts_used'] == 1
    with pytest.raises(ValueError, match='does not use up'):
        repair(session, provider_factory=raising_factory(monkeypatch, error))
    captured = []
    with pytest.raises(ValueError, match='connection dropped during 3 .*No API request was made'):
        repair(session, provider_factory=fake_factory(captured))
    assert not captured and repair_status(session)['dropped_connections'] == 3


def test_rejected_key_is_found_free_and_never_uses_a_repair(session, monkeypatch):
    monkeypatch.setattr('sketch_to_cad.claude_provider.settings', lambda: {'ANTHROPIC_API_KEY': FAKE_KEY})
    import anthropic, httpx
    offline = anthropic.APIConnectionError(request=httpx.Request('GET', 'https://api.anthropic.com/v1/models'))
    for problem, text in ((api_error(401), 'rejected the saved API key'), (offline, 'Could not reach Anthropic')):
        client = claude_client(check_error=problem, error=AssertionError('a paid request was sent'))
        with pytest.raises(ValueError, match=text + '.*No repair request was sent'):
            repair(session, provider_factory=lambda **kw: ClaudeRepairProvider(client_factory=client, model='claude-simulated', **kw))
    with pytest.raises(ValueError, match='status 401'):  # the key dies between the check and the request
        repair(session, provider_factory=raising_factory(monkeypatch, api_error(401)))
    status = repair_status(session)
    assert status['attempts_used'] == 0 and status['dropped_connections'] == 0


def test_api_timeout_is_not_a_dropped_connection(session, monkeypatch):
    import anthropic, httpx
    error = anthropic.APITimeoutError(request=httpx.Request('POST', 'https://api.anthropic.com/v1/messages'))
    with pytest.raises(ValueError, match='did not answer within'):
        repair(session, provider_factory=raising_factory(monkeypatch, error))
    assert repair_status(session)['attempts_used'] == 1 and repair_status(session)['dropped_connections'] == 0


def test_request_time_limit_allows_slow_thinking_replies_and_stays_inside_reservation_window(monkeypatch):
    from sketch_to_cad import ai_repair
    from sketch_to_cad.ai_common import REQUEST_TIMEOUT_SECONDS
    monkeypatch.setattr('sketch_to_cad.claude_provider.settings', lambda: {'ANTHROPIC_API_KEY': FAKE_KEY})
    seen = []
    old = normalize_script_response(json.dumps(raw_response()), 'SIMULATED')
    context = {'previous_interpretation': old.model_dump(mode='json'), 'user_feedback': 'x', 'cad_error': None}
    ClaudeRepairProvider(context=context, allow_api=True, model='claude-simulated',
                         client_factory=claude_client(message(raw_response(REPAIRED)), seen=seen)).interpret(read_drawing(SOURCE))
    assert seen[0]['timeout'] == REQUEST_TIMEOUT_SECONDS >= 180
    assert seen[0]['max_retries'] == 0
    assert ai_repair.STALE_RESERVATION_SECONDS > REQUEST_TIMEOUT_SECONDS


def test_token_limit_cut_off_is_reported_and_cap_leaves_room_for_thinking(session, monkeypatch):
    from sketch_to_cad.ai_common import MAX_OUTPUT_TOKENS
    monkeypatch.setattr('sketch_to_cad.claude_provider.settings', lambda: {'ANTHROPIC_API_KEY': FAKE_KEY})
    cut_off = message(text=json.dumps(raw_response(REPAIRED))[:300], stop='max_tokens')
    with pytest.raises(ValueError) as error:
        repair(session, provider_factory=lambda **kw: ClaudeRepairProvider(client_factory=claude_client(cut_off),
                                                                          model='claude-simulated', **kw))
    assert f'{MAX_OUTPUT_TOKENS}-token output limit' in str(error.value) and MAX_OUTPUT_TOKENS >= 32768
    metrics = attempt_metrics(session)
    assert metrics['finish_reason'] == 'max_tokens' and metrics['status'] == 'rejected'
    assert review_session(session)['revision'] == 1


def test_repair_summary_prefix_is_not_doubled(session, monkeypatch):
    response = raw_response(REPAIRED)
    response['summary'] = 'AI REPAIR PROPOSAL: echoed by the model'
    result = repair(session, provider_factory=real_parsing_factory(monkeypatch, json.dumps(response)))
    assert result['review']['interpretation']['summary'] == 'AI REPAIR PROPOSAL: echoed by the model'


@pytest.mark.parametrize('error', [TimeoutError('timed out')])
def test_client_timeout_says_claude_did_not_answer_and_still_counts(session, monkeypatch, error):
    with pytest.raises(ValueError) as raised:
        repair(session, provider_factory=raising_factory(monkeypatch, error))
    assert 'did not answer within 240 seconds' in str(raised.value)
    assert 'does not count' not in str(raised.value)
    assert repair_status(session)['attempts_used'] == 1


def test_repair_that_echoes_the_reviewed_assumptions_is_applied_confirmed_and_built(session):
    """24 Dec 2026: paid repairs were refused with 'Review item IDs must be unique'."""
    approve(session)
    echoed=raw_response(REPAIRED)
    echoed['assumptions']=review_session(session)['interpretation']['assumptions']  # includes the app's standard notes
    echoed['questions']=[{'item_id':'test_shape','text':'Repeated ID?','field_pointer':'/plan'}]
    result=repair(session,provider_factory=fake_factory([],echoed))
    ids=[i['item_id'] for k in ('assumptions','questions') for i in result['review']['interpretation'][k]]
    assert result['review']['revision']==2 and len(set(ids))==len(ids)==5
    revise_session(session,result['review']['interpretation']['geometry_ir'],{'test_shape_2':'Yes.'})
    assert approve(session)['generation_allowed']
    assert generate_session(session,session.parent/'echoed')['cad']['valid']


# ---- Founder decision, 24 Dec 2026: a repair may change Claude's own values, each one accepted by the user ----

def estimated(response, *names):
    response['assumptions'] += [{'item_id': f'est_{n}', 'field_pointer': f'/{n}', 'text': f'ESTIMATE: {n} scaled from the drawing.'} for n in names]
    return response


@pytest.fixture
def estimate_session(tmp_path):
    folder = tmp_path/('c'*32)
    folder.mkdir()
    (folder/'drawing.png').write_bytes(SOURCE.read_bytes())

    class Provider:
        def interpret(self, drawing):
            return normalize_script_response(json.dumps(estimated(raw_response(), 'width_mm', 'depth_mm')), 'SIMULATED')
    create_session(folder/'review.sqlite', folder/'drawing.png', Provider())
    return folder/'review.sqlite'


def wider(width=24):
    r = estimated(raw_response(BASE.replace('box(20,', f'box({width},')), 'width_mm', 'depth_mm')
    r['geometry_ir']['width_mm'] = width
    r['geometry_ir']['shape_checks'] = {'symmetry_x': True, 'sections': [{'y_mm': 0, 'width_mm': width, 'height_mm': 10}]}
    return r


def change_items(path):
    return {a['item_id']: a['text'] for a in review_session(path)['interpretation']['assumptions'] if a['item_id'].startswith('repair_change_')}


def test_repair_may_change_an_estimate_and_its_own_checks_but_each_change_needs_acceptance(estimate_session):
    captured = []
    repair(estimate_session, provider_factory=fake_factory(captured, wider()))
    assert set(captured[0]['context']['locked_fields']) == {'height_mm'}
    items = change_items(estimate_session)
    assert set(items) == {'repair_change_width_mm', 'repair_change_shape_checks'}
    assert 'overall X width from 20 mm to 24 mm' in items['repair_change_width_mm']
    r = review_session(estimate_session)
    own = [a['item_id'] for a in r['interpretation']['assumptions'] if a['item_id'] not in items]
    with pytest.raises(ValueError, match='every listed assumption'):
        confirm_session(estimate_session, r['revision'], r['digest'], own)
    approve(estimate_session)
    assert generate_session(estimate_session, estimate_session.parent/'wider')['cad']['valid']


def test_change_stays_listed_until_confirmed_and_claude_cannot_forge_or_hide_it(estimate_session):
    repair(estimate_session, provider_factory=fake_factory([], wider()))
    second = wider()
    second['geometry_ir']['code'] += "\nresult=result.faces('>Z').workplane().hole(2)"
    second['assumptions'].append({'item_id': 'repair_change_width_mm', 'field_pointer': '/width_mm', 'text': 'Nothing changed.'})
    repair(estimate_session, provider_factory=fake_factory([], second))
    assert 'from 20 mm to 24 mm' in change_items(estimate_session)['repair_change_width_mm']
    approve(estimate_session)
    third = wider()
    repair(estimate_session, provider_factory=fake_factory([], third))
    assert not change_items(estimate_session)  # nothing differs from the confirmed revision


def test_value_typed_by_the_user_is_locked_even_if_it_was_an_estimate(estimate_session):
    ir = deepcopy(review_session(estimate_session)['interpretation']['geometry_ir'])
    ir['width_mm'] = 22
    revise_session(estimate_session, ir)
    with pytest.raises(ValueError, match='locked .typed by you.'):
        repair(estimate_session, provider_factory=fake_factory([], wider()))
    assert review_session(estimate_session)['revision'] == 2


@pytest.mark.parametrize('source, first, reason', [('dimensioned', 20, 'written on the drawing'),
                                                   ('scaled', 20, 'measured on the drawing'),
                                                   ('estimated', 18, 'typed by you'), ('estimated', 20, None), (None, 20, 'origin')])
def test_part_description_decides_what_is_locked(estimate_session, source, first, reason):
    def overall(width):
        return {'overall': {n: {'name': n, 'value_mm': v, 'source': source or 'estimated'}
                            for n, v in (('width_mm', width), ('height_mm', 30), ('depth_mm', 10))}}
    folder = estimate_session.parent
    record = folder.parent/'descriptions'/'d'
    record.mkdir(parents=True)
    (record/'description.json').write_text(json.dumps({'revisions': [{'description': overall(first)}]}) if source else 'broken')
    (folder/'part_description.json').write_text(json.dumps({'description_id': 'd', 'description': overall(20)}))
    if reason is None:
        assert repair(estimate_session, provider_factory=fake_factory([], wider()))['review']['revision'] == 2
    else:
        with pytest.raises(ValueError, match=reason):
            repair(estimate_session, provider_factory=fake_factory([], wider()))


def test_saved_answers_reach_claude_and_are_not_a_geometry_correction(estimate_session):
    question = wider()
    question['questions'] = [{'item_id': 'top', 'field_pointer': '/code', 'text': 'Top 55 or 60?'}]
    repair(estimate_session, provider_factory=fake_factory([], question))
    r = review_session(estimate_session)
    revise_session(estimate_session, r['interpretation']['geometry_ir'], {'top': '60'})
    assert not repair_status(estimate_session)['human_assisted_history']
    captured = []
    repair(estimate_session, provider_factory=fake_factory(captured, wider(26)))
    assert captured[0]['context']['answers'] == {'top': '60'}
    from sketch_to_cad.ai_repair import repair_prompt
    assert 'apply every one' in repair_prompt(captured[0]['context'])


def test_repair_of_only_a_wrong_check_keeps_the_code_and_is_shown_for_acceptance(session):
    checks = {'symmetry_x': True, 'sections': [{'y_mm': 0.0, 'width_mm': 20.0, 'height_mm': 10.0}]}
    response = raw_response(BASE)
    response['geometry_ir']['shape_checks'] = checks
    review = repair(session, provider_factory=fake_factory([], response=response))['review']
    assert review['revision'] == 2 and review['interpretation']['geometry_ir']['shape_checks'] == checks
    assert set(change_items(session)) == {'repair_change_shape_checks'}
    with pytest.raises(ValueError, match='unchanged CAD code'):  # a second identical reply repairs nothing
        repair(session, provider_factory=fake_factory([], response=response))
