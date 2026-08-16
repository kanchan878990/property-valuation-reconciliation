import logging
from src.ml.dataset import prepare_and_save_data
from src.ml.models import ModelRegistry
from src.db.connection import get_db_context, init_db
from src.db.models import ModelMetadata
import json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def run_training():
    logger.info("Initializing database and generating dataset...")
    init_db()
    train_df, test_df = prepare_and_save_data()
    
    registry = ModelRegistry.get_instance()
    registry.train_models(train_df, test_df)

    # Sync metrics to ModelMetadata table in DB
    metrics = registry.get_model_metrics()
    with get_db_context() as db:
        for model_name, data in metrics.items():
            existing = db.query(ModelMetadata).filter_by(model_name=model_name).first()
            if existing:
                existing.version = data["version"]
                existing.mae = data["mae"]
                existing.rmse = data["rmse"]
                existing.r2_score = data["r2_score"]
                existing.confidence_score = data["confidence_score"]
                existing.features_list = json.dumps(data["features"])
            else:
                meta = ModelMetadata(
                    model_name=model_name,
                    version=data["version"],
                    mae=data["mae"],
                    rmse=data["rmse"],
                    r2_score=data["r2_score"],
                    confidence_score=data["confidence_score"],
                    features_list=json.dumps(data["features"])
                )
                db.add(meta)
    logger.info("Model training and metadata persistence complete.")

if __name__ == "__main__":
    run_training()
