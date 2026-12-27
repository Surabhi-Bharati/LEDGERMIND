from __future__ import annotations
import hashlib
import logging
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler


logger = logging.getLogger(__name__)

MINIMUM_TRANSACTIONS = 10
EXPERIMENTAL_MAX_TRANSACTIONS = 29
MINIMUM_VENDOR_HISTORY = 5
RANDOM_STATE = 42
N_ESTIMATORS = 300

# "auto" avoids asking Isolation Forest to flag a predetermined percentage
# of every uploaded dataset. Change to a float such as 0.03 only after
# validating the setting against representative labelled data.
CONTAMINATION: str | float = "auto"


def _stable_id(payment_id: Any) -> str:
    digest = hashlib.sha256(
        f"LEDGERMIND-ML-{payment_id}".encode("utf-8")
    ).hexdigest()[:10]
    return f"ML-{digest.upper()}"


def _numeric_column(
    data: pd.DataFrame,
    column: str,
    default: float = 0.0
) -> pd.Series:
    if column not in data.columns:
        return pd.Series(default, index=data.index, dtype="float64")

    values = pd.to_numeric(data[column], errors="coerce")
    return values.replace([np.inf, -np.inf], np.nan)


def _vendor_profile_features(
    df: pd.DataFrame,
    amount: pd.Series,
    features: pd.DataFrame,
    vendor_column: str
) -> tuple[pd.Series, pd.Series]:
    """
    Create vendor features using leave-one-out baselines.

    Each transaction is compared with the other transactions for its vendor,
    rather than including itself in the baseline. A vendor baseline is only
    treated as sufficiently supported when at least MINIMUM_VENDOR_HISTORY
    other transactions are available.
    """
    vendors = (
        df[vendor_column]
        .fillna("UNKNOWN")
        .astype(str)
        .str.strip()
        .str.upper()
        .replace("", "UNKNOWN")
    )

    vendor_count = vendors.map(vendors.value_counts()).astype(float)
    peer_count = (vendor_count - 1).clip(lower=0)

    # Leave-one-out median: median of the vendor's other transactions.
    vendor_median = pd.Series(np.nan, index=df.index, dtype="float64")
    vendor_mad = pd.Series(np.nan, index=df.index, dtype="float64")
    vendor_mean = pd.Series(np.nan, index=df.index, dtype="float64")
    vendor_std = pd.Series(np.nan, index=df.index, dtype="float64")
    vendor_total = pd.Series(np.nan, index=df.index, dtype="float64")

    for _, indices in vendors.groupby(vendors).groups.items():
        idx = list(indices)
        values = amount.loc[idx].astype(float).to_numpy()

        for local_position, original_index in enumerate(idx):
            peer_values = np.delete(values, local_position)

            if len(peer_values) == 0:
                continue

            median = float(np.median(peer_values))
            mad = float(np.median(np.abs(peer_values - median)))

            vendor_median.loc[original_index] = median
            vendor_mad.loc[original_index] = mad
            vendor_mean.loc[original_index] = float(np.mean(peer_values))
            vendor_std.loc[original_index] = (
                float(np.std(peer_values, ddof=1))
                if len(peer_values) > 1 else 0.0
            )
            vendor_total.loc[original_index] = float(np.sum(peer_values))

    enough_history = peer_count >= MINIMUM_VENDOR_HISTORY

    features["vendor_peer_count_log"] = np.log1p(peer_count)
    features["vendor_baseline_available"] = enough_history.astype(int)

    median_denominator = vendor_median.abs().clip(lower=1)
    relative_deviation = (
        (amount - vendor_median) / median_denominator
    ).clip(-20, 20)

    # MAD is robust to extreme observations. Fall back to standard deviation
    # only when MAD is zero but a non-zero standard deviation exists.
    robust_scale = (1.4826 * vendor_mad).clip(lower=1)
    robust_z = ((amount - vendor_median) / robust_scale).clip(-20, 20)

    standard_scale = vendor_std.clip(lower=1)
    ordinary_z = ((amount - vendor_mean) / standard_scale).clip(-20, 20)

    features["vendor_amount_relative_deviation"] = (
        relative_deviation.where(enough_history, 0).fillna(0)
    )
    features["vendor_amount_robust_zscore"] = (
        robust_z.where(enough_history, 0).fillna(0)
    )
    features["vendor_amount_zscore"] = (
        ordinary_z.where(enough_history, 0).fillna(0)
    )
    features["vendor_payment_share_of_peer_total"] = (
        (amount / vendor_total.abs().clip(lower=1))
        .clip(0, 20)
        .where(enough_history, 0)
        .fillna(0)
    )

    return vendors, peer_count


