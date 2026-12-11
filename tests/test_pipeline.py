"""Raw files on disk -> build_panels.py -> run_analysis.py, as on the real data."""
import json
import subprocess
import sys
from pathlib import Path

from gap.recorders.writer import JsonlWriter, raw_path
from synth import settlement_history

ROOT = Path(__file__).resolve().parents[1]


def _write_raw(m, root):
    for venue, recs in (("kalshi", m["kalshi"]), ("deribit", m["deribit"])):
        with JsonlWriter(raw_path(venue, m["day"], "book", root)) as w:
            for r in recs:
                w.write(r["msg"], r["recv_ms"])
    (root / "kalshi" / m["day"].isoformat() / "markets.json").write_text(json.dumps(m["markets"]))


def _run(script, *args):
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args],
                         capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_scripts_end_to_end(tmp_path, mornings):
    raw, panels, history, results = (tmp_path / x for x in ("raw", "panel", "history", "results"))
    for m in mornings[:2]:
        _write_raw(m, raw)
    empty = raw / "kalshi" / "2026-10-22"          # a Thursday with nothing listed
    empty.mkdir(parents=True)
    (empty / "markets.json").write_text("[]")
    history.mkdir()
    for name, df in zip(("kalshi_settlements", "deribit_delivery", "btc_moves"), settlement_history()):
        df.to_csv(history / f"{name}.csv", index=False)

    log = _run("build_panels.py", "--raw", str(raw), "--out", str(panels))
    assert "2026-10-22: skipped" in log
    assert len(list((panels / "btc").glob("*.parquet"))) == 2
    assert len(list((panels / "usdc").glob("*.parquet"))) == 2

    _run("run_analysis.py", "--panels", str(panels), "--history", str(history),
         "--out", str(results), "--mornings", "3")
    summary = json.loads((results / "summary.json").read_text())
    assert summary["btc"]["mornings"] == 3
    assert summary["btc"]["mornings_with_trade"] == 1
    assert summary["settlement"]["days"] == 213
    for f in ("table2_outside_share.csv", "figure2_waterfall.csv", "figure3_longshot.csv",
              "table3_leadlag_by_morning.csv", "table4_usdc_comparison.csv", "settlement_buffer.json",
              "figure2_waterfall.png", "figure3_longshot.png", "trades.csv", "trades_usdc.csv"):
        assert (results / f).exists(), f
