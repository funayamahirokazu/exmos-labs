# OSSライセンス比較と採用決定（確認日 2026-12-21）

一般情報の整理であり法的助言ではない。公開・商用化・商標出願の前に専門家へ相談すること。

## 決定
- コード・文書: **Apache License 2.0**（舩山の承認により2026-12-21採用）
- 利用者の記憶データ: OSSライセンス対象外、権利は各所有者に帰属
- サンプルデータ: 権利が明確なもののみCC0-1.0を将来検討
- 名称・ロゴ: TRADEMARK.mdで別途管理。貢献条件は初期DCOを想定

## 理由
参加障壁が低く商用・クローズド組み込み可、明示的な特許ライセンスと商標不付与がある、
MIT系（LangGraph等）・Apache-2.0系（Mem0/Letta等）と相性がよく、将来の商用化と両立する。
弱点は改変の公開を強制できないこと。改良還元を最優先するなら次点はMPL-2.0。

## 比較要約
| ライセンス | 特許 | コピーレフト | SaaS改変公開 | 評価 |
|---|---:|---|---:|---|
| MIT | 明示なし | なし | 不要 | 障壁最小だが特許・商標整理が弱い |
| Apache-2.0 | あり | なし | 不要 | 推奨・採用 |
| BSD-3-Clause | 明示なし | なし | 不要 | MITに近い |
| MPL-2.0 | あり | 変更ファイル単位 | 原則不要 | 次点 |
| GPL-3.0 | あり | 全体 | 原則不要 | 組み込み障壁が高い |
| AGPL-3.0 | あり | 全体 | 必要 | 囲い込み防止に強いが参加障壁大 |
| EUPL-1.2 | ありとされる | 派生物 | 対象になり得る | 説明コストが高い |
| CC0-1.0 | 対象外 | なし | 不要 | コード本体に不向き |

## 未確認
商標登録可能性と既存商標との抵触、AI生成物の権利帰属、依存ライブラリの完全な棚卸し。

## 公式情報源（2026-12-21確認）
- https://opensource.org/licenses
- https://choosealicense.com/licenses/
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository
- https://www.mozilla.org/en-US/MPL/2.0/FAQ/
- https://www.apache.org/licenses/LICENSE-2.0.txt
