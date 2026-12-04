# Deploy Smart Warehouse online (free): Supabase + GitHub + Render

Result: a public link like `https://smart-warehouse-xxxx.onrender.com` that anyone can open.

```
 Browser ──HTTPS──▶  Render (free web service)          ──▶  Supabase (free PostgreSQL)
                     gunicorn + Flask API + AI engine         8 tables, your data
                     + frontend (HTML/CSS/JS)
```

Time needed: about 20–30 minutes. No credit card needed.

---

## Step 1. Create the database on Supabase

1. Go to **supabase.com** and sign up (GitHub login is easiest).
2. Click **New project**.
   - Name: `smart-warehouse`
   - Database password: create one and **save it** (you need it below). Avoid `@ # / ?` in it.
   - Region: **South Asia (Mumbai)**
3. Wait about 2 minutes for the project to be ready.
4. Click **Connect** (top of the project page) and find **Session pooler**.
   Copy that connection string. It looks like:
   ```
   postgresql://postgres.abcdefghijk:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
   ```
   Replace `[YOUR-PASSWORD]` with your password (remove the brackets).

> ⚠ Use the **Session pooler** string, **not** "Direct connection" (`db.xxxx.supabase.co`).
> The direct one only works over IPv6, which Render does not support, so the site would fail to connect.

## Step 2. Load the data into Supabase (from your laptop)

This also proves the connection string works before you deploy.

1. In `backend`, create a file named **`.env`** (copy `.env.example`) containing:
   ```
   DATABASE_URL=postgresql://postgres.abcdefghijk:YourPassword@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
   ```
2. In the VS Code terminal, inside `backend`:
   ```
   python seed.py --reset
   ```
   You should see `Database reset and reseeded.` (it takes a little longer than SQLite).
3. Optional check: `python app.py`, open http://localhost:5000, and the sidebar should show **Data: PostgreSQL**.
   In Supabase → **Table Editor** you will now see the 8 tables with data.

> `.env` holds your password. It is listed in `.gitignore`, so it is **not** uploaded to GitHub. Never upload it.

## Step 3. Put the code on GitHub

**Option A, no git needed (website upload):**
1. Sign in at **github.com** → **New repository** → name `smart-warehouse` → Public or Private → **Create**.
2. Click **uploading an existing file**.
3. Open your `smart-warehouse` folder in File Explorer, select **everything inside it**
   (`backend`, `frontend`, `database`, `README.md`, `DEPLOY.md`, `render.yaml`, `.gitignore`, `run.bat`, `run.sh`)
   and drag it into the browser.
4. Before committing, make sure these are **not** in the list (remove them if they are):
   `backend/.env`, `backend/warehouse.db`, `__pycache__`, `backend/ai_settings.json`.
5. Click **Commit changes**.

**Option B, with git (VS Code terminal, in the `smart-warehouse` folder):**
```
git init
git add .
git commit -m "Smart Warehouse 3-tier app"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/smart-warehouse.git
git push -u origin main
```

## Step 4. Deploy on Render

1. Go to **render.com** → sign up **with GitHub**.
2. Click **New → Blueprint** and pick your `smart-warehouse` repository.
   Render reads `render.yaml` and sets everything up automatically.
3. It asks for **DATABASE_URL**: paste the same Session pooler string from Step 1.
4. Click **Apply / Deploy**. The first build takes about 3–6 minutes (it installs scikit-learn).
5. When the status shows **Live**, open the link at the top, e.g. `https://smart-warehouse-xxxx.onrender.com`.

If **Blueprint** is not available, use **New → Web Service** instead, pick the repo, and enter:

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Build Command | `pip install -r backend/requirements.txt` |
| Start Command | `cd backend && gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 180` |
| Instance type | Free |
| Environment variables | `DATABASE_URL` = your Session pooler string, `PYTHON_VERSION` = `3.12.7` |

## Step 5. Check it works

- Open `https://YOUR-APP.onrender.com/api/health`. It should show `{"status":"ok","database":"PostgreSQL"}`.
- Open the main link. Dashboard, AI Insights, placing an order: everything works as it did locally.
- Data you add is saved in Supabase, so it survives restarts.

## Updating the site later

Change the code, then upload the changed files to GitHub again (or `git add . && git commit -m "update" && git push`).
Render redeploys automatically within a few minutes.

---

## Free-plan limits (good to know before a demo)

| Thing | What happens | What to do |
|---|---|---|
| Render free web service | Sleeps after **15 minutes** with no visitors; the next visit takes about **1 minute** to wake up | Open the link a minute or two **before** your demo/presentation |
| Render filesystem | Files on the server reset on every restart | Fine. All data is in Supabase. Only the AI settings (lead time, etc.) go back to defaults |
| Supabase free project | **Paused after 7 days** with little activity | Open the site at least once a week, or click **Resume project** in Supabase (data is kept) |
| Always-on | Not possible on free plans | Render Starter (~$7/month) removes the sleep |

## Troubleshooting

| Problem | Fix |
|---|---|
| Build fails on `scikit-learn` / `numpy` | Make sure `PYTHON_VERSION` is `3.12.7` |
| Site shows "Could not load" / `/api/health` gives 502 | Open Render → **Logs**. Most often the `DATABASE_URL` is wrong |
| `could not translate host name` / `Network is unreachable` | You used the Direct connection. Use the **Session pooler** string |
| `password authentication failed` | Wrong password in `DATABASE_URL`, or `[ ]` brackets left in |
| Password contains `@ # / ?` | Reset the database password in Supabase → Settings → Database to one without those characters |
| Pages empty after Supabase was paused | Supabase dashboard → **Resume project**, then reload the site |
