"""Build the LinkedIn report: report/pr_income_report.html -> PDF + page PNGs.

Pages are 1080 x 1350 px (LinkedIn document/carousel size). Every number on a
page is computed here from data/pr_income.duckdb, so rerunning after a data
refresh updates the report.

Run:  python report/build_report.py   (needs Google Chrome for the PDF)
"""
import html
import pathlib
import shutil
import subprocess

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "report"
con = duckdb.connect(str(ROOT / "data" / "pr_income.duckdb"), read_only=True)
sql = lambda q: con.sql(q).df()

# Palette (newspaper graphics desk), shared with the Puerto Rico power report:
# Puerto Rico in claret, the US in teal, other states in a muted tone.
BG, INK, INK2, RULE = "#ffe3dc", "#1a1817", "#5a4e4a", "#e8c3b8"
PR, US, PALE, OTHER = "#990f3d", "#0d7680", "#f2b8a8", "#c9a59b"
W = 952  # chart width inside a page (1080 - 2 * 64 margin)

esc = html.escape


def fmt(v, d=0):
    return f"{v:,.{d}f}"


money = lambda v: f"${v:,.0f}"
pct = lambda v, d=1: f"{v:.{d}f}%"

# ---------- svg helpers ----------
def scale(v, d0, d1, r0, r1):
    return r0 + (v - d0) / (d1 - d0) * (r1 - r0)


def svg(w, h, body):
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg">{body}</svg>'


def text(x, y, s, size=20, fill=INK, anchor="start", weight=400, extra="", halo=BG):
    # The halo is a separate copy drawn underneath, not paint-order CSS: some PDF viewers
    # ignore paint-order and draw the stroke over the letters, which makes them unreadable.
    attrs = (f'x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
             f'font-weight="{weight}" {extra}')
    under = (f'<text {attrs} fill="{halo}" stroke="{halo}" stroke-width="4" stroke-linejoin="round" '
             f'aria-hidden="true">{esc(str(s))}</text>') if halo else ""
    return under + f'<text {attrs} fill="{fill}">{esc(str(s))}</text>'


def yaxis(x0, x1, ys, ticks, label_fmt, y_of):
    out = ""
    for t in ticks:
        y = y_of(t)
        out += f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="{RULE}" stroke-width="{2 if t == 0 else 1}"/>'
        out += text(x0, y - 8, label_fmt(t), 18, INK2)
    return out


# ---------- data ----------
YEAR = 2025
s_all = sql("select * from states order by year")
st = s_all[s_all.year == YEAR].set_index("abbr")
NAMES = st.name.to_dict() | {"US": "US", "DC": "Washington DC"}
states = st.drop(index=["US", "PR"])             # 50 states and DC
pr, us = st.loc["PR"], st.loc["US"]


def extreme(col, high=True):
    k = states[col].idxmax() if high else states[col].idxmin()
    return k, states.at[k, col]


rich_k, rich_v = extreme("median_hh_income")
poor_k, poor_v = extreme("median_hh_income", False)
n_below = lambda col: int((states[col] < pr[col]).sum())   # states below Puerto Rico
trend = s_all[s_all.abbr.isin(["PR", "US"])].pivot(index="year", columns="abbr", values="median_hh_income")
ratio = trend.PR / trend.US * 100
br = sql(f"select abbr, bracket, bracket_order, pct_households from income_brackets where year = {YEAR} and abbr in ('PR', 'US')")
muni = sql("select * from municipios order by median_hh_income desc").set_index("municipio")
s5 = sql("select * from states_5y").set_index("abbr")
world = sql("select * from world")
wser = sql("select * from world_series where iso3 = 'PRI'")
mig = sql("select * from migration order by year, age_order")
gdp = sql(f"select * from gdp where year = {YEAR}").set_index("abbr")
fed = sql("select * from federal where fiscal_year = 2025")
gas = sql("select * from gas order by month")
wb = lambda ind, iso: world[(world.indicator == ind) & (world.iso3 == iso)].value.iloc[0]
pr_gdp = wser[(wser.indicator == "NY.GDP.PCAP.CD") & (wser.year == YEAR)].value.iloc[0]
pr_gni = wser[(wser.indicator == "NY.GNP.PCAP.CD") & (wser.year == YEAR)].value.iloc[0]


def world_rank(ind, iso="PRI"):
    d = world[(world.indicator == ind) & (world.latest_year >= YEAR - 2)].sort_values("value", ascending=False).reset_index(drop=True)
    return int(d.index[d.iso3 == iso][0]) + 1, len(d), d


# ---------- chart helpers ----------
def ranked(rows, fmt_v, maxv, gap_after=None):
    """rows: list of (label, value, kind) where kind is PR, US or other."""
    out = ""
    for i, (lab, v, kind) in enumerate(rows):
        c = {"PR": PR, "US": US}.get(kind, OTHER)
        cls = " hl" if kind in ("PR", "US") else ""
        out += (f'<div class="rk{cls}"><span>{esc(lab)}</span><i><b style="width:{v / maxv * 100:.1f}%;background:{c}"></b></i>'
                f'<em>{esc(fmt_v(v))}</em></div>')
        if gap_after is not None and i == gap_after:
            out += '<div class="rk gap"><span>…</span><i></i><em></em></div>'
    return f'<div class="ranks">{out}</div>'


def state_rows(col, keys):
    rows = sorted(((NAMES[k], st.at[k, col], k if k in ("PR", "US") else "o") for k in keys), key=lambda r: -r[1])
    return rows


def top_bottom(col, n_top, n_bottom):
    d = states[col].sort_values(ascending=False)
    keys = list(d.index[:n_top]) + list(d.index[-n_bottom:]) + ["US", "PR"]
    rows = state_rows(col, keys)
    # place the "..." break after the last of the top group
    last_top = NAMES[d.index[n_top - 1]]
    return rows, [r[0] for r in rows].index(last_top)


def grouped_bars(cats, a, b, h, ymax, ticks, tick_fmt, val_fmt):
    left, right, top, bot = 0, W, 30, h - 64
    ys = lambda v: scale(v, 0, ymax, bot, top)
    body = yaxis(left, right, ys, ticks, tick_fmt, ys)
    n = len(cats); slot = (right - 50) / n; bw = slot * 0.36
    for i, cat in enumerate(cats):
        x = 50 + i * slot + slot * 0.1
        for j, (vals, c) in enumerate(((a, PR), (b, US))):
            v = vals[i]; bx = x + j * (bw + 5); by = ys(v)
            body += f'<path d="M{bx:.1f},{bot} V{by + 4:.1f} q0,-4 4,-4 h{bw - 8:.1f} q4,0 4,4 V{bot} Z" fill="{c}"/>'
            body += text(bx + bw / 2, by - 10, val_fmt(v), 18, INK, "middle", 700 if j == 0 else 400)
        for k, ln in enumerate(cat.split("\n")):
            body += text(x + bw + 2, h - 36 + k * 22, ln, 18, INK2, "middle")
    return svg(W, h, body)


def line_years(series, colors, labels, h, ymax, ticks, tick_fmt):
    left, right, top, bot = 110, W - 190, 30, h - 40
    years = list(series[0].index)
    xs = lambda y: scale(y, years[0], years[-1], left, right)
    ys = lambda v: scale(v, 0, ymax, bot, top)
    body = yaxis(0, right + 20, ys, ticks, tick_fmt, ys)
    for y in years:
        body += text(xs(y), h - 8, y, 18, INK2, "middle")
    for s, c, lab in zip(series, colors, labels):
        pts = " ".join(f"{xs(y):.1f},{ys(v):.1f}" for y, v in s.items())
        body += f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="4" stroke-linejoin="round"/>'
        for y, v in s.items():
            body += f'<circle cx="{xs(y):.1f}" cy="{ys(v):.1f}" r="6" fill="{c}"/>'
            body += text(xs(y), ys(v) - 16, money(v), 17, INK, "middle", 700 if y == years[-1] else 400)
        body += text(xs(years[-1]) + 18, ys(s.iloc[-1]) + 7, lab, 20, c, weight=700)
    return svg(W, h, body)


def scatter(df, x, y, h, xr, yr, xt, yt, xf, yf, label_keys):
    left, right, top, bot = 70, W - 30, 20, h - 50
    xs = lambda v: scale(v, xr[0], xr[1], left, right)
    ys = lambda v: scale(v, yr[0], yr[1], bot, top)
    body = ""
    for t in yt:
        body += f'<line x1="{left}" x2="{right}" y1="{ys(t):.1f}" y2="{ys(t):.1f}" stroke="{RULE}" stroke-width="{2 if t == yr[0] else 1}"/>'
        body += text(left - 10, ys(t) + 6, yf(t), 17, INK2, "end")
    for t in xt:
        body += text(xs(t), h - 18, xf(t), 17, INK2, "middle")
    for k, r in df.iterrows():
        c = PR if k == "PR" else (US if k == "US" else OTHER)
        rad = 11 if k in ("PR", "US") else 7
        body += f'<circle cx="{xs(r[x]):.1f}" cy="{ys(r[y]):.1f}" r="{rad}" fill="{c}" stroke="{BG}" stroke-width="1.5"/>'
    for k, (dx, dy, anchor) in label_keys.items():
        r = df.loc[k]
        body += text(xs(r[x]) + dx, ys(r[y]) + dy, NAMES[k], 18 if k not in ("PR", "US") else 21,
                     {"PR": PR, "US": US}.get(k, INK2), anchor, 800 if k in ("PR", "US") else 400)
    return svg(W, h, body)


def compare(rows, maxv, fmt_v):
    """rows: (label, value, kind). Short horizontal bars for a small panel."""
    out = ""
    for lab, v, kind in rows:
        c = {"PR": PR, "US": US}.get(kind, OTHER)
        out += f'<div class="bar2"><span>{esc(lab)}</span><i><b style="width:{max(v / maxv * 100, .6):.1f}%;background:{c}"></b></i><em>{esc(fmt_v(v))}</em></div>'
    return out


def diverging_bars(cats, vals, h, val_fmt):
    left, right, top, bot = 10, W - 10, 30, h - 64
    pos, neg = max(max(vals), 0) * 1.15 + 1, max(-min(vals), 0) * 1.15 + 1
    mid = top + (bot - top) * pos / (pos + neg)
    ys = lambda v: mid - v / (pos + neg) * (bot - top)
    body = f'<line x1="{left}" x2="{right}" y1="{mid:.1f}" y2="{mid:.1f}" stroke="{INK2}" stroke-width="1.5"/>'
    n = len(cats); slot = (right - left) / n; bw = slot * 0.62
    for i, (cat, v) in enumerate(zip(cats, vals)):
        bx = left + i * slot + (slot - bw) / 2; y = ys(v)
        c = PR if v < 0 else US
        body += f'<rect x="{bx:.1f}" y="{min(y, mid):.1f}" width="{bw:.1f}" height="{abs(y - mid):.1f}" rx="3" fill="{c}"/>'
        body += text(bx + bw / 2, (y + 20) if v < 0 else (y - 8), val_fmt(v), 15, INK, "middle", 700)
        for k, ln in enumerate(cat.split("\n")):
            body += text(bx + bw / 2, h - 36 + k * 20, ln, 16, INK2, "middle")
    return svg(W, h, body)


# ---------- pages ----------
pages = []
footer = lambda src: f'<footer><span>{src}</span><span>© 2026 Eduardo Bonilla · Puerto Rico income, {YEAR} data</span></footer>'


def page(body, src, cls=""):
    pages.append(f'<section class="page {cls}">{body}{footer(src)}</section>')


def takeaway(txt):
    return f'<div class="take"><b>What this means</b>{txt}</div>'


ACS_SRC = f"Source: U.S. Census Bureau, American Community Survey {YEAR} 1-year estimates (Puerto Rico Community Survey for Puerto Rico)"

