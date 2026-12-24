"""Local Streamlit entry point: compare one official effort without copying user IDs."""

import argparse
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.auth import authentication_configured
from app.strava_calls import get_activity_by_id
from pages_vibe.auth_ui import render_authentication
from pages_vibe.tabs.state import init_session_state
from tools.physical_model.grade_cohorts import _outside_repo, load_lock
from tools.physical_model.screen_benchmarks import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("lock-dir", "weather-report", "output"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    for flag in ("activity-id", "segment-id"):
        parser.add_argument(f"--{flag}", required=True, type=int)
    args = parser.parse_args()
    st.title("Private development effort comparison")
    if not authentication_configured():
        st.error("Start this local tool with your existing development Race Lab configuration.")
        return
    init_session_state()
    render_authentication()
    user_id = st.session_state.get("auth_user_id")
    if not user_id:
        st.error("Connect your own Strava account; guest mode cannot fetch efforts.")
        return
    cohorts, _ = load_lock(args.lock_dir)
    splits = set(cohorts.loc[cohorts.activity_id.eq(args.activity_id), "split"])
    if splits not in ({"training"}, {"validation"}):
        st.error("Activity is not exclusively in a locked development split.")
        return
    output = _outside_repo(args.output)
    st.write(f"Activity {args.activity_id} / segment {args.segment_id}. "
             "Fetch activity detail once, then compare against already cached streams and weather.")
    if output.exists():
        st.info(f"Output already exists: {output}. No request made.")
        return
    if st.button("Fetch my effort and compare"):
        detail = get_activity_by_id(args.activity_id, include_all_efforts=True, user_id=user_id)
        if str(detail["athlete"]["id"]) != str(st.session_state.auth_user["strava_athlete_id"]):
            st.error("Activity does not belong to the connected athlete.")
            return
        results = run(args.lock_dir, args.weather_report, output, activity_id=args.activity_id,
                      segment_id=args.segment_id, detail=detail)
        st.dataframe(results.loc[results.kind.eq("official_effort")])
        st.success(f"Saved private diagnostics to {output}")


if __name__ == "__main__":
    main()
