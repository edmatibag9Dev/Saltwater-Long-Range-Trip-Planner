# Changelog

All notable changes to the Saltwater Long Range Trip Planner. Newest first.
Format follows [Keep a Changelog](https://keepachangelog.com/); dates are America/Los_Angeles.
Gitignored data/output files are never committed.

## [2026-12-31] — Load a blocked landing from the browser

### Added
- **`refresh_multiday.py --pages DIR`** reads Fisherman's, Seaforth or Point Loma from pages saved out
  of Ed's browser, and fetches everything else as usual. Fisherman's Landing has blocked the script
  since 2026-12-27. Old, cut-off, blocked or incomplete sets leave the landing stale.
- 4 Python tests for it.

### Fixed
- `BUILD-PLAN.md` §13 called the Fisherman's Landing 404 temporary. It is a block page.
- **`check_rates.py` no longer reports a Fisherman's Processing price cut that never happened.** Its
  redesigned page puts both size rates on one line, and the script took the first figure ($1.95) for
  both. It also reads the reworded fillet and handling lines again. No stored rate changed. One test
  and a saved copy of the new page added.

## [2026-12-30] — Refresh repair

### Fixed
- **Point Loma's trips are back.** The landing redesigned its schedule between 2026-12-06 and
  2026-12-13 and put a label ("Departs", "Returns", "Load"…) before every value. The parser read the
  labels as data and kept 0 trips for three weeks. `strip_labels` handles the new layout; pages
  without labels are untouched.
- **One stale landing no longer blocks the publish.** `test-multiday.js` expected the multi-day stamp
  to turn amber only from age, while the page also turns it amber for a stale landing. It now tests
  the page's own rule, and always exercises the stale case.
- **A Baja trip posted with no name no longer fails the page tests.** It keeps its last published
  name when the return date and length match, otherwise it reads "5.5-Day Trip".
- A landing's placeholder load of 0 is no longer stored as a boat's capacity.

### Added
- **A landing whose layout cannot be read is marked stale, not `ok`**: more than half its rows with no
  return date/time keeps last week's trips and names the landing in the amber stamp.
- 8 Python tests and a fixture for the new Point Loma layout, reconstructed from the live page.

## [2026-12-07] — Baja Trips tab

### Added
- **Baja Trips tab**, the dashboard's fourth, covering two Baja California outfits that are neither
  San Diego long-range nor multi-day boats: **Baja Star** (a boat running out of Ensenada, Puerto
  Escondido, Loreto and La Paz) and **Cedros Sportfishing with Toro** (a lodge on Isla de Cedros).
  Same filtering design as Trip Finder — month, availability, outfit, trip length — with its own
  length buckets (≤3, 3.5–4, 4.5+ days) because Baja trips run 2.5–5.5 days rather than 5–16.
  133 trips at first run, spanning Dec 2026 → Nov 2028.
- **A third generated data block, `BAJA`**, between its own `// ══ BAJA DATA START/END` markers, and
  a hand-maintained `OUTFITS` array that `outfitIdx` indexes — the same relationship `BOATS` has to
  `RAW`, with a test asserting the two orders never drift.
- **`refresh_multiday.py` now refreshes three surfaces, not two.** `parse_bajastar` reads Baja Star's
  `/sales/` page on fishingreservations**.com** — the same platform and row grammar as the landings,
  on the other TLD — anchored forward on the boat label rather than back-scanned from the date,
  because a trip name there can run to two lines and the page prints paragraph-long descriptions
  between rows. `parse_cedros` reads one WordPress calendar page per season, discovered by year from
  the current one. `--skip-baja` leaves the block alone.
- **A `-3` "call for availability" spots code** and its navy badge, for the rows where Baja Star
  prints `CALL` instead of a count. Ed's decision: do not guess whether that means open or full.
- **`data/baja_trips.csv` and `data/baja_sources.json`** audit outputs, and a `baja` section in
  `data/last_run.json` and `data/refresh.log` for the scheduled task.
- **A third freshness stamp** (`#baja-stamp`), amber on any outfit older than 14 days or not `ok`,
  which also states in words that the tab is outside the Processing Planner.
- 24 Python tests and ~160 jsdom assertions for the new surface, including two source scans that fail
  if the Processing Planner ever reads the Baja rows, plus fixtures for both outfits (2026-12-07).

### Changed
- **`js_rows` takes a row `width`**, defaulting to 8 so everything reading `RAW` is untouched; `BAJA`
  passes 11. It was hard-coded to `RAW`'s eight fields and silently truncated anything wider.
- **Cedros's capacity is derived, not assumed.** Ed's call was to assume 12 anglers per trip (four
  pangas at 3 seats). The outfit's own 2028 calendar prints `Spots Left: 24` on 14 trips, so the
  figure is taken from the largest spots-left count across its pages — 24 — and the 12 is kept only
  as a floor for the case where every published trip is sold out. Every Cedros row carries
  `capObserved` or `capAssumed`, and the tab names the basis rather than presenting either as a
  published capacity.
- Rule 6's source count is now **18** (four landings, 11 long-range boats, two Baja outfits, both
  verified headless), and the `.com` finding is recorded there: the old blanket claim that the
  `fishingreservations` domain CAPTCHAs automated requests was wrong on both TLDs.
