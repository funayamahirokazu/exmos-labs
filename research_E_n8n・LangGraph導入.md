# 調査E: n8n / LangGraph段階導入（確認日 2026-12-21、公式優先）

## 結論
LangGraphは先行導入可（MIT・無料、SQLiteチェックポインタで現行構成に乗る。venv隔離しMemory Hub本体と分離）。n8nは後回し（公式Compose構成は特権サンドボックス含みで公式が専用VM警告。現行VMにDockerなしを2026-12-21実機確認したため、現時点では導入不可。代替はLangGraph+既存cron）。有料プランは当面不要。

## n8n Community（無料・期限なし、Sustainable Use License）
- SSO/共有/Git版管理等は有料機能。有料額は公式ページ取得できず未確認（二次情報 Starter $20/月等、通貨表記併存）。
- 公式Docker Compose要件 RAM4GB+/2vCPU+（サンドボックス込み）。単体最小要件は未確認。バックアップは.n8nフォルダ（暗号化キー含む）+外部DBの2点セット必須。
- 公式: https://docs.n8n.io/deploy/host-n8n/community-edition-features / https://docs.n8n.io/deploy/host-n8n/install-options/install-using-docker-compose.md / https://docs.n8n.io/deploy/host-n8n/keep-n8n-running/backup-and-restore.md / https://n8n.io/pricing/

## LangGraph（MIT・無料）
- interrupt(payload)で承認待ち停止、Command(resume=...)で再開。チェックポインタ必須、thread_idで再開。interrupt前副作用は再実行されるため冪等化/分離必須。try/exceptで包まない。
- LangSmith Developer $0（5,000 traces/月）、Plus $39/席/月。初期は外部送信回避のため接続しない。
- 公式: https://docs.langchain.com/oss/python/langgraph/interrupts / https://www.langchain.com/pricing

## 段階導入
フェーズ0 現行承認ゲート継続。フェーズ1 LangGraph試作（venv・バージョン固定・チェックポイント別ファイル・停止→再起動→再開テスト）。フェーズ2 n8n最小試用はDocker利用可能になってから（localhost限定、認証情報を置かない）。フェーズ3 外部公開/有料は承認後。

## 未確認
n8n有料額、単体最小リソース、LangGraph Agent Server条件、n8nライセンスの将来外部提供への影響。
