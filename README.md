# SR3 to Web — Playable Three.js Build

This repository contains a browser-playable export of selected Saints Row: The Third building meshes, converted to OBJ and rendered with a self-contained Three.js web app located in `play/`.

Summary
- Entry: `play/index.html` (open locally or publish via GitHub Pages)
- Renderer: vendored `play/three.min.js` and `play/game.js` (engine & scene)
- Models & textures: `play/models/` (SR3 assets — you confirmed you have rights to publish them)

Quick local run
1. Start a static server from the repo root:
```powershell
python -m http.server 8891 --directory D:\testSR3_to_www\play
```
2. Open `http://127.0.0.1:8891/` in your browser (or use the headless Chrome screenshot command from the session log).

Publish to GitHub Pages (recommended)
1. Create a remote repository on GitHub (private or public) named e.g. `sr3-to-web`.
2. Add the remote and push from this repo root:
```powershell
git remote add origin https://github.com/<your-username>/<repo>.git
git add -A
git commit -m "Initial project: add play site and tools"
git push -u origin master
```
3. The included GitHub Actions workflow will automatically deploy the contents of the `play/` folder to GitHub Pages (branch `gh-pages`) on pushes to `master`.

Notes & licensing
- You confirmed you have rights to publish the SR3 assets. Keep a copy of any licenses/permissions with your project.
- The code in this repository is released under the MIT license (see `LICENSE`). Replace or change as needed.

Advanced: manual deploy
- If you prefer to deploy manually, you can publish the `play/` directory to the `gh-pages` branch or use a static hosting provider.

If you want, I can push these scaffolding commits for you (I will not push to any remote without your explicit approval). I can also replace the SR3 textures with placeholders for a public demo if you prefer.
