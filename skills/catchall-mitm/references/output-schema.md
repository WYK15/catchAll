# Reading CLI results

A successful query returns `{"ok":true,"data":...}`. A failed query returns `ok: false` with `error.code` and `error.message`. Use the [recovery table](troubleshooting.md) for the next action. Paths below are relative to `data`.

| Result | Fields and interpretation |
| --- | --- |
| Status | `mode`, `recording`, `connection_summaries`, `permissions` and `traffic_hosts` describe this instance. `counts` summarizes the stored records. |
| Session info or summary | `total` includes connections. Use `types.http` for HTTP records. `first` and `last` are record start times. |
| List or search | `items` is a page. Pass `next_cursor` as `--cursor` until null. Live results may change during pagination. |
| Flow | `id` identifies a record in this source. `pending` indicates interception. `complete` alone does not imply HTTP success. `start` is Unix time in seconds. HTTP `duration_ms` measures request start to response end when available. |
| Connection | `host`, `ip`, `port`, `visibility` and `bytes` can describe a connection carrying several requests. Connection bytes and response bytes measure different things. |
| Endpoint | `count`, `status_codes`, `errors`, `avg_duration_ms` and `sample_flow_ids` refer to the group. Records without measured durations are excluded from the average. |
| Comparison | `before` and `after` at the top summarize each capture. In `items`, check `change` and each side's endpoint statistics. A missing side is null. |

## Coverage

Detail keys such as `response.body` are literal keys. `unavailable` maps fields to `BODY_UNAVAILABLE`. Unsupported formats, absent messages or bodies above the 1 MiB processing limit can cause this. `truncated` identifies clipped fields, which can be strings even for JSON input. Search `skipped_fields` counts unavailable fields encountered while scanning. Redacted values, unavailable content and actual empty strings have different meanings.
