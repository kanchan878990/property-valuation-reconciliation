import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any
import requests

# Ensure src is in python path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.db.connection import get_db_context, init_db, reset_db
from src.db.models import PropertyReconciledState, AuditLog
from src.engine.reconciler import ReconciliationEngine
from src.ml.models import ModelRegistry

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("replay_cli")


def replay_via_direct_engine(fixture_file: Path, clean: bool = False):
    """Replays events directly using the core Reconciliation Engine and Database."""
    logger.info(f"=== Starting Event Replay from: {fixture_file} ===")
    
    if clean:
        logger.info("Cleaning and resetting database state for pure deterministic run...")
        reset_db()
    else:
        init_db()

    # Ensure models are preloaded
    ModelRegistry.get_instance()
    reconciler = ReconciliationEngine()

    with open(fixture_file, "r") as f:
        events: List[Dict[str, Any]] = json.load(f)

    logger.info(f"Loaded {len(events)} events to process.\n")
    print("-" * 110)
    print(f"{'#':<3} | {'Property ID':<14} | {'Source':<12} | {'Timestamp':<20} | {'Status':<12} | {'Valuation':<12} | {'Reason'}")
    print("-" * 110)

    success_count = 0
    duplicate_count = 0
    error_count = 0

    with get_db_context() as db:
        for idx, event in enumerate(events, 1):
            prop_id = event.get("property_id")
            source = event.get("source")
            timestamp = event.get("timestamp")
            valuation = event.get("valuation")
            features = event.get("features", {})

            result = reconciler.process_event(
                db=db,
                property_id=prop_id,
                source=source,
                timestamp_str=timestamp,
                features=features,
                valuation=valuation
            )

            status_label = f"[{result.status_code}] OK" if result.status_code == 201 else f"[{result.status_code}] DUP" if result.status_code == 409 else f"[{result.status_code}] ERR"
            val_str = f"${result.valuation:,.2f}" if result.valuation else "N/A"
            reason_str = (result.reason or result.message)[:45]

            print(f"{idx:<3} | {prop_id:<14} | {source:<12} | {timestamp:<20} | {status_label:<12} | {val_str:<12} | {reason_str}")

            if result.status_code == 201:
                success_count += 1
            elif result.status_code == 409:
                duplicate_count += 1
            else:
                error_count += 1

    print("-" * 110)
    print(f"\nReplay Summary: Total: {len(events)} | Processed/Updated: {success_count} | Duplicates Blocked: {duplicate_count} | Errors: {error_count}\n")

    # Display Final Reconciled State
    audit_outputs_dir = Path(__file__).resolve().parent / "audit_outputs"
    audit_outputs_dir.mkdir(parents=True, exist_ok=True)

    with get_db_context() as db:
        states = db.query(PropertyReconciledState).all()
        print("=== FINAL RECONCILED PROPERTY STATE ===")
        print(f"{'Property ID':<16} | {'Reconciled Val':<16} | {'Winning Source':<15} | {'Winning Model':<22} | {'Confidence':<10} | {'Version'}")
        print("-" * 95)
        for s in states:
            print(f"{s.property_id:<16} | ${s.valuation:<15,.2f} | {s.source:<15} | {s.model_used:<22} | {s.confidence_score:<10.4f} | v{s.version}")
        print("-" * 95)

        print("\n=== AUDIT TRAIL LOGS ===")
        audits = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
        for a in audits:
            print(f"[{a.decision_timestamp.strftime('%Y-%m-%d %H:%M:%S')}] {a.property_id} | ${a.valuation:,.2f} via {a.model_used} (Conf: {a.confidence_score:.4f}) | Reason: {a.reason}")

        # Export audit decision trace JSON
        audit_json_path = audit_outputs_dir / "audit_decision_trace.json"
        with open(audit_json_path, "w") as f:
            json.dump([a.to_dict() for a in audits], f, indent=2)
        logger.info(f"Exported audit decision trace to {audit_json_path}")

        # Export human-readable Markdown report
        md_path = audit_outputs_dir / "decision_trace_report.md"
        with open(md_path, "w") as f:
            f.write("# ValuSync: Decision Trace Audit Report\n\n")
            f.write(f"**Generated:** {datetime.now(timezone.utc).isoformat()}\n\n")
            f.write("## 1. Final Reconciled Property States\n\n")
            f.write("| Property ID | Reconciled Valuation | Source | Model Used | Confidence | Version |\n")
            f.write("|---|---|---|---|---|---|\n")
            for s in states:
                f.write(f"| `{s.property_id}` | **${s.valuation:,.2f}** | {s.source} | `{s.model_used}` | {s.confidence_score:.4f} | v{s.version} |\n")
            f.write("\n## 2. Complete Decision Trace Ledger\n\n")
            f.write("| # | Timestamp | Property ID | Valuation | Winning Model | Confidence | Reconciliation Reason |\n")
            f.write("|---|---|---|---|---|---|---|\n")
            for i, a in enumerate(audits, 1):
                f.write(f"| {i} | {a.decision_timestamp.strftime('%Y-%m-%d %H:%M:%S')} | `{a.property_id}` | ${a.valuation:,.2f} | `{a.model_used}` | {a.confidence_score:.4f} | {a.reason} |\n")
        logger.info(f"Exported decision trace markdown report to {md_path}")


def replay_via_api(fixture_file: Path, api_url: str, clean: bool = False):
    """Replays events via HTTP REST API endpoint."""
    logger.info(f"Replaying events via HTTP API at {api_url}/events from {fixture_file}")
    
    if clean:
        try:
            requests.post(f"{api_url}/reset", timeout=5)
            logger.info("Reset remote database state via /reset")
        except Exception as e:
            logger.warning(f"Could not call /reset ({e})")

    with open(fixture_file, "r") as f:
        events = json.load(f)

    for idx, event in enumerate(events, 1):
        try:
            resp = requests.post(f"{api_url}/events", json=event, timeout=5)
            print(f"Event {idx}: {event.get('property_id')} from {event.get('source')} -> HTTP {resp.status_code} ({resp.json()})")
        except Exception as e:
            print(f"Event {idx} Error: {e}")


def main():
    parser = argparse.ArgumentParser(description="CLI Tool to replay property valuation events deterministically.")
    parser.add_argument("file", nargs="?", default="fixtures/sample_events.json", help="Path to JSON fixture file")
    parser.add_argument("--file", dest="file_opt", help="Alternative flag for fixture file")
    parser.add_argument("--clean", "--reset", action="store_true", help="Reset database before replaying")
    parser.add_argument("--mode", choices=["direct", "api"], default="direct", help="Execution mode (direct DB or HTTP API)")
    parser.add_argument("--api-url", default="http://localhost:8000", help="API base URL when mode=api")

    args = parser.parse_args()
    fixture_path = Path(args.file_opt or args.file)

    if not fixture_path.exists():
        logger.error(f"Fixture file not found: {fixture_path}")
        sys.exit(1)

    if args.mode == "direct":
        replay_via_direct_engine(fixture_path, clean=args.clean)
    else:
        replay_via_api(fixture_path, args.api_url, clean=args.clean)


if __name__ == "__main__":
    main()
