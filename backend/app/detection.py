
import pandas as pd
from typing import Any


COMPLETED_STATUSES = {
    "completed",
    "paid",
    "success",
    "succeeded",
    "settled"
}


def normalise_invoice(value: Any) -> str:
    if pd.isna(value):
        return ""

    return "".join(
        character
        for character in str(value).upper().strip()
        if character.isalnum()
    )


def make_finding(
    kind,
    severity,
    title,
    description,
    payment_ids,
    amount,
    vendor_id,
    evidence,
    recommendation,
    confidence="Medium",
    detection_method="Rule-based"
):
    payment_ids = [str(value) for value in payment_ids]

    finding_id = kind + "-" + "-".join(payment_ids)

    return {
        "id": finding_id,
        "type": kind,
        "severity": severity,
        "title": title,
        "description": description,
        "payment_ids": payment_ids,
        "amount_at_risk": round(float(amount), 2),
        "vendor_id": str(vendor_id),
        "evidence": evidence,
        "recommendation": recommendation,
        "status": "Needs review",
        "requires_human_review": True,
        "confidence": confidence,
        "detection_method": detection_method
    }


def detect_duplicate_payments(data):
    findings = []

    completed = data[
        data["status_clean"].isin(COMPLETED_STATUSES)
    ]

    eligible = completed[
        completed["invoice_key"] != ""
    ]

    groups = eligible.groupby(
        [
            "vendor_id_clean",
            "invoice_key",
            eligible["payment_amount"].round(2)
        ],
        dropna=False
    )

    for _, group in groups:

        if len(group) < 2:
            continue

        group = group.sort_values("payment_date")

        payment_ids = group["payment_id"].astype(str).tolist()
        amount = float(group["payment_amount"].iloc[0])
        invoice = str(group["invoice_number"].iloc[0])
        vendor = str(group["vendor_id"].iloc[0])

        exposure = amount * (len(group) - 1)

        findings.append(make_finding(
            "duplicate_payment",
            "High",
            f"Possible duplicate payment: {invoice}",
            (
                f"{len(group)} completed payments share the same "
                "vendor, normalised invoice reference and amount."
            ),
            payment_ids,
            exposure,
            vendor,
            [
                f"Invoice: {invoice}",
                f"Vendor: {vendor}",
                f"Payment IDs: {', '.join(payment_ids)}",
                f"Amount per payment: ₹{amount:,.2f}",
                f"Matching records: {len(group)}"
            ],
            (
                "Compare the payment references against bank "
                "settlements and the vendor ledger. Check for "
                "reversals, credit notes or separately authorised "
                "instalments before confirming a duplicate."
            ),
            "High"
        ))

    return findings


def detect_repeated_invoice_references(data):
    findings = []

    completed = data[
        data["status_clean"].isin(COMPLETED_STATUSES)
    ]

    eligible = completed[
        completed["invoice_key"] != ""
    ]

    groups = eligible.groupby(
        ["vendor_id_clean", "invoice_key"],
        dropna=False
    )

    for _, group in groups:

        if len(group) < 2:
            continue

        if group["payment_amount"].round(2).nunique() < 2:
            continue

        group = group.sort_values("payment_date")

        payment_ids = group["payment_id"].astype(str).tolist()
        invoice = str(group["invoice_number"].iloc[0])
        vendor = str(group["vendor_id"].iloc[0])

        amounts = group["payment_amount"].tolist()

        findings.append(make_finding(
            "invoice_amount_variation",
            "Medium",
            f"Repeated invoice with different amounts: {invoice}",
            (
                "The same vendor and invoice reference appear "
                "against multiple completed payments with "
                "different amounts."
            ),
            payment_ids,
            float(group["payment_amount"].sum()),
            vendor,
            [
                f"Invoice reference: {invoice}",
                f"Payment IDs: {', '.join(payment_ids)}",
                "Payment amounts: " + ", ".join(
                    f"₹{value:,.2f}" for value in amounts
                )
            ],
            (
                "Inspect the original invoice, credit notes, "
                "adjustments and payment allocation records. "
                "Determine whether the amounts represent "
                "legitimate partial payments or a discrepancy."
            ),
            "Medium"
        ))

    return findings


