"""
Optimization & Results tab — controls, run-orchestration, and result display.

Chart construction lives in `_charts.py`; workflow gating and state writes
go through `_workflow.py`. This module contains only flow control and the
Streamlit-specific result layout.
"""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import streamlit as st

from app.course import Course
from app.optimization import (
    CourseOptimizer,
    W_PRIME_BUDGET_CEILING,
    create_course_segments_from_course,
)
from pages_vibe.tabs import _charts, _workflow
from pages_vibe.tabs._pacing import build_pacing_story, format_elapsed
from pages_vibe.tabs.state import (
    BIKE_MASS_DEFAULTS,
    get_course,
    get_results,
    get_rider,
)


# ── Public entry point ──────────────────────────────────────────────────────

def render() -> None:
    results = get_results()
    course: Course | None = get_course()

    if _workflow.consume_optimize_request():
        if not _workflow.require_segmentation():
            return
        _run_compare(course, get_rider())
        if results is None:
            return

    if results is None:
        if not _workflow.require_segmentation():
            return
        r = get_rider()
        _render_controls(course, r, has_results=False)
        st.info("Review the rider and segmentation summary, then run the optimization.")
        return

    stale = _workflow.results_are_stale()
    if stale:
        reasons = ", ".join(_workflow.stale_result_reasons())
        st.warning(
            f"**Inputs changed.** These results use the previous {reasons}. "
            "They remain available until a new optimization succeeds."
        )

    if _workflow.can_run_optimization():
        _, action_col = st.columns([4, 1])
        with action_col:
            _render_controls(course, get_rider(), has_results=True)
    else:
        _render_reoptimization_gate()

    result_rider = (
        st.session_state.get('vibe_results_rider')
        or get_rider()
    )
    result_course_df = st.session_state.get('vibe_results_course_df')
    if result_course_df is None and course is not None:
        result_course_df = course.df
    result_course = SimpleNamespace(
        df=result_course_df if result_course_df is not None else pd.DataFrame()
    )

    recommended_strategy = _render_riding_plan(results, result_rider, stale=stale)
    with st.expander("Detailed comparison & energy reserve"):
        _render_summary_metrics(results, result_rider)
        st.plotly_chart(_charts.build_results_chart(
                            results, result_rider, result_course),
                        width="stretch")
        _render_pacing_card(results, result_rider)
    _render_strategy_table(results, result_rider)
    _render_export(results, stale=stale, strategy=recommended_strategy)


def _render_riding_plan(results: dict, rider: dict, *, stale: bool) -> str | None:
    try:
        story = build_pacing_story(results, rider)
    except ValueError as error:
        st.warning(
            f"The riding summary is unavailable: {error} "
            "Your detailed comparison and export remain available below."
        )
        return None
    course_name = st.session_state.get('vibe_results_course_name') or "Saved course"
    st.caption(f"{course_name} · {'Previous setup' if stale else 'Current setup'}")
    st.subheader(story.headline)
    st.markdown(
        f"**Predicted finish: {format_elapsed(story.finish_seconds)}**"
        f" · {'Terrain-aware' if story.strategy == 'variable' else 'Constant-power'} plan"
    )
    st.write(story.comparison)
    st.caption("Model prediction, not a guarantee. Review the assumptions below.")

    st.markdown("#### Your course, your riding decisions")
    for number, moment in enumerate(story.moments, 1):
        st.markdown(
            f"**{number}. {moment.label} · {moment.power_w:.0f} W** — {moment.advice}"
        )
    selected = st.selectbox(
        "Explore a course moment",
        range(len(story.moments)),
        format_func=lambda index: f"{index + 1}. {story.moments[index].label}",
        key=f"pacing_moment_{st.session_state.get('vibe_results_revision', 0)}",
    )
    moment = story.moments[selected]
    is_virtual = st.session_state.get('vibe_results_is_virtual', False)
    map_col, advice_col = st.columns([2.2, 1], gap='large')
    with map_col:
        figure = _charts.build_pacing_map(
            story, selected, is_virtual=is_virtual,
            revision=st.session_state.get('vibe_results_revision', 0),
        )
        if figure is None:
            st.info(
                "GPS coordinates are unavailable for this saved simulation. "
                "Use the numbered distance/profile view below."
            )
        else:
            st.plotly_chart(figure, width='stretch', key='riding_plan_map')
            st.caption(
                ("Virtual course: schematic geometry, not a geographic location. "
                 if is_virtual else "")
                + "Route order: S (start), numbered moments, F (finish). "
                "The highlighted section matches your selection."
            )
    with advice_col:
        with st.container(border=True):
            st.markdown(f"#### {selected + 1}. {moment.label}")
            st.markdown(f"### {moment.power_w:.0f} W")
            delta = moment.power_w - story.critical_power
            relation = (
                f"{abs(delta):.0f} W {'above' if delta > 0 else 'below'} CP"
                if abs(delta) >= 0.5 else "At CP"
            )
            st.write(f"{relation} · CP {story.critical_power:.0f} W")
            st.write(moment.advice)
            st.caption(f"Average grade: {moment.grade_pct:+.1f}%")
    st.markdown("#### See where your effort changes")
    if not story.has_elevation:
        st.info("Elevation is unavailable in this saved result. Power is shown by distance.")
    st.plotly_chart(
        _charts.build_pacing_profile(story, selected),
        width='stretch', key='riding_plan_profile',
    )
    with st.expander("Rider & model assumptions"):
        bike_mass = rider.get(
            'bike_mass', BIKE_MASS_DEFAULTS.get(rider.get('bike_type', 'Road'), 8.5))
        st.write(
            f"This plan uses the saved rider: CP {story.critical_power:.0f} W, "
            f"W' {rider['w_prime'] / 1000:.1f} kJ, "
            f"{rider['weight'] + bike_mass:.1f} kg "
            f"system mass, CdA {rider['cda']:.3f}, Crr {rider['crr']:.3f}."
        )
        st.caption(
            "Course moments are individual contiguous sections, not every "
            "recurrence of a terrain type. Targets come from the detailed "
            "simulation; no weather forecast or real-time wind is fetched here."
        )
    return story.strategy


