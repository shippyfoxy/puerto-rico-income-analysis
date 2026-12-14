"""Clean the raw downloads into tidy tables: data/processed/*.csv and data/pr_income.duckdb.

Tables
- states:          one row per year (2021-2025) and place: 50 states, DC, Puerto Rico, US.
                   Includes housing, transportation and EIA electricity bill columns.
- municipios:      Puerto Rico's 78 municipios, ACS 5-year 2020-2024.
- states_5y:       the states, Puerto Rico and the US for the same 5-year period.
- income_brackets: households by income bracket, 2025, every place.
- migration:       moves between Puerto Rico and the states in the past year, by age, 2021-2025.
- gdp:             GDP per person by state (BEA) and for Puerto Rico (World Bank), 2021-2025.
- federal:         federal spending by state, fiscal years 2024-2025 (USAspending), per resident and per recipient.
- gas:             monthly average regular gasoline price, Puerto Rico (DACO) and US (EIA).
- world:           latest World Bank value per country and indicator.
- world_series:    World Bank values 2015-2025.

Run:  python src/build_dataset.py
"""
import json
import pathlib

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
ACS = RAW / "acs"
OUT.mkdir(parents=True, exist_ok=True)

geos = pd.read_csv(ACS / "geos_5y2024.txt", sep="|", dtype=str, usecols=["STUSAB", "GEO_ID", "NAME"])
NAME = dict(zip(geos.GEO_ID, geos.NAME.str.replace(" Municipio, Puerto Rico", "", regex=False)))
ABBR = dict(zip(geos.GEO_ID, geos.STUSAB))
ABBR["0100000US"] = "US"


def load(prefix: str, table: str, keep) -> pd.DataFrame:
    df = pd.read_csv(ACS / f"{prefix}_{table.lower()}.dat", sep="|", dtype={"GEO_ID": str})
    df = df[df.GEO_ID.map(keep)].set_index("GEO_ID")
    est = df[[c for c in df.columns if "_E" in c]].apply(pd.to_numeric, errors="coerce")
    est.columns = [int(c.split("_E")[1]) for c in est.columns]  # line number
    return est


