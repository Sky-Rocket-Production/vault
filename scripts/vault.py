#!/usr/bin/env python3
"""Validate vault data, manage public receiving addresses and render the chart.

Subcommands:
    validate
    wallet list | add <chain> <address> | remove <chain>
    chart [--check]

`data/public-addresses.json` maps a chain name to one receiving address. Any
chain is accepted: evm, solana, stellar and ton have a dedicated shape check,
every other chain must look like one generic address. `data/ledger.jsonl`
holds one public USD entry per line. `assets/chart.svg` is rendered from the
ledger, grouped by day, as revenue and cost columns with a net line.

Invariant: this repository only ever holds public addresses and public USD
ledger entries. Private keys, seed phrases and API keys are rejected, and this
script is the only writer of the addresses file and the chart.
"""

import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
ADDRESSES = ROOT / "data/public-addresses.json"
LEDGER = ROOT / "data/ledger.jsonl"
CHART = ROOT / "assets/chart.svg"

EVM = re.compile(r"^0x[0-9a-fA-F]{40}$")
SOLANA = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
STELLAR = re.compile(r"^G[A-Z2-7]{55}$")
TON = re.compile(r"^(EQ|UQ)[A-Za-z0-9_-]{46}$")
# A chain with no dedicated pattern must still look like one address, never a sentence or a key.
GENERIC = re.compile(r"^[A-Za-z0-9]{20,128}$")
CHAIN_PATTERNS = {"evm": EVM, "solana": SOLANA, "stellar": STELLAR, "ton": TON}
CHAIN_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
SECRET = re.compile(r"(private[_ -]?key|seed phrase|mnemonic|api[_ -]?key|token)", re.I)

WIDTH, HEIGHT = 1000, 420
PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 95, 35, 40, 55


def address_error(chain, address):
    """None when the address is valid for its chain, else the reason."""
    if not isinstance(chain, str) or not CHAIN_NAME.fullmatch(chain):
        return f"{chain!r}: chain must be lowercase letters, digits or dashes"
    if not isinstance(address, str) or not address:
        return f"{chain}: address must be a non-empty string"
    pattern = CHAIN_PATTERNS.get(chain, GENERIC)
    if not pattern.fullmatch(address):
        return f"{chain}: invalid address"
    return None


def read_addresses():
    data = json.loads(ADDRESSES.read_text())
    if not isinstance(data, dict):
        raise ValueError("public addresses must be an object of chain to address")
    return data


def write_addresses(data):
    """Write sorted, through a temporary file in the same directory, then replace."""
    body = json.dumps(dict(sorted(data.items())), indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=ADDRESSES.parent, prefix=".public-addresses-", suffix=".json")
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(body)
        os.replace(tmp, ADDRESSES)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def validate_addresses():
    text = ADDRESSES.read_text()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("public addresses must be an object of chain to address")
    if SECRET.search(text):
        raise ValueError("secret-like field in public addresses")
    for chain, address in data.items():
        error = address_error(chain, address)
        if error:
            raise ValueError(error)


