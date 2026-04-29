"""
test_connection.py
==================
Full system health-check script for the Forex Bot.

Runs 6 tests and prints a PASS / FAIL line for each:

  [TEST 1] Data file exists ............. PASS
  [TEST 2] Data loads correctly ......... PASS
  [TEST 3] Data date range .............. 2006 to 2026  PASS
  [TEST 4] MT4 Connection ............... PASS
  [TEST 5] Live price received .......... 1.08432  PASS
  [TEST 6] Account info received ........ Balance: $10,000  PASS

  All tests passed. Ready for backtesting.

Tests 4-6 are skipped (SKIP) gracefully if MT4 / the EA is not running;
the data tests can still pass independently.

Usage:
    python test_connection.py
"""

import os
import sys

import pandas as pd

# ── project root is the folder that contains this script ─────────────────────
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)

from config import (
    PROCESSED_PATH,
    START_DATE,
    END_DATE,
    INITIAL_BALANCE,
)

# ─────────────────────────────────────────────────────────────────────────────
# RESULT TRACKING
# ─────────────────────────────────────────────────────────────────────────────

_results: list[tuple[str, str, str]] = []   # (label, status, detail)


def _record(label: str, passed: bool | None, detail: str = "") -> None:
    """
    Record a test result and print it in the required format.

    Args:
        label:  Short description of the test.
        passed: True = PASS, False = FAIL, None = SKIP.
        detail: Optional value shown between the label and the status tag.
    """
    if passed is True:
        status = "PASS"
        tag    = "\033[92mPASS\033[0m"    # green
    elif passed is False:
        status = "FAIL"
        tag    = "\033[91mFAIL\033[0m"    # red
    else:
        status = "SKIP"
        tag    = "\033[93mSKIP\033[0m"    # yellow

    _results.append((label, status, detail))

    # Format the line: fixed-width label, optional detail, status tag
    line_body = f"  {label}"
    if detail:
        line_body += f"  {detail}"
    dots = "." * max(1, 55 - len(line_body))
    print(f"{line_body}{dots}{tag}")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 1 – Data file exists
# ─────────────────────────────────────────────────────────────────────────────

def test_data_file_exists() -> bool:
    """
    Check that the processed H1 CSV file exists on disk.

    Returns:
        True if the file is found, False otherwise.
    """
    filepath = os.path.join(PROJECT_ROOT, PROCESSED_PATH)
    exists   = os.path.isfile(filepath)

    if not exists:
        _record(
            "[TEST 1] Data file exists",
            False,
            f"NOT FOUND: {PROCESSED_PATH}",
        )
    else:
        size_kb = os.path.getsize(filepath) / 1024
        _record(
            "[TEST 1] Data file exists",
            True,
            f"{PROCESSED_PATH}  ({size_kb:,.0f} KB)",
        )
    return exists


# ─────────────────────────────────────────────────────────────────────────────
# TEST 2 – Data loads correctly
# ─────────────────────────────────────────────────────────────────────────────

