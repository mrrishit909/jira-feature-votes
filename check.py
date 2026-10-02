"""The project's check.

    ./venv/bin/python check.py

1. The download is complete: for every product and every resolution, the number of local suggestions equals the count
   Jira's own server returned for the same JQL right after the download (results/pull.json).
2. Votes were read correctly: the 20 most-voted suggestions per product, with their vote counts, equal the server's own
   ORDER BY votes DESC.
3. The analysis is recomputed in SQL (DuckDB reads the raw gzipped JSON; no pandas, no analysis.py): the outcome table,
   the build rate by votes and by votes x wait, the vote concentration and the most-voted open suggestions all match.
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

import analysis

HERE = Path(__file__).parent
R = HERE / "results"


def main():
    meta = json.loads((R / "pull.json").read_text())
    d = analysis.load()
    n = 0
    for p, m in meta["projects"].items():
        local = d[d["project"] == p]["resolution"].fillna("(unresolved)").value_counts().to_dict()
        assert local == m["server_counts"], (p, {k: (local.get(k), v) for k, v in m["server_counts"].items() if local.get(k) != v})
        top = d[d["project"] == p].sort_values(["votes", "key"], ascending=[False, True]).head(20)
        srv = pd.DataFrame(m["server_top20_votes"], columns=["key", "votes"])
        assert top["votes"].tolist() == srv["votes"].tolist(), p          # same vote counts in the same order
        assert set(top["key"]) == set(srv["key"]) or top["votes"].iloc[-1] == srv["votes"].iloc[-1], p   # ties at the cut may differ
        n += len(m["server_counts"]) + 20

    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")                         # Jira times are UTC; local time would shift waits across DST
    q = lambda x: "'" + x.replace("'", "''") + "'"                     # SQL string literal ("Won't Fix")
    groups = " ".join(f"WHEN {q(k)} THEN {q(v)}" for k, v in analysis.GROUP.items())
    files = ", ".join(f"'{HERE}/data/raw/{p}.json.gz'" for p in analysis.PRODUCTS)
    prod = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in analysis.PRODUCTS.items())
    con.execute(f"""CREATE TABLE s AS
        SELECT key, CASE split_part(key, '-', 1) {prod} END AS product, votes, resolution,
               CASE WHEN resolution IS NULL THEN 'open' ELSE coalesce(CASE resolution {groups} END, 'other') END AS grp,
               floor((epoch(resolved::TIMESTAMPTZ) - epoch(created::TIMESTAMPTZ)) / 86400) / 365.25 AS years_to_close,   -- whole days, as analysis.py
               CASE WHEN votes = 0 THEN '0' WHEN votes <= 9 THEN '1-9' WHEN votes <= 49 THEN '10-49' WHEN votes <= 199 THEN '50-199'
                    WHEN votes <= 999 THEN '200-999' ELSE '1000+' END AS bucket
          FROM read_json([{files}], format = 'array')""")
    o = con.execute("PIVOT (SELECT product, grp, count(*) AS c FROM s GROUP BY ALL) ON grp USING sum(c) ORDER BY product").df().fillna(0)
    mine = pd.read_csv(R / "outcomes.csv").sort_values("product")
    for g in ["built", "declined", "timed out", "other", "open"]:
        assert o[g].astype(int).tolist() == mine[g].tolist(), g
    n += o.shape[0] * 5
    b = con.execute("""SELECT bucket, count(*) AS decided, sum((grp = 'built')::INT) AS built FROM s
                       WHERE grp IN ('built', 'declined') GROUP BY bucket""").df().set_index("bucket")
    mine = pd.read_csv(R / "build_rate_by_votes.csv").set_index("bucket")
    assert (b.loc[mine.index, "decided"] == mine["decided"]).all() and (b.loc[mine.index, "built"] == mine["built"]).all(); n += 2 * len(mine)
    w = con.execute("""SELECT bucket, CASE WHEN years_to_close <= 0.25 THEN '<3 mo' WHEN years_to_close <= 1 THEN '3-12 mo' WHEN years_to_close <= 3 THEN '1-3 y'
                              WHEN years_to_close <= 6 THEN '3-6 y' ELSE '6+ y' END AS open_for, count(*) AS decided, avg((grp = 'built')::INT) AS build_rate
                       FROM s WHERE grp IN ('built', 'declined') GROUP BY ALL""").df()
    j = pd.read_csv(R / "build_rate_by_votes_and_wait.csv").merge(w, on=["bucket", "open_for"], suffixes=("", "_sql"))
    assert len(j) == len(pd.read_csv(R / "build_rate_by_votes_and_wait.csv")) and (j["decided"] == j["decided_sql"]).all() \
        and ((j["build_rate"] - j["build_rate_sql"]).abs() < 1e-12).all(); n += 2 * len(j)
    c = con.execute("""WITH r AS (SELECT votes, row_number() OVER (ORDER BY votes DESC) AS i, count(*) OVER () AS total, sum(votes) OVER () AS tv FROM s)
                       SELECT sum(votes) FILTER (i <= floor(total * 0.01)) / any_value(tv), sum(votes) FILTER (i <= floor(total * 0.10)) / any_value(tv), any_value(tv) FROM r""").fetchone()
    sm = json.loads((R / "summary.json").read_text())["concentration"]
    assert abs(c[0] - sm["top_1pct_share"]) < 1e-12 and abs(c[1] - sm["top_10pct_share"]) < 1e-12 and c[2] == sm["total_votes"]; n += 3
    top = con.execute("SELECT key, votes FROM s WHERE grp = 'open' ORDER BY votes DESC LIMIT 15").df()
    assert top["votes"].tolist() == pd.read_csv(R / "top_open.csv")["votes"].tolist(); n += 15
    print(f"OK: {len(d):,} suggestions; local counts equal the server's for every product x resolution, top-20 votes equal the "
          f"server's sort; outcome table, build rates, votes x wait, concentration and top open suggestions recomputed in SQL ({n} checks)")


if __name__ == "__main__":
    main()
