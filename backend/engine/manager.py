
import asyncio
import json
import random
from collections import deque
from typing import Deque, List

import numpy as np
from sqlalchemy.orm import Session
from stable_baselines3 import PPO

from backend.brokers.base import BrokerClient
from backend.brokers.factory import get_broker_client
from backend.database.models import BotSettings
from backend.database.session import SessionLocal
from backend.utils.encryption import decrypt_data

class TradeManager:
    """
    Manages the bot's entire lifecycle, state, and main trading loop.
    """
    def __init__(self):
        self.bot_running: bool = False
        self.trade_task: asyncio.Task | None = None
        self.broker: BrokerClient | None = None
        self.model: PPO | None = None
        self.db: Session = SessionLocal()
        
        # Trading state
        self.price_history: Deque[dict] = deque(maxlen=60)
        self.system_status: str = "Idle"
        self.active_trades: List[dict] = []
        self.bot_confidence: float = 0.0
        
        # WebSocket connection manager (to be passed from API layer)
        self.ws_manager = None

    def _load_model(self):
        """Loads the Stable Baselines 3 ML model."""
        try:
            self.model = PPO.load("./adaptive_model.zip")
            print("TradeManager: ML model loaded successfully.")
        except FileNotFoundError:
            self.model = None
            self.system_status = "Error: Model file not found."
            print(f"TradeManager: {self.system_status}")

    def _get_broker_from_settings(self) -> BrokerClient:
        """Fetches settings, decrypts keys, and returns an initialized broker client."""
        settings = self.db.query(BotSettings).filter(BotSettings.id == 1).first()
        if not settings:
            raise ValueError("Bot settings not found in the database.")

        # This logic assumes we are using MT5 for live trading as an example
        # It can be extended to choose the broker dynamically
        if settings.mt5_login:
            login = decrypt_data(settings.mt5_login)
            # In a real app, you'd also fetch and decrypt the password
            # For now, we assume it's stored elsewhere or not needed for the connection
            return get_broker_client(broker_name='mt5', login=int(login), server=settings.mt5_server)
        else:
            # Fallback to paper trading if no live credentials are set
            print("TradeManager: No live credentials found, falling back to Paper Trading.")
            return get_broker_client()


    async def start_engine(self, ws_manager):
        """
        Performs connection checks, and if successful, starts the background trading loop.
        Raises exceptions on failure.
        """
        if self.bot_running:
            print("TradeManager: Bot is already running.")
            return

        self.ws_manager = ws_manager
        self.system_status = "Starting engine: Loading resources..."
        await self._broadcast_status()

        # This block will now raise exceptions on failure
        self._load_model()
        self.broker = self._get_broker_from_settings()
        self.broker.connect() # This will raise ConnectionError on failure
        
        # Perform a simple stability check
        self.broker.get_live_price("EURUSD")
        
        self.system_status = "Connection stable. Starting trade loop."
        print(f"TradeManager: {self.system_status}")

        self.bot_running = True
        self.trade_task = asyncio.create_task(self.run_trading_loop())
        await self._broadcast_status()

    async def stop_engine(self):
        """Stops the trading engine and cleans up resources."""
        if not self.bot_running:
            print("TradeManager: Bot is not running.")
            return

        self.bot_running = False
        if self.trade_task:
            self.trade_task.cancel()
            try:
                await self.trade_task
            except asyncio.CancelledError:
                pass # Expected
        
        if self.broker:
            self.broker.disconnect()

        self.system_status = "Bot stopped."
        print(f"TradeManager: {self.system_status}")
        await self._broadcast_status()

    async def _broadcast_status(self):
        """Helper to broadcast the current system status."""
        if self.ws_manager:
            await self.ws_manager.broadcast(json.dumps({'system_status': self.system_status}))

    async def run_trading_loop(self):
        """The main background task for fetching data, predicting, and trading."""
        while self.bot_running:
            try:
                price = self.broker.get_live_price("EURUSD")
                simulated_candle = {'open': price, 'high': price, 'low': price, 'close': price, 'volume': random.randint(100,1000), 'rsi': random.uniform(30,70), 'macd': random.uniform(-0.1, 0.1)}
                self.price_history.append(simulated_candle)
                
                if self.model and len(self.price_history) == self.price_history.maxlen:
                    obs_data = [list(candle.values()) for candle in self.price_history]
                    obs_data = np.append(obs_data, np.zeros((60,2)), axis=1)
                    observation = np.array([obs_data]).astype(np.float64)

                    action_probs = self.model.policy.predict(observation, deterministic=False)[1]
                    action = np.argmax(action_probs)
                    confidence = np.max(action_probs) * 100
                    self.bot_confidence = confidence

                    if confidence > 80 and action == 1:
                        trade_result = self.broker.place_order("EURUSD", "buy", 0.01)
                        self.active_trades.append(trade_result)
                        self.system_status = f"New BUY order placed: {trade_result.get('ticket_id')}"
                    else:
                        self.system_status = "Running - Monitoring market"
                else:
                    self.system_status = "Awaiting sufficient data..."

                payload = {
                    'current_price': price,
                    'active_trades': self.active_trades,
                    'bot_confidence': self.bot_confidence,
                    'system_status': self.system_status,
                }
                if self.ws_manager:
                    await self.ws_manager.broadcast(json.dumps(payload))

                await asyncio.sleep(1)

            except Exception as e:
                self.system_status = f"Error in trade loop: {e}"
                print(f"TradeManager: {self.system_status}")
                await asyncio.sleep(5)
