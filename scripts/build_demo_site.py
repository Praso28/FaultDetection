"""Build the static results page published to GitHub Pages.

Everything on the page is produced when this script runs, except the free5GC
section, which is read from docs/results/free5gc_live_run.json (a run recorded
on a free5GC VM; free5GC cannot run on GitHub Pages).

Usage (from the repository root):
    python scripts/build_demo_site.py --out site
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.evaluation import evaluate_phase9  # noqa: E402
from agent.main import run_phase7_demo  # noqa: E402

FAULTS = {
    "F1": "NF crash (SMF process down)",
    "F2": "UPF congestion (latency and loss)",
    "F3": "Network degradation",
    "F4": "Signalling traffic surge on AMF",
    "F5": "Configuration anomaly (errors with normal metrics)",
}

CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:960px;margin:40px auto;padding:0 20px;color:#1c2430;line-height:1.5}
h1{margin-bottom:4px}.sub{color:#5b6573;margin-top:0}
table{border-collapse:collapse;width:100%;margin:12px 0 28px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #e3e7ec;font-size:14px}
th{background:#f5f7f9}.ok{color:#17803d;font-weight:600}.warn{color:#a35a00;font-weight:600}
.note{background:#f5f7f9;border-left:3px solid #8796a8;padding:10px 14px;font-size:14px}
code{background:#f0f2f5;padding:1px 5px;border-radius:4px}
"""


def _e(value: object) -> str:
    return html.escape("-" if value is None else str(value))


def _mode_cell(mode: str) -> str:
    cls = "ok" if mode == "ACT" else "warn"
    return f'<td class="{cls}">{_e(mode)}</td>'


def build(out_dir: Path) -> None:
    sim_rows = []
    for fault_id, label in FAULTS.items():
        r = run_phase7_demo(fault_id=fault_id, seed=42)
        sim_rows.append(
            f"<tr><td>{fault_id}</td><td>{_e(label)}</td><td>{_e(r['fault'])}</td><td>{_e(r['target_nf'])}</td>"
            f"<td>{r['confidence']:.2f}</td>{_mode_cell(r['mode'])}<td><code>{_e(r['action'])}</code></td>"
            f"<td>{_e(r['verification_state'])}</td></tr>"
        )

    ev = evaluate_phase9().to_dict()

    live = json.loads((ROOT / "docs/results/free5gc_live_run.json").read_text(encoding="utf-8"))
    live_rows = [
        f"<tr><td>{_e(s['name'])}</td><td>{_e(s['fault_id'])}</td><td>{_e(s['target_nf'])}</td>"
        f"<td>{_e(s['expected_mode'])} / <code>{_e(s['expected_action'])}</code></td>"
        f"<td>{_e(s['actual_mode'])} / <code>{_e(s['actual_action'])}</code></td>"
        f"<td class=\"{'ok' if s['passed'] else 'warn'}\">{'pass' if s['passed'] else 'fail'}</td></tr>"
        for s in live.get("scenarios", [])
    ]
    live_sum = live.get("scenario_summary", {})

    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FaultDetection: autonomous fault handling for a free5GC 5G core</title><style>{CSS}</style></head><body>
<h1>FaultDetection</h1>
<p class="sub">An agent that detects, diagnoses and responds to faults in a free5GC 5G core, with a confidence gate between acting and advising.</p>
<p><a href="https://github.com/Praso28/FaultDetection">Source on GitHub</a> · page built {built} by CI</p>

<h2>Control loop on simulated telemetry</h2>
<p>Each row injects one fault into synthetic NF telemetry (seed 42) and runs one full cycle: anomaly detection, rule-based diagnosis, confidence scoring, the ACT/ADVISE decision, the guarded executor and verification. Generated when this page was built.</p>
<table><tr><th>Fault</th><th>Injected</th><th>Diagnosed</th><th>NF</th><th>Confidence</th><th>Mode</th><th>Action</th><th>Verification</th></tr>
{''.join(sim_rows)}</table>

<h2>Repeated evaluation on simulated telemetry</h2>
<table><tr><th>Metric</th><th>Value</th></tr>
<tr><td>Correct fault diagnosis ({ev['runs_per_fault']} runs per fault, 5 faults)</td><td>{ev['detection_accuracy']:.1f}%</td></tr>
<tr><td>False positives on healthy windows ({ev['baseline_runs']} runs)</td><td>{ev['false_positive_rate']:.1f}%</td></tr>
<tr><td>Recovery verified after ACT</td><td>{ev['recovery_success_rate']:.1f}%</td></tr>
<tr><td>Anomaly flagged on mixed fault windows ({ev['mixed_runs']} runs)</td><td>{ev['mixed_anomaly_rate']:.1f}%</td></tr></table>
<p class="note">These numbers come from the project's own fault simulator, so they show the pipeline is consistent, not how it performs on unseen real traffic.</p>

<h2>Recorded run against a live free5GC</h2>
<p>Recorded {_e(live.get('timestamp'))} on a free5GC VM ({_e(live_sum.get('passed'))} of {_e(live_sum.get('total'))} scenarios passed). Faults were injected with process kills, <code>tc netem</code>, request bursts and log injection; the table compares the agent's decision with the expected one. free5GC cannot run on GitHub Pages, so this section is a recording, not live.</p>
<table><tr><th>Scenario</th><th>Fault</th><th>NF</th><th>Expected</th><th>Agent decided</th><th>Result</th></tr>
{''.join(live_rows)}</table>
</body></html>
"""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    (out_dir / ".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="site")
    args = parser.parse_args()
    build((ROOT / args.out).resolve())
    print("Results page built:", args.out)
