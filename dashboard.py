from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from scipy import stats

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze_experiments import paired_tests
from run_experiments import flatten_result
from src.ed_sim.simulator import EventGraphSimulator

st.set_page_config(
    page_title="Hospital Emergency Department DES",
    page_icon="🏥",
    layout="wide",
)
st.title("Hospital Emergency Department")
st.caption(
    "Configure operational scenarios, run the Event Graph simulation engine live, "
    "and inspect confidence intervals, paired comparisons, and reference validation."
)

PRIORITIES = ["orange", "yellow", "green"]
ROOMS = ["orange", "yellow", "green"]
LABELS = {
    "baseline": "Baseline",
    "extra_triage_nurse": "Extra triage nurse",
    "fast_track": "Fast-track stream",
    "more_treatment_places": "More ED treatment places",
}


@st.cache_data
def load_reference_targets() -> dict:
    params_path = ROOT / "config" / "hospital_parameters.json"
    return json.loads(params_path.read_text(encoding="utf-8"))


def mean_ci(values: pd.Series) -> tuple[float, float, float, int]:
    x = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    n = len(x)
    if n == 0:
        return np.nan, np.nan, np.nan, 0
    mean = float(np.mean(x))
    if n < 2:
        return mean, np.nan, np.nan, n
    margin = float(stats.t.ppf(0.975, n - 1) * stats.sem(x))
    return mean, mean - margin, mean + margin, n


def summarize_metrics(
    frame: pd.DataFrame,
    metric_specs: list[tuple[str, str]],
    labels: dict[str, str],
) -> pd.DataFrame:
    rows = []
    for scenario in frame["scenario"].drop_duplicates():
        part = frame[frame.scenario == scenario]
        for metric_col, display_name in metric_specs:
            if metric_col not in part:
                continue
            mean, low, high, n = mean_ci(part[metric_col])
            if np.isnan(mean):
                continue
            rows.append(
                {
                    "scenario_key": scenario,
                    "Scenario": labels.get(scenario, scenario),
                    "metric_key": metric_col,
                    "Metric": display_name,
                    "Mean": mean,
                    "CI lower": low,
                    "CI upper": high,
                    "Replications": n,
                }
            )
    return pd.DataFrame(rows)


def make_ci_bar(df: pd.DataFrame, x_col: str, y_col: str, color_col: str | None, title: str, y_label: str) -> go.Figure:
    err_plus = (df["CI upper"] - df[y_col]).clip(lower=0)
    err_minus = (df[y_col] - df["CI lower"]).clip(lower=0)
    kwargs = dict(
        x=x_col,
        y=y_col,
        error_y=err_plus,
        error_y_minus=err_minus,
        title=title,
        labels={y_col: y_label},
    )
    if color_col is not None:
        kwargs["color"] = color_col
        kwargs["barmode"] = "group"
    fig = px.bar(df, **kwargs)
    fig.update_layout(legend_title_text="")
    return fig


with st.sidebar:
    st.header("1. Choose interventions")
    use_nurse = st.checkbox("Add one triage nurse to each shift", value=True)
    use_fast = st.checkbox("Enable fast-track for eligible Green patients", value=True)
    eligible_pct = st.slider(
        "Green patients eligible for fast-track (%)",
        min_value=0,
        max_value=100,
        value=50,
        step=5,
        disabled=not use_fast,
    )
    use_places = st.checkbox("Add more ED treatment places", value=True)
    selected_areas = st.multiselect(
        "Select treatment area(s) receiving extra places",
        ROOMS,
        default=["yellow"],
        format_func=lambda x: x.title(),
        disabled=not use_places,
    )
    additions: dict[str, int] = {}
    for area in selected_areas:
        additions[area] = int(
            st.number_input(
                f"Additional {area.title()} places",
                min_value=1,
                max_value=50,
                value=4 if area == "yellow" else 2,
                step=1,
                key=f"add_{area}",
            )
        )

    st.divider()
    st.header("2. Simulation settings")
    replications = int(st.number_input("Replications per scenario", min_value=2, max_value=30, value=5, step=1))
    days = int(st.number_input("Simulation horizon (days)", min_value=3, max_value=90, value=14, step=1))
    warmup = int(
        st.number_input(
            "Warm-up days",
            min_value=1,
            max_value=days - 1,
            value=min(2, days - 1),
            step=1,
        )
    )
    base_seed = int(st.number_input("Base random seed", min_value=1, max_value=2_000_000_000, value=20261210, step=1))
    debug_invariants = st.checkbox(
        "Check invariants after every event (slow for 90d runs)",
        value=False,
    )
    run_button = st.button("Run selected scenarios", type="primary", width="stretch")
    st.caption(
        "Baseline is always included. Use 90 days, 7 warm-up days, and 30 replications "
        "to match the full experimental protocol."
    )

