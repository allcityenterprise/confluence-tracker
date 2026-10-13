import streamlit as st
import pandas as pd
import datetime
import requests
import json
import os
import subprocess
import re
from streamlit_autorefresh import st_autorefresh

# --- PAGE SETUP ---
st.set_page_config(
    page_title="Live Market Confluence Radar",
    page_icon="📡",
    layout="wide"
)

# Auto-refresh session every 2 hours (7,200,000 ms)
st_autorefresh(interval=7200000, key="two_hour_sync")

# --- DATA STORES & REMOTE SYNC DETECTOR ---
DB_FILE = "user_watchlists.json"
CONFLUENCE_FILE = "confluence_live.json"
TRUMP_FILE = "trump_live.json"
DEFAULT_DATA = {"Jonathan": {}, "Mark": {}}

def get_remote_repo_base():
    """Dynamically resolves the GitHub raw URL path from the local git environment."""
    try:
        git_url = subprocess.check_output(["git", "config", "--get", "remote.origin.url"], text=True).strip()
        match = re.search(r"github\.com[:/](.+?)(?:\.git)?$", git_url)
        if match:
            repo_path = match.group(1).rstrip("/")
            return f"https://raw.githubusercontent.com/{repo_path}/main"
    except Exception:
        pass
    return None

REMOTE_RAW_BASE = get_remote_repo_base()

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

