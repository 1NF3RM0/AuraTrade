
import pandas as pd
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.vec_env import DummyVecEnv
from typing import Tuple

from backend.app.services.trading.environment import TradingEnv

class SaveOnBestTrainingRewardCallback(BaseCallback):
    """
    A custom callback that saves the model when it achieves a new best mean reward.
    """
    def __init__(self, check_freq: int, log_dir: str, verbose: int = 1):
        super(SaveOnBestTrainingRewardCallback, self).__init__(verbose)
        self.check_freq = check_freq
        self.log_dir = log_dir
        self.save_path = f"{log_dir}/best_model"
        self.best_mean_reward = -np.inf

    def _init_callback(self) -> None:
        # Create folder if needed
        if self.save_path is not None:
            import os
            os.makedirs(self.log_dir, exist_ok=True)

    def _on_step(self) -> bool:
        if self.n_calls % self.check_freq == 0:
            # Retrieve training reward
            ep_info_buffer = self.locals['ep_info_buffer']
            if len(ep_info_buffer) > 0 and len(ep_info_buffer[0]) > 0:
                mean_reward = np.mean([ep_info['r'] for ep_info in ep_info_buffer])
                if self.verbose > 0:
                    print(f"Num steps: {self.num_timesteps}, Best mean reward: {self.best_mean_reward:.2f} - Last mean reward: {mean_reward:.2f}")

                # New best model, you could save the agent here
                if mean_reward > self.best_mean_reward:
                    self.best_mean_reward = mean_reward
                    # Example for saving best model
                    if self.verbose > 0:
                        print(f"Saving new best model to {self.save_path}.zip")
                    self.model.save(self.save_path)
        return True

def generate_dummy_data(rows: int = 2000) -> pd.DataFrame:
    """Generates a dummy DataFrame with the required columns for the TradingEnv."""
    dates = pd.to_datetime(pd.date_range(start='2022-01-01', periods=rows, freq='H'))
    price = 100 + np.cumsum(np.random.randn(rows) * 0.5)
    
    df = pd.DataFrame({
        'Date': dates,
        'Open': price,
        'High': price + np.abs(np.random.randn(rows)),
        'Low': price - np.abs(np.random.randn(rows)),
        'Close': price,
        'Volume': np.random.randint(100, 1000, size=rows)
    })
    
    # Add dummy technical indicators
    df['rsi'] = np.random.uniform(30, 70, size=rows)
    df['macd'] = np.random.randn(rows)
    df['macds'] = np.random.randn(rows)
    df['macdh'] = df['macd'] - df['macds']
    df['bb_m'] = price
    df['bb_h'] = price + 10
    df['bb_l'] = price - 10
    
    df = df.set_index('Date')
    return df

def run_walk_forward_training(
    data: pd.DataFrame,
    train_months: int = 6,
    test_months: int = 1,
    total_timesteps: int = 20000
):
    """
    Performs walk-forward analysis for training the trading agent.

    Args:
        data (pd.DataFrame): The complete historical dataset.
        train_months (int): The number of months to use for each training window.
        test_months (int): The number of months to use for each testing window (not used in training).
        total_timesteps (int): The number of timesteps to train the agent for in each window.
    """
    print("Starting Walk-Forward Analysis...")
    
    # Ensure data is sorted by date
    data = data.sort_index()
    
    unique_months = data.index.to_period('M').unique()
    sliding_window_step = test_months
    
    start_idx = 0
    end_idx = train_months
    
    iteration = 0
    while end_idx < len(unique_months):
        iteration += 1
        train_period = unique_months[start_idx:end_idx]
        
        # The test period is for validation, not used in this training script
        # but essential for a full backtesting system.
        test_period = unique_months[end_idx : end_idx + test_months]
        
        if len(test_period) == 0:
            print("Not enough data for a full test period. Ending walk-forward.")
            break

        train_start_date = train_period.min().start_time
        train_end_date = train_period.max().end_time
        
        train_df = data.loc[train_start_date:train_end_date]
        
        print(f"\n--- Iteration {iteration} ---")
        print(f"Training on data from {train_start_date.date()} to {train_end_date.date()}")

        # Create the environment
        env = DummyVecEnv([lambda: TradingEnv(df=train_df)])

        # Instantiate the callback
        log_dir = f"./training_logs/walk_{iteration}"
        callback = SaveOnBestTrainingRewardCallback(check_freq=1000, log_dir=log_dir)

        # Instantiate and train the PPO model
        model = PPO("MlpPolicy", env, verbose=0, tensorboard_log=log_dir)
        model.learn(total_timesteps=total_timesteps, callback=callback)

        # The best model for this iteration is saved by the callback.
        # For the final model, we'll save the one from the last iteration.
        if (end_idx + test_months) >= len(unique_months):
             print("\nLast training window completed.")
             final_model_path = "./adaptive_model.zip"
             print(f"Saving the latest trained model as {final_model_path}")
             model.save(final_model_path)

        # Slide the window forward
        start_idx += sliding_window_step
        end_idx += sliding_window_step

    print("\nWalk-Forward Analysis finished.")


if __name__ == '__main__':
    # Generate dummy data for demonstration purposes
    # In a real application, you would load your historical data here.
    historical_data = generate_dummy_data(rows=10000) # Approx 14 months of hourly data
    
    run_walk_forward_training(historical_data)
