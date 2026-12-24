from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class NormalizedObservation:
    code: str
    value: float
    unit: str
    age_days: int
    is_stale: bool
    source: str = "reported"


def compute_ckd_epi_2021(scr_mg_dl: float, age: int, sex: str) -> float:
    sex_norm = sex.strip().lower()
    if sex_norm == "female":
        kappa, alpha, sex_factor = 0.7, -0.241, 1.012
    elif sex_norm == "male":
        kappa, alpha, sex_factor = 0.9, -0.302, 1.000
    else:
        raise ValueError(f"Unsupported sex for CKD-EPI 2021: {sex}")

    ratio = scr_mg_dl / kappa
    egfr = (
        142.0
        * (min(ratio, 1.0) ** alpha)
        * (max(ratio, 1.0) ** -1.200)
        * (0.9938 ** age)
        * sex_factor
    )
    return round(egfr, 2)


def normalize_unit(code: str, value: float, unit: str) -> tuple[float, str]:
    u = unit.strip()
    if code == "serum_creatinine":
        if u in ("umol/L", "µmol/L"):
            return round(value / 88.4, 3), "mg/dL"
        if u == "mg/dL":
            return float(value), "mg/dL"
    elif code == "uacr":
        if u == "mg/mmol":
            return round(value * 8.84, 2), "mg/g"
        if u == "mg/g":
            return float(value), "mg/g"
    elif code == "potassium":
        if u in ("mmol/L", "mEq/L"):
            return float(value), "mEq/L"
    elif code == "egfr":
        return float(value), "mL/min/1.73 m2"
    elif code == "a1c":
        return float(value), "%"

    raise ValueError(f"Unsupported unit '{u}' for observation '{code}'")


class NormalizedChart:
    def __init__(self, raw_chart: dict[str, Any], default_max_age_days: int = 30):
        self.age: int = int(raw_chart["patient"]["age"])
        self.sex: str = str(raw_chart["patient"]["sex"])
        self.conditions: list[str] = [
            c.lower() for c in raw_chart.get("conditions", [])
        ]
        self.family_history: list[str] = [
            f.lower() for f in raw_chart.get("family_history", [])
        ]
        self.active_medications: list[dict[str, Any]] = raw_chart.get(
            "active_medications", []
        )
        self.clinical_state: dict[str, Any] = raw_chart.get("clinical_state", {})
        self.observations: list[NormalizedObservation] = []

        for obs in raw_chart.get("observations", []):
            code = obs["code"]
            norm_val, norm_unit = normalize_unit(code, float(obs["value"]), obs["unit"])
            age_days = int(obs["age_days"])
            max_age = int(obs.get("max_age_days", default_max_age_days))
            self.observations.append(
                NormalizedObservation(
                    code=code,
                    value=norm_val,
                    unit=norm_unit,
                    age_days=age_days,
                    is_stale=age_days > max_age,
                    source="reported",
                )
            )

        fresh_scr = self.latest_fresh_lab("serum_creatinine")
        if fresh_scr is not None:
            derived_egfr = compute_ckd_epi_2021(fresh_scr.value, self.age, self.sex)
            self.observations.append(
                NormalizedObservation(
                    code="egfr",
                    value=derived_egfr,
                    unit="mL/min/1.73 m2",
                    age_days=fresh_scr.age_days,
                    is_stale=False,
                    source="derived_ckd_epi_2021",
                )
            )

    def latest_fresh_lab(self, code: str) -> Optional[NormalizedObservation]:
        fresh = [o for o in self.observations if o.code == code and not o.is_stale]
        if not fresh:
            return None
        fresh.sort(
            key=lambda o: (o.age_days, 0 if o.source == "derived_ckd_epi_2021" else 1)
        )
        return fresh[0]
