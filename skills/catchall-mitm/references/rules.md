# Rules and individual requests

Apply the [write checks](commands.md) before changing traffic or persistent settings. Read-only rule lists need the full desk.

## Choose the group

- SSL uses host matching by default. Exclusions win. A policy change can reconnect affected clients. A matching rule alone does not prove that HTTP content is available.
- Block List applies before form breakpoints. The drop or 403 mode affects the entire group. An opaque connection can only be dropped.
- Breakpoints can pause a request, a response or both. Check the rule scope before writing. Empty fields can broaden the match.

## Rule changes

1. Run `./catchall ssl list`, `./catchall block list` or `./catchall breakpoints list` for the authorized group. Check the group switch, intended rule and its one-based index. SSL and blocking changes may interrupt connections.
2. Pass the exact `data.version` as `--version`. For a single rule include `--index` on update, remove, enable or disable. Omitting it on enable or disable affects the whole group. Preserve hidden query values by omitting unchanged fields.
3. On `VERSION_CONFLICT`, re-read the group and reassess the target. A manual intercept can also prevent updates. After success, list again and verify both the rule and group state before reporting whether it is active.

## One HTTP flow

Require `traffic` permission and an exact match between the authorized host, `data.traffic_hosts` and the flow's host. Use `flows get` to verify the ID and state. Pass the exact host with `--host`.

- **Edit** — Use `flows edit` with `--stage request --body-stdin` for a paused request. Supply the authorized UTF-8 replacement via stdin, up to 8192 bytes. Verify it remains pending. Release is a separate action.
- **Release** — Use `flows resume` with the current `--stage request` or `--stage response`. Verify that stage was released. A response breakpoint can pause the same flow again.
- **Replay** — Confirm the user intends another real submission. Check that recording is on and the original has finished. After `flows replay`, look up `data.replay_id`. Report the new status or error, or state that completion is still pending.