- `PipelineTests` in the Python suite now skips the Baja surface as well as the long-range one, so a
  missing fixture on another surface cannot report itself as a multi-day failure.
- **Tab order is Trip Finder → Baja Trips → Processing Planner → Processing Calculator** (Ed's call
  after seeing it live): the two trip-browsing tabs sit together, the two processing tabs after them.
  Baja Trips first shipped in fourth place. `test-multiday.js` now pins the order of both the button
  row and the content blocks, and asserts Trip Finder is still the tab that opens on load — the two
  were independent before, so a panel could have been reordered without its button.

### Fixed
- **`data/rates_check.json` held a test artifact, not a finding.** `RateCheckTests` ran
  `check_rates.py` against the repo's own `data/`, so whichever test finished last left its
  result there; the committed file read `outcome: "failed"` with `"no offline fixture"` — the
  signature of the empty-directory test, which cannot happen in a real run. `check_rates.py`
  now takes `--data DIR`, spelled and defaulted exactly as `refresh_multiday.py` spells it, so
  a production run with no flag still writes `data/rates_check.json` and the Sunday task's
  contract is untouched. Every test in the class goes through one helper that pins `--data` to
  a temp directory, restores the module global afterwards, and is guarded by two new tests: one
  pinning the default to the repo's `data/`, one asserting a redirected run leaves the committed
  file byte-identical. The file now holds a real 2026-12-07 live check — both pages HTTP 200,
  no diffs, `no-change`. This also removes a `dirty-tree` trap: the file is not on the Sunday
  preflight's ignore list, so running the suite used to abort the next scheduled refresh.
- Both suites pass at 73 Python tests and 7,064 jsdom assertions, and `check_rates.py` reports
  no change against both live pages.

## [2026-11-08] — Put the long-range boats and the processor rates on the weekly schedule

Review of the planner's update schedule found only one of its three data surfaces was being
refreshed. The long-range `RAW` array was four months stale and the processor rates five, with
nothing watching either.

### Added
- **Long-range refresh in `refresh_multiday.py`.** All 11 boats' own `/sales/` pages are read weekly
  into the `RAW` block, which is now generated between `// ══ LONG-RANGE DATA START/END` markers.
  `AGENTS.md` Rule 6 said these pages CAPTCHA headless requests, which is why `RAW` was maintained
  by hand; all 11 were verified to return HTTP 200 with full schedule tables using the same
  User-Agent and 1.5 s spacing the landing pages already use. First run: 901 rows across the fleet,
  May 2026 → January 2028.
- **Curation carry-forward.** `RAW` holds three things the boat pages cannot supply, and all three
  survive a refresh: Ed's `'ed'` trip flag, his shortened trip names (an existing name wins on a
  `(boatIdx, deptDate)` match; only a new trip takes the page's wording), and trips that already
  departed, which the pages drop the moment a boat sails. Both suites assert the `'ed'` flag survives.
- **Per-row confidence gate.** A long-range row is written only when every field parses cleanly;
  otherwise it keeps its previous values and is counted as `unresolved`. The 11 pages vary more than
  the landings do — five wait-list spellings, five charter spellings, three price formats — so a
  parser quirk is reported as a number rather than published as wrong trip data. Currently 2 rows,
  both on Royal Star; only above 5 % of scraped rows does it make the run partial.
- **Per-boat collapse guard**, and cancelled-trip detection: a future trip missing from a healthy
  page is dropped and logged by name.
- **`check_rates.py`** — compares both processors' published **cash** rates to `PROCESSORS` and
  writes `data/rates_check.json`. Reports only; it never edits the dashboard, because choosing
  between a cash and credit column and 3-mil and 5-mil bag prices is a judgement call (Ed's
  decision). Exit 0 no change, 2 a rate moved, 4 both pages unreachable.
- `#lr-stamp` on the page: a generated long-range freshness stamp with per-boat statuses, amber when
  any boat is stale or older than 14 days — matching the multi-day stamp, which was the only
  self-checking one before.
