"""Course-aligned rider guidance, figures, and Streamlit action boundaries."""
import json
from io import StringIO
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from pages_vibe.tabs import _charts, tab_optimization
from pages_vibe.tabs._pacing import build_pacing_story
from pages_vibe.tabs.state import RIDER_DEFAULTS


def _results(variable_time=570.0):
    points = pd.DataFrame({
        'cumulative_distance': np.arange(9) * 100.0,
        'power': [300, 300, 300, 180, 180, 240, 240, 300, 300],
        'gradient': [0.05, 0.05, 0.05, -0.04, -0.04, 0, 0, 0.05, 0.05],
        'segment_index': [7, 7, 7, 8, 8, 9, 9, 7, 7],
        'w_remaining': [20000, 19000, 18000, 18500, 19000, 19200, 19300, 18300, 17300],
        'altitude': [0, 5, 10, 6, 2, 2, 2, 7, 12],
        'lat': 40 + np.arange(9) * 0.001,
        'lon': -73 + np.arange(9) * 0.001,
        'time': np.full(9, 10.0),
        'cumulative_time': np.arange(9) * 10.0,
    })
    constant = points.copy(deep=True)
    constant['power'] = 250.0
    return {
        'constant': {
            'detailed': constant, 'detailed_time': 600.0, 'power': 250.0,
            'results_df': pd.DataFrame({'target_power': [250.0]}),
        },
        'variable': {
            'detailed': points, 'detailed_time': variable_time,
            'results_df': pd.DataFrame({'target_power': [300.0, 180.0, 240.0]}),
        },
    }


def test_recurring_terrain_produces_individual_intervals_and_real_recovery():
    results = _results()
    original = results['variable']['detailed'].copy(deep=True)
    story = build_pacing_story(results, RIDER_DEFAULTS)

    assert [(run.start_m, run.end_m) for run in story.runs] == [
        (0, 200), (200, 400), (400, 600), (600, 800),
    ]
    assert [run.band for run in story.runs] == ['climb', 'descent', 'flat', 'climb']
    assert len(story.moments) == 3
    assert story.moments[0].end_m == 200  # Not the merged recurring climb at 800 m.
    assert 'rebuilds' in story.moments[1].advice
    assert '30.0 seconds faster' in story.comparison
    pd.testing.assert_frame_equal(original, results['variable']['detailed'])


@pytest.mark.parametrize(
    ('variable_time', 'strategy', 'expected'),
    [(630, 'constant', '30.0 seconds slower'),
     (600, 'constant', 'Less than 1 second'),
     (599.8, 'variable', 'Less than 1 second')],
)
def test_recommendation_does_not_invent_savings(variable_time, strategy, expected):
    story = build_pacing_story(_results(variable_time), RIDER_DEFAULTS)
    assert story.strategy == strategy
    assert expected in story.comparison
    if strategy == 'constant':
        assert all('Hold the constant-power' in m.advice for m in story.moments)


def test_flat_course_does_not_invent_climbs_or_recovery_when_reserve_is_full():
    results = _results()
    points = results['variable']['detailed']
    points['power'] = 240.0
    points['gradient'] = 0.001  # Decimal simulation grade: 0.1%, not 0.001%.
    points['segment_index'] = 0
    points['w_remaining'] = 20000.0
    story = build_pacing_story(results, RIDER_DEFAULTS)

    assert len(story.moments) == 1
    assert story.moments[0].grade_pct == pytest.approx(0.1)
    assert story.moments[0].band == 'flat'
    assert 'rebuild' not in story.moments[0].advice
    assert 'climb' not in story.headline.lower()
    assert 'rhythm' in story.headline


@pytest.mark.parametrize('bad_column', ['gradient', 'power', 'cumulative_distance'])
def test_invalid_simulation_is_reported_instead_of_generating_guidance(bad_column):
    results = _results()
    results['variable']['detailed'].loc[3, bad_column] = np.nan
    with pytest.raises(ValueError, match='finite'):
        build_pacing_story(results, RIDER_DEFAULTS)


