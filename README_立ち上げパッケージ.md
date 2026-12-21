# ExMOS Labs AI自律運営組織 — 立ち上げパッケージ v0.1

作成: 2026-12-21 / COO: Mos / 承認者（人間）: 舩山
理念: **「現理を見出だし、体験を共有し、未来へ継なぐ」**

> 状態: 最小構成は本日稼働開始。AIツール比較（調査A/B/C、2026-12-21公式情報確認）完了し、採用構成を確定。

## 1. AI組織の構成図

```mermaid
flowchart TD
    H[人間: 舩山<br/>承認者] -->|承認ゲート| COO[COO: Mos<br/>実行責任者]
    COO --> CEO[CEOエージェント<br/>優先順位・配分・経営報告]
    CEO --> RD[研究開発]
    CEO --> MK[市場調査]
    CEO --> MS[営業・マーケティング]
    CEO --> CR[批判・検証]
    CEO --> KN[知識管理]
    RD & MK & MS & CR & KN <--> HUB[(ExMOS Memory Hub<br/>経験・判断・反証・出典)]
    CEO <--> HUB
    HUB --> REP[日次経営レポート]
    REP --> H
```

各エージェントの指示書・権限は `agents/` 配下（COO含め7本）。

## 2. システム構成図（最小構成・無料）

```mermaid
flowchart LR
    subgraph Agents[AIエージェント層（モデル非依存）]
        A1[Muse / Mos<br/>統括・実行] --- A2[将来: 他モデル<br/>MCP経由で接続]
    end
    subgraph ExMOS[ExMOS側に保持する資産]
        HUB[Memory Hub<br/>Python標準ライブラリのみ]
        DB[(SQLite exmos.db)]
        EXP[JSONLエクスポート<br/>移行・バックアップ]
        HUB --- DB
        HUB --> EXP
    end
    Agents -->|CLI / HTTP REST API<br/>将来MCPアダプタ| HUB
    HUB --> GATE{人間承認キュー<br/>支払い/契約/公開/送信等}
    GATE --> HUMAN[舩山]
```

設計原則: ①まず無料 ②最小構成を最速で ③特定AI非依存（記憶はExMOS側）④履歴・根拠・失敗を残す ⑤MCP等の標準規格で接続。

## 3. 採用ツール一覧と費用（確定版・2026-12-21調査）

詳細: `research_A_主要LLM_API比較.md` / `research_B_自動化・MCP・OSS比較.md` / `research_C_記憶基盤競合.md`

| 区分 | 採用 | 費用 | 理由・注意 |
|---|---|---|---|
| 統括エージェント | Muse（Mos） | 既存契約内 | コンピュータ・ブラウザ・定期実行・サブエージェントを既に保有 |
| 記憶基盤（正本） | ExMOS Memory Hub（自作・SQLite→将来PostgreSQL+pgvector） | 0円 | ベンダー非依存、判断/反証/承認/結果の台帳。競合（Mem0/Graphiti等）は補助索引として検証 |
| 連携規格 | HTTP REST API → 自前MCPサーバ化（次工程） | 0円 | MCP 2026-07-28仕様に準拠。意味論のあるツール（challenge_claim等）を公開 |
| 自動実行 | n8n Community Edition（セルフホスト） | 0円（サーバ代のみ） | 実行無制限・Webhook/スケジュール/MCP対応。fair-codeライセンスに注意 |
| マルチエージェント制御 | LangGraph（MIT） | 0円 | 承認必須業務をinterruptで人間承認待ちにできる |
| 通常調査・下書き | Gemini無料枠（AI Studio） | 0円 | 最も明確なAPI無料枠。**Freeは製品改善に使われるため機密・個人情報は送らない** |
| 補助・スポット | Make無料枠 / Gemini Notebook / Manus無料枠 | 0円 | 基幹に置かない。知見は必ずMemory Hubへ転記 |
| 次段階（承認後） | 月$10〜20上限のAPI従量（軽量モデル中心、CEO/検証役のみ上位モデル少量） | 上限付き | 定額プラン同時契約はしない。DeepSeekは安いがデータ条件未確認のため非機密限定 |
| 不採用 | Flowise（EOL）、Microsoft AutoGen（アーカイブ済み） | - | 開発終了のため |

