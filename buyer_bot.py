import threading
import time
import logging
from typing import Optional

from api_client import Trading212Client, clean_ticker
from activity_log import activity_log
from config import Constants as cn
import price_data
import watchlist

logger = logging.getLogger(__name__)


class BuyerBot:
    """Background bot that scans the watchlist and buys on SMA crossover.

    Only buys a ticker if:
      * It appears in the user's watchlist (loaded fresh each iteration)
      * It is NOT already in the live positions list
      * The short SMA has just crossed above the long SMA
      * There is enough free cash for the configured per-buy amount
    """

    def __init__(self, client: Trading212Client, buy_amount_eur: float = cn.DEFAULT_BUY_EUR):
        self.client = client
        self.buy_amount_eur = buy_amount_eur
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    # ------------------------------------------------------------- control
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name='BuyerBot', daemon=True)
        self._thread.start()
        activity_log.log('buyer', 'Bot started')

    def stop(self) -> None:
        self._stop_event.set()
        activity_log.log('buyer', 'Bot stopped')

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # --------------------------------------------------------------- loop
    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._iteration()
            except Exception as e:
                logger.exception('Buyer iteration failed: %s', e)
                activity_log.log('buyer', f'Error: {e}', level='error')
            # Interruptible sleep
            self._stop_event.wait(cn.BOT_INTERVAL_SECONDS)

    def _iteration(self) -> None:
        tickers = watchlist.load()
        if not tickers:
            activity_log.log('buyer', 'Watchlist empty — nothing to do')
            return

        activity_log.log('buyer', 'Fetching positions & cash')
        positions = self.client.get_positions()
        owned = {clean_ticker(p.get('instrument', {}).get('ticker', '')) for p in positions}
        cash = self.client.get_cash() or {}
        free_cash = float(cash.get('free', 0) or 0)

        for ticker in tickers:
            if self._stop_event.is_set():
                return
            if ticker in owned:
                activity_log.log('buyer', f'Skipping {ticker} — already owned')
                continue

            activity_log.log('buyer', f'Checking SMA crossover for {ticker}')
            sig = price_data.sma_crossover_signal(
                ticker, short=cn.SMA_SHORT, long=cn.SMA_LONG, days=cn.PRICE_HISTORY_DAYS
            )

            if sig['signal'] == 'no_data':
                activity_log.log('buyer', f'{ticker}: no price data', level='warn')
                continue
            if sig['signal'] != 'buy':
                activity_log.log('buyer', f'{ticker}: no crossover (SMA{cn.SMA_SHORT}={sig["short_sma"]:.2f}, SMA{cn.SMA_LONG}={sig["long_sma"]:.2f})')
                continue

            if free_cash < self.buy_amount_eur:
                activity_log.log('buyer', f'{ticker}: BUY signal but insufficient cash ({free_cash:.2f})', level='warn')
                continue

            price = sig['last_price']
            quantity = self.buy_amount_eur / price
            # The API client uses T212's raw ticker format (e.g. AAPL_US_EQ).
            # We don't always have the suffix locally, so try common ones:
            ticker_raw = self._resolve_raw_ticker(ticker)
            try:
                activity_log.log('buyer', f'Placing BUY {ticker} qty={quantity:.4f} @ ~{price:.2f}')
                self.client.place_limit_order(ticker_raw, quantity, price * 1.005)
                free_cash -= self.buy_amount_eur
                activity_log.log('buyer', f'BUY order submitted for {ticker}')
            except Exception as e:
                activity_log.log('buyer', f'BUY failed for {ticker}: {e}', level='error')

    @staticmethod
    def _resolve_raw_ticker(ticker: str) -> str:
        """Best-effort raw T212 ticker. The dashboard accepts T212 raw tickers
        (e.g. AAPL_US_EQ) directly so users can paste exactly what T212 shows,
        otherwise we append the most common US suffix."""
        return ticker if '_' in ticker else f'{ticker}_US_EQ'
