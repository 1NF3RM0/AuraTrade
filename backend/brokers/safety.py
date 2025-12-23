
from datetime import datetime, timezone
from typing import TYPE_CHECKING

# Use TYPE_CHECKING to avoid circular imports at runtime
if TYPE_CHECKING:
    from backend.brokers.base import BrokerClient

class RiskLimitExceeded(Exception):
    """Custom exception raised when a trading risk limit is breached."""
    pass

class SafetyGuard:
    """
    A risk management class that checks for safety rules before executing trades.
    """
    def __init__(self, daily_loss_limit_pct: float = 0.02):
        """
        Initializes the SafetyGuard.

        Args:
            daily_loss_limit_pct (float): The maximum percentage of the account
                                          that can be lost in a single day.
        """
        if not 0 < daily_loss_limit_pct < 1:
            raise ValueError("daily_loss_limit_pct must be a float between 0 and 1.")
            
        self.daily_loss_limit_pct = daily_loss_limit_pct
        self.daily_start_balance: float | None = None
        self.last_check_date = datetime.now(timezone.utc).date()

    def _update_daily_balance(self, client: 'BrokerClient'):
        """Updates the starting balance at the beginning of a new day."""
        current_date = datetime.now(timezone.utc).date()
        if self.daily_start_balance is None or current_date != self.last_check_date:
            self.last_check_date = current_date
            try:
                self.daily_start_balance = client.get_account_net_worth()
                print(f"SafetyGuard: Daily starting balance updated to {self.daily_start_balance:.2f}")
            except Exception as e:
                print(f"Error updating daily balance: {e}")
                self.daily_start_balance = None # Force retry on next check

    def pre_trade_check(self, client: 'BrokerClient'):
        """
        Performs a check before any trade is placed.

        Args:
            client (BrokerClient): The broker client instance to get account info from.

        Raises:
            RiskLimitExceeded: If the daily loss limit has been breached.
        """
        self._update_daily_balance(client)

        if self.daily_start_balance is None:
            # If we can't get the balance, we should probably block trades for safety.
            raise ConnectionError("SafetyGuard cannot verify account balance. Trade blocked.")

        current_net_worth = client.get_account_net_worth()
        daily_loss = (self.daily_start_balance - current_net_worth) / self.daily_start_balance

        if daily_loss >= self.daily_loss_limit_pct:
            raise RiskLimitExceeded(
                f"Daily loss limit of {self.daily_loss_limit_pct:.2%} has been exceeded. "
                f"Current loss: {daily_loss:.2%}. No new trades are allowed today."
            )
        
        print(f"SafetyGuard: Pre-trade check passed. Daily loss at {daily_loss:.4%}")

