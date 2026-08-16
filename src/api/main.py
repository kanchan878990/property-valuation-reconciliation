import logging
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pathlib import Path

from src.config import BASE_DIR
from src.db.connection import get_db, init_db, reset_db
from src.db.models import EventRecord, PropertyReconciledState, AuditLog, ModelMetadata
from src.engine.reconciler import ReconciliationEngine
from src.ml.models import ModelRegistry
from src.api.schemas import (
    EventIngestRequest,
    EventResponse,
    AuditEntryResponse,
    PropertyStateResponse,
    ModelInfoResponse,
)

from contextlib import asynccontextmanager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

reconciler = ReconciliationEngine()
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes database tables and pre-trains regression models upon server startup."""
    logger.info("Initializing system on startup...")
    init_db()
    ModelRegistry.get_instance()
    logger.info("System startup complete.")
    yield


app = FastAPI(
    title="Property Valuation Reconciliation System",
    description="Dynamic Regression Model Reconciliation System for Real-Time Property Valuation",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


DOCS_DIR = BASE_DIR / "docs"

# Serve UI Static Assets
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/report", include_in_schema=False)
def serve_summary_report():
    """Serves the printable executive summary and technical report for HOD / Judges."""
    report_file = DOCS_DIR / "ValuSync_Project_Summary_Report.html"
    if report_file.exists():
        return FileResponse(str(report_file))
    return JSONResponse({"error": "Report file not found."})


@app.get("/", include_in_schema=False)
def serve_ui():
    """Serves the main real-time property valuation dashboard."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return JSONResponse({"message": "Property Valuation Reconciliation API is running. UI dashboard at /static/index.html"})


@app.post("/events", status_code=status.HTTP_201_CREATED, response_model=EventResponse)
def ingest_event(event_in: EventIngestRequest, db: Session = Depends(get_db)):
    """
    Accepts real-time property valuation events via HTTP POST.
    - Returns 201 Created on success
    - Returns 409 Conflict on duplicate event
    - Returns 400 Bad Request on malformed event
    """
    result = reconciler.process_event(
        db=db,
        property_id=event_in.property_id,
        source=event_in.source,
        timestamp_str=event_in.timestamp,
        features=event_in.features,
        valuation=event_in.valuation
    )

    if result.status_code == 409:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=result.message)
    elif result.status_code == 400:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result.message)
    elif result.status_code != 201:
        raise HTTPException(status_code=result.status_code, detail=result.message)

    return EventResponse(
        status="success",
        property_id=result.property_id,
        valuation=result.valuation,
        model_used=result.model_used,
        confidence_score=result.confidence_score,
        reason=result.reason,
        version=result.version or 1
    )


@app.get("/audit", response_model=List[AuditEntryResponse])
def get_audit_trail(
    property_id: Optional[str] = Query(None, description="Property ID to filter audit trail"),
    db: Session = Depends(get_db)
):
    """
    Returns the immutable audit trail for a property or all properties.
    """
    query = db.query(AuditLog)
    if property_id:
        query = query.filter(AuditLog.property_id == property_id)
    
    logs = query.order_by(AuditLog.decision_timestamp.asc(), AuditLog.id.asc()).all()
    return [log.to_dict() for log in logs]


@app.get("/properties/{property_id}", response_model=PropertyStateResponse)
def get_property_state(property_id: str, db: Session = Depends(get_db)):
    """Returns the current reconciled state for a given property."""
    state = db.query(PropertyReconciledState).filter_by(property_id=property_id).first()
    if not state:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No valuation state found for property '{property_id}'."
        )
    return state.to_dict()


@app.get("/properties", response_model=List[PropertyStateResponse])
def list_all_properties(db: Session = Depends(get_db)):
    """Lists all properties and their latest reconciled valuation state."""
    states = db.query(PropertyReconciledState).order_by(PropertyReconciledState.reconciled_at.desc()).all()
    return [state.to_dict() for state in states]


@app.get("/models")
def get_model_registry_info():
    """Returns metadata, historical accuracy (MAE, RMSE, R2), and calibrated confidence scores."""
    registry = ModelRegistry.get_instance()
    return registry.get_model_metrics()


from src.ml.drift import drift_detector


@app.get("/drift")
def get_drift_metrics():
    """Returns real-time model drift metrics, rolling MAE, and automated retraining alerts."""
    return drift_detector.calculate_drift_metrics()


@app.post("/drift/simulate")
def simulate_market_drift(severity: str = Query("moderate", pattern="^(moderate|severe)$")):
    """Simulates market drift event by logging actual closed sales diverging from predictions."""
    result = drift_detector.simulate_drift_event(severity=severity)
    return {"status": "success", "drift_metrics": result}


@app.post("/models/retrain")
def retrain_models(db: Session = Depends(get_db)):
    """Triggers ML training pipeline on refreshed dataset and recalibrates confidence scores."""
    from src.ml.train import run_training
    run_training()
    # Reset drift tracker to healthy
    drift_detector.ground_truth_records.clear()
    registry = ModelRegistry.get_instance()
    return {"status": "success", "message": "Models successfully retrained and recalibrated.", "models": registry.get_model_metrics()}


@app.get("/properties/{property_id}/history")
def get_property_history(property_id: str, db: Session = Depends(get_db)):
    """Returns chronological list of state updates and audit decisions for Time-Travel Replay."""
    audits = db.query(AuditLog).filter_by(property_id=property_id).order_by(AuditLog.decision_timestamp.asc()).all()
    events = db.query(EventRecord).filter_by(property_id=property_id).order_by(EventRecord.timestamp.asc()).all()
    
    return {
        "property_id": property_id,
        "event_count": len(events),
        "audit_count": len(audits),
        "events": [e.to_dict() for e in events],
        "audit_trail": [a.to_dict() for a in audits]
    }


@app.get("/events/ledger")
def get_raw_events(
    property_id: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Returns raw event ledger for debugging and provenance inspection."""
    query = db.query(EventRecord)
    if property_id:
        query = query.filter(EventRecord.property_id == property_id)
    events = query.order_by(EventRecord.timestamp.asc()).all()
    return [e.to_dict() for e in events]


@app.post("/reset")
def reset_system(db: Session = Depends(get_db)):
    """Resets all database tables to provide a clean state for deterministic test and replay runs."""
    reset_db()
    drift_detector.ground_truth_records.clear()
    ModelRegistry.get_instance()
    return {"status": "success", "message": "Database reset and re-initialized."}