def _add_timing_features(
    df: pd.DataFrame,
    features: pd.DataFrame,
    vendors: pd.Series
) -> None:
    if "payment_date" not in df.columns:
        return

    dates = pd.to_datetime(df["payment_date"], errors="coerce")
    features["payment_day_of_week"] = dates.dt.dayofweek.fillna(-1)
    features["payment_day_of_month"] = dates.dt.day.fillna(0)
    features["is_weekend"] = dates.dt.dayofweek.isin([5, 6]).astype(int)

    day_of_week = dates.dt.dayofweek.fillna(0)
    day_of_month = dates.dt.day.fillna(1)

    features["weekday_sin"] = np.sin(2 * np.pi * day_of_week / 7)
    features["weekday_cos"] = np.cos(2 * np.pi * day_of_week / 7)
    features["monthday_sin"] = np.sin(
        2 * np.pi * (day_of_month - 1) / 31
    )
    features["monthday_cos"] = np.cos(
        2 * np.pi * (day_of_month - 1) / 31
    )

    days_since_previous = pd.Series(np.nan, index=df.index, dtype="float64")
    payments_7d = pd.Series(0.0, index=df.index, dtype="float64")
    payments_30d = pd.Series(0.0, index=df.index, dtype="float64")

    timing = pd.DataFrame({
        "vendor": vendors,
        "date": dates,
        "original_index": df.index
    }).dropna(subset=["date"])

    for _, group in timing.groupby("vendor", sort=False):
        group = group.sort_values(["date", "original_index"])
        date_values = group["date"].astype("int64").to_numpy()
        original_indices = group["original_index"].to_numpy()

        for position, (timestamp, original_index) in enumerate(
            zip(date_values, original_indices)
        ):
            previous_position = position - 1

            if previous_position >= 0:
                gap_days = (
                    timestamp - date_values[previous_position]
                ) / (86400 * 1_000_000_000)
                days_since_previous.loc[original_index] = max(
                    0.0, float(gap_days)
                )

            # Count prior payments in [current date - window, current date).
            # The current transaction is deliberately excluded.
            seven_days_ns = 7 * 86400 * 1_000_000_000
            thirty_days_ns = 30 * 86400 * 1_000_000_000

            right_exclusive = np.searchsorted(
                date_values, timestamp, side="left"
            )
            left_7 = np.searchsorted(
                date_values, timestamp - seven_days_ns, side="left"
            )
            left_30 = np.searchsorted(
                date_values, timestamp - thirty_days_ns, side="left"
            )

            payments_7d.loc[original_index] = max(
                0, right_exclusive - left_7
            )
            payments_30d.loc[original_index] = max(
                0, right_exclusive - left_30
            )

    features["vendor_payments_previous_7d_log"] = np.log1p(payments_7d)
    features["vendor_payments_previous_30d_log"] = np.log1p(payments_30d)
    features["days_since_previous_vendor_payment"] = (
        days_since_previous.fillna(365).clip(0, 365)
    )