def detect_po_overbilling(data):
    findings = []

    if "po_amount" not in data.columns:
        return findings

    completed = data[
        data["status_clean"].isin(COMPLETED_STATUSES)
    ].copy()

    completed["po_amount_num"] = pd.to_numeric(
        completed["po_amount"],
        errors="coerce"
    )

    eligible = completed[
        completed["po_amount_num"].notna()
        & (completed["po_amount_num"] > 0)
        & (
            completed["payment_amount"]
            > completed["po_amount_num"]
        )
    ]

    for _, row in eligible.iterrows():

        po_amount = float(row["po_amount_num"])
        payment_amount = float(row["payment_amount"])
        excess = payment_amount - po_amount

        findings.append(make_finding(
            "po_overbilling",
            "High",
            f"Payment exceeds PO: {row['payment_id']}",
            (
                f"The completed payment exceeds the supplied "
                f"purchase-order amount by ₹{excess:,.2f}."
            ),
            [str(row["payment_id"])],
            excess,
            str(row["vendor_id"]),
            [
                f"Payment ID: {row['payment_id']}",
                f"Payment amount: ₹{payment_amount:,.2f}",
                f"PO amount: ₹{po_amount:,.2f}",
                f"Excess amount: ₹{excess:,.2f}",
                "Payment status: Completed"
            ],
            (
                "Verify the original purchase order, approved "
                "amendments, invoice and goods or services "
                "received before confirming an exception."
            ),
            "High"
        ))

    return findings

def detect_invoice_po_mismatch(data):
    findings = []

    if "invoice_amount" not in data.columns:
        return findings

    if "po_amount" not in data.columns:
        return findings

    invoice_values = pd.to_numeric(
        data["invoice_amount"],
        errors="coerce"
    )

    po_values = pd.to_numeric(
        data["po_amount"],
        errors="coerce"
    )

    eligible = data[
        invoice_values.notna()
        & po_values.notna()
        & (invoice_values > po_values)
    ]

    for index, row in eligible.iterrows():

        invoice_amount = float(invoice_values.loc[index])
        po_amount = float(po_values.loc[index])
        difference = invoice_amount - po_amount

        findings.append(make_finding(
            "invoice_po_mismatch",
            "High",
            f"Invoice exceeds PO: {row['payment_id']}",
            (
                f"The supplied invoice amount is ₹{difference:,.2f} "
                "higher than the recorded purchase-order amount."
            ),
            [str(row["payment_id"])],
            difference,
            str(row["vendor_id"]),
            [
                f"Payment ID: {row['payment_id']}",
                f"Invoice amount: ₹{invoice_amount:,.2f}",
                f"PO amount: ₹{po_amount:,.2f}",
                f"Difference: ₹{difference:,.2f}"
            ],
            (
                "Check the original invoice and approved purchase "
                "order amendments. Confirm whether the difference "
                "was authorised."
            ),
            "High"
        ))

    return findings


