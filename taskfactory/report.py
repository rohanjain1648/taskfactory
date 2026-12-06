"""Stage 7 - evidence report: static HTML dashboard + Markdown summary + metrics JSON."""

from __future__ import annotations

import html
from pathlib import Path

from .config import RunConfig
from .ideate import diversity_matrix
from .util import read_json, write_json, write_text


def _fmt(v, nd=2):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def build_report(cfg: RunConfig, results: list[dict], llm_cost: float | None = None) -> Path:
    prep = read_json(cfg.run_dir / "context" / "prepare.json", {}) or {}
    sel = read_json(cfg.run_dir / "ideation" / "selection.json", {}) or {}
    accepted = [r for r in results if r.get("accepted")]
    rejected = [r for r in results if not r.get("accepted")]
    cand_by_id = {c["id"]: c for c in sel.get("selected", []) + sel.get("backups", [])}
    acc_cands = [cand_by_id.get(r["id"], {}) for r in accepted]
    matrix = diversity_matrix(acc_cands)

    def harbor(r, agent):
        return (r.get("harbor") or {}).get(agent, {}).get("reward")

    metrics = {
        "base_commit": cfg.profile.base_commit, "base_ref": cfg.profile.base_ref,
        "upstream_commit": prep.get("upstream_commit"), "harbor_version": prep.get("harbor_version"),
        "candidates_proposed": len(sel.get("selected", [])) + len(sel.get("backups", [])) + len(sel.get("rejected", [])),
        "candidates_built": len(results), "accepted": len(accepted), "rejected": len(rejected),
        "acceptance_rate": round(len(accepted) / len(results), 3) if results else None,
        "first_try_accepts": sum(1 for r in accepted if r.get("attempts") == 1),
        "total_repairs": sum(max(0, r.get("attempts", 1) - 1) for r in results),
        "harbor_matrix_all_green": bool(accepted) and all(harbor(r, "nop") == 0.0 and harbor(r, "oracle") == 1.0 for r in accepted),
        "mean_mutation_score": _mean([r.get("evidence", {}).get("mutation_score") for r in accepted]),
        "total_llm_cost_usd": _logged_cost(cfg.run_dir, llm_cost, results),
        "llm_calls": len(list((cfg.run_dir / "llm").glob("*.json"))),
        "archetypes_covered": sorted({r.get("archetype") for r in accepted}),
        "file_overlap_matrix": matrix,
    }
    write_json(cfg.run_dir / "metrics.json", metrics)

    rows = []
    for r in accepted:
        ev = r.get("evidence", {})
        name = Path(r["task_dir"]).name
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(name)}</b><div class=sub>{html.escape(r.get('title') or '')}</div></td>"
            f"<td><span class=tag>{html.escape(r.get('archetype') or '')}</span></td>"
            f"<td class=num>{r.get('f2p')}</td><td class=num>{r.get('p2p')}</td>"
            f"<td class=num>{_badge(ev.get('sim_nop_reward'), 0.0)} {_badge(ev.get('sim_oracle_reward'), 1.0)}</td>"
            f"<td class=num>{_badge(harbor(r, 'nop'), 0.0)} {_badge(harbor(r, 'oracle'), 1.0)}</td>"
            f"<td class=num>{_fmt(ev.get('mutation_score'))}<div class=sub>{ev.get('mutants_killed')}/{ev.get('mutants')} killed</div></td>"
            f"<td class=num>{ev.get('upstream_f2p_passing')}/{ev.get('upstream_f2p_total')}</td>"
            f"<td class=num>{_fmt(ev.get('review_clarity'))}/{_fmt(ev.get('review_realism'))}</td>"
            f"<td class=num>{r.get('attempts')}</td><td class=num>${_fmt(r.get('cost_usd'))}</td>"
            "</tr>"
        )
    rej_rows = "".join(
        f"<tr><td>{html.escape(r['id'])}</td><td>{html.escape(r.get('archetype') or '')}</td>"
        f"<td>{r.get('attempts')}</td><td class=small>{html.escape((r['history'][-1]['problems'] or [''])[0][:400]) if r.get('history') else ''}</td></tr>"
        for r in rejected
    ) or "<tr><td colspan=4 class=sub>none</td></tr>"
    mat_head = "".join(f"<th>{i+1}</th>" for i in range(len(matrix)))
    mat_rows = "".join(
        f"<tr><th>{i+1}</th>" + "".join(f"<td class='num {'hot' if (v > 0 and i != j) else ''}'>{v:.2f}</td>" for j, v in enumerate(row)) + "</tr>"
        for i, row in enumerate(matrix)
    )
    cards = "".join(
        f"<div class=card><div class=k>{html.escape(k)}</div><div class=v>{html.escape(_fmt(v))}</div></div>"
        for k, v in [
            ("tasks accepted", f"{len(accepted)} / {len(results)} built"),
            ("Harbor matrix", "all green" if metrics["harbor_matrix_all_green"] else "see table"),
            ("mean mutation score", metrics["mean_mutation_score"]),
            ("repairs used", metrics["total_repairs"]),
            ("model cost", f"${metrics['total_llm_cost_usd']}"),
        ]
    )
    page = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<title>taskfactory · {html.escape(cfg.profile.org)}/{html.escape(cfg.profile.name)} run report</title>
