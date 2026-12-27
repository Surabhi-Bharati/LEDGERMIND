
import io
import json
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.detection import run_detection, normalise_invoice
from app.risk_scoring import apply_risk_scores
from app.ml_detection import detect_ml_anomalies


# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

APP_VERSION = "0.7.0"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "ledgermind.db"

app = FastAPI(
    title="LEDGERMIND API",
    description="AI-Powered Financial Fraud Detection and Investigation Platform",
    version=APP_VERSION
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://ledgermind-nu.vercel.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ============================================================
# GLOBAL APPLICATION STATE
# ============================================================

reviews = {}
investigation_logs = {}
CURRENT_DATA = None
CURRENT_FINDINGS = []
CURRENT_RESULT = None


# ============================================================
# DATABASE FUNCTIONS
# ============================================================

def get_connection():
    return sqlite3.connect(DB_PATH)


def init_database():
    """
    Initialize the database.

    Uses the existing database schema:
    state_key and state_value.
    """

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS app_state (
                state_key TEXT PRIMARY KEY,
                state_value TEXT NOT NULL
            )
        """)


def save_state(key: str, value):
    """Save application state to SQLite."""

    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO app_state
            (state_key, state_value)
            VALUES (?, ?)
            """,
            (
                key,
                json.dumps(value, default=str)
            )
        )


