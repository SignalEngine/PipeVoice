# Gates: PipeVoice Cloud free trial, app half v2.54.0 (spec/BUILD-app-trial.md)

OWNS: wisprlite/**, tests/**, ARCHITECTURE.md, vault/Features/**, GATES.md

Scope: the desktop app side of the no-card trial. Bound to the code tree, not to a commit id. The brain ticks them.

- [x] G1: start_trial is idempotent, makes no request, and a broken file counts as no trial
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "start_trial_twice or broken_trial_file or non_number_used or locked_file_raises or two_processes or fails_the_check" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G2: remove, clear, activate and sync leave trial.json untouched
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "licence_changes_and_word_sync" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G3: the paid key wins; a bad paid key never falls back to the trial; a paid 402 still says monthly limit
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "paid_key_wins or paid_402 or paid_session_never or voice_that_names" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G4: 200 saves used and cap; the cap ends the trial; trial 402 ends it and local redoes the audio
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "200_saves or without_good_numbers or trial_402 or other_trial_errors" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G5: 403 blocks trial clips for an hour; busy does not end the trial
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "403_blocks or busy_does_not" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G6: a limit between two parts sends the whole clip to local
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "limit_between_two_parts or ends_with_no_trial_file or two_part_clip" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G7: _trial_notices: end, 5-minute message, warm-up, no-ops
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "five_minute or end_moves or voice_that_used or local_model_warms or trial_notices_do_nothing or next_clip_does_not or undelivered_notice or end_of_the_trial or failed_warm_up" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G8: _fallback texts, and model_on_disk never downloads
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "fallback_texts or model_on_disk" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G9: screen 8 opens Settings once after the end
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "screen_8 or end_shown_waits" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G10: Welcome and Settings states, buttons, 720 px fit, unfinished_signup
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud_flow.py -k "first_screen_without or try_cloud_free_starts or ready_on_a_trial or subscribe_then or closing_after or active_trial_card or ended_trial_card or cannot_start or cards_fit or test_settings_" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G11: end to end, 20 s cap, three 10 s clips: cloud, cloud, local
  CHECK: bash -c 'set -o pipefail; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider tests/test_cloud.py -k "three_clips" 2>&1 | tail -1'
  EXPECT: passed
  EVIDENCE: 2026-12-20, brain run on this code: CHECK passed on 2090095; the full suite passed again after the last three fixes

- [x] G12: under a display, the full suite failure count is not above the base commit's (5519e29 under xvfb-run: 9 failed, 1062 passed)
  CHECK: log="$(git rev-parse --git-dir)/g12-suite.log"; run-limited xvfb-run -a python3 -m pytest -q -p no:cacheprovider -rf --ignore=tests/test_transcribe_deepgram_e2e.py > "$log" 2>&1; o=$(tail -1 "$log"); echo "$o"; n=$(echo "$o" | grep -oE '[0-9]+ failed' | cut -d' ' -f1); echo "$o" | grep -q ' passed' && ! echo "$o" | grep -qi error && [ "${n:-0}" -le 9 ] && echo BASELINE-OK
  EXPECT: BASELINE-OK
  EVIDENCE: 2026-12-20, brain run on this code: 9 failed, 1201 passed; the same 9 fail on the base commit

- [ ] G13: James, on Windows, starts the trial from the first screen and dictates (not run: the builder has no Windows PC)
  EVIDENCE: pending

ABANDON: G13 NOT RUN. Handoff to James. This is not a pass.
