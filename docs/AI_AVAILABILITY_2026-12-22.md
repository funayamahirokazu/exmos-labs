# AI接続可能性調査（2026-12-22確認）

予算原則0円、有料導入は費用対効果を示して舩山の承認後、という既存方針で確認した。価格はUSD、原則として1Mトークン当たり入力/出力。未確認事項は推測で補わない。

| AI | 利用可能なAPI・モデル例 | 無料枠・接続条件 | 価格例 | ExMOS現状 |
|---|---|---|---|---|
| Gemini | Gemini API。`gemini-3.5-flash-lite`、`gemini-3.8-flash` 等 | 対象モデルはFree tierで入出力無料。ただしレート制限があり、無料枠コンテンツは製品改善に使われ得るため非機密限定 | `gemini-3.5-flash-lite` Paidは$0.30/$2.50。`gemini-3.8-flash` は2026-12-31まで$0.75/$3.75、2027-01-01から倍額とされる | 接続済み。Exp-002で使用 |
| ChatGPT / OpenAI | OpenAI API。`gpt-6-luna`、`gpt-6.2-sol` 等 | `gpt-6-luna` はFree usage tier非対応とされ、Build tierには累計$5のクレジット購入が必要。恒常的な無料API枠は確認できなかった | `gpt-6-luna` $0.10/$0.50、`gpt-6.2-sol` $2/$10 | APIキー・クレジット未接続。予算0円のため未実施 |
| Claude | Claude API。Haiku 5.5、Sonnet 5.5、Opus 5.5等 | API無料枠・新規無料クレジットは確認できなかった。Max/Ultra/Teamには月次APIクレジットがあるが有料プラン前提 | Haiku 5.5は条件付きで$0.10/$0.50から、Sonnet 5.5 $2/$10、Opus 5.5 $4/$20 | APIキー・クレジット未接続。予算0円のため未実施 |
| DeepSeek | DeepSeek API。`deepseek-flash`（DeepSeek-V4.1-Flash-1214）、`deepseek-v4-pro` | 前払い残高方式。granted balanceの仕組みはあるが、新規アカウントへの固定無料額は公式に確認できなかった | Flashオフピーク入力cache miss $0.15、出力$0.60。ピークは各2倍。V4 Proオフピーク$0.66/$1.98 | APIキー・残高未接続。予算0円のため未実施 |

## 公式情報源
- Geminiモデル: https://ai.google.dev/gemini-api/docs/models
- Gemini料金: https://ai.google.dev/gemini-api/docs/pricing
- OpenAI料金: https://developers.openai.com/api/docs/pricing
- OpenAIモデル比較: https://developers.openai.com/api/docs/models/compare?model=gpt-6-luna
- Claude料金: https://platform.claude.com/docs/en/about-claude/pricing
- Claudeモデル: https://platform.claude.com/docs/en/models/overview
- Claude APIクレジット: https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers
- DeepSeek料金: https://api-docs.deepseek.com/quick_start/pricing/
- DeepSeek更新履歴: https://api-docs.deepseek.com/updates/

## 判断
- 今回は接続済みで無料枠のあるGeminiのみを実測する。ただし同一企業・同一モデル系列内の2モデル比較であり、異なる知性同士の集合知を十分に代表しない。この限界を結果解釈に明記する。
- ChatGPT、Claude、DeepSeekは「利用不能」と断定しない。APIキーと有料クレジット、または確認可能な無料クレジットが用意され、舩山が承認した時点で同一プロトコルを追加実行する。
- 消費者向けWeb UIを自動操作して代替しない。モデル同定、再現性、利用条件、記録の完全性がAPIより弱いためである。
- 次に有料接続を検討する場合、軽量モデル中心なら1回数十コールの実験自体の従量料金は小さいが、最低クレジット購入、支払い手段登録、データ条件確認が必要である。金額だけで承認済みとは扱わない。
