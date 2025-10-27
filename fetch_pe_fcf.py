import argparse
import time
import sys
from typing import Optional, Dict, Any

import pandas as pd

def safe_import_yf():
    try:
        import yfinance as yf  # type: ignore
        return yf
    except Exception as e:
        print("ERROR: yfinance is required. Install with: pip install yfinance", file=sys.stderr)
        raise

def get_quarterly_fcf_ttm(yf_ticker) -> Optional[float]:
    """
    Compute TTM Free Cash Flow by summing the last 4 quarters of the
    'Free Cash Flow' line from quarterly cashflow. Returns None if unavailable.
    """
    try:
        qcf = yf_ticker.quarterly_cashflow
        if qcf is None or qcf.empty:
            return None
        possible_rows = ["Free Cash Flow", "FreeCashFlow"]
        row = None
        for r in possible_rows:
            if r in qcf.index:
                row = r
                break
        if row is None:
            return None
        values = qcf.loc[row].dropna().astype(float).head(4)
        if values.empty:
            return None
        return float(values.sum())
    except Exception:
        return None

def get_info_number(d: Dict[str, Any], keys):
    for k in keys if isinstance(keys, (list, tuple)) else [keys]:
        v = d.get(k)
        if v is not None:
            try:
                return float(v)
            except Exception:
                pass
    return None

def fetch_metrics_for_symbol(symbol: str) -> Dict[str, Optional[float]]:
    yf = safe_import_yf()
    t = yf.Ticker(symbol)

    info = {}
    try:
        if hasattr(t, "get_info"):
            info = t.get_info() or {}
        elif hasattr(t, "info"):
            info = t.info or {}
    except Exception:
        info = {}

    trailing_pe = get_info_number(info, ["trailingPE", "trailing_pe"])
    forward_pe = get_info_number(info, ["forwardPE", "forward_pe"])
    market_cap = get_info_number(info, ["marketCap", "market_cap"])

    fcf_ttm = get_quarterly_fcf_ttm(t)

    fcf_yield = None
    if fcf_ttm is not None and market_cap and market_cap != 0:
        fcf_yield = fcf_ttm / market_cap

    return {
        "trailing_pe": trailing_pe,
        "forward_pe": forward_pe,
        "fcf_ttm": fcf_ttm,
        "market_cap": market_cap,
        "fcf_yield": fcf_yield,
    }

def main():
    parser = argparse.ArgumentParser(description="Fetch P/E and FCF Yield for a list of tickers.")
    parser.add_argument("--input", "-i", required=True, help="Path to input CSV with columns: symbol,name,weighted_percent")
    parser.add_argument("--output", "-o", default="companies_with_metrics.csv", help="Path to output CSV")
    parser.add_argument("--delay", type=float, default=0.6, help="Delay between API calls (seconds) to be gentle on rate limits")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    expected_cols = ["symbol", "name", "weighted_percent"]
    missing = [c for c in expected_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns in input CSV: {missing}. Found: {list(df.columns)}")

    out_cols = expected_cols + ["trailing_pe", "forward_pe", "fcf_ttm", "market_cap", "fcf_yield"]
    results = []

    for idx, row in df.iterrows():
        sym = str(row["symbol"]).strip()
        nm = row["name"]
        wt = row["weighted_percent"]
        print(f"[{idx+1}/{len(df)}] Fetching {sym} ...", file=sys.stderr)
        try:
            metrics = fetch_metrics_for_symbol(sym)
        except Exception as e:
            print(f"  -> ERROR for {sym}: {e}", file=sys.stderr)
            metrics = {"trailing_pe": None, "forward_pe": None, "fcf_ttm": None, "market_cap": None, "fcf_yield": None}

        rec = {
            "symbol": sym,
            "name": nm,
            "weighted_percent": wt,
            **metrics
        }
        results.append(rec)
        time.sleep(args.delay)

    out_df = pd.DataFrame(results, columns=out_cols)
    out_df.to_csv(args.output, index=False)
    print(f"Done. Wrote {args.output}")

if __name__ == "__main__":
    main()
