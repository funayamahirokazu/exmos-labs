# 調査B: 自動化・MCP・OSS代替比較（2026-12-21確認）

公式ページ優先。料金ページが取得できない／公式間で食い違う場合は2026年12月に公式確認した二次情報で補い、未確認は未確認と明記。

## 結論（ExMOS推奨）
1. 記憶の中核は自前: Memory Hubを自前MCPサーバ化（まずローカルstdio、次にStreamable HTTP+OAuth）。保存はSQLite→将来PostgreSQL。
2. 自動実行の背骨: n8n Community Edition（セルフホスト無料・実行無制限・Webhook/スケジュール/AI Agent/MCP対応）。SSO等は有料版のみ。
3. マルチエージェント制御: LangGraph（MIT無料）。承認必須業務はinterruptで人間承認待ちにできる。
4. Makeは無料枠（1,000クレジット/月、Scenario 2件、15分間隔）をSaaS連携の橋として併用。基幹にしない（クレジット課金・クラウド依存）。有料料金は情報源で食い違いがあり正確額未確認。
5. NotebookLM（2026年7月にGemini Notebookへ改称）は調査補助のみ。無料: ノートブック100件、ソース50件/件。自動化・移行性が弱いため知見はMemory Hubへ転記。
6. Manusはスポット利用。無料: 300クレジット/日・月上限1,500。Pro $20/月〜。クレジット消費が予測しにくく基幹に不向き。
7. Difyは任意（Communityセルフホスト無料、Cloud Pro $59/月）。n8n+LangGraphと重なるため最初は入れない。
8. 採用しない: Flowise（2026年8月EOL・アーカイブ済み）、Microsoft AutoGen（2026年11月アーカイブ済み）。CrewAIは代替候補として保留、AG2は動向監視。

## 注意点
- MCP現行仕様は2026-07-28版（ステートレス化、破壊的変更）。旧仕様サーバとの互換性確認と、悪意あるMCPサーバ／プロンプトインジェクション対策が必須。認可はOAuth 2.1系。
- n8nはSustainable Use License（fair-code）で純粋なOSSではない。再販等に制限。気になる場合の代替はMITのActivepieces（詳細比較は未実施）。
- Make AI AgentsはBeta。Manusは運営主体の変動歴あり。

## 出典（公式優先）
- Manus料金ヘルプ: https://help.manus.im/en/articles/11711111-what-is-the-current-membership-pricing-for-manus
- Manusコネクタ: https://manus.im/docs/integrations/connectors
- Make料金: https://www.make.com/pricing
- n8n公式: https://n8n.io/vs/boomi/ ／ ドキュメント: https://docs.n8n.io/
- Gemini Notebookヘルプ: https://support.google.com/gemininotebook/answer/16215270
- MCP 2026-07-28仕様: https://blog.modelcontextprotocol.io/posts/2026-07-28/
- LangGraph Human-in-the-loop: https://docs.langchain.com/oss/python/langchain/human-in-the-loop
- 料金補完の二次情報（2026年12月公式確認とされるもの）: aistackguides.com（Manus）、theaitoolaudit.com（Make）、aiforgeguide.com（n8n）、vdf.ai（LangGraph/CrewAI）、freeaitools.net（Dify）
