# Puerto Rico income and cost of living against the 50 states and the world, 2025

The typical Puerto Rico household earns about a third of the US median, and about half of what a typical household earns in Mississippi, the lowest-income state. This project measures that gap from every angle public data allows: median and average household income, income per person, pay for full-time workers, poverty, food and health assistance, labor force participation and college degrees. It then asks whether Puerto Rico's lower costs make up for it, comparing housing, rent burden, electricity, gasoline and transportation with every state, and looks at federal aid, the top 5% of earners, where the island's output goes, and who lives there. It ranks Puerto Rico against all 50 states and DC, breaks the island down by its 78 municipios, and places it among the world's countries. It also includes a small tool that answers plain-English questions about the data using Claude.

This is a rebuild, from scratch, of an earlier project of mine comparing Puerto Rico's average and median wages with the US and the world.

**Report (PDF, 30 pages):** [`report/Puerto_Rico_Income_Report.pdf`](report/Puerto_Rico_Income_Report.pdf)

![Report cover](report/pages/page-01.png)

## What the data shows

**1. Income.** Puerto Rico's median household income was $29,272 in 2025, against $84,780 for the US and $59,346 in Mississippi, the lowest state. That is 35% of the US median and 49% of Mississippi's.

**2. Per person, the gap narrows but stays large.** Income per person was $20,203 (43% of the US) and a full-time, year-round worker earned a median $30,632 (48% of US pay). Income is also more unequal than in any state: Puerto Rico's Gini index is 0.531, against 0.519 in New York, the highest state.

![Five ways to measure income](report/pages/page-03.png)

**Top earners.** The top 5% of households average $240,085 a year, 47 times the bottom 20% ($5,058), a wider gap than any state except DC. The top 20% receive 56% of all household income, the highest share anywhere. The average household income sits 57% above the median (40% in the US), so the median is the better guide to a typical family. The Census publishes the top 5% as its finest cut, so the top 1% is not shown.

**3. Poverty and the safety net.** 35.3% of residents lived below the federal poverty line, about twice the rate of Louisiana (18.1%), the highest of the states and DC. 45% of households received food assistance (NAP), against 11.5% receiving SNAP nationally and 19% in New Mexico, the highest state. 43% of people had Medicaid or other means-tested health coverage, against 17% in the US. Federal SSI is generally not available in Puerto Rico, so that share is near zero.

**Federal aid.** Medicaid spent about $3,293 per full-year enrollee in Puerto Rico in FY2024, against $10,426 in the states (32%) and $6,606 in Hawaii, the lowest state (MACPAC, federal and local spending). Federal funding for the island's Medicaid is a capped block rather than an open-ended match; lower provider payments and narrower benefits also play a part. All federal grants per resident swing with disaster aid: $4,238 in Puerto Rico vs $3,416 in the US in FY2024, but $2,967 vs $3,542 in FY2025 (USAspending.gov).

**4. Work and who lives here.** 47.2% of people 16 and over were working or looking for work, against 63.5% in the US and 53.8% in West Virginia, the lowest state. On the World Bank's comparable measure, Puerto Rico ranks 169 of 184 countries and territories. Puerto Rico's median age (47.3) is older than any state, 26% of residents are 65 or older, and from 2021 to 2025 it lost a net 86,000 people to the states, most of them 18 to 34.

**5. Cost of living: housing is much cheaper in dollars, only a little cheaper relative to pay.** The typical Puerto Rico household spends $389 a month on housing (per household, all homes) (rent or mortgage, utilities, taxes, insurance), about a quarter of the US figure ($1,499) and half of the lowest state. 64% of owned homes have no mortgage, the highest share anywhere, and fewer households are cost burdened (23% pay 30%+ of income on housing, against 34% in the US). But buying is harder: a typical home costs 5.2 years of median income, more than in 38 of the 50 states and DC. Electricity takes 4.7% of median income, more than in any state (US 2.1%). And 95% of commuters drive while 12.5% of households have no vehicle. Gasoline costs about the same per gallon as in the US ($2.98 vs $3.10 in 2025), so a 12-gallon tank takes 6.4% of a week's median income against 2.3% in the US. **Rent today.** Listings tell a different story from the survey: Zillow's Puerto Rico listings average $2,000 a month (about 1,700 homes, Dec 2026), while renters who moved in 2023 or later report a median $662 with utilities ($1,113 in Guaynabo) and HUD's FY2026 two-bedroom fair market rent is $602. Listings are a small, recent slice of the market (under 1% of paying renters); the Census counts every renter, including long-time tenants and public housing, and 40% of renter households pay no cash rent at all. New-mover rent rose 21% from 2021 to 2025. **By who pays what.** Renters pay a median $593 with utilities (US $1,557), owners with a mortgage $887 (US $2,163) and owners without one $176 (US $703); 45% of all households own outright, more than any state. Relative to income the gap mostly closes: the typical renter pays 28% of income (US 31%) and the typical owner with a mortgage 22% (US 22%).

