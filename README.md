# PoolPulse

Solana liquidity monitoring and cross-source data integrity.

PoolPulse monitors reported liquidity observations for selected Solana pools using CoinGecko Onchain API data.

## Features
- Timestamped liquidity snapshots.
- Pool reserve and activity monitoring.
- RECHECK and WATCH alerts.
- DATA ANOMALY — VERIFY detection.
- Read-only Solana vault verification prototype.
- Local HTML dashboard.

## Run

Set your CoinGecko API key:

    export CG_API_KEY="YOUR_API_KEY"

Collect observations:

    python collect.py

Generate dashboard:

    python analytics_v2.py

Run prototype verification:

    python two_sided_integrity.py

## Methodology
Liquidity change:

    (latest reserve / first reserve - 1) * 100

- 20% or greater decline: RECHECK
- 5% to under 20% decline: WATCH
- Extreme adjacent reserve discontinuity: DATA ANOMALY — VERIFY

## Limitations
- Selected pool sample, not all Solana launches.
- Short observations do not establish long-term liquidity retention.
- Provider discrepancies require independent verification.
- Vault estimates do not prove redeemability.
- The current verification prototype supports one Meteora CPMM pool.
- Alerts are not fraud or rug-pull verdicts.

CoinGecko data is provided by CoinGecko.

PoolPulse is an experimental monitoring and data-integrity prototype.
