# 🎣 Saltwater Long Range Trip Planner

A self-contained HTML dashboard for planning long-range saltwater fishing trips out of San Diego and coordinating fish processing schedules based on boat return dates — including the multi-day boats from all four San Diego landings that unload the same mornings. No server, no build step — open the HTML file directly in any browser.

---

## Project Overview

Planning a long-range fishing trip out of San Diego means checking 11 different boat reservation websites, each with its own layout and availability system. This tool aggregates all of them into a single dashboard so you can compare trips, check availability, and click directly to the booking page — all in one place.

---

## Purpose

The second problem this solves is **fish processing planning**. Knowing how many boats are returning on any given day — and how many anglers are on each — lets you plan processing capacity, staffing, and timing in advance rather than reacting on the day. Since September 2026 this counts the **multi-day boats** (1.5-day trips and longer) from Fisherman's Landing, H&M Landing, Point Loma Sportfishing, and Seaforth alongside the long-range fleet. On 2026-08-28 the long-range-only view showed 2 boats and 44 anglers; the dock actually took 16 boats and about 285 anglers that morning.

Since December 2026 it also covers two **Baja California outfits** on their own tab. They are
deliberately absent from the Processing Planner: neither unloads in San Diego, so there is no dock
processing to plan around (see BUILD-PLAN.md §12).

This dashboard was built to answer three questions at a glance:
1. Which boats have open trips during the dates I'm available?
2. How many boats and anglers are returning on each day this month?
3. What is available from the Baja outfits, and at what price?

---

## Features

