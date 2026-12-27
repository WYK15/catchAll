# Command selection

Run the smallest query that answers the question. Use the specific command's `--help` for flags, for example `./catchall flows list --help`. Place options after the subcommand. The CLI emits JSON by default.

| Question | Start with | Check |
| --- | --- | --- |
| Is the runtime available? | `doctor` | Offline support and live availability are separate. |
| What was recorded? | `analyze summary`, then `analyze hosts` | Hosts can include both connection and HTTP rows. |
| Which HTTP endpoints changed? | `session compare` | Preserve baseline order. |
| Which request explains a result? | `flows list`, then `flows get` | Keep the file or live scope consistent. |
| Was there only encrypted traffic? | `connections list` and `flows list --type http` | A single connection can carry several HTTP requests. |
| Is a request paused? | `flows pending` | A recording pause and a flow breakpoint are independent. |

## Before a write

1. Confirm the user authorized the specific effect and scope. For an existing instance, check `status` in the intended state directory. The operation must be present in `data.permissions`. If absent, preserve the instance and report the missing grant.
2. Inspect current versions, IDs or host restrictions required by the operation. Use `--confirm` only for the authorized write. Launch grants apply to all clients of this local instance.
3. Read back the affected state. If the result is uncertain, use [recovery checks](troubleshooting.md) before taking any further action. Never automatically retry a replay.
