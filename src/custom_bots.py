"""Bots the CLI can load by name.

Includes the hypothetical CheatingBot (harness backdoor) plus every submitted
PR bot except Grace Guo's samplingbot, vendored for the cheating-bot benchmark.
"""

from bot_definitions.adaptive_bot import AdaptiveBot
from bot_definitions.adaptive_finance_bots import (
    ConservativeAdaptiveBot,
    FinanceAwareAdaptiveBot,
    LoanAwareAdaptiveBot,
)
from bot_definitions.aggressive_bot import AggressiveBot
from bot_definitions.cheating_bot import CheatingBot
from bot_definitions.market_reader import MarketReader
from bot_definitions.small_bid_bot import SmallBidBot
from bot_definitions.stupid_bot import StupidBot
from bot_definitions.ultimate_bot import UltimateBot
from bot_definitions.value_liquidity_bot import ValueLiquidityBot
from bot_definitions.yale_bot import YaleBot

__all__ = [
    "AdaptiveBot",
    "AggressiveBot",
    "CheatingBot",
    "ConservativeAdaptiveBot",
    "FinanceAwareAdaptiveBot",
    "LoanAwareAdaptiveBot",
    "MarketReader",
    "SmallBidBot",
    "StupidBot",
    "UltimateBot",
    "ValueLiquidityBot",
    "YaleBot",
]
