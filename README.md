# Puerto Rico income against the 50 states and the world, 2025

The typical Puerto Rico household earns about a third of the US median, and about half of what a typical household earns in Mississippi, the lowest-income state. This project measures that gap from every angle public data allows: median and average household income, income per person, pay for full-time workers, poverty, food and health assistance, labor force participation and college degrees. It ranks Puerto Rico against all 50 states and DC, breaks the island down by its 78 municipios, and places it among the world's countries. It also includes a small tool that answers plain-English questions about the data using Claude.

This is a rebuild, from scratch, of an earlier project of mine comparing Puerto Rico's average and median wages with the US and the world.

**Report (PDF, 14 pages):** [`report/Puerto_Rico_Income_Report.pdf`](report/Puerto_Rico_Income_Report.pdf)

![Report cover](report/pages/page-01.png)

## What the data shows

**1. Income.** Puerto Rico's median household income was $29,272 in 2025, against $84,780 for the US and $59,346 in Mississippi, the lowest state. That is 35% of the US median and 49% of Mississippi's.

**2. Per person, the gap narrows but stays large.** Income per person was $20,203 (43% of the US) and a full-time, year-round worker earned a median $30,632 (48% of US pay). Income is also more unequal than in any state: Puerto Rico's Gini index is 0.531, against 0.519 in New York, the highest state.

![Five ways to measure income](report/pages/page-03.png)

**3. Poverty and the safety net.** 35.3% of residents lived below the federal poverty line, about twice the rate of Louisiana (18.1%), the highest state. 45% of households received food assistance (NAP), against 11.5% receiving SNAP nationally and 19% in New Mexico, the highest state. 43% of people had Medicaid or other means-tested health coverage, against 17% in the US. Federal SSI is generally not available in Puerto Rico, so that share is near zero.

**4. Work.** 47.2% of people 16 and over were working or looking for work, against 63.5% in the US and 53.8% in West Virginia, the lowest state. On the World Bank's comparable measure, Puerto Rico ranks 169 of 184 countries and territories.

**5. College degrees do not close the gap.** 30.9% of Puerto Rico adults hold a bachelor's degree or higher, more than in 8 states. Across the states, degree share and income move together closely (correlation 0.82), and states with a similar degree share have median incomes of $67,000 or more.

![College degrees vs income](report/pages/page-08.png)

**6. Trend.** From 2021 to 2025 Puerto Rico's median grew 32% against 22% for the US, raising it from 32% to 35% of the US median. In dollars the gap still widened, from $47,480 to $55,508.

**7. Municipios.** Over 2020 to 2024, Guaynabo had the highest median household income ($46,731) and Las Marías the lowest ($16,314). Every municipio is below Mississippi's median for the same period ($56,447). 17 of the 78 municipios have a poverty rate above 50%.

**8. The world.** Adjusted for prices (PPP), Puerto Rico's gross national income per person ranks 70 of 196, close to Chile and Uruguay. GDP per person ($40,620) is far higher than GNI per person ($27,320) because about 32% of what is produced on the island is paid out as income to owners and lenders elsewhere.

The report pages are built by `report/build_report.py` straight from the database, so every figure refreshes with the data. The full analysis, with every number printed, is in [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb).

## Data sources

| Source | What it provides |
|---|---|
| [Census ACS table-based summary files](https://www2.census.gov/programs-surveys/acs/summary_file/), 1-year 2021 to 2025 | Income, poverty, assistance, health coverage, labor force and education for the 50 states, DC, Puerto Rico and the US |
| Puerto Rico Community Survey (same files, state code 72), 5-year 2020-2024 | The same measures for Puerto Rico's 78 municipios |
| [World Bank World Development Indicators API](https://data.worldbank.org) | GNI and GDP per person, totals, and labor force participation for every country |

ACS tables used: B01003, B19001, B19013, B19025, B19083, B19301, B06011 / B06011PR, B20002, B20018, B17001, B22001, B19057, B19056, C27007, B23025, B15003. All of it is public. `src/fetch_data.py` downloads everything without an API key; nothing is checked in from a manual download.

## Caveats

- **Plain dollars, no cost-of-living adjustment.** The federal index that compares living costs between states (BEA Regional Price Parities) does not cover Puerto Rico, so incomes are compared in plain dollars. The poverty thresholds are also the same dollar amounts everywhere.
- **Programs differ.** Puerto Rico's food program (NAP) is a fixed federal block grant with its own eligibility rules, and federal SSI is generally not available to Puerto Rico residents. Shares are not like-for-like with SNAP and SSI in the states.
- **Survey estimates have margins of error.** Puerto Rico's 2025 median household income is ±$654 at 90% confidence. Small differences between states may not be meaningful; the Puerto Rico gaps here are far larger.
- **1-year vs 5-year.** Municipio figures are 5-year averages and are compared only with 5-year state figures. There is no 2020 1-year estimate.
- **Two labor force measures.** The Census figure counts ages 16+; the World Bank (ILO modeled) figure counts 15+. They are never mixed in one chart.
- **Inferences are marked.** Statements about causes (for example, why GDP exceeds GNI, or why participation is low) are labeled as interpretation in the report.

## Ask the data questions

`ask/ask.py` lets you ask questions in plain English. Claude gets a description of each table, writes SQL, runs it through a single read-only tool against the local DuckDB file, and answers with the numbers that came back. Every query is printed so you can check the work.

Questions it is built for:

- Which states have a lower share of college graduates than Puerto Rico?
- How does Puerto Rico's median earnings for full-time workers compare with Mississippi's?
- Which municipios have both a poverty rate above 50% and labor force participation under 40%?
- Where does Puerto Rico rank in the world on income per person?

The tool can only run `SELECT` queries, caps results at 200 rows, and tells Claude to answer only from query results.

## How AI was used

I rebuilt this project with Claude Code as a pair programmer. I set the questions, chose what to compare and checked the numbers against the source tables. Claude helped find the Census bulk files, write the download and cleaning scripts, and draft the report pages and this write-up. The Q&A tool uses the Claude API (`claude-opus-5-5`) at run time.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python src/fetch_data.py       # downloads into data/raw/
python src/build_dataset.py    # writes data/processed/*.csv and data/pr_income.duckdb
jupyter notebook notebooks/analysis.ipynb
python report/build_report.py  # needs Google Chrome; writes the PDF

# optional, for the Q&A tool
ant auth login                 # or set ANTHROPIC_API_KEY
python ask/ask.py
```

## Project layout

```
src/fetch_data.py         download Census and World Bank data
src/build_dataset.py      clean into tidy tables + DuckDB
notebooks/analysis.ipynb  analysis and exploratory charts
report/build_report.py    designed 14-page PDF report (LinkedIn carousel size)
charts/                   exported charts
data/processed/           cleaned CSVs (checked in)
ask/ask.py                plain-English Q&A over the data
```
