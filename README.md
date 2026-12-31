# cave

Ishant Agarwal’s static GitHub Pages site. Open [the cheat sheet](CHEATSHEET.md) for routine publishing, [the workflow](WORKFLOW.md) for writing and Git instructions, or [troubleshooting](TROUBLESHOOTING.md) for recovery.

## Cave Editor

Run `./cave-editor` in this folder to open the local dashboard. Use `./cave-editor --no-browser` to print the address instead. Keep the terminal open and press Ctrl+C to stop. Use it on a trusted, single-user computer. The server listens only on the local machine and has no login.

1. Select **who is ishant**, edit **Currently**, then click **Preview**. Switch to **Mobile width** to check wrapping. Close the preview and use **Reset form** to discard the experiment or **Save locally** to update the homepage.
2. For a post, choose **Blog post** under **Writing** and click **New entry**. Choose **Project** for the projects room or **Resource** for the work bookshelf. Enter a title and some Markdown. The title sets the URL on creation. A later title edit keeps that URL.
3. New entries start as drafts. Saving writes to the configured Obsidian Website folder. Mark an entry ready to include it in the next build. Returning a ready entry to draft removes it from the next build. The two original HTML posts remain separate from this list.
4. On main, click **Publish to GitHub**. Expand the file list to review every saved homepage change and all ready entries. Confirm any removals, then choose **Commit locally**. No upload happens until you click **Push to GitHub**. Check the live site after Pages deploys.

The publisher requires the reviewed editor and publishing tools on main, a clean staging area, no unrelated tracked changes and a configured GitHub remote. It uses your existing Git authentication. Keep the editor running until the push succeeds. If you close the dialog, reopen **Publish to GitHub** to resume the pending push in the same session. If you stop the server after committing, inspect `git log origin/main..main` and `git diff origin/main main` before pushing the reviewed commit manually. See the [publishing guide](WORKFLOW.md) for the command-line workflow.

Selecting an image immediately copies the original to Website/Assets, even if you later reset the form. Only referenced and approved attachments go into generated pages. The preview disables scripts and music. Use the full site preview to check those features. Undo restores one previous edit to an existing file during this session. Reload after external edits. The editor reads supported ready notes and drafts with consecutive draft and publish flags in the six Website folders. Keep unrelated private notes outside Website.

The dashboard uses the existing Python dependencies. The launcher loads `_tools/editor.py`, with browser files in `_tools/editor.html`, `_tools/editor.css` and `_tools/editor.js`. Run `python _tools/test_editor.py -v` and `node --check _tools/editor.js` after changes.

## How the site works

The homepage contains the cave opener and five rooms. HTML lives at the repository root, in `posts/` and in `projects/mandelbrot/`. The shared stylesheet loads local IM Fell English and UnifrakturMaguntia fonts. Vanilla JavaScript handles the rooms and links back to them. Mandelbrot uses a worker, WebAssembly and browser storage for wallpapers. Its renderer needs HTTP.

Before this workflow, adding a post required hand-editing the homepage. One original post has Markdown in `writing/` and generated HTML in `posts/`, but no generator was checked in. Both old posts, their paths and the interactive project remain independent of the importer. Edit legacy HTML directly and keep its Markdown copy in step. The original RSS dates use the dates those HTML paths entered Git.

Pages still receives ordinary checked-in website files. No server, build service, vault access or account tokens are needed at runtime. The repository had no deployment workflow. Confirm the configured source under GitHub Settings → Pages before the first update. The CLI targets this repository's `main` branch. The new Action only validates. A failed check on a push cannot prevent a separate Pages deployment, so check locally first.

## Fresh Arch Linux installation

Use an existing Obsidian vault or create one before setup. Sync Dropbox completely, including local copies of the Website folder. Install Git, Python 3.11 or newer and the rendering tools.

```sh
sudo pacman -Syu --needed git python python-markdown python-beautifulsoup4 imagemagick source-highlight neovim nodejs npm
mkdir -p "$HOME/Projects" "$HOME/.local/bin"
cd "$HOME/Projects"
git clone https://github.com/okishant1608/okishant1608.github.io.git personal-website
cd personal-website
ln -s "$PWD/cave-publish" "$HOME/.local/bin/cave-publish"
export PATH="$HOME/.local/bin:$PATH"
printf 'Absolute path to your Obsidian vault: '
read -r vault
cave-publish setup "$vault/Website"
cave-publish check --static
cave-publish sync --dry-run
```

These commands assume the feature has been merged. Skip cloning and linking when already installed. Keep the export line in your shell startup file if needed. Setup creates missing folders and templates without overwriting notes. The only path setting lives in `~/.config/cave-publish/website`. To test a different vault for one command, use `CAVE_WEBSITE="$vault/Website" cave-publish check`. Use the full real path without symlinks.

For equations, install MathJax once locally. No npm command runs on ordinary syncs. The CLI can also use an existing Arch Anki installation's MathJax bundle. Set `SITE_MATHJAX` to a trusted MathJax 3 es5 directory to override detection.

```sh
npm install --prefix "$HOME/.local/share/website-tools" --ignore-scripts mathjax@3.2.2
```

Set a local Git identity using your GitHub-provided noreply address, and configure GitHub authentication through your normal Git credential manager or SSH. Keep tokens out of Git URLs and notes.

```sh
git config user.name "Ishant Agarwal"
git config user.email "YOUR_GITHUB_NOREPLY_ADDRESS"
```

## Maintenance map

| File | Responsibility |
| --- | --- |
| `cave-publish` | Resolves its own checkout, reads local settings, builds a proposed site in memory, previews it, compares file hashes and handles Git confirmations. |
| `_tools/content.py` | Creates notes from `_tools/templates/`, reads simple frontmatter and collects eligible files from the six writing folders. |
| `_tools/render.py` | Resolves links against the approved list, renders Markdown, processes media, updates homepage markers, builds RSS, sitemap and archive, and checks local targets and heading IDs. |
| `_tools/output.json` | Checksums of generated files. Tracked so edits outside the generator are detected, even after cloning. |
| `_tools/test_workflow.py` | Exercises the CLI with disposable notes, media and Git history. Network pushes are disabled in the fixture. |
| `.github/workflows/check.yml` | Runs static validation, disposable tests, JavaScript syntax checks and WebAssembly compilation on pushes and pull requests. |
| `script.js` | Toggles the rooms and opens direct links to larp, projects and bookmarks. |
| `projects/mandelbrot/` | Original UI and presets in script.js, rendering in worker.js and mandelbrot.wasm, background persistence in wallpaper.js. |

After upgrades run `python _tools/test_workflow.py -v` and `cave-publish check`. To include equation fixtures, explicitly set `SITE_MATHJAX` to the installed es5 directory for the test run. The repository can still be edited and served as plain HTML if the Python tools ever need repair.