def load_state(key: str):
    """Load application state from SQLite."""

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT state_value
            FROM app_state
            WHERE state_key = ?
            """,
            (key,)
        ).fetchone()

    if row is None:
        return None

    try:
        return json.loads(row[0])

    except (TypeError, json.JSONDecodeError):
        return None


def persist_application_state():
    """Persist the active dataset, findings and reviews."""

    global CURRENT_DATA
    global CURRENT_FINDINGS
    global CURRENT_RESULT
    global reviews
    global investigation_logs

    if CURRENT_DATA is not None:

        save_state(
            "current_data",
            CURRENT_DATA.to_json(
                orient="records",
                date_format="iso"
            )
        )

    save_state("current_findings", CURRENT_FINDINGS)
    save_state("current_result", CURRENT_RESULT)
    save_state("reviews", reviews)
    save_state("investigation_logs", investigation_logs)


def restore_application_state():
    """Restore saved application state after restart."""

    global CURRENT_DATA
    global CURRENT_FINDINGS
    global CURRENT_RESULT
    global reviews
    global investigation_logs

    saved_data = load_state("current_data")

    if saved_data:

        try:
            CURRENT_DATA = pd.read_json(
                io.StringIO(saved_data),
                orient="records"
            )

        except Exception as error:
            print("Could not restore dataset:", error)

    CURRENT_FINDINGS = load_state("current_findings") or []

    CURRENT_RESULT = load_state("current_result")

    reviews = load_state("reviews") or {}
    investigation_logs = load_state("investigation_logs") or {}

    print("LEDGERMIND database restored.")

    if CURRENT_DATA is not None:
        print(f"Records restored: {len(CURRENT_DATA)}")

    print(f"Findings restored: {len(CURRENT_FINDINGS)}")


@app.on_event("startup")
def startup_event():

    init_database()
    restore_application_state()


# ============================================================
# SAMPLE DATASET
# ============================================================

def get_sample_data():

    records = [

        {
            "payment_id": "PAY-1001",
            "vendor_id": "VEN-001",
            "invoice_number": "INV-100",
            "payment_amount": 15000,
            "payment_date": "2026-11-01",
            "status": "Completed",
            "invoice_amount": 15000,
            "po_amount": 18000,
            "po_number": "PO-001"
        },

        {
            "payment_id": "PAY-1002",
            "vendor_id": "VEN-002",
            "invoice_number": "INV-101",
            "payment_amount": 25000,
            "payment_date": "2026-11-02",
            "status": "Completed",
            "invoice_amount": 25000,
            "po_amount": 25000,
            "po_number": "PO-002"
        },

        {
            "payment_id": "PAY-1003",
            "vendor_id": "VEN-001",
            "invoice_number": "INV-100",
            "payment_amount": 15000,
            "payment_date": "2026-11-03",
            "status": "Completed",
            "invoice_amount": 15000,
            "po_amount": 18000,
            "po_number": "PO-001"
        },

        {
            "payment_id": "PAY-1004",
            "vendor_id": "VEN-003",
            "invoice_number": "INV-102",
            "payment_amount": 45000,
            "payment_date": "2026-11-04",
            "status": "Completed",
            "invoice_amount": 45000,
            "po_amount": 40000,
            "po_number": "PO-003"
        },

        {
            "payment_id": "PAY-1005",
            "vendor_id": "VEN-004",
            "invoice_number": "INV-103",
            "payment_amount": 12000,
            "payment_date": "2026-11-07",
            "status": "Completed",
            "invoice_amount": 12000,
            "po_amount": 15000,
            "po_number": "PO-004"
        },

        {
            "payment_id": "PAY-1006",
            "vendor_id": "VEN-002",
            "invoice_number": "INV-104",
            "payment_amount": 28000,
            "payment_date": "2026-11-08",
            "status": "Completed",
            "invoice_amount": 28000,
            "po_amount": 30000,
            "po_number": "PO-005"
        },

        {
            "payment_id": "PAY-1007",
            "vendor_id": "VEN-005",
            "invoice_number": "INV-105",
            "payment_amount": 8000,
            "payment_date": "2026-11-09",
            "status": "Pending",
            "invoice_amount": 8000,
            "po_amount": 10000,
            "po_number": "PO-006"
        },

        {
            "payment_id": "PAY-1008",
            "vendor_id": "VEN-003",
            "invoice_number": "INV-106",
            "payment_amount": 52000,
            "payment_date": "2026-11-10",
            "status": "Completed",
            "invoice_amount": 52000,
            "po_amount": 50000,
            "po_number": "PO-007"
        },

        {
            "payment_id": "PAY-1009",
            "vendor_id": "VEN-006",
            "invoice_number": "INV-107",
            "payment_amount": 18000,
            "payment_date": "2026-11-11",
            "status": "Completed",
            "invoice_amount": 18000,
            "po_amount": 20000,
            "po_number": "PO-008"
        },

        {
            "payment_id": "PAY-1010",
            "vendor_id": "VEN-004",
            "invoice_number": "INV-108",
            "payment_amount": 22000,
            "payment_date": "2026-11-14",
            "status": "Completed",
            "invoice_amount": 22000,
            "po_amount": 25000,
            "po_number": "PO-009"
        }

    ]

    return pd.DataFrame(records)


# ============================================================
# HELPER FUNCTIONS
# ============================================================

REQUIRED_COLUMNS = [
    "payment_id",
    "vendor_id",
    "invoice_number",
    "payment_amount",
    "payment_date",
    "status"
]


def safe_records(dataframe):

    if dataframe is None or dataframe.empty:
        return []

    cleaned = dataframe.copy()

    cleaned = cleaned.astype(object).where(
        pd.notna(cleaned),
        None
    )

    return json.loads(
        cleaned.to_json(
            orient="records",
            date_format="iso"
        )
    )


def normalize_columns(dataframe):

    dataframe = dataframe.copy()

    dataframe.columns = [
        str(column).strip().lower().replace(" ", "_")
        for column in dataframe.columns
    ]

    return dataframe


def get_review_status(finding_id):

    return reviews.get(finding_id, "Open")


def apply_review_statuses(findings):

    updated = []

    for finding in findings:

        item = finding.copy()

        item["status"] = get_review_status(
            item["id"]
        )

        updated.append(item)

    return updated


# ============================================================
# MAIN ANALYSIS ENGINE
# ============================================================

def analyse(dataframe: pd.DataFrame):

    global CURRENT_DATA
    global CURRENT_FINDINGS
    global CURRENT_RESULT

    if dataframe is None or dataframe.empty:
        raise ValueError("The uploaded dataset is empty.")

    data = normalize_columns(dataframe)

    # --------------------------------------------------------
    # Validate required columns
    # --------------------------------------------------------

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in data.columns
    ]

    if missing_columns:

        raise ValueError(
            "Missing required columns: "
            + ", ".join(missing_columns)
        )

    # --------------------------------------------------------
    # Data validation
    # --------------------------------------------------------

    total_uploaded = len(data)

    data["payment_amount"] = pd.to_numeric(
        data["payment_amount"],
        errors="coerce"
    )

    data["payment_date"] = pd.to_datetime(
        data["payment_date"],
        errors="coerce"
    )

    invalid_amounts = int(
        data["payment_amount"].isna().sum()
    )

    invalid_dates = int(
        data["payment_date"].isna().sum()
    )

    valid_mask = (
        data["payment_amount"].notna()
        & data["payment_date"].notna()
        & data["payment_id"].notna()
        & data["vendor_id"].notna()
        & data["invoice_number"].notna()
    )

    invalid_rows = int(
        (~valid_mask).sum()
    )

    data = data.loc[valid_mask].copy()

    if data.empty:
        raise ValueError(
            "No valid transactions remain after data validation."
        )

    # --------------------------------------------------------
    # Normalize fields
    # --------------------------------------------------------

    data["status_clean"] = (
        data["status"]
        .astype(str)
        .str.strip()
        .str.lower()
    )

    data["vendor_id_clean"] = (
        data["vendor_id"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    data["invoice_key"] = data[
        "invoice_number"
    ].apply(normalise_invoice)

    # --------------------------------------------------------
    # Run detection engine
    # --------------------------------------------------------

    # Run existing rule-based fraud detection.
    raw_findings = run_detection(data)

    # Run unsupervised ML anomaly detection.
    # ML anomalies are investigation signals, not confirmed fraud.
    ml_findings = detect_ml_anomalies(data)

    # Combine rule-based and ML findings before risk scoring.
    raw_findings.extend(ml_findings)

    # --------------------------------------------------------
    # Risk scoring engine
    # --------------------------------------------------------

    scored_findings = apply_risk_scores(
        raw_findings
    )

    findings = apply_review_statuses(
        scored_findings
    )

    CURRENT_DATA = data.copy()
    CURRENT_FINDINGS = findings

    # --------------------------------------------------------
    # Transaction statistics
    # --------------------------------------------------------

    total_transactions = len(data)

    total_amount = float(
        data["payment_amount"].sum()
    )

    completed_mask = data["status_clean"].isin([
        "completed",
        "paid",
        "success",
        "successful"
    ])

    completed_transactions = int(
        completed_mask.sum()
    )

    pending_transactions = int(
        data["status_clean"].isin([
            "pending",
            "processing",
            "in progress"
        ]).sum()
    )

    # --------------------------------------------------------
    # Finding statistics
    # --------------------------------------------------------

    total_findings = len(findings)

    critical_findings = sum(
        1 for finding in findings
        if finding.get("risk_level") == "Critical"
    )

    high_findings = sum(
        1 for finding in findings
        if finding.get("risk_level") == "High"
    )

    medium_findings = sum(
        1 for finding in findings
        if finding.get("risk_level") == "Medium"
    )

    low_findings = sum(
        1 for finding in findings
        if finding.get("risk_level") == "Low"
    )

    high_risk_findings = (
        critical_findings + high_findings
    )

    amount_at_risk = sum(
        float(
            finding.get("amount_at_risk", 0) or 0
        )
        for finding in findings
    )

    # --------------------------------------------------------
    # Detection breakdown
    # --------------------------------------------------------

    detection_breakdown = {}

    for finding in findings:

        detection_type = finding.get(
            "type",
            "Other"
        )

        detection_breakdown[detection_type] = (
            detection_breakdown.get(detection_type, 0) + 1
        )

    # --------------------------------------------------------
    # Risk breakdown
    # --------------------------------------------------------

    risk_breakdown = {
        "Critical": critical_findings,
        "High": high_findings,
        "Medium": medium_findings,
        "Low": low_findings
    }

    # --------------------------------------------------------
    # Vendor analysis
    # --------------------------------------------------------

    vendors = []

    for vendor_id, group in data.groupby(
        "vendor_id_clean"
    ):

        vendor_findings = [
            finding
            for finding in findings
            if str(
                finding.get("vendor_id", "")
            ).strip().upper() == str(vendor_id).strip().upper()
        ]

        vendor_risk_score = max(
            [
                finding.get("risk_score", 0)
                for finding in vendor_findings
            ],
            default=0
        )

        if vendor_risk_score >= 85:
            vendor_risk_level = "Critical"

        elif vendor_risk_score >= 65:
            vendor_risk_level = "High"

        elif vendor_risk_score >= 40:
            vendor_risk_level = "Medium"

        else:
            vendor_risk_level = "Low"

        vendors.append({
            "vendor_id": str(vendor_id),
            "transaction_count": int(len(group)),
            "total_amount": float(
                group["payment_amount"].sum()
            ),
            "finding_count": len(vendor_findings),
            "risk_score": vendor_risk_score,
            "risk_level": vendor_risk_level
        })

    vendors.sort(
        key=lambda item: item["risk_score"],
        reverse=True
    )

    # --------------------------------------------------------
    # Data quality
    # --------------------------------------------------------

    data_quality = {
        "total_uploaded": total_uploaded,
        "valid_records": total_transactions,
        "invalid_records": invalid_rows,
        "invalid_amounts": invalid_amounts,
        "invalid_dates": invalid_dates,
        "quality_percentage": round(
            (total_transactions / total_uploaded) * 100,
            2
        ) if total_uploaded else 0
    }

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------

    summary = {
        "total_transactions": total_transactions,
        "total_amount": round(total_amount, 2),
        "completed_transactions": completed_transactions,
        "pending_transactions": pending_transactions,
        "total_findings": total_findings,
        "high_risk_findings": high_risk_findings,
        "critical_findings": critical_findings,
        "amount_at_risk": round(amount_at_risk, 2),
        "total_vendors": int(
            data["vendor_id_clean"].nunique()
        )
    }

    # --------------------------------------------------------
    # Final API response
    # --------------------------------------------------------

    result = {
        "version": APP_VERSION,
        "summary": summary,
        "findings": findings,
        "vendors": vendors,
        "columns": list(data.columns),
        "data_preview": safe_records(data.head(10)),
        "data_quality": data_quality,
        "detection_breakdown": detection_breakdown,
        "risk_breakdown": risk_breakdown
    }

    CURRENT_RESULT = result

    persist_application_state()

    return result


# ============================================================
# INVESTIGATION INTELLIGENCE HELPERS
# ============================================================

def get_finding_or_404(finding_id: str):
    finding = next(
        (item for item in CURRENT_FINDINGS if item.get("id") == finding_id),
        None
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found.")
    return finding


def build_investigation_detail(finding_id: str):
    finding = get_finding_or_404(finding_id)
    payment_ids = {str(value) for value in finding.get("payment_ids", [])}
    vendor_id = str(finding.get("vendor_id", "")).strip().upper()

    related_transactions = []
    if CURRENT_DATA is not None and not CURRENT_DATA.empty:
        data = CURRENT_DATA.copy()
        if "payment_id" in data.columns:
            payment_mask = data["payment_id"].astype(str).isin(payment_ids)
        else:
            payment_mask = pd.Series(False, index=data.index)

        if "vendor_id_clean" in data.columns:
            vendor_mask = data["vendor_id_clean"].astype(str).str.upper().eq(vendor_id)
        elif "vendor_id" in data.columns:
            vendor_mask = data["vendor_id"].astype(str).str.upper().eq(vendor_id)
        else:
            vendor_mask = pd.Series(False, index=data.index)

        related = data[payment_mask | vendor_mask].copy()
        related_transactions = safe_records(related.head(50))

    related_findings = [
        {
            "id": item.get("id"),
            "title": item.get("title"),
            "type": item.get("type"),
            "risk_level": item.get("risk_level", item.get("severity")),
            "risk_score": item.get("risk_score"),
            "status": item.get("status"),
            "payment_ids": item.get("payment_ids", [])
        }
        for item in CURRENT_FINDINGS
        if item.get("id") != finding_id
        and str(item.get("vendor_id", "")).strip().upper() == vendor_id
    ]

    return {
        "finding": finding,
        "related_transactions": related_transactions,
        "related_findings": related_findings,
        "history": investigation_logs.get(finding_id, [])
    }


def append_investigation_event(finding_id: str, event_type: str, detail: str):
    events = investigation_logs.setdefault(finding_id, [])
    events.append({
        "event_type": event_type,
        "detail": detail,
        "timestamp": pd.Timestamp.now(tz="Asia/Kolkata").isoformat()
    })


# ============================================================
# API ROUTES
# ============================================================

@app.get("/")
def home():

    return {
        "application": "LEDGERMIND",
        "description": (
            "Financial Fraud Detection and Investigation Platform"
        ),
        "version": APP_VERSION,
        "status": "Running"
    }


# ============================================================
# DEMO DATA
# ============================================================

@app.get("/api/demo")
def demo():

    if CURRENT_RESULT is not None:
        return CURRENT_RESULT

    try:
        return analyse(get_sample_data())

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Demo analysis failed: {str(error)}"
        )


# ============================================================
# UPLOAD AND ANALYSE
# ============================================================

@app.post("/api/analyse")
async def upload_and_analyse(
    file: UploadFile = File(...)
):

    global reviews

    filename = file.filename or ""

    extension = Path(filename).suffix.lower()

    if extension not in [".csv", ".xlsx", ".xls"]:

        raise HTTPException(
            status_code=400,
            detail="Only CSV, XLSX and XLS files are supported."
        )

    try:

        contents = await file.read()

        if extension == ".csv":

            dataframe = pd.read_csv(
                io.BytesIO(contents)
            )

        else:

            dataframe = pd.read_excel(
                io.BytesIO(contents)
            )

        previous_reviews = reviews.copy()

        reviews = {}

        try:

            result = analyse(dataframe)

        except Exception:

            reviews = previous_reviews

            raise

        result["file_name"] = filename

        CURRENT_RESULT["file_name"] = filename

        persist_application_state()

        return result

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except HTTPException:

        raise

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Could not process uploaded file: {str(error)}"
        )


# ============================================================
# TRANSACTION RECORDS
# ============================================================

@app.get("/api/records")
def get_records(
    offset: int = Query(0, ge=0),
    limit: int = Query(8, ge=1, le=500),
    search: Optional[str] = None
):

    global CURRENT_DATA

    if CURRENT_DATA is None:

        analyse(get_sample_data())

    data = CURRENT_DATA.copy()

    if search:

        search_value = search.strip().lower()

        mask = data.astype(str).apply(
            lambda column: column.str.lower().str.contains(
                search_value,
                na=False,
                regex=False
            )
        ).any(axis=1)

        data = data[mask]

    total = len(data)

    page = data.iloc[
        offset:offset + limit
    ]

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "records": safe_records(page),
        "columns": list(data.columns)
    }


# ============================================================
# FINDINGS
# ============================================================

@app.get("/api/findings")
def get_findings():

    return {
        "total": len(CURRENT_FINDINGS),
        "findings": CURRENT_FINDINGS
    }


# ============================================================
# INVESTIGATION DETAIL, RELATED RECORDS AND NOTES
# ============================================================

@app.get("/api/findings/{finding_id}")
def get_finding_detail(finding_id: str):
    return build_investigation_detail(finding_id)


class InvestigationNoteCreate(BaseModel):
    note: str


@app.post("/api/findings/{finding_id}/notes")
def add_investigation_note(finding_id: str, payload: InvestigationNoteCreate):
    get_finding_or_404(finding_id)
    note = payload.note.strip()

    if not note:
        raise HTTPException(status_code=400, detail="Note cannot be empty.")
    if len(note) > 2000:
        raise HTTPException(status_code=400, detail="Note must be 2,000 characters or fewer.")

    append_investigation_event(finding_id, "Analyst note", note)
    persist_application_state()

    return {
        "message": "Investigation note saved.",
        "finding_id": finding_id,
        "history": investigation_logs.get(finding_id, [])
    }


# ============================================================
# INVESTIGATION STATUS
# ============================================================

class FindingStatusUpdate(BaseModel):

    status: str


@app.patch("/api/findings/{finding_id}/status")
def update_finding_status(
    finding_id: str,
    update: FindingStatusUpdate
):

    global CURRENT_FINDINGS
    global CURRENT_RESULT

    allowed_statuses = [
        "Open",
        "Under Review",
        "Resolved",
        "Escalated",
        "False Positive"
    ]

    if update.status not in allowed_statuses:

        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid status. Allowed statuses: "
                + ", ".join(allowed_statuses)
            )
        )

    finding_exists = any(
        finding["id"] == finding_id
        for finding in CURRENT_FINDINGS
    )

    if not finding_exists:

        raise HTTPException(
            status_code=404,
            detail="Finding not found."
        )

    previous_status = next((item.get("status", "Open") for item in CURRENT_FINDINGS if item.get("id") == finding_id), "Open")
    reviews[finding_id] = update.status
    if previous_status != update.status:
        append_investigation_event(finding_id, "Status changed", f"{previous_status} → {update.status}")

    for finding in CURRENT_FINDINGS:

        if finding["id"] == finding_id:

            finding["status"] = update.status

    if CURRENT_RESULT is not None:

        CURRENT_RESULT["findings"] = CURRENT_FINDINGS

    persist_application_state()

    return {
        "message": "Investigation status updated successfully.",
        "finding_id": finding_id,
        "status": update.status
    }


# ============================================================
# SAMPLE CSV DOWNLOAD
# ============================================================

@app.get("/api/sample.csv")
def download_sample_csv():

    dataframe = get_sample_data()

    stream = io.StringIO()

    dataframe.to_csv(
        stream,
        index=False
    )

    stream.seek(0)

    return StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=ledgermind_sample.csv"
        }
    )
