# LEDGERMIND

### AI-Assisted Financial Intelligence, Anomaly Detection & Investigation Platform

LEDGERMIND is a financial intelligence and investigation platform designed to help businesses identify unusual financial activity, screen transaction records, prioritise potential risks, and investigate suspicious patterns through an evidence-oriented workflow.

It combines rule-based financial detection, unsupervised machine learning, risk scoring, and authentication-log screening in a unified application.

The platform aims to make financial oversight more structured, explainable, and accessible, particularly for small and medium-sized businesses.

**Live Application:** https://ledgermind-nu.vercel.app/  
**Backend API:** https://ledgermind-api-hndh.onrender.com  
**Repository:** https://github.com/Surabhi-Bharati/LEDGERMIND

---

## Table of Contents

1. Project Overview
2. Problem Statement
3. Key Features
4. System Architecture
5. Financial Intelligence Engine
6. Machine Learning and Anomaly Detection
7. Risk Scoring and Prioritisation
8. Cybersecurity Intelligence
9. Investigation Management
10. Authentication and Database
11. Technology Stack
12. Project Structure
13. Installation and Setup
14. Environment Variables
15. API Overview
16. Current Limitations
17. Future Development Roadmap
18. Disclaimer

---

## 1. Project Overview

Financial transactions contain patterns that can indicate operational irregularities, duplicate payments, unusual vendor behaviour, and potential financial risks.

However, identifying these patterns becomes increasingly difficult when financial information is distributed across spreadsheets, invoices, purchase orders, and separate business workflows.

LEDGERMIND addresses this problem through a modular financial intelligence system.

Users can upload financial transaction datasets, run multiple detection mechanisms, examine prioritised findings, and maintain an investigation workflow.

The platform also includes an authentication-log screening module to identify potentially suspicious login behaviour.

### Core capabilities

- Financial transaction analysis.
- Rule-based anomaly detection.
- Machine-learning-based anomaly screening.
- Composite risk scoring.
- Vendor and payment pattern analysis.
- Authentication-log security screening.
- Investigation notes and status tracking.
- Persistent user accounts and workspaces.
- PostgreSQL-backed application storage.

---

## 2. Problem Statement

Businesses frequently encounter financial irregularities that are difficult to identify through manual examination.

Examples include:

- Duplicate or repeated payments.
- Unusual invoice amounts.
- Purchase-order discrepancies.
- Multiple payments made within short intervals.
- Unusual vendor transaction patterns.
- Unexpected transaction timing.
- Suspicious authentication activity.

Traditional spreadsheet-based reviews can make it difficult to connect these signals, determine which findings deserve attention, and maintain a structured investigation history.

LEDGERMIND aims to bridge the gap between financial anomaly screening and investigation management.

---

## 3. Key Features

### Financial Analysis

- Upload CSV and Excel transaction datasets.
- Validate and preprocess transaction records.
- Analyse vendor and payment patterns.
- Identify potential financial irregularities.
- Generate structured findings.

### Detection and Intelligence

- Deterministic financial detection rules.
- Isolation Forest anomaly detection.
- Composite risk scoring.
- Severity-based prioritisation.
- Supporting evidence for generated findings.

### Cybersecurity Screening

- Analyse supplied authentication-event logs.
- Identify repeated failed login attempts.
- Detect successful logins following multiple failures.
- Identify unusual login timing.
- Generate security findings for human review.

### Investigation Workspace

- Review generated findings.
- Inspect affected transactions.
- Add analyst notes.
- Update investigation statuses.
- Maintain investigation activity history.
- Store user-specific workspace information.

### Persistent Authentication

- User registration and login.
- Password hashing.
- Secure session tokens.
- HTTP-only session cookies.
- Persistent sessions using PostgreSQL.
- Login failure tracking and temporary blocking.

---

## 4. System Architecture

LEDGERMIND follows a modular client-server architecture.

```text
                 LEDGERMIND
                      |
          +-----------+-----------+
          |                       |
       Frontend                Backend
          |                       |
     React + Vite              FastAPI
     Tailwind CSS                 |
          |          +------------+------------+
          |          |            |            |
          |      Financial      ML Engine   Cybersecurity
          |      Detection      Isolation   Detection
          |      Rules          Forest      Rules
          |          |            |            |
          |          +------------+------------+
          |                       |
          |                 Risk Scoring
          |                       |
          |               Investigation Data
          |                       |
          +------------------- PostgreSQL
                                  |
                              Neon Cloud
```

### Application workflow

1. User authenticates.
2. User uploads a financial dataset.
3. Backend validates and preprocesses the records.
4. Financial detection rules examine known irregularities.
5. Isolation Forest identifies statistically unusual observations.
6. Findings are processed through the risk-scoring engine.
7. Results are returned to the frontend.
8. Users inspect findings and manage investigations.
9. User-specific application information is persisted in PostgreSQL.

---

## 5. Financial Intelligence Engine

The financial detection engine combines deterministic rules with statistical anomaly screening.

### Rule-Based Detection

The existing financial detection module examines several categories of potential irregularities:

