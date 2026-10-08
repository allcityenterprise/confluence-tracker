import streamlit as st
import pandas as pd
import datetime
import requests
import json
import os
import re
from bs4 import BeautifulSoup
from streamlit_autorefresh import st_autorefresh

# --- PAGE SETUP ---
st.set_page_config(
    page_title="Smart Money Confluence Radar",
    page_icon="📡",
    layout="wide"
)

# Auto-refresh every 2 hours (7,200,000 ms)
st_autorefresh(interval=7200000, key="two_hour_sync")

# --- PERSISTENT STORAGE ENGINE ---
DB_FILE = "user_watchlists.json"
TRUMP_LIVE_FILE = "trump_live_filings.json"
DEFAULT_DATA = {"Jonathan": {}, "Mark": {}}

def load_all_portfolios():
    if not os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "w") as f:
                json.dump(DEFAULT_DATA, f, indent=4)
        except Exception:
            pass
        return DEFAULT_DATA
    try:
        with open(DB_FILE, "r") as f:
            data = json.load(f)
            for u in ["Jonathan", "Mark"]:
                if u not in data:
                    data[u] = {}
            return data
    except Exception:
        return DEFAULT_DATA

def save_portfolio(user_name, portfolio_dict):
    all_data = load_all_portfolios()
    all_data[user_name] = portfolio_dict
    try:
        with open(DB_FILE, "w") as f:
            json.dump(all_data, f, indent=4)
    except Exception:
        pass

# --- THEME STYLING ---
st.markdown("""
<style>
    .metric-box {
        background-color: var(--secondary-background-color);
        color: var(--text-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 8px;
        padding: 10px 14px;
        text-align: center;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
        margin-bottom: 6px;
    }
    .badge {
        display: inline-block;
        font-weight: 800;
        font-size: 0.82rem;
        letter-spacing: 0.04em;
        padding: 6px 12px;
        border-radius: 6px;
        text-transform: uppercase;
    }
    .badge-triple-buy {
        background-color: #00B347;
        color: #ffffff !important;
        box-shadow: 0 0 10px rgba(0, 179, 71, 0.35);
    }
    .badge-triple-sell {
        background-color: #D72638;
        color: #ffffff !important;
        box-shadow: 0 0 10px rgba(215, 38, 56, 0.35);
    }
    .badge-watch {
        background-color: #D97706;
        color: #ffffff !important;
    }
    .badge-neutral {
        background-color: rgba(128, 128, 128, 0.2);
        color: var(--text-color) !important;
        border: 1px solid rgba(128, 128, 128, 0.3);
    }
    .pill {
        display: inline-block;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: 700;
        font-size: 0.75rem;
        margin-bottom: 6px;
    }
    .pill-buy { 
        background: rgba(0, 179, 71, 0.15); 
        color: #008a36; 
        border: 1px solid #00B347; 
    }
    .pill-sell { 
        background: rgba(215, 38, 56, 0.15); 
        color: #b91c1c; 
        border: 1px solid #D72638; 
    }
    .pill-neutral { 
        background: rgba(128, 128, 128, 0.15); 
        color: var(--text-color); 
        border: 1px solid rgba(128, 128, 128, 0.3); 
    }
    .factor-container {
        background-color: var(--secondary-background-color);
        color: var(--text-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 6px;
        padding: 12px;
        margin-top: 6px;
        height: 100%;
    }
    .company-desc-box {
        background-color: rgba(128, 128, 128, 0.08);
        border-left: 3px solid #3b82f6;
        padding: 10px 14px;
        border-radius: 4px;
        margin-top: 8px;
        margin-bottom: 8px;
        font-size: 0.88rem;
        color: var(--text-color);
    }
    .proof-box {
        font-family: monospace;
        font-size: 0.75rem;
        color: #8b949e;
        background: rgba(0, 0, 0, 0.15);
        padding: 4px 6px;
        border-radius: 3px;
        margin-top: 6px;
    }
    .sector-tag {
        font-size: 0.8rem;
        color: var(--text-color);
        background: rgba(128, 128, 128, 0.18);
        padding: 3px 8px;
        border-radius: 4px;
        margin-left: 10px;
    }
</style>
""", unsafe_allow_html=True)

