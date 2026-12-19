import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import vault  # noqa: E402

EVM = "0x141cc854ce0275496db02764b65ca858af60899e"
SOLANA = "4PfMoFrBo7QcAC678s5Vk8BYqjzub1HkyStuvbkuPvAS"


class VaultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "data").mkdir()
        (self.tmp / "assets").mkdir()
        self.addresses = self.tmp / "data/public-addresses.json"
        self.ledger = self.tmp / "data/ledger.jsonl"
        self.chart = self.tmp / "assets/chart.svg"
        self.addresses.write_text("{}\n")
        self.ledger.write_text("")
        self._saved = (vault.ADDRESSES, vault.LEDGER, vault.CHART)
        vault.ADDRESSES, vault.LEDGER, vault.CHART = self.addresses, self.ledger, self.chart

    def tearDown(self):
        vault.ADDRESSES, vault.LEDGER, vault.CHART = self._saved
        import shutil

        shutil.rmtree(self.tmp)

    def entry(self, **overrides):
        item = {
            "schema_version": 1,
            "id": "evm-0xabc",
            "date": "2026-12-12",
            "type": "revenue",
            "amount_cents": 1234,
            "currency": "USD",
            "description": "Ethereum inflow",
            "tx_url": "https://etherscan.io/tx/0xabc",
        }
        item.update(overrides)
        return item

    def write_ledger(self, *entries):
        self.ledger.write_text("".join(json.dumps(item) + "\n" for item in entries))

    # addresses

    def test_wallet_add_writes_a_sorted_new_chain(self):
        for chain, address in (("solana", SOLANA), ("cosmos", "cosmos1" + "a" * 30), ("evm", EVM)):
            self.assertEqual(vault.main(["wallet", "add", chain, address]), 0)
        data = json.loads(self.addresses.read_text())
        self.assertEqual(list(data), ["cosmos", "evm", "solana"])

    def test_wallet_add_refuses_an_existing_chain(self):
        self.assertEqual(vault.main(["wallet", "add", "evm", EVM]), 0)
        self.assertEqual(vault.main(["wallet", "add", "evm", EVM]), 1)
        self.assertEqual(json.loads(self.addresses.read_text())["evm"], EVM)

    def test_wallet_add_rejects_a_secret_like_value(self):
        self.assertEqual(vault.main(["wallet", "add", "cosmos", "private_key_abcdefghijklmnop"]), 1)
        self.assertNotIn("cosmos", json.loads(self.addresses.read_text()))

    def test_unknown_chain_uses_the_generic_shape(self):
        self.assertIsNone(vault.address_error("cosmos", "cosmos1" + "a" * 30))
        self.assertIsNotNone(vault.address_error("cosmos", "not an address"))
        self.assertIsNotNone(vault.address_error("evm", "cosmos1" + "a" * 30))

    def test_wallet_remove_refuses_a_missing_chain(self):
        self.assertEqual(vault.main(["wallet", "remove", "ton"]), 1)

    def test_wallet_remove_deletes_the_chain(self):
        self.assertEqual(vault.main(["wallet", "add", "solana", SOLANA]), 0)
        self.assertEqual(vault.main(["wallet", "remove", "solana"]), 0)
        self.assertNotIn("solana", json.loads(self.addresses.read_text()))

    # ledger

    def test_ledger_rejects_a_duplicate_id(self):
        self.write_ledger(self.entry(), self.entry())
        with self.assertRaisesRegex(ValueError, "duplicate ledger id"):
            vault.validate_ledger()

    def test_ledger_rejects_invalid_amount(self):
        self.write_ledger(self.entry(amount_cents=-1))
        with self.assertRaisesRegex(ValueError, "amount_cents"):
            vault.validate_ledger()

    def test_ledger_rejects_secret_like_content(self):
        self.write_ledger(self.entry(description="api_key is here"))
        with self.assertRaisesRegex(ValueError, "secret-like"):
            vault.validate_ledger()

    # chart

    def test_chart_is_deterministic(self):
        self.write_ledger(self.entry(), self.entry(id="solana-x", date="2026-12-13", type="cost", amount_cents=500))
        first = vault.render_chart(vault.daily_totals())
        second = vault.render_chart(vault.daily_totals())
        self.assertEqual(first, second)
        self.assertIn("<svg", first)
        self.assertIn('polyline', first)

    def test_chart_handles_an_empty_ledger(self):
        svg = vault.render_chart(vault.daily_totals())
        self.assertIn("No ledger entries yet", svg)

    def test_chart_check_reports_a_stale_file(self):
        self.write_ledger(self.entry())
        self.chart.write_text("old")
        self.assertFalse(vault.chart(check=True))
        self.assertTrue(vault.chart())
        self.assertTrue(vault.chart(check=True))


if __name__ == "__main__":
    unittest.main()
