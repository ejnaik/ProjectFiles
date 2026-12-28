"""Benchmark actual statistical/ML models using chronological forecast validation."""
from datetime import date, timedelta
from typing import Callable
import warnings

import lightgbm as lgb
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.statespace.sarimax import SARIMAX
from xgboost import XGBRegressor
from xgboost.core import XGBoostError

FORECAST_VERSION = "3"
MIN_HISTORY = 56
HORIZON = 7
BASE_MODELS = (
    "Seasonal naive", "Ridge regression", "Gradient boosting",
    "XGBoost", "LightGBM", "SARIMA",
)
ENSEMBLES = {
    "Original three-model ensemble": ("Seasonal naive", "Ridge regression", "Gradient boosting"),
    "Six-model ensemble": BASE_MODELS,
}
MODEL_NAMES = BASE_MODELS + tuple(ENSEMBLES)
MODEL_DETAILS = {
    "Seasonal naive": "Repeat the previous seven observed days.",
    "Ridge regression": "StandardScaler + Ridge(alpha=3).",
    "Gradient boosting": "100 shallow trees; Huber loss; learning rate 0.05.",
    "XGBoost": "CPU histogram trees; 120 estimators; max depth 2; L2 regularization.",
    "LightGBM": "CPU leaf-wise boosting; 100 iterations; seven leaves; L2 regularization.",
    "SARIMA": "SARIMA(1,0,0)(0,1,1)[7] with drift; fixed weekly seasonality.",
    "Original three-model ensemble": "Prespecified equal blend of seasonal naive, Ridge and gradient boosting.",
    "Six-model ensemble": "Prespecified equal blend of all six individual candidates.",
}


def features(ds, counts, idx):
    """Use only values available strictly before idx."""
    dow = ds[idx].weekday()
    return [
        idx, np.sin(2 * np.pi * dow / 7), np.cos(2 * np.pi * dow / 7),
        np.sin(2 * np.pi * ds[idx].timetuple().tm_yday / 365.25),
        np.cos(2 * np.pi * ds[idx].timetuple().tm_yday / 365.25),
        counts[idx - 1], counts[idx - 7], counts[idx - 14],
        np.mean(counts[idx - 7:idx]),
    ]


def recursive_horizon(ds, counts, predict: Callable, days=HORIZON):
    """Advance using predictions, never actual future observations."""
    values = list(counts)
    dates = list(ds) + [ds[-1] + timedelta(days=i + 1) for i in range(days)]
    for i in range(len(counts), len(dates)):
        x = np.asarray([features(dates, values, i)], dtype=float)
        pred = float(predict(x)[0])
        if not np.isfinite(pred):
            raise ValueError("Non-finite model prediction.")
        values.append(max(0.0, pred))
    return np.asarray(values[-days:])


def sarima_horizon(counts):
    # Low-order, pre-specified seasonal model rather than holdout tuning.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        result = SARIMAX(
            np.asarray(counts, dtype=float), order=(1, 0, 0),
            seasonal_order=(0, 1, 1, 7), trend="c",
            enforce_stationarity=True, enforce_invertibility=True,
        ).fit(disp=False, maxiter=100)
    if not result.mle_retvals.get("converged", False) or any(
        isinstance(item.message, ConvergenceWarning) for item in caught
    ):
        raise ValueError("SARIMA did not converge; not eligible for comparison.")
    return np.maximum(0, np.asarray(result.forecast(steps=HORIZON), dtype=float))