def test_data_loads() -> pd.DataFrame | None:
    """
    Attempt to load the processed CSV into a DataFrame.

    Returns:
        The loaded DataFrame on success, or None on failure.
    """
    filepath = os.path.join(PROJECT_ROOT, PROCESSED_PATH)

    try:
        df = pd.read_csv(filepath, index_col=0, parse_dates=True)
        df.index.name = "DateTime"

        if df.empty:
            raise ValueError("DataFrame is empty after loading.")

        required_cols = ["Open", "High", "Low", "Close", "Volume",
                         "day_of_week", "hour_of_day",
                         "is_london_session", "is_ny_session"]
        missing_cols = [c for c in required_cols if c not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing columns: {missing_cols}")

        _record(
            "[TEST 2] Data loads correctly",
            True,
            f"{len(df):,} rows, {len(df.columns)} columns",
        )
        return df

    except FileNotFoundError:
        _record("[TEST 2] Data loads correctly", False, "File not found")
        return None

    except Exception as exc:
        _record("[TEST 2] Data loads correctly", False, str(exc))
        return None


# ─────────────────────────────────────────────────────────────────────────────
# TEST 3 – Data date range
# ─────────────────────────────────────────────────────────────────────────────

def test_date_range(df: pd.DataFrame | None) -> None:
    """
    Verify the data spans a sensible date range.

    The test passes if the dataset starts on or before 2007-01-01 and
    ends on or after 2024-01-01 (generous tolerances to allow for
    partial downloads via yfinance).

    Args:
        df: DataFrame returned by test_data_loads(), or None.
    """
    if df is None:
        _record("[TEST 3] Data date range", None, "Skipped – data not loaded")
        return

    start = df.index[0]
    end   = df.index[-1]

    expected_start = pd.Timestamp("2007-01-01")
    expected_end   = pd.Timestamp("2024-01-01")

    start_ok = start <= expected_start
    end_ok   = end   >= expected_end
    passed   = start_ok and end_ok

    detail = f"{start.year} to {end.year}"
    if not passed:
        detail += (
            "  ← WARN: expected range 2006–2026. "
            "Run download_data.py for full history."
        )

    _record("[TEST 3] Data date range", passed, detail)


# ─────────────────────────────────────────────────────────────────────────────
# TESTS 4-6 – MT4 ZeroMQ connection
# ─────────────────────────────────────────────────────────────────────────────

def test_mt4_connection() -> object | None:
    """
    Try to import the MT4Connection class and open a connection.

    Returns:
        A connected MT4Connection instance, or None if the connection fails.
    """
    try:
        from mt4.mt4_connection import MT4Connection
    except ImportError as exc:
        _record("[TEST 4] MT4 Connection", False, f"Import error: {exc}")
        return None

    try:
        conn = MT4Connection()
        ok   = conn.connect()

        if ok:
            _record("[TEST 4] MT4 Connection", True, "Connected to EA_Bridge")
            return conn
        else:
            _record(
                "[TEST 4] MT4 Connection",
                None,
                "MT4 not running (SKIP – start EA_Bridge to test)",
            )
            return None

    except Exception as exc:
        _record("[TEST 4] MT4 Connection", None,
                f"Could not connect ({exc}) – SKIP")
        return None


def test_live_price(conn) -> None:
    """
    Request the live EUR/USD bid price from MT4.

    Args:
        conn: Connected MT4Connection instance, or None.
    """
    if conn is None:
        _record("[TEST 5] Live price received", None,
                "Skipped – MT4 not connected")
        return

    try:
        price = conn.get_live_price("EURUSD")
        if price and price.get("bid", 0) > 0:
            _record("[TEST 5] Live price received", True,
                    f"Bid: {price['bid']:.5f}  Ask: {price['ask']:.5f}")
        else:
            _record("[TEST 5] Live price received", False,
                    "EA returned zero or empty price")
    except Exception as exc:
        _record("[TEST 5] Live price received", False, str(exc))


def test_account_info(conn) -> None:
    """
    Request account balance information from MT4.

    Args:
        conn: Connected MT4Connection instance, or None.
    """
    if conn is None:
        _record("[TEST 6] Account info received", None,
                "Skipped – MT4 not connected")
        return

    try:
        acc = conn.get_account_info()
        if acc and acc.get("balance", 0) > 0:
            bal = acc["balance"]
            _record("[TEST 6] Account info received", True,
                    f"Balance: ${bal:,.2f}")
        else:
            _record("[TEST 6] Account info received", False,
                    "EA returned zero or empty account info")
    except Exception as exc:
        _record("[TEST 6] Account info received", False, str(exc))


# ─────────────────────────────────────────────────────────────────────────────
# FINAL REPORT
# ─────────────────────────────────────────────────────────────────────────────

def print_final_report() -> int:
    """
    Print a summary line and return an exit code.

    Returns:
        0 if all non-skipped tests passed, 1 if any failed.
    """
    print()
    failures = [r for r in _results if r[1] == "FAIL"]
    skips    = [r for r in _results if r[1] == "SKIP"]
    passes   = [r for r in _results if r[1] == "PASS"]

    if not failures:
        if skips:
            print(f"  {len(passes)} test(s) passed, "
                  f"{len(skips)} skipped (MT4 not running).")
            print("  Data pipeline ready.  Start EA_Bridge to test MT4.")
        else:
            print("  All tests passed.  Ready for backtesting.")
        return 0
    else:
        failed_names = ", ".join(r[0] for r in failures)
        print(f"  {len(failures)} test(s) FAILED: {failed_names}")
        print("  Fix the above issues before proceeding.")
        return 1


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Run all 6 tests in sequence, print results, then exit with code 0/1.
    """
    print("=" * 60)
    print("  FOREX BOT – System Connection Test")
    print("=" * 60)
    print()

    # ── Data tests ──────────────────────────────────────────────────────────
    file_ok = test_data_file_exists()
    df      = test_data_loads() if file_ok else None
    test_date_range(df)

    # ── MT4 tests ────────────────────────────────────────────────────────────
    conn = test_mt4_connection()
    test_live_price(conn)
    test_account_info(conn)

    # ── Clean up MT4 connection ───────────────────────────────────────────────
    if conn is not None:
        try:
            conn.disconnect()
        except Exception:
            pass

    # ── Summary ──────────────────────────────────────────────────────────────
    exit_code = print_final_report()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
