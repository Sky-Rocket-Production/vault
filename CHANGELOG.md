# Changelog

Entries follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `scripts/fetch_ledger.py` and the daily `ledger` workflow, which record incoming EVM transfers as USD revenue in `data/ledger.jsonl` using Etherscan and CoinGecko.
- Initial public-address, ledger and chart tooling.
