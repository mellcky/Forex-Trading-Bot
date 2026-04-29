"""
data/process_data.py
====================
Loads the raw H1 (or M1) CSV from data/raw/, cleans it, enriches it with
session and time-of-day columns, then saves the result to
data/processed/EURUSD_H1_clean.csv.

The script handles two raw-file formats:
  • H1 CSV saved by yfinance via download_data.py
    (header: DateTime, Open, High, Low, Close, Volume)
  • HistData ASCII M1 CSV (no header, semicolon-separated)
    (columns: Date, Time, Open, High, Low, Close, Volume)

If the loaded data has M1 frequency it is automatically resampled to H1.

Usage:
    python data/process_data.py

Input:
    data/raw/EURUSD_H1.csv

Output:
    data/processed/EURUSD_H1_clean.csv
"""

import os
import sys

import pandas as pd
import numpy as np

# ── project root is one level up from this file ──────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import (
    DATA_PATH,
    PROCESSED_PATH,
    HISTDATA_DELIMITER,
    HISTDATA_DATE_FMT,
    LONDON_SESSION_START,
    LONDON_SESSION_END,
    NY_SESSION_START,
    NY_SESSION_END,
)


# ─────────────────────────────────────────────────────────────────────────────
# LOAD
# ─────────────────────────────────────────────────────────────────────────────

def load_raw_csv(filepath: str) -> pd.DataFrame:
    """
    Load raw price CSV into a DataFrame with a DateTime index.

    Handles both:
      - Standard CSV with a 'DateTime' header column (yfinance output).
      - HistData ASCII format: no header, semicolon-delimited,
        columns in order Date;Time;Open;High;Low;Close;Volume.

    Args:
        filepath: Absolute path to the raw CSV file.

    Returns:
        DataFrame with a datetime index named 'DateTime' and
        columns: Open, High, Low, Close, Volume.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file cannot be parsed.
    """
    if not os.path.isfile(filepath):
        raise FileNotFoundError(
            f"Raw data file not found: {filepath}\n"
            "  Run  python data/download_data.py  first."
        )

    print(f"[LOAD] Reading {filepath} …")

    # ── Detect format by peeking at the first line ───────────────────────────
    with open(filepath, "r") as fh:
        first_line = fh.readline().strip()

    has_header = first_line.lower().startswith("datetime") or \
                 "open" in first_line.lower()

    if has_header:
        # Standard CSV (yfinance / previously processed)
        df = pd.read_csv(filepath, index_col=0, parse_dates=True)
        df.index.name = "DateTime"
    else:
        # HistData ASCII format (no header, semicolon-separated)
        col_names = ["Date", "Time", "Open", "High", "Low", "Close", "Volume"]
        df = pd.read_csv(
            filepath,
            sep=HISTDATA_DELIMITER,
            header=None,
            names=col_names,
            dtype={"Date": str, "Time": str},
        )
        df["DateTime"] = pd.to_datetime(
            df["Date"] + " " + df["Time"],
            format=HISTDATA_DATE_FMT,
        )
        df.set_index("DateTime", inplace=True)
        df.drop(columns=["Date", "Time"], inplace=True)

    print(f"[LOAD] Loaded {len(df):,} rows.")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# RESAMPLE (M1 → H1 if necessary)
# ─────────────────────────────────────────────────────────────────────────────

