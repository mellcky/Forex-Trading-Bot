# Forex Trading Bot

An automated EUR/USD trading bot using Python + MetaTrader 4.

---

## Project Structure

```
forex_bot/
├── data/
│   ├── raw/                   Raw downloaded CSV files (HistData / yfinance)
│   ├── processed/             Cleaned H1 data ready for backtesting
│   ├── download_data.py       Downloads / prepares raw price data
│   ├── process_data.py        Cleans & enriches data, saves to processed/
│   └── visualize_data.py      Generates charts & statistics
├── backtest/                  (Phase 2 – backtest engine)
├── strategy/                  (Phase 2 – trading strategies)
├── indicators/                (Phase 2 – technical indicators)
├── risk/                      (Phase 2 – position sizing / risk manager)
├── mt4/
│   ├── mt4_connection.py      Python ZeroMQ client for MT4
│   └── EA_Bridge.mq4          MQL4 Expert Advisor (ZeroMQ server)
├── results/                   Saved charts & backtest reports
├── logs/                      Runtime log files
├── config.py                  All settings in one place
├── requirements.txt           Python dependencies
├── test_connection.py         Full system health-check script
└── README.md
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Get historical data

```bash
python data/download_data.py
```

This attempts an automatic download via yfinance. If yfinance history is
insufficient (< 5 years) it will print step-by-step instructions for
downloading from HistData.com.

### 3. Process & clean data

```bash
python data/process_data.py
```

### 4. Visualise data

```bash
python data/visualize_data.py
```

Chart saved to `results/data_overview.png`.

### 5. Set up MT4 connection

1. Copy `mt4/EA_Bridge.mq4` into your MT4 `Experts/` folder.
2. Compile it inside the MetaEditor.
3. Attach the EA to any EUR/USD H1 chart.
4. Make sure "Allow DLL imports" and "Allow live trading" are enabled.

### 6. Run system test

```bash
python test_connection.py
```

---

## MT4 ZeroMQ Bridge Protocol

| Direction    | Message format | Example                         |
| ------------ | -------------- | ------------------------------- | ---------- | ------- |
| Python → MT4 | `ACTION        | PARAMS`                         | `GET_PRICE | EURUSD` |
| MT4 → Python | JSON string    | `{"bid":1.084,"ask":1.085,...}` |

### Supported actions

| Action        | Params               | Response keys                        |
| ------------- | -------------------- | ------------------------------------ |
| `GET_PRICE`   | symbol               | bid, ask, spread, timestamp          |
| `GET_ACCOUNT` | —                    | balance, equity, margin, free_margin |
| `BUY`         | symbol, lots, sl, tp | ticket, result, message              |
| `SELL`        | symbol, lots, sl, tp | ticket, result, message              |
| `CLOSE`       | ticket               | result, message                      |
| `GET_TRADES`  | —                    | list of open trade dicts             |

---

## Configuration

All settings live in `config.py`. Key values:

| Setting          | Default    | Description            |
| ---------------- | ---------- | ---------------------- |
| SYMBOL           | EURUSD     | Trading pair           |
| TIMEFRAME        | H1         | Candle size            |
| START_DATE       | 2006-01-01 | Backtest start         |
| END_DATE         | 2026-01-01 | Backtest end           |
| INITIAL_BALANCE  | 10 000     | Starting balance (USD) |
| RISK_PER_TRADE   | 0.01       | 1% risk per trade      |
| STOP_LOSS_PIPS   | 20         | Default SL distance    |
| TAKE_PROFIT_PIPS | 40         | Default TP distance    |
| MT4_PORT         | 5555       | ZeroMQ port            |

---

## Roadmap

| Phase        | Status  | Description                    |
| ------------ | ------- | ------------------------------ |
| 1 – Setup    | ✅ Done | Data pipeline + MT4 bridge     |
| 2 – Strategy | 🔜 Next | Indicators + entry/exit logic  |
| 3 – Backtest | 🔜      | Vectorised backtesting engine  |
| 4 – ML       | 🔜      | Scikit-learn signal classifier |
| 5 – Live     | 🔜      | Live trading via MT4 bridge    |

---

## Data Sources

- **yfinance** – automatic download (limited to ~730 days of H1 history)
- **HistData.com** – free tick/M1 data from 2000 onwards (manual download)

---

## Requirements

- Python 3.11+
- MetaTrader 4 (for live trading only)
- ZeroMQ DLL for MT4 – see `mt4/EA_Bridge.mq4` header for installation notes

---

## Disclaimer

This bot is for educational purposes only. Forex trading involves significant
risk. Always test thoroughly on a demo account before risking real capital.
