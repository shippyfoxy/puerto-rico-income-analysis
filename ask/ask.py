"""Ask questions about Puerto Rico's income data in plain English.

Claude reads the table descriptions, writes SQL, runs it against the local DuckDB
file through one read-only tool, and answers with the numbers it got back. Every
query it runs is printed, so you can check the work.

Setup:
    pip install -r requirements.txt
    ant auth login        # or set ANTHROPIC_API_KEY
    python src/fetch_data.py && python src/build_dataset.py

Use:
    python ask/ask.py "Which states have a lower share of college graduates than Puerto Rico?"
    python ask/ask.py            # interactive mode, type 'exit' to quit
"""
import pathlib
import re
import sys

import anthropic
import duckdb

DB = pathlib.Path(__file__).resolve().parent.parent / "data" / "pr_income.duckdb"
MODEL = "claude-opus-5-5"
MAX_ROWS = 200

con = duckdb.connect(str(DB), read_only=True)

METRICS = ("Metric columns (same in states, states_5y and municipios): population; households; median_hh_income and "
           "median_hh_income_moe (90% margin of error); mean_hh_income (aggregate household income / households); per_capita_income; "
           "median_personal_income (people 15+ with income); median_earnings (workers 16+); median_earnings_fulltime (full-time, "
           "year-round workers); gini (0 to 1); people_in_poverty and poverty_rate (% of people); snap_nap_pct (% of households "
           "receiving SNAP, or NAP in Puerto Rico); cash_assistance_pct and ssi_pct (% of households); medicaid_pct (% of people with "
           "Medicaid or other means-tested public coverage); pop_16plus; lfpr (labor force participation, % of people 16+); "
           "employment_rate (% of people 16+ employed); unemployment_rate (% of civilian labor force); bachelors_pct (% of people 25+ "
           "with a bachelor's degree or higher). Cost of living: owner_pct; owned_free_clear_pct (% of owned homes with no mortgage); "
           "median_gross_rent (monthly, includes utilities paid by renter); rent_recent_movers (median gross rent, moved in 2023 or later, a proxy for market rent); no_cash_rent_pct; rent_2000_plus_pct (share of cash renters paying 2000+); cash_renters; median_rent_pct_income; median_housing_cost (monthly, all "
           "households, includes utilities, taxes and insurance); median_owner_cost_mortgage / _no_mortgage; median_home_value; "
           "rent_burdened_pct, rent_severe_pct, owner_burdened_pct, housing_burdened_pct (% paying 30%+, or 50%+ for severe, of income on "
           "housing); no_vehicle_pct (% of households); commute_car_pct and commute_transit_pct (% of workers not working from home); "
           "work_from_home_pct; commute_minutes (average one-way). Top incomes: mean_income_q1..q5 and mean_income_top5 (average household "
           "income of each fifth and the top 5%), share_top20_pct, share_top5_pct, share_bottom40_pct, top5_lower_limit. People: median_age, "
           "under18_pct, age65plus_pct, age25to44_pct, avg_household_size. The states table also has electric_bill_month, electric_cents_kwh "
           "and electric_kwh_month from EIA-861M (residential, calendar year). Dollar figures are in each survey year's dollars.")

TABLE_NOTES = {
    "states": "Census ACS 1-year estimates, years 2021 to 2025, one row per year and place. abbr is the postal code: 50 states, "
              "'DC', 'PR' (Puerto Rico, from the Puerto Rico Community Survey) and 'US' (the 50 states and DC; Puerto Rico not included). "
              + METRICS,
    "states_5y": "Census ACS 5-year estimates for 2020-2024, same places and metrics as states. Use it when comparing with municipios.",
    "municipios": "Puerto Rico's 78 municipios, Puerto Rico Community Survey 5-year estimates 2020-2024. Same metric columns.",
    "income_brackets": "Share of households in each of 16 income brackets (bracket, ordered by bracket_order), 2025, for every place in states (abbr).",
    "migration": "Moves between Puerto Rico and the 50 states + DC in the past year, by age_group (ordered by age_order), 2021-2025, "
                 "from PRCS tables B07001PR (moved_in_from_us) and B07401PR (moved_out_to_us). net = in minus out. Puerto Rico only.",
    "gdp": "GDP per person by state, 2021-2025: BEA current-dollar GDP (states, US) and World Bank GDP (Puerto Rico), divided by ACS population.",
    "federal": "Federal obligations by state from USAspending.gov (place of performance), fiscal_year 2024 and 2025. program is grants_all "
               "(all grants), medicaid (93.778), snap_nap (SNAP 10.551/10.561, Puerto Rico NAP 10.566), social_security, ssi. "
               "per_resident, per_medicaid_enrollee and per_snap_nap_household use ACS self-reported counts, which undercount Medicaid enrollment in the states (for per-enrollee Medicaid use MACPAC: FY2024 PR $3,293 vs states $10,426). abbr 'US' = sum of the 50 states and DC.",
    "gas": "Monthly average retail price of regular gasoline in $ per gallon: pr_regular (DACO, Puerto Rico) and us_regular (EIA, US).",
    "world": "World Bank World Development Indicators, the latest value per country (latest_year) for each indicator: "
             "NY.GDP.PCAP.CD GDP per person (current US$), NY.GNP.PCAP.CD GNI per person (Atlas, US$), NY.GNP.PCAP.PP.CD GNI per person "
             "(PPP, international $), NY.GDP.MKTP.CD and NY.GNP.MKTP.CD totals, SL.TLF.CACT.ZS labor force participation 15+ "
             "(ILO modeled, %). Puerto Rico is iso3 'PRI'. Countries only, no regional aggregates.",
    "world_series": "The same World Bank indicators by year, 2015 to 2025.",
}