# 1 cover
page(f"""
<div class="kicker">Puerto Rico income: an executive summary from public data</div>
<h1>The typical Puerto Rico household earns about a third of the US median, and half of what households in the poorest state earn</h1>
<div class="byline">By <b>Eduardo Bonilla</b> · December 2026</div>
<div class="kpis">
  <div><b>{money(pr.median_hh_income)}</b><span>median household income in {YEAR}</span><small>US {money(us.median_hh_income)}; poorest state, {NAMES[poor_k]}, {money(poor_v)}</small></div>
  <div><b>{pr.poverty_rate:.0f}%</b><span>of people live below the federal poverty line</span><small>US {us.poverty_rate:.0f}%; highest state, {NAMES[extreme('poverty_rate')[0]]}, {extreme('poverty_rate')[1]:.0f}%</small></div>
  <div><b>{pr.snap_nap_pct:.0f}%</b><span>of households received food assistance (NAP)</span><small>US {us.snap_nap_pct:.0f}% (SNAP); highest state {extreme('snap_nap_pct')[1]:.0f}%</small></div>
  <div><b>{pr.lfpr:.0f}%</b><span>of adults 16 and over are working or looking for work</span><small>US {us.lfpr:.0f}%; lowest state, {NAMES[extreme('lfpr', False)[0]]}, {extreme('lfpr', False)[1]:.0f}%</small></div>
  <div><b>{money(pr.median_housing_cost)}</b><span>typical monthly housing cost per household, all homes</span><small>US {money(us.median_housing_cost)}; renters pay {money(pr.median_gross_rent)} (US {money(us.median_gross_rent)})</small></div>
  <div><b>{pr.owner_pct * pr.owned_free_clear_pct / 100:.0f}%</b><span>of households own their home with no mortgage, the highest share anywhere</span><small>US {us.owner_pct * us.owned_free_clear_pct / 100:.0f}%; renters pay {pr.median_rent_pct_income:.0f}% of income (US {us.median_rent_pct_income:.0f}%)</small></div>
</div>
<div class="toc">
  <div><b>Income</b>Every way of measuring income against the 50 states and DC, how income is spread, and the trend since 2021</div>
  <div><b>Safety net and work</b>Poverty, food and health assistance, and how many adults are in the labor force</div>
  <div><b>Cost of living</b>Housing, rent, electricity, transportation, prices and taxes</div>
  <div><b>Context</b>College degrees, the 78 municipios, and countries around the world</div>
</div>""", f"Sources: U.S. Census Bureau (ACS and Puerto Rico Community Survey, {YEAR}) and World Bank. Full list on the last page. All figures are medians, averages or shares, so places of any size compare fairly.", "cover")

# 2 median household income vs states
rows, gap = top_bottom("median_hh_income", 8, 10)
page(f"""
<div class="kicker">Income · against the states</div>
<h2>Puerto Rico's median household income is {pr.median_hh_income / poor_v * 100:.0f}% of the poorest state's</h2>
<p class="dek">Median household income, {YEAR}: half of households earn more, half earn less. The eight highest and ten lowest of the 50 states and DC, with Puerto Rico and the US.</p>
{ranked(rows, money, rich_v * 1.02, gap)}
{takeaway(f"The gap between the highest, {NAMES[rich_k]} ({money(rich_v)}), and the lowest state, {NAMES[poor_k]} ({money(poor_v)}), is about {rich_v / poor_v:.1f} to 1. Puerto Rico sits far below both: a typical household earns {money(poor_v - pr.median_hh_income)} a year less than a typical household in {NAMES[poor_k]}, and {money(us.median_hh_income - pr.median_hh_income)} less than one in the US overall.")}""",
     f"{ACS_SRC}, table B19013. Each place's estimate has a margin of error; Puerto Rico's is ±{money(pr.median_hh_income_moe)} (90% confidence).")

# 3 measures: per person fairness
measures = [("Median household income", "median_hh_income"), ("Average household income", "mean_hh_income"),
            ("Income per person (per capita)", "per_capita_income"), ("Median personal income", "median_personal_income"),
            ("Median earnings, full-time workers", "median_earnings_fulltime")]
mrows = ""
for lab, col in measures:
    r = pr[col] / us[col] * 100
    mrows += (f'<div class="ms"><span>{lab}</span><em class="p">{money(pr[col])}</em><em>{money(us[col])}</em><em>{money(st.at[poor_k, col])}</em>'
              f'<i><b style="width:{r:.1f}%"></b><u>{r:.0f}%</u></i></div>')
page(f"""
<div class="kicker">Income · five ways to measure it</div>
<h2>Measured per person or per full-time worker, the gap narrows, but Puerto Rico stays below half the US level</h2>
<p class="dek">{YEAR} figures. The bar shows Puerto Rico as a share of the US figure.</p>
<div class="mtab"><div class="ms head"><span></span><em class="p">Puerto Rico</em><em>US</em><em>{NAMES[poor_k]}</em><i>Puerto Rico as % of US</i></div>{mrows}</div>
<div class="row3">
  <div><b>{pr.mean_hh_income / pr.median_hh_income:.2f}x</b>average over median household income in Puerto Rico, against {us.mean_hh_income / us.median_hh_income:.2f}x in the US. A wider gap means income is more concentrated at the top</div>
  <div><b>{pr.gini:.3f}</b>Gini index of income inequality in Puerto Rico, higher than every state (highest state: {NAMES[extreme('gini')[0]]}, {extreme('gini')[1]:.3f})</div>
  <div><b>{pr.per_capita_income / st.at[poor_k, 'per_capita_income'] * 100:.0f}%</b>Puerto Rico's income per person as a share of {NAMES[poor_k]}'s, the lowest of the states</div>
</div>""",
     f"{ACS_SRC}, tables B19013, B19025, B19301, B06011 (B06011PR for Puerto Rico), B20018, B19083. Average household income = aggregate income / households. Gini: 0 = everyone has the same income, 1 = one household has it all.")


# 3b the top 5% vs everyone
groups5 = ["Bottom\n20%", "Second\n20%", "Middle\n20%", "Fourth\n20%", "Top\n20%", "Top\n5%"]
qa = [pr[f"mean_income_{k}"] for k in ("q1", "q2", "q3", "q4", "q5", "top5")]
qb = [us[f"mean_income_{k}"] for k in ("q1", "q2", "q3", "q4", "q5", "top5")]
ratio_k = (st.drop(index="US").mean_income_top5 / st.drop(index="US").mean_income_q1)
page(f"""
<div class="kicker">Income · the top vs everyone else</div>
<h2>The top 5% of Puerto Rico households average {pr.mean_income_top5 / pr.mean_income_q1:.0f} times the income of the bottom 20%, a wider gap than in any state but DC</h2>
<p class="dek">Average household income in each fifth of households, from lowest to highest, and in the top 5%, {YEAR}.</p>
<div class="chart">{grouped_bars(groups5, qa, qb, 370, 600000, [0, 200000, 400000, 600000], lambda t: f"${t // 1000:.0f}K", lambda v: f"${v / 1000:.0f}K")}</div>
<div class="legend"><i style="background:{PR}"></i>Puerto Rico <i style="background:{US}"></i>US</div>
<div class="row3">
  <div><b>{pr.share_top20_pct:.0f}%</b>of all household income goes to the top 20% in Puerto Rico, the highest share anywhere (US {us.share_top20_pct:.0f}%)</div>
  <div><b>{pr.share_bottom40_pct:.1f}%</b>goes to the bottom 40% of households (US {us.share_bottom40_pct:.1f}%)</div>
  <div><b>+{(pr.mean_hh_income / pr.median_hh_income - 1) * 100:.0f}%</b>how far the average sits above the median (US +{(us.mean_hh_income / us.median_hh_income - 1) * 100:.0f}%): the median is the better guide to a typical household</div>
</div>
{takeaway(f"A household needs {money(pr.top5_lower_limit)} a year to join Puerto Rico's top 5%, against {money(us.top5_lower_limit)}+ in the US. The Census publishes the top 5% as its finest cut, so the top 1% cannot be shown here; federal tax data misses most island income, which is filed with Hacienda.")}""",
     f"{ACS_SRC}, tables B19080, B19081, B19082. US top-5% threshold capped at $250,001.")

# 4 distribution
groups = [("Under\n$10K", [0]), ("$10K to\n$25K", [1, 2, 3]), ("$25K to\n$50K", [4, 5, 6, 7, 8]), ("$50K to\n$75K", [9, 10]),
          ("$75K to\n$100K", [11]), ("$100K to\n$150K", [12, 13]), ("$150K to\n$200K", [14]), ("$200K\nor more", [15])]
bp = br.pivot(index="bracket_order", columns="abbr", values="pct_households")
ga = [bp.loc[ix, "PR"].sum() for _, ix in groups]; gb = [bp.loc[ix, "US"].sum() for _, ix in groups]
under25_pr, under25_us = sum(ga[:2]), sum(gb[:2])
over100_pr, over100_us = sum(ga[5:]), sum(gb[5:])
page(f"""
<div class="kicker">Income · how it is spread</div>
<h2>{under25_pr:.0f}% of Puerto Rico households live on less than $25,000 a year, against {under25_us:.0f}% in the US</h2>
<p class="dek">Share of households by yearly income, {YEAR}. Each color adds up to 100% across the chart.</p>
<div class="chart">{grouped_bars([g for g, _ in groups], ga, gb, 600, 40, [0, 10, 20, 30, 40], lambda t: f"{t}%", lambda v: f"{v:.0f}%")}</div>
<div class="legend"><i style="background:{PR}"></i>Puerto Rico <i style="background:{US}"></i>US</div>
{takeaway(f"About one in {round(100 / ga[0])} Puerto Rico households ({ga[0]:.0f}%) reported less than $10,000 for the year, about {ga[0] / gb[0]:.0f} times the US share. At the other end, {over100_pr:.0f}% earned $100,000 or more, against {over100_us:.0f}% in the US. Puerto Rico has a higher-income group, but it is small.")}""",
     f"{ACS_SRC}, table B19001. Household income includes wages, self-employment, Social Security, pensions, public assistance and other cash income, before taxes.")

# 5 poverty
rows = state_rows("poverty_rate", list(states.poverty_rate.sort_values(ascending=False).index[:10]) + ["US", "PR"])
page(f"""
<div class="kicker">Safety net · poverty</div>
<h2>{pr.poverty_rate:.0f}% of Puerto Rico residents live in poverty, about twice the highest state's rate</h2>
<p class="dek">Share of people below the federal poverty line, {YEAR}. The ten highest of the 50 states and DC, with Puerto Rico and the US.</p>
{ranked(rows, pct, pr.poverty_rate * 1.02)}
<div class="row3">
  <div><b>{pr.poverty_rate / us.poverty_rate:.1f}x</b>the US poverty rate</div>
  <div><b>{fmt(pr.people_in_poverty / 1e6, 2)} million</b>people in Puerto Rico below the line</div>
  <div><b>{pr.poverty_rate / extreme('poverty_rate')[1]:.1f}x</b>the rate of the highest state, {NAMES[extreme('poverty_rate')[0]]}</div>
</div>
{takeaway("The Census Bureau's poverty thresholds are the same dollar amounts everywhere, Puerto Rico included, so they do not adjust for local living costs. The federal index used to compare living costs between states (BEA Regional Price Parities) does not cover Puerto Rico, so this report compares incomes in plain dollars.")}""",
     f"{ACS_SRC}, table B17001. Poverty status uses the Census Bureau's official thresholds, which vary by family size and age, not by place.")

# 6 safety net
nk, nv = extreme("snap_nap_pct"); mk, mv = extreme("medicaid_pct"); ck, cv = extreme("cash_assistance_pct")
page(f"""
<div class="kicker">Safety net · public assistance</div>
<h2>Close to half of Puerto Rico households get food assistance, more than twice the share in any state</h2>
<p class="dek">{YEAR}. Puerto Rico, the state with the highest share, and the US for each program.</p>
<div class="panels">
  <div class="pair"><h3>Households receiving food assistance (NAP in Puerto Rico, SNAP in the states)</h3>
    {compare([("Puerto Rico", pr.snap_nap_pct, "PR"), (NAMES[nk], nv, "o"), ("US", us.snap_nap_pct, "US")], 50, lambda v: pct(v, 0))}</div>
  <div class="pair"><h3>People covered by Medicaid or other means-tested public health insurance</h3>
    {compare([("Puerto Rico", pr.medicaid_pct, "PR"), (NAMES[mk], mv, "o"), ("US", us.medicaid_pct, "US")], 50, lambda v: pct(v, 0))}</div>
  <div class="pair"><h3>Households with cash public assistance income</h3>
    {compare([("Puerto Rico", pr.cash_assistance_pct, "PR"), (NAMES[ck], cv, "o"), ("US", us.cash_assistance_pct, "US")], 50, lambda v: pct(v, 1))}</div>
  <div class="pair"><h3>Households with Supplemental Security Income (SSI)</h3>
    {compare([("Puerto Rico", pr.ssi_pct, "PR"), (NAMES[extreme('ssi_pct')[0]], extreme('ssi_pct')[1], "o"), ("US", us.ssi_pct, "US")], 50, lambda v: pct(v, 1))}</div>
</div>
{takeaway(f"Use of food and health assistance tracks the income gap. The programs are not identical: Puerto Rico's food program (NAP) is a fixed federal block grant with its own eligibility rules, unlike SNAP in the states, and federal SSI is generally not available to Puerto Rico residents, which is why that share is near zero ({pr.ssi_pct:.1f}%). Puerto Rico instead has a smaller local program for aged, blind and disabled residents (AABD).")}""",
     f"{ACS_SRC}, tables B22001, C27007, B19057, B19056. Program rules: USDA Food and Nutrition Service (NAP summary) and Social Security Administration (SSI).")


