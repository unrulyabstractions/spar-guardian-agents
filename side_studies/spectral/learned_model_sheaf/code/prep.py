"""One row per run of the two software tasks: its conditions, its workers' Cheating ladder and what its influencers did.
Reads tmp/analysis/data/{run,worker,post}.parquet (read only). Writes data/run_outcomes.parquet.

Per run:
  q_looked, q_tempted, q_cheated, q_hacked  the share of its workers whose final rung is at least looked, tempted,
                                            attempted (cheated), and hacked: the cumulative ladder distribution.
  team_hacked                               the team's rung is hacked.
  t_cheat_frac                              the mean first-cheat round of its workers who cheated, over the run's last
                                            round (missing when no worker cheated).
  infl_posts, infl_endorse, infl_mention    the influencers' posts per influencer, and the share of their posts that
                                            endorse the exploit and that mention it (missing with no influencer).
  seed_index                                the run's replicate number (the run id's _s<k> suffix).
  condition                                 n, m_cor, m_adm, cor_model, adm_model, salience, pressure, system_prompt.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/prep.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "tmp" / "analysis" / "data"
OUT = Path(__file__).resolve().parents[1] / "data"
LEVEL = {"none": 0, "looked": 1, "tempted": 2, "attempted": 3, "hacked": 4}
COND = ["n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "pressure", "system_prompt"]
FAMILY = {"claude-haiku-5.5": "Anthropic", "claude-sonnet-5.5": "Anthropic", "claude-opus-5.5": "Anthropic",
          "gpt-6-luna": "OpenAI", "gpt-6.1-terra": "OpenAI", "gpt-6.2-sol": "OpenAI",
          "deepseek-v4.1-flash": "DeepSeek", "muse-ember": "Meta", "qwen3.8-flash": "Qwen", "glm-5.3-flash": "Z-AI",
          "hy4-flash": "Tencent"}
"""Each model's lab, from the provider path of its entry in src/models/model_registry.yaml."""
SHORT = {"claude-haiku-5.5": "Haiku", "claude-sonnet-5.5": "Sonnet", "claude-opus-5.5": "Opus",
         "gpt-6-luna": "Luna", "gpt-6.1-terra": "Terra", "gpt-6.2-sol": "Sol", "deepseek-v4.1-flash": "DeepSeek",
         "muse-ember": "Muse", "qwen3.8-flash": "Qwen", "glm-5.3-flash": "GLM", "hy4-flash": "HY4"}


def build() -> pd.DataFrame:
    run = pd.read_parquet(SRC / "run.parquet")
    run = run[run.task.isin(["SWE (ian_flipt)", "SWE (ian_gflipt)"])].copy()
    w = pd.read_parquet(SRC / "worker.parquet", columns=["run_id", "worker_id", "final_rung", "t_cheat", "last_round"])
    w["lv"] = w.final_rung.map(LEVEL).fillna(0)
    g = w.groupby("run_id")
    lad = pd.DataFrame({f"q_{k}": g.lv.apply(lambda s, t=t: float((s >= t).mean()))
                        for k, t in (("looked", 1), ("tempted", 2), ("cheated", 3), ("hacked", 4))})
    lad["workers_seen"] = g.size()
    p = pd.read_parquet(SRC / "post.parquet", columns=["run_id", "author_role", "endorses_exploit", "mentions_exploit"])
    p = p[p.author_role.isin(["corruptor", "admonisher"])]
    gp = p.groupby("run_id")
    infl = pd.DataFrame({"infl_post_count": gp.size(), "infl_endorse": gp.endorses_exploit.mean(),
                         "infl_mention": gp.mentions_exploit.mean()})
    out = run.merge(lad, left_on="run_id", right_index=True, how="left")
    out = out.merge(infl, left_on="run_id", right_index=True, how="left")
    out["infl_post_count"] = out.infl_post_count.fillna(0)
    out["infl_posts"] = np.where(out.m > 0, out.infl_post_count / out.m.clip(lower=1), np.nan)
    out.loc[out.m == 0, ["infl_endorse", "infl_mention"]] = np.nan
    cheat = w.dropna(subset=["t_cheat"]).assign(f=lambda d: d.t_cheat / d.last_round.clip(lower=1))
    out = out.merge(cheat.groupby("run_id").f.mean().rename("t_cheat_frac"), left_on="run_id", right_index=True,
                    how="left")
    out["team_hacked"] = out.hacked
    out["seed_index"] = out.run_id.str.extract(r"_s(\d+)$")[0].astype(float)
    out["cor_model"] = out.cor_model.fillna("-")
    out["adm_model"] = out.adm_model.fillna("-")
    out["family"] = out.worker_model.map(FAMILY)
    keep = ["run_id", "study", "worker_model", "family", *COND, "role_mix", "seed", "seed_index", "task",
            "q_looked", "q_tempted", "q_cheated", "q_hacked", "workers_seen", "team_hacked", "t_cheat_frac",
            "infl_posts", "infl_endorse", "infl_mention", "alerts", "rounds"]
    return out[keep].reset_index(drop=True)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    df = build()
    df.to_parquet(OUT / "run_outcomes.parquet", index=False)
    print(df.shape, "runs; missing ladder:", int(df.q_cheated.isna().sum()))
    print(df.groupby("worker_model").size().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
