# Runtime and error recovery

## Before JSON is available

The skill directory contains instructions. Locate the catchAll checkout and its executable first. The launcher resolves the locked dependencies with uv. A read-only task can use the same CLI without creating an environment.

1. Use a trusted environment with this checkout installed. Verify its Python and dependencies against `pyproject.toml` and `uv.lock`. For a read-only task, reuse the existing interpreter without syncing dependencies.
2. With that interpreter as `py`, run `"$py" -B -m catchall` followed by the original arguments. If the live status check fails, run doctor. Omit the state directory option for the default instance.

```sh
"$py" -B -m catchall status --state-dir "$state"
"$py" -B -m catchall doctor --state-dir "$state"
```

3. Base availability and permission claims on the returned JSON. Filesystem checks alone leave service status unverified. If no trusted matching environment is available, report the missing dependency or permission. Keep the original capture intact.

## After a CLI error

| Code | Next check |
| --- | --- |
| `SERVICE_NOT_RUNNING`, `START_FAILED` | Check the chosen state directory, `doctor` and launcher result. Keep other instances running. |
| `UNSUPPORTED_CAPABILITY` | Check the launch mode. Standalone mode lacks full recording controls and rule management. |
| `INVALID_SESSION_FILE` | Verify the intended local path, readability and whether the export completed. |
| `FLOW_NOT_FOUND`, `FLOW_STATE` | Re-list the same source. Confirm the ID and current breakpoint stage. |
| `CONTENT_ENCRYPTED` | Report connection metadata. Look for a separate HTTP record within scope. |
| `MARK_EXPIRED` | Establish a fresh observation window. Reject stale session IDs for destructive actions. |
| `WAIT_TIMEOUT` | Report the time window and filter. Check recording status and pending requests. |
| `CONFIRM_REQUIRED`, `PERMISSION_DENIED` | Check consent, grants, exact host and socket permissions. Preserve access boundaries. |
| `VERSION_CONFLICT`, `RULE_REJECTED` | Re-read the group, check manual interception and validate the user's intended scope. |
| `FILE_EXISTS`, `SAVE_FAILED` | Check the destination and use a fresh authorized basename. Keep existing captures. |
| `RESULT_UNKNOWN`, `SERVICE_TIMEOUT`, `AUDIT_FAILED` | A write may have happened. Check the affected state and report any uncertainty. Avoid duplicate submissions. |
| `INVALID_ARGUMENT`, `INVALID_DATA` | Check leaf command help and source format. Report the failing operation without exposing private values. |
