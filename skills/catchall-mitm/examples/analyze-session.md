# Offline failures and latency

Question — Which HTTP calls in a saved capture failed or took more than half a second?

Use the authorized file path as `file`. These commands work with the desk stopped.

```sh
./catchall session info "$file"
./catchall flows list --file "$file" --type http --fields id,method,host,path,status,error,duration_ms
```

Suppose the complete result contains three synthetic rows.

| ID | Path | Status | Duration |
| --- | --- | --- | --- |
| A | /catalog | 200 | 500 ms |
| B | /catalog | 502 | 910 ms |
| C | /images | 200 | 640 ms |

Report one failure (B), two slow calls (B and C) and two distinct affected records. A equals the threshold. B meets both conditions. A 502 is evidence of a failed response, not proof of the underlying cause.
