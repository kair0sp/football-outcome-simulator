# PL Simulator
**A Hybrid Statistical and Machine Learning System for Predicting and Simulating Premier League Outcomes**
CO3201 Computer Science Project — University of Leicester

---

## Overview

A Django web application for predicting and simulating Premier League outcomes. It combines a Dixon-Coles statistical model with a machine learning layer (logistic regression and random forest) to simulate matches, full seasons, and custom scenarios across all seasons from 1995/96 to 2024/25.

---

## Requirements

- Windows 10/11
- Python 3.11+
- MySQL 8.0+
- Git

---

## Project Structure

```
dissertation/
├── main/                          # django app
│   ├── management/commands/       # management commands
│   │   ├── generate_feature_cache.py
│   │   ├── generate_model_metrics.py
│   │   ├── generate_snapshot_cache.py
│   │   ├── import_pl_dates.py
│   │   └── import_pl_scores.py
│   ├── migrations/
│   ├── services/                  # core logic
│   │   ├── calibration.py         # ensemble blending and draw correction
│   │   ├── data_service.py        # data access and cache loading
│   │   ├── feature_engineering.py # 34 engineered features
│   │   ├── ml_models.py           # logistic regression and random forest
│   │   ├── model_evaluation.py    # rps and classification metrics
│   │   ├── scenario_service.py    # sse streaming and scenario search
│   │   ├── simulation_engine.py   # match and season simulation
│   │   └── statistical_model.py   # dixon-coles model
│   ├── static/main/
│   │   ├── css/
│   │   ├── images/
│   │   └── js/
│   ├── templates/main/
│   │   └── partials/
│   ├── models.py                  # Season, Team, Match
│   ├── urls.py
│   └── views.py
├── dissertation/
│   ├── settings.py
│   └── urls.py
├── pl_scores/                     # csv files (add before importing, not in repository)
├── feature_cache/                 # generated cache (not in repository)
├── snapshot_cache/                # generated cache (not in repository)
├── main/model_metrics.json        # generated metrics (not in repository)
├── manage.py
├── requirements.txt
└── README.md
```

---

## Installation

### 1. Clone the repository

```bash
git clone https://campus.cs.le.ac.uk/gitlab/ug_project/25-26/kp422.git
cd kp422
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
```

```powershell
# windows powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```
DB_NAME=football_sim_app
DB_USER=your-mysql-username
DB_PASSWORD=your-mysql-password
DB_HOST=localhost
DB_PORT=3306
```

### 5. Create the database

In MySQL:

```sql
CREATE DATABASE pl_simulator CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 6. Run migrations

```bash
python manage.py migrate
```

### 7. Load match data

Place CSV files in the `pl_scores/` folder. Files must follow the naming format `pl_YYYY-YY_scores.csv` (e.g. `pl_2024-25_scores.csv`). Source: [football-data.co.uk](https://www.football-data.co.uk), seasons 1995/96 to 2024/25.

```bash
python manage.py import_pl_scores --path pl_scores
python manage.py import_pl_dates
```

Optional flags for `import_pl_scores`: `--replace` to overwrite existing season data, `--dry-run` to test without writing to the database.

### 8. Generate caches

Run in order. These are one-time operations — outputs are saved to disk and loaded on subsequent server starts.

```bash
python manage.py generate_snapshot_cache  # dixon-coles snapshots (2003/04 to 2024/25)
python manage.py generate_feature_cache   # ml feature rows for all fixtures
python manage.py generate_model_metrics   # evaluation metrics for the how it works page
```

Cache generation takes several minutes. The snapshot cache is the most expensive step.

---

## Running the Application

```bash
python manage.py runserver
```

Open `http://127.0.0.1:8000` in a browser and register an account to access all features.

---

## Features


Simulate Match --> Simulate any fixture using the ensemble model. View outcome probabilities, likely scorelines, head-to-head records, and the score probability matrix.

Simulate Season --> Run up to one million Monte Carlo season simulations. View title, top 4, European, and relegation probabilities, a position matrix, and points distributions. Supports points deductions and mid-season starts.

Probability Explorer --> Select a condition and see how often each club satisfies it across all simulations.

Scenario Explorer --> Find the first simulated season where a condition occurs and inspect the full standings and results.

How It Works --> Modelling pipeline overview and evaluation results, including RPS against bookmaker baselines and ML performance metrics.

---

## Dependencies


- Django --> web framework
- mysqlclient --> mysql connector
- scipy --> l-bfgs-b optimisation
- scikit-learn --> logistic regression and random forest
- numpy --> numerical computation
- pandas --> data loading and manipulation
- matplotlib --> evaluation plots
- adjustText --> label placement in charts
- joblib --> model serialisation
- pillow --> image handling
- python-dotenv --> environment variable loading

---

## Notes

- `feature_cache/`, `snapshot_cache/`, and `main/model_metrics.json` are not in the repository and must be generated locally after loading data.
- The dynamic model starts from 2003/04 (`DYNAMIC_MODEL_MIN_SEASON = 2003`).
- The calibrated ensemble is applied to single match simulation only. Season simulation uses raw Dixon-Coles to prevent draw inflation — this is a deliberate architectural decision documented in the dissertation.