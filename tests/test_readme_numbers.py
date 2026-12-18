"""Fail if any number in the README Results section is not in the results files."""
import csv
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THRESHOLDS = {"3"}  # the 3-cent hurdle cutoff used in analyze.py (pct_hurdle_ge_3c)


def result_numbers():
    vals = set()

    def add(v):
        if isinstance(v, (int, float)):
            vals.add(repr(float(v)).rstrip("0").rstrip("."))
            vals.add(str(v))
        else:
            vals.update(re.findall(r"\d+(?:\.\d+)?", str(v)))
            vals.add(str(v))

    s = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    for v in s.values():
        for x in (v if isinstance(v, list) else [v]):
            add(x)
    for f in glob.glob(os.path.join(ROOT, "results", "by_*.csv")):
        for row in csv.DictReader(open(f)):
            for v in row.values():
                add(v)
                try:
                    add(float(v))
                except ValueError:
                    pass
    return vals


def readme_numbers():
    text = open(os.path.join(ROOT, "README.md")).read()
    block = text.split("<!-- results -->")[1].split("<!-- /results -->")[0]
    return re.findall(r"\d+(?:\.\d+)?", block)


def test_every_readme_number_is_in_results():
    have = result_numbers() | THRESHOLDS
    missing = [n for n in readme_numbers() if n not in have]
    assert not missing, f"README numbers not found in results: {missing}"


def test_headline_numbers_exact():
    s = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    text = open(os.path.join(ROOT, "README.md")).read()
    for phrase in [
        f"{s['markets']} markets",
        f"{s['bars']} hourly bars",
        f"costs {s['mean_taker_cost_both_sides_c']} cents per contract",
        f"only {s['mean_yes_gap_vs_last_c']} cents",
        f"Buying NO costs {s['mean_no_gap_vs_last_c']} cents",
        f"{s['pct_last_outside_quote']}% of bars",
        f"{s['idle_pct_last_outside_quote']}% of the time",
        f"against {s['traded_pct_last_outside_quote']}%",
        f"mean quoted spread is {s['mean_spread_c']} cents",
        f"mean taker fee is {s['mean_fee_c']} cents",
    ]:
        assert phrase in text, phrase


def test_series_costs_match_csv():
    text = open(os.path.join(ROOT, "README.md")).read()
    rows = {r["group"]: r for r in csv.DictReader(open(os.path.join(ROOT, "results", "by_series.csv")))}
    for code, name in [("KXNBAGAME", "NBA"), ("KXNCAAFGAME", "college football"),
                       ("KXNHLGAME", "NHL"), ("KXNFLGAME", "NFL"), ("KXHIGHNY", "NYC high temperature")]:
        v = rows[code]["mean_taker_cost_both_sides_c"]
        assert f"{v} for {name}" in text or f"{v} cents for {name}" in text or f"and {v} for {name}" in text, (code, v)
