"""A/A simulation: how often Flagsmith's own engine calls a winner or loser between two identical
versions, when the results are checked as data comes in versus looked at once at the end.

Uses fsstats.py, Flagsmith's api/experimentation/stats.py from release v2.295.0, unchanged.
Conversion rate 10% in both arms, 4,000 simulated experiments per row, seed 0. A "call" is a
chance to win above 95% (win) or below 5% (lose), the threshold Flagsmith's docs use, checked
only once Flagsmith would show results (50 identities and 5 conversions per arm).

    python3 evidence/aa-peeking/peeking.py
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fsstats import VariantStats, compare_to_control  # noqa: E402


def run(p=0.10, n_max=1000, step=50, seed=0, trials=4000):
    rng = random.Random(seed)
    peek_call = win = lose = 0
    for _ in range(trials):
        c = t = 0
        called = False
        for n in range(1, n_max + 1):
            c += rng.random() < p
            t += rng.random() < p
            if n % step == 0 and n >= 50 and c >= 5 and t >= 5 and not called:
                r = compare_to_control(VariantStats(n, c, c), VariantStats(n, t, t))
                if r and (r.chance_to_win > 0.95 or r.chance_to_win < 0.05):
                    called = True
        r = compare_to_control(VariantStats(n_max, c, c), VariantStats(n_max, t, t))
        peek_call += called
        win += r.chance_to_win > 0.95
        lose += r.chance_to_win < 0.05
    print(f"{n_max:>5} per arm, checked every {step}: a call at some check in {peek_call / trials:.1%}; "
          f"one look at the end: win {win / trials:.1%}, lose {lose / trials:.1%}")


if __name__ == "__main__":
    for n in (300, 1000, 5000):
        run(n_max=n, step=50 if n <= 1000 else 250)
