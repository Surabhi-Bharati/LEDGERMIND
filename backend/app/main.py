
import io
import json
import sqlite3
import secrets
import hashlib
import os

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    Depends
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from pwdlib import PasswordHash

from app.detection import run_detection, normalise_invoice
from app.risk_scoring import apply_risk_scores
from app.ml_detection import detect_ml_anomalies
from app.cyber_detection import detect_authentication_risks



# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

APP_VERSION = "0.7.0"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "ledgermind.db"
# ============================================================
# AUTHENTICATION CONFIGURATION
# ============================================================

password_hash = PasswordHash.recommended()

SESSION_COOKIE_NAME = "ledgermind_session"
SESSION_DURATION_DAYS = 7

# Local development uses HTTP.
# Production must set COOKIE_SECURE=true.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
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
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_sessions_user_id
            ON sessions(user_id)
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS security_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                email TEXT NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                details TEXT NOT NULL,
                ip_address TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_security_events_email_time
            ON security_events(email, created_at)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_security_events_user_time
            ON security_events(user_id, created_at)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_workspaces (
                user_id INTEGER PRIMARY KEY,
                dataset_json TEXT,
                findings_json TEXT NOT NULL DEFAULT '[]',
                result_json TEXT,
                reviews_json TEXT NOT NULL DEFAULT '{}',
                investigation_logs_json TEXT NOT NULL DEFAULT '{}',
                file_name TEXT,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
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
# ============================================================
# AUTHENTICATION FUNCTIONS
# ============================================================

def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(48)
    token_hash = hash_session_token(token)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=SESSION_DURATION_DAYS)

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                token_hash,
                user_id,
                expires_at,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                token_hash,
                user_id,
                expires_at.isoformat(),
                now.isoformat()
            )
        )

    return token


def get_current_user(request: Request):
    token = request.cookies.get(SESSION_COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Please log in to continue."
        )

    token_hash = hash_session_token(token)

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT users.id, users.name, users.email, sessions.expires_at
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = ?
            """,
            (token_hash,)
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid session."
            )

        try:
            expiry = datetime.fromisoformat(row[3])

            if expiry <= datetime.now(timezone.utc):
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash = ?",
                    (token_hash,)
                )

                raise HTTPException(
                    status_code=401,
                    detail="Session expired. Please log in again."
                )

        except ValueError:
            raise HTTPException(
                status_code=401,
                detail="Invalid session expiry."
            )

    return {
        "id": row[0],
        "name": row[1],
        "email": row[2]
    }


def set_session_cookie(response: Response, token: str):
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        max_age=SESSION_DURATION_DAYS * 24 * 60 * 60,
        path="/"
    )
# ============================================================
# AUTHENTICATION MODELS
# ============================================================

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


# ============================================================
# AUTHENTICATION API
# ============================================================

@app.post("/api/auth/register")
def register_user(payload: RegisterRequest, response: Response):

    name = payload.name.strip()
    email = payload.email.strip().lower()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Name cannot be empty."
        )

    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid email address."
        )

    hashed_password = password_hash.hash(payload.password)

    try:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO users (
                    name,
                    email,
                    password_hash,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    email,
                    hashed_password,
                    datetime.now(timezone.utc).isoformat()
                )
            )

            user_id = cursor.lastrowid

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    token = create_session(user_id)
    set_session_cookie(response, token)

    return {
        "message": "Account created successfully.",
        "user": {
            "id": user_id,
            "name": name,
            "email": email
        }
    }


@app.post("/api/auth/login")
def login_user(payload: LoginRequest, request: Request, response: Response):
    email = payload.email.strip().lower()
    now = datetime.now(timezone.utc)
    window_start = (now - timedelta(minutes=15)).isoformat()
    client_ip = request.client.host if request.client else "unknown"
    failure_message = None
    user = None

    with get_connection() as connection:
        user = connection.execute(
            """
            SELECT id, name, email, password_hash
            FROM users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

        recent_failures = connection.execute(
            """
            SELECT COUNT(*) FROM security_events
            WHERE email = ? AND event_type = 'login_failed'
              AND created_at >= ?
            """,
            (email, window_start)
        ).fetchone()[0]

        if recent_failures >= 5:
            connection.execute(
                """
                INSERT INTO security_events
                (user_id, email, event_type, severity, details, ip_address, created_at)
                VALUES (?, ?, 'login_blocked', 'Critical', ?, ?, ?)
                """,
                (user[0] if user else None, email,
                 'Login temporarily blocked after repeated failed attempts. Try again after 15 minutes.',
                 client_ip, now.isoformat())
            )
            failure_message = "Too many unsuccessful login attempts. Please try again in 15 minutes."
        else:
            valid_password = user is not None and password_hash.verify(
                payload.password, user[3]
            )
            if not valid_password:
                failure_number = recent_failures + 1
                severity = "Critical" if failure_number >= 5 else "High" if failure_number >= 3 else "Medium"
                details = f"Unsuccessful login attempt {failure_number} within the last 15 minutes."
                connection.execute(
                    """
                    INSERT INTO security_events
                    (user_id, email, event_type, severity, details, ip_address, created_at)
                    VALUES (?, ?, 'login_failed', ?, ?, ?, ?)
                    """,
                    (user[0] if user else None, email, severity, details,
                     client_ip, now.isoformat())
                )
                failure_message = "Incorrect email or password."
            else:
                connection.execute(
                    """
                    INSERT INTO security_events
                    (user_id, email, event_type, severity, details, ip_address, created_at)
                    VALUES (?, ?, 'login_success', 'Info', 'Successful login.', ?, ?)
                    """,
                    (user[0], email, client_ip, now.isoformat())
                )

    # Raise only after the transaction commits, otherwise SQLite rolls back the event.
    if failure_message:
        status_code = 429 if recent_failures >= 5 else 401
        raise HTTPException(status_code=status_code, detail=failure_message)

    token = create_session(user[0])
    set_session_cookie(response, token)
    return {
        "message": "Login successful.",
        "user": {"id": user[0], "name": user[1], "email": user[2]}
    }


