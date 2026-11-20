import os
import io
import re
import json
import time
import zipfile
import datetime
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9"
}

SEC_HEADERS = {
    "User-Agent": "ConfluenceRadarResearch/1.0 (ops@confluenceradar.org)",
    "Accept-Encoding": "gzip, deflate"
}

CONFLUENCE_OUT = "confluence_live.json"
TRUMP_OUT = "trump_live.json"
TRIPLE_HISTORY_OUT = "triple_history.json"
HEALTH_STATE_OUT = "health_state.json"
INSIDER_CACHE_OUT = "insider_cache.json"
LOOKBACK_DAYS = 45

# Market Radar Calibrated Thresholds
MKT_CONGRESS_MIN = 50001 # $50,001+ STOCK Act bracket
MKT_INSIDER_CLUSTER_MIN = 100000 # $100,000+ combined C-suite cluster ($50K+ per leg)
MKT_WHALE_13F_MIN = 10000000 # $10,000,000+ 13F position (or >= 1.0% portfolio weight)
MKT_WHALE_PCT_MIN = 1.0

# Trump Radar Calibrated Thresholds
TRUMP_CONGRESS_MIN = 15001 # $15,001+ OGE Form 278-T / STOCK Act bracket
TRUMP_INSIDER_MIN = 50000 # $50,000+ single or cluster C-suite trade (plus direct DJT Trust filings)
TRUMP_WHALE_13F_MIN = 2000000 # $2,000,000+ 13F position (or >= 0.5% portfolio weight)
TRUMP_WHALE_PCT_MIN = 0.5

NON_TICKERS = {
    "CEO", "CFO", "COO", "CTO", "EVP", "SVP", "VP", "SEC", "USA", "INC", "LLC",
    "LTD", "CORP", "PLC", "ETF", "USD", "BUY", "SELL", "NEW", "OLD", "ALL",
    "FOR", "THE", "AND", "PTR", "STOCK", "COMMON", "CLASS", "SHARES", "TRUST",
    "IRA", "ROTH", "JOINT", "SPOUSE", "CHILD", "ASSET", "TYPE", "DATE", "AMOUNT",
    "PARTIAL", "FULL", "SALE", "PURCHASE", "EXCHANGE", "DESCRIPTION", "OWNER",
    "FILING", "STATUS", "ID", "CAP", "GAINS", "DIVIDEND", "NONE", "YES", "NO",
    "BOND", "NOTE", "BILL", "TREASURY", "FUND", "INDEX", "SP", "NYSE", "NASDAQ",
    "ST", "OP", "OT", "DC", "JT", "HN", "US", "UK", "EU", "Q1", "Q2", "Q3", "Q4",
    "ADD", "REDUCE", "HOLD", "SOLD", "NA"
}

def cutoff_date():
    return datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=LOOKBACK_DAYS)

def parse_date_safe(date_str):
    if not date_str:
        return None
    clean = str(date_str).strip()[:10]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%m-%d-%Y"):
        try:
            dt = datetime.datetime.strptime(clean, fmt)
            return dt.replace(tzinfo=datetime.timezone.utc)
        except Exception:
            continue
    return None

def within_window(date_str):
    dt = parse_date_safe(date_str)
    if not dt:
        return False
    return dt >= cutoff_date()

def strip_xml_namespaces(root):
    for elem in root.iter():
        if "}" in elem.tag:
            elem.tag = elem.tag.split("}", 1)[1]
    return root

def parse_dollar_min(text):
    if not text:
        return 0, ""

    norm = re.sub(r"\s+", " ", str(text)).strip()

    range_match = re.search(
        r"(\$\s*[\d,]+(?:\.\d+)?\s*(?:-|to|–|—)\s*\$\s*[\d,]+(?:\.\d+)?|(?:Over|Greater than)\s*\$\s*[\d,]+(?:\.\d+)?)",
        norm,
        re.IGNORECASE
    )
    if range_match:
        label = re.sub(r"\s+", " ", range_match.group(1)).strip()
        nums = [int(float(n.replace(",", ""))) for n in re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", label)]
        return (min(nums) if nums else 0), label

    single_matches = re.findall(r"([+-]?\$\s*[\d,]+(?:\.\d+)?)", norm)
    if single_matches:
        best_val = 0
        best_lbl = ""
        for raw_lbl in single_matches:
            clean_lbl = raw_lbl.replace(" ", "")
            num_str = re.sub(r"[^0-9.]", "", clean_lbl)
            val = int(float(num_str)) if num_str else 0
            if val > 200 and val > best_val:
                best_val = val
                best_lbl = clean_lbl
        if best_val > 0:
            return best_val, best_lbl

    return 0, ""

def parse_pct_float(pct_str):
    if not pct_str:
        return 0.0
    m = re.search(r"([\d.]+)", str(pct_str))
    return float(m.group(1)) if m else 0.0

def load_sec_cik_and_name_maps():
    cik_map = {}
    name_map = {}
    try:
        r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS, timeout=20)
        if r.status_code == 200:
            for _, entry in r.json().items():
                cik_int = entry.get("cik_str")
                sym = str(entry.get("ticker", "")).upper().strip()
                title = str(entry.get("title", "")).upper().strip()
                if cik_int is not None and sym and "." not in sym and "-" not in sym:
                    cik_padded = str(cik_int).zfill(10)
                    cik_map[cik_padded] = sym
                    clean_title = re.sub(r"[^A-Z0-9 ]", "", title).strip()
                    if clean_title and sym not in NON_TICKERS:
                        name_map[clean_title] = sym
                        first_two = " ".join(clean_title.split()[:2])
                        if len(first_two) >= 6 and first_two not in name_map:
                            name_map[first_two] = sym
    except Exception as e:
        print(f"[SEC CIK Map] Error: {e}")
    return cik_map, name_map

def resolve_ticker_meta(ticker):
    clean = ticker.strip().upper().replace("^", "")
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={clean}&quotesCount=5&newsCount=0"
    try:
        r = requests.get(url, headers=HEADERS, timeout=5)
        if r.status_code == 200:
            for q in r.json().get("quotes", []):
                sym = q.get("symbol", "").upper().strip()
                if sym == clean and q.get("quoteType") in ["EQUITY", "ETF"]:
                    name = q.get("longname") or q.get("shortname") or clean
                    sector = f"{q.get('sector') or q.get('typeDisp', 'Equity')} ({q.get('exchange', 'US')})"
                    return {"valid": True, "Ticker": clean, "Name": name, "Sector": sector}
    except Exception:
        pass
    return {"valid": False, "Ticker": clean, "Name": clean, "Sector": "US Equity"}

def fetch_yahoo_price_series(ticker, start_date_str):
    clean = ticker.strip().upper().replace("^", "")
    start_dt = parse_date_safe(start_date_str) or datetime.datetime.now(datetime.timezone.utc)
    p1 = int((start_dt - datetime.timedelta(days=2)).timestamp())
    p2 = int((datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)).timestamp())

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{clean}?period1={p1}&period2={p2}&interval=1d"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return None, []
        res = r.json().get("chart", {}).get("result", [])
        if not res:
            return None, []

        meta = res[0].get("meta", {})
        live_price = meta.get("regularMarketPrice")
        timestamps = res[0].get("timestamp", [])
        closes = res[0].get("indicators", {}).get("quote", [{}])[0].get("close", [])

        series = []
        entry_date_only = start_date_str[:10]
        for ts, c_val in zip(timestamps, closes):
            if c_val is None:
                continue
            d_str = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
            if d_str >= entry_date_only:
                series.append({"date": d_str, "close": round(float(c_val), 2)})

        today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        if live_price is not None:
            live_rounded = round(float(live_price), 2)
            if series and series[-1]["date"] == today_str:
                series[-1]["close"] = live_rounded
            else:
                series.append({"date": today_str, "close": live_rounded})
            return live_rounded, series

        if series:
            return series[-1]["close"], series
    except Exception as e:
        print(f"[Price Series {clean}] Error: {e}")
    return None, []

