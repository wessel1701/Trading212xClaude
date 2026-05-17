import math
from config import Constants as cn


class SellerLogic:
    def __init__(self, sensitivity: float = 10, scale: float = 0.9):
        self.sensitivity = sensitivity
        self.scale = scale

    def allowed_drawdown(self, highest_profit: float) -> float:
        """Calculate allowed drawdown based on highest profit."""
        if highest_profit <= 0:
            return 1.0
        return min(1.0, self.scale / math.log2(1 + self.sensitivity * highest_profit))

    def should_hold_or_sell(self, highest_profit: float, current_profit: float) -> bool:
        """Determine whether to hold or sell a position.

        Args:
            highest_profit (float): Highest profit of the current trading day.
            current_profit (float): Current profit percentage of the stock.

        return:
            True if should hold, False if should sell.
            """
        if current_profit < -50:
            return True
        if cn.MAX_LOSS_PERCENTAGE <= current_profit <= cn.MIN_PROFIT_PERCENTAGE:
            return True
        if current_profit <= cn.MAX_LOSS_PERCENTAGE:
            return False

        max_drawdown = self.allowed_drawdown(highest_profit)
        min_allowed_profit = highest_profit * (1 - max_drawdown)
        print(f"Max drawdown: {max_drawdown:.2f}, Min allowed profit: {min_allowed_profit:.2f}, Current profit: {current_profit:.2f}")
        return current_profit >= min_allowed_profit