if run_button:
    scenario_specs: dict[str, dict] = {"baseline": {}}
    if use_nurse:
        scenario_specs["extra_triage_nurse"] = {"extra_triage_nurses_per_shift": 1}
    if use_fast:
        scenario_specs["fast_track"] = {
            "fast_track_enabled": True,
            "fast_track_eligible_green_fraction": eligible_pct / 100.0,
        }
    if use_places:
        if not selected_areas:
            st.error("Select at least one treatment area before adding treatment places.")
            st.stop()
        if not additions or not any(additions.values()):
            st.error("Specify at least one additional treatment place.")
            st.stop()
        scenario_specs["more_treatment_places"] = {
            "treatment_place_additions": {area: int(count) for area, count in additions.items()}
        }

    total_runs = len(scenario_specs) * replications
    progress = st.progress(0.0, text="Preparing simulation runs...")
    status = st.empty()
    rows: list[dict] = []
    last_baseline_summary: dict | None = None
    capacities_by_scenario: dict[str, dict] = {}
    run_index = 0
    try:
        for scenario_name, params in scenario_specs.items():
            for rep in range(1, replications + 1):
                seed = base_seed + rep - 1  # common random numbers across scenarios
                status.write(f"Running {LABELS[scenario_name]} — replication {rep}/{replications}")
                simulator = EventGraphSimulator(
                    project_root=ROOT,
                    seed=seed,
                    horizon_days=days,
                    warmup_days=warmup,
                    scenario=params,
                    debug_invariants=debug_invariants,
                )
                result = simulator.run()
                capacities_by_scenario[scenario_name] = result.get("ed_treatment_place_capacity", {})
                if scenario_name == "baseline":
                    last_baseline_summary = result
                row = flatten_result(scenario_name, rep, seed, result)
                overall = result.get("overall_cohort", {})
                row["wait_overall"] = overall.get("mean_wait_to_first_medical_observation_minutes")
                row["ed_los_overall"] = overall.get("mean_ed_los_minutes")
                rows.append(row)
                run_index += 1
                progress.progress(run_index / total_runs, text=f"Completed {run_index} of {total_runs} runs")

        results = pd.DataFrame(rows)
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = ROOT / "results" / "dashboard_runs"
        output_dir.mkdir(parents=True, exist_ok=True)
        results.to_csv(output_dir / f"dashboard_run_{run_id}.csv", index=False)
        metadata = {
            "run_id": run_id,
            "replications_per_scenario": replications,
            "horizon_days": days,
            "warmup_days": warmup,
            "base_seed": base_seed,
            "scenario_parameters": scenario_specs,
            "capacities_by_scenario": capacities_by_scenario,
            "seed_policy": "Same seed per replication index across scenarios (common random numbers).",
        }
        (output_dir / f"dashboard_run_{run_id}.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        st.session_state["dashboard_results"] = results
        st.session_state["dashboard_metadata"] = metadata
        st.session_state["dashboard_baseline_sample"] = last_baseline_summary
        st.success(f"Completed {total_runs} simulation runs. Saved to results/dashboard_runs/dashboard_run_{run_id}.csv.")
    except Exception as exc:
        st.exception(exc)
    finally:
        progress.empty()
        status.empty()

results: pd.DataFrame | None = st.session_state.get("dashboard_results")
if results is None or results.empty:
    st.info(
        "Configure the interventions and simulation parameters in the sidebar, then click **Run selected scenarios** "
        "to execute the Event Graph simulator live."
    )
    st.markdown(
        "**Modeled Scenario Definitions**\n"
        "- **Baseline:** Reference Portugal ED staffing (2/3/2 day doctors, 2/2/0 night doctors; 2/1 admin; 3/1 triage) "
        "and treatment places (Orange 20, Yellow 15, Green 22).\n"
        "- **Extra triage nurse:** Adds one triage nurse to both day and night shifts.\n"
        "- **Fast-track stream:** Prioritizes an adjustable share of Green patients ahead of ordinary Green patients "
        "(never ahead of Orange or Yellow), using existing Green resources by day and Yellow resources at night.\n"
        "- **More ED treatment places:** Adds user-specified places to selected Orange, Yellow, and/or Green areas without adding doctors."
    )
    st.stop()

metadata = st.session_state.get("dashboard_metadata", {})
scenarios_present = results["scenario"].drop_duplicates().tolist()
hdr = st.columns(5)
hdr[0].metric("Scenarios", len(scenarios_present))
hdr[1].metric("Replications / scenario", metadata.get("replications_per_scenario", "—"))
hdr[2].metric("Horizon", f"{metadata.get('horizon_days', '—')} days")
hdr[3].metric("Warm-up", f"{metadata.get('warmup_days', '—')} days")
hdr[4].metric(
    "Measurement window",
    f"{metadata.get('horizon_days', 0) - metadata.get('warmup_days', 0)} days" if metadata else "—",
)

scenario_filter = st.multiselect(
    "Displayed scenarios",
    scenarios_present,
    default=scenarios_present,
    format_func=lambda x: LABELS.get(x, x),
)
view = results[results.scenario.isin(scenario_filter)].copy()
if view.empty:
    st.warning("Select at least one scenario to display.")
    st.stop()

tab_overview, tab_wait, tab_resources, tab_compare, tab_validation = st.tabs(
    ["Overview", "Waiting & queues", "Resources", "Scenario comparison", "Validation"]
)

with tab_overview:
    st.subheader("Cohort throughput, censoring, and headline KPIs")
    st.caption(
        "Waiting times and ED length of stay (registration completion to medical exit from modeled ED treatment area) "
        "use Kaplan-Meier restricted mean survival time (RMST) over the post-warmup cohort to account for right-censored "
        "patients remaining at the simulation horizon."
    )
    overview_specs = [
        ("scheduled_arrivals", "Scheduled arrivals (total horizon)"),
        ("completed_measurement_window", "Completed in cohort"),
        ("cohort_censored_waiting", "Censored waiting at horizon"),
        ("cohort_censored_in_treatment", "Censored in treatment at horizon"),
        ("wait_overall", "Overall wait to first observation (min)"),
        ("ed_los_overall", "Overall ED LOS: reg. end to exit (min)"),
    ]
    ov_df = summarize_metrics(view, overview_specs, LABELS)
    piv = ov_df.pivot(index="Scenario", columns="Metric", values="Mean").reindex(
        [LABELS.get(s, s) for s in scenario_filter]
    )
    st.dataframe(piv.round(2), width="stretch")

    if "fast_track" in scenario_filter and "wait_green_fast_track" in view:
        st.markdown("**Fast-track subgroup breakdown (within Green patients)**")
        ft_df = summarize_metrics(
            view[view.scenario == "fast_track"],
            [
                ("wait_green_fast_track", "Wait: Fast-track eligible Green (min)"),
                ("wait_green_ordinary", "Wait: Ordinary Green (min)"),
                ("ed_los_green_fast_track", "ED LOS: Fast-track eligible Green (min)"),
                ("ed_los_green_ordinary", "ED LOS: Ordinary Green (min)"),
                ("queue_green_fast_track", "Queue length: Fast-track Green (patients)"),
                ("queue_green_ordinary", "Queue length: Ordinary Green (patients)"),
            ],
            LABELS,
        )
        st.dataframe(ft_df[["Metric", "Mean", "CI lower", "CI upper", "Replications"]].round(2),
                     width="stretch", hide_index=True)

    with st.expander("Run configuration & treatment-place capacities", expanded=False):
        st.json(metadata)

with tab_wait:
    st.subheader("Waiting time to first medical observation & queue lengths")
    wait_specs = [(f"wait_priority_{p}", p.title()) for p in PRIORITIES]
    wait_df = summarize_metrics(view, wait_specs, LABELS)
    fig_wait = make_ci_bar(
        wait_df,
        x_col="Scenario",
        y_col="Mean",
        color_col="Metric",
        title="Mean wait to first medical observation by priority (95% CI, RMST)",
        y_label="Minutes",
    )
    st.plotly_chart(fig_wait, width="stretch")

    col_w1, col_w2 = st.columns(2)
    with col_w1:
        st.markdown("**Time-average queue length by priority**")
        q_df = summarize_metrics(view, [(f"queue_priority_{p}", p.title()) for p in PRIORITIES], LABELS)
        st.plotly_chart(
            make_ci_bar(q_df, "Scenario", "Mean", "Metric", "Time-average first-observation queue (95% CI)", "Patients"),
            width="stretch",
        )
    with col_w2:
        st.markdown("**Mean wait by ED treatment room (night Green routed to Yellow)**")
        wr_df = summarize_metrics(view, [(f"wait_room_{r}", f"{r.title()} room") for r in ROOMS], LABELS)
        st.plotly_chart(
            make_ci_bar(wr_df, "Scenario", "Mean", "Metric", "Mean wait by treatment room (95% CI)", "Minutes"),
            width="stretch",
        )

    st.subheader("Length of stay definitions (strictly separated)")
    los_choice = st.radio(
        "Duration definition",
        options=["ed_los_priority", "treatment_los_priority", "total_time_priority"],
        format_func=lambda x: {
            "ed_los_priority": "ED LOS (Registration completion → Medical exit)",
            "treatment_los_priority": "Treatment-room LOS (First treatment start → Medical exit)",
            "total_time_priority": "Total modeled ED time (Arrival → Medical exit)",
        }[x],
        horizontal=True,
    )
    los_df = summarize_metrics(view, [(f"{los_choice}_{p}", p.title()) for p in PRIORITIES], LABELS)
    st.plotly_chart(
        make_ci_bar(los_df, "Scenario", "Mean", "Metric", "Duration by priority (95% CI)", "Minutes"),
        width="stretch",
    )
    st.dataframe(los_df[["Scenario", "Metric", "Mean", "CI lower", "CI upper", "Replications"]].round(2),
                 width="stretch", hide_index=True)

with tab_resources:
    st.subheader("Medical staff and ED treatment-place utilization")
    col_r1, col_r2 = st.columns(2)
    with col_r1:
        doc_specs = [
            ("util_doctor_orange", "Orange doctors"),
            ("util_doctor_yellow", "Yellow doctors"),
            ("util_doctor_green", "Green doctors"),
            ("util_triage", "Triage nurses"),
            ("util_admin", "Admin staff"),
        ]
        doc_df = summarize_metrics(view, doc_specs, LABELS)
        for c in ("Mean", "CI lower", "CI upper"):
            doc_df[c] = doc_df[c] * 100.0
        fig_doc = make_ci_bar(doc_df, "Metric", "Mean", "Scenario", "Staff utilization (95% CI)", "Utilization (%)")
        fig_doc.update_yaxes(range=[0, 100])
        st.plotly_chart(fig_doc, width="stretch")
    with col_r2:
        room_df = summarize_metrics(view, [(f"room_util_{r}", f"{r.title()} places") for r in ROOMS], LABELS)
        for c in ("Mean", "CI lower", "CI upper"):
            room_df[c] = room_df[c] * 100.0
        fig_room = make_ci_bar(
            room_df, "Metric", "Mean", "Scenario", "ED treatment-place utilization (95% CI)", "Utilization (%)"
        )
        fig_room.update_yaxes(range=[0, 100])
        st.plotly_chart(fig_room, width="stretch")

    st.markdown("**Configured treatment-place capacities in this run**")
    cap_rows = []
    for s in scenario_filter:
        caps = metadata.get("capacities_by_scenario", {}).get(s, {})
        cap_rows.append({"Scenario": LABELS.get(s, s), **{r.title(): caps.get(r, "—") for r in ROOMS}})
    st.dataframe(pd.DataFrame(cap_rows), width="stretch", hide_index=True)

with tab_compare:
    st.subheader("Paired statistical comparisons against Baseline (common random numbers)")
    if "baseline" not in view["scenario"].unique() or len(view["scenario"].unique()) < 2:
        st.info("Include Baseline and at least one intervention scenario to view paired statistical comparisons.")
    else:
        paired_df = paired_tests(view, baseline_name="baseline")
        compare_metrics = {
            "wait_priority_orange": "Orange wait (min)",
            "wait_priority_yellow": "Yellow wait (min)",
            "wait_priority_green": "Green wait (min)",
            "ed_los_priority_orange": "Orange ED LOS (min)",
            "ed_los_priority_yellow": "Yellow ED LOS (min)",
            "ed_los_priority_green": "Green ED LOS (min)",
            "room_util_yellow": "Yellow treatment-place utilization",
            "util_doctor_yellow": "Yellow doctor utilization",
            "util_triage": "Triage nurse utilization",
        }
        available = [m for m in compare_metrics if m in paired_df["metric"].unique()]
        chosen_metric = st.selectbox(
            "Select KPI for paired difference plot",
            available,
            index=available.index("wait_priority_yellow") if "wait_priority_yellow" in available else 0,
            format_func=lambda m: compare_metrics[m],
        )
        sub = paired_df[paired_df["metric"] == chosen_metric].copy()
        sub["Scenario"] = sub["scenario"].map(lambda s: LABELS.get(s, s))
        fig_diff = px.bar(
            sub,
            x="Scenario",
            y="mean_difference_scenario_minus_baseline",
            error_y=(sub["ci95_difference_upper"] - sub["mean_difference_scenario_minus_baseline"]).clip(lower=0),
            error_y_minus=(sub["mean_difference_scenario_minus_baseline"] - sub["ci95_difference_lower"]).clip(lower=0),
            title=f"Paired difference vs Baseline: {compare_metrics[chosen_metric]} (95% CI)",
            labels={"mean_difference_scenario_minus_baseline": "Scenario minus Baseline"},
        )
        fig_diff.add_hline(y=0.0, line_dash="dash", line_color="gray")
        st.plotly_chart(fig_diff, width="stretch")

        focus_rows = paired_df[paired_df["metric"].isin(compare_metrics)].copy()
        focus_rows["Scenario"] = focus_rows["scenario"].map(lambda s: LABELS.get(s, s))
        focus_rows["KPI"] = focus_rows["metric"].map(compare_metrics)
        cols_show = [
            "Scenario",
            "KPI",
            "n_pairs",
            "baseline_mean",
            "scenario_mean",
            "mean_difference_scenario_minus_baseline",
            "pct_difference",
            "ci95_difference_lower",
            "ci95_difference_upper",
            "p_value",
        ]
        st.dataframe(focus_rows[cols_show].round(4), width="stretch", hide_index=True)
        st.download_button(
            "Download paired statistical comparison (CSV)",
            paired_df.to_csv(index=False).encode("utf-8"),
            file_name="ed_dashboard_paired_tests.csv",
            mime="text/csv",
        )

    with st.expander("Replication-level data & CSV export", expanded=False):
        st.dataframe(view, width="stretch", hide_index=True)
        st.download_button(
            "Download displayed replication results (CSV)",
            view.to_csv(index=False).encode("utf-8"),
            file_name="ed_dashboard_replications.csv",
            mime="text/csv",
        )

with tab_validation:
    st.subheader("Validation against Castanheira-Pinto et al. (2021) published targets")
    params_ref = load_reference_targets()
    targets = params_ref["published_baseline_comparison_targets"]
    base_df = results[results["scenario"] == "baseline"]
    if base_df.empty:
        st.warning("Baseline results are unavailable.")
    else:
        val_rows = [
            ("Wait to first obs — Orange room (min)", "wait_room_orange", targets["mean_wait_to_first_medical_observation_minutes"]["orange"], 1.0),
            ("Wait to first obs — Yellow room (min)", "wait_room_yellow", targets["mean_wait_to_first_medical_observation_minutes"]["yellow"], 1.0),
            ("Wait to first obs — Green room (min)", "wait_room_green", targets["mean_wait_to_first_medical_observation_minutes"]["green"], 1.0),
            ("Queue length — Orange room (patients)", "queue_room_orange", targets["mean_patients_waiting_for_first_medical_observation"]["orange"], 1.0),
            ("Queue length — Yellow room (patients)", "queue_room_yellow", targets["mean_patients_waiting_for_first_medical_observation"]["yellow"], 1.0),
            ("Queue length — Green room (patients)", "queue_room_green", targets["mean_patients_waiting_for_first_medical_observation"]["green"], 1.0),
            ("Doctor utilization — Orange (%)", "util_doctor_orange", targets["medical_staff_utilization_percent"]["orange"], 100.0),
            ("Doctor utilization — Yellow (%)", "util_doctor_yellow", targets["medical_staff_utilization_percent"]["yellow"], 100.0),
            ("Doctor utilization — Green (%)", "util_doctor_green", targets["medical_staff_utilization_percent"]["green"], 100.0),
        ]
        table_rows = []
        for label, col, target_val, scale in val_rows:
            mean, low, high, n = mean_ci(base_df[col] * scale)
            table_rows.append(
                {
                    "KPI": label,
                    "Simulation baseline": round(mean, 2),
                    "95% CI lower": round(low, 2) if pd.notna(low) else np.nan,
                    "95% CI upper": round(high, 2) if pd.notna(high) else np.nan,
                    "Published reference": target_val,
                    "Diff (Sim - Ref)": round(mean - target_val, 2),
                }
            )
        st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)

        st.warning(
            "Validation status: Arrival takt times and physician utilizations align closely with the published reference, "
            "but simulated Yellow and Green waiting times remain substantially below the published 162 min and 74 min targets. "
            "Without raw patient-level hospital records or diagnosis-specific treatment distributions (and with provisional CV=0.60), "
            "full performance validation has not passed; scenario results should be interpreted comparatively."
        )
