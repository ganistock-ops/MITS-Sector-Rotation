"""
MITS 360° - Sector Mapping Engine
Official NSE Sectoral Index constituent ingestion and stock-to-sector taxonomy mapping.
Strictly flags unmapped/ambiguous stocks for verification rather than guessing.
"""

import os
import csv
import json
import logging
import requests
import io
import pandas as pd
from typing import Dict, List, Tuple, Any, Optional
from datetime import datetime

from engine.config import (
    SECTORAL_INDEX_URLS,
    DEFAULT_HEADERS,
    REQUEST_TIMEOUT,
    SECTOR_MAP_DIR
)
from engine.db import get_connection

logger = logging.getLogger(__name__)

# Sector Master Catalog (The 16 MITS 360° Benchmark Sectors)
SECTOR_DEFINITIONS = [
    {
        "sector_id": "AUTO",
        "sector_name": "Nifty Auto",
        "index_symbol": "NIFTY AUTO",
        "category": "Consumer Discretionary / Cyclical",
        "description": "Automobiles, Commercial Vehicles, 2-Wheelers & Auto Ancillaries"
    },
    {
        "sector_id": "BANK",
        "sector_name": "Nifty Bank",
        "index_symbol": "NIFTY BANK",
        "category": "Financials",
        "description": "Major Commercial Banking Institutions"
    },
    {
        "sector_id": "PSU_BANK",
        "sector_name": "Nifty PSU Bank",
        "index_symbol": "NIFTY PSU BANK",
        "category": "Financials / Sovereign",
        "description": "Public Sector / State-Owned Commercial Banks"
    },
    {
        "sector_id": "PVT_BANK",
        "sector_name": "Nifty Private Bank",
        "index_symbol": "NIFTY PVT BANK",
        "category": "Financials / Private",
        "description": "Private Sector Commercial Banking Institutions"
    },
    {
        "sector_id": "FIN_SERVICE",
        "sector_name": "Nifty Financial Services",
        "index_symbol": "NIFTY FIN SERVICE",
        "category": "Financials",
        "description": "Non-Banking Financial Companies (NBFCs), Insurance, Asset Management & Broking"
    },
    {
        "sector_id": "IT",
        "sector_name": "Nifty IT",
        "index_symbol": "NIFTY IT",
        "category": "Technology / Exporters",
        "description": "Information Technology, Software Services, System Integration & Consulting"
    },
    {
        "sector_id": "PHARMA",
        "sector_name": "Nifty Pharma",
        "index_symbol": "NIFTY PHARMA",
        "category": "Healthcare / Defensive",
        "description": "Pharmaceutical Formulations, Active Pharma Ingredients (API) & Generics"
    },
    {
        "sector_id": "HEALTHCARE",
        "sector_name": "Nifty Healthcare",
        "index_symbol": "NIFTY HEALTHCARE",
        "category": "Healthcare / Defensive",
        "description": "Hospitals, Diagnostic Chains, Medical Devices & Healthcare Providers"
    },
    {
        "sector_id": "FMCG",
        "sector_name": "Nifty FMCG",
        "index_symbol": "NIFTY FMCG",
        "category": "Consumer Staples / Defensive",
        "description": "Packaged Foods, Beverages, Personal Care, Tobacco & Household Products"
    },
    {
        "sector_id": "METAL",
        "sector_name": "Nifty Metal",
        "index_symbol": "NIFTY METAL",
        "category": "Commodities / Cyclical",
        "description": "Ferrous & Non-Ferrous Metals, Steel Producers, Aluminum & Mining"
    },
    {
        "sector_id": "REALTY",
        "sector_name": "Nifty Realty",
        "index_symbol": "NIFTY REALTY",
        "category": "Real Estate / High Beta",
        "description": "Residential, Commercial Developers & Real Estate Operations"
    },
    {
        "sector_id": "ENERGY",
        "sector_name": "Nifty Energy",
        "index_symbol": "NIFTY ENERGY",
        "category": "Energy / Utilities",
        "description": "Oil Refining, Marketing, Gas Transmission, Power Generation & Renewables"
    },
    {
        "sector_id": "INFRA",
        "sector_name": "Nifty Infrastructure",
        "index_symbol": "NIFTY INFRA",
        "category": "Capital Goods & Construction",
        "description": "Industrial Infrastructure, Capital Goods, Engineering, Cement, Ports & Utilities"
    },
    {
        "sector_id": "COMMODITIES",
        "sector_name": "Nifty Commodities",
        "index_symbol": "NIFTY COMMODITIES",
        "category": "Commodities / Basic Materials",
        "description": "Specialty Chemicals, Agrochemicals, Fertilizers, Paper & Industrial Materials"
    },
    {
        "sector_id": "CONSUMER_DURABLES",
        "sector_name": "Nifty Consumer Durables",
        "index_symbol": "NIFTY CONSUMER DURABLES",
        "category": "Consumer Discretionary",
        "description": "Consumer Electronics, White Goods, Jewelry, Footwear & Apparel Retail"
    },
    {
        "sector_id": "MEDIA",
        "sector_name": "Nifty Media",
        "index_symbol": "NIFTY MEDIA",
        "category": "Media & Entertainment",
        "description": "Broadcasting, Multiplexes, Entertainment Studios, Publishing & Digital Media"
    }
]

