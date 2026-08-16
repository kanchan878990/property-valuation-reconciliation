import uvicorn
import logging
from src.config import SERVER_HOST, SERVER_PORT
from src.db.connection import init_db
from src.ml.models import ModelRegistry

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("valu_sync_main")

def main():
    logger.info("Initializing ValuSync Property Valuation Reconciliation System...")
    init_db()
    logger.info("Verifying and loading Scikit-Learn Model Registry...")
    ModelRegistry.get_instance()
    
    logger.info(f"Starting API & Dashboard Server at http://{SERVER_HOST}:{SERVER_PORT}")
    uvicorn.run("src.api.main:app", host=SERVER_HOST, port=SERVER_PORT, reload=False)

if __name__ == "__main__":
    main()
