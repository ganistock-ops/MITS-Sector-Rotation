#!/usr/bin/env python3
"""
MITS 360° - Automated Local EOD Data Synchronization Engine
Fetches the latest official EOD JSON feeds from the public MITS-Sector-Rotation-Data
repository, validates data integrity, and atomically updates local files for the
local Sector Rotation dashboard (index.html).

Operates completely independently of Antigravity or any IDE session.
"""

import os
import sys
import json
import time
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import urllib.request
import urllib.error

# Resolve base project directory
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = DATA_DIR / "logs"
METADATA_DIR = DATA_DIR / "metadata"

LOGS_DIR.mkdir(parents=True, exist_ok=True)
METADATA_DIR.mkdir(parents=True, exist_ok=True)

# Configure dedicated file and console logging
log_file = LOGS_DIR / "local_sync.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] MITS-Sync: %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("LocalSync")

# Public Data Repository Endpoints
PUBLIC_RAW_BASE = "https://raw.githubusercontent.com/ganistock-ops/MITS-Sector-Rotation-Data/main/data"
PUBLIC_CDN_BASE = "https://cdn.jsdelivr.net/gh/ganistock-ops/MITS-Sector-Rotation-Data@main/data"

REQUIRED_FEEDS = [
    "sectors.json",
    "stocks.json",
    "insights.json",
    "forward_outlook.json"
]

HTTP_TIMEOUT_SECONDS = 15
DEFAULT_HEADERS = {
    "User-Agent": "MITS-360-LocalSync/2.0 (Windows NT 10.0; Win64; x64)",
    "Accept": "application/json, text/plain, */*",
    "Cache-Control": "no-cache"
}


def download_url_content(url: str) -> Optional[bytes]:
    """Downloads raw binary payload from URL with timeout and custom headers."""
    try:
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as response:
            if response.status == 200:
                return response.read()
    except Exception as e:
        logger.debug(f"Failed fetching from {url}: {e}")
    return None


def fetch_feed_with_fallback(feed_name: str, cache_buster: int) -> Tuple[Optional[bytes], str]:
    """
    Attempts to fetch a feed from the primary GitHub Raw endpoint.
    Falls back to jsDelivr CDN if GitHub Raw is unavailable.
    """
    raw_url = f"{PUBLIC_RAW_BASE}/{feed_name}?v={cache_buster}"
    cdn_url = f"{PUBLIC_CDN_BASE}/{feed_name}?v={cache_buster}"

    # Try Primary (GitHub Raw)
    data = download_url_content(raw_url)
    if data and len(data) > 100:
        return data, "GITHUB_RAW"

    # Try Fallback (jsDelivr CDN)
    logger.info(f"GitHub Raw unavailable or slow for {feed_name}; trying jsDelivr CDN...")
    data = download_url_content(cdn_url)
    if data and len(data) > 100:
        return data, "JSDELIVR_CDN"

    return None, "FAILED"


def validate_feed_payload(feed_name: str, raw_bytes: bytes) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    """
    Validates JSON parseability, schema presence, and extracts the settled trade date.
    Returns: (is_valid, parsed_dict, trade_date_str, error_message)
    """
    try:
        text = raw_bytes.decode("utf-8")
        data = json.loads(text)
    except Exception as e:
        return False, None, None, f"JSON parse error: {e}"

    if not isinstance(data, dict):
        return False, None, None, "Feed root is not a JSON object"

    meta = data.get("metadata", {})
    if not isinstance(meta, dict):
        return False, None, None, "Feed metadata is missing or invalid"

    trade_date = None
    if feed_name == "sectors.json":
        trade_date = meta.get("latest_trade_date")
        if not data.get("sectors") or len(data["sectors"]) < 10:
            return False, None, None, "sectors.json has missing or insufficient sector records"
    elif feed_name == "stocks.json":
        trade_date = meta.get("latest_trade_date")
        if not data.get("stocks") or len(data["stocks"]) < 100:
            return False, None, None, "stocks.json has missing or insufficient stock records"
    elif feed_name == "insights.json":
        ts = meta.get("timestamp", "")
        trade_date = ts.split("T")[0] if "T" in ts else ts
        if not data.get("categories") and not data.get("executive_summary"):
            return False, None, None, "insights.json has missing categories/executive_summary records"
    elif feed_name == "forward_outlook.json":
        trade_date = meta.get("latest_trade_date")
        if not data.get("horizons") or not data.get("consolidated_comparison"):
            return False, None, None, "forward_outlook.json has missing horizons or consolidated_comparison"

    if not trade_date:
        return False, None, None, f"No trade date found in metadata for {feed_name}"

    return True, data, str(trade_date), None