def schema_text() -> str:
    parts = []
    for (table,) in con.execute("select table_name from information_schema.tables order by table_name").fetchall():
        cols = con.execute(
            "select column_name, data_type from information_schema.columns where table_name = ? order by ordinal_position",
            [table],
        ).fetchall()
        col_list = ", ".join(f"{c} {t}" for c, t in cols)
        parts.append(f"- {table}({col_list})\n  {TABLE_NOTES.get(table, '')}")
    return "\n".join(parts)


SYSTEM = f"""You answer questions about income, poverty, public assistance, work and education in Puerto Rico, the US states
and other countries, using a DuckDB database built from Census and World Bank data.

Tables:
{schema_text()}

How to work:
- Use the run_sql tool to get every number you report. Do not answer from memory.
- Write DuckDB SQL. Look at a few rows first if you are unsure what values a column holds.
- In the answer, give the number with its unit, year and source table, then one or two sentences of context.
- Compare like with like: 1-year (states) with 1-year, 5-year (states_5y, municipios) with 5-year.
- When two places differ by less than their margins of error, say the difference may not be meaningful.
- If the data cannot answer the question, say so and say what data would. Mark any explanation that goes beyond the numbers as an interpretation.
- Keep answers short: a few sentences, or a small table when comparing several items."""

_ALLOWED = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


def run_query(query: str) -> str:
    """Run one read-only query and return the result as a text table."""
    if not _ALLOWED.match(query) or ";" in query.strip().rstrip(";"):
        return "Error: only a single SELECT or WITH query is allowed."
    try:
        df = con.execute(query).df()
    except duckdb.Error as e:
        return f"Error: {e}"
    note = ""
    if len(df) > MAX_ROWS:
        note = f"\n({len(df)} rows; showing the first {MAX_ROWS}. Aggregate in SQL for the full picture.)"
        df = df.head(MAX_ROWS)
    return (df.to_string(index=False) if len(df) else "(no rows)") + note


TOOLS = [{
    "name": "run_sql",
    "description": "Run a read-only DuckDB SQL query against the Puerto Rico income database and return the rows as a text table.",
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "A single SELECT (or WITH ... SELECT) statement in DuckDB SQL."}},
        "required": ["query"],
        "additionalProperties": False,
    },
    "strict": True,
}]
MAX_TOOL_ROUNDS = 12


def ask(client: anthropic.Anthropic, question: str, history: list) -> str:
    """One question, answered with as many SQL calls as Claude needs. `history` keeps follow-ups in context."""
    history.append({"role": "user", "content": question})
    for _ in range(MAX_TOOL_ROUNDS):
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            tools=TOOLS,
            messages=history,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if the model declines, the API retries on a fallback model
        )
        history.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "refusal":
            return "The model declined to answer that question."
        calls = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not calls:
            return "\n".join(b.text for b in response.content if b.type == "text").strip()
        results = []
        for call in calls:
            query = call.input.get("query", "") if isinstance(call.input, dict) else ""
            print(f"\n  [sql] {' '.join(query.split())}")
            output = run_query(query)
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": output,
                            "is_error": output.startswith("Error:")})
        history.append({"role": "user", "content": results})
    return "Stopped after too many queries without a final answer. Try a narrower question."


def main() -> None:
    client = anthropic.Anthropic()
    history: list = []
    if len(sys.argv) > 1:
        print(ask(client, " ".join(sys.argv[1:]), history))
        return
    print("Ask about income, poverty, assistance, work and education in Puerto Rico, the states and the world. Type 'exit' to quit.")
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit"}:
            break
        if q:
            print("\n" + ask(client, q, history))


if __name__ == "__main__":
    main()
