#!/usr/bin/env python3
"""refresh_multiday.py — refresh all three of the planner's trip-data blocks.

Three independent surfaces, one run:

MULTI-DAY (the four San Diego landings → the MULTI block, Processing Planner only)
  FL  Fisherman's Landing   https://fishermanslanding.fishingreservations.net/resos/?page=N
  SF  Seaforth              https://seaforth.fishingreservations.net/sales/?page=N
  PL  Point Loma            https://www.pointlomasportfishing.com/schedules.php?page=N
  HM  H&M Landing           https://www.hmlanding.com/xolacache?callback=JSON_CALLBACK   (JSONP)
  Rules (Ed, 2026-09-03 — see BUILD-PLAN.md): keep trips 1.5 days or longer, returning
  5:00–10:00 AM inclusive; drop the long-range boats; never shown in Trip Finder.

LONG-RANGE (the 11 long-range boats → the RAW block, both tabs)
  https://<boat>.fishingreservations.net/sales/  for each boat in BOAT_SOURCES
  Added 2026-11-08. These pages were thought to CAPTCHA headless requests (AGENTS.md
  Rule 6) and RAW was maintained by hand through the Chrome-tab workaround until it had
  drifted four months. They are the same platform as the Seaforth and Fisherman's pages
  and all 11 load headlessly, so RAW is now refreshed here too. RAW holds curation the
  page cannot supply — Ed's 'ed' flag, his shortened trip names, and departed trips — and
  all three are carried forward.

BAJA (two Baja California outfits → the BAJA block, Baja Trips tab only)
  https://bajastar.fishingreservations.com/sales/          Baja Star (note the .com TLD)
  https://cedrossportfishingwithtoro.com/calendar-<year>/  Cedros w/ Toro, one page a season
  Added 2026-12-07. Neither is a San Diego long-range or multi-day boat and neither
  unloads in San Diego — Baja Star fillets and vacuum-seals onboard, Cedros is a lodge on
  Isla de Cedros — so no row here reaches the Processing Planner. Cedros posts no clock
  times and no trip total, only spots left; its capacity is Ed's assumption of 12, flagged
  'capAssumed' on every row. A trip that has already returned is dropped, which retires a
  past season's calendar page on its own.

Safety nets (BUILD-PLAN §10):
  * per-request timeout 30 s, 2 retries (10 s, 30 s backoff), 1.5 s spacing between pages
  * each surface gets its own 10-minute fetch budget
  * a landing or boat that fails, CAPTCHAs, or parses to 0 rows keeps its previous rows
    and is marked stale; so does a landing where most rows have no return date/time, which
    is what a page redesign looks like (Point Loma, December 2026)
  * multi-day: kept rows below 60 % of the previous run → HOLD (CSV to data/hold/)
  * long-range and baja: the same 60 % collapse guard, judged PER BOAT and PER OUTFIT, so
    one source emptying cannot hide behind the others
  * long-range rows are written only when every field parsed cleanly; anything else keeps
    its previous RAW values and is counted as "unresolved", so a per-boat page quirk is
    reported as a number rather than published as wrong trip data. A handful of those is
    the steady state; only above 5 % of scraped rows does it make the run partial.
  * a future trip that vanished from a healthy page is treated as cancelled, dropped, and
    logged by name
  * idempotent per surface: unchanged data → "already-landed", nothing rewritten
  * the script never touches git; the scheduled task does that after tests pass

Usage:
  python3 refresh_multiday.py                   # live fetch, write data/ and both blocks
  python3 refresh_multiday.py --dry-run         # live fetch, write data/ only, leave HTML alone
  python3 refresh_multiday.py --offline DIR     # parse saved pages in DIR instead of fetching
  python3 refresh_multiday.py --pages DIR       # a landing with saved pages in DIR is read from
                                                # them; every other source is fetched as usual
  python3 refresh_multiday.py --skip-longrange  # leave the long-range RAW block alone
  python3 refresh_multiday.py --skip-baja       # leave the Baja BAJA block alone
  python3 refresh_multiday.py --html PATH       # planner HTML (default: ./saltwater_trip_planner.html)

Exit code is the worst of the three surfaces:
  0 landed / already-landed · 2 partial (something stale or unresolved) · 3 hold · 4 failed
data/last_run.json always carries the outcome, with per-surface detail under
"multiday", "longrange" and "baja" for the scheduled task's report.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import html as htmlmod
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"   # overridable with --data
HOLD = DATA / "hold"
LOCAL_TZ = ZoneInfo("America/Los_Angeles")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/128.0 Safari/537.36")

REQUEST_TIMEOUT_S = 30
RETRY_BACKOFF_S = (10, 30)
PAGE_SPACING_S = 1.5
FETCH_BUDGET_S = 10 * 60
MAX_PAGES = 60
MIN_DAYS = 1.5
RET_WINDOW = (dt.time(5, 0), dt.time(10, 0))
HOLD_RATIO = 0.60
UNREADABLE_RATIO = 0.50  # share of a landing's rows with no return date/time that marks it stale
SAVED_PAGES_MAX_H = 24  # --pages files older than this are not a fresh reading of the site
DEFAULT_CAP = 20  # matches the planner's charter default when a boat has no known capacity
# Share of scraped long-range rows that may fail lr_row_ok before the run counts as partial.
UNRESOLVED_PARTIAL_RATIO = 0.05

# Long-range boats live in the planner's RAW array. Any of these names on a landing page is dropped.
LR_BOATS = {
    "shogun", "american angler", "royal star", "independence", "vagabond", "polaris supreme",
    "royal polaris", "excel", "spirit of adventure", "spirit of adv.", "searcher", "intrepid",
}

# Long-range boats, in the planner's own BOATS order — boatIdx in RAW is the index here.
# Their /sales/ pages were verified to load headlessly (HTTP 200, no CAPTCHA) on 2026-11-08,
# with the same UA and spacing the landings use; see AGENTS.md Rule 6.
BOAT_SOURCES = [
    {"slug": "shogun", "name": "Shogun"},
    {"slug": "americanangler", "name": "American Angler"},
    {"slug": "royalstar", "name": "Royal Star"},
    {"slug": "independence", "name": "Independence"},
    {"slug": "vagabond", "name": "Vagabond"},
    {"slug": "polarissupreme", "name": "Polaris Supreme"},
    {"slug": "royalpolaris", "name": "Royal Polaris"},
    {"slug": "excel", "name": "Excel"},
    {"slug": "soa", "name": "Spirit of Adv."},
    {"slug": "searcher", "name": "Searcher"},
    {"slug": "intrepid", "name": "Intrepid"},
]
LR_URL = "https://{slug}.fishingreservations.net/sales/"

SOURCES = {
    "FL": {"name": "Fisherman's Landing", "kind": "paged",
           "url": "https://fishermanslanding.fishingreservations.net/resos/?page={page}"},
    "SF": {"name": "Seaforth", "kind": "paged",
           "url": "https://seaforth.fishingreservations.net/sales/?page={page}"},
    "PL": {"name": "Point Loma Sportfishing", "kind": "paged",
           "url": "https://www.pointlomasportfishing.com/schedules.php?page={page}"},
    "HM": {"name": "H&M Landing", "kind": "jsonp",
           "url": "https://www.hmlanding.com/xolacache?callback=JSON_CALLBACK&nocache={nonce}"},
}

CSV_FIELDS = ["landing", "boat", "ttype", "days", "dep", "deptime", "ret", "rettime",
              "cap", "cap_source", "spots", "price", "src"]

MARK_START = "// ══ MULTI-DAY DATA START"
MARK_END = "// ══ MULTI-DAY DATA END"
LR_MARK_START = "// ══ LONG-RANGE DATA START"
LR_MARK_END = "// ══ LONG-RANGE DATA END"

LR_CSV_FIELDS = ["idx", "boat", "name", "dep", "days", "cap", "spots", "price", "flags", "src", "note"]


# ----------------------------------------------------------------------------- helpers
def log(msg: str) -> None:
    print(msg, flush=True)


def now_local() -> dt.datetime:
    return dt.datetime.now(LOCAL_TZ).replace(microsecond=0)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def fetch(url: str, deadline: float) -> tuple[int, str]:
    """GET with UA, timeout, and two retries. Returns (status, body). status 0 = network error."""
    attempts = 1 + len(RETRY_BACKOFF_S)
    for i in range(attempts):
        if time.monotonic() > deadline:
            return 0, "fetch budget exhausted"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as r:
                return r.status, r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            status, body = e.code, ""
        except Exception as e:  # timeout, DNS, connection reset
            status, body = 0, str(e)
        if i < len(RETRY_BACKOFF_S):
            time.sleep(RETRY_BACKOFF_S[i])
    return status, body


def is_captcha(body: str) -> bool:
    return bool(re.search(r"<title>\s*Validation request", body, flags=re.I))


# ----------------------------------------------------------------------------- HTML landings
DATE_RE = re.compile(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\. (\d{1,2})-(\d{1,2})-(20\d\d)$")
TIME_RE = re.compile(r"^\d{1,2}:\d{2} (AM|PM)$")
DAYHDR_RE = re.compile(r"^(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, [A-Z][a-z]+ \d{1,2}, 20\d\d$")
TAG_LINES = {"charter", "passport required", "meals included in price",
             "permits included in price", "trip info", "chartered"}


def visible_lines(page: str) -> list[str]:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    t = htmlmod.unescape(re.sub(r"<[^>]+>", "\n", s))
    return [l.strip() for l in t.split("\n") if l.strip()]


def boat_options(page: str) -> set[str]:
    m = re.search(r"<select[^>]*name=['\"]boat_filter\[\]['\"][^>]*>(.*?)</select>", page, flags=re.S)
    if not m:
        return set()
    opts = re.findall(r"<option[^>]*>(.*?)</option>", m.group(1), flags=re.S)
    return {norm(htmlmod.unescape(re.sub(r"<[^>]+>", "", o))) for o in opts}


def mdy(m: re.Match) -> str:
    return f"{m.group(4)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def parse_landing_page(code: str, page: str, src: str) -> list[dict]:
    """Positional parser for the fishingreservations.net-style schedule pages.
    Row grammar (visible text): [boat] [trip type] [tags…] [dep date] [Check In…]? [dep time]
                               [ret date] [ret time]? then either 'Chartered' or [cap] [$price] [spots]."""
    raw_lines = visible_lines(page)
    L = strip_labels(raw_lines)
    labelled = L is not raw_lines
    known = boat_options(page)
    rows: list[dict] = []
    i = 0
    while i < len(L):
        m = DATE_RE.match(L[i])
        if not m:
            i += 1
            continue
        off = 1
        if i + 1 < len(L) and L[i + 1].lower().startswith("check in"):
            off = 2
        if not (i + off < len(L) and TIME_RE.match(L[i + off])):
            i += 1
            continue
        # back-scan for boat + trip type
        back: list[str] = []
        j = i - 1
        while j >= 0 and len(back) < 8 and not DATE_RE.match(L[j]) and not TIME_RE.match(L[j]):
            back.append(L[j])
            j -= 1
        back = [b for b in reversed(back)
                if norm(b) not in TAG_LINES and not b.lower().startswith("check in")
                and not DAYHDR_RE.match(b)]
        boat = ttype = ""
        if known:
            for k in range(len(back) - 1, -1, -1):
                if norm(back[k]) in known:
                    boat = back[k]
                    ttype = back[k + 1] if k + 1 < len(back) else ""
                    break
        if not boat and len(back) >= 2:
            boat, ttype = back[-2], back[-1]
        dep, deptime = mdy(m), L[i + off]
        k = i + off + 1
        ret = rettime = ""
        if k < len(L) and DATE_RE.match(L[k]):
            ret = mdy(DATE_RE.match(L[k]))
            k += 1
            if k < len(L) and TIME_RE.match(L[k]):
                rettime = L[k]
                k += 1
        cap = price = spots = ""
        if k < len(L) and L[k] == "Chartered":
            spots = "Chartered"
            k += 1
        elif labelled and L[k:k + 3] == ["-", "-", "-"]:
            spots = "Chartered" if "charter" in norm(ttype) else ""
            k += 3
        else:
            if k < len(L) and re.fullmatch(r"\d+", L[k]):
                cap = L[k]
                k += 1
            if k < len(L) and L[k].startswith("$"):
                price = L[k]
                k += 1
            if k < len(L) and (re.fullmatch(r"\d+", L[k]) or L[k] in ("Full", "Waitlist Only", "Sold Out")):
                spots = L[k]
                k += 1
        rows.append(dict(landing=code, boat=boat, ttype=ttype, dep=dep, deptime=deptime,
                         ret=ret, rettime=rettime, cap=cap, spots=spots, price=price, src=src))
        i = k
    return rows


# Point Loma relaunched its schedule between 2026-12-06 and 2026-12-13. Each value now sits
# behind its own label line, which the positional grammar above read as data: "Departs" became
# the trip type and "Returns" hid the return date, so every row failed keep() for three weeks.
#     New Lo-An / 2 Day / Departs / Wed. 5-5-2027 / 10:00 AM / Returns / Fri. 5-7-2027 /
#     6:00 AM / Load / 25 / Price / $879.75 / Spots / 23          (a charter prints "-" x 3)
LABEL_RE = re.compile(r"^(Departs|Returns|Load|Price|Spots)\b\s*:?\s*(.*)$")
LABEL_VALUE_RE = re.compile(r"^(?:|-|\$[\d,.]+|\d+|Full|Waitlist Only|Sold Out|"
                            r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\. \d.*)$")
DATE_TIME_RE = re.compile(r"^([A-Z][a-z]{2}\. \d{1,2}-\d{1,2}-20\d\d)\s+(\d{1,2}:\d{2} [AP]M)$")


def strip_labels(lines: list[str]) -> list[str]:
    """Reduce the labelled layout to the unlabelled one. A page with no "Departs" label is
    returned as is, so Fisherman's and Seaforth are never touched. Values glued to a label
    ("Load25") or a date glued to its time are split, whichever way the markup nests them."""
    if not any(re.match(r"^Departs\b", l) for l in lines):
        return lines
    out: list[str] = []
    for l in lines:
        m = re.match(r"^(Load|Price|Spots)(?=[\d$-]|Full|Wait|Sold)(.*)$", l) or LABEL_RE.match(l)
        if m and LABEL_VALUE_RE.match(m.group(2).strip()):
            l = m.group(2).strip()
            if not l:
                continue
        dtm = DATE_TIME_RE.match(l)
        out += [dtm.group(1), dtm.group(2)] if dtm else [l]
    return out


def unreadable_reason(rows: list[dict]) -> str:
    """Why a landing's rows look misparsed, or "". A healthy page posts a return date and time
    on nearly every row (0 of 1,483 rows lacked one at the other three landings on 2026-12-20,
    25 of 352 at Point Loma on 2026-12-06), so a majority without one is a layout change."""
    bad = sum(1 for r in rows if not r.get("ret") or not r.get("rettime"))
    if bad > UNREADABLE_RATIO * len(rows):
        return f"page layout changed? {bad} of {len(rows)} rows have no return date/time"
    return ""


def saved_pages(folder: Path, code: str) -> list[tuple[str, str]]:
    """(label, text) for every page saved for this landing, or [] when there is none.

    For a landing whose site blocks the script: its pages are read in Ed's own browser and saved
    as <CODE>_*. A .json file is a Claude in Chrome result (one get_page_text block per page),
    .html or .txt is one page. Raises when the set is not a complete, fresh reading, so the
    landing goes stale and keeps its previous rows instead of publishing half a schedule."""
    pages: list[tuple[str, str]] = []
    numbers: list[int] = []
    for f in sorted(folder.glob(f"{code}_*")):
        age_h = (time.time() - f.stat().st_mtime) / 3600
        if age_h > SAVED_PAGES_MAX_H:
            raise RuntimeError(f"saved page {f.name} is {age_h:.0f} h old")
        body = f.read_text(encoding="utf-8", errors="ignore")
        texts = [body]
        if f.suffix == ".json":
            texts = [b.get("text", "") for b in json.loads(body)
                     if b.get("text", "").startswith("[get_page_text]")]
        for text in texts:
            if is_captcha(text) or "you have been blocked" in text.lower():
                raise RuntimeError(f"saved page {f.name} is a block page")
            if "[output truncated at" in text:
                raise RuntimeError(f"saved page {f.name} is cut off")
            url = re.search(r"^URL: (\S+)", text, flags=re.M)
            if url:
                n = re.search(r"[?&]page=(\d+)", url.group(1))
                numbers.append(int(n.group(1)) if n else 1)
            pages.append((f"saved-page{numbers[-1]}" if url else f.name, text))
    if numbers and sorted(set(numbers)) != list(range(1, max(numbers) + 1)):
        missing = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
        raise RuntimeError(f"saved pages are missing page {missing[0]}")
    return pages


def has_next_page(page: str, page_no: int) -> bool:
    return f"page={page_no + 1}" in page


# ----------------------------------------------------------------------------- H&M JSONP
def parse_hm(body: str, src: str) -> list[dict]:
    m = re.search(r"\((\{.*\})\)\s*;?\s*$", body, flags=re.S)
    d = json.loads(m.group(1) if m else body)
    exps = d.get("experiences", {}) or {}
    rows: list[dict] = []
    for t in d.get("trips", []) or []:
        x = exps.get(t.get("expId"), {}) or {}
        name = x.get("name", "") or ""
        parts = [p.strip() for p in name.split(" - ")]
        boat = parts[0] if parts else ""
        ttype = " - ".join(parts[1:]) if len(parts) > 1 else ""
        try:
            dep_dt = dt.datetime.fromisoformat(t["datetime"].replace("Z", "+00:00")).astimezone(LOCAL_TZ)
        except Exception:
            continue
        dur = x.get("eventDuration") or x.get("duration")
        ret_dt = dep_dt + dt.timedelta(minutes=int(dur)) if dur else None
        open_s = t.get("open_spots")
        res_s = t.get("reserved_spots")
        cap = ""
        if isinstance(open_s, int) and isinstance(res_s, int) and open_s + res_s > 0:
            cap = str(open_s + res_s)
        else:
            try:
                cap = str(x["resources"][0]["resource"]["capacity"])
            except Exception:
                cap = str((x.get("group") or {}).get("max") or "")
        spots = "Full" if open_s == 0 else (str(open_s) if isinstance(open_s, int) else "")
        price = f"${t['price']}" if t.get("price") not in (None, "") else ""
        rows.append(dict(landing="HM", boat=boat, ttype=ttype,
                         dep=dep_dt.strftime("%Y-%m-%d"), deptime=dep_dt.strftime("%-I:%M %p"),
                         ret=ret_dt.strftime("%Y-%m-%d") if ret_dt else "",
                         rettime=ret_dt.strftime("%-I:%M %p") if ret_dt else "",
                         cap=cap, spots=spots, price=price, src=src))
    return rows


# ----------------------------------------------------------------------------- rules
DAYS_RE = re.compile(r"(?<![\d/.])(\d+(?:\.\d+)?)\s*[- ]?Day", flags=re.I)


def trip_days(row: dict) -> float | None:
    """Trip length in days: the number in the trip type wins; else derive from the dates."""
    m = DAYS_RE.search(row.get("ttype", ""))
    if m:
        return float(m.group(1))
    tt = norm(row.get("ttype", ""))
    if "overnight" in tt:
        return 1.0
    try:
        d0 = dt.datetime.strptime(f"{row['dep']} {row['deptime']}", "%Y-%m-%d %I:%M %p")
        d1 = dt.datetime.strptime(f"{row['ret']} {row['rettime']}", "%Y-%m-%d %I:%M %p")
        return round((d1 - d0).total_seconds() / 86400, 2)
    except Exception:
        return None


def ret_time(row: dict) -> dt.time | None:
    try:
        return dt.datetime.strptime(row["rettime"], "%I:%M %p").time()
    except Exception:
        return None


def keep(row: dict) -> tuple[bool, str]:
    if norm(row["boat"]) in LR_BOATS:
        return False, "long-range boat"
    if not row.get("ret") or not row.get("rettime"):
        return False, "no return date/time"
    d = trip_days(row)
    if d is None:
        return False, "trip length unknown"
    if d < MIN_DAYS:
        return False, f"{d} days < {MIN_DAYS}"
    t = ret_time(row)
    if t is None or not (RET_WINDOW[0] <= t <= RET_WINDOW[1]):
        return False, f"return {row['rettime']} outside 5–10 AM"
    return True, ""


def dedupe(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        key = (r["landing"], norm(r["boat"]), r["dep"], r["deptime"], norm(r["ttype"]))
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def carry_forward(prev_kept: list[dict], kept: list[dict], sources: dict, today: str) -> list[dict]:
    """Rows from the previous run that already departed but have not returned, missing from
    this fetch because the landing no longer lists departed trips. Only for landings that
    fetched OK (stale landings already reuse all their previous rows)."""
    have = {(r["landing"], norm(r["boat"]), r["dep"], r["deptime"]) for r in kept}
    out = []
    for r in prev_kept:
        if sources.get(r["landing"], {}).get("status") != "ok":
            continue
        if r["dep"] < today and r["ret"] >= today and (r["landing"], norm(r["boat"]), r["dep"], r["deptime"]) not in have:
            out.append(dict(r, src="carried", drop=""))
    return out


# ----------------------------------------------------------------------------- data files
def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or CSV_FIELDS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def apply_capacity(rows: list[dict], cap_table: dict) -> dict:
    """Fill missing capacities from the per-boat max seen (this run ∪ persisted table)."""
    for r in rows:
        if r.get("cap") == "0":  # a placeholder load on an unopened trip, not a capacity
            r["cap"] = ""
        if r.get("cap"):
            key = f"{r['landing']}|{norm(r['boat'])}"
            cap_table[key] = max(int(cap_table.get(key, 0)), int(r["cap"]))
    for r in rows:
        if r.get("cap"):
            r["cap_source"] = "listed"
            continue
        key = f"{r['landing']}|{norm(r['boat'])}"
        if cap_table.get(key):
            r["cap"], r["cap_source"] = str(cap_table[key]), "boat-max"
        else:
            r["cap"], r["cap_source"] = str(DEFAULT_CAP), "default"
    return cap_table


# ----------------------------------------------------------------------------- HTML block
LANDING_LABEL = {"FL": "Fisherman's Landing", "HM": "H&M Landing",
                 "PL": "Point Loma Sportfishing", "SF": "Seaforth"}


def js_str(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def render_block(rows: list[dict], as_of: str, sources: dict) -> str:
    lines = [f"{MARK_START} (auto-generated by refresh_multiday.py — do not hand-edit) ══",
             f"const MULTI_AS_OF = '{as_of}';",
             "const MULTI_SOURCES = " + json.dumps(
                 {k: {"label": LANDING_LABEL[k], "as_of": v.get("last_good", ""), "status": v.get("status", "")}
                  for k, v in sorted(sources.items())}, separators=(",", ":")) + ";",
             "// [landing, boat, tripType, days, deptDate, deptTime, retDate, retTime, cap, spots]",
             "const MULTI = ["]
    for r in sorted(rows, key=lambda r: (r["ret"], r["rettime"], r["landing"], r["boat"])):
        lines.append("[" + ",".join([
            js_str(r["landing"]), js_str(r["boat"]), js_str(r["ttype"]), str(trip_days(r)),
            js_str(r["dep"]), js_str(r["deptime"]), js_str(r["ret"]), js_str(r["rettime"]),
            str(int(r["cap"])), js_str(r["spots"])]) + "],")
    lines.append("];")
    lines.append(f"{MARK_END} ══")
    return "\n".join(lines)


def write_block(html_path: Path, block: str, start: str = MARK_START, end: str = MARK_END) -> bool:
    s = html_path.read_text(encoding="utf-8")
    a, b = s.find(start), s.find(end)
    if a < 0 or b < 0:
        return False
    b_end = s.find("\n", b)
    new = s[:a] + block + s[b_end:]
    html_path.write_text(new, encoding="utf-8")
    return True


def stamp_readme(readme: Path, as_of: str, label: str = "Last multi-day refresh") -> bool:
    """Keep a README freshness line in step with the data (CONTRIBUTING: every data commit updates the README)."""
    if not readme.exists():
        return False
    s = readme.read_text(encoding="utf-8")
    new = re.sub(r"(\*\*" + re.escape(label) + r":\*\* )\d{4}-\d{2}-\d{2}", r"\g<1>" + as_of, s, count=1)
    if new == s:
        return False
    readme.write_text(new, encoding="utf-8")
    return True


# ============================================================================ long-range
# The 11 long-range boats live in the planner's RAW array. Until 2026-11-08 this array was
# maintained by hand through the Chrome-tab workaround (AGENTS.md Rule 6) and had drifted
# four months. Their /sales/ pages are the same fishingreservations.net platform the
# Seaforth and Fisherman's landing pages use, and they load headlessly, so the refresh now
# covers them too. What makes this different from the multi-day path:
#   * the boat name is NOT in the row — it comes from BOAT_SOURCES
#   * the page carries two price columns (Check and Credit); only the cash one is stored
#   * RAW holds hand-curated values the page cannot supply: Ed's 'ed' flag, his shortened
#     trip names, and trips that already departed. All three are carried forward.
#   * availability wording varies by boat far more than on the landing pages, so a row is
#     only written when every field parsed cleanly (lr_row_ok); otherwise the previous RAW
#     row is kept and the row is counted as unresolved in the run summary. A parser quirk
#     therefore shows up as a number in the Slack line, never as silently wrong trip data.

MONTHHDR_RE = re.compile(r"^[A-Z][a-z]+, 20\d\d$")
DAYS_TOKEN_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*[- ]?Day", re.I)
PRICE_TOKEN_RE = re.compile(r"^\$[\d,]+(?:\.\d+)?")
LR_INVITE_RE = re.compile(r"invitation code is required", re.I)

# Availability wording, pooled from all 11 pages on 2026-11-08. RAW's spots encoding is
# documented in the planner: -2 in progress · -1 charter/private · 0 wait list · N open.
LR_FULL_WORDS = {"full", "join wait list", "join waitlist", "join the wait list",
                 "join the waitlist", "wait list", "waitlist only", "sold out", "-"}
LR_CHARTER_WORDS = {"charter", "chartered", "private", "private charter", "closed charter"}
LR_PROGRESS_WORDS = {"in progress", "trip in progress", "trip in", "out", "at sea"}
# Lines that sit between the trip name and the N Day token on some boats and must be
# stepped over rather than ending the name. A bare '-' is Excel's and Polaris Supreme's
# name separator; it is ALSO a wait-list token in the availability slot, which is why it
# is skipped here and still listed in LR_FULL_WORDS.
LR_NAME_SKIP = ({"-", "passport required", "meals included in price",
                 "permits included in price", "trip info"} | LR_CHARTER_WORDS)


def js_rows(src: str, width: int = 8) -> list[list]:
    """Read a JS array-of-arrays literal into Python lists.

    Quote-aware on purpose: a regex that rewrites '...' spans mangles apostrophes inside
    double-quoted names ("Ken's Custom Reels"), which is 52 of RAW's rows.

    `width` is the row's field count, trailing flags array included: 8 for RAW (the default,
    so nothing reading RAW has to pass it) and 11 for BAJA. A row one field short is padded
    with an empty flags array, which is how RAW's older hand-written rows were spelled.
    """
    rows: list[list] = []
    i, n = 0, len(src)
    while i < n:
        if src[i] != "[":
            i += 1
            continue
        depth, j, toks, cur, q = 0, i, [], "", None
        while j < n:
            c = src[j]
            if q:
                if c == "\\" and j + 1 < n:
                    cur += src[j + 1]
                    j += 2
                    continue
                if c == q:
                    toks.append(("s", cur))
                    cur, q = "", None
                else:
                    cur += c
                j += 1
                continue
            if c in "\"'":
                # Discard whatever sat between the comma and the quote: in an array literal
                # that is only the alignment padding RAW's hand-written rows are full of
                # ([0,'Open 3-Day',           '2026-06-02',...]). Keeping it prepends spaces
                # to the string that follows.
                cur, q = "", c
                j += 1
                continue
            if c == "[":
                depth += 1
                if depth > 1:
                    toks.append(("[", None))
                j += 1
                continue
            if c == "]":
                depth -= 1
                if cur.strip():
                    toks.append(("n", cur.strip()))
                    cur = ""
                if depth == 0:
                    rows.append(toks)
                    j += 1
                    break
                toks.append(("]", None))
                j += 1
                continue
            if c == ",":
                if cur.strip():
                    toks.append(("n", cur.strip()))
                    cur = ""
                j += 1
                continue
            cur += c
            j += 1
        i = max(j, i + 1)
    out: list[list] = []
    for toks in rows:
        vals: list = []
        flags: list[str] = []
        in_flags = False
        for kind, v in toks:
            if kind == "[":
                in_flags = True
            elif kind == "]":
                in_flags = False
                vals.append(flags)
                flags = []
            elif kind == "s":
                (flags if in_flags else vals).append(v)
            elif kind == "n":
                try:
                    vals.append(float(v) if "." in v else int(v))
                except ValueError:
                    pass
        if len(vals) >= width - 1 and isinstance(vals[0], int):
            if len(vals) == width - 1:
                vals.append([])
            out.append(vals[:width])
    return out


def read_raw_rows(html: str) -> list[dict]:
    """Current RAW rows as dicts. Works before the markers exist and after."""
    a = html.find(LR_MARK_START)
    src = html[a:html.find(LR_MARK_END, a)] if a >= 0 else html
    m = re.search(r"const RAW\s*=\s*\[", src)
    if not m:
        return []
    start, depth = m.end() - 1, 0
    for k in range(start, len(src)):
        if src[k] == "[":
            depth += 1
        elif src[k] == "]":
            depth -= 1
            if depth == 0:
                return [dict(idx=r[0], name=r[1], dep=r[2], days=r[3], cap=r[4],
                             spots=r[5], price=r[6], flags=list(r[7] or []))
                        for r in js_rows(src[start + 1:k])
                        if isinstance(r[1], str) and isinstance(r[2], str)]
    return []


def lr_spots(avail: str, has_price: bool, cap: int | None) -> int | None:
    """Map a boat page's availability cell to RAW's spots encoding, or None if unreadable.

    A row with neither a price nor a capacity is a closed charter however its availability
    cell reads — American Angler, Spirit of Adventure and Vagabond all print a bare '-'
    there, which would otherwise be read as 'wait list'.
    """
    w = norm(avail)
    if not has_price and cap is None:
        return -1
    if w in LR_CHARTER_WORDS:
        return -1
    if w in LR_PROGRESS_WORDS:
        return -2
    if w in LR_FULL_WORDS:
        return 0
    if re.fullmatch(r"\d+", w):
        return int(w)
    # Excel prints a bare 'OPEN' with no count. Assumption: a trip marked open with a known
    # capacity and no bookings shown is wholly open, so the capacity is the spot count.
    if w in ("open", "open for sign-up") and cap is not None:
        return int(cap)
    return None


def parse_boat_page(boat_idx: int, boat_name: str, page: str, src: str) -> list[dict]:
    """Rows from one long-range boat's /sales/ page.

    Row grammar in visible text, verified across all 11 boats on 2026-11-08:
        [trip name, one or more lines] [N Day] dep-date dep-time
        [ret-date ret-time]? [cap] [$price Check]? [$price Credit]? [availability]

    Two traps this is built around:
      * DATE_RE also matches a RETURN date, which is likewise followed by a time line, so
        anchoring on a date alone invents phantom trips. A departure row always has an
        'N Day' token in its back-scan and a return date never does — the N Day token, not
        the date, is what makes a row real.
      * The trip name wraps over several lines ('PENN SPONSORED ULTRA LIMITED LOAD' +
        '**DEFINTE GO**'), so the name is every name-ish line before that token.
    """
    L = visible_lines(page)
    rows: list[dict] = []
    i = 0
    while i < len(L):
        m = DATE_RE.match(L[i])
        if not m or not (i + 1 < len(L) and TIME_RE.match(L[i + 1])):
            i += 1
            continue
        days: float | None = None
        name_lines: list[str] = []
        skipped_lines: list[str] = []
        invite = False
        j = i - 1
        while j >= 0 and i - j <= 7:
            t = L[j]
            if DATE_RE.match(t) or TIME_RE.match(t):
                break
            dm = DAYS_TOKEN_RE.match(t)
            if dm and days is None:
                days = float(dm.group(1))
                j -= 1
                continue
            if days is not None:
                if (MONTHHDR_RE.match(t) or PRICE_TOKEN_RE.match(t)
                        or re.fullmatch(r"\d+", t) or len(t) > 80):
                    break
                if LR_INVITE_RE.search(t):
                    invite = True
                elif norm(t) not in LR_NAME_SKIP and norm(t) not in LR_FULL_WORDS \
                        and norm(t) not in LR_PROGRESS_WORDS and norm(t) != norm(boat_name):
                    name_lines.append(t)
                elif norm(t) != "-" and norm(t) != norm(boat_name):
                    skipped_lines.append(t)
            j -= 1
        if days is None:                      # not a departure row (usually a return date)
            i += 1
            continue
        seen: set[str] = set()
        parts: list[str] = []
        for t in reversed(name_lines or skipped_lines):
            # name_lines is empty when every line before the N Day token was a charter word
            # — but on these rows that word IS the trip name ('CLOSED CHARTER', 'PRIVATE'),
            # so fall back to what the filter threw away rather than emit a nameless row.
            if norm(t) in seen:
                continue
            seen.add(norm(t))
            parts.append(t)
        dep = mdy(m)
        k = i + 2
        if k < len(L) and DATE_RE.match(L[k]):
            k += 1
            if k < len(L) and TIME_RE.match(L[k]):
                k += 1
        cap: int | None = None
        price = avail = ""
        if k < len(L) and re.fullmatch(r"\d+", L[k]):
            cap = int(L[k])
            k += 1
        if k < len(L) and PRICE_TOKEN_RE.match(L[k]):
            price = PRICE_TOKEN_RE.match(L[k]).group(0)
            k += 1
            if k < len(L) and PRICE_TOKEN_RE.match(L[k]) and L[k].rstrip().endswith("Credit"):
                k += 1                        # the card column is derived, never stored
        if k < len(L) and not DATE_RE.match(L[k]) and not MONTHHDR_RE.match(L[k]) \
                and not DAYS_TOKEN_RE.match(L[k]) and len(L[k]) <= 40:
            avail = L[k]
            k += 1
        spots = lr_spots(avail, bool(price), cap)
        if spots == -1:                       # charter: the planner's own convention
            cap, price = None, "Charter"
        rows.append(dict(idx=boat_idx, boat=boat_name, name=" ".join(parts), dep=dep,
                         days=days, cap=cap, spots=spots, price=price,
                         flags=["invite"] if invite else [], avail=avail, src=src))
        i = max(k, i + 1)
    return rows


def lr_row_ok(r: dict) -> tuple[bool, str]:
    """A scraped row is written only if every field read cleanly. Anything else keeps the
    previous RAW values, so a per-boat page quirk is reported rather than published."""
    if not r.get("name"):
        return False, "no trip name"
    if r.get("days") is None or not (0.5 <= float(r["days"]) <= 30):
        return False, f"implausible trip length {r.get('days')}"
    if r.get("spots") is None:
        return False, f"unreadable availability {r.get('avail')!r}"
    charter = r["spots"] in (-1, -2)
    if r.get("cap") is None and not charter:
        return False, "no capacity"
    if r.get("cap") is not None and not (1 <= int(r["cap"]) <= 60):
        return False, f"implausible capacity {r['cap']}"
    if r.get("cap") is not None and r["spots"] > int(r["cap"]):
        return False, f"spots {r['spots']} > capacity {r['cap']}"
    # A blank price is NOT a gate failure. Several boats list a trip before pricing it
    # (Searcher's "Open for 2027 Sign-Up!" trips), and hiding a real trip is worse than
    # showing one with no price — the page links straight to the boat's booking system.
    # run_longrange fills the gap from the previous RAW row, or with an em dash.
    return True, ""


def render_raw_block(rows: list[dict], as_of: str, boats: list[dict]) -> str:
    lines = [f"{LR_MARK_START} (auto-generated by refresh_multiday.py — do not hand-edit) ══",
             f"const LR_AS_OF = '{as_of}';",
             "const LR_SOURCES = " + json.dumps(
                 [{"label": b["name"], "as_of": b.get("last_good", ""), "status": b.get("status", "")}
                  for b in boats], separators=(",", ":")) + ";",
             "// boatIdx indexes the BOATS array above, which stays hand-maintained — it only",
             "// changes when a boat joins the fleet. tests/test_refresh_multiday.py asserts that",
             "// BOATS and refresh_multiday.py's BOAT_SOURCES stay in the same order.",
             "// Format: [boatIdx, name, deptDate(YYYY-MM-DD), days, capacity, spots, price, flags]",
             "// spots: -1=charter/private, 0=waitlist/full, 1/2/3=low, 4+=open spots, -2=inProgress",
             "// flags: array of strings: 'invite','ed'",
             "const RAW = ["]
    for r in sorted(rows, key=lambda r: (r["idx"], r["dep"], norm(str(r["name"])))):
        days = float(r["days"])
        lines.append("[" + ",".join([
            str(int(r["idx"])), js_str(str(r["name"])), js_str(r["dep"]),
            str(int(days) if days == int(days) else days),
            str(int(r["cap"]) if r.get("cap") is not None else -1),
            str(int(r["spots"])), js_str(r.get("price") or "Charter"),
            "[" + ",".join(js_str(f) for f in sorted(r.get("flags") or [])) + "]"]) + "],")
    lines.append("];")
    lines.append(f"{LR_MARK_END} ══")
    return "\n".join(lines)


def run_longrange(args, started: dt.datetime, deadline: float, html_path: Path) -> dict:
    """Refresh the long-range RAW rows. Returns a summary; writes data files but never the
    HTML (run() owns that, so the page is only ever rewritten once per run)."""
    today = started.strftime("%Y-%m-%d")
    prev = read_raw_rows(html_path.read_text(encoding="utf-8")) if html_path.exists() else []
    prev_by_key = {(r["idx"], r["dep"]): r for r in prev}
    prev_n_by_boat = collections.Counter(r["idx"] for r in prev)

    boats: list[dict] = []
    final: list[dict] = []
    unresolved: list[dict] = []
    dropped_future: list[dict] = []

    for idx, b in enumerate(BOAT_SOURCES):
        info = dict(b, status="ok", http=[], rows_raw=0, rows_kept=0, unresolved=0,
                    last_good="", error="")
        prev_rows = [r for r in prev if r["idx"] == idx]
        try:
            if args.offline:
                files = sorted(Path(args.offline).glob(f"LR_{b['slug']}*"))
                if not files:
                    raise RuntimeError("no offline fixture")
                scraped: list[dict] = []
                for f in files:
                    scraped += parse_boat_page(idx, b["name"],
                                               f.read_text(encoding="utf-8", errors="ignore"), f.name)
            else:
                status, body = fetch(LR_URL.format(slug=b["slug"]), deadline)
                info["http"].append(status)
                if status != 200:
                    raise RuntimeError(f"http {status}")
                if is_captcha(body):
                    raise RuntimeError("captcha page")
                scraped = parse_boat_page(idx, b["name"], body, "sales")
                time.sleep(PAGE_SPACING_S)
            scraped = {(r["idx"], r["dep"], norm(r["name"])): r for r in scraped}.values()
            if not scraped:
                raise RuntimeError("parsed 0 rows")
            info["rows_raw"] = len(scraped)

            rows: list[dict] = []
            seen_keys: set[tuple] = set()
            for r in scraped:
                key = (r["idx"], r["dep"])
                old = prev_by_key.get(key)
                ok, why = lr_row_ok(r)
                if not ok:
                    info["unresolved"] += 1
                    unresolved.append(dict(r, note=why))
                    if old:                      # keep what was there rather than publish a guess
                        rows.append(dict(old, src="kept", note=why))
                        seen_keys.add(key)
                    continue
                # The page cannot supply Ed's curation: his shortened trip name and his 'ed'
                # flag. Carry both forward on a (boat, departure) match; only a genuinely new
                # trip takes the page's own name.
                flags = sorted(set(r["flags"]) | set(old["flags"])) if old else sorted(set(r["flags"]))
                price = r["price"] or (old["price"] if old and old.get("price") else "—")
                rows.append(dict(r, name=old["name"] if old else r["name"],
                                 price=price, flags=flags, src="sales", note=""))
                seen_keys.add(key)

            # Trips that already departed are removed from the page the moment they sail, so
            # carry them forward. A FUTURE trip missing from a healthy page was cancelled or
            # rescheduled, so it is dropped — and reported, in case the parser missed it.
            for r in prev_rows:
                if (r["idx"], r["dep"]) in seen_keys:
                    continue
                if r["dep"] < today:
                    rows.append(dict(r, src="carried", note=""))
                else:
                    dropped_future.append(r)

            # Per-boat collapse guard. Judged per boat, never on the 695-row total, or one
            # boat emptying would hide behind the other ten.
            pn = prev_n_by_boat.get(idx, 0)
            if pn and len(rows) < HOLD_RATIO * pn:
                raise RuntimeError(f"row collapse {len(rows)} vs {pn} previous")
            info["last_good"] = today
            final += rows
        except Exception as e:
            info["status"], info["error"] = "stale", str(e)
            info["last_good"] = ""
            final += [dict(r, src="kept", note="boat stale") for r in prev_rows]
            dropped_future = [r for r in dropped_future if r["idx"] != idx]
            log(f"WARN LR {b['name']}: {e} — keeping {len(prev_rows)} previous rows")
        info["rows_kept"] = sum(1 for r in final if r["idx"] == idx)
        boats.append(info)

    stale = [b["name"] for b in boats if b["status"] != "ok"]
    n_unres = sum(b["unresolved"] for b in boats)
    n_raw = sum(b["rows_raw"] for b in boats)
    # A couple of unresolved rows is the steady state, not an incident: two Royal Star rows
    # print the next trip's name in the availability cell and have done so every week. If
    # that alone demoted the run to "partial", every Sunday would cry wolf and the word
    # would stop meaning anything. Only a stale boat — or unresolved rows breaking out of
    # their usual handful, which is what a page format change looks like — demotes it.
    unres_spike = bool(n_raw) and n_unres > UNRESOLVED_PARTIAL_RATIO * n_raw
    if len(stale) == len(BOAT_SOURCES):
        outcome = "failed"
    elif stale or unres_spike:
        outcome = "partial"
    else:
        outcome = "landed"

    digest = hashlib.sha256("\n".join(
        "|".join(str(r.get(k, "")) for k in ("idx", "name", "dep", "days", "cap", "spots", "price"))
        for r in sorted(final, key=lambda r: (r["idx"], r["dep"], norm(str(r["name"]))))
    ).encode()).hexdigest()[:16]

    if outcome != "failed":
        write_csv(DATA / "longrange_trips.csv",
                  [dict(r, flags="|".join(r.get("flags") or [])) for r in final],
                  LR_CSV_FIELDS)
        write_json(DATA / "lr_sources.json", {b["slug"]: b for b in boats})

    for b in boats:
        log(f"  LR {b['name']:17s} {b['status']:6s} raw={b['rows_raw']:4d} kept={b['rows_kept']:4d} "
            f"unresolved={b['unresolved']:3d} {b['error']}")
    log(f"long-range outcome={outcome} rows={len(final)} unresolved={n_unres} "
        f"dropped-future={len(dropped_future)} digest={digest}")
    for r in dropped_future[:10]:
        log(f"    dropped (no longer listed): {BOAT_SOURCES[r['idx']]['name']} {r['dep']} {r['name']}")

    return {"outcome": outcome, "rows": final, "digest": digest, "rows_kept": len(final),
            "prev_rows_kept": len(prev), "unresolved": n_unres,
            "dropped_future": len(dropped_future),
            "per_boat": {b["slug"]: {"name": b["name"], "status": b["status"],
                                     "raw": b["rows_raw"], "kept": b["rows_kept"],
                                     "unresolved": b["unresolved"], "error": b["error"]}
                         for b in boats},
            "boats": boats}


# ----------------------------------------------------------------------------- main
# ============================================================================ Baja outfits
# A third trip surface (added 2026-12-07). Baja California outfits that are neither San Diego
# long-range boats nor multi-day boats off the four landings, and that never unload in San
# Diego: Baja Star fillets and vacuum-seals onboard (50 lb per person included in the fare)
# and Cedros is a lodge on Isla de Cedros. Nothing here reaches the Processing Planner —
# these rows feed one tab that answers one question, what is open for a party and at what
# price. Ed's decisions, 2026-12-07: D14 separate tab and separate block, D15 Cedros capacity
# assumed at 12, D16 a 'CALL' availability cell gets its own code.

# Cedros publishes a spots-left count but never a trip total. Ed's call (2026-12-07) was to
# assume 12 anglers — four pangas at 3 seats. His own data contradicts it: the barely-booked
# 2028 calendar prints "Spots Left: 24" on 14 trips, so the real trip total is at least 24.
# So the capacity is DERIVED instead of assumed — the largest spots-left figure the outfit
# itself publishes across all its calendar pages — and Ed's 12 is kept only as a floor for
# the degenerate case where every published trip is sold out and the maximum is 0. A derived
# figure carries the flag 'capObserved'; the floor carries 'capAssumed'.
CEDROS_CAP = 12
# How many calendar-<year> pages to try, counting from the current year. A year whose page
# 404s is simply absent (2029 did on 2026-12-07), and a year whose trips have all returned
# contributes nothing, so the 2026 page drops itself once its November season ends.
BAJA_CAL_YEARS = 3

BAJA_SOURCES = [
    {"slug": "bajastar", "name": "Baja Star", "kind": "fr_sales", "row_label": "Baja Star",
     "url": "https://bajastar.fishingreservations.com/sales/",
     "book": "https://bajastar.fishingreservations.com/sales/",
     "site": "https://bajastarsportfishing.com"},
    {"slug": "cedros", "name": "Cedros w/ Toro", "kind": "cedros_cal", "cap": CEDROS_CAP,
     "url": "https://cedrossportfishingwithtoro.com/calendar-{year}/",
     "book": "https://cedrossportfishingwithtoro.com/shop/",
     "site": "https://cedrossportfishingwithtoro.com"},
]
BAJA_MARK_START = "// ══ BAJA DATA START"
BAJA_MARK_END = "// ══ BAJA DATA END"
BAJA_CSV_FIELDS = ["idx", "outfit", "name", "dep", "deptime", "ret", "rettime", "days",
                   "cap", "spots", "price", "flags", "src", "note"]

BAJA_CALL_WORDS = {"call", "call us", "call for availability", "call for price", "inquire"}
BAJA_AVAIL_WORDS = (LR_FULL_WORDS | LR_CHARTER_WORDS | LR_PROGRESS_WORDS | BAJA_CALL_WORDS)
BAJA_DAYS_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*[- ]?Days?$", re.I)

MONTH_NAMES = ["", "january", "february", "march", "april", "may", "june",
               "july", "august", "september", "october", "november", "december"]
CEDROS_START_RE = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2})\s*[-–]$")
CEDROS_END_RE = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2})$")
CEDROS_DAYS_RE = re.compile(r"^\(\s*(\d+(?:\.\d+)?)\s*days?\s*\)$", re.I)
CEDROS_SPOTS_RE = re.compile(r"^spots?\s+left\s*:\s*(\d+)$", re.I)


def month_num(s: str) -> int | None:
    """Month number from a full name or a 3+ letter abbreviation ('Sep', 'Sept', 'September')."""
    w = norm(s).rstrip(".")
    if len(w) < 3:
        return None
    hits = [k for k in range(1, 13) if MONTH_NAMES[k].startswith(w)]
    return hits[0] if len(hits) == 1 else None


def parse_bajastar(page: str, src: str, label: str = "Baja Star") -> list[dict]:
    """Baja Star's /sales/ page on fishingreservations.com — same platform and row grammar
    as the Seaforth and Fisherman's pages, on the .com TLD rather than .net.

    Row grammar (visible text):
        [label] [trip name…] [N Day] [dep date] [dep time] [ret date] [ret time]
        [cap] [price | '-'] [spots]

    Anchored forward on the boat-label line instead of back-scanned from the date the way
    parse_landing_page works, because a trip name here can run to two lines ('LARRY BROWN
    PRIVATE CHARTER' / 'ROUNDTRIP CABO') and the page also prints standalone section headers
    and paragraph-long trip descriptions between rows, which a back-scan reads as the name.
    """
    L = visible_lines(page)
    rows: list[dict] = []
    i, n = 0, len(L)
    while i < n:
        if norm(L[i]) != norm(label):
            i += 1
            continue
        j = i + 1
        name_parts: list[str] = []
        while (j < n and len(name_parts) < 4 and not BAJA_DAYS_RE.match(L[j])
               and not DATE_RE.match(L[j]) and norm(L[j]) != norm(label)):
            name_parts.append(L[j])
            j += 1
        md = BAJA_DAYS_RE.match(L[j]) if j < n else None
        if not md:
            i += 1
            continue
        days = float(md.group(1))
        j += 1
        if not (j + 1 < n and DATE_RE.match(L[j]) and TIME_RE.match(L[j + 1])):
            i += 1
            continue
        dep, deptime = mdy(DATE_RE.match(L[j])), L[j + 1]
        j += 2
        ret = rettime = ""
        if j < n and DATE_RE.match(L[j]):
            ret = mdy(DATE_RE.match(L[j]))
            j += 1
            if j < n and TIME_RE.match(L[j]):
                rettime = L[j]
                j += 1
        cap = price = spots = ""
        if j < n and re.fullmatch(r"\d+", L[j]):
            cap = L[j]
            j += 1
        if j < n and (L[j].startswith("$") or L[j] == "-"):
            price = "" if L[j] == "-" else L[j]
            j += 1
        if j < n and (re.fullmatch(r"\d+", L[j]) or norm(L[j]) in BAJA_AVAIL_WORDS):
            spots = L[j]
            j += 1
        rows.append(dict(outfit=label, name=" ".join(name_parts).strip(), dep=dep,
                         deptime=deptime, ret=ret, rettime=rettime, days=days,
                         cap=cap, spots=spots, price=price, src=src))
        i = j
    return rows


def cedros_capacity(rows: list[dict], floor: int = CEDROS_CAP) -> tuple[int, str]:
    """Trip total for Cedros, derived from its own pages.

    The outfit never prints a capacity, only the spots still open, so the largest spots-left
    figure across every calendar page is the best evidence of the total: a season nobody has
    booked yet shows the whole boat. Returns (capacity, flag) — 'capObserved' when the pages
    supplied it, 'capAssumed' when they were all sold out and the floor had to stand in.
    """
    seen = [int(r["spots"]) for r in rows if str(r.get("spots", "")).isdigit()]
    top = max(seen) if seen else 0
    return (top, "capObserved") if top >= floor else (floor, "capAssumed")


def parse_cedros(page: str, src: str, year: int, label: str = "Cedros w/ Toro",
                 cap: int = CEDROS_CAP) -> list[dict]:
    """Cedros Sportfishing with Toro — one WordPress page per season, /calendar-<year>/.

    Row grammar (visible text), a fixed five-line stride:
        ['<Mon> <d>  -'] ['<Mon> <d>'] ['(N days)'] ['Spots Left: N'] ['$price']

    The page carries no clock times and no trip total, only the spots still open, so
    deptime/rettime stay empty and the caller fills cap in afterwards from every page at
    once (see cedros_capacity) — one page cannot see the others' counts. The year is
    the page's own, passed in by the caller; a range whose end month precedes its start month
    rolls into the next year, which the May–November season never does but costs nothing.
    """
    L = visible_lines(page)
    rows: list[dict] = []
    i, n = 0, len(L)
    while i < n:
        m1 = CEDROS_START_RE.match(L[i])
        if not m1 or i + 3 >= n:
            i += 1
            continue
        m2, m3, m4 = (CEDROS_END_RE.match(L[i + 1]), CEDROS_DAYS_RE.match(L[i + 2]),
                      CEDROS_SPOTS_RE.match(L[i + 3]))
        mo1 = month_num(m1.group(1))
        mo2 = month_num(m2.group(1)) if m2 else None
        if not (m2 and m3 and m4 and mo1 and mo2):
            i += 1
            continue
        y2 = year + 1 if mo2 < mo1 else year
        days = float(m3.group(1))
        fishing = days - 0.5  # the page's own rule: a 4-day trip is 3.5 days fishing
        price = L[i + 4] if i + 4 < n and L[i + 4].startswith("$") else ""
        rows.append(dict(
            outfit=label,
            name=f"{m3.group(1)}-Day Trip ({fishing:g} days fishing)",
            dep=f"{year}-{mo1:02d}-{int(m1.group(2)):02d}", deptime="",
            ret=f"{y2}-{mo2:02d}-{int(m2.group(2)):02d}", rettime="",
            days=days, cap=str(cap), spots=m4.group(1), price=price, src=src))
        i += 4
    return rows


def baja_name(r: dict, old: dict | None) -> str:
    """The page's trip name, or a stand-in when the outfit left it blank (Baja Star's
    2027-12-01 trip since 2026-12-27). The name we last published is used only if the return
    date and length also match, so it is the same trip; otherwise the length describes it."""
    if (r.get("name") or "").strip():
        return r["name"]
    if old and old.get("name") and old.get("ret") == r.get("ret") \
            and float(old["days"]) == float(r["days"]):
        return old["name"]
    return f"{float(r['days']):g}-Day Trip"


def baja_spots(avail: str, name: str, has_price: bool, cap: int | None) -> int | None:
    """Map a Baja availability cell to the BAJA spots encoding, or None if unreadable.

        -3 call for availability · -2 in progress · -1 charter/private
         0 full / wait list · 1+ spots open

    'OPEN CHARTER' is Baja Star's name for an ordinary open-boat trip that anyone can buy a
    single spot on — 20 of its 32 rows say it — so only a 'CHARTER' that is NOT an open
    charter closes the row. Reading every 'charter' as closed would hide most of the schedule.
    """
    w, nm = norm(avail), norm(name)
    if "charter" in nm and "open charter" not in nm:
        return -1
    if w in BAJA_CALL_WORDS:
        return -3
    if w in LR_CHARTER_WORDS:
        return -1
    if w in LR_PROGRESS_WORDS:
        return -2
    if w in LR_FULL_WORDS:
        return 0
    if re.fullmatch(r"\d+", w):
        return int(w)
    if not has_price and cap is None:
        return -1
    return None


def read_baja_rows(html: str) -> list[dict]:
    """Current BAJA rows as dicts. Works before the markers exist and after."""
    a = html.find(BAJA_MARK_START)
    src = html[a:html.find(BAJA_MARK_END, a)] if a >= 0 else html
    m = re.search(r"const BAJA\s*=\s*\[", src)
    if not m:
        return []
    start, depth = m.end() - 1, 0
    for k in range(start, len(src)):
        if src[k] == "[":
            depth += 1
        elif src[k] == "]":
            depth -= 1
            if depth == 0:
                return [dict(idx=r[0], name=r[1], dep=r[2], deptime=r[3], ret=r[4],
                             rettime=r[5], days=r[6], cap=r[7], spots=r[8], price=r[9],
                             flags=list(r[10] or []))
                        for r in js_rows(src[start + 1:k], width=11)
                        if len(r) >= 11 and isinstance(r[1], str) and isinstance(r[2], str)]
    return []


def render_baja_block(rows: list[dict], as_of: str, outfits: list[dict]) -> str:
    lines = [f"{BAJA_MARK_START} (auto-generated by refresh_multiday.py — do not hand-edit) ══",
             f"const BAJA_AS_OF = '{as_of}';",
             "const BAJA_SOURCES = " + json.dumps(
                 [{"label": o["name"], "as_of": o.get("last_good", ""),
                   "status": o.get("status", "")} for o in outfits],
                 separators=(",", ":")) + ";",
             "// outfitIdx indexes the OUTFITS array above, which stays hand-maintained — it",
             "// only changes when an outfit is added. tests/test_refresh_multiday.py asserts",
             "// that OUTFITS and refresh_multiday.py's BAJA_SOURCES stay in the same order.",
             "// Baja trips never unload in San Diego, so no row here reaches the Processing",
             "// Planner — this block feeds the Baja Trips tab only.",
             "// Format: [outfitIdx, name, dep(YYYY-MM-DD), deptime, ret(YYYY-MM-DD), rettime,",
             "//          days, capacity, spots, price, flags]",
             "// deptime/rettime are '' when the outfit does not post a clock time (Cedros).",
             "// spots: -3=call for availability, -2=in progress, -1=charter/private,",
             "//        0=full/wait list, 1+=spots open",
             "// flags: array of strings: 'ed' (Ed's trip), 'private' (closed charter),",
             "//        'capObserved' (capacity derived from the outfit's own spots-left",
             "//        figures, not printed as a total), 'capAssumed' (fallback floor)",
             "const BAJA = ["]
    for r in sorted(rows, key=lambda r: (r["dep"], int(r["idx"]), norm(str(r["name"])))):
        days = float(r["days"])
        cap = r.get("cap")
        lines.append("[" + ",".join([
            str(int(r["idx"])), js_str(str(r["name"])), js_str(r["dep"]),
            js_str(r.get("deptime") or ""), js_str(r.get("ret") or ""),
            js_str(r.get("rettime") or ""),
            str(int(days) if days == int(days) else days),
            str(int(cap) if cap not in (None, "") else -1),
            str(int(r["spots"])), js_str(r.get("price") or "—"),
            "[" + ",".join(js_str(f) for f in sorted(r.get("flags") or [])) + "]"]) + "],")
    lines.append("];")
    lines.append(f"{BAJA_MARK_END} ══")
    return "\n".join(lines)


def run_baja(args, started: dt.datetime, deadline: float, html_path: Path) -> dict:
    """Refresh the Baja BAJA rows. Returns a summary; writes data files but never the HTML
    (run() owns that, so the page is only ever rewritten once per run)."""
    today = started.strftime("%Y-%m-%d")
    year = started.year
    prev = read_baja_rows(html_path.read_text(encoding="utf-8")) if html_path.exists() else []
    prev_by_key = {(int(p["idx"]), p["dep"]): p for p in prev}
    outfits: list[dict] = []
    kept: list[dict] = []
    unresolved = 0

    for idx, o in enumerate(BAJA_SOURCES):
        info = {"name": o["name"], "status": "ok", "http": [], "pages": 0, "rows_raw": 0,
                "rows_kept": 0, "last_good": ""}
        prev_n = sum(1 for p in prev if int(p["idx"]) == idx)
        raw: list[dict] = []
        try:
            if args.offline:
                files = sorted(Path(args.offline).glob(f"BAJA_{o['slug']}*"))
                if not files:
                    raise RuntimeError("no offline fixture")
                for f in files:
                    body = f.read_text(encoding="utf-8", errors="ignore")
                    if o["kind"] == "cedros_cal":
                        ym = re.search(r"(20\d\d)", f.stem)
                        raw += parse_cedros(body, f.name, int(ym.group(1)) if ym else year,
                                            o["name"], o.get("cap", CEDROS_CAP))
                    else:
                        raw += parse_bajastar(body, f.name, o.get("row_label", o["name"]))
                    info["pages"] += 1
            elif o["kind"] == "cedros_cal":
                for y in range(year, year + BAJA_CAL_YEARS):
                    if time.monotonic() > deadline:
                        raise RuntimeError("fetch budget exhausted")
                    status, body = fetch(o["url"].format(year=y), deadline)
                    info["http"].append(status)
                    if status == 404:
                        continue  # that season is not published yet
                    if status != 200:
                        raise RuntimeError(f"http {status} on {y}")
                    if is_captcha(body):
                        raise RuntimeError(f"captcha page on {y}")
                    raw += parse_cedros(body, f"calendar-{y}", y, o["name"],
                                        o.get("cap", CEDROS_CAP))
                    info["pages"] += 1
                    time.sleep(PAGE_SPACING_S)
            else:
                status, body = fetch(o["url"], deadline)
                info["http"].append(status)
                if status != 200:
                    raise RuntimeError(f"http {status}")
                if is_captcha(body):
                    raise RuntimeError("captcha page")
                raw = parse_bajastar(body, "sales", o.get("row_label", o["name"]))
                info["pages"] = 1
            if not raw:
                raise RuntimeError("parsed 0 rows")
            if o["kind"] == "cedros_cal":
                cap_n, cap_flag = cedros_capacity(raw, o.get("cap", CEDROS_CAP))
                info["cap"], info["cap_flag"] = cap_n, cap_flag
                for r in raw:
                    r["cap"] = str(cap_n)
                log(f"  BAJA {o['name']}: capacity {cap_n} ({cap_flag})")
            info["rows_raw"] = len(raw)
        except Exception as e:
            info["status"], info["error"] = "stale", str(e)
            raw = []
            log(f"WARN Baja {o['name']}: {e} — keeping {prev_n} previous rows")

        rows: list[dict] = []
        if info["status"] == "ok":
            for r in raw:
                cap = int(r["cap"]) if str(r.get("cap", "")).isdigit() else None
                key = (idx, r["dep"])
                old = prev_by_key.get(key)
                named = bool((r.get("name") or "").strip())
                r = dict(r, name=baja_name(r, old))
                if not named:
                    log(f"  BAJA {o['name']}: {r['dep']} has no name on the page, "
                        f"published as {r['name']!r}")
                spots = baja_spots(r.get("spots", ""), r["name"], bool(r.get("price")), cap)
                if spots is None:
                    # Publish nothing we could not read: keep the previous row if there is
                    # one, and count it as unresolved rather than guessing an availability.
                    unresolved += 1
                    if old:
                        rows.append(dict(old, idx=idx, note="unresolved-kept"))
                    continue
                flags = set(old["flags"]) if old else set()
                flags.discard("private")
                flags.discard("capAssumed")
                flags.discard("capObserved")
                if "charter" in norm(r.get("name", "")) and "open charter" not in norm(r.get("name", "")):
                    flags.add("private")
                if o["kind"] == "cedros_cal":
                    flags.add(info.get("cap_flag", "capAssumed"))
                # Keep Ed's curated name over the page's own, the way RAW does.
                name = old["name"] if old and "ed" in flags else r["name"]
                rows.append(dict(idx=idx, outfit=o["name"], name=name, dep=r["dep"],
                                 deptime=r.get("deptime", ""), ret=r.get("ret", ""),
                                 rettime=r.get("rettime", ""), days=r["days"], cap=cap,
                                 spots=spots, price=r.get("price", ""),
                                 flags=sorted(flags), src=r.get("src", ""),
                                 note="" if named else "name-missing"))
            fresh_keys = {(int(x["idx"]), x["dep"]) for x in rows}
            # An outfit drops a trip from its page the moment it departs, so a party already
            # at sea is invisible to the fetch. Carry those forward and mark them in progress.
            for p in prev:
                if int(p["idx"]) != idx or (idx, p["dep"]) in fresh_keys:
                    continue
                if p["dep"] < today <= (p.get("ret") or p["dep"]):
                    rows.append(dict(p, idx=idx, outfit=o["name"], spots=-2,
                                     src="carried", note="departed-carried"))
            if prev_n and len(rows) < HOLD_RATIO * prev_n:
                info["status"] = "held"
                info["error"] = f"{len(rows)} rows vs {prev_n} last run (< {int(HOLD_RATIO*100)}%)"
                log(f"WARN Baja {o['name']}: {info['error']} — keeping previous rows")
                rows = []
            else:
                info["last_good"] = today
        if not rows and info["status"] != "ok":
            rows = [dict(p, idx=idx, outfit=o["name"], src="kept", note="source-stale")
                    for p in prev if int(p["idx"]) == idx]
        # Drop anything that has already come home: this surface has no Processing Planner
        # role, so a returned trip is only clutter. 2026's whole Cedros season goes this way.
        rows = [r for r in rows if (r.get("ret") or r["dep"]) >= today]
        info["rows_kept"] = len(rows)
        outfits.append(info)
        kept += rows

    for idx, o in enumerate(BAJA_SOURCES):
        v = outfits[idx]
        log(f"  BAJA {o['name']:16s} {v['status']:6s} pages={v['pages']:2d} "
            f"raw={v['rows_raw']:4d} kept={v['rows_kept']:4d} {v.get('error','')}")

    stale = [v for v in outfits if v["status"] != "ok"]
    outcome = "landed"
    if len(stale) == len(BAJA_SOURCES):
        outcome = "failed"
    elif stale:
        outcome = "partial"
    if unresolved and kept and unresolved > UNRESOLVED_PARTIAL_RATIO * len(kept):
        outcome = "partial"

    digest = hashlib.sha256("\n".join(
        "|".join(str(r.get(k, "")) for k in BAJA_CSV_FIELDS if k not in ("src", "note"))
        for r in sorted(kept, key=lambda r: (r["dep"], int(r["idx"]), norm(str(r["name"]))))
    ).encode()).hexdigest()[:16]

    if outcome != "failed":
        write_csv(DATA / "baja_trips.csv", [
            dict(r, flags="|".join(r.get("flags") or []),
                 cap="" if r.get("cap") in (None, "") else r["cap"])
            for r in sorted(kept, key=lambda r: (r["dep"], int(r["idx"])))], BAJA_CSV_FIELDS)
        write_json(DATA / "baja_sources.json",
                   {BAJA_SOURCES[i]["slug"]: v for i, v in enumerate(outfits)})

    log(f"baja outcome={outcome} kept={len(kept)} unresolved={unresolved} digest={digest}")
    return {"outcome": outcome, "rows_kept": len(kept), "unresolved": unresolved,
            "digest": digest, "html_written": False, "rows": kept, "outfits": outfits,
            "per_outfit": {BAJA_SOURCES[i]["slug"]: {
                "status": v["status"], "raw": v["rows_raw"], "kept": v["rows_kept"],
                "pages": v["pages"], "error": v.get("error", "")}
                for i, v in enumerate(outfits)}}


def run(args) -> int:
    global DATA, HOLD
    if getattr(args, "data", None):
        DATA = Path(args.data)
        HOLD = DATA / "hold"
    started = now_local()
    deadline = time.monotonic() + FETCH_BUDGET_S
    DATA.mkdir(exist_ok=True)
    prev_kept = read_csv(DATA / "multiday_trips.csv")
    prev_sources = read_json(DATA / "sources.json", {})
    cap_table = read_json(DATA / "boat_capacity.json", {})
    sources: dict = {}
    raw_all: list[dict] = []

    for code, src in SOURCES.items():
        info = {"name": src["name"], "status": "ok", "http": [], "pages": 0, "rows_raw": 0,
                "rows_kept": 0, "fetched_at": started.isoformat(),
                "last_good": (prev_sources.get(code) or {}).get("last_good", "")}
        rows: list[dict] = []
        try:
            saved = saved_pages(Path(args.pages), code) if args.pages and src["kind"] != "jsonp" else []
            if saved:
                for label, body in saved:
                    rows += parse_landing_page(code, body, label)
                    info["pages"] += 1
                info["via"] = "saved pages"
                # A set that stops early still parses, so judge it against last time.
                before = sum(1 for r in prev_kept if r["landing"] == code)
                now_n = sum(1 for r in dedupe(rows) if keep(r)[0])
                if now_n < HOLD_RATIO * before:
                    raise RuntimeError(f"saved pages hold {now_n} trips vs {before} last time")
            elif args.offline:
                files = sorted(Path(args.offline).glob(f"{code}_*"))
                if not files:
                    raise RuntimeError("no offline fixture")
                for f in files:
                    body = f.read_text(encoding="utf-8", errors="ignore")
                    rows += parse_hm(body, f.name) if src["kind"] == "jsonp" else parse_landing_page(code, body, f.name)
                    info["pages"] += 1
            elif src["kind"] == "jsonp":
                status, body = fetch(src["url"].format(nonce=time.time()), deadline)
                info["http"].append(status)
                if status != 200:
                    raise RuntimeError(f"http {status}")
                rows = parse_hm(body, "xolacache")
                info["pages"] = 1
            else:
                for p in range(1, MAX_PAGES + 1):
                    if time.monotonic() > deadline:
                        raise RuntimeError("fetch budget exhausted")
                    status, body = fetch(src["url"].format(page=p), deadline)
                    info["http"].append(status)
                    if status != 200:
                        raise RuntimeError(f"http {status} on page {p}")
                    if is_captcha(body):
                        raise RuntimeError(f"captcha page on page {p}")
                    page_rows = parse_landing_page(code, body, f"page{p}")
                    info["pages"] += 1
                    rows += page_rows
                    if not page_rows or not has_next_page(body, p):
                        break
                    time.sleep(PAGE_SPACING_S)
            if not rows:
                raise RuntimeError("parsed 0 rows")
            why = unreadable_reason(rows)
            if why:
                raise RuntimeError(why)
            info["rows_raw"] = len(rows)
            info["last_good"] = started.strftime("%Y-%m-%d")
        except Exception as e:
            info["status"], info["error"] = "stale", str(e)
            rows = [r for r in prev_kept if r["landing"] == code]
            info["rows_raw"] = len(rows)
            log(f"WARN {code} {src['name']}: {e} — keeping {len(rows)} previous rows")
        sources[code] = info
        raw_all += rows

    raw_all = dedupe(raw_all)
    kept, dropped = [], []
    for r in raw_all:
        ok, why = keep(r)
        (kept if ok else dropped).append(dict(r, drop=why))
    # Landings drop a trip from their schedule the moment it departs, so a boat that left before
    # this run and has not returned yet is invisible to the fetch. Carry those rows forward from
    # the previous run (departed before today, returns today or later, landing fetched OK).
    today = started.strftime("%Y-%m-%d")
    carried = carry_forward(prev_kept, kept, sources, today)
    kept += carried
    cap_table = apply_capacity(kept, cap_table)
    for r in kept:
        r["days"] = trip_days(r)
    for code in sources:
        sources[code]["rows_kept"] = sum(1 for r in kept if r["landing"] == code)

    stale = [c for c, v in sources.items() if v["status"] != "ok"]
    prev_n = len(prev_kept)
    outcome = "landed"
    if len(stale) == len(SOURCES):
        outcome = "failed"
    elif prev_n and len(kept) < HOLD_RATIO * prev_n:
        outcome = "hold"
    elif stale:
        outcome = "partial"

    digest = hashlib.sha256("\n".join(
        "|".join(str(r.get(k, "")) for k in CSV_FIELDS if k != "src") for r in
        sorted(kept, key=lambda r: (r["ret"], r["rettime"], r["landing"], r["boat"], r["dep"]))
    ).encode()).hexdigest()[:16]
    prev_digest = read_json(DATA / "last_run.json", {}).get("digest")

    as_of = started.strftime("%Y-%m-%d")
    html_path = Path(args.html)
    md = {
        "outcome": outcome, "digest": digest, "rows_kept": len(kept), "rows_carried": len(carried),
        "rows_raw": len(raw_all), "prev_rows_kept": prev_n,
        "per_landing": {c: {"status": v["status"], "raw": v["rows_raw"], "kept": v["rows_kept"],
                             "pages": v["pages"], "error": v.get("error", "")} for c, v in sources.items()},
        "html_written": False,
    }

    if outcome == "failed":
        log("FAILED: every source failed — nothing written except the log")
    elif outcome == "hold":
        HOLD.mkdir(parents=True, exist_ok=True)
        write_csv(HOLD / f"{as_of}.csv", kept)
        log(f"HOLD: kept {len(kept)} rows vs {prev_n} last run (< {int(HOLD_RATIO*100)}%) — HTML untouched, CSV in data/hold/")
    else:
        if outcome == "landed" and prev_digest == digest and not args.force:
            outcome = "already-landed"
            md["outcome"] = outcome
            log(f"already-landed: multi-day data unchanged since last run (digest {digest})")
        write_csv(DATA / "multiday_trips.csv", kept)
        write_csv(DATA / "landing_trips_raw.csv", raw_all)
        write_json(DATA / "boat_capacity.json", cap_table)
        write_json(DATA / "sources.json", sources)

    for c, v in sources.items():
        log(f"  {c} {v['name']:24s} {v['status']:6s} pages={v['pages']:2d} raw={v['rows_raw']:4d} kept={v['rows_kept']:4d} {v.get('error','')}")
    log(f"multi-day outcome={outcome} kept={len(kept)} (carried {len(carried)}) raw={len(raw_all)} dropped={len(dropped)} digest={digest}")

    # ---- long-range boats (RAW). Runs even when a landing failed: the two surfaces are
    # independent, and a bad H&M feed is no reason to leave RAW four months stale.
    lr: dict = {"outcome": "skipped", "rows_kept": 0, "unresolved": 0, "dropped_future": 0,
                "digest": "", "per_boat": {}, "html_written": False, "rows": []}
    if not args.skip_longrange:
        lr = run_longrange(args, started, time.monotonic() + FETCH_BUDGET_S, html_path)
        lr["html_written"] = False
        prev_lr_digest = read_json(DATA / "last_run.json", {}).get("longrange", {}).get("digest")
        if lr["outcome"] == "landed" and prev_lr_digest == lr["digest"] and not args.force:
            lr["outcome"] = "already-landed"
            log(f"already-landed: long-range data unchanged since last run (digest {lr['digest']})")

    # ---- Baja outfits (BAJA). Independent of both surfaces above: these trips never unload
    # in San Diego, so nothing here feeds the Processing Planner.
    bj: dict = {"outcome": "skipped", "rows_kept": 0, "unresolved": 0, "digest": "",
                "per_outfit": {}, "html_written": False, "rows": [], "outfits": []}
    if not getattr(args, "skip_baja", False):
        bj = run_baja(args, started, time.monotonic() + FETCH_BUDGET_S, html_path)
        prev_bj_digest = read_json(DATA / "last_run.json", {}).get("baja", {}).get("digest")
        if bj["outcome"] == "landed" and prev_bj_digest == bj["digest"] and not args.force:
            bj["outcome"] = "already-landed"
            log(f"already-landed: baja data unchanged since last run (digest {bj['digest']})")

    # ---- write the page once, all three blocks together
    if not args.dry_run and html_path.exists():
        wrote_md = md["outcome"] not in ("already-landed", "hold", "failed") and \
            write_block(html_path, render_block(kept, as_of, sources))
        md["html_written"] = bool(wrote_md)
        if wrote_md:
            log(f"MULTI block written to {html_path.name} ({len(kept)} rows, as of {as_of})")
            if stamp_readme(html_path.parent / "README.md", as_of):
                log("README multi-day freshness line updated")
        wrote_lr = lr["outcome"] in ("landed", "partial") and \
            write_block(html_path, render_raw_block(lr["rows"], as_of, lr["boats"]),
                        LR_MARK_START, LR_MARK_END)
        lr["html_written"] = bool(wrote_lr)
        if wrote_lr:
            log(f"RAW block written to {html_path.name} ({lr['rows_kept']} rows, as of {as_of})")
            if stamp_readme(html_path.parent / "README.md", as_of, "Last long-range refresh"):
                log("README long-range freshness line updated")
        wrote_bj = bj["outcome"] in ("landed", "partial") and \
            write_block(html_path, render_baja_block(bj["rows"], as_of, bj["outfits"]),
                        BAJA_MARK_START, BAJA_MARK_END)
        bj["html_written"] = bool(wrote_bj)
        if wrote_bj:
            log(f"BAJA block written to {html_path.name} ({bj['rows_kept']} rows, as of {as_of})")
            if stamp_readme(html_path.parent / "README.md", as_of, "Last Baja refresh"):
                log("README Baja freshness line updated")
        if bj["outcome"] in ("landed", "partial") and not wrote_bj:
            log(f"NOTE: BAJA markers not found in {html_path} — BAJA untouched")
        if md["outcome"] in ("landed", "partial") and not wrote_md:
            log(f"NOTE: MULTI markers not found in {html_path} — HTML untouched")
        if lr["outcome"] in ("landed", "partial") and not wrote_lr:
            log(f"NOTE: LONG-RANGE markers not found in {html_path} — RAW untouched")

    # The run's outcome is the worse of the two surfaces; that is what the exit code and the
    # scheduled task's status mapping key off.
    rank = {"landed": 0, "already-landed": 0, "skipped": 0, "partial": 2, "hold": 3, "failed": 4}
    combined = max((md["outcome"], lr["outcome"], bj["outcome"]), key=lambda o: rank[o])
    if rank[combined] == 0:
        combined = "already-landed" if md["outcome"] == "already-landed" and \
            lr["outcome"] in ("already-landed", "skipped") and \
            bj["outcome"] in ("already-landed", "skipped") else "landed"

    lr_out = {k: v for k, v in lr.items() if k not in ("rows", "boats")}
    bj_out = {k: v for k, v in bj.items() if k not in ("rows", "outfits")}
    summary = {
        "ts": started.isoformat(), "outcome": combined, "dry_run": bool(args.dry_run),
        "multiday": md, "longrange": lr_out, "baja": bj_out,
        # multi-day fields stay at the top level too, so anything reading the older shape works
        **{k: md[k] for k in ("digest", "rows_kept", "rows_carried", "rows_raw",
                              "prev_rows_kept", "per_landing", "html_written")},
    }
    log(f"outcome={combined} (multi-day {md['outcome']}, long-range {lr['outcome']}, "
        f"baja {bj['outcome']})")

    write_json(DATA / "last_run.json", summary)
    with (DATA / "refresh.log").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": summary["ts"], "outcome": combined,
                             "multiday": {"outcome": md["outcome"], "kept": len(kept),
                                          "raw": len(raw_all), "html": md["html_written"],
                                          "per_landing": {c: f"{v['status']}:{v['rows_kept']}"
                                                          for c, v in sources.items()}},
                             "longrange": {"outcome": lr["outcome"], "kept": lr["rows_kept"],
                                           "unresolved": lr["unresolved"],
                                           "html": lr["html_written"]},
                             "baja": {"outcome": bj["outcome"], "kept": bj["rows_kept"],
                                      "unresolved": bj["unresolved"],
                                      "html": bj["html_written"]}}) + "\n")
    return rank[combined]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="write data/ only; never touch the HTML")
    ap.add_argument("--offline", metavar="DIR", help="parse saved pages named <CODE>_*.html / HM_*.txt from DIR")
    ap.add_argument("--pages", metavar="DIR",
                    help="read a landing from pages saved in DIR as <CODE>_*.json/.html/.txt (FL, SF or PL); "
                         "fetch everything else")
    ap.add_argument("--html", default=str(ROOT / "saltwater_trip_planner.html"))
    ap.add_argument("--force", action="store_true", help="rewrite even if data is unchanged")
    ap.add_argument("--data", metavar="DIR", help="data directory (default: ./data)")
    ap.add_argument("--skip-longrange", action="store_true",
                    help="multi-day only; leave the long-range RAW block alone")
    ap.add_argument("--skip-baja", action="store_true",
                    help="leave the Baja BAJA block alone")
    args = ap.parse_args(argv)
    if args.pages and not any(f for c, s in SOURCES.items() if s["kind"] != "jsonp"
                              for f in Path(args.pages).glob(f"{c}_*")):
        ap.error(f"--pages: no FL_*, SF_* or PL_* files in {args.pages}")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
