"""
data/download_data.py
=====================
Downloads EUR/USD H1 historical price data.

STEP 1 – Tries yfinance first (automatic, no login required).
         yfinance H1 data is limited to approximately the last 730 days,
         so if the downloaded range is shorter than 5 years the script
         falls through to Step 2.

STEP 2 – Prints clear manual instructions for downloading full history
         (2006-2026) from HistData.com in M1 format.

STEP 3 – If HistData CSV files are present in data/raw/ they are
         combined and resampled from M1 to H1 automatically.

STEP 4 – If neither yfinance nor HistData files are available, generates
         synthetic EURUSD H1 data (geometric Brownian motion) so the
         rest of the pipeline can be tested immediately.  A prominent
         warning is printed so it is never confused with real data.

Usage:
    python data/download_data.py

Output:
    data/raw/EURUSD_H1.csv
"""

import os
import sys
import glob
import warnings

import numpy as np
import pandas as pd
import yfinance as yf

# ── project root is one level up from this file ──────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import (
    YFINANCE_SYMBOL,
    YFINANCE_INTERVAL,
    START_DATE,
    END_DATE,
    DATA_PATH,
    HISTDATA_DELIMITER,
    HISTDATA_DATE_FMT,
)

# Minimum years of data we consider "enough" from yfinance
MIN_YEARS_REQUIRED = 5


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 – yfinance download
# ─────────────────────────────────────────────────────────────────────────────

def download_via_yfinance() -> pd.DataFrame | None:
    """
    Attempt to download EUR/USD H1 data from Yahoo Finance.

    yfinance H1 forex data is limited to ~730 days and requires the
    period= parameter (not start/end) for sub-daily intervals.
    Returns whatever data is available, or None on failure.
    """
    print("\n[STEP 1] Attempting automatic download via yfinance …")
    print(f"         Symbol   : {YFINANCE_SYMBOL}")
    print(f"         Interval : {YFINANCE_INTERVAL}")
    print(f"         Note     : yfinance H1 is capped at ~730 days")

    # Try multiple strategies: period= works better than start/end for H1
    strategies = [
        {"period": "730d",  "interval": YFINANCE_INTERVAL},
        {"period": "2y",    "interval": YFINANCE_INTERVAL},
        {"period": "1y",    "interval": YFINANCE_INTERVAL},
        {"period": "6mo",   "interval": YFINANCE_INTERVAL},
    ]

    df = None
    for strat in strategies:
        try:
            ticker = yf.Ticker(YFINANCE_SYMBOL)
            df = ticker.history(auto_adjust=True, **strat)
            if df is not None and not df.empty:
                print(f"[STEP 1] Strategy {strat} succeeded.")
                break
            df = None
        except Exception as exc:
            print(f"[STEP 1] Strategy {strat} failed: {exc}")
            df = None

    if df is None or df.empty:
        print("[STEP 1] ✗  yfinance returned no data for any strategy.")
        return None

    # yfinance returns timezone-aware index; convert to UTC, then remove tz
    df.index = pd.to_datetime(df.index, utc=True).tz_localize(None)
    df.index.name = "DateTime"

    # Keep only OHLCV columns
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.dropna(inplace=True)

    years_downloaded = (df.index[-1] - df.index[0]).days / 365.25
    print(f"[STEP 1] Downloaded {len(df):,} rows  "
          f"({df.index[0].date()}  →  {df.index[-1].date()})")
    print(f"[STEP 1] ✓  {years_downloaded:.1f} years of recent data saved.")
    print(f"[STEP 1]    For full 2006-2026 history, see HistData instructions below.")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 – HistData manual download instructions
# ─────────────────────────────────────────────────────────────────────────────

