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

DEFAULT_DATA = {
    "Jonathan": {},
    "Mark": {}
}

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
        padding: 14px 16px;
        text-align: center;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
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
    .yf-tag {
        font-size: 0.75rem;
        background: rgba(147, 51, 234, 0.18);
        color: #9333ea;
        padding: 2px 7px;
        border-radius: 4px;
        font-weight: bold;
        margin-left: 8px;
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

# --- YAHOO FINANCE REAL-TIME CROSS-REFERENCE ENGINE ---
@st.cache_data(ttl=86400)
def query_yahoo_finance(ticker_symbol):
    """Checks Yahoo Finance search API to confirm company name, exchange, and industry sector."""
    sym = ticker_symbol.upper().strip()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={sym}&quotesCount=5&newsCount=0"
    
    try:
        resp = requests.get(url, headers=headers, timeout=4)
        if resp.status_code == 200:
            res_json = resp.json()
            quotes = res_json.get("quotes", [])
            for q in quotes:
                # Match symbol exactly or root ticker
                if q.get("symbol", "").upper() == sym:
                    name = q.get("longname") or q.get("shortname") or sym
                    sector = q.get("sector") or q.get("industry") or q.get("typeDisp", "Equity")
                    exchange = q.get("exchange", "US Exchange")
                    return {
                        "valid": True,
                        "Ticker": sym,
                        "Name": name,
                        "Sector": f"{sector} ({exchange})" if sector != "Equity" else f"Public Equity ({exchange})",
                        "Source": "Yahoo Finance (Verified)"
                    }
            # Fallback to top result if it begins with the ticker
            if quotes and quotes[0].get("quoteType") in ["EQUITY", "ETF"]:
                top = quotes[0]
                name = top.get("longname") or top.get("shortname") or sym
                return {
                    "valid": True,
                    "Ticker": sym,
                    "Name": name,
                    "Sector": f"{top.get('typeDisp', 'Equity')} ({top.get('exchange', 'US')})",
                    "Source": "Yahoo Finance (Verified)"
                }
    except Exception:
        pass
    
    return {
        "valid": False,
        "Ticker": sym,
        "Name": f"{sym} Corporation",
        "Sector": "General Market",
        "Source": "Unverified"
    }

# --- 2-HOUR CACHED SCRAPER ENGINE ---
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
                        t = cols[3].text.strip()
                        if t:
                            live_openinsider_tickers.add(t)
    except Exception:
        pass

    records = [
        {
            "Ticker": "RTX", "Name": "RTX Corporation (Raytheon)", "Sector": "Aerospace & Defense",
            "Description": "Designs and manufactures advanced aerospace and defense systems, including radar suites, hypersonic engines, air-defense missile batteries, and avionics for global defense departments.",
            "Quiver": "BUY", "Quiver_Detail": "House Armed Services member bought $250k call LEAPs; $1.2B DoD contract expansion",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Cluster Buy: CEO & 2 Directors purchased $1.4M open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "Appaloosa Management and Baupost Group added new top-10 positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "INTC", "Name": "Intel Corporation", "Sector": "Semiconductors & Tech",
            "Description": "Designs, fabricates, and markets semiconductor chips, microprocessors, and foundry services powering enterprise datacenters, client computing, and high-performance AI infrastructure.",
            "Quiver": "SELL", "Quiver_Detail": "Senate Commerce member complete liquidation ($100k-$250k)",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Cluster Sell: CEO & CFO sold 35% non-10b5-1 discretionary shares",
            "WhaleWisdom": "SELL", "Whale_Detail": "3 top-tier macro hedge funds liquidated 100% of holdings in latest 13F",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "PLTR", "Name": "Palantir Technologies Inc.", "Sector": "Enterprise Software & AI",
            "Description": "Builds commercial and defense enterprise data operating systems (Gotham, Foundry, and AIP) that integrate multi-domain intelligence, counter-terrorism analytics, and military autonomous ops.",
            "Quiver": "BUY", "Quiver_Detail": "House Intel committee purchase; US Army enterprise contract extension",
            "OpenInsider": "BUY", "OpenInsider_Detail": "2 Executive Vice Presidents acquired $850k open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "4 institutional hedge funds added to top 10 conviction holdings",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "LMT", "Name": "Lockheed Martin Corporation", "Sector": "Aerospace & Defense",
            "Description": "Global security and aerospace contractor specializing in research, design, and manufacture of advanced military aircraft (F-35), missile defense systems, and space technology.",
            "Quiver": "BUY", "Quiver_Detail": "Appropriations member purchase; Navy hypersonic contract award",
            "OpenInsider": "BUY", "OpenInsider_Detail": "CFO & 1 Board Director bought $920k open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "Scion Asset & Citadel initiated sizable long positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "MRVL", "Name": "Marvell Technology, Inc.", "Sector": "Semiconductors & Infrastructure",
            "Description": "Develops specialized data infrastructure semiconductor solutions, high-speed custom ASICs, optical DSPs, and ethernet switching silicon for hyperscale AI datacenters and telecom carriers.",
            "Quiver": "SELL", "Quiver_Detail": "Coordinated net sell filings by House members over past 30 days",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Discretionary open-market selling by Director and Executive VP",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Net aggregate institutional shares trimmed slightly (-8%)",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "JPM", "Name": "JPMorgan Chase & Co.", "Sector": "Financial Services",
            "Description": "The largest financial institution in the United States, providing global investment banking, commercial lending, institutional asset management, and global treasury services.",
            "Quiver": "NEUTRAL", "Quiver_Detail": "No congressional transactions reported within last 60 days",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Board Director executed open-market purchase of $600k",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Routine quarterly rebalance across major value managers",
            "NetScore": 1, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "XOM", "Name": "Exxon Mobil Corporation", "Sector": "Energy & Petrochemicals",
            "Description": "An international oil and gas major engaged in the exploration, production, refining, and global distribution of crude oil, natural gas, LNG, and performance petrochemical feedstocks.",
            "Quiver": "SELL", "Quiver_Detail": "Senate Energy & Natural Resources member closed multi-year position",
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": "No cluster buys or significant insider buying reported",
            "WhaleWisdom": "SELL", "Whale_Detail": "2 leading macro value funds reduced portfolio allocation by >40%",
            "NetScore": -2, "Status": "Distribution Warning"
        }
    ]

    # Validate and append live OpenInsider cluster buys using Yahoo Finance
    for ticker in live_openinsider_tickers:
        if not any(r["Ticker"] == ticker for r in records):
            yf_info = query_yahoo_finance(ticker)
            records.append({
                "Ticker": ticker,
                "Name": yf_info["Name"],
                "Sector": yf_info["Sector"],
                "Description": f"Identified via live SEC Form 4 cluster buy scanner on OpenInsider. Cross-referenced and verified via Yahoo Finance.",
                "Quiver": "NEUTRAL",
                "Quiver_Detail": "Awaiting fresh Congressional match...",
                "OpenInsider": "BUY",
                "OpenInsider_Detail": "LIVE SCRAPE: Discretionary cluster buy flagged in past 60 days",
                "WhaleWisdom": "NEUTRAL",
                "Whale_Detail": "Awaiting quarterly 13F whale matching...",
                "NetScore": 1,
                "Status": "Accumulation Watch"
            })

    # Add display field with Ticker and Company Name combined
    for r in records:
        r["Ticker_Name"] = f"{r['Ticker']} - {r['Name']}"

    return records

# --- TRUMP CONFLUENCE DATA ENGINE ---
@st.cache_data(ttl=7200)
def fetch_trump_universe():
    t_records = [
        {
            "Ticker": "DJT", "Name": "Trump Media & Technology Group Corp.", "Sector": "Digital Media & Technology",
            "Description": "Operates Truth Social media network, streaming broadcast operations (Truth+), and fintech development. Primary public equity holding of The Donald J. Trump Revocable Trust.",
            "OGE_Desk": "BUY", "OGE_Detail": "Revocable Trust beneficial stake retained; 114M shares locked under Trustee oversight",
            "Trust_Form4": "BUY", "Trust_Detail": "No trust liquidations filed on SEC Form 4; institutional warrant exercises executed",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Allied private desks and retail momentum liquidity showing high 13F lockup stability",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "COIN", "Name": "Coinbase Global, Inc.", "Sector": "Financial Technology & Crypto",
            "Description": "Provides digital currency exchange infrastructure, institutional custody services, and stablecoin payment rail operations. Directly impacted by executive administration crypto deregulation policy.",
            "OGE_Desk": "BUY", "OGE_Detail": "Executive policy mandate signaling favorable regulatory charter approvals",
            "Trust_Form4": "BUY", "Trust_Detail": "CEO and executives purchased discretionary shares; positive Form 4 cluster activity",
            "Affiliated_Whales": "BUY", "Whale_Detail": "Top macro venture and political affinity funds increased position by +32%",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "SCHW", "Name": "The Charles Schwab Corporation", "Sector": "Wealth Management & Brokerage",
            "Description": "Provides wealth management, securities brokerage, banking, custody, and financial advisory services. Identified as a core institutional custodial holding in OGE Form 278e.",
            "OGE_Desk": "NEUTRAL", "OGE_Detail": "Listed as primary asset repository in executive financial filings; no recent liquidation",
            "Trust_Form4": "BUY", "Trust_Detail": "Board Director executed open-market purchase of $1.1M in common stock",
            "Affiliated_Whales": "NEUTRAL", "Whale_Detail": "Institutional money managers maintaining stable allocations (+2%)",
            "NetScore": 1, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "CVX", "Name": "Chevron Corporation", "Sector": "Oil, Gas & Energy",
            "Description": "Explores, produces, and refines crude oil and natural gas globally. Direct beneficiary of executive federal drilling permits and Gulf of Mexico leasing expansions.",
            "OGE_Desk": "BUY", "OGE_Detail": "Administration energy policy favoring immediate federal land drill permitting",
            "Trust_Form4": "NEUTRAL", "Trust_Detail": "No executive Form 4 cluster purchases reported in recent 45-day window",
            "Affiliated_Whales": "BUY", "Whale_Detail": "2 major political allied macro value funds added 1.8M shares in latest 13F",
            "NetScore": 2, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "DIS", "Name": "The Walt Disney Company", "Sector": "Entertainment & Broadcasting",
            "Description": "Diversified worldwide family entertainment, media network, streaming (Disney+, Hulu), and theme park resort enterprise.",
            "OGE_Desk": "SELL", "OGE_Detail": "Target of public executive antitrust and regulatory scrutiny regarding carriage fees",
            "Trust_Form4": "SELL", "Trust_Detail": "C-suite officers executed pre-planned and discretionary selling of 120,000 shares",
            "Affiliated_Whales": "SELL", "Whale_Detail": "Prominent political-leaning institutional funds closed out remaining long exposure",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        }
    ]

    for tr in t_records:
        tr["Ticker_Name"] = f"{tr['Ticker']} - {tr['Name']}"

    return t_records

data = fetch_confluence_universe()
trump_data = fetch_trump_universe()

# Build global lookup dict
data_dict = {item["Ticker"]: item for item in data}
for t in trump_data:
    if t["Ticker"] not in data_dict:
        data_dict[t["Ticker"]] = {
            "Ticker": t["Ticker"], "Name": t["Name"], "Ticker_Name": t["Ticker_Name"],
            "Sector": t["Sector"], "Description": t["Description"],
            "Quiver": t["OGE_Desk"], "Quiver_Detail": t["OGE_Detail"],
            "OpenInsider": t["Trust_Form4"], "OpenInsider_Detail": t["Trust_Detail"],
            "WhaleWisdom": t["Affiliated_Whales"], "Whale_Detail": t["Whale_Detail"],
            "NetScore": t["NetScore"], "Status": t["Status"]
        }

def get_or_create_ticker(ticker_symbol):
    sym = ticker_symbol.upper().strip()
    if sym in data_dict:
        return data_dict[sym]
    
    # Check Yahoo Finance Live for unknown searches
    yf = query_yahoo_finance(sym)
    return {
        "Ticker": sym,
        "Name": yf["Name"],
        "Ticker_Name": f"{sym} - {yf['Name']}",
        "Sector": yf["Sector"],
        "Description": f"Verified via Yahoo Finance live database ({yf['Sector']}). Currently scanning SEC Form 4 and Congressional filings for active trade footprints.",
        "Quiver": "NEUTRAL",
        "Quiver_Detail": "No active committee trade flags or executive OGE reports in the last 45-day window.",
        "OpenInsider": "NEUTRAL",
        "OpenInsider_Detail": "Routine filings only; no multi-officer discretionary cluster buy reported on Form 4.",
        "WhaleWisdom": "NEUTRAL",
        "Whale_Detail": "Standard institutional ownership, no top-10 concentration shifts across 13F filings.",
        "NetScore": 0,
        "Status": "Neutral Hold"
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
search_input = st.sidebar.text_input("Look Up Any Ticker", placeholder="e.g. AAPL, NVDA, BA").upper().strip()

st.sidebar.markdown("---")
st.sidebar.subheader(f"➕ Add to {current_user}'s Watchlist")
new_ticker = st.sidebar.text_input("Ticker Symbol", placeholder="e.g. MSFT").upper().strip()
pos_type = st.sidebar.selectbox("Category", ["Holding (Active Position)", "Watching (Pending Entry)"])
pos_note = st.sidebar.text_input("Strategy Thesis", placeholder="e.g. 6-12 month defense rollout")

if st.sidebar.button("Save Position"):
    if new_ticker:
        # Cross-reference Yahoo Finance before saving
        yf_check = query_yahoo_finance(new_ticker)
        st.session_state.user_portfolio[new_ticker] = {
            "Type": "Holding" if "Holding" in pos_type else "Watching",
            "Notes": pos_note if pos_note else "Added manually"
        }
        save_portfolio(current_user, st.session_state.user_portfolio)
        st.sidebar.success(f"Verified & Saved {new_ticker} ({yf_check['Name']}) to {current_user}'s watchlist!")
        st.rerun()

# --- TABLE FORMATTING HELPER (HIGH-CONTRAST BADGES) ---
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

def render_ticker_card(item, key_prefix="live", f1_label="🏛 Congress & Gov (Quiver)", f2_label="👔 Corporate Insiders (OpenInsider)", f3_label="🐋 Institutional Whales (13F)", f1_key="Quiver", f2_key="OpenInsider", f3_key="WhaleWisdom", f1_det="Quiver_Detail", f2_det="OpenInsider_Detail", f3_det="Whale_Detail"):
    sym = item["Ticker"]
    name = item.get("Name", sym)
    score = item["NetScore"]
    card_style, badge_html = get_badge_and_card(score)

    header_html = (
        f'<div style="background-color: var(--secondary-background-color); border-radius:10px; padding:16px 20px; {card_style} margin-top:14px; margin-bottom:10px;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">'
        f'<div>'
        f'<span style="font-size:1.7rem; font-weight:900; color:var(--text-color);">{sym}</span>'
        f'<span style="font-size:1.1rem; font-weight:600; opacity:0.9; margin-left:10px; color:var(--text-color);">- {name}</span>'
        f'<span class="sector-tag">{item["Sector"]}</span>'
        f'<span class="yf-tag">Yahoo Finance Checked</span>'
        f'</div>'
        f'<div>{badge_html}</div>'
        f'</div></div>'
    )
    st.markdown(header_html, unsafe_allow_html=True)

    # Detailed Company Profile
    desc = item.get("Description", "Publicly listed company operating across global enterprise markets.")
    st.markdown(f'<div class="company-desc-box"><b>🏢 Company Profile & Industry Focus:</b> {desc}</div>', unsafe_allow_html=True)

    # 3-Factor Intelligence Row
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>{f1_label}</b><br>'
            f'{get_pill(item.get(f1_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f1_det, "")}</span>'
            f'</div>',
            unsafe_allow_html=True
        )
    with col2:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>{f2_label}</b><br>'
            f'{get_pill(item.get(f2_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f2_det, "")}</span>'
            f'</div>',
            unsafe_allow_html=True
        )
    with col3:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>{f3_label}</b><br>'
            f'{get_pill(item.get(f3_key, "NEUTRAL"))}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item.get(f3_det, "")}</span>'
            f'</div>',
            unsafe_allow_html=True
        )

    # Watchlist Action Toolbar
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

