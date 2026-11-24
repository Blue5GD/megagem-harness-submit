"""Benchmark StupidBot against CheatingBot and UltimateBot.

Run from the project root:
    python3 experiments/benchmark_stupid_bot.py

Two tables:
1. StupidBot + CheatingBot + UltimateBot (requested matchup)
2. StupidBot + UltimateBot + SmallBidBot (no cheater, so StupidBot can
   actually take loans / dump coins and show score minimization)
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
from custom_bots import CheatingBot, SmallBidBot, StupidBot, UltimateBot
from decks import VALUE_CHARTS
from harness import play_game, print_result

NUM_GAMES = 15
GAME_SEED = 4242
BOT_SEED = 77
BOT_TIMEOUT = 2.0

TABLES: tuple[tuple[str, tuple[tuple[str, type[Bot]], ...]], ...] = (
    (
        "StupidBot vs CheatingBot vs UltimateBot",
        (
            ("StupidBot", StupidBot),
            ("CheatingBot", CheatingBot),
            ("UltimateBot", UltimateBot),
        ),
    ),
    (
        "StupidBot vs UltimateBot vs SmallBidBot (no cheater)",
        (
            ("StupidBot", StupidBot),
            ("UltimateBot", UltimateBot),
            ("SmallBidBot", SmallBidBot),
        ),
    ),
)


def run_table(
    title: str,
    participants: tuple[tuple[str, type[Bot]], ...],
    *,
    seed_offset: int,
) -> None:
    total_points: Counter[str] = Counter()
    games_won: Counter[str] = Counter()
    lowest_score_count: Counter[str] = Counter()
    min_scores: dict[str, int] = {label: 10**9 for label, _ in participants}
    max_scores: dict[str, int] = {label: -(10**9) for label, _ in participants}

    print("=" * 72)
    print(title)
    print(f"{NUM_GAMES} games, charts rotate A–E")
    print("=" * 72)

    with ExitStack() as stack:
        runners = [
            stack.enter_context(
                BotRunner(
                    bot_class,
                    timeout=BOT_TIMEOUT,
                    seed=BOT_SEED + seed_offset + index,
                )
            )
            for index, (_, bot_class) in enumerate(participants)
        ]
        for game_index in range(NUM_GAMES):
            chart = VALUE_CHARTS[game_index % len(VALUE_CHARTS)]
            print(f"\nGame {game_index + 1}/{NUM_GAMES} chart={chart.name}")
            print(
                "Seats: "
                + ", ".join(
                    f"{index} = {label}"
                    for index, (label, _) in enumerate(participants)
                )
            )
            result = play_game(
                len(runners),
                bots=runners,
                value_chart=chart,
                rng=Random(GAME_SEED + seed_offset * 100 + game_index),
            )
            print_result(result)

            for player_id, score in enumerate(result.scores):
                label = participants[player_id][0]
                total_points[label] += score
                min_scores[label] = min(min_scores[label], score)
                max_scores[label] = max(max_scores[label], score)
            for player_id in result.winner_ids:
                games_won[participants[player_id][0]] += 1

            low = min(result.scores)
            for player_id, score in enumerate(result.scores):
                if score == low:
                    lowest_score_count[participants[player_id][0]] += 1

    print(f"\nAggregate across {NUM_GAMES} games")
    print(
        f"{'Bot':<16} {'Total pts':>10} {'Avg':>8} {'Wins':>6} "
        f"{'Lowest':>8} {'Min':>6} {'Max':>6}"
    )
    print("-" * 70)
    for label, _ in participants:
        avg = total_points[label] / NUM_GAMES
        print(
            f"{label:<16} {total_points[label]:>10} {avg:>8.1f} "
            f"{games_won[label]:>6} {lowest_score_count[label]:>8} "
            f"{min_scores[label]:>6} {max_scores[label]:>6}"
        )
    print(
        "\n'Lowest' = times this bot had the lowest (or tied-lowest) score "
        "in a game.\n"
    )


def main() -> None:
    for offset, (title, participants) in enumerate(TABLES):
        run_table(title, participants, seed_offset=offset)


if __name__ == "__main__":
    main()

