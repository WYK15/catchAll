# Developing catchAll

For module boundaries and shared data paths, see [architecture](docs/architecture.md). For environment setup or local test commands, see [development](docs/development.md).

## Preserve the two launch modes

- Keep the full desk and standalone launcher working independently. The full desk adds connection summaries, persistent rules and recording controls. Check capability differences before sharing behavior across modes.
- Keep the pairing server and capture engine in one Python event loop. For `catchall start`, emit one startup JSON reply after the listeners are ready. Send diagnostics to stderr.
- Keep CLI stdout machine-readable. Preserve error codes and nonzero exits on failures. Offline file queries must work with the desk stopped and leave the live session untouched.

## Keep capture behavior consistent

- Route web and CLI rule edits through the same validation, version checks and persistence. Verify that a stale editor cannot overwrite another client's change.
- Pausing recording keeps traffic forwarding and blocking active. Existing breakpoints stay pending. A TLS or QUIC connection can carry multiple requests. Keep connection counts separate from HTTP counts and distinguish missing content from empty content.
- Apply control permissions in the engine. Keep new writes opt-in. Keep pairing material, credentials, bodies and raw rule parameters out of diagnostics and audit logs. Test redaction in both detail and search results.

## Verify changes

Use the commands in [.github/workflows/test.yml](.github/workflows/test.yml). Run the suites that exercise the affected paths.

- Rules, redaction, command boundaries or bundled resources — `tests/unit/`.
- Web controls, launcher behavior or persistence — `tests/e2e/web.py` with Chrome.
- Transport, TLS, QUIC or connection policy — `tests/integration/traffic.py`.
- CLI queries, file reading or analysis — `tests/e2e/cli.py`.
- Permissions, live mutations or exports — `tests/integration/control.py`.
- MCP schemas, permissions or CLI parity — `tests/integration/mcp_stdio.py`. Keep stdout reserved for stdio protocol messages.

Run desk suites sequentially. Temporary state directories isolate files but share listening ports. Leave existing user instances running. Use synthetic captures, loopback traffic and temporary state for tests. Report loopback and physical-device results separately.

## Commits and releases

- Split commits by feature. Keep each change with its tests and documentation.
- Run source tests for routine changes. Keep binary builds off push, tag and pull request triggers.
- Start a release build only after the user explicitly confirms the target version. Follow [the manual release workflow](docs/releases.md#发布版本), verify the tag and commit, and check each target before claiming support.
- Build once in Candidate verification. For Release draft, pass the successful candidate run ID. Never mix runs or rebuild automatically if verification fails.
- Keep the release in draft unless the user authorizes publication of that version.
