# Terminology Core

Concept and terminology management — 意味を固定し、呼称を可変にする。

## Purpose

業務システムの不変な概念識別子と、人間が使用する組織・業務・文化・言語固有の呼称を分離する独立共通基盤。翻訳辞書、タグ分類、業務ロジック、認証基盤とは責務を分ける。

## Domain

- Concept: 安定ID、名前空間付きkey、意味の定義。
- Term / Label: 言語・文脈・用途に応じた用語、表示名。
- Alias: 別称・略称・旧称。検索候補であり識別子ではない。
- Context / Scope: 組織、テナント、業務モジュール、対象型等。
- Locale: 言語・地域。表記・文法の違いを許容する。
- Resolver: 概念キーと文脈から決定的に表示名を解決し、出所・版・fallbackを返す。

同一概念の呼称変更は、データID、参照、権限、状態遷移、業務意味を変更しない。異なる意味は別概念として扱う。単語の文字列置換ではなく、表示単位（名詞・動作・メッセージ等）の契約を明示する。

## Boundary

Coreは特定の業務、BNI、UI、DB、フレームワーク、認証サービス、翻訳エンジンから独立する。永続化・管理画面・認可・通知テンプレート・外部サービスはadapter/consumerの責務とする。外部から渡すscopeの認可はconsumer側で保証し、Coreはscope混線を防ぐ。公開契約は特定言語の実装と分離して設計する。

DNA Operationを最初の利用候補とするが、DNA固有辞書はOperationに置く。Member-Manager等のlocale/schema/format policy、DAM、既存i18nとの重複は調査し、既存システムの変更を前提にしない。

## Status

MVP / contract `terminology-core/1` (draft). 言語非依存の契約＋テストベクトルと、Python標準ライブラリのみの参照実装・CLIを提供。永続化・管理画面・認可・HTTPサービス・PHP移植は未実装（[選定理由](docs/decisions/2026-12-14-reference-implementation-decision.md)）。

## Documents

| | |
|---|---|
| 基本仕様（用語モデル・解決アルゴリズム・安全性・版/監査・既存基盤との差分） | [docs/spec/terminology-core-spec.md](docs/spec/terminology-core-spec.md) |
| 公開契約（データ形式・API・エラーコード・CLI・テストベクトル形式） | [docs/contracts/terminology-core-public-contract-spec.md](docs/contracts/terminology-core-public-contract-spec.md) / [dictionary.schema.json](docs/contracts/dictionary.schema.json) |
| 実装方式の比較・選定、Prime Kit 採用判断 | [docs/decisions/2026-12-14-reference-implementation-decision.md](docs/decisions/2026-12-14-reference-implementation-decision.md) |
| テスト計画 | [docs/quality/terminology-core-test-plan.md](docs/quality/terminology-core-test-plan.md) |
| Operation 接続手順 | [docs/guides/operation-integration-runbook.md](docs/guides/operation-integration-runbook.md)（[日本語](translations/ja-JP/docs/guides/operation-integration-runbook.md)） |

## Quick start（クリーンcloneから。Python 3.10+ のみ、インストール不要）

```sh
git clone https://github.com/Period-Labs/Terminology-Core.git && cd Terminology-Core

python3 bin/term validate                       # サンプル辞書の検証（VALID）
python3 bin/term vectors                        # 言語非依存テストベクトル（全件 pass）
python3 -m unittest discover -s tests -v        # 自動テスト
```

### 呼称解決（組織・locale・context）

```sh
python3 bin/term resolve operation.assignment.commitment --locale ja                          # 担当引受（標準）
python3 bin/term resolve operation.assignment.commitment --tenant org.dna-sample --locale ja  # コミットメント（DNAサンプル v1.1.0）
python3 bin/term resolve operation.assignment.commitment --tenant org.harbor-sample --locale en   # Pledge（架空組織）
python3 bin/term resolve operation.org.community --tenant org.dna-sample --locale ja --context type:chapter  # チャプター
python3 bin/term resolve operation.org.community --tenant org.dna-sample --locale ja                         # コミュニティ（文脈外は標準）
python3 bin/term resolve operation.training.participant --tenant org.dna-sample --locale ja --context operation.training  # 受講者（業務別 > 組織別）
python3 bin/term resolve operation.action.commit --tenant org.dna-sample --locale ja           # コミットする（操作は独立した表示単位）
python3 bin/term resolve operation.training.session --locale en --form plural --count 3       # Sessions
python3 bin/term resolve operation.assignment.commitment --tenant org.dna-sample --locale fr  # 既定locale(ja)の標準表示「担当引受」へfallback
python3 bin/term resolve operation.assignment.commitment --tenant org.dna-sample --locale ja --json   # 出所・版・snapshotを含む契約JSON
```

解決順序（契約 §3「Lookup precedence」）: 利用者の言語で「業務別 > 組織別 > 標準」を探します（各段で `ja-JP` → `ja`）。見つからなければ既定 locale の**標準表示**を使います。組織のラベルを既定 locale で流用することはなく、他テナントは参照しません。どの段で解決したかは `source.phase` / `source.pack` / `source.version` に出ます。

### Alias 検索（同名異義は統合しない）

```sh
python3 bin/term search コミット --tenant org.dna-sample --locale ja   # action.commit と assignment.commitment の2候補
python3 bin/term search コミット --tenant org.harbor-sample            # 0件（他テナントの別称は見えない）
python3 bin/term search session --locale en                           # chapter.meeting と training.session
```

### 辞書切替前後の ID 不変性

```sh
# 同一組織の辞書版を切替（コミット -> コミットメント）
python3 bin/term invariance --tenant org.dna-sample --locale ja \
  --pin-before org.dna-sample.operation=1.0.0 --pin-after org.dna-sample.operation=1.1.0
# 組織・言語を切替
python3 bin/term invariance --tenant org.dna-sample --locale ja --tenant-after org.harbor-sample --locale-after en
```

`INVARIANT OK`：表示ラベルのみ変わり、概念ID・割当ID・役割/状態キー・サンプルデータのSHA-256は同一。

### サンプル画面と通知（同一resolver）

```sh
python3 bin/term demo --tenant org.dna-sample --locale ja --context operation.training
python3 bin/term demo --locale ja                               # 標準語彙・同一データ
python3 bin/term demo --tenant org.harbor-sample --locale en    # 架空の別組織・英語
python3 bin/term format operation.message.commitment_confirmed --tenant org.harbor-sample --locale ar \
  --param actor=Sample --param role=الميسّر --param session=ورشة   # RTL、パラメータは分離・エスケープ
```

## Layout

```
src/terminology_core/   参照実装（標準ライブラリのみ）
bin/term                CLI ランチャー
docs/                   仕様・契約・決定記録・テスト計画・接続手順（PDM形式）
examples/               説明用の概念・標準辞書・DNAサンプル辞書(v1.0.0/v1.1.0)・架空組織辞書・サンプルデータ
test-vectors/           言語非依存テストベクトルと負例フィクスチャ
tests/                  unittest
```

examples の辞書・データはすべて説明用の架空値で、実データ・秘匿値は含まない。実際のDNA辞書の正本はOperation側。

## Work order

起動・再開・作業完了時にGitHub mainの [Work Order Index](docs/work-orders/index.md) と関連Issue・コメントを確認する。受領・成果・検証・阻害事項をIssueに報告する。担当割当・承認境界を守り、既存の変更を保全する。登録は自動起動や配備の許可を意味しない。
