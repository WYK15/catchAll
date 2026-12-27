# Compare a baseline with a later capture

Question — Did an endpoint get slower, and which records explain the change?

Set `before` and `after` to the two authorized file paths in chronological order.

```sh
./catchall session compare "$before" "$after"
./catchall flows list --file "$before" --type http --fields id,host,method,path,status,duration_ms
./catchall flows list --file "$after" --type http --fields id,host,method,path,status,duration_ms
```

Suppose the baseline has one successful request A at 100 ms. The later capture has success B at 100 ms and failure C at 900 ms for the same endpoint. Its observed average rose to 500 ms. The additional failure explains the higher average. The two successful samples have the same duration. Cite A in the baseline and B and C in the later file. Reserve broader performance claims for comparable samples.