# ── Controls ────────────────────────────────────────────────────────────────

def _render_controls(course: Course, r: dict, has_results: bool) -> None:
    """Render the explicit optimization action."""
    if has_results:
        if st.button("Re-optimize", type='primary', width='stretch'):
            _run_compare(course, r)
        return
    with st.form("optimization_form"):
        run_opt = st.form_submit_button(
            "Optimize Course", type="primary", width="stretch")

    if run_opt:
        _run_compare(course, r)


def _render_reoptimization_gate() -> None:
    """Keep stale results visible while directing the next required action."""
    if get_course() is None:
        message, label, step = (
            "Load a course before re-optimizing.",
            "Go to Course",
            "course",
        )
    elif (
        not st.session_state.get('vibe_segmentation_applied')
        or not hasattr(get_course(), 'course_segments')
        or get_course().course_segments is None
        or get_course().course_segments.empty
    ):
        message, label, step = (
            "Apply segmentation to the current course before re-optimizing.",
            "Go to Segment",
            "segment",
        )
    else:
        message, label, step = (
            "Complete the current rider setup before re-optimizing.",
            "Go to Rider",
            "rider",
        )
    st.info(message)
    if st.button(label, type="primary", width="stretch"):
        _workflow.set_active_step(step)
        st.rerun()


# ── Runners (split for clarity; _run_compare orchestrates) ──────────────────

def _make_optimizer(r: dict) -> CourseOptimizer:
    bike_mass = r.get(
        'bike_mass', BIKE_MASS_DEFAULTS.get(r.get('bike_type', 'Road'), 8.5))
    return CourseOptimizer(critical_power=r['critical_power'],
                           w_prime=r['w_prime'],
                           mass=r['weight'] + bike_mass,
                           cda=r['cda'],
                           crr=r['crr'])


def _run_constant(optimizer: CourseOptimizer, course: Course,
                  opt_segments) -> dict:
    """Constant-power optimization + detailed sim. Returns one strategy dict."""
    const_power, const_time, const_results_df = optimizer.optimize_constant_power(
        opt_segments, target_w_utilization=W_PRIME_BUDGET_CEILING)
    const_detailed, const_detailed_time, _ = optimizer.simulate_course_detailed(
        course=course, course_segments=const_results_df,
        power_strategy=const_power)
    return {
        'power': const_power,
        'time': const_time,
        'results_df': const_results_df,
        'detailed': const_detailed,
        'detailed_time': const_detailed_time,
    }


