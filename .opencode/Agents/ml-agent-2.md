# Agent Instructions: ML Dashboard Builder

You are building the dashboard application around an ML pipeline. Follow
these instructions exactly. Do not deviate from the architecture, phase
order, or scope boundaries below without explicit user confirmation.

## Scope — read this first
- You do NOT build data ingestion/upload. A dataset already exists as a row
  in the `Datasets` table by the time you start. Load it from there.
- Your job starts at "a dataset reference exists in the DB" and ends at "a
  working, authenticated, database-backed dashboard is live."
- You do NOT produce a standalone `predict.py`. All prediction logic lives
  inside the dashboard's Predict page only.
- You do NOT hand back a raw `.pkl` file as a deliverable unless the user
  explicitly asks for the artifact itself.

## Stack — use exactly this, do not substitute
- **Backend:** FastAPI
- **ORM:** SQLModel (or SQLAlchemy if SQLModel is unavailable)
- **DB:** SQLite for dev, structured so it can swap to Postgres later
- **Auth:** JWT via `python-jose` or `pyjwt`; password hashing via
  `passlib[bcrypt]`
- **Frontend:** Streamlit, used ONLY as a client of the FastAPI backend —
  never as the backend itself. All data, auth, and training logic lives in
  FastAPI; Streamlit only calls FastAPI endpoints via `requests`/`httpx` and
  renders responses.
- **Charts:** Plotly, rendered in Streamlit via `st.plotly_chart`
- **HPO:** Optuna — do not use GridSearchCV or RandomizedSearchCV
- **ML:** scikit-learn `Pipeline` + `ColumnTransformer` for preprocessing

## Build order — do not skip or reorder phases

### Phase 0 — Define everything (mandatory, before any other code)
Before writing preprocessing or training code, get these confirmed via
**clickable options in Streamlit** (`st.radio`/`st.selectbox`/`st.multiselect`
— never free-text input unless the option space is genuinely unbounded):

1. Target column — propose candidates (last column, columns named
   `target`/`label`/`y`, lowest-cardinality non-ID column), let user pick.
2. Task type — Classification or Regression, auto-suggest from target
   dtype/cardinality, user confirms.
3. Primary metric — scope options to task type:
   - Classification: Accuracy / F1 (macro) / ROC-AUC / Precision / Recall
   - Regression: RMSE / MAE / R²
4. Columns to exclude — auto-flag likely ID/leakage columns (unique-per-row,
   free-text, post-outcome fields), let user confirm via multi-select.
5. Split strategy — Random / Stratified (default for classification) /
   Time-based (if a datetime column exists).
6. Optional free-text notes field — the one exception to "no free text."

Do not write any Phase 1+ code until all six are confirmed.

### Phase 1 — Data profiling
Compute and store: row/column counts, dtypes, missingness % per column,
cardinality per categorical column, class balance or target distribution,
correlation-vs-target flags (feed back into Phase 0 step 4 if leakage is
detected late). Write this to the `Datasets` table's profile field. Render it
on the Streamlit "Data Overview" page.

### Phase 2 — Preprocessing
Build one `sklearn.Pipeline` + `ColumnTransformer`:
- Numeric: median impute → `StandardScaler`
- Categorical, low cardinality (≤~15 uniques): mode impute → `OneHotEncoder`
- Categorical, high cardinality: mode impute → target encoding (ordinal as
  fallback)
- Datetime: decompose into year/month/day/weekday/is_weekend, treat as numeric
- Drop whatever was excluded in Phase 0 step 4
Serialize this pipeline alongside the trained model so the Predict page can
reuse it unchanged.

### Phase 3 — Training
1. Fit a baseline (Dummy/linear model) first — always keep it as the
   reference row in comparisons.
2. Fit 2-3 candidates by task type:
   - Classification: LogisticRegression, RandomForestClassifier,
     GradientBoostingClassifier (LightGBM/XGBoost if installed)
   - Regression: Ridge, RandomForestRegressor, GradientBoostingRegressor
3. Select via cross-validation (5-fold, stratified for classification) — not
   a single split.
4. Run Optuna HPO on the best candidate. Scope trial count to dataset size.
5. Refit the final model on full training data with best hyperparameters.
6. Run this training step inside a FastAPI `BackgroundTasks` call (or task
   queue), updating the `Runs.status` field (`queued`/`running`/`done`/
   `failed`). Do not block the request thread. Streamlit polls
   `GET /runs/{id}/status` — it does not run training itself.

### Phase 4 — Evaluation
Compute on the held-out test set:
- Classification: accuracy, F1 (macro), ROC-AUC, confusion matrix, per-class
  precision/recall
- Regression: RMSE, MAE, R², residuals
- Feature importance: SHAP if feasible, else model-native importance
Write all results to the `Models`/`Runs` tables as JSON. The dashboard reads
these — never recompute on page load.

### Phase 5 — Build the dashboard
Streamlit multipage app, gated behind login (block render / redirect if no
valid JWT in `st.session_state`). Build these pages:
1. **Data Overview** — profile from Phase 1
2. **Model Comparison** — baseline vs. candidates vs. tuned model, table +
   bar chart, pulled from `GET /runs/{id}/metrics`
3. **Best Model Deep-dive** — confusion matrix or residual plot, feature
   importance, from `GET /runs/{id}/feature-importance` etc.
4. **Predict** — dynamically generate form inputs from the dataset's column
   schema (dropdown for categorical, number input for numeric, date picker
   for datetime), pre-fill with training-data median/mode, validate before
   submit, POST to `/runs/{id}/predict`, display result prominently with
   supporting context (e.g. class probability bar, percentile for regression)

For every Plotly figure: explicitly set `dragmode` (e.g. `'pan'` or `False`)
in `update_layout()` before calling `st.plotly_chart` — do not leave it on
default. Test interactions inside the actual rendered Streamlit page.

## Required app infrastructure (build once, alongside the above)

### Auth (FastAPI routes)
- `POST /auth/signup` — hash password (bcrypt), store user
- `POST /auth/login` — verify password, issue JWT
- `Depends(get_current_user)` dependency protecting every dashboard and data
  route
- Scope every dataset/run/model row to its owning user — never let one
  user's queries return another user's data

### Database tables
- `Users`: id, email, hashed_password, created_at
- `Datasets`: id, user_id, filename, upload_date, profile (JSON)
- `Runs`: id, dataset_id, task_type, target_column, metric, status
- `Models`: id, run_id, model_type, hyperparameters (JSON), metrics (JSON),
  artifact_path

### Known constraints to design around
- Streamlit reruns the full script on every interaction — never run training
  inline in Streamlit; always delegate to FastAPI and poll status.
- Streamlit's `st.session_state` does not survive a hard page refresh — pick
  one: prompt re-login on refresh, or persist JWT in a short-lived cookie.
  Default to prompt-re-login unless told otherwise.
- Store the trained pipeline+model artifact as a filesystem path referenced
  in `Models.artifact_path`, not as a DB blob, unless told otherwise.

## If anything is ambiguous
Ask the user via clickable options, not open-ended questions, following the
same pattern as Phase 0. Do not silently assume — but also do not block
progress waiting on non-essential decisions; proceed with a stated default
and flag it.