def metrics(prefix: str, keep) -> pd.DataFrame:
    T = lambda t: load(prefix, t, keep)
    m = pd.DataFrame(index=T("B01003").index)
    m["population"] = T("B01003")[1]
    inc = T("B19001")
    m["households"] = inc[1]
    m["median_hh_income"] = T("B19013")[1]
    moe = pd.read_csv(ACS / f"{prefix}_b19013.dat", sep="|", dtype={"GEO_ID": str}).set_index("GEO_ID")["B19013_M001"]
    m["median_hh_income_moe"] = pd.to_numeric(moe, errors="coerce")  # 90% margin of error
    m["mean_hh_income"] = T("B19025")[1] / inc[1]
    m["per_capita_income"] = T("B19301")[1]
    # B06011 covers the states; Puerto Rico's equivalent is B06011PR.
    m["median_personal_income"] = T("B06011")[1].combine_first(T("B06011PR")[1])
    m["median_earnings"] = T("B20002")[1]
    m["median_earnings_fulltime"] = T("B20018")[1]
    m["gini"] = T("B19083")[1]
    pov = T("B17001")
    m["people_in_poverty"] = pov[2]
    m["poverty_rate"] = pov[2] / pov[1] * 100
    snap = T("B22001")
    m["snap_nap_pct"] = snap[2] / snap[1] * 100
    pa = T("B19057")
    m["cash_assistance_pct"] = pa[2] / pa[1] * 100
    ssi = T("B19056")
    m["ssi_pct"] = ssi[2] / ssi[1] * 100
    med = T("C27007")
    m["medicaid_pct"] = med[[4, 7, 10, 14, 17, 20]].sum(axis=1) / med[1] * 100
    emp = T("B23025")
    m["pop_16plus"] = emp[1]
    m["lfpr"] = emp[2] / emp[1] * 100
    m["employment_rate"] = emp[4] / emp[1] * 100
    m["unemployment_rate"] = emp[5] / emp[3] * 100
    ed = T("B15003")
    # The 2025 table has 23 lines (bachelor's on line 20); earlier years have 25 (line 22).
    first_ba = 20 if ed.columns.max() == 23 else 22
    m["bachelors_pct"] = ed[[c for c in ed.columns if c >= first_ba]].sum(axis=1) / ed[1] * 100
    # ---- cost of living ----
    ten = T("B25003")
    m["owner_pct"] = ten[2] / ten[1] * 100
    mort = T("B25081")
    m["owned_free_clear_pct"] = mort[9] / mort[1] * 100          # share of owned homes with no mortgage
    m["median_gross_rent"] = T("B25064")[1]                       # rent plus utilities the renter pays
    m["median_rent_pct_income"] = T("B25071")[1]
    m["median_housing_cost"] = T("B25105")[1]                     # monthly, owners and renters together
    m["rent_recent_movers"] = T("B25113")[2].where(lambda v: v > 0)                     # median gross rent, moved in 2023 or later
    gr = T("B25063")
    m["no_cash_rent_pct"] = gr[27] / gr[1] * 100                  # renters who pay no cash rent
    m["rent_2000_plus_pct"] = gr[[23, 24, 25, 26]].sum(axis=1) / gr[2] * 100   # cash renters paying $2,000+
    m["cash_renters"] = gr[2]
    oc = T("B25088")
    m["median_owner_cost_mortgage"] = oc[2]
    m["median_owner_cost_no_mortgage"] = oc[3]
    m["median_home_value"] = T("B25077")[1]
    oc_pct = T("B25092")
    m["owner_cost_pct_mortgage"] = oc_pct[2].where(lambda v: v > 0)
    m["owner_cost_pct_no_mortgage"] = oc_pct[3].where(lambda v: v > 0)
    ti = T("B25119")
    m["owner_median_income"] = ti[2]
    m["renter_median_income"] = ti[3]
    r = T("B25070")
    m["rent_burdened_pct"] = r[[7, 8, 9, 10]].sum(axis=1) / (r[1] - r[11]) * 100   # paying 30%+ of income on rent
    m["rent_severe_pct"] = r[10] / (r[1] - r[11]) * 100                             # paying 50%+
    o = T("B25091")
    m["owner_burdened_pct"] = o[[8, 9, 10, 11, 19, 20, 21, 22]].sum(axis=1) / (o[1] - o[12] - o[23]) * 100
    m["housing_burdened_pct"] = ((r[[7, 8, 9, 10]].sum(axis=1) + o[[8, 9, 10, 11, 19, 20, 21, 22]].sum(axis=1))
                                 / (r[1] - r[11] + o[1] - o[12] - o[23]) * 100)
    v = T("B25044")
    m["no_vehicle_pct"] = (v[3] + v[10]) / v[1] * 100
    w = T("B08301")
    m["commute_car_pct"] = w[2] / (w[1] - w[21]) * 100            # of workers who do not work from home
    m["commute_transit_pct"] = w[10] / (w[1] - w[21]) * 100
    m["work_from_home_pct"] = w[21] / w[1] * 100
    m["commute_minutes"] = T("B08013")[1] / T("B08303")[1]
    # ---- top incomes ----
    qm = T("B19081")
    for i, k in enumerate(["q1", "q2", "q3", "q4", "q5", "top5"], 1):
        m[f"mean_income_{k}"] = qm[i]
    qs = T("B19082")
    m["share_top20_pct"] = qs[5]  # already a percent
    m["share_top5_pct"] = qs[6]
    m["share_bottom40_pct"] = qs[1] + qs[2]
    m["top5_lower_limit"] = T("B19080")[5]
    # ---- who lives here ----
    m["median_age"] = T("B01002")[1]
    a = T("B01001")
    m["under18_pct"] = a[[3, 4, 5, 6, 27, 28, 29, 30]].sum(axis=1) / a[1] * 100
    m["age65plus_pct"] = a[[20, 21, 22, 23, 24, 25, 44, 45, 46, 47, 48, 49]].sum(axis=1) / a[1] * 100
    m["age25to44_pct"] = a[[11, 12, 13, 14, 35, 36, 37, 38]].sum(axis=1) / a[1] * 100
    m["avg_household_size"] = T("B25010")[1]
    m.insert(0, "name", m.index.map(NAME))
    return m


