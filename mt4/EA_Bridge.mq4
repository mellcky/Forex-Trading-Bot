//+------------------------------------------------------------------+
//|  EA_Bridge.mq4                                                   |
//|  ZeroMQ Server Bridge – connects Python bot to MetaTrader 4      |
//+------------------------------------------------------------------+
//
//  INSTALLATION
//  ────────────
//  1. Install the ZeroMQ DLL for MT4 (Darwinex / DWX connector):
//       https://github.com/darwinex/dwx-zeromq-connector
//     OR the standalone mql4-zmq library:
//       https://github.com/dingmaotu/mql4-zmq
//
//  2. Copy the following files into your MT4 installation:
//       MQL4/Libraries/  ← libzmq.dll  (or Zmq.dll)
//       MQL4/Include/    ← Zmq.mqh
//
//  3. Copy EA_Bridge.mq4 into:
//       MQL4/Experts/
//
//  4. Open MetaEditor, open EA_Bridge.mq4, press F7 to compile.
//     Zero errors expected.
//
//  5. Attach the EA to any EUR/USD H1 chart in MT4.
//     ✓ Enable "Allow DLL imports"
//     ✓ Enable "Allow live trading"
//
//  PROTOCOL  (pipe-delimited, UTF-8)
//  ────────────────────────────────
//  Python → MT4   "ACTION|param1|param2|…"
//  MT4 → Python   JSON string
//
//  Supported commands:
//    GET_PRICE|SYMBOL
//    GET_ACCOUNT
//    BUY|SYMBOL|LOTS|SL|TP
//    SELL|SYMBOL|LOTS|SL|TP
//    CLOSE|TICKET
//    GET_TRADES
//+------------------------------------------------------------------+

#property copyright "Forex Bot – EA Bridge"
#property version   "1.00"
#property strict

// ── Include the ZeroMQ library (mql4-zmq or DWX) ──────────────────────────
#include <Zmq.mqh>

// ── Input parameters (editable from the EA properties dialog) ─────────────
input int    InpPort    = 5555;   // ZeroMQ listen port
input int    InpMagic   = 123456; // Magic number for orders placed by this EA
input int    InpSlippage = 3;     // Maximum allowed slippage in points
input bool   InpVerbose = true;   // Log every message to Experts journal

// ── Global state ──────────────────────────────────────────────────────────
Context  *g_context  = NULL;
Socket   *g_socket   = NULL;
bool      g_running  = false;

//+------------------------------------------------------------------+
//| Expert initialisation                                             |
//+------------------------------------------------------------------+
int OnInit()
{
    Print("EA_Bridge | Initialising ZeroMQ server on port ", InpPort, " …");

    g_context = new Context("EA_Bridge");
    g_socket  = new Socket(g_context, ZMQ_REP);

    // Bind to all interfaces on the configured port
    string endpoint = "tcp://*:" + IntegerToString(InpPort);
    if (!g_socket.bind(endpoint))
    {
        Print("EA_Bridge | ERROR: Could not bind to ", endpoint);
        Print("           Is another program already using port ", InpPort, "?");
        return INIT_FAILED;
    }

    // Non-blocking receive with 100 ms poll interval
    g_socket.setReceiveHighWaterMark(1);
    g_running = true;

    Print("EA_Bridge | ✓ Listening on ", endpoint);
    Print("EA_Bridge | Waiting for commands from Python …");
    return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert de-initialisation                                          |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
    g_running = false;

    if (g_socket != NULL)
    {
        g_socket.unbind("tcp://*:" + IntegerToString(InpPort));
        g_socket.disconnect("tcp://*:" + IntegerToString(InpPort));
        delete g_socket;
        g_socket = NULL;
    }

    if (g_context != NULL)
    {
        delete g_context;
        g_context = NULL;
    }

    Print("EA_Bridge | Stopped. ZeroMQ resources released.");
}

//+------------------------------------------------------------------+
//| Called on every new tick – polls for incoming Python commands     |
//+------------------------------------------------------------------+
void OnTick()
{
    if (!g_running || g_socket == NULL) return;

    ZmqMsg request;

    // Non-blocking receive (returns false immediately if nothing waiting)
    if (!g_socket.recv(request, true))
        return;

    string raw_cmd = request.getData();

    if (InpVerbose)
        Print("EA_Bridge | Received: ", raw_cmd);

    // Parse and dispatch the command
    string response = DispatchCommand(raw_cmd);

    // Send JSON response back to Python
    ZmqMsg reply(response);
    g_socket.send(reply);

    if (InpVerbose)
        Print("EA_Bridge | Sent: ", response);
}

