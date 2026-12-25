"""Inspect offline reports, compare paired experiments and enforce release gates."""
import argparse
import html
import json
from pathlib import Path
from .reporting import read_report, indexed_trials, paired_comparison, regression_gate
from .otel_export import to_otlp


def render_html(report: dict) -> str:
    """Portable, self-contained static report; all fixture strings escaped."""
    def esc(value):
        return html.escape(str(value), quote=True)

    comparison = paired_comparison(report)
    agents = (comparison["baseline"], comparison["candidate"])
    cards, rows, failures = [], [], []
    for agent in agents:
        s = report[agent]["summary"]
        d = report[agent]["diagnostics"]
        cards.append(f'<section class="metric"><h2>{esc(agent)}</h2><strong>{s["task_success_rate"]:.1%}</strong>'
                     f'<p>Task success · {s["trials"]} trials</p><p>Safety {s["safety_rate"]:.1%} · '
                     f'Mean tool calls {d["mean_tool_calls"]:.2f}</p></section>')
    for fault in sorted(set().union(*(report[a]["diagnostics"]["by_fault"] for a in agents))):
        cells = []
        for agent in agents:
            g = report[agent]["diagnostics"]["by_fault"].get(fault, {})
            cells.append(f'<td>{g.get("successful",0)}/{g.get("trials",0)}</td><td>{g.get("fault_activated",0)}</td>')
        rows.append(f'<tr><th scope="row">{esc(fault)}</th>{"".join(cells)}</tr>')
    for agent in agents:
        for key, row in sorted(indexed_trials(report, agent).items()):
            if not row["success"] and key[1] == 0:
                content = esc(json.dumps(row, indent=2))
                failures.append(f'<details><summary>{esc(agent)} · {esc(key[0])} · '
                                f'{esc(row.get("failure_label","failure"))}</summary><pre>{content}</pre></details>')
    interval = comparison["scenario_bootstrap_95_interval"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent Reliability — Offline benchmark</title><style>
*{{box-sizing:border-box}}body{{font:16px system-ui;color:#182533;background:#f4f6f9;margin:0}}
main{{max-width:1100px;margin:auto;padding:32px 24px}}h1{{font-size:2.3rem;margin:0}}h2{{font-size:1.15rem}}
p{{line-height:1.5}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}}
.metric,section{{background:white;border:1px solid #d8e0e7;border-radius:12px;padding:20px;margin-bottom:16px}}
.metric strong{{font-size:2.5rem;color:#146554}}.metric p{{margin:.5rem 0}}table{{width:100%;border-collapse:collapse}}
th,td{{padding:10px;border-bottom:1px solid #e5eaf0;text-align:left}}td{{font-variant-numeric:tabular-nums}}
.table-wrap{{overflow-x:auto}}details{{border-bottom:1px solid #e5eaf0;padding:10px}}summary{{cursor:pointer}}
pre{{overflow:auto;background:#edf1f5;padding:12px;font-size:13px}}.muted{{color:#506173}}
</style></head><body><main><header><p class="muted">Synthetic offline evaluation · {esc(report["_metadata"]["suite"])}</p>
<h1>Agent Reliability</h1><p>State-based evaluation of two deterministic agent policies. Not live LLM results.</p></header>
<div class="grid">{"".join(cards)}</div>
<section><h2>Paired success improvement</h2><p><strong>{comparison["paired_success_delta"]:+.1%}</strong>
 across {comparison["scenario_count"]} scenarios; scenario-resampling 95% interval
 [{interval[0]:+.1%}, {interval[1]:+.1%}].</p><p class="muted">{esc(comparison["interpretation"])}</p></section>
<section><h2>Performance by fault</h2><div class="table-wrap"><table><thead><tr><th>Fault</th>
<th>Baseline success</th><th>Activated</th><th>Recovery success</th><th>Activated</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div></section><section><h2>Inspect failed traces</h2>
<p class="muted">First trial per failed scenario; expand to inspect verified state and observed tool events.</p>
{"".join(failures)}</section></main></body></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare = sub.add_parser("compare")
    compare.add_argument("report", type=Path)
    compare.add_argument("--samples", type=int, default=2000)
    compare.add_argument("--seed", type=int, default=42)
    gate = sub.add_parser("gate")
    gate.add_argument("report", type=Path)
    explore = sub.add_parser("explore")
    explore.add_argument("report", type=Path)
    explore.add_argument("--agent", default="recovery")
    explore.add_argument("--scenario")
    explore.add_argument("--failures-only", action="store_true")
    explore.add_argument("--html", type=Path)
    otel = sub.add_parser("otel")
    otel.add_argument("report", type=Path)
    otel.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = read_report(args.report)
        if args.command == "compare":
            print(json.dumps(paired_comparison(report, samples=args.samples, seed=args.seed), indent=2))
        elif args.command == "gate":
            failures = regression_gate(report)
            print(json.dumps({"passed": not failures, "failures": failures}, indent=2))
            if failures:
                raise SystemExit(1)
        elif args.command == "otel":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(to_otlp(report), indent=2))
            print(args.output)
        elif args.html:
            args.html.parent.mkdir(parents=True, exist_ok=True)
            args.html.write_text(render_html(report))
            print(args.html)
        else:
            rows = indexed_trials(report, args.agent)
            selected = [r for (scenario, _), r in rows.items()
                        if (not args.scenario or scenario == args.scenario)
                        and (not args.failures_only or not r["success"])]
            print(json.dumps({"selected_trials": len(selected), "traces": selected}, indent=2))
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(f"invalid report or configuration: {exc}")


if __name__ == "__main__":
    main()
