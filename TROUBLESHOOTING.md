# Troubleshooting and recovery

Run Git commands inside the website checkout. Start with `git status -sb`, `cave-publish check --static` and `cave-publish sync --dry-run`.

| Symptom | Next step |
| --- | --- |
| Shell cannot find the command | Check `command -v cave-publish` and `ls -l ~/.local/bin/cave-publish`. Follow README setup. If the checkout moved, replace only the old symlink. |
| Missing module or executable | Reinstall the Arch packages in README. Use system Python outside a virtual environment. |
| Unexpected private/draft or missing entry | Check the exact lowercase flags and category, the opening and closing triple dashes, direct folder placement, .md extension and Dropbox availability. Use the source editor. |
| Duplicate slug or body | Keep one approved copy. A duplicate body may mean an untouched project template. |
| Ambiguous link or missing image | Use the folder and exact filename, check the target flags and list each media filename in assets. Do not link to private notes. |
| Generated file changed | Compare `git diff` and `git status --short`. Back up edits, copy intended text into the source note, then restore only the affected generated paths with `git restore -- PATH`. Restore the matching output manifest too when needed. Move untracked conflicting output outside the checkout before retrying. |
| Preview fails | Use `preview --port 9000` or `preview --files`. Firefox may restrict file URLs, particularly WebAssembly. For equations check SITE_MATHJAX, fonts and the browser console. |
| Git refuses a commit | Set the repository identity as in README. Review staged files with `git diff --cached`. Use `git restore --staged -- PATH` to unstage a specific path while keeping its edits. |
| Push cancelled or failed | Run `git fetch origin`, `git log --oneline origin/main..HEAD` and `git diff origin/main HEAD`. If the local commit is correct and origin/main is its ancestor, run `git push origin main` when ready. If histories diverged, preserve a backup branch and reconcile before pushing. Avoid force pushes. |
| Pages still shows old content | Check the Pages source, actual deployment job, latest commit and browser cache. The Check cave Action validates only. |
| Missing GitHub metadata | Verify owner/repo, connectivity, public visibility and API rate limits. Fill the optional fields manually. |

## Back up before major changes

Keep a second private copy of Website on a separate encrypted disk. Dropbox sync can propagate accidental deletion. Include attachments, templates and drafts. Never store this archive in the website repository. From the repository, with your private drive mounted:

```sh
printf 'Existing private backup directory: '
read -r backup
website=$(cat "$HOME/.config/cave-publish/website")
stamp=$(date +%Y%m%d-%H%M%S)
umask 077
tar -czf "$backup/Website-$stamp.tar.gz" -C "$(dirname "$website")" Website
tar -tzf "$backup/Website-$stamp.tar.gz" | head
git bundle create "$backup/cave-$stamp.bundle" --all
git bundle verify "$backup/cave-$stamp.bundle"
```

The bundle contains committed history. Save uncommitted site work separately. Periodically extract the archive into an empty private directory and check a few notes and attachments.

## New computer or lost vault

1. Install the packages and clone the repository as described in README. If offline, use `git clone /path/to/cave.bundle personal-website` and set origin back to the GitHub URL. Fetch when connected.
2. Restore Dropbox and wait for all files to be local. Alternatively extract the tar archive into an empty private directory, inspect it and copy Website into the vault without overwriting newer notes.
3. Recreate the symlink, local Git identity and authentication. Run setup on the restored Website path. Run `check --static`, `sync --dry-run` and `preview`. Investigate unexpected removals before publishing. The public checkout alone cannot restore private Markdown.
4. If you have only the published files, leave them intact while you recover notes from Dropbox version history or backups. Do not confirm a mass removal.

## Revert a broken deployment

Start with a clean working tree and identify the single bad commit. For a normal non-merge commit:

```sh
git switch main
git pull --ff-only
git log --oneline -10
git revert BAD_COMMIT_SHA
./cave-publish check --static
git show --stat HEAD
git push origin main
```

Replace BAD_COMMIT_SHA and review before pushing. If reverting the initial installation removed the CLI, inspect the original static files directly. For conflicts, `git revert --abort` returns to the previous state. Verify Pages after deployment. Fix the source in Obsidian before the next sync or it will reintroduce the change. A revert does not erase history. If a credential was exposed, revoke or rotate it immediately and address repository history separately.
