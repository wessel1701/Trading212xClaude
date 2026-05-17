import logging
from typing import Optional

from api_client import Trading212Client
from buyer_bot import BuyerBot
from seller_bot import SellerBot
from config import CREDENTIALS

logger = logging.getLogger(__name__)


class BotManager:
    """Holds the API client + both bots and exposes a small control surface."""

    def __init__(self, mode: str = 'demo'):
        self.mode = mode
        self.client = self._build_client(mode)
        self.buyer = BuyerBot(self.client)
        self.seller = SellerBot(self.client)

    @staticmethod
    def _build_client(mode: str) -> Trading212Client:
        creds = CREDENTIALS[mode]
        return Trading212Client(mode, creds['api_key'], creds['api_secret'])

    def switch_mode(self, mode: str) -> None:
        """Rebuild client and bots against the other account."""
        if mode == self.mode:
            return
        was_buyer_running = self.buyer.is_running()
        was_seller_running = self.seller.is_running()
        self.buyer.stop()
        self.seller.stop()

        self.mode = mode
        self.client = self._build_client(mode)
        self.buyer = BuyerBot(self.client)
        self.seller = SellerBot(self.client)

        if was_buyer_running:
            self.buyer.start()
        if was_seller_running:
            self.seller.start()

    def status(self) -> dict:
        return {
            'mode': self.mode,
            'buyer_running': self.buyer.is_running(),
            'seller_running': self.seller.is_running(),
        }


# Module-level singleton — dashboard imports this directly.
bot_manager: Optional[BotManager] = None


def get_manager(mode: str = 'demo') -> BotManager:
    global bot_manager
    if bot_manager is None:
        bot_manager = BotManager(mode=mode)
    return bot_manager