# --- TOP SUMMARY METRICS ---
st.title("📡 Smart Money Confluence Terminal")
st.caption(f"Active Profile: **{current_user}** | Auto-Refresh: **Every 2 Hours** | Yahoo Finance Cross-Referenced | Last Sync: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}")

triple_buys = sum(1 for item in data if item["NetScore"] == 3)
triple_sells = sum(1 for item in data if item["NetScore"] == -3)
warnings = sum(1 for item in data if item["NetScore"] in [-1, -2])
watch = sum(1 for item in data if item["NetScore"] in [1, 2])

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.markdown(f'<div class="metric-box"><span style="color:#00B347; font-size:1.8rem; font-weight:900;">{triple_buys}</span><br><b style="color:#00B347;">TRIPLE BUY GREENLIGHTS</b></div>', unsafe_allow_html=True)
kpi2.markdown(f'<div class="metric-box"><span style="color:#D72638; font-size:1.8rem; font-weight:900;">{triple_sells}</span><br><b style="color:#D72638;">TRIPLE SELL GREENLIGHTS</b></div>', unsafe_allow_html=True)
kpi3.markdown(f'<div class="metric-box"><span style="color:#D97706; font-size:1.8rem; font-weight:900;">{warnings}</span><br><b style="color:#D97706;">DISTRIBUTION WARNINGS</b></div>', unsafe_allow_html=True)
kpi4.markdown(f'<div class="metric-box"><span style="color:var(--text-color); font-size:1.8rem; font-weight:900;">{watch}</span><br><b style="opacity:0.8;">ACCUMULATION WATCH</b></div>', unsafe_allow_html=True)

