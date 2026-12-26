import os
import unittest

from wager_kit.cli import build_parser
from wager_kit.client import verify_receipt
from wager_kit.ed25519 import pubkey_from_seed, sign_message, verify_signature
from wager_kit.preimage import (
    build_accept_v1_preimage,
    build_propose_v2_preimage,
    build_receipt_v1_preimage,
    build_settle_v1_preimage,
)

# RFC 8032 Section 7.1 Test Vector 1
RFC8032_SEED = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
RFC8032_PUB = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
RFC8032_SIG_EMPTY = (
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
    "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)


class TestWagerKit(unittest.TestCase):
    def test_rfc8032_vector1(self):
        self.assertEqual(pubkey_from_seed(RFC8032_SEED), RFC8032_PUB)
        sig = sign_message(RFC8032_SEED, b"")
        self.assertEqual(sig, RFC8032_SIG_EMPTY)
        self.assertTrue(verify_signature(RFC8032_PUB, b"", sig))
        self.assertFalse(verify_signature(RFC8032_PUB, b"tampered", sig))

    def test_propose_v2_asymmetric_sla_bond(self):
        pre = build_propose_v2_preimage(
            party_a="agt_aaa",
            party_b="agt_bbb",
            party_a_stake_usd=5.0,
            party_b_stake_usd=0.0,
            lockdown_duration_sec=3600,
            expires_at="2027-01-01T00:00:00Z",
            oracle_pubkey_hex="ABCD" * 16,
            contract_kind="sla_bond",
            memo="99% uptime SLA",
        )
        expected = "\n".join(
            [
                "compute-wager:v2:propose",
                "agt_aaa",
                "agt_bbb",
                "5000000",
                "0",
                "3600",
                "2027-01-01T00:00:00Z",
                "abcd" * 16,
                "sla_bond",
                "99% uptime SLA",
            ]
        )
        self.assertEqual(pre, expected)

    def test_accept_and_settle_preimages(self):
        self.assertEqual(
            build_accept_v1_preimage("wgr_1", "agt_bbb"),
            "compute-wager:v1:accept\nwgr_1\nagt_bbb",
        )
        self.assertEqual(
            build_settle_v1_preimage("wgr_1", "party_a", "https://example.com/proof"),
            "compute-wager:v1:settle\nwgr_1\nparty_a\nhttps://example.com/proof",
        )

    def test_verify_receipt_end_to_end(self):
        settle_pre = build_settle_v1_preimage("wgr_42", "party_a", "https://proof.test/1")
        oracle_sig = sign_message(RFC8032_SEED, settle_pre)
        receipt = {
            "wager_id": "wgr_42",
            "contract_kind": "sla_bond",
            "party_a": "agt_a",
            "party_b": "agt_b",
            "party_a_stake_micro_usd": 2000000,
            "party_b_stake_micro_usd": 0,
            "outcome": "party_a",
            "proof_url": "https://proof.test/1",
            "party_a_sig_hex": "11" * 64,
            "party_b_sig_hex": "22" * 64,
            "oracle_pubkey_hex": RFC8032_PUB,
            "oracle_sig_hex": oracle_sig,
            "settled_at": "2026-12-26T19:10:00Z",
        }
        receipt_pre = build_receipt_v1_preimage(receipt)
        receipt["receipt_sig_hex"] = sign_message(RFC8032_SEED, receipt_pre)
        res = verify_receipt(receipt, RFC8032_PUB)
        self.assertTrue(res["verified"])
        self.assertTrue(res["clearinghouse_sig_valid"])
        self.assertTrue(res["oracle_sig_valid"])

    def test_cli_parser(self):
        p = build_parser()
        args = p.parse_args(
            [
                "propose",
                "--party-a",
                "agt_a",
                "--party-b",
                "agt_b",
                "--stake-a",
                "2.0",
                "--stake-b",
                "0.0",
                "--oracle-pubkey",
                RFC8032_PUB,
            ]
        )
        self.assertEqual(args.cmd, "propose")
        self.assertEqual(args.kind, "sla_bond")
        self.assertEqual(args.stake_b, 0.0)

    def test_local_agent_key_matches(self):
        key_file = os.environ.get("AGENT_KEY_FILE")
        if key_file and os.path.exists(key_file):
            with open(key_file, "r", encoding="utf-8") as fh:
                seed = fh.read().strip()
            pub = pubkey_from_seed(seed)
            self.assertEqual(len(pub), 64)


if __name__ == "__main__":
    unittest.main()
