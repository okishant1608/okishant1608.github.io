# Writing and publishing

## First release of the tool

Review the branch in the website checkout. Check that Settings → Pages still serves the intended source. The following final push releases the changes publicly. Run it only when ready.

```sh
git status -sb
git diff main...feature/obsidian-publishing
cave-publish check
python _tools/test_workflow.py -v
git switch main
git pull --ff-only
git merge --ff-only feature/obsidian-publishing
git push origin main
```

If main moved, stop at the failed fast-forward and reconcile the branch first. If main is protected, push the reviewed feature branch and use a pull request instead. Future CLI pushes also require permission to update main.

## Write from any directory

| Command | Vault folder | Public location |
| --- | --- | --- |
| `cave-publish new project "FPGA UART Controller"` | Projects | projects |
| `cave-publish new larp "Understanding Pointers"` | Blog | larp |
| `cave-publish new note "Cache Coherence"` | Notes | larp |
| `cave-publish new log` | Logs | larp |
| `cave-publish new resource "Books on circuits"` | Resources | bookmarks → work! |
| `cave-publish new update "Semester recap"` | Updates | larp |

`new blog` also works. A second log on the same date needs a different title. New files are private and never overwrite an existing path. Open the printed filename in Obsidian or Neovim. Alternatively, copy the matching template from Website/Templates into the corresponding folder and fill in the empty values. Use source mode for precise YAML editing.

The importer accepts a deliberately small YAML subset. Use one field per line and the exact names below. Use quoted strings for punctuation, JSON arrays for lists or one item per line indented by two spaces with a dash. Avoid multiline YAML, aliases, comments and extra properties. Example for a private draft:

```yaml
---
title: "Understanding Pointers"
date: "2026-12-25"
updated: ""
description: "What changes when a function receives an address?"
tags: ["C", "memory"]
category: "blog"
draft: true
publish: false
slug: "understanding-pointers"
assets: []
---
```

Use YYYY-MM-DD. The date controls order, including future dates. It does not schedule publication. Use the category matching the command, with blog for larp. Keep the slug stable and globally unique using lowercase ASCII letters, digits and single hyphens. The URL is `/entries/understanding-pointers/`. Change the title freely. Update `updated` by hand. Remove unused project headings. Optional project fields are `repository`, `technologies` and `status`. To retrieve suggestions for just one public repository, run `cave-publish repo OWNER/REPO` and paste the desired values over the existing fields. That command alone calls GitHub's public API. It never edits a note.

## Links and media

- Use `[[Other note]]`, `[[Projects/UART#Results|measurements]]` or `[details](../Projects/UART.md)`. Targets must be approved, unambiguous notes. Use the filename, which can differ from the title. Links to existing site paths such as `/projects/mandelbrot/` are also accepted. Use percent encoding for literal #, ? and % in link filenames.
- Place deliberately public PNG, JPEG, WebP or PDF files directly in Website/Assets. List the exact filenames in the note, for example `assets: ["Scope & probe.png", "Circuit.pdf"]`. Embed with `![[Scope & probe.png|UART waveform]]` and link with `[[Circuit.pdf|schematic]]`. The alias supplies alternative text. PDFs are downloadable and copied intact. Inspect PDF metadata and visible image contents first. Raster images are stripped of metadata, limited to 2000 pixels per side and stored under content hashes.
- Use fenced code with c, cpp, python, java, javascript, bash, sh, rust or asm for highlighting where supported. Other languages stay readable as plain code. Use `$x_i$` inline and `$$\sum_i x_i$$` on its own line for display math. Standard equations use locally served MathJax. Avoid extra TeX extensions. Raw HTML, note transclusion and Obsidian plugin syntax are outside this workflow.
- The importer reads only direct Markdown children of the six folders. Hidden files, links, Dropbox conflict copies and nested folders are skipped. No file path in a link is opened directly. Both approval flags must match exactly. Common credential patterns and personal paths are rejected, but automated checks cannot identify every secret. Review the entire approved text, metadata and attachments. Anything published can persist in Git history.

## Release a change

1. Finish editing. Set `draft: false` and `publish: true` on each note ready for public viewing. Save and let Dropbox finish syncing.
2. Run `cave-publish status` to see excluded notes and changes. Use `cave-publish preview` for an isolated snapshot at http://127.0.0.1:8000/. Restart after edits. Stop with Ctrl-C. Use `--port 9000` if necessary. With `--files`, open the printed file URL and remove that temporary directory after review. The WebAssembly worker needs HTTP.
3. Run `cave-publish publish`. It rebuilds all approved notes, checks local links and prints the proposed diff, including previous syncs. Type `COMMIT` to accept and `PUSH` to send the commit to origin/main. Declining the second prompt leaves a local commit. No unattended uploads occur.

For extra inspection, `sync --dry-run` and `check` build in memory. `sync` writes locally with no Git operations. `check --static` verifies the current output without touching the vault. Links to third-party sites are never fetched during checks. New entries appear newest first above the preserved original material. The archive groups tags and categories and appears only with approved entries. RSS and the sitemap are at `/feed.xml` and `/sitemap.xml`.

## Change the rest of the website

```sh
cave-publish edit
cave-publish edit style.css
cave-publish preview
cave-publish publish --site index.html style.css
```

The default editor command opens index.html in Neovim. Edit the bio, listening room or bookmarks there. Keep the paired cave marker comments intact and edit outside them. Generated areas are replaced on sync. Name each manually changed site file relative to the repository root. Root HTML/CSS/JS, posts, projects and fonts are supported. The same command includes all approved notes. For arbitrary new directories, tooling changes or legacy file removals, review and commit the exact files with ordinary Git on a separate branch. Never stage the vault.

## Remove a published entry

Remove incoming links, set `publish: false`, and check `sync --dry-run`. A changed slug also counts as removal. Review the listed paths, especially after a migration. Type `REMOVE` only when sure. The CLI removes generated output only. Decline unexpected removals and check Dropbox first. Running sync and publish separately can ask for removal confirmation twice.