※有料サービスは必要性と費用対効果を承認ゲートで確認してから採用する。料金は変更が速いため契約直前に公式ページで再確認する。

## 4. 記憶データの設計

| テーブル | 内容 |
|---|---|
| memories | id / type（experience・decision・knowledge・refutation・report・conversation）/ title / body / source（出典）/ evidence（根拠）/ author（記録エージェント）/ tags / status（active・superseded）/ confidence（0-1）/ supersedes（修正履歴）/ 作成・更新日時 |
| links | 記憶同士の関係（refutes / supports / derived_from 等） |
| tasks | CEOのタスク管理（owner / status / priority P1-P3 / approval_required / due） |
| approvals | 人間承認キュー（payment・contract・external_send・publish・personal_data・irreversible） |
| events | 全活動の監査ログ（誰が・いつ・何をしたか） |

削除ではなく supersede で履歴を残す。JSONLエクスポートでいつでも他基盤へ移行可能。

## 5. 実際に動くプロトタイプ

`memory_hub/`（Python標準ライブラリのみ、追加インストール不要）

```bash
cd memory_hub
python3 memory_hub.py report                 # 日次経営レポート
python3 memory_hub.py search "無料"           # 記憶検索
python3 memory_hub.py add --type decision --title "..." --body "..." --author ceo --source "..."
python3 memory_hub.py task-add --title "..." --owner rnd --priority 1
python3 memory_hub.py approvals              # 承認待ち一覧
python3 memory_hub.py serve --port 8765      # Web UI + REST API (http://127.0.0.1:8765)
python3 -m unittest -v                       # テスト（4件パス確認済み）
```

REST API: `GET /health /memories?q= /tasks /approvals /report`、`POST /memories /tasks /approvals`

## 6. 自律運営ルール

- 自動実行可: 調査、内部資料作成、コード開発、テスト、進捗整理、下書き作成
- **人間承認必須**: 支払い・送金 / 契約締結 / 顧客への正式送信 / SNS・Web公開 / 個人・機密情報の外部提供 / 不可逆なデータ変更
- 承認が必要な作業は Memory Hub の approvals に登録し、承認されるまで実行しない

## 7. 導入・運用手順書

1. 毎朝: CEOエージェントが日次経営レポートを生成し舩山へ報告（定期実行を設定）
2. タスクは Memory Hub の tasks で一元管理。優先順位はCEOが決定し各部門へ配分
3. 成果物は批判・検証エージェントの反証チェックを通してから採用
4. 重要な判断・経験・失敗は知識管理エージェントが出典付きで記録。週次でJSONLバックアップ
5. 承認待ちが出たら舩山が承認/却下。却下理由も記憶として残す
6. 週次: 改善サイクル（滞留タスク、確信度の低い記憶、コスト確認）

## 8. 今後30日間の実行計画

| 期間 | 目標 | 主担当 |
|---|---|---|
| Day 1-3 | ツール比較確定、最小構成確定、エージェント指示書v1、日次レポート稼働 | COO/市場 |
| Day 4-7 | Memory HubにMCPアダプタ、検索改善（全文検索/埋め込み検討）、バックアップ自動化 | 研究開発 |
| Day 8-14 | 競合・顧客ニーズ調査、Memory Hub仕様v1、公開用ドラフト（承認制） | 市場/マーケ |
| Day 15-21 | 外部AI接続の実証（別モデルから記憶を読み書き）、検証エージェントの品質評価運用 | 研究開発/検証 |
| Day 22-30 | 試用ユーザー想定の検証、収益仮説の立案、30日レビューと次期計画 | CEO/全部門 |

## 9. 不明点（仮定で進行中・要確認）

- ExMOS Labsの法人形態・屋号登録の有無（未確認のため任意団体として開始と仮定）
- 月額予算の上限（0円開始、有料は都度承認と仮定）
- 公開範囲: オープンソース公開のリポジトリ（GitHub等）の有無・アカウント
- 最初の顧客像（個人開発者／小規模チーム／研究者など、未定と仮定し調査で絞る）
- SNS/Webの既存アカウント有無（公開は承認制のため下書きのみ先行）
- 日次レポートの希望時刻（朝と仮定）