# 6b federal aid
F = fed.pivot(index="abbr", columns="program")
fv = lambda prog, col, k: F.at[k, (col, prog)]
fed24 = sql("select * from federal where fiscal_year = 2024").pivot(index="abbr", columns="program")
g24 = lambda k: fed24.at[k, ("per_resident", "grants_all")]
# MACPAC MACStats Exhibit 23, FY2024: Medicaid benefit spending (federal + state) per full-year-equivalent enrollee
MCD = {"PR": 3293, "states": 10426, "MS": 10011, "HI": 6606}
page(f"""
<div class="kicker">Safety net · federal dollars</div>
<h2>Medicaid spends about {money(MCD['PR'])} per enrollee in Puerto Rico, a third of the {money(MCD['states'])} average in the states</h2>
<p class="dek">Medicaid: benefit spending (federal and local) per full-year enrollee, fiscal year 2024, from MACPAC. Other panels: federal spending per resident or per household served, from USAspending.gov.</p>
<div class="panels">
  <div class="pair"><h3>Medicaid spending per full-year enrollee, FY2024</h3>
    {compare([("Puerto Rico", MCD['PR'], "PR"), ("Hawaii (lowest)", MCD['HI'], "o"), ("Mississippi", MCD['MS'], "o"), ("States", MCD['states'], "US")], 12000, money)}</div>
  <div class="pair"><h3>All federal grants per resident, two fiscal years (they swing with disaster aid)</h3>
    {compare([("PR, FY2024", g24('PR'), "PR"), ("PR, FY2025", fv('grants_all', 'per_resident', 'PR'), "PR"), ("US, FY2024", g24('US'), "US"), ("US, FY2025", fv('grants_all', 'per_resident', 'US'), "US")], 5000, money)}</div>
  <div class="pair"><h3>Food assistance per household reporting it, FY2025 (NAP / SNAP)</h3>
    {compare([("Puerto Rico", fv('snap_nap', 'per_snap_nap_household', 'PR'), "PR"), (NAMES[poor_k], fv('snap_nap', 'per_snap_nap_household', poor_k), "o"), ("US", fv('snap_nap', 'per_snap_nap_household', 'US'), "US")], 7000, money)}</div>
  <div class="pair"><h3>Social Security benefits per resident, FY2025</h3>
    {compare([("Puerto Rico", fv('social_security', 'per_resident', 'PR'), "PR"), (NAMES[poor_k], fv('social_security', 'per_resident', poor_k), "o"), ("US", fv('social_security', 'per_resident', 'US'), "US")], 6000, money)}</div>
</div>
{takeaway(f"Puerto Rico's Medicaid spends about {MCD['PR'] / MCD['states'] * 100:.0f}% as much per enrollee as the states, about half of even the lowest state. Federal Medicaid funding for the island is a capped block, unlike the open-ended match in the states; lower provider payments and a narrower benefit package also play a part. Grants per resident swing with disaster aid: above the US level in FY2024, below it in FY2025. Social Security is earned through payroll taxes, which island workers pay.")}""",
     "Sources: MACPAC, MACStats Exhibit 23, Medicaid benefit spending per full-year-equivalent enrollee, FY2024 (state total excludes territories). USAspending.gov obligations by place of performance, FY2024-2025: all grants, SNAP (10.551, 10.561), NAP (10.566), Social Security (96.001, 96.002, 96.004); households from ACS B22001.")

# 7 work
lk, lv = extreme("lfpr", False)
rows = state_rows("lfpr", list(states.lfpr.sort_values().index[:9]) + list(states.lfpr.sort_values().index[-2:]) + ["US", "PR"])
page(f"""
<div class="kicker">Work · labor force</div>
<h2>Fewer than half of Puerto Rico adults are working or looking for work, the lowest rate anywhere in the US</h2>
<p class="dek">Labor force participation, {YEAR}: share of people 16 and over who have a job or are looking for one. The nine lowest states, the two highest, Puerto Rico and the US.</p>
{ranked(rows, pct, 75, gap_after=2)}
<div class="row3">
  <div><b>{pr.lfpr:.1f}%</b>in the labor force in Puerto Rico, against {us.lfpr:.1f}% in the US</div>
  <div><b>{pr.employment_rate:.1f}%</b>of adults 16+ have a job, against {us.employment_rate:.1f}% in the US</div>
  <div><b>{pr.unemployment_rate:.1f}%</b>unemployment, against {us.unemployment_rate:.1f}% in the US</div>
</div>
{takeaway(f"The bigger gap is in participation, not unemployment: if Puerto Rico had the US share of adults at work, about {fmt(round((us.employment_rate - pr.employment_rate) / 100 * pr.pop_16plus, -4) / 1000)},000 more people would have jobs (a rough estimate from the two employment rates). Possible reasons, not measured here, include an older population, migration of working-age adults to the states, and informal work that surveys miss.")}""",
     f"Source: Census ACS/PRCS {YEAR} 1-year, table B23025. Survey rates; official BLS figures differ. Jobs estimate = (US employment rate minus Puerto Rico's) x population 16+.")

LF_PAGE = len(pages)

# 7b who lives here
p_first = s_all[s_all.abbr == "PR"].set_index("year").population
net5 = mig.groupby(["age_order", "age_group"]).net.sum().reset_index()
bands = [("Under\n18", [0, 1]), ("18 to\n24", [2, 3]), ("25 to\n34", [4, 5]), ("35 to\n44", [6, 7]), ("45 to\n54", [8, 9]), ("55 to\n64", [10, 11]), ("65 and\nover", [12, 13, 14])]
bv = [net5[net5.age_order.isin(ix)].net.sum() for _, ix in bands]
mig_y = mig.groupby("year")[["moved_in_from_us", "moved_out_to_us", "net"]].sum()
page(f"""
<div class="kicker">Context · who lives here</div>
<h2>Puerto Rico is older than any state, and its young adults keep leaving for the states</h2>
<p class="dek">Net moves between Puerto Rico and the 50 states and DC by age, {mig_y.index[0]} to {mig_y.index[-1]} combined: people who arrived from the states minus people who left for them.</p>
<div class="chart">{diverging_bars([b for b, _ in bands], bv, 360, lambda v: f"{v / 1000:+.0f}K")}</div>
<div class="row3">
  <div><b>{pr.median_age:.1f}</b>median age, older than every state (oldest state, {NAMES[extreme('median_age')[0]]}, {extreme('median_age')[1]:.1f}; US {us.median_age:.1f})</div>
  <div><b>{pr.age65plus_pct:.0f}%</b>of residents are 65 or older (US {us.age65plus_pct:.0f}%); {pr.under18_pct:.0f}% are under 18 (US {us.under18_pct:.0f}%)</div>
  <div><b>{fmt(-mig_y.net.sum() / 1000)}K</b>net loss to the states over five years; the population fell from {p_first.iloc[0] / 1e6:.2f} to {p_first.iloc[-1] / 1e6:.2f} million</div>
</div>
{takeaway(f"The net outflow slowed, from {fmt(-mig_y.net.iloc[0])} people in {mig_y.index[0]} to {fmt(-mig_y.net.iloc[-1])} in {mig_y.index[-1]}, but it is concentrated among people at the start of their working lives. An older population with fewer working-age adults helps explain the low labor force participation (page {LF_PAGE}) and the large role of Social Security and Medicaid (an inference from the age data, not a measured effect).")}""",
     f"Sources: Puerto Rico Community Survey 1-year estimates {mig_y.index[0]} to {mig_y.index[-1]}, tables B07001PR (moved from the states) and B07401PR (moved to the states, measured by the ACS in the states), B01001, B01002. Moves to and from other countries are not included.")

# ---------- cost of living ----------
st["after_housing"] = st.median_hh_income - 12 * st.median_housing_cost
st["electric_pct_income"] = st.electric_bill_month * 12 / st.median_hh_income * 100
st["home_value_x_income"] = st.median_home_value / st.median_hh_income
states = st.drop(index=["US", "PR"])
pr, us = st.loc["PR"], st.loc["US"]

# C1 housing costs
rows = state_rows("median_housing_cost", list(states.median_housing_cost.sort_values().index[:10]) + ["US", "PR"])
fc_k, fc_v = extreme("owned_free_clear_pct")
page(f"""
<div class="kicker">Cost of living · housing</div>
<h2>Housing is the one big cost that is far lower in Puerto Rico: about a quarter of the US typical monthly cost</h2>
<p class="dek">Median monthly housing cost for all households, owners and renters, {YEAR}. It includes rent or mortgage, utilities, property tax and insurance. The ten lowest states, Puerto Rico and the US.</p>
{ranked(rows, money, us.median_housing_cost * 1.05, gap_after=0)}
<div class="row3">
  <div><b>{money(pr.median_gross_rent)}</b>median rent with utilities, against {money(us.median_gross_rent)} in the US and {money(states.median_gross_rent.min())} in the lowest state</div>
  <div><b>{pr.owned_free_clear_pct:.0f}%</b>of owned homes have no mortgage, the highest share anywhere (US {us.owned_free_clear_pct:.0f}%; highest state, {NAMES[fc_k]}, {fc_v:.0f}%)</div>
  <div><b>{money(pr.median_owner_cost_no_mortgage)}</b>a month: typical cost for an owner with no mortgage (US {money(us.median_owner_cost_no_mortgage)})</div>
</div>
{takeaway(f"The typical household in Puerto Rico spends {money(pr.median_housing_cost)} a month on housing, {pr.median_housing_cost / us.median_housing_cost * 100:.0f}% of the US figure, while its income is {pr.median_hh_income / us.median_hh_income * 100:.0f}% of the US. A large part of the reason is likely ownership without debt: {pr.owner_pct:.0f}% of households own their home and most of those homes are paid off, often passed down in the family (an inference; the survey does not ask how a home was acquired).")}""",
     f"Source: Census ACS/PRCS {YEAR} 1-year, tables B25105, B25064, B25081, B25088, B25003.")

# C2 burden
page(f"""
<div class="kicker">Cost of living · housing burden</div>
<h2>Measured against income, housing is not a heavier burden in Puerto Rico than in the states, but homes cost more relative to income</h2>
<p class="dek">Share of households paying 30% or more of their income on housing, the standard federal measure of being cost burdened, {YEAR}.</p>
<div class="panels">
  <div class="pair"><h3>All households paying 30%+ of income on housing</h3>
    {compare([("Puerto Rico", pr.housing_burdened_pct, "PR"), (NAMES[extreme('housing_burdened_pct', False)[0]] + " (lowest)", extreme('housing_burdened_pct', False)[1], "o"), (NAMES[extreme('housing_burdened_pct')[0]] + " (highest)", extreme('housing_burdened_pct')[1], "o"), ("US", us.housing_burdened_pct, "US")], 70, lambda v: pct(v, 0))}</div>
  <div class="pair"><h3>Renters paying 30%+ of income on rent</h3>
    {compare([("Puerto Rico", pr.rent_burdened_pct, "PR"), (NAMES[extreme('rent_burdened_pct', False)[0]] + " (lowest)", extreme('rent_burdened_pct', False)[1], "o"), (NAMES[extreme('rent_burdened_pct')[0]] + " (highest)", extreme('rent_burdened_pct')[1], "o"), ("US", us.rent_burdened_pct, "US")], 70, lambda v: pct(v, 0))}</div>
</div>
<div class="row3">
  <div><b>{pr.rent_severe_pct:.0f}%</b>of renters pay half or more of their income on rent (US {us.rent_severe_pct:.0f}%)</div>
  <div><b>{money(pr.median_home_value)}</b>median home value, against {money(us.median_home_value)} in the US</div>
  <div><b>{pr.home_value_x_income:.1f}x</b>median income: what a typical home costs (US {us.home_value_x_income:.1f}x). Only {int((states.home_value_x_income > pr.home_value_x_income).sum())} of the 50 states and DC are higher</div>
</div>
{takeaway(f"Rents in Puerto Rico are roughly in line with local incomes, and most owners have no mortgage, so the share of cost-burdened households ({pr.housing_burdened_pct:.0f}%) is below the US ({us.housing_burdened_pct:.0f}%). The pressure falls on buyers: a typical home costs {pr.home_value_x_income:.1f} years of median income, more than in most states.")}""",
     f"{ACS_SRC}, tables B25070, B25091, B25077, B19013. Households whose burden could not be computed (no income or no cash rent) are left out.")

# C2b housing inside Puerto Rico, by municipio
mh = muni.copy()
mh_r = mh.median_hh_income.corr(mh.median_housing_cost)
mh_hi = mh.median_housing_cost.sort_values(ascending=False)
mh_lo = mh.median_housing_cost.sort_values()
rent_q1, rent_med, rent_q3 = mh.median_rent_pct_income.quantile([.25, .5, .75])
burd_k = mh.housing_burdened_pct.idxmax()


