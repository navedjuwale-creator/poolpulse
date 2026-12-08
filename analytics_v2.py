import json
import html
from pathlib import Path
from datetime import datetime, timezone

DATA = Path("data/pool-snapshots.jsonl")
OUT = Path("dashboard-v2.html")

if not DATA.exists():
    raise SystemExit("Missing data/pool-snapshots.jsonl")

records = []
for line in DATA.read_text().splitlines():
    try:
        records.append(json.loads(line))
    except json.JSONDecodeError:
        continue

if not records:
    raise SystemExit("No valid observations found")

def number(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None

def dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None

groups = {}
for r in records:
    address = r.get("pool_address")
    if address:
        groups.setdefault(address, []).append(r)

pools = []
for address, observations in groups.items():
    observations.sort(key=lambda x: x.get("captured_at", ""))
    first, latest = observations[0], observations[-1]

    start = dt(first.get("captured_at"))
    end = dt(latest.get("captured_at"))
    elapsed = (end - start).total_seconds() / 3600 if start and end else None

    baseline = number(first.get("reserve_in_usd"))
    current = number(latest.get("reserve_in_usd"))

    change = None
    if baseline is not None and current is not None and baseline > 0:
        change = (current / baseline - 1) * 100

    # Flag extreme adjacent source discontinuities for verification.
    valid_reserves = [
        number(o.get("reserve_in_usd")) for o in observations
    ]
    valid_reserves = [v for v in valid_reserves if v is not None and v > 0]

    source_discontinuity = any(
        current / previous < 0.01 or current / previous > 100
        for previous, current in zip(valid_reserves, valid_reserves[1:])
        if previous > 0
    )

    status = "INSUFFICIENT DATA"
    if source_discontinuity:
        change = None
        status = "DATA ANOMALY — VERIFY"
    elif change is not None:
        if change <= -20:
            status = "RECHECK"
        elif change <= -5:
            status = "WATCH"
        else:
            status = "NO LARGE REPORTED DROP"

    transactions = latest.get("transactions") or {}
    m15 = transactions.get("m15") or {}

    pools.append({
        "address": address,
        "name": latest.get("name") or first.get("name") or address,
        "observations": observations,
        "first": first,
        "latest": latest,
        "elapsed": elapsed,
        "change": change,
        "status": status,
        "buys": m15.get("buys"),
        "sells": m15.get("sells"),
        "traders": m15.get("unique_traders"),
    })

pools.sort(key=lambda p: (
    p["change"] is None,
    p["change"] if p["change"] is not None else 0
))

def money(v):
    v = number(v)
    if v is None:
        return "—"
    if 0 < abs(v) < 0.01:
        return "$" + format(v, ",.8f").rstrip("0").rstrip(".")
    return "$" + format(v, ",.2f")

def pct(v):
    return "—" if v is None else f"{v:+.2f}%"

def esc(v):
    return html.escape(str(v if v is not None else "—"))


# Latest saved two-sided vault verification
integrity_path = Path("data/troll-liquidity-integrity.jsonl")
integrity_panel = '<section class="panel note">No saved verification record.</section>'

if integrity_path.exists():
    valid = []
    for line in integrity_path.read_text().splitlines():
        try:
            valid.append(json.loads(line))
        except json.JSONDecodeError:
            pass

    if valid:
        v = valid[-1]

        def safe(value):
            return html.escape(str(value if value is not None else "—"))

        def usd(value, places=2):
            try:
                return "$" + format(float(value), f",.{places}f")
            except (TypeError, ValueError):
                return "—"

        try:
            gap = float(v["vs_coingecko_pct"])
            gap_text = f"{gap:+,.2f}%"
            status = "MATERIAL DISCREPANCY" if abs(gap) >= 5 else "CLOSE AGREEMENT"
        except (KeyError, TypeError, ValueError):
            gap_text, status = "Not comparable", "NOT AVAILABLE"

        integrity_panel = f"""
<section class="panel note">
<strong>Two-sided on-chain liquidity check</strong>
<div class="cards">
<div class="card">RPC-read vault estimate<div class="value">{usd(v.get('calculated_two_sided_usd'), 5)}</div></div>
<div class="card">DexScreener liquidity<div class="value">{usd(v.get('dexscreener_liquidity_usd'))}</div></div>
<div class="card">CoinGecko reserve<div class="value">{usd(v.get('coingecko_reserve_usd'), 8)}</div></div>
</div>
<strong>{safe(status)}</strong><br>
Difference versus CoinGecko: {safe(gap_text)}<br>
Pool: <code>{safe(v.get('pool'))}</code><br>
DEX: {safe(v.get('dex'))}<br>
Captured: {safe(v.get('captured_at'))}<br><br>
Estimate uses RPC-read vault balances and third-party prices.
Provider figures are comparisons, not independent balance proofs.
One-pool observation only; not a security audit or proof of redeemability.
</section>
"""

def sparkline(observations):
    vals = [number(r.get("reserve_in_usd")) for r in observations]
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return '<span class="muted">Need more observations</span>'
    lo, hi = min(vals), max(vals)
    spread = hi - lo or 1
    coords = []
    for i, v in enumerate(vals):
        x = 4 + i * 192 / max(1, len(vals)-1)
        y = 48 - ((v-lo)/spread)*40
        coords.append(f"{x:.1f},{y:.1f}")
    return (
        '<svg viewBox="0 0 200 52" role="img" aria-label="Liquidity trend">'
        '<polyline points="' + " ".join(coords) +
        '" fill="none" stroke="#62b5ff" stroke-width="2.5" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '</svg>'
    )

alerts = sum(p["status"] == "RECHECK" for p in pools)
watches = sum(p["status"] == "WATCH" for p in pools)
eligible_24h = sum(p["elapsed"] is not None and p["elapsed"] >= 24 for p in pools)
eligible_7d = sum(p["elapsed"] is not None and p["elapsed"] >= 168 for p in pools)

rows = []
for p in pools:
    elapsed = "—" if p["elapsed"] is None else f'{p["elapsed"]:.2f} h'
    short = p["elapsed"] is not None and p["elapsed"] < 1
    interval_note = "SHORT INTERVAL" if short else "Elapsed"
    cls = "anomaly" if p["status"].startswith("DATA ANOMALY") else "alert" if p["status"] == "RECHECK" else "watch" if p["status"] == "WATCH" else "normal"
    rows.append(f"""
    <tr>
      <td><strong>{esc(p['name'])}</strong><small>{esc(p['address'])}</small></td>
      <td>{money(p['first'].get('reserve_in_usd'))}</td>
      <td>{money(p['latest'].get('reserve_in_usd'))}</td>
      <td class="{cls}">{pct(p['change'])}</td>
      <td>{len(p['observations'])}</td>
      <td>{esc(elapsed)}<small>{interval_note}</small></td>
      <td>{esc(p['buys'])} / {esc(p['sells'])}<small>Latest 15m window</small></td>
      <td>{esc(p['traders'])}</td>
      <td>{sparkline(p['observations'])}</td>
      <td class="{cls}">{esc(p['status'])}</td>
    </tr>
    """)

generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PoolPulse Analytics v2</title>
<style>
:root{{color-scheme:dark}}
*{{box-sizing:border-box}}
body{{margin:0;background:#0b1020;color:#e8edf7;font:14px system-ui, sans-serif}}
main{{max-width:1500px;margin:auto;padding:24px}}
h1{{margin:0;font-size:28px}} h2{{margin-top:30px}}
.sub,.muted,small{{color:#94a3b8}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:22px 0}}
.card{{background:#151e32;border:1px solid #293650;border-radius:12px;padding:16px}}
.value{{font-size:26px;font-weight:700;margin-top:6px}}
.panel{{background:#151e32;border:1px solid #293650;border-radius:12px;padding:18px;margin:16px 0}}
.tablewrap{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%;min-width:1150px}}
th,td{{padding:12px 10px;text-align:left;border-bottom:1px solid #293650;vertical-align:middle}}
th{{color:#aabbd3;font-size:12px;position:sticky;top:0;background:#151e32}}
td small{{display:block;font-size:11px;max-width:210px;overflow-wrap:anywhere;margin-top:4px}}
.alert{{color:#ff7777;font-weight:700}} .anomaly{{color:#f4a261;font-weight:700}} .watch{{color:#f4c76b;font-weight:700}}
.normal{{color:#8bd6a4}} svg{{width:150px;height:42px}}
.note{{line-height:1.6;color:#bac7da}}
footer{{margin-top:28px;color:#94a3b8;font-size:12px}}
</style>
</head>
<body><main>
<h1>POOLPULSE <span class="sub">Analytics v2</span></h1>
<div class="sub">Solana launch liquidity monitor · Tracked cohort · Generated {generated}</div>

<section class="cards">
<div class="card">Pools tracked<div class="value">{len(pools)}</div></div>
<div class="card">Observations<div class="value">{len(records)}</div></div>
<div class="card">Recheck alerts<div class="value alert">{alerts}</div></div>
<div class="card">Liquidity watches<div class="value watch">{watches}</div></div>
<div class="card">24h eligible pools<div class="value">{eligible_24h}</div></div>
<div class="card">7d eligible pools<div class="value">{eligible_7d}</div></div>
</section>

<section class="panel note">
<strong>How to read this dashboard</strong><br>
Trend lines use all available recorded liquidity observations for each pool.
Change compares the first recorded observation with the latest. Buy/sell and
trader counts represent the latest captured 15-minute window. A short interval
is explicitly flagged; it is not evidence of long-term liquidity retention.
The 24h and 7d counters indicate only whether the observation span is long
enough for those measurements, not whether a pool survived.
</section>

<h2>Pool comparison and trends</h2>
<div class="panel tablewrap">
<table>
<thead><tr>
<th>Pool / address</th><th>First liquidity</th><th>Latest liquidity</th>
<th>Change</th><th>Captures</th><th>Observation span</th>
<th>Buys / sells</th><th>Traders</th><th>Liquidity trend</th><th>Status</th>
</tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</div>

<section class="panel note">
{integrity_panel}\n<strong>Methodology & limitations</strong><br>
Source: CoinGecko Onchain API. Liquidity change =
(latest reserve USD / first recorded reserve USD − 1) × 100.
A decline of 20% or more triggers a recheck; a decline of 5% to under 20%
triggers a watch. These are monitoring thresholds, not fraud classifications.
Adjacent positive reserve observations differing by more than 100× or falling
below 1/100 of the previous value are flagged DATA ANOMALY — VERIFY and are
not treated as confirmed liquidity declines. The reported trend remains visible
for investigation. Provider-reported reserves may require independent checks
against on-chain vault balances and other data sources.
A short observation span cannot establish survival. Missing values are not
treated as zero. This is a tracked sample, not all Solana launches.
<br><br><strong>CoinGecko data attribution:</strong> Data provided by CoinGecko.
</section>
<footer>Generated locally from private snapshot files. Refresh with
<code>python analytics_v2.py</code>. No API key is embedded in this dashboard.</footer>
</main></body></html>
"""

OUT.write_text(page)
OUT.chmod(0o600)
print("Created:", OUT)
print("Pools:", len(pools), "| observations:", len(records))
print("Recheck alerts:", alerts, "| watches:", watches)
print("24h eligible:", eligible_24h, "| 7d eligible:", eligible_7d)
print("Original dashboard.py and dashboard.html were not modified.")
