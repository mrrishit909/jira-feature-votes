"""Step 2: does Atlassian build what customers vote for?

    ./venv/bin/python analysis.py   -> results/*.csv, results/summary.json

Every suggestion ends in one of five groups, from its Jira resolution:
  built      Fixed, Done, Deployed
  declined   Won't Fix, Won't Do
  timed out  Timed out, Low Engagement: closed *because* few people voted, so they are left out of every
             "do votes predict building" comparison (keeping them would make votes look predictive by definition)
  other      duplicates, answered questions, invalid, obsolete, tracked elsewhere ...
  open       no resolution yet
Votes are the count today. Jira keeps no history of votes, so a suggestion's votes can include ones cast after it was
decided; the comparison is therefore an association, not a forecast.
"""
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

HERE = Path(__file__).parent
R = HERE / "results"
PRODUCTS = {"JRACLOUD": "Jira", "JSWCLOUD": "Jira Software", "JSDCLOUD": "Jira Service Mgmt", "CONFCLOUD": "Confluence", "BCLOUD": "Bitbucket"}
GROUP = {"Fixed": "built", "Done": "built", "Deployed": "built", "Won't Fix": "declined", "Won't Do": "declined",
         "Timed out": "timed out", "Low Engagement": "timed out"}
BUCKETS = [-1, 0, 9, 49, 199, 999, 10 ** 9]
BLABELS = ["0", "1-9", "10-49", "50-199", "200-999", "1000+"]
AS_OF = pd.Timestamp("2026-10-01", tz="UTC")


def load():
    rows = []
    for p in PRODUCTS:
        for r in json.load(gzip.open(HERE / "data" / "raw" / f"{p}.json.gz", "rt")):
            r["project"] = p
            rows.append(r)
    d = pd.DataFrame(rows)
    d["product"] = d["project"].map(PRODUCTS)
    d["created"] = pd.to_datetime(d["created"], utc=True)
    d["resolved"] = pd.to_datetime(d["resolved"], utc=True)
    d["group"] = d["resolution"].map(GROUP).fillna("other").where(d["resolution"].notna(), "open")
    d["bucket"] = pd.cut(d["votes"], BUCKETS, labels=BLABELS)
    d["years_to_close"] = (d["resolved"] - d["created"]).dt.days / 365.25
    d["age_years"] = (AS_OF - d["created"]).dt.days / 365.25
    d["created_year"] = d["created"].dt.year
    return d


def main():
    d = load()
    R.mkdir(exist_ok=True)
    out = lambda name, df: df.to_csv(R / f"{name}.csv", index=False)

    out("outcomes", d.pivot_table(index="product", columns="group", values="key", aggfunc="count", fill_value=0)
        .reindex(columns=["built", "declined", "timed out", "other", "open"]).reset_index())

    v = d["votes"].sort_values(ascending=False).to_numpy()
    conc = {f"top_{q}pct_share": float(v[: int(len(v) * q / 100)].sum() / v.sum()) for q in (1, 10)}
    conc.update(total_votes=int(v.sum()), zero_vote_share=float((v == 0).mean()), median_votes=float(np.median(v)))

    dec = d[d["group"].isin(["built", "declined"])].copy()
    dec["built"] = (dec["group"] == "built").astype(int)
    rate = dec.groupby("bucket", observed=True)["built"].agg(decided="size", built="sum").reset_index()
    rate["build_rate"] = rate["built"] / rate["decided"]
    out("build_rate_by_votes", rate)
    by_prod = dec.groupby(["product", "bucket"], observed=True)["built"].agg(decided="size", build_rate="mean").reset_index()
    out("build_rate_by_product_votes", by_prod)

    # votes pile up while a suggestion waits, so compare suggestions that waited about as long before their decision
    dec["open_for"] = pd.cut(dec["years_to_close"], [-1, 0.25, 1, 3, 6, 50], labels=["<3 mo", "3-12 mo", "1-3 y", "3-6 y", "6+ y"])
    strat = dec.groupby(["bucket", "open_for"], observed=True)["built"].agg(decided="size", build_rate="mean").reset_index()
    out("build_rate_by_votes_and_wait", strat)
    dec["log2_votes"] = np.log2(dec["votes"] + 1)
    dec["log_wait"] = np.log(dec["years_to_close"].clip(lower=1 / 365) + 0.01)
    dec["era"] = pd.cut(dec["created_year"], [2000, 2012, 2016, 2020, 2027], labels=["to 2012", "2013-16", "2017-20", "2021+"])
    model = {}
    for name, data, f in [("all_decided", dec, "built ~ log2_votes + log_wait + C(product) + C(era)"),
                          ("with_votes", dec[dec["votes"] > 0], "built ~ log2_votes + log_wait + C(product) + C(era)"),
                          ("no_wait_control", dec, "built ~ log2_votes + C(product) + C(era)")]:
        fit = smf.logit(f, data).fit(disp=0)
        ci = fit.conf_int().loc["log2_votes"]
        model[name] = {"n": int(fit.nobs), "or_per_doubling": float(np.exp(fit.params["log2_votes"])), "or_low": float(np.exp(ci[0])),
                       "or_high": float(np.exp(ci[1])), "p": float(fit.pvalues["log2_votes"]), "pseudo_r2": float(fit.prsquared)}
    zb = dec[(dec["votes"] == 0) & (dec["built"] == 1)]
    model["zero_vote_built"] = {"n": int(len(zb)), "median_days_to_close": float((zb["years_to_close"] * 365.25).median())}

    t = d[d["group"].isin(["built", "declined", "timed out"])].groupby("group")["years_to_close"].median()
    tb = dec[dec["built"] == 1].groupby("bucket", observed=True)["years_to_close"].agg(built="size", median_years="median").reset_index()
    out("years_to_build_by_votes", tb)
    to = d[d["group"] == "timed out"]["votes"]

    op = d[d["group"] == "open"]
    out("open_by_status", op.groupby(["product", "status"]).size().rename("open").reset_index().sort_values("open", ascending=False))
    top = d.sort_values(["votes", "key"], ascending=[False, True]).head(200)
    out("top200_outcomes", top.groupby("group").size().rename("suggestions").reset_index())
    out("top_open", op.sort_values("votes", ascending=False).head(15)[["key", "product", "summary", "votes", "status", "age_years"]].round(1))
    top_open100 = op.sort_values("votes", ascending=False).head(100)

    s = {"as_of": "2026-10-01", "suggestions": int(len(d)), "products": len(PRODUCTS), "concentration": conc, "model": model,
         "median_years_to_close": {k: round(float(x), 2) for k, x in t.items()},
         "timed_out_median_votes": float(to.median()), "timed_out_share_under_10_votes": float((to < 10).mean()),
         "open": int(len(op)), "open_gathering_interest": int((op["status"] == "Gathering Interest").sum()), "open_median_age_years": round(float(op["age_years"].median()), 1),
         "top100_open_median_votes": int(top_open100["votes"].median()), "top100_open_median_age_years": round(float(top_open100["age_years"].median()), 1),
         "decided": int(len(dec)), "built_share_of_decided": float(dec["built"].mean())}
    (R / "summary.json").write_text(json.dumps(s, indent=2) + "\n")
    for f in ["outcomes", "build_rate_by_votes", "years_to_build_by_votes", "top200_outcomes"]:
        print(f"== {f}\n", pd.read_csv(R / f"{f}.csv").to_string(index=False))
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
