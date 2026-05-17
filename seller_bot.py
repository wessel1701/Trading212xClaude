import threading
import logging
from datetime import date
from typing import Dict, Optional

from api_client import Trading212Client, clean_ticker
from activity_log import activity_log
from seller_logic import SellerLogic
from config import Constants as cn

logger = logging.getLogger(__name__)


class SellerBot:
    """Background bot that watches owned positions and sells per SellerLogic.

    Tracks the highest profit-% seen *today* for each ticker; that high is
    fed to SellerLogic.should_hold_or_sell along with the current profit-%.
    The high resets at midnight (server local time).
    """

    def __init__(self, client: Trading212Client, sensitivity: float = 10, scale: float = 0.9):
        self.client = client
        self.logic = SellerLogic(sensitivity=sensitivity, scale=scale)
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        # ticker -> highest profit % seen today
        self._daily_high: Dict[str, float] = {}
        self._high_date: date = date.today()
        self._state_lock = threading.Lock()

    # ------------------------------------------------------------- control
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name='SellerBot', daemon=True)
        self._thread.start()
        activity_log.log('seller', 'Bot started')

    def stop(self) -> None:
        self._stop_event.set()
        activity_log.log('seller', 'Bot stopped')

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def get_daily_highs(self) -> Dict[str, float]:
        with self._state_lock:
            return dict(self._daily_high)

    # --------------------------------------------------------------- loop
    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._iteration()
            except Exception as e:
                logger.exception('Seller iteration failed: %s', e)
                activity_log.log('seller', f'Error: {e}', level='error')
            self._stop_event.wait(cn.BOT_INTERVAL_SECONDS)

    def _iteration(self) -> None:
        self._maybe_reset_daily_high()

        activity_log.log('seller', 'Fetching positions')
        positions = self.client.get_positions()
        if not positions:
            activity_log.log('seller', 'No open positions')
            return

        for pos in positions:
            if self._stop_event.is_set():
                return
            flat = Trading212Client.flatten_position(pos)
            ticker = flat['ticker']
            ticker_raw = flat['ticker_raw']
            current_profit = flat['pnl_pct']

            activity_log.log('seller', f'Checking {ticker} (P&L {current_profit:+.2f}%)')

            with self._state_lock:
                prev_high = self._daily_high.get(ticker, current_profit)
                new_high = max(prev_high, current_profit)
                self._daily_high[ticker] = new_high

            hold = self.logic.should_hold_or_sell(highest_profit=new_high,
                                                   current_profit=current_profit)
            if hold:
                continue

            qty = flat['quantity']
            try:
                activity_log.log('seller', f'SELL signal for {ticker} (high {new_high:+.2f}%, now {current_profit:+.2f}%)', level='warn')
                # T212 limit order with negative quantity = sell. Price set just
                # below last for quick fill while remaining a limit order.
                price = flat['current_price'] * 0.995
                self.client.place_limit_order(ticker_raw, -qty, price)
                activity_log.log('seller', f'SELL order submitted for {ticker}')
                with self._state_lock:
                    self._daily_high.pop(ticker, None)
            except Exception as e:
                activity_log.log('seller', f'SELL failed for {ticker}: {e}', level='error')

    def _maybe_reset_daily_high(self) -> None:
        today = date.today()
        with self._state_lock:
            if today != self._high_date:
                self._daily_high.clear()
                self._high_date = today
                activity_log.log('seller', 'New trading day — reset daily highs')