![Housing by who pays what](report/pages/page-18.png)

**6. College degrees do not close the gap.** 30.9% of Puerto Rico adults hold a bachelor's degree or higher, more than in 8 states. Across the states, degree share and income move together closely (correlation 0.82), and states with a similar degree share have median incomes of $67,000 or more.

![College degrees vs income](report/pages/page-19.png)

**7. Trend.** From 2021 to 2025 Puerto Rico's median grew 32% against 22% for the US, raising it from 32% to 35% of the US median. In dollars the gap still widened, from $47,480 to $55,508.

**8. Municipios.** Over 2020 to 2024, Guaynabo had the highest median household income ($46,731) and Las Marías the lowest ($16,314). Every municipio is below Mississippi's median for the same period ($56,447). 17 of the 78 municipios have a poverty rate above 50%.

**9. The world and where the money goes.** Adjusted for prices (PPP), Puerto Rico's gross national income per person ranks 70 of 196, close to Chile and Uruguay. GDP per person ($40,620, already below every state) is far higher than GNI per person ($27,320): about 32% of what is produced on the island is paid out as income to owners and lenders elsewhere. Among countries with 2024 data, only Luxembourg keeps a smaller share of its output; Ireland, with a similar multinational pattern, is next.

![Where the money goes](report/pages/page-24.png)

