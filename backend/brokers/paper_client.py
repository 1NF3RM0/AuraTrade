
import json
import os
from datetime import datetime
from typing import Dict, Any, List
import uuid
import random

from backend.brokers.base import BrokerClient

class PaperClient(BrokerClient):
    """
    A paper trading client that simulates a real broker for testing purposes.
    It implements the BrokerClient interface and logs all trades to a JSON file.
    """
    def __init__(self, initial_balance: float = 10000.0, slippage_pct: float = 0.0005):
        self.balance = initial_balance
        self.slippage_pct = slippage_pct
        self.positions: Dict[str, Dict] = {}
        self.journal_file = 'paper_trades.json'
        self._initialize_journal()

    def _initialize_journal(self):
        """Creates the JSON log file with an empty list if it doesn't exist."""
        if not os.path.exists(self.journal_file):
            with open(self.journal_file, 'w') as f:
                json.dump([], f)

    def connect(self) -> None:
        """Simulates connecting to the broker."""
        print("Paper trading client connected.")

    def disconnect(self) -> None:
        """Simulates disconnecting from the broker."""
        print("Paper trading client disconnected.")

    def get_live_price(self, symbol: str) -> float:
        """
        Simulates fetching a live price. In a real paper trading setup,
        this might connect to a live data feed. For this simulation,
        we return a random price.
        """
        return 1.12345 + random.uniform(-0.01, 0.01)

    def place_order(self, symbol: str, side: str, volume: float) -> Dict[str, Any]:
        """
        Simulates placing an order, including slippage, and logs it.
        The 'live price' is fetched internally for the simulation.
        """
        live_price = self.get_live_price(symbol)
        slippage = live_price * self.slippage_pct * random.uniform(-1, 1)
        execution_price = live_price + slippage
        
        position_id = str(uuid.uuid4())
        action_str = side.lower()

        if action_str not in ['buy', 'sell']:
            raise ValueError("Side must be 'buy' or 'sell'.")

        new_position = {
            'ticket_id': position_id,
            'symbol': symbol,
            'side': action_str,
            'volume': volume,
            'entry_price': execution_price,
            'timestamp': datetime.now().isoformat()
        }
        self.positions[position_id] = new_position
        self._log_trade(new_position)
        
        print(f"PAPER TRADE: Opened {action_str.upper()} position {position_id} for {volume} {symbol} @ {execution_price:.5f}")
        return new_position

    def close_trade(self, ticket_id: Any) -> bool:
        """Simulates closing a trade and calculates imaginary PnL."""
        if ticket_id not in self.positions:
            print(f"PAPER TRADE ERROR: Position with ticket ID {ticket_id} not found.")
            return False

        position_to_close = self.positions.pop(ticket_id)
        live_price = self.get_live_price(position_to_close['symbol'])
        
        pnl = 0.0
        if position_to_close['side'] == 'buy':
            pnl = (live_price - position_to_close['entry_price']) * position_to_close['volume']
        else: # sell
            pnl = (position_to_close['entry_price'] - live_price) * position_to_close['volume']
            
        self.balance += pnl
        
        closing_trade_log = {
            'type': 'close',
            'closed_ticket_id': ticket_id,
            'pnl': pnl,
            'exit_price': live_price,
            'new_balance': self.balance,
            'timestamp': datetime.now().isoformat()
        }
        self._log_trade(closing_trade_log)
        
        print(f"PAPER TRADE: Closed position {ticket_id}. PnL: {pnl:.2f}. New Balance: {self.balance:.2f}")
        return True

    def get_account_net_worth(self) -> float:
        """Calculates the total net worth including unrealized PnL."""
        unrealized_pnl = 0.0
        for pos in self.positions.values():
            live_price = self.get_live_price(pos['symbol'])
            if pos['side'] == 'buy':
                unrealized_pnl += (live_price - pos['entry_price']) * pos['volume']
            else:
                unrealized_pnl += (pos['entry_price'] - live_price) * pos['volume']
        return self.balance + unrealized_pnl

    def _log_trade(self, trade_data: dict):
        """Logs a trade event to the JSON file."""
        with open(self.journal_file, 'r+') as f:
            log_content = json.load(f)
            log_content.append(trade_data)
            f.seek(0)
            json.dump(log_content, f, indent=4)
