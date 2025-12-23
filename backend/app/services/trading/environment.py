import gym
import numpy as np
import pandas as pd
from gym import spaces
from typing import List, Dict, Any, Optional, Tuple

class TradingEnv(gym.Env):
    """
    A custom OpenAI Gym environment for Reinforcement Learning-based trading.

    The environment uses OHLCV data and technical indicators to make trading decisions.
    """
    metadata = {'render.modes': ['human']}

    def __init__(
        self,
        df: pd.DataFrame,
        window_size: int = 60,
        initial_balance: float = 10000.0,
        trade_fee_ask_percent: float = 0.01,
        trade_fee_bid_percent: float = 0.01,
        drawdown_penalty_multiplier: float = 2.0,
        volatility_penalty_multiplier: float = 0.5,
    ):
        """
        Initializes the Trading Environment.

        Args:
            df (pd.DataFrame): DataFrame containing OHLCV data and technical indicators.
                               The DataFrame must contain 'Open', 'High', 'Low', 'Close', 'Volume',
                               'rsi', 'macd', 'macds', 'macdh', 'bb_h', 'bb_m', 'bb_l'.
            window_size (int): The number of previous time steps to include in the observation.
            initial_balance (float): The starting balance for the trading account.
            trade_fee_ask_percent (float): The percentage fee for ask (buy) trades.
            trade_fee_bid_percent (float): The percentage fee for bid (sell) trades.
            drawdown_penalty_multiplier (float): Multiplier for the drawdown penalty.
            volatility_penalty_multiplier (float): Multiplier for the portfolio volatility penalty.
        """
        super().__init__()

        if not isinstance(df, pd.DataFrame) or df.empty:
            raise ValueError("Input 'df' must be a non-empty pandas DataFrame.")

        required_columns = [
            'Open', 'High', 'Low', 'Close', 'Volume', 'rsi', 'macd',
            'macds', 'macdh', 'bb_h', 'bb_m', 'bb_l'
        ]
        if not all(col in df.columns for col in df.columns):
            raise ValueError(f"DataFrame must contain the following columns: {required_columns}")

        self.df = df
        self.window_size = window_size
        self.initial_balance = initial_balance
        self.trade_fee_ask_percent = trade_fee_ask_percent
        self.trade_fee_bid_percent = trade_fee_bid_percent
        self.drawdown_penalty_multiplier = drawdown_penalty_multiplier
        self.volatility_penalty_multiplier = volatility_penalty_multiplier

        # Define action space: 0: Hold, 1: Buy, 2: Sell
        self.action_space = spaces.Discrete(3)

        # Define observation space
        # The observation includes market data and portfolio status
        self.observation_shape = (window_size, len(required_columns) + 2) # +2 for position and pnl
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=self.observation_shape, dtype=np.float64
        )

        self.reset()

    def reset(self) -> np.ndarray:
        """
        Resets the environment to its initial state.

        Returns:
            np.ndarray: The initial observation.
        """
        self.current_step = self.window_size
        self.balance = self.initial_balance
        self.net_worth = self.initial_balance
        self.max_net_worth = self.initial_balance
        self.trade_history: List[Dict[str, Any]] = []
        self.portfolio_returns: List[float] = []

        self.current_position = 0  # -1 for Short, 0 for No Position, 1 for Long
        self.entry_price = 0.0
        
        return self._get_observation()

    def _get_observation(self) -> np.ndarray:
        """
        Gets the observation for the current time step.

        The observation consists of a window of historical market data (normalized)
        and the current portfolio status (position and profit/loss).

        Returns:
            np.ndarray: The current observation.
        """
        # Get window of market data
        frame = self.df.iloc[self.current_step - self.window_size : self.current_step]
        
        # Normalize data (example: relative to the current step's 'Close')
        current_close = self.df['Close'].iloc[self.current_step]
        
        # Avoid division by zero
        if current_close == 0:
            normalized_frame = frame.copy()
        else:
            normalized_frame = frame / current_close

        # Add portfolio status
        position_status = np.full((self.window_size, 1), self.current_position)
        
        pnl = 0.0
        if self.current_position != 0:
            current_price = self.df['Close'].iloc[self.current_step]
            pnl = ((current_price - self.entry_price) / self.entry_price) * self.current_position
        
        pnl_status = np.full((self.window_size, 1), pnl)

        # Concatenate market data and portfolio status
        obs = np.concatenate([normalized_frame.values, position_status, pnl_status], axis=1)
        
        return obs

    def step(self, action: int) -> Tuple[np.ndarray, float, bool, Dict[str, Any]]:
        """
        Executes one time step within the environment.

        Args:
            action (int): The action to take (0: Hold, 1: Buy, 2: Sell).

        Returns:
            Tuple[np.ndarray, float, bool, Dict[str, Any]]: A tuple containing:
                - observation (np.ndarray): The next state.
                - reward (float): The reward for the action.
                - done (bool): Whether the episode has ended.
                - info (Dict[str, Any]): Additional information.
        """
        self.current_step += 1
        if self.current_step >= len(self.df) -1:
            done = True
        else:
            done = False

        # Execute trade
        self._take_action(action)

        # Update net worth
        previous_net_worth = self.net_worth
        current_price = self.df['Close'].iloc[self.current_step]
        
        if self.current_position == 1: # Long position
            self.net_worth = self.balance + (current_price - self.entry_price)
        elif self.current_position == -1: # Short position
            self.net_worth = self.balance + (self.entry_price - current_price)
        else: # No position
            self.net_worth = self.balance

        self.max_net_worth = max(self.max_net_worth, self.net_worth)

        # Calculate reward
        reward = self._calculate_reward(previous_net_worth)
        
        # Store portfolio return for volatility calculation
        portfolio_return = (self.net_worth - previous_net_worth) / previous_net_worth if previous_net_worth != 0 else 0
        self.portfolio_returns.append(portfolio_return)

        # Check if episode is done
        if self.net_worth <= 0:
            done = True

        info = {
            'trade_history': self.trade_history,
            'net_worth': self.net_worth,
            'balance': self.balance,
        }

        return self._get_observation(), reward, done, info

    def _take_action(self, action: int):
        """
        Manages the agent's position based on the chosen action.
        """
        current_price = self.df['Close'].iloc[self.current_step]
        action_type = 'HOLD'

        if action == 1:  # Buy
            if self.current_position <= 0: # If holding or short, close and go long
                self._close_position(current_price)
                self.current_position = 1
                self.entry_price = current_price * (1 + self.trade_fee_ask_percent)
                action_type = 'BUY'
        
        elif action == 2:  # Sell
            if self.current_position >= 0: # If holding or long, close and go short
                self._close_position(current_price)
                self.current_position = -1
                self.entry_price = current_price * (1 - self.trade_fee_bid_percent)
                action_type = 'SELL'

        if action_type != 'HOLD':
            self.trade_history.append({
                'step': self.current_step,
                'action': action_type,
                'price': current_price,
                'balance': self.balance
            })

    def _close_position(self, price: float):
        """Closes the current long or short position."""
        if self.current_position == 1:  # Close long
            profit = (price - self.entry_price)
            self.balance += profit
        elif self.current_position == -1:  # Close short
            profit = (self.entry_price - price)
            self.balance += profit
        
        self.current_position = 0
        self.entry_price = 0.0

    def _calculate_reward(self, previous_net_worth: float) -> float:
        """
        Calculates the reward for the current step.

        The reward is based on profit, but penalized for drawdowns and volatility.
        """
        # 1. Profit Component
        profit = self.net_worth - previous_net_worth

        # 2. Drawdown Penalty
        drawdown = (self.max_net_worth - self.net_worth) / self.max_net_worth if self.max_net_worth > 0 else 0
        drawdown_penalty = drawdown * self.drawdown_penalty_multiplier

        # 3. Volatility Penalty (using standard deviation of returns)
        if len(self.portfolio_returns) > 1:
            volatility = np.std(self.portfolio_returns[-self.window_size:])
        else:
            volatility = 0
        volatility_penalty = volatility * self.volatility_penalty_multiplier

        # Final Reward
        reward = profit - drawdown_penalty - volatility_penalty
        return reward

    def render(self, mode: str = 'human', **kwargs):
        """
        Renders the environment's state.
        """
        if mode == 'human':
            last_trade = self.trade_history[-1] if self.trade_history else {}
            position_str = "Long" if self.current_position == 1 else "Short" if self.current_position == -1 else "None"
            
            print(f"Step: {self.current_step}")
            print(f"Net Worth: {self.net_worth:.2f}")
            print(f"Balance: {self.balance:.2f}")
            print(f"Position: {position_str}")
            print(f"Entry Price: {self.entry_price:.2f}")
            print(f"Last Action: {last_trade.get('action', 'N/A')} @ {last_trade.get('price', 'N/A'):.2f}")
            print("-" * 30)

    def close(self):
        """Closes the environment."""
        pass