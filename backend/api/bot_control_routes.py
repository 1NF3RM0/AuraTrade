
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException

from backend.engine.manager import TradeManager

# --- Singleton Instances ---
# Create a single instance of the TradeManager to be used across the application
trade_manager = TradeManager()

class ConnectionManager:
    """Manages active WebSocket connections."""
    def __init__(self):
        self.active_connections = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

ws_manager = ConnectionManager()
router = APIRouter(
    prefix="/bot",
    tags=["Bot Control"],
)

# --- API Endpoints ---

@router.post("/start")
async def start_bot():
    """
    Checks credentials, connects to the broker, and starts the trading bot's engine.
    Returns an error if the connection fails.
    """
    if trade_manager.bot_running:
        raise HTTPException(status_code=400, detail="Bot is already running.")
    
    try:
        # The start_engine call is now awaited and will raise exceptions on failure
        await trade_manager.start_engine(ws_manager)
        return {"message": "Bot engine started successfully."}
    except (ConnectionError, ValueError) as e:
        # Catch connection or configuration errors and return a specific error message
        raise HTTPException(status_code=400, detail=f"Invalid API Credentials or connection failed: {e}")
    except Exception as e:
        # Catch any other unexpected errors during startup
        raise HTTPException(status_code=500, detail=f"An unexpected error occurred: {e}")


@router.post("/stop")
async def stop_bot():
    """Stops the trading bot's engine."""
    if not trade_manager.bot_running:
        raise HTTPException(status_code=400, detail="Bot is not running.")
    
    await trade_manager.stop_engine()
    
    return {"message": "Bot engine stopping..."}

@router.websocket("/ws/dashboard")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time dashboard updates."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # This loop just keeps the connection alive.
            # The TradeManager's loop is responsible for broadcasting.
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
        print("Client disconnected from WebSocket.")
