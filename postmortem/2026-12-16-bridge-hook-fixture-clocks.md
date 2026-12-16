# Bridge hook fixture clocks on Windows

## Evidence and impact

The Claude/Grok Windows job in [run 49722103682](https://github.com/nowledge-co/community/actions/runs/49722103682/job/153167874978), attempt 1, tested source `4f9fac333e25808e7df3d08d020451bede2c52c6`. Its shared hook suite ran 113 cases with two failures and six skips. No unchanged rerun was dispatched.

- `test_busy_claim_preserves_previously_claimed_hints` received the second reply but not the identity hint expected in that same call.
- `test_configured_launchers_keep_identity_native_and_model_events_network_free` exceeded its one-second process timeout before completing the configured Windows/Python launcher. The separate `py -3` control also exceeded one second; direct Python controls succeeded.

The failures block source CI qualification. They do not establish lost production mail, a network request, a broken Space binding or a changed runtime hook deadline.

## Cause and corrective boundary

The busy-claim test mixed a functional SQLite failure oracle with the handler's real 150ms scan budget. A reply-only result is permitted once that budget expires; filesystem and scheduler delay can therefore make the identity assertion nondeterministic. Freeze the monotonic clock only in that functional test, retaining all original reply and identity assertions. A separate deterministic budget case advances beyond 150ms, verifies no identity hint, then verifies the unchanged pending state can produce its hint at the next boundary.

The process test's one-second bound included OS process creation and Python startup. It was stricter than the configured five-second host hook deadline. Use the existing host deadline for the Windows fixture while retaining one second on POSIX. Do not change the handler's 150ms budget, production launchers or host timeouts. Preserve exact response/native-argument and no-CLI-execution assertions. Make the Windows sentinel an executable `.cmd`, and qualify its marker and exit code before asserting that real hooks never invoke it. Retain process-tree termination and reaping on timeout.

## Reproduction and verification

CI runs `python -m unittest discover -s shared/hooks/tests -v` on native Windows. Focused cases are in `shared/hooks/tests/test_bridge_notice_cache.py`; select them with unittest `-k`.

The new elapsed-budget guard passed before fixture repair, providing preservation evidence rather than an invented business RED. Focused busy-claim and configured-launcher checks run locally on POSIX; native Windows remains a separate CI gate. The original failed attempt stays visible beside the changed-source result in the PR. No claim is made that local checks reproduce Windows startup timing.

Friction source: repository. The related task is [issue 770](https://github.com/nowledge-co/community/issues/770). The parent project's Frog tool cannot capture a Community entry because this checkout has no `.agents/friction-log` configuration. No logger was bootstrapped and no duplicate issue was filed in another repository. This record and the issue retain the evidence instead.

Close the CI follow-up only after the changed source passes the same native Windows shared-hook job with its original behavioral assertions and the explicit budget guard intact. Installed-host/model-visible acceptance is separate.