- **Trip Finder tab** — browse all trips across 11 long-range boats for any month posted (June 2026 through December 2027 at the last refresh)
- **Month filter** — switch months with a single click on every trip tab
- **Availability badges** — color-coded by open spots (green), low spots (yellow), wait list (red), charter/private (gray), and your personal trip (amber)
- **Trip length filter** — filter by short (≤5 days), medium (6–8 days), or long (9+ days)
- **Boat filter** — narrow to a single vessel
- **Direct booking links** — every card links to the live reservation page
- **Processing Planner tab** — see every boat unloading each morning of the selected month: long-range returns derived from departure + trip length, plus multi-day boats (1.5 days or longer, returning 5:00–10:00 AM) from the four San Diego landings, with the long-range / multi-day split and estimated angler counts
- **Volume indicators** — daily load flagged Light / Moderate / Heavy with color-coded bars (under 60 / 60–99 / 100+ anglers)
- **Freshness stamps** — the header shows three snapshot dates separately, long-range, multi-day and Baja; each turns amber and names any source of its own whose data is older than 14 days or did not fetch cleanly
- **Auto-expand** — heavy days (3+ boats) and your trip's return day expand on load
- **Personal trip flag** — your trip is marked 📍 on the Trip Finder, Baja Trips and Processing Planner tabs
- **Invite/code flags** — trips requiring an invitation code are clearly marked ⚠️
- **Derived return dates** — processing planner data is computed from departure date + trip duration, no manual entry needed
- **Baja Trips tab** — two Baja outfits (Baja Star, a boat; Cedros Sportfishing with Toro, a lodge on Isla de Cedros), with the same month / availability / outfit / trip-length filtering Trip Finder uses, on its own buckets (≤3, 3.5–4, 4.5+ days) since Baja trips run 2.5–5.5 days. Never feeds the Processing Planner; returned trips are dropped, not carried
- **Call-for-availability badge** — where Baja Star prints `CALL` instead of a count, the card says so rather than guessing open or full
- **Processing Calculator tab** — estimate and compare fish-processing cost across two San Diego processors (Fisherman's Processing vs Five Star) by species and service

---

## File Descriptions

| File | Description |
|------|-------------|
| `saltwater_trip_planner.html` | Main dashboard — self-contained, open directly in browser. Three auto-generated data blocks, each between its own marker comments and none hand-edited: `RAW` (long-range), `MULTI` (multi-day) and `BAJA` (Baja outfits) |
| `test-multiday.js` | jsdom integration test of the dashboard — each data block against its CSV, the rules, every month rendering, tab isolation, the Baja filters, the header stamps. `node test-multiday.js` |
| `index.html` | GitHub Pages entry point — redirects the bare site URL to `saltwater_trip_planner.html` |
| `CONTRIBUTING.md` | Commit message, README and staging standards (verbatim copy of the canonical file) |
| `AGENTS.md` | Canonical agent guide — file map, data contract, verification gates, scraping protocol, refresh rules |
| `Saltwater_Fish_Processing_Calculator_v2.xlsx` | Offline per-fish processing-cost workbook (Numbers-compatible) — same engine rules, for use at sea |
| `refresh_multiday.py` | Fetches all three sets of schedules — four landings → `MULTI`, 11 long-range boats → `RAW`, two Baja outfits → `BAJA` — applies each surface's rules, preserves your curation, writes `data/`. Headless, no browser. |
| `check_rates.py` | Compares both processors' published cash rates to what the calculator quotes, into `data/rates_check.json`. Reports only — never edits the dashboard. |
| `tests/test_refresh_multiday.py` | 86 offline tests for both scripts (parsers for all three surfaces, rules, capacity fill, dedupe, block writers, stale/hold safety nets, Baja isolation) using saved pages in `tests/fixtures/` |
| `data/multiday_trips.csv` | Latest kept multi-day rows (1.5-day+, returning 5–10 AM, long-range boats removed) — the audit copy of what the planner shows |
| `data/landing_trips_raw.csv` | Every trip parsed from the four landings before filtering, for audit |
| `data/longrange_trips.csv`, `data/baja_trips.csv` | Latest long-range and Baja rows — the audit copy of what each tab shows |
| `data/boat_capacity.json`, `data/*_sources.json`, `data/last_run.json`, `data/refresh.log` | Per-boat max capacity (fills chartered rows), per-source fetch status and last-good date, last-run summary for the scheduled task, append-only run log |
| `BUILD-PLAN.md` | The data-refresh design: §1–10 the 2026-09 multi-day work (problem, decisions, data sources, safety nets, phase gate results), §11 the 2026-11 extension to the long-range boats and processor rates, §12 the 2026-12 Baja Trips tab |
| `README.md` | This file |
| `tests/fixtures/` | Saved pages the offline tests parse instead of fetching — four landings (2026-09-03), three boats and both rate pages (2026-11-08), both Baja outfits (2026-12-07), plus December 2026 layouts of Point Loma (reconstructed) and Fisherman's Processing |
| `CHANGELOG.md` | Version history in Keep a Changelog format, newest first |
| `llms.txt` | Machine-readable index of the repo's docs for AI agents |
| `.gitignore` | Keeps `data/hold/`, `data/last-success`, secrets/local config (`.env*`, `CONFIG.local.md`), caches and OS noise out of git |

---

## How to Use

### Opening the Dashboard

Open the hosted copy at https://edmatibag9dev.github.io/Saltwater-Long-Range-Trip-Planner/ (GitHub Pages, re-enabled 2026-09-03), or download `saltwater_trip_planner.html` and open it in any browser. No internet connection required for the dashboard itself — it runs entirely from the file.

### Trip Finder Tab

1. Click a **month button** at the top (Jun through Jan) to load trips for that month
2. Use the **Availability filter** to show only open spots, wait list trips, or charter/private trips
3. Use the **Boat filter** to narrow to a single vessel
4. Use the **Trip Length filter** to find short (≤5 day), medium (6–8 day), or long (9+ day) trips
5. Click **Book Now →** on any card to open the boat's live reservation page in a new tab — this is where you'll see current real-time availability and place a deposit
6. Trips marked ⚠️ require an invitation code — contact the boat directly

**Availability color coding on trip cards:**
- 🟢 Green left border — 4 or more spots open
- 🟡 Yellow left border — 1–3 spots remaining
- 🔴 Red left border — wait list only (trip is full, join wait list for cancellations)
- ⬜ Gray left border — charter or private, not open to general public
- 🟠 Amber left border — your personal trip

### Baja Trips Tab

1. Pick a month — the buttons span every month with a trip posted, across both outfits and all
   published seasons; the tab opens on the month you are in
2. Filter by **availability**, **outfit**, or **trip length** (≤3, 3.5–4, 4.5+ days)
3. Each card shows the outfit, boat or lodge, trip name, departure and return (with clock times
   where the outfit posts them), length, price, and home port
4. **Book Now** opens the outfit's own reservation page. A private charter is greyed out as
   *Charter/Private — Contact Outfit* — someone else's trip, not joinable. An `OPEN CHARTER` on
   Baja Star is the opposite: an ordinary open-boat trip you can buy a single spot on, and most of
   its schedule is this
5. **☎️ Call for availability** means the outfit printed `CALL` instead of a count

> This tab never feeds the Processing Planner, by design — neither outfit unloads in San Diego.
> Returned trips are dropped rather than carried, which also retires a finished season's calendar
> page without anyone editing a year list.

### Processing Planner Tab

1. Click a **month button** to view boat returns for that month (months come from both fleets' schedules)
2. Each day row shows: number of boats returning, the split (`2 LR · 6 MD` = long-range · multi-day), estimated total angler count, and a volume bar
3. Click any **day row** to expand the details — long-range boats first (🚢, LR badge), then multi-day boats (🛥️, landing badge FL / HM / PL / SF) with trip type, departure, posted return time, and angler count. Chartered multi-day trips list no capacity on the landing pages, so they show the boat's usual capacity marked *(charter, est.)*
4. **Heavy days (3+ boats) auto-expand on load** — these are your high-volume processing days
5. Your personal trip return day is marked 📍 and auto-expands

**Volume thresholds:**
- 🟢 Light — under 60 anglers returning that day
- 🟡 Moderate — 60–99 anglers returning
- 🔴 Heavy — 100+ anglers returning

Long-range boats return approximately **6:00–8:00 AM**. Multi-day boats are included only when their posted return time falls between **5:00 and 10:00 AM**; boats returning later in the day do not compete for the morning processing window and are excluded.

### Processing Calculator Tab

Estimate and compare what your catch will cost to process at two San Diego processors — **Fisherman's Processing** and **Five Star Fish Processing**.

1. Toggle **Cash** or **Credit Card** (credit adds each processor's own fee — Fisherman's 3%, Five Star 3.95% — on the processing subtotal)
2. Enter **total pounds per species** (Yellowtail, Bluefin, Yellowfin, Wahoo, Rockfish); leave a species at 0 if you kept none
3. For Yellowtail, Yellowfin, and Rockfish, use the **"under 12 lb"** sub-field to bill that portion at Fisherman's lower weight tier (Bluefin, Wahoo never qualify for the under-12 rate — species-gated, not weight-derived)
4. **Opt in** to Smoking, Jerky, or Canning to reveal weight fields for the eligible species only — those pounds come out of the fillet weight and are billed at the value-added rate
   - Smoking: tuna, yellowtail, wahoo · Jerky and Canning: bluefin and yellowfin only
   - **The 15 lb minimum is per individual fish — pounds do not pool.** Two 10 lb yellowfin cannot combine into a 20 lb smoke order; the processor will not perform it. Enter only pounds from single fish of 15 lb or more. For exact per-fish billing at sea use the companion [Catch Logger](https://edmatibag9dev.github.io/catch-logger/), whose `engine.js` is the canonical implementation of these rules
5. Read the side-by-side quote: processing subtotal → card fee → **Est. total**, with Fisherman's also showing a **Net est. total** after its prepaid $100 deposit
6. The lower-cost processor is flagged; the **comparison matrix** below covers locations, dock pickup, hours, rates, deposit terms, and shipping

> Rates come from each processor's published price sheet, verified against both live pages 2026-11-08 — always confirm at drop-off. `check_rates.py` re-checks them every Sunday. Every stored rate is the **cash** figure; the card price is derived by adding the processor's own fee. For offline use at sea, `Saltwater_Fish_Processing_Calculator_v2.xlsx` applies the same per-fish rules in Numbers. San Diego Fish Processing is excluded because it publishes no rates.

### Update / Refresh Instructions

One command refreshes every trip on the dashboard. Only Fisherman's Landing, which blocks the
script, needs a browser; the other 17 sources load headlessly:

```
python3 refresh_multiday.py                  # fetch, write data/, update ALL THREE data blocks
python3 refresh_multiday.py --dry-run        # fetch and write data/ only, leave the page alone
python3 refresh_multiday.py --skip-longrange # leave the long-range RAW block alone
python3 refresh_multiday.py --skip-baja      # leave the Baja BAJA block alone
python3 refresh_multiday.py --pages DIR      # read a blocked landing from saved browser pages
python3 check_rates.py                       # compare the processors' published rates (reports only)
node test-multiday.js                        # dashboard integration tests
python3 tests/test_refresh_multiday.py       # offline tests against saved pages
```

Run these with plain `python3`, not `python3 -I` — `check_rates.py` imports `refresh_multiday` off
the script directory, which isolated mode drops from the module path.

The scheduled task **`saltwater-multiday-refresh`** ("Saltwater Trip Planner refresh") runs all of
this every Sunday morning on Ed's Mac, runs both test suites, commits as `data(refresh): …`,
pushes (which republishes GitHub Pages), and posts one line to Slack #fishing-report-alerts whether
it succeeded or not — a silent Sunday means the run did not happen. If a run fails, the line says
why; rerun with `rerun saltwater-multiday-refresh` in #ops-control or "Run now" in the Scheduled
sidebar. A full run takes about two minutes.

The cron says 8:15 AM, but the scheduler holds the fire time as a fixed UTC instant (15:21 UTC),
so the actual clock time is **8:21 AM in summer and 7:21 AM in winter**. Left as is — the landings
and boats post days ahead, so the hour makes no difference to the data.

#### What each surface covers

| Block | Sources | Shown in |
|---|---|---|
| `MULTI` | the four SD landings; trips 1.5 days+, returning 5:00–10:00 AM | Processing Planner |
| `RAW` | the 11 long-range boats' own `/sales/` pages | Trip Finder + Processing Planner |
| `BAJA` | Baja Star's `/sales/` page, Cedros's season calendars | Baja Trips |

Each block carries curation its source pages cannot supply, and the refresh preserves all of it:
your own `'ed'` trip flag (matched on boat/outfit + departure date, so a rescheduled trip needs it
re-added), your shortened trip names, and — on the two San Diego surfaces — trips that have already
departed, which is the only reason past months stay browsable. `BAJA` is the exception: a returned
trip is dropped, since nothing there feeds the Processing Planner.

The safety nets (timeouts, fetch budgets, stale sources keeping their rows, the 60 % collapse guard,
unresolved rows, exit codes) are specified in **AGENTS.md** under "The data contract" and
**BUILD-PLAN.md** §10. They are not repeated here.

**Do not hand-edit the `RAW`, `MULTI` or `BAJA` blocks** — all three are generated between marker
comments and the next run overwrites anything you put there. To change what the refresh produces,
edit `refresh_multiday.py` and its tests. New months appear automatically.

#### Processing rates

`check_rates.py` compares both processors' published **cash** rates to what the calculator quotes and
writes `data/rates_check.json`. It **never edits the dashboard**: the sheets carry both a cash and a
credit column and Five Star prices 3 mil and 5 mil bags differently, so choosing the figure is a
judgement call. The Sunday run reports any difference in Slack and you update `PROCESSORS` yourself.

Store the **cash** figure only — `calcQuotes` adds the processor's own fee (3 % Fisherman's, 3.95 %
Five Star) on top, so a credit-column value charges it twice. After any rate edit run
`python3 check_rates.py` and confirm it reports no change.

**To flag your own trip** — add `'ed'` to the flags array in its data row, the last field in both
`RAW` and `BAJA`. The next refresh keeps it.

### Reservation Tips

- Most boats require a **50% deposit** to hold a spot — full balance due 45–60 days before departure
- **Passports required** on all trips fishing in Mexican waters
- **Mexican fishing permits** are not included in most trip prices — budget an additional fee
- **Fuel surcharges** may be added at time of sailing depending on diesel prices
- **Travel insurance strongly recommended** — most deposits are non-refundable within 90–180 days of departure
- For wait list trips, call the boat office directly — cancellations open spots frequently
- Trips marked "invite only" require a code from the charter master — Claude cannot book these for you

---

## Data Sources

All trip data was scraped directly from each boat's live reservation system. The data shown is a **snapshot** — availability changes daily as bookings and cancellations occur.

| Boat | Reservation Page |
|------|-----------------|
| Shogun Sportfishing | https://shogun.fishingreservations.net/sales/ |
| American Angler Sportfishing | https://americanangler.fishingreservations.net/sales/ |
| Royal Star Long-Range | https://royalstar.fishingreservations.net/sales/ |
| Independence Sportfishing | https://independence.fishingreservations.net/sales/ |
| Vagabond Sportfishing | https://vagabond.fishingreservations.net/sales/ |
| Polaris Supreme | https://polarissupreme.fishingreservations.net/sales/ |
| Royal Polaris | https://royalpolaris.fishingreservations.net/sales/ |
| Excel Sportfishing | https://excel.fishingreservations.net/sales/ |
| Spirit of Adventure | https://soa.fishingreservations.net/sales/ |
| Searcher | https://searcher.fishingreservations.net/sales/ |
| Intrepid | https://intrepid.fishingreservations.net/sales/ |

All 11 are read weekly by `refresh_multiday.py` straight from these pages, which load headlessly —
no browser needed (verified 2026-11-08). See CHANGELOG.md for how Searcher and Intrepid came to be
read directly rather than seeded from the landing pages.

**Multi-day boats (Processing Planner only)** — refreshed weekly by `refresh_multiday.py`, no browser needed:

| Landing | Schedule source |
|------|-----------------|
| Fisherman's Landing | https://fishermanslanding.fishingreservations.net/resos/ (paged) |
| Seaforth Sportfishing | https://seaforth.fishingreservations.net/sales/ (paged) |
| Point Loma Sportfishing | https://www.pointlomasportfishing.com/schedules.php (paged) |
| H&M Landing | https://www.hmlanding.com/xolacache (JSONP feed behind the trip calendar) |

**Baja outfits (Baja Trips tab only)** — refreshed weekly by `refresh_multiday.py`, no browser needed
(verified 2026-12-07):

| Outfit | Schedule source |
|------|-----------------|
| Baja Star Sportfishing | https://bajastar.fishingreservations.com/sales/ (single page; note the **.com** TLD) |
| Cedros Sportfishing with Toro | https://cedrossportfishingwithtoro.com/calendar-&lt;year&gt;/ (one page per season) |

Baja Star's marketing site (`bajastarsportfishing.com`) posts no dates — its schedule lives on the
platform above, the same one the landings and long-range boats use. Cedros publishes a page per
season (2026–2028 at the last check; 2029 was a 404); the refresh tries the current year and the two
after it, so a new season appears on its own.

**Last multi-day refresh:** 2026-12-31 (updated automatically by `refresh_multiday.py`)

**Last long-range refresh:** 2026-12-31 (updated automatically by `refresh_multiday.py`)

**Last Baja refresh:** 2026-12-30 (updated automatically by `refresh_multiday.py`)

Calibration source for past days: https://www.sandiegofishreports.com/dock_totals/boats.php?date=YYYY-MM-DD (boats by landing with anglers and trip type).

**Red Rooster III** (`https://www.redrooster3.com/trips.htm`) is tracked but had no 2026 fall schedule posted at the time of the last data pull — only 2025 dates were available.

**Processing rates** — read weekly by `check_rates.py`, which reports changes and edits nothing:

| Processor | Published rates |
|------|-----------------|
| Fisherman's Processing | https://www.fishermansprocessing.com/ (rate card on the home page) |
| Five Star Fish Processing | https://www.fivestar.net/pricing.php |

**Data coverage:** long-range trips from May 2026 through January 2028 — past months are kept so the
Processing Planner stays browsable, and the boats publish 12–14 months ahead. Multi-day trips as far
as each landing posts — H&M posts about four months ahead, the other three post 12–16 months ahead —
so far-future months undercount H&M until they publish.

---

## Known Limitations

### CAPTCHA on fishingreservations.net

The booking platform applies bot/CAPTCHA detection (error 338) to rapid sequential automated
requests from one IP. The refresh stays under it by sending a browser User-Agent and spacing
requests 1.5 s apart, which has held across ~50 requests per run. A CAPTCHA response is recognised
and treated as a failed fetch, so that source keeps its previous rows and is marked stale rather
than publishing nothing.

### A few rows each week are not re-read

Two Royal Star rows print the next trip's name where the availability count belongs. Rather than
guess, the refresh keeps whatever those rows held before and counts them as `unresolved` in its
report. They are the only ones as of 2026-11-08, and the Slack line carries the count every week.

### Availability is a snapshot

The open spot counts and wait list statuses shown in the dashboard reflect the state at the time of the last data pull — at most a week old, and refreshed every Sunday morning.

### Red Rooster III — no 2026 schedule

Red Rooster III posts their schedule on a custom site (`redrooster3.com`) rather than `fishingreservations.net`. As of the last data pull, only the 2025 fall season schedule was available.

### Angler counts are capacity-based

The Processing Planner shows **boat capacity** as the angler count, not actual bookings. Real passenger counts may be lower. Charter and private trips with no listed capacity default to ~20 for planning purposes.

### Cedros publishes no trip capacity

Cedros prints only the spots still open on each trip, never the total. The 24-angler figure the Baja
tab shows is **derived** from the largest spots-left count across its own calendar pages — a season
nobody has booked yet shows the whole operation. It is not a published capacity, and the tab says so;
each row carries `capObserved` or `capAssumed` recording the basis.

### Baja trip prices move with fuel

Baja Star states its rates track the daily diesel price per litre and are adjusted to the market rate
at the time of service, so a price shown is the posted figure, not a quote. Its terms put the deposit
at 50% and exclude gratuities.

---

## Workarounds

### CAPTCHA on fishingreservations.net

Not needed for the weekly refresh — kept as the repair path if a source ever starts refusing
headless requests. The refresh marks that source stale and keeps its previous rows, so the dashboard
degrades rather than breaking, and you can fill the gap by opening the page in your browser and
having Claude read the tab through the Chrome extension, which uses your loaded session. Check
whether it is actually needed first — AGENTS.md Rule 6 carries the one-line `curl` probe.

### A few rows each week are not re-read

Edit those rows in `RAW` directly. The refresh keeps your values — an unresolved row is never
overwritten from the page.

### The rest

**Availability is a snapshot:** always click **Book Now →** to verify on the live page before making
plans. **Red Rooster III:** check their site directly for dates. **Angler counts** (capacity-based)
and **Cedros's derived capacity**: no workaround — read the figure as the upper bound it is.

---

## Build Notes

- **Zero dependencies** — pure HTML, CSS, and vanilla JavaScript. No npm, no build step, no server required
- **Single file** — all CSS and JS are inline. The entire dashboard is one `.html` file
- **Works as `file://`** — open directly from your desktop or any static host
- **Trip data structure** — three compact JS arrays, one per surface; the row shapes and spot codes are specified in AGENTS.md under "The data contract"
- **Long-range returns are derived** — computed from `deptDate + days` at runtime, so the Processing Planner stays in sync with no extra maintenance. Multi-day and Baja rows store what their source publishes
- **Month filtering** — every tab filters client-side from the same in-memory data
- **Personal trip flagging** — the `'ed'` flag gives a trip amber styling and a 📍 marker wherever it appears
- **Teal-Sage brand** — dashboard uses brand tokens (#2C7A6B teal, #2B4C7E navy) with Fraunces / Inter / IBM Plex Mono fonts; availability green/yellow/red kept distinct from brand teal

---

*Last data pull: 2026-12-07 (automatic, every Sunday) | Processing rates verified: 2026-11-08 | Built with Claude (Anthropic) | Standards: CONTRIBUTING.md + AGENTS.md*

*Last updated: 2026-12-30*
