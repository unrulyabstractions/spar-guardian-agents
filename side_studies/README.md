# Side studies

Exploratory analyses of the stored runs that are not part of the paper's build.
This branch keeps their code, notes and figures. It does not go into main.
The working copies live in the main checkout under `tmp/`, which git ignores.

| Folder | Working copy | Holds |
|---|---|---|
| `explore/` | `tmp/explore/` | Eight themes on alerts, hand-ins, withdrawals and stops: scripts, notes, figures. The shared run table and the reading packets are left out; `scripts/build_events.py` rebuilds the table. |
| `analysis/` | `tmp/analysis/` | The fourteen log analyses' figures and tables. Their code is on main in `scripts/log_analyses/`. |
| `conformity/` | `tmp/conformity_*.png` | Three conformity figures and the wrapper that adds the later studies' software runs. Their scripts are on the branches `conformity-share`, `conformity-salience`, `conformity-models`. |
| `spectral/` | `tmp/spectral/` | Seven sheaf and graph analyses: code, reports, checks, figures. Their data is left out. |
| `paper_build/` | the session's scratch folder | The scripts that build the paper's four styles and sync the copies. |

Saved on 2026-12-12.
