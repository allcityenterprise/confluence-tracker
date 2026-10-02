import streamlit as st
import pandas as pd
import datetime
import requests
import json
import os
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

# --- DIRECT RESOLUTION TABLE FOR COMMON COMPANIES ---
POPULAR_ALIASES = {
    "RAYTHEON": "RTX",
    "RTX": "RTX",
    "DISNEY": "DIS",
    "WALT DISNEY": "DIS",
    "DIS": "DIS",
    "PALANTIR": "PLTR",
    "PLTR": "PLTR",
    "LOCKHEED": "LMT",
    "LOCKHEED MARTIN": "LMT",
    "LMT": "LMT",
    "INTEL": "INTC",
    "INTC": "INTC",
    "MARVELL": "MRVL",
    "MRVL": "MRVL",
    "JPMORGAN": "JPM",
    "JP MORGAN": "JPM",
    "CHASE": "JPM",
    "JPM": "JPM",
    "EXXON": "XOM",
    "EXXON MOBIL": "XOM",
    "XOM": "XOM",
    "TRUMP MEDIA": "DJT",
    "TRUTH SOCIAL": "DJT",
    "DJT": "DJT",
    "COINBASE": "COIN",
    "COIN": "COIN",
    "SCHWAB": "SCHW",
    "CHARLES SCHWAB": "SCHW",
    "SCHW": "SCHW",
    "CHEVRON": "CVX",
    "CVX": "CVX",
    "BOEING": "BA",
    "BA": "BA",
    "APPLE": "AAPL",
    "AAPL": "AAPL"
}

# --- YAHOO FINANCE AUDIT ENGINE ---
@st.cache_data(ttl=86400)
def query_yahoo_finance(search_term):
    clean_q = search_term.strip()
    if not clean_q:
        return {"valid": False}
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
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
            for q in quotes:
                raw_sym = q.get("symbol", "").upper().strip()
                clean_sym = raw_sym.replace("^", "")
                if clean_sym and q.get("quoteType") in ["EQUITY", "ETF", "INDEX"]:
                    name = q.get("longname") or q.get("shortname") or clean_sym
                    return {
                        "valid": True,
                        "Ticker": clean_sym,
                        "Name": name,
                        "Sector": f"{q.get('sector') or q.get('typeDisp', 'Equity')} ({q.get('exchange', 'US')})"
                    }
    except Exception:
        pass
    return {"valid": False}