# ==============================================================================
# PILLAR 1: CONGRESSIONAL PTRs (HOUSE CLERK ZIP + SENATE eFD WITH RETRY)
# ==============================================================================
def scrape_house_clerk_ptrs():
    raw_entries = {}
    current_year = datetime.datetime.now(datetime.timezone.utc).year
    zip_url = f"https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{current_year}FD.zip"

    try:
        r = requests.get(zip_url, headers=HEADERS, timeout=25)
        if r.status_code != 200:
            return raw_entries

        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            xml_names = [n for n in zf.namelist() if n.endswith(".xml")]
            if not xml_names:
                return raw_entries
            xml_bytes = zf.read(xml_names[0])

        root = ET.fromstring(xml_bytes)
        recent_ptrs = []
        for member in root.findall("Member"):
            filing_type = (member.findtext("FilingType") or "").strip().upper()
            if filing_type != "P":
                continue
            filing_date = (member.findtext("FilingDate") or "").strip()
            if not within_window(filing_date):
                continue
            doc_id = (member.findtext("DocID") or "").strip()
            first = (member.findtext("First") or "").strip()
            last = (member.findtext("Last") or "").strip()
            dt = parse_date_safe(filing_date)
            if doc_id and dt:
                recent_ptrs.append((dt, f"{first} {last}".strip(), doc_id, filing_date))

        recent_ptrs.sort(key=lambda x: x[0], reverse=True)
        for _, rep_name, doc_id, f_date in recent_ptrs[:140]:
            pdf_url = f"https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{current_year}/{doc_id}.pdf"
            try:
                pr = requests.get(pdf_url, headers=HEADERS, timeout=10)
                if pr.status_code != 200:
                    continue
                reader = PdfReader(io.BytesIO(pr.content))
                lines = []
                for page in reader.pages:
                    lines.extend((page.extract_text() or "").splitlines())

                for idx, line in enumerate(lines):
                    ticker_matches = re.findall(r"\(([A-Z]{1,5})\)", line)
                    if not ticker_matches:
                        continue
                    window_text = " ".join(lines[max(0, idx - 1):min(len(lines), idx + 8)])
                    upper_win = window_text.upper()

                    min_val, amount_label = parse_dollar_min(window_text)
                    if min_val < TRUMP_CONGRESS_MIN:
                        continue

                    is_buy = bool(re.search(r"(?:\bP\b|\bPURCHASE\b)", upper_win))
                    is_sell = bool(re.search(r"(?:\bS\b|\bSALE\b|\bS\s*\(PARTIAL\))", upper_win))
                    if not is_buy and not is_sell:
                        continue

                    direction = "BUY" if is_buy and not is_sell else "SELL"
                    for sym in ticker_matches:
                        if sym in NON_TICKERS or len(sym) < 2:
                            continue
                        raw_entries.setdefault(sym, []).append({
                            "chamber": "House",
                            "politician": rep_name,
                            "direction": direction,
                            "amount": amount_label,
                            "min_val": min_val,
                            "date": f_date,
                            "doc_id": doc_id
                        })
            except Exception:
                continue
    except Exception as e:
        print(f"[House Clerk] Error: {e}")

    return raw_entries

def scrape_senate_efd_ptrs():
    raw_entries = {}
    home_url = "https://efdsearch.senate.gov/search/home/"
    search_url = "https://efdsearch.senate.gov/search/"
    data_url = "https://efdsearch.senate.gov/search/report/data/"

    for attempt in range(2):
        try:
            session = requests.Session()
            session.headers.update(HEADERS)
            r1 = session.get(home_url, timeout=12)
            if r1.status_code != 200:
                time.sleep(1.5)
                continue
            soup = BeautifulSoup(r1.text, "lxml")
            csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
            if not csrf_input:
                time.sleep(1.5)
                continue
            csrf_token = csrf_input.get("value", "")

            session.post(
                home_url,
                data={"prohibition_agreement": "1", "csrfmiddlewaretoken": csrf_token},
                headers={"Referer": home_url},
                timeout=12
            )
            csrf_cookie = session.cookies.get("csrftoken", csrf_token)
            start_str = cutoff_date().strftime("%m/%d/%Y 00:00:00")
            end_str = datetime.datetime.now(datetime.timezone.utc).strftime("%m/%d/%Y 23:59:59")

            payload = {
                "draw": "1",
                "start": "0",
                "length": "80",
                "report_types": "[11]",
                "filer_types": "[]",
                "submitted_start_date": start_str,
                "submitted_end_date": end_str,
                "candidate_state": "",
                "senator_state": "",
                "office_id": "",
                "first_name": "",
                "last_name": ""
            }
            r2 = session.post(
                data_url,
                data=payload,
                headers={
                    "Referer": search_url,
                    "X-CSRFToken": csrf_cookie,
                    "X-Requested-With": "XMLHttpRequest"
                },
                timeout=15
            )
            if r2.status_code != 200:
                time.sleep(1.5)
                continue

            rows = r2.json().get("data", [])
            for row in rows[:60]:
                if len(row) < 5:
                    continue
                sen_name = f"{BeautifulSoup(row[0], 'lxml').get_text(strip=True)} {BeautifulSoup(row[1], 'lxml').get_text(strip=True)}".strip()
                link_tag = BeautifulSoup(row[3], "lxml").find("a")
                f_date = BeautifulSoup(row[4], "lxml").get_text(strip=True)
                if not link_tag or not within_window(f_date):
                    continue

                href = link_tag.get("href", "")
                if "/ptr/" not in href:
                    continue
                report_url = f"https://efdsearch.senate.gov{href}" if href.startswith("/") else href
                try:
                    rr = session.get(report_url, timeout=10)
                    if rr.status_code != 200:
                        continue
                    rsoup = BeautifulSoup(rr.text, "lxml")
                    table = rsoup.find("table")
                    if not table:
                        continue
                    for tr in table.find_all("tr")[1:]:
                        cols = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
                        if len(cols) < 8:
                            continue
                        raw_ticker = cols[3].strip().upper()
                        tx_type = cols[6].strip().upper()
                        amount_col = cols[7].strip()

                        min_val, amount_label = parse_dollar_min(amount_col)
                        if min_val < TRUMP_CONGRESS_MIN:
                            continue

                        if not raw_ticker or raw_ticker in ("--", "N/A") or len(raw_ticker) > 5 or not raw_ticker.isalpha():
                            continue
                        if raw_ticker in NON_TICKERS:
                            continue
                        if "PURCHASE" in tx_type:
                            direction = "BUY"
                        elif "SALE" in tx_type:
                            direction = "SELL"
                        else:
                            continue
                        raw_entries.setdefault(raw_ticker, []).append({
                            "chamber": "Senate",
                            "politician": sen_name,
                            "direction": direction,
                            "amount": amount_label,
                            "min_val": min_val,
                            "date": f_date,
                            "doc_id": href.split("/")[-2] if "/" in href else "eFD"
                        })
                except Exception:
                    continue
            break
        except Exception as e:
            print(f"[Senate eFD Attempt {attempt+1}] Error: {e}")
            time.sleep(1.5)

    return raw_entries

def compile_congress_tier(combined_entries, min_dollars, label_tag):
    results = {}
    for sym, entries in combined_entries.items():
        qualified = [e for e in entries if e["min_val"] >= min_dollars]
        if not qualified:
            continue
        buys = [e for e in qualified if e["direction"] == "BUY"]
        sells = [e for e in qualified if e["direction"] == "SELL"]
        if not buys and not sells:
            continue

        if len(buys) >= len(sells):
            direction = "BUY"
            chosen = buys
            action_word = "Purchase"
        else:
            direction = "SELL"
            chosen = sells
            action_word = "Sale"

        chosen.sort(key=lambda x: x["min_val"], reverse=True)
        member_notes = list(dict.fromkeys(
            f"{e['politician']} ({e['chamber']}: {e['amount']})" for e in chosen
        ))
        latest_date = chosen[0]["date"]
        latest_doc = chosen[0]["doc_id"]

        results[sym] = {
            "signal": direction,
            "detail": f"[Threshold: {label_tag} STOCK Act Bracket] {len(chosen)} {action_word}(s) in last {LOOKBACK_DAYS}d: {', '.join(member_notes[:3])} (Latest: {latest_date}).",
            "proof": f"Official House/Senate PTR ({label_tag}) | DocID: {latest_doc}"
        }
    return results

