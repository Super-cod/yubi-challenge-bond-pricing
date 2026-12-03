# AI Assistance Audit Log (`T-003`, `T-1004`)

Running log of genuine AI-generated bugs detected by tests, linters, or compilers during development.

| Date | Tool | Task | What AI Produced | How Detected (Test / Review) | Root Cause | Fix |
|---|---|---|---|---|---|---|
| 2026-12-03 | Antigravity | T-203 | `TermSheet._validate_cross_fields` checked `frequency == 0 => coupon_rate == 0` but omitted `coupon_rate == 0 => frequency == 0`. | `tests/unit/test_models.py::test_invalid_termsheet_constraints[overrides8]` failed (`DID NOT RAISE ValidationError`). | One-way implication instead of `frequency == 0 <=> coupon_rate == 0`. | Added bidirectional check in `src/bondpx/models/termsheet.py`. |
| 2026-12-03 | Antigravity | T-304 | `_generate_backward` broke out of the loop when `prev <= limit` without appending `prev == limit`. | `tests/unit/test_schedule.py::test_regular_semiannual_and_zero_coupon` failed (`is_stub` was `True` for a regular 2Y bond). | Loop termination skipped the exact `issue_date` boundary, triggering the stub-residual branch. | Appended `prev` when `prev == limit` before breaking in `src/bondpx/schedule/generator.py`. |
| 2026-12-03 | Antigravity | T-403/405 | Imported `crate::codes::Bdc` in `calendar.rs`, `schedule.rs`, and `batch.rs` instead of generated `crate::codes::BDC`. | `cargo test` failed with `E0432: unresolved import crate::codes::Bdc`. | `scripts/gen_codes.py` preserves `BDC` acronym casing while hand-written Rust used `Bdc`. | Updated Rust modules to `crate::codes::BDC` and verified with `cargo test` + `test_codes_in_sync.py`. |
