# 🍲 Smart Kitchen Inventory

A web app for keeping track of kitchen ingredients, stock batches, expiry dates, and purchasing needs. The interface supports **English, Kannada, Hindi, and Telugu**.

[Features](#-features) · [Tech stack](#-tech-stack) · [Run locally](#-run-locally) · [Languages](#-language-support) · [Project structure](#-project-structure)

---

## ✨ Features

- **Inventory tracking** — view usable stock, stock on the shelf, and reorder levels.
- **Batch management** — record purchases and track each batch’s dates.
- **Expiry monitoring** — find expired and soon-to-expire batches.
- **Low-stock alerts** — identify ingredients at or below their reorder level.
- **Consumption records** — record ingredient use and update stock.
- **Purchase planning** — estimate future needs from recent consumption.
- **Regional language interface** — switch between English, Kannada, Hindi, and Telugu.
- **Sample data** — load example kitchen records to explore the app.

<details>
<summary>How the purchase estimate works</summary>

The app calculates average daily use from the selected look-back period, projects that use across the planning period, then subtracts usable stock. If current stock covers the estimate, the suggested purchase is zero.

</details>

## 🧰 Tech stack

| Area | Technology |
|---|---|
| Backend | Python, Flask |
| Pages and templates | HTML, CSS, Jinja2 |
| Database | SQLite |
| Translations | Flask-Babel, Babel |
| Tests | pytest |

## 🚀 Run locally

### Requirements

- Python 3
- PowerShell on Windows, or a terminal on macOS/Linux

### Windows PowerShell

```powershell
git clone https://github.com/sheemas-lang/kitchen-inventory.git
cd kitchen-inventory

python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000** in your browser. Keep the terminal running while using the app. Press **Ctrl+C** to stop it.

<details>
<summary>If PowerShell blocks virtual environment activation</summary>

Run this in the same PowerShell window, then activate the environment again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

</details>

## 🌐 Language support

Choose a language from the selector in the app:

- English
- ಕನ್ನಡ (Kannada)
- हिन्दी (Hindi)
- తెలుగు (Telugu)

Translation files are located in `translations/`. After changing a `.po` file, compile the catalogs with:

```powershell
pybabel compile -d translations
```

## 🧪 Run tests

With the virtual environment active:

```powershell
python -m pytest
```

## 📁 Project structure

```text
kitchen-inventory/
├── app.py                 # Flask app setup and language configuration
├── kitchen/               # Database, routes, and inventory logic
├── templates/             # Jinja2 pages
├── static/                # CSS and static assets
├── translations/          # Language catalogs
├── tests/                 # Automated tests
├── babel.cfg              # Babel extraction configuration
├── messages.pot           # Extracted translation strings
└── requirements.txt       # Python dependencies
```

## 🔒 Local data

The SQLite database is stored in `instance/`. That folder and virtual environment files are excluded from Git by `.gitignore`. Your local database stays on your computer and is created when the app starts.

## 🤝 Contributing

Suggestions and improvements are welcome. For a change, create a branch, make the update, and open a pull request.

## 📄 License

No license has been added yet. Ask the project owner before reusing or distributing this code.