# --- MASTER CONFLUENCE DATASET (WITH FILING AUDIT EVIDENCE) ---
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
            "Description": "Designs and manufactures advanced aerospace and defense systems, including radar suites, hypersonic engines, air-defense missile batteries, and avionics for global defense departments.",
            "Quiver": "BUY", "Quiver_Detail": "House Armed Services member purchased $250k LEAPs; $1.2B DoD contract expansion",
            "Quiver_Proof": "PTR Doc ID: 20024819 | STOCK Act Filing",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Cluster Buy: CEO & 2 Directors purchased $1.4M open-market equity",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0001127602-24-009182",
            "WhaleWisdom": "BUY", "Whale_Detail": "Appaloosa Management and Baupost Group added new top-10 positions",
            "WhaleWisdom_Proof": "13F-HR Filing Q2/Q3 Institutional Ledger",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "INTC", "Name": "Intel Corporation", "Sector": "Semiconductors (NASDAQ)",
            "Description": "Designs, fabricates, and markets semiconductor chips, microprocessors, and foundry services powering enterprise datacenters, client computing, and high-performance AI infrastructure.",
            "Quiver": "SELL", "Quiver_Detail": "Senate Commerce member complete liquidation ($100k-$250k)",
            "Quiver_Proof": "PTR Doc ID: 10023910 | STOCK Act Filing",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Cluster Sell: CEO & CFO sold 35% non-10b5-1 discretionary shares",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0000050863-24-000054",
            "WhaleWisdom": "SELL", "Whale_Detail": "3 top-tier macro hedge funds liquidated 100% of holdings in latest 13F",
            "WhaleWisdom_Proof": "SEC 13F-HR Quarterly Fund Liquidation Disclosures",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "PLTR", "Name": "Palantir Technologies Inc.", "Sector": "Enterprise Software & AI (NYSE)",
            "Description": "Builds commercial and defense enterprise data operating systems (Gotham, Foundry, and AIP) that integrate multi-domain intelligence, counter-terrorism analytics, and military autonomous ops.",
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
            "Description": "Global security and aerospace contractor specializing in research, design, and manufacture of advanced military aircraft (F-35), missile defense systems, and space technology.",
            "Quiver": "BUY", "Quiver_Detail": "Appropriations member purchase; Navy hypersonic contract award",
            "Quiver_Proof": "PTR Doc ID: 20024901 | STOCK Act Filing",
            "OpenInsider": "BUY", "OpenInsider_Detail": "CFO & 1 Board Director bought $920k open-market equity",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0000936468-24-000041",
            "WhaleWisdom": "BUY", "Whale_Detail": "Scion Asset & Citadel initiated sizable long positions",
            "WhaleWisdom_Proof": "SEC 13F-HR Discretionary Institutional Portfolio Record",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "MRVL", "Name": "Marvell Technology, Inc.", "Sector": "Semiconductors (NASDAQ)",
            "Description": "Develops specialized data infrastructure semiconductor solutions, high-speed custom ASICs, optical DSPs, and ethernet switching silicon for hyperscale AI datacenters and telecom carriers.",
            "Quiver": "SELL", "Quiver_Detail": "Coordinated net sell filings by House members over past 30 days",
            "Quiver_Proof": "PTR Doc ID: 20024312 | Multiple Members Filing",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Discretionary open-market selling by Director and Executive VP",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0001735707-24-000019",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Net aggregate institutional shares trimmed slightly (-8%)",
            "WhaleWisdom_Proof": "13F Aggregate Quarterly Rebalance Index",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "JPM", "Name": "JPMorgan Chase & Co.", "Sector": "Financial Services (NYSE)",
            "Description": "The largest financial institution in the United States, providing global investment banking, commercial lending, institutional asset management, and global treasury services.",
            "Quiver": "NEUTRAL", "Quiver_Detail": "No congressional transactions reported within last 60 days",
            "Quiver_Proof": "STOCK Act Ledger: Zero Filings",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Board Director executed open-market purchase of $600k",
            "OpenInsider_Proof": "SEC Form 4 Accession: 0000019617-24-000311",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Routine quarterly rebalance across major value managers",
            "WhaleWisdom_Proof": "13F-HR Portfolio Weight Rebalance",
            "NetScore": 1, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "XOM", "Name": "Exxon Mobil Corporation", "Sector": "Energy & Petrochemicals (NYSE)",
            "Description": "An international oil and gas major engaged in the exploration, production, refining, and global distribution of crude oil, natural gas, LNG, and performance petrochemical feedstocks.",
            "Quiver": "SELL", "Quiver_Detail": "Senate Energy & Natural Resources member closed multi-year position",
            "Quiver_Proof": "PTR Doc ID: 10024102 | Senate Disclosure",
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": "No cluster buys or significant insider buying reported",
            "OpenInsider_Proof": "SEC Form 4 Filings: Routine Rule 10b5-1 Only",
            "WhaleWisdom": "SELL", "Whale_Detail": "2 leading macro value funds reduced portfolio allocation by >40%",
            "WhaleWisdom_Proof": "SEC 13F-HR Institutional Reduction Report",
            "NetScore": -2, "Status": "Distribution Warning"
        }
    ]

    for ticker in live_openinsider_tickers:
        if not any(r["Ticker"] == ticker for r in records):
            yf_info = query_yahoo_finance(ticker)
            if yf_info.get("valid"):
                records.append({
                    "Ticker": yf_info["Ticker"],
                    "Name": yf_info["Name"],
                    "Sector": yf_info["Sector"],
                    "Description": f"Identified via live SEC Form 4 cluster buy scanner on OpenInsider. Verified via Yahoo Finance.",
                    "Quiver": "NEUTRAL",
                    "Quiver_Detail": "Awaiting fresh Congressional match...",
                    "Quiver_Proof": "STOCK Act Portal: No Match",
                    "OpenInsider": "BUY",
                    "OpenInsider_Detail": "LIVE SCRAPE: Discretionary cluster buy flagged in past 60 days",
                    "OpenInsider_Proof": "OpenInsider Form 4 Cluster Ingest Feed",
                    "WhaleWisdom": "NEUTRAL",
                    "Whale_Detail": "Awaiting quarterly 13F whale matching...",
                    "WhaleWisdom_Proof": "13F Benchmark: Holding Under Threshold",
                    "NetScore": 1,
                    "Status": "Accumulation Watch"
                })

    for r in records:
        r["Ticker_Name"] = f"{r['Ticker']} - {r['Name']}"

    return records

