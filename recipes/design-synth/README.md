# Parallel Design-It-Twice Selector & Cross-Test Oracle (`design-synth`)

Drop-in, stdlib-only model-first orchestrator for high-stakes Rust crates and complex stateful/concurrent subsystems.

Given two independent, green implementations (`branch_a` and `branch_b`) built against the same Session 0 public API (for example, a standard `S1 + mech-critic` branch and an impl-first branch tested cold via [whitebox-test-author.md](../../skills/rust-coder/references/whitebox-test-author.md)):

1. Mechanically cross-tests `branch_b/tests/` on `branch_a` and `branch_a/tests/` on `branch_b` in isolated temporary copies (zero tokens).
2. Launches a cold read-only selector agent ([design-synthesizer.md](../../skills/rust-coder/references/design-synthesizer.md)) that reads both trees and `cross_tests.json` directly, enforces read-only integrity via SHA-256 digests, and outputs a validated JSON synthesis plan (`winner`, `do_not_import`, `<= 3` surgical `transfers`, and `cross_test_triage`).

## Usage

```bash
python3 recipes/design-synth/design_synth.py \
  /path/to/branch_a /path/to/branch_b [CRATE_SUBDIR] \
  --contract SPEC.md [--package my-crate] --output /tmp/SYNTHESIS_PLAN.json
```

Apply the resulting plan inside the winning branch under the Refutation Bar, run [mutants-triage](../mutants-triage/README.md), and finish with [revise](../revise/README.md).