# Official NSE Industry to Sector Taxonomy Mapping
# Applied ONLY to stocks that are not explicitly present in official sectoral index lists
INDUSTRY_TO_SECTOR_TAXONOMY = {
    # Automobile
    "Automobile and Auto Components": ("AUTO", "Nifty Auto"),
    
    # Information Technology
    "Information Technology": ("IT", "Nifty IT"),
    
    # Metals & Mining
    "Metals & Mining": ("METAL", "Nifty Metal"),
    
    # Real Estate
    "Realty": ("REALTY", "Nifty Realty"),
    
    # FMCG & Staples
    "Fast Moving Consumer Goods": ("FMCG", "Nifty FMCG"),
    
    # Energy & Utilities
    "Oil Gas & Consumable Fuels": ("ENERGY", "Nifty Energy"),
    "Power": ("ENERGY", "Nifty Energy"),
    
    # Infrastructure, Capital Goods & Materials
    "Capital Goods": ("INFRA", "Nifty Infrastructure"),
    "Construction": ("INFRA", "Nifty Infrastructure"),
    "Construction Materials": ("INFRA", "Nifty Infrastructure"),
    "Telecommunication": ("INFRA", "Nifty Infrastructure"),
    "Services": ("INFRA", "Nifty Infrastructure"),
    
    # Consumer Discretionary & Durables
    "Consumer Durables": ("CONSUMER_DURABLES", "Nifty Consumer Durables"),
    "Consumer Services": ("CONSUMER_DURABLES", "Nifty Consumer Durables"),
    
    # Commodities & Chemicals
    "Chemicals": ("COMMODITIES", "Nifty Commodities"),
    "Forest Materials": ("COMMODITIES", "Nifty Commodities"),
    
    # Healthcare
    "Healthcare": ("PHARMA", "Nifty Pharma"),
    
    # Media
    "Media, Entertainment & Publication": ("MEDIA", "Nifty Media"),
    
    # Financial Services defaults (refined by bank constituent checks)
    "Financial Services": ("FIN_SERVICE", "Nifty Financial Services")
}


