"""Step 4: the findings as a Confluence page for a product team.

    ./venv/bin/python confluence.py   -> confluence/votes-report.storage.xhtml (Confluence storage format: info panel, status
                                         lozenges, a live Jira issues macro, charts as attachments) and confluence/preview.html
                                         (the same page as plain HTML, with the macro's results filled in from the download)

Every number comes from results/.
"""
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
R = HERE / "results"
OUT = HERE / "confluence"
JQL = ("project in (JRACLOUD, JSWCLOUD, JSDCLOUD, CONFCLOUD, BCLOUD) AND issuetype = Suggestion AND resolution is EMPTY "
       "ORDER BY votes DESC")


def esc(x):
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def blocks():
    s = json.loads((R / "summary.json").read_text())
    m, c = s["model"], s["concentration"]
    w = pd.read_csv(R / "build_rate_by_votes_and_wait.csv")
    r13 = lambda b: w[(w["bucket"] == b) & (w["open_for"] == "1-3 y")]["build_rate"].iloc[0]
    o = pd.read_csv(R / "outcomes.csv").set_index("product")
    top200 = pd.read_csv(R / "top200_outcomes.csv").set_index("group")["suggestions"]
    rows = [["Customer suggestions, five Atlassian Cloud products", f"{s['suggestions']:,}"],
            ["Votes cast on them", f"{c['total_votes']:,}"],
            ["Votes held by the top 1% / 10% of suggestions", f"{100 * c['top_1pct_share']:.0f}% / {100 * c['top_10pct_share']:.0f}%"],
            ["Suggestions with no votes at all", f"{100 * c['zero_vote_share']:.0f}%"],
            ["Built, among suggestions decided (built or declined)", f"{100 * s['built_share_of_decided']:.0f}% of {s['decided']:,}"],
            ["Odds of being built per doubling of votes, same wait", f"{m['all_decided']['or_per_doubling']:.2f}× ({m['all_decided']['or_low']:.2f}–{m['all_decided']['or_high']:.2f})"],
            ["Still open", f"{s['open']:,} (median age {s['open_median_age_years']} years)"],
            ["The 100 most-voted open suggestions", f"median {s['top100_open_median_votes']:,} votes, open {s['top100_open_median_age_years']} years"]]
    prod = [[p, f"{r.built:,}", f"{r.declined:,}", f"{r['timed out']:,}", f"{r.open:,}"] for p, r in o.iterrows()]
    top = pd.read_csv(R / "top_open.csv").head(10)
    return [
        ("info", f"Data: Atlassian's public Jira (jira.atlassian.com), every suggestion created before {s['as_of']} in Jira, Jira Software, "
                 "Jira Service Management, Confluence and Bitbucket Cloud. Votes are today's counts."),
        ("h2", "Summary"),
        ("ul", [f"Votes are concentrated: the top 1% of suggestions hold {100 * c['top_1pct_share']:.0f}% of all votes, and {100 * c['zero_vote_share']:.0f}% of suggestions have none.",
                f"Votes go with building. Among suggestions decided after one to three years, {100 * r13('10-49'):.0f}% of those with 10–49 votes were built, against {100 * r13('1-9'):.0f}% with 1–9.",
                f"The heavily voted ideas are rarely declined: of the 200 most-voted suggestions, {top200.get('built', 0)} were built and {top200.get('declined', 0)} declined. But {top200.get('open', 0)} are still open, and the 100 most-voted open ones have waited a median {s['top100_open_median_age_years']} years.",
                f"{s['open_gathering_interest']:,} of the {s['open']:,} open suggestions ({100 * s['open_gathering_interest'] / s['open']:.0f}%) sit in Gathering Interest. Those closed for low engagement had a median of {s['timed_out_median_votes']:.0f} votes."]),
        ("h2", "Key numbers"), ("table", [["Measure", "Value"]] + rows),
        ("h2", "Does voting work?"), ("img", "01_build_rate.png"),
        ("p", "Each line compares suggestions that waited about as long before their decision, because votes pile up while a suggestion waits. "
              f"Allowing for the wait, product and era, each doubling of votes goes with {m['all_decided']['or_per_doubling']:.1f} times the odds of being built. "
              "That is an association, not proof that votes cause building: a feature Atlassian has already planned can also attract votes."),
        ("h2", "Outcomes by product"), ("table", [["Product", "Built", "Declined", "Closed, low interest", "Open"]] + prod),
        ("img", "02_outcomes.png"),
        ("h2", "The most-voted open suggestions"),
        ("jira", top),
        ("img", "04_top_open.png"),
        ("h2", "Recommendations for a product team"),
        ("ul", ["Report the top of the vote list with its age: a request open for ten years with thousands of votes needs a decision, either way.",
                "Close the Gathering Interest pile on a schedule, as Atlassian already does with Low Engagement, and say so to the people who filed them.",
                f"Don't read zero votes as zero demand: {m['zero_vote_built']['n']:,} suggestions were built with no votes, half of them within {m['zero_vote_built']['median_days_to_close']:.0f} days of being filed."]),
        ("h2", "Method"),
        ("p", "Outcomes come from each suggestion's Jira resolution: built (Fixed, Done, Deployed), declined (Won't Fix, Won't Do), closed for low "
              "interest (Timed out, Low Engagement), other (duplicates, answered, invalid ...), or open. Low-interest closures are left out of every "
              "votes-and-building comparison, because they are closed for having few votes. Every count was checked against the Jira server's own JQL counts."),
    ]


