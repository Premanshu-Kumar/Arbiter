# Excel add-in setup

Ask questions about the open worksheet from a pane inside Excel. Needs desktop Excel
(2016 or later) on Windows, Python with the packages in `requirements.txt`, and Node.js
for the first build.

## Start

Double-click `start_excel_addin.bat` in the project's main folder. It:

1. builds the add-in if it has not been built yet,
2. registers `manifest.xml` in Excel for your Windows user,
3. starts the backend on http://localhost:8000, which also serves the add-in's page,
4. opens Excel.

Keep its window open while you use the add-in.

## Open the pane

Open a workbook, then choose **Home > Add-ins** (or **Insert > My Add-ins**) and pick
**Multi-Agent Data Analyst** under *Developer Add-ins*.

The first row of the sheet must hold the column names. Type a question such as
`average Salary by Department` and click **Analyze**. The result goes to a new sheet,
so your data is not changed.

## Remove

```powershell
.\start_excel_addin.bat -Unregister
```

## After changing the code

Run `npm run build` in this folder, then close and reopen the pane.

## If something goes wrong

- **The add-in is not listed:** close every Excel window and run the script again.
- **The pane is empty or cannot be opened:** check that the script's window is still open
  and that http://localhost:8000/addin/taskpane.html loads in a browser.
- **"The backend stopped":** another program is using port 8000, or a Python package is missing.