def resample_to_h1_if_needed(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect whether the data is M1 frequency and resample to H1 if so.

    Detection: if the median gap between consecutive rows is < 10 minutes
    the data is treated as sub-hourly and resampled.

    Args:
        df: DataFrame with a DatetimeIndex.

    Returns:
        DataFrame at H1 frequency.
    """
    if len(df) < 2:
        return df

    median_gap_minutes = pd.Series(df.index).diff().dt.total_seconds().median() / 60

    if median_gap_minutes < 10:
        print(f"[RESAMPLE] Detected M1 data (median gap {median_gap_minutes:.1f} min). "
              "Resampling to H1 …")
        ohlc_dict = {
            "Open":   "first",
            "High":   "max",
            "Low":    "min",
            "Close":  "last",
            "Volume": "sum",
        }
        df = df.resample("1h").agg(ohlc_dict)
        df.dropna(subset=["Open", "High", "Low", "Close"], inplace=True)
        print(f"[RESAMPLE] H1 rows after resample: {len(df):,}")
    else:
        print(f"[RESAMPLE] Data already at H1 (median gap {median_gap_minutes:.1f} min). "
              "No resample needed.")

    return df


# ─────────────────────────────────────────────────────────────────────────────
# CLEAN
# ─────────────────────────────────────────────────────────────────────────────

def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply data quality filters to the OHLCV DataFrame.

    Steps:
      1. Ensure OHLCV columns exist.
      2. Convert columns to float.
      3. Remove duplicate index entries (keep first).
      4. Remove rows where any OHLC value is zero or NaN.
      5. Remove rows where High < Low (data corruption).
      6. Sort by datetime ascending.

    Args:
        df: Raw OHLCV DataFrame.

    Returns:
        Cleaned DataFrame.
    """
    print("[CLEAN] Cleaning data …")
    initial_rows = len(df)

    required_cols = ["Open", "High", "Low", "Close", "Volume"]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Required columns missing from raw data: {missing}")

    # Convert to numeric (coerce bad values to NaN)
    for col in required_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Remove duplicates
    df = df[~df.index.duplicated(keep="first")]
    after_dedup = len(df)
    print(f"         Removed {initial_rows - after_dedup:,} duplicate rows.")

    # Remove rows with NaN in OHLC columns
    df.dropna(subset=["Open", "High", "Low", "Close"], inplace=True)

    # Remove rows where any OHLC price is zero or negative
    ohlc_positive = (df["Open"] > 0) & (df["High"] > 0) & \
                    (df["Low"]  > 0) & (df["Close"] > 0)
    df = df[ohlc_positive]

    # Remove corrupt bars (High < Low)
    df = df[df["High"] >= df["Low"]]

    # Sort chronologically
    df.sort_index(inplace=True)

    after_clean = len(df)
    print(f"         Removed {initial_rows - after_clean:,} bad rows total. "
          f"{after_clean:,} rows remain.")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# ENRICH – add derived columns
# ─────────────────────────────────────────────────────────────────────────────

def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add time-of-day and trading-session columns.

    New columns:
      • day_of_week     – Integer 0 (Monday) to 4 (Friday).
      • hour_of_day     – Integer 0-23 (GMT hour of the candle open).
      • is_london_session – True if the candle falls within 08:00-17:00 GMT.
      • is_ny_session     – True if the candle falls within 13:00-22:00 GMT.

    Args:
        df: Cleaned OHLCV DataFrame with a DatetimeIndex (GMT / UTC).

    Returns:
        DataFrame with the four new columns appended.
    """
    print("[ENRICH] Adding time-of-day and session columns …")

    df["day_of_week"] = df.index.dayofweek          # 0=Monday … 4=Friday
    df["hour_of_day"] = df.index.hour               # 0-23 GMT

    df["is_london_session"] = (
        (df["hour_of_day"] >= LONDON_SESSION_START) &
        (df["hour_of_day"] <  LONDON_SESSION_END)
    )

    df["is_ny_session"] = (
        (df["hour_of_day"] >= NY_SESSION_START) &
        (df["hour_of_day"] <  NY_SESSION_END)
    )

    print(f"         London session rows : "
          f"{df['is_london_session'].sum():,}")
    print(f"         NY session rows     : "
          f"{df['is_ny_session'].sum():,}")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# SAVE
# ─────────────────────────────────────────────────────────────────────────────

def save_processed_csv(df: pd.DataFrame, filepath: str) -> None:
    """
    Save the processed DataFrame to a CSV file.

    Args:
        df:       Processed OHLCV DataFrame.
        filepath: Absolute output path.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    df.to_csv(filepath)
    print(f"\n[SAVED] Processed data → {filepath}")


# ─────────────────────────────────────────────────────────────────────────────
# SUMMARY
# ─────────────────────────────────────────────────────────────────────────────

def print_summary(df: pd.DataFrame) -> None:
    """
    Print a concise summary of the processed dataset.

    Prints:
      • Total number of rows
      • Date range (first → last candle)
      • Count of missing values per column
      • First 5 rows as a preview
    """
    print()
    print("=" * 65)
    print("  PROCESSED DATA SUMMARY")
    print("=" * 65)
    print(f"  Total rows      : {len(df):,}")
    print(f"  Date range      : {df.index[0]}  →  {df.index[-1]}")
    print(f"  Columns         : {list(df.columns)}")
    print()

    missing = df.isnull().sum()
    if missing.sum() == 0:
        print("  Missing values  : none")
    else:
        print("  Missing values per column:")
        for col, count in missing[missing > 0].items():
            print(f"    {col:20s}: {count:,}")
    print()
    print("  First 5 rows:")
    print(df.head().to_string())
    print("=" * 65)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Full data processing pipeline:
      1. Load raw CSV.
      2. Resample to H1 if data is M1.
      3. Clean (remove nulls, zeros, duplicates, bad bars).
      4. Add time-of-day / session columns.
      5. Save to data/processed/.
      6. Print summary.
    """
    print("=" * 65)
    print("  FOREX BOT – Data Processing Script")
    print("=" * 65)

    raw_path       = os.path.join(PROJECT_ROOT, DATA_PATH)
    processed_path = os.path.join(PROJECT_ROOT, PROCESSED_PATH)

    try:
        # 1 – Load
        df = load_raw_csv(raw_path)

        # 2 – Resample if needed
        df = resample_to_h1_if_needed(df)

        # 3 – Clean
        df = clean_data(df)

        # 4 – Enrich
        df = add_time_features(df)

        # 5 – Save
        save_processed_csv(df, processed_path)

        # 6 – Summary
        print_summary(df)

        print("\n✓ Processing complete.  "
              "Next step: python data/visualize_data.py")

    except FileNotFoundError as exc:
        print(f"\n[ERROR] {exc}")
        print("  Run  python data/download_data.py  first.")
        sys.exit(1)

    except Exception as exc:
        print(f"\n[ERROR] Unexpected error: {exc}")
        raise


if __name__ == "__main__":
    main()
