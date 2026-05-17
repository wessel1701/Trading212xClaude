import logging
import threading
import time
from typing import Optional

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

# Simple in-process cache: ticker -> (timestamp, DataFrame)
_CACHE: dict = {}
_CACHE_TTL = 300  # 5 minutes — SMA-day signals don't need fresher data
_cache_lock = threading.Lock()


def get_history(ticker: str, days: int = 120) -> Optional[pd.DataFrame]:
    """Fetch daily OHLCV history for `ticker`. Returns None on failure.

    Cached per-ticker for _CACHE_TTL seconds to avoid repeated network hits
    when several bot loops or dashboard refreshes ask in quick succession.
    """
    now = time.time()
    with _cache_lock:
        cached = _CACHE.get(ticker)
        if cached and (now - cached[0]) < _CACHE_TTL:
            return cached[1]

    try:
        df = yf.download(
            ticker,
            period=f'{days}d',
            interval='1d',
            progress=False,
            auto_adjust=True,
        )
        if df is None or df.empty:
            logger.warning('No price data for %s', ticker)
            return None
        # yfinance returns MultiIndex columns when one ticker is requested in some versions
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
    except Exception as e:  # network/parse failures shouldn't crash the bot
        logger.exception('yfinance fetch failed for %s: %s', ticker, e)
        return None

    with _cache_lock:
        _CACHE[ticker] = (now, df)
    return df


def get_last_price(ticker: str) -> Optional[float]:
    """Return the most recent close price for `ticker`, or None."""
    df = get_history(ticker, days=5)
    if df is None or df.empty:
        return None
    try:
        return float(df['Close'].iloc[-1])
    except Exception:
        return None


def compute_sma(df: pd.DataFrame, window: int) -> Optional[pd.Series]:
    if df is None or df.empty or 'Close' not in df.columns:
        return None
    if len(df) < window:
        return None
    return df['Close'].rolling(window=window).mean()


def sma_crossover_signal(ticker: str, short: int, long: int, days: int) -> dict:
    """Detect SMA crossover.

    Returns a dict:
      {'signal': 'buy' | 'none' | 'no_data',
       'short_sma': float|None, 'long_sma': float|None,
       'last_price': float|None}

    A 'buy' is emitted when the short SMA crossed above the long SMA on the
    most recent bar (i.e. yesterday it was <=, today it is >).
    """
    df = get_history(ticker, days=days)
    if df is None or len(df) < long + 2:
        return {'signal': 'no_data', 'short_sma': None, 'long_sma': None, 'last_price': None}

    short_sma = compute_sma(df, short)
    long_sma = compute_sma(df, long)
    if short_sma is None or long_sma is None:
        return {'signal': 'no_data', 'short_sma': None, 'long_sma': None, 'last_price': None}

    s_now, s_prev = float(short_sma.iloc[-1]), float(short_sma.iloc[-2])
    l_now, l_prev = float(long_sma.iloc[-1]), float(long_sma.iloc[-2])
    last_price = float(df['Close'].iloc[-1])

    crossed_up = (s_prev <= l_prev) and (s_now > l_now)
    return {
        'signal': 'buy' if crossed_up else 'none',
        'short_sma': s_now,
        'long_sma': l_now,
        'last_price': last_price,
    }