//+------------------------------------------------------------------+
//| Parse command string and route to the correct handler             |
//+------------------------------------------------------------------+
string DispatchCommand(string cmd)
{
    // Split on pipe '|'
    string parts[];
    int n = StringSplit(cmd, StringGetCharacter("|", 0), parts);

    if (n < 1)
        return "{\"error\":\"Empty command\"}";

    string action = parts[0];
    StringToUpper(action);

    if (action == "GET_PRICE"  && n >= 2) return HandleGetPrice(parts[1]);
    if (action == "GET_ACCOUNT")          return HandleGetAccount();
    if (action == "BUY"        && n >= 5) return HandleOrder(OP_BUY,  parts);
    if (action == "SELL"       && n >= 5) return HandleOrder(OP_SELL, parts);
    if (action == "CLOSE"      && n >= 2) return HandleClose((int)StringToInteger(parts[1]));
    if (action == "GET_TRADES")           return HandleGetTrades();

    return "{\"error\":\"Unknown command: " + action + "\"}";
}

//+------------------------------------------------------------------+
//| GET_PRICE|SYMBOL                                                  |
//| Returns: {"bid":…,"ask":…,"spread":…,"timestamp":"…"}            |
//+------------------------------------------------------------------+
string HandleGetPrice(string symbol)
{
    double bid    = MarketInfo(symbol, MODE_BID);
    double ask    = MarketInfo(symbol, MODE_ASK);
    int    spread = (int)MarketInfo(symbol, MODE_SPREAD);
    string ts     = TimeToString(TimeGMT(), TIME_DATE | TIME_SECONDS);
    // Replace space with 'T' for ISO-like format  (Python-friendly)
    StringReplace(ts, ".", "-");

    return StringFormat(
        "{\"bid\":%.5f,\"ask\":%.5f,\"spread\":%d,\"timestamp\":\"%s\"}",
        bid, ask, spread, ts
    );
}

//+------------------------------------------------------------------+
//| GET_ACCOUNT                                                       |
//| Returns: {"balance":…,"equity":…,"margin":…,"free_margin":…}     |
//+------------------------------------------------------------------+
string HandleGetAccount()
{
    return StringFormat(
        "{\"balance\":%.2f,\"equity\":%.2f,\"margin\":%.2f,\"free_margin\":%.2f}",
        AccountBalance(),
        AccountEquity(),
        AccountMargin(),
        AccountFreeMargin()
    );
}

//+------------------------------------------------------------------+
//| BUY|SYMBOL|LOTS|SL|TP   or   SELL|SYMBOL|LOTS|SL|TP             |
//| Returns: {"ticket":…,"result":"OK","message":"…"}                |
//+------------------------------------------------------------------+
string HandleOrder(int order_type, string &parts[])
{
    string symbol   = parts[1];
    double lots     = StringToDouble(parts[2]);
    double sl_price = StringToDouble(parts[3]);
    double tp_price = StringToDouble(parts[4]);

    // Refresh current quotes before placing the order
    RefreshRates();

    double price = (order_type == OP_BUY)
                   ? MarketInfo(symbol, MODE_ASK)
                   : MarketInfo(symbol, MODE_BID);

    int ticket = OrderSend(
        symbol,
        order_type,
        lots,
        price,
        InpSlippage,
        sl_price,
        tp_price,
        "EA_Bridge",        // order comment
        InpMagic,
        0,                  // expiry (0 = none)
        (order_type == OP_BUY) ? clrBlue : clrRed
    );

    if (ticket < 0)
    {
        int err = GetLastError();
        string err_msg = ErrorDescription(err);
        Print("EA_Bridge | OrderSend ERROR: ", err, " – ", err_msg);
        return StringFormat(
            "{\"ticket\":-1,\"result\":\"ERROR\",\"message\":\"%s (code %d)\"}",
            err_msg, err
        );
    }

    string type_str = (order_type == OP_BUY) ? "BUY" : "SELL";
    Print("EA_Bridge | ", type_str, " order opened. Ticket: ", ticket);
    return StringFormat(
        "{\"ticket\":%d,\"result\":\"OK\",\"message\":\"Order opened at %.5f\"}",
        ticket, price
    );
}

