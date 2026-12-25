# Excel Add-in for Multi-Agent Data Analyst

This is a complete Excel Add-in project for the Multi-Agent Data Analyst system.

## 📁 Project Structure

```
excel_addin_project/
├── manifest.xml          # Office Add-in manifest
├── package.json          # Node.js dependencies
├── taskpane.html         # Add-in HTML interface
└── src/
    ├── main.ts          # Office.js entry point
    └── App.tsx          # React component
```

## 🚀 Setup

Run `start_excel_addin.bat` in the project's main folder. See [SETUP_GUIDE.md](SETUP_GUIDE.md).

The pane sends the sheet to `POST http://localhost:8000/analyze`, described in
[backend/README.md](../backend/README.md).

## 🎯 Features

The Excel Add-in provides:

- **Direct Excel Integration**: Analyze data without leaving Excel
- **Natural Language Queries**: Ask questions in plain English
- **Multi-Agent Analysis**: Uses Jev + LLM + LangGraph
- **Real-time Results**: View results directly in Excel
- **Chart Generation**: Automatic visualizations
- **Report Export**: Export reports to Excel cells

## 📚 Additional Resources

- [Office.js Documentation](https://docs.microsoft.com/office/dev/add-ins/overview/office-js-overview)
- [Excel Add-in Tutorial](https://docs.microsoft.com/office/dev/add-ins/tutorials/excel-tutorial)
- [React with Office.js](https://docs.microsoft.com/office/dev/add-ins/quickstarts/excel-quickstart-react)

## 🔄 Development Workflow

1. Make changes to TypeScript/React files
2. Run `npm run build`
3. Reload the Add-in in Excel
4. Test the changes

## 📝 Notes

- The Add-in uses the existing Python backend
- All analysis happens on the server (not in Excel)
- Excel is used only for data input and result display
- The Add-in maintains security by not executing code in Excel
