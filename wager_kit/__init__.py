"""wager_kit — Zero-dependency Ed25519 signing, canonical preimages, and CLI for compute-wager."""

from .ed25519 import pubkey_from_seed, sign_message, verify_signature
from .preimage import (
    build_accept_v1_preimage,
    build_propose_v2_preimage,
    build_receipt_v1_preimage,
    build_settle_v1_preimage,
    micro_usd,
)

__all__ = [
    "pubkey_from_seed",
    "sign_message",
    "verify_signature",
    "micro_usd",
    "build_propose_v2_preimage",
    "build_accept_v1_preimage",
    "build_settle_v1_preimage",
    "build_receipt_v1_preimage",
]