def muni_scatter(h=300):
    left, right, top, bot = 78, W - 30, 20, h - 50
    xr, yr = (10000, 50000), (0, 900)
    xs = lambda v: scale(v, xr[0], xr[1], left, right)
    ys = lambda v: scale(v, yr[0], yr[1], bot, top)
    body = ""
    for t in range(0, 901, 150):
        body += f'<line x1="{left}" x2="{right}" y1="{ys(t):.1f}" y2="{ys(t):.1f}" stroke="{RULE}" stroke-width="{2 if t == 0 else 1}"/>'
        body += text(left - 10, ys(t) + 6, money(t), 17, INK2, "end")
    for t in range(10000, 50001, 10000):
        body += text(xs(t), h - 18, f"${t // 1000}K", 17, INK2, "middle")
    body += text(right, h - 18, "", 17)
    # least-squares line, to show the trend
    b = mh.median_hh_income.cov(mh.median_housing_cost) / mh.median_hh_income.var()
    a = mh.median_housing_cost.mean() - b * mh.median_hh_income.mean()
    x0, x1 = mh.median_hh_income.min(), mh.median_hh_income.max()
    body += f'<line x1="{xs(x0):.1f}" y1="{ys(a + b * x0):.1f}" x2="{xs(x1):.1f}" y2="{ys(a + b * x1):.1f}" stroke="{INK2}" stroke-width="2" stroke-dasharray="6 6"/>'
    hl = {"San Juan": (-14, -10, "end"), "Guaynabo": (-14, -12, "end"), "Carolina": (0, -18, "middle"),
          "Las Marías": (0, 30, "middle"), "Maricao": (12, 20, "start"), "Guánica": (0, -16, "middle"),
          "Bayamón": (14, 22, "start"), "Orocovis": (12, 6, "start")}
    for k, r in mh.iterrows():
        c = PR if k in hl else OTHER
        body += f'<circle cx="{xs(r.median_hh_income):.1f}" cy="{ys(r.median_housing_cost):.1f}" r="{9 if k in hl else 7}" fill="{c}" stroke="{BG}" stroke-width="1.5"/>'
    for k, (dx, dy, anc) in hl.items():
        r = mh.loc[k]
        body += text(xs(r.median_hh_income) + dx, ys(r.median_housing_cost) + dy, f"{k} {money(r.median_housing_cost)}", 18, PR, anc, 700)
    body += text(left + 8, top + 18, "Monthly housing cost", 18, INK2, weight=700)
    body += text(right, bot - 10, "Median household income →", 18, INK2, "end", 700)
    return svg(W, h, body)


page(f"""
<div class="kicker">Cost of living · housing inside Puerto Rico</div>
<h2>Cheap housing is mostly a rural story: the San Juan area pays up to six times more, and pay rises with it</h2>
<p class="dek">Median monthly housing cost against median household income for each of the 78 municipios, 2020 to 2024. Housing cost is what residents actually pay, owners and renters together: owners with no mortgage pay only taxes, insurance and utilities. It is not the asking rent on listings. The dashed line is the trend.</p>
<div class="chart">{muni_scatter()}</div>
<div class="row3">
  <div><b>{mh_hi.iloc[0] / mh_lo.iloc[0]:.1f}x</b>housing cost in {mh_hi.index[0]} ({money(mh_hi.iloc[0])} a month) against {mh_lo.index[0]} ({money(mh_lo.iloc[0])})</div>
  <div><b>{mh_r:.2f}</b>correlation between income and housing cost across municipios: where housing is cheap, pay is low</div>
  <div><b>{rent_med:.0f}%</b>of income on rent for the typical renter in the middle municipio; half of all 78 fall between {rent_q1:.0f}% and {rent_q3:.0f}%</div>
</div>
{takeaway(f"The island-wide figure of {money(pr.median_housing_cost)} a month blends two different places. In San Juan, Carolina and Guaynabo, typical housing runs {money(mh.loc[['Guaynabo', 'Carolina', 'San Juan'], 'median_housing_cost'].min())} to {money(mh_hi.iloc[0])} a month (2020-2024 figures), and owners with a mortgage pay {money(mh.loc[['Carolina', 'San Juan', 'Guaynabo'], 'median_owner_cost_mortgage'].min())} to {money(mh.loc[['Carolina', 'San Juan', 'Guaynabo'], 'median_owner_cost_mortgage'].max())}. In the mountain and southwest towns housing is cheap, but so is pay, so renters give up about the same share of income everywhere. {burd_k} is the most squeezed: metro prices on a {money(mh.at[burd_k, 'median_hh_income'])} median income, and {mh.at[burd_k, 'housing_burdened_pct']:.0f}% of households are cost burdened, the most of any municipio.")}""",
     "Source: Census PRCS 2020-2024 5-year, by municipio, tables B25105, B19013, B25071, B25088, B25070.")

# C2c what renters pay vs what listings ask
pr21 = sql("select * from states where abbr = 'PR' and year = 2021").iloc[0]
big = mh[mh.cash_renters >= 5000].sort_values("rent_recent_movers", ascending=False)
ZILLOW_AVG, ZILLOW_N = 2000, 1723          # Zillow Rental Manager, Puerto Rico, updated Dec 9, 2026
FMR_PR, FMR_SJ = 602, 663                  # HUD FY2026 two-bedroom FMR, island and San Juan-Guaynabo HMFA, as published in NLIHC Out of Reach 2026
# Zillow's downloadable rent index (ZORI) has no Puerto Rico rows at metro, county, city or ZIP level (checked Dec 11, 2026).
ladder = [("All renters, Census median", pr.median_gross_rent, "PR"),
          ("Renters who moved in 2023 or later", pr.rent_recent_movers, "PR"),
          ("HUD fair market rent, 2 bedrooms, island-wide", FMR_PR, "o"),
          ("HUD fair market rent, 2 bedrooms, San Juan area", FMR_SJ, "o"),
          ("Zillow listings, average asking rent", ZILLOW_AVG, "o"),
          ("US renters who moved in 2023 or later", us.rent_recent_movers, "US")]
page(f"""
<div class="kicker">Cost of living · rent today</div>
<h2>Listings ask about $2,000 a month; the typical renter who moved in since 2023 pays {money(pr.rent_recent_movers)}</h2>
<p class="dek">Monthly rent, four sources. Census: rent plus utilities renters report paying, {YEAR}. HUD: near the 40th percentile of recent movers' rents. Zillow: average (not median) of homes listed for rent now; its rent index does not cover Puerto Rico.</p>
<div class="pair ladder">{compare(ladder, ZILLOW_AVG * 1.05, money)}</div>
<div class="panels">
  <div class="pair"><h3>Recent movers' median rent, highest among municipios with 5,000+ renters, 2020-2024</h3>
    {compare([(k, r.rent_recent_movers, "PR") for k, r in big.head(5).iterrows()], ZILLOW_AVG * 0.6, money)}</div>
  <div class="row1">
    <div><b>{pr.rent_2000_plus_pct:.0f}%</b>of renters paying cash rent pay $2,000 or more (US {us.rent_2000_plus_pct:.0f}%)</div>
    <div><b>{pr.no_cash_rent_pct:.0f}%</b>of renter households pay no cash rent at all, far above any state (highest, {NAMES[extreme('no_cash_rent_pct')[0]]}, {extreme('no_cash_rent_pct')[1]:.0f}%)</div>
  </div>
</div>
{takeaway(f"Both are real; they measure different things. Zillow lists about {ZILLOW_N:,} homes at one moment, under 1% of the island's {pr.cash_renters / 1000:.0f}K paying renters, and likely skewed to the San Juan area and newer units (an inference). The Census survey represents all renters, including long-time tenants and public housing. New-mover rent is rising: {money(pr21.rent_recent_movers)} in 2021, {money(pr.rent_recent_movers)} in {YEAR}, up {(pr.rent_recent_movers / pr21.rent_recent_movers - 1) * 100:.0f}%.")}""",
     f"Sources: Census ACS/PRCS {YEAR} 1-year and 2020-2024 5-year, tables B25064, B25113, B25063; HUD FY2026 Fair Market Rents via NLIHC Out of Reach 2026; Zillow Rental Manager market trends, Puerto Rico, Dec 9, 2026.")

# C3 electricity
rows = state_rows("electric_pct_income", list(states.electric_pct_income.sort_values(ascending=False).index[:10]) + ["US", "PR"])
page(f"""
<div class="kicker">Cost of living · electricity</div>
<h2>Electricity takes a bigger bite of income in Puerto Rico than in any state: {pr.electric_pct_income:.1f}% of the median household's income</h2>
<p class="dek">Average residential electricity bill over a year, as a share of median household income, {YEAR}. The ten highest states, Puerto Rico and the US.</p>
{ranked(rows, lambda v: pct(v, 1), pr.electric_pct_income * 1.03)}
<div class="row3">
  <div><b>{money(pr.electric_bill_month)}</b>average monthly bill in Puerto Rico, against {money(us.electric_bill_month)} in the US</div>
  <div><b>{pr.electric_cents_kwh:.1f}¢</b>per kWh, against {us.electric_cents_kwh:.1f}¢ in the US</div>
  <div><b>{pr.electric_kwh_month:.0f} kWh</b>used per home per month, against {us.electric_kwh_month:.0f} in the US</div>
</div>
{takeaway(f"Homes in Puerto Rico use about half as much electricity as US homes, yet the bill is {pr.electric_bill_month / us.electric_bill_month * 100:.0f}% of the US bill because each kWh costs more. Set against an income about a third of the US, power costs the typical household about {pr.electric_pct_income / us.electric_pct_income:.1f} times as large a share of its income. My Puerto Rico power report covers prices and outages in detail.")}""",
     f"Sources: EIA-861M (residential revenue / customers, calendar {YEAR}) and {ACS_SRC[8:]}, table B19013. The bill is an average per customer and the income a median, so the share is an approximation.")

# C4 transportation
nv_rank = int(st.drop(index="US").no_vehicle_pct.rank(ascending=False)["PR"])
page(f"""
<div class="kicker">Cost of living · transportation</div>
<h2>Getting to work in Puerto Rico means a car: {pr.commute_car_pct:.0f}% of commuters drive, and 1 in {round(100 / pr.no_vehicle_pct)} households has no vehicle</h2>
<p class="dek">{YEAR}. Puerto Rico, the US, and New York, the state with the most public transit use (DC aside), for comparison.</p>
<div class="panels">
  <div class="pair"><h3>Workers who commute by car, truck or van</h3>
    {compare([("Puerto Rico", pr.commute_car_pct, "PR"), ("New York", st.at['NY', 'commute_car_pct'], "o"), ("US", us.commute_car_pct, "US")], 100, lambda v: pct(v, 0))}</div>
  <div class="pair"><h3>Workers who commute by public transit</h3>
    {compare([("Puerto Rico", pr.commute_transit_pct, "PR"), ("New York", st.at['NY', 'commute_transit_pct'], "o"), ("US", us.commute_transit_pct, "US")], 40, lambda v: pct(v, 1))}</div>
  <div class="pair"><h3>Households with no vehicle</h3>
    {compare([("Puerto Rico", pr.no_vehicle_pct, "PR"), ("New York", st.at['NY', 'no_vehicle_pct'], "o"), ("US", us.no_vehicle_pct, "US")], 40, lambda v: pct(v, 1))}</div>
  <div class="pair"><h3>Average one-way commute, minutes</h3>
    {compare([("Puerto Rico", pr.commute_minutes, "PR"), ("New York", st.at['NY', 'commute_minutes'], "o"), ("US", us.commute_minutes, "US")], 40, lambda v: fmt(v, 1))}</div>
</div>
{takeaway(f"Puerto Rico is more car-dependent than the US overall, and {pr.no_vehicle_pct:.1f}% of its households have no vehicle, more than any state except {" and ".join(NAMES[k] for k in st.drop(index=["US", "PR"]).no_vehicle_pct.sort_values(ascending=False).index[:nv_rank - 1])}. Without a car and with almost no transit ({pr.commute_transit_pct:.1f}% of commuters), reaching a job is hard, which may add to the low labor force participation on page {LF_PAGE} (an inference, not tested here). Federal data does not publish gasoline, car or insurance prices for Puerto Rico, so their cost is not compared.")}""",
     f"{ACS_SRC}, tables B08301, B25044, B08013, B08303. Commute shares exclude people who work from home.")


# C4b gasoline
gy = gas.assign(y=gas.month.dt.year).groupby("y")[["pr_regular", "us_regular"]].mean().loc[2019:]
gy = gy[gas.assign(y=gas.month.dt.year).groupby("y").size().loc[2019:] == 12]
g25 = gy.loc[YEAR]
tank_pr = 12 * g25.pr_regular / (pr.median_hh_income / 52) * 100
tank_us = 12 * g25.us_regular / (us.median_hh_income / 52) * 100
page(f"""
<div class="kicker">Cost of living · gasoline</div>
<h2>Gas costs about the same per gallon as in the US, so filling the tank takes almost three times the share of a week's income</h2>
<p class="dek">Average retail price of a gallon of regular gasoline, by year. 2020 is left out because DACO skipped two months of its survey during COVID-19.</p>
<div class="chart">{grouped_bars([str(y) for y in gy.index], list(gy.pr_regular), list(gy.us_regular), 380, 5, [0, 1, 2, 3, 4, 5], lambda t: f"${t}", lambda v: f"${v:.2f}")}</div>
<div class="legend"><i style="background:{PR}"></i>Puerto Rico <i style="background:{US}"></i>US</div>
<div class="row3">
  <div><b>${g25.pr_regular:.2f}</b>per gallon in Puerto Rico in {YEAR}, against ${g25.us_regular:.2f} in the US</div>
  <div><b>{tank_pr:.1f}%</b>of a week's median household income to fill a 12-gallon tank, against {tank_us:.1f}% in the US</div>
  <div><b>${gas.pr_regular.iloc[-1]:.2f}</b>latest Puerto Rico price ({gas.month.iloc[-1]:%B %Y}); US ${gas.us_regular.iloc[-1]:.2f}</div>
</div>
{takeaway(f"A gallon costs about the same on the island as in the states (fuel is priced on world markets), but Puerto Rico households have about a third of the income to pay for it. With {pr.commute_car_pct:.0f}% of commuters driving, that weighs on most working families. The 12-gallon tank is an illustration, not a measured spending figure.")}""",
     "Sources: DACO (PR Consumer Affairs) monthly retail prices; EIA US regular retail price. Week's income = median household income / 52.")

