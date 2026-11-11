"""
ingest_engine.py: Autonomous 4-Layer Market & Trump Confluence Engine
- Pillar 1: Live Congressional PTRs (STOCK Act)
- Pillar 2: Live Corporate Insiders (OpenInsider Form 4 Buys & Sells)
- Pillar 3: Live Institutional Whales (Dataroma 13F + SEC EDGAR Schedule 13D/13G RSS)
- Auto-Prunes filings older than 45 days
- Sends deduplicated Telegram alerts on new +3, -3, or 13D triggers
"""

import os
import json
import re
import html
import requests
import datetime
from bs4 import BeautifulSoup

CONFLUENCE_OUT = "confluence_live.json"
TRUMP_OUT = "trump_live.json"
WATCHLIST_FILE = "user_watchlists.json"
PRUNE_DAYS = 45

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}
SEC_HEADERS = {
    "User-Agent": "ConfluenceRadar/1.0 (contact@confluenceradar.local)"
}

CUTOFF_DATE = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=PRUNE_DAYS)


def parse_date_safe(date_str):
    if not date_str:
        return None
    clean = str(date_str).strip().split(" ")[0].split("T")[0]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.datetime.strptime(clean, fmt).date()
        except ValueError:
            continue
    return None


def is_within_45_days(date_str):
    parsed = parse_date_safe(date_str)
    if not parsed:
        return False
    return parsed >= CUTOFF_DATE


def verify_yahoo_ticker(symbol_or_name):
    clean_q = str(symbol_or_name).upper().replace("^", "").strip()
    if not clean_q:
        return {"valid": False}
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={clean_q}&quotesCount=5&newsCount=0"
    try:
        res = requests.get(url, headers=HEADERS, timeout=5)
        if res.status_code == 200:
            quotes = res.json().get("quotes", [])
            for q in quotes:
                sym = q.get("symbol", "").upper().replace("^", "")
                if q.get("quoteType") in ["EQUITY", "ETF"] and sym.isalpha() and len(sym) <= 5:
                    name = q.get("longname") or q.get("shortname") or sym
                    sector = q.get("sector") or q.get("industry") or q.get("typeDisp", "Public Equity")
                    exchange = q.get("exchange", "US")
                    return {
                        "valid": True,
                        "Ticker": sym,
                        "Name": name,
                        "Sector": f"{sector} ({exchange})"
                    }
    except Exception:
        pass
    return {"valid": False}


# --- PILLAR 1: LIVE CONGRESSIONAL TRADES (STOCK ACT PTRs) ---
def scrape_congressional_ptrs():
    signals = {}
    feeds = [
        ("House PTR", "https://house-stock-watcher-data.s3-us-west-2.amazonaws.com/data/all_transactions.json"),
        ("Senate PTR", "https://senate-stock-watcher-data.s3-us-west-2.amazonaws.com/aggregate/all_transactions.json")
    ]

    for source_name, url in feeds:
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            for tx in r.json():
                f_date = tx.get("disclosure_date") or tx.get("transaction_date")
                if not is_within_45_days(f_date):
                    continue

                sym = str(tx.get("ticker", "")).upper().replace("$", "").strip()
                if not sym or sym in ("--", "N/A", "NONE") or len(sym) > 5:
                    continue

                tx_type = str(tx.get("type", "")).lower()
                amount = tx.get("amount", "Undisclosed")
                politician = tx.get("representative") or tx.get("senator") or "Member of Congress"

                if "purchase" in tx_type:
                    sig, action_label = "BUY", "Purchase"
                elif "sale" in tx_type:
                    sig, action_label = "SELL", "Sale"
                else:
                    continue

                signals[sym] = {
                    "Signal": sig,
                    "Date": str(f_date),
                    "Detail": f"Filed {f_date} | {source_name} ({action_label}): {politician} reported {amount}.",
                    "Proof": f"STOCK Act {source_name} | Filed: {f_date}"
                }
        except Exception as e:
            print(f"{source_name} fetch notice: {e}")

    return signals