def _prepare_features(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """
    Build numerical transaction and vendor-behaviour features.

    Features are calculated from the currently analysed dataset only.
    No fraud labels, finding outcomes or review statuses are used.
    """
    df = data.copy().reset_index(drop=True)
    features = pd.DataFrame(index=df.index)

    amount = _numeric_column(df, "payment_amount").fillna(0).clip(lower=0)
    features["payment_amount_log"] = np.log1p(amount)

    invoice = _numeric_column(df, "invoice_amount")
    if "invoice_amount" in df.columns:
        features["invoice_payment_gap_ratio"] = (
            (amount - invoice) / invoice.abs().clip(lower=1)
        ).clip(-20, 20).fillna(0)
        features["invoice_payment_ratio"] = (
            amount / invoice.abs().clip(lower=1)
        ).clip(0, 20).fillna(0)

    po_amount = _numeric_column(df, "po_amount")
    if "po_amount" in df.columns:
        features["po_payment_gap_ratio"] = (
            (amount - po_amount) / po_amount.abs().clip(lower=1)
        ).clip(-20, 20).fillna(0)
        features["po_payment_ratio"] = (
            amount / po_amount.abs().clip(lower=1)
        ).clip(0, 20).fillna(0)

    vendor_column = (
        "vendor_id_clean" if "vendor_id_clean" in df.columns
        else "vendor_id" if "vendor_id" in df.columns
        else None
    )

    vendors = pd.Series("UNKNOWN", index=df.index, dtype="object")
    peer_count = pd.Series(0.0, index=df.index, dtype="float64")

    if vendor_column:
        vendors, peer_count = _vendor_profile_features(
            df, amount, features, vendor_column
        )

    _add_timing_features(df, features, vendors)

    features = (
        features
        .replace([np.inf, -np.inf], np.nan)
        .fillna(0)
    )
    features = features.loc[:, features.nunique(dropna=False) > 1]

    return features, peer_count


def _explain_anomaly(
    row: pd.Series,
    features: pd.DataFrame,
    index: int
) -> list[str]:
    """
    Produce evidence cues from raw feature values.

    These are deterministic explanation rules, not SHAP values or model
    feature attributions. The UI should label them as observed indicators.
    """
    reasons: list[str] = []
    feature_row = features.iloc[index]

    baseline_available = (
        int(feature_row["vendor_baseline_available"])
        if "vendor_baseline_available" in features.columns else 0
    )

    if baseline_available == 1:
        if "vendor_amount_relative_deviation" in features.columns:
            deviation = float(
                feature_row["vendor_amount_relative_deviation"]
            )
            if abs(deviation) >= 0.75:
                direction = "higher" if deviation > 0 else "lower"
                reasons.append(
                    f"Payment is approximately {abs(deviation) * 100:.0f}% "
                    f"{direction} than the leave-one-out vendor median."
                )

        if "vendor_amount_robust_zscore" in features.columns:
            robust_z = float(feature_row["vendor_amount_robust_zscore"])
            if abs(robust_z) >= 3:
                reasons.append(
                    f"Payment is {abs(robust_z):.1f} robust deviation units "
                    "from the vendor baseline."
                )
    else:
        reasons.append(
            "Insufficient vendor history for a reliable vendor-specific "
            "baseline; this alert is based on the combined dataset pattern."
        )

    if "po_payment_gap_ratio" in features.columns:
        gap = float(feature_row["po_payment_gap_ratio"])
        if abs(gap) >= 0.05:
            reasons.append(
                f"Payment differs from the recorded purchase-order amount "
                f"by approximately {gap * 100:.1f}%."
            )

    if "invoice_payment_gap_ratio" in features.columns:
        gap = float(feature_row["invoice_payment_gap_ratio"])
        if abs(gap) >= 0.05:
            reasons.append(
                f"Payment differs from the recorded invoice amount "
                f"by approximately {gap * 100:.1f}%."
            )

    if "vendor_payments_previous_7d_log" in features.columns:
        count = int(round(np.expm1(
            float(feature_row["vendor_payments_previous_7d_log"])
        )))
        if count >= 3:
            reasons.append(
                f"{count} earlier payments to this vendor occurred "
                "within the preceding 7 days."
            )

    if "days_since_previous_vendor_payment" in features.columns:
        gap_days = float(
            feature_row["days_since_previous_vendor_payment"]
        )
        if gap_days <= 1:
            reasons.append(
                "A previous payment to this vendor was recorded "
                "within approximately one day."
            )

    if (
        "is_weekend" in features.columns
        and int(feature_row["is_weekend"]) == 1
    ):
        reasons.append(
            "The recorded payment date falls on a weekend; "
            "this may be normal under the organisation's payment schedule."
        )

    if not reasons:
        reasons.append(
            "The combined transaction features differ from the broader "
            "pattern in the analysed dataset."
        )

    return reasons[:5]


def detect_ml_anomalies(data: Any) -> list[dict]:
    """
    Detect unusual transactions using Isolation Forest.

    Returns findings compatible with LEDGERMIND's existing pipeline.
    """
    if data is None or not isinstance(data, pd.DataFrame):
        return []

    if len(data) < MINIMUM_TRANSACTIONS:
        logger.info(
            "ML detection skipped: minimum %s transactions required.",
            MINIMUM_TRANSACTIONS
        )
        return []

    try:
        df = data.copy().reset_index(drop=True)

        if len(df) <= EXPERIMENTAL_MAX_TRANSACTIONS:
            logger.warning(
                "ML screening is experimental for this small dataset (%s rows). "
                "Interpret anomaly findings cautiously.",
                len(df)
            )

        features, peer_count = _prepare_features(df)

        if features.empty or features.shape[1] == 0:
            logger.warning(
                "ML detection skipped: no variable numerical features."
            )
            return []

        scaler = RobustScaler()
        scaled_features = scaler.fit_transform(features)

        model = IsolationForest(
            n_estimators=N_ESTIMATORS,
            contamination=CONTAMINATION,
            random_state=RANDOM_STATE,
            n_jobs=-1
        )

        predictions = model.fit_predict(scaled_features)
        decision_scores = model.decision_function(scaled_features)

        # Higher percentile = more unusual relative to this uploaded dataset.
        anomaly_strength = -decision_scores
        percentile_scores = (
            pd.Series(anomaly_strength)
            .rank(method="average", pct=True)
            .mul(100)
        )

        findings: list[dict] = []

        for index, prediction in enumerate(predictions):
            if prediction != -1:
                continue

            row = df.iloc[index]
            payment_id = str(
                row.get("payment_id", f"ROW-{index + 1}")
            )
            vendor_id = str(
                row.get(
                    "vendor_id_clean",
                    row.get("vendor_id", "Unknown")
                )
            )

            payment_amount = pd.to_numeric(
                row.get("payment_amount", 0),
                errors="coerce"
            )
            if pd.isna(payment_amount):
                payment_amount = 0.0

            anomaly_score = round(
                float(percentile_scores.iloc[index]), 2
            )

            # These tiers describe relative anomaly ranking only.
            severity = "High" if anomaly_score >= 99 else "Medium"
            reasons = _explain_anomaly(row, features, index)

            vendor_history = int(peer_count.iloc[index])
            evidence = [
                "Isolation Forest identified this transaction as an outlier "
                "relative to the analysed dataset.",
                f"Relative anomaly ranking: {anomaly_score}/100 "
                "(not a fraud probability).",
                f"Transaction amount: ₹{float(payment_amount):,.2f}.",
                f"Vendor: {vendor_id}.",
                (
                    f"Other transactions available for vendor baseline: "
                    f"{vendor_history}."
                ),
                (
                    "Vendor-specific comparison: supported."
                    if vendor_history >= MINIMUM_VENDOR_HISTORY
                    else "Vendor-specific comparison: insufficient history."
                )
            ] + reasons

            findings.append({
                "id": _stable_id(payment_id),
                "type": "ML Anomaly",
                "severity": severity,
                "title": "Unusual Transaction Behaviour Detected",
                "description": (
                    f"Transaction {payment_id} displays an unusual combination "
                    "of financial or behavioural characteristics compared with "
                    "the analysed dataset. This is a screening signal, not proof "
                    "of fraud."
                ),
                "payment_ids": [payment_id],
                "amount_at_risk": round(float(payment_amount), 2),
                "vendor_id": vendor_id,
                "evidence": evidence,
                "recommendation": (
                    "Review the original invoice, purchase order, vendor payment "
                    "history and authorisation records. Confirm whether the "
                    "unusual pattern has a legitimate business explanation."
                ),
                "status": "Open",
                "requires_human_review": True,
                "confidence": "Uncalibrated",
                "detection_method": "Isolation Forest (Unsupervised ML)",
                "anomaly_score": anomaly_score,
                "model_name": "Isolation Forest",
                "model_version": "3.1",
                "feature_count": int(features.shape[1]),
                "vendor_history_count": vendor_history,
                "vendor_baseline_supported": (
                    vendor_history >= MINIMUM_VENDOR_HISTORY
                ),
                "screening_mode": (
                    "experimental_small_dataset"
                    if len(df) <= EXPERIMENTAL_MAX_TRANSACTIONS
                    else "standard_dataset_screening"
                ),
                "dataset_transaction_count": int(len(df)),
                "explanation_type": (
                    "Rule-based evidence cues; not feature attribution"
                )
            })

        logger.info(
            "ML v3 completed. Transactions: %s, features: %s, anomalies: %s",
            len(df),
            features.shape[1],
            len(findings)
        )
        return findings

    except Exception:
        logger.exception("ML anomaly detection failed.")
        return []