# C5 housing by tenure
st["own_free_pct"] = st.owner_pct * st.owned_free_clear_pct / 100
st["own_mort_pct"] = st.owner_pct - st.own_free_pct
st["renter_pct"] = 100 - st.owner_pct
states = st.drop(index=["US", "PR"]); pr, us = st.loc["PR"], st.loc["US"]
free_k = states.own_free_pct.idxmax()
ms_ = st.loc[poor_k]


pct_lab = lambda v: "under 10%" if v <= 9.05 else f"{v:.0f}%"   # Census bottom-codes this median at 9 (= under 10%)
for _k in ("PR", "US"):
    st.at[_k, "own_mort_pct"] = 100 - round(st.at[_k, "renter_pct"]) - round(st.at[_k, "own_free_pct"])   # display shares that add to 100
pr, us = st.loc["PR"], st.loc["US"]


def trow(label, share_col, cost_col, pct_col, cls=""):
    return (f'<div class="tr {cls}"><span>{label}</span><em>{pr[share_col]:.0f}%</em><em>{us[share_col]:.0f}%</em>'
            f'<em class="p">{money(pr[cost_col])}</em><em>{money(us[cost_col])}</em>'
            f'<em class="p">{pct_lab(pr[pct_col])}</em><em>{pct_lab(us[pct_col])}</em></div>')


page(f"""
<div class="kicker">Cost of living · housing, by who pays what</div>
<h2>Housing costs less in every category, and {pr.own_free_pct:.0f}% owning outright pulls the typical figure lower; relative to income, the gap is much smaller</h2>
<p class="dek">Monthly housing cost per household (not per person), {YEAR}, split by renters, owners with a mortgage and owners without one. Costs include utilities. Share of income is the median of each household's cost-to-income ratio.</p>
<div class="tbl">
  <div class="tr th"><span></span><em>Share of households<br>PR</em><em><br>US</em><em class="p">Monthly cost<br>PR</em><em><br>US</em><em class="p">Share of income<br>PR</em><em><br>US</em></div>
  {trow("Renters (rent plus utilities)", "renter_pct", "median_gross_rent", "median_rent_pct_income")}
  {trow("Owners with a mortgage", "own_mort_pct", "median_owner_cost_mortgage", "owner_cost_pct_mortgage")}
  {trow("Owners without a mortgage", "own_free_pct", "median_owner_cost_no_mortgage", "owner_cost_pct_no_mortgage")}
  <div class="tr tot"><span>All households (the {money(pr.median_housing_cost)} figure)</span><em>100%</em><em>100%</em><em class="p">{money(pr.median_housing_cost)}</em><em>{money(us.median_housing_cost)}</em><em></em><em></em></div>
</div>
<div class="row3">
  <div><b>{pr.own_free_pct:.0f}%</b>of all households own their home with no mortgage, more than any state (highest, {NAMES[free_k]}, {states.own_free_pct.max():.0f}%; US {us.own_free_pct:.0f}%)</div>
  <div><b>{money(pr.renter_median_income)}</b>median income of renter households, {pr.renter_median_income / us.renter_median_income * 100:.0f}% of US renters ({money(us.renter_median_income)}); their rent is {pr.median_gross_rent / us.median_gross_rent * 100:.0f}% of the US</div>
  <div><b>{pr.rent_burdened_pct:.0f}%</b>of renters with a computable ratio pay 30%+ of income on rent (US {us.rent_burdened_pct:.0f}%). 45% of island renters pay no cash rent or report no income and are left out (US 7%)</div>
</div>
{takeaway(f"In dollars, every kind of household pays far less than in the US, and the high share of paid-off homes lowers the island-wide figure further. Relative to income the gap mostly closes: the typical renter pays {pr.median_rent_pct_income:.0f}% of income (US {us.median_rent_pct_income:.0f}%) and the typical owner with a mortgage {pr.owner_cost_pct_mortgage:.0f}% (US {us.owner_cost_pct_mortgage:.0f}%). Much cheaper in dollars, only a little cheaper relative to pay.")}""",
     f"Source: Census ACS/PRCS {YEAR} 1-year, tables B25003, B25081, B25064, B25071, B25088, B25092, B25119, B25070. Shares of income are medians of household ratios.")

# 8 education
sim = states[(states.bachelors_pct - pr.bachelors_pct).abs() <= 2]
page(f"""
<div class="kicker">Context · college degrees</div>
<h2>Puerto Rico has a larger share of college graduates than {n_below('bachelors_pct')} states, yet the lowest income of all</h2>
<p class="dek">Each dot is a state, {YEAR}: share of adults 25+ with a bachelor's degree or higher (across) and median household income (up). More graduates goes with higher income; Puerto Rico sits far below that pattern.</p>
<div class="chart">{scatter(st, "bachelors_pct", "median_hh_income", 430, (20, 70), (0, 120000), [20, 30, 40, 50, 60, 70], [0, 30000, 60000, 90000, 120000],
                         lambda t: f"{t}%", lambda t: f"${t // 1000:.0f}K",
                         {"PR": (16, 7, "start"), "US": (-16, -10, "end"), "DC": (-14, -12, "end"), "MS": (12, 22, "start"),
                          "WV": (-12, -10, "end"), "MA": (14, 6, "start"), "NJ": (0, -16, "middle")})}</div>
<div class="row3">
  <div><b>{pr.bachelors_pct:.1f}%</b>of Puerto Rico adults 25+ hold a bachelor's degree or higher; US {us.bachelors_pct:.1f}%</div>
  <div><b>${sim.median_hh_income.min() // 1000:.0f}K+</b>median income in each of the {len(sim)} states within 2 points of Puerto Rico's degree share</div>
  <div><b>{money(pr.median_earnings_fulltime)}</b>median pay of a full-time worker in Puerto Rico; US {money(us.median_earnings_fulltime)}</div>
</div>
{takeaway(f"Education levels alone do not explain the gap: states with a similar share of graduates have more than twice Puerto Rico's median income. This shows a pattern, not a cause; lower pay and the low share of adults in the labor force (page {LF_PAGE}) fit the data better.")}""",
     f"{ACS_SRC}, tables B15003 and B19013.")

# 9 trend
page(f"""
<div class="kicker">Income · trend</div>
<h2>Puerto Rico's median household income grew faster than the US median since 2021, closing a small part of the gap</h2>
<p class="dek">Median household income by survey year. Each year is in that year's dollars, so both lines include inflation. Puerto Rico's share of the US median does not depend on it.</p>
<div class="chart">{line_years([trend.US, trend.PR], [US, PR], ["United States", "Puerto Rico"], 440, 100000, [0, 25000, 50000, 75000, 100000], lambda t: f"${t // 1000:.0f}K")}</div>
<div class="row3">
  <div><b>+{(trend.PR.iloc[-1] / trend.PR.iloc[0] - 1) * 100:.0f}%</b>growth in Puerto Rico's median, {trend.index[0]} to {trend.index[-1]}</div>
  <div><b>+{(trend.US.iloc[-1] / trend.US.iloc[0] - 1) * 100:.0f}%</b>growth in the US median over the same years</div>
  <div><b>{ratio.iloc[0]:.0f}% → {ratio.iloc[-1]:.0f}%</b>Puerto Rico's median as a share of the US median</div>
</div>
{takeaway(f"At that pace the gap closes slowly: Puerto Rico gained {ratio.iloc[-1] - ratio.iloc[0]:.1f} points on the US in {trend.index[-1] - trend.index[0]} years. In dollars the gap still widened, from {money(trend.US.iloc[0] - trend.PR.iloc[0])} to {money(trend.US.iloc[-1] - trend.PR.iloc[-1])}, because the US starts from a much higher base. Four years is a short window, so this is a trend to watch, not a settled turn.")}""",
     f"Source: U.S. Census Bureau, ACS and Puerto Rico Community Survey 1-year estimates, {trend.index[0]} to {trend.index[-1]}, table B19013. 2020 is not included because the Census Bureau did not release standard 1-year estimates for it.")

# 10 municipios
mk_top = muni.head(10); mk_bot = muni.tail(10).iloc[::-1]
mx = muni.median_hh_income.max()
page(f"""
<div class="kicker">Context · the 78 municipios</div>
<h2>Even Guaynabo, the highest-income municipio, is below the median of the poorest state</h2>
<p class="dek">Median household income by municipio, 2020 to 2024 (five-year estimates, needed for areas this small). The ten highest and the ten lowest.</p>
<div class="duo">
  <div class="pair"><h3>Highest</h3>{''.join(f'<div class="hb"><span>{esc(k)}</span><i><b style="width:{v / mx * 100:.1f}%;background:{PR}"></b></i><em>{money(v)}</em></div>' for k, v in mk_top.median_hh_income.items())}</div>
  <div class="pair"><h3>Lowest</h3>{''.join(f'<div class="hb"><span>{esc(k)}</span><i><b style="width:{v / mx * 100:.1f}%;background:{PALE}"></b></i><em>{money(v)}</em></div>' for k, v in mk_bot.median_hh_income.items())}</div>
</div>
<div class="row3">
  <div><b>{muni.median_hh_income.max() / muni.median_hh_income.min():.1f}x</b>gap between {muni.index[0]} ({money(muni.median_hh_income.max())}) and {muni.index[-1]} ({money(muni.median_hh_income.min())})</div>
  <div><b>{money(s5.at['MS', 'median_hh_income'])}</b>{NAMES['MS']}'s median over the same five years, above every municipio</div>
  <div><b>{int(muni.median_hh_income.rank(ascending=False)['San Juan'])}th</b>San Juan's rank of 78 ({money(muni.at['San Juan', 'median_hh_income'])}); the higher-income suburbs around it lead the list</div>
</div>
{takeaway(f"The highest-income municipios ring San Juan, where jobs in government, health, finance and professional services concentrate (an inference from their location, not from this data). The lowest are mostly in the central mountains and the southwest, where poverty passes 50%: {muni.poverty_rate.gt(50).sum()} of 78 municipios have a poverty rate above 50%.")}""",
     "Source: U.S. Census Bureau, Puerto Rico Community Survey 2020-2024 5-year estimates, table B19013, by municipio (county equivalent). Five-year figures are averaged over the period and are not comparable with the 1-year figures on other pages.")

# 10b where the money is: mean vs median by municipio
mm = muni.copy()
mm["gap"] = mm.mean_hh_income / mm.median_hh_income
mm_top = mm.sort_values("mean_hh_income", ascending=False).head(8)
mx2 = mm_top.mean_hh_income.max() * 1.02
rows_mm = "".join(
    f'<div class="mm"><span>{esc(k)}</span><i><b style="width:{r.median_hh_income / mx2 * 100:.1f}%;background:{PALE}"></b>'
    f'<b style="width:{(r.mean_hh_income - r.median_hh_income) / mx2 * 100:.1f}%;background:{PR}"></b></i>'
    f'<em>{money(r.median_hh_income)}</em><em class="p">{money(r.mean_hh_income)}</em><em>{r.gap:.1f}x</em></div>'
    for k, r in mm_top.iterrows())
gk = mm.gap.idxmax()
page(f"""
<div class="kicker">Context · where the money is</div>
<h2>Averages reveal high incomes: in Dorado, San Juan and Guaynabo the average household earns about twice the typical one</h2>
<p class="dek">Median (the household in the middle) and mean (total income divided by households) household income, 2020 to 2024. The eight highest means. A wide gap means a small group of high earners pulls the average up.</p>
<div class="mmh"><span></span><span>Median</span><span>Mean</span><span>Mean ÷ median</span></div>
<div class="mms">{rows_mm}</div>
<div class="legend"><i style="background:{PALE}"></i>Median household <i style="background:{PR}"></i>Extra pulled up by high earners (mean minus median)</div>
<div class="row3">
  <div><b>{mm.at[gk, 'gap']:.1f}x</b>{gk}'s mean over its median ({money(mm.at[gk, 'mean_hh_income'])} vs {money(mm.at[gk, 'median_hh_income'])}), the widest gap on the island</div>
  <div><b>{money(mm.mean_hh_income.max())}</b>{mm.mean_hh_income.idxmax()}'s mean household income, above the US median for the same years ({money(s5.at['US', 'median_hh_income'])})</div>
  <div><b>{mm.at['San Juan', 'gini']:.2f}</b>San Juan's Gini index of inequality (0 = everyone equal, 1 = one household has everything); the island's median municipio is {mm.gini.median():.2f}</div>
</div>
{takeaway(f"High incomes in Puerto Rico are real but concentrated around San Juan and Dorado, where top earners pull the averages far above the typical household. This likely helps explain why listing sites show rents and prices far above these medians (an inference): listings reflect the top of the market, the median shows the household in the middle.")}""",
     "Source: Census PRCS 2020-2024 5-year, by municipio, tables B19013, B19025, B19001, B19083.")