def scrape_congressional_ptrs():
    house_sigs = scrape_house_clerk_ptrs()
    senate_sigs = scrape_senate_efd_ptrs()

    combined = {}
    for src in (house_sigs, senate_sigs):
        for sym, entries in src.items():
            combined.setdefault(sym, []).extend(entries)

    market_congress = compile_congress_tier(combined, MKT_CONGRESS_MIN, ">= $50,001")
    trump_congress = compile_congress_tier(combined, TRUMP_CONGRESS_MIN, ">= $15,001")
    return market_congress, trump_congress, len(house_sigs), len(senate_sigs)

# ==============================================================================
# PILLAR 2: PERSISTENT 45-DAY INSIDER LEDGER + SEC EDGAR FORM 4 XML + OPENINSIDER
# ==============================================================================
def load_insider_cache():
    if os.path.exists(INSIDER_CACHE_OUT):
        try:
            with open(INSIDER_CACHE_OUT, "r") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}

def save_insider_cache(cache_dict):
    try:
        with open(INSIDER_CACHE_OUT, "w") as f:
            json.dump(cache_dict, f, indent=2)
    except Exception as e:
        print(f"[Insider Cache Save] Error: {e}")

def parse_form4_xml_bytes(xml_bytes, fallback_date, accession_key, cache_dict):
    """Parses raw SEC Form 4 XML (namespace-stripped) and records >= $50K P/S trades into persistent 45-day cache."""
    try:
        root = strip_xml_namespaces(ET.fromstring(xml_bytes))
    except Exception:
        return 0

    sym = (root.findtext(".//issuerTradingSymbol") or "").strip().upper()
    if not sym or not sym.isalpha() or len(sym) > 5 or sym in NON_TICKERS:
        return 0

    owner_name = (root.findtext(".//rptOwnerName") or "Insider").strip()
    officer_title = (root.findtext(".//officerTitle") or "").strip()
    is_director = (root.findtext(".//isDirector") or "").strip() in ("1", "true", "True")
    role_label = officer_title if officer_title else ("Director" if is_director else "10% Owner")

    period_date = (root.findtext(".//periodOfReport") or fallback_date or "").strip()[:10]
    f_date = fallback_date[:10] if fallback_date else period_date
    if not within_window(f_date):
        return 0

    added = 0
    for idx, tx in enumerate(root.findall(".//nonDerivativeTransaction")):
        tx_code = (tx.findtext(".//transactionCoding/transactionCode") or "").strip().upper()
        if tx_code not in ("P", "S"):
            continue
        shares_str = tx.findtext(".//transactionAmounts/transactionShares/value") or "0"
        price_str = tx.findtext(".//transactionAmounts/transactionPricePerShare/value") or "0"
        try:
            total_val = float(shares_str) * float(price_str)
        except Exception:
            total_val = 0.0

        if total_val < TRUMP_INSIDER_MIN:
            continue

        tx_date = (tx.findtext(".//transactionDate/value") or f_date).strip()[:10]
        direction = "BUY" if tx_code == "P" else "SELL"
        dedup_id = f"{accession_key}_{idx}"

        sym_list = cache_dict.setdefault(sym, [])
        if not any(existing.get("id") == dedup_id for existing in sym_list):
            sym_list.append({
                "id": dedup_id,
                "direction": direction,
                "owner": owner_name,
                "role": role_label,
                "value": round(total_val, 2),
                "date": f_date,
                "tx_date": tx_date,
                "source": "SEC Form 4"
            })
            added += 1
    return added

def ingest_sec_form4_stream(cache_dict):
    """
    Fetches up to 240 recent Issuer Form 4 filings directly from SEC EDGAR Atom feed,
    extracting CIK & accession number directly from the link/id to download XML in 1 hop.
    """
    parsed_trades = 0
    for start_offset in (0, 100):
        rss_url = (
            f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&CIK=&type=4"
            f"&company=&dateb=&owner=only&start={start_offset}&count=100&output=atom"
        )
        try:
            r = requests.get(rss_url, headers=SEC_HEADERS, timeout=20)
            if r.status_code != 200:
                break
            soup = BeautifulSoup(r.content, "xml")
            entries = soup.find_all("entry")
            if not entries:
                break

            for entry in entries:
                title = entry.find("title").get_text(strip=True) if entry.find("title") else ""
                updated = entry.find("updated").get_text(strip=True) if entry.find("updated") else ""
                if "(Issuer)" not in title or not within_window(updated):
                    continue

                link_el = entry.find("link")
                href = link_el.get("href", "") if link_el else ""
                # Extract CIK and Accession Number directly from SEC index URL:
                # e.g. https://www.sec.gov/Archives/edgar/data/123456/000123456726000123/0001234567-26-000123-index.htm
                m = re.search(r"/Archives/edgar/data/(\d+)/(\d+)/([\d-]+)-index\.htm", href)
                if not m:
                    continue
                cik_int, acc_nodash, acc_dashed = m.group(1), m.group(2), m.group(3)

                # Skip if we already processed this exact accession number on an earlier 30-min run
                if any(
                    any(t.get("id", "").startswith(acc_dashed) for t in trades)
                    for trades in cache_dict.values()
                ):
                    continue

                dir_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/index.json"
                try:
                    dr = requests.get(dir_url, headers=SEC_HEADERS, timeout=10)
                    time.sleep(0.11)
                    if dr.status_code != 200:
                        continue
                    items = dr.json().get("directory", {}).get("item", [])
                    xml_name = None
                    for it in items:
                        fn = it.get("name", "")
                        if fn.endswith(".xml") and "xsl" not in fn.lower():
                            xml_name = fn
                            break
                    if not xml_name:
                        continue

                    xr = requests.get(
                        f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{xml_name}",
                        headers=SEC_HEADERS,
                        timeout=10
                    )
                    time.sleep(0.11)
                    if xr.status_code == 200:
                        parsed_trades += parse_form4_xml_bytes(xr.content, updated[:10], acc_dashed, cache_dict)
                except Exception:
                    continue
        except Exception as e:
            print(f"[SEC Form 4 Stream offset={start_offset}] Error: {e}")
            break

    return parsed_trades

