"""Default vehicle settings and fuel rewards configuration."""

DEFAULT_FUEL_TYPE = "regular"
DEFAULT_GALLONS = 12.0
DEFAULT_MPG = 28.0
TOP_N_STATIONS = 5

# Map fuel names to Scrappa / GasBuddy fuel IDs
FUEL_TYPE_IDS = {
    "regular": 1,
    "midgrade": 2,
    "premium": 3,
    "diesel": 4,
}

# Brand-specific rewards:
#   "pct": percentage cashback (e.g., 0.04 = 4% back)
#   "cents_per_gal": flat discount per gallon in dollars (e.g., 0.05 = 5¢/gal)
BRAND_REWARDS = {
    "costco": {"pct": 0.04, "cents_per_gal": 0.0},
    "sam's club": {"pct": 0.05, "cents_per_gal": 0.0},
    "shell": {"pct": 0.0, "cents_per_gal": 0.05},
    "bp": {"pct": 0.0, "cents_per_gal": 0.05},
    "exxon": {"pct": 0.0, "cents_per_gal": 0.03},
    "mobil": {"pct": 0.0, "cents_per_gal": 0.03},
}

# Fallback credit card cashback for any other station (e.g., 2% flat card)
DEFAULT_CARD_CASHBACK_PCT = 0.02