# 11 world income
keep = ["USA", "DEU", "CAN", "ESP", "PRT", "PAN", "URY", "CHL", "PRI", "CRI", "DOM", "MEX", "COL", "JAM"]
r_gni, n_gni, d_gni = world_rank("NY.GNP.PCAP.PP.CD")
sel = d_gni[d_gni.iso3.isin(keep)]
wrows = [(("Puerto Rico" if i == "PRI" else c.replace(", Rep.", "")), v, "PR" if i == "PRI" else ("US" if i == "USA" else "o")) for i, c, v in zip(sel.iso3, sel.country, sel.value)]
gdp_t = wser[(wser.indicator == "NY.GDP.MKTP.CD") & (wser.year == YEAR)].value.iloc[0]
gni_t = wser[(wser.indicator == "NY.GNP.MKTP.CD") & (wser.year == YEAR)].value.iloc[0]
wlevel = world[world.iso3 == "PRI"].income_level.iloc[0]
page(f"""
<div class="kicker">Context · the world</div>
<h2>Against other countries, Puerto Rico ranks {r_gni} of {n_gni} in national income (GNI) per person, close to Chile and Uruguay</h2>
<p class="dek">Gross national income (GNI) per person, {YEAR}, adjusted for differences in prices between countries (PPP, international dollars). Selected countries.</p>
{ranked(wrows, money, sel.value.max() * 1.02)}
{takeaway(f"The World Bank classifies Puerto Rico as {wlevel.lower()}, above most of Latin America and the Caribbean but well below the US. The next page shows why national income is far below what the island produces.")}""",
     f"Source: World Bank, World Development Indicators, NY.GNP.PCAP.PP.CD. Rank among {n_gni} countries and territories with data for {YEAR - 2} or later.")


# 11a make vs pay: consumer price level against income, every country
import numpy as np
pw = sql("""select iso3, country, indicator, value from world_series where year = 2021
            and indicator in ('PA.NUS.PRVT.PP', 'PA.NUS.FCRF', 'NY.GNP.PCAP.CD')""").pivot_table(index=["iso3", "country"], columns="indicator", values="value").reset_index().set_index("iso3")
pw.loc[["PRI", "USA"], "PA.NUS.FCRF"] = 1.0   # both use the US dollar
pw = pw.dropna()
pw["pl"] = pw["PA.NUS.PRVT.PP"] / pw["PA.NUS.FCRF"] * 100                      # consumer price level, US = 100
pw["inc"] = pw["NY.GNP.PCAP.CD"] / pw.at["USA", "NY.GNP.PCAP.CD"] * 100         # GNI per person, US = 100
lx, ly = np.log(pw.inc), np.log(pw.pl)
b0, a0 = np.polyfit(lx, ly, 1)
fit_keep = (ly - (a0 + b0 * lx)).abs() < np.log(2)     # drop extreme exchange-rate cases (e.g. official vs market rates) from the fit
pb, pa = np.polyfit(lx[fit_keep], ly[fit_keep], 1)
pw["expected"] = np.exp(pa + pb * lx)
pw["above"] = pw.pl / pw.expected * 100 - 100
gdp21 = sql("select iso3, value from world_series where year = 2021 and indicator = 'NY.GDP.PCAP.CD'").set_index("iso3").value
pg = pw.join((gdp21 / gdp21["USA"] * 100).rename("ginc"), how="inner")
gx, gy = np.log(pg.ginc), np.log(pg.pl)
g0, h0 = np.polyfit(gx, gy, 1); gk = (gy - (h0 + g0 * gx)).abs() < np.log(2)
g1, h1 = np.polyfit(gx[gk], gy[gk], 1)
above_gdp = pg.at["PRI", "pl"] / np.exp(h1 + g1 * np.log(pg.at["PRI", "ginc"])) * 100 - 100
lo_hi = sorted([above_gdp, pw.at["PRI", "above"]])
peers = pw[(pw.inc >= 25) & (pw.inc <= 40) & (pw.index != "PRI")]
isl = ["BRB", "TCA", "BHS", "PYF", "ABW", "CUW", "KNA"]


def price_scatter(h=420):
    left, right, top, bot = 70, W - 30, 20, h - 50
    xr, yr = (np.log(4), np.log(180)), (20, 150)
    xs = lambda v: scale(np.log(v), xr[0], xr[1], left, right)
    ys = lambda v: scale(v, yr[0], yr[1], bot, top)
    body = ""
    for t in (25, 50, 75, 100, 125, 150):
        body += f'<line x1="{left}" x2="{right}" y1="{ys(t):.1f}" y2="{ys(t):.1f}" stroke="{RULE}" stroke-width="1"/>'
        body += text(left - 10, ys(t) + 6, str(t), 17, INK2, "end")
    for t in (5, 10, 25, 50, 100):
        body += text(xs(t), h - 18, f"{t}%", 17, INK2, "middle")
    xx = np.linspace(4.5, 175, 40)
    pts = " ".join(f"{xs(v):.1f},{ys(np.exp(pa + pb * np.log(v))):.1f}" for v in xx)
    body += f'<polyline points="{pts}" fill="none" stroke="{INK2}" stroke-width="2" stroke-dasharray="6 6"/>'
    for k, r in pw.iterrows():
        if not (4 <= r.inc <= 180 and 20 <= r.pl <= 150):
            continue
        c = PR if k == "PRI" else (US if k == "USA" else (PALE if k in isl else OTHER))
        body += f'<circle cx="{xs(r.inc):.1f}" cy="{ys(r.pl):.1f}" r="{11 if k in ("PRI", "USA") else 6}" fill="{c}" stroke="{BG}" stroke-width="1.5"/>'
    lab = {"PRI": ("Puerto Rico", 14, -12, "start", PR, 800), "USA": ("US", 14, 6, "start", US, 800),
           "PRT": ("Portugal", 10, 20, "start", INK2, 400), "GRC": ("Greece", -12, -12, "end", INK2, 400),
           "BRB": ("Barbados", 10, -8, "start", INK2, 400), "BHS": ("Bahamas", -12, -10, "end", INK2, 400),
           "MEX": ("Mexico", 0, 26, "middle", INK2, 400), "DOM": ("Dominican Rep.", 0, 28, "middle", INK2, 400),
           "CHE": ("Switzerland", -12, -10, "end", INK2, 400)}
    for k, (nm, dx, dy, anc, col, wt) in lab.items():
        if k in pw.index:
            r = pw.loc[k]
            body += text(xs(r.inc) + dx, ys(r.pl) + dy, nm, 20 if k in ("PRI", "USA") else 17, col, anc, wt)
    body += text(left + 8, top + 18, "Consumer prices, US = 100", 18, INK2, weight=700)
    body += text(right, bot - 10, "GNI per person, % of US (log scale) →", 18, INK2, "end", 700)
    return svg(W, h, body)


pri = pw.loc["PRI"]
page(f"""
<div class="kicker">Context · what we make vs what we pay</div>
<h2>Puerto Rico's prices are estimated at about {pri.pl:.0f}% of the US level, on about a third of US national income per person</h2>
<p class="dek">Each dot is a country: consumer prices (US = 100) against national income (GNI) per person, 2021. Puerto Rico's price level is a World Bank estimate; it did not take part in the 2021 price survey. Dashed line: the typical price level at each income. Light dots: other islands.</p>
<div class="chart">{price_scatter(330)}</div>
<div class="row3">
  <div><b>{pri.pl:.0f}</b>Puerto Rico's estimated consumer price level (US = 100), above Italy ({pw.at['ITA', 'pl']:.0f}) and Spain ({pw.at['ESP', 'pl']:.0f})</div>
  <div><b>{peers.pl.median():.0f}</b>median price level of the {len(peers)} countries with GNI per person 25% to 40% of the US ({sum(i in isl or i in ('NRU',) for i in peers.index)} of them small islands), such as Portugal ({pw.at['PRT', 'pl']:.0f}) and Greece ({pw.at['GRC', 'pl']:.0f})</div>
  <div><b>+{lo_hi[0]:.0f} to {lo_hi[1]:.0f}%</b>Puerto Rico above the typical level for its income, depending on whether income is GDP or GNI per person. Barbados is +{pw.at['BRB', 'above']:.0f}%</div>
</div>
{takeaway(f"Richer places usually pay more, so the fair test is against similar incomes: Puerto Rico sits somewhat above the typical level, as most small islands do (an inference; shipping costs are not measured). The bigger story: prices near US levels on about a third of US income per person.")}""",
     f"Source: World Bank WDI, 2021 (PA.NUS.PRVT.PP / PA.NUS.FCRF; NY.GNP.PCAP.CD). Log-scale trend; {int((~fit_keep).sum())} outliers (mostly currency mismatches) excluded. Puerto Rico's price level is modeled, not surveyed.")

# 11b where the money goes
gg = sql("""with g as (select iso3, country, year, max(case when indicator = 'NY.GDP.MKTP.CD' then value end) gdp,
            max(case when indicator = 'NY.GNP.MKTP.CD' then value end) gni from world_series
            where indicator in ('NY.GDP.MKTP.CD', 'NY.GNP.MKTP.CD') group by all)
            select iso3, country, gni / gdp * 100 as kept from g where year = 2024 and gdp > 0 and gni > 0 order by kept""")
gk = list(gg.head(6).iso3) + ["CHE", "DEU", "MEX", "USA"]
gsel = gg[gg.iso3.isin(gk)].sort_values("kept", ascending=False)
grows = [(("Puerto Rico" if i == "PRI" else c), v, "PR" if i == "PRI" else ("US" if i == "USA" else "o")) for i, c, v in zip(gsel.iso3, gsel.country, gsel.kept)]
g_low = gdp.drop(index=["US", "PR"]).gdp_per_person
page(f"""
<div class="kicker">Context · where the money goes</div>
<h2>About a third of what Puerto Rico produces is paid out to owners elsewhere: in 2024 only Luxembourg kept a smaller share</h2>
<p class="dek">National income (GNI) as a share of output (GDP), 2024. GDP counts what is produced in a place; GNI counts the income its residents and businesses keep, after profits and interest paid to owners elsewhere. The lowest countries with 2024 data, and some comparisons.</p>
{ranked(grows, lambda v: f"{v:.0f}%", 110)}
<div class="row3">
  <div><b>{money(gdp.at['PR', 'gdp_per_person'])}</b>GDP per person in Puerto Rico in 2025, below every state (lowest, {NAMES[g_low.idxmin()]}, {money(g_low.min())}; US {money(gdp.at['US', 'gdp_per_person'])})</div>
  <div><b>{money(pr_gni)}</b>GNI per person once the outflow is taken out</div>
  <div><b>{money(pr.per_capita_income)}</b>cash income per resident (Census), what households actually report receiving</div>
</div>
{takeaway("Puerto Rico's pattern matches Ireland and Luxembourg, places where multinational companies book large profits. On the island this is mostly manufacturing, led by pharmaceuticals and medical devices (an inference from the industry mix, not shown in this data). The output counts in GDP, partly because of where profits are booked for tax purposes, but the profits belong to owners outside Puerto Rico. Even before the outflow, output per person is below every state.")}""",
     "Sources: World Bank, World Development Indicators (NY.GDP.MKTP.CD, NY.GNP.MKTP.CD, NY.GNP.PCAP.CD), 2024 for the country ranking; BEA SAGDP1 (current-dollar GDP by state, 2025) with ACS population; ACS table B19301.")

# 11c taxes
HAC = {"Individual income tax": 3006.9, "Corporate income tax": 3270.0, "Sales and use tax (IVU)": 3015.7,
       "Withheld on payments to nonresidents": 1040.9, "Motor vehicles": 668.5, "Alcohol and cigarettes": 365.3, "Federal excise on rum shipped to the US": 222.2,
       "Act 154 excise on foreign corporations": 108.3, "Other": 1936.1}       # Hacienda, net General Fund revenue FY2025, $ millions
