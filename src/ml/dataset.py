import numpy as np
import pandas as pd
from pathlib import Path
from src.config import DATA_DIR

def generate_housing_dataset(n_samples: int = 5000, seed: int = 42) -> pd.DataFrame:
    """
    Generates a realistic synthetic housing dataset for training and evaluating
    regression models with known feature relationships and spatial pricing factors.
    """
    np.random.seed(seed)

    zip_multipliers = {
        "94102": 1.35,  # Downtown / Urban
        "94103": 1.25,  # SOMA
        "94107": 1.45,  # Potrero Hill
        "94110": 1.40,  # Mission
        "94114": 1.60,  # Castro / Noe Valley
        "94122": 1.15,  # Sunset
        "94133": 1.50,  # North Beach
        "94016": 0.95,  # Daly City (Suburban baseline)
    }
    zip_codes = list(zip_multipliers.keys())

    sqft = np.random.normal(loc=1850, scale=650, size=n_samples).clip(600, 6000).round()
    bedrooms = np.random.choice([1, 2, 3, 4, 5, 6], size=n_samples, p=[0.10, 0.25, 0.35, 0.20, 0.08, 0.02])
    bathrooms = (bedrooms * 0.75 + np.random.choice([0, 0.5, 1.0], size=n_samples, p=[0.3, 0.5, 0.2])).clip(1, 6)
    lot_size = (sqft * np.random.uniform(1.2, 3.5, size=n_samples)).clip(1000, 25000).round()
    year_built = np.random.randint(1940, 2024, size=n_samples)
    condition_score = np.random.choice(range(1, 11), size=n_samples, p=[0.02, 0.03, 0.05, 0.10, 0.20, 0.25, 0.20, 0.10, 0.03, 0.02])
    garage_spaces = np.random.choice([0, 1, 2, 3], size=n_samples, p=[0.2, 0.4, 0.3, 0.1])
    has_pool = np.random.choice([0, 1], size=n_samples, p=[0.85, 0.15])
    selected_zips = np.random.choice(zip_codes, size=n_samples)

    # Base price calculation logic with realistic economic elasticity
    base_price_sqft = 380.0  # Base $/sqft
    age = 2024 - year_built

    prices = []
    for i in range(n_samples):
        z = selected_zips[i]
        multiplier = zip_multipliers[z]
        
        # Base valuation
        val = (
            (sqft[i] * base_price_sqft) +
            (bedrooms[i] * 25000) +
            (bathrooms[i] * 35000) +
            (lot_size[i] * 12) +
            (condition_score[i] * 18000) +
            (garage_spaces[i] * 22000) +
            (has_pool[i] * 45000) -
            (age[i] * 800)
        )
        # Apply location multiplier
        val *= multiplier
        
        # Add non-linear interaction and market noise
        if sqft[i] > 3000:
            val += (sqft[i] - 3000) * 120 # Luxury premium
        
        # Random market variation (e.g. +/- 5%)
        noise = np.random.normal(0, 0.04 * val)
        final_price = max(150000, round(val + noise, -2))
        prices.append(final_price)

    df = pd.DataFrame({
        "sqft": sqft,
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "lot_size": lot_size,
        "year_built": year_built,
        "condition_score": condition_score,
        "garage_spaces": garage_spaces,
        "has_pool": has_pool,
        "zip_code": selected_zips,
        "price": prices
    })

    return df

def prepare_and_save_data(train_ratio: float = 0.8):
    """Generates and saves train/test splits to data directory."""
    df = generate_housing_dataset(n_samples=6000, seed=42)
    train_size = int(len(df) * train_ratio)
    
    train_df = df.iloc[:train_size]
    test_df = df.iloc[train_size:]

    train_path = DATA_DIR / "housing_train.csv"
    test_path = DATA_DIR / "housing_test.csv"

    train_df.to_csv(train_path, index=False)
    test_df.to_csv(test_path, index=False)

    print(f"Dataset generated. Train: {len(train_df)} rows ({train_path}), Test: {len(test_df)} rows ({test_path})")
    return train_df, test_df

if __name__ == "__main__":
    prepare_and_save_data()
