"""StupidBot: try to finish with the lowest score possible.

Score is coins + invested coins + gem values + missions + finance card
settlement. Loans settle negative; investments settle positive. So this bot:

- all-ins on every loan (picks up debt)
- never bids on investments (those add points)
- dumps remaining coins into treasure auctions (turns cash into gems that
  usually score less than the coins spent, especially after overpaying)
- reveals the held gem that most crashes the chart value of gems it already
  owns, so its collection is worth less
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from bots import Bot, BotInfo, RoundResult
from constants import STANDARD_GEMS, AuctionType


class StupidBot(Bot):
    """Actively minimize end-game score."""

    def __init__(self) -> None:
        self.games_played = 0
        self.rounds_seen = 0

    def on_game_start(self) -> None:
        self.games_played += 1
        self.rounds_seen = 0

    def get_bid(self, info: BotInfo) -> int:
        card = info.current_auction
        coins = info.self_player.coins
        if card is None:
            return 0

        if card.type is AuctionType.LOAN:
            # Bid the full loan-inclusive budget so we usually win the debt.
            return coins + card.value

        if card.type is AuctionType.INVEST:
            # Investments return the bid plus a bonus — that raises score.
            return 0

        # Treasure: dump every coin. Overpaying converts cash into gems and
        # usually loses value; also empties the wallet so coins cannot score.
        return coins

    def choose_hidden_gem(self, info: BotInfo, bids: Mapping[int, int]) -> int:
        hand = info.self_player.hidden_gems
        if not hand:
            return 0

        owned = Counter(info.self_player.won_gems)
        display = Counter(info.value_display)
        # Prefer revealing a gem that most lowers the chart price of colors we
        # already own (or are about to care about). Tie-break: crash our most
        # held color.
        best_index = 0
        best_score = float("inf")
        for index, gem in enumerate(hand):
            after = display.copy()
            after[gem] += 1
            # Approximate our collection's value after this reveal's price move.
            collection_value = sum(
                info.value_chart.get_value(min(6, after[color])) * owned[color]
                for color in STANDARD_GEMS
            )
            # Slightly prefer revealing a color we own a lot of, so that color
            # gets inflated in the display and (on charts like B/D) can crash.
            collection_value -= 0.01 * owned[gem]
            if collection_value < best_score:
                best_score = collection_value
                best_index = index
        return best_index

    def on_round_end(self, info: BotInfo, result: RoundResult) -> None:
        self.rounds_seen += 1
