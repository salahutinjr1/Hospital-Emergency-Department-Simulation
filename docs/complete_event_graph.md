# Complete Event Graph Specification — Emergency Department Simulation

**Model type:** Discrete-Event Simulation (DES), Event Graph / next-event approach  
**Reference case:** Castanheira-Pinto et al. (2021), public hospital ED in northern Portugal  
**Time unit:** minutes  
**Horizon:** 90 simulated days (129,600 minutes)  
**Replications:** 30 independent runs per experiment

---

## 1. Model purpose and boundary

The model evaluates how patient waiting, treatment-room congestion, and staff utilization respond to changes in ED staffing, fast-track routing, and treatment-place capacity.

### Included
1. Patient arrivals by weekday, hour, and modeled priority stream.
2. Registration queue and administrative staff.
3. Triage queue, triage nurses, and priority reveal/assignment.
4. Orange, Yellow, and Green treatment queues.
5. Treatment-place capacity and eligible doctor resources.
6. First medical intervention.
7. Miscellaneous treatment-room actions.
8. Second medical intervention, with priority over first-intervention requests.
9. Medical discharge from the modeled treatment room.
10. Day/night shift changes and staffing capacity updates.

### Excluded in the current model
- Inpatient bed occupancy and boarding after an inpatient admission decision.
- A probabilistic split between home discharge and inpatient admission.
- Diagnosis-specific treatment pathways.
- Detailed laboratory, imaging, pharmacy, and specialty consultation processes.

**Boundary note:** The model's "medical discharge" means exit from the modeled ED treatment room. It does not model downstream inpatient bed allocation, so inpatient bed capacity is outside the modeled scope.

---

## 2. Event Graph notation

- **Event:** An instantaneous change at a simulation time, such as a patient arrival or registration completion.
- **Activity:** A process that takes time, such as registration or a medical intervention.
- **Queue:** Patients waiting for a required resource.
- **Resource:** A limited-capacity staff member or treatment place.
- **Scheduled event:** An event placed in the future-event list and executed when the simulation clock reaches its time.
- **Condition:** A rule that must be true before an event/action can occur.

The simulation clock jumps from one scheduled event to the next; it does not advance one second at a time.

---

## 3. Overall patient flow

```mermaid
flowchart TD
    A(("E1 Patient Arrival")) --> RQ["Registration Queue (FIFO)"]
    RQ -->|"Admin staff available"| RS(("E2 Registration Starts"))
    RS --> RC(("E3 Registration Completes"))
    RC --> TQ["Triage Queue (FIFO)"]
    TQ -->|"Triage nurse available"| TS(("E4 Triage Starts"))
    TS --> TC(("E5 Triage Completes / Priority Revealed"))
    TC --> OQ["Orange Queue"]
    TC --> YQ["Yellow Queue"]
    TC --> GQ["Green Queue"]
    OQ -->|"Eligible doctor + place available"| TB(("E6 Treatment Starts"))
    YQ -->|"Eligible doctor + place available"| TB
    GQ -->|"Eligible doctor + place available"| TB
    TB --> F(("E7 First Intervention Completes"))
    F --> M["Miscellaneous Actions — patient keeps treatment place"]
    M --> SQ["Second Intervention Queue"]
    SQ -->|"Eligible doctor available; second-intervention queue has priority"| S(("E8 Second Intervention Starts"))
    S --> SC(("E9 Second Intervention Completes"))
    SC --> D(("E10 Medical Discharge"))
    D --> OUT["Patient exits modeled ED treatment room"]
    SHIFT(("E11 Shift Change")) --> RES["Update staff capacities"]
    RES --> RQ
    RES --> TQ
    RES --> OQ
    RES --> YQ
    RES --> GQ
    RES --> SQ
```

The three priority queues are separate because the reference hospital uses dedicated treatment teams. At night, Green patients are routed to the Yellow treatment area because the reference configuration has no Green doctor team on the night shift.

