# CodeRabbit reviews

We use the [CodeRabbit CLI](https://docs.coderabbit.ai/) as an extra review pass
on bigger batches. It is advisory: every finding is verified before it is acted
on, and it never replaces the test suite.

## Commands

```bash
# review the working tree (staged, unstaged and untracked)
coderabbit review --uncommitted --include-untracked

# review what was committed since a known-good point
coderabbit review --committed --base-commit <sha>
```

It uses the free CLI allowance, so run it sparingly: once per meaningful
batch or before a major release, not per commit and not between every
release. Small targeted fixes after a review do not need a re-review.

## Triage policy

1. Reproduce or verify each finding in the code or with a test.
2. If it is real: write a failing test, apply the smallest fix, run the full suite.
3. If it is wrong: say why (evidence), do not change the code.
4. Never apply a suggestion blindly, especially ones that change behaviour.

## History

| Date | Range | Outcome |
|---|---|---|
| 2026-12-15 | 1.27.0 batch (1cdb635..HEAD) | 3 runs (8+3+2 findings; sampling varies per run, first run's output was tail-truncated). Verified real and fixed: macos-14 image retired → macos-15; set_block_language no-op skipped the `out=` destination; duplicate language bookmark names across separate inserts; theme font precedence over direct fonts; MD edit-mode language applied to the wrong of two adjacent fences; fence rewrite corrupting non-UTF-8 (Latin-1) files via lossy decode (major); fence write losing mode/symlink. Each fix landed test-first |
| 2026-12-05 | Round 8 batch | 13 findings, all triaged and fixed |
| 2026-12-13 | 1.24.0 batch (94cb71d..64e5e35) | 5 findings (3 major: MD span endpoint after comment-skip, suffix-run truncation in _rewrite_runs_text, duplicate sectPr; transactional commit with draft retention), all verified real and fixed |
| 2026-12-13 | 1.23.0 batch (94cb71d..64e5e35) | 3 findings (1 major: duplicate bookmark/drawing identities; redo preserved on rejected move; caret after move/duplication), all verified real and fixed |
| 2026-12-13 | 1.22.0 batch (0116f9d..cad1f21) | 12 findings (2 major schema: tblW order, svgBlip parent; section width, rels registration, pageBreakBefore val/section type, code-path badges, caption gaps, manual-mark invalidation), all verified and fixed |
| 2026-12-13 | navigation batch (dfd2a0f..3ea631b) | 4 findings (1 major: popup auto-jump cancelled block replacement; folded-result reveal; caret on shortcut jumps; code-match line bound), all verified real and fixed |
| 2026-12-13 | refactor/flaky batch (6657758..91d7f59) | 1 minor finding (nested-blockquote fence depth), verified real and fixed |
| 2026-12-13 | 1.20.0 batch (a33b24c..0ecf02f) | 4 minor findings, all verified real and fixed (zh placeholder order, preview relanguage rebuild, ambiguous button labels, heading zoom tags) |
| 2026-12-11 | preview/label batch (uncommitted) | 2 minor findings fixed (Auto toggle, clipped Close button); 1 unverified finding about `AGENTS.md` refuted (it stays untracked and local) |

The second review covered the working tree *before* the follow-up commit, so it
is not automatically "caught up" with later commits. Run the `--committed`
command when a fresh pass over the final range is needed.