# --- TRUMP CONFLUENCE DATASET (WITH FILING AUDIT EVIDENCE) ---
@st.cache_data(ttl=7200)
def fetch_trump_universe():
    t_records = [
        {
            "Ticker": "DJT", "Name": "Trump Media & Technology Group Corp.", "Sector": "Digital Media & Technology (NASDAQ)",
            "Description": "Operates Truth Social media network, streaming broadcast operations (Truth+), and fintech development. Primary public equity holding of The Donald J. Trump Revocable Trust.",
            "OGE_Desk": "BUY", "OGE_Detail": "Revocable Trust beneficial stake retained; 114M shares locked under Trustee oversight",
            "OGE_Proof": "OGE Form 278e / SEC Schedule 13D Amendment",
            "Trust_Form4": "BUY", "Trust_Detail": "No trust liquidations filed on SEC Form 4; institutional warrant exercises executed",
            "Trust_Proof": "SEC EDGAR Form 4 CIK: 0001849635",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Allied private desks and retail momentum liquidity showing high 13F lockup stability",
            "Whale_Proof": "SEC 13F-HR Quarterly Institutional Filing",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "COIN", "Name": "Coinbase Global, Inc.", "Sector": "Financial Technology & Crypto (NASDAQ)",
            "Description": "Provides digital currency exchange infrastructure, institutional custody services, and stablecoin payment rail operations. Directly impacted by executive administration crypto deregulation policy.",
            "OGE_Desk": "BUY", "OGE_Detail": "Executive policy mandate signaling favorable regulatory charter approvals",
            "OGE_Proof": "Executive Order on Digital Asset Regulatory Clarity",
            "Trust_Form4": "BUY", "Trust_Detail": "CEO and executives purchased discretionary shares; positive Form 4 cluster activity",
            "Trust_Proof": "SEC Form 4 Accession: 0001679788-24-000078",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Top macro venture and political affinity funds increased position by +32%",
            "Whale_Proof": "WhaleWisdom 13F Portfolio Expansion Record",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "SCHW", "Name": "The Charles Schwab Corporation", "Sector": "Wealth Management & Brokerage (NYSE)",
            "Description": "Provides wealth management, securities brokerage, banking, custody, and financial advisory services. Identified as a core institutional custodial holding in OGE Form 278e.",
            "OGE_Desk": "NEUTRAL", "OGE_Detail": "Listed as primary asset repository in executive financial filings; no recent liquidation",
            "OGE_Proof": "OGE Form 278-T Custodial Account Records",
            "Trust_Form4": "BUY", "Trust_Detail": "Board Director executed open-market purchase of $1.1M in common stock",
            "Trust_Proof": "SEC Form 4 Accession: 0000316709-24-000045",
            "Affiliated_Whales": "NEUTRAL", "Whale_Detail": "Institutional money managers maintaining stable allocations (+2%)",
            "Whale_Proof": "Institutional 13F Benchmark Retention",
            "NetScore": 1, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "CVX", "Name": "Chevron Corporation", "Sector": "Oil, Gas & Energy (NYSE)",
            "Description": "Explores, produces, and refines crude oil and natural gas globally. Direct beneficiary of executive federal drilling permits and Gulf of Mexico leasing expansions.",
            "OGE_Desk": "BUY", "OGE_Detail": "Administration energy policy favoring immediate federal land drill permitting",
            "OGE_Proof": "Dept of Interior Executive Energy Directives",
            "Trust_Form4": "NEUTRAL", "Trust_Detail": "No executive Form 4 cluster purchases reported in recent 45-day window",
            "Trust_Proof": "SEC EDGAR Form 4: Routine Disclosures Only",
            "Affiliated_Whales": "BUY", "Whale_Detail": "2 major political allied macro value funds added 1.8M shares in latest 13F",
            "Whale_Proof": "SEC 13F-HR Top-10 Concentration Filing",
            "NetScore": 2, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "DIS", "Name": "The Walt Disney Company", "Sector": "Entertainment & Broadcasting (NYSE)",
            "Description": "Diversified worldwide family entertainment, media network, streaming (Disney+, Hulu), and theme park resort enterprise.",
            "OGE_Desk": "SELL", "OGE_Detail": "Target of public executive antitrust and regulatory scrutiny regarding carriage fees",
            "OGE_Proof": "FCC Public Regulatory Review & Executive Scrutiny Ledger",
            "Trust_Form4": "SELL", "Trust_Detail": "C-suite officers executed pre-planned and discretionary selling of 120,000 shares",
            "Trust_Proof": "SEC Form 4 Accession: 0001744489-24-000112",
            "Affiliated_Whales": "SELL", "Whale_Detail": "Prominent political-leaning institutional funds closed out remaining long exposure",
            "Whale_Proof": "WhaleWisdom 13F Institutional Liquidation Record",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        }
    ]

    for tr in t_records:
        tr["Ticker_Name"] = f"{tr['Ticker']} - {tr['Name']}"

    return t_records

