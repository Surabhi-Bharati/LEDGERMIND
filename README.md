# LEDGERMIND
### AI-Powered Financial Fraud Detection & Investigation Platform

**Detect suspicious financial activity. Trace the evidence. Prevent avoidable losses.**

LEDGERMIND is an intelligent financial fraud screening and investigation platform designed to help small and medium-sized businesses identify unusual payment activity, detect potential financial irregularities, and investigate suspicious transactions.

It combines rule-based detection, unsupervised machine learning, risk scoring, and an investigation workspace to turn raw financial transaction data into actionable review findings.

Rather than simply flagging transactions, LEDGERMIND provides supporting evidence, prioritises findings, and helps analysts track investigations.

---

## Why LEDGERMIND?

Financial irregularities can be difficult to identify when businesses process multiple payments across vendors, invoices, and purchase orders.

Traditional manual reviews can overlook patterns such as duplicate payments, unusual transaction amounts, repeated invoice references, and suspicious payment timing.

LEDGERMIND addresses this challenge by combining predefined financial detection rules with machine-learning-based anomaly screening.

The goal is to help businesses identify transactions that deserve closer attention before potential financial losses go unnoticed.

## Key Features

### 1. Financial Transaction Analysis
- Upload transaction datasets in CSV format.
- Process and analyse payment records.
- Examine vendors, invoices, payment amounts, dates, and transaction statuses.
- Generate findings from uploaded financial data.

### 2. Rule-Based Fraud Screening

LEDGERMIND implements multiple detection mechanisms:

| Detection rule | Purpose |
|---|---|
| Duplicate payments | Identifies matching completed payments against the same vendor and invoice |
| Repeated invoice references | Detects repeated invoice references with different payment amounts |
| PO overbilling | Identifies completed payments exceeding recorded purchase-order amounts |
| Invoice–PO mismatch | Highlights invoice amounts exceeding recorded PO values |
| Rapid vendor payments | Identifies multiple payments to the same vendor within a short period |
| Split payments | Screens for possible payment splitting when approval-limit and PO information are available |
| Vendor amount anomalies | Identifies unusually large payments relative to vendor history |
| Global amount anomalies | Screens for unusually large payments across the dataset |
| Weekend payments | Highlights completed payments recorded on weekends |

### 3. Machine Learning Anomaly Detection

LEDGERMIND uses the **Isolation Forest algorithm**, an unsupervised machine learning technique, to identify unusual transaction behaviour.

The ML detection engine incorporates transaction characteristics such as:
- Payment amounts.
- Vendor payment behaviour.
- Transaction frequency.
- Payment timing.
- Historical transaction patterns.

The system also accounts for limited transaction history. Small datasets are treated as experimental screening environments, and insufficient vendor history reduces the strength of supporting evidence.

**Important:** Anomaly scores represent relative unusualness, not the probability that a transaction is fraudulent.

### 4. Risk Scoring Engine

LEDGERMIND includes a transparent risk-scoring mechanism that prioritises findings.

The scoring engine considers:

- Severity of the finding.
- Detection pattern.
- Recorded financial exposure.
- Evidence quality.
- Recurrence of suspicious patterns.

Each finding receives a risk score and corresponding risk classification.

Overlapping findings are also identified so that repeated alerts about the same transactions are not automatically treated as independent evidence.

The risk score is a prioritisation mechanism, not a calibrated fraud probability.

### 5. Investigation Workspace

Each finding can be opened for further investigation.

The workspace supports:
- Detailed finding information.
- Related transaction records.
- Other findings associated with the same vendor.
- Analyst notes.
- Investigation status updates.
- Persistent investigation activity history.

This allows analysts to review findings and document their decisions rather than relying on automated alerts alone.

---

## Technology Stack

### Frontend
- React.js
- Vite
- JavaScript
- Recharts
- Lucide React
- CSS

### Backend
- Python
- FastAPI
- Pandas
- NumPy
- SQLite

### Machine Learning
- Scikit-learn
- Isolation Forest
- RobustScaler
- Statistical anomaly detection

### Data Processing
- Pandas
- NumPy
- OpenPyXL