---

## 4. Arrival-process interpretation — important

Figure 6 provides hourly average arrival rates separately for Green, Yellow, and Orange patients, by day of week.

To preserve those data while representing priority as assigned at triage:

1. Generate arrivals from three priority-specific piecewise Poisson streams using the Figure 6 rates.
2. At arrival, store a hidden `model_priority` label (`orange`, `yellow`, or `green`).
3. Keep that label hidden from the triage process until triage completion.
4. At triage completion, reveal the stored label as the patient's assigned triage category.
5. Route the patient to the corresponding treatment queue.

This bookkeeping approach preserves the observed category-specific arrival rates while representing priority assignment as occurring at triage, avoiding double-sampling from the overall percentages.

The published category proportions (Orange 8.2%, Yellow 46.9%, Green 41.2%, Blue 3.5%, Red 0.2%) are useful as a consistency check. The modeled Figure 6 streams aggregate Blue with Green and exclude Red. Because the percentages and hourly graph may be rounded, compare the aggregate rates rather than forcing exact equality.

---

## 5. Events and transition rules

### E1 — Patient Arrival
**Trigger:** Next arrival time generated from the applicable weekday/hour/priority-specific rate.

**Actions**
1. Create a unique patient ID.
2. Record arrival time.
3. Store a hidden model priority from the arrival stream.
4. Add patient to the registration FIFO queue.
5. Schedule the next arrival for the relevant stream, respecting changes in hourly rates.
6. If an administrative staff member is available, trigger E2.

**Condition:** Arrival time must be before the 90-day horizon.

### E2 — Registration Starts
**Condition:** Registration queue is nonempty and available administrative staff capacity is greater than zero.

**Actions**
1. Remove the oldest patient from registration queue.
2. Allocate one administrative staff member.
3. Record registration start time.
4. Sample registration duration from Uniform(3, 5) minutes.
5. Schedule E3 at start time + sampled duration.

### E3 — Registration Completes
**Trigger:** Scheduled registration completion.

**Actions**
1. Record registration end time and registration waiting/duration measures.
2. Release the administrative staff member.
3. Add the patient to the triage FIFO queue.
4. If a triage nurse is available, trigger E4.
5. If registration queue has waiting patients and admin capacity is available, trigger E2.

### E4 — Triage Starts
**Condition:** Triage queue is nonempty and a triage nurse is available.

**Actions**
1. Remove the oldest patient from triage queue.
2. Allocate one triage nurse.
3. Record triage start time.
4. Sample triage duration using the published lognormal parameters.
5. Schedule E5 at start time + sampled triage duration.

**Distribution:** `Lognormal(mu=4.58096, sigma=0.554615)` in seconds, converted to minutes.

### E5 — Triage Completes / Priority Revealed
**Trigger:** Scheduled triage completion.

**Actions**
1. Release the triage nurse.
2. Record triage completion and triage waiting/duration.
3. Reveal the patient's hidden model priority.
4. Route Orange to Orange queue, Yellow to Yellow queue, and Green to Green queue (or Yellow area at night).
5. Trigger the relevant treatment-start logic if eligible doctor and treatment-place capacity are available.
6. If triage queue is nonempty and a nurse is available, trigger E4.

### E6 — Treatment Starts / First Intervention Begins
**Condition:** Patient is waiting in the relevant priority queue AND both an eligible doctor and a treatment place are available.

**Selection rule**
- Highest urgency first: Orange, then Yellow, then Green.
- FIFO among patients of equal priority.
- At night, Green patients use the Yellow treatment team/area.
- A patient can enter only when both doctor and treatment place are available.

**Actions**
1. Select the highest-priority eligible waiting patient.
2. Allocate one treatment place.
3. Allocate one eligible doctor for the first intervention.
4. Record treatment-room entry and first-intervention start.
5. Sample total treatment-room duration from the provisional model.
6. Sample first-intervention fraction from the provisional triangular fraction model.
7. Schedule E7 at first-intervention start + first-intervention duration.

