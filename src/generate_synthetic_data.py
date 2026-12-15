"""
Generate a FULLY SYNTHETIC results-framework dataset.

No real project, value or identifier is used. Only the *structure* of a
results framework (project -> indicator -> multiplier) is reproduced, with
generic indicator names and randomly generated, internally consistent values.

Usage:  python -m src.generate_synthetic_data  [--projects 150] [--seed 42]
Output: data/synthetic/results_data.csv
"""
import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from src.config import DATA_FILE

REGIONS = {
    "APR": ["Country A1", "Country A2", "Country A3", "Country A4", "Country A5"],
    "ESA": ["Country E1", "Country E2", "Country E3", "Country E4", "Country E5"],
    "WCA": ["Country W1", "Country W2", "Country W3", "Country W4"],
    "LAC": ["Country L1", "Country L2", "Country L3", "Country L4"],
    "NEN": ["Country N1", "Country N2", "Country N3"],
}
SECTORS = ["Agricultural Development", "Rural Development", "Credit and Financial Services",
           "Marketing/Storage/Processing", "Irrigation", "Livestock", "Fisheries"]
LENDING_TERMS = ["HIGHLY_CONCESSIONAL", "BLEND", "ORDINARY", "GRANT"]
FINANCING_TYPES = ["LOAN", "GRANT", "LOAN_AND_GRANT"]
STATUSES = ["Designed", "Approved", "Available for Disbursement", "Completed", "Closed"]
BOOL = ["TRUE", "FALSE", "N/A"]

# Generic indicators, each with its disaggregations (multipliers) and unit.
# "total_of" means the multiplier equals the sum of the listed multipliers.
INDICATORS = [
    {"code": "1", "name": "Persons receiving services promoted or supported by the project",
     "type": "Core", "result_type": "Outreach", "objective": "Access to services",
     "multipliers": [("Females", "Females"), ("Males", "Males"), ("Young people", "Young people"),
                     ("Total number of persons receiving services", "Number of people")],
     "total": ("Total number of persons receiving services", ["Females", "Males"]),
     "scale": (2_000, 150_000)},
    {"code": "1.a", "name": "Corresponding number of households reached",
     "type": "Core", "result_type": "Outreach", "objective": "Access to services",
     "multipliers": [("Women-headed households", "Households"), ("Non-women-headed households", "Households"),
                     ("Households", "Households")],
     "total": ("Households", ["Women-headed households", "Non-women-headed households"]),
     "scale": (1_000, 60_000)},
    {"code": "1.1.4", "name": "Persons trained in production practices and/or technologies",
     "type": "Core", "result_type": "Output", "objective": "Productivity",
     "multipliers": [("Women trained", "Females"), ("Men trained", "Males"),
                     ("Total persons trained", "Number of people")],
     "total": ("Total persons trained", ["Women trained", "Men trained"]),
     "scale": (500, 30_000)},
    {"code": "2.2.1", "name": "Persons with new jobs/employment opportunities",
     "type": "Core", "result_type": "Outcome", "objective": "Market access",
     "multipliers": [("Females", "Females"), ("Males", "Males"), ("Total", "Number of people")],
     "total": ("Total", ["Females", "Males"]),
     "scale": (100, 8_000)},
    {"code": "3.2.2", "name": "Households reporting adoption of climate-resilient practices",
     "type": "Core", "result_type": "Outcome", "objective": "Resilience",
     "multipliers": [("Households", "Households"), ("Percentage of households", "Percentage (%)")],
     "total": None, "scale": (500, 25_000)},
    {"code": "P1", "name": "Hectares of land brought under climate-resilient management",
     "type": "Project-specific", "result_type": "Output", "objective": "Resilience",
     "multipliers": [("Hectares", "Hectares")], "total": None, "scale": (200, 20_000)},
]

def fmt(d):  # dd/mm/yyyy, like the source export
    return d.strftime("%d/%m/%Y") if d else None

