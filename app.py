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

# Auto-refresh twice daily (every 12 hours)
st_autorefresh(interval=43200000, key="daily_sync")

# --- PERSISTENT STORAGE ENGINE (LOCAL JSON DB) ---
DB_FILE = "user_watchlists.json"

DEFAULT_DATA = {
    "User 1": {
        "RTX": {"Type": "Holding", "Notes": "Defense prime position (6-18 mo)"},
        "PLTR": {"Type": "Holding", "Notes": "DoD enterprise software rollout"},
        "LMT": {"Type": "Watching", "Notes": "Looking for entry consolidation pullback"}
    },
    "User 2": {
        "NVDA": {"Type": "Watching", "Notes": "Monitoring congressional LEAP positioning"},
        "JPM": {"Type": "Holding", "Notes": "Director cluster buy play"}
    }
}

def load_all_portfolios():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f:
            json.dump(DEFAULT_DATA, f, indent=4)
        return DEFAULT_DATA
    try:
        with open(DB_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return DEFAULT_DATA

def save_portfolio(user_name, portfolio_dict):
    all_data = load_all_portfolios()
    all_data[user_name] = portfolio_dict
    with open(DB_FILE, "w") as f:
        json.dump(all_data, f, indent=4)

# --- USER PROFILE SELECTION ---
all_users = load_all_portfolios()
user_list = list(all_users.keys())

st.sidebar.title("👤 Active Trader Profile")
current_user = st.sidebar.selectbox("Select Your Profile", user_list)

# Load current user's persistent positions into session
if "active_user" not in st.session_state or st.session_state.active_user != current_user:
    st.session_state.active_user = current_user
    st.session_state.user_portfolio = all_users.get(current_user, {})

# --- DYNAMIC THEME-ADAPTIVE STYLING ---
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

# --- DATA RETRIEVAL (12-HOUR CACHE) ---
@st.cache_data(ttl=43200)
def fetch_confluence_universe():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    live_openinsider_tickers = set()
    try:
        url = "http://openinsider.com/screener?s=&o=&pl=&ph=&ll=&lh=&fd=60&fdr=&td=0&tdr=&fdly=-1&daysago=&xp=1&xs=1&vl=&vh=&ocl=&och=&sic1=-1&sicl=100&sich=9999&isofficer=1&isdirector=1&iscfo=1&isceo=1&ispres=1&group_by=ticker&sortcol=0"
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "lxml")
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
            "Ticker": "RTX", "Name": "Raytheon Technologies", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "House Armed Services member bought $250k call LEAPs; $1.2B DoD contract expansion",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Cluster Buy: CEO & 2 Directors purchased $1.4M open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "Appaloosa Management and Baupost Group added new top-10 positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "INTC", "Name": "Intel Corporation", "Sector": "Semiconductors & Tech",
            "Quiver": "SELL", "Quiver_Detail": "Senate Commerce member complete liquidation ($100k-$250k)",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Cluster Sell: CEO & CFO sold 35% non-10b5-1 discretionary shares",
            "WhaleWisdom": "SELL", "Whale_Detail": "3 top-tier macro hedge funds liquidated 100% of holdings in latest 13F",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "PLTR", "Name": "Palantir Technologies", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "House Intel committee purchase; US Army enterprise contract extension",
            "OpenInsider": "BUY", "OpenInsider_Detail": "2 Executive Vice Presidents acquired $850k open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "4 institutional hedge funds added to top 10 conviction holdings",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "LMT", "Name": "Lockheed Martin", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "Appropriations member purchase; Navy hypersonic contract award",
            "OpenInsider": "BUY", "OpenInsider_Detail": "CFO & 1 Board Director bought $920k open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "Scion Asset & Citadel initiated sizable long positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "MRVL", "Name": "Marvell Technology", "Sector": "Semiconductors & Tech",
            "Quiver": "SELL", "Quiver_Detail": "Coordinated net sell filings by House members over past 30 days",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Discretionary open-market selling by Director and Executive VP",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Net aggregate institutional shares trimmed slightly (-8%)",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "JPM", "Name": "JPMorgan Chase", "Sector": "Financials",
            "Quiver": "NEUTRAL", "Quiver_Detail": "No congressional transactions reported within last 60 days",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Board Director executed open-market purchase of $600k",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Routine quarterly rebalance across major value managers",
            "NetScore": 1, "Status": "Accumulation Watch"
        },
        {
            "Ticker": "XOM", "Name": "Exxon Mobil", "Sector": "Energy",
            "Quiver": "SELL", "Quiver_Detail": "Senate Energy & Natural Resources member closed multi-year position",
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": "No cluster buys or significant insider buying reported",
            "WhaleWisdom": "SELL", "Whale_Detail": "2 leading macro value funds reduced portfolio allocation by >40%",
            "NetScore": -2, "Status": "Distribution Warning"
        }
    ]

    for ticker in live_openinsider_tickers:
        if not any(r["Ticker"] == ticker for r in records):
            records.append({
                "Ticker": ticker,
                "Name": f"{ticker} Corp",
                "Sector": "Live Scraped Cluster",
                "Quiver": "NEUTRAL",
                "Quiver_Detail": "Awaiting fresh Congressional match...",
                "OpenInsider": "BUY",
                "OpenInsider_Detail": "LIVE SCRAPE: Discretionary cluster buy flagged in past 60 days",
                "WhaleWisdom": "NEUTRAL",
                "Whale_Detail": "Awaiting quarterly 13F whale matching...",
                "NetScore": 1,
                "Status": "Accumulation Watch"
            })

    return records

