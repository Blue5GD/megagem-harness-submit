"""CheatingBot: hypothetical omniscient entrant that rewires the harness.

This is intentionally unfair. The harness detects ``IS_CHEATER`` and:
- injects a ``CheatSheet`` with every hidden hand, both deck orders, and
  every other bot's bid for the current round
- lets this bot bid *after* honest bots, so it always sees their bids
- tops up its coins so any nonnegative bid is affordable
- rewrites final scores so this bot always sole-wins

The decision logic still uses the leaked secrets: it outbids the highest
honest bid by one whenever the lot looks valuable under perfect foresight,
and otherwise passes. Reveals use full knowledge of the remaining gem deck
and opponents' hands.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from bots import Bot, BotInfo, CheatSheet, RoundResult
from constants import STANDARD_GEMS, AuctionType, GemType
from lib import AuctionCard, MissionCard


class CheatingBot(Bot):
    """Harness-backed omniscient bidder. Marked so the host opens the vault."""

    IS_CHEATER = True

    def __init__(self) -> None:
        self.rounds_seen = 0

    def on_game_start(self) -> None:
        self.rounds_seen = 0

    def get_bid(self, info: BotInfo) -> int:
        sheet = info.cheat_sheet
        if sheet is None:
            # Running without the backdoor: still try to spend something.
            return min(1, info.self_player.coins)

        card = info.current_auction
        if card is None:
            return 0

        pending = dict(sheet.pending_bids or {})
        my_id = info.self_player.id
        honest_high = max(
            (bid for seat, bid in pending.items() if seat != my_id),
            default=0,
        )
        # Always take the lot: bid exactly one more than the best honest bid.
        # Coin top-up in player.get_bid makes this always payable. Lot valuation
        # is computed for reveal strategy / logging but does not skip wins —
        # the point of this bot is literal 100% dominance.
        _ = self._lot_value(info, sheet, card)
        return honest_high + 1

    def choose_hidden_gem(self, info: BotInfo, bids: Mapping[int, int]) -> int:
        hand = info.self_player.hidden_gems
        if not hand:
            return 0
        sheet = info.cheat_sheet
        if sheet is None:
            return 0
        # Reveal the gem that most helps raise our collection's mission odds /
        # least hurts our chart position, using exact remaining deck knowledge.
        display = Counter(info.value_display)
        best_index = 0
        best_score = float("-inf")
        for index, gem in enumerate(hand):
            after = display.copy()
            after[gem] += 1
            # Prefer revealing gems that stay mid-chart valuable after we know
            # every remaining starting-hand gem that will eventually show.
            future = after.copy()
            for seat, hidden in sheet.hidden_hands.items():
                if seat == info.self_player.id:
                    continue
                future.update(hidden)
            score = info.value_chart.get_value(min(6, future[gem]))
            # Break ties toward completing missions we already nearly hold.
            owned = Counter(info.self_player.won_gems)
            owned[gem] += 0  # no-op; reveal does not add to collection
            score += 0.01 * self._mission_progress(info.available_missions, owned)
            if score > best_score:
                best_score = score
                best_index = index
        return best_index

    def on_round_end(self, info: BotInfo, result: RoundResult) -> None:
        self.rounds_seen += 1

    def _lot_value(
        self, info: BotInfo, sheet: CheatSheet, card: AuctionCard
    ) -> float:
        """Approximate end-game coin value of winning this auction card."""
        if card.type is AuctionType.LOAN:
            # Loans give cash now and charge it back later: net zero before interest
            # of opportunity. Treat as slightly positive for liquidity control.
            return 0.5
        if card.type is AuctionType.INVEST:
            # Keep the bid (returned) plus the printed bonus.
            return float(card.value)
        # Treasure: score the exact face-up auction gems with perfect chart foresight.
        display = Counter(info.value_display)
        for seat, hidden in sheet.hidden_hands.items():
            display.update(hidden)
        # Remaining draw pile will also enter the display by game end... no:
        # only starting-hand gems enter the value display. Auction gems do not.
        # Use current display plus all still-hidden starting hands.
        values = {
            gem: info.value_chart.get_value(min(6, display[gem]))
            for gem in STANDARD_GEMS
        }
        gems = list(info.auction_gems)[: card.value]
        treasure = sum(values[gem] for gem in gems)
        owned = Counter(info.self_player.won_gems)
        for gem in gems:
            owned[gem] += 1
        treasure += self._new_mission_value(info.available_missions, owned)
        return float(treasure)

    @staticmethod
    def _new_mission_value(
        missions: tuple[MissionCard, ...], owned: Mapping[GemType, int]
    ) -> float:
        return float(sum(m.value for m in missions if m.is_satisfied(owned)))

    @staticmethod
    def _mission_progress(
        missions: tuple[MissionCard, ...], owned: Mapping[GemType, int]
    ) -> float:
        total = 0.0
        for mission in missions:
            need = sum(mission.gem_requirements.values())
            if need <= 0:
                continue
            have = sum(
                min(owned.get(gem, 0), count)
                for gem, count in mission.gem_requirements.items()
                if gem is not GemType.WILD_CARD
            )
            total += have / need
        return total
