import json
from pathlib import Path

import cadquery as cq
import pytest
from pydantic import ValidationError

from sketch_to_cad.engine import export_bundle
from sketch_to_cad.ir import parse_spec
from sketch_to_cad.script_validation import validate_script_shape
from sketch_to_cad.interpretation import Interpretation, ReviewItem
from sketch_to_cad.review_workflow import create_session, revise_session, confirm_session, generate_session

ROOT=Path(__file__).resolve().parents[1]


def proposal_data():
    return json.loads((ROOT/'examples/scripting/visual_proposals/mouse_silhouette_v4.json').read_text())


@pytest.fixture(scope='module')
def rebuilt(tmp_path_factory):
    spec=parse_spec(json.dumps(proposal_data()))
    folder=tmp_path_factory.mktemp('visual')/'rebuild'
    report=export_bundle(spec,folder)
    return spec,report,cq.importers.importStep(str(folder/'blank.step')).val()


def test_rebuilt_mouse_has_checked_symmetry_sections_and_exports(rebuilt):
    spec,report,shape=rebuilt
    assert report['cad']['symmetry_x']['verified']
    assert report['cad']['symmetry_x']['one_sided_difference_mm3'] < .001
    assert len(report['cad']['reviewed_sections'])==5
    assert all(s['verified'] for s in report['step_round_trip']['reviewed_sections'])
    assert report['stl']['closed_consistently_oriented']
    assert report['cad']['dimensions_mm']==pytest.approx([65,120,40],abs=.05)
    assert report['cad']['drawing_fidelity']=='requires human inspection'
    assert '22 mm' in spec.plan and 'cosmetic' in spec.plan


def test_section_check_rejects_wrong_profile_even_when_bounds_pass(rebuilt):
    spec,_,shape=rebuilt
    data=proposal_data()
    data['shape_checks']['sections'][0]['height_mm']=15
    with pytest.raises(ValueError,match='section dimensions'):
        validate_script_shape(shape,parse_spec(json.dumps(data)))


def test_symmetry_check_catches_previous_approved_but_visually_bad_shape(tmp_path):
    data=json.loads((ROOT/'examples/scripting/regressions/mouse_wheel_bounds_corrected_v4.json').read_text())
    spec=parse_spec(json.dumps(data))
    folder=tmp_path/'old_shape'
    export_bundle(spec,folder)
    shape=cq.importers.importStep(str(folder/'blank.step')).val()
    assert validate_script_shape(shape,spec)['valid']
    data['shape_checks']={'symmetry_x':True}
    with pytest.raises(ValueError,match='asymmetric shape'):
        validate_script_shape(shape,parse_spec(json.dumps(data)))


@pytest.mark.parametrize('checks',[
    {'symmetry_x':'yes'}, {'unexpected':True},
    {'sections':[{'y_mm':0,'width_mm':0,'height_mm':2}]},
    {'sections':[{'y_mm':float('inf'),'width_mm':5,'height_mm':2}]},
    {'sections':[{'y_mm':0,'width_mm':5,'height_mm':2}]*17},
])
def test_optional_shape_checks_are_strict_and_bounded(checks):
    data=proposal_data()
    data['shape_checks']=checks
    with pytest.raises(ValidationError):parse_spec(json.dumps(data))


def test_replaced_design_assumptions_remain_revision_bound(tmp_path):
    class Provider:
        def interpret(self,drawing):
            return Interpretation(provider='design:test',summary='Test old wheel assumption',geometry_ir=proposal_data(),
                                  evidence=[],questions=[],assumptions=[ReviewItem(item_id='old',text='Old wheel is 14 mm',field_pointer='/plan')])
    path=tmp_path/'review.sqlite'
    first=create_session(path,ROOT/'examples/drawings/computer_mouse_concept.png',Provider())
    confirm_session(path,first['revision'],first['digest'],['old'])
    new=revise_session(path,proposal_data(),replacement_assumptions=[ReviewItem(item_id='new',text='Proposed wheel 22 mm; inspect silhouette',field_pointer='/plan')],correction_note='New shape proposal; not accepted automatically.')
    assert not new['generation_allowed']
    assert [a['item_id'] for a in new['interpretation']['assumptions']]==['new','correction_revision_2']
    with pytest.raises(ValueError,match='changed'):confirm_session(path,first['revision'],first['digest'],['old'])
    with pytest.raises(ValueError,match='blocked'):generate_session(path,tmp_path/'unapproved')


def test_unknown_replacement_assumption_fields_rejected_without_mutation(tmp_path):
    with pytest.raises(ValidationError):
        revise_session(tmp_path/'absent.sqlite',proposal_data(),replacement_assumptions=[{'item_id':'bad','text':'bad','field_pointer':'/plan','approved':True}])
