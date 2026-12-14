"""Download the public data this project uses into data/raw/.

Sources
- U.S. Census Bureau, American Community Survey (ACS) table-based summary files,
  www2.census.gov/programs-surveys/acs/summary_file/. The ACS covers the 50 states
  and DC; the Puerto Rico Community Survey (PRCS) is the same survey run in Puerto
  Rico, and its results sit in the same files under state code 72.
    * 1-year estimates, 2021 to 2025: states, Puerto Rico and the US.
    * 5-year estimates, 2020 to 2024: Puerto Rico's 78 municipios.
  The summary files need no API key (api.census.gov now does).
- U.S. Energy Information Administration, EIA-861M sales_revenue.xlsx: monthly
  residential electricity revenue and customers for every state and Puerto Rico,
  used for the average monthly electricity bill.
- U.S. Bureau of Economic Analysis (BEA), SAGDP.zip: GDP by state.
- USAspending.gov API: federal grants and program spending by state and territory.
- Puerto Rico Department of Consumer Affairs (DACO): monthly average gasoline
  prices in Puerto Rico; EIA monthly US average regular gasoline price.
- World Bank, World Development Indicators API (api.worldbank.org): income per
  person and labor force participation for every country, Puerto Rico included.

Run:  python src/fetch_data.py
"""
import json
import pathlib
import urllib.request

RAW = pathlib.Path(__file__).resolve().parent.parent / "data" / "raw"
SF = "https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF"

# ACS tables used (B = detailed table, C = collapsed table)
TABLES = {
    "B01003": "Total population",
    "B19001": "Households by income bracket",
    "B19013": "Median household income",
    "B19025": "Aggregate household income (for the mean)",
    "B19083": "Gini index of income inequality",
    "B19301": "Per capita income",
    "B06011": "Median income of people 15+ with income (states)",
    "B06011PR": "Median income of people 15+ with income (Puerto Rico version of B06011)",
    "B20002": "Median earnings of workers 16+",
    "B20018": "Median earnings of full-time, year-round workers",
    "B17001": "Poverty status",
    "B22001": "Households receiving SNAP (NAP in Puerto Rico)",
    "B19057": "Households with cash public assistance income",
    "B19056": "Households with Supplemental Security Income (SSI)",
    "C27007": "Medicaid / means-tested public health coverage",
    "B23025": "Employment status (labor force)",
    "B15003": "Educational attainment, 25 and over",
    # cost of living
    "B25003": "Tenure (owners vs renters)",
    "B25063": "Gross rent brackets (renter households)",
    "B25113": "Median gross rent by year the householder moved in (recent movers approximate market rent)",
    "B25064": "Median gross rent (rent plus utilities paid by the renter)",
    "B25071": "Median gross rent as a share of household income",
    "B25070": "Gross rent as a share of household income, brackets",
    "B25091": "Owner costs as a share of household income, brackets",
    "B25088": "Median monthly owner costs, with and without a mortgage",
    "B25092": "Median owner costs as a share of household income, with and without a mortgage",
    "B25119": "Median household income by tenure (owners vs renters)",
    "B25105": "Median monthly housing costs, all households",
    "B25077": "Median home value",
    "B25081": "Mortgage status",
    "B25044": "Vehicles available per household",
    "B08301": "How workers get to work",
    "B08013": "Aggregate travel time to work",
    "B08303": "Workers by travel time to work",
    # top incomes and who lives here
    "B19080": "Household income quintile upper limits and top 5% lower limit",
    "B19081": "Mean household income of each quintile and the top 5%",
    "B19082": "Share of all household income by quintile and top 5%",
    "B01002": "Median age",
    "B01001": "Population by sex and age",
    "B25010": "Average household size",
    "B07001PR": "Movers into Puerto Rico in the past year, by age (Puerto Rico only)",
    "B07401PR": "Movers out of Puerto Rico in the past year, by age (Puerto Rico only)",
}
ONE_YEAR = range(2021, 2026)  # 2020 1-year was not released as standard estimates
FIVE_YEAR = 2024             # 2020-2024 5-year, latest released at time of writing

