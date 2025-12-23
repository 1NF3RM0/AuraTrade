
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional

from backend.database.session import get_db
from backend.database.models import BotSettings
from backend.utils.encryption import encrypt_data, decrypt_data

router = APIRouter(
    prefix="/settings",
    tags=["Settings"],
)

# --- Pydantic Schemas ---

class SettingsBase(BaseModel):
    mt5_server: Optional[str] = None
    risk_percent: Optional[float] = Field(default=2.0, gt=0, le=100)
    max_daily_loss: Optional[float] = Field(default=5.0, gt=0, le=100)
    strategy_mode: Optional[str] = 'SAFE'

class SettingsUpdate(SettingsBase):
    # These fields are optional on update
    mt5_login: Optional[str] = None
    deriv_token: Optional[str] = None

class SettingsResponse(SettingsBase):
    id: int
    # Masked fields for response
    mt5_login: Optional[str] = Field(default="****", description="Masked for security")
    deriv_token: Optional[str] = Field(default="****", description="Masked for security")

    class Config:
        orm_mode = True

# --- Helper Functions ---

def get_settings(db: Session) -> BotSettings:
    """Retrieve the settings object, creating it if it doesn't exist."""
    settings = db.query(BotSettings).filter(BotSettings.id == 1).first()
    if not settings:
        settings = BotSettings(id=1)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings

# --- API Endpoints ---

@router.get("/", response_model=SettingsResponse)
def read_settings(db: Session = Depends(get_db)):
    """
    Retrieve the current bot settings. Sensitive fields are masked.
    """
    settings = get_settings(db)
    return settings

@router.post("/", response_model=SettingsResponse)
def update_settings(settings_update: SettingsUpdate, db: Session = Depends(get_db)):
    """
    Update the bot's configuration settings.
    Sensitive fields are encrypted before being saved.
    """
    db_settings = get_settings(db)

    update_data = settings_update.dict(exclude_unset=True)
    
    for key, value in update_data.items():
        if key == 'mt5_login' and value:
            setattr(db_settings, key, encrypt_data(value))
        elif key == 'deriv_token' and value:
            setattr(db_settings, key, encrypt_data(value))
        else:
            setattr(db_settings, key, value)
            
    db.commit()
    db.refresh(db_settings)
    
    return db_settings
