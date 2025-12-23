
from backend.config import config
from backend.brokers.base import BrokerClient
from backend.brokers.mt5_adapter import MT5Client
from backend.brokers.deriv_adapter import DerivClient
from backend.brokers.paper_client import PaperClient

def get_broker_client(broker_name: str = 'mt5') -> BrokerClient:
    """
    Factory function to get the appropriate broker client based on the application's trading mode.

    This function reads the TRADING_MODE from the global config.
    - If 'PAPER', it returns a PaperClient for simulated trading.
    - If 'LIVE', it returns a real broker client based on the broker_name.

    Args:
        broker_name (str): The name of the live broker to use ('mt5' or 'deriv').
                           This is ignored if TRADING_MODE is 'PAPER'.

    Returns:
        BrokerClient: An instance of the appropriate broker client.
    
    Raises:
        ValueError: If an unsupported live broker name is provided.
    """
    if config.TRADING_MODE == 'PAPER':
        print("Factory: Returning PaperClient for simulated trading.")
        return PaperClient()
    
    elif config.TRADING_MODE == 'LIVE':
        print(f"Factory: Returning LIVE client for broker '{broker_name}'.")
        if broker_name.lower() == 'mt5':
            return MT5Client()
        elif broker_name.lower() == 'deriv':
            return DerivClient()
        else:
            raise ValueError(f"Unsupported live broker: '{broker_name}'. Choose 'mt5' or 'deriv'.")
            
    else:
        # This case should ideally be caught by the check in config.py,
        # but it's here as a fallback.
        raise ValueError(f"Invalid TRADING_MODE in config: '{config.TRADING_MODE}'")

# Example of how to use the factory
if __name__ == '__main__':
    # To test, you can set the environment variable before running this script
    # export TRADING_MODE=LIVE
    # export TRADING_MODE=PAPER
    
    print(f"Requesting client in {config.TRADING_MODE} mode...")
    
    # The application code would just call get_broker_client()
    client = get_broker_client(broker_name='mt5')
    
    print(f"Client received: {client.__class__.__name__}")
    
    # You can then use the client without knowing if it's live or paper
    client.connect()
    price = client.get_live_price("EURUSD")
    print(f"EURUSD price: {price}")
    client.disconnect()
