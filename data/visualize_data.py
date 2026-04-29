"""
data/visualize_data.py
======================
Generates a 4-panel overview chart of the processed EUR/USD H1 data
and prints summary statistics to the console.

Charts produced (saved to results/data_overview.png):
  1. Candlestick price chart      – last 500 H1 candles
  2. Volume bar chart             – matching the candle chart
  3. Hour-of-day activity         – which hours have the most candles
  4. Day-of-week activity         – which days have the most candles

Statistics printed:
  • Average daily range in pips
  • Most active trading hour
  • Most active trading day
  • Total years of data

Usage:
    python data/visualize_data.py
"""

import os
import sys

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from matplotlib.dates import DateFormatter, AutoDateLocator

# ── project root is one level up from this file ──────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import PROCESSED_PATH, RESULTS_PATH, SYMBOL

# Number of recent H1 candles shown in the price / volume charts
CANDLES_TO_DISPLAY = 500

# Pip multiplier for EUR/USD (5-digit broker: 1 pip = 0.0001)
PIP_SIZE = 0.0001

# Day-name mapping
DAY_NAMES = {0: "Monday", 1: "Tuesday", 2: "Wednesday",
             3: "Thursday", 4: "Friday", 5: "Saturday", 6: "Sunday"}


# ─────────────────────────────────────────────────────────────────────────────
# LOAD
# ─────────────────────────────────────────────────────────────────────────────

