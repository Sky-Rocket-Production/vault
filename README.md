# vault

Public receiving addresses and the USD ledger for Sky-Rocket Production, with a daily revenue, cost and net chart.

Profiles: **Data or media collection**; **Automation or CI**. See the [shared repository rules](https://github.com/Sky-Rocket-Production/.github/tree/main/docs).

## Add or remove a wallet

Addresses are never edited by hand. Open Actions -> **wallets** -> **Run workflow**, choose `add` or `remove`, then enter the `chain` and, for `add`, the `address`. The workflow validates the change and opens a pull request; an owner merging that pull request is the approval.

Any blockchain is accepted. `evm`, `solana`, `stellar` and `ton` have a dedicated shape check; every other chain name must carry one generic address of 20-128 letters or digits.

## The chart

![Daily revenue, cost and net](assets/chart.svg)

`assets/chart.svg` is generated from `data/ledger.jsonl` by `python3 scripts/vault.py chart`; it is never edited by hand.

## Recording on-chain revenue

`.github/workflows/ledger.yml` runs daily and on demand: it reads the `evm` address, lists incoming transfers with Etherscan V2, prices them in USD with CoinGecko, appends new `revenue` lines to `data/ledger.jsonl` and opens a pull request. Merging is the approval; `chart.yml` then refreshes the chart. Re-running skips transfers already in the ledger. It needs the `ETHERSCAN_API_KEY` and `COINGECKO_API_KEY` secrets and never writes either to disk.

## Data

| File | Holds |
| --- | --- |
| `data/public-addresses.json` | One receiving address per chain, for example `{"evm": "0x...", "solana": "..."}`; starts empty and is filled by the wallets workflow |
| `data/ledger.jsonl` | One public USD entry per line: `id`, `date`, `type` (`cost` or `revenue`), `amount_cents`, `currency` (`USD`), `description`, `tx_url` |

Both files are public. Private keys, seed phrases and API keys never belong here; the validator rejects secret-like values.

## Keeping the chart current

`.github/workflows/chart.yml` runs when `data/ledger.jsonl` changes on `main`, renders the chart and opens a pull request `chore(chart): refresh the daily chart`. Merge it to publish the new chart.

## Validation

```bash
python3 scripts/vault.py validate
python3 -m unittest discover -s tests
python3 scripts/vault.py chart --check
```

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

[MIT](LICENSE)
