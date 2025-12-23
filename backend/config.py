
import os
from typing import Literal

class Config:
    """
    A centralized configuration class for the application.
    It reads settings from environment variables to allow for easy
    configuration between different deployment environments.
    """

    # Define the trading mode: 'LIVE' for real money, 'PAPER' for simulation.
    # This should be set via an environment variable, defaulting to 'PAPER' for safety.
    TRADING_MODE: Literal['LIVE', 'PAPER'] = os.getenv("TRADING_MODE", "PAPER").upper()

    # You can add other configuration settings here, for example:
    # DEFAULT_BROKER: str = os.getenv("DEFAULT_BROKER", "mt5")
    # LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

# Instantiate the config for easy importing
config = Config()

# Perform a check to ensure the mode is valid
if config.TRADING_MODE not in ['LIVE', 'PAPER']:
    raise ValueError(f"Invalid TRADING_MODE: '{config.TRADING_MODE}'. Must be 'LIVE' or 'PAPER'.")

print(f"--- Application running in {config.TRADING_MODE} mode ---")