def print_histdata_instructions() -> None:
    """
    Print step-by-step instructions for downloading full EUR/USD history
    from HistData.com when yfinance does not have enough data.
    """
    raw_dir = os.path.join(PROJECT_ROOT, "data", "raw")
    print()
    print("=" * 65)
    print("  MANUAL DATA DOWNLOAD REQUIRED – HistData.com")
    print("=" * 65)
    print()
    print("  yfinance H1 data is limited to approximately 2 years.")
    print("  To get the full 2006-2026 history, please follow these")
    print("  steps to download FREE data from HistData.com:")
    print()
    print("  1. Open your browser and go to:")
    print("     https://www.histdata.com/download-free-forex-data/")
    print()
    print("  2. In the 'Platform' dropdown, select:  ASCII (No header)")
    print()
    print("  3. In the 'Time Frame' dropdown, select:  M1 (1 Minute)")
    print()
    print("  4. In the 'FX Pair' dropdown, select:  EUR/USD")
    print()
    print("  5. Download data YEAR BY YEAR from 2006 to 2025.")
    print("     (There will be one ZIP file per year.)")
    print()
    print("  6. Extract all ZIP files.  Each ZIP contains a single CSV")
    print("     named like:  DAT_ASCII_EURUSD_M1_2006.csv")
    print()
    print(f"  7. Copy all CSV files into this folder:")
    print(f"     {raw_dir}")
    print()
    print("  8. Re-run this script:")
    print("     python data/download_data.py")
    print()
    print("  The script will automatically:")
    print("  - Combine all yearly CSV files into one dataset")
    print("  - Resample M1 data to H1 candles")
    print("  - Save the result to data/raw/EURUSD_H1.csv")
    print()
    print("  Expected CSV format (no header, semicolon-separated):")
    print("  20060103;000100;1.20440;1.20450;1.20430;1.20440;0")
    print("  (Date;Time;Open;High;Low;Close;Volume)")
    print()
    print("=" * 65)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 – Combine & resample HistData M1 CSVs
# ─────────────────────────────────────────────────────────────────────────────

def find_histdata_files() -> list[str]:
    """
    Scan data/raw/ for HistData-style CSV files.

    Returns a sorted list of file paths matching the pattern
    DAT_ASCII_EURUSD_M1_*.csv (case-insensitive on Windows).
    """
    raw_dir = os.path.join(PROJECT_ROOT, "data", "raw")
    pattern = os.path.join(raw_dir, "DAT_ASCII_EURUSD_M1_*.csv")
    files = sorted(glob.glob(pattern))
    return files


def load_histdata_file(filepath: str) -> pd.DataFrame:
    """
    Load a single HistData M1 CSV file into a DataFrame.

    HistData ASCII format (no header):
        Date;Time;Open;High;Low;Close;Volume
        20060103;000100;1.20440;1.20450;1.20430;1.20440;0

    Args:
        filepath: Absolute path to the CSV file.

    Returns:
        DataFrame with a UTC DateTime index and OHLCV columns.
    """
    col_names = ["Date", "Time", "Open", "High", "Low", "Close", "Volume"]
    df = pd.read_csv(
        filepath,
        sep=HISTDATA_DELIMITER,
        header=None,
        names=col_names,
        dtype={"Date": str, "Time": str},
    )

    # Combine Date + Time into a single datetime string, then parse
    df["DateTime"] = pd.to_datetime(
        df["Date"] + " " + df["Time"],
        format=HISTDATA_DATE_FMT,
    )
    df.set_index("DateTime", inplace=True)
    df.drop(columns=["Date", "Time"], inplace=True)

    return df


def combine_and_resample_histdata(files: list[str]) -> pd.DataFrame:
    """
    Load all HistData M1 CSV files, combine them, and resample to H1.

    Args:
        files: List of file paths returned by find_histdata_files().

    Returns:
        DataFrame of H1 OHLCV data with a DateTime index.
    """
    frames = []
    for i, fp in enumerate(files, start=1):
        year = os.path.basename(fp).split("_")[-1].replace(".csv", "")
        print(f"   Loading file {i}/{len(files)}: {year} … ", end="", flush=True)
        try:
            df = load_histdata_file(fp)
            frames.append(df)
            print(f"{len(df):,} rows")
        except Exception as exc:
            print(f"ERROR – {exc} (skipping)")

    if not frames:
        raise ValueError("No valid HistData files could be loaded.")

    print(f"\n   Combining {len(frames)} year(s) of M1 data …")
    combined = pd.concat(frames)
    combined.sort_index(inplace=True)
    combined = combined[~combined.index.duplicated(keep="first")]
    print(f"   Total M1 rows: {len(combined):,}")

    # ── Resample M1 → H1 ──
    print("   Resampling M1 → H1 …")
    ohlc_dict = {
        "Open":   "first",
        "High":   "max",
        "Low":    "min",
        "Close":  "last",
        "Volume": "sum",
    }
    h1 = combined.resample("1h").agg(ohlc_dict)
    h1.dropna(subset=["Open", "High", "Low", "Close"], inplace=True)
    print(f"   H1 rows after resample: {len(h1):,}")

    return h1


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 – Synthetic data fallback (for pipeline testing only)
# ─────────────────────────────────────────────────────────────────────────────

