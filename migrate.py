import logging
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.db.connection import engine, init_db, reset_db
from src.db.models import Base
from src.config import DATABASE_URL, DB_TYPE

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migration")


def run_migrations(reset: bool = False):
    """Executes database schema migrations."""
    logger.info(f"Target Database Type: {DB_TYPE}")
    logger.info(f"Target Connection URL: {DATABASE_URL}")

    if reset:
        logger.warning("Resetting database schema (DROP and CREATE all tables)...")
        reset_db()
    else:
        logger.info("Applying migrations (CREATE tables IF NOT EXISTS)...")
        init_db()

    logger.info("Database migration completed successfully!")


if __name__ == "__main__":
    reset_flag = "--reset" in sys.argv or "--clean" in sys.argv
    run_migrations(reset=reset_flag)
