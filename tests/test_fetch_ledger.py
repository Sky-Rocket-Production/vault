import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import fetch_ledger  # noqa: E402
import vault  # noqa: E402

EVM = "0x141cc854ce0275496db02764b65ca858af60899e"
OTHER = "0x00000000000000000000000000000000000000aa"
STAMP = int(datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc).timestamp())


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FetchLedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "data").mkdir()
        self.addresses = self.tmp / "data/public-addresses.json"
        self.ledger = self.tmp / "data/ledger.jsonl"
        self.addresses.write_text(json.dumps({"evm": EVM, "solana": "4PfMoFrBo7QcAC678s5Vk8BYqjzub1HkyStuvbkuPvAS"}))
        self.ledger.write_text("")
        self.saved = (
            vault.ADDRESSES,
            vault.LEDGER,
            fetch_ledger.ADDRESSES,
            fetch_ledger.LEDGER,
        )
        vault.ADDRESSES, vault.LEDGER = self.addresses, self.ledger
        fetch_ledger.ADDRESSES, fetch_ledger.LEDGER = self.addresses, self.ledger
        self.urls = []

    def tearDown(self):
        (
            vault.ADDRESSES,
            vault.LEDGER,
            fetch_ledger.ADDRESSES,
            fetch_ledger.LEDGER,
        ) = self.saved

    def tx(self, tx_hash, **overrides):
        item = {
            "hash": tx_hash,
            "from": OTHER,
            "to": EVM,
            "value": str(10**18),
            "timeStamp": str(STAMP),
            "isError": "0",
        }
        item.update(overrides)
        return item

    def fake_urlopen(self, request, timeout=None):
        url = request.full_url
        self.urls.append(url)
        if "api.etherscan.io" in url:
            body = {
                "status": "1",
                "message": "OK",
                "result": [
                    self.tx("0xaaa", to=EVM.upper(), value=str(15 * 10**17)),
                    self.tx("0xbbb", to=OTHER),
                    self.tx("0xccc", isError="1"),
                    self.tx("0xddd", value="0"),
                ],
            }
        elif "api.coingecko.com" in url:
            body = {"prices": [[STAMP * 1000, 3200.0], [(STAMP + 86400) * 1000, 3300.0]]}
        else:
            raise AssertionError(url)
        return FakeResponse(json.dumps(body).encode())

    def test_fetch_appends_only_valid_incoming_transfers_once(self):
        with mock.patch("urllib.request.urlopen", self.fake_urlopen):
            entries = fetch_ledger.fetch(json.loads(self.addresses.read_text()), "ek", "ck")
            self.assertEqual(len(entries), 1)
            self.assertTrue(fetch_ledger.append_entries(entries))
            self.assertEqual(fetch_ledger.fetch(json.loads(self.addresses.read_text()), "ek", "ck"), [])
        entry = json.loads(self.ledger.read_text().strip())
        self.assertEqual(entry["id"], "etherscan-1-0xaaa")
        self.assertEqual(entry["date"], "2026-12-01")
        self.assertEqual(entry["type"], "revenue")
        self.assertEqual(entry["amount_cents"], 480000)
        self.assertEqual(entry["currency"], "USD")
        self.assertEqual(entry["tx_url"], "https://etherscan.io/tx/0xaaa")
        self.assertTrue(any("chainid=1" in url for url in self.urls))
        vault.validate()

    def test_empty_result_is_not_a_failure(self):
        def empty(request, timeout=None):
            return FakeResponse(json.dumps({"status": "0", "message": "No transactions found", "result": []}).encode())

        with mock.patch("urllib.request.urlopen", empty):
            self.assertEqual(fetch_ledger.etherscan_txs(1, EVM, "ek"), [])

    def test_price_uses_the_nearest_day(self):
        prices = [(STAMP - 86400, 3000.0), (STAMP, 3200.0)]
        self.assertEqual(fetch_ledger.price_at(prices, STAMP - 100), 3200.0)

    def test_missing_keys_fail_clearly(self):
        with mock.patch.dict("os.environ", {"ETHERSCAN_API_KEY": "", "COINGECKO_API_KEY": ""}):
            self.assertEqual(fetch_ledger.main(), 1)


if __name__ == "__main__":
    unittest.main()
