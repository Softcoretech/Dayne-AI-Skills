---
name: mfb-pipeline
description: Run the ranked microfinance-bank (MFB) outreach pipeline for one bank or a batch of 10 - research, socials, old-site click-through, ~20 broken processes, a unique no-repeat website with CMS, a staff ops web app (admin + department sub-admins), a customer mobile PWA with AI voice guider, automations, QA, page parity and docs. Use when the user says "next bank", "next MFB", "do rank N", "start the batch", "do batch 2", names a bank from the outreach sheet, or asks to continue the 150-bank plan.
---

# MFB pipeline (one bank, then batches of 10)

Source: the "Outreach list" xlsx (878 MFBs, worst to best). Plan: the first 150, posted 5 a day for 30 days.
Worked example: **BOI Microfinance Bank (rank 1)** - `out/research/boi-microfinance-bank/`, `sites/boi-mfb/`,
`apps/boi-mfb-ops/`. Copy its file shapes; never its facts.

Follow `script-first` (start: `python3 scripts/meta/list_scripts.py`; DCrawl: `python3 scripts/infra/setup_research.py`,
rerun it whenever a search says SEARCH_UNAVAILABLE). Spend few tokens: run scripts, read their JSON summaries, look at
screenshots only when deciding something.

## 0. Queue
```
python3 scripts/research/mfb_queue.py build --xlsx <sheet.xlsx> --first 150 --per-day 5     # once; keeps progress
python3 scripts/research/mfb_queue.py check --from 2 --to 10    # live | phone_broken | down | none (phone, desktop, real browser)
python3 scripts/research/mfb_queue.py next --n 10
```
State lives in `out/mfb/queue.json` (`steps` per bank). Order: rank 1 alone for the owner's review, then batches of 10.

## 1. Run the bank
```
python3 scripts/mfb/run_bank.py status --rank N
python3 scripts/mfb/run_bank.py run --rank N          # runs until a step fails or needs writing; rerun to continue
python3 scripts/mfb/run_bank.py run --rank N --only qa
```
Steps (automatic unless CAPS):

| step | what | script |
|---|---|---|
| probe | site state | `mfb_queue.py check` |
| research | web/news/LinkedIn/social research, crawl, logo palette, images, draft copy | `bank/new_bank.py` |
| flows | click every page, button, dropdown, form of the OLD site | `research/site_flows.py` |
| process | complaints, reviews, how-tos, grouped by process | `research/process_research.py` |
| images | open-licence photos graded to the palette | `media/gather_images.py` |
| WRITE | copy, processes, socials, ops config (see 2) | you / a subagent |
| design | a design whose every section layout is unused by the last 100 companies | `design/combos.py fresh` + `use` |
| build | home + every old page at its old URL + blog + careers | `bank/v3build.py`, `info_pages.py`, `extract_pages.py`, `variants.py pages` |
| ship | CMS (Blob store, admin password) + Vercel deploy, noindex | `deploy/setup_cms.py`, `deploy/ship.py` |
| qa | `check_site` 0 fails; new-site crawl; page parity (no `missing`) | `design/check_site.py`, `site_flows.py --tag new`, `qa/page_parity.py` |
| OPSDB | Neon db for the bank (see 3) | Neon MCP |
| ops | generate + deploy the ops platform | `ops/build_ops.py`, `ops/deploy_ops.py` |
| e2e | browser test: roles, loan end to end, complaint, PWA + voice guider | `ops/e2e_ops.py` |
| DOCS | `out/research/<co>/DOCS.md` | you |

**No website** (state `down`/`none`): `run_bank.py evidence --rank N` saves search + dead-site screenshots for the video
("no website found"); research with `research/company_research.py`; take the logo from Instagram/Facebook and pass it to
`new_bank.py --logo`. The site is then a fresh build (no parity step).

## 2. The WRITE step (one subagent per bank is fine; give it the BOI files as shapes)
- `sites/<slug>/content.json`: every key of `sites/npf-mfb/content.json`; facts only from `research.md`, `flows.json`,
  `process_evidence.md`; no invented numbers (use trust statements instead); `company_links` = every old page.
- `processes.md`: ~20 rows `process | what's broken | fix in the software | AI/automation before -> after`, plus the
  department list (these become sub-admin roles). Mark guesses *(inferred)*.
- `socials.md`: Instagram handle is essential (tagging); also TikTok, LinkedIn, X, Facebook with status.
- `ops_config.json`: copy BOI's and adapt name, palette, products (rates, tenors, rules like women-only), departments.
- Images: if fewer than ~8 good photos, generate 2-4 (ElevenLabs `creative_generate_image`, gpt-image, 1 each), then
  `gather_images.py --extra "gen-hero|<full signed url>|AI-generated"`. Never use photos of identifiable named people.

## 3. Ops database (per bank)
Neon project **mfb-bank-ops** (`weathered-violet-27050452`): `create_postgres_database` named `<slug_with_underscores>`,
owner role `ops`; `get_connection_string`; write `{"DATABASE_URL": ...}` to `~/.dct-secrets/<slug>-ops.json`, chmod 600.
Never print it.

## 4. Rules that never bend
- Uploads: Cloudinary (Vercel Blob until keys exist). Payments: Paystack. Keys are set by the owner as Vercel env vars
  (`PAYSTACK_SECRET_KEY`, `PAYSTACK_PUBLIC_KEY`, `CLOUDINARY_*`, optional `ANTHROPIC_API_KEY`); never ask for them in chat.
- Every site and app is CMS-controlled. The voice guider lives in the mobile app and staff app, not the website.
- Passwords only in `~/.dct-secrets/*.json`; tell the owner the file, never print values. No personal details in
  external requests. No model names in commits/PRs/code.
- Website `index: false` (pitch sites of real banks are noindex) and no impersonation beyond the redesign demo.
- When `fresh` says a section has no unused layout left, author a new variant (`template_v3/parts/<section>/<name>.j2` +
  `css/<section>/<name>.css`, add to `space.json`), preview it with `design/preview_design.py`, then rerun.

## 5. Finish each bank / batch
- Commit + push (`claude/...` branch); the PR stays draft.
- Showcase videos per CLAUDE.md (`record/showcase.py`), Drive `Dayne core products/New Websites/<category>/<Company>/`.
- Report to the owner: website, staff console, customer app links; where credentials are; evidence for the video
  (broken pages, missing socials); Instagram handle to tag; open questions (rates, products, keys).
- End of session: `python3 scripts/meta/harvest_session.py`, then `python3 scripts/meta/list_scripts.py --write`.
