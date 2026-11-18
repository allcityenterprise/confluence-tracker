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
LOOKBACK_DAYS = 45

# Calibrated High-Conviction Thresholds
MIN_CONGRESS_DOLLARS = 50001 # $50,001+ STOCK Act / OGE 278-T bracket floor
MIN_INSIDER_DOLLARS = 250000 # $250,000+ open-market executive cluster floor
MIN_WHALE_13F_DOLLARS = 10000000 # $10,000,000+ 13F position floor (or >= 1.0% portfolio weight)
MIN_WHALE_13F_PCT = 1.0 # 1.0%+ portfolio weight floor on 13F

NON_TICKERS = {
    "CEO", "CFO", "COO", "CTO", "EVP", "SVP", "VP", "SEC", "USA", "INC", "LLC",
    "LTD", "CORP", "PLC", "ETF", "USD", "BUY", "SELL", "NEW", "OLD", "ALL",
    "FOR", "THE", "AND", "PTR", "STOCK", "COMMON", "CLASS", "SHARES", "TRUST",
    "IRA", "ROTH", "JOINT", "SPOUSE", "CHILD", "ASSET", "TYPE", "DATE", "AMOUNT",
    "PARTIAL", "FULL", "SALE", "PURCHASE", "EXCHANGE", "DESCRIPTION", "OWNER",
    "FILING", "STATUS", "ID", "CAP", "GAINS", "DIVIDEND", "NONE", "YES", "NO",
    "BOND", "NOTE", "BILL", "TREASURY", "FUND", "INDEX", "SP", "NYSE", "NASDAQ",
    "ST", "OP", "OT", "DC", "JT", "HN", "US", "UK", "EU", "Q1", "Q2", "Q3", "Q4",
    "ADD", "REDUCE", "HOLD", "SOLD"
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

def parse_dollar_min(text):
    """
    Extracts minimum dollar value and display string from brackets/amounts like:
    '$50,001 - $100,000', 'Over $1,000,000', '+$1,250,000', '$45,200,000'.
    """
    if not text:
        return 0, ""

    range_match = re.search(
        r"(\$\s*[\d,]+(?:\.\d+)?\s*(?:-|to|–)\s*\$\s*[\d,]+(?:\.\d+)?|(?:Over|Greater than)\s*\$\s*[\d,]+(?:\.\d+)?)",
        text,
        re.IGNORECASE
    )
    if range_match:
        label = re.sub(r"\s+", " ", range_match.group(1)).strip()
        nums = [int(float(n.replace(",", ""))) for n in re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", label)]
        return (min(nums) if nums else 0), label

    single_match = re.search(r"([+-]?\$\s*[\d,]+(?:\.\d+)?)", text)
    if single_match:
        raw_lbl = single_match.group(1).replace(" ", "")
        num_str = re.sub(r"[^0-9.]", "", raw_lbl)
        val = int(float(num_str)) if num_str else 0
        return val, raw_lbl

    return 0, ""

def parse_pct_float(pct_str):
    if not pct_str:
        return 0.0
    m = re.search(r"([\d.]+)", str(pct_str))
    return float(m.group(1)) if m else 0.0

def load_sec_cik_ticker_map():
    """Fetches official SEC CIK -> Ticker mapping (~10,000+ US listed equities)."""
    cik_map = {}
    try:
        r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS, timeout=20)
        if r.status_code == 200:
            for _, entry in r.json().items():
                cik_int = entry.get("cik_str")
                sym = str(entry.get("ticker", "")).upper().strip()
                if cik_int is not None and sym and "." not in sym and "-" not in sym:
                    cik_padded = str(cik_int).zfill(10)
                    cik_map[cik_padded] = sym
    except Exception as e:
        print(f"[SEC CIK Map] Error: {e}")
    return cik_map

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

# ==============================================================================
# PILLAR 1: CONGRESSIONAL PTRs ($50,001+ CALIBRATED CONVICTION FLOOR)
# ==============================================================================
def scrape_house_clerk_ptrs():
    signals = {}
    current_year = datetime.datetime.now(datetime.timezone.utc).year
    zip_url = f"https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{current_year}FD.zip"

    try:
        r = requests.get(zip_url, headers=HEADERS, timeout=25)
        if r.status_code != 200:
            print(f"[House Clerk] HTTP {r.status_code} fetching {zip_url}")
            return signals

        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            xml_names = [n for n in zf.namelist() if n.endswith(".xml")]
            if not xml_names:
                return signals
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
        print(f"[House Clerk] Found {len(recent_ptrs)} PTRs in last {LOOKBACK_DAYS}d. Filtering for >= ${MIN_CONGRESS_DOLLARS:,}...")

        for _, rep_name, doc_id, f_date in recent_ptrs[:80]:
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
                    window_text = " ".join(lines[max(0, idx - 1):min(len(lines), idx + 4)])
                    upper_win = window_text.upper()

                    min_val, amount_label = parse_dollar_min(window_text)
                    if min_val < MIN_CONGRESS_DOLLARS:
                        continue

                    is_buy = bool(re.search(r"(?:\bP\b|\bPURCHASE\b)", upper_win))
                    is_sell = bool(re.search(r"(?:\bS\b|\bSALE\b|\bS\s*\(PARTIAL\))", upper_win))
                    if not is_buy and not is_sell:
                        continue

                    direction = "BUY" if is_buy and not is_sell else "SELL"
                    for sym in ticker_matches:
                        if sym in NON_TICKERS or len(sym) < 2:
                            continue
                        signals.setdefault(sym, []).append({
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

    return signals

def scrape_senate_efd_ptrs():
    signals = {}
    session = requests.Session()
    session.headers.update(HEADERS)
    home_url = "https://efdsearch.senate.gov/search/home/"
    search_url = "https://efdsearch.senate.gov/search/"
    data_url = "https://efdsearch.senate.gov/search/report/data/"

    try:
        r1 = session.get(home_url, timeout=12)
        if r1.status_code != 200:
            return signals
        soup = BeautifulSoup(r1.text, "lxml")
        csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
        if not csrf_input:
            return signals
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
            "length": "60",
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
            return signals

        rows = r2.json().get("data", [])
        print(f"[Senate eFD] Found {len(rows)} PTRs in last {LOOKBACK_DAYS}d.")

        for row in rows[:45]:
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
                    if min_val < MIN_CONGRESS_DOLLARS:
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
                    signals.setdefault(raw_ticker, []).append({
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
    except Exception as e:
        print(f"[Senate eFD] Error: {e}")

    return signals

def scrape_congressional_ptrs():
    house_sigs = scrape_house_clerk_ptrs()
    senate_sigs = scrape_senate_efd_ptrs()

    combined = {}
    for src in (house_sigs, senate_sigs):
        for sym, entries in src.items():
            combined.setdefault(sym, []).extend(entries)

    results = {}
    for sym, entries in combined.items():
        buys = [e for e in entries if e["direction"] == "BUY"]
        sells = [e for e in entries if e["direction"] == "SELL"]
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
            "detail": f"{len(chosen)} STOCK Act {action_word}(s) >= $50K in last {LOOKBACK_DAYS}d: {', '.join(member_notes[:3])} (Latest: {latest_date}).",
            "proof": f"Official House/Senate PTR (>= $50K) | DocID: {latest_doc}"
        }

    print(f"[Pillar 1 Summary] Congressional tickers >= $50K ({len(results)}): {list(results.keys())[:20]}")
    return results

# ==============================================================================
# PILLAR 2: CORPORATE INSIDERS ($250,000+ OPENINSIDER FORM 4 CLUSTERS)
# ==============================================================================
def scrape_openinsider():
    results = {}
    # vl=250 filters OpenInsider screener for >= $250,000 open-market cluster value
    endpoints = [
        ("BUY", "http://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=45&fdr=&td=0&tdr=&fdlyl=&fdlyh=&daysago=&xp=1&vl=250&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&grp=2&nfl=&nfh=&nil=&nih=&nol=&noh=&v2l=&v2h=&oc2l=&oc2h=&sortcol=0&cnt=80&page=1"),
        ("SELL", "http://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=45&fdr=&td=0&tdr=&fdlyl=&fdlyh=&daysago=&xs=1&vl=250&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&grp=2&nfl=&nfh=&nil=&nih=&nol=&noh=&v2l=&v2h=&oc2l=&oc2h=&sortcol=0&cnt=80&page=1")
    ]

    for direction, url in endpoints:
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            table = soup.find("table", {"class": "tinytable"})
            if not table:
                continue

            for tr in table.find_all("tr")[1:]:
                cols = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
                if len(cols) < 12:
                    continue
                filing_date = cols[1].split()[0]
                if not within_window(filing_date):
                    continue
                sym = cols[3].strip().upper()
                if not sym or not sym.isalpha() or len(sym) > 5 or sym in NON_TICKERS:
                    continue

                insiders_cnt = cols[6]
                trade_type = cols[7]
                delta_own = cols[10].strip() if len(cols) > 10 else ""
                value_str = cols[11].strip()

                min_val, _ = parse_dollar_min(value_str)
                if min_val < MIN_INSIDER_DOLLARS:
                    continue

                pct_note = f" ({delta_own} stake change)" if delta_own and "%" in delta_own else ""
                if sym not in results:
                    results[sym] = {
                        "signal": direction,
                        "detail": f"SEC Form 4 Cluster ({insiders_cnt} insiders): {trade_type} for {value_str}{pct_note} (Filed {filing_date}).",
                        "proof": f"OpenInsider / SEC Form 4 (>= $250K) | Filing: {filing_date}"
                    }
        except Exception as e:
            print(f"[OpenInsider {direction}] Error: {e}")

    print(f"[Pillar 2 Summary] Insider tickers >= $250K ({len(results)}): {list(results.keys())[:20]}")
    return results

# ==============================================================================
# PILLAR 3: INSTITUTIONAL WHALES (5%+ 13D/13G + $10M+ / 1%+ 13F DESKS)
# ==============================================================================
def scrape_whales():
    results = {}
    cik_ticker_map = load_sec_cik_ticker_map()
    print(f"[SEC CIK Map] Loaded {len(cik_ticker_map)} issuer CIK-to-ticker mappings.")
    time.sleep(0.25)

    # 3A. Real-Time SEC EDGAR Schedule 13D & Schedule 13G (5%+ Beneficial Ownership Stakes)
    for form_type in ("SCHEDULE 13D", "SCHEDULE 13G"):
        rss_url = (
            f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&CIK=&type="
            f"{requests.utils.quote(form_type)}&company=&dateb=&owner=include&start=0&count=100&output=atom"
        )
        try:
            r = requests.get(rss_url, headers=SEC_HEADERS, timeout=25)
            print(f"[SEC {form_type}] HTTP {r.status_code}")
            if r.status_code != 200:
                time.sleep(0.25)
                continue
            soup = BeautifulSoup(r.content, "xml")
            entries = soup.find_all("entry")
            matched_cnt = 0
            for entry in entries:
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
                if sym and sym not in results and sym not in NON_TICKERS:
                    matched_cnt += 1
                    results[sym] = {
                        "signal": "BUY",
                        "detail": f"Real-Time {form_type} (5%+ Institutional Ownership Stake) disclosed for {comp_name} ({updated[:10]}).",
                        "proof": f"SEC EDGAR {form_type} (5%+ Stake) | CIK {subject_cik}"
                    }
            print(f"[SEC {form_type}] Parsed {len(entries)} entries -> {matched_cnt} matched listed tickers.")
        except Exception as e:
            print(f"[SEC {form_type}] Error: {e}")
        time.sleep(0.25)

    # 3B. Superinvestor 13F Holdings ($10,000,000+ Position Value OR >= 1.0% Portfolio Weight)
    top_managers = [
        ("BRK", "Berkshire Hathaway (Warren Buffett)"),
        ("psc", "Pershing Square (Bill Ackman)"),
        ("BAUPOST", "Baupost Group (Seth Klarman)"),
        ("AM", "Appaloosa Management (David Tepper)"),
        ("DUQ", "Duquesne Family Office (Stanley Druckenmiller)"),
        ("SAM", "Scion Asset Management (Michael Burry)"),
        ("COAT", "Coatue Management (Philippe Laffont)"),
        ("GLRE", "Greenlight Capital (David Einhorn)")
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

                # Enforce calibrated institutional floor: >= $10M position value OR >= 1.0% portfolio weight
                if dollar_val < MIN_WHALE_13F_DOLLARS and pct_val < MIN_WHALE_13F_PCT:
                    continue

                dollar_part = f" | Position Value: {dollar_label}" if dollar_label else ""
                if sym not in results:
                    results[sym] = {
                        "signal": direction,
                        "detail": f"Superinvestor 13F Filing: {mgr_label} executed '{activity_text}' ({pct_portfolio_str}% of portfolio{dollar_part}).",
                        "proof": f"Dataroma / SEC Form 13F-HR (>= $10M or 1%+) | {mgr_code}"
                    }
        except Exception:
            continue

    print(f"[Pillar 3 Summary] Active Institutional tickers ({len(results)}): {list(results.keys())[:20]}")
    return results

# ==============================================================================
# PILLAR 4: TRUMP ENTITY & POLICY CONFLUENCE RADAR
# ==============================================================================
def build_trump_universe(congress_map, insider_map, whale_map):
    trump_watchlist = [
        ("DJT", "Trump Media & Technology Group Corp.", "Communication Services (NASDAQ)",
         "Parent company of Truth Social, Truth+, and Truth.Fi; primary public equity tied to The Donald J. Trump Revocable Trust."),
        ("PLTR", "Palantir Technologies Inc.", "Technology / Defense AI (NASDAQ)",
         "Federal defense and intelligence AI software contractor aligned with Pentagon modernization and border enforcement."),
        ("COIN", "Coinbase Global, Inc.", "Financials / Digital Assets (NASDAQ)",
         "Largest US regulated crypto exchange positioned for federal digital asset market structure and SEC regulatory clarity."),
        ("MSTR", "Strategy (MicroStrategy Incorporated)", "Technology / Bitcoin Treasury (NASDAQ)",
         "Enterprise software and leveraged corporate Bitcoin treasury vehicle sensitive to US Strategic Bitcoin Reserve policy."),
        ("GEO", "The GEO Group, Inc.", "Industrials / Federal Corrections (NYSE)",
         "Private detention and ICE electronic monitoring contractor directly exposed to federal border enforcement budgets."),
        ("CXW", "CoreCivic, Inc.", "Real Estate / Federal Facilities (NYSE)",
         "Government-contracted correctional and immigration processing facility operator."),
        ("LMT", "Lockheed Martin Corporation", "Industrials / Aerospace & Defense (NYSE)",
         "Prime US defense contractor across F-35, missile defense, and space systems."),
        ("XOM", "Exxon Mobil Corporation", "Energy / Oil & Gas (NYSE)",
         "Integrated US energy producer exposed to federal LNG export approvals and domestic drilling deregulation."),
        ("TSLA", "Tesla, Inc.", "Consumer Cyclical / AI & Autonomy (NASDAQ)",
         "EV, energy storage, and autonomous robotics leader exposed to federal AV deregulation and tariff policy.")
    ]

    djt_sec_note = "Monitoring SEC EDGAR CIK 0001849635 for Revocable Trust Form 4 & Schedule 13D amendments."
    djt_sec_sig = "NEUTRAL"
    try:
        r = requests.get("https://data.sec.gov/submissions/CIK0001849635.json", headers=SEC_HEADERS, timeout=15)
        if r.status_code == 200:
            recent = r.json().get("filings", {}).get("recent", {})
            forms = recent.get("form", [])
            dates = recent.get("filingDate", [])
            for f_code, f_date in zip(forms[:15], dates[:15]):
                if f_code in ("4", "SCHEDULE 13D", "SCHEDULE 13D/A", "SC 13D", "SC 13D/A") and within_window(f_date):
                    djt_sec_note = f"Live SEC Form {f_code} filed on {f_date} under CIK 0001849635."
                    djt_sec_sig = "BUY" if "13D" in f_code else "NEUTRAL"
                    break
    except Exception:
        pass

    output = []
    for sym, name, sector, desc in trump_watchlist:
        p1 = congress_map.get(sym, {"signal": "NEUTRAL", "detail": "No OGE 278-T or Congressional STOCK Act filing >= $50K in last 45d.", "proof": "OGE / STOCK Act (>= $50K)"})
        p2 = insider_map.get(sym, {"signal": "NEUTRAL", "detail": "No SEC Form 4 cluster filing >= $250K in last 45d.", "proof": "SEC EDGAR Form 4 (>= $250K)"})
        p3 = whale_map.get(sym, {"signal": "NEUTRAL", "detail": "No 13F (>= $10M / 1%+) or 5%+ 13D/13G shift in last 45d.", "proof": "SEC 13F / 13D Stream"})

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

    output.sort(key=lambda x: abs(x["NetScore"]), reverse=True)
    return output

# ==============================================================================
# MASTER UNIVERSE BUILDER & TELEGRAM DISPATCHER
# ==============================================================================
def build_master_universe():
    congress_map = scrape_congressional_ptrs()
    insider_map = scrape_openinsider()
    whale_map = scrape_whales()

    all_tickers = set(congress_map.keys()) | set(insider_map.keys()) | set(whale_map.keys())
    score_map = {"BUY": 1, "SELL": -1, "NEUTRAL": 0}

    candidates = []
    for sym in all_tickers:
        p1 = congress_map.get(sym, {"signal": "NEUTRAL", "detail": f"No House/Senate STOCK Act PTR >= $50K filed in last {LOOKBACK_DAYS}d.", "proof": "Official House/Senate PTR (>= $50K)"})
        p2 = insider_map.get(sym, {"signal": "NEUTRAL", "detail": f"No SEC Form 4 cluster transaction >= $250K in last {LOOKBACK_DAYS}d.", "proof": "OpenInsider / SEC Form 4 (>= $250K)"})
        p3 = whale_map.get(sym, {"signal": "NEUTRAL", "detail": f"No 13F (>= $10M / 1%+) or 5%+ 13D/13G overweight in last {LOOKBACK_DAYS}d.", "proof": "SEC 13D-13G / 13F-HR"})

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
            "Description": f"Publicly traded equity ({meta['Sector']}) passing calibrated conviction thresholds across regulatory, insider, or institutional disclosure streams.",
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

    trump_universe = build_trump_universe(congress_map, insider_map, whale_map)
    return universe, trump_universe

def send_telegram_alerts(new_universe, old_universe):
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return

    old_scores = {item["Ticker"]: item.get("NetScore", 0) for item in old_universe}
    alerts = []

    for item in new_universe:
        sym = item["Ticker"]
        score = item["NetScore"]
        prev_score = old_scores.get(sym, 0)

        if score == 3 and prev_score != 3:
            alerts.append(
                f"🟢 *TRIPLE BUY GREENLIGHT (+3): {sym}* ({item['Name']})\n"
                f"• Congress: {item['Quiver_Detail']}\n"
                f"• Insiders: {item['OpenInsider_Detail']}\n"
                f"• Whales: {item['Whale_Detail']}"
            )
        elif score == -3 and prev_score != -3:
            alerts.append(
                f"🔴 *TRIPLE SELL GREENLIGHT (-3): {sym}* ({item['Name']})\n"
                f"• Congress: {item['Quiver_Detail']}\n"
                f"• Insiders: {item['OpenInsider_Detail']}\n"
                f"• Whales: {item['Whale_Detail']}"
            )

    if alerts:
        msg = "📡 *Market Confluence Radar Alert*\n\n" + "\n\n".join(alerts)
        try:
            requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
                timeout=10
            )
        except Exception as e:
            print(f"[Telegram] Send error: {e}")

def main():
    old_universe = []
    if os.path.exists(CONFLUENCE_OUT):
        try:
            with open(CONFLUENCE_OUT, "r") as f:
                old_universe = json.load(f)
        except Exception:
            pass

    new_universe, trump_universe = build_master_universe()
    send_telegram_alerts(new_universe, old_universe)

    with open(CONFLUENCE_OUT, "w") as f:
        json.dump(new_universe, f, indent=2)
    with open(TRUMP_OUT, "w") as f:
        json.dump(trump_universe, f, indent=2)

    print(f"Sync complete: {len(new_universe)} market tickers, {len(trump_universe)} Trump radar tickers.")

if __name__ == "__main__":
    main()
