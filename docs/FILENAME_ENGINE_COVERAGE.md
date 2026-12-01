# Filename Engine Coverage Audit

## Scope and evidence

This audit covers the pure parser, evaluator, extension resolver, and filename
component validator at commit `50a97a929130c5a6502ac9fc751d9f15700b79bb`.
The checkout was clean on `main` and matched `origin/main`. Windows CI run
[#14](https://github.com/hectordoesgorug/TidyFiles/actions/runs/45350946433)
passed its Windows-latest setup, install, lint, and test steps for the same
commit. [Local verification and later integration](PROGRESS.md)

At the audited baseline, the GUI had no collection, preview, or processing
controls. The engine accepts immutable per-file metadata and returns per-file
results. Destination planning and filesystem operations are separate from
filename evaluation.

## Token coverage

All 20 supported token kinds are present in `filename_format.TokenKind`, parsed
by `parse_format`, and handled in `evaluate_format`.

| Token(s) | Evaluation behavior | Supporting tests |
| --- | --- | --- |
| `<Name>`, `<Ext>` | Original stem; source or conversion-output extension by terminal context | `test_evaluates_supported_tokens`; `test_ext_token_uses_source_when_embedded_and_output_when_terminal` |
| `<DirName>`, `<SubDirName>` | Supplied per-file import-root and immediate-parent names | `test_directory_names_and_physical_counts_use_each_files_context`; `test_directory_tokens_cover_files_in_import_root_and_nested_parent` |
| `<NumFiles>`, `<NumDirs>`, `<NumItems>` | Supplied physical counts and active batch size | `test_directory_names_and_physical_counts_use_each_files_context`; `test_unavailable_metadata_only_fails_when_a_token_needs_it` |
| `<IncNr>`, `<IncNrDir>`, `<DecrNr>` | Global/per-parent positions, independent starts, range-aware padding | `test_numeric_sequences_use_two_digit_minimum_and_shared_occurrence_widths`; `test_directory_sequence_width_is_shared_within_but_not_between_parents`; `test_default_and_custom_decrementing_sequences_cross_zero` |
| `<IncAlpha>` | Zero-based spreadsheet-style lowercase sequence | `test_alphabetic_sequence_rollover`; `test_repeated_alpha_starts_and_mixed_numeric_families_are_independent` |
| `<Word>`, `<Word:n>` | One-based whitespace word from current working stem | `test_evaluates_supported_tokens`; `test_chained_manipulations_and_extraction_use_evolving_stem` |
| `<Substr>`, `<RSubstr>` | First/last five characters of current working stem | `test_evaluates_supported_tokens`; `test_chained_manipulations_and_extraction_use_evolving_stem` |
| `<RemoveL:n>`, `<RemoveR:n>` | Remove from evolving stem; zero is a no-op | `test_evaluates_supported_tokens`; evaluator position-error cases |
| `<MoveX:Y>` | Insert removed prefix after Y characters of remainder | `test_evaluates_supported_tokens`; evaluator position-error cases |
| `<RepS:n,string>`, `<RepM:x,n,string>` | One-based replacement; zero-length `RepM` inserts; empty replacement removes | `test_evaluates_supported_tokens`; parser comma/empty-argument cases |
| `<InsX:string>` | Insert after X characters; empty text is a no-op | `test_evaluates_supported_tokens`; parser comma/empty-argument cases |

`<Word>` and the substring tokens read the current working stem. `<Name>`
always reads the original stem. Parser
tests cover all token forms, strict malformed and unknown tokens, offsets,
literal spans, immutability, and comma-preserving final string arguments.

## Engine requirements

This table records verification at the M1 baseline. It separates pure engine
coverage from the collection, GUI, Repacker, and filesystem integration that
was outside the audit.

| Requirement | Status at M1 | Implementation and evidence | Integration outside the audit |
| --- | --- | --- | --- |
| Global batch order | Engine only | `evaluate_batch` uses the supplied order for global indexes. The reorder and removal test covers a reduced snapshot. | Default and selected sorting and displayed collection order. |
| Manual order | Engine only | Batch indexes follow the sequence passed to the evaluator. | Manual reorder controls, stable multi-selection, and live preview. |
| Directory context | Engine only | Immutable context carries per-file `import_root_name` and `parent_name`. Tests use different roots and nested parents. | Import-root retention and Add Files fallback. |
| Directory counts | Engine only | Count tokens consume supplied per-file counts. `<NumItems>` uses batch size. Missing counts fail only when referenced. | Physical enumeration, cache invalidation, and preflight refresh. |
| Chained operations | Verified | Manipulation and extraction use the evolving stem in source order. Chained-token tests cover order. | — |
| Original name | Verified | `<Name>` reads `original_stem`. Tests cover it after working-stem mutations. | — |
| Alphabetic sequence | Verified | `_alpha` implements bijective lowercase numbering, including rollover and custom starts. | — |
| Numeric width | Verified | Width covers the largest absolute generated value separately for each parent group. | Effective collection order. |
| Word extraction | Verified | `<Word>` uses one-based whitespace indexes on the working stem and reports out-of-range errors. | — |
| Zero removal | Verified | Left and right zero removals preserve the current stem. | — |
| Filename components | Engine only | `filename_validation.py` substitutes prohibited characters and rejects invalid components, reserved names, controls, trailing ASCII spaces or periods, and components exceeding the UTF-16 limit. | Target-volume limits, complete paths, collisions, and pre-mutation checks. |
| Extension resolution | Engine only | The resolver preserves the source suffix or uses a supplied conversion target. Literal suffix matching is case-insensitive. | Repacker target selection, preview and execution agreement, and conversion transactions. |
| Decrementing values | Verified | Values cross zero. Signs appear outside zero padding. | — |
| Manipulation ranges | Verified | The evaluator checks positions and counts when applying each token. Failures retain token offsets. | Desktop presentation of diagnostics. |
| Repeated sequences | Verified | Numeric occurrences retain independent starts and share family width. Alphabetic starts remain independent. | Finalized collection order. |
| Parse diagnostics | Verified | The parser checks the complete expression and retains the original string, reason, offset, and optional token on failure. Tests cover delimiters, arguments, unknown tokens, whitespace, and Unicode. | Desktop presentation of diagnostics. |
| Empty formats | Engine only | The parser permits empty input. Rename batch evaluation rejects an empty format. | Apply this gate to Bulk Rename and combined Rename + Repack. |
| Batch validity | Engine only | Any per-file evaluation, extension, or validation failure makes `BatchEvaluationResult.is_valid` false and retains per-file diagnostics. | Process-button gating and the separate collision-only partial processing path. |
| Embedded and terminal extensions | Verified | Embedded `<Ext>` uses the source suffix. Terminal `.<Ext>` uses the conversion target. Tests mix sources and targets. | Actual media conversion. |
| Move and replacement | Verified | Tests cover Move, zero-length `RepM`, empty replacements, and strict ranges. | — |
| Sequence padding | Verified | Tests cover the two-digit minimum, range expansion, signs, repeated starts, and per-parent widths. | Effective collection order. |
| Literal suffixes | Verified | The resolver matches terminal literal suffixes case-insensitively. Unmatched and token-generated suffix text stays in the stem. | — |
| Unicode preservation | Verified | Validation substitutes only the nine prohibited characters. Tests preserve composed, decomposed, and supplementary sequences. | Target-volume compatibility. |
| Reserved names | Verified | Basename checks include case and suffix variants and COM/LPT superscript digits. | Filesystem-level alias behavior and preflight revalidation. |

### Parse diagnostics retain the full expression

At the M1-D audit on `50a97a929130c5a6502ac9fc751d9f15700b79bb`,
`parse_format("prefix>suffix")` raised
`FilenameFormatParseError("Unmatched closing delimiter '>' at offset 6")` with
`position == 6`, `token is None`, and no `expression` attribute. The parser
identified the offending character but did not retain the complete input.

The M1 fix stores the exact supplied string in
`FilenameFormatParseError.expression` on every string-input parse failure.
For non-string input it remains `None`, with the existing input-type reason
and offset.
Regression tests assert complete expressions through both direct parser errors
and errors raised by token-parsing helpers.

## Pipeline, legacy parity, and boundaries

The logical pipeline is represented across parser, immutable context, batch
index/width derivation, token evaluation, extension resolution, and component
validation. Raw expression value, extension-resolved candidate, and validated
name remain separate. Batch iteration preserves input order, derives indexes
without mutating caller contexts, and returns deterministic per-file errors.

Batch setup and evaluation are linear in file count for ordinary expressions;
per-directory width calculation is proportional to numeric-token occurrences
and distinct parent groups.

The filename engine parses complete expressions, preserves the original value
of `<Name>`, and reports invalid positions. Zero-length right removal preserves
the stem. Alphabetic numbering uses bijective rollover, and terminal `<Ext>`
uses the output context. Destination collisions require separate review.

The validator checks one sanitized filename component. It does not validate a
complete path, discover target-volume limits, or check destination identity,
case sensitivity, and collisions. Collection services provide ordering,
import context, and physical counts. Preflight handles filesystem checks.
[Filename engine and destination planning](ARCHITECTURE.md)

## Test coverage added for this audit

- Interleaved parent-group numeric sequences with different widths.
- Batch evaluation when unreferenced physical counts are unavailable.
- One batch containing an evaluation error, a filename-validation error, and a
  valid row, confirming the batch gate and per-stage diagnostics.

All test data is synthetic. Windows CI and local Windows tests do not prove
compatibility with every destination volume or filesystem configuration.

## Audit outcome

The parse-diagnostic regression cases passed after the fix. The audit
identified no other outstanding pure-engine issues. Later integration and
verification are recorded separately. [Project progress](PROGRESS.md)