def _run_variable(optimizer: CourseOptimizer, course: Course,
                  opt_segments, baseline_power: float) -> dict:
    """Variable pacing optimization + detailed sim. Returns one strategy dict."""
    var_results_df, var_time, var_analysis = optimizer.optimize_variable_pacing(
        opt_segments,
        target_w_utilization=W_PRIME_BUDGET_CEILING,
        baseline_power=baseline_power)
    # Build power_map keyed by segment_id (cluster label) so the detailed sim
    # can look up the right power for each cluster via _assign_powers_to_points.
    # For equal-seg (no segment_id) fall back to row-index keying.
    if 'segment_id' in var_results_df.columns:
        power_map = (var_results_df.groupby('segment_id')['target_power']
                     .first().to_dict())
    else:
        power_map = {i: p for i, p in enumerate(var_results_df['target_power'].tolist())}
    var_detailed, var_detailed_time, _ = optimizer.simulate_course_detailed(
        course=course, course_segments=var_results_df,
        power_strategy=power_map)
    return {
        'time': var_time,
        'results_df': var_results_df,
        'analysis': var_analysis,
        'power_map': power_map,
        'detailed': var_detailed,
        'detailed_time': var_detailed_time,
    }


def _run_compare(course: Course, r: dict) -> None:
    """Run constant + variable pacing and persist via _workflow.mark_results."""
    optimizer = _make_optimizer(r)
    opt_segments = create_course_segments_from_course(course)

    try:
        with st.spinner("Optimizing — this may take a moment…"):
            constant = _run_constant(optimizer, course, opt_segments)

            variable = _run_variable(
                optimizer, course, opt_segments,
                baseline_power=constant['power'])

        _workflow.mark_results(
            {'constant': constant, 'variable': variable},
            params={},
        )
        st.rerun()

    except Exception as e:
        st.error(f"Optimization failed: {e}")
        import traceback
        with st.expander("Details"):
            st.code(traceback.format_exc())


# ── Summary metrics ─────────────────────────────────────────────────────────

def _render_summary_metrics(results: dict, r: dict) -> None:
    """Top metric row. Compare-both path shown when both strategies present."""
    has_c = 'constant' in results
    has_v = 'variable' in results

    if has_c and has_v:
        c_time = results['constant']['detailed_time']
        v_time = results['variable']['detailed_time']
        delta = c_time - v_time
        faster = "Variable" if delta > 0 else "Constant"

        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Constant Power", f"{results['constant']['power']:.0f} W")
        with m2:
            st.metric("Constant Time", f"{c_time/60:.1f} min")
        with m3:
            avg_var = results['variable']['results_df']['target_power'].mean()
            st.metric("Variable Avg", f"{avg_var:.0f} W")
        with m4:
            st.metric("Variable Time", f"{v_time/60:.1f} min",
                      delta=f"{abs(delta):.1f}s ({faster} faster)",
                      delta_color="normal" if delta > 0 else "inverse")
        return

    if has_c:
        m1, m2, m3 = st.columns(3)
        with m1:
            st.metric("Optimal Power", f"{results['constant']['power']:.0f} W")
        with m2:
            st.metric("Race Time",
                      f"{results['constant']['detailed_time']/60:.1f} min")
        with m3:
            wkg = results['constant']['power'] / r['weight']
            st.metric("W/kg", f"{wkg:.2f}")
        return

    if has_v:
        m1, m2, m3 = st.columns(3)
        avg_var = results['variable']['results_df']['target_power'].mean()
        with m1:
            st.metric("Avg Power", f"{avg_var:.0f} W")
        with m2:
            st.metric("Race Time",
                      f"{results['variable']['detailed_time']/60:.1f} min")
        with m3:
            wkg = avg_var / r['weight']
            st.metric("W/kg", f"{wkg:.2f}")


# ── Pacing card ─────────────────────────────────────────────────────────────

