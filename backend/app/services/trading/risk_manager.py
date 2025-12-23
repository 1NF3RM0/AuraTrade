
from datetime import datetime, timezone
from typing import List, Dict, Any

from backend.app.services.trading.execution import ExecutionEngine

class RiskManager:
    """
    A circuit breaker for the trading bot to enforce critical risk rules.
    This class runs independently of the AI's logic.
    """
    def __init__(
        self,
        execution_engine: ExecutionEngine,
        max_daily_loss_pct: float = 0.02,
        max_trade_drawdown_pct: float = 0.50,
    ):
        """
        Initializes the RiskManager.

        Args:
            execution_engine (ExecutionEngine): The engine to interact with the broker.
            max_daily_loss_pct (float): The maximum percentage of the account that can be lost in a day.
            max_trade_drawdown_pct (float): The maximum percentage a single trade can lose before being closed.
        """
        if not 0 < max_daily_loss_pct < 1:
            raise ValueError("max_daily_loss_pct must be between 0 and 1.")
        if not 0 < max_trade_drawdown_pct < 1:
            raise ValueError("max_trade_drawdown_pct must be between 0 and 1.")

        self.execution_engine = execution_engine
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_trade_drawdown_pct = max_trade_drawdown_pct

        self.trading_blocked: bool = False
        self.daily_start_balance: float = 0.0
        self.last_check_date = datetime.now(timezone.utc).date()

        self._initialize_daily_balance()

    def _initialize_daily_balance(self):
        """Sets the starting balance for the day."""
        try:
            self.daily_start_balance = self._get_account_net_worth()
            print(f"Risk Manager initialized for the day with balance: {self.daily_start_balance:.2f}")
        except Exception as e:
            print(f"Error initializing daily balance: {e}")
            self.daily_start_balance = self.execution_engine.get_balance()

    def _get_account_net_worth(self) -> float:
        """
        Calculates the total net worth (balance + unrealized PnL).
        NOTE: This is a conceptual method. The ExecutionEngine needs to be
        extended to provide this functionality.
        """
        # This method would need to be implemented in the ExecutionEngine
        # It should return balance + sum of PnL of all open positions.
        # For now, we'll use the balance as a proxy.
        return self.execution_engine.get_balance()

    def check_and_enforce_rules(self):
        """
        The main method to be called periodically to check all risk rules.
        """
        self._check_daily_reset()
        if not self.trading_blocked:
            self._check_daily_loss()
        
        self._check_open_positions_drawdown()

    def _check_daily_reset(self):
        """Resets the daily loss limit at the start of a new UTC day."""
        current_date = datetime.now(timezone.utc).date()
        if current_date != self.last_check_date:
            print("New day detected. Resetting daily risk limits.")
            self.last_check_date = current_date
            self.trading_blocked = False
            self._initialize_daily_balance()

    def _check_daily_loss(self):
        """
        Checks if the max daily loss has been exceeded.
        If so, blocks all new trades.
        """
        if self.daily_start_balance == 0:
            return # Cannot calculate loss if starting balance is zero

        current_net_worth = self._get_account_net_worth()
        loss_pct = (self.daily_start_balance - current_net_worth) / self.daily_start_balance

        if loss_pct >= self.max_daily_loss_pct:
            self.trading_blocked = True
            print(f"CRITICAL: Max daily loss of {self.max_daily_loss_pct:.2%} exceeded. "
                  f"Current loss: {loss_pct:.2%}. Blocking all new trades for today.")

    def _check_open_positions_drawdown(self):
        """
        Checks each open position for a flash crash ('kill switch').
        Closes any position that has lost more than the configured threshold.
        """
        try:
            # NOTE: get_open_positions is a conceptual method that needs to be
            # implemented in the ExecutionEngine.
            # It should return a list of dicts, e.g.:
            # [{'id': '...', 'symbol': '...', 'entry_price': ..., 'current_price': ..., 'type': 'buy'/'sell'}]
            open_positions = self.execution_engine.get_open_positions()
        except (NotImplementedError, AttributeError):
            # Silently pass if the execution engine doesn't support this yet
            return
        except Exception as e:
            print(f"Error getting open positions for risk check: {e}")
            return

        for pos in open_positions:
            drawdown = 0.0
            entry_price = pos.get('entry_price', 0)
            current_price = pos.get('current_price', 0)

            if entry_price == 0: continue

            if pos.get('type') == 'buy':
                drawdown = (entry_price - current_price) / entry_price
            elif pos.get('type') == 'sell':
                drawdown = (current_price - entry_price) / entry_price

            if drawdown >= self.max_trade_drawdown_pct:
                print(f"KILL SWITCH: Position {pos.get('id')} for {pos.get('symbol')} "
                      f"exceeded max drawdown of {self.max_trade_drawdown_pct:.2%}. "
                      f"Closing immediately.")
                self.execution_engine.close_position(position_id=pos.get('id'))

    def is_trade_allowed(self) -> bool:
        """
        A simple check to see if new trades are permitted.
        The main trading loop should call this before placing a trade.
        """
        if self.trading_blocked:
            print("Trade blocked by Risk Manager due to max daily loss.")
            return False
        return True

if __name__ == '__main__':
    # This is a conceptual example, as ExecutionEngine cannot be fully mocked here.
    class MockExecutionEngine(ExecutionEngine):
        def get_balance(self): return 9800.0 # Simulate a loss
        def get_open_positions(self):
            # Simulate a position that has crashed
            return [{
                'id': '12345', 'symbol': 'EURUSD', 'entry_price': 1.2,
                'current_price': 0.5, 'type': 'buy'
            }]
        def close_position(self, position_id):
            print(f"Mock closing position {position_id}")

    mock_engine = MockExecutionEngine()
    mock_engine.daily_start_balance = 10000.0 # Manually set for example

    risk_manager = RiskManager(mock_engine, max_daily_loss_pct=0.01, max_trade_drawdown_pct=0.5)
    
    print(f"Is trade allowed initially? {risk_manager.is_trade_allowed()}")
    
    # Run checks
    risk_manager.check_and_enforce_rules()
    
    print(f"Is trade allowed after checks? {risk_manager.is_trade_allowed()}")
