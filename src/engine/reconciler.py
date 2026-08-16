import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple, NamedTuple
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from src.config import SOURCE_ACCURACY
from src.db.models import EventRecord, PropertyReconciledState, AuditLog
from src.ml.models import evaluate_property_features

logger = logging.getLogger(__name__)


class IngestionResult(NamedTuple):
    status_code: int
    message: str
    property_id: str
    valuation: Optional[float] = None
    model_used: Optional[str] = None
    confidence_score: Optional[float] = None
    reason: Optional[str] = None
    audit_id: Optional[int] = None
    version: Optional[int] = None


class ReconciliationEngine:
    """
    Deterministic Stateful Reconciliation Engine for Real-Time Property Valuation.
    Enforces deduplication, bi-temporal timestamp ordering, confidence weighting,
    deterministic tie-breaking, and auditable state tracking.
    """

    @staticmethod
    def compute_event_hash(property_id: str, source: str, timestamp_str: str) -> str:
        """Produces a deterministic SHA-256 fingerprint for deduplication."""
        raw = f"{property_id.strip()}:{source.strip().upper()}:{timestamp_str.strip()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def parse_iso_timestamp(ts_input: Any) -> datetime:
        """Parses ISO 8601 string or datetime object, returning a normalized timezone-naive UTC datetime."""
        if isinstance(ts_input, datetime):
            if ts_input.tzinfo is not None:
                return ts_input.replace(tzinfo=None)
            return ts_input

        if not isinstance(ts_input, str):
            raise ValueError(f"Invalid timestamp type: {type(ts_input)}")

        clean_ts = ts_input.strip()
        # Handle 'Z' suffix
        if clean_ts.endswith("Z") or clean_ts.endswith("z"):
            clean_ts = clean_ts[:-1] + "+00:00"

        try:
            dt = datetime.fromisoformat(clean_ts)
            # Normalize to naive UTC
            if dt.tzinfo is not None:
                dt = dt.replace(tzinfo=None)
            return dt
        except Exception:
            # Fallback for alternative formats
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    return datetime.strptime(ts_input.strip(), fmt)
                except ValueError:
                    pass
            raise ValueError(f"Unable to parse ISO 8601 timestamp: {ts_input}")

    def evaluate_incoming_candidate(
        self,
        features: Dict[str, Any],
        raw_valuation: float,
        source: str
    ) -> Tuple[str, float, float, Dict[str, Any]]:
        """
        Runs multi-model regression evaluation on features and chooses the highest-confidence
        model candidate for the incoming event.
        
        Returns:
            (best_model_name, best_valuation, best_confidence, all_model_evaluations)
        """
        model_evals = evaluate_property_features(features)
        
        # Candidate 1: Highest confidence ML model (e.g. RandomForestRegressor)
        # Sort registered models by calibrated confidence descending
        sorted_models = sorted(
            model_evals.values(),
            key=lambda x: x["confidence_score"],
            reverse=True
        )
        best_ml = sorted_models[0]
        
        # We use the highest-confidence regression model's valuation
        best_model_name = best_ml["model_name"]
        best_valuation = float(best_ml["predicted_valuation"])
        best_confidence = float(best_ml["confidence_score"])
        
        return best_model_name, best_valuation, best_confidence, model_evals

    def process_event(
        self,
        db: Session,
        property_id: str,
        source: str,
        timestamp_str: str,
        features: Dict[str, Any],
        valuation: float
    ) -> IngestionResult:
        """
        Ingests and reconciles an incoming property valuation event.
        Returns IngestionResult with appropriate HTTP status code and details.
        """
        # 1. Validate required fields
        if not property_id or not source or not timestamp_str or valuation is None:
            return IngestionResult(
                status_code=400,
                message="Malformed event: Missing required fields (property_id, source, timestamp, valuation).",
                property_id=property_id or ""
            )

        try:
            event_dt = self.parse_iso_timestamp(timestamp_str)
        except ValueError as e:
            return IngestionResult(
                status_code=400,
                message=f"Malformed event: {str(e)}",
                property_id=property_id
            )

        # 2. Deduplication check
        event_hash = self.compute_event_hash(property_id, source, timestamp_str)
        existing_event = db.query(EventRecord).filter(
            (EventRecord.event_hash == event_hash) |
            ((EventRecord.property_id == property_id) & 
             (EventRecord.source == source) & 
             (EventRecord.timestamp == event_dt))
        ).first()

        if existing_event:
            logger.info(f"Duplicate event detected: property={property_id}, source={source}, ts={timestamp_str}")
            return IngestionResult(
                status_code=409,
                message=f"Conflict: Duplicate event already exists for property_id '{property_id}', source '{source}', and timestamp '{timestamp_str}'.",
                property_id=property_id
            )

        # 3. Store event in immutable event ledger
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        event_record = EventRecord(
            property_id=property_id,
            source=source,
            timestamp=event_dt,
            valuation=float(valuation),
            features_json=json.dumps(features),
            event_hash=event_hash,
            ingested_at=now_utc
        )
        db.add(event_record)
        db.flush()

        # 4. Evaluate ML Models for incoming event
        best_model_name, best_val, best_conf, model_evals = self.evaluate_incoming_candidate(
            features=features,
            raw_valuation=valuation,
            source=source
        )

        # 5. Fetch existing reconciled state for property
        prior_state = db.query(PropertyReconciledState).filter_by(property_id=property_id).first()

        decision_timestamp = datetime.now(timezone.utc).replace(tzinfo=None)
        update_state = False
        reason = ""
        details = {
            "incoming_source": source,
            "incoming_raw_valuation": valuation,
            "incoming_event_timestamp": event_dt.isoformat(),
            "model_evaluations": model_evals,
            "chosen_model": best_model_name,
            "chosen_valuation": best_val,
            "chosen_confidence": best_conf,
        }

        if prior_state is None:
            # Case A: No prior state exists -> initialize with highest-confidence model
            update_state = True
            reason = "new event (initial property valuation state created)"
            final_valuation = best_val
            final_source = source
            final_model = best_model_name
            final_conf = best_conf
            final_event_ts = event_dt
            version = 1
        else:
            details["prior_state"] = prior_state.to_dict()
            
            # Case B: Prior state exists -> Apply deterministic reconciliation rules
            prior_conf = prior_state.confidence_score
            prior_ts = prior_state.event_timestamp
            prior_src = prior_state.source

            # Check if this incoming event has out-of-order timestamp
            is_out_of_order = event_dt < prior_ts
            
            # Tie-breaking evaluation:
            # 1. Higher confidence model wins
            if best_conf > prior_conf + 1e-4:
                update_state = True
                reason = "higher confidence model (out-of-order resolved)" if is_out_of_order else "higher confidence model prediction"
            elif prior_conf > best_conf + 1e-4:
                update_state = False
                reason = "retained prior state (prior state has higher confidence)"
            else:
                # 2. Same confidence -> prefer newer event timestamp
                if event_dt > prior_ts:
                    update_state = True
                    reason = "fresher timestamp (latest event data)"
                elif event_dt < prior_ts:
                    update_state = False
                    reason = "retained prior state (prior state has fresher timestamp)"
                else:
                    # 3. Same timestamp & confidence -> prefer source with higher historical accuracy
                    incoming_src_acc = SOURCE_ACCURACY.get(source, 0.50)
                    prior_src_acc = SOURCE_ACCURACY.get(prior_src, 0.50)
                    
                    if incoming_src_acc > prior_src_acc:
                        update_state = True
                        reason = f"conflict resolution: preferred source with higher historical accuracy ({source}: {incoming_src_acc} vs {prior_src}: {prior_src_acc})"
                    elif prior_src_acc > incoming_src_acc:
                        update_state = False
                        reason = f"conflict resolution: retained prior source with higher historical accuracy ({prior_src}: {prior_src_acc} vs {source}: {incoming_src_acc})"
                    else:
                        # 4. Same source accuracy -> deterministic tie-breaker on hash
                        incoming_sig = f"{property_id}:{source}"
                        prior_sig = f"{property_id}:{prior_src}"
                        if incoming_sig > prior_sig:
                            update_state = True
                            reason = "conflict resolution: deterministic tie-breaker selected incoming source"
                        else:
                            update_state = False
                            reason = "conflict resolution: deterministic tie-breaker retained prior source"

            if update_state:
                final_valuation = best_val
                final_source = source
                final_model = best_model_name
                final_conf = best_conf
                final_event_ts = event_dt
                version = prior_state.version + 1
            else:
                final_valuation = prior_state.valuation
                final_source = prior_state.source
                final_model = prior_state.model_used
                final_conf = prior_state.confidence_score
                final_event_ts = prior_state.event_timestamp
                version = prior_state.version

        # 6. Apply state update if winning
        if update_state:
            if prior_state is None:
                new_state = PropertyReconciledState(
                    property_id=property_id,
                    valuation=final_valuation,
                    source=final_source,
                    model_used=final_model,
                    confidence_score=final_conf,
                    event_timestamp=final_event_ts,
                    reconciled_at=decision_timestamp,
                    features_json=json.dumps(features),
                    version=version
                )
                db.add(new_state)
            else:
                prior_state.valuation = final_valuation
                prior_state.source = final_source
                prior_state.model_used = final_model
                prior_state.confidence_score = final_conf
                prior_state.event_timestamp = final_event_ts
                prior_state.reconciled_at = decision_timestamp
                prior_state.features_json = json.dumps(features)
                prior_state.version = version

        # 7. Immutable Audit Trail Logging
        audit_entry = AuditLog(
            property_id=property_id,
            decision_timestamp=decision_timestamp,
            source=final_source,
            valuation=final_valuation,
            model_used=final_model,
            confidence_score=final_conf,
            reason=reason,
            details_json=json.dumps(details)
        )
        db.add(audit_entry)
        db.commit()

        logger.info(f"Reconciliation completed for {property_id}: state_updated={update_state}, val=${final_valuation:,.2f}, reason='{reason}'")

        return IngestionResult(
            status_code=201,
            message="Event processed and valuation reconciled successfully.",
            property_id=property_id,
            valuation=final_valuation,
            model_used=final_model,
            confidence_score=final_conf,
            reason=reason,
            audit_id=audit_entry.id,
            version=version
        )
