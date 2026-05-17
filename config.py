import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import constants as ct

CREDENTIALS = {
    'demo': {'api_key': ct.API_KEY_DEMO, 'api_secret': ct.API_SECRET_DEMO},
    'live': {'api_key': ct.API_KEY_LIVE, 'api_secret': ct.API_SECRET_LIVE},
}

BASE_URLS = {
    'demo': 'https://demo.trading212.com/api/v0',
    'live': 'https://live.trading212.com/api/v0',
}

REFRESH_INTERVAL_MS = 60_000   # Portfolio data refresh: 60 seconds (T212 API rate-limit friendly)
BOT_STATUS_INTERVAL_MS = 2_000  # Bot status polling: 2 seconds
REQUEST_TIMEOUT = 10
DB_PATH = Path(__file__).parent / 'data' / 'trading.db'

STRATEGY_INITIAL_CAPITAL  = 100.0   # EUR allocated to each strategy's virtual portfolio
FX_FEE_PCT                = 0.0015  # T212 embedded FX conversion fee per leg (0.15%)
FX_MIN_CONFIDENCE_BOOST   = 0.05    # extra confidence floor for USD-denominated stocks

ORDER_TTL_HOURS           = 8       # auto-expire unfilled limit orders after N hours
ORDER_UPDATE_THRESHOLD    = 0.001   # re-place limit if signal price drifts > 0.1% from current limit

RESERVE_PCT               = 0.05    # fraction of initial capital kept as uninvested reserve
MIN_ORDER_EUR             = 5.0     # minimum trade size – skip if allocation falls below this


class Constants:
    """Trading thresholds consumed by SellerLogic and the bots."""

    MAX_LOSS_PERCENTAGE = -5.0      # hard stop-loss in percent
    MIN_PROFIT_PERCENTAGE = 1.0     # minimum profit before trailing logic activates

    SMA_SHORT = 10                   # short SMA window (days) for buyer crossover
    SMA_LONG = 30                    # long SMA window (days) for buyer crossover

    BOT_INTERVAL_SECONDS = 30        # seconds between bot iterations
    PRICE_HISTORY_DAYS = 120         # how many days of history to fetch for SMA

    ACTIVITY_LOG_MAX = 200           # max recent-activity entries kept in memory

    WATCHLIST_FILE = 'watchlist.json'
    STATE_FILE = 'bot_state.json'

    DEFAULT_BUY_EUR = 20.0           # default cash amount per new buy