def test_map_and_profile_use_the_same_interval_and_numbered_moments():
    story = build_pacing_story(_results(), RIDER_DEFAULTS)
    figure = _charts.build_pacing_map(story, selected=1)
    selected = next(trace for trace in figure.data if trace.name.startswith('Selected:'))
    assert list(selected.customdata) == [0.2, 0.3, 0.4]
    assert list(selected.lat) == list(story.points['lat'].iloc[2:5])
    assert figure.layout.map.style == 'open-street-map'
    assert [t.text[0] for t in figure.data if t.name[:1].isdigit()] == ['1', '2', '3']

    profile = _charts.build_pacing_profile(story, selected=1)
    assert [(s.x0, s.x1) for s in profile.layout.shapes if s.type == 'rect'] == [
        (0.2, 0.4), (0.2, 0.4),
    ]
    assert profile.data[0].line.shape == 'vh'
    assert profile.layout.yaxis.title.text == 'Power (W)'
    assert profile.layout.yaxis2.title.text == 'Elevation (m)'
    assert any('CP 250 W' in annotation.text for annotation in profile.layout.annotations)


def test_virtual_and_missing_gps_do_not_imply_a_real_world_location():
    story = build_pacing_story(_results(), RIDER_DEFAULTS)
    schematic = _charts.build_pacing_map(story, 0, is_virtual=True)
    assert {trace.type for trace in schematic.data} == {'scatter'}
    assert schematic.layout.yaxis.scaleanchor == 'x'

    results = _results()
    results['variable']['detailed'] = results['variable']['detailed'].drop(
        columns=['lat', 'lon'])
    story = build_pacing_story(results, RIDER_DEFAULTS)
    assert _charts.build_pacing_map(story, 0) is None
    assert _charts.build_pacing_profile(story, 0).data


def test_short_climb_is_not_crowded_out_by_other_terrain_bands():
    results = _results()
    points = results['variable']['detailed']
    points['segment_index'] = np.arange(len(points))
    points['gradient'] = [-0.08, -0.08, -0.08, -0.04, -0.04, 0, 0, 0.05, 0.07]
    story = build_pacing_story(results, RIDER_DEFAULTS)
    assert len(story.moments) == 3
    assert any('climb' in moment.band for moment in story.moments)
    assert any('descent' in moment.band for moment in story.moments)
    assert any(moment.band == 'flat' for moment in story.moments)


def _test_app():
    import pandas as pd
    import streamlit as st
    from types import SimpleNamespace
    from pages_vibe.tabs import _workflow, tab_optimization
    from pages_vibe.tabs.state import init_session_state, RIDER_DEFAULTS
    from tests.tests.test_riding_plan import _results

    init_session_state()
    if st.session_state.vibe_optimization_results is None:
        course = SimpleNamespace(
            df=_results()['variable']['detailed'].copy(),
            course_segments=pd.DataFrame({'segment': [0]}),
            starter_course=SimpleNamespace(is_virtual=True),
        )
        _workflow.mark_course_loaded(course, 'old-course', 'Original saved course')
        _workflow.mark_segmentation_applied(course, 'Terrain', {})
        _workflow.mark_results(_results())
    if st.button('Change current setup'):
        rider = {**RIDER_DEFAULTS, 'critical_power': 400}
        _workflow.mark_rider_profile(rider)
        course = SimpleNamespace(
            df=pd.DataFrame({'cumulative_distance': [0, 9999]}),
            course_segments=pd.DataFrame({'segment': [0]}),
        )
        _workflow.mark_course_loaded(course, 'new-course', 'Different current course')
        _workflow.mark_segmentation_applied(course, 'Terrain', {})
    if st.button('Replace successful result'):
        _workflow.mark_results(_results())
    if st.button('Make variable strategy slower'):
        _workflow.mark_results(_results(630.0))
    tab_optimization.render()


