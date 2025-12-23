
from sqlalchemy import Column, Integer, String, Float
from backend.database.session import Base

class BotSettings(Base):
    """
    SQLAlchemy model to store the bot's configuration settings in the database.
    """
    __tablename__ = "bot_settings"

    id = Column(Integer, primary_key=True, index=True)
    
    # Encrypted fields
    mt5_login = Column(String, nullable=True)
    deriv_token = Column(String, nullable=True)
    
    # Non-encrypted fields
    mt5_server = Column(String, nullable=True)
    risk_percent = Column(Float, default=2.0)
    max_daily_loss = Column(Float, default=5.0)
    strategy_mode = Column(String, default='SAFE') # 'AGGRESSIVE' or 'SAFE'

    def __repr__(self):
        return f"<BotSettings(id={self.id}, strategy='{self.strategy_mode}')>"