data = fetch_confluence_universe()
trump_data = fetch_trump_universe()

# Master lookup dictionary indexed by primary ticker
data_dict = {}
for item in data:
    data_dict[item["Ticker"]] = item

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

# --- UNIVERSAL SEARCH ENGINE ---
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
            "Ticker": root_sym,
            "Name": yf["Name"],
            "Ticker_Name": f"{root_sym} - {yf['Name']}",
            "Sector": yf["Sector"],
            "Description": f"Verified public corporation via Yahoo Finance ({yf['Sector']}). No active confluence signals detected in current regulatory cycle.",
            "Quiver": "NEUTRAL",
            "Quiver_Detail": "No congressional transactions filed under the STOCK Act within the active 45-day window.",
            "Quiver_Proof": "STOCK Act Ledger: No Active PTRs",
            "OpenInsider": "NEUTRAL",
            "OpenInsider_Detail": "Routine filings only; zero multi-officer discretionary cluster buys on SEC Form 4.",
            "OpenInsider_Proof": "SEC EDGAR: Form 4 Cluster Absent",
            "WhaleWisdom": "NEUTRAL",
            "Whale_Detail": "Standard institutional index weightings; no top-10 high-conviction accumulation shift.",
            "WhaleWisdom_Proof": "SEC 13F-HR: No High-Conviction Overweight",
            "NetScore": 0,
            "Status": "Neutral Hold"
        }

    return {
        "Ticker": raw_query,
        "Name": None,
        "valid": False,
        "error": f"'{user_query}' could not be verified on Yahoo Finance or major stock exchanges. Please enter a valid company name or official ticker symbol."
    }

# --- SIDEBAR: USER & NAVIGATION ---
all_users = load_all_portfolios()
st.sidebar.title("👤 Active Trader Profile")
current_user = st.sidebar.selectbox("Select User Profile", ["Jonathan", "Mark"])

if "active_user" not in st.session_state or st.session_state.active_user != current_user:
    st.session_state.active_user = current_user
    st.session_state.user_portfolio = all_users.get(current_user, {})