def test_selection_and_stale_results_keep_saved_course_rider_and_no_computation(monkeypatch):
    run = Mock()
    monkeypatch.setattr(tab_optimization, '_run_compare', run)
    app = AppTest.from_function(_test_app, default_timeout=20).run()
    assert not app.exception
    assert app.session_state['vibe_results_is_virtual']
    revision = app.session_state['vibe_results_revision']
    camera_revision = json.loads(app.get('plotly_chart')[0].proto.spec)['layout']['uirevision']
    signature = dict(app.session_state['vibe_results_signature'])
    app.selectbox(key=f'pacing_moment_{revision}').select(1).run()
    assert not app.exception
    assert json.loads(app.get('plotly_chart')[0].proto.spec)['layout']['uirevision'] == camera_revision
    assert app.session_state['vibe_results_signature'] == signature
    assert not app.warning
    run.assert_not_called()

    app.button[0].click().run()
    assert not app.exception
    assert any('Inputs changed' in warning.value for warning in app.warning)
    assert app.session_state['vibe_results_course_name'] == 'Original saved course'
    assert app.session_state['vibe_results_rider']['critical_power'] == 250
    assert app.session_state['vibe_results_is_virtual']
    assert any('Original saved course' in c.value for c in app.caption)
    assert any('CP 250 W' in m.value for m in app.markdown)
    assert app.selectbox(key=f'pacing_moment_{revision}').value == 1
    figure = json.loads(app.get('plotly_chart')[0].proto.spec)
    assert {trace['type'] for trace in figure['data']} == {'scatter'}
    run.assert_not_called()


def test_successful_replacement_resets_moment_selection():
    app = AppTest.from_function(_test_app, default_timeout=20).run()
    revision = app.session_state['vibe_results_revision']
    camera_revision = json.loads(app.get('plotly_chart')[0].proto.spec)['layout']['uirevision']
    app.selectbox(key=f'pacing_moment_{revision}').select(2).run()
    app.button[1].click().run()
    assert not app.exception
    assert app.session_state['vibe_results_revision'] == revision + 1
    assert app.selectbox(key=f'pacing_moment_{revision + 1}').value == 0
    assert json.loads(app.get('plotly_chart')[0].proto.spec)['layout']['uirevision'] != camera_revision


@pytest.mark.parametrize('from_navigation', [False, True])
def test_failed_rerun_keeps_the_riding_plan_visible(monkeypatch, from_navigation):
    monkeypatch.setattr(tab_optimization, '_make_optimizer', Mock())
    monkeypatch.setattr(
        tab_optimization, 'create_course_segments_from_course', Mock(return_value=[]))
    monkeypatch.setattr(
        tab_optimization, '_run_constant', Mock(return_value={'power': 250}))
    monkeypatch.setattr(
        tab_optimization, '_run_variable', Mock(side_effect=RuntimeError('test failure')))
    app = AppTest.from_function(_test_app, default_timeout=20).run()
    revision = app.session_state['vibe_results_revision']
    app.selectbox(key=f'pacing_moment_{revision}').select(1).run()
    app.button[0].click().run()
    if from_navigation:
        app.session_state['vibe_optimize_requested'] = True
        app.run()
    else:
        rerun = next(button for button in app.button if button.label == 'Re-optimize')
        rerun.click().run()
    assert not app.exception
    assert any('test failure' in error.value for error in app.error)
    assert app.session_state['vibe_results_revision'] == revision
    assert app.selectbox(key=f'pacing_moment_{revision}').value == 1
    assert any('Original saved course' in caption.value for caption in app.caption)
    assert app.get('plotly_chart')


def test_export_follows_the_recommended_constant_plan_when_variable_is_slower(monkeypatch):
    download = Mock()
    monkeypatch.setattr(tab_optimization.st, 'download_button', download)
    app = AppTest.from_function(_test_app, default_timeout=20).run()
    app.button[2].click().run()
    assert not app.exception
    assert any('constant-power plan is faster' in heading.value for heading in app.subheader)
    exported = pd.read_csv(StringIO(download.call_args.args[1]))
    assert set(exported['power']) == {250.0}
    assert set(exported['strategy']) == {'constant'}
    assert set(exported['input_status']) == {'current'}
