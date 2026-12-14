---
pdm_translation: "0.1"
translation_of: operation-integration-runbook
locale: ja-JP
canonical_file: docs/guides/operation-integration-runbook.md
canonical_updated_at: 2026-12-14
---

# DNA Operation から Terminology Core への接続手順

正本は英語版（`docs/guides/operation-integration-runbook.md`）です。本書はその要約訳です。コマンドと契約の詳細は正本を参照してください。

## Purpose（目的）

Operation のトレーニング計画・担当割当・コミット画面と通知で、Terminology Core を使う手順を示します。Operation の技術選定が済む前、共通サービスができる前の今から使えます。後で移行するときも、データは変更しません。

**今回実装済み**

- 契約と JSON Schema、検証
- resolve / format / search
- 版指定・snapshot・監査レコード
- 互換性検査
- CLI と参照ライブラリ
- サンプル辞書

**未実装**

- 永続化・DB adapter
- 管理画面（編集・プレビュー・リセット）
- 認可
- HTTP サービス
- PHP 移植
- CLDR 全規則、格・性
- Wiki 記事へのリンク

**DNA 辞書の正本は Operation 側に置きます。** Core の `examples/` は説明用です。

## Preconditions（前提）

- **概念名前空間**：Operation が名前空間（例：`operation.*`）を決め、概念登録 pack を所有します。
- **認可**：利用者がどの `tenant` と `contexts` を使ってよいかは、Operation の認可層が判断します。Core は認証しません。
- **実行環境**：Python 3.10 以上が必要です。将来 PHP に移植する場合は、移植版が `test-vectors/` に合格する必要があります。
- **禁止事項**：実データ・実名を辞書や例に入れないでください。

## Procedure（手順）

Operation のデータは変更せずに、次の 4 段階で接続します。
1. 概念と辞書の pack を配置します。
2. CI で検証します。
3. `TerminologyResolver` インターフェースの背後にあるローカル adapter で表示を解決します。
4. 後で、pack・キー・ID をそのまま維持して共通 Core に差し替えます。

各段階の詳細は以下のとおりです。

### 1. Operation 側の辞書配置

ファイル構成は次のとおりです。

- `terminology/terminology.config.json`
- `concepts/operation.concepts.json`（layer=concepts）
- `dictionaries/standard/*.json`（layer=standard）
- `dictionaries/org-dna/operation.json`（layer=tenant、pack は `<DNA の tenant id>.operation`）

雛形は Core の `examples/` です。

辞書の書き方の規則は次のとおりです。

- **概念キーと ID は永久です。** 一度払い出したら再利用しません。
- **操作ラベルは独立した概念にします。** 例：`operation.action.commit` →「コミットする」。「名詞＋する」のように連結して作りません。
- **通知文は message 概念にします。** `params` を持たせ、locale・tenant ごとに完全な文を書きます。
- **文脈限定の呼称は `context` に置きます。** 例：Chapter を `type:chapter` に置きます。組織全体のラベルにはしません。
- **全概念に、既定 locale の標準ラベルを用意します。** 利用者の言語にラベルがない場合は、既定 locale の**標準**ラベルが表示されます。組織のラベルは使われません（契約 §3「Lookup precedence」）。標準ラベルがない概念は `validate` が `no_standard_default_label` で警告します。
- **tenant pack の id は tenant id で始めます。** 例：`org.dna-sample.operation`。pack id を別の tenant や layer に移しません。
- **定義済みのフィールドだけを使います。** 概念・ラベル・alias の項目名を誤記すると（例：`contxt`）、そのエントリは無効になります。黙って組織全体のラベルとして扱われることはありません。

### 2. CI での検証

次のコマンドを CI で実行します。

- `term validate --config …`：エラーが 1 件でもあれば exit 1 で終了します。
- `term compat <旧> <新>`：概念キー・ID の互換性を検査します。

### 3. 表示解決（ローカル adapter）

**a) 同一プロセス（Python）**

`PYTHONPATH=<core>/src` を設定して、次を呼びます。

- `load_registry(config=…)`
- `reg.resolve(...)`
- `reg.format_message(...)`
- `render.html_text(...)`
- `audit_record(...)`

**b) 別プロセス**

`term resolve … --json` を使います。どの言語からでも呼べます。PHP の場合は、ビルド時にキャッシュ表を生成する方法と、resolver を移植してベクトル試験を通す方法があります。

Operation 側のコードは `TerminologyResolver` インターフェース（resolve / format / search / snapshot）に対して書きます。こうしておけば、後で実装を差し替えられます。

**利用側の規則**

- 保存・比較には概念キーまたは ID を使い、表示文字列は使いません。
- search は候補の提示用です。`ambiguous` のときは利用者に選ばせ、自動統合はしません。
- ラベルと message の各部分は、出力時に必ずエスケープします。
- 1 回の処理では、画面と通知で同じ resolver・同じ snapshot を使います。
- `missing` は設定不備として扱い、報告します。
- tenant 利用者に対する探索順は次のとおりです。まず利用者の言語で、業務文脈 → 組織全体 → 標準の順に探します（各段で `ja-JP` → `ja` の順）。見つからなければ、既定 locale の**標準**ラベルを使います。どれを表示したかは `source.phase`（`requested` / `default_locale`）、`source.pack`、`source.version` でわかります。
- プレーンテキスト出力（メール、プッシュ通知）では、すべての param を FSI … PDI で囲みます。これらは不可視の文字なので、削除しないでください。

### 4. 共通 Core への移行

1. 辞書ファイル、概念キー、ID はそのまま維持します。
2. adapter の実装を PHP 移植版またはサービスに差し替えます。差し替えの前に `test-vectors/` を通します。
3. 辞書を DB に移す場合は、同じ JSON 形式（版・hash を含む）で export できるようにします。
4. 管理画面での編集は、新しい版を作る方式にします。既存の版は上書きしません。

## Verification（確認）

正本の Verification 節にあるコマンドを実行し、次を確認します。

- `demo`：組織・locale を切り替えると表示が変わり、ID・キー・データ hash は変わらないこと
- `invariance`：`INVARIANT OK` が表示されること
- `vectors`：全件合格すること

## Recovery（復旧）

- **検証エラー**：`validate --json` が示す path を修正します。修正までの間、不正なエントリは実行時にスキップされ、フォールバックします。
- **表示不具合**：直前の版を pin して再読込します。ID とデータは影響を受けません。
- **`label_conflict`**：同順位の pack のどちらかを削除します。それまでの間は両方とも無視され、フォールバックします。
- **`unknown_entry_field`**：報告された path のフィールド名を直します。それまでの間、そのエントリは無視され、フォールバックします。
- **`pack_tenant_mismatch` / `pack_identity_changed`**：pack id を `<tenant>.<名前>` に直すか、紛れ込んだ版を取り除きます。それまでの間、該当 pack（`pack_identity_changed` の場合は全版）は使われず、標準ラベルにフォールバックします。
- **`concept_removed` / `concept_id_changed`**：概念を元に戻し、削除ではなく `deprecated` / `retired` と `replaced_by` で扱います。
