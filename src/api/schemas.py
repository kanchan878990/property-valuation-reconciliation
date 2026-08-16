from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field, field_validator


class EventIngestRequest(BaseModel):
    """Schema for incoming property valuation events."""
    property_id: str = Field(..., min_length=1, description="Unique property identifier, e.g. PROP-101")
    source: str = Field(..., min_length=1, description="Data source name, e.g. MLS, Zillow, Realtor")
    timestamp: str = Field(..., min_length=1, description="ISO 8601 timestamp, e.g. 2026-08-16T10:00:00Z")
    features: Dict[str, Any] = Field(default_factory=dict, description="Property feature dictionary (sqft, bedrooms, etc.)")
    valuation: float = Field(..., gt=0, description="Raw valuation or list price in USD")

    @field_validator("property_id", "source", "timestamp")
    @classmethod
    def check_non_empty(cls, v: str):
        if not v or not v.strip():
            raise ValueError("Field cannot be empty or whitespace.")
        return v.strip()


class EventResponse(BaseModel):
    status: str
    property_id: str
    valuation: float
    model_used: str
    confidence_score: float
    reason: str
    version: int


class AuditEntryResponse(BaseModel):
    id: int
    property_id: str
    timestamp: str
    decision_timestamp: Optional[str] = None
    source: str
    valuation: float
    model_used: str
    confidence_score: float
    reason: str
    details: Optional[Dict[str, Any]] = None


class PropertyStateResponse(BaseModel):
    property_id: str
    valuation: float
    source: str
    model_used: str
    confidence_score: float
    event_timestamp: Optional[str] = None
    reconciled_at: Optional[str] = None
    features: Optional[Dict[str, Any]] = None
    version: int


class ModelInfoResponse(BaseModel):
    model_name: str
    version: str
    mae: float
    rmse: float
    r2_score: float
    confidence_score: float
    features: List[str]