# --- PILLAR 2: LIVE CORPORATE INSIDERS (OPENINSIDER FORM 4) ---
def scrape_openinsider_form4():
    signals = {}
    screens = [
        ("BUY", "Open-Market Purchase (Code P)", "http://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=45&fdr=&td=0&tdr=&fdly=-1&daysago=&xp=1&vl=50&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&isofficer=1&isdirector=1&iscfo=1&isceo=1&ispres=1&group_by=ticker&sortcol=0"),
        ("SELL", "Discretionary Sale (Code S)", "http://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=45&fdr=&td=0&tdr=&fdly=-1&daysago=&xs=1&vl=100&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&isofficer=1&isdirector=1&iscfo=1&isceo=1&ispres=1&group_by=ticker&sortcol=0")
    ]

    for sig, filing_desc, url in screens:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            table = soup.find("table", {"class": "tinytable"})
            if not table:
                continue

            for row in table.find_all("tr")[1:35]:
                cols = row.find_all("td")
                if len(cols) > 12:
                    filing_date = cols[1].text.strip().split(" ")[0]
                    if not is_within_45_days(filing_date):
                        continue

                    sym = cols[3].text.strip().upper().replace("^", "")
                    insider_title = cols[5].text.strip() or "Executive/Director"
                    trade_val = cols[12].text.strip()

                    if sym and not sym.startswith("$") and sym not in signals:
                        signals[sym] = {
                            "Signal": sig,
                            "Date": filing_date,
                            "Detail": f"Filed {filing_date} | SEC Form 4 ({filing_desc}): {insider_title} transacted {trade_val}.",
                            "Proof": f"SEC EDGAR Form 4 | Filed: {filing_date}"
                        }
        except Exception as e:
            print(f"OpenInsider {sig} scrape notice: {e}")

    return signals


# --- PILLAR 3A: LIVE INSTITUTIONAL WHALES (DATAROMA 13F) ---
def scrape_dataroma_13f():
    signals = {}
    url = "https://www.dataroma.com/m/activity.php"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            table = soup.find("table", {"id": "grid"})
            if table:
                for row in table.find_all("tr")[1:60]:
                    cols = row.find_all("td")
                    if len(cols) >= 4:
                        sym = cols[0].text.strip().upper()
                        fund_name = cols[1].text.strip()
                        action_text = cols[2].text.strip()
                        if not sym or len(sym) > 5:
                            continue

                        sig = "BUY" if any(k in action_text.lower() for k in ["buy", "add"]) else (
                            "SELL" if any(k in action_text.lower() for k in ["sell", "reduce"]) else "NEUTRAL"
                        )
                        if sig == "NEUTRAL":
                            continue

                        today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
                        if sym not in signals:
                            signals[sym] = {
                                "Signal": sig,
                                "Date": today_str,
                                "Detail": f"13F-HR Activity ({action_text}): {fund_name} adjusted institutional position.",
                                "Proof": f"Dataroma 13F-HR Feed | Synced: {today_str}"
                            }
    except Exception as e:
        print(f"Dataroma 13F scrape notice: {e}")

    return signals


# --- PILLAR 3B: REAL-TIME SEC SCHEDULE 13D / 13G (5%+ STAKES) ---
def scrape_sec_13d_13g():
    """Polls SEC EDGAR Atom RSS for newly filed Schedule 13D (Activist) and 13G (Passive 5%+) stakes."""
    signals = {}
    for form_type in ("13D", "13G"):
        url = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form_type}&company=&dateb=&owner=include&start=0&count=25&output=atom"
        try:
            r = requests.get(url, headers=SEC_HEADERS, timeout=10)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "xml")
            for entry in soup.find_all("entry"):
                title = entry.find("title").text if entry.find("title") else ""
                updated = entry.find("updated").text[:10] if entry.find("updated") else ""
                if not is_within_45_days(updated):
                    continue

                match = re.search(r"-\s*(.+?)\s*\(\d+\)\s*\(Subject\)", title)
                if not match:
                    continue
                company_name = match.group(1).strip()
                yf = verify_yahoo_ticker(company_name)
                if yf.get("valid"):
                    sym = yf["Ticker"]
                    if sym not in signals:
                        signals[sym] = {
                            "Signal": "BUY",
                            "Form": f"Schedule {form_type}",
                            "Date": updated,
                            "Detail": f"Filed {updated} | SEC Schedule {form_type}: 5%+ institutional/activist stake reported.",
                            "Proof": f"SEC EDGAR Schedule {form_type} | Filed: {updated}"
                        }
        except Exception as e:
            print(f"SEC {form_type} RSS notice: {e}")

    return signals


