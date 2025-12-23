
import gym
import numpy as np
import pandas as pd
from gym import spaces
from typing import Dict, Any, Tuple, List

class AdaptiveTradingEnv(gym.Env):
    """
    A custom OpenAI Gym environment for adaptive reinforcement learning-based trading.

    This environment allows for ingesting new market data during its lifecycle
    and uses a reward function that heavily penalizes drawdowns and stop-loss events.
    """
    metadata = {'render.modes': ['human']}

    def __init__(
        self,
        df: pd.DataFrame,
        window_size: int = 60,
        initial_balance: float = 10000.0,
        stop_loss_pct: float = 0.02, # 2% stop loss
        drawdown_penalty_multiplier: float = 0.5,
    ):
        """
        Initializes the Adaptive Trading Environment.

        Args:
            df (pd.DataFrame): DataFrame with OHLCV, rsi, and macd columns.
            window_size (int): Number of past candles to include in the observation.
            initial_balance (float): Starting account balance.
            stop_loss_pct (float): The percentage of loss at which to automatically close a trade.
            drawdown_penalty_multiplier (float): The multiplier for the drawdown penalty.
        """
        super().__init__()

        self.window_size = window_size
        self.initial_balance = initial_balance
        self.stop_loss_pct = stop_loss_pct
        self.drawdown_penalty_multiplier = drawdown_penalty_multiplier
        
        self.df = self._validate_and_prepare_df(df)

        # Define action space: 0: Hold, 1: Buy, 2: Sell
        self.action_space = spaces.Discrete(3)

        # Define observation space: 60 candles * (OHLCV + rsi + macd) + 2 portfolio states
        # Portfolio states: 1 for current position, 1 for unrealized PnL
        self.observation_shape = (self.window_size, self.df.shape[1] + 2)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=self.observation_shape, dtype=np.float64
        )

        self.reset()

    def _validate_and_prepare_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validates the input DataFrame and ensures required columns exist."""
        if not isinstance(df, pd.DataFrame) or df.empty:
            raise ValueError("Input 'df' must be a non-empty pandas DataFrame.")
        
        required_cols = {'Open', 'High', 'Low', 'Close', 'Volume', 'rsi', 'macd'}
        if not required_cols.issubset(df.columns):
            raise ValueError(f"DataFrame must contain columns: {required_cols}")
        
        return df.copy()

    def reset(self) -> np.ndarray:
        """Resets the environment to its initial state."""
        self.current_step = self.window_size
        self.balance = self.initial_balance
        self.net_worth = self.initial_balance
        self.max_net_worth = self.initial_balance
        
        self.position: Dict[str, Any] = {} # Holds the current open trade
        self.trade_history: List[Dict[str, Any]] = []
        
        return self._get_observation()

    def _get_observation(self) -> np.ndarray:
        """Constructs the observation for the current time step."""
        frame = self.df.iloc[self.current_step - self.window_size : self.current_step]
        
        # Normalize data relative to the current closing price
        current_close = self.df['Close'].iloc[self.current_step]
        normalized_frame = frame / current_close if current_close != 0 else frame

        # Portfolio state
        position_type = 0
        unrealized_pnl = 0.0
        if self.position:
            position_type = 1 if self.position['type'] == 'buy' else -1
            entry_price = self.position['price']
            unrealized_pnl = (current_close - entry_price) / entry_price if position_type == 1 else (entry_price - current_close) / entry_price

        position_state = np.full((self.window_size, 1), position_type)
        pnl_state = np.full((self.window_size, 1), unrealized_pnl)

        obs = np.concatenate([normalized_frame.values, position_state, pnl_state], axis=1)
        return obs

    def step(self, action: int) -> Tuple[np.ndarray, float, bool, Dict[str, Any]]:
        """Executes one time step within the environment."""
        self.current_step += 1
        done = self.current_step >= len(self.df) - 1 or self.net_worth <= 0

        realized_pnl = 0.0
        stop_loss_triggered = False

        # Check if stop loss is hit
        if self.position:
            current_price = self.df['Close'].iloc[self.current_step]
            entry_price = self.position['price']
            
            if self.position['type'] == 'buy':
                loss = (entry_price - current_price) / entry_price
            else: # Sell
                loss = (current_price - entry_price) / entry_price
            
            if loss >= self.stop_loss_pct:
                realized_pnl = self._close_position(current_price)
                stop_loss_triggered = True
                self.trade_history[-1]['comment'] = 'Stop Loss'

        # Execute action
        if not self.position: # Can only open a new position if one isn't open
            if action == 1: # Buy
                self._open_position(action_type='buy')
            elif action == 2: # Sell
                self._open_position(action_type='sell')
        elif action == 0: # Hold
            pass
        else: # Action is to buy or sell, but we have a position
            # Close the current position and open a new one
            current_price = self.df['Close'].iloc[self.current_step]
            realized_pnl += self._close_position(current_price)
            if action == 1:
                self._open_position('buy')
            elif action == 2:
                self._open_position('sell')

        # Update net worth and drawdown
        self._update_net_worth()
        drawdown = (self.max_net_worth - self.net_worth) / self.max_net_worth if self.max_net_worth > 0 else 0
        
        # Calculate reward
        drawdown_penalty = drawdown * self.drawdown_penalty_multiplier
        if stop_loss_triggered:
            drawdown_penalty *= 2 # Double penalty for stop loss

        reward = realized_pnl - drawdown_penalty

        info = {'trades': self.trade_history}
        return self._get_observation(), reward, done, info

    def _open_position(self, action_type: str):
        """Opens a new buy or sell position."""
        entry_price = self.df['Close'].iloc[self.current_step]
        self.position = {
            'type': action_type,
            'price': entry_price,
            'step': self.current_step
        }
        self.trade_history.append({
            'step': self.current_step, 'action': action_type, 'price': entry_price
        })

    def _close_position(self, exit_price: float) -> float:
        """Closes the current position and calculates realized PnL."""
        if not self.position:
            return 0.0

        entry_price = self.position['price']
        
        if self.position['type'] == 'buy':
            pnl = exit_price - entry_price
        else: # Sell
            pnl = entry_price - exit_price
        
        self.balance += pnl
        self.position = {}
        return pnl

    def _update_net_worth(self):
        """Updates the total account net worth (balance + unrealized PnL)."""
        unrealized_pnl = 0.0
        if self.position:
            current_price = self.df['Close'].iloc[self.current_step]
            entry_price = self.position['price']
            if self.position['type'] == 'buy':
                unrealized_pnl = current_price - entry_price
            else:
                unrealized_pnl = entry_price - current_price
        
        self.net_worth = self.balance + unrealized_pnl
        self.max_net_worth = max(self.max_net_worth, self.net_worth)

    def update_memory(self, new_data: pd.DataFrame):
        """
        Allows the environment to ingest new market data without restarting.

        Args:
            new_data (pd.DataFrame): A DataFrame with new candle data to append.
        """
        validated_new_data = self._validate_and_prepare_df(new_data)
        
        # Ensure indices are compatible
        if not isinstance(self.df.index, pd.DatetimeIndex) or not isinstance(validated_new_data.index, pd.DatetimeIndex):
             raise ValueError("DataFrames must have a DatetimeIndex for safe concatenation.")

        self.df = pd.concat([self.df, validated_new_data])
        # Remove duplicate candles based on the index (timestamp)
        self.df = self.df[~self.df.index.duplicated(keep='last')]
        self.df.sort_index(inplace=True)
        print(f"Environment memory updated. Total data points: {len(self.df)}")

    def render(self, mode: str = 'human'):
        """Renders the environment's state."""
        if mode == 'human':
            position_type = self.position.get('type', 'None')
            entry_price = self.position.get('price', 0)
            print(
                f"Step: {self.current_step}, Net Worth: {self.net_worth:.2f}, "
                f"Position: {position_type} @ {entry_price:.2f}"
            )
