# Developing catchAll

## Preserve the two launch modes

- Keep the full desk and standalone launcher working independently. The full desk adds connection summaries, persistent rules and recording controls. Check capability differences before sharing behavior across modes.
- Reserve the engine's stdout in keyword-control mode for the startup JSON and one reply per input line. Send diagnostics to stderr. An extra line can misalign every subsequent reply in `server.mjs`.
- Keep CLI stdout machine-readable. Preserve error codes and nonzero exits on failures. Offline file queries must work with the desk stopped and leave the live session untouched.

## Keep capture behavior consistent

- Route web and CLI rule edits through the same validation, version checks and persistence. Verify that a stale editor cannot overwrite another client's change.
- Pausing recording keeps traffic forwarding and blocking active. Existing breakpoints stay pending. A TLS or QUIC connection can carry multiple requests. Keep connection counts separate from HTTP counts and distinguish missing content from empty content.
- Apply control permissions in the engine. Keep new writes opt-in. Keep pairing material, credentials, bodies and raw rule parameters out of diagnostics and audit logs. Test redaction in both detail and search results.

## Verify changes

Use the commands in [.github/workflows/test.yml](.github/workflows/test.yml). Run the suites that exercise the affected paths.

- Web controls, launcher behavior or persistence — `tests/smoke.py` with Chrome.
- Transport, TLS, QUIC or connection policy — `tests/traffic.py`.
- CLI queries, file reading or analysis — `tests/agent.py`.
- Permissions, live mutations or exports — `tests/control.py`.
- MCP schemas, permissions or CLI parity — `tests/mcp_stdio.py`. Keep stdout reserved for stdio protocol messages.

For packaging or release changes, follow [the native build and offline checks](docs/releases.md). Verify the executable on each target before claiming support.

Run desk suites sequentially. Temporary state directories isolate files but share listening ports. Leave existing user instances running. Use synthetic captures, loopback traffic and temporary state for tests. Report loopback and physical-device results separately.
