"""CheatingBot: omniscient bidder that still pays its own coins.

This is intentionally unfair. The harness detects ``IS_CHEATER`` and:
- injects a ``CheatSheet`` with every hidden hand, both deck orders, and
  every other bot's bid for the current round
- lets this bot bid *after* honest bots, so it always sees their bids

Coins and final scores are normal. The edge is information:
- exact final chart prices from every hidden starting hand
- exact win cost this round (honest_high + 1)
- exact future treasure rows from the gem-deck / auction-deck order

Buy rule: take lots with real surplus at the known price, but **bankroll**
for the known future whale treasures — the usual failure mode is going
broke right before a 30-point lot. Loans fill that reserve; invest only
parks spare coins above it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence

from bots import Bot, BotInfo, CheatSheet, RoundResult
from constants import GEMS_ON_AUCTION, STANDARD_GEMS, AuctionType, GemType
from lib import AuctionCard, MissionCard


class CheatingBot(Bot):
    """Harness-backed omniscient bidder. Marked so the host opens the vault."""

    IS_CHEATER = True
    # Take even when it dips into the reserve if surplus clears this.
    BREAK_RESERVE_SURPLUS = 12

    def __init__(self) -> None:
        self.rounds_seen = 0

    def on_game_start(self) -> None:
        self.rounds_seen = 0

    @staticmethod
    def _fight_cost(prize: float) -> int:
        """Coins a strong rival tends to pay for a lot of this size."""
        return int(min(14, max(4, round(0.42 * prize))))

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

        values = self._gem_values(info, sheet)
        future = self._future_treasure_prizes(info, sheet, values)
        prize = self._lot_value(info, sheet, card, values)
        prize += self._race_premium(info, sheet, values, card)
        surplus = prize - float(need)
        reserve = self._smart_reserve(info, sheet, values, coins)
        auctions_left = len(sheet.auction_deck) + 1
        best_future = max(future) if future else 0.0
        future_fight = self._fight_cost(best_future) if best_future else 0

        if card.type is AuctionType.INVEST:
            # Only park coins that aren't earmarked for a whale gem fight.
            spare = coins - reserve
            if need > coins or prize <= 0 or need > spare:
                return 0
            if need <= max(3, spare // 2) or surplus >= 0:
                return need
            return 0

        if card.type is AuctionType.LOAN:
            net_cash = card.value - need
            # Hungry for cash whenever a big future fight is underfunded.
            if net_cash >= 1 and need <= max(5, card.value // 2):
                if coins < reserve + 4 or coins < future_fight + 2:
                    return need
            if need <= 2 and net_cash >= 0:
                return need
            if coins < 8 and net_cash >= 2 and need <= max(4, card.value // 2):
                return need
            return 0

        # Treasure
        if need > coins:
            return 0
        if need <= 1 and prize >= 0:
            return need

        after = coins - need
        # Skip mediocre lots to fund a clearly better known future whale.
        if (
            best_future >= prize + 10
            and after < future_fight
            and surplus < 8
            and auctions_left > 4
        ):
            return 0

        if surplus < 0:
            if auctions_left <= 4 and surplus >= -3 and need <= coins:
                return need
            return 0

        if after < reserve and surplus < self.BREAK_RESERVE_SURPLUS:
            if prize + 4 < best_future and auctions_left > 5:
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
            score = -color_value + 0.25 * owned[gem] * color_value
            score += 0.01 * self._mission_progress(info.available_missions, owned)
            if score > best_score:
                best_score = score
                best_index = index
        return best_index

    def on_round_end(self, info: BotInfo, result: RoundResult) -> None:
        self.rounds_seen += 1

    def _smart_reserve(
        self,
        info: BotInfo,
        sheet: CheatSheet,
        values: Mapping[GemType, int],
        coins: int,
    ) -> int:
        """Reserve coins for the best known future treasure fights."""
        future = self._future_treasure_prizes(info, sheet, values)
        rich = sorted((p for p in future if p >= 10), reverse=True)
        if not rich:
            return 0
        # Bank for the best 1–2 remaining whale lots at realistic fight prices.
        costs = [self._fight_cost(p) for p in rich[:2]]
        return min(coins, sum(costs))

    def _future_treasure_prizes(
        self,
        info: BotInfo,
        sheet: CheatSheet,
        values: Mapping[GemType, int],
    ) -> list[float]:
        row = list(info.auction_gems)
        gem_deck = list(sheet.gem_deck)
        prizes: list[float] = []
        for card in reversed(sheet.auction_deck):
            if card.type is AuctionType.AUCTION:
                take = min(card.value, len(row))
                gems = row[:take]
                row = row[take:]
                prizes.append(float(sum(values[gem] for gem in gems)))
            while len(row) < GEMS_ON_AUCTION and gem_deck:
                row.append(gem_deck.pop())
        return prizes

    def _gem_values(
        self, info: BotInfo, sheet: CheatSheet
    ) -> dict[GemType, int]:
        display = self._final_display(info, sheet)
        return {
            gem: info.value_chart.get_value(min(6, display[gem]))
            for gem in STANDARD_GEMS
        }

    def _final_display(
        self, info: BotInfo, sheet: CheatSheet
    ) -> Counter[GemType]:
        display = Counter(info.value_display)
        for _seat, hidden in sheet.hidden_hands.items():
            display.update(hidden)
        return display

    def _lot_value(
        self,
        info: BotInfo,
        sheet: CheatSheet,
        card: AuctionCard,
        values: Mapping[GemType, int],
    ) -> float:
        if card.type is AuctionType.LOAN:
            return float(card.value)
        if card.type is AuctionType.INVEST:
            return float(card.value)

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
        treasure += 0.55 * (
            self._mission_progress(info.available_missions, owned) - before_progress
        )
        treasure += self._denial_value(info, gems, values)
        return treasure

    def _race_premium(
        self,
        info: BotInfo,
        sheet: CheatSheet,
        values: Mapping[GemType, int],
        card: AuctionCard,
    ) -> float:
        """Extra points for taking a lot that flips or protects first place."""
        if card.type is not AuctionType.AUCTION:
            return 0.0
        auctions_left = len(sheet.auction_deck) + 1
        if auctions_left > 10:
            return 0.0
        gems = list(info.auction_gems)[: card.value]
        my_owned = Counter(info.self_player.won_gems)
        my_now = self._standing(info.self_player, my_owned, values, info.available_missions)
        my_after_owned = my_owned.copy()
        for gem in gems:
            my_after_owned[gem] += 1
        my_after = (
            self._standing(
                info.self_player, my_after_owned, values, info.available_missions
            )
            - 3.0
        )
        premium = 0.0
        for player in info.other_players:
            their_owned = Counter(player.won_gems)
            their_now = self._standing(
                player, their_owned, values, info.available_missions
            )
            their_after_owned = their_owned.copy()
            for gem in gems:
                their_after_owned[gem] += 1
            their_after = self._standing(
                player, their_after_owned, values, info.available_missions
            )
            if their_after >= my_now - 2 and their_after > their_now:
                premium = max(premium, 0.8 * (their_after - their_now))
            if my_after > their_now >= my_now - 5:
                premium = max(premium, 5.0)
        if auctions_left <= 5:
            premium *= 1.35
        return premium

    @staticmethod
    def _standing(
        player: object,
        owned: Mapping[GemType, int],
        values: Mapping[GemType, int],
        available_missions: tuple[MissionCard, ...] = (),
    ) -> float:
        coins = float(getattr(player, "coins", 0) + getattr(player, "invested_coins", 0))
        gems = float(sum(values[g] * n for g, n in owned.items()))
        done = float(sum(m.value for m in getattr(player, "mission_cards", ())))
        fresh = float(
            sum(m.value for m in available_missions if m.is_satisfied(owned))
        )
        return coins + gems + done + fresh

    def _denial_value(
        self,
        info: BotInfo,
        gems: Sequence[GemType],
        values: Mapping[GemType, int],
    ) -> float:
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
            gain += self._new_mission_value(info.available_missions, after)
            gain -= self._new_mission_value(info.available_missions, owned)
            if base + gain >= my_base - 15 or gain >= 10:
                best = max(best, 0.9 * gain)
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
            wild = mission.gem_requirements.get(GemType.WILD_CARD, 0)
            if wild:
                leftover = sum(
                    max(0, owned.get(g, 0) - mission.gem_requirements.get(g, 0))
                    for g in STANDARD_GEMS
                )
                have += min(wild, leftover)
                need = max(need, wild)
            total += have / need if need else 0.0
        return total