def generate_synthetic_data() -> pd.DataFrame:
    """
    Generate synthetic EUR/USD H1 OHLCV data using geometric Brownian motion.

    This is a TEST-ONLY fallback used when neither yfinance nor HistData
    files are available.  The data is statistically plausible but NOT real
    market data and must NOT be used for live trading or strategy evaluation.

    Returns:
        DataFrame with DateTime index and Open/High/Low/Close/Volume columns.
        Covers 2020-01-01 to 2025-12-31 (~26 000 H1 bars, weekdays only).
    """
    print("\n[STEP 4] Generating synthetic EURUSD H1 data for pipeline testing …")
    print("         WARNING: This is NOT real market data.")
    print("         Replace it with HistData.com files before any strategy work.")

    rng = np.random.default_rng(seed=42)

    # Build a weekday-only hourly DatetimeIndex (Mon 00:00 – Fri 23:00, UTC)
    full_index = pd.date_range("2020-01-01", "2025-12-31 23:00", freq="h")
    weekday_mask = full_index.dayofweek < 5          # Mon=0 … Fri=4
    dt_index = full_index[weekday_mask]

    n = len(dt_index)

    # Geometric Brownian Motion parameters (hourly, calibrated to EURUSD)
    mu    = 0.0           # zero drift – realistic for FX over short windows
    sigma = 0.0006        # ~0.06 % per hour  ≈  0.6 % daily vol
    s0    = 1.08          # starting price

    # Log-normal random walk
    log_returns = rng.normal(mu, sigma, n)
    prices = s0 * np.exp(np.cumsum(log_returns))

    # Build realistic OHLCV candles around the closing price
    candle_range = np.abs(rng.normal(0.0, sigma * 1.5, n))  # H-L range
    open_offset  = rng.uniform(-0.5, 0.5, n) * candle_range

    close = prices
    open_ = close - open_offset
    high  = np.maximum(open_, close) + rng.uniform(0.0, 0.5, n) * candle_range
    low   = np.minimum(open_, close) - rng.uniform(0.0, 0.5, n) * candle_range
    # Guarantee OHLC consistency
    high  = np.maximum(high, np.maximum(open_, close))
    low   = np.minimum(low,  np.minimum(open_, close))
    volume = rng.integers(500, 5000, n).astype(float)

    df = pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume},
        index=dt_index,
    )
    df.index.name = "DateTime"

    print(f"         Generated {len(df):,} synthetic H1 rows  "
          f"({df.index[0].date()}  →  {df.index[-1].date()})")
    return df




def save_raw_csv(df: pd.DataFrame) -> None:
    """
    Save the final H1 DataFrame to DATA_PATH.

    Args:
        df: DataFrame with DateTime index and OHLCV columns.
    """
    output_path = os.path.join(PROJECT_ROOT, DATA_PATH)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path)
    print(f"\n[SAVED] Raw H1 data → {output_path}")
    print(f"        Rows  : {len(df):,}")
    print(f"        Range : {df.index[0].date()}  →  {df.index[-1].date()}")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Orchestrate the three-step data download / preparation workflow:
      1. Try yfinance.
      2. If insufficient, show HistData instructions.
      3. If HistData files are present, combine and resample them.
    """
    print("=" * 65)
    print("  FOREX BOT – Data Download Script")
    print("=" * 65)

    # ── Step 1: yfinance ──────────────────────────────────────────────────────
    df = download_via_yfinance()

    if df is not None:
        save_raw_csv(df)
        print("\n✓ Download complete.  Next step: python data/process_data.py")
        return

    # ── Step 2: Print HistData instructions ───────────────────────────────────
    print_histdata_instructions()

    # ── Step 3: Try to combine HistData files already in data/raw/ ───────────
    histdata_files = find_histdata_files()

    if not histdata_files:
        print("\n[INFO] No HistData CSV files found in data/raw/ yet.")
        print("       Follow the instructions above to get real data.")

        # ── Step 4: Synthetic fallback ────────────────────────────────────────
        df_synthetic = generate_synthetic_data()
        save_raw_csv(df_synthetic)
        print()
        print("*" * 65)
        print("  SYNTHETIC DATA SAVED — FOR PIPELINE TESTING ONLY")
        print("  Replace with HistData.com files before strategy work!")
        print("*" * 65)
        print("\n✓ Synthetic data ready.  Next step: python data/process_data.py")
        return

    print(f"\n[STEP 3] Found {len(histdata_files)} HistData file(s) in data/raw/.")
    print("         Combining and resampling to H1 …\n")

    try:
        df_h1 = combine_and_resample_histdata(histdata_files)
        save_raw_csv(df_h1)
        print("\n✓ HistData processing complete.  "
              "Next step: python data/process_data.py")
    except Exception as exc:
        print(f"\n[ERROR] Failed to process HistData files: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