**Provisional treatment-time assumptions (not hospital measurements)**
- Total treatment-room duration: Lognormal with mean 60 minutes and coefficient of variation 0.60.
- First intervention fraction: Triangular(0.125, 0.15, 0.20) of total duration.
- Second intervention: 0.05 of total duration.
- Miscellaneous actions: remaining duration.
- The triangular parameters are a documented correction assumption because the paper prints an invalid order (minimum 15%, mode 12.5%, maximum 20%).

### E7 — First Intervention Completes
**Trigger:** First intervention completion time.

**Actions**
1. Release the doctor.
2. Record first-intervention end time.
3. Keep the patient occupying the treatment place.
4. Schedule E8's second-intervention request/start eligibility after the miscellaneous-actions interval.
5. Immediately attempt to start another waiting patient's first intervention using the newly released doctor, subject to priority and resource rules.

**Important:** The patient remains in the treatment place while miscellaneous actions occur. The doctor is released in this simplified interpretation of the reference paper.

### E8 — Second Intervention Becomes Ready / Starts
This stage has a readiness event and a resource-dependent start condition.

**Readiness trigger:** First intervention end + miscellaneous-actions duration.

**Condition to start:** At least one eligible doctor is available.

**Priority rule:** Patients ready for the second intervention take precedence over patients waiting for a first intervention.

**Actions**
1. Add patient to second-intervention priority queue when ready.
2. When an eligible doctor becomes available, select the oldest patient from the second-intervention queue before any first-intervention request.
3. Allocate doctor.
4. Record second-intervention start.
5. Schedule E9 after 5% of total treatment duration.

### E9 — Second Intervention Completes
**Trigger:** Scheduled second-intervention completion.

**Actions**
1. Release the doctor.
2. Record second-intervention completion.
3. Trigger E10 medical discharge immediately.
4. Before serving first-intervention requests, check if another patient is waiting for a second intervention.

### E10 — Medical Discharge
**Trigger:** Second intervention completion.

**Actions**
1. Record medical discharge time.
2. Release the treatment place.
3. Calculate total treatment-room length of stay.
4. Record final patient outcome as `exited_modeled_treatment_room`.
5. Attempt to admit the next eligible patient from priority queues.

**Boundary:** This is not a modeled inpatient admission or home-discharge probability. Those outcomes are outside the current model boundary.

### E11 — Shift Change
**Trigger:** Every day at 09:00 and 21:00.

**Actions**
1. Update administrative staff, triage nurses, and doctors to the new shift capacity.
2. Do not interrupt activities already in progress.
3. If capacity increases, start waiting work while capacity is available.
4. If capacity decreases, do not forcibly cancel ongoing service; no new service starts on resources above the new capacity until active work finishes.
5. Re-evaluate all queues after the capacity update.

**Reference staffing**

| Resource | Day 09:00–21:00 | Night 21:00–09:00 |
|---|---:|---:|
| Administrative staff | 2 | 1 |
| Triage nurses | 3 | 1 |
| Orange doctors | 2 | 2 |
| Yellow doctors | 3 | 2 |
| Green doctors | 2 | 0 |

Treatment-place capacities in the reference configuration: Green 22, Yellow 15, Orange 20.

---

## 6. Resource-allocation policy

### First-intervention requests
1. Orange queue first.
2. Yellow queue second.
3. Fast-track eligible Green queue third (when fast-track priority is enabled).
4. Ordinary Green queue fourth.
5. FIFO within each priority class.

Fast-track is a within-Green priority subclass using existing Green doctors and places by day and existing Yellow doctors and places at night; it adds no separate doctors or rooms.

### Second-intervention requests
Second-intervention requests have priority over all first-intervention requests for the same eligible doctor pool, as described in the reference paper.