<style>
:root{{--ink:#1b1f24;--mut:#5b6470;--line:#e3e6ea;--bg:#fbfbfa;--ok:#1f7a4d;--bad:#b42318;--acc:#2f5bd3}}
body{{font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:var(--bg);margin:0}}
main{{max-width:1180px;margin:0 auto;padding:32px 24px 64px}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:16px;margin:32px 0 8px}}
.meta{{color:var(--mut);font-size:13px}} code{{font:12px ui-monospace,Consolas,monospace;background:#eef0f3;padding:1px 4px;border-radius:3px}}
.cards{{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:20px 0}}
.card{{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 14px}}
.k{{color:var(--mut);font-size:12px}} .v{{font-size:20px;font-weight:600;margin-top:2px}}
table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid var(--line);border-radius:8px;overflow:hidden}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{font-size:12px;color:var(--mut);font-weight:600;background:#f6f7f8}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}} .sub{{color:var(--mut);font-size:12px}}
.small{{font-size:12px}} .tag{{font-size:12px;background:#eef2fb;color:var(--acc);padding:2px 6px;border-radius:10px;white-space:nowrap}}
.b{{display:inline-block;min-width:34px;text-align:center;border-radius:4px;padding:0 4px;font-size:12px;font-weight:600}}
.b.ok{{background:#e6f4ec;color:var(--ok)}} .b.bad{{background:#fdecea;color:var(--bad)}} .b.na{{background:#eef0f3;color:var(--mut)}}
.hot{{background:#fff4e5}}
</style></head><body><main>
<h1>Coding task factory: {html.escape(cfg.profile.org)}/{html.escape(cfg.profile.name)}</h1>
<div class=meta>base <code>{html.escape(cfg.profile.base_ref)}</code> <code>{cfg.profile.base_commit}</code> ·
upstream checked <code>{html.escape(str(prep.get('upstream_commit', ''))[:12])}</code> · {html.escape(str(prep.get('harbor_version', '')))} · run <code>{html.escape(cfg.run_dir.name)}</code></div>
<div class=cards>{cards}</div>
<h2>Accepted task packages</h2>
<table><tr><th>task</th><th>archetype</th><th class=num>F2P</th><th class=num>P2P</th><th class=num>simulated nop / oracle</th>
<th class=num>Harbor nop / oracle</th><th class=num>mutation</th><th class=num>upstream F2P pass</th><th class=num>clarity / realism</th>
<th class=num>attempts</th><th class=num>cost</th></tr>{''.join(rows) or '<tr><td colspan=11 class=sub>none yet</td></tr>'}</table>
<p class=sub>Expected: nop = 0.00 (feature tests fail, regressions pass), oracle = 1.00. "Upstream F2P pass" counts feature tests passing on upstream HEAD; less than the total means the feature does not exist upstream.
Mutation = share of mutants of the reference patch that the feature tests catch.</p>
<h2>Variation: file overlap between accepted tasks (Jaccard, 0 = disjoint)</h2>
<table style="width:auto"><tr><th></th>{mat_head}</tr>{mat_rows}</table>
<h2>Rejected / replaced candidates</h2>
<table><tr><th>candidate</th><th>archetype</th><th>attempts</th><th>last blocking problem</th></tr>{rej_rows}</table>
</main></body></html>"""
    out = write_text(cfg.run_dir / "report.html", page)
    write_text(cfg.run_dir / "report.md", _markdown(cfg, metrics, accepted, rejected))
    return out


def _logged_cost(run_dir: Path, llm_cost, results) -> float:
    """Sum cost over every logged model call, so restarted/resumed runs are fully accounted."""
    logs = list((run_dir / "llm").glob("*.json"))
    if logs:
        return round(sum(float((read_json(p) or {}).get("cost_usd") or 0) for p in logs), 2)
    return round(llm_cost if llm_cost is not None else sum(r.get("cost_usd", 0) for r in results), 2)


def _badge(v, expected):
    if v is None:
        return "<span class='b na'>—</span>"
    return f"<span class='b {'ok' if v == expected else 'bad'}'>{v:.2f}</span>"


def _mean(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return round(sum(vals) / len(vals), 3) if vals else None


def _markdown(cfg: RunConfig, m: dict, accepted: list[dict], rejected: list[dict]) -> str:
    lines = [f"# Run report: {cfg.profile.org}/{cfg.profile.name} @ {cfg.profile.base_ref}", "",
             f"- base_commit: `{m['base_commit']}`", f"- upstream checked: `{m['upstream_commit']}`",
             f"- {m['harbor_version']}", f"- accepted {m['accepted']}/{m['candidates_built']} built "
             f"({m['candidates_proposed']} proposed); repairs used: {m['total_repairs']}",
             f"- Harbor matrix all green: {m['harbor_matrix_all_green']}; mean mutation score: {m['mean_mutation_score']}",
             f"- model cost: ${m['total_llm_cost_usd']}", "",
             "| task | archetype | F2P | P2P | Harbor nop | Harbor oracle | mutation | upstream F2P pass |",
             "|---|---|---|---|---|---|---|---|"]
    for r in accepted:
        ev, h = r.get("evidence", {}), r.get("harbor") or {}
        lines.append(f"| {Path(r['task_dir']).name} | {r.get('archetype')} | {r.get('f2p')} | {r.get('p2p')} | "
                     f"{_fmt(h.get('nop', {}).get('reward'))} | {_fmt(h.get('oracle', {}).get('reward'))} | "
                     f"{_fmt(ev.get('mutation_score'))} | {ev.get('upstream_f2p_passing')}/{ev.get('upstream_f2p_total')} |")
    if rejected:
        lines += ["", "## Rejected candidates", ""]
        for r in rejected:
            prob = (r.get("history") or [{}])[-1].get("problems") or [""]
            lines.append(f"- **{r['id']}** ({r.get('archetype')}): {prob[0][:300]}")
    return "\n".join(lines) + "\n"