def predict_models(ds, counts):
    """Fit all base models on one training prefix, report any failed candidate."""
    x = np.asarray([features(ds, counts, i) for i in range(14, len(counts))])
    y = np.asarray(counts[14:])
    regressors = {
        "Ridge regression": make_pipeline(StandardScaler(), Ridge(alpha=3)),
        "Gradient boosting": GradientBoostingRegressor(
            n_estimators=100, max_depth=2, learning_rate=.05, loss="huber", random_state=42,
        ),
        "XGBoost": XGBRegressor(
            n_estimators=120, max_depth=2, learning_rate=.05, reg_lambda=5,
            min_child_weight=3, objective="reg:squarederror", tree_method="hist",
            device="cpu", n_jobs=1, random_state=42, verbosity=0,
        ),
    }
    predictions = {"Seasonal naive": np.asarray(counts[-HORIZON:], dtype=float)}
    failures = {}

    def run(name, fn):
        try:
            values = np.asarray(fn(), dtype=float)
            if values.shape != (HORIZON,) or not np.isfinite(values).all():
                raise ValueError("Invalid forecast values.")
            predictions[name] = np.maximum(0, values)
        except (ValueError, RuntimeError, ArithmeticError, np.linalg.LinAlgError, lgb.basic.LightGBMError, XGBoostError) as exc:
            # Do not substitute another model or report a fabricated score.
            failures[name] = str(exc) if name == "SARIMA" and "did not converge" in str(exc) else (
                f"{type(exc).__name__}: model fit or prediction failed."
            )

    for name, model in regressors.items():
        def fit_and_forecast(model=model):
            model.fit(x, y)
            return recursive_horizon(ds, counts, model.predict)
        run(name, fit_and_forecast)

    def fit_lightgbm():
        model = lgb.train(
            {"objective": "regression", "metric": "l2", "num_leaves": 7, "max_depth": 3,
             "min_data_in_leaf": 5, "learning_rate": .05, "lambda_l2": 3.0,
             "verbosity": -1, "num_threads": 1, "seed": 42, "deterministic": True,
             "force_col_wise": True},
            lgb.Dataset(x, label=y), num_boost_round=100,
        )
        return recursive_horizon(ds, counts, lambda a: model.predict(a, num_threads=1))

    run("LightGBM", fit_lightgbm)
    run("SARIMA", lambda: sarima_horizon(counts))
    for name, members in ENSEMBLES.items():
        if all(m in predictions for m in members):
            predictions[name] = np.mean([predictions[m] for m in members], axis=0)
        else:
            failures[name] = "Required ensemble member unavailable; blend not altered."
    return predictions, failures


def scores(error):
    values = np.asarray(error, dtype=float)
    return float(np.mean(np.abs(values))), float(np.sqrt(np.mean(values ** 2)))


