"""
LEDGERMIND - Subtle Anomaly Stress Test

Tests several less-obvious synthetic transaction patterns.
This is an exploratory stress test, not a real-world accuracy benchmark.
"""

import numpy as np
import pandas as pd

from app.ml_detection import detect_ml_anomalies


def build_dataset(seed=2027):
    rng = np.random.default_rng(seed)
    rows = []
    labels = {}

    vendor_bases = {
        "VEN-001": 12000,
        "VEN-002": 18000,
        "VEN-003": 15000,
        "VEN-004": 22000,
        "VEN-005": 10000,
    }

    # Ordinary payments: stable vendor-specific behaviour.
    for vendor_index, (vendor, base) in enumerate(vendor_bases.items()):
        for i in range(30):
            amount = max(500, rng.normal(base, base * 0.055))
            date = pd.Timestamp("2026-08-01") + pd.Timedelta(
                days=i * 3 + vendor_index
            )
            payment_id = f"N-{vendor_index}-{i:02d}"

            rows.append({
                "payment_id": payment_id,
                "vendor_id": vendor,
                "payment_amount": round(amount, 2),
                "invoice_amount": round(amount, 2),
                "po_amount": round(amount * 1.04, 2),
                "payment_date": date,
                "status": "Completed",
            })
            labels[payment_id] = "Normal"

    # Subtle pattern 1: moderately elevated payment for a vendor.
    rows.append({
        "payment_id": "SUB-001",
        "vendor_id": "VEN-001",
        "payment_amount": 18000,
        "invoice_amount": 18000,
        "po_amount": 19000,
        "payment_date": pd.Timestamp("2026-11-20"),
        "status": "Completed",
    })
    labels["SUB-001"] = "Moderately elevated amount"

    # Subtle pattern 2: several payments to one vendor in a short period.
    for i, amount in enumerate([14500, 15100, 14800]):
        payment_id = f"SUB-002-{i+1}"
        rows.append({
            "payment_id": payment_id,
            "vendor_id": "VEN-002",
            "payment_amount": amount,
            "invoice_amount": amount,
            "po_amount": amount * 1.04,
            "payment_date": pd.Timestamp("2026-11-25")
                + pd.Timedelta(hours=i * 2),
            "status": "Completed",
        })
        labels[payment_id] = "Short-interval payment cluster"

    # Subtle pattern 3: invoice/payment mismatch without an extreme amount.
    rows.append({
        "payment_id": "SUB-003",
        "vendor_id": "VEN-003",
        "payment_amount": 16500,
        "invoice_amount": 21000,
        "po_amount": 22000,
        "payment_date": pd.Timestamp("2026-11-22"),
        "status": "Completed",
    })
    labels["SUB-003"] = "Invoice/payment mismatch"

    # Subtle pattern 4: payment on an unusual date, amount remains typical.
    rows.append({
        "payment_id": "SUB-004",
        "vendor_id": "VEN-004",
        "payment_amount": 22000,
        "invoice_amount": 22000,
        "po_amount": 23000,
        "payment_date": pd.Timestamp("2026-12-26"),
        "status": "Completed",
    })
    labels["SUB-004"] = "Unusual timing"

    # Subtle pattern 5: payment is moderately above vendor baseline.
    rows.append({
        "payment_id": "SUB-005",
        "vendor_id": "VEN-005",
        "payment_amount": 14500,
        "invoice_amount": 14500,
        "po_amount": 15000,
        "payment_date": pd.Timestamp("2026-11-28"),
        "status": "Completed",
    })
    labels["SUB-005"] = "Vendor-relative amount deviation"

    return pd.DataFrame(rows), labels


def main():
    data, labels = build_dataset()

    print("=" * 72)
    print("LEDGERMIND - SUBTLE ANOMALY STRESS TEST")
    print("=" * 72)
    print("Total transactions:", len(data))
    print("Known injected pattern groups:", len(set(
        label for label in labels.values() if label != "Normal"
    )))
    print("Known injected transactions:", sum(
        label != "Normal" for label in labels.values()
    ))

    findings = detect_ml_anomalies(data)

    detected_ids = {
        payment_id
        for finding in findings
        for payment_id in finding.get("payment_ids", [])
    }

    injected = {
        payment_id for payment_id, label in labels.items()
        if label != "Normal"
    }
    normal = {
        payment_id for payment_id, label in labels.items()
        if label == "Normal"
    }

    tp = len(detected_ids & injected)
    fp = len(detected_ids & normal)
    fn = len(injected - detected_ids)
    tn = len(normal - detected_ids)

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    print("\nRESULTS")
    print("-" * 72)
    print("Flagged transactions:", len(detected_ids))
    print("True positives:", tp)
    print("False positives:", fp)
    print("False negatives:", fn)
    print("True negatives:", tn)
    print(f"Precision: {precision:.2%}")
    print(f"Recall:    {recall:.2%}")
    print(f"F1-score:  {f1:.2%}")

    print("\nINJECTED PATTERNS")
    print("-" * 72)
    for payment_id in sorted(injected):
        print(
            f"{payment_id:<12} | "
            f"{labels[payment_id]:<38} | "
            f"{'FLAGGED' if payment_id in detected_ids else 'NOT FLAGGED'}"
        )

    print("\nALL ML FINDINGS")
    print("-" * 72)
    for finding in findings:
        ids = finding.get("payment_ids", [])
        print(
            f"{ids} | score={finding.get('anomaly_score')} | "
            f"severity={finding.get('severity')}"
        )

    print("\nLIMITATIONS")
    print("-" * 72)
    print("These are synthetic patterns, not confirmed fraud cases.")
    print("Some injected patterns may be subtle or not detectable by this model.")
    print("A missed pattern does not prove the transaction is safe.")
    print("An anomaly score is not a probability of fraud.")


if __name__ == "__main__":
    main()
