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

## Render無料プランでの実ログイン検証（2026-12-22承認）

ローカルコールバック（127.0.0.1）では実ログインを完了まで検証できないため、
Render Free Web Serviceへ一時デプロイして検証する。本番公開ではない。

### 構成
- リポジトリ直下の `render.yaml`（Blueprint）で定義。Freeプラン、
  起動コマンドは `python3 participation/app.py`。
- アプリは環境変数 `PORT`（Renderが自動設定）と `EXMOS_HOST=0.0.0.0` で
  待受し、`EXMOS_DB=/tmp/exmos_verify.db` の空の検証用DBで起動する。
  Memory Hub本体データは持ち込まない。15分無通信で停止しDBは消える前提。
- `EXMOS_COOKIE_SECURE=1` でSecure CookieとHSTSを有効化する。
- `EXMOS_ADMIN_TOKEN` は未設定のままにし、管理画面は503で無効を維持する。
- 本番決済は有効化しない。

### 手順
1. Renderアカウントを作成（GitHub連携）し、privateリポジトリ
   `exmos-labs` への接続を許可してサービスを作成する。
   （実施時は新規アカウントの本人確認カード登録が必須で、
   BlueprintではなくWeb Service手動作成になった。下記完了記録参照。）
2. Renderの環境変数画面へ次を直接入力する（チャットやリポジトリに書かない）。
   - `EXMOS_GOOGLE_CLIENT_ID` / `EXMOS_GOOGLE_CLIENT_SECRET`
   - `EXMOS_GITHUB_CLIENT_ID` / `EXMOS_GITHUB_CLIENT_SECRET`
3. 発行された `https://<service>.onrender.com` に対して次を設定する。
   - Google承認済みリダイレクトURIへ
     `https://<service>.onrender.com/auth/google/callback` を追加し、
     Renderの `EXMOS_GOOGLE_REDIRECT_URI` に同じ値を設定する。
   - GitHub Authorization callback URLを
     `https://<service>.onrender.com/auth/github/callback` にし
     （OAuth Appはコールバック1つのため検証中のみ切替、検証後に戻す）、
     Renderの `EXMOS_GITHUB_REDIRECT_URI` に同じ値を設定する。
4. トップページを開いてサービスを起こし（復帰に約1分）、Googleログイン →
   マイページ表示、ログアウト → GitHubログインを順に確認する。
   同一メールでも自動統合されないこと、セッションとCSRFが効くことも確認する。

### 後始末
- 検証完了後はRenderサービスを停止・削除し、公開状態を残さない。
- チャットで受け渡ししたGoogle/GitHubのシークレットは両方再発行し、
  新しい値は設定画面へ直接入れる。GitHub側の旧Client Secretは削除する。
- GitHubのコールバックURLを元の値へ戻す。

## 実ログイン検証の完了（2026-12-22）

2026-12-22、Render Free Web Service `exmos-labs-verify`
（https://exmos-labs-verify.onrender.com ）へデプロイし
（commit `7bb92ca`）、Google／GitHub両方のコールバックURL登録と
環境変数設定を行ったうえで、舩山本人が両プロバイダで実ログインに
成功したことを確認した（同日16:05 JST、舩山の報告による）。
これにより外部アカウントログインは実装・実ログイン検証まで完了した。

実施時に判明した点:
- Render新規アカウントでは、無料プランでも本人確認として
  カード登録が必須だった（$1の一時的な与信確認で、請求ではないと
  表示された）。カード登録は舩山本人が行った。
- Blueprint作成でも同様にカード本人確認が必須だったため、
  Blueprintは使わずWeb Serviceを手動作成した
  （Python 3、Freeプラン、起動コマンド `python3 participation/app.py`）。
  `render.yaml` は定義として残す。
- 検証用DBは空の `/tmp/exmos_verify.db` を使い、Memory Hub本体データは
  持ち込んでいない。管理画面はトークン未設定で503のまま。
  本番決済は有効化していない。

未実施の後始末（舩山の判断待ち）:
- Renderサービスの停止・削除。
- Google／GitHub両シークレットの再発行と、GitHub旧Client Secretの削除。
- GitHubのコールバックURLを検証前の値へ戻すこと。
