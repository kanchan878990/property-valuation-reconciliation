import os
from pathlib import Path
from dotenv import load_dotenv

# Base paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models_store"
FIXTURES_DIR = BASE_DIR / "fixtures"

DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

# Load environment variables from .env if present
load_dotenv(BASE_DIR / ".env")

# Database configuration (MySQL primary with SQLite fallback for offline local running)
DB_TYPE = os.getenv("DB_TYPE", "sqlite")  # 'mysql' or 'sqlite'
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "password")
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
MYSQL_DB = os.getenv("MYSQL_DB", "property_valuation_db")

if DB_TYPE.lower() == "mysql":
    DATABASE_URL = f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}"
else:
    SQLITE_PATH = DATA_DIR / "property_valuation.db"
    DATABASE_URL = f"sqlite:///{SQLITE_PATH}"

# Source Historical Accuracy Weights (Credibility baseline in tie-breaking)
SOURCE_ACCURACY = {
    "MLS": 0.95,
    "CountyAppraiser": 0.92,
    "Realtor": 0.88,
    "Redfin": 0.85,
    "Zillow": 0.80,
    "ThirdPartyAPI": 0.75,
    "Unknown": 0.50
}

# API Config
SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("SERVER_PORT", "8000"))
