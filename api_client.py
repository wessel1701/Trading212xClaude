import threading
import time
import requests
import logging
from typing import Any, Dict, List, Optional
from config import BASE_URLS, REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

# Minimum seconds between consecutive calls to the same API mode.
# At 2.0s this caps us at 30 calls/min — well under T212's 50/min limit
# while still allowing the dashboard (2 calls/60s) and bot to operate freely.
_MIN_CALL_INTERVAL = 2.0


def clean_ticker(ticker: str) -> str:
    """Strip exchange suffix: 'TSLA_US_EQ' -> 'TSLA', 'ASMLa_EQ' -> 'ASMLa'."""
    return ticker.split('_')[0]


class Trading212Client:
    """Thin wrapper around the Trading212 REST API v0."""

    def __init__(self, mode: str, api_key: str, api_secret: str):
        self.mode = mode
        self.base_url = BASE_URLS[mode]
        self.session = requests.Session()
        self.session.auth = (api_key, api_secret)
        self.session.headers.update({'Content-Type': 'application/json'})
        self._last_call: float = 0.0
        self._call_count: int = 0
        self._rate_lock = threading.Lock()

    def _throttle(self, endpoint: str) -> None:
        """Enforce minimum interval between calls and log each request."""
        with self._rate_lock:
            elapsed = time.monotonic() - self._last_call
            if elapsed < _MIN_CALL_INTERVAL:
                time.sleep(_MIN_CALL_INTERVAL - elapsed)
            self._last_call = time.monotonic()
            self._call_count += 1
            logger.info('T212 [%s] call #%d → %s', self.mode, self._call_count, endpoint)

    # ------------------------------------------------------------------
    def _get(self, endpoint: str, params: Optional[Dict] = None) -> Any:
        self._throttle(endpoint)
        url = self.base_url + endpoint
        response = self.session.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def _post(self, endpoint: str, data: Dict) -> Any:
        self._throttle(endpoint)
        url = self.base_url + endpoint
        response = self.session.post(url, json=data, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def _delete(self, endpoint: str) -> Any:
        self._throttle(endpoint)
        url = self.base_url + endpoint
        response = self.session.delete(url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json() if response.content else {}

    # ------------------------------------------------------------------
    def get_positions(self) -> List[Dict]:
        """Returns the list of open positions with wallet impact."""
        result = self._get('/equity/positions')
        return result if isinstance(result, list) else result.get('items', [])

    def get_cash(self) -> Dict:
        """Returns account cash breakdown (free, invested, result, total)."""
        return self._get('/equity/account/cash')

    def get_account_info(self) -> Dict:
        """Returns account metadata (id, currencyCode, etc.)."""
        return self._get('/equity/account/info')

    def get_orders(self, limit: int = 50) -> List[Dict]:
        """Returns historical orders, newest first."""
        result = self._get('/equity/history/orders', params={'limit': limit})
        if isinstance(result, dict):
            return result.get('items', [])
        return result if isinstance(result, list) else []

    def get_pending_orders(self) -> List[Dict]:
        """Returns currently open (pending) orders."""
        result = self._get('/equity/orders')
        if isinstance(result, list):
            return result
        return result.get('items', []) if isinstance(result, dict) else []

    def place_limit_order(self, ticker_raw: str, quantity: float, limit_price: float) -> Dict:
        """Place a GTC limit buy order. Returns T212 order dict with 'id'."""
        return self._post('/equity/orders/limit', {
            'ticker':       ticker_raw,
            'quantity':     round(quantity, 6),
            'limitPrice':   round(limit_price, 4),
            'timeValidity': 'GOOD_TILL_CANCEL',
        })

    def cancel_order(self, order_id: str) -> Dict:
        """Cancel a pending order by its T212 order ID."""
        return self._delete(f'/equity/orders/{order_id}')

    # ------------------------------------------------------------------
    @staticmethod
    def flatten_position(pos: Dict) -> Dict:
        """
        Normalise the raw API position dict into a flat structure used
        throughout the dashboard.
        """
        instrument = pos.get('instrument', {})
        wallet = pos.get('walletImpact', {})
        ticker_raw = instrument.get('ticker', '')
        avg = pos.get('averagePricePaid', 0) or 0
        cur = pos.get('currentPrice', 0) or 0
        cost = wallet.get('totalCost', 0) or 0
        value = wallet.get('currentValue', 0) or 0
        pnl = wallet.get('unrealizedProfitLoss', 0) or 0
        pnl_pct = (pnl / cost * 100) if cost else 0

        return {
            'ticker_raw': ticker_raw,
            'ticker': clean_ticker(ticker_raw),
            'name': instrument.get('name', ''),
            'currency': instrument.get('currency', ''),
            'quantity': pos.get('quantity', 0),
            'avg_price': avg,
            'current_price': cur,
            'cost': cost,
            'value': value,
            'pnl': pnl,
            'pnl_pct': pnl_pct,
            'fx_impact': wallet.get('fxImpact', 0) or 0,
            'created_at': pos.get('createdAt', ''),
        }