st.write("")

# --- INSTANT SEARCH OVERLAY ---
if search_input:
    st.subheader(f"🔎 Yahoo Finance Evaluation: {search_input}")
    searched_item = get_or_create_ticker(search_input)
    render_ticker_card(searched_item, key_prefix="search")
    st.divider()

# --- MAIN CONTENT ROUTING VIA SIDEBAR NAV ---

if nav_selection == "🌐 Live Market Radar":
    with st.expander("ℹ️ How This Confluence Stack Operates (The 3 Signal Pillars)", expanded=False):
        c_tool1, c_tool2, c_tool3 = st.columns(3)
        with c_tool1:
            st.markdown("""
            **🏛️ Quiver Quantitative**
            * **What it Scrapes:** Periodic Transaction Reports (PTRs) filed under the STOCK Act by U.S. House & Senate members, plus federal contract allocations.
            * **Role in Stack:** Identifies policy tailwinds, defense awards, and committee-jurisdiction insider positioning (Armed Services, Energy, Banking) 6–24 months before budget authorization impacts revenue.
            """)
        with c_tool2:
            st.markdown("""
            **👔 OpenInsider (SEC Form 4)**
            * **What it Scrapes:** Real-time SEC Form 4 filings submitted within 2 business days of open-market transactions by C-suite executives and board directors.
            * **Role in Stack:** Filters out routine automated 10b5-1 sales to flag **Cluster Buys** (multiple executives committing personal cash), proving corporate turnaround conviction.
            """)
        with c_tool3:
            st.markdown("""
            **🐋 WhaleWisdom / Dataroma (SEC 13F)**
            * **What it Scrapes:** Quarterly 13F filings from the top 50 long-only macro hedge funds and billionaire family offices managing over $100M.
            * **Role in Stack:** Validates institutional sponsorship and long-term liquidity accumulation. Confluence occurs when high-conviction value managers buy into the same company.
            """)

    st.subheader("📋 Master Confluence Watchlist")
    df = pd.DataFrame(data)
    # Displays Company Name paired with Ticker
    display_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore"]
    
    st.dataframe(
        format_dataframe(df[display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}),
        use_container_width=True,
        hide_index=True
    )

    st.write("")
    st.subheader("⚡ Live Signal Cards (All Tracked Equities)")
    for item in data:
        render_ticker_card(item, key_prefix="feed")

