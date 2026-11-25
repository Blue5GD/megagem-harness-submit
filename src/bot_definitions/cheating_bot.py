"""CheatingBot: omniscient bidder that still pays its own coins.

This is intentionally unfair. The harness detects ``IS_CHEATER`` and:
- injects a ``CheatSheet`` with every hidden hand, both deck orders, and
  every other bot's bid for the current round
- lets this bot bid *after* honest bots, so it always sees their bids

Coins and final scores are normal. The edge is information: exact final
chart prices, exact win cost (honest_high + 1), mission completions, and
the remaining auction deck. It only buys when surplus is real, and it
keeps a coin reserve for later treasures so it does not go broke early.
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
    # Coins kept back per remaining treasure auction, unless surplus is huge.
    RESERVE_PER_TREASURE = 2
    # Surplus that may break the reserve.
    BREAK_RESERVE_SURPLUS = 10

    def __init__(self) -> None:
        self.rounds_seen = 0

    def on_game_start(self) -> None:
        self.rounds_seen = 0

    def get_bid(self, info: BotInfo) -> int:
        sheet = info.cheat_sheet
        if sheet is None:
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
        need = honest_high + 1
        coins = info.self_player.coins
        limit = coins + (card.value if card.type is AuctionType.LOAN else 0)
        if need > limit:
            return 0

        prize = self._lot_value(info, sheet, card)
        surplus = prize - need
        reserve = self._reserve(info, sheet)

        if card.type is AuctionType.INVEST:
            # Bid returns; profit is the bonus. Do not lock most of our cash.
            if need > coins:
                return 0
            if prize <= 0:
                return 0
            if need > max(2, coins // 3) and surplus < self.BREAK_RESERVE_SURPLUS:
                return 0
            if surplus >= 0:
                return need
            return 0

        if card.type is AuctionType.LOAN:
            # Settlement nets -need coins. Take cheap liquidity, especially when
            # broke relative to the reserve we want for later treasures.
            net_cash = card.value - need
            if need <= 2 and net_cash >= 0:
                return need
            if coins < reserve and net_cash >= 3 and need <= max(4, card.value // 2):
                return need
            return 0

        # Treasure.
        if need > coins:
            return 0
        if surplus < 0:
            return 0
        # Keep powder dry unless the deal is excellent.
        if coins - need < reserve and surplus < self.BREAK_RESERVE_SURPLUS:
            return 0
        return need

    def choose_hidden_gem(self, info: BotInfo, bids: Mapping[int, int]) -> int:
        hand = info.self_player.hidden_gems
        if not hand:
            return 0
        sheet = info.cheat_sheet
        if sheet is None:
            return 0

        final = self._final_display(info, sheet)
        owned = Counter(info.self_player.won_gems)
        best_index = 0
        best_score = float("-inf")
        for index, gem in enumerate(hand):
            color_value = info.value_chart.get_value(min(6, final[gem]))
            # Prefer revealing colors we do not collect (hurt rivals more).
            score = -color_value
            score += 0.25 * owned[gem] * color_value
            score += 0.01 * self._mission_progress(info.available_missions, owned)
            if score > best_score:
                best_score = score
                best_index = index
        return best_index

    def on_round_end(self, info: BotInfo, result: RoundResult) -> None:
        self.rounds_seen += 1

    def _reserve(self, info: BotInfo, sheet: CheatSheet) -> int:
        """Coins to keep for later treasure fights."""
        remaining = sum(
            1 for card in sheet.auction_deck if card.type is AuctionType.AUCTION
        )
        return min(
            info.self_player.coins,
            remaining * self.RESERVE_PER_TREASURE,
        )

    def _final_display(
        self, info: BotInfo, sheet: CheatSheet
    ) -> Counter[GemType]:
        """Exact end-of-game value-display counts (every starting-hand gem)."""
        display = Counter(info.value_display)
        for _seat, hidden in sheet.hidden_hands.items():
            display.update(hidden)
        return display

    def _lot_value(
        self, info: BotInfo, sheet: CheatSheet, card: AuctionCard
    ) -> float:
        """Exact end-game coin value of winning this auction card."""
        if card.type is AuctionType.LOAN:
            return float(card.value)
        if card.type is AuctionType.INVEST:
            return float(card.value)

        display = self._final_display(info, sheet)
        values = {
            gem: info.value_chart.get_value(min(6, display[gem]))
            for gem in STANDARD_GEMS
        }
        gems = list(info.auction_gems)[: card.value]
        treasure = float(sum(values[gem] for gem in gems))
        owned = Counter(info.self_player.won_gems)
        before_missions = self._new_mission_value(info.available_missions, owned)
        before_progress = self._mission_progress(info.available_missions, owned)
        for gem in gems:
            owned[gem] += 1
        treasure += (
            self._new_mission_value(info.available_missions, owned) - before_missions
        )
        treasure += 0.4 * (
            self._mission_progress(info.available_missions, owned) - before_progress
        )
        treasure += self._denial_value(info, sheet, gems, values)
        return treasure

    def _denial_value(
        self,
        info: BotInfo,
        sheet: CheatSheet,
        gems: list[GemType],
        values: Mapping[GemType, int],
    ) -> float:
        """Extra willingness to pay when a close rival would gain a lot."""
        my_owned = Counter(info.self_player.won_gems)
        my_base = float(sum(values[g] * n for g, n in my_owned.items()))
        my_base += float(info.self_player.coins + info.self_player.invested_coins)
        my_base += self._new_mission_value(info.available_missions, my_owned)

        best = 0.0
        for player in info.other_players:
            owned = Counter(player.won_gems)
            base = float(sum(values[g] * n for g, n in owned.items()))
            base += float(player.coins + player.invested_coins)
            base += self._new_mission_value(info.available_missions, owned)
            after = owned.copy()
            for gem in gems:
                after[gem] += 1
            gain = float(sum(values[g] for g in gems))
            gain += self._new_mission_value(info.available_missions, after) - (
                self._new_mission_value(info.available_missions, owned)
            )
            if base + gain >= my_base - 8:
                best = max(best, 0.65 * gain)
        return best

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
