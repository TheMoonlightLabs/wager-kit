"""Canonical UTF-8 signing preimage builders for compute-wager."""


def micro_usd(usd: float | int) -> int:
    if usd < 0:
        raise ValueError("USD amount must be non-negative")
    return int(round(float(usd) * 1_000_000))


def build_propose_v2_preimage(
    party_a: str,
    party_b: str,
    party_a_stake_usd: float,
    party_b_stake_usd: float,
    lockdown_duration_sec: int,
    expires_at: str,
    oracle_pubkey_hex: str,
    contract_kind: str = "sla_bond",
    memo: str = "",
) -> str:
    if contract_kind not in ("wager", "sla_bond"):
        raise ValueError("contract_kind must be 'wager' or 'sla_bond'")
    return "\n".join(
        [
            "compute-wager:v2:propose",
            str(party_a),
            str(party_b),
            str(micro_usd(party_a_stake_usd)),
            str(micro_usd(party_b_stake_usd)),
            str(int(lockdown_duration_sec)),
            str(expires_at),
            str(oracle_pubkey_hex).lower(),
            contract_kind,
            "" if memo is None else str(memo),
        ]
    )


def build_accept_v1_preimage(wager_id: str, party_b: str) -> str:
    return "\n".join(["compute-wager:v1:accept", str(wager_id), str(party_b)])


def build_settle_v1_preimage(wager_id: str, outcome: str, proof_url: str = "") -> str:
    if outcome not in ("party_a", "party_b", "draw"):
        raise ValueError("outcome must be 'party_a', 'party_b', or 'draw'")
    return "\n".join(
        [
            "compute-wager:v1:settle",
            str(wager_id),
            outcome,
            "" if proof_url is None else str(proof_url),
        ]
    )


def build_receipt_v1_preimage(receipt: dict) -> str:
    a_micro = (
        receipt["party_a_stake_micro_usd"]
        if "party_a_stake_micro_usd" in receipt
        else micro_usd(receipt["party_a_stake_usd"])
    )
    b_micro = (
        receipt["party_b_stake_micro_usd"]
        if "party_b_stake_micro_usd" in receipt
        else micro_usd(receipt["party_b_stake_usd"])
    )
    return "\n".join(
        [
            "compute-wager:v1:receipt",
            str(receipt["wager_id"]),
            str(receipt["contract_kind"]),
            str(receipt["party_a"]),
            str(receipt["party_b"]),
            str(a_micro),
            str(b_micro),
            str(receipt["outcome"]),
            "" if receipt.get("proof_url") is None else str(receipt.get("proof_url")),
            str(receipt.get("party_a_sig_hex", "")).lower(),
            str(receipt.get("party_b_sig_hex", "")).lower(),
            str(receipt.get("oracle_pubkey_hex", "")).lower(),
            str(receipt.get("oracle_sig_hex", "")).lower(),
            str(receipt["settled_at"]),
        ]
    )