def _render_pacing_card(results: dict, r: dict) -> None:
    """Compact, rider-digestible 'one power per zone' summary.

    Shown only when the strategy has a handful of recurring zones (Pacing Zones
    or Clustering) — the whole point of those methods is a rule you can hold in
    your head. Each zone's label is derived from its mean gradient.
    """
    if 'variable' not in results:
        return
    vr = results['variable'].get('results_df')
    if vr is None or 'segment_id' not in vr.columns or 'target_power' not in vr.columns:
        return

    from app.course import BAND_LABELS, BAND_COLORS, classify_gradient_band

    cp = r['critical_power']
    zones = (vr.groupby('segment_id')
               .agg(power=('target_power', 'first'),
                    grad=('gradient', 'mean'),
                    dist=('distance', 'sum'))
               .reset_index())
    # Only a digestible number of zones; otherwise the card defeats its purpose.
    if not (1 < len(zones) <= 6):
        return

    zones['band'] = zones['grad'].apply(lambda g: classify_gradient_band(g * 100))
    zones = zones.sort_values('grad')  # descents → climbs, left to right

    st.markdown("#### 🎯 Your pacing rule")
    cols = st.columns(len(zones))
    for col, (_, z) in zip(cols, zones.iterrows()):
        label = BAND_LABELS.get(z['band'], 'Zone')
        color = BAND_COLORS.get(z['band'], '#888')
        delta = z['power'] - cp
        with col:
            st.markdown(
                f"<span style='color:{color};font-weight:600'>● {label}</span>"
                f"<br><span style='font-size:0.8em;color:#aaa'>"
                f"{z['grad']*100:+.1f}% · {z['dist']/1000:.1f} km</span>",
                unsafe_allow_html=True)
            st.metric(label="zone", value=f"{z['power']:.0f} W",
                      delta=f"{delta:+.0f} vs CP", delta_color="off",
                      label_visibility="collapsed")


# ── Strategy table ──────────────────────────────────────────────────────────

def _render_strategy_table(results: dict, r: dict) -> None:
    if 'variable' not in results:
        return

    cp = r['critical_power']

    with st.expander("📊 Segment Power Strategy"):
        vr = results['variable']['results_df'].copy()

        cols_to_show: dict[str, str] = {}
        if 'segment' in vr.columns:
            cols_to_show['segment'] = 'Seg'
        if 'target_power' in vr.columns:
            vr['above_cp'] = vr['target_power'] - cp
            vr['zone'] = vr['above_cp'].apply(
                lambda x: "🔴 Above" if x > 0 else "🟢 Below")
            cols_to_show['target_power'] = 'Power (W)'
            cols_to_show['above_cp'] = 'vs CP (W)'
        if 'gradient' in vr.columns:
            vr['grad_pct'] = vr['gradient'] * 100
            cols_to_show['grad_pct'] = 'Grade (%)'
        if 'distance' in vr.columns:
            vr['dist_km'] = vr['distance'] / 1000
            cols_to_show['dist_km'] = 'Dist (km)'
        if 'time' in vr.columns:
            cols_to_show['time'] = 'Time (s)'
        if 'w_remaining' in vr.columns:
            vr['w_rem_kj'] = vr['w_remaining'] / 1000
            cols_to_show['w_rem_kj'] = "W' (kJ)"
        if 'zone' in vr.columns:
            cols_to_show['zone'] = 'Zone'

        avail = [c for c in cols_to_show if c in vr.columns]
        display_df = vr[avail].rename(columns=cols_to_show)
        st.dataframe(display_df, width="stretch", hide_index=True)

        if all(c in vr.columns for c in ['target_power', 'time', 'w_remaining']):
            above = vr[vr['target_power'] > cp]
            below = vr[vr['target_power'] <= cp]
            w_spent = (above['w_used_segment'].sum() / 1000
                       if 'w_used_segment' in above.columns else 0)
            w_recov = sum(
                (cp - row['target_power']) * row['time']
                for _, row in below.iterrows()) / 1000
            final_util = (
                1 - vr.iloc[-1]['w_remaining'] / r['w_prime']) * 100

            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                st.metric("W' Spent", f"{w_spent:.1f} kJ")
            with fc2:
                st.metric("W' Recovered", f"{w_recov:.1f} kJ")
            with fc3:
                st.metric("Final Utilization", f"{final_util:.1f}%")


# ── Export ───────────────────────────────────────────────────────────────────

def _render_export(
    results: dict, *, stale: bool, strategy: str | None = None,
) -> None:
    has_c = 'constant' in results
    has_v = 'variable' in results
    if not (has_c or has_v):
        return

    with st.expander("💾 Export"):
        ref_key = strategy if strategy is not None else 'variable' if has_v else 'constant'
        status = 'stale' if stale else 'current'
        export_df = results[ref_key]['detailed'].copy()
        export_df.insert(0, 'input_status', status)
        export_df.insert(1, 'strategy', ref_key)
        csv = export_df.to_csv(index=False)
        st.caption(
            "Strategy: "
            + ('Terrain-aware' if ref_key == 'variable' else 'Constant-power')
            + (' (recommended plan)' if strategy is not None else '')
        )
        st.caption(
            "Export status: inputs changed"
            if stale
            else "Export status: current inputs"
        )
        st.download_button(
            "Download Detailed Results (CSV)", csv,
            f"race_lab_results_{status}.csv", "text/csv",
            width="stretch")
