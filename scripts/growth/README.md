# Growth analytics scripts

Private growth measurement lives outside public Git (`.handoff/growth/` is
ignored by `.gitignore`) so that analytics and outreach data do not leak into
the repository.

## Collect a snapshot

```bash
python scripts/growth/collect_metrics.py
```

Requires an authenticated GitHub CLI (`gh auth status`) with read access to the
repository. The script uses only official APIs:

- GitHub REST API: repository stats, contributors, issues/PRs, releases and
  asset download counts, traffic views/clones/referrers/popular paths;
- HTTPS availability checks for the Marketplace listing, PyPI and npm.

Outputs under `.handoff/growth/analytics/`:

- `snapshot-YYYY-MM-DD.json` — full snapshot for the day;
- `latest.json` — most recent snapshot;
- `history.csv` — one row per day (used for trend reporting);
- `DASHBOARD.md` — readable dashboard of the latest snapshot.

Unavailable metrics are recorded as `null`/`UNKNOWN`; nothing is estimated.
Tokens are never printed or written by this script.

## Weekly routine

1. Run `python scripts/growth/collect_metrics.py`.
2. Update `.handoff/growth/EXTERNAL_CONTRIBUTIONS.csv`,
   `.handoff/growth/OUTREACH_TRACKER.csv` and
   `.handoff/growth/ANALYTICS_REPORT.md` with any new listings, PRs, replies or
   verified adoption.
3. Compare against `.handoff/growth/BASELINE.md` and the 30-day targets in
   `.handoff/growth/FINAL_EXECUTION_REPORT.md`.