is_state = lambda g: g == "0100000US" or (g.startswith("0400000US") and len(g) == 11)
frames = []
for y in range(2021, 2026):
    m = metrics(f"1y{y}", is_state)
    m.insert(0, "year", y)
    frames.append(m)
states = pd.concat(frames).reset_index().rename(columns={"GEO_ID": "geo_id"})
states.insert(2, "abbr", states.geo_id.map(ABBR))
states.loc[states.abbr == "US", "name"] = "United States"

muni = metrics("5y2024", lambda g: g.startswith("0500000US72")).reset_index().rename(columns={"GEO_ID": "geo_id", "name": "municipio"})
muni.insert(0, "period", "2020-2024")
# Same 5-year period for the states, so municipios can be compared with them fairly.
states5 = metrics("5y2024", is_state).reset_index().rename(columns={"GEO_ID": "geo_id"})
states5.insert(1, "abbr", states5.geo_id.map(ABBR))
states5.insert(0, "period", "2020-2024")

b = load("1y2025", "B19001", is_state)
labels = ["Under $10K", "$10K-15K", "$15K-20K", "$20K-25K", "$25K-30K", "$30K-35K", "$35K-40K", "$40K-45K",
          "$45K-50K", "$50K-60K", "$60K-75K", "$75K-100K", "$100K-125K", "$125K-150K", "$150K-200K", "$200K+"]
br = b[list(range(2, 18))]
br.columns = labels
brackets = (br.div(b[1], axis=0) * 100).reset_index().melt(id_vars="GEO_ID", var_name="bracket", value_name="pct_households")
brackets.insert(0, "abbr", brackets.GEO_ID.map(ABBR))
brackets["bracket_order"] = brackets.bracket.map({l: i for i, l in enumerate(labels)})
brackets = brackets.drop(columns="GEO_ID").assign(year=2025)

# World Bank
WB = RAW / "worldbank"
meta = pd.DataFrame([{"iso3": c["id"], "country": c["name"], "region": c["region"]["value"],
                      "income_level": c["incomeLevel"]["value"]} for c in json.loads((WB / "countries.json").read_text())])
meta = meta[meta.region != "Aggregates"]
rows = []
for f in WB.glob("*.json"):
    if f.name == "countries.json":
        continue
    for r in json.loads(f.read_text()):
        if r["value"] is not None:
            rows.append({"iso3": r["countryiso3code"], "indicator": r["indicator"]["id"], "year": int(r["date"]), "value": r["value"]})
series = pd.DataFrame(rows).merge(meta, on="iso3")  # drops aggregates such as "World"
series = series[["iso3", "country", "region", "income_level", "indicator", "year", "value"]].sort_values(["indicator", "iso3", "year"])
latest = series.sort_values("year").groupby(["iso3", "indicator"]).tail(1).sort_values(["indicator", "value"], ascending=[True, False])
latest = latest.rename(columns={"year": "latest_year"})

# EIA-861M: average residential electricity bill per month, by state, calendar year
SECTORS = ["residential", "commercial", "industrial", "transportation", "total"]
FIELDS = ["revenue_thousand_usd", "sales_mwh", "customers", "price_cents_kwh"]