- 24 tests and 5 fixtures (three boat pages chosen for their quirks, both rate pages). Suites now
  run 2538 jsdom assertions and 41 Python tests.

### Fixed
- **Five Star rates mixed the published cash and credit columns.** `big`, `small` (1.97) and `collar`
  (5.19) were credit-column figures while the rest were cash, and `calcQuotes` adds the 3.95 % card
  fee on top — so those three were surcharged twice. Corrected to the cash figures (1.90 and 5.00).
  The block comment claiming rates were `[cash, card]` pairs with the fee baked in described neither
  the data nor the code; rewritten to state the actual contract. `RATE_DATE` June 2026 → November 2026.
  A test now asserts no stored rate equals its page's credit figure.
- `js_rows`, reading the existing `RAW`, prepended the array's alignment padding to every string it
  preceded, and a regex-based reader mangled apostrophes inside double-quoted trip names
  ("Ken's Custom Reels" — 52 rows). Both covered by tests.
- Trip-length error in `RAW`: Shogun 2027-03-26 was stored as 2 days where the page and the row's own
  name both say 1.5-Day. The refresh corrects data like this automatically now.
- Two jsdom assertions pinned the hand-seeded 2026-09-03 trip counts for Searcher and Intrepid, which
  a live refresh legitimately changes; they now assert a full schedule rather than an exact number.

### Changed
- Task `saltwater-multiday-refresh` → shown as "Saltwater Trip Planner refresh". Its SKILL.md gains a
  rate-check step, the new staging paths, a four-segment Slack line, and the two-surface
  `last_run.json` shape. Commit subject is now `data(refresh): …`.
- `data/last_run.json` keeps every field it had at the top level and adds `multiday` and `longrange`
  sub-objects; `outcome` is now the worse of the two surfaces, and so is the exit code.
- `refresh_multiday.py` gains `--skip-longrange`. `write_block` and `stamp_readme` take the marker
  pair and README label as arguments; `write_csv` takes a field list.
- AGENTS.md Rule 6 rewritten (the CAPTCHA claim was wrong for every page the planner reads, and the
  Chrome-tab method is now a documented repair path, not the weekly job); Rule 11 covers both
  surfaces and the rate check. README refresh instructions rewritten accordingly.
- Schedule documentation corrected (decision D14). The cron reads `15 8 * * 0` but the scheduler
  holds the fire time as a UTC instant, 15:21 UTC — so the task runs at 8:21 AM in summer and
  7:21 AM in winter, which is why it moved an hour after the 2026-11-01 DST change. The schedule is
  deliberately left alone: the boats and landings post days ahead, the watchdog's 240-minute grace
  covers both seasons, and re-pinning the cron would only move the discrepancy to the other half of
  the year. The two dashboard stamps, the README and AGENTS.md Rule 11 now say "Sunday morning"
  instead of "8:15 AM"; BUILD-PLAN.md §11 carries the full explanation.
- BUILD-PLAN.md retitled "Trip Planner data refresh" and the long-range work moved out of §10
  (alerts and safety nets, which is multi-day scoped) into its own §11. §1–10 remain the 2026-09
  multi-day plan; the stale "status: awaiting Ed's go" header is replaced with the built state.

### Removed
- The manual six-step long-range refresh procedure from the README, replaced by the automated
  description. The browser-tab method is kept under Workarounds as the repair path.

## [2026-10-10] — Fix docs that contradicted the code

### Fixed
- README long-range refresh step 6 now says `git push origin main` (decision D7) instead of the GitHub Contents API.

## [2026-10-09] — Conform to repo standard 2026-10-09

### Changed
- AGENTS.md restructured to the standard: fixed opening line and `Standard:` stamp, then the seven required sections (What this repo is, File map, The data contract, How it works, How to extend, Privacy — hard rules, Verification gates). The generic GitHub-operations rules (Rules 1–5, 7–10, forked from the June global rulebook) are replaced by a link to `~/.claude/GITHUB-OPERATIONS.md`; the repo-specific additions to Rules 4, 8, 9 and 10, the File map, Node dependencies, Rule 6 scraping protocol and Rule 11 weekly refresh are kept.
- README.md split into the nine separate CONTRIBUTING.md sections: "Overview / Purpose" → Project Overview + Purpose, "Files" → File Descriptions (missing files added), "Known Limitations & Workarounds" → Known Limitations + Workarounds. "Update / Refresh Instructions" and "Reservation Tips" moved under How to Use as subsections. Added the `Last updated` line.
- .gitignore gains the standard entries `.env`, `.env.*`, `!.env.example`, `CONFIG.local.md`, `*.bak*`, `.venv/`.
- CHANGELOG.md now declares the Keep a Changelog format.
- llms.txt: AGENTS.md entry re-described to match its new contents.

