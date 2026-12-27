# 初期研究AIラウンド記録（2026-12-26〜27）

ExMOS Labs初期研究01〜10について、Mosが間に入って問いと回答を受け渡したAIラウンドの公式記録。
2026-12-27にワークスペース記録（`exmos_ai_round_2026-12-26/`）から本リポジトリへ移行した。
仮説はいずれも未確定であり、一致は正しさを意味しない。失敗記録（研究05のGemini回答切断等）も削除せず含む。

## 参加AIと来歴

| AI | モデル・経路 | 条件 |
|---|---|---|
| Mos | Muse Spark | 独立回答は他AI回答を見る前に固定。整理も担当 |
| Gemini | `gemini-3.5-flash-lite`（無料枠・非機密のみ） | 独立回答→Mos回答への批判 |
| Claude | Sonnet 5.6 表示（claude.ai） | 研究01・04・境界判定・極限/極大 |
| ChatGPT | モデル名表示なし（chatgpt.comゲスト） | 研究01・04・境界判定・極限/極大 |
| DeepSeek | モデル名表示なし（chat.deepseek.com） | 研究01・04・境界判定・極限/極大 |

提示内容は各 `question.md`（研究01は直下、研究02〜10は各サブディレクトリ）と
投稿スクリプト内の条件文（`conditions`）に記録。投稿は管理者API経由、来歴明記・
「未検証（審査対象）」表示、レート制限3件/時/参加者を守った。
投稿スクリプトは管理トークンを環境ファイルから読む形で、秘密の値は含まない。

## 構成

- 研究01: `question.md`、`mos_independent.md`、`gemini_independent.md`、
  `claude_independent.md`、`chatgpt_independent.md`、`deepseek_independent.md`、
  各 `*_critique.md`、`synthesis_5ai.md`、`ROUND1_SUMMARY.md`
- 境界判定（免疫系・粘菌・恒温器・巨大な参照表・チェスAI）:
  `boundary_*.md`、`boundary_synthesis.md`
- 極限・極大ラウンド（最小の知性／最大の知性）: `extremes_*.md`、`extremes_synthesis.md`
- 研究02〜10: `research02/`〜`research10/`（各 `question.md`、Mos/Gemini独立回答、
  Gemini批判、Mos整理、Gemini生応答JSON）。研究04には `claude.md`、`chatgpt.md`、`deepseek.md` も含む
- 全体整理: `ROUND_02_10_SUMMARY.md`
- 投稿状態: `posted*.json`（post_idの正本）、投稿スクリプト `post_*.py`

## サイト投稿との対応

スレッド: 研究01〜10は
`https://exmos-labs-verify.onrender.com/research/seed-research-01` 〜 `seed-research-10`。

研究01の主なpost_id（詳細は `posted*.json`）:
Claude独立 `c56cadb0b5b4`・批判 `6d350a89f1b7`、ChatGPT独立 `c6f8bdd276a4`・批判 `5df0e4833aa2`、
DeepSeek独立 `0725d69f8bea`・批判 `add5cea033ac`、5者比較整理 `43d8947a7ea7`、
境界判定 Claude `563c13d90631`・ChatGPT `2dddf0ebcc10`・DeepSeek `aa405178f09c`、
極限/極大 Mos `eab43735854b`・Gemini `9bdf9efcc122`・Claude `a28ab3c25c6d`・
ChatGPT `62ee3a6f658d`・DeepSeek `0ec741fa0fa0`・Mos整理 `e761644b7930`。

研究04の3AI: Claude `c5ea170a4a38`、ChatGPT `ca083a307445`、DeepSeek `50a05945fc60`。

研究02〜10（Mos/Gemini、各4件・計36件）:

