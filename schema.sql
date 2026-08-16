-- ====================================================================
-- ValuSync: Property Valuation Reconciliation System
-- MySQL Database DDL & Schema Definition
-- ====================================================================

CREATE DATABASE IF NOT EXISTS property_valuation_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE property_valuation_db;

-- 1. Events Ledger (Immutable log of all ingested raw events)
CREATE TABLE IF NOT EXISTS events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    property_id VARCHAR(64) NOT NULL,
    source VARCHAR(64) NOT NULL,
    timestamp DATETIME NOT NULL,
    valuation DOUBLE NOT NULL,
    features_json TEXT NOT NULL,
    event_hash VARCHAR(64) NOT NULL UNIQUE,
    ingested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_events_property_id (property_id),
    INDEX idx_events_timestamp (timestamp),
    UNIQUE KEY uq_event_prop_src_time (property_id, source, timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Reconciled Property State (Single, consistent, latest valuation state)
CREATE TABLE IF NOT EXISTS reconciled_state (
    property_id VARCHAR(64) PRIMARY KEY,
    valuation DOUBLE NOT NULL,
    source VARCHAR(64) NOT NULL,
    model_used VARCHAR(64) NOT NULL,
    confidence_score DOUBLE NOT NULL,
    event_timestamp DATETIME NOT NULL,
    reconciled_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    features_json TEXT,
    version INT NOT NULL DEFAULT 1,
    INDEX idx_state_reconciled_at (reconciled_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Immutable Audit Trail (Complete underwriting decision history)
CREATE TABLE IF NOT EXISTS audit_trail (
    id INT AUTO_INCREMENT PRIMARY KEY,
    property_id VARCHAR(64) NOT NULL,
    decision_timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    source VARCHAR(64) NOT NULL,
    valuation DOUBLE NOT NULL,
    model_used VARCHAR(64) NOT NULL,
    confidence_score DOUBLE NOT NULL,
    reason VARCHAR(255) NOT NULL,
    details_json TEXT,
    INDEX idx_audit_property_id (property_id),
    INDEX idx_audit_decision_time (decision_timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4. Model Registry & Metadata (Scikit-Learn models and calibrated metrics)
CREATE TABLE IF NOT EXISTS model_metadata (
    model_name VARCHAR(64) PRIMARY KEY,
    version VARCHAR(32) NOT NULL,
    mae DOUBLE NOT NULL,
    rmse DOUBLE NOT NULL,
    r2_score DOUBLE NOT NULL,
    confidence_score DOUBLE NOT NULL,
    features_list TEXT NOT NULL,
    trained_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