WB_INDICATORS = {
    "NY.GDP.PCAP.CD": "GDP per person, current US$",
    "NY.GNP.PCAP.CD": "GNI per person, Atlas method, current US$",
    "NY.GNP.PCAP.PP.CD": "GNI per person, PPP, current international $",
    "NY.GDP.MKTP.CD": "GDP, current US$ (total)",
    "NY.GNP.MKTP.CD": "GNI, current US$ (total)",
    "SL.TLF.CACT.ZS": "Labor force participation rate, 15+, ILO modeled estimate",
    "PA.NUS.PRVT.PP": "PPP conversion factor, private consumption (local currency per international $)",
    "PA.NUS.FCRF": "Official exchange rate (local currency per US$)",
}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "pr-income-analysis"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def fetch_acs() -> None:
    out = RAW / "acs"
    out.mkdir(parents=True, exist_ok=True)
    for y in ONE_YEAR:
        for t in TABLES:
            f = out / f"1y{y}_{t.lower()}.dat"
            if not f.exists():
                f.write_bytes(get(f"{SF.format(y=y)}/data/1YRData/acsdt1y{y}-{t.lower()}.dat"))
        print(f"ACS 1-year {y}: {len(TABLES)} tables")
    # 5-year files hold every tract and block group (tens of MB each), so keep
    # only the US, the states and Puerto Rico's municipios.
    for t in TABLES:
        f = out / f"5y{FIVE_YEAR}_{t.lower()}.dat"
        if f.exists():
            continue
        lines = get(f"{SF.format(y=FIVE_YEAR)}/data/5YRData/acsdt5y{FIVE_YEAR}-{t.lower()}.dat").decode().splitlines()
        keep = [lines[0]] + [l for l in lines[1:] if l.startswith(("0100000US|", "0400000US", "0500000US72"))]
        f.write_text("\n".join(keep) + "\n")
    print(f"ACS 5-year {FIVE_YEAR}: {len(TABLES)} tables (US, states, PR municipios)")
    for name, url in {
        "shells_1y2025.txt": f"{SF.format(y=2025)}/documentation/ACS20251YR_Table_Shells.txt",
        "geos_5y2024.txt": f"{SF.format(y=2024)}/documentation/Geos20245YR.txt",
    }.items():
        (out / name).write_bytes(get(url))


def fetch_eia() -> None:
    out = RAW / "eia861m_sales_revenue.xlsx"
    out.write_bytes(get("https://www.eia.gov/electricity/data/eia861m/xls/sales_revenue.xlsx"))
    print(f"EIA-861M -> {out.name}")


def fetch_bea() -> None:
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(get("https://apps.bea.gov/regional/zip/SAGDP.zip")))
    name = next(n for n in z.namelist() if n.startswith("SAGDP1__ALL_AREAS"))
    (RAW / "bea_sagdp1.csv").write_bytes(z.read(name))
    print(f"BEA -> bea_sagdp1.csv ({name})")


# Federal fiscal years and the programs compared (Assistance Listing numbers)
USASPENDING_FY = [2024, 2025]
USASPENDING_QUERIES = {
    "grants_all": {"award_type_codes": ["02", "03", "04", "05"]},
    "medicaid": {"program_numbers": ["93.778"]},
    "snap_nap": {"program_numbers": ["10.551", "10.561", "10.566"]},  # SNAP benefits and admin; NAP for Puerto Rico
    "social_security": {"program_numbers": ["96.001", "96.002", "96.004"]},
    "ssi": {"program_numbers": ["96.006"]},
}


def fetch_usaspending() -> None:
    out = RAW / "usaspending"
    out.mkdir(parents=True, exist_ok=True)
    for fy in USASPENDING_FY:
        for name, f in USASPENDING_QUERIES.items():
            body = {"scope": "place_of_performance", "geo_layer": "state",
                    "filters": {"time_period": [{"start_date": f"{fy - 1}-10-01", "end_date": f"{fy}-09-30"}], **f}}
            req = urllib.request.Request("https://api.usaspending.gov/api/v2/search/spending_by_geography/",
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                                   "User-Agent": "pr-income-analysis"})
            with urllib.request.urlopen(req, timeout=300) as r:
                (out / f"fy{fy}_{name}.json").write_bytes(r.read())
    print(f"USAspending: {len(USASPENDING_QUERIES)} queries x {len(USASPENDING_FY)} fiscal years")


def fetch_gas() -> None:
    (RAW / "daco_gas_prices.xlsx").write_bytes(get(
        "https://docs.pr.gov/files/DACO/Gasolina/Precios%20Promedio%20Mensual%20al%20Consumidor/Precios-Promedios-de-Gasolina-y-Diesel.xlsx"))
    (RAW / "eia_us_regular_gasoline.xls").write_bytes(get("https://www.eia.gov/dnav/pet/hist_xls/EMM_EPMR_PTE_NUS_DPGm.xls"))
    print("Gas prices: DACO (Puerto Rico) and EIA (US)")


def fetch_world_bank() -> None:
    out = RAW / "worldbank"
    out.mkdir(parents=True, exist_ok=True)
    for code in WB_INDICATORS:
        rows = json.loads(get(f"https://api.worldbank.org/v2/country/all/indicator/{code}?format=json&date=2015:2025&per_page=20000"))[1]
        (out / f"{code}.json").write_text(json.dumps(rows))
    meta = json.loads(get("https://api.worldbank.org/v2/country?format=json&per_page=400"))[1]
    (out / "countries.json").write_text(json.dumps(meta))
    print(f"World Bank: {len(WB_INDICATORS)} indicators, {len(meta)} countries and aggregates")


if __name__ == "__main__":
    fetch_acs()
    fetch_eia()
    fetch_bea()
    fetch_usaspending()
    fetch_gas()
    fetch_world_bank()