**10. Prices and taxes.** The World Bank estimates Puerto Rico's consumer price level at about 90% of the US in 2021 (a modeled figure; Puerto Rico did not take part in the 2021 International Comparison Program survey), on about a third of US national income per person. That is 17% to 26% above the typical price level for countries with similar income, depending on whether income is measured as GDP or GNI per person, a pattern most small island economies share. Puerto Rico's 11.5% sales tax (IVU) is above every state's average combined rate (Louisiana 10.13%, US 7.53%, Tax Foundation, July 2026). In fiscal year 2025 individual income tax, corporate income tax and the IVU each brought in about $3 billion of the government's $13.6 billion General Fund revenue (Hacienda). Residents generally pay no federal income tax on island income but do pay Puerto Rico income tax and the same Social Security and Medicare tax. For a single worker in tax year 2025 (after Puerto Rico's work credit and its one-time 2025 relief payment), total income and payroll tax is $3,062 on $30,000 (Mississippi $4,281, Texas $3,766) and $9,900 on $60,000 (Mississippi $11,496, Texas $9,662). Without the 2025 relief, the $60,000 worker would owe $11,196.

The report pages are built by `report/build_report.py` straight from the database, so every figure refreshes with the data. The full analysis, with every number printed, is in [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb).

## Data sources

| Source | What it provides |
|---|---|
| [Census ACS table-based summary files](https://www2.census.gov/programs-surveys/acs/summary_file/), 1-year 2021 to 2025 | Income, poverty, assistance, health coverage, labor force and education for the 50 states, DC, Puerto Rico and the US |
| Puerto Rico Community Survey (same files, state code 72), 5-year 2020-2024 | The same measures for Puerto Rico's 78 municipios |
| [EIA-861M](https://www.eia.gov/electricity/data/eia861m/) `sales_revenue.xlsx` | Residential electricity revenue and customers by state and for Puerto Rico, for the average monthly bill |
| [BEA SAGDP](https://apps.bea.gov/regional/downloadzip.htm) | GDP by state |
| [USAspending.gov API](https://api.usaspending.gov) | Federal grants and program spending by state and territory, FY2024 and FY2025 |
| [DACO](https://www.daco.pr.gov) and [EIA](https://www.eia.gov/petroleum/gasdiesel/) | Monthly gasoline prices, Puerto Rico and US |
| [HUD Fair Market Rents FY2026](https://www.huduser.gov/portal/datasets/fmr.html), via [NLIHC Out of Reach 2026](https://nlihc.org/oor) | Two-bedroom fair market rent, Puerto Rico and San Juan area |
| [Zillow Rental Manager](https://www.zillow.com/rental-manager/market-trends/pr) | Average asking rent of current Puerto Rico listings, Dec 9, 2026 (a snapshot, typed into the report script) |
| [MACPAC MACStats Exhibit 23](https://www.macpac.gov/macstats/) | Medicaid benefit spending per full-year enrollee by state and territory, FY2024 (typed into the report script) |
| [Departamento de Hacienda](https://hacienda.pr.gov) FY2025 revenue close, [Tax Foundation](https://taxfoundation.org/data/all/state/2026-sales-tax-rates-midyear/) and [PwC Tax Summaries](https://taxsummaries.pwc.com/puerto-rico) | General Fund revenue by tax, sales tax rates (typed into the report script) |
| [World Bank World Development Indicators API](https://data.worldbank.org) | GNI and GDP per person, totals, and labor force participation for every country |

ACS tables used: B01003, B19001, B19013, B19025, B19083, B19301, B06011 / B06011PR, B20002, B20018, B17001, B22001, B19057, B19056, C27007, B23025, B15003, and for costs B25003, B25063, B25064, B25113, B25071, B25070, B25091, B25088, B25105, B25077, B25081, B25044, B08301, B08013, B08303, and for top incomes and people B19080, B19081, B19082, B01001, B01002, B25010, B07001PR, B07401PR. All of it is public. `src/fetch_data.py` downloads everything without an API key; nothing is checked in from a manual download.

## Caveats

- **Plain dollars, no cost-of-living adjustment.** The federal index that compares living costs between states (BEA Regional Price Parities) does not cover Puerto Rico, so incomes are compared in plain dollars. The poverty thresholds are also the same dollar amounts everywhere.
- **No full spending data.** The federal surveys of household spending and prices (BLS Consumer Expenditure Survey, BEA consumer spending by state) do not cover Puerto Rico, so the report compares the large costs measured the same way everywhere (housing, utilities, electricity, commuting, plus gasoline from DACO) and does not compare food or car prices.
- **Federal spending** is USAspending obligations by place of performance, which can differ from cash paid out; per-person figures use ACS counts of people covered.
- **Programs differ.** Puerto Rico's food program (NAP) is a fixed federal block grant with its own eligibility rules, and federal SSI is generally not available to Puerto Rico residents. Shares are not like-for-like with SNAP and SSI in the states.
- **Price levels.** Puerto Rico's consumer price level is a World Bank model estimate for 2021, not a price survey, and it moved from 105 (2017) to 90 (2021) on the same series, so treat it as approximate.
- **Market rents.** Zillow's downloadable rent index (ZORI) has no Puerto Rico rows at any level, so the report uses the average asking rent shown on Zillow Rental Manager (a snapshot of current listings). HUD's site blocks automated downloads, so FY2026 fair market rents are taken from the tables NLIHC publishes in Out of Reach 2026.
- **Survey estimates have margins of error.** Puerto Rico's 2025 median household income is ±$654 at 90% confidence. Small differences between states may not be meaningful; the Puerto Rico gaps here are far larger.
- **1-year vs 5-year.** Municipio figures are 5-year averages and are compared only with 5-year state figures. There is no 2020 1-year estimate.
- **Two labor force measures.** The Census figure counts ages 16+; the World Bank (ILO modeled) figure counts 15+. They are never mixed in one chart.
- **Inferences are marked.** Statements about causes (for example, why GDP exceeds GNI, or why participation is low) are labeled as interpretation in the report.

## Ask the data questions

`ask/ask.py` lets you ask questions in plain English. Claude gets a description of each table, writes SQL, runs it through a single read-only tool against the local DuckDB file, and answers with the numbers that came back. Every query is printed so you can check the work.

Questions it is built for:

- Which states have a lower share of college graduates than Puerto Rico?
- How does Puerto Rico's median earnings for full-time workers compare with Mississippi's?
- How much federal Medicaid money per enrollee went to Puerto Rico compared with Mississippi?
- Which states have a higher electricity bill as a share of income than Puerto Rico?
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
src/fetch_data.py         download Census, EIA, BEA, USAspending, DACO and World Bank data
src/build_dataset.py      clean into tidy tables + DuckDB
notebooks/analysis.ipynb  analysis and exploratory charts
report/build_report.py    designed 30-page PDF report (LinkedIn carousel size)
charts/                   exported charts
data/processed/           cleaned CSVs (checked in)
ask/ask.py                plain-English Q&A over the data
```

## Copyright

© 2026 Eduardo Bonilla. All rights reserved. The report, analysis, writing and design are my own work. The underlying data comes from the public sources listed above. You may share the report unchanged with credit to the author.
