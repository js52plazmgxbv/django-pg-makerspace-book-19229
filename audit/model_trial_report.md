# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1-badge-gate | gpt-6.3-astra | 19404 / 1110 | 27.044 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2-cooldown-slots | gpt-6.3-astra | 20494 / 93 | 8.836 s | edited 0 file(s) |
| 3 | blind_model_attempt_m3-lockout-refunds | gpt-6.3-astra | 19524 / 51 | 5.858 s | edited 0 file(s) |
| 4 | blind_model_attempt_m4-materials-and-catalog | gpt-6.3-astra | 18747 / 61 | 5.629 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 215.288 s | exit 1; Found 37 test(s). / System check identified no issues (0 silenced). |

## Calibration Summary

- Total API-metered tokens consumed: `78169` input tokens, `1315` output tokens.
- Distinct files modified autonomously by the blind model: `1` (`workspace/makerspace/bookings.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`1101` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Found 37 test(s). | System check identified no issues (0 silenced).`).
