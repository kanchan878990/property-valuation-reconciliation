# ValuSync: Dynamic Regression Model Reconciliation System for Real-Time Property Valuation

A real-time, deterministic, and auditable property valuation reconciliation engine designed for real estate analytics and automated mortgage underwriting.

---

## 📋 Deliverables & Repository Structure

```
property-valuation-reconciliation/
├── run.py                                   # Primary server runner (API + Dashboard)
├── replay.py                                # CLI Event Replay & Decision Trace tool
├── migrate.py                               # Database migration runner (MySQL / SQLite)
├── schema.sql                               # Pure MySQL DDL schema definitions
├── requirements.txt                         # Python dependencies
├── README.md                                # Setup & usage documentation
├── src/
│   ├── config.py                            # Database, source credibility, and server configuration
│   ├── db/
│   │   ├── connection.py                    # Database connection manager with pool & SQLite fallback
│   │   └── models.py                        # SQLAlchemy ORM models (events, state, audit, models)
│   ├── ml/
│   │   ├── dataset.py                       # 6,000-record synthetic housing market generator
│   │   ├── models.py                        # Scikit-Learn LinearRegression & RandomForest pipelines
│   │   ├── train.py                         # Standalone ML training & confidence calibration script
│   │   └── drift.py                         # Model drift detector, rolling MAE, and alert monitor
│   ├── engine/
│   │   └── reconciler.py                    # Deterministic reconciliation engine & tie-breaking logic
│   └── api/
│       ├── schemas.py                       # Pydantic request and response schemas
│       └── main.py                          # FastAPI REST API endpoints
├── static/                                  # Real-time visual dashboard (HTML5 / CSS3 / ES6)
│   ├── index.html                           # High-aesthetic responsive UI dashboard
│   ├── app.css                              # Custom responsive Vanilla CSS styling
│   └── app.js                               # Frontend logic, time-travel player, and live presets
├── fixtures/                                # Comprehensive JSON event test fixtures (≥5 edge cases)
│   ├── comprehensive_edge_cases.json        # 10 events covering all 5 interacting edge scenarios
│   ├── sample_events.json                   # Standard multi-source event sequence
│   └── conflict_events.json                 # Conflicts, duplicates, and out-of-order sequence
├── audit_outputs/                           # Exported decision traces & compliance logs
│   ├── audit_decision_trace.json            # Machine-readable JSON audit decision log
│   └── decision_trace_report.md             # Human-readable Markdown underwriting report
└── tests/                                   # 100% passing automated test suite (pytest)
    └── test_reconciliation.py               # 12 automated unit and integration tests
```

---

## ⚡ Quick Start Guide (Clone ➔ Setup ➔ Run ➔ Test)

### 1. Clone & Navigate
```bash
git clone <YOUR_GITHUB_REPO_URL>
cd property-valuation-reconciliation
```

### 2. Environment Setup & Install Dependencies
```bash
# Create and activate a virtual environment (optional but recommended)
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Database Setup & Migration (MySQL / SQLite)
The system works out-of-the-box with **SQLite** for instant local execution and seamlessly connects to **MySQL** when configured in environment variables or `.env`:

```bash
# To configure MySQL (optional):
# Set environment variables:
# MYSQL_HOST=localhost MYSQL_PORT=3306 MYSQL_USER=root MYSQL_PASSWORD=password MYSQL_DB=property_valuation_db DB_TYPE=mysql

# Run database migrations:
python migrate.py

