# PoolPulse

**Solana liquidity monitoring and cross-source data integrity.**

PoolPulse is an experimental monitoring prototype that tracks reported liquidity observations for selected Solana pools using CoinGecko Onchain API data. It combines historical observations, anomaly detection and a read-only verification prototype for one Meteora CPMM pool.

## Features

- Timestamped pool liquidity snapshots.
- Liquidity and trading-activity monitoring.
- RECHECK and WATCH monitoring alerts.
- DATA ANOMALY — VERIFY detection for extreme reserve discontinuities.
- Read-only Solana vault verification prototype.
- Cross-source comparison with CoinGecko and DexScreener.
- Locally generated HTML dashboard.

## Requirements

- Python 3.
- CoinGecko API key with access to the Onchain API.
- Internet connection for API and RPC requests.

The Python scripts use standard-library modules; no third-party Python packages are required.

## Setup

Set your CoinGecko API key in the terminal:

    export CG_API_KEY="YOUR_API_KEY"

The key is read from the environment and should never be committed to Git.

The `data/` directory contains local input files and historical observations. These files are not included in the public repository; prepare your own local data before running the collector or dashboard.


### Prepare the pool input

The collector expects this local file:

    data/solana-new-pools.json

It must contain a JSON object with a `data` array. Each pool entry must have an `attributes.address` field.

Example structure:

    {
      "data": [
        {
          "attributes": {
            "address": "POOL_ADDRESS_FROM_COINGECKO"
          }
        }
      ]
    }

This input file must be prepared separately. The current `collect.py` script fetches details for supplied pool addresses; it does not discover pools itself.

## Run

From the project directory:

    python collect.py

This appends successful observations to:

    data/pool-snapshots.jsonl

Run the read-only verification prototype:

    python two_sided_integrity.py

Then generate the dashboard:

    python analytics_v2.py

Open the generated local file:

    dashboard-v2.html

The dashboard is generated from local snapshot and verification data. It does not contain the API key.

## Monitoring methodology

Liquidity percentage change:

    (latest reserve / first reserve - 1) * 100

Monitoring thresholds:

- Decline of 20% or greater: RECHECK.
- Decline of 5% to under 20%: WATCH.
- Extreme adjacent reserve discontinuity: DATA ANOMALY — VERIFY.

These are monitoring thresholds, not fraud classifications.

Adjacent positive reserve observations differing by more than 100 times, or falling below 1/100 of the previous value, are flagged for verification rather than treated as confirmed liquidity declines.

Missing observations are not treated as zero. A short observation period cannot establish long-term liquidity retention. The 24-hour and 7-day eligibility indicators describe observation-span eligibility, not proof of survival.

## On-chain verification prototype

The current verification prototype checks one configured Meteora CPMM pool using read-only Solana RPC calls.

It examines pool and vault account information and compares an RPC-derived vault estimate with third-party liquidity and reserve figures.

This prototype is limited to its configured pool and supported account layout. Cross-source agreement is useful evidence, but does not independently prove asset ownership, redeemability or complete pool solvency.

## Dashboard screenshots

The following images show the PoolPulse dashboard generated from the recorded dataset.

![PoolPulse dashboard screenshot 1](screenshots/poolpulse-overview.jpg)

![PoolPulse dashboard screenshot 2](screenshots/poolpulse-alerts.jpg)

![PoolPulse dashboard screenshot 3](screenshots/poolpulse-verification.jpg)

## Limitations

- The tracked pool sample is selected, not all Solana launches.
- Pool discovery is not currently automated by `collect.py`.
- Short observation windows cannot establish long-term liquidity retention.
- Provider discrepancies require independent investigation.
- Vault estimates do not prove redeemability.
- The current on-chain verification prototype supports one Meteora CPMM pool.
- Alerts are not fraud, rug-pull or security-audit verdicts.

## How CoinGecko API is used

CoinGecko Onchain API is a core data source. `collect.py` retrieves pool details for the Solana pool addresses supplied in `data/solana-new-pools.json` and records timestamped observations. The analytics dashboard uses these observations to monitor reported liquidity and trading activity over time.

The collector uses the `CG_API_KEY` environment variable. Pool discovery is not automated by this prototype.

## How Solana is used

PoolPulse uses read-only Solana mainnet RPC calls to inspect a configured Meteora CPMM pool and its vault accounts. The verification prototype checks account ownership, pool layout, token mints and vault balances, then compares an estimated vault value with external data sources.

No wallet connection, signing, token transfer or transaction approval is required. The current verification implementation supports one configured Meteora CPMM pool only.

## Hackathon build

PoolPulse was developed as a prototype during the Long Tail hackathon build window (1–15 December 2026). The hackathon-period implementation brings together CoinGecko Onchain liquidity observations, historical monitoring, reserve-discontinuity warnings and a read-only Solana vault comparison. The public repository's first prototype commit is dated 8 December 2026.

## Data attribution

CoinGecko API data is attributed wherever displayed using the exact wording: **Data by CoinGecko API**. Other comparison data sources are identified in the dashboard.

PoolPulse is an experimental monitoring and data-integrity prototype.
