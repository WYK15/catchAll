# Saved sessions

Use `session info` to check the scope of a file. For saved data, relative time filters refer to the current time, even if the capture is old. Start without a time filter unless the user supplied one.

## Compare

1. Confirm the baseline and later file. Inspect both summaries if recording windows or traffic volume differ. Keep filters identical.
2. Page through `session compare` results. An endpoint groups HTTP requests by scheme, host, port, method and redacted path. Query values and body content are outside the grouping key. Repeated calls can have different inputs.
3. Verify changed groups with `flows list --file` on each side. Compare counts, status distributions, response bytes and average measured duration. Inspect individual IDs before attributing a change to failures. Sample IDs cover at most three records per group.
4. Report added and removed endpoints as differences between the observed captures. Unchanged aggregates leave payload equality unresolved. See [comparison example](../examples/compare-sessions.md).

## Save a live selection

Apply the [write checks](commands.md) with the `save` grant. Confirm scope and destination because the native file contains unredacted traffic. Use `session save NAME.mitm` with a fresh basename and the authorized filters. Resolve `data.file` against the desk state directory. Read back with `session info` and compare `data.total` with the returned `data.count`. Report zero matches explicitly. Keep raw captures local.
