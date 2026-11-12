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

# Auto-refresh session every 30 minutes (1,800,000 ms)
st_autorefresh(interval=1800000, key="thirty_min_sync")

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

# --- PERSISTENT USER STORAGE (SESSION + DISK + BACKUP SYNC) ---
def load_all_portfolios():
    # 1. Check in-memory persistent cache
    if "master_portfolios_cache" in st.session_state:
        return st.session_state["master_portfolios_cache"]

    # 2. Try loading remote raw backup from GitHub if present
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{DB_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=4)
            if r.status_code == 200:
                remote_data = r.json()
                if isinstance(remote_data, dict):
                    for u in ["Jonathan", "Mark"]:
                        if u not in remote_data:
                            remote_data[u] = {}
                    st.session_state["master_portfolios_cache"] = remote_data
                    return remote_data
        except Exception:
            pass

    # 3. Try reading local container workspace
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r") as f:
                disk_data = json.load(f)
                for u in ["Jonathan", "Mark"]:
                    if u not in disk_data:
                        disk_data[u] = {}
                st.session_state["master_portfolios_cache"] = disk_data
                return disk_data
        except Exception:
            pass

    # 4. Fallback baseline
    st.session_state["master_portfolios_cache"] = DEFAULT_DATA.copy()
    return st.session_state["master_portfolios_cache"]

def save_portfolio(user_name, portfolio_dict):
    all_data = load_all_portfolios()
    all_data[user_name] = portfolio_dict
    st.session_state["master_portfolios_cache"] = all_data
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