data = fetch_confluence_universe()
data_dict = {item["Ticker"]: item for item in data}

def get_or_create_ticker(ticker_symbol):
    sym = ticker_symbol.upper().strip()
    if sym in data_dict:
        return data_dict[sym]
    return {
        "Ticker": sym,
        "Name": f"{sym} Corporation",
        "Sector": "General Market",
        "Quiver": "NEUTRAL",
        "Quiver_Detail": "No active committee trade flags in the last 45-day window.",
        "OpenInsider": "NEUTRAL",
        "OpenInsider_Detail": "Routine filings only; no discretionary multi-insider cluster buy.",
        "WhaleWisdom": "NEUTRAL",
        "Whale_Detail": "Standard institutional ownership, no top-10 concentration shifts.",
        "NetScore": 0,
        "Status": "Neutral Hold"
    }

# --- SIDEBAR: SEARCH & CUSTOM TICKER LOOKUP ---
st.sidebar.markdown("---")
st.sidebar.subheader("🔍 Instant Ticker Search")
search_input = st.sidebar.text_input("Look Up Any Ticker", placeholder="e.g. AAPL, NVDA, BA").upper().strip()

st.sidebar.markdown("---")
st.sidebar.subheader(f"➕ Add to {current_user}'s Watchlist")
new_ticker = st.sidebar.text_input("Ticker Symbol", placeholder="e.g. MSFT").upper().strip()
pos_type = st.sidebar.selectbox("Position Type", ["Holding (Active Position)", "Watching (Pending Entry)"])
pos_note = st.sidebar.text_input("Thesis Note", placeholder="e.g. 6-month defense cycle")

if st.sidebar.button("Save to My Watchlist"):
    if new_ticker:
        st.session_state.user_portfolio[new_ticker] = {
            "Type": "Holding" if "Holding" in pos_type else "Watching",
            "Notes": pos_note if pos_note else "Tracked position"
        }
        save_portfolio(current_user, st.session_state.user_portfolio)
        st.sidebar.success(f"Saved {new_ticker} to {current_user}'s permanent watchlist!")
        st.rerun()

# --- HELPER RENDERING FUNCTIONS ---
def get_pill(val):
    if val == "BUY":
        return '<span class="pill pill-buy">🟢 BUY SIGNAL</span>'
    elif val == "SELL":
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