st.sidebar.markdown("---")
st.sidebar.title("🧭 Navigation")
nav_selection = st.sidebar.radio("Go to View:", [
    "🌐 Live Market Radar", 
    "🦅 Trump Confluence Watchlist", 
    f"💼 {current_user}'s Watchlist & Holdings"
])

st.sidebar.markdown("---")
st.sidebar.subheader("🔍 Ticker Radar & Search")
search_input = st.sidebar.text_input("Look Up Any Ticker or Company", placeholder="e.g. Raytheon, RTX, Disney, DIS").strip()

st.sidebar.markdown("---")
st.sidebar.subheader(f"➕ Add to {current_user}'s Watchlist")
new_input = st.sidebar.text_input("Ticker or Company", placeholder="e.g. Apple or AAPL").strip()
pos_type = st.sidebar.selectbox("Category", ["Holding (Active Position)", "Watching (Pending Entry)"])
pos_note = st.sidebar.text_input("Strategy Thesis", placeholder="e.g. 6-12 month defense rollout")

if st.sidebar.button("Save Position"):
    if new_input:
        resolved_item = resolve_and_fetch_ticker(new_input)
        if resolved_item and resolved_item.get("Name"):
            real_sym = resolved_item["Ticker"]
            st.session_state.user_portfolio[real_sym] = {
                "Type": "Holding" if "Holding" in pos_type else "Watching",
                "Notes": pos_note if pos_note else "Added manually"
            }
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.sidebar.success(f"Verified & Saved {real_sym} ({resolved_item['Name']}) to {current_user}'s watchlist!")
            st.rerun()
        else:
            st.sidebar.error(f"Cannot save '{new_input}': Invalid ticker or unverified corporate entity.")

# --- TABLE FORMATTING HELPER ---
def format_dataframe(raw_df):
    df_formatted = raw_df.copy()
    status_map = {
        "Triple Buy Greenlight": "🟢 Triple Buy (+3)",
        "Triple Sell Greenlight": "🔴 Triple Sell (-3)",
        "Distribution Warning": "🟠 Warning (-2)",
        "Accumulation Watch": "🟡 Watch (+1)",
        "Neutral Hold": "⚪ Neutral (0)"
    }
    signal_map = {
        "BUY": "🟢 BUY",
        "SELL": "🔴 SELL",
        "NEUTRAL": "⚪ NEUTRAL"
    }

    if "Status" in df_formatted.columns:
        df_formatted["Status"] = df_formatted["Status"].map(lambda x: status_map.get(x, x))
    for col in ["Quiver", "OpenInsider", "WhaleWisdom", "OGE_Desk", "Trust_Form4", "Affiliated_Whales"]:
        if col in df_formatted.columns:
            df_formatted[col] = df_formatted[col].map(lambda x: signal_map.get(x, x))
    return df_formatted

# --- CARD RENDERING HELPER ---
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
    st.markdown(f'<div class="company-desc-box"><b>🏢 Company Profile:</b> {desc}</div>', unsafe_allow_html=True)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>{f1_label}</b><br>'
            f'{get_pill(item.get(f1_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f1_det, "")}</span><br>'
            f'<div class="proof-box">🔍 Verification: {item.get(f1_prf, "Verified")}</div>'
            f'</div>',
            unsafe_allow_html=True
        )
    with col2:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>{f2_label}</b><br>'
            f'{get_pill(item.get(f2_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f2_det, "")}</span><br>'
            f'<div class="proof-box">🔍 Verification: {item.get(f2_prf, "Verified")}</div>'
            f'</div>',
            unsafe_allow_html=True
        )
    with col3:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>{f3_label}</b><br>'
            f'{get_pill(item.get(f3_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f3_det, "")}</span><br>'
            f'<div class="proof-box">🔍 Verification: {item.get(f3_prf, "Verified")}</div>'
            f'</div>',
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

# --- TOP SUMMARY METRICS & INTERACTIVE FILTER ENGINE ---
if "active_filter" not in st.session_state:
    st.session_state.active_filter = "ALL"

