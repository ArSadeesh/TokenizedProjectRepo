"""Endpoints, paths and the cost assumptions used everywhere else."""

from __future__ import annotations

import os
from dataclasses import dataclass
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
RESULTS_DIR = Path(os.environ.get("GAP_RESULTS_DIR", "results"))

SETTLES = ("btc", "usdc")   # Deribit's Bitcoin-settled and USDC-settled options


@dataclass(frozen=True)
class CostParams:
    """Everything the trade test charges. Check both fee pages before reuse."""

    kalshi_taker_rate: float = 0.07        # fee = rate x C x P x (1 - P)
    deribit_rate_btc: float = 0.0003       # per option, in BTC per 1 BTC
    deribit_cap: float = 0.125             # fee capped at 12.5% of option price
    deribit_combo_discount: bool = False   # combo orders waive the cheaper leg
    deribit_lot_btc: float = 0.1           # smallest Deribit option size
    annual_rate: float = 0.04              # cost of money tied up until 8am
    buffer_usd: float = 330.0              # settlement buffer (Section 2.1)
    min_moneyness: float = 0.01            # skip strikes within 1% of the index
    stale_seconds: int = 30                # Kalshi quote unchanged this long...
    stale_move: float = 0.001              # ...while Bitcoin moved more than this


DEFAULT_COSTS = CostParams()
