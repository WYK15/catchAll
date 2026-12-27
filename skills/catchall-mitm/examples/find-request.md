# Identify a request from a phone action

Question — Which request accompanied a product search?

Check recording and mark the start before the user acts.

```sh
./catchall status
./catchall capture mark
```

Retain `data.mark` as `mark`. Once the user reports completing the search, inspect the window.

```sh
./catchall analyze endpoints --after "$mark"
./catchall flows list --type http --after "$mark"
```

Suppose a search call and two image loads appeared. Set `id` to the search candidate. If the user authorized parameter inspection, verify its non-sensitive query fields.

```sh
./catchall flows get "$id" --include request.query,timing
```

Cite the candidate's ID, method, path and timing. A matching search parameter supports the association. If the only evidence is timing, label the association tentative. For an action that already happened, use a time range instead of creating a new mark.
