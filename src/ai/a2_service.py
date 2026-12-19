"""Serializable, patient-scoped A2 service contract for API/dashboard callers."""

from __future__ import annotations

from numbers import Real
from typing import Any, Mapping, Sequence

from src.ai.a2_data import A2DataLoader
from src.ai.a2_evaluation import evaluate_calibration_matrix
from src.ai.a2_forecaster import (
    A2Forecaster,
    ForecastRequest,
)
from src.ai.a2_plateau import A2PlateauAdapter, PlateauResult
from src.ai.a2_preparation import (
    MEASUREMENT_RULES,
    STAGE_ORDER,
    A2DataPreparer,
    PreparedAssessment,
    PreparedPatientData,
)
from src.ai.a2_ranker import (
    A2PlanRanker,
    PlanComparisonScore,
    SafetyContext,
)
from src.ai.a2_source_status import (
    DEFAULT_EXOSTIM_WORKBOOK,
    ExostimSourceStatusOverlay,
)


class A2Service:
    """Orchestrate SCI-only, patient-isolated preparation and A2 interfaces.

    The service is read-only. It does not persist predictions or create reports.
    Stroke records are outside A2 execution and are never used for forecasting,
    calibration, trajectories, plateau detection, or plan ranking.
    """

    def __init__(
        self,
        loader: A2DataLoader | None = None,
        *,
        forecaster: A2Forecaster | None = None,
        plan_ranker: A2PlanRanker | None = None,
        plateau_adapter: A2PlateauAdapter | None = None,
        source_status_overlay: ExostimSourceStatusOverlay | None = None,
        use_source_status_overlay: bool = True,
    ) -> None:
        actual_loader = loader or A2DataLoader()
        overlay = source_status_overlay
        if (
            overlay is None
            and use_source_status_overlay
            and DEFAULT_EXOSTIM_WORKBOOK.is_file()
        ):
            overlay = ExostimSourceStatusOverlay.from_workbook(
                DEFAULT_EXOSTIM_WORKBOOK
            )
        self._preparer = A2DataPreparer(
            actual_loader, source_status_overlay=overlay
        )
        if forecaster is None:
            from src.ai.build_priors import (
                load_active_reviewed_evidence,
                load_prototype_forecast_evidence,
            )

            self._forecaster = A2Forecaster(evidence_registry={
                **load_active_reviewed_evidence(),
                **load_prototype_forecast_evidence(),
            })
        else:
            self._forecaster = forecaster
        self._plan_ranker = plan_ranker or A2PlanRanker()
        self._measured_sci_cohort: tuple[PreparedPatientData, ...] | None = None
        self._plateau_adapter = plateau_adapter or A2PlateauAdapter(
            ai4_check_patient=self._load_ai4_checker()
        )

    def outcome_trajectory(
        self,
        patient_id: str,
        target_field: str,
    ) -> dict[str, Any]:
        if target_field not in MEASUREMENT_RULES:
            raise ValueError(f"Undocumented outcome target: {target_field}")
        patient = self._preparer.prepare_patient(patient_id)
        if (
            patient.profile.get("condition") != "sci"
            or patient.profile.get("provenance") not in {"measured", "simulated"}
        ):
            return {
                "patient_id": patient_id,
                "target_field": target_field,
                "input_provenance": patient.profile.get("provenance"),
                "trajectory": [],
                "readiness": {
                    "ordinal_trajectory_ready": False,
                    "ordinal_reasons": (
                        "A2 trajectory support is SCI-only and requires measured provenance.",
                    ),
                    "calendar_input_ready": False,
                    "calendar_reasons": (
                        "A2 calendar trajectories are not supported.",
                    ),
                },
            }
        readiness = patient.forecast_readiness[target_field]
        rows = self._display_order(patient.assessments)
        trajectory = []
        for row in rows:
            measurement = row.measurements[target_field]
            trajectory.append(
                {
                    "assessment_stage": row.record.get("assessment_stage"),
                    "session_number": row.record.get("session_number"),
                    "assessment_date": row.record.get("assessment_date"),
                    "value": measurement.value,
                    "unit": measurement.unit,
                    "status": measurement.status,
                    "applicability_status": measurement.applicability_status,
                    "eligible_for_forecast": measurement.eligible_for_forecast,
                    "provenance": row.provenance_eligibility.provenance,
                    "source_dataset": row.provenance_eligibility.source_dataset,
                    "quality_flags": tuple(flag.code for flag in row.quality_flags),
                }
            )
        return {
            "patient_id": patient_id,
            "target_field": target_field,
            "input_provenance": patient.profile.get("provenance"),
            "trajectory": trajectory,
            "readiness": {
                "ordinal_trajectory_ready": readiness.ordinal_trajectory_ready,
                "ordinal_reasons": readiness.ordinal_reasons,
                "calendar_input_ready": readiness.calendar_input_ready,
                "calendar_reasons": readiness.calendar_reasons,
            },
        }

    def forecast(
        self,
        patient_id: str,
        target_field: str,
        request: ForecastRequest | None = None,
    ) -> dict[str, Any]:
        patient = self._preparer.prepare_patient(patient_id)
        actual_request = request or ForecastRequest.next_visit()
        history = patient.assessments
        if actual_request.origin_stage is not None:
            origin_order = STAGE_ORDER[actual_request.origin_stage]
            history = tuple(
                row
                for row in history
                if row.record.get("assessment_stage") in STAGE_ORDER
                and STAGE_ORDER[row.record["assessment_stage"]] <= origin_order
            )
        if (
            patient.profile.get("condition") != "sci"
            or patient.profile.get("provenance") != "measured"
            or actual_request.horizon_kind != "next_recorded_visit"
        ):
            return self._forecaster.forecast_patient(
                patient,
                target_field,
                actual_request,
                assessment_history=history,
            ).to_dict()

        return self._forecaster.forecast_patient(
            patient,
            target_field,
            actual_request,
            assessment_history=history,
        ).to_dict()

    def prototype_prediction_outputs(self, patient_id: str) -> dict[str, Any]:
        """Return explicitly assumption-driven prototype outputs for one SCI patient."""
        from src.ai.prototype_predictions import (
            day1_prior_bands, patient_continuous_forecasts, wisci_ordinal_forecast,
        )
        patient = self._preparer.prepare_patient(patient_id)
        provenance = patient.profile.get("provenance")
        if patient.profile.get("condition") != "sci" or provenance not in {"measured", "simulated"}:
            raise ValueError("prototype outputs require one measured or simulated SCI patient")
        if any(row.record.get("patient_id") != patient_id for row in patient.assessments):
            from src.ai.a2_data import PatientIsolationError
            raise PatientIsolationError("prototype assessment history violates patient scope")
        outcomes = ["lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii", "wisci_ii"]
        rows = []
        for row in self._display_order(patient.assessments):
            item = {"assessment_stage": row.record.get("assessment_stage"),
                    "session_number": row.record.get("session_number"),
                    "assessment_date": row.record.get("assessment_date"),
                    "provenance": row.provenance_eligibility.provenance}
            for field in outcomes:
                m = row.measurements.get(field)
                item[field] = m.value if m is not None and m.eligible_for_forecast else None
                item[f"{field}_status"] = m.status if m is not None else "missing"
            rows.append(item)
        patient_scope = {"patient_id": patient_id, "provenance": provenance, "assessments": rows}
        day1 = day1_prior_bands()
        continuous = patient_continuous_forecasts(patient_scope)
        ordinal = wisci_ordinal_forecast(patient_scope)
        ui_outcomes = []
        for field in outcomes:
            records = [{"stage": row["assessment_stage"], "value": row[field],
                        "provenance": row["provenance"], "date": row["assessment_date"] or None}
                       for row in rows if row[field] is not None]
            latest_status = next((row[f"{field}_status"] for row in reversed(rows)
                                  if row[f"{field}_status"] != "missing"), "missing")
            if field == "wisci_ii":
                forecast_item = ordinal["forecasts"]["4"]
                status, forecast_provenance = ordinal["status"], ordinal["provenance"]
                mean = forecast_item["expected_score"]
                lo = hi = None
                prototype_detail = ordinal
            else:
                prototype_detail = continuous[field]
                forecast_item = prototype_detail["forecasts"][0]
                status, forecast_provenance = prototype_detail["status"], prototype_detail["provenance"]
                mean, lo, hi = (forecast_item["predicted_mean"], forecast_item["ci_lower_80"], forecast_item["ci_upper_80"])
            unit = "ordinal_category" if field == "wisci_ii" else continuous[field]["unit"]
            ui_outcomes.append({
                "outcome": field, "unit": unit,
                "measurement_status": "valid" if records else latest_status,
                "observations": records,
                "forecast": {"status": status, "horizon": "4 weeks", "mean": mean,
                             "ci_lower_80": lo, "ci_upper_80": hi, "reason_code": None,
                             "provenance": forecast_provenance, "evidence_refs": []},
                "day1_prior_band": day1.get(field),
                "prototype_forecast": prototype_detail,
            })
        return {
            "patient_id": patient_id, "condition": "sci", "provenance": provenance,
            "input_provenance": provenance, "ais_grade": patient.profile.get("ais_grade"),
            "source_dataset": patient.profile.get("source_dataset"), "outcomes": ui_outcomes,
            "requires_clinician_signoff": True,
            "clinical_validity_claimed": False, "patient_isolation": "single_patient_only",
            "cross_patient_reads": 0,
            "day1_prior_predictive_bands": day1,
            "continuous_forecasts": continuous,
            "wisci_ii_ordinal_forecast": ordinal,
        }

    def assess_plateau(
        self,
        patient_id: str,
        target_field: str,
        forecast_history: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        patient = self._preparer.prepare_patient(patient_id)
        if (
            patient.profile.get("condition") != "sci"
            or patient.profile.get("provenance") != "measured"
        ):
            return PlateauResult(
                patient_id=patient_id,
                target_field=target_field,
                status="unavailable",
                reason="Plateau assessment requires a measured SCI patient.",
                ai4_alerts=(),
                source="AI4",
                clinician_review_required=True,
            ).to_dict()
        if any(
            item.get("patient_id") != patient_id for item in forecast_history
        ):
            raise ValueError("plateau history must be scoped to the requested patient")
        return self._plateau_adapter.assess(
            patient_id, target_field, forecast_history
        ).to_dict()

    def evaluate_calibration(self) -> dict[str, Any]:
        """Return SCI-only held-out summaries of patient-local forecasts."""
        measured_patients = [
            self._preparer.prepare_loaded_patient(
                self._preparer.loader.load_patient(measured_id)
            )
            for measured_id in self._preparer.loader.list_measured_sci_patient_ids()
        ]
        results = evaluate_calibration_matrix(
            tuple(measured_patients),
            self._forecaster,
        )
        return {
            "protocol": "patient-local Bayesian model, held-out next recorded visit",
            "input_provenance": "measured",
            "simulated_data_used": False,
            "clinical_validity_claimed": False,
            "results": tuple(result.to_dict() for result in results),
        }

    def compare_plans(
        self,
        patient_id: str,
        candidate_plans: Sequence[Mapping[str, Any]],
        safety_context: SafetyContext | None = None,
        scores: Mapping[str, PlanComparisonScore] | None = None,
    ) -> dict[str, Any]:
        patient = self._preparer.prepare_patient(patient_id)
        if (
            patient.profile.get("condition") != "sci"
            or patient.profile.get("provenance") not in {"measured", "simulated"}
            or safety_context is None
            or safety_context.patient_id != patient_id
            or not safety_context.complete
        ):
            return self._plan_ranker.compare(
                candidate_plans,
                SafetyContext(
                    patient_id=patient_id,
                    profile={},
                    latest_assessment={},
                    gait_metrics=None,
                    telemetry=None,
                    forecast_history=None,
                    provenance="unknown",
                    complete=False,
                ),
                scores,
            ).to_dict()

        provenance = str(patient.profile.get("provenance"))
        latest = (
            self._latest_measured_assessment(patient.assessments)
            if provenance == "measured"
            else next((row for row in reversed(patient.assessments)
                       if row.provenance_eligibility.provenance == "simulated"), None)
        )
        if (
            latest is None
            or safety_context.latest_assessment.get("assessment_id")
            != latest.record.get("assessment_id")
        ):
            return self._plan_ranker.compare(
                candidate_plans,
                SafetyContext(
                    patient_id=patient_id,
                    profile={},
                    latest_assessment={},
                    gait_metrics=None,
                    telemetry=None,
                    forecast_history=None,
                    provenance="unknown",
                    complete=False,
                ),
                scores,
            ).to_dict()

        verified_context = SafetyContext(
            patient_id=patient_id,
            profile=dict(patient.profile),
            latest_assessment=dict(latest.record),
            gait_metrics=safety_context.gait_metrics,
            telemetry=safety_context.telemetry,
            forecast_history=safety_context.forecast_history,
            provenance=provenance,
            complete=True,
        )
        return self._plan_ranker.compare(
            candidate_plans, verified_context, scores
        ).to_dict()

    def get_sci_fitt_catalog(self) -> tuple[dict[str, Any], ...]:
        """Return the five-plan SCI FITT catalog."""
        from src.ai.plan_ranker import load_sci_fitt_catalog

        return load_sci_fitt_catalog()

    def rank_sci_plans(
        self,
        patient_id: str,
        safety_context: SafetyContext | None = None,
        scores: Mapping[str, PlanComparisonScore] | None = None,
    ) -> dict[str, Any]:
        """Filter the five-plan SCI FITT catalog via AI4 first; fail closed on gaps."""
        from src.ai.plan_ranker import SciPlanRanker

        sci_ranker = SciPlanRanker(plan_ranker=self._plan_ranker)
        patient = self._preparer.prepare_patient(patient_id)
        if (
            patient.profile.get("condition") != "sci"
            or patient.profile.get("provenance") not in {"measured", "simulated"}
            or safety_context is None
            or safety_context.patient_id != patient_id
            or not safety_context.complete
        ):
            return sci_ranker.rank(
                SafetyContext(
                    patient_id=patient_id,
                    profile={},
                    latest_assessment={},
                    gait_metrics=None,
                    telemetry=None,
                    forecast_history=None,
                    provenance="unknown",
                    complete=False,
                ),
                scores=scores,
            ).to_dict()

        provenance = str(patient.profile.get("provenance"))
        latest = (
            self._latest_measured_assessment(patient.assessments)
            if provenance == "measured"
            else next((row for row in reversed(patient.assessments)
                       if row.provenance_eligibility.provenance == "simulated"), None)
        )
        if (
            latest is None
            or safety_context.latest_assessment.get("assessment_id")
            != latest.record.get("assessment_id")
        ):
            return sci_ranker.rank(
                SafetyContext(
                    patient_id=patient_id,
                    profile={},
                    latest_assessment={},
                    gait_metrics=None,
                    telemetry=None,
                    forecast_history=None,
                    provenance="unknown",
                    complete=False,
                ),
                scores=scores,
            ).to_dict()

        verified_context = SafetyContext(
            patient_id=patient_id,
            profile=dict(patient.profile),
            latest_assessment=dict(latest.record),
            gait_metrics=safety_context.gait_metrics,
            telemetry=safety_context.telemetry,
            forecast_history=safety_context.forecast_history,
            provenance=provenance,
            complete=True,
        )
        return sci_ranker.rank(verified_context, scores=scores).to_dict()

    @staticmethod
    def _display_order(
        assessments: Sequence[PreparedAssessment],
    ) -> tuple[PreparedAssessment, ...]:
        def display_key(row: PreparedAssessment) -> tuple[int, float, str]:
            stage = row.record.get("assessment_stage")
            stage_order = STAGE_ORDER.get(stage, len(STAGE_ORDER))
            session = row.record.get("session_number")
            session_number = (
                float(session)
                if isinstance(session, Real)
                and not isinstance(session, bool)
                else float("inf")
            )
            stable_id = str(row.record.get("assessment_id") or "")
            return stage_order, session_number, stable_id

        return tuple(sorted(assessments, key=display_key))

    @staticmethod
    def _latest_measured_assessment(
        assessments: Sequence[PreparedAssessment],
    ) -> PreparedAssessment | None:
        measured = [
            row
            for row in assessments
            if row.provenance_eligibility.provenance == "measured"
        ]
        if not measured:
            return None
        if any(
            flag.code
            in {
                "assessment_stage_timestamp_conflict",
                "assessment_stage_visit_conflict",
            }
            for row in measured
            for flag in row.quality_flags
        ):
            return None
        session_numbers = [row.record.get("session_number") for row in measured]
        valid_session_numbers = all(
            isinstance(value, Real)
            and not isinstance(value, bool)
            and float(value).is_integer()
            for value in session_numbers
        )
        if valid_session_numbers and len(set(session_numbers)) != len(session_numbers):
            return None
        if valid_session_numbers:
            return max(measured, key=lambda row: row.record["session_number"])
        stages = [row.record.get("assessment_stage") for row in measured]
        if all(stage in STAGE_ORDER for stage in stages) and len(set(stages)) == len(stages):
            return max(
                measured,
                key=lambda row: STAGE_ORDER[row.record["assessment_stage"]],
            )
        return None

    def _load_measured_sci_cohort(self) -> tuple[PreparedPatientData, ...]:
        if self._measured_sci_cohort is None:
            measured_ids = self._preparer.loader.list_measured_sci_patient_ids()
            self._measured_sci_cohort = tuple(
                self._preparer.prepare_loaded_patient(
                    self._preparer.loader.load_patient(patient_id)
                )
                for patient_id in measured_ids
            )
        return self._measured_sci_cohort

    @staticmethod
    def _load_ai4_checker():
        try:
            from src.clinical.safety_rules import check_patient
        except ImportError:
            return None
        return check_patient