def validate_ledger():
    seen = set()
    for number, line in enumerate(LEDGER.read_text().splitlines(), 1):
        if not line.strip():
            continue
        if SECRET.search(line):
            raise ValueError(f"secret-like content on ledger line {number}")
        entry = json.loads(line)
        if entry["id"] in seen:
            raise ValueError(f"duplicate ledger id: {entry['id']}")
        seen.add(entry["id"])
        if entry.get("schema_version") != 1:
            raise ValueError(f"unsupported schema_version on line {number}")
        if entry.get("type") not in {"cost", "revenue"}:
            raise ValueError(f"invalid type on line {number}")
        if not isinstance(entry.get("amount_cents"), int) or entry["amount_cents"] < 0:
            raise ValueError(f"invalid amount_cents on line {number}")
        if entry.get("currency") != "USD":
            raise ValueError(f"invalid currency on line {number}")
        try:
            date.fromisoformat(entry["date"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid date on line {number}") from exc
        if urlparse(entry.get("tx_url", "")).scheme not in {"http", "https"}:
            raise ValueError(f"invalid tx_url on line {number}")


def daily_totals():
    """{date: (revenue_cents, cost_cents)} sorted by day."""
    totals = {}
    for line in LEDGER.read_text().splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        revenue, cost = totals.get(entry["date"], (0, 0))
        if entry["type"] == "revenue":
            revenue += entry["amount_cents"]
        else:
            cost += entry["amount_cents"]
        totals[entry["date"]] = (revenue, cost)
    return dict(sorted(totals.items()))


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_chart(totals):
    """Deterministic SVG: one revenue and one cost column per day, plus the net line."""
    plot_width = WIDTH - PAD_LEFT - PAD_RIGHT
    plot_height = HEIGHT - PAD_TOP - PAD_BOTTOM
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img" aria-label="Daily revenue, cost and net">',
        '<style>text{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;fill:#536471}.axis{stroke:#eff3f4}.title{font-size:14px;font-weight:700;fill:#0f1419}.legend{font-size:12px}</style>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]
    if not totals:
        parts.append(f'<text x="{WIDTH / 2}" y="{HEIGHT / 2}" text-anchor="middle" class="title">No ledger entries yet</text>')
        parts.append("</svg>")
        return "\n".join(parts) + "\n"

    days = list(totals)
    values = [value for pair in totals.values() for value in pair] + [r - c for r, c in totals.values()]
    peak = max(values + [1])
    net = [r - c for r, c in totals.values()]
    low = min(net + [0])
    span = peak - low or 1
    base_y = PAD_TOP + plot_height
    slot = plot_width / len(days)
    column = max(2.0, min(14.0, slot / 5))
    scale = plot_height / span

    def y_of(value):
        return base_y - (value - low) * scale

    parts.append(f'<text x="{PAD_LEFT}" y="20" class="title">Daily revenue, cost and net (USD)</text>')
    parts.append(f'<text x="{WIDTH - PAD_RIGHT}" y="20" text-anchor="end" class="legend">peak ${peak / 100:,.2f}</text>')
    parts.append(f'<line x1="{PAD_LEFT}" y1="{y_of(0)}" x2="{WIDTH - PAD_RIGHT}" y2="{y_of(0)}" class="axis"/>')
    parts.append(f'<text x="{PAD_LEFT - 8}" y="{y_of(0) + 4}" text-anchor="end" class="legend">$0</text>')
    parts.append(f'<text x="{PAD_LEFT - 8}" y="{y_of(peak) + 4}" text-anchor="end" class="legend">${peak / 100:,.2f}</text>')
    if low < 0:
        parts.append(f'<text x="{PAD_LEFT - 8}" y="{y_of(low) + 4}" text-anchor="end" class="legend">-${-low / 100:,.2f}</text>')

    for index, (day, (revenue, cost)) in enumerate(totals.items()):
        center = PAD_LEFT + slot * index + slot / 2
        for offset, amount, color in ((-column, revenue, "#1a7f37"), (0, cost, "#d1242f")):
            top = y_of(amount)
            height = max(0.0, y_of(0) - top)
            parts.append(
                f'<rect x="{center + offset:.1f}" y="{top:.1f}" width="{column:.1f}" height="{height:.1f}" fill="{color}" opacity="0.85"/>'
            )
        if len(days) <= 14 or index % max(1, len(days) // 7) == 0:
            parts.append(f'<text x="{center:.1f}" y="{base_y + 18}" text-anchor="middle" class="legend">{esc(day[5:])}</text>')

    points = " ".join(f"{PAD_LEFT + slot * index + slot / 2:.1f},{y_of(value):.1f}" for index, value in enumerate(net))
    parts.append(f'<polyline points="{points}" fill="none" stroke="#1d9bf0" stroke-width="2"/>')
    legend = [("revenue", "#1a7f37"), ("cost", "#d1242f"), ("net", "#1d9bf0")]
    x = PAD_LEFT
    for label, color in legend:
        parts.append(f'<rect x="{x}" y="{HEIGHT - 18}" width="10" height="10" fill="{color}"/>')
        parts.append(f'<text x="{x + 14}" y="{HEIGHT - 9}" class="legend">{label}</text>')
        x += 70
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def chart(check=False):
    rendered = render_chart(daily_totals())
    if check:
        current = CHART.read_text() if CHART.exists() else ""
        if current != rendered:
            print(f"{CHART} is stale; run python3 scripts/vault.py chart", file=sys.stderr)
            return False
        return True
    CHART.parent.mkdir(parents=True, exist_ok=True)
    CHART.write_text(rendered)
    print(f"wrote {CHART}")
    return True


def wallet(args):
    if not args or args[0] == "list":
        data = read_addresses()
        print("\n".join(f"{chain}\t{address}" for chain, address in sorted(data.items())) or "no saved addresses")
        return
    if args[0] in {"add", "remove"} and deps_ok(args):
        data = read_addresses()
        chain = args[1].strip().lower()
        if args[0] == "add":
            address = args[2].strip()
            if SECRET.search(address):
                raise ValueError("that looks like a secret, not a public address")
            error = address_error(chain, address)
            if error:
                raise ValueError(error)
            if chain in data:
                raise ValueError(f"{chain}: already has an address; remove it first")
            data[chain] = address
        else:
            if chain not in data:
                raise ValueError(f"{chain}: no saved address")
            del data[chain]
        write_addresses(data)
        print(f"{'added' if args[0] == 'add' else 'removed'} {chain}")
        return
    raise ValueError("use: wallet list | wallet add <chain> <address> | wallet remove <chain>")


def deps_ok(args):
    expected = 3 if args[0] == "add" else 2
    if len(args) != expected:
        raise ValueError(f"wallet {args[0]} takes {expected - 1} argument(s)")
    return True


def validate():
    validate_addresses()
    validate_ledger()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "validate"
    try:
        if command == "validate" and len(args) <= 1:
            validate()
            print("vault validation: ok")
        elif command == "wallet":
            wallet(args[1:])
        elif command == "chart":
            if not chart("--check" in args[1:]):
                return 1
        else:
            print("use: validate | wallet ... | chart [--check]", file=sys.stderr)
            return 2
    except ValueError as error:
        print(f"vault: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
