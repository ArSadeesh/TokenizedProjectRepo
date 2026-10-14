"""Endpoints and paths used everywhere else."""

from __future__ import annotations

import os
from pathlib import Path

KALSHI_API = "https://api.elections.kalshi.com/trade-api/v2"
KALSHI_WS = "wss://api.elections.kalshi.com/trade-api/ws/v2"
KALSHI_WS_PATH = "/trade-api/ws/v2"
KALSHI_SERIES = "KXBTCD"

DERIBIT_API = "https://www.deribit.com/api/v2"
DERIBIT_WS = "wss://www.deribit.com/ws/api/v2"
DERIBIT_INDEX = "btc_usd"

EXPIRY_HOUR_UTC = 8      # Kalshi's 08:00 UTC contract and Deribit's daily expiry
WINDOW_MINUTES = 60      # Kalshi lists the contract one hour before it closes
TWAP_MINUTES = 30        # Deribit settles on a 07:30-08:00 UTC average

DATA_DIR = Path(os.environ.get("GAP_DATA_DIR", "data"))

SETTLES = ("btc", "usdc")   # Deribit's Bitcoin-settled and USDC-settled options
