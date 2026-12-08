import json, os, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path

KEY = os.environ.get("CG_API_KEY")
if not KEY:
    raise SystemExit("Missing CG_API_KEY")

source = Path("data/solana-new-pools.json")
output = Path("data/pool-snapshots.jsonl")

pools = json.loads(source.read_text()).get("data", [])
if not pools:
    raise SystemExit("No discovered pools found")

success = failed = 0

for pool in pools:
    attrs = pool.get("attributes", {})
    address = attrs.get("address")
    if not address:
        failed += 1
        continue

    url = (
        "https://pro-api.coingecko.com/api/v3/onchain/"
        f"networks/solana/pools/{address}"
        "?include=base_token,quote_token,dex"
    )
    req = urllib.request.Request(
        url, headers={"x-cg-pro-api-key": KEY}
    )

    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            detail = json.loads(response.read())

        a = detail.get("data", {}).get("attributes", {})
        record = {
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "network": "solana",
            "pool_address": address,
            "pool_created_at": a.get("pool_created_at"),
            "name": a.get("name"),
            "reserve_in_usd": a.get("reserve_in_usd"),
            "volume_usd": a.get("volume_usd"),
            "price_change_percentage": a.get("price_change_percentage"),
            "transactions": a.get("transactions"),
            "fdv_usd": a.get("fdv_usd"),
            "market_cap_usd": a.get("market_cap_usd"),
        }

        with output.open("a") as f:
            f.write(json.dumps(record) + "\n")

        success += 1
        print(f"OK {success}: {record['name']} | liquidity={record['reserve_in_usd']}")

    except Exception as e:
        failed += 1
        print(f"FAILED {address}: {e}")

print("\n===== SNAPSHOT SUMMARY =====")
print("Successful:", success)
print("Failed:", failed)
print("File:", output)
print("Total historical records:", sum(1 for _ in output.open()) if output.exists() else 0)
