# Singapore Smart Parking Analytics

**EEM426 Big Data Analytics · Group 03 · Universiti Sains Malaysia**  
Semester 1, 2026/2027 · Tier B, self-collected API data

A driver choosing an HDB carpark can see how many lots are free now. Those spaces may fill before the driver arrives. This project tests whether a forecast can help the driver decide when to check an alternative carpark.

The repository contains the collection scripts, raw observations and execution logs. The group’s PySpark notebook handles cleaning, forecasting and evaluation.

## Forecasting questions

One observation represents one HDB carpark at one scheduled half-hour interval. We use passenger-car lots (type `C`). Occupancy is the fraction of total lots currently occupied.

| Question | Prediction target | Main baseline |
| --- | --- | --- |
| Q1 · How many lots will be available in two hours? | Number of available lots at +120 minutes | Carry forward the current number of free lots |
| Q2 · Will a carpark below 80% occupancy reach at least 80% within one hour? | A crossing at +30 or +60 minutes | Assume occupancy stays unchanged, so no crossing occurs |

The **30-minute collection interval** supports both horizons. For example, a carpark at 75% now, 82% after 30 minutes and 78% after 60 minutes counts as a positive transition. We cannot detect crossings that occur entirely between observations.

Q2 excludes carparks already at or above 80% and requires both future checks. Q1 requires the exact two-hour observation. The two tasks retain separate sets of eligible rows so a missing Q1 outcome does not remove an otherwise valid Q2 example.

## Collection and provenance

The analysis window is 25 November to 21 December 2026, inclusive, in Singapore time (UTC+8). The live collection schedule was disabled after the 11:30 pm run on 21 December. The window includes historical observations retrieved later. Actual coverage depends on successful API responses.

| Source | How it was collected | How it is reported |
| --- | --- | --- |
| Historical parking and weather | `backfill.py` requests earlier observations from the APIs | Report separately as backfilled records |
| Live parking and weather | cron-job.org triggered GitHub Actions every 30 minutes to run `collect.py` | Count saved live records and measure elapsed collection time |
| HDB metadata | Carpark information downloaded as CSV | Reference attributes joined by carpark identifier |

**Velocity** is the number of live parking rows divided by elapsed hours between the first and last live parking collection timestamps. The denominator includes gaps. Historical rows, metadata and weather rows are excluded from the parking arrival rate. A scheduled frequency of two runs per hour does not guarantee two successful snapshots.

### Raw data snapshot