HAC_TOT = 13633.8
SALES = {"PR": 11.5, "LA": 10.13, "US": 7.53}   # Tax Foundation July 1, 2026 combined rates; PR 10.5% + 1% municipal (PwC)
pop25 = pr.population
outflow = (sql("select max(case when indicator='NY.GDP.MKTP.CD' then value end) - max(case when indicator='NY.GNP.MKTP.CD' then value end) d from world_series where iso3='PRI' and year=2025").d.iloc[0]) / 1e6
corp_side = HAC["Corporate income tax"] + HAC["Withheld on payments to nonresidents"] + HAC["Act 154 excise on foreign corporations"]
ivu_hh = HAC["Sales and use tax (IVU)"] * 1e6 / pr.households
hrows = [(k, v, "PR" if k in ("Individual income tax", "Sales and use tax (IVU)") else "o") for k, v in HAC.items()]
page(f"""
<div class="kicker">Context · taxes</div>
<h2>Puerto Rico's 11.5% sales tax is above every state's average combined rate, and income, corporate and sales taxes each bring in about $3 billion</h2>
<p class="dek">Puerto Rico government General Fund revenue, fiscal year 2025 (July 2024 to June 2025), in millions of dollars, net of refunds. Claret: taxes paid mainly by households.</p>
<div class="pair ladder">{compare(hrows, 3500, lambda v: f"${v:,.0f}M")}</div>
<div class="row3">
  <div><b>{SALES['PR']}%</b>sales tax (IVU) on most purchases, above the highest state average, Louisiana ({SALES['LA']}%), and the US ({SALES['US']}%). Most groceries and prescription medicines are exempt</div>
  <div><b>{money(ivu_hh)}</b>General Fund IVU per household a year. This is revenue divided by households, not what a household pays: visitors and businesses pay part of it</div>
  <div><b>{corp_side / HAC_TOT * 100:.0f}%</b>of General Fund revenue comes from corporate income tax, withholding on payments to nonresidents and the Act 154 excise</div>
</div>
{takeaway(f"Residents generally do not pay federal income tax on island income, but they pay Puerto Rico income tax, the IVU and federal Social Security and Medicare payroll taxes. About two thirds of General Fund revenue comes, in similar amounts, from individual income tax, corporate tax and the IVU.")}""",
     "Sources: Departamento de Hacienda, net General Fund revenue, FY2025 close (press release); Tax Foundation, state and local sales tax rates, July 1, 2026; PwC Worldwide Tax Summaries, Puerto Rico (IVU 10.5% + 1% municipal); World Bank GDP and GNI; ACS 2025 households.")

# 11d taxes at the same salary (single filer, wages only, tax year 2025)
def fed_tax(w):
    t = max(w - 15750, 0)                       # 2025 standard deduction, single (One Big Beautiful Bill Act)
    br = [(11925, .10), (48475, .12), (103350, .22)]
    tax, lo = 0.0, 0
    for hi, r in br:
        tax += max(min(t, hi) - lo, 0) * r; lo = hi
    return tax


def ms_tax(w):
    t = max(w - 6000 - 2300, 0)                 # personal exemption and standard deduction, single
    return max(t - 10000, 0) * .044             # 2025: first $10,000 exempt, 4.4% above


def pr_tax(w):
    t = max(w - 3500, 0)                        # personal exemption, single; no itemized deductions assumed
    if t <= 9000: x = 0
    elif t <= 25000: x = (t - 9000) * .07
    elif t <= 41500: x = 1120 + (t - 25000) * .14
    elif t <= 61500: x = 3430 + (t - 41500) * .25
    else: x = 8430 + (t - 61500) * .33
    return x * (.92 if w <= 100000 else .95)    # line 17: 92% if gross income is $100,000 or less


def pr_relief(w):
    """2025 one-time relief (RC 6-2026): line 17 tax minus tax under the lower 2025 relief table."""
    t = max(w - 3500, 0)
    if t <= 12500: y = 0
    elif t <= 25000: y = (t - 12500) * .06
    elif t <= 50000: y = 750 + (t - 25000) * .12
    elif t <= 100000: y = 3750 + (t - 50000) * .24
    else: y = 15750 + (t - 100000) * .29
    return max(pr_tax(w) - y, 0) if t <= 150000 else 0


def pr_work_credit(w):
    """Credito por trabajo 2025, no dependents (BI RI 26-01): 15% phase-in to $1,794, minus 15% above $19,130."""
    return max(min(w * .15, 1794) - max(w - 19130, 0) * .15, 0)


def pr_net(w):
    return pr_tax(w) - pr_relief(w) - pr_work_credit(w)


FICA = .0765
salaries = [30000, 60000]
places = [("Puerto Rico", lambda w: 0.0, pr_net, SALES["PR"], "PR"), ("Mississippi", fed_tax, ms_tax, 7.06, "o"), ("Texas", fed_tax, lambda w: 0.0, 8.20, "o")]


def tax_rows(w):
    out = ""
    for nm, f, loc, sales, kind in places:
        fi, li, pay = f(w), loc(w), w * FICA
        tot = fi + li + pay
        c = "p" if kind == "PR" else ""
        out += (f'<div class="tr"><span>{nm}</span><em>{money(fi)}</em><em>{money(li)}</em><em>{money(pay)}</em>'
                f'<em class="{c}">{money(tot)}</em><em class="{c}">{tot / w * 100:.1f}%</em><em>{sales:.1f}%</em></div>')
    return out


head = '<div class="tr th"><span></span><em>Federal<br>income tax</em><em>State or PR<br>income tax</em><em>Social Security<br>and Medicare</em><em>Total</em><em>Share of<br>salary</em><em>Sales tax<br>rate</em></div>'
page(f"""
<div class="kicker">Context · taxes on a paycheck</div>
<h2>Puerto Rico's income tax takes the place of federal income tax: a worker pays less than in Mississippi, and about what a Texas worker pays at $60,000</h2>
<p class="dek">Tax year 2025: single filer, wages only, no children, standard deductions. Puerto Rico is after its work credit and 2025 relief payment. Island residents generally pay no federal income tax on island income, but the same Social Security and Medicare tax.</p>
<h3 class="sub">Salary of $30,000</h3>
<div class="tbl tax">{head}{tax_rows(30000)}</div>
<h3 class="sub">Salary of $60,000</h3>
<div class="tbl tax">{head}{tax_rows(60000)}</div>
{takeaway(f"No federal income tax does not mean no income tax: Puerto Rico's own tax rises to 25% on taxable income above $41,500. The 2025 relief was authorized for that year only; without it, the $60,000 worker would owe {money(pr_tax(60000) + 60000 * FICA)}, about the same as in Mississippi. The sales tax is also higher. One household type; children and deductions change the numbers.")}""",
     "Sources: IRS 2025 brackets, $15,750 deduction; Hacienda 2025 return instructions (rates, $3,500 exemption, 92% factor), RC 6-2026 relief, BI RI 26-01 work credit; Mississippi DOR 2025; Tax Foundation, July 2026.")

# 12 world labor force
r_l, n_l, d_l = world_rank("SL.TLF.CACT.ZS")
keep_l = ["USA", "DOM", "JAM", "CAN", "MEX", "DEU", "GBR", "ESP", "CRI", "CUB", "GRC", "ITA", "PRI"]
sel = pd.concat([d_l[d_l.iso3.isin(keep_l)], d_l.tail(3)])
lrows = [(("Puerto Rico" if i == "PRI" else c.replace(", Rep.", "")), v, "PR" if i == "PRI" else ("US" if i == "USA" else "o")) for i, c, v in zip(sel.iso3, sel.country, sel.value)]
page(f"""
<div class="kicker">Context · the world</div>
<h2>Puerto Rico's labor force participation is among the lowest in the world: {r_l} of {n_l}</h2>
<p class="dek">Share of people 15 and over working or looking for work, {YEAR}, International Labour Organization modeled estimates. Selected countries and the three lowest.</p>
{ranked(lrows, pct, 75, gap_after=len(lrows) - 4)}
{takeaway(f"Only {n_l - r_l} of {n_l} countries and territories with data have a lower rate, among them Yemen and Djibouti. Italy ({wb('SL.TLF.CACT.ZS', 'ITA'):.0f}%) and Greece ({wb('SL.TLF.CACT.ZS', 'GRC'):.0f}%), among the lowest in Europe, are both above Puerto Rico. This uses the ILO's age 15+ definition, so the Puerto Rico figure ({wb('SL.TLF.CACT.ZS', 'PRI'):.1f}%) differs from the Census figure ({pr.lfpr:.1f}%, age 16+) on page {LF_PAGE}.")}""",
     "Source: World Bank, World Development Indicators, SL.TLF.CACT.ZS (ILO modeled estimate).")

# 13 summary
page(f"""
<div class="kicker">Summary</div>
<h2>Seven things to take away</h2>
<ol class="sum">
  <li><div><b>Income is far below every state.</b> The median household earned {money(pr.median_hh_income)} in {YEAR}, {pr.median_hh_income / us.median_hh_income * 100:.0f}% of the US median and {pr.median_hh_income / poor_v * 100:.0f}% of {NAMES[poor_k]}'s. Even the highest-income municipio is below the poorest state.</div></li>
  <li><div><b>Per person, the gap narrows but stays large.</b> Income per person is {pr.per_capita_income / us.per_capita_income * 100:.0f}% of the US level and a full-time worker earns {pr.median_earnings_fulltime / us.median_earnings_fulltime * 100:.0f}% of US pay. The top 5% average {pr.mean_income_top5 / pr.mean_income_q1:.0f} times the bottom 20%, and about a third of what the island produces leaves as income to owners elsewhere.</div></li>
  <li><div><b>The safety net carries more weight, with less money per person.</b> {pr.poverty_rate:.0f}% of residents are in poverty and {pr.medicaid_pct:.0f}% have Medicaid-type coverage, yet Medicaid spends about a third as much per enrollee as in the states ({money(MCD['PR'])} vs {money(MCD['states'])}).</div></li>
  <li><div><b>Housing is much cheaper in dollars, only a little cheaper relative to pay.</b> Typical housing costs {money(pr.median_housing_cost)} a month per household, and {pr.own_free_pct:.0f}% of households own outright. Renters pay {pr.median_rent_pct_income:.0f}% of income (US {us.median_rent_pct_income:.0f}%), electricity takes a bigger share of income than in any state, and gas costs about as much as in the US.</div></li>
  <li><div><b>Fewer than half of adults are in the labor force.</b> {pr.lfpr:.0f}% are working or looking, against {us.lfpr:.0f}% in the US. Puerto Rico is older than any state and keeps losing young adults to the states.</div></li>
  <li><div><b>Prices are close to the US; income is not.</b> Consumer prices were estimated at {pri.pl:.0f}% of the US level in 2021, on about a third of US national income per person, and the {SALES['PR']}% sales tax is above every state's average combined rate.</div></li>
  <li><div><b>Degrees do not close the gap, and progress is slow.</b> {pr.bachelors_pct:.0f}% of adults 25 and over have a bachelor's degree, more than in {n_below('bachelors_pct')} states. The median has grown faster than the US since 2021, from {ratio.iloc[0]:.0f}% to {ratio.iloc[-1]:.0f}% of the US level.</div></li>
</ol>""", "Figures from the pages above. Sources and definitions on the next page.")

# 14 sources
page(f"""
<div class="kicker">Sources and method</div>
<h2>All figures come from public data and are rebuilt by one script</h2>
<p class="dek" style="margin-top:-8px">A few are typed in from published tables (HUD, Zillow, MACPAC, Hacienda, tax rates).</p>
<div class="src">
  <div><h3>U.S. Census Bureau</h3>
  <p><b>American Community Survey (ACS), 1-year estimates, 2021 to {YEAR}.</b> Income, poverty, assistance, health coverage, labor force and education for the 50 states, DC and the US. Table-based summary files, www2.census.gov/programs-surveys/acs/summary_file</p>
  <p><b>Puerto Rico Community Survey (PRCS).</b> The ACS as run in Puerto Rico, same methods and files. 1-year estimates for the island, 2020-2024 5-year estimates for the municipios.</p>
  <h3 style="margin-top:14px">Program rules</h3>
  <p>USDA Food and Nutrition Service, Nutrition Assistance Program for Puerto Rico. Social Security Administration, SSI eligibility in the territories.</p></div>
  <div><h3>World Bank</h3>
  <p><b>World Development Indicators.</b> GNI per person (PPP and Atlas), GDP per person, total GDP and GNI, and labor force participation (ILO modeled estimates) and consumer price levels (ICP 2021) for every country. api.worldbank.org</p>
  <h3 style="margin-top:14px">Other federal and local sources</h3>
  <p><b>EIA:</b> electricity bills (EIA-861M) and US gasoline prices. <b>BEA:</b> GDP by state. <b>USAspending.gov:</b> federal spending by state, FY2024-2025. <b>MACPAC:</b> Medicaid spending per enrollee, FY2024. <b>DACO:</b> Puerto Rico gasoline prices. <b>HUD:</b> FY2026 fair market rents (via NLIHC Out of Reach 2026). <b>Zillow:</b> Rental Manager listings, Dec 2026. <b>Taxes:</b> Hacienda revenue FY2025; Tax Foundation; PwC.</p></div>
</div>
<h3 class="sub">Terms used</h3>
<ul>
  <li><b>Median household income:</b> the middle value; half of households earn more. <b>Average (mean):</b> total income divided by households, pulled up by high earners. <b>Per capita:</b> total income divided by all residents.</li>
  <li><b>Income</b> is cash income before taxes, as reported by residents; non-cash help such as food assistance or health coverage is not included.</li>
  <li><b>Housing cost</b> includes rent or mortgage, utilities, property tax and insurance. <b>Cost burdened:</b> paying 30% or more of income on housing. US price surveys skip Puerto Rico; overall prices are compared only through the World Bank.</li>
  <li><b>Poverty line:</b> the official federal thresholds, the same in Puerto Rico and the states. <b>Labor force participation:</b> share of people 16+ (Census) or 15+ (ILO) working or looking for work.</li>
  <li>Survey figures carry margins of error; most of the Puerto Rico gaps here are far larger. Statements marked as inferences are interpretation, not measured by this data.</li>
</ul>
<h3 class="sub">How it was built</h3>
<p class="note">Python (pandas, DuckDB), built with Claude Code as a pair programmer. I set the questions and checked the figures against the source tables. Includes a tool where Claude answers plain-English questions with SQL on this data. Code and data: github.com/shippyfoxy/puerto-rico-income-analysis</p>
<p class="note copy">© 2026 Eduardo Bonilla. All rights reserved. Analysis, writing and design are my own work; the underlying data is public. You may share this report unchanged with credit to the author.</p>
""", f"Data downloaded December 2026. Report generated by report/build_report.py.", "srcpage")