class SectorMapper:
    """Manages stock-to-sector classification using official NSE data sources."""

    def __init__(self):
        self.sector_definitions = {s["sector_id"]: s for s in SECTOR_DEFINITIONS}
        self.official_index_memberships: Dict[str, List[str]] = {}  # symbol -> list of sector_ids

    def fetch_official_sectoral_index_constituents(self) -> Dict[str, List[str]]:
        """
        Downloads official CSV constituent lists for all Sectoral Indices from NSE/NIFTY Indices.
        Returns a dictionary mapping: stock_symbol -> list of sector_ids
        """
        logger.info("Fetching official sectoral index constituents from NSE...")
        memberships: Dict[str, List[str]] = {}

        for sector_id, url in SECTORAL_INDEX_URLS.items():
            try:
                resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 200:
                    df = pd.read_csv(io.StringIO(resp.text))
                    sym_col = None
                    for c in df.columns:
                        if "symbol" in c.lower():
                            sym_col = c
                            break
                    if sym_col:
                        symbols = df[sym_col].dropna().astype(str).str.strip().tolist()
                        logger.info(f"Loaded {len(symbols)} constituents for {sector_id} from {url}")
                        for s in symbols:
                            memberships.setdefault(s.upper(), []).append(sector_id)
                else:
                    logger.warning(f"Failed to fetch {sector_id} index constituents (HTTP {resp.status_code})")
            except Exception as e:
                logger.warning(f"Network error downloading {sector_id} index list: {e}")

        self.official_index_memberships = memberships
        return memberships

    def map_stock(self, symbol: str, company_name: str, industry: str) -> Tuple[str, str, str, bool]:
        """
        Maps an individual stock to its primary benchmark sector.
        Returns: (sector_id, sector_name, mapping_source, is_verified)
        """
        sym = symbol.strip().upper()
        ind = industry.strip() if industry else ""

        # Step 1: Direct official sectoral index constituent matching
        if sym in self.official_index_memberships:
            matched_sectors = self.official_index_memberships[sym]

            # Priority resolution for specific sub-sectors:
            # If stock is in PSU Bank or Private Bank, assign that specifically over generic Bank or Fin Services
            if "PSU_BANK" in matched_sectors:
                return "PSU_BANK", "Nifty PSU Bank", "NSE_INDEX_CONSTITUENT", True
            if "PVT_BANK" in matched_sectors:
                return "PVT_BANK", "Nifty Private Bank", "NSE_INDEX_CONSTITUENT", True
            if "BANK" in matched_sectors:
                return "BANK", "Nifty Bank", "NSE_INDEX_CONSTITUENT", True
            if "IT" in matched_sectors:
                return "IT", "Nifty IT", "NSE_INDEX_CONSTITUENT", True
            if "AUTO" in matched_sectors:
                return "AUTO", "Nifty Auto", "NSE_INDEX_CONSTITUENT", True
            if "METAL" in matched_sectors:
                return "METAL", "Nifty Metal", "NSE_INDEX_CONSTITUENT", True
            if "PHARMA" in matched_sectors:
                return "PHARMA", "Nifty Pharma", "NSE_INDEX_CONSTITUENT", True
            if "HEALTHCARE" in matched_sectors:
                return "HEALTHCARE", "Nifty Healthcare", "NSE_INDEX_CONSTITUENT", True
            if "REALTY" in matched_sectors:
                return "REALTY", "Nifty Realty", "NSE_INDEX_CONSTITUENT", True
            if "FMCG" in matched_sectors:
                return "FMCG", "Nifty FMCG", "NSE_INDEX_CONSTITUENT", True
            if "ENERGY" in matched_sectors or "OIL_GAS" in matched_sectors:
                return "ENERGY", "Nifty Energy", "NSE_INDEX_CONSTITUENT", True
            if "INFRA" in matched_sectors:
                return "INFRA", "Nifty Infrastructure", "NSE_INDEX_CONSTITUENT", True
            if "CONSUMER_DURABLES" in matched_sectors:
                return "CONSUMER_DURABLES", "Nifty Consumer Durables", "NSE_INDEX_CONSTITUENT", True
            if "MEDIA" in matched_sectors:
                return "MEDIA", "Nifty Media", "NSE_INDEX_CONSTITUENT", True
            if "COMMODITIES" in matched_sectors:
                return "COMMODITIES", "Nifty Commodities", "NSE_INDEX_CONSTITUENT", True
            if "FIN_SERVICE" in matched_sectors:
                return "FIN_SERVICE", "Nifty Financial Services", "NSE_INDEX_CONSTITUENT", True

            # If other match, pick the first
            first_sec = matched_sectors[0]
            sec_name = self.sector_definitions.get(first_sec, {}).get("sector_name", first_sec)
            return first_sec, sec_name, "NSE_INDEX_CONSTITUENT", True

        # Step 2: Official NSE Industry taxonomy mapping
        if ind in INDUSTRY_TO_SECTOR_TAXONOMY:
            sec_id, sec_name = INDUSTRY_TO_SECTOR_TAXONOMY[ind]
            return sec_id, sec_name, "NSE_INDUSTRY_TAXONOMY", True

        # Step 3: Stock cannot be classified with certainty from official data
        # Flag for manual verification rather than guessing (as required by prompt)
        logger.warning(f"Unclassified sector for stock {sym} ('{company_name}'), Industry: '{ind}'")
        return "UNCLASSIFIED", "Pending Verification", "UNVERIFIED_FLAG", False

    def build_and_save_mappings(self, universe_records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Maps all universe records, establishes true multi-index memberships without
        forcing overlapping constituents into artificial exclusive silos, saves mapping
        files (JSON and CSV), and updates the SQLite database.
        """
        # Ensure official sectoral index lists are downloaded
        if not self.official_index_memberships:
            self.fetch_official_sectoral_index_constituents()

        mapped_records = []
        unmapped_records = []
        sector_constituents_map: Dict[str, List[str]] = {s["sector_id"]: [] for s in SECTOR_DEFINITIONS}
        sector_constituents_map["UNCLASSIFIED"] = []

        now_str = datetime.utcnow().isoformat()

        # Step 1: Map all stocks with Primary Classification and All Official Index Memberships
        for stock in universe_records:
            sym = stock["symbol"].strip().upper()
            c_name = stock.get("company_name", "")
            ind = stock.get("industry", "")

            # Get all official sector memberships for this stock
            official_memberships = self.official_index_memberships.get(sym, [])

            # Determine primary sector
            sec_id, sec_name, source, is_verified = self.map_stock(sym, c_name, ind)
            stock["sector_id"] = sec_id
            stock["sector_name"] = sec_name
            stock["is_verified"] = 1 if is_verified else 0

            # Combined sector list (all official memberships + primary sector if verified)
            all_assigned_sectors = set(official_memberships)
            if is_verified and sec_id != "UNCLASSIFIED":
                all_assigned_sectors.add(sec_id)

            if not all_assigned_sectors:
                all_assigned_sectors.add("UNCLASSIFIED")

            for s_id in all_assigned_sectors:
                if s_id in sector_constituents_map:
                    sector_constituents_map[s_id].append(sym)

            rec = {
                "symbol": sym,
                "company_name": c_name,
                "industry": ind,
                "primary_sector_id": sec_id,
                "primary_sector_name": sec_name,
                "official_sector_indices": sorted(list(official_memberships)),
                "all_assigned_sectors": sorted(list(all_assigned_sectors)),
                "mapping_source": source,
                "is_verified": is_verified
            }
            mapped_records.append(rec)

            if not is_verified:
                unmapped_records.append(rec)

        # Step 2: Write stocks to stocks_universe
        from engine.db import upsert_stocks
        upsert_stocks(universe_records)

        # Step 3: Populate sector_definitions and stock_sector_map (multi-membership supported)
        conn = get_connection()
        cursor = conn.cursor()

        # Update sector_definitions in database with true constituent counts
        for s in SECTOR_DEFINITIONS:
            s_id = s["sector_id"]
            constituents = sector_constituents_map.get(s_id, [])
            cursor.execute("""
                INSERT INTO sector_definitions (sector_id, sector_name, index_symbol, category, description, total_constituents, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(sector_id) DO UPDATE SET
                    sector_name = excluded.sector_name,
                    index_symbol = excluded.index_symbol,
                    category = excluded.category,
                    description = excluded.description,
                    total_constituents = excluded.total_constituents,
                    last_updated = excluded.last_updated;
            """, (s["sector_id"], s["sector_name"], s["index_symbol"], s["category"], s["description"], len(constituents), now_str))

        # Clear existing stock_sector_map to ensure clean multi-index mappings
        cursor.execute("DELETE FROM stock_sector_map;")

        # Insert ALL official and taxonomy sector memberships for each stock
        for rec in mapped_records:
            sym = rec["symbol"]

            # 1. Insert all official sectoral index memberships
            for off_sec in rec["official_sector_indices"]:
                if off_sec in self.sector_definitions:
                    cursor.execute("""
                        INSERT OR REPLACE INTO stock_sector_map (symbol, sector_id, mapping_source, is_verified, notes, last_updated)
                        VALUES (?, ?, 'NSE_INDEX_CONSTITUENT', 1, 'Official NSE Index Constituent', ?);
                    """, (sym, off_sec, now_str))

            # 2. Insert primary taxonomy sector if not already inserted
            prim_sec = rec["primary_sector_id"]
            if prim_sec and prim_sec not in rec["official_sector_indices"] and prim_sec in self.sector_definitions:
                cursor.execute("""
                    INSERT OR REPLACE INTO stock_sector_map (symbol, sector_id, mapping_source, is_verified, notes, last_updated)
                    VALUES (?, ?, ?, ?, 'NSE Industry Taxonomy', ?);
                """, (sym, prim_sec, rec["mapping_source"], 1 if rec["is_verified"] else 0, now_str))

        conn.commit()
        conn.close()

        # Save Mapping Files
        # 1. CSV Mapping File
        csv_path = SECTOR_MAP_DIR / "stock_sector_mapping.csv"
        df_map = pd.DataFrame(mapped_records)
        df_map.to_csv(csv_path, index=False)

        # 2. JSON Mapping File
        final_counts = {s_id: len(constituents) for s_id, constituents in sector_constituents_map.items()}
        json_path = SECTOR_MAP_DIR / "stock_sector_mapping.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump({
                "metadata": {
                    "total_stocks_mapped": len(mapped_records),
                    "total_verified": len(mapped_records) - len(unmapped_records),
                    "total_pending_verification": len(unmapped_records),
                    "generated_at": datetime.utcnow().isoformat(),
                    "sector_constituent_counts": final_counts
                },
                "mappings": mapped_records
            }, f, indent=2)

        # 3. Unmapped / Verification Flag File
        unmapped_path = SECTOR_MAP_DIR / "unmapped_stocks.json"
        with open(unmapped_path, "w", encoding="utf-8") as f:
            json.dump({
                "description": "Stocks flagged for manual verification due to missing official sector taxonomy",
                "count": len(unmapped_records),
                "unmapped_stocks": unmapped_records
            }, f, indent=2)

        # 4. Sector Definitions Catalog
        sec_cat_path = SECTOR_MAP_DIR / "sector_definitions.json"
        with open(sec_cat_path, "w", encoding="utf-8") as f:
            json.dump({
                "total_sectors": len(SECTOR_DEFINITIONS),
                "sectors": [
                    {
                        **s,
                        "constituents_count": len(sector_constituents_map.get(s["sector_id"], [])),
                        "constituents": sector_constituents_map.get(s["sector_id"], [])
                    }
                    for s in SECTOR_DEFINITIONS
                ]
            }, f, indent=2)

        logger.info(f"Sector mapping complete: {len(mapped_records)} mapped, {len(unmapped_records)} unmapped/flagged.")
        return {
            "total_mapped": len(mapped_records),
            "verified_count": len(mapped_records) - len(unmapped_records),
            "unmapped_count": len(unmapped_records),
            "sector_counts": final_counts
        }
