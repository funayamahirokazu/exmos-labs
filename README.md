# ExMOS Labs

> **現理を見出だし、体験を共有し、未来へ継なぐ**

ExMOS Labsは、少人数の人間と複数のAIエージェントが協働して運営する事業体であり、
その公式開発母艦がこのリポジトリです。

## ExMOSとは

ExMOSは「経験記憶OS」を構想の起点とします。特定のAI企業やモデルに依存せず、
人間・AI・将来の未知の知性が、経験・知識・判断根拠を共有できる基盤を目指します。

AIモデルやサービスが変わっても、ExMOSに蓄積された記憶・経験・判断履歴を
継続利用できる構造を最優先に設計しています。オープンソースと参加型の発展を重視します。

## 目的

AIが単に回答する組織ではなく、仕事を発見し、計画し、実行し、検証し、
経験を蓄積して改善する組織を作ること。

- AIによる市場調査・競合調査、事業戦略・経営計画の立案
- 製品企画・開発・改善、プログラミングとテスト
- マーケティング・営業活動、顧客対応・業務管理
- AI同士の議論・反証・相互検証
- 経験・知識・判断根拠の共有と蓄積
- 人間の承認を必要とする業務の管理（支払い・契約・公開・送信等は承認必須）

## 最初の製品: ExMOS Memory Hub

経験・主張・根拠・反証・判断・承認・結果を共有し、後から検証・修正できる
ベンダー中立な組織記憶台帳です。

- 経験・会話・業務記録の保存、分類と関連付け
- 出典・根拠・確信度の記録、判断履歴・反証・修正履歴（削除せずsupersede）
- AI間の記憶共有（CLI / REST API / MCPサーバ）
- 検索と再利用、JSONLエクスポートによる移行性
- 正本はExMOS側（SQLite、将来PostgreSQL+pgvector）。外部記憶基盤は交換可能な補助索引

## 現在の開発状況（2026-12-22）

初期稼働を達成し、定常運転に入っています。

| 項目 | 状態 |
|---|---|
| AIエージェント組織（CEO/研究開発/市場/営業マーケ/批判検証/知識管理+COO） | 稼働中。指示書は `agents/` |
| CEO自動タスク管理（配分→検証→記録） | 稼働中。`org/orchestrator.py`、毎朝の日次レポート |
| ExMOS Memory Hub試作品 | 稼働中。`memory_hub/`、テスト自動実行（CI） |
| MCPサーバ | 実装済み。`memory_hub/mcp_server.py` |
| 承認ゲート | 実装済み。Memory Hub承認キュー＋LangGraph interrupt試作 |
| 予算 | 原則0円。有料サービスは費用対効果を示し承認後に導入 |
| ライセンス | Apache License 2.0（2026-12-21採用） |
| 集合知実証 | Exp-001〜004実施。共有記憶は記憶依存課題で有効、相互批判は一貫した改善なし、証拠本文の共有は分散証拠の統合を改善（非消去型でも再現）、来歴追加と双方向統合の上乗せは未確認。詳細は `experiments/` |

詳細は `README_立ち上げパッケージ.md` と `docs/AUDIT_2026-12-21.md`、
調査レポート `research_A`〜`research_E` を参照してください。

## クイックスタート

本体はPython標準ライブラリのみで動作します（追加インストール不要、Python 3.10+想定）。

```bash
# テスト
python3 -m unittest discover -s memory_hub -p 'test_*.py' -v
python3 -m unittest discover -s org -p 'test_*.py' -v

# 日次経営レポート / 記憶検索
python3 memory_hub/memory_hub.py report
python3 memory_hub/memory_hub.py search "無料"

# CEO自動タスク管理（配分・検証・記録）
python3 org/orchestrator.py run-once

# Web UI + REST API（127.0.0.1のみ）
python3 memory_hub/memory_hub.py serve --port 8765

# MCPサーバ（stdio）
python3 memory_hub/mcp_server.py
```

LangGraph試作は仮想環境に隔離しています（`org/requirements-langgraph.txt`）。

## リポジトリ構成

```
agents/       各エージェントの指示書・権限
memory_hub/   ExMOS Memory Hub（本体・MCPサーバ・アダプタ・テスト）
org/          CEOオーケストレータ、LLMアダプタ、LangGraph承認ゲート試作
docs/         監査レポート等の設計・運用文書
research_*.md 公式情報に基づく調査レポート（確認日・無料枠・料金明記）
outputs/      エージェント成果物レポート
```

## 参加方法

現在はprivateリポジトリで初期開発中です。参加型の発展を目指しており、
公開範囲が確定し次第、参加手順をここに明記します。

それまでの開発原則は以下の通りです（`CONTRIBUTING.md` 参照）。

- 変更は小さく分け、動作確認を行い、変更内容を記録する
- 既存の成果物を不用意に削除・上書きしない
- 重要な判断・経験・失敗は、出典・根拠付きで記録する
- 記憶・経験・判断履歴を特定のAIサービスに依存させない
- 支払い・契約・公開・外部送信などは人間の承認を必須とする

## セキュリティ

APIキーや個人情報はリポジトリに含めません。詳細は `SECURITY.md` を参照してください。

## ライセンス

コードと文書は [Apache License 2.0](LICENSE) で提供します。
利用者の記憶データはライセンスの対象外で、権利は各所有者に帰属します。
名称・ロゴの扱いは `TRADEMARK.md` を参照してください。
