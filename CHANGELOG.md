# 変更履歴

## 2026-12-21
- ExMOS Labs初期稼働: AI組織（7役割の指示書）、ExMOS Memory Hub試作品、CEOオーケストレータ、MCPサーバを構築。
- 調査A〜E（主要LLM/API、自動化・MCP・OSS、記憶基盤競合、GitHub/Mem0/Letta移行、n8n/LangGraph導入）を公式情報で実施し、月額0円開始の最小構成を確定。
- LangGraph承認ゲート試作（interrupt停止→再開→却下時未実行）を実証。n8nはDockerなしのため保留。
- LLMアダプタ追加（Gemini無料枠・非機密限定・ローカルフォールバック）。
- GitHub privateリポジトリ funayamahirokazu/exmos-labs を公式開発母艦とし、初回push。
- リポジトリ監査を実施し、README.md / SECURITY.md / CONTRIBUTING.md / CI（テスト自動実行）を整備。HTTP APIに任意トークン認証とサイズ上限を追加。