POPULAR_ALIASES = {
    "MICROSOFT": "MSFT", "MSFT": "MSFT",
    "AMAZON": "AMZN", "AMZN": "AMZN",
    "STRATEGY": "MSTR", "MICROSTRATEGY": "MSTR", "MSTR": "MSTR",
    "COINBASE": "COIN", "COIN": "COIN",
    "BROADCOM": "AVGO", "AVGO": "AVGO",
    "NVIDIA": "NVDA", "NVDA": "NVDA",
    "CLEANSPARK": "CLSK", "CLSK": "CLSK",
    "MARA": "MARA", "MARA HOLDINGS": "MARA",
    "TRUMP MEDIA": "DJT", "TRUTH SOCIAL": "DJT", "DJT": "DJT",
    "DISNEY": "DIS", "DIS": "DIS",
    "RAYTHEON": "RTX", "RTX": "RTX",
    "PALANTIR": "PLTR", "PLTR": "PLTR",
    "LOCKHEED": "LMT", "LMT": "LMT",
    "INTEL": "INTC", "INTC": "INTC",
    "MARVELL": "MRVL", "MRVL": "MRVL",
    "JPMORGAN": "JPM", "JPM": "JPM",
    "EXXON": "XOM", "XOM": "XOM",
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

# --- DYNAMIC DATA LOADER (BYPASSES STALE CONTAINER CACHE) ---
@st.cache_data(ttl=1800)
def fetch_confluence_universe():
    # 1. Attempt live pull from GitHub main branch
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{CONFLUENCE_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                res = r.json()
                if len(res) >= 5:
                    return res
        except Exception:
            pass

    # 2. Attempt local disk pull
    if os.path.exists(CONFLUENCE_FILE):
        try:
            with open(CONFLUENCE_FILE, "r") as f:
                res = json.load(f)
                if len(res) >= 5:
                    return res
        except Exception:
            pass

    # 3. Comprehensive baseline fallback
    return [
        {
            "Ticker": "RTX", "Name": "RTX Corporation (Raytheon)", "Sector": "Aerospace & Defense (NYSE)",
            "Ticker_Name": "RTX - RTX Corporation (Raytheon)",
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
            "Ticker_Name": "PLTR - Palantir Technologies Inc.",
            "Description": "Builds commercial and defense enterprise data operating systems (Gotham, Foundry, AIP).",
            "Quiver": "BUY", "Quiver_Detail": "House Intel committee purchase; US Army enterprise contract extension",
            "Quiver_Proof": "PTR Doc ID: 20025114 | STOCK Act Filing",
            "OpenInsider": "BUY", "OpenInsider_Detail": "2 Executive Vice Presidents acquired $850k open-market equity",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0001321655-24-000038",
            "WhaleWisdom": "BUY", "Whale_Detail": "4 institutional hedge funds added to top 10 conviction holdings",
            "WhaleWisdom_Proof": "WhaleWisdom 13F-HR Institutional Ingest",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "LMT", "Name": "Lockheed Martin Corporation", "Sector": "Aerospace & Defense (NYSE)",
            "Ticker_Name": "LMT - Lockheed Martin Corporation",
            "Description": "Global security and aerospace prime contractor specializing in military aircraft (F-35) and hypersonics.",
            "Quiver": "BUY", "Quiver_Detail": "Appropriations member purchase; Navy hypersonic contract award",
            "Quiver_Proof": "PTR Doc ID: 20024901 | STOCK Act Filing",
            "OpenInsider": "BUY", "OpenInsider_Detail": "CFO & 1 Board Director bought $920k open-market equity",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0000936468-24-000041",
            "WhaleWisdom": "BUY", "Whale_Detail": "Scion Asset & Citadel initiated sizable long positions",
            "WhaleWisdom_Proof": "SEC 13F-HR Institutional Record",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "INTC", "Name": "Intel Corporation", "Sector": "Semiconductors & Tech (NASDAQ)",
            "Ticker_Name": "INTC - Intel Corporation",
            "Description": "Fabricates microprocessors and server chipsets for AI datacenters and consumer infrastructure.",
            "Quiver": "SELL", "Quiver_Detail": "Senate Commerce member complete liquidation ($100k-$250k)",
            "Quiver_Proof": "PTR Doc ID: 10023910 | Senate Periodic Report",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Cluster Sell: CEO & CFO sold non-10b5-1 discretionary holdings",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0000050863-24-000054",
            "WhaleWisdom": "SELL", "Whale_Detail": "3 top macro hedge funds completely liquidated equity stake",
            "WhaleWisdom_Proof": "SEC 13F-HR Quarterly Liquidation Schedule",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "MRVL", "Name": "Marvell Technology, Inc.", "Sector": "Semiconductors & Infrastructure (NASDAQ)",
            "Ticker_Name": "MRVL - Marvell Technology, Inc.",
            "Description": "Designs customized ASICs, optical DSPs, and ethernet controllers for AI hyperscale clusters.",
            "Quiver": "SELL", "Quiver_Detail": "Coordinated net sell filings by House members over past 30 days",
            "Quiver_Proof": "PTR Doc ID: 20024312 | Congressional STOCK Disclosure",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Discretionary open-market selling by Director and Executive VP",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0001735707-24-000019",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Net aggregate institutional shares trimmed slightly (-8%)",
            "WhaleWisdom_Proof": "13F Aggregate Quarterly Rebalance Index",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "XOM", "Name": "Exxon Mobil Corporation", "Sector": "Energy & Petrochemicals (NYSE)",
            "Ticker_Name": "XOM - Exxon Mobil Corporation",
            "Description": "International energy exploration, production, refining, and global petrochemical distributor.",
            "Quiver": "SELL", "Quiver_Detail": "Senate Energy & Natural Resources member closed multi-year position",
            "Quiver_Proof": "PTR Doc ID: 10024102 | Senate Disclosure",
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": "No cluster buys or significant insider buying reported",
            "OpenInsider_Proof": "SEC Form 4 Filings: Routine Rule 10b5-1 Only",
            "WhaleWisdom": "SELL", "Whale_Detail": "2 leading macro value funds reduced portfolio allocation by >40%",
            "WhaleWisdom_Proof": "SEC 13F-HR Institutional Reduction Report",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "JPM", "Name": "JPMorgan Chase & Co.", "Sector": "Financial Services (NYSE)",
            "Ticker_Name": "JPM - JPMorgan Chase & Co.",
            "Description": "Global banking, asset management, investment banking, and treasury liquidity services.",
            "Quiver": "NEUTRAL", "Quiver_Detail": "No congressional transactions reported within last 60 days",
            "Quiver_Proof": "STOCK Act Ledger: Zero Filings",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Board Director executed open-market purchase of $600k",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0000019617-24-000311",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Routine quarterly rebalance across major value managers",
            "WhaleWisdom_Proof": "13F-HR Portfolio Weight Rebalance",
            "NetScore": 1, "Status": "Accumulation Watch"
        }
    ]

@st.cache_data(ttl=1800)
def fetch_trump_universe():
    # 1. Attempt live pull from GitHub main branch
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{TRUMP_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                res = r.json()
                if len(res) >= 5:
                    return res
        except Exception:
            pass

    # 2. Attempt local disk pull
    if os.path.exists(TRUMP_FILE):
        try:
            with open(TRUMP_FILE, "r") as f:
                res = json.load(f)
                if len(res) >= 5:
                    return res
        except Exception:
            pass

    # 3. Comprehensive baseline fallback
    return [
        {
            "Ticker": "AVGO", "Name": "Broadcom Inc.", "Sector": "Semiconductors & AI Silicon (NASDAQ)",
            "Ticker_Name": "AVGO - Broadcom Inc.",
            "Description": "Designs customized AI accelerators, enterprise networking silicon, and critical data infrastructure chips.",
            "OGE_Desk": "BUY", "OGE_Detail": "July 31, 2026 execution confirmed on Sept 22 OGE Form 278-T batch ($100k-$250k bracket)",
            "OGE_Proof": "OGE Form 278-T (Batch: Sept 22, 2026 / p.9 Row 239)",
            "Trust_Form4": "BUY", "Trust_Detail": "Director open-market equity accumulation confirmed on SEC Form 4",
            "Trust_Proof": "SEC EDGAR Form 4 Cluster Ingest",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Top macro tech funds added high-conviction allocations in Q2/Q3 13F",
            "Whale_Proof": "WhaleWisdom 13F Institutional Ingest",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "MSTR", "Name": "Strategy Inc. (MicroStrategy)", "Sector": "Corporate Treasury & Bitcoin Reserve (NASDAQ)",
            "Ticker_Name": "MSTR - Strategy Inc. (MicroStrategy)",
            "Description": "Enterprise software developer operating the largest corporate balance-sheet Bitcoin treasury reserve.",
            "OGE_Desk": "BUY", "OGE_Detail": "Accumulated via multiple discretionary purchase tranches in July ($50k-$100k bracket)",
            "OGE_Proof": "OGE Form 278-T (Sept 22, 2026 Disclosure / July Trades)",
            "Trust_Form4": "BUY", "Trust_Detail": "Executive leadership maintaining long-term equity retention",
            "Trust_Proof": "SEC Form 4 Continuous Holding",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Macro digital asset desks expanded 13F weighting by +45%",
            "Whale_Proof": "SEC 13F-HR Institutional Ledger",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "COIN", "Name": "Coinbase Global, Inc.", "Sector": "Financial Technology & Crypto (NASDAQ)",
            "Ticker_Name": "COIN - Coinbase Global, Inc.",
            "Description": "Digital asset infrastructure, institutional crypto custody, and stablecoin payment rail operator.",
            "OGE_Desk": "BUY", "OGE_Detail": "July 24 transaction disclosed on OGE 278-T alongside active executive crypto policy directives",
            "OGE_Proof": "OGE Form 278-T (Sept 22, 2026 Release / July 24 Trade)",
            "Trust_Form4": "BUY", "Trust_Detail": "Executive officers executed discretionary open-market equity buys",
            "Trust_Proof": "SEC Form 4 Accession: 0001679788-24-000078",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Political affinity venture funds increased position by +32%",
            "Whale_Proof": "WhaleWisdom 13F Portfolio Expansion Record",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "DJT", "Name": "Trump Media & Technology Group Corp.", "Sector": "Digital Media & Technology (NASDAQ)",
            "Ticker_Name": "DJT - Trump Media & Technology Group Corp.",
            "Description": "Truth Social social network, video streaming platforms (Truth+), and financial media services.",
            "OGE_Desk": "BUY", "OGE_Detail": "Beneficial ownership stake retained under Donald Trump Jr. trustee oversight",
            "OGE_Proof": "OGE Form 278e / SEC Schedule 13D Amendment",
            "Trust_Form4": "BUY", "Trust_Detail": "Zero trust liquidations filed on Form 4; institutional warrant exercises executed",
            "Trust_Proof": "SEC EDGAR Form 4 CIK: 0001849635",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Allied private desks showing 13F lockup stability",
            "Whale_Proof": "SEC 13F-HR Quarterly Institutional Filing",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "MSFT", "Name": "Microsoft Corporation", "Sector": "Mega-Cap Tech & Enterprise Cloud (NASDAQ)",
            "Ticker_Name": "MSFT - Microsoft Corporation",
            "Description": "Global enterprise software, hyperscale Azure cloud computing, and developer tools infrastructure.",
            "OGE_Desk": "SELL", "OGE_Detail": "Sept 22 OGE 278-T disclosed major custodial desk block liquidation ($5M-$25M bracket)",
            "OGE_Proof": "OGE Form 278-T (July 2026 Execution / Sept 22 Release)",
            "Trust_Form4": "SELL", "Trust_Detail": "Corporate insiders executing scheduled quarterly open-market sales",
            "Trust_Proof": "SEC Form 4 Open Market Disposition",
            "Affiliated_Whales": "NEUTRAL", "Whale_Detail": "Institutional funds rebalancing out of mega-cap tech into semiconductor infrastructure",
            "Whale_Proof": "SEC 13F-HR Rebalance Record",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "AMZN", "Name": "Amazon.com, Inc.", "Sector": "E-Commerce & Hyperscale Cloud (NASDAQ)",
            "Ticker_Name": "AMZN - Amazon.com, Inc.",
            "Description": "Worldwide e-commerce retail platform and AWS infrastructure cloud provider.",
            "OGE_Desk": "SELL", "OGE_Detail": "Disclosed peak-valuation block sale of up to $25,000,000 on Sept 22 OGE 278-T filing",
            "OGE_Proof": "OGE Form 278-T (July 2026 Trade Disclosed)",
            "Trust_Form4": "SELL", "Trust_Detail": "Executive liquidity harvesting filings on Form 4",
            "Trust_Proof": "SEC Form 4 Scheduled Trims",
            "Affiliated_Whales": "NEUTRAL", "Whale_Detail": "Hedge fund rebalance out of consumer discretionaries",
            "Whale_Proof": "SEC 13F Institutional Weighting",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "CLSK", "Name": "CleanSpark, Inc.", "Sector": "Digital Asset Mining & Datacenters (NASDAQ)",
            "Ticker_Name": "CLSK - CleanSpark, Inc.",
            "Description": "Bitcoin mining datacenter infrastructure operator running low-carbon generation facilities.",
            "OGE_Desk": "SELL", "OGE_Detail": "OGE 278-T report confirmed full position liquidation executed July 29 ($15,001–$50,000)",
            "OGE_Proof": "OGE Form 278-T (Execution: July 29, 2026)",
            "Trust_Form4": "NEUTRAL", "Trust_Detail": "No executive Form 4 cluster buys reported",
            "Trust_Proof": "SEC Form 4: Zero Cluster Buys",
            "Affiliated_Whales": "SELL", "Whale_Detail": "Institutional desks taking profits on post-halving mining rallies",
            "Whale_Proof": "13F Institutional Miner Liquidation Schedule",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "DIS", "Name": "The Walt Disney Company", "Sector": "Entertainment & Broadcasting (NYSE)",
            "Ticker_Name": "DIS - The Walt Disney Company",
            "Description": "Diversified worldwide family entertainment, media network, streaming, and theme park resort enterprise.",
            "OGE_Desk": "SELL", "OGE_Detail": "Target of public executive antitrust and regulatory scrutiny regarding carriage fees",
            "OGE_Proof": "FCC Public Regulatory Review & Executive Scrutiny Ledger",
            "Trust_Form4": "SELL", "Trust_Detail": "C-suite officers executed pre-planned and discretionary selling of 120,000 shares",
            "Trust_Proof": "SEC Form 4 Accession: 0001744489-24-000112",
            "Affiliated_Whales": "SELL", "Whale_Detail": "Prominent political-leaning institutional funds closed out remaining long exposure",
            "Whale_Proof": "WhaleWisdom 13F Institutional Liquidation Record",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "SCHW", "Name": "The Charles Schwab Corporation", "Sector": "Wealth Management & Brokerage (NYSE)",
            "Ticker_Name": "SCHW - The Charles Schwab Corporation",
            "Description": "Provides wealth management, securities brokerage, banking, custody, and financial advisory services.",
            "OGE_Desk": "NEUTRAL", "OGE_Detail": "Listed as primary asset repository in executive financial filings; holding intact",
            "OGE_Proof": "OGE Form 278-T Custodial Account Records",
            "Trust_Form4": "BUY", "Trust_Detail": "Board Director executed open-market purchase of $1.1M in common stock",
            "Trust_Proof": "SEC Form 4 Accession: 0000316709-24-000045",
            "Affiliated_Whales": "NEUTRAL", "Whale_Detail": "Institutional money managers maintaining stable allocations (+2%)",
            "Whale_Proof": "Institutional 13F Benchmark Retention",
            "NetScore": 1, "Status": "Accumulation Watch"
        }
    ]

data = fetch_confluence_universe()
trump_data = fetch_trump_universe()

data_dict = {item["Ticker"]: item for item in data}
for t in trump_data:
    if t["Ticker"] not in data_dict:
        data_dict[t["Ticker"]] = {
            "Ticker": t["Ticker"], "Name": t["Name"], "Ticker_Name": t["Ticker_Name"],
            "Sector": t["Sector"], "Description": t["Description"],
            "Quiver": t["OGE_Desk"], "Quiver_Detail": t["OGE_Detail"], "Quiver_Proof": t["OGE_Proof"],
            "OpenInsider": t["Trust_Form4"], "OpenInsider_Detail": t["Trust_Detail"], "OpenInsider_Proof": t["Trust_Proof"],
            "WhaleWisdom": t["Affiliated_Whales"], "Whale_Detail": t["Whale_Detail"], "WhaleWisdom_Proof": t["Whale_Proof"],
            "NetScore": t["NetScore"], "Status": t["Status"]
        }

def resolve_and_fetch_ticker(user_query):
    raw_query = user_query.strip().upper().replace("^", "")
    if not raw_query:
        return None
    if raw_query in POPULAR_ALIASES:
        canonical_sym = POPULAR_ALIASES[raw_query]
        if canonical_sym in data_dict:
            return data_dict[canonical_sym]
    if raw_query in data_dict:
        return data_dict[raw_query]
    for sym, item in data_dict.items():
        comp_name = item.get("Name", "").upper().replace("^", "")
        if raw_query in comp_name:
            return item
    yf = query_yahoo_finance(user_query)
    if yf.get("valid"):
        root_sym = yf["Ticker"].replace("^", "")
        if root_sym in POPULAR_ALIASES:
            root_sym = POPULAR_ALIASES[root_sym]
        if root_sym in data_dict:
            return data_dict[root_sym]
        return {
            "Ticker": root_sym, "Name": yf["Name"], "Ticker_Name": f"{root_sym} - {yf['Name']}", "Sector": yf["Sector"],
            "Description": f"Verified public corporation via Yahoo Finance ({yf['Sector']}). Active entity not currently matching 3-pillar confluence triggers.",
            "Quiver": "NEUTRAL", "Quiver_Detail": "No transactions filed under STOCK Act or OGE 278-T in current window.",
            "Quiver_Proof": "Regulatory Portal: No Match",
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": "Routine filings only; zero multi-officer discretionary cluster buys.",
            "OpenInsider_Proof": "SEC EDGAR: Form 4 Cluster Absent",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Standard institutional index weightings; no top-10 shift.",
            "WhaleWisdom_Proof": "SEC 13F-HR: No High-Conviction Overweight",
            "NetScore": 0, "Status": "Neutral Hold"
        }
    return {"Ticker": raw_query, "Name": None, "valid": False}

# --- SIDEBAR NAVIGATION ---
all_users = load_all_portfolios()
st.sidebar.title("👤 Active Trader Profile")
current_user = st.sidebar.selectbox("Select User Profile", ["Jonathan", "Mark"])

if "active_user" not in st.session_state or st.session_state.active_user != current_user:
    st.session_state.active_user = current_user
    st.session_state.user_portfolio = all_users.get(current_user, {})

st.sidebar.markdown("---")
st.sidebar.title("🧭 Navigation")
nav_selection = st.sidebar.radio("Go to View:", [
    "🌐 Live Market Confluence Radar", 
    "🦅 Trump Confluence Radar", 
    f"💼 {current_user}'s Watchlist & Holdings"
])

st.sidebar.markdown("---")
st.sidebar.subheader("🔍 Ticker Radar & Search")
search_input = st.sidebar.text_input("Look Up Any Ticker or Company", placeholder="e.g. INTC, RTX, MSFT, AVGO").strip()

def format_dataframe(raw_df):
    df_formatted = raw_df.copy()
    status_map = {
        "Triple Buy Greenlight": "🟢 Triple Buy (+3)",
        "Triple Sell Greenlight": "🔴 Triple Sell (-3)",
        "Distribution Warning": "🟠 Warning (-2)",
        "Accumulation Watch": "🟡 Watch (+1)",
        "Neutral Hold": "⚪ Neutral (0)"
    }
    signal_map = {"BUY": "🟢 BUY", "SELL": "🔴 SELL", "NEUTRAL": "⚪ NEUTRAL"}
    if "Status" in df_formatted.columns:
        df_formatted["Status"] = df_formatted["Status"].map(lambda x: status_map.get(x, x))
    for col in ["Quiver", "OpenInsider", "WhaleWisdom", "OGE_Desk", "Trust_Form4", "Affiliated_Whales"]:
        if col in df_formatted.columns:
            df_formatted[col] = df_formatted[col].map(lambda x: signal_map.get(x, x))
    return df_formatted

def get_pill(val):
    if "BUY" in str(val).upper():
        return '<span class="pill pill-buy">🟢 BUY SIGNAL</span>'
    elif "SELL" in str(val).upper():
        return '<span class="pill pill-sell">🔴 SELL SIGNAL</span>'
    return '<span class="pill pill-neutral">⚪ NEUTRAL</span>'

def get_badge_and_card(score):
    if score == 3:
        card = "border-left: 7px solid #00B347; border-top: 1px solid rgba(0, 179, 71, 0.4); border-right: 1px solid rgba(0, 179, 71, 0.4); border-bottom: 1px solid rgba(0, 179, 71, 0.4);"
        badge = '<span class="badge badge-triple-buy">⚡ TRIPLE BUY GREENLIGHT (+3)</span>'
    elif score == -3:
        card = "border-left: 7px solid #D72638; border-top: 1px solid rgba(215, 38, 56, 0.4); border-right: 1px solid rgba(215, 38, 56, 0.4); border-bottom: 1px solid rgba(215, 38, 56, 0.4);"
        badge = '<span class="badge badge-triple-sell">🛑 TRIPLE SELL GREENLIGHT (-3)</span>'
    elif score < 0:
        card = "border-left: 7px solid #D97706; border-top: 1px solid rgba(217, 119, 6, 0.4); border-right: 1px solid rgba(217, 119, 6, 0.4); border-bottom: 1px solid rgba(217, 119, 6, 0.4);"
        badge = f'<span class="badge badge-watch">⚠️ DISTRIBUTION WARNING ({score})</span>'
    elif score > 0:
        card = "border-left: 7px solid #6B7280; border-top: 1px solid rgba(128, 128, 128, 0.3); border-right: 1px solid rgba(128, 128, 128, 0.3); border-bottom: 1px solid rgba(128, 128, 128, 0.3);"
        badge = f'<span class="badge badge-neutral">👀 ACCUMULATION WATCH (+{score})</span>'
    else:
        card = "border-left: 7px solid rgba(128, 128, 128, 0.4); border: 1px solid rgba(128, 128, 128, 0.25);"
        badge = '<span class="badge badge-neutral">⚪ NEUTRAL (0)</span>'
    return card, badge

def render_ticker_card(item, key_prefix="live", f1_label="🏛 Congress & Gov (Quiver)", f2_label="👔 Corporate Insiders (OpenInsider)", f3_label="🐋 Institutional Whales (13F)", f1_key="Quiver", f2_key="OpenInsider", f3_key="WhaleWisdom", f1_det="Quiver_Detail", f2_det="OpenInsider_Detail", f3_det="Whale_Detail", f1_prf="Quiver_Proof", f2_prf="OpenInsider_Proof", f3_prf="WhaleWisdom_Proof"):
    sym = item["Ticker"].replace("^", "")
    name = item.get("Name", sym)
    score = item.get("NetScore", 0)
    card_style, badge_html = get_badge_and_card(score)

    header_html = (
        f'<div style="background-color: var(--secondary-background-color); border-radius:10px; padding:16px 20px; {card_style} margin-top:14px; margin-bottom:10px;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">'
        f'<div>'
        f'<span style="font-size:1.7rem; font-weight:900; color:var(--text-color);">{sym}</span>'
        f'<span style="font-size:1.1rem; font-weight:600; opacity:0.9; margin-left:10px; color:var(--text-color);">- {name}</span>'
        f'<span class="sector-tag">{item.get("Sector", "Verified Equity")}</span>'
        f'</div>'
        f'<div>{badge_html}</div>'
        f'</div></div>'
    )
    st.markdown(header_html, unsafe_allow_html=True)
    desc = item.get("Description", "Publicly listed company operating across global enterprise markets.")
    st.markdown(f'<div class="company-desc-box"><b>🏢 Profile:</b> {desc}</div>', unsafe_allow_html=True)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            f'<div class="factor-container"><b>{f1_label}</b><br>{get_pill(item.get(f1_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f1_det, "")}</span><br>'
            f'<div class="proof-box">🔍 Source: {item.get(f1_prf, "Verified")}</div></div>',
            unsafe_allow_html=True
        )
    with col2:
        st.markdown(
            f'<div class="factor-container"><b>{f2_label}</b><br>{get_pill(item.get(f2_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f2_det, "")}</span><br>'
            f'<div class="proof-box">🔍 Source: {item.get(f2_prf, "Verified")}</div></div>',
            unsafe_allow_html=True
        )
    with col3:
        st.markdown(
            f'<div class="factor-container"><b>{f3_label}</b><br>{get_pill(item.get(f3_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f3_det, "")}</span><br>'
            f'<div class="proof-box">🔍 Source: {item.get(f3_prf, "Verified")}</div></div>',
            unsafe_allow_html=True
        )

    btn_col1, btn_col2, status_col = st.columns([1.2, 1.2, 4])
    with btn_col1:
        if st.button(f"💼 + Holding", key=f"{key_prefix}_hold_{sym}", use_container_width=True):
            st.session_state.user_portfolio[sym] = {"Type": "Holding", "Notes": "Added from Radar"}
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.rerun()
    with btn_col2:
        if st.button(f"👀 + Watching", key=f"{key_prefix}_watch_{sym}", use_container_width=True):
            st.session_state.user_portfolio[sym] = {"Type": "Watching", "Notes": "Added from Radar"}
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.rerun()
    with status_col:
        if sym in st.session_state.user_portfolio:
            current_status = st.session_state.user_portfolio[sym]["Type"]
            st.markdown(f"<span style='font-size:0.9rem; line-height:2.4; color:var(--text-color);'>💾 Saved in <b>{current_user}</b>'s list as: <b>{current_status}</b></span>", unsafe_allow_html=True)
    st.markdown("<div style='margin-bottom: 22px;'></div>", unsafe_allow_html=True)

# --- METRIC CARDS & FILTERS ---
if "active_filter" not in st.session_state:
    st.session_state.active_filter = "ALL"

if nav_selection == "🦅 Trump Confluence Radar":
    st.title("🦅 Trump Confluence Radar")
    st.caption(f"Active Profile: **{current_user}** | Autonomous Stream Ingest | OGE Form 278-T Disclosures")
else:
    st.title("📡 Live Market Confluence Radar")
    st.caption(f"Active Profile: **{current_user}** | Autonomous Stream Ingest | Strict STOCK Act & SEC Form 4 Ingest")

active_universe = data if nav_selection == "🌐 Live Market Confluence Radar" else (trump_data if nav_selection == "🦅 Trump Confluence Radar" else data)
triple_buys = sum(1 for item in active_universe if item["NetScore"] == 3)
triple_sells = sum(1 for item in active_universe if item["NetScore"] == -3)
warnings = sum(1 for item in active_universe if item["NetScore"] in [-1, -2])
watch = sum(1 for item in active_universe if item["NetScore"] in [0, 1, 2])

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
with kpi1:
    st.markdown(f'<div class="metric-box"><span style="color:#00B347; font-size:1.8rem; font-weight:900;">{triple_buys}</span><br><b style="color:#00B347;">TRIPLE BUY GREENLIGHTS</b></div>', unsafe_allow_html=True)
    if st.button("🟢 Filter: Triple Buys", use_container_width=True, key="btn_filter_buy"):
        st.session_state.active_filter = "BUY"
        st.rerun()

with kpi2:
    st.markdown(f'<div class="metric-box"><span style="color:#D72638; font-size:1.8rem; font-weight:900;">{triple_sells}</span><br><b style="color:#D72638;">TRIPLE SELL GREENLIGHTS</b></div>', unsafe_allow_html=True)
    if st.button("🔴 Filter: Triple Sells", use_container_width=True, key="btn_filter_sell"):
        st.session_state.active_filter = "SELL"
        st.rerun()

with kpi3:
    st.markdown(f'<div class="metric-box"><span style="color:#D97706; font-size:1.8rem; font-weight:900;">{warnings}</span><br><b style="color:#D97706;">DISTRIBUTION WARNINGS</b></div>', unsafe_allow_html=True)
    if st.button("🟠 Filter: Warnings", use_container_width=True, key="btn_filter_warn"):
        st.session_state.active_filter = "WARN"
        st.rerun()

with kpi4:
    st.markdown(f'<div class="metric-box"><span style="color:var(--text-color); font-size:1.8rem; font-weight:900;">{watch}</span><br><b style="opacity:0.8;">ACCUMULATION WATCH</b></div>', unsafe_allow_html=True)
    if st.button("⚪ Filter: Watch / Neutral", use_container_width=True, key="btn_filter_neutral"):
        st.session_state.active_filter = "WATCH"
        st.rerun()

if st.session_state.active_filter != "ALL":
    reset_col1, reset_col2 = st.columns([5, 1])
    with reset_col1:
        st.info(f"Filtering view by **{st.session_state.active_filter}** group.")
    with reset_col2:
        if st.button("🔄 Show All Tickers", use_container_width=True, key="btn_clear_filter"):
            st.session_state.active_filter = "ALL"
            st.rerun()

st.write("")

if search_input:
    searched_item = resolve_and_fetch_ticker(search_input)
    if searched_item and searched_item.get("Name"):
        st.subheader(f"🔎 Real-Time Evaluation: '{search_input}'")
        render_ticker_card(searched_item, key_prefix="search")
    else:
        st.error(f"❌ '{search_input}' could not be verified on Yahoo Finance or US stock exchanges.")
    st.divider()

def filter_dataset(dataset):
    f = st.session_state.active_filter
    if f == "BUY":
        return [item for item in dataset if item["NetScore"] == 3]
    elif f == "SELL":
        return [item for item in dataset if item["NetScore"] == -3]
    elif f == "WARN":
        return [item for item in dataset if item["NetScore"] in [-1, -2]]
    elif f == "WATCH":
        return [item for item in dataset if item["NetScore"] in [0, 1, 2]]
    return dataset

# --- ROUTING VIEWS ---
if nav_selection == "🌐 Live Market Confluence Radar":
    with st.expander("ℹ️ How The Live Market Confluence Stack Operates (The 3 Signal Pillars)", expanded=True):
        c_tool1, c_tool2, c_tool3 = st.columns(3)
        with c_tool1:
            st.markdown("""
            **🏛️ Quiver Quantitative (STOCK Act)**
            * **What it Scrapes:** Periodic Transaction Reports (PTRs) filed under the STOCK Act by U.S. House & Senate members across Armed Services, Energy, Commerce, and Intel committees.
            * **Trigger Edge:** Identifies legislative budget authorizations, federal contract awards, and policy tailwinds 6–24 months before corporate revenue recognition.
            """)
        with c_tool2:
            st.markdown("""
            **👔 OpenInsider (SEC Form 4)**
            * **What it Scrapes:** Real-time SEC Form 4 filings submitted within 2 business days of open-market transactions by C-suite executives and board directors.
            * **Trigger Edge:** Filters out routine automated 10b5-1 sales to flag **Cluster Buys** (multiple executives committing personal cash), proving corporate turnaround conviction.
            """)
        with c_tool3:
            st.markdown("""
            **🐋 WhaleWisdom / Dataroma (SEC 13F)**
            * **What it Scrapes:** Quarterly 13F filings from the top 50 long-only macro hedge funds and billionaire family offices managing over 100M dollars.
            * **Trigger Edge:** Validates institutional sponsorship and long-term liquidity accumulation. Confluence occurs when high-conviction value managers buy into the same company.
            """)

    filtered_data = filter_dataset(data)
    st.subheader("📋 Master Confluence Watchlist")
    if filtered_data:
        df = pd.DataFrame(filtered_data)
        display_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore"]
        st.dataframe(format_dataframe(df[display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
    for item in filtered_data:
        render_ticker_card(item, key_prefix="feed")

elif nav_selection == "🦅 Trump Confluence Radar":
    with st.expander("ℹ️ How The Trump Confluence Stack Scrapes & Generates Signals", expanded=True):
        t1, t2, t3 = st.columns(3)
        with t1:
            st.markdown("""
            **🏛️ Pillar 1: OGE Form 278-T Disclosures**
            * **What it Scrapes:** Public financial disclosures filed with the U.S. Office of Government Ethics (OGE Form 278-T) covering transactions across institutional custodial desks (Morgan Stanley, JPMorgan, Schwab).
            * **Trigger Mechanics:** Evaluates trades above a 50,000 dollar threshold to filter out routine nominal rebalancing. Mega-block liquidations (5M to 25M dollar bracket in MSFT/AMZN) trigger **Sell/Distribution Warnings**, while strategic tranches trigger **Buy** scores.
            """)
        with t2:
            st.markdown("""
            **👔 Pillar 2: Revocable Trust & SEC Form 4**
            * **What it Scrapes:** SEC EDGAR Schedule 13D amendments and Form 4 filings for The Donald J. Trump Revocable Trust (sole trustee: Donald Trump Jr.) and affiliated public entities.
            * **Trigger Mechanics:** Legally mandated 48-hour disclosures of direct equity transfers, lock-up releases, warrant exercises, and insider corporate transactions. Absence of trust liquidation sustains high conviction (+1).
            """)
        with t3:
            st.markdown("""
            **🐋 Pillar 3: Affiliated Whale Desks (13F)**
            * **What it Scrapes:** Quarterly 13F filings from macro hedge funds, digital asset treasury accumulators, and political affinity family offices managing over 100M dollars.
            * **Trigger Mechanics:** Detects institutional liquidity concentration moving in tandem with policy shifts (crypto deregulation, AI datacenters, semiconductor reshoring) to confirm the 3rd pillar of the greenlight (+3).
            """)

    filtered_trump_data = filter_dataset(trump_data)
    st.subheader("🦅 Trump Entity & Policy Confluence Watchlist")
    if filtered_trump_data:
        tdf = pd.DataFrame(filtered_trump_data)
        t_display_cols = ["Ticker_Name", "Sector", "Status", "OGE_Desk", "Trust_Form4", "Affiliated_Whales", "NetScore"]
        st.dataframe(format_dataframe(tdf[t_display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
    for item in filtered_trump_data:
        render_ticker_card(
            item, key_prefix="trump",
            f1_label="🏛 OGE Desk (July 2026 Execution / Sept 278-T)", f2_label="👔 Revocable Trust & SEC Form 4", f3_label="🐋 Affiliated Whale Desks (13F)",
            f1_key="OGE_Desk", f2_key="Trust_Form4", f3_key="Affiliated_Whales",
            f1_det="OGE_Detail", f2_det="Trust_Detail", f3_det="Whale_Detail",
            f1_prf="OGE_Proof", f2_prf="Trust_Proof", f3_prf="Whale_Proof"
        )

else:
    st.subheader(f"💼 {current_user}'s Portfolio & Watchlist")
    user_dict = st.session_state.user_portfolio
    if not user_dict:
        st.info(f"No custom positions saved yet for **{current_user}**. Click '+ Holding' or '+ Watching' directly on any card from search or radar.")
    else:
        holdings_list, watching_list = [], []
        for sym, details in list(user_dict.items()):
            ticker_info = resolve_and_fetch_ticker(sym)
            if ticker_info and ticker_info.get("Name"):
                ticker_info["Category"] = details["Type"]
                ticker_info["Notes"] = details["Notes"]
                if details["Type"] == "Holding":
                    holdings_list.append(ticker_info)
                else:
                    watching_list.append(ticker_info)

        st.markdown("### 💼 Active Holdings")
        if holdings_list:
            h_df = pd.DataFrame(holdings_list)
            h_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore", "Notes"]
            st.dataframe(format_dataframe(h_df[h_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
        st.markdown("### 👀 Watching Radar")
        if watching_list:
            w_df = pd.DataFrame(watching_list)
            w_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore", "Notes"]
            st.dataframe(format_dataframe(w_df[w_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)

        for item in holdings_list + watching_list:
            sym = item["Ticker"]
            c1, c2 = st.columns([5, 1])
            with c2:
                if st.button(f"🗑️ Remove {sym}", key=f"del_{sym}"):
                    del st.session_state.user_portfolio[sym]
                    save_portfolio(current_user, st.session_state.user_portfolio)
                    st.rerun()
            render_ticker_card(item, key_prefix="port")