def load_processed_data(filepath: str) -> pd.DataFrame:
    """
    Load the processed H1 CSV into a DataFrame.

    Args:
        filepath: Absolute path to the processed CSV.

    Returns:
        DataFrame with a DatetimeIndex.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not os.path.isfile(filepath):
        raise FileNotFoundError(
            f"Processed data not found: {filepath}\n"
            "  Run  python data/process_data.py  first."
        )

    print(f"[LOAD] Reading {filepath} …")
    df = pd.read_csv(filepath, index_col=0, parse_dates=True)
    df.index.name = "DateTime"
    print(f"[LOAD] {len(df):,} rows loaded.")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# STATISTICS
# ─────────────────────────────────────────────────────────────────────────────

def compute_statistics(df: pd.DataFrame) -> dict:
    """
    Compute summary statistics for the full dataset.

    Args:
        df: Processed OHLCV DataFrame with day_of_week and hour_of_day columns.

    Returns:
        Dictionary with keys:
          avg_daily_range_pips, most_active_hour, most_active_day,
          total_years, row_count, date_start, date_end.
    """
    # Average daily range: group by date, compute (High_max - Low_min) per day
    daily = df.groupby(df.index.date).agg(
        daily_high=("High", "max"),
        daily_low=("Low",  "min"),
    )
    avg_daily_range_pips = ((daily["daily_high"] - daily["daily_low"]) / PIP_SIZE).mean()

    # Most active hour (most candles in that hour across the dataset)
    hour_counts        = df["hour_of_day"].value_counts()
    most_active_hour   = int(hour_counts.idxmax())

    # Most active day
    day_counts         = df["day_of_week"].value_counts()
    most_active_day_n  = int(day_counts.idxmax())
    most_active_day    = DAY_NAMES.get(most_active_day_n, str(most_active_day_n))

    total_years = (df.index[-1] - df.index[0]).days / 365.25

    return {
        "avg_daily_range_pips": round(avg_daily_range_pips, 1),
        "most_active_hour":     most_active_hour,
        "most_active_day":      most_active_day,
        "total_years":          round(total_years, 1),
        "row_count":            len(df),
        "date_start":           df.index[0].date(),
        "date_end":             df.index[-1].date(),
    }


def print_statistics(stats: dict) -> None:
    """
    Print dataset statistics to the console in a formatted block.

    Args:
        stats: Dictionary returned by compute_statistics().
    """
    print()
    print("=" * 55)
    print(f"  {SYMBOL} H1 – DATASET STATISTICS")
    print("=" * 55)
    print(f"  Total rows           : {stats['row_count']:,}")
    print(f"  Date range           : {stats['date_start']}  →  {stats['date_end']}")
    print(f"  Total years of data  : {stats['total_years']:.1f} years")
    print(f"  Avg daily range      : {stats['avg_daily_range_pips']:.1f} pips")
    print(f"  Most active hour     : {stats['most_active_hour']:02d}:00 GMT")
    print(f"  Most active day      : {stats['most_active_day']}")
    print("=" * 55)


# ─────────────────────────────────────────────────────────────────────────────
# CHARTING HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _draw_candlesticks(ax: plt.Axes, df: pd.DataFrame) -> None:
    """
    Draw a candlestick chart on the given Axes using matplotlib primitives.

    Each candle is drawn as:
      • A thin vertical line (wick) from Low to High.
      • A filled rectangle (body) from Open to Close.
        Green (hollow) = bullish.  Red (filled) = bearish.

    Args:
        ax: Matplotlib Axes object.
        df: Slice of OHLCV DataFrame to plot.
    """
    width = 0.6 / 24   # fraction of one day per candle at H1 timeframe

    for i, (ts, row) in enumerate(df.iterrows()):
        color = "#26a69a" if row["Close"] >= row["Open"] else "#ef5350"

        # Wick
        ax.plot(
            [ts, ts], [row["Low"], row["High"]],
            color=color, linewidth=0.6, zorder=2
        )

        # Body
        body_bottom = min(row["Open"], row["Close"])
        body_height = abs(row["Close"] - row["Open"])
        rect = mpatches.FancyBboxPatch(
            (plt.matplotlib.dates.date2num(ts) - width / 2, body_bottom),
            width,
            max(body_height, PIP_SIZE),   # minimum 1-pip height so it's visible
            boxstyle="square,pad=0",
            linewidth=0,
            facecolor=color,
            zorder=3,
            transform=ax.transData,
        )
        ax.add_patch(rect)

    ax.xaxis.set_major_formatter(DateFormatter("%b '%y"))
    ax.xaxis.set_major_locator(AutoDateLocator())
    ax.set_ylabel("Price (USD)")
    ax.set_title(f"{SYMBOL} – Last {len(df)} H1 Candles", fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha="right", fontsize=7)


def _draw_volume(ax: plt.Axes, df: pd.DataFrame) -> None:
    """
    Draw a colour-coded volume bar chart below the candlestick chart.

    Bars are coloured green when Close >= Open, red otherwise.

    Args:
        ax: Matplotlib Axes object.
        df: Slice of OHLCV DataFrame.
    """
    colors = ["#26a69a" if c >= o else "#ef5350"
              for o, c in zip(df["Open"], df["Close"])]

    ax.bar(df.index, df["Volume"], color=colors, width=1 / 24, zorder=2)
    ax.xaxis.set_major_formatter(DateFormatter("%b '%y"))
    ax.xaxis.set_major_locator(AutoDateLocator())
    ax.set_ylabel("Volume")
    ax.set_title("Volume", fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha="right", fontsize=7)


def _draw_hour_distribution(ax: plt.Axes, df: pd.DataFrame) -> None:
    """
    Draw a bar chart of candle count per hour of the day (0-23 GMT).

    Args:
        ax: Matplotlib Axes object.
        df: Full processed DataFrame.
    """
    hour_counts = df.groupby("hour_of_day").size().reindex(range(24), fill_value=0)

    # Colour London / NY session bars differently
    colors = []
    for h in range(24):
        in_london = 8 <= h < 17
        in_ny     = 13 <= h < 22
        if in_london and in_ny:
            colors.append("#ff9800")   # overlap – orange
        elif in_london:
            colors.append("#1976d2")   # London only – blue
        elif in_ny:
            colors.append("#7b1fa2")   # NY only – purple
        else:
            colors.append("#9e9e9e")   # off-hours – grey

    ax.bar(range(24), hour_counts.values, color=colors, zorder=2)
    ax.set_xticks(range(24))
    ax.set_xlabel("Hour (GMT)")
    ax.set_ylabel("Number of Candles")
    ax.set_title("Activity by Hour of Day", fontsize=10)
    ax.grid(axis="y", alpha=0.3)

    # Legend
    legend_items = [
        mpatches.Patch(color="#1976d2", label="London (08-17)"),
        mpatches.Patch(color="#7b1fa2", label="New York (13-22)"),
        mpatches.Patch(color="#ff9800", label="Overlap (13-17)"),
        mpatches.Patch(color="#9e9e9e", label="Off-hours"),
    ]
    ax.legend(handles=legend_items, fontsize=7, loc="upper left")


def _draw_day_distribution(ax: plt.Axes, df: pd.DataFrame) -> None:
    """
    Draw a bar chart of candle count per day of the week (Mon–Fri).

    Args:
        ax: Matplotlib Axes object.
        df: Full processed DataFrame.
    """
    day_counts = df.groupby("day_of_week").size().reindex(range(5), fill_value=0)
    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri"]

    bars = ax.bar(range(5), day_counts.values, color="#42a5f5", zorder=2)

    # Highlight the busiest day
    max_idx = int(day_counts.values.argmax())
    bars[max_idx].set_color("#ef5350")

    ax.set_xticks(range(5))
    ax.set_xticklabels(day_labels)
    ax.set_xlabel("Day of Week")
    ax.set_ylabel("Number of Candles")
    ax.set_title("Activity by Day of Week", fontsize=10)
    ax.grid(axis="y", alpha=0.3)

    legend_items = [
        mpatches.Patch(color="#ef5350", label="Most active day"),
        mpatches.Patch(color="#42a5f5", label="Other days"),
    ]
    ax.legend(handles=legend_items, fontsize=7, loc="upper right")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN CHART BUILDER
# ─────────────────────────────────────────────────────────────────────────────

def build_chart(df: pd.DataFrame, output_path: str) -> None:
    """
    Build the 4-panel overview chart and save it to output_path.

    Layout:
      ┌─────────────────────────────────────┐
      │  [1] Candlestick price chart        │  (top, tall)
      │  [2] Volume bars                    │  (below candles, short)
      ├──────────────────┬──────────────────┤
      │  [3] Hour distrib│  [4] Day distrib │  (bottom row)
      └──────────────────┴──────────────────┘

    Args:
        df:          Full processed DataFrame.
        output_path: Absolute path where the PNG will be saved.
    """
    print(f"\n[CHART] Building 4-panel chart ({CANDLES_TO_DISPLAY} recent candles) …")

    # Slice for price / volume panels
    df_slice = df.tail(CANDLES_TO_DISPLAY).copy()

    plt.style.use("dark_background")
    fig = plt.figure(figsize=(18, 12))
    fig.patch.set_facecolor("#1e1e2e")

    # GridSpec: 3 rows, 2 cols.  Top two rows span both columns.
    gs = gridspec.GridSpec(
        3, 2,
        figure=fig,
        height_ratios=[3, 1, 2],
        hspace=0.45,
        wspace=0.3,
    )

    ax_candle = fig.add_subplot(gs[0, :])   # row 0, all columns
    ax_volume = fig.add_subplot(gs[1, :],   # row 1, all columns
                                sharex=ax_candle)
    ax_hour   = fig.add_subplot(gs[2, 0])   # row 2, left column
    ax_day    = fig.add_subplot(gs[2, 1])   # row 2, right column

    for ax in (ax_candle, ax_volume, ax_hour, ax_day):
        ax.set_facecolor("#2d2d44")

    # Draw each panel
    _draw_candlesticks(ax_candle, df_slice)
    _draw_volume(ax_volume, df_slice)
    _draw_hour_distribution(ax_hour, df)
    _draw_day_distribution(ax_day, df)

    # Main title
    fig.suptitle(
        f"{SYMBOL} H1 – Data Overview  "
        f"({df.index[0].date()}  →  {df.index[-1].date()})",
        fontsize=13,
        color="white",
        y=0.98,
    )

    # Save
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"[CHART] Saved → {output_path}")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Load processed data, compute statistics, build 4-panel chart, and print
    summary statistics to the console.
    """
    print("=" * 55)
    print("  FOREX BOT – Data Visualisation Script")
    print("=" * 55)

    processed_file = os.path.join(PROJECT_ROOT, PROCESSED_PATH)
    output_file    = os.path.join(PROJECT_ROOT, RESULTS_PATH, "data_overview.png")

    try:
        df    = load_processed_data(processed_file)
        stats = compute_statistics(df)
        print_statistics(stats)
        build_chart(df, output_file)

        print("\n✓ Visualisation complete.")
        print(f"  Chart saved to: {output_file}")

    except FileNotFoundError as exc:
        print(f"\n[ERROR] {exc}")
        sys.exit(1)

    except Exception as exc:
        print(f"\n[ERROR] Unexpected error: {exc}")
        raise


if __name__ == "__main__":
    main()
