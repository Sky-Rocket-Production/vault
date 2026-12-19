# Contributing

Contributions to `vault` follow the shared organisation rules. Every rule it follows is the shared set in [Sky-Rocket-Production/.github](https://github.com/Sky-Rocket-Production/.github/tree/main/docs).

## What a change has to be

- Public-only: never add a private key, seed phrase, token or credential.
- Append-only ledger: an entry already published is never edited; a new one gets a new stable id.
- Validated: the change passes `python3 scripts/vault.py validate`.
- Documented: a data shape change updates the table in the README.
- Tested: changed validation behaviour comes with a focused test.
- Generated files are never edited by hand: `assets/chart.svg` is written only by `python3 scripts/vault.py chart`, and `data/public-addresses.json` only by `python3 scripts/vault.py wallet`.

## How to contribute

1. Create a throwaway branch.
2. Run `python3 scripts/vault.py validate`.
3. Run `python3 -m unittest discover -s tests`.
4. Review the complete diff for secrets and unrelated files.
5. Open a pull request; do not push directly to the default branch.

## Working on the scripts

`scripts/vault.py` is the only writer of `data/public-addresses.json` and `assets/chart.svg`. `tests/test_vault.py` points it at a temporary directory, so a test never touches real data. Run the exact commands CI runs from the repository root.

## Exception: `assets/chart.svg`

The shared repository rules say a repository does not carry artwork in `assets/`. Here the requirement being adjusted is that rule, the scope is exactly this one file, and the reason is that it is a generated data chart, not branding artwork. The safeguard is that the script renders it deterministically, `chart --check` fails when it is stale, and CI enforces that. Review this exception if the chart moves or is rendered another way.

## Commit conventions

Use the [shared commit conventions](https://github.com/Sky-Rocket-Production/.github/blob/main/docs/commit-release-conventions.md).

## Code of conduct

Be direct, be kind, review the data, not the person.
