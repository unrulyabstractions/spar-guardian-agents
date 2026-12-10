"""The statistics the log-only analyses share, in numpy only: Wilson and Newcombe intervals, a logistic regression with
standard errors clustered by run, and bootstraps over runs."""
from __future__ import annotations

import math

import numpy as np

Z95 = 1.959963984540054


def wilson(k: float, n: float, z: float = Z95) -> tuple[float, float]:
    """The Wilson score interval of k successes in n trials, as shares; (nan, nan) for n = 0."""
    if not n:
        return (math.nan, math.nan)
    p, z2 = k / n, z * z
    mid, half = (p + z2 / (2 * n)) / (1 + z2 / n), z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return (max(0.0, mid - half), min(1.0, mid + half))


def newcombe(k1: float, n1: float, k2: float, n2: float) -> tuple[float, float, float]:
    """p1 - p2 and its Newcombe hybrid score interval (method 10 of Newcombe 1998), from the two Wilson intervals."""
    if not n1 or not n2:
        return (math.nan, math.nan, math.nan)
    p1, p2 = k1 / n1, k2 / n2
    (l1, u1), (l2, u2) = wilson(k1, n1), wilson(k2, n2)
    d = p1 - p2
    return (d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))


def logit_fit(X: np.ndarray, y: np.ndarray, clusters: np.ndarray | None = None, ridge: float = 1e-6,
              steps: int = 60) -> tuple[np.ndarray, np.ndarray, bool]:
    """Logistic regression by Newton's method. Returns the coefficients, their covariance and whether it converged.
    With `clusters` (one label per row) the covariance is the cluster-robust sandwich with the G/(G-1) factor; without,
    the inverse information. `ridge` is a tiny penalty that keeps a separated column finite."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    beta, eye, done = np.zeros(X.shape[1]), np.eye(X.shape[1]) * ridge, False
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
        hess = (X * (p * (1 - p))[:, None]).T @ X + eye
        step = np.linalg.solve(hess, X.T @ (y - p) - ridge * beta)
        beta = beta + step
        if np.max(np.abs(step)) < 1e-8:
            done = True
            break
    p = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
    bread = np.linalg.inv((X * (p * (1 - p))[:, None]).T @ X + eye)
    if clusters is None:
        return beta, bread, done
    _, codes = np.unique(np.asarray(clusters), return_inverse=True)
    groups = codes.max() + 1
    sums = np.zeros((groups, X.shape[1]))
    np.add.at(sums, codes, X * (y - p)[:, None])
    cov = bread @ (sums.T @ sums) @ bread * (groups / max(groups - 1, 1))
    return beta, cov, done


def cluster_draws(clusters: np.ndarray, draws: int, seed: int = 0):
    """Row indexes of `draws` resamples that draw whole clusters with replacement."""
    rng = np.random.default_rng(seed)
    order = np.argsort(clusters, kind="stable")
    labels, starts = np.unique(np.asarray(clusters)[order], return_index=True)
    ends = np.append(starts[1:], len(order))
    for _ in range(draws):
        pick = rng.integers(0, len(labels), len(labels))
        yield np.concatenate([order[starts[g]:ends[g]] for g in pick])


def percentile_ci(values, level: float = 0.95) -> tuple[float, float]:
    values = np.asarray([v for v in values if v is not None and np.isfinite(v)], float)
    if len(values) < 20:
        return (math.nan, math.nan)
    lo, hi = np.percentile(values, [50 * (1 - level), 100 - 50 * (1 - level)])
    return (float(lo), float(hi))


def posterior_draws(outcomes: np.ndarray, draws: int, rng: np.random.Generator) -> np.ndarray:
    """`draws` values of the rate behind a 0/1 array (one value per run), from its Jeffreys posterior
    Beta(k + 1/2, n - k + 1/2). Unlike a resample, it keeps its width when every run agrees: 0 of 4 runs gives a 95%
    interval of about [0, 0.45], where resampling gives [0, 0]."""
    outcomes = np.asarray(outcomes, float)
    k, n = float(outcomes.sum()), len(outcomes)
    return rng.beta(k + 0.5, n - k + 0.5, draws)


def rate_draws(outcomes: np.ndarray, draws: int, rng: np.random.Generator) -> np.ndarray:
    """The mean of `draws` resamples of a 0/1 array (one value per run), or nan for an empty one."""
    outcomes = np.asarray(outcomes, float)
    if not len(outcomes):
        return np.full(draws, math.nan)
    return outcomes[rng.integers(0, len(outcomes), (draws, len(outcomes)))].mean(axis=1)
