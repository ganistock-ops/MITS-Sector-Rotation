"""
MITS 360° - Data Engineering Configuration
Centralized settings, file paths, endpoints, and validation thresholds.
"""

import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

UNIVERSE_DIR = DATA_DIR / "universe"
SECTOR_MAP_DIR = DATA_DIR / "sector_mapping"
RAW_BHAVCOPY_DIR = DATA_DIR / "raw" / "bhavcopy"
PROCESSED_STOCKS_DIR = DATA_DIR / "processed" / "stocks"
PROCESSED_SECTORS_DIR = DATA_DIR / "processed" / "sectors"
LOGS_DIR = DATA_DIR / "logs"
METADATA_DIR = DATA_DIR / "metadata"

DB_PATH = DATA_DIR / "mits_market_data.db"

# Ensure all directories exist
for p in [UNIVERSE_DIR, SECTOR_MAP_DIR, RAW_BHAVCOPY_DIR,
          PROCESSED_STOCKS_DIR, PROCESSED_SECTORS_DIR, LOGS_DIR, METADATA_DIR]:
    p.mkdir(parents=True, exist_ok=True)

# HTTP Request Headers
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive"
}

# Official NSE & NIFTY Indices URLs
URL_NIFTY500_CSV = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
URL_NIFTY500_BACKUP = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"

# Sectoral Index CSV URLs (NSE Official archives)
SECTORAL_INDEX_URLS = {
    "AUTO": "https://archives.nseindia.com/content/indices/ind_niftyautolist.csv",
    "BANK": "https://archives.nseindia.com/content/indices/ind_niftybanklist.csv",
    "PSU_BANK": "https://archives.nseindia.com/content/indices/ind_niftypsubanklist.csv",
    "PVT_BANK": "https://archives.nseindia.com/content/indices/ind_nifty_privatebanklist.csv",
    "FIN_SERVICE": "https://archives.nseindia.com/content/indices/ind_niftyfinancelist.csv",
    "FMCG": "https://archives.nseindia.com/content/indices/ind_niftyfmcglist.csv",
    "IT": "https://archives.nseindia.com/content/indices/ind_niftyitlist.csv",
    "MEDIA": "https://archives.nseindia.com/content/indices/ind_niftymedialist.csv",
    "METAL": "https://archives.nseindia.com/content/indices/ind_niftymetallist.csv",
    "PHARMA": "https://archives.nseindia.com/content/indices/ind_niftypharmalist.csv",
    "HEALTHCARE": "https://archives.nseindia.com/content/indices/ind_niftyhealthcarelist.csv",
    "REALTY": "https://archives.nseindia.com/content/indices/ind_niftyrealtylist.csv",
    "ENERGY": "https://archives.nseindia.com/content/indices/ind_niftyenergylist.csv",
    "OIL_GAS": "https://archives.nseindia.com/content/indices/ind_niftyoilgaslist.csv",
    "INFRA": "https://archives.nseindia.com/content/indices/ind_niftyinfralist.csv",
    "COMMODITIES": "https://archives.nseindia.com/content/indices/ind_niftycommoditieslist.csv",
    "CONSUMER_DURABLES": "https://archives.nseindia.com/content/indices/ind_niftyconsumerdurableslist.csv"
}

# Bhavcopy URL Patterns
# 1. New UDiFF Format (Current official NSE standard since mid-2024)
URL_UDIFF_BHAVCOPY_TEMPLATE = (
    "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
)

# 2. Sec Bhavdata Full (contains security-wise delivery info)
URL_SEC_BHAVDATA_TEMPLATE = (
    "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddMMyyyy}.csv"
)

# 3. Traditional Bhavcopy (historical pre-UDiFF)
URL_TRADITIONAL_BHAVCOPY_TEMPLATE = (
    "https://archives.nseindia.com/content/historical/EQUITIES/{year}/{month_str}/cm{ddMMMyyyy}bhav.csv.zip"
)

# Download Policies
REQUEST_TIMEOUT = 15  # seconds
MAX_RETRIES = 3
RETRY_BACKOFF = 1.5  # seconds multiplier

# Trading Calendar Constants
NSE_TRADING_START_HOUR = 9
NSE_TRADING_END_HOUR = 15
NSE_TRADING_END_MINUTE = 30
BHAVCOPY_EXPECTED_PUBLISH_HOUR = 18  # EOD Bhavcopy typically published by 18:00 IST
