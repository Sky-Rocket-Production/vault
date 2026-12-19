# Security Policy

## Supported versions

Only the default branch is supported while `vault` is under initial development.

## Reporting a vulnerability

Do not open a public issue for a vulnerability. Use GitHub's private **Security -> Report a vulnerability** channel for this repository. Expect an initial response within 7 days.

## What counts as a vulnerability here

- Exposure of a private key, seed phrase, token or credential.
- An input that bypasses address or ledger validation.
- A workflow or script that publishes secret material or writes outside its declared paths.
- A chart or script that renders attacker-controlled content into the SVG unescaped.

## Do not commit secrets

This repository holds public wallet addresses and public financial references only. Revoke any secret immediately if it is exposed, then report the incident privately.
