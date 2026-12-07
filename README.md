# Dayne AI Skills

Reusable skills for Dayne Core work. Each folder holds a `SKILL.md` (the procedure) and the Python entry point it uses.
The scripts run inside the `Softcoretech/demo-repository` checkout, which holds the full toolchain (`scripts/`).

| Skill | What it does |
|---|---|
| `mfb-pipeline/` | Ranked microfinance-bank outreach: research, socials, old-site click-through, ~20 broken processes, unique no-repeat website with CMS, staff ops app (admin + department sub-admins), customer PWA with AI voice guider, QA, page parity, docs. Entry point: `run_bank.py` (copy of `demo-repository/scripts/mfb/run_bank.py`). |

Install a skill in a repo: copy its folder to `.claude/skills/<name>/`.
