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

Bootstrap / design. 実装言語・配布方法・永続化方式は未決定。

## Work order

起動・再開・作業完了時にGitHub mainの [Work Order Index](docs/work-orders/index.md) と関連Issue・コメントを確認する。受領・成果・検証・阻害事項をIssueに報告する。担当割当・承認境界を守り、既存の変更を保全する。登録は自動起動や配備の許可を意味しない。