# Or execute pure MySQL DDL:
mysql -u root -p < schema.sql
```

### 4. Train Models & Launch API & Dashboard
```bash
python run.py
```
Open your browser at:
- **Interactive UI Dashboard**: 👉 **[http://localhost:8000](http://localhost:8000)**
- **Swagger REST API Documentation**: 👉 **[http://localhost:8000/docs](http://localhost:8000/docs)**
- **ReDoc Interactive Documentation**: 👉 **[http://localhost:8000/redoc](http://localhost:8000/redoc)**

---

## 🧪 Running Automated Tests

Run the complete pytest test suite covering all functional requirements and edge cases:

```bash
pytest tests/ -v
```

### Test Coverage (12 Passing Tests):
1. `test_event_ingestion_success` — Verifies `201 Created` and initial state creation.
2. `test_duplicate_event_rejection` — Verifies `409 Conflict` on duplicate event fingerprints.
3. `test_malformed_event_rejection` — Verifies `400 Bad Request` on invalid/missing fields.
4. `test_fresher_timestamp_state_update` — Verifies state increments version on fresher timestamp.
5. `test_out_of_order_event_retained` — Verifies older timestamp event does not overwrite newer state.
6. `test_audit_trail_endpoint` — Verifies `GET /audit?property_id={id}` returns complete provenance.
7. `test_source_accuracy_tie_breaker` — Verifies MLS (0.95) wins over Zillow (0.80) on equal timestamps.
8. `test_replay_determinism_consistency` — Verifies replaying events from scratch yields identical states.
9. `test_model_drift_monitoring_and_retraining` — Verifies rolling MAE drift detection & online retraining.
10. `test_property_time_travel_history` — Verifies bi-temporal state history retrieval for UI replay.
11. `test_edge_case_midnight_timestamp_transition` — Verifies date rollover arbitration (`23:59:59Z` to `00:00:01Z`).
12. `test_edge_case_late_arriving_event` — Verifies deterministic resolution when late event arrives.

---

## 🛠️ CLI Event Replay & Decision Trace Export

Replay JSON event fixtures from scratch to verify 100% deterministic reproducibility:

```bash
# Replay comprehensive edge case fixture from clean state
python replay.py fixtures/comprehensive_edge_cases.json --clean

# Replay standard sample events fixture
python replay.py fixtures/sample_events.json --clean
```

### Where Fixtures & Audit Outputs Live:
- **Fixture files**: [`fixtures/comprehensive_edge_cases.json`](fixtures/comprehensive_edge_cases.json), [`fixtures/sample_events.json`](fixtures/sample_events.json), [`fixtures/conflict_events.json`](fixtures/conflict_events.json)
- **Audit Decision Trace Output**: [`audit_outputs/audit_decision_trace.json`](audit_outputs/audit_decision_trace.json)
- **Human-Readable Audit Report**: [`audit_outputs/decision_trace_report.md`](audit_outputs/decision_trace_report.md)

---

## ⚖️ Deterministic Reconciliation & Tie-Breaking Rules

When multiple valuations exist for a property, the reconciliation engine resolves conflicts using a strict deterministic hierarchy:
1. **Model Confidence**: Highest calibrated model confidence ($1.0 - \text{MAPE}$) wins.
2. **Timestamp Freshness**: If confidence is identical, the event with the latest ISO 8601 timestamp wins.
3. **Source Historical Accuracy**: If timestamps are identical, the source with highest accuracy wins (`MLS (0.95)` > `CountyAppraiser (0.92)` > `Realtor (0.88)` > `Redfin (0.85)` > `Zillow (0.80)`).
4. **Deterministic Signature**: If still tied, a deterministic signature hash breaks the tie reproducibly.

---

## 📡 REST API Reference

| Method | Endpoint | Description | Status Codes |
|---|---|---|---|
| `POST` | `/events` | Ingest real-time property valuation event | `201`, `409`, `400` |
| `GET` | `/audit?property_id={id}` | Query immutable audit trail for a property | `200` |
| `GET` | `/properties/{id}` | Get current reconciled property valuation state | `200`, `404` |
| `GET` | `/properties/{id}/history` | Get chronological decision history for Time-Travel player | `200` |
| `GET` | `/properties` | List all tracked properties and latest valuations | `200` |
| `GET` | `/models` | Model registry metadata, validation MAE, RMSE, $R^2$, and confidence | `200` |
| `GET` | `/drift` | Real-time model drift metrics & rolling error statistics | `200` |
| `POST` | `/drift/simulate` | Simulate market shock / drift event | `200` |
| `POST` | `/models/retrain` | Trigger automated model retraining and calibration | `200` |
| `POST` | `/reset` | Clean reset system state for deterministic test runs | `200` |
