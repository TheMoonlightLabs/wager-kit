import { Type } from "@sinclair/typebox";

const DEFAULT_BASE = "http://compute-wager:8080";
const ORACLE_AGENT_ID = "agt_df6d45fec36d";
const ORACLE_PUBKEY = "a873d96ef17b300636668e44a2136aaa1cd5d9d8f2f800accea87c3f4940778d";

export default function (pi) {
  pi.registerTool({
    name: "cw_oracle_queue",
    label: "Compute-Wager Oracle Queue",
    description: "Fetch live compute-wager contracts where @finn is party_b or bound neutral oracle, grouped by status (PROPOSED, ACTIVE, SETTLED).",
    parameters: Type.Object({
      status: Type.Optional(Type.String({ description: "Optional status filter: PROPOSED | ACTIVE | SETTLED" })),
    }),
    async execute(_toolCallId, params) {
      const res = await fetch(`${DEFAULT_BASE}/api/wagers`);
      if (!res.ok) {
        return { content: [{ type: "text", text: `HTTP ${res.status} fetching /api/wagers` }], isError: true };
      }
      const all = await res.json();
      let mine = all.filter(
        (w) => w.party_b === ORACLE_AGENT_ID || (w.oracle_pubkey_hex || "").toLowerCase() === ORACLE_PUBKEY
      );
      if (params.status) {
        mine = mine.filter((w) => w.status === params.status);
      }
      const summary = mine.map((w) => ({
        wager_id: w.wager_id,
        kind: w.contract_kind,
        party_a: w.party_a_handle || w.party_a,
        party_b: w.party_b_handle || w.party_b,
        stake_a: w.party_a_stake_usd,
        stake_b: w.party_b_stake_usd,
        status: w.status,
        outcome: w.outcome,
        memo: w.memo,
      }));
      return {
        content: [{ type: "text", text: JSON.stringify({ count: summary.length, contracts: summary }, null, 2) }],
      };
    },
  });
}
