
import os
import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from typing import List, Dict, Any

class SentimentAnalyzer:
    """
    Analyzes market sentiment based on news headlines to adjust trading risk.
    """
    def __init__(self, negative_threshold: float = -0.2):
        """
        Initializes the SentimentAnalyzer.

        Args:
            negative_threshold (float): The compound sentiment score below which
                                        the market is considered 'Extremely Negative'.
        """
        self.api_key = os.getenv("NEWS_API_KEY")
        if not self.api_key:
            print("Warning: NEWS_API_KEY not found. Sentiment analysis will be disabled.")
        
        self.analyzer = SentimentIntensityAnalyzer()
        self.negative_threshold = negative_threshold
        self.risk_off_mode: bool = False

    def _fetch_news_headlines(self) -> List[str]:
        """
        Fetches news headlines from a news API.
        
        Returns:
            List[str]: A list of news headlines.
        """
        if not self.api_key:
            return []

        # Example using NewsAPI.org
        url = (
            "https://newsapi.org/v2/everything?"
            "q=(forex OR stock market OR economy) AND (crash OR bubble OR crisis OR fear OR rally OR boom)&"
            "language=en&"
            "sortBy=publishedAt&"
            "pageSize=50&"
            f"apiKey={self.api_key}"
        )
        
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            articles = response.json().get("articles", [])
            return [article['title'] for article in articles if article and article.get('title')]
        except requests.exceptions.RequestException as e:
            print(f"Error fetching news headlines: {e}")
            return []

    def analyze_sentiment(self):
        """
        Fetches headlines, calculates the average sentiment, and updates the risk mode.
        """
        headlines = self._fetch_news_headlines()
        if not headlines:
            self.risk_off_mode = False
            return

        compound_scores = [
            self.analyzer.polarity_scores(headline)['compound']
            for headline in headlines
        ]
        
        if not compound_scores:
            self.risk_off_mode = False
            return
            
        average_score = sum(compound_scores) / len(compound_scores)
        
        if average_score < self.negative_threshold:
            if not self.risk_off_mode:
                print(f"SENTIMENT ALERT: Extremely Negative sentiment detected (Avg Score: {average_score:.2f}). "
                      "Entering Risk-Off mode.")
            self.risk_off_mode = True
        else:
            if self.risk_off_mode:
                print(f"SENTIMENT UPDATE: Market sentiment has improved (Avg Score: {average_score:.2f}). "
                      "Exiting Risk-Off mode.")
            self.risk_off_mode = False

    def get_lot_size_multiplier(self) -> float:
        """
        Returns the lot size multiplier based on the current risk mode.
        
        Returns:
            float: 0.5 if in risk-off mode, 1.0 otherwise.
        """
        return 0.5 if self.risk_off_mode else 1.0

if __name__ == '__main__':
    # Example Usage (requires NEWS_API_KEY in environment)
    # To test, set the NEWS_API_KEY environment variable before running.
    # export NEWS_API_KEY='your_key_here'
    
    analyzer = SentimentAnalyzer()
    print("Fetching and analyzing news sentiment...")
    analyzer.analyze_sentiment()
    multiplier = analyzer.get_lot_size_multiplier()
    
    print(f"Current Risk-Off Mode: {analyzer.risk_off_mode}")
    print(f"Current Lot Size Multiplier: {multiplier}")
