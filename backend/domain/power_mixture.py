"""Separate charging from low-power occupancy using a two-component Gaussian mixture."""
from hashlib import sha256
import json

import numpy as np
from sklearn.mixture import GaussianMixture

from core.errors import DomainError
from domain.contracts import TICK_SECONDS

CONFIDENCE = 0.85
MODEL_SEED = 21


def classify(rows):
    present = [row for row in rows if row["meter_state"] == "present"]
    power_kw = np.array([row["watt_hours"] * 3.6 / TICK_SECONDS for row in present])
    pilot_fraction = np.array([row["active_seconds"] / TICK_SECONDS for row in present])
    features = np.column_stack((np.log1p(power_kw), pilot_fraction))
    if len(np.unique(features, axis=0)) < 3:
        raise DomainError(409, "Meter evidence lacks varied readings for a two-state model")
    model = GaussianMixture(
        n_components=2, covariance_type="diag", random_state=MODEL_SEED, n_init=4, reg_covar=0.00001,
    ).fit(features)
    idle, active = model.means_[:, 0].argsort()
    if not model.converged_ or model.means_[active, 0] - model.means_[idle, 0] < 0.4:
        raise DomainError(409, "Meter evidence does not separate active and idle components")
    posteriors = model.predict_proba(features)
    classifications = {}
    for row, probability in zip(present, posteriors, strict=True):
        idle_probability = float(probability[idle])
        state = "idle" if idle_probability >= CONFIDENCE else (
            "charging" if probability[active] >= CONFIDENCE else "uncertain"
        )
        classifications[row["tick_at"]] = (state, round(idle_probability, 5))

    result = []
    for row in rows:
        state, idle_probability = classifications.get(row["tick_at"], ("excluded", None))
        result.append({
            "tick_at": row["tick_at"], "state": state, "idle_probability": idle_probability,
            "watt_hours": row["watt_hours"], "service_references": row["service_references"],
        })
    return {
        "model": "two_component_gaussian_mixture",
        "model_seed": MODEL_SEED,
        "sample_count": len(present),
        "evidence_sha256": sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "component_power_kw": {
            "idle": round(float(np.expm1(model.means_[idle, 0])), 4),
            "charging": round(float(np.expm1(model.means_[active, 0])), 4),
        },
        "intervals": result,
    }