def forecast(rows):
    if len(rows) < MIN_HISTORY:
        raise ValueError(f"At least {MIN_HISTORY} consecutive daily observations are required.")
    ds = [date.fromisoformat(r["day"]) for r in rows]
    counts = [r["patient_count"] for r in rows]
    if any((b - a).days != 1 for a, b in zip(ds, ds[1:])):
        raise ValueError("History must contain consecutive unique dates. Fill missing days with observed counts, not guesses.")
    if not np.isfinite(counts).all() or min(counts) < 0:
        raise ValueError("Historical counts must be finite and nonnegative.")

    # Imputed dates are synthetic scenarios, never validation or holdout truth.
    # Select the latest qualifying uninterrupted block of supplied/non-imputed rows.
    blocks=[]
    current=[]
    for i, row in enumerate(rows):
        if row["source"]=="Synthetic imputed":
            if current: blocks.append(current)
            current=[]
        else: current.append(i)
    if current: blocks.append(current)
    eligible=[b for b in blocks if len(b)>=MIN_HISTORY]
    if not eligible:
        raise ValueError(f"At least {MIN_HISTORY} consecutive non-imputed days are needed to validate a model.")
    validation=eligible[-1]
    valid_ds=[ds[i] for i in validation]
    valid_counts=[counts[i] for i in validation]
    imputed_count=sum(r["source"]=="Synthetic imputed" for r in rows)
    # Three expanding-window selection folds and independent holdout on source observations.
    errors = {name: [] for name in MODEL_NAMES}
    failures = {name: [] for name in MODEL_NAMES}
    folds = []
    for offset in (28, 21, 14):
        cut = len(valid_counts) - offset
        predictions, failed = predict_models(valid_ds[:cut], valid_counts[:cut])
        truth = np.asarray(valid_counts[cut:cut + HORIZON])
        folds.append({"training_end": valid_ds[cut - 1].isoformat(),
                      "test_start": valid_ds[cut].isoformat(),
                      "test_end": valid_ds[cut + HORIZON - 1].isoformat()})
        for name in MODEL_NAMES:
            if name in predictions:
                errors[name].extend((truth - predictions[name]).tolist())
            else:
                failures[name].append(f"{valid_ds[cut].isoformat()}: {failed[name]}")

    complete = [name for name in MODEL_NAMES if len(errors[name]) == 21]
    # Compare raw, unrounded MAE then RMSE; stable tuple order breaks exact ties.
    ranked = sorted(complete, key=lambda name: (*scores(errors[name]), MODEL_NAMES.index(name)))
    selected = ranked[0]  # Seasonal naive always has a finite prediction.
    metrics = []
    for name in ranked + [name for name in MODEL_NAMES if name not in complete]:
        mae, rmse = scores(errors[name]) if name in complete else (None, None)
        metrics.append({
            "model": name, "mae": round(mae, 2) if mae is not None else None,
            "rmse": round(rmse, 2) if rmse is not None else None,
            "rank": ranked.index(name) + 1 if name in complete else None,
            "selected": name == selected,
            "status": "eligible" if name in complete else "unavailable",
            "validation_days": len(errors[name]),
            "details": MODEL_DETAILS[name],
            "failure": "; ".join(failures[name]) or None,
        })

    # Evaluate the already-chosen model on seven untouched final observations.
    evaluation, failed = predict_models(valid_ds[:-HORIZON], valid_counts[:-HORIZON])
    if selected not in evaluation:
        raise ValueError(f"Selected model {selected} failed holdout fitting: {failed[selected]}")
    holdout_pred = evaluation[selected]
    holdout_truth = np.asarray(valid_counts[-HORIZON:])
    holdout_mae, holdout_rmse = scores(holdout_truth - holdout_pred)
    holdout = {
        "model": selected, "start_day": valid_ds[-HORIZON].isoformat(), "end_day": valid_ds[-1].isoformat(),
        "days": HORIZON, "mae": round(holdout_mae, 2), "rmse": round(holdout_rmse, 2),
        "points": [{"day": day.isoformat(), "actual": int(actual), "prediction": round(float(pred), 2)}
                   for day, actual, pred in zip(valid_ds[-HORIZON:], holdout_truth, holdout_pred)],
    }

    # Only after selection/evaluation: refit on the entire series for future demand.
    full, full_failures = predict_models(ds, counts)
    if selected not in full:
        raise ValueError(f"Selected model {selected} failed final fitting: {full_failures[selected]}")
    pred = full[selected]
    error_band = float(np.quantile(np.abs(errors[selected]), .9))
    points = [
        {"day": (ds[-1] + timedelta(days=i + 1)).isoformat(), "prediction": int(round(v)),
         "lower": max(0, int(np.floor(v - error_band))), "upper": int(np.ceil(v + error_band)),
         "components": {name: round(float(full[name][i]), 1) for name in MODEL_NAMES if name in full}}
        for i, v in enumerate(pred)
    ]
    return {
        "forecast_version": FORECAST_VERSION, "selected_model": selected,
        "history_count": len(rows), "history_end": ds[-1].isoformat(),
        "imputed_days": imputed_count, "validation_history_end": valid_ds[-1].isoformat(),
        "validation_history_count": len(valid_ds),
        "source": "Uploaded synthetic data + simulated missing dates" if imputed_count else "Synthetic demo" if all(r["source"] == "Synthetic demo" for r in rows) else
                  ("Imported/entered" if all(r["source"] != "Synthetic demo" for r in rows) else "Mixed demo and entered"),
        "weekly_total": sum(p["prediction"] for p in points),
        "daily_average": round(sum(p["prediction"] for p in points) / HORIZON, 1),
        "points": points, "metrics": metrics, "validation_days": 21,
        "validation_folds": folds, "holdout": holdout, "full_fit_failures": full_failures,
        "band_note": "Illustrative ±90th percentile absolute selection-fold error of the chosen model (21 predictions); not a calibrated prediction interval.",
        "method": "Six individual models and two fixed equal-weight ensembles. Rank by pooled 21-day selection MAE, then RMSE; final 7 non-imputed days are an untouched evaluation holdout. Synthetic imputed dates never influence validation metrics. Refit on the complete series (including labeled simulated dates, if present) for the illustrative future forecast.",
    }