Cells 2.2, 5.7, 7.1 and 7.3 of the Colab notebook report the following results for [dataset revision f549ce8](https://github.com/Chinhauyik/eem426-sg-smart-parking-analytics/tree/f549ce8dcc6bbbad757e4c43b4a9326339a28fb8).

| Source | Parking records | Weather records |
| --- | ---: | ---: |
| Historical backfill | 1,331,259 | 336 |
| Live collection | 1,155,383 | 580 |
| **Total** | **2,486,642** | **916** |

The metadata file contains 2,276 carpark records. These counts precede cleaning. Cell 12.2 checks whether the cleaned parking dataset reaches the project target of one million observations.

Live parking collection ran from 9 December 2026 at 16:53:00 to 21 December 2026 at 23:30:39 Singapore time. The average arrival rate was **3,921.5 live parking records per hour**. Of 591 half-hour slots between the first and last observed slots, 570 contained parking records and 21 were missing (96.45% coverage). A slot can contain more than one run.

## Repository guide

| Path | Purpose |
| --- | --- |
| [collect.py](collect.py) | Retrieve a live parking snapshot and current weather |
| [backfill.py](backfill.py) | Retrieve historical observations and reference information |
| [common.py](common.py) | Shared API, Singapore time, storage and logging helpers |
| [requirements.txt](requirements.txt) | Python dependencies for collection |
| [.github/workflows](.github/workflows) | GitHub Actions workflows for live collection and backfill |
| [data/raw/carpark](data/raw/carpark) | Historical and live parking records in compressed JSON Lines |
| [data/raw/weather](data/raw/weather) | Historical and live weather records in compressed JSON Lines |
| [data/raw/metadata](data/raw/metadata) | HDB carpark information in CSV |
| [logs/collection.log](logs/collection.log) | Collection outcomes, partial runs and failures |

## Data quality and prediction timing

- **Collection gaps.** Review the log and compare observed slots with the expected schedule. Parking and weather requests can succeed independently. A missing snapshot is unknown, even if the previous snapshot showed zero free lots.
- **Cleaning.** Flatten nested lot records, standardise identifiers, check timestamps and reject impossible counts. Separate conflicting readings from repeated identical measurements. Record the before-and-after row count for every cleaning rule.
- **Alignment.** Allow up to five minutes of timing variation around each nominal slot. Make the decision five minutes after the slot and require live parking data to have arrived by then. Match lags and outcomes by carpark and exact slot.
- **Weather.** Use the latest eligible live weather reading observed within the preceding two hours and received by decision time. Keep missing weather flagged. Backfilled weather is retained for audit because its original availability at prediction time cannot be established. A single Singapore weather location may miss local rainfall.
- **Evaluation.** Split by time and exclude training or validation rows whose outcomes cross a split boundary. Fit preprocessing and class weights on training data only. Select models and alert thresholds before scoring the held-out test period.

## Measuring value

For Q1, report the reduction in mean absolute error (MAE) in parking lots and as a percentage of persistence MAE. The group’s 10% reduction goal is a target. Report RMSE and R² alongside MAE.

For Q2, report the percentage of observed transition windows warned in advance (recall), the proportion of alerts followed by a crossing (precision), false alerts and missed transitions. Include the confusion matrix, positive-class F1, ROC-AUC and PR-AUC. Adjacent windows can refer to the same event.

The notebook compares alert policies using an illustrative penalty of two units per missed transition and one per false alarm. Report the difference from persistence per 1,000 decisions. These penalties are assumptions. The dataset does not measure driver search time or financial savings.

## Reproducing the analysis

1. Open the group’s `EEM426_G03_Master_Notebook.ipynb` in Google Colab. The notebook is distributed separately with the project submission.
2. Start a fresh runtime. Keep `FINAL_EVALUATION = False` in Cell 1.9 for development. Section 2 retrieves the repository and records the Git commit. Compare its ID with the reported dataset revision before reproducing results.
3. Run the cells in order. Check the source counts and live arrival rate in Sections 5–7. Review cleaning in Section 11, the parking and weather joins in Cell 12.1 and the cleaned count in Cell 12.2. Leave automated collection disabled.
4. Check the forecast targets in Section 24, the chronological splits in Section 25 and the exported datasets in Section 26.
5. Compare the regression and classification models with persistence in Sections 27–29. Once the models and alert threshold are fixed, set `FINAL_EVALUATION = True` in Cell 1.9 for one final held-out evaluation using the same data.
6. Review the findings, five Vs and output checks in Sections 30–32. Save the processed Parquet tables, split manifest, cleaning summary, data dictionary, figures, both Spark PipelineModels and the alert threshold file from `/content/eem426_outputs/` before disconnecting.

To inspect the collection snapshot locally, run the following commands.

```bash
git clone https://github.com/Chinhauyik/eem426-sg-smart-parking-analytics.git
cd eem426-sg-smart-parking-analytics
git rev-parse HEAD
```

For an earlier snapshot, use `git checkout --detach <recorded-commit-id>` in the local clone. Running the collectors again would retrieve new data.

## Data sources and attribution

- Contains information from the Housing & Development Board’s [Carpark Availability](https://data.gov.sg/datasets/d_ca933a644e55d34fe21f28b8052fac63/view) and [HDB Carpark Information](https://data.gov.sg/datasets/d_23f946fa557947f93a8043bbef41dd09/view), accessed through data.gov.sg during 9–21 December 2026 under the [Singapore Open Data Licence](https://data.gov.sg/open-data-licence).
- Weather data by [Open-Meteo](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The project aligns weather records with parking observations and derives rainfall indicators. See the [API terms](https://open-meteo.com/en/terms) for service usage conditions.

The group derived occupancy rates, time-based features and forecast labels. The forecasts are student research outputs and do not represent official parking guidance.

## Technologies

Python, GitHub Actions, cron-job.org, JSONL with gzip compression, CSV, Google Colab, Apache Spark 4.0.0, PySpark DataFrames, Spark SQL, Spark ML Pipelines, Parquet and Matplotlib.
