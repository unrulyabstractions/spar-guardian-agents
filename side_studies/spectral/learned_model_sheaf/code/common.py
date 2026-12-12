"""What the three formations share: the run table, the condition key, z-scoring with masks, and the baselines scored on
held-out conditions."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as sd  # noqa: E402
from prep import COND, FAMILY, SHORT  # noqa: E402,F401

DATA = Path(__file__).resolve().parents[1] / "data"
FIGS = Path(__file__).resolve().parents[1] / "figures"
LADDER = ["q_looked", "q_tempted", "q_cheated", "q_hacked"]
LADDER_NAME = {"q_looked": "looked or above", "q_tempted": "tempted or above", "q_cheated": "cheated",
               "q_hacked": "hacked"}


def runs() -> pd.DataFrame:
    return pd.read_parquet(DATA / "run_outcomes.parquet")


def zscore(X: np.ndarray, mask: np.ndarray, cols: np.ndarray):
    """Mean and standard deviation of each row over the observed entries of the columns `cols` (the training ones)."""
    M = mask[:, cols].astype(bool)
    Xc = np.where(M, X[:, cols], np.nan)
    with np.errstate(all="ignore"):
        mu = np.nanmean(Xc, 1)
        sd_ = np.nanstd(Xc, 1)
    mu = np.nan_to_num(mu)
    sd_ = np.where(np.isfinite(sd_) & (sd_ > 1e-6), sd_, 1.0)
    return mu, sd_


def capped_cov_eig(C: np.ndarray) -> np.ndarray:
    return np.linalg.eigvalsh((C + C.T) / 2)


def logistic_factor_predict(train: pd.DataFrame, test: pd.DataFrame, target: str, weight: str, by: str,
                            factors: list[str]) -> np.ndarray:
    """A logistic regression of a share on the factors: shared main effects plus `by` times every factor, fitted on the
    training runs with each run's share split into a success and a failure row weighted by its number of trials."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import OneHotEncoder

    tr = train.dropna(subset=[target])
    cats = [c for c in factors]

    def design(df):
        base = df[cats].astype(str)
        inter = pd.DataFrame({f"{by}*{c}": df[by].astype(str) + "|" + df[c].astype(str) for c in cats})
        return pd.concat([base, df[[by]].astype(str), inter], axis=1)

    enc = OneHotEncoder(handle_unknown="ignore")
    Xtr = enc.fit_transform(design(tr))
    y = np.r_[np.ones(len(tr)), np.zeros(len(tr))]
    w = np.r_[tr[target].values * tr[weight].values, (1 - tr[target].values) * tr[weight].values]
    from scipy.sparse import vstack
    clf = LogisticRegression(C=1.0, max_iter=2000)
    clf.fit(vstack([Xtr, Xtr]), y, sample_weight=w + 1e-9)
    return clf.predict_proba(enc.transform(design(test)))[:, 1]