@app.get("/api/auth/me")
def get_logged_in_user(
    current_user: dict = Depends(get_current_user)
):
    return {
        "authenticated": True,
        "user": current_user
    }


@app.get("/api/security/alerts")
def get_security_alerts(current_user: dict = Depends(get_current_user)):
    """Return recent authentication security events for the signed-in account."""
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, event_type, severity, details, ip_address, created_at
            FROM security_events
            WHERE user_id = ? OR email = ?
            ORDER BY id DESC
            LIMIT 50
            """,
            (current_user["id"], current_user["email"])
        ).fetchall()

    events = [
        {
            "id": row[0],
            "event_type": row[1],
            "severity": row[2],
            "details": row[3],
            "ip_address": row[4],
            "created_at": row[5]
        }
        for row in rows
    ]
    return {"events": events, "count": len(events)}


@app.post("/api/auth/logout")
def logout_user(
    request: Request,
    response: Response
):

    token = request.cookies.get(SESSION_COOKIE_NAME)

    if token:
        with get_connection() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (hash_session_token(token),)
            )

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax"
    )

    return {"message": "Logged out successfully."}
# ============================================================
# USER WORKSPACE STORAGE
# ============================================================

def load_user_workspace(user_id: int):
    """Load only the workspace belonging to the authenticated user."""

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT dataset_json,
                   findings_json,
                   result_json,
                   reviews_json,
                   investigation_logs_json,
                   file_name
            FROM user_workspaces
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchone()

    if row is None:
        return {
            "dataset": None,
            "findings": [],
            "result": None,
            "reviews": {},
            "investigation_logs": {},
            "file_name": None
        }

    dataset = None

    if row[0]:
        try:
            dataset = pd.read_json(
                io.StringIO(row[0]),
                orient="records"
            )
        except Exception as error:
            print("Workspace dataset restore error:", error)

    return {
        "dataset": dataset,
        "findings": json.loads(row[1] or "[]"),
        "result": json.loads(row[2]) if row[2] else None,
        "reviews": json.loads(row[3] or "{}"),
        "investigation_logs": json.loads(row[4] or "{}"),
        "file_name": row[5]
    }


def save_user_workspace(user_id: int, workspace: dict):
    """Save workspace data under its owner's user ID."""

    dataset = workspace.get("dataset")

    dataset_json = None

    if dataset is not None:
        dataset_json = dataset.to_json(
            orient="records",
            date_format="iso"
        )

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_workspaces (
                user_id,
                dataset_json,
                findings_json,
                result_json,
                reviews_json,
                investigation_logs_json,
                file_name,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(user_id) DO UPDATE SET
                dataset_json = excluded.dataset_json,
                findings_json = excluded.findings_json,
                result_json = excluded.result_json,
                reviews_json = excluded.reviews_json,
                investigation_logs_json = excluded.investigation_logs_json,
                file_name = excluded.file_name,
                updated_at = excluded.updated_at
            """,
            (
                user_id,
                dataset_json,
                json.dumps(workspace.get("findings", []), default=str),
                json.dumps(workspace.get("result"), default=str),
                json.dumps(workspace.get("reviews", {}), default=str),
                json.dumps(
                    workspace.get("investigation_logs", {}),
                    default=str
                ),
                workspace.get("file_name"),
                datetime.now(timezone.utc).isoformat()
            )
        )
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


def apply_review_statuses(findings, review_map=None):
    review_map = review_map or {}
    updated = []
    for finding in findings:
        item = finding.copy()
        item["status"] = review_map.get(item["id"], "Open")
        updated.append(item)
    return updated


# ============================================================
# MAIN ANALYSIS ENGINE
# ============================================================

def analyse(dataframe: pd.DataFrame, review_map=None):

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
        scored_findings,
        review_map
    )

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

    return data, findings, result


# ============================================================
# USER-SCOPED INVESTIGATION HELPERS
# ============================================================

def get_finding_or_404(workspace: dict, finding_id: str):
    finding = next(
        (item for item in workspace["findings"] if item.get("id") == finding_id),
        None
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found.")
    return finding


def build_investigation_detail(workspace: dict, finding_id: str):
    finding = get_finding_or_404(workspace, finding_id)
    payment_ids = {str(value) for value in finding.get("payment_ids", [])}
    vendor_id = str(finding.get("vendor_id", "")).strip().upper()
    related_transactions = []
    data = workspace.get("dataset")

    if data is not None and not data.empty:
        payment_mask = (
            data["payment_id"].astype(str).isin(payment_ids)
            if "payment_id" in data.columns
            else pd.Series(False, index=data.index)
        )
        if "vendor_id_clean" in data.columns:
            vendor_mask = data["vendor_id_clean"].astype(str).str.upper().eq(vendor_id)
        elif "vendor_id" in data.columns:
            vendor_mask = data["vendor_id"].astype(str).str.upper().eq(vendor_id)
        else:
            vendor_mask = pd.Series(False, index=data.index)

        related_transactions = safe_records(data[payment_mask | vendor_mask].head(50))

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
        for item in workspace["findings"]
        if item.get("id") != finding_id
        and str(item.get("vendor_id", "")).strip().upper() == vendor_id
    ]

    return {
        "finding": finding,
        "related_transactions": related_transactions,
        "related_findings": related_findings,
        "history": workspace["investigation_logs"].get(finding_id, [])
    }


def append_investigation_event(workspace: dict, finding_id: str, event_type: str, detail: str):
    events = workspace["investigation_logs"].setdefault(finding_id, [])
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
# USER-SCOPED WORKSPACE API
# ============================================================

def require_workspace(user: dict):
    workspace = load_user_workspace(user["id"])
    if workspace["dataset"] is None or workspace["result"] is None:
        raise HTTPException(status_code=404, detail="No analysed dataset found in this workspace.")
    return workspace


@app.get("/api/current")
def get_current_dataset(current_user: dict = Depends(get_current_user)):
    return require_workspace(current_user)["result"]


@app.get("/api/demo")
def demo(current_user: dict = Depends(get_current_user)):
    workspace = load_user_workspace(current_user["id"])
    try:
        data, findings, result = analyse(get_sample_data(), {})
        result["file_name"] = "ledgermind_demo.csv"
        workspace.update({
            "dataset": data, "findings": findings, "result": result,
            "reviews": {}, "investigation_logs": {},
            "file_name": "ledgermind_demo.csv"
        })
        save_user_workspace(current_user["id"], workspace)
        return result
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Demo analysis failed: {error}")


@app.post("/api/analyse")
async def upload_and_analyse(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    filename = file.filename or ""
    extension = Path(filename).suffix.lower()
    if extension not in [".csv", ".xlsx", ".xls"]:
        raise HTTPException(status_code=400, detail="Only CSV, XLSX and XLS files are supported.")

    try:
        contents = await file.read()
        dataframe = (
            pd.read_csv(io.BytesIO(contents))
            if extension == ".csv"
            else pd.read_excel(io.BytesIO(contents))
        )
        data, findings, result = analyse(dataframe, {})
        result["file_name"] = filename
        workspace = {
            "dataset": data, "findings": findings, "result": result,
            "reviews": {}, "investigation_logs": {}, "file_name": filename
        }
        save_user_workspace(current_user["id"], workspace)
        return result
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Could not process uploaded file: {error}")


@app.get("/api/records")
def get_records(
    offset: int = Query(0, ge=0),
    limit: int = Query(8, ge=1, le=500),
    search: Optional[str] = None,
    current_user: dict = Depends(get_current_user)
):
    data = require_workspace(current_user)["dataset"].copy()
    if search:
        term = search.strip().lower()
        mask = data.astype(str).apply(
            lambda column: column.str.lower().str.contains(term, na=False, regex=False)
        ).any(axis=1)
        data = data[mask]
    return {
        "total": len(data), "offset": offset, "limit": limit,
        "records": safe_records(data.iloc[offset:offset + limit]),
        "columns": list(data.columns)
    }


@app.get("/api/findings")
def get_findings(current_user: dict = Depends(get_current_user)):
    findings = require_workspace(current_user)["findings"]
    return {"total": len(findings), "findings": findings}


@app.get("/api/findings/{finding_id}")
def get_finding_detail(finding_id: str, current_user: dict = Depends(get_current_user)):
    return build_investigation_detail(require_workspace(current_user), finding_id)


class InvestigationNoteCreate(BaseModel):
    note: str


@app.post("/api/findings/{finding_id}/notes")
def add_investigation_note(
    finding_id: str,
    payload: InvestigationNoteCreate,
    current_user: dict = Depends(get_current_user)
):
    workspace = require_workspace(current_user)
    get_finding_or_404(workspace, finding_id)
    note = payload.note.strip()
    if not note:
        raise HTTPException(status_code=400, detail="Note cannot be empty.")
    if len(note) > 2000:
        raise HTTPException(status_code=400, detail="Note must be 2,000 characters or fewer.")
    append_investigation_event(workspace, finding_id, "Analyst note", note)
    save_user_workspace(current_user["id"], workspace)
    return {
        "message": "Investigation note saved.",
        "finding_id": finding_id,
        "history": workspace["investigation_logs"].get(finding_id, [])
    }


class FindingStatusUpdate(BaseModel):
    status: str


@app.patch("/api/findings/{finding_id}/status")
def update_finding_status(
    finding_id: str,
    update: FindingStatusUpdate,
    current_user: dict = Depends(get_current_user)
):
    workspace = require_workspace(current_user)
    allowed = ["Open", "Under Review", "Resolved", "Escalated", "False Positive"]
    if update.status not in allowed:
        raise HTTPException(status_code=400, detail="Invalid status. Allowed statuses: " + ", ".join(allowed))

    finding = get_finding_or_404(workspace, finding_id)
    previous = finding.get("status", "Open")
    workspace["reviews"][finding_id] = update.status
    if previous != update.status:
        append_investigation_event(workspace, finding_id, "Status changed", f"{previous} → {update.status}")
    finding["status"] = update.status
    workspace["result"]["findings"] = workspace["findings"]
    save_user_workspace(current_user["id"], workspace)
    return {
        "message": "Investigation status updated successfully.",
        "finding_id": finding_id,
        "status": update.status,
        "finding": finding
    }


@app.post("/api/cyber/authentication/analyse")
async def analyse_authentication_logs(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    """Screen uploaded authentication logs for suspicious access patterns."""
    filename = (file.filename or "").lower()
    try:
        content = await file.read()
        if filename.endswith(".csv"):
            frame = pd.read_csv(io.BytesIO(content))
        elif filename.endswith((".xlsx", ".xls")):
            frame = pd.read_excel(io.BytesIO(content))
        else:
            raise HTTPException(status_code=400, detail="Upload a CSV or Excel authentication log.")
        findings = detect_authentication_risks(frame)
        return {
            "module": "identity_access_intelligence",
            "records_analysed": int(len(frame)),
            "findings_count": len(findings),
            "findings": findings,
            "disclaimer": "These are screening signals for human review, not proof of account compromise."
        }
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=400, detail=f"Could not analyse authentication log: {error}")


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
