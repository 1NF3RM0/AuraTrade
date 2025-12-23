
import os
import asyncio
from typing import Dict, Any

from deriv_api import DerivAPI

from backend.brokers.base import BrokerClient
from backend.brokers.safety import SafetyGuard, RiskLimitExceeded

class DerivClient(BrokerClient):
    """
    A broker client adapter for the Deriv API using websockets.
    This client is asynchronous and manages its own event loop for API calls.
    """
    def __init__(self, api_token: str = None):
        self.app_id = os.getenv("DERIV_APP_ID")
        self.api_token = api_token or os.getenv("DERIV_API_TOKEN")
        self.safety_guard = SafetyGuard(daily_loss_limit_pct=0.02)
        self.api: DerivAPI | None = None

    def connect(self) -> None:
        """Establishes a connection to the Deriv API."""
        if self.api and self.api.api.connected:
            print("Already connected to Deriv.")
            return
        
        if not self.api_token:
            raise ValueError("Deriv API token is not set.")
            
        print("Connecting to Deriv API...")
        try:
            # Since the base class is sync, we run the async connection here
            self.api = asyncio.run(self._async_connect())
            print("Deriv API connection successful.")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Deriv API: {e}")

    async def _async_connect(self):
        """Asynchronous connection logic."""
        api = DerivAPI(app_id=self.app_id)
        await api.authorize(self.api_token)
        return api

    def disconnect(self) -> None:
        """Disconnects from the Deriv API."""
        if self.api and self.api.api.connected:
            print("Disconnecting from Deriv API.")
            asyncio.run(self.api.disconnect())
        self.api = None

    def get_live_price(self, symbol: str) -> float:
        """Fetches the latest price for a symbol."""
        if not self.api:
            raise ConnectionError("Not connected to Deriv API.")
        
        # Run the async get price method
        return asyncio.run(self._async_get_live_price(symbol))

    async def _async_get_live_price(self, symbol: str) -> float:
        """Async implementation for fetching price."""
        # This gets a history of 1 tick; we just need the price.
        response = await self.api.ticks_history({'ticks_history': symbol, 'end': 'latest', 'count': 1})
        if response.get('history', {}).get('prices'):
            return response['history']['prices'][0]
        raise ValueError(f"Could not fetch live price for {symbol}")

    def place_order(self, symbol: str, side: str, volume: float) -> Dict[str, Any]:
        """Places a new trade order after a safety check."""
        if not self.api:
            raise ConnectionError("Not connected to Deriv API.")
            
        # Perform safety check
        try:
            self.safety_guard.pre_trade_check(self)
        except RiskLimitExceeded as e:
            print(f"Trade blocked by SafetyGuard: {e}")
            raise

        # Run the async place order method
        return asyncio.run(self._async_place_order(symbol, side, volume))

    async def _async_place_order(self, symbol: str, side: str, volume: float) -> Dict[str, Any]:
        """Async implementation for placing an order."""
        contract_type = 'CALL' if side.lower() == 'buy' else 'PUT'
        
        # Note: Deriv API has many contract types. This is a basic example for a
        # simple Rise/Fall contract with a 5-tick duration.
        proposal = await self.api.buy({
            'buy': '1', # This is a proposal call
            'price': volume, # In Deriv, 'volume' is the stake
            'parameters': {
                'amount': volume,
                'basis': 'stake',
                'contract_type': contract_type,
                'currency': 'USD',
                'duration': 5,
                'duration_unit': 't',
                'symbol': symbol,
            }
        })
        
        if proposal.get('error'):
            raise ConnectionError(f"Order placement failed: {proposal['error']['message']}")

        buy_response = proposal['buy']
        return {
            'ticket_id': buy_response['contract_id'],
            'price': buy_response['buy_price'],
            'volume': volume
        }

    def close_trade(self, ticket_id: Any) -> bool:
        """Sells a contract before it expires (if possible)."""
        if not self.api:
            raise ConnectionError("Not connected to Deriv API.")
        
        return asyncio.run(self._async_close_trade(ticket_id))

    async def _async_close_trade(self, ticket_id: Any) -> bool:
        """Async implementation for closing a trade."""
        # Deriv allows selling contracts before expiry for a different price.
        response = await self.api.sell({'sell': ticket_id, 'price': 0}) # Price 0 to sell at market
        if response.get('error'):
            print(f"Failed to close trade {ticket_id}: {response['error']['message']}")
            return False
        return True

    def get_account_net_worth(self) -> float:
        """Retrieves the total account balance."""
        if not self.api:
            raise ConnectionError("Not connected to Deriv API.")
        
        return asyncio.run(self._async_get_account_net_worth())

    async def _async_get_account_net_worth(self) -> float:
        """Async implementation for getting balance."""
        # Deriv's 'balance' typically includes unrealized PnL for open positions.
        response = await self.api.balance()
        if response.get('error'):
            raise ConnectionError(f"Could not get account balance: {response['error']['message']}")
        return response['balance']['balance']