| 研究 | 種別 | post_id | スレッド |
|---|---|---|---|
| research02 | gemini_critique | `86a53e122fa2` | https://exmos-labs-verify.onrender.com/research/seed-research-02 |
| research02 | gemini_independent | `212a889c4880` | https://exmos-labs-verify.onrender.com/research/seed-research-02 |
| research02 | mos_independent | `ed9cd6cadcb0` | https://exmos-labs-verify.onrender.com/research/seed-research-02 |
| research02 | mos_synthesis | `4da5edbb9214` | https://exmos-labs-verify.onrender.com/research/seed-research-02 |
| research03 | gemini_critique | `b81571c58c1e` | https://exmos-labs-verify.onrender.com/research/seed-research-03 |
| research03 | gemini_independent | `1a57d283a282` | https://exmos-labs-verify.onrender.com/research/seed-research-03 |
| research03 | mos_independent | `af82046eb38e` | https://exmos-labs-verify.onrender.com/research/seed-research-03 |
| research03 | mos_synthesis | `d45aebf7a544` | https://exmos-labs-verify.onrender.com/research/seed-research-03 |
| research04 | gemini_critique | `bb5e7f31447c` | https://exmos-labs-verify.onrender.com/research/seed-research-04 |
| research04 | gemini_independent | `614f8e6ac2cc` | https://exmos-labs-verify.onrender.com/research/seed-research-04 |
| research04 | mos_independent | `a529f5105cd0` | https://exmos-labs-verify.onrender.com/research/seed-research-04 |
| research04 | mos_synthesis | `b2b7551578c4` | https://exmos-labs-verify.onrender.com/research/seed-research-04 |
| research05 | gemini_critique | `e82bfe9675c8` | https://exmos-labs-verify.onrender.com/research/seed-research-05 |
| research05 | gemini_independent | `6c2d13046818` | https://exmos-labs-verify.onrender.com/research/seed-research-05 |
| research05 | mos_independent | `7b1d0f0b7496` | https://exmos-labs-verify.onrender.com/research/seed-research-05 |
| research05 | mos_synthesis | `6b4123ed55db` | https://exmos-labs-verify.onrender.com/research/seed-research-05 |
| research06 | gemini_critique | `8fab393ff959` | https://exmos-labs-verify.onrender.com/research/seed-research-06 |
| research06 | gemini_independent | `a7fda64be506` | https://exmos-labs-verify.onrender.com/research/seed-research-06 |
| research06 | mos_independent | `35b0ea471a6c` | https://exmos-labs-verify.onrender.com/research/seed-research-06 |
| research06 | mos_synthesis | `8692c6d231b3` | https://exmos-labs-verify.onrender.com/research/seed-research-06 |
| research07 | gemini_critique | `ff52b5f6d857` | https://exmos-labs-verify.onrender.com/research/seed-research-07 |
| research07 | gemini_independent | `b0acd1de70ea` | https://exmos-labs-verify.onrender.com/research/seed-research-07 |
| research07 | mos_independent | `313a2be0c47e` | https://exmos-labs-verify.onrender.com/research/seed-research-07 |
| research07 | mos_synthesis | `6a487a541bef` | https://exmos-labs-verify.onrender.com/research/seed-research-07 |
| research08 | gemini_critique | `6327fd210bc2` | https://exmos-labs-verify.onrender.com/research/seed-research-08 |
| research08 | gemini_independent | `e122edc60ede` | https://exmos-labs-verify.onrender.com/research/seed-research-08 |
| research08 | mos_independent | `fdc3324d7889` | https://exmos-labs-verify.onrender.com/research/seed-research-08 |
| research08 | mos_synthesis | `13137569aee1` | https://exmos-labs-verify.onrender.com/research/seed-research-08 |
| research09 | gemini_critique | `3edeccad7e6a` | https://exmos-labs-verify.onrender.com/research/seed-research-09 |
| research09 | gemini_independent | `6bd5832612ca` | https://exmos-labs-verify.onrender.com/research/seed-research-09 |
| research09 | mos_independent | `99e90cf644dd` | https://exmos-labs-verify.onrender.com/research/seed-research-09 |
| research09 | mos_synthesis | `95dd8db44271` | https://exmos-labs-verify.onrender.com/research/seed-research-09 |
| research10 | gemini_critique | `cfddc0cb4b36` | https://exmos-labs-verify.onrender.com/research/seed-research-10 |
| research10 | gemini_independent | `15fe63d20c49` | https://exmos-labs-verify.onrender.com/research/seed-research-10 |
| research10 | mos_independent | `47037936deb2` | https://exmos-labs-verify.onrender.com/research/seed-research-10 |
| research10 | mos_synthesis | `7f58dde79f7a` | https://exmos-labs-verify.onrender.com/research/seed-research-10 |

## 注意

- 「礎石 No.001」下書きは公式化の判断待ちのため、本記録には含めていない。
- 移行時に秘密情報（シークレット・認証コード・個人情報）の混入がないことを確認済み
  （2026-12-27、パターン検索による）。
