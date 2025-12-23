
import os
import logging
import subprocess
from datetime import datetime, timedelta

import pandas as pd
import pandas_ta as ta
import psycopg2
from stable_baselines3 import PPO
from stable_baselines3.common.evaluation import evaluate_policy
from dotenv import load_dotenv

# Assuming the environment and broker client are in these locations
from backend.ml.trading_env import AdaptiveTradingEnv
from backend.brokers.mt5_adapter import MT5Client

# --- Configuration ---
LOG_FILE = 'learning_journal.log'
DB_NAME = os.getenv("POSTGRES_DB")
DB_USER = os.getenv("POSTGRES_USER")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD")
DB_HOST = os.getenv("POSTGRES_HOST", "localhost") # Use 'postgres' if running in Docker network
DB_PORT = os.getenv("POSTGRES_PORT", "5432")

CURRENT_MODEL_PATH = "production_model.zip"
NEW_MODEL_PATH = "production_model_v2.zip"
TRAINING_TIMESTEPS = 10_000

# --- Logging Setup ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)

def fetch_trade_history_from_db():
    """Fetches all trade records from the PostgreSQL database."""
    logging.info("Fetching trade history from PostgreSQL...")
    try:
        conn = psycopg2.connect(
            dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD, host=DB_HOST, port=DB_PORT
        )
        # This assumes a 'trades' table exists.
        query = "SELECT * FROM trades;"
        df = pd.read_sql(query, conn)
        conn.close()
        logging.info(f"Successfully fetched {len(df)} trades.")
        return df
    except Exception as e:
        logging.error(f"Database connection failed: {e}")
        return pd.DataFrame()

def fetch_latest_market_data(days=7) -> pd.DataFrame | None:
    """Fetches the latest market data using the broker client."""
    logging.info(f"Fetching latest {days} days of market data...")
    try:
        broker = MT5Client()
        broker.connect()
        # This is a conceptual method. MT5 requires fetching by bars/ticks.
        # We'll simulate fetching the last week of H1 data for EURUSD.
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(days=days)
        rates = broker.connection.copy_rates_range("EURUSD", broker.connection.TIMEFRAME_H1, start_time, end_time)
        broker.disconnect()

        if rates is None or len(rates) == 0:
            logging.error("Could not fetch market data.")
            return None

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        df.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'tick_volume': 'Volume'}, inplace=True)
        
        # Add required indicators
        df.ta.rsi(length=14, append=True)
        df.ta.macd(fast=12, slow=26, signal=9, append=True)
        df.rename(columns={'RSI_14': 'rsi', 'MACD_12_26_9': 'macd'}, inplace=True)
        df.dropna(inplace=True) # Remove rows with NaN indicators
        
        logging.info(f"Successfully fetched and prepared {len(df)} data points.")
        return df
    except Exception as e:
        logging.error(f"Failed to fetch market data: {e}")
        return None

def restart_fastapi_service():
    """Restarts the FastAPI backend service using Docker Compose."""
    logging.info("Restarting FastAPI service to load the new model...")
    try:
        # Ensure this command is run from the project's root directory
        result = subprocess.run(["docker-compose", "restart", "backend"], check=True, capture_output=True, text=True)
        logging.info("FastAPI service restarted successfully.")
        logging.info(result.stdout)
    except FileNotFoundError:
        logging.error("`docker-compose` command not found. Cannot restart service.")
    except subprocess.CalledProcessError as e:
        logging.error(f"Failed to restart FastAPI service: {e.stderr}")

def run_retraining_cycle():
    """Executes the full fine-tuning and evaluation cycle."""
    logging.info("--- Starting New Learning Cycle ---")
    
    if not os.path.exists(CURRENT_MODEL_PATH):
        logging.error(f"Current production model '{CURRENT_MODEL_PATH}' not found. Aborting.")
        return

    market_data = fetch_latest_market_data()
    if market_data is None or market_data.empty:
        logging.error("Aborting cycle due to lack of market data.")
        return

    # 1. Create the evaluation and training environment
    env = AdaptiveTradingEnv(df=market_data)

    # 2. Evaluate the current model
    logging.info(f"Evaluating current model: {CURRENT_MODEL_PATH}")
    current_model = PPO.load(CURRENT_MODEL_PATH, env=env)
    mean_reward_old, std_reward_old = evaluate_policy(current_model, env, n_eval_episodes=10)
    logging.info(f"Current model score: Mean Reward = {mean_reward_old:.2f} +/- {std_reward_old:.2f}")

    # 3. Fine-tune the model on the new data
    logging.info(f"Fine-tuning model for {TRAINING_TIMESTEPS} timesteps...")
    current_model.learn(total_timesteps=TRAINING_TIMESTEPS)
    
    # 4. Evaluate the newly fine-tuned model
    logging.info("Evaluating fine-tuned model...")
    mean_reward_new, std_reward_new = evaluate_policy(current_model, env, n_eval_episodes=10)
    logging.info(f"New model score: Mean Reward = {mean_reward_new:.2f} +/- {std_reward_new:.2f}")

    # 5. Compare and decide
    status = "Rejected"
    if mean_reward_new > mean_reward_old:
        logging.info("New model is better. Promoting to production.")
        status = "Updated"
        current_model.save(NEW_MODEL_PATH)
        # In a real scenario, you would replace the old model:
        # os.replace(NEW_MODEL_PATH, CURRENT_MODEL_PATH)
        logging.info(f"New model saved as {NEW_MODEL_PATH}. Manual promotion needed.")
        # restart_fastapi_service() # Uncomment when ready for production
    else:
        logging.info("New model is not better than the current one. Discarding changes.")

    # 6. Log the outcome
    log_entry = f"Old Score: {mean_reward_old:.2f}, New Score: {mean_reward_new:.2f}, Status: {status}"
    logging.info(f"Cycle complete. Result: {log_entry}")


if __name__ == "__main__":
    load_dotenv() # Load .env file for local development
    # fetch_trade_history_from_db() # For analysis, not used in training loop yet
    run_retraining_cycle()
