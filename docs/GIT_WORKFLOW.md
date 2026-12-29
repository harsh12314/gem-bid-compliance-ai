# Git Workflow

Everyone works on `main`. Features are independent, so each person pushes their own work.
**Before you push, pull, fix any merge conflicts, run the app and tests, then push.**
Pull requests are optional (see section 7).

## 1. One-time setup (each laptop)
```powershell
git clone <repo-url>
cd <repo-folder>
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git config --global pull.rebase false      # pulls merge instead of rebasing
git config --global core.autocrlf input    # avoids line-ending noise on Windows
Copy-Item .env.example .env
```
`git clone` happens **once**. After that you use `git pull`.

## 2. Daily routine
**Start of session:**
```powershell
git pull
```
**While working:** commit small and often.
```powershell
git add .
git commit -m "feat(rules): add GSTIN format rule"
```
**Before pushing:**
```powershell
git status                 # check you are not adding .env, data/ or secrets
git add .
git commit -m "<message>"  # commit FIRST so your work is safe
git pull                   # bring in the others' work
# fix conflicts if any (section 4)
# run the tests and docker compose up, check the app still works
git push
```
If `git push` is rejected, someone pushed meanwhile. Run `git pull` again, then push.
Push at least once a day so merges stay small.

## 3. Commit messages
`type(scope): short summary`, present tense, under 72 characters.
Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`.
Examples: `feat(documents): upload endpoint with duplicate check`, `fix(rules): treat lookup timeout as needs_review`.
One logical change per commit.

## 4. Fixing merge conflicts
1. `git status` lists files marked **both modified**.
2. Open each file. Conflicts look like this:
   ```
   <<<<<<< HEAD
   your version
   =======
   their version
   >>>>>>> origin/main
   ```
3. In VS Code or Antigravity choose **Accept Current**, **Accept Incoming** or **Accept Both**, or edit by hand. Delete every `<<<<<<<`, `=======` and `>>>>>>>` line.
4. `git add <file>` for each fixed file, then `git commit` to finish the merge.
5. **Run the app and the tests, then push.** A merge can succeed in Git and still break the code.

**Known conflict spots:**
| File | How to resolve |
|---|---|
| `backend/app/main.py` router list | Keep both lines |
| `requirements.txt`, `package.json` | Keep both sets of packages |
| `package-lock.json` | Do not merge by hand. Accept either version, then run `npm install` |
| Alembic migrations | Two new migrations make two heads. After merging run `alembic heads`. If it shows two, run `alembic merge heads -m "merge heads"` |
| `docs/MEMORY.md` session log, `docs/OWNERSHIP.md` table | Keep both changes |
| `docker-compose.yml`, `docs/contracts/*`, CI | Message the team before changing. Resolve together |

**Before you start a feature or push, run the sync check:**
```powershell
.\scripts\sync_check.ps1
```
Exit codes: `0` = up to date, `1` = incoming commits with no overlapping files (safe to pull), `2` = overlapping files found (compare both versions first).

**If two people built the same feature:**
1. Do **not** blindly accept one side or force-push.
2. Compare both versions side-by-side (API contracts, tests, error handling, edge cases, lint).
3. Merge the strongest parts from both sides while preserving useful teammate work.
4. Run `pytest`, `ruff`, and frontend `lint`/`test`/`build`, **read the merged diff**, and confirm with the team before pushing.

**If it goes wrong:** `git merge --abort` returns you to the state before the pull.
**If you must pull with uncommitted changes:** `git stash`, `git pull`, `git stash pop`.

## 5. Rules
- Commit before you pull. Uncommitted work can be overwritten.
- Never run `git push --force`.
- Never edit a migration that has been pushed. Add a new one.
- Never commit `.env`, secrets, real documents or `data/`.
- Do not reformat whole files. Small diffs mean fewer conflicts.
- Run your tests before every push.
- Do not let the coding agent resolve conflicts unsupervised. Read the result, and make sure it kept the other person's code.
- Update the doc (`API.md`, `DATABASE.md`, `DESIGN.md`) in the same commit as the change it describes.

## 6. Claiming work and tags
Claim features in `docs/OWNERSHIP.md` (pull, edit the table, commit, push) before you start.
At the end of each phase, tag it so there is a safe point to return to:
```powershell
git tag phase-1
git push --tags
```
Tags: `phase-1`, `phase-2`, `phase-3`, `phase-4`, `demo`.

## 7. Branches and pull requests (optional)
Normal work goes straight to `main`. Use a short-lived branch and a pull request only when:
- you change a shared file (`docker-compose.yml`, `docs/contracts/*`, CI, migrations touching existing tables),
- you are doing a large or risky refactor,
- you want a teammate to review something first.

```powershell
git checkout -b feat/<short-name>
git push -u origin feat/<short-name>
# open the pull request on GitHub, squash and merge after review, then delete the branch
```
In GitHub **Settings > Branches**, do **not** require a pull request for `main`, or direct pushes will be rejected.
`.github/pull_request_template.md` is optional. Delete it if you do not use pull requests.

## 8. Communication
- Say in the team chat before you start a feature and when you push something others depend on.
- If you change an endpoint, table or contract, say so the same day.
- If you are stuck for a day, say so.