| Detection category | Purpose |
|---|---|
| Duplicate payments | Identify repeated or duplicate-like payment records |
| Invoice irregularities | Identify repeated or inconsistent invoice references |
| Purchase-order discrepancies | Compare invoice and purchase-order information |
| PO overbilling | Identify payments exceeding purchase-order amounts |
| Rapid payments | Identify unusually close payment sequences |
| Split payments | Screen multiple smaller payments against relevant thresholds |
| Vendor anomalies | Identify unusual vendor-level transaction behaviour |
| Global amount anomalies | Identify unusually large or small transaction values |
| Weekend payments | Screen transactions occurring on weekends |

Each rule produces structured findings containing information about the detected pattern and supporting records.

Detection rules are designed to identify potential irregularities, not establish fraudulent intent.

---

## 6. Machine Learning and Anomaly Detection

LEDGERMIND currently incorporates an unsupervised machine-learning anomaly detection mechanism using **Isolation Forest**.

### Isolation Forest

Isolation Forest identifies observations that appear unusual relative to the supplied transaction dataset.

Unlike supervised classification, it does not require a labelled fraud example for every anomaly pattern.

The existing implementation uses engineered financial features, including:

- Transaction amounts.
- Invoice and purchase-order differences.
- Vendor-level deviations.
- Transaction frequency.
- Payment timing.

Numerical features are prepared and scaled before anomaly scoring.

### Why Isolation Forest?

Isolation Forest is useful for identifying unusual observations in datasets where labelled examples of every potential irregularity are unavailable.

Its output provides an additional screening signal alongside deterministic detection rules.

**Important:** Isolation Forest identifies statistical unusualness, not fraud probability. Its output must be interpreted alongside financial context and supporting evidence.

### Current ML scope

The existing model performs anomaly screening on uploaded transaction datasets.

Training and benchmarking on representative labelled real-world fraud datasets, supervised fraud classification, and advanced temporal and graph-based models are planned research and development activities.

---

## 7. Risk Scoring and Prioritisation

LEDGERMIND includes a composite risk-scoring engine that helps prioritise generated findings.

The scoring mechanism considers multiple dimensions:

- **Severity:** The seriousness assigned to the detected pattern.
- **Pattern:** The category and characteristics of the finding.
- **Exposure:** The financial amount potentially involved.
- **Evidence:** The supporting information available.
- **Recurrence:** Whether related activity appears repeatedly.

### Risk Classification

| Risk category | Score |
|---|---:|
| Critical | 80 and above |
| High | 60–79 |
| Medium | 35–59 |
| Low | Below 35 |

Findings are ranked to help users focus on potentially more significant cases.

Related payment identifiers are treated as overlap context rather than automatically receiving additional score bonuses.

Risk scores are prioritisation indicators, not calibrated probabilities of fraud.

---

## 8. Cybersecurity Intelligence

LEDGERMIND includes a separate authentication-event screening module.

The module analyses supplied authentication logs and identifies patterns that may warrant security review.

### Current detection capabilities

**1. Repeated Failed Login Attempts**

Identifies five or more failed login attempts for the same account and IP address within a sliding 15-minute window.

**2. Successful Login Following Repeated Failures**

Identifies a successful login following at least three failed attempts for the same account and IP address within the preceding 30 minutes.

**3. Unusual Login Timing**

Flags successful authentication events occurring before 05:00 UTC.

### Technical Implementation

- Python.
- Pandas.
- Timestamp parsing and normalisation.
- Group-based event analysis.
- Sliding time-window detection.
- Structured security findings.

The current cybersecurity detection module is rule-based. It does not yet use a trained machine-learning model.

The module analyses submitted logs rather than continuously monitoring live network activity.

---

## 9. Investigation Management

Detection is only one part of financial intelligence.

LEDGERMIND also provides an investigation workflow for reviewing generated findings.

Users can:

- Open individual findings.
- Examine supporting information.
- Review affected transaction records.
- Add investigation notes.
- Change finding statuses.
- Track investigation activity.

### Supported investigation statuses

- Open
- Under Review
- Resolved
- Escalated
- False Positive

The investigation workflow helps preserve context and organise the review of detected irregularities.

---

## 10. Authentication and Database

LEDGERMIND uses PostgreSQL for persistent application storage.

### Database

**PostgreSQL hosted through Neon.**

The application uses PostgreSQL to persist:

- User accounts.
- Password hashes.
- Authentication sessions.
- Security events.
- User-specific workspaces.
- Investigation-related information.

### Authentication Security

Implemented security mechanisms include:

- Password hashing using `pwdlib`.
- Random session token generation.
- SHA-256 hashing of session tokens before storage.
- HTTP-only session cookies.
- Seven-day session expiration.
- Failed-login tracking.
- Temporary blocking following repeated unsuccessful login attempts.

The database migration from SQLite to PostgreSQL was introduced to improve persistence across backend restarts and deployments.

---

## 11. Technology Stack

### Frontend

- React.js
- Vite
- Tailwind CSS
- JavaScript

### Backend

- Python
- FastAPI
- Pandas
- NumPy
- Pydantic

### Machine Learning

- Scikit-learn
- Isolation Forest
- Feature engineering
- Statistical anomaly detection