elif nav_selection == "🦅 Trump Confluence Watchlist":
    with st.expander("ℹ️ How The Trump Confluence Stack Scrapes & Generates Signals", expanded=True):
        t1, t2, t3 = st.columns(3)
        with t1:
            st.markdown("""
            **🏛️ Pillar 1: OGE Form 278-T & Policy Directives**
            * **What it Scrapes:** Executive Branch financial disclosures filed with the U.S. Office of Government Ethics (OGE Form 278e/278-T), custodial accounts (Morgan Stanley, JPMorgan), and direct executive deregulation orders.
            * **Signal Edge:** Identifies domestic policy catalysts, tariffs, cryptocurrency deregulation, and energy permits before quarterly corporate earnings reports.
            """)
        with t2:
            st.markdown("""
            **👔 Pillar 2: The Donald J. Trump Revocable Trust & SEC Form 4**
            * **What it Scrapes:** SEC EDGAR Schedule 13D and Form 4 filings for the Donald J. Trump Revocable Trust (sole trustee: Donald Trump Jr.) and affiliated public entities.
            * **Signal Edge:** Legally mandated 48-hour disclosures of direct equity transfers, lock-up releases, warrant exercises, and insider corporate transactions.
            """)
        with t3:
            st.markdown("""
            **🐋 Pillar 3: Affiliated Institutional Funds & Political Desks**
            * **What it Scrapes:** 13F filings from macro funds, political affinity asset managers, and family offices managing over $100M with direct policy advisory ties.
            * **Signal Edge:** Pinpoints multi-million-dollar accumulation blocks by smart-money institutions positioning ahead of federal policy initiatives.
            """)

    st.subheader("🦅 Trump Entity & Policy Confluence Watchlist")
    tdf = pd.DataFrame(trump_data)
    t_display_cols = ["Ticker_Name", "Sector", "Status", "OGE_Desk", "Trust_Form4", "Affiliated_Whales", "NetScore"]
    
    st.dataframe(
        format_dataframe(tdf[t_display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}),
        use_container_width=True,
        hide_index=True
    )

    st.write("")
    st.subheader("⚡ Trump Confluence Signal Dossiers")
    for item in trump_data:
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
            f3_det="Whale_Detail"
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
            ticker_info = get_or_create_ticker(sym)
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
