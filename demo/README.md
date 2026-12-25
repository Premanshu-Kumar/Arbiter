# Public demo

Live at <https://arbiter-demo-beta.vercel.app>, on Vercel's free plan.

It is the website with a different, smaller backend (`public_app.py`), because anyone can open it:

- **Nothing is saved.** The file stays in the visitor's browser and is sent along with each question.
- **No AI model.** Built-in rules answer averages, totals, counts, rankings, filters, correlations
  and simple machine learning questions.
- **Limits:** 4 MB, 20,000 rows and 100 columns per file, 300 characters per question, and about 30
  requests a minute per visitor. The last one is counted per server copy, so it is approximate.

## Update the live site

You need Node.js, Git and the [Vercel CLI](https://vercel.com/docs/cli), signed in with `vercel login`.

```powershell
python demo/package_demo.py
```
```powershell
vercel deploy --prod --cwd demo/dist
```

`package_demo.py` copies only the files it lists into `demo/dist`, so `.env` and your data stay on
your computer. On a new computer, run `vercel link --project arbiter-demo --cwd demo/dist` in between.

Pushing to GitHub does not update the live site.

## Try it on this computer

Run the packaging step, then this one, and open <http://127.0.0.1:8020>:

```powershell
python -m uvicorn app:app --port 8020 --app-dir demo/dist
```

## Take it offline

Delete the `arbiter-demo` project in the Vercel dashboard, under Settings.