### Resource eligibility
- Orange patients use Orange team.
- Yellow patients use Yellow team.
- Green patients use Green team during the day.
- Green patients are routed to Yellow team/area at night.
- A doctor cannot serve two patients simultaneously.
- A treatment place cannot hold two patients simultaneously.

### Shift reductions
If the shift capacity drops while more staff are actively occupied than the new capacity, let existing services finish. Do not start new services on excess capacity. This avoids interrupting clinical work.

---

## 7. Patient record and timestamps

Record at least:
- `patient_id`
- `arrival_time`
- `hidden_model_priority`
- `registration_start_time`
- `registration_end_time`
- `triage_start_time`
- `triage_end_time`
- `revealed_priority`
- `treatment_queue_entry_time`
- `treatment_room_entry_time`
- `first_intervention_start_time`
- `first_intervention_end_time`
- `second_intervention_ready_time`
- `second_intervention_start_time`
- `second_intervention_end_time`
- `medical_discharge_time`
- `registration_wait_minutes`
- `triage_wait_minutes`
- `wait_to_first_medical_observation_minutes`
- `second_intervention_wait_minutes`
- `treatment_room_length_of_stay_minutes`

---

## 8. Performance measures

Calculate per replication and then summarize across 30 replications:
1. Mean wait to first medical observation by priority.
2. Mean number waiting for first medical observation by priority.
3. Mean registration waiting time.
4. Mean triage waiting time.
5. Mean ED length of stay (`registration_end` to `medical_discharge`, separated from treatment-room LOS and total arrival-to-exit time).
6. Medical staff utilization by team and shift.
7. Triage nurse utilization.
8. Administrative staff utilization.
9. Treatment-place utilization by room.
10. Cohort eligible, completed, and horizon-censored patient counts (summarized with Kaplan-Meier RMST).

Use 95% confidence intervals for scenario comparisons. Patients still in the system at the 90-day cutoff are tracked as censored observations rather than completed discharges.

---

## 9. Experiments supported by this model

At minimum, compare:
- Baseline staffing and capacities.
- One additional triage nurse.
- Fast-track stream for eligible low-acuity Green patients.
- Increased treatment-place capacity.

**Fast-track caveat:** Define the fast-track eligibility rule and the staff/space it uses before running the experiment. It must not simply make Green patients wait less by assumption.

**Capacity caveat:** Increasing treatment places only helps if places are a bottleneck. If doctors are the bottleneck, extra places may not reduce waiting.

**Inpatient bed caveat:** The current model cannot evaluate adding inpatient beds because it does not model admitted patients boarding while waiting for an inpatient bed.

---

## 10. Verification checklist

The code must test:
1. No patient starts a stage before completing its predecessor.
2. No resource is allocated to more than one patient at a time.
3. Resource occupancy never exceeds effective capacity.
4. Registration duration is within 3–5 minutes.
5. Every triaged patient is routed to exactly one treatment queue.
6. Every patient entering a treatment room occupies exactly one place until medical discharge.
7. Second-intervention requests are selected before first-intervention requests when both are waiting for the same eligible doctor pool.
8. Shift changes update capacities without interrupting active services.
9. Event times never move backward.
10. A fixed random seed reproduces the same replication.
11. Events beyond the 90-day horizon are not processed.
12. The event list is empty or safely ignored after the run horizon.

---

## 11. Important limitations to state in the report

- Arrival rates are digitized estimates from the paper's Figure 6, not the raw 92,978 patient records.
- The reference paper's diagnosis-specific treatment distributions are not fully available in the extracted data.
- The 60-minute mean treatment duration and 0.60 coefficient of variation are provisional assumptions used for implementation and sensitivity testing, not observed hospital values.
- The first-intervention triangular fraction is corrected provisionally because the paper's printed parameter order is invalid.
- The model ends at medical discharge from the treatment room; inpatient bed occupancy and inpatient admission probability are excluded.
- Published baseline KPIs serve as aggregate comparison targets, while patient-level validation requires raw hospital records.
