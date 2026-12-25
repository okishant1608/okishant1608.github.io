# cave-publish

```sh
cave-publish new project "FPGA UART Controller"
cave-publish new larp "Understanding Pointers"
cave-publish new note "Cache Coherence"
cave-publish new log
cave-publish new resource "Reading list"
cave-publish new update "Semester recap"
```

Write in Website. Keep the slug. List each referenced attachment in `assets`. When ready, set **draft: false** and **publish: true**. All approved notes are included.

```sh
cave-publish status
cave-publish preview             # Ctrl-C when finished
cave-publish publish             # Review → COMMIT → PUSH
```

For a homepage edit, use `cave-publish edit` and then `cave-publish publish --site index.html`.

- `sync --dry-run` lists proposed changes. `sync` writes locally.
- `check` builds and checks internal links. `check --static` needs no vault.
- `preview --files` prints a file URL for offline review.
- To unpublish, remove incoming links and set `publish: false`. Verify the proposed removals before typing `REMOVE`.

[Full workflow](WORKFLOW.md) · [Recovery](TROUBLESHOOTING.md)
