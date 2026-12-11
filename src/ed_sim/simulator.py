from __future__ import annotations

import heapq
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .arrivals import generate_arrivals
from .metrics import TimeWeightedArea, kaplan_meier_summary
from .models import Patient

PRIORITY_RANK = {"orange": 0, "yellow": 1, "green": 2}
DOCTOR_TEAMS = ("orange", "yellow", "green")
ROOMS = ("orange", "yellow", "green")

# Event ordering at identical timestamps: update shifts, complete services,
# then create new arrivals. This prevents a new service from starting using
# staffing that has just ended its shift.
EVENT_ORDER = {
    "SHIFT_CHANGE": 0,
    "REGISTRATION_COMPLETE": 1,
    "TRIAGE_COMPLETE": 1,
    "FIRST_COMPLETE": 1,
    "SECOND_READY": 1,
    "SECOND_COMPLETE": 1,
    "ARRIVAL": 2,
}


class EventGraphSimulator:
    def __init__(
        self,
        project_root: str | Path,
        seed: int = 20261210,
        horizon_days: int = 90,
        warmup_days: int = 7,
        scenario: dict[str, Any] | None = None,
        debug_invariants: bool = False,
    ):
        self.root = Path(project_root)
        self.seed = int(seed)
        self.rng = np.random.default_rng(self.seed)
        self.horizon = float(horizon_days * 1440)
        self.warmup = float(warmup_days * 1440)
        if self.warmup >= self.horizon:
            raise ValueError("Warm-up must be shorter than the simulation horizon")
        self.scenario = scenario or {}
        self.debug_invariants = debug_invariants
        eligible_fraction = float(self.scenario.get("fast_track_eligible_green_fraction", 0.5))
        if not 0.0 <= eligible_fraction <= 1.0:
            raise ValueError("Fast-track eligibility fraction must be between 0 and 1")

        with open(self.root / "config" / "hospital_parameters.json", encoding="utf-8") as f:
            self.params = json.load(f)
        with open(self.root / "config" / "input_modeling_spec.json", encoding="utf-8") as f:
            self.input_spec = json.load(f)
        with open(self.root / "config" / "treatment_calibration.json", encoding="utf-8") as f:
            self.treatment_calibration = json.load(f)
        self.rates_path = self.root / "data" / "raw" / "arrival_rates.csv"

        self.now = 0.0
        self._event_seq = 0
        self.event_calendar: list[tuple[float, int, int, str, int | None]] = []
        self.patients: dict[int, Patient] = {}
        self.next_patient_id = 1
        self.completed_patient_ids: list[int] = []

        self.registration_queue: list[int] = []
        self.triage_queue: list[int] = []
        self.first_intervention_queue: list[int] = []
        self.second_intervention_queue: list[int] = []

        self.busy = {"admin": 0, "triage": 0, **{f"doctor_{x}": 0 for x in DOCTOR_TEAMS}}
        self.capacity = {"admin": 0, "triage": 0, **{f"doctor_{x}": 0 for x in DOCTOR_TEAMS}}
        self.room_occupancy = {x: 0 for x in ROOMS}
        self.room_capacity = dict(self.params["treatment_areas"]["places"])
        place_multiplier = float(self.scenario.get("treatment_place_multiplier", 1.0))
        if place_multiplier <= 0:
            raise ValueError("Treatment-place multiplier must be positive")
        additions = self.scenario.get("treatment_place_additions", {})
        unknown_areas = set(additions) - set(ROOMS)
        if unknown_areas:
            raise ValueError(f"Unknown treatment-place areas: {sorted(unknown_areas)}")
        for room in ROOMS:
            added = int(additions.get(room, 0))
            if added < 0 or added != additions.get(room, 0):
                raise ValueError(f"Treatment-place additions for {room} must be a nonnegative integer")
            self.room_capacity[room] = int(math.ceil(self.room_capacity[room] * place_multiplier)) + added

        self.resource_busy_area = {
            name: TimeWeightedArea(0, self.warmup, self.horizon) for name in self.busy
        }
        self.resource_capacity_area = {
            name: TimeWeightedArea(0, self.warmup, self.horizon) for name in self.capacity
        }
        self.room_occupancy_area = {
            room: TimeWeightedArea(0, self.warmup, self.horizon) for room in ROOMS
        }
        self.room_capacity_area = {
            room: TimeWeightedArea(self.room_capacity[room], self.warmup, self.horizon)
            for room in ROOMS
        }

        self.queue_area = {
            "registration": TimeWeightedArea(0, self.warmup, self.horizon),
            "triage": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_orange": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_yellow": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_green": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_green_fast_track": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_green_ordinary": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_room_orange": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_room_yellow": TimeWeightedArea(0, self.warmup, self.horizon),
            "first_room_green": TimeWeightedArea(0, self.warmup, self.horizon),
            "second_intervention": TimeWeightedArea(0, self.warmup, self.horizon),
        }

        self._set_initial_capacities()
        self._schedule_arrivals()
        self._schedule_first_shift_change()

    def _current_shift(self, time: float) -> str:
        hour = int((time % 1440.0) // 60.0)
        return "day" if 9 <= hour < 21 else "night"

    def _apply_shift_capacities(self, shift: str, time: float) -> None:
        p = self.params
        shift_key = "day_09_00_to_21_00" if shift == "day" else "night_21_00_to_09_00"
        admin = p["registration"]["staffing"][shift_key]
        nurses = p["triage"]["staffing"][shift_key]
        doctor_cfg = p["treatment_areas"]["doctors"][shift_key]
        extra_nurses = int(self.scenario.get("extra_triage_nurses_per_shift", 0))
        extra_docs = self.scenario.get(
            "doctor_additions_day" if shift == "day" else "doctor_additions_night",
            {},
        )
        self._set_capacity("admin", admin, time)
        self._set_capacity("triage", nurses + extra_nurses, time)
        for team in DOCTOR_TEAMS:
            added_doc = int(extra_docs.get(team, 0))
            if added_doc < 0:
                raise ValueError(f"Doctor additions for {team} cannot be negative")
            self._set_capacity(f"doctor_{team}", doctor_cfg[team] + added_doc, time)

    def _set_initial_capacities(self) -> None:
        self._apply_shift_capacities(self._current_shift(0.0), 0.0)

    def _set_capacity(self, resource: str, new_capacity: int, time: float) -> None:
        self.resource_capacity_area[resource].set(time, new_capacity)
        self.capacity[resource] = int(new_capacity)

    def _change_busy(self, resource: str, delta: int, time: float) -> None:
        new_value = self.busy[resource] + delta
        if new_value < 0:
            raise AssertionError(f"Negative busy count for {resource}")
        self.resource_busy_area[resource].set(time, new_value)
        self.busy[resource] = new_value

    def _change_room_occupancy(self, room: str, delta: int, time: float) -> None:
        new_value = self.room_occupancy[room] + delta
        if new_value < 0 or new_value > self.room_capacity[room]:
            raise AssertionError(f"Treatment-place capacity violation in {room}: {new_value}")
        self.room_occupancy_area[room].set(time, new_value)
        self.room_occupancy[room] = new_value

    def _schedule(self, time: float, event_type: str, patient_id: int | None = None) -> None:
        if time >= self.horizon:
            return
        if time < self.now - 1e-9:
            raise AssertionError("Cannot schedule an event in the past")
        self._event_seq += 1
        heapq.heappush(
            self.event_calendar,
            (float(time), EVENT_ORDER[event_type], self._event_seq, event_type, patient_id),
        )

    def _schedule_arrivals(self) -> None:
        rate_multiplier = float(self.scenario.get("arrival_rate_multiplier", 1.0))
        arrivals = generate_arrivals(self.rates_path, self.horizon, self.rng, rate_multiplier=rate_multiplier)
        for time, priority in arrivals:
            patient_id = self.next_patient_id
            self.next_patient_id += 1
            self.patients[patient_id] = Patient(
                patient_id=patient_id,
                arrival_time=time,
                model_priority=priority,
            )
            self._schedule(time, "ARRIVAL", patient_id)
        self.total_scheduled_arrivals = len(arrivals)

    def _schedule_first_shift_change(self) -> None:
        self._schedule(9 * 60.0, "SHIFT_CHANGE")

    def _handle_shift_change(self) -> None:
        shift = self._current_shift(self.now)
        self._apply_shift_capacities(shift, self.now)
        self._update_first_room_queue_areas()

        next_change = self.now + 12 * 60.0
        self._schedule(next_change, "SHIFT_CHANGE")

    def _set_queue_area(self, name: str, queue: list[int]) -> None:
        self.queue_area[name].set(self.now, len(queue))

    def _enqueue_registration(self, patient_id: int) -> None:
        self.registration_queue.append(patient_id)
        self._set_queue_area("registration", self.registration_queue)

    def _enqueue_triage(self, patient_id: int) -> None:
        self.triage_queue.append(patient_id)
        self._set_queue_area("triage", self.triage_queue)

    def _update_first_room_queue_areas(self) -> None:
        counts = {room: 0 for room in ROOMS}
        for pid in self.first_intervention_queue:
            patient = self.patients[pid]
            room = self._room_for_new_treatment(patient)
            counts[room] += 1
        for room in ROOMS:
            self.queue_area[f"first_room_{room}"].set(self.now, counts[room])

    def _update_green_subgroup_queue_areas(self) -> None:
        ft_count = 0
        ord_count = 0
        for pid in self.first_intervention_queue:
            p = self.patients[pid]
            if p.revealed_priority == "green":
                if p.fast_track_assigned:
                    ft_count += 1
                else:
                    ord_count += 1
        self.queue_area["first_green_fast_track"].set(self.now, ft_count)
        self.queue_area["first_green_ordinary"].set(self.now, ord_count)

    def _enqueue_first(self, patient_id: int) -> None:
        self.first_intervention_queue.append(patient_id)
        priority = self.patients[patient_id].revealed_priority
        self._set_queue_area(f"first_{priority}", [
            pid for pid in self.first_intervention_queue
            if self.patients[pid].revealed_priority == priority
        ])
        if priority == "green":
            self._update_green_subgroup_queue_areas()
        self._update_first_room_queue_areas()

    def _remove_first(self, patient_id: int) -> None:
        self.first_intervention_queue.remove(patient_id)
        priority = self.patients[patient_id].revealed_priority
        self._set_queue_area(f"first_{priority}", [
            pid for pid in self.first_intervention_queue
            if self.patients[pid].revealed_priority == priority
        ])
        if priority == "green":
            self._update_green_subgroup_queue_areas()
        self._update_first_room_queue_areas()

    def _enqueue_second(self, patient_id: int) -> None:
        self.second_intervention_queue.append(patient_id)
        self._set_queue_area("second_intervention", self.second_intervention_queue)

    def _remove_second(self, patient_id: int) -> None:
        self.second_intervention_queue.remove(patient_id)
        self._set_queue_area("second_intervention", self.second_intervention_queue)

    def _handle_event(self, event_type: str, patient_id: int | None) -> None:
        if event_type == "SHIFT_CHANGE":
            self._handle_shift_change()
            return

        if patient_id is None:
            raise AssertionError(f"Patient event {event_type} requires a patient ID")
        patient = self.patients[patient_id]

        if event_type == "ARRIVAL":
            self._enqueue_registration(patient_id)

        elif event_type == "REGISTRATION_COMPLETE":
            patient.registration_end = self.now
            self._change_busy("admin", -1, self.now)
            self._enqueue_triage(patient_id)

        elif event_type == "TRIAGE_COMPLETE":
            patient.triage_end = self.now
            self._change_busy("triage", -1, self.now)
            patient.revealed_priority = patient.model_priority
            patient.treatment_queue_entry = self.now
            if patient.revealed_priority == "green" and self.scenario.get("fast_track_enabled", False):
                eligible_fraction = float(self.scenario.get("fast_track_eligible_green_fraction", 0.5))
                patient.fast_track_assigned = bool(self.rng.random() < eligible_fraction)
            self._enqueue_first(patient_id)

        elif event_type == "FIRST_COMPLETE":
            patient.first_intervention_end = self.now
            assert patient.first_doctor_team is not None
            self._change_busy(f"doctor_{patient.first_doctor_team}", -1, self.now)
            ready_time = self.now + float(patient.miscellaneous_duration)
            self._schedule(ready_time, "SECOND_READY", patient_id)

        elif event_type == "SECOND_READY":
            patient.second_intervention_ready = self.now
            self._enqueue_second(patient_id)

        elif event_type == "SECOND_COMPLETE":
            patient.second_intervention_end = self.now
            assert patient.second_doctor_team is not None
            self._change_busy(f"doctor_{patient.second_doctor_team}", -1, self.now)
            patient.medical_discharge = self.now
            patient.completed = True
            self.completed_patient_ids.append(patient_id)
            assert patient.treatment_room is not None
            self._change_room_occupancy(patient.treatment_room, -1, self.now)

        else:
            raise ValueError(f"Unknown event type: {event_type}")

    def _start_registration(self) -> None:
        while self.registration_queue and self.busy["admin"] < self.capacity["admin"]:
            patient_id = self.registration_queue.pop(0)
            self._set_queue_area("registration", self.registration_queue)
            patient = self.patients[patient_id]
            patient.registration_start = self.now
            reg = self.input_spec["registration_time"]["parameters_minutes"]
            duration = float(self.rng.uniform(reg["minimum"], reg["maximum"]))
            self._change_busy("admin", 1, self.now)
            self._schedule(self.now + duration, "REGISTRATION_COMPLETE", patient_id)

    def _start_triage(self) -> None:
        while self.triage_queue and self.busy["triage"] < self.capacity["triage"]:
            patient_id = self.triage_queue.pop(0)
            self._set_queue_area("triage", self.triage_queue)
            patient = self.patients[patient_id]
            patient.triage_start = self.now
            triage_params = self.input_spec["triage_time"]["parameters"]
            triage_seconds = float(self.rng.lognormal(
                triage_params["mu_log_seconds"], triage_params["sigma_log_seconds"]
            ))
            self._change_busy("triage", 1, self.now)
            self._schedule(self.now + triage_seconds / 60.0, "TRIAGE_COMPLETE", patient_id)

    def _doctor_team_for(self, patient: Patient) -> str:
        # Fast-track is a Green-patient priority class, not a separate doctor pool.
        if patient.revealed_priority == "green" and self._current_shift(self.now) == "night":
            return "yellow"
        return str(patient.revealed_priority)

    def _room_for_new_treatment(self, patient: Patient) -> str:
        # Fast-track patients use existing Green places by day and Yellow places at night.
        if patient.revealed_priority == "green" and self._current_shift(self.now) == "night":
            return "yellow"
        return str(patient.revealed_priority)

    def _next_second_patient_for_team(self, team: str) -> int | None:
        candidates = [
            pid for pid in self.second_intervention_queue
            if self._doctor_team_for(self.patients[pid]) == team
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda pid: (self.patients[pid].second_intervention_ready, pid))

    def _next_first_patient_for_team(self, team: str) -> int | None:
        candidates = []
        for pid in self.first_intervention_queue:
            patient = self.patients[pid]
            if self._doctor_team_for(patient) != team:
                continue
            room = self._room_for_new_treatment(patient)
            if self.room_occupancy[room] >= self.room_capacity[room]:
                continue
            candidates.append(pid)
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda pid: (
                PRIORITY_RANK[self.patients[pid].revealed_priority],
                0 if self.patients[pid].fast_track_assigned else 1,
                self.patients[pid].treatment_queue_entry,
                pid,
            ),
        )

    def _start_second_intervention(self, patient_id: int, team: str) -> None:
        patient = self.patients[patient_id]
        self._remove_second(patient_id)
        patient.second_intervention_start = self.now
        patient.second_doctor_team = team
        self._change_busy(f"doctor_{team}", 1, self.now)
        duration = float(patient.second_intervention_duration)
        self._schedule(self.now + duration, "SECOND_COMPLETE", patient_id)

    def _start_first_intervention(self, patient_id: int, team: str) -> None:
        patient = self.patients[patient_id]
        self._remove_first(patient_id)
        room = self._room_for_new_treatment(patient)
        patient.treatment_room = room
        patient.treatment_start = self.now
        patient.first_doctor_team = team

        priority = patient.revealed_priority
        mean_by_priority = self.scenario.get(
            "treatment_mean_minutes_by_priority",
            self.treatment_calibration["calibrated_total_treatment_time_mean_minutes"],
        )
        treatment_mean = float(mean_by_priority[priority])
        cv_by_priority = self.scenario.get("treatment_time_cv_by_priority", {})
        treatment_cv = float(cv_by_priority.get(
            priority,
            self.scenario.get(
                "treatment_time_cv",
                self.treatment_calibration["assumptions"]["treatment_time_cv"],
            ),
        ))
        treatment_sigma = math.sqrt(math.log(1.0 + treatment_cv ** 2))
        treatment_mu = math.log(treatment_mean) - 0.5 * treatment_sigma ** 2
        total = float(self.rng.lognormal(treatment_mu, treatment_sigma))
        fraction_cfg = self.input_spec["treatment_stage_allocation"]["first_intervention_fraction"]
        first_fraction = float(self.rng.triangular(
            fraction_cfg["minimum"], fraction_cfg["mode"], fraction_cfg["maximum"]
        ))
        first_duration = total * first_fraction
        second_fraction = self.input_spec["treatment_stage_allocation"]["second_intervention_fraction"]["fraction"]
        second_duration = total * second_fraction
        misc_mult = float(self.scenario.get("miscellaneous_duration_multiplier", 1.0))
        if misc_mult < 0:
            raise ValueError("Miscellaneous duration multiplier cannot be negative")
        miscellaneous_duration = (total - first_duration - second_duration) * misc_mult
        total = first_duration + miscellaneous_duration + second_duration

        patient.total_treatment_duration = total
        patient.first_intervention_duration = first_duration
        patient.second_intervention_duration = second_duration
        patient.miscellaneous_duration = miscellaneous_duration

        self._change_room_occupancy(room, 1, self.now)
        self._change_busy(f"doctor_{team}", 1, self.now)
        self._schedule(self.now + first_duration, "FIRST_COMPLETE", patient_id)

    def _dispatch_treatment(self) -> None:
        for team in DOCTOR_TEAMS:
            while self.busy[f"doctor_{team}"] < self.capacity[f"doctor_{team}"]:
                # Second interventions have priority over first interventions
                # for the same currently eligible doctor pool.
                second_pid = self._next_second_patient_for_team(team)
                if second_pid is not None:
                    self._start_second_intervention(second_pid, team)
                    continue

                first_pid = self._next_first_patient_for_team(team)
                if first_pid is None:
                    break
                self._start_first_intervention(first_pid, team)

    def _dispatch(self) -> None:
        self._start_registration()
        self._start_triage()
        self._dispatch_treatment()

    def _assert_invariants(self) -> None:
        for resource, count in self.busy.items():
            if count < 0:
                raise AssertionError(f"Negative resource busy count: {resource}")
        for room, count in self.room_occupancy.items():
            if not 0 <= count <= self.room_capacity[room]:
                raise AssertionError(f"Room capacity exceeded: {room}")
        all_queues = (
            self.registration_queue + self.triage_queue
            + self.first_intervention_queue + self.second_intervention_queue
        )
        if len(all_queues) != len(set(all_queues)):
            raise AssertionError("A patient appears in more than one waiting queue")
        for patient in self.patients.values():
            if patient.completed and patient.treatment_room is not None:
                # Completed patients have released their place; the room field is
                # retained as history, so occupancy is checked separately.
                pass
            if patient.total_treatment_duration is not None:
                parts = (
                    patient.first_intervention_duration
                    + patient.miscellaneous_duration
                    + patient.second_intervention_duration
                )
                if not math.isclose(parts, patient.total_treatment_duration, rel_tol=1e-9, abs_tol=1e-8):
                    raise AssertionError("Treatment-stage durations do not sum to total duration")

    def run(self) -> dict[str, Any]:
        while self.event_calendar:
            time, _, _, event_type, patient_id = heapq.heappop(self.event_calendar)
            if time >= self.horizon:
                break
            if time < self.now - 1e-9:
                raise AssertionError("Event calendar moved backward")
            self.now = time
            self._handle_event(event_type, patient_id)
            self._dispatch()
            if self.debug_invariants:
                self._assert_invariants()

        # Finalize time-weighted areas at the horizon.
        for tracker in self.resource_busy_area.values():
            tracker.finish()
        for tracker in self.resource_capacity_area.values():
            tracker.finish()
        for tracker in self.room_occupancy_area.values():
            tracker.finish()
        for tracker in self.room_capacity_area.values():
            tracker.finish()
        for tracker in self.queue_area.values():
            tracker.finish()

        return self.summary()

    @staticmethod
    def _mean(values: list[float]) -> float | None:
        return float(np.mean(values)) if values else None

    def summary(self) -> dict[str, Any]:
        cohort = [
            p for p in self.patients.values()
            if p.arrival_time >= self.warmup
        ]
        measured_completed = [p for p in cohort if p.completed]

        def _stage_km(
            group: list[Patient],
            start_attr: str,
            end_attr: str,
        ) -> dict[str, Any]:
            durations: list[float] = []
            events: list[bool] = []
            for p in group:
                start_val = getattr(p, start_attr)
                if start_val is None:
                    continue
                end_val = getattr(p, end_attr)
                if end_val is not None:
                    durations.append(float(end_val - start_val))
                    events.append(True)
                else:
                    durations.append(max(0.0, float(self.horizon - start_val)))
                    events.append(False)
            return kaplan_meier_summary(durations, events)

        def patient_metrics(group: list[Patient]) -> dict[str, Any]:
            reg_km = _stage_km(group, "arrival_time", "registration_start")
            triage_km = _stage_km(group, "registration_end", "triage_start")
            wait_km = _stage_km(group, "triage_end", "treatment_start")
            # Primary ED LOS: registration completion -> medical exit from modeled ED treatment area.
            ed_los_km = _stage_km(group, "registration_end", "medical_discharge")
            treat_los_km = _stage_km(group, "treatment_start", "medical_discharge")
            total_km = _stage_km(group, "arrival_time", "medical_discharge")
            return {
                "cohort_patients": len(group),
                "completed_patients": ed_los_km["n_observed"],
                "wait_eligible_patients": wait_km["n_eligible"],
                "wait_observed_patients": wait_km["n_observed"],
                "wait_censored_patients": wait_km["n_censored"],
                "ed_los_eligible_patients": ed_los_km["n_eligible"],
                "ed_los_censored_patients": ed_los_km["n_censored"],
                "mean_registration_wait_minutes": reg_km["km_rmst"],
                "mean_triage_wait_minutes": triage_km["km_rmst"],
                "mean_wait_to_first_medical_observation_minutes": wait_km["km_rmst"],
                "observed_mean_wait_to_first_medical_observation_minutes": wait_km["observed_mean"],
                "median_wait_to_first_medical_observation_minutes": wait_km["km_median"],
                "mean_ed_los_minutes": ed_los_km["km_rmst"],
                "observed_mean_ed_los_minutes": ed_los_km["observed_mean"],
                "median_ed_los_minutes": ed_los_km["km_median"],
                "mean_treatment_room_los_minutes": treat_los_km["km_rmst"],
                "observed_mean_treatment_room_los_minutes": treat_los_km["observed_mean"],
                "mean_total_modeled_ed_time_minutes": total_km["km_rmst"],
                "observed_mean_total_modeled_ed_time_minutes": total_km["observed_mean"],
            }

        by_priority: dict[str, dict[str, Any]] = {}
        for priority in ("orange", "yellow", "green"):
            group = [p for p in cohort if p.revealed_priority == priority]
            by_priority[priority] = patient_metrics(group)

        by_green_subgroup = {
            "green_fast_track": patient_metrics([
                p for p in cohort if p.revealed_priority == "green" and p.fast_track_assigned
            ]),
            "green_ordinary": patient_metrics([
                p for p in cohort if p.revealed_priority == "green" and not p.fast_track_assigned
            ]),
        }

        def _effective_room(p: Patient) -> str | None:
            if p.treatment_room is not None:
                return p.treatment_room
            if p.revealed_priority is not None:
                return self._room_for_new_treatment(p)
            return None

        by_treatment_room: dict[str, dict[str, Any]] = {}
        for room in ROOMS:
            group = [p for p in cohort if _effective_room(p) == room]
            by_treatment_room[room] = patient_metrics(group)

        cohort_censoring_summary = {
            "cohort_arrivals": len(cohort),
            "cohort_registered": sum(1 for p in cohort if p.registration_end is not None),
            "cohort_triaged": sum(1 for p in cohort if p.triage_end is not None),
            "cohort_started_treatment": sum(1 for p in cohort if p.treatment_start is not None),
            "cohort_completed": len(measured_completed),
            "cohort_censored_in_registration": sum(1 for p in cohort if p.registration_end is None),
            "cohort_censored_in_triage": sum(
                1 for p in cohort if p.registration_end is not None and p.triage_end is None
            ),
            "cohort_censored_waiting_first_treatment": sum(
                1 for p in cohort if p.triage_end is not None and p.treatment_start is None
            ),
            "cohort_censored_in_treatment": sum(
                1 for p in cohort if p.treatment_start is not None and not p.completed
            ),
        }

        resource_utilization = {}
        for resource, busy_tracker in self.resource_busy_area.items():
            busy_area = busy_tracker.area
            capacity_area = self.resource_capacity_area[resource].area
            resource_utilization[resource] = (busy_area / capacity_area) if capacity_area > 0 else None

        room_utilization = {}
        for room in ROOMS:
            cap_area = self.room_capacity_area[room].area
            room_utilization[room] = self.room_occupancy_area[room].area / cap_area if cap_area > 0 else None

        queue_means = {name: tracker.mean() for name, tracker in self.queue_area.items()}
        arrival_table = pd.read_csv(self.rates_path)
        daily_category_rates = arrival_table[["green_rate", "yellow_rate", "orange_rate"]].sum() / 7.0
        arrival_takt = {key.replace("_rate", ""): 1440.0 / float(value) for key, value in daily_category_rates.items()}
        arrival_class_mix = (arrival_table[["green_rate", "yellow_rate", "orange_rate"]].sum() /
                             arrival_table[["green_rate", "yellow_rate", "orange_rate"]].sum().sum())
        return {
            "seed": self.seed,
            "horizon_days": self.horizon / 1440.0,
            "warmup_days_excluded_from_patient_kpis": self.warmup / 1440.0,
            "measurement_days": (self.horizon - self.warmup) / 1440.0,
            "scheduled_arrivals": self.total_scheduled_arrivals,
            "patients_completed_total": len(self.completed_patient_ids),
            "patients_completed_in_measurement_window": len(measured_completed),
            "patients_remaining_at_horizon": len(self.patients) - len(self.completed_patient_ids),
            "cohort_censoring_summary": cohort_censoring_summary,
            "overall_cohort": patient_metrics(cohort),
            "completed_by_priority": by_priority,
            "completed_by_green_subgroup": by_green_subgroup,
            "completed_by_treatment_room": by_treatment_room,
            "resource_utilization": resource_utilization,
            "ed_treatment_place_utilization": room_utilization,
            "ed_treatment_place_capacity": dict(self.room_capacity),
            "time_average_queue_lengths": queue_means,
            "arrival_profile_implied_takt_minutes": arrival_takt,
            "arrival_profile_implied_class_mix": {k.replace("_rate", ""): float(v) for k, v in arrival_class_mix.items()},
            "model_boundary_note": "ED treatment-area exit only; no inpatient ward beds or boarding are modeled.",
            "estimand_note": (
                "Waiting times and ED LOS (registration completion to medical exit) are summarized over the "
                "post-warmup arrival cohort using Kaplan-Meier restricted mean survival time (RMST) to account "
                "for right-censored patients remaining at the simulation horizon without inventing completion times."
            ),
        }
