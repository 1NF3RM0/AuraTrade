
import os
import time
from typing import Dict, Any

import MetaTrader5 as mt5

from backend.brokers.base import BrokerClient
from backend.brokers.safety import SafetyGuard, RiskLimitExceeded

class MT5Client(BrokerClient):
    """
    A broker client adapter for MetaTrader 5.
    Handles connection, trade execution, and includes auto-reconnect logic.
    """
    def __init__(self, login: int = None, password: str = None, server: str = None):
        self.login = login or int(os.getenv("MT5_LOGIN", 0))
        self.password = password or os.getenv("MT5_PASSWORD", "")
        self.server = server or os.getenv("MT5_SERVER", "")
        self.safety_guard = SafetyGuard(daily_loss_limit_pct=0.02)
        self._is_connected = False

    def connect(self) -> None:
        """
        Establishes and maintains a connection to the MT5 terminal.
        Includes a loop for auto-reconnection.
        """
        if self._is_connected and mt5.terminal_info():
            print("Already connected to MT5.")
            return

        print("Connecting to MT5 with login...")
        if not self.login:
            raise ValueError("MT5 login ID is not set.")

        if not mt5.initialize(login=self.login, password=self.password, server=self.server):
            raise ConnectionError(f"MT5 initialize() failed, error code = {mt5.last_error()}")
        
        terminal_info = mt5.terminal_info()
        if not terminal_info:
            raise ConnectionError("Failed to get terminal info. MT5 might not be running.")
            
        print(f"Connected to MT5 build {terminal_info.build}")
        self._is_connected = True

    def _ensure_connection(self):
        """Internal method to check connection and reconnect if needed."""
        if not self._is_connected or not mt5.terminal_info():
            print("MT5 connection lost. Attempting to reconnect...")
            self._is_connected = False
            self.connect()

    def disconnect(self) -> None:
        """Shuts down the connection to the MT5 terminal."""
        if not self._is_connected:
            return
        print("Disconnecting from MT5.")
        mt5.shutdown()
        self._is_connected = False

    def get_live_price(self, symbol: str) -> float:
        """Fetches the current ask price for a given symbol."""
        self._ensure_connection()
        tick = mt5.symbol_info_tick(symbol)
        if tick:
            return tick.ask
        raise ValueError(f"Could not fetch live price for {symbol}")

    def place_order(self, symbol: str, side: str, volume: float) -> Dict[str, Any]:
        """Places a new trade order after passing a safety check."""
        self._ensure_connection()
        
        # Perform safety check before placing the order
        try:
            self.safety_guard.pre_trade_check(self)
        except RiskLimitExceeded as e:
            print(f"Trade blocked by SafetyGuard: {e}")
            raise  # Re-raise the exception to be handled by the caller

        order_type = mt5.ORDER_TYPE_BUY if side.lower() == 'buy' else mt5.ORDER_TYPE_SELL
        price = mt5.symbol_info_tick(symbol).ask if order_type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(symbol).bid

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "deviation": 20,
            "magic": 12345,
            "comment": "Python Script Order",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            error_code = mt5.last_error()
            raise ConnectionError(f"Order placement failed. Code: {result.retcode if result else 'N/A'}, Last Error: {error_code}")

        return {'ticket_id': result.order, 'price': result.price, 'volume': result.volume}

    def close_trade(self, ticket_id: Any) -> bool:
        """Closes a trade by creating an opposing order for the given position ticket."""
        self._ensure_connection()
        
        position = mt5.positions_get(ticket=int(ticket_id))
        if not position:
            raise ValueError(f"Position with ticket ID {ticket_id} not found.")
        
        position = position[0] # positions_get returns a tuple
        symbol = position.symbol
        volume = position.volume
        order_type = mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
        price = mt5.symbol_info_tick(symbol).bid if order_type == mt5.ORDER_TYPE_SELL else mt5.symbol_info_tick(symbol).ask

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "position": position.ticket,
            "price": price,
            "deviation": 20,
            "magic": 12345,
            "comment": "Python Script Close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        return result is not None and result.retcode == mt5.TRADE_RETCODE_DONE

    def get_account_net_worth(self) -> float:
        """Retrieves the total net worth (equity) of the MT5 account."""
        self._ensure_connection()
        info = mt5.account_info()
        return info.equity if info else 0.0
