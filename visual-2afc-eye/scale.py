"""Centered Bradley–Terry scores and Laplace covariance in log-odds units."""
import numpy as np


def fit(wins, prior_sd=2.5):
    wins = np.asarray(wins, dtype=float)
    n = len(wins)
    counts = wins + wins.T
    scores = np.zeros(n)
    precision = 1 / prior_sd**2
    prior = precision * np.eye(n)
    for _ in range(50):
        p = 1 / (1 + np.exp(np.clip(scores[None, :] - scores[:, None], -50, 50)))
        info = counts * p * (1 - p)
        hessian = np.diag(info.sum(axis=1)) - info + prior
        gradient = (wins - counts * p).sum(axis=1) - precision * scores
        step = np.linalg.solve(hessian, gradient)
        size = np.max(abs(step))
        if size < 1e-8:
            break
        scores += step / max(1, size / 3)
    else:
        raise ArithmeticError('BT fit did not converge')
    covariance = np.linalg.inv(hessian) - np.ones((n, n)) / (n * precision)
    return scores - scores.mean(), covariance
