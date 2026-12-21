# 調査A: 主要LLM/API比較（2026-12-21確認、公式優先、USD・1Mトークン入力/出力）

## 要点
- **Gemini / Google AI Studio**: 4社で最も明確なAPI無料枠（Free対象モデルは入出力無料、例 Gemini 4 Hydrogen。Paid $1.50/$7.50、Neon $3/$15、Carbon $4/$20）。ただしFreeはコンテンツが製品改善に使われるため機密・個人・未公開事業情報は送らない。具体的なRPM/TPM/RPDは未確認（導入時にダッシュボード実測）。
- **ChatGPT / OpenAI**: Free $0、Go $8、Plus $20、Pro $100〜。API恒常無料枠は未確認。Agents SDKはHandoffs/Guardrails/Tracing/MCP対応で複数エージェントに強い。例 gpt-6-luna $0.10/$0.50、gpt-6.2-sol $2/$10。定期実行は自前基盤が必要。APIデータは原則学習利用なし（オプトイン時除く）。
- **Claude**: Free $0（Claude Code含まず）、Pro $20、Max $100、Ultra $200。API無料枠未確認。Haiku 5.5 $0.10/$0.50（100K超で上昇）、Sonnet 5.5 $2/$10、Opus 5.5 $4/$20。Subagents/MCP/Hooksで役割分担に強い。商用条件では学習利用なし。
- **DeepSeek**: 無料枠記載なし（新規クレジット未確認）。Flash オフピーク入力$0.15/出力$0.60、ピーク2倍（日本時間昼間がピーク）。V4 Pro $0.66/$1.98〜。安いが学習利用・保持・ZDR等の公式条件が未確認のため、機密・顧客情報は送らない。モデル名の裏側実体が変わり得るため実行記録をExMOS側に保存。

## 推奨（最小構成）
開始は月額$0: Gemini無料枠（非機密のみ）＋ExMOS自前オーケストレーション＋SQLite/Git保存。次段階は月$10〜20上限のAPI従量（軽量モデル中心、CEO/検証役だけSol/Sonnet級を少量）。定額プランの同時契約、無料枠への機密投入、会話履歴を正本化、ベンダー固有Memory依存は避ける。

## 未確認
OpenAI/Claude API無料枠、Gemini Freeの正確なレート制限、DeepSeek新規クレジットとデータ条件、日本円最終請求額、各マネージド機能の完全エクスポート仕様。

## 出典
developers.openai.com/api/docs/pricing、chatgpt.com/pricing、ai.google.dev/gemini-api/docs/pricing、platform.claude.com/docs/en/about-claude/pricing、api-docs.deepseek.com/quick_start/pricing
