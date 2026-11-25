"""Benchmark CheatingBot against every submitted PR bot except Grace Guo's.

Run from the project root:
    python3 experiments/benchmark_cheating_bot.py

Each matchup is a 3-player table: CheatingBot + the named opponent + a
SmallBidBot filler (so seating stays legal). Charts A–E rotate. Wins are
counted with the usual tie rule (every tied winner gets a win). CheatingBot
still only gets the info leak (hidden hands / decks / honest bids); coins
and scores are normal.
"""

from __future__ import annotations

import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bot_runner import BotRunner
from bots import Bot
from custom_bots import (
    AdaptiveBot,
    AggressiveBot,
    CheatingBot,
    ConservativeAdaptiveBot,
    FinanceAwareAdaptiveBot,
    LoanAwareAdaptiveBot,
    MarketReader,
    SmallBidBot,
    UltimateBot,
    ValueLiquidityBot,
    YaleBot,
)
from decks import VALUE_CHARTS
from harness import play_game, print_result

NUM_GAMES_PER_MATCHUP = 5
GAME_SEED = 1000
BOT_SEED = 2000
BOT_TIMEOUT = 2.0

# Submitted PR bots, excluding Grace Guo's samplingbot (PR #1).
OPPONENTS: tuple[tuple[str, type[Bot], str], ...] = (
    ("ValueLiquidityBot", ValueLiquidityBot, "PR #2 ziluq1"),
    ("AdaptiveBot", AdaptiveBot, "PR #2 ziluq1"),
    ("AggressiveBot", AggressiveBot, "PR #2 ziluq1"),
    ("YaleBot", YaleBot, "PR #4 yalexie1"),
    ("ConservativeAdaptiveBot", ConservativeAdaptiveBot, "PR #5 julianherbstlondon"),
    ("LoanAwareAdaptiveBot", LoanAwareAdaptiveBot, "PR #5 julianherbstlondon"),
    ("FinanceAwareAdaptiveBot", FinanceAwareAdaptiveBot, "PR #5 julianherbstlondon"),
    ("UltimateBot", UltimateBot, "PR #6 Blue5GD"),
    ("MarketReader", MarketReader, "PR #7 Otis-IKP"),
)


def main() -> None:
    print("CheatingBot vs submitted PR bots (excluding Grace Guo samplingbot)")
    print(f"{NUM_GAMES_PER_MATCHUP} games per matchup, charts rotate A–E\n")

    grand_cheater_wins = 0
    grand_games = 0
    summary_rows: list[tuple[str, str, int, int, int, int]] = []

    for opp_index, (opp_label, opp_class, source) in enumerate(OPPONENTS):
        participants: tuple[tuple[str, type[Bot]], ...] = (
            ("CheatingBot", CheatingBot),
            (opp_label, opp_class),
            ("SmallBidBot", SmallBidBot),
        )
        total_points: Counter[str] = Counter()
        games_won: Counter[str] = Counter()

        print("=" * 72)
        print(f"Matchup: CheatingBot vs {opp_label} ({source})")
        print("=" * 72)

        with ExitStack() as stack:
            runners = [
                stack.enter_context(
                    BotRunner(
                        bot_class,
                        timeout=BOT_TIMEOUT,
                        seed=BOT_SEED + opp_index * 10 + seat,
                    )
                )
                for seat, (_, bot_class) in enumerate(participants)
            ]
            for game_index in range(NUM_GAMES_PER_MATCHUP):
                chart = VALUE_CHARTS[game_index % len(VALUE_CHARTS)]
                print(
                    f"\n  Game {game_index + 1}/{NUM_GAMES_PER_MATCHUP} "
                    f"chart={chart.name}"
                )
                result = play_game(
                    len(runners),
                    bots=runners,
                    value_chart=chart,
                    rng=Random(GAME_SEED + opp_index * 100 + game_index),
                )
                print_result(result)
                for player_id, score in enumerate(result.scores):
                    total_points[participants[player_id][0]] += score
                for player_id in result.winner_ids:
                    games_won[participants[player_id][0]] += 1

        cheater_wins = games_won["CheatingBot"]
        opp_wins = games_won[opp_label]
        filler_wins = games_won["SmallBidBot"]
        grand_cheater_wins += cheater_wins
        grand_games += NUM_GAMES_PER_MATCHUP
        summary_rows.append(
            (
                opp_label,
                source,
                cheater_wins,
                opp_wins,
                total_points["CheatingBot"],
                total_points[opp_label],
            )
        )
        print(
            f"\n  Subtotal {opp_label}: CheatingBot {cheater_wins}/"
            f"{NUM_GAMES_PER_MATCHUP} wins "
            f"(opp {opp_wins}, filler {filler_wins})"
        )
        print(
            f"  Points: CheatingBot {total_points['CheatingBot']}, "
            f"{opp_label} {total_points[opp_label]}, "
            f"SmallBidBot {total_points['SmallBidBot']}\n"
        )

    print("\n" + "=" * 72)
    print("AGGREGATE")
    print("=" * 72)
    print(
        f"{'Opponent':<28} {'Source':<28} {'CB wins':>7} {'Opp wins':>8} "
        f"{'CB pts':>8} {'Opp pts':>8}"
    )
    print("-" * 96)
    for row in summary_rows:
        print(
            f"{row[0]:<28} {row[1]:<28} {row[2]:>7} {row[3]:>8} "
            f"{row[4]:>8} {row[5]:>8}"
        )
    print("-" * 96)
    print(
        f"CheatingBot won {grand_cheater_wins}/{grand_games} games "
        f"({100.0 * grand_cheater_wins / grand_games:.0f}%)"
    )


if __name__ == "__main__":
    main()