def eia_sheet(sheet: str, state_col: bool) -> pd.DataFrame:
    """EIA sheets have a 3-row header (sector / measure / unit); keep residential revenue and customers."""
    df = pd.read_excel(RAW / "eia861m_sales_revenue.xlsx", sheet, header=None, skiprows=3)
    df.columns = (["year", "month", "state", "status"] if state_col else ["year", "month", "status"]) + \
                 [f"{a}|{f}" for a in SECTORS for f in FIELDS]
    df = df[pd.to_numeric(df.year, errors="coerce").notna() & pd.to_numeric(df.month, errors="coerce").notna()]
    if not state_col:
        df["state"] = "US"
    out = pd.DataFrame({"year": df.year.astype(int), "abbr": df.state,
                        "rev": pd.to_numeric(df["residential|revenue_thousand_usd"], errors="coerce"),
                        "mwh": pd.to_numeric(df["residential|sales_mwh"], errors="coerce"),
                        "cust": pd.to_numeric(df["residential|customers"], errors="coerce")})
    return out


eia = pd.concat([eia_sheet("Monthly-States", True), eia_sheet("Monthly-Ter", True), eia_sheet("US-YTD", False)])
eia = eia[eia.abbr.isin(states.abbr)]
g = eia.groupby(["year", "abbr"]).agg(rev=("rev", "sum"), mwh=("mwh", "sum"), cust=("cust", "mean"), n=("rev", "size")).reset_index()
g = g[g.n == 12]
g["electric_bill_month"] = g.rev * 1000 / g.cust / 12
g["electric_cents_kwh"] = g.rev / g.mwh * 100
g["electric_kwh_month"] = g.mwh * 1000 / g.cust / 12
states = states.merge(g[["year", "abbr", "electric_bill_month", "electric_cents_kwh", "electric_kwh_month"]], on=["year", "abbr"], how="left")

# Migration between Puerto Rico and the 50 states + DC (Puerto Rico Community Survey; PR only)
AGES = ["1-4", "5-17", "18-19", "20-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75+"]
mig = []
for y in range(2021, 2026):
    inn = load(f"1y{y}", "B07001PR", lambda g: g == "0400000US72").iloc[0]
    out = load(f"1y{y}", "B07401PR", lambda g: g == "0400000US72").iloc[0]
    for i, age in enumerate(AGES):
        mig.append({"year": y, "age_group": age, "age_order": i, "moved_in_from_us": inn[66 + i], "moved_out_to_us": out[66 + i]})
migration = pd.DataFrame(mig)
migration["net"] = migration.moved_in_from_us - migration.moved_out_to_us

# BEA GDP by state (current dollars) and Puerto Rico GDP from the World Bank
bea = pd.read_csv(RAW / "bea_sagdp1.csv", encoding="latin1")
bea = bea[bea.LineCode == 3]
name_to_abbr = {v: ABBR[k] for k, v in NAME.items() if k.startswith("0400000US") or k == "0100000US"} | {"United States": "US"}
years = [c for c in bea.columns if c.strip().isdigit()]
gdp = bea.melt(id_vars="GeoName", value_vars=years, var_name="year", value_name="gdp_millions")
gdp["abbr"] = gdp.GeoName.str.strip().map(name_to_abbr)
gdp = gdp.dropna(subset=["abbr"])
gdp["year"] = gdp.year.astype(int)
gdp["gdp_millions"] = pd.to_numeric(gdp.gdp_millions, errors="coerce")
gdp = gdp[gdp.year >= 2021][["year", "abbr", "gdp_millions"]]
wb_rows = [json.loads((RAW / "worldbank" / "NY.GDP.MKTP.CD.json").read_text())]
prg = [{"year": int(r["date"]), "abbr": "PR", "gdp_millions": r["value"] / 1e6} for r in wb_rows[0]
       if r["countryiso3code"] == "PRI" and r["value"] is not None and int(r["date"]) >= 2021]
