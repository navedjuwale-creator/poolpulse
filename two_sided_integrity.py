import os
import json
import base64
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

POOL = "GoKXguqcem1z7qA3JCdwQ8RJRNCJncJSaJPFFVJed5cG"
PROGRAM = "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG"
WRAPPED_SOL = "So11111111111111111111111111111111111111112"
TOKEN_PROGRAMS = {
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
}
RPC = "https://api.mainnet-beta.solana.com"
CG = "https://pro-api.coingecko.com/api/v3"
OUT = Path("data/troll-liquidity-integrity.jsonl")

KEY = os.environ.get("CG_API_KEY")
if not KEY:
    raise SystemExit("Missing CG_API_KEY")

def request_json(url, headers=None, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    h = {"User-Agent": "PoolPulse/1.0"}
    if headers:
        h.update(headers)
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def rpc(method, params):
    result = request_json(
        RPC,
        payload={
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params
        }
    )
    if result.get("error"):
        raise RuntimeError("Solana RPC: " + str(result["error"]))
    return result["result"]

def b58encode(data):
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n = int.from_bytes(data, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = alphabet[r] + out
    zeros = len(data) - len(data.lstrip(b"\0"))
    return "1" * zeros + out

def account_bytes(account):
    return base64.b64decode(account["data"][0])

def token_account(account):
    raw = account_bytes(account)
    if len(raw) < 72:
        raise ValueError("Token vault account too short")
    return {
        "mint": b58encode(raw[:32]),
        "authority": b58encode(raw[32:64]),
        "raw_amount": int.from_bytes(raw[64:72], "little"),
        "program": account["owner"]
    }

def mint_info(account):
    raw = account_bytes(account)
    if len(raw) < 45:
        raise ValueError("Mint account too short")
    return {
        "decimals": raw[44],
        "program": account["owner"]
    }

def cg_get(path):
    return request_json(
        CG + path,
        headers={"x-cg-pro-api-key": KEY}
    )

# 1. Read and validate the Meteora pool account.
pool = rpc("getAccountInfo", [
    POOL, {"encoding": "base64", "commitment": "confirmed"}
])["value"]

if not pool:
    raise SystemExit("Pool account does not exist")
if pool["owner"] != PROGRAM:
    raise SystemExit("Pool owner mismatch; refusing to decode")

raw = account_bytes(pool)
EXPECTED = bytes([241, 154, 109, 4, 17, 177, 109, 188])

if len(raw) != 1112 or raw[:8] != EXPECTED:
    raise SystemExit("Unexpected pool layout/discriminator; refusing to decode")

mint_a = b58encode(raw[168:200])
mint_b = b58encode(raw[200:232])
vault_a = b58encode(raw[232:264])
vault_b = b58encode(raw[264:296])

# 2. Read both vaults and mint accounts in one RPC request.
accounts = rpc("getMultipleAccounts", [
    [vault_a, vault_b, mint_a, mint_b],
    {"encoding": "base64", "commitment": "confirmed"}
])["value"]

if any(a is None for a in accounts):
    raise SystemExit("A vault or mint account is missing")

va, vb = token_account(accounts[0]), token_account(accounts[1])
ma, mb = mint_info(accounts[2]), mint_info(accounts[3])

if va["mint"] != mint_a or vb["mint"] != mint_b:
    raise SystemExit("Vault/mint mismatch")
if va["authority"] != vb["authority"]:
    raise SystemExit("Vault authorities differ")
if va["program"] not in TOKEN_PROGRAMS or vb["program"] not in TOKEN_PROGRAMS:
    raise SystemExit("Unexpected token account program")
if ma["program"] not in TOKEN_PROGRAMS or mb["program"] not in TOKEN_PROGRAMS:
    raise SystemExit("Unexpected mint program")

amount_a = va["raw_amount"] / (10 ** ma["decimals"])
amount_b = vb["raw_amount"] / (10 ** mb["decimals"])

# 3. Fetch the exact DexScreener pair and its base-token USD price.
dex_data = request_json(
    f"https://api.dexscreener.com/latest/dex/pairs/solana/{POOL}"
)
pairs = dex_data.get("pairs") or []
pair = next(
    (p for p in pairs if p.get("pairAddress") == POOL),
    None
)
if pair is None:
    raise SystemExit("Exact pair not returned by DexScreener")

base = pair.get("baseToken") or {}
quote = pair.get("quoteToken") or {}
base_mint = base.get("address")
quote_mint = quote.get("address")
base_price = float(pair.get("priceUsd") or 0)

if base_mint == mint_a and quote_mint == mint_b:
    price_a = base_price
    price_a_source = "DexScreener base-token price"
elif base_mint == mint_b and quote_mint == mint_a:
    price_b = base_price
    price_b_source = "DexScreener base-token price"
else:
    raise SystemExit("DexScreener pair mint identities do not match pool")

# 4. Obtain an independent USD price for the wrapped SOL side.
if mint_a == WRAPPED_SOL:
    sol_side = "a"
elif mint_b == WRAPPED_SOL:
    sol_side = "b"
else:
    raise SystemExit("This module currently requires a wrapped-SOL pool")

sol_price_data = cg_get("/simple/price?ids=solana&vs_currencies=usd")
sol_price = float(sol_price_data["solana"]["usd"])

if sol_side == "a":
    price_a = sol_price
    price_a_source = "CoinGecko SOL spot price"
    price_b_source = "DexScreener base-token price"
else:
    price_b = sol_price
    price_b_source = "CoinGecko SOL spot price"
    price_a_source = "DexScreener base-token price"

value_a = amount_a * price_a
value_b = amount_b * price_b
calculated_total = value_a + value_b

# 5. Fetch CoinGecko's pool-level reserve for comparison.
cg_pool = cg_get(
    f"/onchain/networks/solana/pools/{POOL}"
    "?include=base_token,quote_token,dex"
)
cg_attrs = cg_pool.get("data", {}).get("attributes", {})
cg_reserve = cg_attrs.get("reserve_in_usd")

dex_liquidity = (pair.get("liquidity") or {}).get("usd")

def difference_pct(reference, calculated):
    if reference is None:
        return None
    reference = float(reference)
    if reference == 0:
        return None
    return round((calculated / reference - 1) * 100, 4)

record = {
    "captured_at": datetime.now(timezone.utc).isoformat(),
    "pool": POOL,
    "dex": pair.get("dexId"),
    "verification": "ONCHAIN_VAULTS_READ",
    "token_a": {
        "mint": mint_a,
        "vault": vault_a,
        "raw_amount": va["raw_amount"],
        "decimals": ma["decimals"],
        "amount": amount_a,
        "price_usd": price_a,
        "price_source": price_a_source,
        "value_usd": value_a
    },
    "token_b": {
        "mint": mint_b,
        "vault": vault_b,
        "raw_amount": vb["raw_amount"],
        "decimals": mb["decimals"],
        "amount": amount_b,
        "price_usd": price_b,
        "price_source": price_b_source,
        "value_usd": value_b
    },
    "calculated_two_sided_usd": calculated_total,
    "coingecko_reserve_usd": cg_reserve,
    "dexscreener_liquidity_usd": dex_liquidity,
    "vs_coingecko_pct": difference_pct(cg_reserve, calculated_total),
    "vs_dexscreener_pct": difference_pct(dex_liquidity, calculated_total),
    "sol_usd_price": sol_price
}

OUT.parent.mkdir(exist_ok=True)
with OUT.open("a") as f:
    f.write(json.dumps(record) + "\n")

print("\n===== POOLPULSE TWO-SIDED INTEGRITY =====")
print("Pool:", POOL)
print("DEX:", pair.get("dexId"))
print(f"Token A: {amount_a:,.9f} | ${value_a:,.8f}")
print(f"Token B: {amount_b:,.9f} | ${value_b:,.8f}")
print(f"Calculated two-sided value: ${calculated_total:,.8f}")
print("CoinGecko pool reserve:", cg_reserve)
print("DexScreener liquidity:", dex_liquidity)
print("Difference vs CoinGecko (%):", record["vs_coingecko_pct"])
print("Difference vs DexScreener (%):", record["vs_dexscreener_pct"])
print("Saved:", OUT)
