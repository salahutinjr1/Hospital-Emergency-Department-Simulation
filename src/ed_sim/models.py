from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Patient:
    patient_id: int
    arrival_time: float
    model_priority: str  # latent class from the priority-specific arrival stream
    revealed_priority: str | None = None

    registration_start: float | None = None
    registration_end: float | None = None
    triage_start: float | None = None
    triage_end: float | None = None
    treatment_queue_entry: float | None = None

    treatment_start: float | None = None
    first_intervention_end: float | None = None
    second_intervention_ready: float | None = None
    second_intervention_start: float | None = None
    second_intervention_end: float | None = None
    medical_discharge: float | None = None

    treatment_room: str | None = None
    first_doctor_team: str | None = None
    second_doctor_team: str | None = None

    total_treatment_duration: float | None = None
    first_intervention_duration: float | None = None
    miscellaneous_duration: float | None = None
    second_intervention_duration: float | None = None

    fast_track_assigned: bool = False
    completed: bool = False