def main(n_projects: int, seed: int, out: Path, reporting_years=(2021, 2022, 2023)):
    rnd = random.Random(seed)
    rows, row_id, mult_id, ind_id = [], 900_000_000, 1, 1
    for p in range(n_projects):
        region = rnd.choice(list(REGIONS))
        eb = date(2012, 1, 1) + timedelta(days=rnd.randint(0, 365 * 10))
        eif = eb + timedelta(days=rnd.randint(60, 300))
        completion = eif + timedelta(days=365 * rnd.randint(5, 8))
        project = {
            "project_id": f"SYN-{p+1:04d}",
            "project_short_name": f"SYNTH-{p+1:03d}",
            "project_name": f"Synthetic Rural Project {p+1:03d}",
            "region": region,
            "country": rnd.choice(REGIONS[region]),
            "financing_type": rnd.choice(FINANCING_TYPES),
            "project_type_sector": rnd.choice(SECTORS),
            "lending_terms": rnd.choice(LENDING_TERMS),
            "eb_approval_date": fmt(eb),
            "eif_date": fmt(eif),
            "completion_date": fmt(completion),
            "closing_date": fmt(completion + timedelta(days=180)),
            "project_status": rnd.choices(STATUSES, weights=[1, 2, 10, 3, 2])[0],
            "gender_transformational": rnd.choice(BOOL),
            "youth_sensitive": rnd.choice(BOOL),
            "nutrition_sensitive": rnd.choice(BOOL),
            "people_with_disabilities": rnd.choice(BOOL),
            "indigenous_people": rnd.choice(BOOL),
            "climate_finance": rnd.choice(BOOL),
            "adaptive_capacity": rnd.choice(BOOL),
        }
        performance = rnd.uniform(0.3, 1.3)       # how well this project tends to perform
        for ind in rnd.sample(INDICATORS, k=rnd.randint(3, len(INDICATORS))):
            base_target = rnd.randint(*ind["scale"])
            # End targets per multiplier (targets live at multiplier level)
            targets, female_share = {}, rnd.uniform(0.35, 0.6)
            for m, unit in ind["multipliers"]:
                if unit == "Percentage (%)":
                    targets[m] = rnd.choice([50, 60, 70, 80])
                elif m in ("Females", "Women trained", "Women-headed households"):
                    targets[m] = round(base_target * female_share)
                elif m in ("Males", "Men trained", "Non-women-headed households"):
                    targets[m] = round(base_target * (1 - female_share))
                elif m == "Young people":
                    targets[m] = round(base_target * rnd.uniform(0.2, 0.4))
                else:
                    targets[m] = base_target
            if ind["total"]:
                tot, parts = ind["total"]
                targets[tot] = sum(targets[x] for x in parts)

            cumulative = {m: 0.0 for m, _ in ind["multipliers"]}
            mids = {m: round(t * 0.5) for m, t in targets.items()}
            ids = {m: mult_id + i for i, (m, _) in enumerate(ind["multipliers"])}
            mult_id += len(ind["multipliers"])
            for y_idx, year in enumerate(reporting_years):
                project_year = max(1, year - eif.year + 1)
                for m, unit in ind["multipliers"]:
                    if ind["total"] and m == ind["total"][0]:
                        continue  # computed after its parts
                    planned = round(targets[m] / 6)
                    if unit == "Percentage (%)":
                        annual = None
                        cumulative[m] = round(min(100, targets[m] * performance * (y_idx + 1) / 3), 1)
                    else:
                        annual = round(planned * performance * rnd.uniform(0.6, 1.4))
                        cumulative[m] += annual
                    rows.append(dict(project, **_ind_cols(ind, ind_id), multiplier=m,
                                     multiplier_id=ids[m], unit=unit, reporting_year=year,
                                     project_year=project_year,
                                     annual_planned=planned if unit != "Percentage (%)" else None,
                                     annual_value=annual, cumulative_value=cumulative[m],
                                     baseline=0, mid_target=mids[m], end_target=targets[m],
                                     id=(row_id := row_id + 1)))
                if ind["total"]:
                    tot, parts = ind["total"]
                    part_rows = [r for r in rows[-len(parts) * 2 - 2:]
                                 if r["indicator_id"] == ind_id and r["reporting_year"] == year
                                 and r["multiplier"] in parts]
                    annual = sum(r["annual_value"] for r in part_rows)
                    cumulative[tot] += annual
                    rows.append(dict(project, **_ind_cols(ind, ind_id), multiplier=tot,
                                     multiplier_id=ids[tot], unit=dict(ind["multipliers"])[tot],
                                     reporting_year=year, project_year=project_year,
                                     annual_planned=sum(r["annual_planned"] for r in part_rows),
                                     annual_value=annual, cumulative_value=cumulative[tot],
                                     baseline=0, mid_target=mids[tot], end_target=targets[tot],
                                     id=(row_id := row_id + 1)))
            ind_id += 1

    df = pd.DataFrame(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"{len(df):,} rows | {df.project_id.nunique()} projects | "
          f"{df.indicator_id.nunique()} project-indicators -> {out}")

def _ind_cols(ind, ind_id):
    return {"indicator_id": ind_id, "indicator": f"{ind['code']}  {ind['name']}",
            "indicator_type": ind["type"], "indicator_result_type": ind["result_type"],
            "strategic_objective": ind["objective"]}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--projects", type=int, default=150)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=DATA_FILE)
    a = ap.parse_args()
    main(a.projects, a.seed, a.out)