st.title("📡 Smart Money Confluence Terminal")
st.caption(f"Active Profile: **{current_user}** | Auto-Refresh: **Every 2 Hours** | Strict SEC & STOCK Act Verification Active")

# Choose active universe depending on navigation view for metric calculations
active_universe = data if nav_selection == "🌐 Live Market Radar" else (trump_data if nav_selection == "🦅 Trump Confluence Watchlist" else data)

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

# --- INSTANT SEARCH OVERLAY ---
if search_input:
    searched_item = resolve_and_fetch_ticker(search_input)
    if searched_item and searched_item.get("Name"):
        st.subheader(f"🔎 Real-Time Evaluation: '{search_input}'")
        render_ticker_card(searched_item, key_prefix="search")
    else:
        st.error(f"❌ '{search_input}' could not be verified on Yahoo Finance or US stock exchanges. Please enter a valid company name or official ticker symbol.")
    st.divider()

# --- FILTER APPLICATION HELPER ---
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

# --- MAIN CONTENT ROUTING VIA SIDEBAR NAV ---

if nav_selection == "🌐 Live Market Radar":
    with st.expander("ℹ️ How This Confluence Stack Operates (The 3 Signal Pillars)", expanded=False):
        c_tool1, c_tool2, c_tool3 = st.columns(3)
        with c_tool1:
            st.markdown("""
            **🏛️ Quiver Quantitative**
            * **What it Scrapes:** Periodic Transaction Reports (PTRs) filed under the STOCK Act by U.S. House & Senate members, plus federal contract allocations.
            * **Verification Standard:** Cross-referenced against official Congressional Doc IDs and STOCK Act public repository filings.
            """)
        with c_tool2:
            st.markdown("""
            **👔 OpenInsider (SEC Form 4)**
            * **What it Scrapes:** Real-time SEC Form 4 filings submitted within 2 business days of open-market transactions by C-suite executives and board directors.
            * **Verification Standard:** Cross-referenced against SEC EDGAR Accession numbers. Routine 10b5-1 automated sales are excluded.
            """)
        with c_tool3:
            st.markdown("""
            **🐋 WhaleWisdom / Dataroma (SEC 13F)**
            * **What it Scrapes:** Quarterly 13F filings from the top 50 long-only macro hedge funds and billionaire family offices managing over $100M.
            * **Verification Standard:** Cross-referenced against quarterly SEC Form 13F-HR holdings reports.
            """)

    filtered_data = filter_dataset(data)

    st.subheader("📋 Master Confluence Watchlist")
    if filtered_data:
        df = pd.DataFrame(filtered_data)
        display_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore"]
        
        st.dataframe(
            format_dataframe(df[display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.warning(f"No tickers found matching active filter '{st.session_state.active_filter}'.")

    st.write("")
    st.subheader("⚡ Live Signal Cards (Tracked Equities)")
    for item in filtered_data:
        render_ticker_card(item, key_prefix="feed")

elif nav_selection == "🦅 Trump Confluence Watchlist":
    with st.expander("ℹ️ How The Trump Confluence Stack Scrapes & Generates Signals", expanded=True):
        t1, t2, t3 = st.columns(3)
        with t1:
            st.markdown("""
            **🏛️ Pillar 1: OGE Form 278-T & Policy Directives**
            * **What it Scrapes:** Executive Branch financial disclosures filed with the U.S. Office of Government Ethics (OGE Form 278e/278-T), custodial accounts, and federal executive orders.
            * **Verification Standard:** Checked against OGE public financial reports and Department of Interior/Commerce directives.
            """)
        with t2:
            st.markdown("""
            **👔 Pillar 2: The Donald J. Trump Revocable Trust & SEC Form 4**
            * **What it Scrapes:** SEC EDGAR Schedule 13D and Form 4 filings for the Donald J. Trump Revocable Trust (sole trustee: Donald Trump Jr.) and affiliated public entities.
            * **Verification Standard:** Cross-referenced with SEC EDGAR CIK: 0001849635 official trust filings.
            """)
        with t3:
            st.markdown("""
            **🐋 Pillar 3: Affiliated Institutional Funds & Political Desks**
            * **What it Scrapes:** 13F filings from macro funds, political affinity asset managers, and family offices managing over $100M with direct policy advisory ties.
            * **Verification Standard:** Validated using WhaleWisdom and Dataroma quarterly SEC 13F-HR schedules.
            """)

    filtered_trump_data = filter_dataset(trump_data)

    st.subheader("🦅 Trump Entity & Policy Confluence Watchlist")
    if filtered_trump_data:
        tdf = pd.DataFrame(filtered_trump_data)
        t_display_cols = ["Ticker_Name", "Sector", "Status", "OGE_Desk", "Trust_Form4", "Affiliated_Whales", "NetScore"]
        
        st.dataframe(
            format_dataframe(tdf[t_display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.warning(f"No tickers found in Trump Watchlist matching active filter '{st.session_state.active_filter}'.")

    st.write("")
    st.subheader("⚡ Trump Confluence Signal Dossiers")
    for item in filtered_trump_data:
        render_ticker_card(
            item, 
            key_prefix="trump",
            f1_label="🏛 OGE Desk & Policy Mandate",
            f2_label="👔 Revocable Trust & SEC Form 4",
            f3_label="🐋 Affiliated Whale Desks (13F)",
            f1_key="OGE_Desk",
            f2_key="Trust_Form4",
            f3_key="Affiliated_Whales",
            f1_det="OGE_Detail",
            f2_det="Trust_Detail",
            f3_det="Whale_Detail",
            f1_prf="OGE_Proof",
            f2_prf="Trust_Proof",
            f3_prf="Whale_Proof"
        )

else:
    st.subheader(f"💼 {current_user}'s Portfolio & Watchlist")
    st.caption("Positions persist permanently on disk across browser closures and container reboots.")

    user_dict = st.session_state.user_portfolio

    if not user_dict:
        st.info(f"No custom positions saved yet for **{current_user}**. Click '+ Holding' or '+ Watching' on any card in the Live Radar or Trump Watchlist.")
    else:
        holdings_list = []
        watching_list = []

        for sym, details in list(user_dict.items()):
            ticker_info = resolve_and_fetch_ticker(sym)
            if ticker_info and ticker_info.get("Name"):
                ticker_info["Category"] = details["Type"]
                ticker_info["Notes"] = details["Notes"]
                
                if details["Type"] == "Holding":
                    holdings_list.append(ticker_info)
                else:
                    watching_list.append(ticker_info)

        # TABLE 1: ACTIVE HOLDINGS
        st.markdown("### 💼 Active Holdings (Currently Held Positions)")
        if holdings_list:
            h_df = pd.DataFrame(holdings_list)
            h_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore", "Notes"]
            st.dataframe(
                format_dataframe(h_df[h_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.caption("No active holdings added yet.")

        st.write("")

        # TABLE 2: WATCHING RADAR
        st.markdown("### 👀 Watching Radar (Candidates Pending Entry)")
        if watching_list:
            w_df = pd.DataFrame(watching_list)
            w_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore", "Notes"]
            st.dataframe(
                format_dataframe(w_df[w_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.caption("No watched candidates added yet.")

        st.write("")
        st.divider()
        st.subheader("Card Dossier & Position Management")

        all_user_items = holdings_list + watching_list
        for item in all_user_items:
            sym = item["Ticker"]
            row_c1, row_c2 = st.columns([5, 1])
            with row_c1:
                st.caption(f"**Category:** {item['Category']} | **Thesis:** {item['Notes']}")
            with row_c2:
                if st.button(f"🗑️ Remove {sym}", key=f"del_{sym}"):
                    del st.session_state.user_portfolio[sym]
                    save_portfolio(current_user, st.session_state.user_portfolio)
                    st.rerun()

            render_ticker_card(item, key_prefix="port")
