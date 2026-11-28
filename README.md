# SignalBefore — local Viran challenge demo

This isolated local copy focuses the three-minute demo on one source-linked live lead, then shows the rule's holdout hit rate beside its baseline and both hits and misses. All displayed proof examples come from chronological out-of-time cohorts with a fully observed outcome window. A miss means no qualifying notice was found in this local corpus during that window; rule totals can overlap.

The current structured-event corpus is smaller than Viran's full starter dataset and does not include the 5,877 extracted tender documents or parsed contact fields. Read the linked TED notice for the full specification and current buyer contact. Treat every open lead as something to investigate, not as a certain future tender.

## Run the local demo

This checkout has no GitHub remote and runs alongside the original checkout on port 8765:

```powershell
uv sync
npm ci
npm run build:css
uv run python radar.py serve --port 8766
```

Open [http://127.0.0.1:8766/](http://127.0.0.1:8766/). The first tab opens on the Region Stockholm zero-bid battery tender, with its TED notice, modeled watch window, PB-08 holdout hit rate, baseline comparator, and one clearly labeled historical comparison.

The saved stylesheet is served locally from `viewer/assets/tailwind.css`, so the page's layout does not depend on Tailwind's CDN. The Live TED Scan tries TED first, saves successful responses under `outputs/live_scan_cache.json`, and falls back to a recent exact-query result or a clearly dated saved demo snapshot when TED is unavailable. The page labels which source supplied the results.

## Refresh the saved evidence

```powershell
uv run python radar.py build
npm run build:css
```

The build refreshes per-rule metrics, selected hit/miss proof examples, the tier labels, the watchlist, the saved demo scan snapshots, and the HTML page. The local data and output should be reviewed before making claims beyond its coverage.

## Maritime demo

Maritime remains on its own tab and outside the Viran evidence path. **Run local demo alert** filters saved leads through the selected Maritime supplier profile and displays one public TED signal. The label explicitly says this local deterministic alert did not call Maritime Cloud; the existing cloud controls remain separate.