### Development Tools
- Visual Studio Code
- Git
- GitHub
- Uvicorn

---

## System Architecture

```text
             FINANCIAL TRANSACTION DATA
                       |
                       v
                 CSV UPLOAD
                       |
                       v
              FASTAPI BACKEND
                       |
                       v
              DATA PREPROCESSING
                       |
              +--------+--------+
              |                 |
              v                 v
        RULE-BASED          ML ANOMALY
         DETECTION           DETECTION
              |                 |
              +--------+--------+
                       |
                       v
               FINDING GENERATION
                       |
                       v
               RISK SCORING ENGINE
                       |
                       v
             INVESTIGATION RECORDS
                       |
                       v
                SQLITE STORAGE
                       |
                       v
               REACT DASHBOARD
                       |
                       v
              ANALYST INVESTIGATION
```

## Project Structure

```text
LEDGERMIND_BASE/
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── detection.py
│   │   ├── risk_scoring.py
│   │   ├── ml_detection.py
│   │   └── ledgermind.db
│   │
│   ├── requirements.txt
│   └── test_ml.py
│
└── frontend/
    ├── src/
    │   ├── main.jsx
    │   └── style.css
    │
    └── package.json
```

## Getting Started

### Prerequisites

Make sure you have installed:

- Python 3.10 or later
- Node.js and npm
- Git

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/LEDGERMIND.git
cd LEDGERMIND
```

### 2. Set up the backend

```bash
cd backend

python -m venv venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
uvicorn app.main:app --reload
```

The backend will be available at:

`http://127.0.0.1:8000`

FastAPI documentation:

`http://127.0.0.1:8000/docs`

### 3. Set up the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

The frontend will be available at:

`http://localhost:5173`

### 4. Start analysing transactions

1. Open the frontend in your browser.
2. Upload a supported transaction CSV file.
3. Allow LEDGERMIND to analyse the records.
4. Review the generated findings and risk scores.
5. Open individual findings to inspect supporting evidence.
6. Add investigation notes and update review statuses.

---

## Input Dataset Format

The transaction screening pipeline supports the following CSV fields:

| Column | Description |
|---|---|
| payment_id | Unique payment identifier |
| vendor_id | Vendor identifier |
| vendor_name | Vendor name |
| invoice_number | Invoice reference |
| payment_amount | Transaction amount |
| payment_date | Payment date |
| status | Payment status |
| po_amount | Recorded purchase-order amount |
| category | Transaction category |

Some detection mechanisms require additional information. For example, split-payment detection requires approval-limit and PO-number fields.

Optional fields should not be assumed to exist in every accounting export.

## Important Limitations

LEDGERMIND is a financial fraud screening and investigation support system.

- An unusual transaction is not necessarily fraudulent.
- A high risk score does not establish that fraud occurred.
- Small datasets may not provide enough historical information for reliable vendor comparisons.
- Some detection rules depend on the availability and quality of purchase-order and approval information.
- Findings should be reviewed against original invoices, purchase orders, payment records, and authorisation documents.

Final decisions should always involve human review.

## Current Development Status

The current development version includes:

- CSV-based transaction analysis.
- Rule-based financial anomaly screening.
- Isolation Forest-based ML screening.
- Vendor behaviour analysis.
- Risk Scoring Engine v2.0.
- Finding overlap identification.
- Investigation details and related transaction records.
- Analyst notes and activity history.
- SQLite-backed persistence.

**Deployment:** Local development environment. Public deployment is planned.

## Future Improvements

- Transaction relationship and vendor network analysis.
- Improved cumulative purchase-order monitoring.
- More comprehensive model evaluation.
- False-positive analysis and detection calibration.
- Enhanced evidence explainability.
- Secure production deployment.
- Expanded accounting-system integrations.

## Project Objective

LEDGERMIND aims to make financial fraud screening more accessible to small and medium-sized businesses by combining machine learning with transparent detection rules and structured investigation workflows.

The focus is not simply on generating alerts, but on helping analysts understand why a transaction deserves attention and what evidence should be examined next.

---

**LEDGERMIND — Detect. Investigate. Protect.**