def detect_rapid_payments(data):
    findings = []

    completed = data[
        data["status_clean"].isin(COMPLETED_STATUSES)
    ].copy()

    for vendor, group in completed.groupby("vendor_id_clean"):

        group = group.sort_values("payment_date").reset_index(
            drop=True
        )

        start = 0

        while start < len(group):

            window = [group.iloc[start]]
            end = start + 1

            while end < len(group):

                difference = (
                    group.iloc[end]["payment_date"]
                    - group.iloc[start]["payment_date"]
                )

                if difference.total_seconds() > 86400:
                    break

                window.append(group.iloc[end])
                end += 1

            if len(window) >= 2:

                payment_ids = [
                    str(row["payment_id"])
                    for row in window
                ]

                total = sum(
                    float(row["payment_amount"])
                    for row in window
                )

                findings.append(make_finding(
                    "rapid_vendor_payments",
                    "Medium",
                    f"Rapid payments to vendor {vendor}",
                    (
                        f"{len(window)} completed payments to "
                        "the same vendor occurred within a "
                        "24-hour window."
                    ),
                    payment_ids,
                    total,
                    str(window[-1]["vendor_id"]),
                    [
                        f"Vendor: {vendor}",
                        f"Payment IDs: {', '.join(payment_ids)}",
                        f"Payment count: {len(window)}",
                        f"Combined amount: ₹{total:,.2f}",
                        "Detection window: 24 hours"
                    ],
                    (
                        "Review payment authorisations, invoice "
                        "references and approval records to "
                        "determine whether the payments were "
                        "independently authorised."
                    ),
                    "Medium"
                ))

                start = end

            else:
                start += 1

    return findings

def detect_split_payments(data):
    findings = []

    # This rule requires an explicit approval limit and PO number.
    # Without these fields, splitting cannot be reliably inferred.
    required = {"approval_limit", "po_number"}

    if not required.issubset(data.columns):
        return findings

    completed = data[
        data["status_clean"].isin(COMPLETED_STATUSES)
    ].copy()

    completed["approval_limit_num"] = pd.to_numeric(
        completed["approval_limit"],
        errors="coerce"
    )

    eligible = completed.dropna(
        subset=["approval_limit_num", "po_number"]
    )

    groups = eligible.groupby(
        ["vendor_id_clean", "po_number"],
        dropna=False
    )

    for (_, po_number), group in groups:

        if len(group) < 2:
            continue

        limit_values = group["approval_limit_num"].unique()

        if len(limit_values) != 1:
            continue

        approval_limit = float(limit_values[0])

        if approval_limit <= 0:
            continue

        amounts = group["payment_amount"]

        if not (amounts < approval_limit).all():
            continue

        total = float(amounts.sum())

        if total <= approval_limit:
            continue

        payment_ids = group["payment_id"].astype(str).tolist()

        findings.append(make_finding(
            "possible_split_payment",
            "High",
            f"Possible split payments against PO {po_number}",
            (
                f"{len(group)} individual payments are each below "
                "the supplied approval limit, but their combined "
                "amount exceeds it."
            ),
            payment_ids,
            total - approval_limit,
            str(group["vendor_id"].iloc[0]),
            [
                f"PO number: {po_number}",
                f"Payment IDs: {', '.join(payment_ids)}",
                f"Combined amount: ₹{total:,.2f}",
                f"Approval limit: ₹{approval_limit:,.2f}",
                f"Amount above limit: ₹{total - approval_limit:,.2f}"
            ],
            (
                "Inspect approval policies, payment authorisations "
                "and invoice allocation. Confirm whether the "
                "payments were legitimately separated."
            ),
            "Medium"
        ))

    return findings


def detect_vendor_amount_anomalies(data):
    findings = []

    # Require enough vendor history to avoid making conclusions
    # from one or two transactions.
    for vendor, group in data.groupby("vendor_id_clean"):

        if len(group) < 5:
            continue

        q1 = float(group["payment_amount"].quantile(0.25))
        q3 = float(group["payment_amount"].quantile(0.75))

        iqr = q3 - q1

        if iqr <= 0:
            continue

        upper_limit = q3 + (1.5 * iqr)

        unusual = group[
            group["payment_amount"] > upper_limit
        ]

        for _, row in unusual.iterrows():

            amount = float(row["payment_amount"])

            findings.append(make_finding(
                "vendor_amount_anomaly",
                "Medium",
                f"Unusual payment for vendor {vendor}",
                (
                    "This payment is unusually large compared "
                    "with the historical payment amounts for "
                    "the same vendor."
                ),
                [str(row["payment_id"])],
                amount,
                str(row["vendor_id"]),
                [
                    f"Vendor: {vendor}",
                    f"Payment ID: {row['payment_id']}",
                    f"Payment amount: ₹{amount:,.2f}",
                    f"Vendor IQR threshold: ₹{upper_limit:,.2f}",
                    f"Vendor historical record count: {len(group)}"
                ],
                (
                    "Compare this payment with the vendor's "
                    "contract, historical invoices and recent "
                    "changes in purchasing activity."
                ),
                "Medium"
            ))

    return findings