## [2026-09-04]

### Added
- **Scheduled task `saltwater-multiday-refresh`** (Sundays 8:15 AM): pulls the four landings, tests, commits, pushes, touches `data/last-success`, posts one line to #fishing-report-alerts every run, writes a heartbeat. Registered with the fleet watchdog and ops-watcher. Supervised first run landed commit ca37cb3.
- **Carry-forward** in `refresh_multiday.py`: landings drop a trip the moment it departs, so previous rows that departed before the run and return later are kept.
- **README freshness line** ("Last multi-day refresh") stamped by the script on every refresh.
- **`BUILD-PLAN.md`** — the full plan with decisions, safety nets, and phase gate results.

### Changed
- AGENTS.md: token rule now uses the local `gh` login (Contents API only in sandboxes); new Rule 11 for the weekly refresh; File map and never-do list updated.
- AGENTS.md: new "Node dependencies" section — `jsdom` and `docx` are declared in a `package.json` in the parent Cowork folder, not in this repo; documents `npm test`, the never-add-a-manifest-here rule, and the `--no-save` pruning trap that deleted `jsdom` and broke `test-multiday.js`. Corrected the stale File map footnote that claimed `.gitignore` and `BUILD-PLAN.md` were untracked when both are listed as tracked directly above it.


## [2026-09-03]

### Added
- **Multi-day boats in the Processing Planner** — every day now merges long-range returns with multi-day boats (1.5 days or longer, returning 5:00–10:00 AM) from Fisherman's Landing, H&M Landing, Point Loma Sportfishing, and Seaforth. Day rows show the split (`2 LR · 6 MD`), expanded rows carry a landing badge and the posted return time, totals show long-range / multi-day / combined. Trip Finder is unchanged. Motivation: on 2026-08-28 the planner showed 2 boats / 44 anglers (Light); the dock took 16 boats / ~285 anglers (Heavy).
- **Searcher and Intrepid** added as long-range boats 10 and 11 (30 and 45 trips seeded from the landing pages on 2026-09-03).
- **Freshness stamps** — separate long-range and multi-day snapshot dates in the header; the multi-day stamp turns amber and names any landing older than 14 days.
- **`test-multiday.js`** — jsdom integration test (3,886 assertions on the first run).
- Processing Planner opens on the current month when it has data.
- **`refresh_multiday.py`** — headless fetch of multi-day boat schedules from Fisherman's Landing, Seaforth, Point Loma Sportfishing, and H&M Landing; keeps 1.5-day+ trips returning 5–10 AM, drops long-range boats, fills chartered capacities from per-boat maximums, writes `data/`. Safety nets: retries, fetch budget, stale-landing carry-forward, hold on row collapse, idempotent exit.
- **`tests/test_refresh_multiday.py`** with saved fixtures — 15 offline tests.
- **`data/`** audit outputs from the first live run (539 kept rows from 2,005 raw).
- **`index.html`** — GitHub Pages entry point that redirects the bare site URL to `saltwater_trip_planner.html`.

### Changed
- GitHub Pages re-enabled (main branch, root). The Pages config had been deleted when the repo was temporarily made private in July 2026.

## [2026-06-21]

### Added
- **Processing Calculator tab** — estimate and compare fish-processing cost across two San Diego processors (Fisherman's Processing vs Five Star Fish Processing).
  - Species-based catch input: Yellowtail, Bluefin, Yellowfin, Wahoo, Rockfish (total lbs each; zero drops the species from the quote).
  - Per-species Fisherman's price tier (Rockfish under-12 lb, others 12 lb+), with an "under 12 lb" split for Yellowtail and Yellowfin.
  - Opt-in value-added with enforced eligibility — Smoking (tuna/yellowtail/wahoo), Jerky (bluefin/yellowfin only), Canning (bluefin/yellowfin only); 15 lb minimum on smoking and jerky; value-added pounds deduct from fillet weight.
  - Per-processor credit-card fee applied to the processing subtotal (Fisherman's 3%, Five Star 3.95%, derived from each shop's published cash vs credit columns).
  - Est. total = processing subtotal + card fee; Fisherman's also shows a Net est. total after the prepaid $100 deposit.
  - At-a-glance comparison matrix: locations, dock pickup, hours, rates, deposit terms (forfeit clause flagged), card fees, storage, shipping.
  - San Diego Fish Processing excluded — no published rates.

### Changed
- Rebranded the entire dashboard to the Teal-Sage palette (#2C7A6B teal, #2B4C7E navy) with Fraunces / Inter / IBM Plex Mono typography. Availability green/yellow/red kept distinct from brand teal.
