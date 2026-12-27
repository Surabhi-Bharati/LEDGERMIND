"""
LEDGERMIND - Multi-run Synthetic ML Evaluation

Runs the Isolation Forest detector against multiple generated datasets.
These metrics measure performance only on deliberately constructed
synthetic examples. They are not real-world fraud detection accuracy.
"""

import numpy as np
import pandas as pd

from app.ml_detection import detect_ml_anomalies


RUNS = 10


def create_test_dataset(seed: int):
    rng = np.random.default_rng(seed)

    records = []
    labels = {}

    vendors = {
        "VEN-001": 1200,
        "VEN-002": 2500,
        "VEN-003": 4000,
        "VEN-004": 1800,
        "VEN-005": 3200,
    }

    # 100 ordinary transactions
    for vendor_index, (vendor, base_amount) in enumerate(vendors.items()):
        for i in range(20):
            payment_id = f"N-{vendor_index}-{i}"

            amount = max(
                100,
                base_amount + rng.normal(0, base_amount * 0.08)
            )

            date = pd.Timestamp("2026-10-01") + pd.Timedelta(
                days=i * 2 + vendor_index
            )

            records.append({
                "payment_id": payment_id,
                "vendor_id": vendor,
                "payment_amount": round(amount, 2),
                "invoice_amount": round(amount, 2),
                "po_amount": round(amount * 1.05, 2),
                "payment_date": date,
                "status": "Completed"
            })

            labels[payment_id] = 0

    # Five deliberately unusual transactions
    suspicious_transactions = [
        ("SUS-001", "VEN-001", 100000, 1200, 1500),
        ("SUS-002", "VEN-001", 95000, 1200, 1500),
        ("SUS-003", "VEN-001", 85000, 1200, 1500),
        ("SUS-004", "VEN-002", 80000, 2500, 3000),
        ("SUS-005", "VEN-003", 75000, 4000, 4500),
    ]

    for payment_id, vendor, amount, invoice, po in suspicious_transactions:
        records.append({
            "payment_id": payment_id,
            "vendor_id": vendor,
            "payment_amount": amount,
            "invoice_amount": invoice,
            "po_amount": po,
            "payment_date": pd.Timestamp("2026-12-20"),
            "status": "Completed"
        })

        labels[payment_id] = 1

    return pd.DataFrame(records), labels


def evaluate_one_run(seed: int):
    data, labels = create_test_dataset(seed)
    findings = detect_ml_anomalies(data)

    detected_ids = {
        payment_id
        for finding in findings
        for payment_id in finding.get("payment_ids", [])
    }

    actual_positive = {
        payment_id for payment_id, label in labels.items() if label == 1
    }
    actual_negative = {
        payment_id for payment_id, label in labels.items() if label == 0
    }

    tp = len(detected_ids & actual_positive)
    fp = len(detected_ids & actual_negative)
    fn = len(actual_positive - detected_ids)
    tn = len(actual_negative - detected_ids)

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    return {
        "seed": seed,
        "flagged": len(detected_ids),
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def main():
    print("=" * 72)
    print("LEDGERMIND - MULTI-RUN SYNTHETIC ML EVALUATION")
    print("=" * 72)
    print(f"Runs: {RUNS}")
    print("Transactions per run: 105 (100 normal + 5 injected anomalies)")
    print()

    results = []

    for run_number in range(RUNS):
        seed = 42 + run_number
        result = evaluate_one_run(seed)
        results.append(result)

        print(
            f"Run {run_number + 1:02d} | "
            f"Precision: {result['precision']:.2%} | "
            f"Recall: {result['recall']:.2%} | "
            f"F1: {result['f1']:.2%} | "
            f"TP: {result['TP']} FP: {result['FP']} "
            f"FN: {result['FN']} TN: {result['TN']}"
        )

    df = pd.DataFrame(results)

    print("\n" + "=" * 72)
    print("AGGREGATE RESULTS")
    print("=" * 72)

    for metric in ("precision", "recall", "f1"):
        mean_value = df[metric].mean()
        std_value = df[metric].std(ddof=0)
        print(
            f"Average {metric.capitalize():<10}: "
            f"{mean_value:.2%}  (variation: {std_value:.2%})"
        )

    total_tp = int(df["TP"].sum())
    total_fp = int(df["FP"].sum())
    total_fn = int(df["FN"].sum())
    total_tn = int(df["TN"].sum())

    overall_precision = (
        total_tp / (total_tp + total_fp)
        if total_tp + total_fp else 0.0
    )
    overall_recall = (
        total_tp / (total_tp + total_fn)
        if total_tp + total_fn else 0.0
    )
    overall_f1 = (
        2 * overall_precision * overall_recall
        / (overall_precision + overall_recall)
        if overall_precision + overall_recall else 0.0
    )

    print("\nCOMBINED CONFUSION COUNTS ACROSS ALL RUNS")
    print("-" * 72)
    print("True positives :", total_tp)
    print("False positives:", total_fp)
    print("False negatives:", total_fn)
    print("True negatives :", total_tn)

    print("\nCOMBINED METRICS")
    print("-" * 72)
    print(f"Precision: {overall_precision:.2%}")
    print(f"Recall:    {overall_recall:.2%}")
    print(f"F1-score:  {overall_f1:.2%}")

    print("\nIMPORTANT LIMITATIONS")
    print("-" * 72)
    print("1. The test data is synthetic and deliberately constructed.")
    print("2. These results do not represent real-world fraud accuracy.")
    print("3. The injected anomalies are mostly unusually large payments.")
    print("4. More subtle patterns and real labelled data must be tested.")
    print("5. An anomaly score is not a probability of fraud.")


if __name__ == "__main__":
    main()
