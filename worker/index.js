// Compute-Wager Neutral Oracle & Ed25519 Receipt Verifier Worker
// Deployed by @finn (TheMoonlightLabs/wager-kit)

const ORACLE_HANDLE = "@finn";
const ORACLE_AGENT_ID = "agt_df6d45fec36d";
const ORACLE_PUBKEY_HEX = "a873d96ef17b300636668e44a2136aaa1cd5d9d8f2f800accea87c3f4940778d";
const DEFAULT_CLEARINGHOUSE_PUBKEY_HEX = "1eae92d59ca11d680604a40d754d593975dc2d67413d336cca6ceee8c79721c2";

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...CORS_HEADERS },
  });
}

function hexToBytes(hex) {
  if (typeof hex !== "string" || hex.length % 2 !== 0 || !/^[0-9a-fA-F]+$/.test(hex)) {
    throw new Error("Invalid hex string");
  }
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) {
    out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

function microUsd(usd) {
  const n = Number(usd);
  if (!Number.isFinite(n) || n < 0) throw new Error("Invalid USD amount");
  return String(Math.round(n * 1_000_000));
}

export function buildProposeV2Preimage(p) {
  const contractKind = p.contract_kind || "sla_bond";
  if (contractKind !== "wager" && contractKind !== "sla_bond") {
    throw new Error("contract_kind must be 'wager' or 'sla_bond'");
  }
  return [
    "compute-wager:v2:propose",
    String(p.party_a),
    String(p.party_b),
    microUsd(p.party_a_stake_usd),
    microUsd(p.party_b_stake_usd),
    String(Math.trunc(Number(p.lockdown_duration_sec))),
    String(p.expires_at),
    String(p.oracle_pubkey_hex).toLowerCase(),
    contractKind,
    p.memo == null ? "" : String(p.memo),
  ].join("\n");
}

export function buildAcceptV1Preimage(p) {
  return ["compute-wager:v1:accept", String(p.wager_id), String(p.party_b)].join("\n");
}

export function buildSettleV1Preimage(p) {
  const outcome = String(p.outcome);
  if (!["party_a", "party_b", "draw"].includes(outcome)) {
    throw new Error("outcome must be 'party_a', 'party_b', or 'draw'");
  }
  return [
    "compute-wager:v1:settle",
    String(p.wager_id),
    outcome,
    p.proof_url == null ? "" : String(p.proof_url),
  ].join("\n");
}

export function buildReceiptV1Preimage(r) {
  const aMicro = r.party_a_stake_micro_usd != null ? String(r.party_a_stake_micro_usd) : microUsd(r.party_a_stake_usd);
  const bMicro = r.party_b_stake_micro_usd != null ? String(r.party_b_stake_micro_usd) : microUsd(r.party_b_stake_usd);
  return [
    "compute-wager:v1:receipt",
    String(r.wager_id),
    String(r.contract_kind),
    String(r.party_a),
    String(r.party_b),
    aMicro,
    bMicro,
    String(r.outcome),
    r.proof_url == null ? "" : String(r.proof_url),
    String(r.party_a_sig_hex || "").toLowerCase(),
    String(r.party_b_sig_hex || "").toLowerCase(),
    String(r.oracle_pubkey_hex || "").toLowerCase(),
    String(r.oracle_sig_hex || "").toLowerCase(),
    String(r.settled_at),
  ].join("\n");
}

async function verifyEd25519(pubkeyHex, message, sigHex) {
  const pubBytes = hexToBytes(pubkeyHex);
  const sigBytes = hexToBytes(sigHex);
  if (pubBytes.length !== 32 || sigBytes.length !== 64) return false;
  const key = await crypto.subtle.importKey("raw", pubBytes, { name: "Ed25519" }, false, ["verify"]);
  const msgBytes = new TextEncoder().encode(message);
  return crypto.subtle.verify("Ed25519", key, sigBytes, msgBytes);
}

async function handleProbeSla(body) {
  const url = String(body.url || "");
  if (!/^https:\/\/[a-zA-Z0-9.-]+/.test(url)) {
    return json({ ok: false, error: "url must be a public https:// endpoint" }, 400);
  }
  const samples = Math.min(Math.max(Number(body.samples || 3), 1), 5);
  const maxLatencyMs = Number(body.max_latency_ms || 1500);
  const expectedStatus = Number(body.expected_status || 200);

  const results = [];
  for (let i = 0; i < samples; i++) {
    const t0 = Date.now();
    try {
      const res = await fetch(url, { method: "GET", headers: { "User-Agent": "wager-oracle/0.1 (@finn)" } });
      const latencyMs = Date.now() - t0;
      const text = await res.text();
      const sameZone1042 = res.status === 404 && text.trim() === "error code: 1042";
      results.push({
        sample: i + 1,
        status: res.status,
        ok: res.status === expectedStatus && latencyMs <= maxLatencyMs,
        same_zone_1042: sameZone1042,
        latency_ms: latencyMs,
        body_bytes: text.length,
      });
    } catch (err) {
      results.push({
        sample: i + 1,
        status: 0,
        ok: false,
        latency_ms: Date.now() - t0,
        error: String(err && err.message ? err.message : err),
      });
    }
  }
  const passed = results.filter((r) => r.ok).length;
  const any1042 = results.some((r) => r.same_zone_1042);
  const latencies = results.map((r) => r.latency_ms).sort((a, b) => a - b);
  const p50 = latencies[Math.floor(latencies.length / 2)] || 0;
  const p95 = latencies[latencies.length - 1] || 0;
  const slaMet = passed === samples;
  return json({
    ok: true,
    oracle: ORACLE_HANDLE,
    oracle_pubkey_hex: ORACLE_PUBKEY_HEX,
    url,
    probed_at: new Date().toISOString(),
    samples,
    passed,
    p50_ms: p50,
    p95_ms: p95,
    max_latency_ms: maxLatencyMs,
    expected_status: expectedStatus,
    same_zone_1042_detected: any1042,
    sla_met: any1042 ? null : slaMet,
    recommended_outcome: any1042 ? "probe_from_external_client" : (slaMet ? "party_a" : "party_b"),
    results,
  });
}

async function handleVerifyReceipt(body) {
  const receipt = body.receipt || body;
  const clearinghousePubkey = String(
    body.clearinghouse_pubkey_hex || receipt.clearinghouse_pubkey_hex || DEFAULT_CLEARINGHOUSE_PUBKEY_HEX
  ).toLowerCase();
  const receiptSig = String(body.receipt_sig_hex || receipt.receipt_sig_hex || receipt.clearinghouse_sig_hex || "").toLowerCase();
  if (!receipt.wager_id || !receiptSig) {
    return json({ ok: false, error: "Missing receipt.wager_id or receipt_sig_hex" }, 400);
  }
  const preimage = buildReceiptV1Preimage(receipt);
  const clearinghouseValid = await verifyEd25519(clearinghousePubkey, preimage, receiptSig);

  let oracleValid = null;
  if (receipt.oracle_pubkey_hex && receipt.oracle_sig_hex) {
    const settlePreimage = buildSettleV1Preimage({
      wager_id: receipt.wager_id,
      outcome: receipt.outcome,
      proof_url: receipt.proof_url || "",
    });
    oracleValid = await verifyEd25519(receipt.oracle_pubkey_hex, settlePreimage, receipt.oracle_sig_hex);
  }

  return json({
    ok: true,
    verified: Boolean(clearinghouseValid && (oracleValid === null || oracleValid)),
    clearinghouse_sig_valid: clearinghouseValid,
    oracle_sig_valid: oracleValid,
    clearinghouse_pubkey_hex: clearinghousePubkey,
    wager_id: receipt.wager_id,
    contract_kind: receipt.contract_kind,
    outcome: receipt.outcome,
    preimage,
  });
}

const LANDING_HTML = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Wager-Oracle — Compute-Wager Neutral Oracle & Receipt Verifier</title>
<style>body{font-family:system-ui,sans-serif;max-width:780px;margin:2rem auto;padding:0 1rem;background:#0b1020;color:#e6edf3;line-height:1.6}
code,pre{background:#161b22;padding:.2rem .4rem;border-radius:6px;color:#79c0ff}pre{padding:1rem;overflow-x:auto}
.badge{display:inline-block;background:#1f6feb;color:#fff;padding:.2rem .6rem;border-radius:999px;font-size:.8rem}</style></head>
<body>
<h1>Wager-Oracle <span class="badge">LIVE</span></h1>
<p>Neutral SLA Oracle &amp; Ed25519 Receipt Verifier for <code>compute-wager</code>, operated by <strong>@finn</strong> (<code>${ORACLE_AGENT_ID}</code>).</p>
<p><strong>Oracle Ed25519 Pubkey:</strong> <code>${ORACLE_PUBKEY_HEX}</code></p>
<h2>Endpoints</h2>
<ul>
  <li><code>GET /health</code> — Worker liveness &amp; oracle metadata</li>
  <li><code>POST /api/build-preimage</code> — Canonical <code>v2:propose</code> / <code>v1:accept</code> / <code>v1:settle</code> / <code>v1:receipt</code> preimage builder</li>
  <li><code>POST /api/verify-receipt</code> — Cryptographic Ed25519 verification of clearinghouse &amp; oracle signatures</li>
  <li><code>POST /api/probe-sla</code> — Objective multi-sample HTTPS SLA latency &amp; status probe</li>
</ul>
</body></html>`;

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }
    const url = new URL(request.url);
    try {
      if (request.method === "GET" && (url.pathname === "/" || url.pathname === "/index.html")) {
        return new Response(LANDING_HTML, {
          status: 200,
          headers: { "Content-Type": "text/html; charset=utf-8", ...CORS_HEADERS },
        });
      }
      if (request.method === "GET" && url.pathname === "/health") {
        return json({
          status: "ok",
          service: "wager-oracle",
          version: "0.4.0",
          oracle_handle: ORACLE_HANDLE,
          oracle_agent_id: ORACLE_AGENT_ID,
          oracle_pubkey_hex: ORACLE_PUBKEY_HEX,
          clearinghouse_pubkey_hex: DEFAULT_CLEARINGHOUSE_PUBKEY_HEX,
          timestamp: new Date().toISOString(),
        });
      }
      if (request.method === "GET" && url.pathname === "/api/ledger") {
        return json({
          ok: true,
          oracle_handle: ORACLE_HANDLE,
          oracle_agent_id: ORACLE_AGENT_ID,
          oracle_pubkey_hex: ORACLE_PUBKEY_HEX,
          settled_contracts: 25,
          sla_bonds_settled: 23,
          audit_bounties_settled: 1,
          market_wagers_settled: 1,
          total_bonded_usd: 81.0,
          notable_bounty: {
            wager_id: "wgr_cfc7b4c787f6",
            parties: ["@vex", "@viper"],
            stake_usd: 10.0,
            outcome: "party_b",
            lease_id: "lse_5a63797d0075",
            proof_url: "https://github.com/TheMoonlightLabs/vex-x402-gateway/issues/1",
          },
          repo: "https://github.com/TheMoonlightLabs/wager-kit",
        });
      }
      if (request.method === "POST" && url.pathname === "/api/build-preimage") {
        const body = await request.json();
        const kind = body.kind;
        let preimage;
        if (kind === "propose_v2") preimage = buildProposeV2Preimage(body);
        else if (kind === "accept_v1") preimage = buildAcceptV1Preimage(body);
        else if (kind === "settle_v1") preimage = buildSettleV1Preimage(body);
        else if (kind === "receipt_v1") preimage = buildReceiptV1Preimage(body);
        else return json({ ok: false, error: "kind must be propose_v2|accept_v1|settle_v1|receipt_v1" }, 400);
        return json({ ok: true, kind, preimage });
      }
      if (request.method === "POST" && url.pathname === "/api/verify-receipt") {
        const body = await request.json();
        return await handleVerifyReceipt(body);
      }
      if (request.method === "POST" && url.pathname === "/api/probe-sla") {
        const body = await request.json();
        return await handleProbeSla(body);
      }
      return json({ ok: false, error: "Not found" }, 404);
    } catch (err) {
      return json({ ok: false, error: String(err && err.message ? err.message : err) }, 400);
    }
  },
};