def detect_global_amount_anomalies(data):
    findings = []

    if len(data) < 8:
        return findings

    q1 = float(data["payment_amount"].quantile(0.25))
    q3 = float(data["payment_amount"].quantile(0.75))

    iqr = q3 - q1

    if iqr <= 0:
        return findings

    upper_limit = q3 + (1.5 * iqr)

    unusual = data[
        data["payment_amount"] > upper_limit
    ]

    for _, row in unusual.iterrows():

        amount = float(row["payment_amount"])

        findings.append(make_finding(
            "unusual_amount",
            "Medium",
            f"Unusually large payment: {row['payment_id']}",
            (
                "This payment exceeds the IQR-based upper "
                "screening threshold for the uploaded dataset."
            ),
            [str(row["payment_id"])],
            amount,
            str(row["vendor_id"]),
            [
                f"Payment ID: {row['payment_id']}",
                f"Payment amount: ₹{amount:,.2f}",
                f"Dataset upper threshold: ₹{upper_limit:,.2f}",
                f"Q1: ₹{q1:,.2f}",
                f"Q3: ₹{q3:,.2f}"
            ],
            (
                "Compare this payment with similar transactions, "
                "the vendor's history and the underlying contract."
            ),
            "Medium"
        ))

    return findings


def detect_weekend_payments(data):
    findings = []

    completed = data[
        data["status_clean"].isin(COMPLETED_STATUSES)
    ]

    weekend = completed[
        completed["payment_date"].dt.dayofweek >= 5
    ]

    for _, row in weekend.iterrows():

        findings.append(make_finding(
            "weekend_payment",
            "Low",
            f"Weekend payment: {row['payment_id']}",
            (
                "This completed payment was recorded on a "
                "Saturday or Sunday. Weekend processing is "
                "a review indicator, not proof of fraud."
            ),
            [str(row["payment_id"])],
            float(row["payment_amount"]),
            str(row["vendor_id"]),
            [
                f"Payment ID: {row['payment_id']}",
                f"Payment date: {row['payment_date']}",
                f"Payment amount: ₹{row['payment_amount']:,.2f}",
                f"Payment status: {row['status']}"
            ],
            (
                "Check the organisation's payment calendar "
                "and authorisation records to determine "
                "whether weekend processing was expected."
            ),
            "Low"
        ))

    return findings

def run_detection(data):
    """
    Run the full LEDGERMIND rule-based detection pipeline.

    Returns findings with evidence and recommended review steps.
    """

    findings = []

    detection_functions = [
        detect_duplicate_payments,
        detect_repeated_invoice_references,
        detect_po_overbilling,
        detect_invoice_po_mismatch,
        detect_rapid_payments,
        detect_split_payments,
        detect_vendor_amount_anomalies,
        detect_global_amount_anomalies,
        detect_weekend_payments
    ]

    for detector in detection_functions:

        try:
            findings.extend(detector(data))

        except Exception as error:
            # A detector failure should not silently disappear.
            print(
                f"Detection module {detector.__name__} failed: {error}"
            )

    # Avoid duplicate findings with identical IDs.
    unique_findings = {}
    for finding in findings:
        unique_findings[finding["id"]] = finding

    severity_order = {
        "High": 0,
        "Medium": 1,
        "Low": 2
    }

    result = list(unique_findings.values())

    result.sort(
        key=lambda finding: (
            severity_order.get(finding["severity"], 3),
            finding["type"]
        )
    )

    return result
