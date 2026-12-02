from datetime import date

import pandas as pd
import pytest

from gap.books import deribit_quotes, kalshi_quotes
from gap.panel import build_panel
from synth import make_morning

DAYS = [date(2026, 10, 16), date(2026, 10, 17), date(2026, 11, 3)]
PLANT = {"second": 1500, "bid_c": 35, "length": 2}


@pytest.fixture(scope="session")
def mornings():
    return [make_morning(d, seed=10 + i, plant=PLANT if i == 0 else None) for i, d in enumerate(DAYS)]


@pytest.fixture(scope="session")
def quotes(mornings):
    out = []
    for m in mornings:
        dq, iq = deribit_quotes(m["deribit"])
        out.append((m, kalshi_quotes(m["kalshi"]), dq, iq))
    return out


@pytest.fixture(scope="session")
def panels(quotes):
    out = {}
    for settle in ("btc", "usdc"):
        out[settle] = pd.concat([build_panel(m["day"], m["markets"], kq, dq, iq, settle)
                                 for m, kq, dq, iq in quotes], ignore_index=True)
    return out


@pytest.fixture(scope="session")
def panel(panels):
    return panels["btc"]