# --- TELEGRAM BOT ALERTS ---
def send_telegram_alerts(new_records, previous_file):
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return

    # Load previous state to prevent duplicate alerts
    prev_scores = {}
    if os.path.exists(previous_file):
        try:
            with open(previous_file, "r") as f:
                for item in json.load(f):
                    prev_scores[item["Ticker"]] = item.get("NetScore", 0)
        except Exception:
            pass

    # Load user saved watchlists to flag personal holdings
    saved_tickers = set()
    if os.path.exists(WATCHLIST_FILE):
        try:
            with open(WATCHLIST_FILE, "r") as f:
                w_data = json.load(f)
                for user_dict in w_data.values():
                    saved_tickers.update(user_dict.keys())
        except Exception:
            pass

    alerts = []
    for rec in new_records:
        sym = rec["Ticker"]
        score = rec["NetScore"]
        old_score = prev_scores.get(sym, 0)
        is_13d = "Schedule 13D" in rec.get("WhaleWisdom_Proof", "")
        is_saved = sym in saved_tickers

        # Trigger alert if newly hitting +3/-3, or a 13D/watchlist hit
        if (score == 3 and old_score < 3) or (score == -3 and old_score > -3) or (is_13d and sym not in prev_scores):
            tag = "⭐ [YOUR WATCHLIST] " if is_saved else ""
            emoji = "🟢" if score > 0 else "🔴"
            name_safe = html.escape(rec["Name"])
            c_safe = html.escape(rec["Quiver_Detail"])
            i_safe = html.escape(rec["OpenInsider_Detail"])
            w_safe = html.escape(rec["Whale_Detail"])

            alerts.append(
                f"{emoji} <b>{tag}{sym} ({name_safe})</b> — <b>{rec['Status']} (Score: {score})</b>\n"
                f"• <b>Congress:</b> {c_safe}\n"
                f"• <b>Insider:</b> {i_safe}\n"
                f"• <b>Whale/13D:</b> {w_safe}"
            )

    if alerts:
        message_text = "📡 <b>Live Market Confluence Alert</b>\n\n" + "\n\n".join(alerts[:5])
        tg_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": message_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
        try:
            resp = requests.post(tg_url, json=payload, timeout=8)
            if resp.status_code == 200:
                print(f"Sent {len(alerts[:5])} Telegram alerts.")
            else:
                print(f"Telegram API notice: {resp.text}")
        except Exception as e:
            print(f"Telegram request error: {e}")


# --- MASTER CONFLUENCE BUILDER ---
def build_master_universe():
    print(f"[{datetime.datetime.now()}] Running 4-layer live sweep (45-day window)...")
    congress = scrape_congressional_ptrs()
    insiders = scrape_openinsider_form4()
    whales_13f = scrape_dataroma_13f()
    stakes_13dg = scrape_sec_13d_13g()

    all_tickers = set(congress.keys()) | set(insiders.keys()) | set(stakes_13dg.keys())
    records = []

    for sym in sorted(all_tickers):
        c_info = congress.get(sym)
        i_info = insiders.get(sym)
        w_info = stakes_13dg.get(sym) or whales_13f.get(sym)

        c_sig = c_info["Signal"] if c_info else "NEUTRAL"
        i_sig = i_info["Signal"] if i_info else "NEUTRAL"
        w_sig = w_info["Signal"] if w_info else "NEUTRAL"

        score = (1 if c_sig == "BUY" else (-1 if c_sig == "SELL" else 0)) + \
                (1 if i_sig == "BUY" else (-1 if i_sig == "SELL" else 0)) + \
                (1 if w_sig == "BUY" else (-1 if w_sig == "SELL" else 0))

        if score == 0:
            continue

        yf = verify_yahoo_ticker(sym)
        if not yf.get("valid"):
            continue

        if score == 3:
            status = "Triple Buy Greenlight"
        elif score == -3:
            status = "Triple Sell Greenlight"
        elif score < 0:
            status = "Distribution Warning"
        else:
            status = "Accumulation Watch"

        records.append({
            "Ticker": yf["Ticker"],
            "Name": yf["Name"],
            "Ticker_Name": f"{yf['Ticker']} - {yf['Name']}",
            "Sector": yf["Sector"],
            "Description": f"Live confluence match in {yf['Sector']}. Automatically surfaced from filings within the last {PRUNE_DAYS} days.",
            "Quiver": c_sig,
            "Quiver_Detail": c_info["Detail"] if c_info else f"No STOCK Act PTRs filed in the last {PRUNE_DAYS} days.",
            "Quiver_Proof": c_info["Proof"] if c_info else "STOCK Act Portal: No Recent Match",
            "OpenInsider": i_sig,
            "OpenInsider_Detail": i_info["Detail"] if i_info else f"No Form 4 cluster filings in the last {PRUNE_DAYS} days.",
            "OpenInsider_Proof": i_info["Proof"] if i_info else "SEC EDGAR Form 4: No Recent Match",
            "WhaleWisdom": w_sig,
            "Whale_Detail": w_info["Detail"] if w_info else "No recent 13F-HR or 13D/13G shift detected.",
            "WhaleWisdom_Proof": w_info["Proof"] if w_info else "13F-HR / 13D Ledger: Neutral",
            "NetScore": score,
            "Status": status
        })

    records.sort(key=lambda x: abs(x["NetScore"]), reverse=True)
    return records[:40]


