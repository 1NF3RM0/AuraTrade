
import uvicorn
from fastapi import FastAPI
from backend.api.bot_control_routes import router as bot_control_router
from backend.api.settings_routes import router as settings_router
from backend.database.session import create_db_and_tables

# Create the main FastAPI application instance
app = FastAPI(
    title="AuraTrade API",
    description="API for managing and monitoring the AuraTrade bot.",
    version="1.0.0"
)

@app.on_event("startup")
def on_startup():
    """Create database tables on startup."""
    create_db_and_tables()

# Include the API routers
app.include_router(bot_control_router)
app.include_router(settings_router)

@app.get("/", tags=["Root"])
async def read_root():
    """A simple endpoint to confirm the API is running."""
    return {"message": "Welcome to the AuraTrade API. Visit /docs for documentation."}

if __name__ == "__main__":
    # This allows running the app directly for development
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
