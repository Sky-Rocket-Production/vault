#!/usr/bin/env python3
"""Append USD revenue entries for incoming EVM transfers to data/ledger.jsonl.

Reads `data/public-addresses.json`, asks Etherscan V2 for the normal
transactions to the `evm` address, prices each new incoming transfer with
CoinGecko and appends one revenue line per transfer. Re-running is safe: an id
already in the ledger is skipped. Keys come from ETHERSCAN_API_KEY and
COINGECKO_API_KEY and are never written to disk.
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vault  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ADDRESSES = ROOT / "data/public-addresses.json"
LEDGER = ROOT / "data/ledger.jsonl"

ETHERSCAN = "https://api.etherscan.io/v2/api"
COINGECKO = "https://api.coingecko.com/api/v3"
# chain name in public-addresses.json -> (Etherscan chainid, CoinGecko coin id, explorer tx url)
EVM_CHAINS = {"evm": (1, "ethereum", "https://etherscan.io/tx/")}


def get_json(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def etherscan_txs(chain_id, address, key):
    query = urllib.parse.urlencode(
        {
            "chainid": chain_id,
            "module": "account",
            "action": "txlist",
            "address": address,
            "sort": "asc",
            "apikey": key,
        }
    )
    data = get_json(f"{ETHERSCAN}?{query}")
    if data.get("status") != "1":
        if data.get("message") == "No transactions found":
            return []
        raise RuntimeError(f"etherscan: {data.get('message')}: {data.get('result')}")
    return data["result"]


def incoming(txs, address):
    want = address.lower()
    for tx in txs:
        if tx.get("to", "").lower() != want:
            continue
        if tx.get("isError") == "1":
            continue
        if int(tx.get("value", "0")) <= 0:
            continue
        yield tx


def coin_prices(coin, start_ts, end_ts, key):
    query = urllib.parse.urlencode(
        {"vs_currency": "usd", "from": start_ts, "to": end_ts, "interval": "daily"}
    )
    data = get_json(
        f"{COINGECKO}/coins/{coin}/market_chart/range?{query}",
        {"x-cg-demo-api-key": key},
    )
    prices = [(int(ts) // 1000, float(price)) for ts, price in data.get("prices", [])]
    if not prices:
        raise RuntimeError(f"coingecko: no prices for {coin}")
    return sorted(prices)


def price_at(prices, timestamp):
    return min(prices, key=lambda item: abs(item[0] - timestamp))[1]


def make_entry(chain_id, explorer, tx, price):
    wei = int(tx["value"])
    amount = wei / 1e18
    day = datetime.fromtimestamp(int(tx["timeStamp"]), timezone.utc).date().isoformat()
    return {
        "schema_version": 1,
        "id": f"etherscan-{chain_id}-{tx['hash']}",
        "date": day,
        "type": "revenue",
        "amount_cents": round(amount * price * 100),
        "currency": "USD",
        "description": f"{amount:.6f} ETH received",
        "tx_url": f"{explorer}{tx['hash']}",
    }


def existing_ids(path):
    return {
        json.loads(line)["id"]
        for line in path.read_text().splitlines()
        if line.strip()
    }


def fetch(addresses, etherscan_key, coingecko_key):
    entries = []
    seen = existing_ids(LEDGER)
    for chain, address in addresses.items():
        if chain not in EVM_CHAINS:
            continue
        chain_id, coin, explorer = EVM_CHAINS[chain]
        txs = [
            tx
            for tx in incoming(etherscan_txs(chain_id, address, etherscan_key), address)
            if f"etherscan-{chain_id}-{tx['hash']}" not in seen
        ]
        if not txs:
            continue
        stamps = [int(tx["timeStamp"]) for tx in txs]
        prices = coin_prices(coin, min(stamps), max(stamps) + 86400, coingecko_key)
        for tx in txs:
            entry = make_entry(chain_id, explorer, tx, price_at(prices, int(tx["timeStamp"])))
            if entry["id"] in seen:
                continue
            seen.add(entry["id"])
            entries.append(entry)
    return entries


def append_entries(entries, path=None):
    path = path or LEDGER
    if not entries:
        print("ledger: no new on-chain revenue")
        return False
    text = path.read_text()
    if text and not text.endswith("\n"):
        text += "\n"
    text += "".join(json.dumps(entry) + "\n" for entry in entries)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)
    print(f"ledger: appended {len(entries)} revenue entr{'y' if len(entries) == 1 else 'ies'}")
    return True


def main():
    addresses = json.loads(ADDRESSES.read_text())
    if not any(chain in EVM_CHAINS for chain in addresses):
        print("ledger: no evm address to fetch")
        return 0
    etherscan_key = os.environ.get("ETHERSCAN_API_KEY", "")
    coingecko_key = os.environ.get("COINGECKO_API_KEY", "")
    if not etherscan_key or not coingecko_key:
        print("ledger: ETHERSCAN_API_KEY and COINGECKO_API_KEY are required", file=sys.stderr)
        return 1
    entries = fetch(addresses, etherscan_key, coingecko_key)
    if append_entries(entries):
        vault.validate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