//+------------------------------------------------------------------+
//| CLOSE|TICKET                                                      |
//| Returns: {"ticket":…,"result":"OK","message":"…"}                |
//+------------------------------------------------------------------+
string HandleClose(int ticket)
{
    if (!OrderSelect(ticket, SELECT_BY_TICKET))
    {
        int err = GetLastError();
        return StringFormat(
            "{\"ticket\":%d,\"result\":\"ERROR\",\"message\":\"Order not found (err %d)\"}",
            ticket, err
        );
    }

    if (OrderCloseTime() != 0)
    {
        return StringFormat(
            "{\"ticket\":%d,\"result\":\"ERROR\",\"message\":\"Order already closed\"}",
            ticket
        );
    }

    RefreshRates();
    double close_price = (OrderType() == OP_BUY)
                         ? MarketInfo(OrderSymbol(), MODE_BID)
                         : MarketInfo(OrderSymbol(), MODE_ASK);

    bool ok = OrderClose(ticket, OrderLots(), close_price, InpSlippage, clrYellow);

    if (!ok)
    {
        int err = GetLastError();
        string err_msg = ErrorDescription(err);
        Print("EA_Bridge | OrderClose ERROR: ", err, " – ", err_msg);
        return StringFormat(
            "{\"ticket\":%d,\"result\":\"ERROR\",\"message\":\"%s (code %d)\"}",
            ticket, err_msg, err
        );
    }

    Print("EA_Bridge | Ticket ", ticket, " closed at ", close_price);
    return StringFormat(
        "{\"ticket\":%d,\"result\":\"OK\",\"message\":\"Order closed at %.5f\"}",
        ticket, close_price
    );
}

//+------------------------------------------------------------------+
//| GET_TRADES                                                        |
//| Returns: {"trades":[{ticket,symbol,type,lots,open_price,         |
//|                       sl,tp,profit},…]}                          |
//+------------------------------------------------------------------+
string HandleGetTrades()
{
    string trades_json = "";
    int count = 0;

    for (int i = 0; i < OrdersTotal(); i++)
    {
        if (!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
        if (OrderMagicNumber() != InpMagic) continue;   // only our orders

        string type_str = (OrderType() == OP_BUY) ? "BUY" : "SELL";

        if (count > 0) trades_json += ",";

        trades_json += StringFormat(
            "{\"ticket\":%d,\"symbol\":\"%s\",\"type\":\"%s\","
            "\"lots\":%.2f,\"open_price\":%.5f,"
            "\"sl\":%.5f,\"tp\":%.5f,\"profit\":%.2f}",
            OrderTicket(),
            OrderSymbol(),
            type_str,
            OrderLots(),
            OrderOpenPrice(),
            OrderStopLoss(),
            OrderTakeProfit(),
            OrderProfit()
        );
        count++;
    }

    return "{\"trades\":[" + trades_json + "]}";
}

//+------------------------------------------------------------------+
//| Return a human-readable description of an MT4 error code          |
//+------------------------------------------------------------------+
string ErrorDescription(int error_code)
{
    switch (error_code)
    {
        case 0:   return "No error";
        case 1:   return "No error, but result unknown";
        case 2:   return "Common error";
        case 3:   return "Invalid trade parameters";
        case 4:   return "Trade server busy";
        case 5:   return "Old version of client terminal";
        case 6:   return "No connection with trade server";
        case 7:   return "Not enough rights";
        case 8:   return "Too frequent requests";
        case 9:   return "Malfunctional trade operation";
        case 64:  return "Account disabled";
        case 65:  return "Invalid account";
        case 128: return "Trade timeout";
        case 129: return "Invalid price";
        case 130: return "Invalid stops";
        case 131: return "Invalid trade volume";
        case 132: return "Market is closed";
        case 133: return "Trade is disabled";
        case 134: return "Not enough money";
        case 135: return "Price changed";
        case 136: return "Off quotes";
        case 137: return "Broker is busy";
        case 138: return "Requote";
        case 139: return "Order is locked";
        case 140: return "Long positions only allowed";
        case 141: return "Too many requests";
        case 145: return "Modification denied, order too close to market";
        case 146: return "Trade context is busy";
        case 147: return "Expiration denied by broker";
        case 148: return "Amount of open and pending orders has reached limit";
        case 4001: return "Wrong function pointer";
        case 4002: return "Array index out of range";
        case 4003: return "No memory for function call stack";
        case 4004: return "Recursive stack overflow";
        default:  return "Unknown error (" + IntegerToString(error_code) + ")";
    }
}
//+------------------------------------------------------------------+
// END OF EA_Bridge.mq4
//+------------------------------------------------------------------+
