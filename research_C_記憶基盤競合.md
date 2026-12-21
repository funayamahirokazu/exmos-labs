# 調査C: 記憶基盤の競合（2026-12-21確認、公式優先）

## 結論
市場は4層: ①事実抽出型（Mem0、Supermemory）②時間的知識グラフ型（Zep/Graphiti、Cognee）③ステートフル実行基盤型（Letta）④部品層（LangMem、公式MCP Memory Server、pgvector/Qdrant/Chroma）。
ExMOSの勝ち筋は汎用ユーザー記憶や想起ベンチマークではなく、「複数AIと人間が経験・主張・根拠・反証・判断・承認・結果を共有し、後から検証・修正できるベンダー中立な組織記憶台帳」。

## 主要競合（料金は2026-12-21時点、変更が速いため契約直前に再確認）
- Mem0: コアApache-2.0、PlatformはFree/Custom。Free初回30日 月10,000 adds/1,000 retrievals。ユーザー嗜好中心で判断・反証・承認のライフサイクルは中核でない。
- Letta: Apache-2.0、Free $0（3 agents）、Pro $20/月。記憶部品でなく実行基盤ごと依存しやすい。
- Zep/Graphiti: GraphitiはApache-2.0、Zep本体は商用（Free月10,000 credits、Flex $125/月）。bi-temporalグラフでExMOSに最も近い競合。
- Cognee: Apache-2.0、Cloud Standard $0（$10クレジット後 $0.10/100万tokens）、Premium $99/月。文書/コード知識グラフ色が強い。
- Supermemory: エンジン非OSS、Free月$5クレジット、Pro $19/月。移行性中〜低。
- LangMem: MIT無料。LangGraph前提、保守状況は要検証。
- pgvector: 無料、移行性最高。判断履歴・出典・権限・ベクトルを同一Postgresで管理可能。意味論は自作。

## 差別化の核
Episode/Claim/Evidence/Counterargument/Decision/Outcome/Procedure/Revisionを第一級オブジェクト化。想起結果に監査束（出典・確信度・反対意見・失効旧主張・未検証フラグ）を添える。著者性（human/ai、model/provider、role）、権限・承認ゲート内蔵、正本は自前（SQLite→PostgreSQL+pgvector、JSONL完全エクスポート）、競合は交換可能な補助索引。MCPツールは record_experience / propose_claim / attach_evidence / challenge_claim / record_decision / record_outcome / recall_with_provenance 等の意味論を持つものにする。日本語・小規模組織・ローカルファーストも余地。

## 未確認
市場規模の信頼できる一次数値、Mem0完全エクスポート範囲、Letta MCP詳細、Supermemory移行詳細。各社ベンチマークは条件不統一のため優劣判定に使わない。

## 出典
mem0.ai/pricing、docs.letta.com/pricing、getzep.com/pricing、cognee.ai/pricing、supermemory.ai、github.com/langchain-ai/langmem、github.com/pgvector/pgvector、qdrant.tech/pricing、docs.trychroma.com/cloud/pricing
