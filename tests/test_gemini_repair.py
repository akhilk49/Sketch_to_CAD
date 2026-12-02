"""Offline control-flow tests, not evidence of Gemini's visual/CAD accuracy."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.gemini_repair import GeminiRepairProvider, repair_session, repair_status, _context
from sketch_to_cad.gemini_script_provider import normalize_script_response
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
    context,views=_context(session,review_session(session),'Current revision has not been generated')
    assert views is None and context['generated_model'] is None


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


@pytest.mark.parametrize('change',['dimension','shape_checks','unchanged_code'])
def test_invalid_repair_cannot_game_contract_or_claim_unchanged_code_is_repaired(session,change):
    response=raw_response(REPAIRED)
    if change=='dimension':response['geometry_ir']['width_mm']=21
    elif change=='shape_checks':response['geometry_ir']['shape_checks']['symmetry_x']=False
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


def test_gemini_repair_client_sends_source_and_actual_view_images(monkeypatch):
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings',lambda:{'GEMINI_API_KEY':'test-secret'})
    old=normalize_script_response(json.dumps(raw_response()),'SIMULATED')
    context={'previous_interpretation':old.model_dump(mode='json'),'user_feedback':'Wrong silhouette','cad_error':'bounds error'}
    calls=[]
    class Client:
        def __init__(self,**kwargs):
            assert kwargs['http_options'].retry_options.attempts==1
            self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(text=json.dumps(raw_response(REPAIRED)))
    # Opaque PNG bytes here test request construction, not model-image decoding.
    provider=GeminiRepairProvider(context=context,model_views=b'\x89PNGfake-projection',allow_api=True,client_factory=Client,model='SIMULATED')
    result=provider.interpret(read_drawing(SOURCE))
    assert len(calls)==1
    parts=calls[0]['contents']
    assert parts[0].inline_data.data==SOURCE.read_bytes()
    assert parts[1].inline_data.data==b'\x89PNGfake-projection'
    assert 'ACTUAL PREVIOUS CAD, NOT the target' in parts[2]
    assert 'test-secret' not in parts[2]
    assert result.provider=='gemini-script-repair:SIMULATED'
    assert result.evidence[-1].source=='cad_validation'


def test_http_repair_requires_consent_and_never_auto_confirms(tmp_path,monkeypatch):
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings',lambda:{'GEMINI_API_KEY':'fake'})
    monkeypatch.setattr(GeminiRepairProvider,'interpret',lambda self,drawing:normalize_script_response(json.dumps(raw_response(REPAIRED)),'SIMULATED'))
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
    from sketch_to_cad.gemini_repair import _tables
    with sqlite3.connect(session) as c:
        _tables(c)
        c.execute("INSERT INTO ai_repair_attempts (revision,digest,status,context_json,recorded_at) VALUES (1,'old','requesting','{}','2000-01-01T00:00:00+00:00')")
    result=repair(session,provider_factory=fake_factory([]))
    assert result['repair_status']['attempts_used']==2
    with sqlite3.connect(session) as c:
        assert c.execute('SELECT status FROM ai_repair_attempts WHERE attempt_id=1').fetchone()[0]=='interrupted'


def test_sdk_metrics_include_only_known_counts_and_no_credentials(monkeypatch):
    from sketch_to_cad.gemini_script_provider import GeminiScriptProvider
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings',lambda:{'GEMINI_API_KEY':'test-secret'})
    class Client:
        def __init__(self,**kwargs):self.models=self
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def generate_content(self,**kwargs):
            return SimpleNamespace(text=json.dumps(raw_response()),usage_metadata=SimpleNamespace(
                prompt_token_count=123,candidates_token_count=456,total_token_count=579,private_header='test-secret'))
    provider=GeminiScriptProvider(allow_api=True,client_factory=Client,model='SIMULATED')
    provider.interpret(read_drawing(SOURCE))
    assert provider.last_request_metrics['total_token_count']==579
    assert provider.last_request_metrics['elapsed_seconds']>=0
    assert 'test-secret' not in json.dumps(provider.last_request_metrics)
    assert 'private_header' not in provider.last_request_metrics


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


def real_parsing_factory(monkeypatch, text):
    """Real GeminiRepairProvider parsing with a simulated Google reply (no network)."""
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings', lambda: {'GEMINI_API_KEY': 'fake'})

    class Client:
        def __init__(self, **kwargs): self.models = self
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def generate_content(self, **kwargs): return SimpleNamespace(text=text)

    return lambda **kwargs: GeminiRepairProvider(client_factory=Client, model='SIMULATED', **kwargs)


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
    (lambda r: r['geometry_ir']['shape_checks'].update(symmetry_x=False), 'X-symmetry requirement changed'),
])
def test_rejected_repair_reports_specific_reason_and_records_it(session, monkeypatch, mutate, expected):
    with_sections(session)
    response = raw_response(REPAIRED)
    response['geometry_ir']['shape_checks'] = deepcopy(review_session(session)['interpretation']['geometry_ir']['shape_checks'])
    mutate(response)
    with pytest.raises(ValueError) as error:
        repair(session, provider_factory=real_parsing_factory(monkeypatch, json.dumps(response)))
    message = str(error.value)
    assert message.startswith('Gemini replied, but the proposal was rejected:') and expected in message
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
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings', lambda: {'GEMINI_API_KEY': 'fake'})

    class Client:
        def __init__(self, **kwargs): self.models = self
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def generate_content(self, **kwargs): raise error

    return lambda **kwargs: GeminiRepairProvider(client_factory=Client, model='SIMULATED', **kwargs)


def google_error(code):
    from google.genai import errors
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {'error': {'code': code, 'message': 'This model is currently experiencing high demand.',
                                'status': 'UNAVAILABLE'}})


@pytest.mark.parametrize('code', [503, 429])
def test_google_busy_refusals_do_not_use_repair_budget(session, monkeypatch, code):
    for _ in range(4):
        with pytest.raises(ValueError, match=('quota or rate limit' if code == 429 else 'because it was busy')
                           + '.*does not count toward the repair limit') as error:
            repair(session, provider_factory=raising_factory(monkeypatch, google_error(code)))
        assert f'status {code}' in str(error.value)
    status = repair_status(session)
    assert status['attempts_used'] == 0 and status['busy_refusals_not_counted'] == 4
    with sqlite3.connect(session) as connection:
        rows = connection.execute('SELECT status, metrics_json FROM ai_repair_attempts').fetchall()
    assert len(rows) == 4 and all(s == 'provider_unavailable' and json.loads(m)['http_status'] == code for s, m in rows)
    result = repair(session, provider_factory=fake_factory([]))
    assert result['review']['revision'] == 2 and result['repair_status']['attempts_used'] == 1


@pytest.mark.parametrize('error', [google_error(500), google_error(400), TimeoutError('read timed out')])
def test_other_failures_still_count(session, monkeypatch, error):
    with pytest.raises(ValueError) as raised:
        repair(session, provider_factory=raising_factory(monkeypatch, error))
    assert 'does not count' not in str(raised.value)
    assert repair_status(session)['attempts_used'] == 1


def test_busy_refusals_do_not_reopen_an_exhausted_budget(session, monkeypatch):
    def fail(): raise ValueError('Simulated Google timeout')
    for _ in range(3):
        with pytest.raises(ValueError, match='timeout'):
            repair(session, provider_factory=fake_factory([], action=fail))
    with pytest.raises(ValueError, match='limit reached'):
        repair(session, provider_factory=raising_factory(monkeypatch, google_error(503)))
    assert repair_status(session) == {'attempts_used': 3, 'attempt_limit': 3, 'human_assisted_history': False,
                                      'busy_refusals_not_counted': 0}


def test_request_time_limit_allows_slow_thinking_replies_and_stays_inside_reservation_window(monkeypatch):
    from sketch_to_cad import gemini_repair
    from sketch_to_cad.gemini_provider import REQUEST_TIMEOUT_SECONDS
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings', lambda: {'GEMINI_API_KEY': 'fake'})
    seen = []

    class Client:
        def __init__(self, **kwargs):
            seen.append(kwargs['http_options'])
            self.models = self
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def generate_content(self, **kwargs): return SimpleNamespace(text=json.dumps(raw_response(REPAIRED)))

    old = normalize_script_response(json.dumps(raw_response()), 'SIMULATED')
    context = {'previous_interpretation': old.model_dump(mode='json'), 'user_feedback': 'x', 'cad_error': None}
    GeminiRepairProvider(context=context, allow_api=True, client_factory=Client, model='SIMULATED').interpret(read_drawing(SOURCE))
    assert seen[0].timeout == REQUEST_TIMEOUT_SECONDS * 1000 >= 180_000
    assert seen[0].retry_options.attempts == 1
    assert gemini_repair.STALE_RESERVATION_SECONDS > REQUEST_TIMEOUT_SECONDS


def test_token_limit_cut_off_is_reported_and_cap_leaves_room_for_thinking(session, monkeypatch):
    from google.genai import types
    from sketch_to_cad.gemini_provider import MAX_OUTPUT_TOKENS
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings', lambda: {'GEMINI_API_KEY': 'fake'})
    configs = []

    class Client:
        def __init__(self, **kwargs): self.models = self
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def generate_content(self, **kwargs):
            configs.append(kwargs['config'])
            return SimpleNamespace(text=json.dumps(raw_response(REPAIRED))[:300],
                                   candidates=[SimpleNamespace(finish_reason=types.FinishReason.MAX_TOKENS)],
                                   usage_metadata=SimpleNamespace(thoughts_token_count=11060, candidates_token_count=922))

    with pytest.raises(ValueError) as error:
        repair(session, provider_factory=lambda **kw: GeminiRepairProvider(client_factory=Client, model='SIMULATED', **kw))
    assert f'{MAX_OUTPUT_TOKENS}-token output limit' in str(error.value)
    assert '11060 thinking + 922 answer tokens' in str(error.value)
    assert configs[0].max_output_tokens == MAX_OUTPUT_TOKENS >= 32768
    metrics = attempt_metrics(session)
    assert metrics['finish_reason'] == 'MAX_TOKENS' and metrics['status'] == 'rejected'
    assert review_session(session)['revision'] == 1


def test_repair_summary_prefix_is_not_doubled(session, monkeypatch):
    response = raw_response(REPAIRED)
    response['summary'] = 'AI REPAIR PROPOSAL: echoed by the model'
    result = repair(session, provider_factory=real_parsing_factory(monkeypatch, json.dumps(response)))
    assert result['review']['interpretation']['summary'] == 'AI REPAIR PROPOSAL: echoed by the model'


@pytest.mark.parametrize('model, expected', [('gemini-3.6-flash', 'LOW'), ('gemini-2.5-flash', None), ('SIMULATED', None)])
def test_repairs_request_low_thinking_only_on_gemini_3(model, expected, monkeypatch):
    from sketch_to_cad.gemini_provider import GeminiProvider
    monkeypatch.setattr('sketch_to_cad.gemini_provider.settings', lambda: {'GEMINI_API_KEY': 'fake'})
    configs = []

    class Client:
        def __init__(self, **kwargs): self.models = self
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def generate_content(self, **kwargs):
            configs.append(kwargs['config'])
            return SimpleNamespace(text=json.dumps(raw_response(REPAIRED)))

    old = normalize_script_response(json.dumps(raw_response()), 'SIMULATED')
    context = {'previous_interpretation': old.model_dump(mode='json'), 'user_feedback': 'x', 'cad_error': None}
    GeminiRepairProvider(context=context, allow_api=True, client_factory=Client, model=model).interpret(read_drawing(SOURCE))
    level = configs[0].thinking_config.thinking_level.name if configs[0].thinking_config else None
    assert level == expected
    assert GeminiProvider(allow_api=True, model=model).thinking_config() is None  # initial analysis unchanged


@pytest.mark.parametrize('error', [__import__('httpx').ReadTimeout('timed out'), TimeoutError('timed out')])
def test_client_timeout_says_google_did_not_answer_and_still_counts(session, monkeypatch, error):
    with pytest.raises(ValueError) as raised:
        repair(session, provider_factory=raising_factory(monkeypatch, error))
    assert 'did not answer within 240 seconds' in str(raised.value)
    assert 'does not count' not in str(raised.value)
    assert repair_status(session)['attempts_used'] == 1