def render(kind, item, storage):
    if kind in ("h2", "p"):
        return f"<{kind}>{esc(item)}</{kind}>"
    if kind == "ul":
        return "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in item) + "</ul>"
    if kind == "table":
        head = "".join(f"<th>{esc(x)}</th>" for x in item[0])
        body = "".join("<tr>" + "".join(f"<td>{esc(x)}</td>" for x in r) + "</tr>" for r in item[1:])
        return f"<table><tbody><tr>{head}</tr>{body}</tbody></table>"
    if kind == "img":
        return (f'<ac:image ac:width="900"><ri:attachment ri:filename="{item}" /></ac:image>' if storage
                else f'<img src="../charts/{item}" alt="{esc(item)}">')
    if kind == "info":
        return (f'<ac:structured-macro ac:name="info"><ac:rich-text-body><p>{esc(item)}</p></ac:rich-text-body></ac:structured-macro>' if storage
                else f'<div class="panel">{esc(item)}</div>')
    if kind == "jira":
        if storage:                                   # live in Confluence: the Jira issues macro runs this JQL on every view
            return ('<ac:structured-macro ac:name="jira"><ac:parameter ac:name="server">Atlassian Public Jira</ac:parameter>'
                    f'<ac:parameter ac:name="jqlQuery">{esc(JQL)}</ac:parameter><ac:parameter ac:name="maximumIssues">10</ac:parameter>'
                    '<ac:parameter ac:name="columns">key,summary,votes,status,created</ac:parameter></ac:structured-macro>')
        lozenge = lambda st: f'<span class="lozenge">{esc(st)}</span>'
        rows = "".join(f"<tr><td>{esc(r.key)}</td><td>{esc(r.summary)}</td><td>{r.votes:,}</td><td>{lozenge(r.status)}</td><td>{r.age_years:.0f} yrs</td></tr>"
                       for r in item.itertuples())
        return (f'<p class="crumb">Jira issues macro · JQL: {esc(JQL)} · shown here as downloaded</p>'
                f"<table><tbody><tr><th>Key</th><th>Summary</th><th>Votes</th><th>Status</th><th>Open for</th></tr>{rows}</tbody></table>")


def main():
    OUT.mkdir(exist_ok=True)
    bl = blocks()
    (OUT / "votes-report.storage.xhtml").write_text("\n".join(render(k, i, True) for k, i in bl) + "\n")
    css = ("body{margin:0;background:#fff;color:#172b4d;font:15px/1.6 -apple-system,'Segoe UI',Roboto,sans-serif}"
           "main{max-width:900px;margin:0 auto;padding:32px 20px}h1{font-size:28px;margin:0 0 6px}h2{font-size:20px;margin:28px 0 8px}"
           "table{border-collapse:collapse;width:100%;margin:8px 0;display:block;overflow-x:auto}th,td{border:1px solid #dfe1e6;padding:6px 8px;text-align:left}"
           "th{background:#f4f5f7}img{max-width:100%;height:auto;border-radius:4px;margin:8px 0}.crumb{color:#6b778c;font-size:13px}"
           ".panel{background:#e9f2ff;border-left:4px solid #1d7afc;padding:10px 14px;border-radius:3px;margin:12px 0}"
           ".lozenge{display:inline-block;font-size:11px;font-weight:700;text-transform:uppercase;padding:1px 6px;border-radius:3px;background:#dfe1e6;color:#44546f;white-space:nowrap}"
           "@media (prefers-color-scheme:dark){body{background:#1d2125;color:#c7d1db}th{background:#22272b}th,td{border-color:#38414a}"
           ".crumb{color:#8c9bab}.panel{background:#1c2b41;border-color:#579dff}.lozenge{background:#38414a;color:#c7d1db}}")
    html = ("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Customer Votes Report</title><style>{css}</style></head><body><main>"
            "<div class='crumb'>Confluence page preview · Product / Voice of the customer</div><h1>Do customer votes decide what gets built?</h1>"
            + "\n".join(render(k, i, False) for k, i in bl) + "</main></body></html>\n")
    (OUT / "preview.html").write_text(html)
    print("wrote", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
