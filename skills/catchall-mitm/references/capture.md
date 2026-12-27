# Live observation

Check `status` first. If recording is paused, new traffic may be absent. The standalone launcher lacks full TLS/QUIC connection summaries. Silence alone cannot establish whether the phone is connected.

## Select an observation window

- For an upcoming action, obtain `data.mark` from `./catchall capture mark` before the user acts. Use `--after "$mark"` to exclude older records without clearing them.
- For a past action, use `--since` and optionally `--until`. Use fixed ISO 8601 times for a reproducible window. Relative times are recomputed on each invocation.
- For a known target, use `./catchall flows wait --after "$mark" --type http --host "$host" --timeout 30`. The default waits for completion or failure. Add `--until-state seen --pending` to observe a paused request. A wait returns one match. Query the same window for additional results.

## Service and recording changes

Apply the [write checks](commands.md) first.

- Start only when authorized. Run `./catchall start --confirm` in a retained foreground terminal with one `--allow` per authorized grant. After the first successful JSON line, verify the mode and permissions with `status` in another terminal. Leave an existing instance intact.
- With `capture` permission, `capture pause` and `capture resume` affect all windows. Verify `data.recording`. Forwarding and blocking continue while paused. Existing breakpoints remain pending.
- For `capture clear` or `stop`, warn about unsaved records and verify the exact target. Use the matching grant and current `data.session_id` with `--session`. Clearing removes all live records and events, even those hidden by filters. Resolve pending records with the user first. Verify a fresh session ID after clear or launcher exit after stop.