def backfill_sec_daily_form4_index(cache_dict):
    """
    If insider_cache.json has sparse coverage (< 25 tickers), scans the most recent SEC EDGAR
    daily master form.idx files so the 45-day insider database populates immediately.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    checked_days = 0
    for day_back in range(0, 10):
        if checked_days >= 3:
            break
        dt = now - datetime.timedelta(days=day_back)
        if dt.weekday() >= 5:
            continue
        qtr = (dt.month - 1) // 3 + 1
        ymd = dt.strftime("%Y%m%d")
        f_date_str = dt.strftime("%Y-%m-%d")
        idx_url = f"https://www.sec.gov/Archives/edgar/daily-index/{dt.year}/QTR{qtr}/form.{ymd}.idx"
        try:
            r = requests.get(idx_url, headers=SEC_HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            checked_days += 1
            form4_paths = []
            for line in r.text.splitlines():
                if line.startswith("4 ") or line.startswith("4\t"):
                    m_path = re.search(r"(edgar/data/\d+/[\d-]+\.txt)", line)
                    if m_path:
                        form4_paths.append(m_path.group(1))

            # Sample evenly across the day's Form 4 filings (up to 90 per trading day)
            step = max(1, len(form4_paths) // 90)
            for rel_path in form4_paths[::step][:90]:
                acc_m = re.search(r"/([\d-]+)\.txt$", rel_path)
                acc_dashed = acc_m.group(1) if acc_m else rel_path
                if any(any(t.get("id", "").startswith(acc_dashed) for t in trades) for trades in cache_dict.values()):
                    continue
                try:
                    tr = requests.get(f"https://www.sec.gov/Archives/{rel_path}", headers=SEC_HEADERS, timeout=10)
                    time.sleep(0.11)
                    if tr.status_code != 200:
                        continue
                    xml_match = re.search(r"(<ownershipDocument[\s\S]*?</ownershipDocument>)", tr.text)
                    if xml_match:
                        parse_form4_xml_bytes(xml_match.group(1).encode("utf-8"), f_date_str, acc_dashed, cache_dict)
                except Exception:
                    continue
        except Exception:
            continue

def map_openinsider_headers(table):
    header_row = table.find("tr")
    col_map = {}
    if header_row:
        for idx, th in enumerate(header_row.find_all(["th", "td"])):
            h_txt = re.sub(r"\s+", " ", th.get_text(" ", strip=True)).upper()
            if "FILING" in h_txt:
                col_map["filing"] = idx
            elif "TICKER" in h_txt:
                col_map["ticker"] = idx
            elif "INSIDER NAME" in h_txt:
                col_map["insider_name"] = idx
            elif "TITLE" in h_txt:
                col_map["title"] = idx
            elif "INSIDERS" in h_txt:
                col_map["insiders_cnt"] = idx
            elif "TRADE TYPE" in h_txt:
                col_map["trade_type"] = idx
            elif "OWN" in h_txt and ("Δ" in h_txt or "D" in h_txt or "%" in h_txt or "CHG" in h_txt):
                col_map["delta_own"] = idx
            elif "VALUE" in h_txt:
                col_map["value"] = idx
    return col_map

def ingest_openinsider_into_cache(cache_dict):
    oi_session = requests.Session()
    oi_session.headers.update(HEADERS)
    oi_session.headers["Referer"] = "https://openinsider.com/"

    endpoints = [
        ("BUY", "https://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=45&fdr=&td=0&tdr=&fdlyl=&fdlyh=&daysago=&xp=1&vl=50&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&grp=0&nfl=&nfh=&nil=&nih=&nol=&noh=&v2l=&v2h=&oc2l=&oc2h=&sortcol=0&cnt=120&page=1"),
        ("SELL", "https://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=45&fdr=&td=0&tdr=&fdlyl=&fdlyh=&daysago=&xs=1&vl=50&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&grp=0&nfl=&nfh=&nil=&nih=&nol=&noh=&v2l=&v2h=&oc2l=&oc2h=&sortcol=0&cnt=120&page=1")
    ]

    for direction, url in endpoints:
        try:
            r = oi_session.get(url, timeout=15)
            if r.status_code != 200:
                time.sleep(1.5)
                continue
            soup = BeautifulSoup(r.text, "lxml")
            table = soup.find("table", {"class": "tinytable"})
            if not table:
                time.sleep(1.5)
                continue

            cmap = map_openinsider_headers(table)
            for tr in table.find_all("tr")[1:]:
                cols = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
                if len(cols) < 10:
                    continue
                filing_date = cols[cmap.get("filing", 1)].split()[0]
                if not within_window(filing_date):
                    continue
                sym = cols[cmap.get("ticker", 3)].strip().upper()
                if not sym or not sym.isalpha() or len(sym) > 5 or sym in NON_TICKERS:
                    continue

                insider_name = cols[cmap.get("insider_name", 5)].strip()
                insider_title = cols[cmap.get("title", 6)].strip()
                val_idx = cmap.get("value", len(cols) - 1)
                value_str = cols[val_idx].strip() if val_idx < len(cols) else ""
                if "$" not in value_str:
                    for c_txt in reversed(cols):
                        if "$" in c_txt and ("+" in c_txt or "-" in c_txt or "," in c_txt):
                            value_str = c_txt.strip()
                            break

                min_val, _ = parse_dollar_min(value_str)
                if min_val < TRUMP_INSIDER_MIN:
                    continue

                dedup_id = f"OI_{sym}_{filing_date}_{insider_name}_{direction}_{min_val}"
                sym_list = cache_dict.setdefault(sym, [])
                if not any(existing.get("id") == dedup_id for existing in sym_list):
                    sym_list.append({
                        "id": dedup_id,
                        "direction": direction,
                        "owner": insider_name,
                        "role": insider_title or "Executive",
                        "value": float(min_val),
                        "date": filing_date,
                        "tx_date": filing_date,
                        "source": "OpenInsider / Form 4"
                    })
        except Exception as e:
            print(f"[OpenInsider {direction}] Error: {e}")
        time.sleep(1.5)

def scrape_openinsider():
    """
    Maintains a persistent 45-day insider ledger (insider_cache.json) fed by both
    SEC EDGAR Form 4 XMLs and OpenInsider so Pillar 2 NEVER resets to neutral between sweeps.
    """
    cache_dict = load_insider_cache()

    # 1. Prune trades older than LOOKBACK_DAYS (45 days)
    pruned_cache = {}
    for sym, trades in cache_dict.items():
        valid_trades = [t for t in trades if within_window(t.get("date", ""))]
        if valid_trades:
            pruned_cache[sym] = valid_trades
    cache_dict = pruned_cache

    # 2. Ingest fresh filings from OpenInsider + SEC EDGAR real-time Form 4 Atom feed
    ingest_openinsider_into_cache(cache_dict)
    new_sec_trades = ingest_sec_form4_stream(cache_dict)

    # 3. Backfill from SEC daily master index if cache has fewer than 25 active tickers
    if len(cache_dict) < 25:
        backfill_sec_daily_form4_index(cache_dict)

    save_insider_cache(cache_dict)

    # 4. Compile Market Radar (>= $100K cluster or >= $250K executive block) & Trump Radar (>= $50K)
    market_results = {}
    trump_results = {}

    for sym, trades in cache_dict.items():
        buys = [t for t in trades if t["direction"] == "BUY"]
        sells = [t for t in trades if t["direction"] == "SELL"]
        if not buys and not sells:
            continue

        chosen = buys if len(buys) >= len(sells) else sells
        direction = chosen[0]["direction"]
        total_dollars = sum(float(t["value"]) for t in chosen)
        unique_owners = list(dict.fromkeys(f"{t['owner']} ({t['role']})" for t in chosen))
        latest_dt = max(t["date"] for t in chosen)
        action_lbl = "P - Purchase" if direction == "BUY" else "S - Sale"

        # Trump Radar: >= $50,000 single or cluster open-market Form 4
        if total_dollars >= TRUMP_INSIDER_MIN:
            trump_results[sym] = {
                "signal": direction,
                "detail": f"[Threshold: >= $50K C-Suite Form 4] {', '.join(unique_owners[:2])} executed {action_lbl} totaling ${total_dollars:,.0f} (Filed {latest_dt}).",
                "proof": f"SEC Form 4 / Insider Ledger (>= $50K) | Filing: {latest_dt}"
            }

        # Market Radar: >= $100K multi-insider cluster (2+ insiders) OR >= $250K single executive block
        if (len(unique_owners) >= 2 and total_dollars >= MKT_INSIDER_CLUSTER_MIN) or total_dollars >= 250000:
            grp_tag = f"{len(unique_owners)} insiders" if len(unique_owners) >= 2 else unique_owners[0]
            market_results[sym] = {
                "signal": direction,
                "detail": f"[Threshold: >= $100K Insider Commitment] SEC Form 4 ({grp_tag}): {action_lbl} totaling ${total_dollars:,.0f} (Filed {latest_dt}).",
                "proof": f"SEC Form 4 / Insider Ledger (>= $100K) | Filing: {latest_dt}"
            }

    return market_results, trump_results, len(cache_dict), new_sec_trades

# ==============================================================================
# PILLAR 3: INSTITUTIONAL WHALES (SEC 13D/13G + DATAROMA + DIRECT SEC 13F-HR XML)
# ==============================================================================
def scrape_sec_direct_13f_fallback(name_map, market_results, trump_results):
    superinvestor_ciks = [
        ("0001067983", "Berkshire Hathaway (Warren Buffett)"),
        ("0001336528", "Pershing Square (Bill Ackman)"),
        ("0001061768", "Baupost Group (Seth Klarman)"),
        ("0001656456", "Appaloosa Management (David Tepper)"),
        ("0001536411", "Duquesne Family Office (Stanley Druckenmiller)"),
        ("0001649339", "Scion Asset Management (Michael Burry)"),
        ("0001135730", "Coatue Management (Philippe Laffont)"),
        ("0001079114", "Greenlight Capital (David Einhorn)"),
        ("0001647251", "TCI Fund Management (Chris Hohn)"),
        ("0001603466", "Viking Global Investors (Andreas Halvorsen)")
    ]

    matched_13f = 0
    for cik_padded, mgr_label in superinvestor_ciks:
        try:
            sub_url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
            r = requests.get(sub_url, headers=SEC_HEADERS, timeout=15)
            time.sleep(0.15)
            if r.status_code != 200:
                continue

            recent = r.json().get("filings", {}).get("recent", {})
            forms = recent.get("form", [])
            dates = recent.get("filingDate", [])
            acc_nums = recent.get("accessionNumber", [])

            target_acc = None
            target_date = None
            for f_code, f_date, acc in zip(forms[:20], dates[:20], acc_nums[:20]):
                if f_code in ("13F-HR", "13F-HR/A") and within_window(f_date):
                    target_acc = acc
                    target_date = f_date
                    break

            if not target_acc:
                continue

            cik_int_str = str(int(cik_padded))
            acc_no_dash = target_acc.replace("-", "")
            idx_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int_str}/{acc_no_dash}/index.json"
            ir = requests.get(idx_url, headers=SEC_HEADERS, timeout=12)
            time.sleep(0.15)
            if ir.status_code != 200:
                continue

            items = ir.json().get("directory", {}).get("item", [])
            info_xml = None
            for it in items:
                fname = it.get("name", "")
                if fname.endswith(".xml") and "primary" not in fname.lower():
                    info_xml = fname
                    break

            if not info_xml:
                continue

            xml_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int_str}/{acc_no_dash}/{info_xml}"
            xr = requests.get(xml_url, headers=SEC_HEADERS, timeout=15)
            time.sleep(0.15)
            if xr.status_code != 200:
                continue

            root = strip_xml_namespaces(ET.fromstring(xr.content))

            holdings = []
            total_aum_dollars = 0
            for info in root.findall(".//infoTable"):
                issuer = (info.findtext("nameOfIssuer") or "").upper().strip()
                val_raw = float(info.findtext("value") or 0)
                holdings.append((issuer, val_raw))
                total_aum_dollars += val_raw

            if total_aum_dollars <= 0:
                continue
            scale = 1000.0 if total_aum_dollars < 50_000_000 else 1.0
            total_aum_dollars *= scale

            for issuer, raw_v in holdings:
                dollars = raw_v * scale
                pct_port = (dollars / total_aum_dollars) * 100.0
                if dollars < TRUMP_WHALE_13F_MIN and pct_port < TRUMP_WHALE_PCT_MIN:
                    continue

                clean_iss = re.sub(r"[^A-Z0-9 ]", "", issuer).strip()
                sym = name_map.get(clean_iss) or name_map.get(" ".join(clean_iss.split()[:2]))
                if not sym or sym in NON_TICKERS:
                    continue

                matched_13f += 1
                if (dollars >= MKT_WHALE_13F_MIN or pct_port >= MKT_WHALE_PCT_MIN) and sym not in market_results:
                    market_results[sym] = {
                        "signal": "BUY",
                        "detail": f"[Threshold: >= $10M or >= 1.0% Portfolio] {mgr_label} reported ${dollars:,.0f} stake ({pct_port:.2f}% of portfolio) on Form 13F-HR (Filed {target_date}).",
                        "proof": f"SEC EDGAR Form 13F-HR XML (>= $10M or 1%+) | CIK {cik_padded}"
                    }

                if (dollars >= TRUMP_WHALE_13F_MIN or pct_port >= TRUMP_WHALE_PCT_MIN) and sym not in trump_results:
                    trump_results[sym] = {
                        "signal": "BUY",
                        "detail": f"[Threshold: >= $2M or >= 0.5% Portfolio] {mgr_label} reported ${dollars:,.0f} stake ({pct_port:.2f}% of portfolio) on Form 13F-HR (Filed {target_date}).",
                        "proof": f"SEC EDGAR Form 13F-HR XML (>= $2M or 0.5%+) | CIK {cik_padded}"
                    }
        except Exception as e:
            print(f"[SEC 13F Direct {cik_padded}] Error: {e}")

    return matched_13f

def scrape_whales():
    market_results = {}
    trump_results = {}

    cik_ticker_map, name_ticker_map = load_sec_cik_and_name_maps()
    time.sleep(0.25)

    for form_type in ("SCHEDULE 13D", "SCHEDULE 13G"):
        rss_url = (
            f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&CIK=&type="
            f"{requests.utils.quote(form_type)}&company=&dateb=&owner=include&start=0&count=100&output=atom"
        )
        try:
            r = requests.get(rss_url, headers=SEC_HEADERS, timeout=25)
            if r.status_code != 200:
                time.sleep(0.25)
                continue
            soup = BeautifulSoup(r.content, "xml")
            for entry in soup.find_all("entry"):
                title = entry.find("title").get_text(strip=True) if entry.find("title") else ""
                updated = entry.find("updated").get_text(strip=True) if entry.find("updated") else ""
                if "(Subject)" not in title or not within_window(updated):
                    continue
                comp_match = re.search(r"-\s*(.+?)\s*\((\d{7,10})\)\s*\(Subject\)", title)
                if not comp_match:
                    continue
                comp_name = comp_match.group(1).strip()
                subject_cik = comp_match.group(2).zfill(10)
                sym = cik_ticker_map.get(subject_cik)
                if sym and sym not in NON_TICKERS:
                    record = {
                        "signal": "BUY",
                        "detail": f"[Threshold: 5%+ Beneficial Ownership Stake] Real-Time {form_type} disclosed for {comp_name} ({updated[:10]}).",
                        "proof": f"SEC EDGAR {form_type} (5%+ Stake) | CIK {subject_cik}"
                    }
                    if sym not in market_results:
                        market_results[sym] = record
                    if sym not in trump_results:
                        trump_results[sym] = record
        except Exception as e:
            print(f"[SEC {form_type}] Error: {e}")
        time.sleep(0.25)

    top_managers = [
        ("BRK", "Berkshire Hathaway (Warren Buffett)"),
        ("psc", "Pershing Square (Bill Ackman)"),
        ("BAUPOST", "Baupost Group (Seth Klarman)"),
        ("AM", "Appaloosa Management (David Tepper)"),
        ("DUQ", "Duquesne Family Office (Stanley Druckenmiller)"),
        ("SAM", "Scion Asset Management (Michael Burry)"),
        ("COAT", "Coatue Management (Philippe Laffont)"),
        ("GLRE", "Greenlight Capital (David Einhorn)"),
        ("TCI", "TCI Fund Management (Chris Hohn)"),
        ("VIK", "Viking Global Investors (Andreas Halvorsen)")
    ]
    dr_headers = dict(HEADERS)
    dr_headers["Referer"] = "https://www.dataroma.com/m/home.php"

    for mgr_code, mgr_label in top_managers:
        try:
            url = f"https://www.dataroma.com/m/holdings.php?m={mgr_code}"
            r = requests.get(url, headers=dr_headers, timeout=15)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            table = soup.find("table", {"id": "grid"})
            if not table:
                continue
            for tr in table.find_all("tr")[1:]:
                cols = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
                if len(cols) < 6:
                    continue
                sym = None
                for a_tag in tr.find_all("a", href=True):
                    m_href = re.search(r"sym=([A-Za-z]{1,5})\b", a_tag["href"])
                    if m_href:
                        sym = m_href.group(1).upper()
                        break
                if not sym or sym in NON_TICKERS:
                    continue

                pct_portfolio_str = cols[2].strip()
                pct_val = parse_pct_float(pct_portfolio_str)
                activity_text = cols[3].strip()
                upper_act = activity_text.upper()
                if any(k in upper_act for k in ["BUY", "ADD"]):
                    direction = "BUY"
                elif any(k in upper_act for k in ["SELL", "REDUCE"]):
                    direction = "SELL"
                else:
                    continue

                dollar_val = 0
                dollar_label = ""
                for c_txt in cols[4:]:
                    if "$" in c_txt:
                        dv, dl = parse_dollar_min(c_txt)
                        if dv > dollar_val:
                            dollar_val = dv
                            dollar_label = dl

                dollar_part = f" | Position Value: {dollar_label}" if dollar_label else ""

                if (dollar_val >= MKT_WHALE_13F_MIN or pct_val >= MKT_WHALE_PCT_MIN) and sym not in market_results:
                    market_results[sym] = {
                        "signal": direction,
                        "detail": f"[Threshold: >= $10M or >= 1.0% Portfolio] {mgr_label} executed '{activity_text}' ({pct_portfolio_str}% of portfolio{dollar_part}).",
                        "proof": f"Dataroma / SEC Form 13F-HR (>= $10M or 1%+) | {mgr_code}"
                    }

                if (dollar_val >= TRUMP_WHALE_13F_MIN or pct_val >= TRUMP_WHALE_PCT_MIN) and sym not in trump_results:
                    trump_results[sym] = {
                        "signal": direction,
                        "detail": f"[Threshold: >= $2M or >= 0.5% Portfolio] {mgr_label} executed '{activity_text}' ({pct_portfolio_str}% of portfolio{dollar_part}).",
                        "proof": f"Dataroma / SEC Form 13F-HR (>= $2M or 0.5%+) | {mgr_code}"
                    }
        except Exception:
            continue

    sec_13f_cnt = scrape_sec_direct_13f_fallback(name_ticker_map, market_results, trump_results)
    return market_results, trump_results, sec_13f_cnt

# ==============================================================================
# TRIPLE SIGNAL PERSISTENT DAILY PRICE TRACKER & ROUND-TRIP DETECTOR
# ==============================================================================
def load_triple_history():
    if os.path.exists(TRIPLE_HISTORY_OUT):
        try:
            with open(TRIPLE_HISTORY_OUT, "r") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}

def update_triple_signal_history(universe, trump_universe, history, old_universe, old_trump_universe):
    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    old_scores = {}
    for item in old_trump_universe + old_universe:
        sym = item["Ticker"]
        sc = item.get("NetScore", 0)
        if sym not in old_scores or abs(sc) > abs(old_scores[sym]):
            old_scores[sym] = sc

    current_triples = {}
    for item in trump_universe + universe:
        sym = item["Ticker"]
        score = item.get("NetScore", 0)
        if score == 3:
            current_triples[sym] = {
                "direction": "TRIPLE BUY",
                "score": 3,
                "name": item.get("Name", sym),
                "sector": item.get("Sector", "US Equity"),
                "item": item
            }
        elif score == -3:
            current_triples[sym] = {
                "direction": "TRIPLE SELL",
                "score": -3,
                "name": item.get("Name", sym),
                "sector": item.get("Sector", "US Equity"),
                "item": item
            }

    completed_round_trips = []
    newly_opened_triples = []

    for sym, info in current_triples.items():
        new_dir = info["direction"]
        new_score = info["score"]
        existing = history.get(sym)
        prev_live_score = old_scores.get(sym, 0)

        if not existing or existing.get("direction") != new_dir:
            live_px, series = fetch_yahoo_price_series(sym, today_str)
            if live_px is not None:
                if existing and existing.get("direction") and existing.get("direction") != new_dir:
                    prev_dir = existing["direction"]
                    prev_entry_px = float(existing.get("entry_price", live_px))
                    prev_entry_date = existing.get("entry_date", today_str)
                    start_dt = parse_date_safe(prev_entry_date) or datetime.datetime.now(datetime.timezone.utc)
                    days_held = max(0, (datetime.datetime.now(datetime.timezone.utc) - start_dt).days)
                    dollar_move = round(live_px - prev_entry_px, 2)
                    raw_pct = round(((live_px - prev_entry_px) / prev_entry_px) * 100, 2) if prev_entry_px > 0 else 0.0
                    round_trip_ret = raw_pct if prev_dir == "TRIPLE BUY" else round(-raw_pct, 2)

                    closed_summary = {
                        "ticker": sym,
                        "name": info["name"],
                        "closed_direction": prev_dir,
                        "opened_direction": new_dir,
                        "entry_date": prev_entry_date,
                        "exit_date": today_str,
                        "days_held": days_held,
                        "entry_price": prev_entry_px,
                        "exit_price": live_px,
                        "dollar_move": dollar_move,
                        "raw_pct": raw_pct,
                        "round_trip_return_pct": round_trip_ret,
                        "item": info["item"]
                    }
                    completed_round_trips.append(closed_summary)
                else:
                    closed_summary = None
                    if prev_live_score != new_score:
                        newly_opened_triples.append({
                            "ticker": sym,
                            "name": info["name"],
                            "direction": new_dir,
                            "entry_price": live_px,
                            "item": info["item"]
                        })

                history[sym] = {
                    "ticker": sym,
                    "name": info["name"],
                    "sector": info["sector"],
                    "direction": new_dir,
                    "entry_date": today_str,
                    "entry_timestamp": now_iso,
                    "entry_price": live_px,
                    "current_price": live_px,
                    "price_change_dollar": 0.0,
                    "price_change_pct": 0.0,
                    "signal_return_pct": 0.0,
                    "days_tracked": 0,
                    "daily_series": series if series else [{"date": today_str, "close": live_px}],
                    "closed_previous": closed_summary
                }

    for sym, tracker in list(history.items()):
        entry_date = tracker["entry_date"]
        entry_price = float(tracker["entry_price"])
        live_px, series = fetch_yahoo_price_series(sym, entry_date)
        if live_px is None:
            continue

        if series:
            if series[0]["date"] == entry_date:
                series[0]["close"] = round(entry_price, 2)
            tracker["daily_series"] = series

        diff_dollar = round(live_px - entry_price, 2)
        raw_pct = round(((live_px - entry_price) / entry_price) * 100, 2) if entry_price > 0 else 0.0
        sig_return = raw_pct if tracker["direction"] == "TRIPLE BUY" else round(-raw_pct, 2)

        start_dt = parse_date_safe(entry_date) or datetime.datetime.now(datetime.timezone.utc)
        days_elapsed = max(0, (datetime.datetime.now(datetime.timezone.utc) - start_dt).days)

        tracker["current_price"] = live_px
        tracker["price_change_dollar"] = diff_dollar
        tracker["price_change_pct"] = raw_pct
        tracker["signal_return_pct"] = sig_return
        tracker["days_tracked"] = days_elapsed
        tracker["last_updated"] = now_iso

    return history, newly_opened_triples, completed_round_trips

# ==============================================================================
# PILLAR 4: TRUMP ENTITY & POLICY CONFLUENCE RADAR
# ==============================================================================
def build_trump_universe(trump_congress, trump_insiders, trump_whales):
    core_trump_watchlist = [
        ("DJT", "Trump Media & Technology Group Corp.", "Communication Services (NASDAQ)",
         "Parent company of Truth Social, Truth+, and Truth.Fi; primary public equity tied to The Donald J. Trump Revocable Trust."),
        ("PLTR", "Palantir Technologies Inc.", "Technology / Defense AI (NASDAQ)",
         "Federal defense and intelligence AI software contractor aligned with Pentagon modernization and border enforcement."),
        ("COIN", "Coinbase Global, Inc.", "Financials / Digital Assets (NASDAQ)",
         "Largest US regulated crypto exchange positioned for federal digital asset market structure and SEC regulatory clarity."),
        ("MSTR", "Strategy (MicroStrategy Incorporated)", "Technology / Bitcoin Treasury (NASDAQ)",
         "Enterprise software and leveraged corporate Bitcoin treasury vehicle sensitive to US Strategic Bitcoin Reserve policy."),
        ("HOOD", "Robinhood Markets, Inc.", "Financials / Retail & Crypto Brokerage (NASDAQ)",
         "Retail equities and digital asset trading platform sensitive to SEC crypto enforcement policy and retail capital flows."),
        ("GEO", "The GEO Group, Inc.", "Industrials / Federal Corrections (NYSE)",
         "Private detention and ICE electronic monitoring contractor directly exposed to federal border enforcement budgets."),
        ("CXW", "CoreCivic, Inc.", "Real Estate / Federal Facilities (NYSE)",
         "Government-contracted correctional and immigration processing facility operator."),
        ("LMT", "Lockheed Martin Corporation", "Industrials / Aerospace & Defense (NYSE)",
         "Prime US defense contractor across F-35, missile defense, and space systems."),
        ("RTX", "RTX Corporation", "Industrials / Aerospace & Defense (NYSE)",
         "Missile defense, radar, and propulsion contractor heavily exposed to Pentagon procurement budgets."),
        ("NOC", "Northrop Grumman Corporation", "Industrials / Aerospace & Defense (NYSE)",
         "Strategic bomber, autonomous systems, and space defense prime contractor."),
        ("XOM", "Exxon Mobil Corporation", "Energy / Oil & Gas (NYSE)",
         "Integrated US energy producer exposed to federal LNG export approvals and domestic drilling deregulation."),
        ("CVX", "Chevron Corporation", "Energy / Oil & Gas (NYSE)",
         "Global oil and gas major sensitive to federal offshore leasing and domestic energy permitting."),
        ("ET", "Energy Transfer LP", "Energy / Midstream Pipelines (NYSE)",
         "Major US natural gas and NGL pipeline operator directly benefiting from federal LNG and pipeline permitting."),
        ("TSLA", "Tesla, Inc.", "Consumer Cyclical / AI & Autonomy (NASDAQ)",
         "EV, energy storage, and autonomous robotics leader exposed to federal AV deregulation and tariff policy."),
        ("RKLB", "Rocket Lab USA, Inc.", "Industrials / Space & Defense Launch (NASDAQ)",
         "Commercial and national security launch provider aligned with Space Force and defense satellite procurement."),
        ("INTC", "Intel Corporation", "Technology / US Semiconductor Foundry (NASDAQ)",
         "Domestic semiconductor manufacturing anchor tied to US reshoring tariffs and federal foundry incentives."),
        ("AVGO", "Broadcom Inc.", "Technology / AI Semiconductors (NASDAQ)",
         "Custom AI accelerator and networking silicon giant aligned with domestic AI infrastructure buildouts."),
        ("NVDA", "NVIDIA Corporation", "Technology / AI Compute & Export Policy (NASDAQ)",
         "Dominant AI GPU supplier directly affected by federal AI export controls and sovereign AI infrastructure deals.")
    ]

    djt_sec_note = "[Threshold: Direct Trust Filing] Monitoring SEC EDGAR CIK 0001849635 for Revocable Trust Form 4 & Schedule 13D amendments."
    djt_sec_sig = "NEUTRAL"
    try:
        r = requests.get("https://data.sec.gov/submissions/CIK0001849635.json", headers=SEC_HEADERS, timeout=15)
        if r.status_code == 200:
            recent = r.json().get("filings", {}).get("recent", {})
            forms = recent.get("form", [])
            dates = recent.get("filingDate", [])
            for f_code, f_date in zip(forms[:15], dates[:15]):
                if f_code in ("4", "SCHEDULE 13D", "SCHEDULE 13D/A", "SC 13D", "SC 13D/A") and within_window(f_date):
                    djt_sec_note = f"[Threshold: Direct Trust Filing] Live SEC Form {f_code} filed on {f_date} under CIK 0001849635."
                    djt_sec_sig = "BUY" if "13D" in f_code else "NEUTRAL"
                    break
    except Exception:
        pass

    output = []
    seen_syms = set()

    for sym, name, sector, desc in core_trump_watchlist:
        seen_syms.add(sym)
        p1 = trump_congress.get(sym, {"signal": "NEUTRAL", "detail": "[Threshold: >= $15,001 Bracket] No OGE 278-T or Congressional STOCK Act filing in last 45d.", "proof": "OGE / STOCK Act (>= $15,001)"})
        p2 = trump_insiders.get(sym, {"signal": "NEUTRAL", "detail": "[Threshold: >= $50,000 Form 4] No C-suite open-market insider trade in last 45d.", "proof": "SEC EDGAR Form 4 (>= $50,000)"})
        p3 = trump_whales.get(sym, {"signal": "NEUTRAL", "detail": "[Threshold: >= $2M / 0.5% 13F or 5%+ 13D/13G] No institutional overweight shift in last 45d.", "proof": "SEC 13F / 13D Stream"})

        if sym == "DJT" and djt_sec_sig != "NEUTRAL":
            p2 = {"signal": djt_sec_sig, "detail": djt_sec_note, "proof": "SEC EDGAR CIK 0001849635"}
        elif sym == "DJT":
            p2["detail"] = djt_sec_note

        score_map = {"BUY": 1, "SELL": -1, "NEUTRAL": 0}
        net_score = score_map[p1["signal"]] + score_map[p2["signal"]] + score_map[p3["signal"]]
        status = (
            "Triple Buy Greenlight" if net_score == 3 else
            "Triple Sell Greenlight" if net_score == -3 else
            "Distribution Warning" if net_score < 0 else
            "Accumulation Watch" if net_score > 0 else
            "Neutral Hold"
        )

        output.append({
            "Ticker": sym,
            "Name": name,
            "Ticker_Name": f"{sym} - {name}",
            "Sector": sector,
            "Description": desc,
            "OGE_Desk": p1["signal"],
            "OGE_Detail": p1["detail"],
            "OGE_Proof": p1["proof"],
            "Trust_Form4": p2["signal"],
            "Trust_Detail": p2["detail"],
            "Trust_Proof": p2["proof"],
            "Affiliated_Whales": p3["signal"],
            "Whale_Detail": p3["detail"],
            "Whale_Proof": p3["proof"],
            "NetScore": net_score,
            "Status": status
        })

    extra_candidates = []
    all_trump_syms = (set(trump_congress.keys()) | set(trump_insiders.keys()) | set(trump_whales.keys())) - seen_syms
    score_map = {"BUY": 1, "SELL": -1, "NEUTRAL": 0}
    for sym in all_trump_syms:
        p1 = trump_congress.get(sym, {"signal": "NEUTRAL", "detail": "[Threshold: >= $15,001 Bracket] No OGE 278-T / STOCK Act filing in last 45d.", "proof": "OGE / STOCK Act (>= $15,001)"})
        p2 = trump_insiders.get(sym, {"signal": "NEUTRAL", "detail": "[Threshold: >= $50,000 Form 4] No C-suite trade in last 45d.", "proof": "SEC Form 4 (>= $50,000)"})
        p3 = trump_whales.get(sym, {"signal": "NEUTRAL", "detail": "[Threshold: >= $2M / 0.5% 13F or 5%+ 13D/13G] No institutional shift in last 45d.", "proof": "SEC 13F / 13D Stream"})
        net_score = score_map[p1["signal"]] + score_map[p2["signal"]] + score_map[p3["signal"]]
        active_cnt = sum(1 for s in (p1["signal"], p2["signal"], p3["signal"]) if s != "NEUTRAL")
        if active_cnt >= 2 and abs(net_score) >= 2:
            extra_candidates.append((abs(net_score), sym, p1, p2, p3, net_score))

    extra_candidates.sort(key=lambda x: x[0], reverse=True)
    for _, sym, p1, p2, p3, net_score in extra_candidates[:12]:
        meta = resolve_ticker_meta(sym)
        if not meta["valid"]:
            continue
        status = (
            "Triple Buy Greenlight" if net_score == 3 else
            "Triple Sell Greenlight" if net_score == -3 else
            "Distribution Warning" if net_score < 0 else
            "Accumulation Watch" if net_score > 0 else
            "Neutral Hold"
        )
        output.append({
            "Ticker": sym,
            "Name": meta["Name"],
            "Ticker_Name": f"{sym} - {meta['Name']}",
            "Sector": meta["Sector"],
            "Description": f"Dynamic high-conviction equity ({meta['Sector']}) triggered under calibrated policy/entity thresholds (>= $15,001 Gov / >= $50,000 Insider / >= $2M or 5%+ Whale).",
            "OGE_Desk": p1["signal"],
            "OGE_Detail": p1["detail"],
            "OGE_Proof": p1["proof"],
            "Trust_Form4": p2["signal"],
            "Trust_Detail": p2["detail"],
            "Trust_Proof": p2["proof"],
            "Affiliated_Whales": p3["signal"],
            "Whale_Detail": p3["detail"],
            "Whale_Proof": p3["proof"],
            "NetScore": net_score,
            "Status": status
        })

    output.sort(key=lambda x: (abs(x["NetScore"]), 1 if x["OGE_Desk"] != "NEUTRAL" or x["Trust_Form4"] != "NEUTRAL" or x["Affiliated_Whales"] != "NEUTRAL" else 0), reverse=True)
    return output

# ==============================================================================
# MASTER UNIVERSE BUILDER, HEALTH WATCHDOG & TELEGRAM DISPATCHER
# ==============================================================================
def build_master_universe():
    mkt_congress, trump_congress, house_cnt, senate_cnt = scrape_congressional_ptrs()
    mkt_insiders, trump_insiders, insider_tickers_cnt, new_sec_trades = scrape_openinsider()
    mkt_whales, trump_whales, sec_13f_cnt = scrape_whales()

    health_metrics = {
        "pillar_1_congress": len(mkt_congress) + len(trump_congress),
        "pillar_2_insiders": len(mkt_insiders) + len(trump_insiders),
        "pillar_3_whales": len(mkt_whales) + len(trump_whales),
        "details": f"House:{house_cnt} | Senate:{senate_cnt} | InsiderLedger:{insider_tickers_cnt} (+{new_sec_trades} new) | 13F:{sec_13f_cnt}"
    }
    print(f"[HEALTH CHECK] {health_metrics}")

    all_tickers = set(mkt_congress.keys()) | set(mkt_insiders.keys()) | set(mkt_whales.keys())
    score_map = {"BUY": 1, "SELL": -1, "NEUTRAL": 0}

    candidates = []
    for sym in all_tickers:
        p1 = mkt_congress.get(sym, {"signal": "NEUTRAL", "detail": f"[Threshold: >= $50,001 Bracket] No House/Senate STOCK Act PTR filed in last {LOOKBACK_DAYS}d.", "proof": "Official House/Senate PTR (>= $50,001)"})
        p2 = mkt_insiders.get(sym, {"signal": "NEUTRAL", "detail": f"[Threshold: >= $100K Insider Commitment] No qualifying SEC Form 4 cluster/block in last {LOOKBACK_DAYS}d.", "proof": "SEC Form 4 / Insider Ledger (>= $100K)"})
        p3 = mkt_whales.get(sym, {"signal": "NEUTRAL", "detail": f"[Threshold: >= $10M / 1.0% 13F or 5%+ 13D/13G] No institutional overweight in last {LOOKBACK_DAYS}d.", "proof": "SEC 13D-13G / 13F-HR"})

        net_score = score_map[p1["signal"]] + score_map[p2["signal"]] + score_map[p3["signal"]]
        active_pillars = sum(1 for s in (p1["signal"], p2["signal"], p3["signal"]) if s != "NEUTRAL")
        candidates.append((abs(net_score), active_pillars, sym, p1, p2, p3, net_score))

    candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
    universe = []

    for _, _, sym, p1, p2, p3, net_score in candidates[:80]:
        meta = resolve_ticker_meta(sym)
        if not meta["valid"]:
            continue
        status = (
            "Triple Buy Greenlight" if net_score == 3 else
            "Triple Sell Greenlight" if net_score == -3 else
            "Distribution Warning" if net_score < 0 else
            "Accumulation Watch" if net_score > 0 else
            "Neutral Hold"
        )
        universe.append({
            "Ticker": sym,
            "Name": meta["Name"],
            "Ticker_Name": f"{sym} - {meta['Name']}",
            "Sector": meta["Sector"],
            "Description": f"Publicly traded equity ({meta['Sector']}) passing calibrated conviction thresholds (>= $50,001 Congress / >= $100K Insider / >= $10M or 5%+ Whale).",
            "Quiver": p1["signal"],
            "Quiver_Detail": p1["detail"],
            "Quiver_Proof": p1["proof"],
            "OpenInsider": p2["signal"],
            "OpenInsider_Detail": p2["detail"],
            "OpenInsider_Proof": p2["proof"],
            "WhaleWisdom": p3["signal"],
            "Whale_Detail": p3["detail"],
            "WhaleWisdom_Proof": p3["proof"],
            "NetScore": net_score,
            "Status": status
        })

    trump_universe = build_trump_universe(trump_congress, trump_insiders, trump_whales)
    return universe, trump_universe, health_metrics

def format_pillar_lines(item):
    p1 = item.get("Quiver_Detail") or item.get("OGE_Detail", "")
    p2 = item.get("OpenInsider_Detail") or item.get("Trust_Detail", "")
    p3 = item.get("Whale_Detail", "")
    return f"• Congress/Gov: {p1}\n• Insiders/Trust: {p2}\n• Whales: {p3}"

def send_telegram_alerts(newly_opened_triples, completed_round_trips, health_warnings):
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return

    sections = []

    for rt in completed_round_trips:
        sym = rt["ticker"]
        ret_pct = rt["round_trip_return_pct"]
        outcome_icon = "✅" if ret_pct >= 0 else "❌"
        sign_dlr = "+" if rt["dollar_move"] >= 0 else ""
        sign_ret = "+" if ret_pct >= 0 else ""
        new_badge = "🟢 TRIPLE BUY (+3)" if rt["opened_direction"] == "TRIPLE BUY" else "🔴 TRIPLE SELL (-3)"

        sections.append(
            f"🏁 *FULL ROUND-TRIP COMPLETED: {sym}* ({rt['name']})\n"
            f"• Closed Leg: *{rt['closed_direction']}* ({rt['entry_date']} → {rt['exit_date']}, {rt['days_held']}d held)\n"
            f"• Entry Price: *${rt['entry_price']:,.2f}* | Closeout Price: *${rt['exit_price']:,.2f}* ({sign_dlr}${rt['dollar_move']:,.2f})\n"
            f"• {outcome_icon} Round-Trip Strategy Return: *{sign_ret}{ret_pct:.2f}%*\n"
            f"• Reversal Initiated: *{new_badge}* (Daily chart tracker reset to ${rt['exit_price']:,.2f})\n"
            f"{format_pillar_lines(rt['item'])}"
        )

    for op in newly_opened_triples:
        sym = op["ticker"]
        is_buy = op["direction"] == "TRIPLE BUY"
        header = f"🟢 *TRIPLE BUY GREENLIGHT (+3): {sym}*" if is_buy else f"🔴 *TRIPLE SELL GREENLIGHT (-3): {sym}*"
        sections.append(
            f"{header} ({op['name']}) | Entry Price: *${op['entry_price']:,.2f}*\n"
            f"{format_pillar_lines(op['item'])}"
        )

    for hw in health_warnings:
        sections.append(f"⚠️ *Radar Health Watchdog:* {hw}")

    if sections:
        msg = "📡 *Market Confluence Radar Alert*\n\n" + "\n\n".join(sections)
        try:
            requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
                timeout=10
            )
        except Exception as e:
            print(f"[Telegram] Send error: {e}")

def main():
    old_universe, old_trump_universe = [], []
    if os.path.exists(CONFLUENCE_OUT):
        try:
            with open(CONFLUENCE_OUT, "r") as f:
                old_universe = json.load(f)
        except Exception:
            pass
    if os.path.exists(TRUMP_OUT):
        try:
            with open(TRUMP_OUT, "r") as f:
                old_trump_universe = json.load(f)
        except Exception:
            pass

    prev_health = {}
    if os.path.exists(HEALTH_STATE_OUT):
        try:
            with open(HEALTH_STATE_OUT, "r") as f:
                prev_health = json.load(f)
        except Exception:
            pass

    history = load_triple_history()
    new_universe, trump_universe, health_metrics = build_master_universe()

    health_warnings = []
    for p_key, label in [
        ("pillar_1_congress", "Pillar 1 (Congress)"),
        ("pillar_2_insiders", "Pillar 2 (Corporate Insiders)"),
        ("pillar_3_whales", "Pillar 3 (Institutional Whales)")
    ]:
        if health_metrics[p_key] == 0 and prev_health.get(p_key, -1) == 0 and not prev_health.get(f"{p_key}_alerted", False):
            health_warnings.append(f"{label} returned 0 signals on 2 consecutive sweeps ({health_metrics['details']}).")
            health_metrics[f"{p_key}_alerted"] = True
        elif health_metrics[p_key] > 0:
            health_metrics[f"{p_key}_alerted"] = False

    history, newly_opened_triples, completed_round_trips = update_triple_signal_history(
        new_universe, trump_universe, history, old_universe, old_trump_universe
    )
    send_telegram_alerts(newly_opened_triples, completed_round_trips, health_warnings)

    with open(CONFLUENCE_OUT, "w") as f:
        json.dump(new_universe, f, indent=2)
    with open(TRUMP_OUT, "w") as f:
        json.dump(trump_universe, f, indent=2)
    with open(TRIPLE_HISTORY_OUT, "w") as f:
        json.dump(history, f, indent=2)
    with open(HEALTH_STATE_OUT, "w") as f:
        json.dump(health_metrics, f, indent=2)

    print(
        f"Sync complete: {len(new_universe)} market tickers, {len(trump_universe)} Trump radar tickers, "
        f"{len(history)} active triple trackers."
    )

if __name__ == "__main__":
    main()
