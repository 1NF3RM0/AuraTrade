
from abc import ABC, abstractmethod
from typing import Dict, Any

class BrokerClient(ABC):
    """
    An abstract base class defining the unified interface for all broker clients.
    This ensures that any broker adapter can be used interchangeably by the application.
    """

    @abstractmethod
    def connect(self) -> None:
        """
        Establishes a connection to the broker.
        Must handle authentication and prepare the client for trading.
        """
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """
        Gracefully disconnects from the broker.
        """
        pass

    @abstractmethod
    def get_live_price(self, symbol: str) -> float:
        """
        Fetches the current market price for a given symbol.

        Args:
            symbol (str): The trading symbol (e.g., 'EURUSD').

        Returns:
            float: The current market price (e.g., ask price for buying).
        """
        pass

    @abstractmethod
    def place_order(self, symbol: str, side: str, volume: float) -> Dict[str, Any]:
        """
        Places a new trade order.

        Args:
            symbol (str): The trading symbol.
            side (str): The order side ('buy' or 'sell').
            volume (float): The volume of the trade (e.g., lot size).

        Returns:
            Dict[str, Any]: A dictionary containing the result of the order placement,
                            including a 'ticket_id'.
        """
        pass

    @abstractmethod
    def close_trade(self, ticket_id: Any) -> bool:
        """
        Closes an existing trade.

        Args:
            ticket_id (Any): The unique identifier for the trade to be closed.

        Returns:
            bool: True if the trade was closed successfully, False otherwise.
        """
        pass

    @abstractmethod
    def get_account_net_worth(self) -> float:
        """
        Retrieves the total net worth of the account (balance + unrealized PnL).
        This is crucial for risk management.

        Returns:
            float: The account's current net worth.
        """
        pass
