#!/usr/bin/env python3
"""One MFB through the whole pipeline (skill: .claude/skills/mfb-pipeline): research -> old-site crawl -> process evidence
-> images -> [write copy + processes + ops config] -> fresh no-repeat design -> build + parity pages -> CMS + deploy ->
QA + page parity -> ops platform (staff console, customer PWA, voice guider) -> e2e -> docs check.

Every automatic step is an existing script; this only chains them, skips steps already done (out/mfb/queue.json
"steps") and stops at the steps that need writing (copy, processes.md, ops_config.json, DOCS.md) with what to write.

  status --rank N                 every step: done / ready / blocked, and the next command
  run    --rank N [--only STEP ...] [--from STEP] [--force]
                                  run the automatic steps in order until one fails or needs writing
  evidence --rank N               no-website proof for the video: screenshot of a web search for the bank's site

Steps: probe research flows process images WRITE design build ship qa OPSDB ops e2e DOCS
  WRITE  = sites/<slug>/content.json rewritten from research, out/research/<co>/{processes.md,socials.md,ops_config.json}
  OPSDB  = a Neon database for the bank's ops app, URL in ~/.dct-secrets/<slug>-ops.json (Neon MCP: create_postgres_database
           in project mfb-bank-ops, then get_connection_string)
  DOCS   = out/research/<co>/DOCS.md (changes, observations, ideas, recommendations, open items)

  python3 scripts/mfb/run_bank.py status --rank 2
  python3 scripts/mfb/run_bank.py run --rank 2
  python3 scripts/mfb/run_bank.py run --rank 2 --only qa
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import OUT, ROOT, emit, log, slugify  # noqa: E402

Q = OUT / "mfb" / "queue.json"
TEAM = "team_au79peANjBa6RQa09UBiS4v1"
SECRETS = Path.home() / ".dct-secrets"
PY = sys.executable
STEPS = ["probe", "research", "flows", "process", "images", "WRITE", "design", "build", "ship", "qa", "OPSDB", "ops",
         "e2e", "DOCS"]
TOPICS = ["Lagos market traders", "Nigerian woman trader market", "Nigerian tailor sewing", "Nigerian farmer harvest",
          "Nigeria small business shop"]


def bank(rank):
    q = json.loads(Q.read_text())
    return q, next(b for b in q["banks"] if b["rank"] == rank)


def paths(b):
    co = OUT / "research" / slugify(b["name"])
    return co, ROOT / "sites" / b["slug"]


def sh(cmd, timeout=1800):
    log("$ " + " ".join(map(str, cmd)))
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    tail = (r.stdout or "").strip().splitlines()[-1:] or (r.stderr or "").strip().splitlines()[-3:]
    return r.returncode == 0, " ".join(tail)[:600]


def has_site(b):
    return b.get("site_state") in ("live", "phone_broken")


def url(b):
    return b.get("final_url") or f"https://{b['website']}"


def write_check(b):
    co, site = paths(b)
    need = []
    c = json.loads((site / "content.json").read_text()) if (site / "content.json").exists() else {}
    if not c.get("products", {}).get("loans") or not c.get("services"):
        need.append(f"{site}/content.json: rewrite every key of sites/npf-mfb/content.json from research (no invented numbers)")
    for f, what in [("processes.md", "~20 broken processes: process | what's broken | fix | AI/automation before->after"),
                    ("socials.md", "Instagram (essential, for tagging), TikTok, LinkedIn, X, Facebook with status"),
                    ("ops_config.json", "copy out/research/boi-microfinance-bank/ops_config.json and adapt products/departments")]:
        if not (co / f).exists():
            need.append(f"{co}/{f}: {what}")
    return need


def design_step(b):
    co, site = paths(b)
    ok, out = sh([PY, "scripts/design/combos.py", "fresh", "--company", b["name"], "--window", "100"])
    if not ok:
        return False, out
    d = json.loads(out) if out.startswith("{") else None
    fresh = json.loads((ROOT / "scripts/design/fresh.json").read_text())["designs"]
    d = d if d and "nav" in d else fresh[-1]
    ok, out = sh([PY, "scripts/design/combos.py", "use", "--company", b["name"], "--design", d["id"], "--slug", b["slug"]])
    if not ok:
        return False, out
    c = json.loads((site / "content.json").read_text())
    c["design"] = {"template": "template_v3", "design": d, "why": "fresh design under the 100-site recency rule"}
    if (site / "assets/logo.png").exists():
        c["logo_local"] = "assets/logo.png"
    (site / "content.json").write_text(json.dumps(c, indent=1, ensure_ascii=False))
    (site / "design.json").write_text(json.dumps(d))
    return True, f"design {d['id']}: {d['hero']} hero, {d['nav']} nav, {d['services']} services"


def build_step(b):
    co, site = paths(b)
    steps = [[PY, "scripts/bank/v3build.py", "--slug", b["slug"], "--design", site / "design.json", "--suffix", ""]]
    if (co / "flows.json").exists():
        steps.append([PY, "scripts/bank/info_pages.py", "--name", b["name"], "--slug", b["slug"],
                      "--ignore", "/author/", "attachment_id", r"\?p=", "page_id", "/tag/", "/login"])
        steps.append([PY, "scripts/bank/extract_pages.py", "--slug", b["slug"], "--research", co])
    steps.append([PY, "scripts/bank/variants.py", "pages", "--slug", b["slug"]])
    for s in steps:
        ok, out = sh(s)
        if not ok:
            return False, out
    return True, out


def ship_step(b):
    co, site = paths(b)
    proj = f"{b['slug']}-new-website"
    pub = site / "publish.json"
    if not pub.exists():
        pub.write_text(json.dumps({"index": False, "cms": True, "store": False, "analytics": "vercel",
                                   "site_url": f"https://{proj}.vercel.app", "vercel_project": proj,
                                   "vercel_team": TEAM}, indent=1))
    ok, out = sh([PY, "scripts/deploy/setup_cms.py", "--project", proj, "--store", f"{b['slug']}-cms", "--team", TEAM])
    return sh([PY, "scripts/deploy/ship.py", "--slug", b["slug"]]) if ok else (ok, out)


def qa_step(b):
    co, site = paths(b)
    live = json.loads((site / "publish.json").read_text())["site_url"]
    ok, out = sh([PY, "scripts/design/check_site.py", live] + (["--baseline", url(b)] if has_site(b) else []))
    if '"fails": 0' not in out:
        return False, "check_site: " + out
    if has_site(b):
        sh([PY, "scripts/research/site_flows.py", live, "--name", b["name"], "--tag", "new"], timeout=1500)
        ok, out = sh([PY, "scripts/qa/page_parity.py", "--name", b["name"], "--slug", b["slug"]])
        p = json.loads(out) if out.startswith("{") else {}
        gaps = [g for g in p.get("gaps", []) if not any(j in g[0] for j in ("/author/", "attachment", "?p=", "/tag/"))]
        if gaps:
            return False, f"page parity gaps (build these pages in sites/{b['slug']}/info.json, then rerun build): {gaps}"
    return True, "check_site 0 fails" + ("; parity ok" if has_site(b) else "")


def ops_paths(b):
    return ROOT / "apps" / f"{b['slug']}-ops", f"{b['slug']}-ops", SECRETS / f"{b['slug']}-ops.json"


def run_step(step, b):
    co, site = paths(b)
    app, proj, sec = ops_paths(b)
    if step == "probe":
        return sh([PY, "scripts/research/mfb_queue.py", "check", "--from", b["rank"], "--to", b["rank"]])
    if step == "research":
        if has_site(b):
            return sh([PY, "scripts/bank/new_bank.py", b["name"], "--url", url(b), "--country", "Nigeria",
                       "--slug", b["slug"], "--topics", *TOPICS[:3]], timeout=1800)
        return False, (f"no working website: run `run_bank.py evidence --rank {b['rank']}`, research with "
                       f"company_research.py, and give the bank's logo from Instagram/Facebook to new_bank.py --logo")
    if step == "flows":
        if not has_site(b):
            return True, "skipped (no website)"
        return sh([PY, "scripts/research/site_flows.py", url(b), "--name", b["name"]], timeout=1800)
    if step == "process":
        return sh([PY, "scripts/research/process_research.py", b["name"], "--domain", b.get("website") or ""], timeout=1800)
    if step == "images":
        cmd = [PY, "scripts/media/gather_images.py", "--palette", co / "brand/palette.json", "--dest", site / "assets",
               "--topics", *TOPICS, "--per-topic", "3"]
        if (co / "site.json").exists():
            cmd += ["--site", co / "site.json", "--max-site", "16"]
        return sh(cmd, timeout=1200)
    if step == "WRITE":
        need = write_check(b)
        return (not need), ("write: " + " | ".join(need)) if need else "copy, processes, socials, ops config present"
    if step == "design":
        return design_step(b)
    if step == "build":
        return build_step(b)
    if step == "ship":
        return ship_step(b)
    if step == "qa":
        return qa_step(b)
    if step == "OPSDB":
        s = json.loads(sec.read_text()) if sec.exists() else {}
        return (bool(s.get("DATABASE_URL")),
                "ok" if s.get("DATABASE_URL") else f"create Neon db '{b['slug'].replace('-', '_')}' (project mfb-bank-ops) "
                f"and save DATABASE_URL to {sec} (chmod 600)")
    if step == "ops":
        ok, out = sh([PY, "scripts/ops/build_ops.py", "--config", co / "ops_config.json", "--out", app])
        return sh([PY, "scripts/ops/deploy_ops.py", "--app", app, "--project", proj, "--config", co / "ops_config.json"],
                  timeout=1800) if ok else (ok, out)
    if step == "e2e":
        ok, out = sh([PY, "scripts/ops/e2e_ops.py", "--url", f"https://{proj}.vercel.app", "--secrets", sec,
                      "--shots", OUT / "ops" / b["slug"]], timeout=1800)
        return ok, out
    if step == "DOCS":
        f = co / "DOCS.md"
        return f.exists(), "ok" if f.exists() else f"write {f} (template: out/research/boi-microfinance-bank/DOCS.md)"
    raise SystemExit(f"unknown step {step}")


def cmd_status(a):
    _, b = bank(a.rank)
    done = b["steps"]
    rows = {s: ("done" if done.get(s) else "todo") for s in STEPS}
    nxt = next((s for s in STEPS if not done.get(s)), None)
    return {"rank": b["rank"], "name": b["name"], "slug": b["slug"], "site_state": b.get("site_state"), "steps": rows,
            "next": nxt, "write_needed": write_check(b) if nxt in (None, "WRITE") or done.get("images") else None}


def cmd_run(a):
    q, b = bank(a.rank)
    todo = a.only or (STEPS[STEPS.index(a.start):] if a.start else STEPS)
    log_ = []
    for s in todo:
        if b["steps"].get(s) and not a.force and not a.only:
            continue
        ok, out = run_step(s, b)
        log_.append({"step": s, "ok": ok, "out": out})
        q2, b2 = bank(a.rank)          # steps may have rewritten the queue (probe)
        q, b = q2, b2
        if ok:
            b["steps"][s] = True
            Q.write_text(json.dumps(q, indent=1, ensure_ascii=False))
        else:
            return {"rank": a.rank, "stopped_at": s, "why": out, "ran": log_}
    if all(b["steps"].get(s) for s in STEPS):
        b["steps"]["done"] = True
        Q.write_text(json.dumps(q, indent=1, ensure_ascii=False))
    return {"rank": a.rank, "ran": log_, "done": b["steps"].get("done", False)}


def cmd_evidence(a):
    """Screenshot of a web search for the bank's website (local SearXNG UI), for the no-website video."""
    from playwright.sync_api import sync_playwright
    _, b = bank(a.rank)
    co, _ = paths(b)
    co.mkdir(parents=True, exist_ok=True)
    shots = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
        for i, qtxt in enumerate([f"{b['name']} website", f"{b['name']} official site {b.get('state') or ''}"]):
            pg.goto(f"http://127.0.0.1:8888/search?q={quote_plus(qtxt)}", timeout=60000)
            pg.wait_for_timeout(1500)
            f = co / f"evidence-search-{i + 1}.png"
            pg.screenshot(path=str(f))
            shots.append(str(f))
        if b.get("website"):
            pg2 = br.new_page(viewport={"width": 1280, "height": 900})
            try:
                pg2.goto(f"https://{b['website']}", timeout=30000)
            except Exception as e:
                pg2.set_content(f"<h1 style='font:24px sans-serif;padding:40px'>https://{b['website']}</h1>"
                                f"<p style='font:18px sans-serif;padding:0 40px'>{str(e).splitlines()[0][:200]}</p>")
            f = co / "evidence-site.png"
            pg2.screenshot(path=str(f))
            shots.append(str(f))
        br.close()
    return {"rank": b["rank"], "screenshots": shots, "note": "start SearXNG first: python3 scripts/infra/setup_research.py"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("status"); p.add_argument("--rank", type=int, required=True)
    p = s.add_parser("run"); p.add_argument("--rank", type=int, required=True); p.add_argument("--only", nargs="*")
    p.add_argument("--from", dest="start", choices=STEPS); p.add_argument("--force", action="store_true")
    p = s.add_parser("evidence"); p.add_argument("--rank", type=int, required=True)
    a = ap.parse_args()
    emit({"status": cmd_status, "run": cmd_run, "evidence": cmd_evidence}[a.cmd](a))


if __name__ == "__main__":
    main()
