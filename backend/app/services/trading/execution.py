
import os
import time
import asyncio
from functools import wraps
from typing import Dict, Any, Optional

import MetaTrader5 as mt5
from deriv_api import DerivAPI

def retry_connection(attempts: int = 3, delay: int = 5):
    """
    A decorator to automatically retry a function call if it fails.

    Args:
        attempts (int): The number of times to retry.
        delay (int): The number of seconds to wait between retries.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    print(f"Connection attempt {attempt} failed: {e}. Retrying in {delay}s...")
                    time.sleep(delay)
            raise ConnectionError(f"Failed to connect after {attempts} attempts.")
        return wrapper
    return decorator

class ExecutionEngine:
    """
    Handles the connection and trade execution for different brokers.
    """
    def __init__(self, broker: str = 'metatrader5'):
        """
        Initializes the ExecutionEngine.

        Args:
            broker (str): The active broker ('metatrader5' or 'deriv').
        """
        if broker not in ['metatrader5', 'deriv']:
            raise ValueError("Broker must be either 'metatrader5' or 'deriv'.")
        
        self.broker = broker
        self.mt5_login = int(os.getenv("MT5_LOGIN", 0))
        self.mt5_password = os.getenv("MT5_PASSWORD", "")
        self.mt5_server = os.getenv("MT5_SERVER", "")
        self.deriv_app_id = os.getenv("DERIV_APP_ID", "")
        
        self.connection: Optional[Any] = None

    @retry_connection()
    def connect(self):
        """Establishes a connection to the specified broker."""
        print(f"Connecting to {self.broker}...")
        if self.broker == 'metatrader5':
            if not mt5.initialize(login=self.mt5_login, password=self.mt5_password, server=self.mt5_server):
                raise ConnectionError(f"MT5 initialize() failed, error code = {mt5.last_error()}")
            self.connection = mt5
            print("MetaTrader 5 connection successful.")
        elif self.broker == 'deriv':
            # DerivAPI is async, so we need to handle the event loop.
            loop = asyncio.get_event_loop()
            if loop.is_running():
                self.connection = loop.run_until_complete(self._async_deriv_connect())
            else:
                self.connection = asyncio.run(self._async_deriv_connect())
            print("Deriv API connection successful.")

    async def _async_deriv_connect(self):
        api = DerivAPI(app_id=self.deriv_app_id)
        await api.authorize(os.getenv("DERIV_API_TOKEN"))
        return api

    def get_balance(self) -> float:
        """Retrieves the account balance."""
        if not self.connection:
            raise ConnectionError("Not connected to any broker.")
        
        if self.broker == 'metatrader5':
            account_info = self.connection.account_info()
            return account_info.balance if account_info else 0.0
        elif self.broker == 'deriv':
            # This is an async call, handle with asyncio
            balance_response = asyncio.run(self.connection.balance())
            return balance_response['balance']['balance']

    def execute_trade(self, symbol: str, action: int, lot_size: float) -> bool:
        """
        Executes a trade based on the agent's action.

        Args:
            symbol (str): The symbol to trade.
            action (int): The agent's action (0: Hold, 1: Buy, 2: Sell).
            lot_size (float): The volume of the trade.

        Returns:
            bool: True if the trade was successful, False otherwise.
        """
        if action == 0: # Hold
            print("Action is HOLD. No trade executed.")
            return True

        order_request = self._map_action_to_broker_call(symbol, action, lot_size)
        if not order_request:
            return False

        print(f"Executing trade: {order_request}")
        if self.broker == 'metatrader5':
            result = self.connection.order_send(order_request)
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                print(f"MT5 order_send failed, retcode={result.retcode}")
                return False
            print(f"Trade successful: {result.comment}")
            return True
        elif self.broker == 'deriv':
            # Deriv execution is async
            asyncio.run(self.connection.buy(**order_request))
            # Note: Deriv buy call doesn't return immediate success,
            # need to subscribe to transactions to confirm.
            # For this example, we assume it's successful if no exception is raised.
            print("Deriv trade request sent.")
            return True
        return False

    def close_position(self, symbol: str) -> bool:
        """
        Closes the first open position found for a given symbol.
        Note: This is a simplified implementation.
        """
        if self.broker == 'metatrader5':
            positions = self.connection.positions_get(symbol=symbol)
            if not positions:
                print(f"No open positions for {symbol}.")
                return False
            
            position = positions[0]
            order_type = mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": position.volume,
                "type": order_type,
                "position": position.ticket,
                "price": self.connection.symbol_info_tick(symbol).bid if order_type == mt5.ORDER_TYPE_SELL else self.connection.symbol_info_tick(symbol).ask,
                "deviation": 20,
                "magic": 100,
                "comment": "Close Position",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            result = self.connection.order_send(request)
            return result.retcode == mt5.TRADE_RETCODE_DONE
        
        elif self.broker == 'deriv':
            # Deriv requires a contract_id to sell. This needs a more complex state management system
            # to track open contract IDs.
            print("Deriv 'close_position' requires contract_id and is not implemented in this example.")
            return False
        return False

    def _map_action_to_broker_call(self, symbol: str, action: int, lot_size: float) -> Optional[Dict[str, Any]]:
        """Maps the RL agent's action to a broker-specific order dictionary."""
        if self.broker == 'metatrader5':
            price = self.connection.symbol_info_tick(symbol)
            if not price:
                print(f"Could not get price for {symbol}")
                return None
            
            order_type = None
            trade_price = 0.0
            if action == 1: # Buy
                order_type = mt5.ORDER_TYPE_BUY
                trade_price = price.ask
            elif action == 2: # Sell
                order_type = mt5.ORDER_TYPE_SELL
                trade_price = price.bid
            
            if order_type is None: return None

            return {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": lot_size,
                "type": order_type,
                "price": trade_price,
                "deviation": 20,
                "magic": 100,
                "comment": "Vanguard-Flow Trade",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
        elif self.broker == 'deriv':
            # Deriv's 'buy' call is simpler but requires contract type and duration
            # This is a simplified example for a basic contract.
            if action not in [1, 2]: return None
            
            return {
                "contract_type": 'CALL' if action == 1 else 'PUT',
                "amount": lot_size, # Here lot_size is interpreted as stake
                "symbol": symbol,
                "duration": 5, # e.g., 5 ticks
                "duration_unit": 't',
                "currency": "USD"
            }
        return None

if __name__ == '__main__':
    # Example Usage (requires environment variables to be set)
    
    # --- MetaTrader 5 Example ---
    try:
        mt5_engine = ExecutionEngine(broker='metatrader5')
        mt5_engine.connect()
        balance = mt5_engine.get_balance()
        print(f"MT5 Balance: {balance}")
        # mt5_engine.execute_trade("EURUSD", 1, 0.01) # Example buy
    except (ConnectionError, ValueError) as e:
        print(e)

    # --- Deriv Example ---
    try:
        deriv_engine = ExecutionEngine(broker='deriv')
        deriv_engine.connect()
        balance = deriv_engine.get_balance()
        print(f"Deriv Balance: {balance}")
        # deriv_engine.execute_trade("R_10", 1, 10) # Example buy (10 USD stake)
    except (ConnectionError, ValueError) as e:
        print(e)
