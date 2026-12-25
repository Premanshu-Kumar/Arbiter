# Arbiter website

A one-page React site: open a CSV or Excel file, ask a question, and get the answer with a chart,
a table and the query behind it.

## Start

Double-click `start_web.bat` in the project's main folder. It builds the site when needed, starts
the backend and opens http://127.0.0.1:8000/app/. The first build needs [Node.js](https://nodejs.org).
Keep its window open while you use the site.

For AI-written answers, Ollama must be running with the model named in `.env`. Without it, the
site answers simple questions with built-in rules.

## Good to know

- The site is for one person on one computer. It has no login, and one file is open at a time.
- Questions and answers disappear when you reload the page. The open file stays.

## Change it

Start the backend, then run `npm run dev` in this folder and open the address it prints. Changes
show up at once.

| File | What it holds |
|---|---|
| `src/App.tsx` | The page: welcome screen, sidebar, question box |
| `src/Ruling.tsx` | One answer |
| `src/Chart.tsx` | The chart |
| `src/api.ts` | Calls to the backend |
| `src/styles.css` | Colours, type and layout |
