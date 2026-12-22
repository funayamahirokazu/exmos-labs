# DB永続化（無料外部DB）比較・選定・設定手順

作成日: 2026-12-22。背景: Render無料プランは再デプロイ・再起動で
ディスクが初期化され、SQLiteファイル（/tmp/exmos_verify.db）が消える。
実際に参加者アカウントと付与クレジットが消失したため、無料の外部DBへ
永続化する（舩山決定 2026-12-22）。

## 候補比較（確認日: 2026-12-22）

| 候補 | 無料枠 | カード登録 | 既存コード変更量 | 停止条件 |
|---|---|---|---|---|
| **Turso**（libSQL、SQLite互換） | 100 DB、5GB、月5億行読取・1,000万行書込、PITR 1日。$0 | 不要（"no credit card required"） | 小。SQL方言がSQLiteのまま。HTTP API（/v2/pipeline）を標準ライブラリで実装可能 | いずれかの上限超過でDBがブロック（課金は発生しない） |
| Neon（PostgreSQL） | 100プロジェクト、各1GB・100 CU時間/月、5GB転送。$0 | 不要 | 大。PostgreSQL方言への書換え＋ドライバ追加（標準ライブラリにPGドライバなし） | CU時間/転送超過で翌月までcompute停止 |
| Supabase（PostgreSQL） | 2プロジェクト、各500MB、5GB転送。$0 | 不要 | 大（同上） | **1週間低活動でプロジェクト一時停止**（手動再開が必要）。自動バックアップなし |
| Cloudflare D1（SQLite） | 10 DB、合計5GB（1 DB 500MB）、読取500万行/日・書込10万行/日。$0 | 不要 | 中。SQLite方言だがREST APIのレート制限（1,200req/5分）があり、1画面で多数クエリを出す現行実装と相性が悪い | 日次上限超過でその日クエリ不可 |

公式URL:
- Turso料金: https://turso.tech/pricing （Free $0、Developer $5.99/月〜）
- Turso SQL over HTTP: https://docs.turso.tech/sdk/http/reference
- Neonプラン: https://neon.com/docs/introduction/plans
- Supabase料金: https://supabase.com/pricing
- Cloudflare D1料金: https://developers.cloudflare.com/d1/platform/pricing

## 選定: Turso

理由:
1. SQLite互換のため既存SQL（186箇所のexecute等）を一切書き換えずに済む。
2. SQL over HTTP（Hrana v2 pipeline）をPython標準ライブラリ
   （urllib）だけで実装でき、外部依存ゼロを維持できる。
3. 無料枠が現行規模（参加者・投稿・クレジット）に対して十分大きく、
   カード登録不要で、超過時も課金されずブロックされるだけ（予算0円を守れる）。
4. 無活動による一時停止がない（Supabaseの弱点を回避）。

注意: Tursoは2026-10にSupabase傘下入りが発表されている。料金・無料枠は
変更され得るため、定期的に公式ページで再確認すること。データは
SQLite互換であり、/dumpエンドポイント等で移行可能性を確保する。

## 実装

- `memory_hub/turso_http.py`: sqlite3互換アダプタ（execute /
  executescript / commit / rollback / close、行の名前・添字アクセス、
  暗黙トランザクション、明示BEGIN IMMEDIATE対応、エラー変換）。
- `memory_hub/memory_hub.py` の `connect()` が唯一の接続口。
  環境変数 `EXMOS_TURSO_DATABASE_URL` と `EXMOS_TURSO_AUTH_TOKEN` が
  両方設定され、対象が既定DB（または `EXMOS_DB`）の場合のみTursoを
  使う。未設定時は従来どおりローカルSQLiteファイル（テスト・開発は不変）。
- 初期研究スレッド10本は起動時シードで冪等投入されるため、外部DBでも
  そのまま再現される。参加者・投稿・クレジット・同意記録等は外部DBに
  残り、再デプロイ後も保持される。
- テスト: `memory_hub/test_turso_http.py`（実SQLiteを裏側に使うモック
  輸送でHranaプロトコルとトランザクション意味論を検証、8件）。

限界:
- 1クエリ=1 HTTP往復のため、ローカルSQLiteより遅い。現行規模では
  許容範囲だが、画面表示クエリ数が増えたらバッチ化を検討する。
- トランザクションは5秒・接続アイドル10秒のタイムアウトがある
  （公式ドキュメント）。長時間処理の中で接続を保持しないこと。
- 添付ファイル本体は引き続きローカルディスク保存のため、再デプロイで
  消える（メタデータはDBに残る）。別途対策が必要。

## 舩山の操作（アカウント登録と設定）

1. https://turso.tech で無料アカウントを作成する（GitHubログイン可、
   カード登録不要。Freeプランのままにする）。
2. ダッシュボードでデータベースを1つ作成する（名前例: `exmos-labs`。
   リージョンは近い場所、例: Tokyo）。
3. データベースのURL（`libsql://<db>-<org>.turso.io` 形式）と、
   データベース用Auth Tokenを発行する。
4. Render検証サイト（exmos-labs-verify）の環境変数に次を追加する。
   値はチャット・コードに書かず、Render画面へ直接入力する。
   - `EXMOS_TURSO_DATABASE_URL` = 上記URL
   - `EXMOS_TURSO_AUTH_TOKEN` = 発行したトークン
5. 再デプロイ後、検証サイトで登録・ログインし、再デプロイしても
   アカウントと残高が残ることを確認する。

移行時の注意: 切替時点で検証サイト側の既存アカウント・残高は引き継が
れない（外部DBは空から開始し、シードのみ再投入される）。切替後に
改めて登録し、テストクレジットを再付与すること。
