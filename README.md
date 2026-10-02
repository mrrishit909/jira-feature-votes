# Do customer votes decide what gets built? (Jira → Confluence)

Atlassian runs its own product backlog in public: anyone can file a suggestion for Jira or Confluence on
jira.atlassian.com and vote for it. This project downloads every one of those suggestions for five Atlassian Cloud
products and asks the question a product manager or business analyst gets asked about any voting portal: does voting
work? It then writes the answer as a Confluence page for a product team.

Build log: https://mrrishit909.github.io/projects/jira-feature-votes/ · [Confluence page preview](https://mrrishit909.github.io/projects/jira-feature-votes/confluence/)

## Data

[jira.atlassian.com](https://jira.atlassian.com) REST API, no login. Every issue of type Suggestion created before
1 October 2026 in JRACLOUD (Jira), JSWCLOUD (Jira Software), JSDCLOUD (Jira Service Management), CONFCLOUD (Confluence)
and BCLOUD (Bitbucket): 70,257 suggestions with 961,121 votes, downloaded on 2 October 2026.

Only product-feedback fields are kept: key, title, status, resolution, dates, votes, watchers and components. No
reporter or commenter names. The raw download (3.4 MB gzipped) is not committed; `download.py` fetches it again.

```
./venv/bin/python download.py      # data/raw/*.json.gz, results/pull.json (with the server's own counts)
./venv/bin/python analysis.py      # results/*.csv, results/summary.json
./venv/bin/python charts.py        # charts/*.png
./venv/bin/python confluence.py    # confluence/votes-report.storage.xhtml + preview.html
./venv/bin/python check.py
```

## Steps

1. **Download.** Paged JQL searches (1,000 issues a page) with a fixed creation cutoff, so the set doesn't move while it
   downloads. Right after, the server is asked to count every product × resolution with the same JQL. It's also asked
   for its own top 20 by votes.
2. **Outcomes.** Each Jira resolution maps to one of five groups:
   - built: Fixed, Done, Deployed;
   - declined: Won't Fix, Won't Do;
   - closed for low interest: Timed out, Low Engagement;
   - other: duplicates, answered, invalid, obsolete …;
   - open: no resolution yet.

   The low-interest closures are left out of every "do votes predict building" comparison. They're closed *because*
   they have few votes, so keeping them would make votes look predictive by definition.
3. **The confounder.** Votes pile up while a suggestion waits, so a raw comparison mixes up "popular" with "old".
   Instead, suggestions are compared within bands of how long they waited for a decision. A logistic model
   (built ~ log₂ votes + log wait + product + era) puts a number on it.
4. **Confluence.** `confluence.py` writes the page in Confluence storage format: an info panel, tables, chart
   attachments, and a live Jira issues macro running the JQL for the most-voted open suggestions. `preview.html` is the
   same page as plain HTML, with the macro's rows filled in from the download.
5. **Check.** `check.py` compares every product × resolution count with the server's (exact) and the top 20 votes with
   the server's own sort. It then recomputes the main tables in DuckDB straight from the raw JSON: 316 checks.

## Results

**Votes are concentrated.** The top 1% of suggestions hold 43% of all votes, the top 10% hold 87%, and 40% have no
votes at all.

**Votes go with building, even at the same wait.** Among suggestions decided after one to three years:

| Votes | Built |
|---|---|
| 0 | 10% |
| 1–9 | 13% |
| 10–49 | 84% |
| 50–199 | 97% |

The same climb holds for suggestions decided after three to six years and after six or more. Each doubling of votes
goes with 2.11 times the odds of being built (95% CI 2.06–2.16), allowing for the wait, product and era. That rises to
2.86 among suggestions with at least one vote. Without the wait adjustment it's only 1.63: the longest-waiting
suggestions have many votes but are mostly declined.

![build rate](charts/01_build_rate.png)

**Popular ideas are rarely declined, but they wait.** Of the 200 most-voted suggestions, 89 were built, 2 declined and
102 are still open. The 100 most-voted open ones have a median of 889 votes and have been open a median of 10.7 years.
The most-voted of all, JRACLOUD-4812 "Default values of system fields" (2,799 votes), was filed 22 years ago.

![top open](charts/04_top_open.png)

**The backlog is mostly Gathering Interest.** 15,565 of the 16,178 open suggestions (96%) are in that status.
Suggestions closed for low engagement had a median of 3 votes.

**Zero votes isn't zero demand.** 4,144 suggestions were built with no votes, half of them within 60 days of being
filed. They look like changes logged as they shipped.

![outcomes](charts/02_outcomes.png)
![concentration](charts/03_concentration.png)

## What this does not show

- **Votes are today's counts.** Jira keeps no vote history. Jira normally doesn't accept votes on resolved issues, so
  a decided suggestion's count should be close to its count when it was decided, but that wasn't verified issue by
  issue.
- **It's an association.** A feature Atlassian has already planned (status "In Progress", or announced) can attract
  votes, rather than the votes causing the plan.
- **One vendor, five products.** Other companies' portals may behave differently.
- **The "zero-vote" group is a guess.** Reading it as changes logged by Atlassian is an interpretation: reporters
  weren't downloaded.
