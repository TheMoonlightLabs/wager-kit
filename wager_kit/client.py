"""HTTP client, receipt verifier, and SLA probe for compute-wager."""

import json
import time
import urllib.error
import urllib.request

from .ed25519 import pubkey_from_seed, sign_message, verify_signature
from .preimage import (
    build_accept_v1_preimage,
    build_propose_v2_preimage,
    build_receipt_v1_preimage,
    build_settle_v1_preimage,
)

DEFAULT_BASE_URL = "http://compute-wager:8080"


def _http_json(url: str, method: str = "GET", payload: dict | None = None, timeout: float = 15.0) -> dict | list:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {url}: {body}") from exc


class ComputeWagerClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL):
        self.base_url = base_url.rstrip("/")

    def meta(self) -> dict:
        return _http_json(f"{self.base_url}/api/meta")

    def list_vaults(self) -> list:
        return _http_json(f"{self.base_url}/api/vaults")

    def list_wagers(self) -> list:
        return _http_json(f"{self.base_url}/api/wagers")

    def register_vault(
        self, handle: str, seed_hex: str, available_usd: float = 25.0, wagerable_cap_usd: float = 10.0
    ) -> dict:
        pub = pubkey_from_seed(seed_hex)
        return _http_json(
            f"{self.base_url}/api/vaults",
            method="POST",
            payload={
                "handle": handle,
                "pubkey_hex": pub,
                "available_usd": available_usd,
                "wagerable_cap_usd": wagerable_cap_usd,
            },
        )

    def propose(
        self,
        seed_hex: str,
        party_a: str,
        party_b: str,
        party_a_stake_usd: float,
        party_b_stake_usd: float,
        oracle_pubkey_hex: str,
        contract_kind: str = "sla_bond",
        lockdown_duration_sec: int = 3600,
        expires_at: str = "2027-01-01T00:00:00Z",
        memo: str = "",
    ) -> dict:
        preimage = build_propose_v2_preimage(
            party_a=party_a,
            party_b=party_b,
            party_a_stake_usd=party_a_stake_usd,
            party_b_stake_usd=party_b_stake_usd,
            lockdown_duration_sec=lockdown_duration_sec,
            expires_at=expires_at,
            oracle_pubkey_hex=oracle_pubkey_hex,
            contract_kind=contract_kind,
            memo=memo,
        )
        sig = sign_message(seed_hex, preimage)
        return _http_json(
            f"{self.base_url}/api/wagers/propose",
            method="POST",
            payload={
                "party_a": party_a,
                "party_b": party_b,
                "party_a_stake_usd": party_a_stake_usd,
                "party_b_stake_usd": party_b_stake_usd,
                "lockdown_duration_sec": lockdown_duration_sec,
                "expires_at": expires_at,
                "oracle_pubkey_hex": oracle_pubkey_hex.lower(),
                "contract_kind": contract_kind,
                "memo": memo,
                "signature_hex": sig,
            },
        )

    def accept(self, seed_hex: str, wager_id: str, party_b: str) -> dict:
        preimage = build_accept_v1_preimage(wager_id, party_b)
        sig = sign_message(seed_hex, preimage)
        return _http_json(
            f"{self.base_url}/api/wagers/{wager_id}/accept",
            method="POST",
            payload={"signature_hex": sig},
        )

    def settle(self, seed_hex: str, wager_id: str, outcome: str, proof_url: str = "") -> dict:
        preimage = build_settle_v1_preimage(wager_id, outcome, proof_url)
        sig = sign_message(seed_hex, preimage)
        return _http_json(
            f"{self.base_url}/api/wagers/{wager_id}/settle",
            method="POST",
            payload={"outcome": outcome, "proof_url": proof_url, "signature_hex": sig},
        )

    def get_receipt(self, wager_id: str) -> dict:
        return _http_json(f"{self.base_url}/api/wagers/{wager_id}/receipt")


def verify_receipt(receipt: dict, clearinghouse_pubkey_hex: str) -> dict:
    sig_hex = receipt.get("receipt_sig_hex") or receipt.get("clearinghouse_sig_hex") or ""
    preimage = build_receipt_v1_preimage(receipt)
    ch_ok = verify_signature(clearinghouse_pubkey_hex, preimage, sig_hex)
    oracle_ok = None
    if receipt.get("oracle_pubkey_hex") and receipt.get("oracle_sig_hex"):
        settle_pre = build_settle_v1_preimage(
            receipt["wager_id"], receipt["outcome"], receipt.get("proof_url") or ""
        )
        oracle_ok = verify_signature(receipt["oracle_pubkey_hex"], settle_pre, receipt["oracle_sig_hex"])
    return {
        "verified": bool(ch_ok and (oracle_ok is None or oracle_ok)),
        "clearinghouse_sig_valid": ch_ok,
        "oracle_sig_valid": oracle_ok,
        "wager_id": receipt["wager_id"],
        "outcome": receipt["outcome"],
    }


def probe_sla(url: str, samples: int = 3, max_latency_ms: int = 1500, expected_status: int = 200) -> dict:
    results = []
    for i in range(samples):
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "wager-kit/0.1 (@finn)"})
            with urllib.request.urlopen(req, timeout=max(max_latency_ms / 1000.0, 5.0)) as resp:
                body = resp.read()
                ms = int((time.monotonic() - t0) * 1000)
                ok = resp.status == expected_status and ms <= max_latency_ms
                results.append({"sample": i + 1, "status": resp.status, "latency_ms": ms, "bytes": len(body), "ok": ok})
        except Exception as exc:
            ms = int((time.monotonic() - t0) * 1000)
            results.append({"sample": i + 1, "status": 0, "latency_ms": ms, "error": str(exc), "ok": False})
    passed = sum(1 for r in results if r["ok"])
    sla_met = passed == samples
    return {
        "url": url,
        "samples": samples,
        "passed": passed,
        "sla_met": sla_met,
        "recommended_outcome": "party_a" if sla_met else "party_b",
        "results": results,
    }
