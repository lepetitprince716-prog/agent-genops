"""Balance version and scene coverage; select the most informative eligible pair."""
import itertools
import random
from collections import Counter

import numpy as np

from scale import fit

CREDIT = {'left': 1., 'tie': .5, 'right': 0.}


def wins_matrix(n, rows):
    wins = np.zeros((n, n))
    for row in rows:
        _, a, b = row['trial']
        credit = CREDIT[row['choice']]
        wins[a, b] += credit
        wins[b, a] += 1 - credit
    return wins


def next_trial(n, scenes, seed, rows):
    rng = random.Random(f'{seed}:{len(rows)}')
    wins = wins_matrix(n, rows)
    scores, covariance = fit(wins)
    counts = wins + wins.T
    edges = list(itertools.combinations(range(n), 2))
    # Cover every pair once before repeating any pair.
    least = min(counts[a, b] for a, b in edges)
    eligible = [(a, b) for a, b in edges if counts[a, b] == least]

    def gain(edge):
        a, b = edge
        p = 1 / (1 + np.exp(scores[b] - scores[a]))
        variance = covariance[a, a] + covariance[b, b] - 2 * covariance[a, b]
        return .5 * np.log1p(p * (1 - p) * variance)

    gains = [gain(edge) for edge in eligible]
    best = max(gains)
    a, b = rng.choice([e for e, g in zip(eligible, gains) if g >= best - 1e-12])
    uses = Counter()
    for row in rows:
        scene, left, right = row['trial']
        if {left, right} == {a, b}:
            uses[scene] += 1
    fewest = min(uses[i] for i in range(scenes))
    scene = rng.choice([i for i in range(scenes) if uses[i] == fewest])
    return [scene, a, b] if rng.randrange(2) else [scene, b, a]
