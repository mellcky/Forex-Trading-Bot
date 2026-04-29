"""
mt4/mt4_connection.py
=====================
Python ZeroMQ client that communicates with the MetaTrader 4 EA_Bridge.mq4
Expert Advisor running as a ZeroMQ REP (reply) server.

Protocol:
  Python (REQ) ──────────────────────────────► MT4 EA (REP)
               "ACTION|param1|param2|…"
               ◄────────────────────────────── JSON string response

Supported actions
-----------------
  GET_PRICE  |SYMBOL
  GET_ACCOUNT
  BUY        |SYMBOL|LOTS|SL|TP
  SELL       |SYMBOL|LOTS|SL|TP
  CLOSE      |TICKET
  GET_TRADES

Usage example:
    from mt4.mt4_connection import MT4Connection
    with MT4Connection() as mt4:
        price = mt4.get_live_price("EURUSD")
        print(price)
"""

import json
import sys
import os
from datetime import datetime

import zmq

# ── project root is two levels up from this file ─────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import MT4_HOST, MT4_PORT, MT4_TIMEOUT_MS


class MT4Connection:
    """
    Manages the ZeroMQ REQ socket connection to the MT4 EA_Bridge.

    Can be used as a context manager:
        with MT4Connection() as mt4:
            price = mt4.get_live_price("EURUSD")

    Attributes:
        host        (str):  IP address of the MT4 machine.
        port        (int):  ZeroMQ port the EA listens on.
        timeout_ms  (int):  Receive timeout in milliseconds.
        _context    (zmq.Context | None): ZeroMQ context.
        _socket     (zmq.Socket  | None): ZeroMQ REQ socket.
        connected   (bool): True after a successful connect().
    """

    def __init__(
        self,
        host: str = MT4_HOST,
        port: int = MT4_PORT,
        timeout_ms: int = MT4_TIMEOUT_MS,
    ) -> None:
        """
        Initialise the connection parameters (does NOT open the socket yet).

        Args:
            host:       IP of the MT4 machine (default from config.py).
            port:       ZeroMQ port (default from config.py).
            timeout_ms: Socket receive timeout in ms (default from config.py).
        """
        self.host       = host
        self.port       = port
        self.timeout_ms = timeout_ms
        self._context   = None
        self._socket    = None
        self.connected  = False

    # ── context-manager support ───────────────────────────────────────────────

    def __enter__(self) -> "MT4Connection":
        """Open the connection when entering a 'with' block."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Close the connection when leaving a 'with' block."""
        self.disconnect()

    # ─────────────────────────────────────────────────────────────────────────
    # CONNECTION MANAGEMENT
    # ─────────────────────────────────────────────────────────────────────────

    def connect(self) -> bool:
        """
        Establish the ZeroMQ REQ socket connection to MT4.

        Sends a ping (GET_ACCOUNT) to verify the EA is alive.
        Times out after self.timeout_ms milliseconds.

        Returns:
            True if connected successfully, False otherwise.
        """
        try:
            print(f"[MT4] Connecting to MT4 at {self.host}:{self.port} …")

            self._context = zmq.Context()
            self._socket  = self._context.socket(zmq.REQ)
            self._socket.setsockopt(zmq.RCVTIMEO, self.timeout_ms)
            self._socket.setsockopt(zmq.SNDTIMEO, self.timeout_ms)
            # Don't wait for pending messages on close
            self._socket.setsockopt(zmq.LINGER, 0)

            endpoint = f"tcp://{self.host}:{self.port}"
            self._socket.connect(endpoint)

            # Send a lightweight ping to verify the EA is running
            response = self._send_command("GET_ACCOUNT")
            if response is None:
                raise ConnectionError("No response from MT4 EA (timed out).")

            self.connected = True
            print("[MT4] Connected to MT4 successfully.")
            return True

        except zmq.ZMQError as exc:
            print(f"[MT4] ZeroMQ error during connect: {exc}")
            self._cleanup()
            return False
        except ConnectionError as exc:
            print(f"[MT4] Connection failed: {exc}")
            print("      Is the EA_Bridge.mq4 Expert Advisor running on MT4?")
            self._cleanup()
            return False
        except Exception as exc:
            print(f"[MT4] Unexpected error during connect: {exc}")
            self._cleanup()
            return False

    def disconnect(self) -> None:
        """
        Cleanly close the ZeroMQ socket and terminate the context.
        Safe to call even if not connected.
        """
        self._cleanup()
        print("[MT4] Disconnected from MT4.")

    def _cleanup(self) -> None:
        """Internal helper: close socket and context without printing."""
        self.connected = False
        if self._socket is not None:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None
        if self._context is not None:
            try:
                self._context.term()
            except Exception:
                pass
            self._context = None

    # ─────────────────────────────────────────────────────────────────────────
    # LOW-LEVEL SEND / RECEIVE
    # ─────────────────────────────────────────────────────────────────────────

    def _send_command(self, command: str) -> dict | None:
        """
        Send a pipe-delimited command string to MT4 and return parsed JSON.

        Args:
            command: The full command string, e.g. "GET_PRICE|EURUSD".

        Returns:
            Parsed Python dictionary from the JSON response, or None on error.
        """
        if self._socket is None:
            print("[MT4] Error: socket is not open. Call connect() first.")
            return None

        try:
            self._socket.send_string(command)
            raw_response = self._socket.recv_string()
            return json.loads(raw_response)

        except zmq.Again:
            # Timeout expired – MT4 EA did not respond
            print(f"[MT4] Timeout: no response from MT4 for command: {command}")
            # ZMQ REQ socket enters a bad state after a timeout – recreate it
            self._reset_socket()
            return None

        except json.JSONDecodeError as exc:
            print(f"[MT4] JSON decode error: {exc}")
            return None

        except zmq.ZMQError as exc:
            print(f"[MT4] ZMQ error sending command '{command}': {exc}")
            return None

    def _reset_socket(self) -> None:
        """
        Recreate the REQ socket.

        ZeroMQ REQ sockets enter an error state after a failed recv().
        This helper discards and recreates the socket so the connection
        can be reused without restarting the programme.
        """
        try:
            if self._socket:
                self._socket.close()
        except Exception:
            pass

        try:
            self._socket = self._context.socket(zmq.REQ)
            self._socket.setsockopt(zmq.RCVTIMEO, self.timeout_ms)
            self._socket.setsockopt(zmq.SNDTIMEO, self.timeout_ms)
            self._socket.setsockopt(zmq.LINGER, 0)
            self._socket.connect(f"tcp://{self.host}:{self.port}")
        except Exception as exc:
            print(f"[MT4] Failed to reset socket: {exc}")
            self._socket = None

    # ─────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ─────────────────────────────────────────────────────────────────────────

    def get_live_price(self, symbol: str) -> dict | None:
        """
        Request the current bid/ask price for a symbol.

        Args:
            symbol: The forex pair, e.g. "EURUSD".

        Returns:
            Dictionary with keys: bid, ask, spread, timestamp.
            Returns None if MT4 is not connected or request fails.

        Example:
            {"bid": 1.08432, "ask": 1.08445, "spread": 13,
             "timestamp": "2026-01-10 14:35:00"}
        """
        if not self.connected:
            print("[MT4] Not connected. Call connect() first.")
            return None

        response = self._send_command(f"GET_PRICE|{symbol}")
        if response is None:
            return None

        if response.get("error"):
            print(f"[MT4] get_live_price error: {response['error']}")
            return None

        return {
            "bid":       float(response.get("bid",    0)),
            "ask":       float(response.get("ask",    0)),
            "spread":    int(  response.get("spread", 0)),
            "timestamp": response.get("timestamp",
                                      datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")),
        }

    def get_account_info(self) -> dict | None:
        """
        Request account balance/margin details from MT4.

        Returns:
            Dictionary with keys: balance, equity, margin, free_margin.
            Returns None if MT4 is not connected or request fails.

        Example:
            {"balance": 10000.0, "equity": 10050.25,
             "margin": 250.0, "free_margin": 9800.25}
        """
        if not self.connected:
            print("[MT4] Not connected. Call connect() first.")
            return None

        response = self._send_command("GET_ACCOUNT")
        if response is None:
            return None

        if response.get("error"):
            print(f"[MT4] get_account_info error: {response['error']}")
            return None

        return {
            "balance":     float(response.get("balance",     0)),
            "equity":      float(response.get("equity",      0)),
            "margin":      float(response.get("margin",      0)),
            "free_margin": float(response.get("free_margin", 0)),
        }

    def send_signal(
        self,
        signal_type: str,
        symbol:      str,
        lot_size:    float,
        sl:          float,
        tp:          float,
    ) -> dict | None:
        """
        Send a trade signal to MT4.  The EA executes the actual order.

        Args:
            signal_type: "BUY", "SELL", or "CLOSE".
            symbol:      Forex pair, e.g. "EURUSD".
            lot_size:    Volume in lots, e.g. 0.1.
            sl:          Stop-loss price (absolute, not pips).
            tp:          Take-profit price (absolute, not pips).

        Returns:
            Dictionary: {"ticket": int, "result": "OK"/"ERROR",
                         "message": str}
            Returns None on communication failure.

        Note:
            For CLOSE signals use the ticket number in place of lot_size.
        """
        if not self.connected:
            print("[MT4] Not connected. Call connect() first.")
            return None

        signal_type = signal_type.upper()
        if signal_type not in ("BUY", "SELL", "CLOSE"):
            print(f"[MT4] Invalid signal_type '{signal_type}'. "
                  "Use BUY, SELL, or CLOSE.")
            return None

        if signal_type == "CLOSE":
            # sl/tp are unused for CLOSE; lot_size carries the ticket number
            command = f"CLOSE|{int(lot_size)}"
        else:
            command = f"{signal_type}|{symbol}|{lot_size:.2f}|{sl:.5f}|{tp:.5f}"

        response = self._send_command(command)
        if response is None:
            return None

        return {
            "ticket":  int(response.get("ticket",  -1)),
            "result":  response.get("result",  "ERROR"),
            "message": response.get("message", "No message from EA."),
        }

    def get_open_trades(self) -> list[dict] | None:
        """
        Request a list of currently open trades from MT4.

        Returns:
            List of trade dictionaries, each with keys:
              ticket, symbol, type, lots, open_price, sl, tp, profit.
            Returns an empty list if no trades are open.
            Returns None on communication failure.
        """
        if not self.connected:
            print("[MT4] Not connected. Call connect() first.")
            return None

        response = self._send_command("GET_TRADES")
        if response is None:
            return None

        if response.get("error"):
            print(f"[MT4] get_open_trades error: {response['error']}")
            return None

        trades = response.get("trades", [])
        return trades


# ─────────────────────────────────────────────────────────────────────────────
# STANDALONE DEMO
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    """
    Quick sanity test – run directly to verify the MT4 connection works.
    Requires EA_Bridge.mq4 to be running on MT4.
    """
    print("=" * 55)
    print("  MT4 Connection Demo")
    print("=" * 55)

    with MT4Connection() as mt4:
        if not mt4.connected:
            print("Cannot connect to MT4. Make sure EA_Bridge is running.")
            sys.exit(1)

        print("\n--- Live Price ---")
        price = mt4.get_live_price("EURUSD")
        if price:
            print(f"  Bid    : {price['bid']:.5f}")
            print(f"  Ask    : {price['ask']:.5f}")
            print(f"  Spread : {price['spread']} points")
            print(f"  Time   : {price['timestamp']}")

        print("\n--- Account Info ---")
        acc = mt4.get_account_info()
        if acc:
            print(f"  Balance     : ${acc['balance']:,.2f}")
            print(f"  Equity      : ${acc['equity']:,.2f}")
            print(f"  Margin      : ${acc['margin']:,.2f}")
            print(f"  Free Margin : ${acc['free_margin']:,.2f}")

        print("\n--- Open Trades ---")
        trades = mt4.get_open_trades()
        if trades is not None:
            if len(trades) == 0:
                print("  No open trades.")
            for t in trades:
                print(f"  Ticket {t.get('ticket')} | "
                      f"{t.get('symbol')} {t.get('type')} "
                      f"{t.get('lots')} lots | "
                      f"P&L: ${t.get('profit', 0):.2f}")