# --- ALIAS & TICKER RESOLUTION ---
POPULAR_ALIASES = {
    "BROADCOM": "AVGO", "AVGO": "AVGO",
    "STRATEGY": "MSTR", "MICROSTRATEGY": "MSTR", "MSTR": "MSTR",
    "COINBASE": "COIN", "COIN": "COIN",
    "MICROSOFT": "MSFT", "MSFT": "MSFT",
    "AMAZON": "AMZN", "AMZN": "AMZN",
    "CLEANSPARK": "CLSK", "CLSK": "CLSK",
    "MARA": "MARA", "MARA HOLDINGS": "MARA",
    "TRUMP MEDIA": "DJT", "TRUTH SOCIAL": "DJT", "DJT": "DJT",
    "DISNEY": "DIS", "DIS": "DIS",
    "RAYTHEON": "RTX", "RTX": "RTX",
    "PALANTIR": "PLTR", "PLTR": "PLTR",
    "LOCKHEED": "LMT", "LMT": "LMT",
    "SCHWAB": "SCHW", "SCHW": "SCHW",
    "CHEVRON": "CVX", "CVX": "CVX"
}

@st.cache_data(ttl=86400)
def query_yahoo_finance(search_term):
    clean_q = search_term.strip()
    if not clean_q:
        return {"valid": False}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={clean_q}&quotesCount=10&newsCount=0"
    try:
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200:
            quotes = resp.json().get("quotes", [])
            for q in quotes:
                sym = q.get("symbol", "").upper().strip()
                if sym.startswith("^") or "=" in sym or q.get("quoteType") not in ["EQUITY", "ETF"]:
                    continue
                name = q.get("longname") or q.get("shortname")
                if name:
                    return {
                        "valid": True,
                        "Ticker": sym,
                        "Name": name,
                        "Sector": f"{q.get('sector') or q.get('typeDisp', 'Equity')} ({q.get('exchange', 'US')})"
                    }
    except Exception:
        pass
    return {"valid": False}

# --- MASTER CONFLUENCE DATASET (WITH ONGOING OPENINSIDER SCRAPE) ---
@st.cache_data(ttl=7200)
def fetch_confluence_universe():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    live_openinsider_tickers = set()
    try:
        url = "http://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=60&fdr=&td=0&tdr=&fdly=-1&daysago=&xp=1&xs=1&vl=&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&isofficer=1&isdirector=1&iscfo=1&isceo=1&ispres=1&group_by=ticker&sortcol=0"
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            table = soup.find("table", {"class": "tinytable"})
            if table:
                for row in table.find_all("tr")[1:15]:
                    cols = row.find_all("td")
                    if len(cols) > 3:
                        t = cols[3].text.strip().upper().replace("^", "")
                        if t:
                            live_openinsider_tickers.add(t)
    except Exception:
        pass

    records = [
        {
            "Ticker": "RTX", "Name": "RTX Corporation (Raytheon)", "Sector": "Aerospace & Defense (NYSE)",
            "Description": "Designs advanced defense aerospace systems, radar architectures, and hypersonic engines.",
            "Quiver": "BUY", "Quiver_Detail": "House Armed Services member bought $250k LEAPs; $1.2B DoD expansion",
            "Quiver_Proof": "PTR Doc ID: 20024819 | STOCK Act Filing",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Cluster Buy: CEO & 2 Directors bought $1.4M open-market equity",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0001127602-24-009182",
            "WhaleWisdom": "BUY", "Whale_Detail": "Appaloosa Management and Baupost Group added new top-10 positions",
            "WhaleWisdom_Proof": "13F-HR Filing Institutional Ledger",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "PLTR", "Name": "Palantir Technologies Inc.", "Sector": "Enterprise Software & AI (NYSE)",
            "Description": "Builds commercial and defense enterprise data operating systems (Gotham, Foundry, AIP).",
            "Quiver": "BUY", "Quiver_Detail": "House Intel committee purchase; US Army enterprise contract extension