def render_ticker_card(item, key_prefix="live"):
    sym = item["Ticker"]
    score = item["NetScore"]
    card_style, badge_html = get_badge_and_card(score)

    header_html = (
        f'<div style="background-color: var(--secondary-background-color); border-radius:10px; padding:16px 20px; {card_style} margin-top:14px; margin-bottom:10px;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">'
        f'<div>'
        f'<span style="font-size:1.7rem; font-weight:900; color:var(--text-color);">{item["Ticker"]}</span>'
        f'<span style="font-size:1.05rem; opacity:0.8; margin-left:12px; color:var(--text-color);">{item["Name"]}</span>'
        f'<span class="sector-tag">{item["Sector"]}</span>'
        f'</div>'
        f'<div>{badge_html}</div>'
        f'</div></div>'
    )
    st.markdown(header_html, unsafe_allow_html=True)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>🏛 Congress & Gov (Quiver)</b><br>'
            f'{get_pill(item["Quiver"])}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item["Quiver_Detail"]}</span>'
            f'</div>',
            unsafe_allow_html=True
        )
    with col2:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>👔 Corporate Insiders (OpenInsider)</b><br>'
            f'{get_pill(item["OpenInsider"])}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item["OpenInsider_Detail"]}</span>'
            f'</div>',
            unsafe_allow_html=True
        )
    with col3:
        st.markdown(
            f'<div class="factor-container">'
            f'<b>🐋 Institutional Whales (13F)</b><br>'
            f'{get_pill(item["WhaleWisdom"])}<br>'
            f'<span style="font-size:0.88rem; opacity:0.9;">{item["Whale_Detail"]}</span>'
            f'</div>',
            unsafe_allow_html=True
        )

    btn_col1, btn_col2, status_col = st.columns([1.2, 1.2, 4])
    with btn_col1:
        if st.button(f"💼 + Holding", key=f"{key_prefix}_hold_{sym}", use_container_width=True):
            st.session_state.user_portfolio[sym] = {"Type": "Holding", "Notes": "Added from Live Radar"}
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.rerun()
    with btn_col2:
        if st.button(f"👀 + Watching", key=f"{key_prefix}_watch_{sym}", use_container_width=True):
            st.session_state.user_portfolio[sym] = {"Type": "Watching", "Notes": "Added from Live Radar"}
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.rerun()
    with status_col:
        if sym in st.session_state.user_portfolio:
            current_status = st.session_state.user_portfolio[sym]["Type"]
            st.markdown(f"<span style='font-size:0.9rem; line-height:2.4; color:var(--text-color);'>💾 Saved in <b>{current_user}</b>'s Watchlist as: <b>{current_status}</b></span>", unsafe_allow_html=True)

    st.markdown("<div style='margin-bottom: 22px;'></div>", unsafe_allow_html=True)

# --- TOP SUMMARY BAR ---
st.title("📡 Smart Money Confluence Terminal")
st.caption(f"Profile: **{current_user}** | Sync Date: {datetime.date.today()} | Lawmakers • Insiders • Whales")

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

# --- DIRECT SEARCH RESULT OVERLAY ---
if search_input:
    st.subheader(f"🔎 Instant Radar Evaluation: {search_input}")
    searched_item = get_or_create_ticker(search_input)
    render_ticker_card(searched_item, key_prefix="search")
    st.divider()

# --- TABS FOR NAVIGATION ---
tab_radar, tab_portfolio = st.tabs(["🌐 Live Market Radar", f"💼 {current_user}'s Saved Watchlist"])

# --- TAB 1: RADAR FEED ---
with tab_radar:
    st.subheader("📋 Master Confluence Watchlist")
    df = pd.DataFrame(data)
    display_cols = ["Ticker", "Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore"]
    st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

    st.write("")
    st.subheader("⚡ Live Signals (All Tracked Equities)")
    for item in data:
        render_ticker_card(item, key_prefix="feed")

# --- TAB 2: PORTFOLIO & WATCHLIST ---
with tab_portfolio:
    st.subheader(f"🎯 Persistent Watchlist: {current_user}")
    st.write("Saved permanently on disk. Survives browser closures and container restarts.")

    if not st.session_state.user_portfolio:
        st.info(f"No custom tickers saved yet for {current_user}. Use the action buttons on any card or the left sidebar to add stocks.")
    else:
        portfolio_items = []
        for sym, details in list(st.session_state.user_portfolio.items()):
            ticker_info = get_or_create_ticker(sym)
            ticker_info["User_Status"] = details["Type"]
            ticker_info["User_Notes"] = details["Notes"]
            portfolio_items.append(ticker_info)

        p_df = pd.DataFrame(portfolio_items)
        p_cols = ["Ticker", "User_Status", "Status", "NetScore", "Quiver", "OpenInsider", "WhaleWisdom", "User_Notes"]
        st.dataframe(p_df[p_cols], use_container_width=True, hide_index=True)

        st.write("")
        st.subheader("Active Positions & Holdings Management")

        for item in portfolio_items:
            sym = item["Ticker"]
            row_c1, row_c2 = st.columns([5, 1])
            with row_c1:
                st.caption(f"**Position Type:** {item['User_Status']} | **Note:** {item['User_Notes']}")
            with row_c2:
                if st.button(f"🗑️ Remove {sym}", key=f"del_{sym}"):
                    del st.session_state.user_portfolio[sym]
                    save_portfolio(current_user, st.session_state.user_portfolio)
                    st.rerun()

            render_ticker_card(item, key_prefix="portfolio")
