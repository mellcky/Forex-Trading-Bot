# ============================================================
# FOREX BOT - CONFIGURATION FILE
# ============================================================
# All settings live here. Never hardcode values elsewhere.
# Import this file in any module: from config import *
# ============================================================

import os

# ------------------------------------------------------------
# TRADING SYMBOL & TIMEFRAME
# ------------------------------------------------------------
SYMBOL     = "EURUSD"       # Forex pair to trade
TIMEFRAME  = "H1"           # Candle timeframe (H1 = 1 hour)

# ------------------------------------------------------------
# HISTORICAL DATA DATE RANGE
# ------------------------------------------------------------
START_DATE = "2006-01-01"   # Beginning of backtest window
END_DATE   = "2026-01-01"   # End of backtest window

# ------------------------------------------------------------
# FILE PATHS  (relative to project root)
# ------------------------------------------------------------
DATA_PATH       = os.path.join("data", "raw",       "EURUSD_H1.csv")
PROCESSED_PATH  = os.path.join("data", "processed", "EURUSD_H1_clean.csv")
RESULTS_PATH    = os.path.join("results")
LOGS_PATH       = os.path.join("logs")

# ------------------------------------------------------------
# MT4 ZEROMQ CONNECTION
# ------------------------------------------------------------
MT4_HOST        = "127.0.0.1"  # localhost – MT4 runs on same machine
MT4_PORT        = 5555          # ZeroMQ port the EA listens on
MT4_TIMEOUT_MS  = 10_000        # 10-second connection timeout (milliseconds)

# ------------------------------------------------------------
# RISK MANAGEMENT
# ------------------------------------------------------------
INITIAL_BALANCE   = 10_000   # Starting account balance in USD
RISK_PER_TRADE    = 0.01     # Fraction of balance risked per trade (1 %)
STOP_LOSS_PIPS    = 20       # Default stop-loss distance in pips
TAKE_PROFIT_PIPS  = 40       # Default take-profit distance in pips

# ------------------------------------------------------------
# SESSION TIMES  (all times in GMT)
# ------------------------------------------------------------
LONDON_SESSION_START = 8    # 08:00 GMT
LONDON_SESSION_END   = 17   # 17:00 GMT
NY_SESSION_START     = 13   # 13:00 GMT
NY_SESSION_END       = 22   # 22:00 GMT

# ------------------------------------------------------------
# YFINANCE DOWNLOAD SETTINGS
# ------------------------------------------------------------
YFINANCE_SYMBOL    = "EURUSD=X"   # Yahoo Finance ticker for EUR/USD
YFINANCE_INTERVAL  = "1h"         # 1-hour candles

# ------------------------------------------------------------
# HISTDATA FALLBACK SETTINGS
# ------------------------------------------------------------
# HistData CSV format: Date;Time;Open;High;Low;Close;Volume
# Example row:  20060102;000000;1.20440;1.20440;1.20430;1.20430;0
HISTDATA_DELIMITER  = ";"
HISTDATA_DATE_FMT   = "%Y%m%d %H%M%S"   # combined Date + Time string

# ============================================================
# END OF CONFIG
# ============================================================
