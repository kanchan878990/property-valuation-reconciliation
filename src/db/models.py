import datetime
import json
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Text,
    UniqueConstraint,
    Index
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class EventRecord(Base):
    """Stores all ingested property valuation events for provenance and replay."""
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    property_id = Column(String(64), nullable=False, index=True)
    source = Column(String(64), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    valuation = Column(Float, nullable=False)
    features_json = Column(Text, nullable=False)
    event_hash = Column(String(64), nullable=False, unique=True, index=True)
    ingested_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("property_id", "source", "timestamp", name="uq_event_prop_src_time"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "property_id": self.property_id,
            "source": self.source,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "valuation": self.valuation,
            "features": json.loads(self.features_json) if self.features_json else {},
            "event_hash": self.event_hash,
            "ingested_at": self.ingested_at.isoformat() if self.ingested_at else None,
        }


class PropertyReconciledState(Base):
    """Maintains the single, consistent, latest reconciled state per property."""
    __tablename__ = "reconciled_state"

    property_id = Column(String(64), primary_key=True)
    valuation = Column(Float, nullable=False)
    source = Column(String(64), nullable=False)
    model_used = Column(String(64), nullable=False)
    confidence_score = Column(Float, nullable=False)
    event_timestamp = Column(DateTime, nullable=False)
    reconciled_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    features_json = Column(Text, nullable=True)
    version = Column(Integer, default=1, nullable=False)

    def to_dict(self):
        return {
            "property_id": self.property_id,
            "valuation": self.valuation,
            "source": self.source,
            "model_used": self.model_used,
            "confidence_score": self.confidence_score,
            "event_timestamp": self.event_timestamp.isoformat() if self.event_timestamp else None,
            "reconciled_at": self.reconciled_at.isoformat() if self.reconciled_at else None,
            "features": json.loads(self.features_json) if self.features_json else {},
            "version": self.version,
        }


class AuditLog(Base):
    """Immutable audit trail for all reconciliation decisions."""
    __tablename__ = "audit_trail"

    id = Column(Integer, primary_key=True, autoincrement=True)
    property_id = Column(String(64), nullable=False, index=True)
    decision_timestamp = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    source = Column(String(64), nullable=False)
    valuation = Column(Float, nullable=False)
    model_used = Column(String(64), nullable=False)
    confidence_score = Column(Float, nullable=False)
    reason = Column(String(255), nullable=False)
    details_json = Column(Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "property_id": self.property_id,
            "timestamp": self.decision_timestamp.isoformat() if self.decision_timestamp else None,
            "decision_timestamp": self.decision_timestamp.isoformat() if self.decision_timestamp else None,
            "source": self.source,
            "valuation": self.valuation,
            "model_used": self.model_used,
            "confidence_score": self.confidence_score,
            "reason": self.reason,
            "details": json.loads(self.details_json) if self.details_json else {},
        }


class ModelMetadata(Base):
    """Tracks model registry, performance metrics, and calibrated confidence."""
    __tablename__ = "model_metadata"

    model_name = Column(String(64), primary_key=True)
    version = Column(String(32), nullable=False)
    mae = Column(Float, nullable=False)
    rmse = Column(Float, nullable=False)
    r2_score = Column(Float, nullable=False)
    confidence_score = Column(Float, nullable=False)
    features_list = Column(Text, nullable=False)
    trained_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "model_name": self.model_name,
            "version": self.version,
            "mae": self.mae,
            "rmse": self.rmse,
            "r2_score": self.r2_score,
            "confidence_score": self.confidence_score,
            "features": json.loads(self.features_list) if self.features_list else [],
            "trained_at": self.trained_at.isoformat() if self.trained_at else None,
        }
