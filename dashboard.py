import json
import html
from pathlib import Path
from collections import defaultdict

baseline_rows = [
    json.loads(x) for x in Path("data/baseline.jsonl").read_text().splitlines()
    if x.strip()
]
history_rows = [
    json.loads(x) for x in Path("data/pool-snapshots.jsonl").read_text().splitlines()
    if x.strip()
]

baseline = {r["pool_address"]: r for r in baseline_rows}
history = defaultdict(list)

for r in history_rows:
    history[r["pool_address"]].append(r)

rows = []
for address, start in baseline.items():
    records = sorted(history[address], key=lambda r: r["captured_at"])
    if not records:
        continue

    latest = records[-1]
    old = start.get("reserve_in_usd")
    new = latest.get("reserve_in_usd")
    change = None

    if old is not None and new is not None and float(old) > 0:
        change = (float(new) / float(old) - 1) * 100

    tx = (latest.get("transactions") or {}).get("m15") or {}
    rows.append({
        "name": start.get("name") or address,
        "address": address,
        "baseline": old,
        "latest": new,
        "change": change,
        "observations": len(records),
        "buys": tx.get("buys"),
        "sells": tx.get("sells"),
        "traders": tx.get("unique_traders"),
    })

rows.sort(key=lambda x: x["change"] if x["change"] is not None else 999)

def money(v):
    return "—" if v is None else "$" + format(float(v), ",.2f")

def pct(v):
    return "—" if v is None else f"{v:+.2f}%"

body = []
for r in rows:
    c = r["change"]
    if c is None:
        status = "INSUFFICIENT DATA"
        cls = "neutral"
    elif c <= -20:
        status = "SHARP DROP — RECHECK"
        cls = "danger"
    elif c <= -5:
        status = "LIQUIDITY WATCH"
        cls = "warning"
    else:
        status = "NO LARGE REPORTED DROP"
        cls = "normal"

    body.append(
        "<tr>"
        f"<td><strong>{html.escape(r['name'])}</strong>"
        f"<small>{html.escape(r['address'])}</small></td>"
        f"<td>{money(r['baseline'])}</td>"
        f"<td>{money(r['latest'])}</td>"
        f"<td class='{cls}'>{pct(c)}</td>"
        f"<td>{r['observations']}</td>"
        f"<td>{r['buys'] if r['buys'] is not None else '—'} / "
        f"{r['sells'] if r['sells'] is not None else '—'}</td>"
        f"<td>{r['traders'] if r['traders'] is not None else '—'}</td>"
        f"<td class='{cls}'>{status}</td>"
        "</tr>"
    )

valid = [r for r in rows if r["change"] is not None]
alerts = [r for r in valid if r["change"] <= -20]
watches = [r for r in valid if -20 < r["change"] <= -5]

page = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PoolPulse | Solana Liquidity Monitor</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#0b1020;color:#edf2ff;font:15px system-ui,sans-serif}
main{max-width:1200px;margin:auto;padding:24px}
header{padding:26px 0}
h1{font-size:32px;margin:0}
.sub{color:#9ba9c5;margin-top:8px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.card{background:#151e33;border:1px solid #283653;border-radius:14px;padding:18px}
.value{font-size:27px;font-weight:750;margin-top:8px}
.muted,small{color:#9ba9c5}
.panel{margin-top:22px;background:#151e33;border:1px solid #283653;border-radius:14px;padding:18px}
.tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:900px}
th,td{text-align:left;padding:13px 10px;border-bottom:1px solid #283653}
th{color:#9ba9c5;font-size:12px;text-transform:uppercase}
td small{display:block;max-width:190px;overflow-wrap:anywhere;font-size:10px;margin-top:4px}
.danger{color:#ff7777}.warning{color:#ffc76b}
.normal{color:#7ed6a3}.neutral{color:#aab4c8}
.note{line-height:1.6;color:#b7c3d9}
footer{margin:24px 0;color:#8795b0;font-size:12px}
@media(max-width:600px){main{padding:16px}h1{font-size:26px}}
</style>
</head>
<body><main>
<header>
<h1>POOLPULSE</h1>
<div class="sub">Solana launch liquidity monitor · Tracked cohort</div>
</header>
<section class="cards">
<div class="card"><div class="muted">Pools tracked</div>
<div class="value">COUNT_POOLS</div></div>
<div class="card"><div class="muted">Historical observations</div>
<div class="value">COUNT_OBS</div></div>
<div class="card"><div class="muted">Sharp-drop alerts</div>
<div class="value danger">COUNT_ALERTS</div></div>
<div class="card"><div class="muted">Liquidity watches</div>
<div class="value warning">COUNT_WATCHES</div></div>
</section>
<section class="panel">
<h2>Pool comparison</h2>
<p class="note">Latest reported liquidity compared with each pool's first recorded
baseline. Transaction counts are the latest captured 15-minute window.
This is a tracked sample, not all Solana launches.</p>
<div class="tablewrap"><table>
<thead><tr><th>Pool</th><th>Baseline</th><th>Latest</th>
<th>Change</th><th>Captures</th><th>Buys / sells</th>
<th>Traders</th><th>Monitoring status</th></tr></thead>
<tbody>TABLE_ROWS</tbody>
</table></div>
</section>
<section class="panel">
<h2>Methodology & limitations</h2>
<p class="note">Source: CoinGecko Onchain API. Liquidity change is calculated as
(latest reserve USD / baseline reserve USD − 1) × 100.
A drop of 20% or more triggers a recheck alert; a drop of 5% to under 20%
triggers a watch. These are monitoring thresholds, not fraud classifications.
Short observation intervals do not establish long-term survival.
Missing values are not treated as zero.</p>
<p class="note">CoinGecko data attribution: Data provided by CoinGecko.</p>
</section>
<footer>Generated from local snapshots. Refresh this dashboard by rerunning
python dashboard.py after collecting new observations.</footer>
</main></body></html>"""

page = (page.replace("COUNT_POOLS", str(len(rows)))
        .replace("COUNT_OBS", str(len(history_rows)))
        .replace("COUNT_ALERTS", str(len(alerts)))
        .replace("COUNT_WATCHES", str(len(watches)))
        .replace("TABLE_ROWS", "\n".join(body)))

Path("dashboard.html").write_text(page)
print("Dashboard created: dashboard.html")
print("Pools:", len(rows), "| observations:", len(history_rows))
print("Sharp-drop alerts:", len(alerts), "| watches:", len(watches))