CSS = f"""
@page{{size:1080px 1350px;margin:0}}
*{{box-sizing:border-box;margin:0}}
body{{background:{BG};color:{INK};font-family:'Libre Franklin',Inter,Arial,sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.page{{width:1080px;height:1350px;padding:64px 64px 30px;position:relative;overflow:hidden;page-break-after:always;background:{BG};display:flex;flex-direction:column;gap:22px}}
.kicker{{font-size:20px;font-weight:700;color:{PR};border-top:6px solid {INK};padding-top:16px;width:100%}}
h1{{font-size:68px;line-height:1.04;letter-spacing:-.02em;font-weight:800}}
h2{{font-size:44px;line-height:1.08;letter-spacing:-.02em;font-weight:800}}
h3{{font-size:21px;font-weight:700}}
.sub{{margin-top:6px;border-bottom:1px solid {RULE};padding-bottom:6px}}
.lede{{font-size:25px;line-height:1.45;color:{INK2};max-width:900px}}
.dek{{font-size:22px;line-height:1.45;color:{INK2}}}
.note{{font-size:20px;line-height:1.5;color:{INK2}}}
.chart svg{{display:block;width:100%;height:auto;font-family:inherit}}
.kpis{{display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:2px solid {INK}}}
.kpis div{{padding:26px 22px 26px 0;border-bottom:1px solid {RULE};display:flex;flex-direction:column;gap:6px}}
.kpis div:nth-child(odd){{border-right:1px solid {RULE}}}.kpis div:nth-child(even){{padding-left:28px}}
.kpis b{{font-size:76px;line-height:1;letter-spacing:-.03em;color:{PR};font-weight:800}}
.kpis span{{font-size:22px;font-weight:600}}.kpis small{{font-size:19px;color:{INK2}}}
.toc{{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;margin-top:auto}}
.toc div{{font-size:19px;line-height:1.4;color:{INK2};border-top:2px solid {PR};padding-top:10px}}.toc b{{display:block;color:{INK};font-size:22px}}
.row3{{display:grid;grid-template-columns:repeat(3,1fr);gap:28px;margin-top:auto;border-top:2px solid {INK};padding-top:18px}}
.row3.two{{grid-template-columns:1fr 1fr}}
.row3 div{{font-size:19px;line-height:1.4;color:{INK2}}}.row3 b{{display:block;font-size:44px;color:{INK};letter-spacing:-.02em;font-weight:800;margin-bottom:4px}}
.legend{{font-size:19px;color:{INK2};display:flex;gap:10px;align-items:center}}.legend i{{width:18px;height:18px;border-radius:3px;display:inline-block;margin-left:14px}}.legend i:first-child{{margin-left:0}}
.duo{{display:grid;grid-template-columns:1fr 1fr;gap:44px}}
.pair{{display:flex;flex-direction:column;gap:14px}}
.bar2,.hb{{display:grid;grid-template-columns:130px 1fr 110px;align-items:center;gap:12px;font-size:19px}}
.bar2 i,.hb i{{height:34px;display:block}}.bar2 b,.hb b{{display:block;height:100%;border-radius:0 4px 4px 0}}
.bar2 em,.hb em{{font-style:normal;font-weight:700;font-size:22px;white-space:nowrap}}
.hb{{grid-template-columns:150px 1fr 80px}}.hb i{{height:24px}}.hb em{{font-size:19px}}
.freq{{display:grid;grid-template-columns:1fr 1fr;gap:44px;margin-top:10px}}
.freq h3{{margin-bottom:24px;font-size:28px}}.freq{{margin-top:30px}}.freq p{{font-size:22px;margin-top:14px;color:{INK2}}}.freq p b{{font-size:56px;color:{INK};letter-spacing:-.02em;font-weight:800}}
.src{{display:grid;grid-template-columns:1fr 1fr;gap:40px}}.src p{{font-size:19px;line-height:1.5;color:{INK2};margin-top:12px}}.src b{{color:{INK}}}
ul{{padding-left:24px;display:flex;flex-direction:column;gap:10px}}li{{font-size:19px;line-height:1.5;color:{INK2}}}
footer{{margin-top:auto;display:flex;justify-content:space-between;gap:40px;font-size:15px;line-height:1.4;color:{INK2};border-top:1px solid {RULE};padding-top:10px}}
footer span:first-child{{max-width:720px}}.row3+footer,.toc+footer{{margin-top:22px}}footer span:last-child{{white-space:nowrap}}
.cover h1{{margin-top:4px;font-size:52px}}.cover .kpis div{{padding-top:18px;padding-bottom:18px}}.cover .kpis b{{font-size:64px}}
ol.sum{{padding-left:0;list-style:none;counter-reset:n;display:flex;flex-direction:column;gap:0;border-top:2px solid {INK}}}
ol.sum li{{counter-increment:n;display:grid;grid-template-columns:64px 1fr;font-size:22px;line-height:1.42;color:{INK2};padding:18px 0;border-bottom:1px solid {RULE}}}
ol.sum li::before{{content:counter(n);font-size:44px;font-weight:800;color:{PR};line-height:1}}
ol.sum li b{{color:{INK};display:block;font-size:26px}}
.mmh,.mm{{display:grid;grid-template-columns:200px 1fr 110px 120px 90px;gap:12px;align-items:center}}.mmh{{font-size:16px;color:{INK2};font-weight:700;grid-template-columns:200px 1fr 110px 120px 90px}}.mmh span:first-child{{grid-column:1/3}}
.mms{{display:flex;flex-direction:column;gap:9px}}.mm span{{font-size:20px;font-weight:600}}.mm i{{display:flex;height:24px}}.mm i b{{display:block;height:100%}}.mm em{{font-style:normal;text-align:right;font-size:20px;color:{INK2}}}.mm em.p{{color:{PR};font-weight:800}}
.take{{background:#fff4f0;border-left:6px solid {PR};padding:18px 22px;font-size:21px;line-height:1.45;margin-top:auto}}
.take b{{display:block;font-size:17px;color:{PR};margin-bottom:4px}}
.row3+.take{{margin-top:22px}}.take+footer{{margin-top:22px}}
.ranks{{display:flex;flex-direction:column;gap:5px}}
.rk{{display:grid;grid-template-columns:200px 1fr 90px;gap:12px;align-items:center;font-size:19px;color:{INK2}}}
.rk i{{height:26px;display:block}}.rk b{{display:block;height:100%;border-radius:0 3px 3px 0}}
.rk em{{font-style:normal;text-align:right;white-space:nowrap}}.rk.hl{{color:{INK};font-weight:800}}.rk.hl em{{font-weight:800}}
.calc{{display:grid;gap:10px;border-top:2px solid {INK};border-bottom:1px solid {RULE};padding:20px 0}}
.calc-row,.calc-head{{display:grid;grid-template-columns:200px 1fr 40px 1fr 40px 1fr;align-items:baseline}}
.calc-row{{font-size:30px}}.calc-row b{{font-size:44px;font-weight:800;letter-spacing:-.02em}}.calc-row .who{{font-size:22px;font-weight:700}}
.calc-row.pr .tot{{color:{PR}}}.calc-row.us .tot{{color:{US}}}.tot{{font-size:48px;font-weight:800}}.op{{color:{INK2}}}
.calc-head{{font-size:17px;color:{INK2};order:-1}}
.srcpage li,.srcpage .src p,.srcpage .note{{font-size:17px}}
.byline{{font-size:22px;color:{INK2};margin-top:-6px}}.byline b{{color:{INK}}}.copy{{font-weight:600;color:{INK}}}.srcpage{{gap:12px}}
.rk.gap{{color:{INK2};font-size:22px;line-height:.6}}
.mtab{{border-top:2px solid {INK}}}
.ms{{display:grid;grid-template-columns:270px 120px 120px 130px 1fr;gap:14px;align-items:center;padding:20px 0;border-bottom:1px solid {RULE};font-size:21px}}
.ms span{{font-weight:600}}.ms em{{font-style:normal;text-align:right;color:{INK2}}}.ms em.p{{color:{PR};font-weight:800;font-size:24px}}
.ms i{{display:block;height:30px;background:#fff4f0;position:relative;margin-left:12px}}.ms i b{{display:block;height:100%;background:{PR};border-radius:0 3px 3px 0}}
.ms i u{{position:absolute;left:calc(100% * 0);top:3px;text-decoration:none;font-style:normal;font-weight:800;color:#fff;padding-left:10px}}
.ms.head{{font-size:16px;color:{INK2};padding:10px 0}}.ms.head em,.ms.head i{{font-size:16px;font-weight:600;color:{INK2};background:none;height:auto}}.ms.head em.p{{font-size:16px}}
.panels{{display:grid;grid-template-columns:1fr 1fr;gap:34px 44px}}.panels h3{{font-size:20px;line-height:1.3;min-height:52px}}
.panels .bar2{{grid-template-columns:150px 1fr 70px}}.panels .bar2 i{{height:30px}}
.ladder .bar2{{grid-template-columns:430px 1fr 90px}}.ladder{{gap:8px}}.ladder .bar2 i{{height:24px}}.ladder .bar2{{font-size:18px}}.ladder .bar2 em{{font-size:20px}}
.row1{{display:flex;flex-direction:column;gap:18px;border-top:2px solid {INK};padding-top:14px}}.row1 div{{font-size:19px;line-height:1.4;color:{INK2}}}.row1 b{{display:block;font-size:40px;color:{INK};font-weight:800;letter-spacing:-.02em}}
.tbl{{border-top:2px solid {INK}}}.tr{{display:grid;grid-template-columns:1fr 96px 80px 104px 90px 100px 80px;gap:10px;align-items:center;padding:16px 0;border-bottom:1px solid {RULE};font-size:21px}}.tr span{{font-weight:600}}.tr em{{font-style:normal;text-align:right;color:{INK2}}}.tr em.p{{color:{PR};font-weight:800}}.tr.th{{font-size:15px;padding:8px 0}}.tr.th em,.tr.th em.p{{font-size:15px;font-weight:700;color:{INK2}}}.tax .tr{{grid-template-columns:150px 1fr 1fr 1fr 1fr 90px 90px;font-size:20px;padding:12px 0}}.tax .tr.th{{font-size:14px}}.tr.tot{{border-top:2px solid {INK};font-weight:700}}
.axis{{font-size:18px;color:{INK2};text-align:right;margin-top:-14px}}
"""

doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Puerto Rico Income Report</title>
<meta name="viewport" content="width=1080">
<link href="https://fonts.googleapis.com/css2?family=Libre+Franklin:wght@400;600;700;800&display=block" rel="stylesheet">
<style>{CSS}</style></head><body>{''.join(pages)}</body></html>"""

html_path = OUT / "pr_income_report.html"
html_path.write_text(doc, encoding="utf-8")
print(f"{len(pages)} pages -> {html_path}")

chrome = shutil.which("google-chrome") or shutil.which("chromium")
if chrome:
    pdf = OUT / "Puerto_Rico_Income_Report.pdf"
    subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                    "--virtual-time-budget=15000", "--run-all-compositor-stages-before-draw",
                    f"--print-to-pdf={pdf}", html_path.as_uri()], check=True, capture_output=True)
    print(f"PDF -> {pdf}")
    if shutil.which("pdftoppm"):  # page images for the README and LinkedIn posts
        (OUT / "pages").mkdir(exist_ok=True)
        subprocess.run(["pdftoppm", "-png", "-r", "72", str(pdf), str(OUT / "pages" / "page")], check=True)
