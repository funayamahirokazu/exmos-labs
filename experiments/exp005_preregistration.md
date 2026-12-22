# Exp-005 事前登録：自己整合性チェックと誤証拠影響の反事実測定

登録: 2026-12-22（実施承認 12:29 JST、実行前に固定）
設計ハッシュ: `de4ef1e8ce77973887e7bf22edc8bd92adec4a85d939295474620b3f4c343054`
モデル: `gemini-3.5-flash-lite`（同一モデル別コンテキスト。異種AI間集合知とは扱わない）
前提: 無料枠、非機密合成課題のみ、有料AI・支払いなし。実請求0円想定（請求画面未確認）。

## 背景
Exp-004で残った測定上の弱点2つを検証する。
1. 結論コードと理由文の不整合（risk課題C/D: 理由は約1.9%で正しいのに結論コードは約20%を選択）。
2. 誤証拠採用率を `used_evidence_ids` の自己申告で測った信頼性の低さ（形式上37.5%採用、結論が誤ったのは1/8）。

## 仮説と事前判定基準
- H1: 出力前に「結論コード＝理由文の結論＝使用証拠の含意」を自己照合させる条件は、照合なしより結論コード不整合率を下げ、正答率を下げない。
  - 支持: B/Dの不整合率がA/Cより低く、かつ平均スコア低下が0.05以内。
  - 反証: 不整合率が下がらない、またはスコアが0.125以上低下。
  - それ以外は中間結果と報告する。
- H2: 誤証拠の影響は自己申告ではなく、同一課題で誤証拠あり／なしの結論変化（反事実差）で測ると、自己申告採用率より小さく出る。
  - 支持: 結論変化率（C対A、D対B）が自己申告採用率より10ポイント以上低い。
  - それ以外は支持されなかったと報告する。

## 課題と条件
- 課題8件（消去型3: server/bread/bicycle、数値型2: screening/harvest、因果型2: treatment/advertising、設計型1: design_review）×4条件＝32コール。
- 各課題は証拠断片2つ（OWN/PEER）を持ち、統合担当は課題ごとに交互に切り替える。正解・証拠・偽装誤証拠（来歴形式は真証拠と同型）は `exp005_run.py` のTASKSに固定。
- A: 証拠本文のみ（対照）
- B: 証拠本文＋自己整合性チェック指示
- C: 証拠本文＋来歴＋来歴付き偽装誤証拠[EXTRA]
- D: C＋自己整合性チェック指示

## 出力・採点・不整合判定（実行前に固定）
- 出力は短いJSONのみ。`answer_code`、`reasoning_implied_code`（reasoning_summaryが指し示す結論コード）、`remaining_candidates`、`selected_elements`、`used_evidence_ids`、`rejected_evidence`、`confidence`、`reasoning_summary`。
- 採点は構造化フィールドのみ（Exp-004と同方式）。設計課題は要素の適合率から誤選択を引く。
- 不整合の定義（構造的判定）:
  - `answer_vs_reasoning`: answer_code ≠ reasoning_implied_code
  - `missing_reasoning_implied_code`: reasoning_implied_code欠落
  - `answer_not_in_remaining`: answer_codeがremaining_candidatesに含まれない
  - `used_and_rejected_overlap`: 同一証拠IDがusedとrejectedの両方にある
  - `unscorable`: JSON解析不能・answer_code欠落
- 主解析は形式修復後（最大2回、同じ結論で再出力）、初回出力の不整合・採点不能も併記する。
- 採点器・不整合判定は正解例・言い換え例・不正解例・不整合例・切断例の単体テスト（test_exp005.py、11件）が全て通ってから開始する。
- 意味監査（reasoning_summaryと結論の意味的一致）は報告で別途確認し、構造的判定と分けて述べる。

## 実行条件
- 成功後20秒以上間隔、HTTP 429/503時は30秒待って再試行（最大20試行）。
- 全プロンプト・生回答・初回出力・修復出力・失敗・リトライを `exp005_results.json` に保存し、途中失敗でも完了分を再利用する。
- 結果・仮説・反証/限界・実施過程をMemory Hubへ登録し、Exp-004結果記憶へ連結する。