def get_current_local_date() -> Optional[str]:
    """Reads latest settled trade date from existing local sectors.json."""
    local_sectors = DATA_DIR / "sectors.json"
    if local_sectors.exists():
        try:
            with open(local_sectors, "r", encoding="utf-8") as f:
                d = json.load(f)
                return d.get("metadata", {}).get("latest_trade_date")
        except Exception:
            return None
    return None


def generate_eod_data_bundle(parsed_feeds: Dict[str, Any]) -> str:
    """Generates self-contained window.MITS_EOD_DATA JS bundle for offline/file:// index.html usage."""
    bundle_dict = {
        "sectors": parsed_feeds.get("sectors.json", {}),
        "stocks": parsed_feeds.get("stocks.json", {}),
        "insights": parsed_feeds.get("insights.json", {}),
        "forward_outlook": parsed_feeds.get("forward_outlook.json", {})
    }
    json_str = json.dumps(bundle_dict, indent=2, ensure_ascii=False)
    js_code = (
        "// MITS 360° - Official NSE EOD Quantitative Data Bundle\n"
        "// Automatically synchronized by MITS Local Sync Engine\n"
        "// Source: Public MITS-Sector-Rotation-Data Feed\n\n"
        f"window.MITS_EOD_DATA = {json_str};\n\n"
        "// Backwards compatibility alias\n"
        "window.MITS_DEMO_DATA = window.MITS_EOD_DATA;\n"
    )
    return js_code


def record_sync_status(status: str, latest_date: Optional[str], message: str, source: str = "NONE"):
    """Writes sync result to data/metadata/local_sync_status.json."""
    status_file = METADATA_DIR / "local_sync_status.json"
    payload = {
        "last_sync_timestamp": datetime.now().isoformat(),
        "status": status,
        "latest_trade_date": latest_date,
        "source_used": source,
        "message": message
    }
    try:
        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
    except Exception as e:
        logger.warning(f"Could not record sync status: {e}")


