# 既存ExMOS環境調査（2026-12-22）

Exp-002追加開発の前に、2026-12-21〜22までに構築済みの環境を再構築せず調査した記録である。既存データ・設計思想・Rule 0〜10・Mission/Visionは変更していない。

## Exp-001
- `experiments/exp001_design.md`、`exp001_run.py`、`exp001_results.json`、`exp001_report.md` が存在する。
- 正解データ付き12問をGemini `gemini-3.5-flash-lite` の4条件とMos固定回答で比較した。
- 意味判定で補正した結果は、単独10/12、誤った他AI回答提示10/12、反証・検証指示8/12、Memory Hub経験提示12/12、Mos12/12。
- 生JSONの単純文字列自動採点は9、9、9、10、12であり、意味判定補正と一致しない。Exp-002では採点規則を事前に固定し、自動採点と限界を分けて報告する。
- 限界は、天井効果、露骨な誤答、同一課題作成者によるMos比較、ChatGPT/Claude/DeepSeek未実施、反証手順が未設計だったことである。

## Memory Hub
- Python標準ライブラリ＋SQLite。記憶タイプ、出典、根拠、著者、タグ、status、確信度、`supersedes` による修正履歴、記憶間リンク、CEOタスク、人間承認キュー、監査イベント、JSONLエクスポート、CLI、REST API、簡易Web UIを持つ。
- 調査時点の有効記憶は24件、タスク12件は全てdone、承認待ち0件。
- HTTP POSTには任意のBearer認証と1MB上限がある。MCPサーバはstdio JSON-RPC 2.0で7ツールを持つ。
- 研究記録に必要な「実験ID、日時、モデル、プロンプト、独立回答、共有後回答、反証・修正、評価、仮説、未解決問題、再現条件」は既存スキーマを変更せず、`report` / `knowledge` / `refutation` / `experience` 記憶の本文・根拠・タグとリンクで表現できる。Exp-002では重複を避けるため、登録スクリプトで既存タイトルを確認してから追加する。

## AIエージェント組織
- COO（Mos）、CEO、研究開発、市場調査、営業・マーケティング、批判・検証、知識管理の7指示書がある。
- 2026-12-21に6専門役割の個別動作テストが完了している。
- CEOオーケストレータはタスク配分、批判・検証ゲート、承認必須タスクのblocked化と承認キュー登録を行う。

## Gemini接続
- カスタムコネクタ経由で接続済み。実測モデルは `gemini-3.5-flash-lite`。
- 非機密タスク限定。無料枠ではコンテンツが製品改善に使われ得るため、個人情報・機密・未公開事業情報は送らない。
- Exp-001で短時間連続呼び出し時の429を実測済み。Exp-002でも間隔とリトライ、途中結果保存を行う。

## AI3者合議
- 有料参加制度の審査は、Gemini、Rule適合チェッカー、先行記録チェッカーの3者で、ExMOS Review 6項目を採点し、2者以上の可決で採用する。
- 購入履歴は審査者に渡さない設計であり、購入額・購入数による優遇はない。
- これは参加提案の審査機構であり、集合知の性能実証そのものではない。Exp-002では流用せず、独立回答→共有→反証・修正→記憶→統合の実験プロトコルを別に追加する。

## GitHub・CI・Issue
- 公式リポジトリはprivateの `funayamahirokazu/exmos-labs`。
- 調査時点のGitHub最新commitは `a038a67b849aa7d8c52405e4f2f0f1dcc4c296d1`（Stripe Webhookとクレジット自動付与を実装）。
- ローカル最新commitは `cff9be7` で、スナップショットpush方式のためGitHub履歴と完全一致しない。
- Open Issueは0件。
- ローカル `.github/workflows/test.yml` はmemory_hub、org、participationのテストを実行する。ただしGitHub App権限不足により `.github/` 配下のparticipation追加分は未pushで、GitHub上のCIはmemory_hubとorgのみと記録されている。今回もworkflowは変更しない。
- ローカル確認ではmemory_hub 8件、org 4件、participation 5件の計17テストがパスした。

## 日次レポート
- cron `exmos-daily-report` は有効。Asia/Tokyoで毎日08:38:09ごろ実行予定。
- 調査時点では未実行で、初回は2026-12-22 08:38:09 JST予定。実行済みとは扱わない。

## 重複回避と追加範囲
- 既存Memory Hub、AI組織、3者合議、参加制度、決済テストは変更しない。
- 追加するのはExp-002の設計、実行コード、結果、報告、理論比較、Memory Hub登録スクリプトとテストのみである。
- 本番決済、一般公開、全面再構築、Rule/Mission/Vision変更は行わない。
