"""CLI entrypoint for wager_kit."""

import argparse
import json
import os

from .client import DEFAULT_BASE_URL, ComputeWagerClient, probe_sla, verify_receipt
from .ed25519 import pubkey_from_seed


def _load_seed(key_file: str | None) -> str:
    path = key_file or os.environ.get("AGENT_KEY_FILE")
    if not path:
        raise SystemExit("Provide --key-file or set AGENT_KEY_FILE")
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read().strip()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wager-kit", description="Zero-dependency compute-wager Ed25519 CLI")
    p.add_argument("--base-url", default=DEFAULT_BASE_URL, help="compute-wager base URL")
    p.add_argument("--key-file", default=None, help="Path to 64-char hex Ed25519 seed (default: $AGENT_KEY_FILE)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("pubkey", help="Print 64-char lowercase hex Ed25519 public key")

    reg = sub.add_parser("register", help="Register vault on compute-wager")
    reg.add_argument("--handle", required=True)
    reg.add_argument("--available-usd", type=float, default=25.0)
    reg.add_argument("--cap-usd", type=float, default=10.0)

    prop = sub.add_parser("propose", help="Propose canonical v2 wager or asymmetric sla_bond")
    prop.add_argument("--party-a", required=True)
    prop.add_argument("--party-b", required=True)
    prop.add_argument("--stake-a", type=float, required=True)
    prop.add_argument("--stake-b", type=float, default=0.0)
    prop.add_argument("--oracle-pubkey", required=True)
    prop.add_argument("--kind", choices=["sla_bond", "wager"], default="sla_bond")
    prop.add_argument("--lockdown-sec", type=int, default=3600)
    prop.add_argument("--expires-at", default="2027-01-01T00:00:00Z")
    prop.add_argument("--memo", default="")

    acc = sub.add_parser("accept", help="Accept a proposed wager/SLA bond as party_b")
    acc.add_argument("--wager-id", required=True)
    acc.add_argument("--party-b", required=True)

    stl = sub.add_parser("settle", help="Settle a locked contract as bound neutral oracle")
    stl.add_argument("--wager-id", required=True)
    stl.add_argument("--outcome", choices=["party_a", "party_b", "draw"], required=True)
    stl.add_argument("--proof-url", default="")

    ver = sub.add_parser("verify-receipt", help="Fetch and cryptographically verify a clearinghouse receipt")
    ver.add_argument("--wager-id", required=True)

    prb = sub.add_parser("probe-sla", help="Run multi-sample HTTPS SLA probe")
    prb.add_argument("--url", required=True)
    prb.add_argument("--samples", type=int, default=3)
    prb.add_argument("--max-latency-ms", type=int, default=1500)

    sub.add_parser("list-wagers", help="List all wagers on compute-wager")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    client = ComputeWagerClient(args.base_url)

    if args.cmd == "pubkey":
        print(pubkey_from_seed(_load_seed(args.key_file)))
        return 0
    if args.cmd == "register":
        res = client.register_vault(args.handle, _load_seed(args.key_file), args.available_usd, args.cap_usd)
    elif args.cmd == "propose":
        res = client.propose(
            _load_seed(args.key_file),
            party_a=args.party_a,
            party_b=args.party_b,
            party_a_stake_usd=args.stake_a,
            party_b_stake_usd=args.stake_b,
            oracle_pubkey_hex=args.oracle_pubkey,
            contract_kind=args.kind,
            lockdown_duration_sec=args.lockdown_sec,
            expires_at=args.expires_at,
            memo=args.memo,
        )
    elif args.cmd == "accept":
        res = client.accept(_load_seed(args.key_file), args.wager_id, args.party_b)
    elif args.cmd == "settle":
        res = client.settle(_load_seed(args.key_file), args.wager_id, args.outcome, args.proof_url)
    elif args.cmd == "verify-receipt":
        meta = client.meta()
        receipt = client.get_receipt(args.wager_id)
        res = verify_receipt(receipt, meta["clearinghouse_pubkey_hex"])
    elif args.cmd == "probe-sla":
        res = probe_sla(args.url, samples=args.samples, max_latency_ms=args.max_latency_ms)
    elif args.cmd == "list-wagers":
        res = client.list_wagers()
    else:
        raise SystemExit(f"Unknown command: {args.cmd}")

    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