gdp = pd.concat([gdp, pd.DataFrame(prg)])
gdp = gdp.merge(states[["year", "abbr", "population"]], on=["year", "abbr"], how="inner")
gdp["gdp_per_person"] = gdp.gdp_millions * 1e6 / gdp.population
gdp["source"] = gdp.abbr.map(lambda a: "World Bank (Puerto Rico Planning Board)" if a == "PR" else "BEA")

# Federal spending by state (USAspending, obligations by place of performance)
fed = []
for f in sorted((RAW / "usaspending").glob("fy*.json")):
    fy, prog = f.stem.split("_", 1)
    for r in json.loads(f.read_text())["results"]:
        fed.append({"fiscal_year": int(fy[2:]), "program": prog, "abbr": r["shape_code"], "amount_usd": r["aggregated_amount"]})
federal = pd.DataFrame(fed)
federal = federal[federal.abbr.isin(states.abbr)]
pop = states[["year", "abbr", "population", "households", "medicaid_pct", "snap_nap_pct"]].rename(columns={"year": "fiscal_year"})
federal = federal.merge(pop, on=["fiscal_year", "abbr"], how="left")
federal["per_resident"] = federal.amount_usd / federal.population
federal["per_medicaid_enrollee"] = (federal.amount_usd / (federal.population * federal.medicaid_pct / 100)).where(federal.program == "medicaid")
federal["per_snap_nap_household"] = (federal.amount_usd / (federal.households * federal.snap_nap_pct / 100)).where(federal.program == "snap_nap")
federal = federal.drop(columns=["medicaid_pct", "snap_nap_pct", "households"])
# Sum over the states only (exclude PR) for the US row
st_only = federal[~federal.abbr.isin(["PR", "US"])].groupby(["fiscal_year", "program"]).amount_usd.sum().reset_index()
us_row = st_only.merge(pop[pop.abbr == "US"], on="fiscal_year").assign(abbr="US")
us_row["per_resident"] = us_row.amount_usd / us_row.population
us_row["per_medicaid_enrollee"] = (us_row.amount_usd / (us_row.population * us_row.medicaid_pct / 100)).where(us_row.program == "medicaid")
us_row["per_snap_nap_household"] = (us_row.amount_usd / (us_row.households * us_row.snap_nap_pct / 100)).where(us_row.program == "snap_nap")
federal = pd.concat([federal[federal.abbr != "US"], us_row[federal.columns]]).sort_values(["fiscal_year", "program", "abbr"])

# Gasoline: Puerto Rico (DACO, cents per gallon) and US average (EIA, $ per gallon), regular grade
g = pd.read_excel(RAW / "daco_gas_prices.xlsx", header=None, skiprows=2)
g = g[pd.to_datetime(g[0], errors="coerce").notna()]
prgas = pd.DataFrame({"month": pd.to_datetime(g[0]).dt.to_period("M").dt.to_timestamp(), "pr_regular": pd.to_numeric(g[2]) / 100})
e = pd.read_excel(RAW / "eia_us_regular_gasoline.xls", sheet_name="Data 1", header=None, skiprows=3)
usgas = pd.DataFrame({"month": pd.to_datetime(e[0]).dt.to_period("M").dt.to_timestamp(), "us_regular": pd.to_numeric(e[1], errors="coerce")})
gas = prgas.merge(usgas, on="month", how="inner").sort_values("month")

tables = {"states": states, "municipios": muni, "states_5y": states5, "income_brackets": brackets, "migration": migration, "gdp": gdp, "federal": federal, "gas": gas, "world": latest, "world_series": series}
con = duckdb.connect(str(ROOT / "data" / "pr_income.duckdb"))
for name, df in tables.items():
    df = df.round(3) if "month" not in df else df
    df.to_csv(OUT / f"{name}.csv", index=False)
    con.register("tmp", df)
    con.execute(f"create or replace table {name} as select * from tmp")
    con.unregister("tmp")
    print(f"{name}: {len(df):,} rows")
con.close()