def run_synchronization(force: bool = False) -> Dict[str, Any]:
    """
    Main orchestration of atomic local synchronization:
    1. Check remote feeds.
    2. Download to temporary files.
    3. Validate cross-feed date consistency and schemas.
    4. Verify remote is newer or forced.
    5. Atomically replace local JSON files and JS bundle.
    """
    t0 = time.time()
    logger.info("=== Starting MITS 360° Local EOD Data Synchronization ===")

    current_local_date = get_current_local_date()
    logger.info(f"Current local data settled trade date: {current_local_date or 'NONE'}")

    cache_buster = int(time.time())
    raw_payloads = {}
    parsed_feeds = {}
    feed_dates = {}
    sources_used = set()

    # Step 1: Download all 4 feeds into memory / temp
    for feed in REQUIRED_FEEDS:
        data, source = fetch_feed_with_fallback(feed, cache_buster)
        if not data:
            msg = f"Failed to download required feed: {feed} from both primary and CDN sources."
            logger.error(msg)
            record_sync_status("FAILED", current_local_date, msg)
            return {"status": "FAILED", "error": msg}

        is_valid, parsed_dict, trade_date, err_msg = validate_feed_payload(feed, data)
        if not is_valid:
            msg = f"Validation failed for {feed}: {err_msg}"
            logger.error(msg)
            record_sync_status("FAILED", current_local_date, msg)
            return {"status": "FAILED", "error": msg}

        raw_payloads[feed] = data
        parsed_feeds[feed] = parsed_dict
        feed_dates[feed] = trade_date
        sources_used.add(source)
        logger.info(f"  ✓ Validated {feed}: Trade Date = {trade_date} ({len(data)} bytes, source={source})")

    # Step 2: Cross-feed Date Consistency Verification
    distinct_dates = set(feed_dates.values())
    if len(distinct_dates) > 1:
        msg = f"Feed dates are inconsistent across files: {feed_dates}"
        logger.error(msg)
        record_sync_status("FAILED", current_local_date, msg)
        return {"status": "FAILED", "error": msg}

    remote_trade_date = list(distinct_dates)[0]
    logger.info(f"All 4 remote feeds consistently synchronized on settled date: {remote_trade_date}")

    # Step 3: Check whether remote data is newer than local data
    if not force and current_local_date and remote_trade_date <= current_local_date:
        msg = f"Local data is already current ({current_local_date}). No update required."
        logger.info(msg)
        record_sync_status("ALREADY_CURRENT", current_local_date, msg, list(sources_used)[0])
        return {
            "status": "ALREADY_CURRENT",
            "trade_date": current_local_date,
            "duration_seconds": round(time.time() - t0, 2)
        }

    # Step 4: Write to temporary files first
    logger.info(f"Preparing atomic update for {remote_trade_date} (Local: {current_local_date} -> Remote: {remote_trade_date})...")
    temp_files = []
    try:
        for feed, content in raw_payloads.items():
            target_path = DATA_DIR / feed
            temp_path = DATA_DIR / f"{feed}.tmp_{cache_buster}"
            with open(temp_path, "wb") as f:
                f.write(content)
            temp_files.append((temp_path, target_path))

        # Also prepare updated eod-data-bundle.js and demo-data-bundle.js
        bundle_content = generate_eod_data_bundle(parsed_feeds).encode("utf-8")
        for bundle_name in ["eod-data-bundle.js", "demo-data-bundle.js"]:
            target_bundle = DATA_DIR / bundle_name
            temp_bundle = DATA_DIR / f"{bundle_name}.tmp_{cache_buster}"
            with open(temp_bundle, "wb") as f:
                f.write(bundle_content)
            temp_files.append((temp_bundle, target_bundle))

        # Step 5: Atomically swap all files
        for temp_p, target_p in temp_files:
            # os.replace is atomic on both Windows and POSIX
            os.replace(temp_p, target_p)
            logger.info(f"  ✓ Atomically updated: {target_p.name}")

        # Also sync baseline bundle inside wordpress-sector-rotation-embed.html if present
        embed_html_path = BASE_DIR / "wordpress-sector-rotation-embed.html"
        if embed_html_path.exists():
            try:
                with open(embed_html_path, "r", encoding="utf-8") as f:
                    embed_text = f.read()
                p1 = embed_text.find("window.MITS_EOD_DATA =")
                p2 = embed_text.find("// === js/rrg-engine.js ===")
                if p1 != -1 and p2 != -1:
                    new_embed_text = embed_text[:p1] + bundle_content.decode("utf-8") + "\n\n" + embed_text[p2:]
                    temp_embed = embed_html_path.with_suffix(f".tmp_{cache_buster}")
                    with open(temp_embed, "w", encoding="utf-8") as f:
                        f.write(new_embed_text)
                    os.replace(temp_embed, embed_html_path)
                    logger.info("  ✓ Atomically synchronized embedded baseline in wordpress-sector-rotation-embed.html")
            except Exception as e:
                logger.warning(f"Could not synchronize wordpress-sector-rotation-embed.html baseline: {e}")

    except Exception as e:
        # Clean up any remaining temp files on error
        for temp_p, _ in temp_files:
            if temp_p.exists():
                try:
                    temp_p.unlink()
                except Exception:
                    pass
        msg = f"Error during atomic replacement of files: {e}"
        logger.error(msg)
        record_sync_status("FAILED", current_local_date, msg)
        return {"status": "FAILED", "error": msg}

    duration = round(time.time() - t0, 2)
    source_label = "+".join(sources_used)
    success_msg = f"Successfully synchronized all 4 JSON feeds and JS bundles to settled date {remote_trade_date} in {duration}s."
    logger.info(success_msg)
    record_sync_status("SUCCESS", remote_trade_date, success_msg, source_label)

    return {
        "status": "SUCCESS",
        "previous_date": current_local_date,
        "new_trade_date": remote_trade_date,
        "source": source_label,
        "duration_seconds": duration
    }


if __name__ == "__main__":
    force_run = "--force" in sys.argv
    res = run_synchronization(force=force_run)
    sys.exit(0 if res.get("status") in ["SUCCESS", "ALREADY_CURRENT"] else 1)