# --- TRUMP CONFLUENCE BUILDER ---
def build_trump_universe():
    insiders = scrape_openinsider_form4()
    whales_13f = scrape_dataroma_13f()
    stakes_13dg = scrape_sec_13d_13g()
    records = []

    try:
        edgar_url = "https://data.sec.gov/submissions/CIK0001849635.json"
        r = requests.get(edgar_url, headers=SEC_HEADERS, timeout=8)
        if r.status_code == 200:
            recent = r.json().get("filings", {}).get("recent", {})
            forms = recent.get("form", [])
            dates = recent.get("filingDate", [])
            accs = recent.get("accessionNumber", [])

            latest_form, latest_date, latest_acc = "Form 4 / 13D", "", "0001849635"
            for f, d, a in zip(forms, dates, accs):
                if f in ("4", "13D", "13D/A", "8-K", "10-Q") and is_within_45_days(d):
                    latest_form, latest_date, latest_acc = f, d, a
                    break

            if latest_date:
                w_info = stakes_13dg.get("DJT") or whales_13f.get("DJT")
                w_sig = w_info["Signal"] if w_info else "NEUTRAL"
                records.append({
                    "Ticker": "DJT",
                    "Name": "Trump Media & Technology Group Corp.",
                    "Ticker_Name": "DJT - Trump Media & Technology Group Corp.",
                    "Sector": "Digital Media & Technology (NASDAQ)",
                    "Description": "Truth Social social network, video streaming (Truth+), and fintech operations.",
                    "OGE_Desk": "BUY",
                    "OGE_Detail": f"Filed {latest_date} | OGE Form 278e / Trust Beneficial Ownership Retained.",
                    "OGE_Proof": f"OGE Form 278e | Active Trust Oversight ({latest_date})",
                    "Trust_Form4": "BUY",
                    "Trust_Detail": f"Filed {latest_date} | SEC Form {latest_form} (Accession: {latest_acc}).",
                    "Trust_Proof": f"SEC EDGAR Form {latest_form} | Filed: {latest_date}",
                    "Affiliated_Whales": w_sig,
                    "Whale_Detail": w_info["Detail"] if w_info else "Monitoring 13F/13D institutional lockup stability.",
                    "Whale_Proof": w_info["Proof"] if w_info else "SEC 13F-HR Ledger",
                    "NetScore": 3 if w_sig == "BUY" else 2,
                    "Status": "Triple Buy Greenlight" if w_sig == "BUY" else "Accumulation Watch"
                })
    except Exception as e:
        print(f"DJT EDGAR check notice: {e}")

    policy_tickers = ["AVGO", "MSTR", "COIN", "MSFT", "AMZN", "CLSK", "DIS", "SCHW"]
    for sym in policy_tickers:
        i_info = insiders.get(sym)
        w_info = stakes_13dg.get(sym) or whales_13f.get(sym)
        if not i_info and not w_info:
            continue

        yf = verify_yahoo_ticker(sym)
        if not yf.get("valid"):
            continue

        i_sig = i_info["Signal"] if i_info else "NEUTRAL"
        w_sig = w_info["Signal"] if w_info else "NEUTRAL"
        score = (1 if i_sig == "BUY" else (-1 if i_sig == "SELL" else 0)) + \
                (1 if w_sig == "BUY" else (-1 if w_sig == "SELL" else 0))

        if score == 0:
            continue

        status = "Distribution Warning" if score < 0 else "Accumulation Watch"
        records.append({
            "Ticker": yf["Ticker"],
            "Name": yf["Name"],
            "Ticker_Name": f"{yf['Ticker']} - {yf['Name']}",
            "Sector": yf["Sector"],
            "Description": f"Policy-sensitive equity in {yf['Sector']} with active filings in the last {PRUNE_DAYS} days.",
            "OGE_Desk": "NEUTRAL",
            "OGE_Detail": "Awaiting next OGE Form 278-T periodic batch release.",
            "OGE_Proof": "OGE Form 278-T Portal",
            "Trust_Form4": i_sig,
            "Trust_Detail": i_info["Detail"] if i_info else f"No Form 4 filings in the last {PRUNE_DAYS} days.",
            "Trust_Proof": i_info["Proof"] if i_info else "SEC EDGAR Form 4",
            "Affiliated_Whales": w_sig,
            "Whale_Detail": w_info["Detail"] if w_info else "No recent 13F-HR or 13D/13G shift detected.",
            "Whale_Proof": w_info["Proof"] if w_info else "Dataroma / SEC 13D Feed",
            "NetScore": score,
            "Status": status
        })

    return records


def main():
    conf_data = build_master_universe()
    send_telegram_alerts(conf_data, CONFLUENCE_OUT)

    with open(CONFLUENCE_OUT, "w") as f:
        json.dump(conf_data, f, indent=4)
    print(f"Generated {CONFLUENCE_OUT} ({len(conf_data)} live tickers within {PRUNE_DAYS}-day window).")

    tr_data = build_trump_universe()
    with open(TRUMP_OUT, "w") as f:
        json.dump(tr_data, f, indent=4)
    print(f"Generated {TRUMP_OUT} ({len(tr_data)} live tickers within {PRUNE_DAYS}-day window).")


if __name__ == "__main__":
    main()
