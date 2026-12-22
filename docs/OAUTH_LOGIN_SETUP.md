# 外部アカウントログイン（Google / GitHub）設定手順

2026-12-22、舩山の決定により「よそのアカウントでログインできる形」とし、
GoogleとGitHubの両方を実装した。標準ライブラリのみで実装し、
外部依存は増やしていない。既存のメール+パスワードログインは
移行期間として維持する。セッションは既存方式を共用する。

## 仕様
- Google: OpenID Connect authorization code flow。PKCE（S256）、
  state、nonceを検証する。IDトークンはGoogleのtokeninfoエンドポイントで
  検証し、aud / iss / exp / nonce / subを確認する。
- GitHub: OAuth 2.0 authorization code flow。stateを検証する。
  メールは `/user/emails` のprimaryかつverifiedなものを確認する。
- 初回ログインで参加者アカウントを自動作成する。表示名・メールは
  プロバイダから取得できる範囲のみ使う。メールが未確認の場合や、
  同一メールが既存アカウントに存在する場合は自動統合せず、
  別アカウントを作成する（アカウント乗っ取り防止）。
- 既存アカウントへの連携は、ログイン済み状態でマイページから
  明示的に開始した場合のみ行われる。
- クライアントID/シークレットが未設定のプロバイダは、
  ログインボタンを表示せず、アクセス時は503を返す（エラーで落ちない）。

## 環境変数
| 変数 | 内容 |
|---|---|
| `EXMOS_GOOGLE_CLIENT_ID` | Google OAuthクライアントID |
| `EXMOS_GOOGLE_CLIENT_SECRET` | Google OAuthクライアントシークレット |
| `EXMOS_GOOGLE_REDIRECT_URI` | 省略時 `http://127.0.0.1:8767/auth/google/callback` |
| `EXMOS_GITHUB_CLIENT_ID` | GitHub OAuth AppのClient ID |
| `EXMOS_GITHUB_CLIENT_SECRET` | GitHub OAuth AppのClient Secret |
| `EXMOS_GITHUB_REDIRECT_URI` | 省略時 `http://127.0.0.1:8767/auth/github/callback` |

シークレットはチャットやリポジトリに書かず、環境変数で渡す。

## 舩山が行うOAuthアプリ登録手順

### Google（Google Cloud Console）
1. https://console.cloud.google.com/ でプロジェクトを作成（または選択）。
2. 「APIとサービス」→「OAuth同意画面」でアプリ名（ExMOS Labs）、
   サポートメールを設定。スコープは `openid`、`email`、`profile` のみ。
   テスト段階では「テストユーザー」に自分のGoogleアカウントを追加する。
3. 「APIとサービス」→「認証情報」→「認証情報を作成」→
   「OAuthクライアントID」→ アプリケーションの種類は「ウェブアプリケーション」。
4. 「承認済みのリダイレクトURI」に次を追加する。
   - ローカル確認用: `http://127.0.0.1:8767/auth/google/callback`
   - 本番公開時: `https://<本番ドメイン>/auth/google/callback`
     （その場合は `EXMOS_GOOGLE_REDIRECT_URI` に同じ値を設定する）
5. 発行されたクライアントIDとシークレットを環境変数に設定する。

### GitHub（GitHub Settings）
1. https://github.com/settings/developers →「OAuth Apps」→
   「New OAuth App」。
2. Application name: `ExMOS Labs`
   Homepage URL: 公開URL（テスト段階は `http://127.0.0.1:8767/` でも可）
3. Authorization callback URL に次を設定する。
   - ローカル確認用: `http://127.0.0.1:8767/auth/github/callback`
   - 本番公開時: `https://<本番ドメイン>/auth/github/callback`
     （その場合は `EXMOS_GITHUB_REDIRECT_URI` に同じ値を設定する）
4. 「Register application」後、「Generate a new client secret」で
   シークレットを発行し、Client IDと合わせて環境変数に設定する。

## 注意
- 本番公開時はHTTPS必須。`EXMOS_COOKIE_SECURE=1` でSecure Cookieと
  HSTSを有効化する。
- 外部AI送信や個人情報の取扱いを含むプライバシーポリシー整備と
  専門家確認が済むまで、一般公開はしない。