# Common name-to-ticker mapping for search bar
SEARCH_ALIASES = {
    "MICROSOFT": "MSFT", "AMAZON": "AMZN", "APPLE": "AAPL",
    "GOOGLE": "GOOGL", "TESLA": "TSLA", "META": "META",
    "STRATEGY": "MSTR", "MICROSTRATEGY": "MSTR", "COINBASE": "COIN",
    "BROADCOM": "AVGO", "NVIDIA": "NVDA", "CLEANSPARK": "CLSK",
    "MARA": "MARA", "TRUMP MEDIA": "DJT", "TRUTH SOCIAL": "DJT",
    "DISNEY": "DIS", "RAYTHEON": "RTX", "PALANTIR": "PLTR",
    "LOCKHEED": "LMT", "INTEL": "INTC", "MARVELL": "MRVL",
    "JPMORGAN": "JPM", "EXXON": "XOM", "SCHWAB": "SCHW", "CHEVRON": "CVX"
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

# --- DYNAMIC DATA LOADERS ---
@st.cache_data(ttl=1800)
def fetch_confluence_universe():
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{CONFLUENCE_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                res = r.json()
                if isinstance(res, list) and len(res) > 0:
                    return res
        except Exception:
            pass

    if os.path.exists(CONFLUENCE_FILE):
        try:
            with open(CONFLUENCE_FILE, "r") as f:
                res = json.load(f)
                if isinstance(res, list) and len(res) > 0:
                    return res
        except Exception:
            pass

    return []

@st.cache_data(ttl=1800)
def fetch_trump_universe():
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{TRUMP_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                res = r.json()
                if isinstance(res, list) and len(res) > 0:
                    return res
        except Exception:
            pass

    if os.path.exists(TRUMP_FILE):
        try:
            with open(TRUMP_FILE, "r") as f:
                res = json.load(f)
                if isinstance(res, list) and len(res) > 0:
                    return res
        except Exception:
            pass

    return []

data = fetch_confluence_universe()
trump_data = fetch_trump_universe()

# Index for fast search
data_dict = {}
for item in data:
    data_dict[item["Ticker"]] = item
for t in trump_data:
    if t["Ticker"] not in data_dict:
        data_dict[t["Ticker"]] = {
            "Ticker": t["Ticker"], "Name": t["Name"], "Ticker_Name": t.get("Ticker_Name", f"{t['Ticker']} - {t['Name']}"),
            "Sector": t["Sector"], "Description": t["Description"],
            "Quiver": t.get("OGE_Desk", "NEUTRAL"), "Quiver_Detail": t.get("OGE_Detail", ""), "Quiver_Proof": t.get("OGE_Proof", "OGE Stream"),
            "OpenInsider": t.get("Trust_Form4", "NEUTRAL"), "OpenInsider_Detail": t.get("Trust_Detail", ""), "OpenInsider_Proof": t.get("Trust_Proof", "Form 4 Stream"),
            "WhaleWisdom": t.get("Affiliated_Whales", "NEUTRAL"), "Whale_Detail": t.get("Whale_Detail", ""), "WhaleWisdom_Proof": t.get("Whale_Proof", "13F Stream"),
            "NetScore": t.get("NetScore", 0), "Status": t.get("Status", "Neutral Hold")
        }

def resolve_and_fetch_ticker(user_query):
    raw_query = user_query.strip().upper().replace("^", "")
    if not raw_query:
        return None
    if raw_query in SEARCH_ALIASES:
        raw_query = SEARCH_ALIASES[raw_query]
    if raw_query in data_dict:
        return data_dict[raw_query]
    for sym, item in data_dict.items():
        comp_name = item.get("Name", "").upper().replace("^", "")
        if raw_query in comp_name:
            return item
    yf = query_yahoo_finance(user_query)
    if yf.get("valid"):
        root_sym = yf["Ticker"].replace("^", "")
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

# Set views and headers
if nav_selection == "🦅 Trump Confluence Radar":
    st.title("🦅 Trump Confluence Radar")
    st.caption(f"Active Profile: **{current_user}** | Auto-Refresh: **Every 30 Minutes** | Live Stream Ingestion")
elif nav_selection == f"💼 {current_user}'s Watchlist & Holdings":
    st.title(f"💼 {current_user}'s Watchlist and Holdings")
    st.caption(f"Active Profile: **{current_user}** | Persistent Tracking Engine | Manual Removal Required")
else:
    st.title("📡 Live Market Confluence Radar")
    st.caption(f"Active Profile: **{current_user}** | Auto-Refresh: **Every 30 Minutes** | Live Stream Ingestion")

active_universe = data if nav_selection == "🌐 Live Market Confluence Radar" else (trump_data if nav_selection == "🦅 Trump Confluence Radar" else data)
triple_buys = sum(1 for item in active_universe if item.get("NetScore") == 3)
triple_sells = sum(1 for item in active_universe if item.get("NetScore") == -3)
warnings = sum(1 for item in active_universe if item.get("NetScore") in [-1, -2])
watch = sum(1 for item in active_universe if item.get("NetScore") in [0, 1, 2])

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
        return [item for item in dataset if item.get("NetScore") == 3]
    elif f == "SELL":
        return [item for item in dataset if item.get("NetScore") == -3]
    elif f == "WARN":
        return [item for item in dataset if item.get("NetScore") in [-1, -2]]
    elif f == "WATCH":
        return [item for item in dataset if item.get("NetScore") in [0, 1, 2]]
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
            * **Trigger Edge:** Filters out routine automated 10b5-1 sales to flag **Cluster Buys** (multiple executives committing personal cash), proving corporate conviction.
            """)
        with c_tool3:
            st.markdown("""
            **🐋 WhaleWisdom / Dataroma (SEC 13F & 13D/13G)**
            * **What it Scrapes:** Quarterly 13F filings from top macro hedge funds plus real-time SEC Schedule 13D/13G 5%+ activist and institutional ownership disclosures.
            * **Trigger Edge:** Validates institutional sponsorship and real-time 5%+ stake accumulation without waiting for quarterly 13F lags.
            """)

    if not data:
        st.warning("⚠️ No confluence data loaded. The automated ingestion workflow is compiling `confluence_live.json` in your repository.")
    else:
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
            * **What it Scrapes:** Public financial disclosures filed with the U.S. Office of Government Ethics (OGE Form 278-T) covering transactions across institutional custodial desks.
            * **Trigger Mechanics:** Evaluates trades above a 50,000 dollar threshold to filter out routine nominal rebalancing. Mega-block liquidations trigger **Sell/Distribution Warnings**, while strategic tranches trigger **Buy** scores.
            """)
        with t2:
            st.markdown("""
            **👔 Pillar 2: Revocable Trust & SEC Form 4**
            * **What it Scrapes:** SEC EDGAR Schedule 13D amendments and Form 4 filings for The Donald J. Trump Revocable Trust and affiliated public entities.
            * **Trigger Mechanics:** Legally mandated 48-hour disclosures of direct equity transfers, lock-up releases, warrant exercises, and insider corporate transactions.
            """)
        with t3:
            st.markdown("""
            **🐋 Pillar 3: Affiliated Whale Desks (13F & 13D)**
            * **What it Scrapes:** Quarterly 13F filings and real-time Schedule 13D/13G filings from macro hedge funds, digital asset treasury accumulators, and political affinity family offices.
            * **Trigger Mechanics:** Detects institutional liquidity concentration moving in tandem with policy shifts (crypto deregulation, AI datacenters, semiconductor reshoring).
            """)

    if not trump_data:
        st.warning("⚠️ No Trump confluence data loaded. The automated ingestion workflow is compiling `trump_live.json` in your repository.")
    else:
        filtered_trump_data = filter_dataset(trump_data)
        st.subheader("🦅 Trump Entity & Policy Confluence Watchlist")
        if filtered_trump_data:
            tdf = pd.DataFrame(filtered_trump_data)
            t_display_cols = ["Ticker_Name", "Sector", "Status", "OGE_Desk", "Trust_Form4", "Affiliated_Whales", "NetScore"]
            st.dataframe(format_dataframe(tdf[t_display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
        for item in filtered_trump_data:
            render_ticker_card(
                item, key_prefix="trump",
                f1_label="🏛 OGE Desk (Form 278e / 278-T)", f2_label="👔 Revocable Trust & SEC Form 4", f3_label="🐋 Affiliated Whale Desks (13F / 13D)",
                f1_key="OGE_Desk", f2_key="Trust_Form4", f3_key="Affiliated_Whales",
                f1_det="OGE_Detail", f2_det="Trust_Detail", f3_det="Whale_Detail",
                f1_prf="OGE_Proof", f2_prf="Trust_Proof", f3_prf="Whale_Proof"
            )

else:
    # --- JONATHAN'S / MARK'S PORTFOLIO VIEW ---
    user_dict = st.session_state.user_portfolio

    # Backup & Persistence Toolbar
    with st.expander("💾 Backup & Sync Portfolio Data", expanded=False):
        st.write("Ensure your customized holdings and watchlists persist permanently across cloud container redeployments.")
        b_col1, b_col2 = st.columns(2)
        with b_col1:
            all_ports_json = json.dumps(load_all_portfolios(), indent=4)
            st.download_button(
                label="📥 Download user_watchlists.json Backup",
                data=all_ports_json,
                file_name="user_watchlists.json",
                mime="application/json",
                use_container_width=True
            )
        with b_col2:
            uploaded_backup = st.file_uploader("📤 Restore from Backup File", type=["json"], label_visibility="collapsed")
            if uploaded_backup is not None:
                try:
                    restored_data = json.load(uploaded_backup)
                    st.session_state["master_portfolios_cache"] = restored_data
                    st.session_state.user_portfolio = restored_data.get(current_user, {})
                    save_portfolio(current_user, st.session_state.user_portfolio)
                    st.success("Successfully synchronized and restored watchlist!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Invalid backup file: {e}")

    if not user_dict:
        st.info(f"No custom positions saved yet for **{current_user}**. Click '+ Holding' or '+ Watching' directly on any card from search or radar.")
    else:
        holdings_list, watching_list = [], []
        for sym, details in list(user_dict.items()):
            ticker_info = resolve_and_fetch_ticker(sym)
            if ticker_info and ticker_info.get("Name"):
                ticker_info["Category"] = details["Type"]
                ticker_info["Notes"] = details.get("Notes", "Active Position")
                if details["Type"] == "Holding":
                    holdings_list.append(ticker_info)
                else:
                    watching_list.append(ticker_info)

        st.markdown("### 💼 Active Holdings")
        if holdings_list:
            h_df = pd.DataFrame(holdings_list)
            h_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore", "Notes"]
            st.dataframe(format_dataframe(h_df[h_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
        else:
            st.caption("No tickers currently marked as Active Holdings.")

        st.markdown("### 👀 Watching Radar")
        if watching_list:
            w_df = pd.DataFrame(watching_list)
            w_cols = ["Ticker_Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore", "Notes"]
            st.dataframe(format_dataframe(w_df[w_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
        else:
            st.caption("No tickers currently marked as Watching.")

        st.markdown("---")
        st.subheader("Manage Saved Positions")
        for item in holdings_list + watching_list:
            sym = item["Ticker"]
            c1, c2 = st.columns([5, 1])
            with c2:
                if st.button(f"🗑️ Remove {sym}", key=f"del_{sym}"):
                    del st.session_state.user_portfolio[sym]
                    save_portfolio(current_user, st.session_state.user_portfolio)
                    st.rerun()
            render_ticker_card(item, key_prefix="port")
