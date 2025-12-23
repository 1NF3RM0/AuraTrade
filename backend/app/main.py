import asyncio
import json
import random
from typing import List

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from stable_baselines3 import PPO

from backend.app.services.trading.execution import ExecutionEngine

# --- Application Setup ---
app = FastAPI(
    title="Vanguard-Flow",
    version="0.1.0",
    description="A self-learning trading bot web application.",
)

# --- Global State Management ---
class BotState:
    def __init__(self):
        self.is_running: bool = False
        self.model: PPO | None = None
        self.execution_engine: ExecutionEngine | None = None
        self.trading_task: asyncio.Task | None = None
        self.profit_loss: float = 0.0
        self.open_positions: List[str] = []

bot_state = BotState()

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

# --- Lifecycle Events ---
@app.on_event("startup")
def startup_event():
    """
    On application startup, load the ML model and initialize the execution engine.
    """
    print("Application startup: Loading resources...")
    try:
        bot_state.model = PPO.load("./adaptive_model.zip")
        print("Successfully loaded 'adaptive_model.zip'.")
    except FileNotFoundError:
        print("Warning: 'adaptive_model.zip' not found. The bot cannot make predictions.")
    
    # Initialize the execution engine (e.g., for MetaTrader 5)
    # In a real app, you might choose the broker based on config.
    try:
        bot_state.execution_engine = ExecutionEngine(broker='metatrader5')
        bot_state.execution_engine.connect()
        print("Execution engine connected.")
    except Exception as e:
        print(f"Error connecting execution engine: {e}")

@app.on_event("shutdown")
def shutdown_event():
    """On application shutdown, ensure the trading loop is stopped."""
    if bot_state.is_running and bot_state.trading_task:
        bot_state.is_running = False
        bot_state.trading_task.cancel()
    print("Application shutdown.")

# --- Trading Loop ---
async def run_trading_loop():
    """
    The main loop where the bot fetches data, predicts, and trades.
    """
    print("Trading loop started.")
    while bot_state.is_running:
        try:
            # 1. Fetch Live Data & Construct Observation
            # This is a placeholder. In a real system, you'd get live data
            # from the broker's websocket or API.
            # The observation must match the shape expected by the model.
            # Shape from TradingEnv: (window_size, num_features + 2)
            # We assume window_size=60, num_features=12 from environment.py
            dummy_observation = np.random.rand(1, 60, 14)

            # 2. Predict Action and Confidence
            if bot_state.model:
                action, _ = bot_state.model.predict(dummy_observation, deterministic=True)
                
                # Get action probabilities to use as a confidence score
                action_probs = bot_state.model.policy.predict(dummy_observation, deterministic=False)[1]
                confidence = float(np.max(action_probs))
                action = int(action[0])
            else:
                action, confidence = 0, 0.0 # Default to HOLD if no model

            # 3. Execute Trade
            if bot_state.execution_engine:
                # In a real app, symbol and lot size would be managed dynamically
                symbol = "EURUSD"
                lot_size = 0.01
                bot_state.execution_engine.execute_trade(symbol, action, lot_size)

            # 4. Stream Data to Frontend
            # Placeholder for real-time candle data
            live_candle = {
                "time": asyncio.get_event_loop().time(),
                "open": 1.1 + random.uniform(-0.001, 0.001),
                "high": 1.101, "low": 1.099, "close": 1.1005
            }
            
            stream_data = {
                "candle": live_candle,
                "action": action,
                "confidence": confidence,
            }
            await manager.broadcast(json.dumps(stream_data))

            # Wait for the next interval
            await asyncio.sleep(10) # Check every 10 seconds

        except asyncio.CancelledError:
            print("Trading loop cancelled.")
            break
        except Exception as e:
            print(f"Error in trading loop: {e}")
            await asyncio.sleep(10) # Wait before retrying

    print("Trading loop stopped.")

# --- API Endpoints ---
@app.get("/")
def read_root():
    return {"message": "Welcome to Vanguard-Flow. The bot is waiting for instructions."}

@app.get("/status")
def get_status():
    """Returns the current status of the trading bot."""
    return {
        "is_running": bot_state.is_running,
        "profit_loss": bot_state.profit_loss,
        "open_positions": bot_state.open_positions,
    }

@app.post("/start_bot")
async def start_bot():
    """Starts the trading bot's main loop."""
    if not bot_state.is_running:
        bot_state.is_running = True
        bot_state.trading_task = asyncio.create_task(run_trading_loop())
        return {"message": "Trading bot started successfully."}
    return {"message": "Bot is already running."}

@app.post("/stop_bot")
async def stop_bot():
    """Stops the trading bot's main loop."""
    if bot_state.is_running and bot_state.trading_task:
        bot_state.is_running = False
        bot_state.trading_task.cancel()
        bot_state.trading_task = None
        return {"message": "Trading bot stopped."}
    return {"message": "Bot is not currently running."}

@app.websocket("/ws/stream")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for streaming live trading data to the frontend."""
    await manager.connect(websocket)
    try:
        while True:
            # The server will push data; this loop just keeps the connection open
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
        print("Client disconnected from WebSocket.")