### Database and Security

- PostgreSQL
- Neon
- Psycopg 3
- pwdlib
- SHA-256 session-token hashing

### Development and Deployment

- Git
- GitHub
- Visual Studio Code
- Vercel
- Render

---

## 12. Project Structure

```text
LEDGERMIND/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── detection.py
│   │   ├── ml_detection.py
│   │   ├── risk_scoring.py
│   │   ├── cyber_detection.py
│   │   └── ledgermind.db
│   │
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.js
│
└── README.md
```

*This is a simplified representation of the core project structure.*

---

## 13. Installation and Setup

### Prerequisites

- Python 3.10 or later.
- Node.js and npm.
- Git.
- A PostgreSQL database for persistent database-backed development.

### Clone the repository

```bash
git clone https://github.com/Surabhi-Bharati/LEDGERMIND.git

cd LEDGERMIND
```

### Backend setup

Navigate to the backend directory:

```bash
cd backend
```

Create a virtual environment:

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the required environment variables before starting the backend.

Run FastAPI:

```bash
uvicorn app.main:app --reload
```

Backend API documentation:

```text
http://127.0.0.1:8000/docs
```

### Frontend setup

Open another terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

The frontend will normally be available at:

```text
http://localhost:5173
```

---

## 14. Environment Variables

The backend requires environment-specific configuration.

Example configuration:

```env
DATABASE_URL=your_postgresql_connection_string

COOKIE_SECURE=false
```

For production deployments:

- Configure `DATABASE_URL` through the hosting provider's environment settings.
- Set `COOKIE_SECURE=true`.
- Never commit `.env` files or database credentials to GitHub.
- Use the appropriate secure database connection settings.

The actual connection string must never be included in the repository or README.

---

## 15. API Overview

The FastAPI backend exposes endpoints for application functionality.

Current endpoint groups include:

| Endpoint group | Purpose |
|---|---|
| Authentication | Registration, login, logout and current-user access |
| Financial analysis | Upload and analyse financial datasets |
| Findings | Retrieve and review generated findings |
| Investigation | Update statuses and manage investigation notes |
| Cybersecurity | Analyse submitted authentication-event logs |
| Workspace | Persist and retrieve user-specific application data |

The interactive API documentation is available through FastAPI Swagger UI at `/docs` when the backend is running.

---

## 16. Current Limitations

LEDGERMIND is an evolving prototype and has not yet been established as a production-certified fraud detection or cybersecurity platform.

Current limitations include:

- Financial detection rules require validation against diverse business datasets.
- Isolation Forest output depends on the uploaded transaction population and feature quality.
- The current ML implementation is not a validated real-world fraud classifier.
- The cybersecurity module uses deterministic rules rather than trained ML.
- Authentication-log analysis is based on supplied records, not continuous monitoring.
- Fixed thresholds may generate false positives or miss sophisticated patterns.
- Advanced vendor relationship and graph analysis are not yet implemented.
- External accounting-system integrations are not yet implemented.
- Automated Gmail intelligence integration is planned, not currently available.

An anomaly or security alert is a signal for investigation, not proof of wrongdoing.

---

## 17. Future Development Roadmap

LEDGERMIND is being developed towards a broader financial and cybersecurity intelligence platform.

### Financial Intelligence

- Training and benchmarking with real-world fraud datasets.
- Supervised fraud classification using XGBoost, LightGBM and CatBoost.
- Advanced anomaly detection.
- Vendor behavioural baselines.
- Temporal anomaly detection.
- Graph-based financial relationship analysis.
- Improved invoice and purchase-order matching.

### AI and Explainability

- SHAP-based explanations.
- Natural-language investigation assistance.
- Financial document information extraction.
- AI-assisted investigation summaries.
- Context-aware finding explanations.

### Gmail Integration

Planned Google Gmail API integration using OAuth 2.0.

Potential capabilities include:

- Relevant financial email retrieval.
- Invoice and receipt extraction.
- Purchase-order identification.
- Vendor communication analysis.
- Suspicious payment-instruction detection.
- Phishing and email-security screening.
- Correlation between email evidence and transaction records.

### Cybersecurity

- ML-assisted authentication-log analysis.
- Behavioural anomaly detection.
- Suspicious IP and device activity analysis.
- Advanced phishing indicators.
- Threat intelligence integration.
- Continuous monitoring capabilities.

### Product Development

- Organisation-level accounts.
- Role-based access control.
- Team collaboration.
- Advanced audit trails.
- Financial reporting.
- External accounting integrations.
- Improved monitoring, backup and recovery.

---

## 18. Disclaimer

LEDGERMIND is an AI-assisted financial intelligence and investigation-support platform.

Its findings are intended to help users identify unusual patterns and prioritise further review.

The platform does not independently establish fraud, financial misconduct, account compromise, or malicious intent.

All generated findings should be interpreted in context and reviewed by authorised human investigators.

---

## Project Vision

**LEDGERMIND — Financial intelligence for clearer investigations.**

The long-term vision is to develop an integrated platform that connects financial records, business communications, machine learning, and cybersecurity intelligence to help organisations investigate risks with greater clarity and supporting evidence.

