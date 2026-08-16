import json
import logging
from pathlib import Path
from typing import Dict, Any, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.config import MODELS_DIR

logger = logging.getLogger(__name__)

NUMERIC_FEATURES = [
    "sqft",
    "bedrooms",
    "bathrooms",
    "lot_size",
    "year_built",
    "condition_score",
    "garage_spaces",
    "has_pool",
]
CATEGORICAL_FEATURES = ["zip_code"]
ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


class ModelRegistry:
    """Singleton-style registry to train, load, and run inference with registered regression models."""
    
    _instance = None
    _models: Dict[str, Any] = {}
    _metrics: Dict[str, Dict[str, float]] = {}

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.load_or_train_models()

    def _build_preprocessor(self):
        return ColumnTransformer(
            transformers=[
                ("num", StandardScaler(), NUMERIC_FEATURES),
                ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ]
        )

    def train_models(self, train_df: pd.DataFrame, test_df: pd.DataFrame):
        """Trains Linear (Ridge) and Random Forest regression pipelines, records validation metrics."""
        X_train = train_df[ALL_FEATURES]
        y_train = train_df["price"]
        X_test = test_df[ALL_FEATURES]
        y_test = test_df["price"]

        # 1. Linear Regression Model (Ridge for numerical stability)
        lr_pipeline = Pipeline([
            ("preprocessor", self._build_preprocessor()),
            ("regressor", Ridge(alpha=1.0))
        ])
        lr_pipeline.fit(X_train, y_train)
        lr_preds = lr_pipeline.predict(X_test)
        
        lr_mae = float(mean_absolute_error(y_test, lr_preds))
        lr_rmse = float(np.sqrt(mean_squared_error(y_test, lr_preds)))
        lr_r2 = float(r2_score(y_test, lr_preds))
        # Confidence score derived from test MAPE / normalized accuracy
        lr_mape = float(np.mean(np.abs((y_test - lr_preds) / y_test)))
        lr_confidence = round(float(np.clip(1.0 - lr_mape, 0.50, 0.99)), 4)

        # 2. Random Forest Regressor Model
        rf_pipeline = Pipeline([
            ("preprocessor", self._build_preprocessor()),
            ("regressor", RandomForestRegressor(n_estimators=100, max_depth=14, random_state=42, n_jobs=-1))
        ])
        rf_pipeline.fit(X_train, y_train)
        rf_preds = rf_pipeline.predict(X_test)

        rf_mae = float(mean_absolute_error(y_test, rf_preds))
        rf_rmse = float(np.sqrt(mean_squared_error(y_test, rf_preds)))
        rf_r2 = float(r2_score(y_test, rf_preds))
        rf_mape = float(np.mean(np.abs((y_test - rf_preds) / y_test)))
        rf_confidence = round(float(np.clip(1.0 - rf_mape, 0.50, 0.99)), 4)

        # Save artifacts
        self._models["LinearRegression"] = lr_pipeline
        self._models["RandomForestRegressor"] = rf_pipeline

        self._metrics["LinearRegression"] = {
            "model_name": "LinearRegression",
            "version": "v1.2.0",
            "mae": round(lr_mae, 2),
            "rmse": round(lr_rmse, 2),
            "r2_score": round(lr_r2, 4),
            "confidence_score": lr_confidence,
            "features": ALL_FEATURES
        }
        self._metrics["RandomForestRegressor"] = {
            "model_name": "RandomForestRegressor",
            "version": "v2.0.0",
            "mae": round(rf_mae, 2),
            "rmse": round(rf_rmse, 2),
            "r2_score": round(rf_r2, 4),
            "confidence_score": rf_confidence,
            "features": ALL_FEATURES
        }

        # Persist to disk
        joblib.dump(lr_pipeline, MODELS_DIR / "linear_regression.joblib")
        joblib.dump(rf_pipeline, MODELS_DIR / "random_forest.joblib")
        with open(MODELS_DIR / "metrics.json", "w") as f:
            json.dump(self._metrics, f, indent=2)

        logger.info(f"Models trained. LinearRegression Conf: {lr_confidence} (MAE: ${lr_mae:,.2f}), RandomForest Conf: {rf_confidence} (MAE: ${rf_mae:,.2f})")

    def load_or_train_models(self):
        """Loads serialized models from disk if available, otherwise trains them from generated data."""
        lr_path = MODELS_DIR / "linear_regression.joblib"
        rf_path = MODELS_DIR / "random_forest.joblib"
        metrics_path = MODELS_DIR / "metrics.json"

        if lr_path.exists() and rf_path.exists() and metrics_path.exists():
            try:
                self._models["LinearRegression"] = joblib.load(lr_path)
                self._models["RandomForestRegressor"] = joblib.load(rf_path)
                with open(metrics_path, "r") as f:
                    self._metrics = json.load(f)
                logger.info("Loaded pretrained regression models from disk.")
                return
            except Exception as e:
                logger.warning(f"Failed to load cached models ({e}), retraining fresh models.")

        from src.ml.dataset import prepare_and_save_data
        train_df, test_df = prepare_and_save_data()
        self.train_models(train_df, test_df)

    def get_model_metrics(self) -> Dict[str, Dict[str, Any]]:
        return self._metrics

    def predict_all(self, features: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """
        Runs inference on given property features across all registered models.
        Fills default values for missing feature fields.
        """
        # Default fallback values for standard housing attributes
        default_record = {
            "sqft": 1800.0,
            "bedrooms": 3.0,
            "bathrooms": 2.0,
            "lot_size": 4500.0,
            "year_built": 1985.0,
            "condition_score": 6.0,
            "garage_spaces": 1.0,
            "has_pool": 0,
            "zip_code": "94103"
        }
        clean_features = {k: features.get(k, default_record.get(k)) for k in ALL_FEATURES}
        input_df = pd.DataFrame([clean_features])

        results = {}
        for model_name, model in self._models.items():
            pred = float(model.predict(input_df)[0])
            pred = round(max(50000.0, pred), 2)
            metric = self._metrics.get(model_name, {})
            results[model_name] = {
                "model_name": model_name,
                "version": metric.get("version", "v1.0.0"),
                "predicted_valuation": pred,
                "confidence_score": metric.get("confidence_score", 0.85),
                "mae": metric.get("mae", 0.0),
                "r2_score": metric.get("r2_score", 0.0),
            }
        return results


def evaluate_property_features(features: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Helper function to run multi-model evaluation."""
    registry = ModelRegistry.get_instance()
    return registry.predict_all(features)
