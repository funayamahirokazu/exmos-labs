# 調査D: GitHub / Mem0 / Letta移行（確認日 2026-12-21、公式優先）

## 結論
GitHub Free privateリポジトリで一元管理、ActionsはLinux中心で無料枠内、Memory Hub SQLite+JSONLを正本維持。Mem0は意味検索の補助索引としてアダプタ経由で試行、Lettaは1エージェント試行に留め組織全体を移行しない。

## GitHub（料金 $0 Free）
- private/publicとも無制限（privateは一部機能制限）。公式: https://docs.github.com/en/get-started/learning-about-github/githubs-plans / https://github.com/pricing
- Actions無料枠: private向け月$12分の計算枠（標準Linux $0.006/分で約2,000分/月）、storage 500MB、cache 10GB/repo。public標準runnerとself-hostedは無料。超過は請求されるため支出上限設定を導入時に確認（厳密な挙動は未確認）。公式: https://docs.github.com/en/billing/reference/product-usage-included
- Projects/Issues自動化可。auto-add workflowはFreeで最大1件。分担案: GitHub Issues=実行タスク、Memory Hub=判断・経験・成果の記録（二重管理回避）。

## Mem0 OSS（Apache-2.0、無料。サーバ/LLM/embedder費用は自己負担）
- ライブラリ組み込み or Docker Compose RESTサーバ（PostgreSQL+pgvector）。Graph memoryはOSSに含まれずPlatform機能。
- エクスポート: get_all/history/REST取得。PlatformのMemory ExportはOSS不可。OSS→Platform公式移行はhosted Qdrantのみ対応。
- 移行難易度 中。LLM抽出で原文が変形する恐れがあるため正本化せず、metadataにexmos_id/type/source/confidence/status/supersedesを保持し補助索引化。抽出無効化可否は未確認。
- 公式: https://mem0.ai/pricing / https://docs.mem0.ai/open-source/overview / https://docs.mem0.ai/platform/platform-vs-oss

## Letta（セルフホスト無料、Cloud Free $0/Pro $20/月）
- 実体はエージェント実行ハーネス。Local runtime（Node.js 22.19+）or App Server（Docker Compose等、自動バックアップなし）。
- MemFS: 記憶をGitリポジトリのMarkdownで版管理。export/backup/restore可。意味検索は標準なし。
- 移行難易度 中〜高。ファイル移行は容易だが実行基盤への設計変更が大きい。承認キュー/タスク台帳の表現可否、shared memory self-hosted手順は未確認。
- 公式: https://docs.letta.com/pricing / https://docs.letta.com/self-hosting / https://docs.letta.com/concepts/memfs

## 未確認
GitHub Team/Enterprise価格の公式本文直接確認、Actions枠超過時の停止挙動と支出上限の厳密さ、Mem0抽出無効化と再埋め込み手順、Lettaローカル制限・共有記憶・完全移行手順。
