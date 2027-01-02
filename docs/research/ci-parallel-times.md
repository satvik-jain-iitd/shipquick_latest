# CI test time (story #716)

Target: the test step takes 188 seconds or less in three real runs in a row. The median before was 377 seconds.
Source: GitHub run 53211597404 on head 308b5e61, step "Run tests". The two shards run side by side, so the slower one is the wait.

| Attempt | Shard 1 (s) | Shard 2 (s) | Wait (s) |
|---|---|---|---|
| 1 | 104 | 82 | 104 |
| 2 | 96 | 56 | 96 |
| 3 | 91 | 80 | 91 |
