import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime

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

alerts = []

print("\n========== POOLPULSE ALERT REPORT ==========")

for address, start in baseline.items():
    records = sorted(history[address], key=lambda r: r["captured_at"])
    if not records:
        continue

    latest = records[-1]
    start_liq = start.get("reserve_in_usd")
    current_liq = latest.get("reserve_in_usd")
    name = start.get("name") or address

    print(f"\n{name}")
    print("Observations:", len(records))

    if start_liq is None or current_liq is None or float(start_liq) <= 0:
        print("Status: INSUFFICIENT LIQUIDITY DATA")
        continue

    change = (float(current_liq) / float(start_liq) - 1) * 100
    first_time = datetime.fromisoformat(records[0]["captured_at"])
    last_time = datetime.fromisoformat(latest["captured_at"])
    elapsed = (last_time - first_time).total_seconds() / 60

    if change <= -20:
        status = "SHARP DROP - RECHECK"
        alerts.append((change, name, elapsed))
    elif change <= -5:
        status = "LIQUIDITY WATCH"
        alerts.append((change, name, elapsed))
    else:
        status = "NO LARGE REPORTED DROP"

    print(f"Baseline: ${float(start_liq):,.2f}")
    print(f"Latest:   ${float(current_liq):,.2f}")
    print(f"Change:   {change:+.2f}%")
    print(f"Elapsed:  {elapsed:.2f} minutes")
    print("Alert:", status)

    tx = latest.get("transactions") or {}
    m15 = tx.get("m15") or {}
    if m15:
        print(
            "Latest recorded 15m activity:",
            "buys", m15.get("buys"),
            "| sells", m15.get("sells"),
            "| unique traders", m15.get("unique_traders")
        )

print("\n========== PRIORITY ALERTS ==========")
if alerts:
    for change, name, elapsed in sorted(alerts):
        print(f"{name}: {change:+.2f}% over {elapsed:.2f} minutes")
else:
    print("No threshold alerts.")

print("\nThese are monitoring alerts, not rug-pull or survival verdicts.")
print("Two closely spaced observations do not establish long-term liquidity retention.")
