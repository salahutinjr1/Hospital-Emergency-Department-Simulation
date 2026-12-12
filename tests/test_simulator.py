from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ed_sim.arrivals import generate_arrivals
from src.ed_sim.metrics import kaplan_meier_summary
from src.ed_sim.simulator import EventGraphSimulator
from src.ed_sim.models import Patient
import numpy as np


class EventGraphSmokeTests(unittest.TestCase):
    def test_arrival_generator_reproducible_and_valid(self):
        path = ROOT / "data" / "raw" / "arrival_rates.csv"
        a = generate_arrivals(path, 2 * 1440, np.random.default_rng(1234))
        b = generate_arrivals(path, 2 * 1440, np.random.default_rng(1234))
        self.assertEqual(a, b)
        self.assertTrue(all(0 <= t < 2 * 1440 for t, _ in a))
        self.assertTrue(all(p in {"orange", "yellow", "green"} for _, p in a))


    def test_digitized_arrival_profile_matches_published_takt_scale(self):
        import pandas as pd
        rates = pd.read_csv(ROOT / "data" / "raw" / "arrival_rates.csv")
        daily_means = rates[["green_rate", "yellow_rate", "orange_rate"]].sum() / 7.0
        takt = {k.replace("_rate", ""): 1440.0 / v for k, v in daily_means.items()}
        # Published database takt times: Green 13, Yellow 12, Orange 69 minutes.
        self.assertLess(abs(takt["green"] - 13.0), 1.0)
        self.assertLess(abs(takt["yellow"] - 12.0), 1.0)
        self.assertLess(abs(takt["orange"] - 69.0), 2.5)


    def test_yellow_priority_precedes_green_in_shared_night_team(self):
        sim = EventGraphSimulator(ROOT, seed=42, horizon_days=9, warmup_days=1)
        sim.now = 22 * 60.0  # night shift: Green patients use Yellow team/area
        yellow = Patient(900001, 0.0, "yellow", revealed_priority="yellow", treatment_queue_entry=10.0)
        green = Patient(900002, 0.0, "green", revealed_priority="green", treatment_queue_entry=5.0)
        sim.patients[yellow.patient_id] = yellow
        sim.patients[green.patient_id] = green
        sim.first_intervention_queue = [green.patient_id, yellow.patient_id]
        self.assertEqual(sim._next_first_patient_for_team("yellow"), yellow.patient_id)

    def test_second_intervention_has_priority_over_first_for_same_team(self):
        sim = EventGraphSimulator(ROOT, seed=43, horizon_days=9, warmup_days=1)
        sim.now = 10 * 60.0  # day shift
        first = Patient(910001, 0.0, "yellow", revealed_priority="yellow", treatment_queue_entry=1.0)
        second = Patient(910002, 0.0, "yellow", revealed_priority="yellow", second_intervention_ready=2.0,
                         second_intervention_duration=5.0, treatment_room="yellow")
        sim.patients[first.patient_id] = first
        sim.patients[second.patient_id] = second
        sim.first_intervention_queue = [first.patient_id]
        sim.second_intervention_queue = [second.patient_id]
        sim.capacity["doctor_yellow"] = 1
        sim.busy["doctor_yellow"] = 0
        sim._dispatch_treatment()
        self.assertEqual(second.second_intervention_start, sim.now)
        self.assertIsNone(first.treatment_start)
        self.assertEqual(sim.busy["doctor_yellow"], 1)


    def test_fast_track_uses_existing_resources_and_places(self):
        fast = EventGraphSimulator(
            ROOT, seed=44, horizon_days=9, warmup_days=1,
            scenario={"fast_track_enabled": True, "fast_track_eligible_green_fraction": 0.5},
            debug_invariants=True,
        )
        self.assertNotIn("doctor_fast_track", fast.capacity)
        self.assertNotIn("fast_track", fast.room_capacity)
        self.assertEqual(fast.room_capacity["green"], 22)
        fast.now = 10 * 60.0
        eligible = Patient(920001, 0.0, "green", revealed_priority="green", fast_track_assigned=True)
        ordinary = Patient(920002, 0.0, "green", revealed_priority="green", fast_track_assigned=False)
        fast.patients[eligible.patient_id] = eligible
        fast.patients[ordinary.patient_id] = ordinary
        self.assertEqual(fast._doctor_team_for(eligible), "green")
        self.assertEqual(fast._room_for_new_treatment(eligible), "green")
        fast.now = 22 * 60.0
        self.assertEqual(fast._doctor_team_for(eligible), "yellow")
        self.assertEqual(fast._room_for_new_treatment(eligible), "yellow")

    def test_fast_track_priority_never_exceeds_yellow_or_orange(self):
        sim = EventGraphSimulator(ROOT, seed=46, horizon_days=9, warmup_days=1,
                                  scenario={"fast_track_enabled": True})
        sim.now = 10 * 60.0
        patients = [
            Patient(930001, 0.0, "green", revealed_priority="green", treatment_queue_entry=1.0, fast_track_assigned=False),
            Patient(930002, 0.0, "green", revealed_priority="green", treatment_queue_entry=20.0, fast_track_assigned=True),
            Patient(930003, 0.0, "yellow", revealed_priority="yellow", treatment_queue_entry=30.0),
            Patient(930004, 0.0, "orange", revealed_priority="orange", treatment_queue_entry=40.0),
        ]
        for patient in patients:
            sim.patients[patient.patient_id] = patient
        sim.first_intervention_queue = [p.patient_id for p in patients]
        self.assertEqual(sim._next_first_patient_for_team("orange"), 930004)
        # The shared Green/Yellow/Orange dispatcher selects Yellow before either Green.
        self.assertEqual(sim._next_first_patient_for_team("yellow"), 930003)
        sim.first_intervention_queue.remove(930003)
        self.assertEqual(sim._next_first_patient_for_team("green"), 930002)

    def test_treatment_place_additions_are_area_specific(self):
        sim = EventGraphSimulator(
            ROOT, seed=46, horizon_days=9, warmup_days=1,
            scenario={"treatment_place_additions": {"yellow": 5, "green": 2}},
        )
        self.assertEqual(sim.room_capacity["orange"], 20)
        self.assertEqual(sim.room_capacity["yellow"], 20)
        self.assertEqual(sim.room_capacity["green"], 24)

    def test_extra_triage_nurse_applies_at_simulation_start(self):
        baseline = EventGraphSimulator(ROOT, seed=47, horizon_days=9, warmup_days=1)
        extra = EventGraphSimulator(
            ROOT, seed=47, horizon_days=9, warmup_days=1,
            scenario={"extra_triage_nurses_per_shift": 1},
        )
        self.assertEqual(extra.capacity["triage"], baseline.capacity["triage"] + 1)

    def test_short_replication_runs_and_respects_invariants(self):
        sim = EventGraphSimulator(
            project_root=ROOT,
            seed=9876,
            horizon_days=9,
            warmup_days=1,
            debug_invariants=True,
        )
        result = sim.run()
        self.assertEqual(result["horizon_days"], 9.0)
        self.assertEqual(result["warmup_days_excluded_from_patient_kpis"], 1.0)
        self.assertGreater(result["scheduled_arrivals"], 0)
        self.assertGreaterEqual(result["patients_completed_total"], 0)
        self.assertTrue(all(0 <= value <= 1 for value in result["ed_treatment_place_utilization"].values() if value is not None))
        c = result["cohort_censoring_summary"]
        self.assertEqual(
            c["cohort_arrivals"],
            c["cohort_completed"]
            + c["cohort_censored_in_registration"]
            + c["cohort_censored_in_triage"]
            + c["cohort_censored_waiting_first_treatment"]
            + c["cohort_censored_in_treatment"],
        )

    def test_kaplan_meier_summary_uncensored_and_censored(self):
        uncensored = kaplan_meier_summary([10.0, 20.0, 30.0], [True, True, True])
        self.assertAlmostEqual(uncensored["observed_mean"], 20.0)
        self.assertAlmostEqual(uncensored["km_rmst"], 20.0)
        self.assertEqual(uncensored["n_censored"], 0)

        censored = kaplan_meier_summary([10.0, 20.0, 30.0], [True, False, True])
        self.assertEqual(censored["n_eligible"], 3)
        self.assertEqual(censored["n_observed"], 2)
        self.assertEqual(censored["n_censored"], 1)
        self.assertAlmostEqual(censored["observed_mean"], 20.0)
        self.assertGreater(censored["km_rmst"], censored["observed_mean"])
        self.assertAlmostEqual(censored["km_rmst"], 23.3333333333, places=6)

    def test_ed_los_distinct_from_total_and_treatment_los_and_censoring_respected(self):
        sim = EventGraphSimulator(ROOT, seed=55, horizon_days=9, warmup_days=1)
        sim.patients = {
            1: Patient(
                patient_id=1,
                arrival_time=1500.0,
                model_priority="yellow",
                revealed_priority="yellow",
                registration_start=1502.0,
                registration_end=1506.0,
                triage_start=1506.0,
                triage_end=1508.0,
                treatment_start=1520.0,
                medical_discharge=1600.0,
                treatment_room="yellow",
                completed=True,
            ),
            # Patient 2 started treatment (wait=30) but is still in treatment at horizon (12960)
            2: Patient(
                patient_id=2,
                arrival_time=12900.0,
                model_priority="yellow",
                revealed_priority="yellow",
                registration_start=12901.0,
                registration_end=12905.0,
                triage_start=12905.0,
                triage_end=12907.0,
                treatment_start=12937.0,
                medical_discharge=None,
                treatment_room="yellow",
                completed=False,
            ),
        }
        sim.completed_patient_ids = [1]
        summary = sim.summary()
        yellow = summary["completed_by_priority"]["yellow"]
        # Wait to first observation includes BOTH patient 1 (12 min) and patient 2 (30 min)!
        self.assertEqual(yellow["wait_eligible_patients"], 2)
        self.assertEqual(yellow["wait_observed_patients"], 2)
        self.assertEqual(yellow["wait_censored_patients"], 0)
        self.assertAlmostEqual(yellow["mean_wait_to_first_medical_observation_minutes"], 21.0)
        # ED LOS (registration_end -> discharge): patient 1 = 94 min; patient 2 censored at 55 min
        self.assertEqual(yellow["ed_los_eligible_patients"], 2)
        self.assertEqual(yellow["completed_patients"], 1)
        self.assertEqual(yellow["ed_los_censored_patients"], 1)
        self.assertAlmostEqual(yellow["observed_mean_ed_los_minutes"], 94.0)
        # Total time (arrival -> discharge) and treatment LOS (treatment_start -> discharge) differ cleanly
        self.assertAlmostEqual(yellow["observed_mean_total_modeled_ed_time_minutes"], 100.0)
        self.assertAlmostEqual(yellow["observed_mean_treatment_room_los_minutes"], 80.0)

    def test_cross_shift_green_day_start_night_second_intervention_consistency(self):
        sim = EventGraphSimulator(ROOT, seed=60, horizon_days=9, warmup_days=1, debug_invariants=True)
        # Clear scheduled events after warmup and test deterministic cross-shift transition
        sim.event_calendar.clear()
        sim.now = 20 * 60.0 + 50.0  # 20:50 day shift
        sim._set_capacity("doctor_green", 2, sim.now)
        sim._set_capacity("doctor_yellow", 3, sim.now)
        p = Patient(
            patient_id=990001,
            arrival_time=20 * 60.0 + 40.0,
            model_priority="green",
            revealed_priority="green",
            registration_start=20 * 60.0 + 41.0,
            registration_end=20 * 60.0 + 45.0,
            triage_start=20 * 60.0 + 45.0,
            triage_end=20 * 60.0 + 47.0,
            treatment_queue_entry=20 * 60.0 + 47.0,
        )
        sim.patients[p.patient_id] = p
        sim.first_intervention_queue = [p.patient_id]
        sim._dispatch_treatment()
        self.assertEqual(p.treatment_room, "green")
        self.assertEqual(p.first_doctor_team, "green")
        self.assertEqual(sim.room_occupancy["green"], 1)

        # Advance to 21:00 shift change (doctor_green drops to 0)
        sim.now = 21 * 60.0
        sim._handle_shift_change()
        self.assertEqual(sim.capacity["doctor_green"], 0)
        # Doctor team for second intervention at night routes to yellow while preserving green room
        self.assertEqual(sim._doctor_team_for(p), "yellow")
        p.second_intervention_ready = 21 * 60.0 + 10.0
        sim.now = p.second_intervention_ready
        sim.second_intervention_queue = [p.patient_id]
        sim._dispatch_treatment()
        self.assertEqual(p.second_doctor_team, "yellow")
        self.assertEqual(sim.busy["doctor_yellow"], 1)
        sim.now += p.second_intervention_duration
        sim._handle_event("SECOND_COMPLETE", p.patient_id)
        self.assertTrue(p.completed)
        self.assertEqual(sim.busy["doctor_yellow"], 0)
        self.assertEqual(sim.room_occupancy["green"], 0)

    def test_fast_track_subgroups_tracked_and_reproducible(self):
        a = EventGraphSimulator(
            ROOT, seed=20261210, horizon_days=14, warmup_days=2,
            scenario={"fast_track_enabled": True, "fast_track_eligible_green_fraction": 0.5},
        ).run()
        b = EventGraphSimulator(
            ROOT, seed=20261210, horizon_days=14, warmup_days=2,
            scenario={"fast_track_enabled": True, "fast_track_eligible_green_fraction": 0.5},
        ).run()
        self.assertEqual(a, b)
        ft = a["completed_by_green_subgroup"]["green_fast_track"]
        ord_g = a["completed_by_green_subgroup"]["green_ordinary"]
        self.assertGreater(ft["wait_eligible_patients"], 0)
        self.assertGreater(ord_g["wait_eligible_patients"], 0)
        # Fast-track eligible Green patients must wait less than ordinary Green patients
        self.assertLess(
            ft["mean_wait_to_first_medical_observation_minutes"],
            ord_g["mean_wait_to_first_medical_observation_minutes"],
        )


if __name__ == "__main__":
    unittest.main()
