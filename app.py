import streamlit as st
import pandas as pd
import altair as alt
import datetime
import requests
import json
import os
import subprocess
import re
import base64
from streamlit_autorefresh import st_autorefresh

# --- PAGE SETUP ---
st.set_page_config(
    page_title="Live Market Confluence Radar",
    page_icon="📡",
    layout="wide"
)

# Auto-refresh session every 30 minutes (1,800,000 ms)
st_autorefresh(interval=1800000, key="thirty_min_sync")

# --- DATA STORES & GITHUB REPO DETECTOR ---
DB_FILE = "user_watchlists.json"
CONFLUENCE_FILE = "confluence_live.json"
TRUMP_FILE = "trump_live.json"
TRIPLE_HISTORY_FILE = "triple_history.json"
DEFAULT_DATA = {"Jonathan": {}, "Mark": {}}

def get_repo_slug():
    """Extracts 'owner/repo' from git remote origin URL or Streamlit secrets."""
    try:
        if "GITHUB_REPO" in st.secrets:
            return str(st.secrets["GITHUB_REPO"]).strip()
    except Exception:
        pass
    try:
        git_url = subprocess.check_output(["git", "config", "--get", "remote.origin.url"], text=True).strip()
        match = re.search(r"github\.com[:/](.+?)(?:\.git)?$", git_url)
        if match:
            return match.group(1).rstrip("/")
    except Exception:
        pass
    return None

def get_github_token():
    """Reads GitHub PAT from Streamlit Cloud Secrets or environment variables."""
    try:
        if "GITHUB_TOKEN" in st.secrets:
            return str(st.secrets["GITHUB_TOKEN"]).strip()
    except Exception:
        pass
    return os.environ.get("GITHUB_TOKEN", "").strip()

REPO_SLUG = get_repo_slug()
REMOTE_RAW_BASE = f"https://raw.githubusercontent.com/{REPO_SLUG}/main" if REPO_SLUG else None

# --- FULLY AUTOMATED PERSISTENT USER STORAGE (GITHUB API + LOCAL FALLBACK) ---
def push_watchlists_to_github(all_data, commit_msg="Auto-save Jonathan & Mark watchlists"):
    """Commits user_watchlists.json directly to GitHub main so holdings/watchlists persist permanently."""
    token = get_github_token()
    if not token or not REPO_SLUG:
        return False, "Missing GITHUB_TOKEN in Streamlit Secrets"

    api_url = f"https://api.github.com/repos/{REPO_SLUG}/contents/{DB_FILE}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    try:
        sha = None
        get_resp = requests.get(f"{api_url}?ref=main", headers=headers, timeout=6)
        if get_resp.status_code == 200:
            sha = get_resp.json().get("sha")

        content_str = json.dumps(all_data, indent=4)
        encoded_b64 = base64.b64encode(content_str.encode("utf-8")).decode("utf-8")

        payload = {
            "message": f"{commit_msg} [skip ci]",
            "content": encoded_b64,
            "branch": "main"
        }
        if sha:
            payload["sha"] = sha

        put_resp = requests.put(api_url, headers=headers, json=payload, timeout=8)
        if put_resp.status_code in (200, 201):
            return True, "Synced to GitHub"
        return False, f"GitHub API HTTP {put_resp.status_code}"
    except Exception as e:
        return False, str(e)

def load_all_portfolios(force_refresh=False):
    if not force_refresh and "master_portfolios_cache" in st.session_state:
        return st.session_state["master_portfolios_cache"]

    token = get_github_token()
    if token and REPO_SLUG:
        api_url = f"https://api.github.com/repos/{REPO_SLUG}/contents/{DB_FILE}?ref=main"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json"
        }
        try:
            r = requests.get(api_url, headers=headers, timeout=5)
            if r.status_code == 200:
                raw_b64 = r.json().get("content", "")
                decoded = json.loads(base64.b64decode(raw_b64).decode("utf-8"))
                if isinstance(decoded, dict):
                    for u in ["Jonathan", "Mark"]:
                        if u not in decoded or not isinstance(decoded[u], dict):
                            decoded[u] = {}
                    st.session_state["master_portfolios_cache"] = decoded
                    return decoded
        except Exception:
            pass

    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{DB_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=4)
            if r.status_code == 200:
                remote_data = r.json()
                if isinstance(remote_data, dict):
                    for u in ["Jonathan", "Mark"]:
                        if u not in remote_data or not isinstance(remote_data[u], dict):
                            remote_data[u] = {}
                    st.session_state["master_portfolios_cache"] = remote_data
                    return remote_data
        except Exception:
            pass

    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r") as f:
                disk_data = json.load(f)
                for u in ["Jonathan", "Mark"]:
                    if u not in disk_data or not isinstance(disk_data[u], dict):
                        disk_data[u] = {}
                st.session_state["master_portfolios_cache"] = disk_data
                return disk_data
        except Exception:
            pass

    st.session_state["master_portfolios_cache"] = {"Jonathan": {}, "Mark": {}}
    return st.session_state["master_portfolios_cache"]

def save_portfolio(user_name, portfolio_dict):
    all_data = load_all_portfolios()
    for u in ["Jonathan", "Mark"]:
        if u not in all_data or not isinstance(all_data[u], dict):
            all_data[u] = {}
    all_data[user_name] = portfolio_dict
    st.session_state["master_portfolios_cache"] = all_data

    try:
        with open(DB_FILE, "w") as f:
            json.dump(all_data, f, indent=4)
    except Exception:
        pass

    ok, status_msg = push_watchlists_to_github(all_data, f"Auto-save {user_name} watchlist")
    st.session_state["last_watchlist_sync_ok"] = ok
    st.session_state["last_watchlist_sync_msg"] = status_msg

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
    .threshold-banner {
        background-color: rgba(59, 130, 246, 0.08);
        border: 1px solid rgba(59, 130, 246, 0.3);
        border-radius: 6px;
        padding: 10px 14px;
        margin-bottom: 12px;
        font-size: 0.9rem;
    }
    .tracker-stats-panel {
        background-color: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 8px;
        padding: 10px 14px;
        font-size: 0.84rem;
        line-height: 1.55;
    }
    .roundtrip-banner {
        background-color: rgba(245, 158, 11, 0.1);
        border: 1px solid rgba(245, 158, 11, 0.35);
        border-radius: 6px;
        padding: 7px 12px;
        margin-top: 6px;
        margin-bottom: 6px;
        font-size: 0.82rem;
    }
    .checklist-box {
        background-color: var(--secondary-background-color);
        border: 1px solid rgba(59, 130, 246, 0.35);
        border-left: 5px solid #3b82f6;
        border-radius: 8px;
        padding: 10px 14px;
        margin-top: 8px;
        margin-bottom: 8px;
        font-size: 0.85rem;
        line-height: 1.5;
    }
    .checklist-ok {
        color: #008a36;
        font-weight: 700;
    }
    .checklist-warn {
        color: #d97706;
        font-weight: 700;
    }
    .checklist-risk {
        color: #d72638;
        font-weight: 700;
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

@st.cache_data(ttl=600)
def fetch_pretrade_context(sym):
    """Lightweight Yahoo Finance check for live price and upcoming earnings date."""
    out = {"live_price": None, "earnings_date": None, "days_to_earnings": None}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        chart_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d"
        r = requests.get(chart_url, headers=headers, timeout=4)
        if r.status_code == 200:
            meta = r.json().get("chart", {}).get("result", [{}])[0].get("meta", {})
            px = meta.get("regularMarketPrice")
            if px is not None:
                out["live_price"] = round(float(px), 2)
    except Exception:
        pass

    try:
        qs_url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym}?modules=calendarEvents"
        r2 = requests.get(qs_url, headers=headers, timeout=4)
        if r2.status_code == 200:
            res = r2.json().get("quoteSummary", {}).get("result", [])
            if res:
                ed_list = res[0].get("calendarEvents", {}).get("earnings", {}).get("earningsDate", [])
                if ed_list:
                    ts = ed_list[0].get("raw")
                    if ts:
                        e_dt = datetime.datetime.utcfromtimestamp(ts).date()
                        out["earnings_date"] = e_dt.strftime("%Y-%m-%d")
                        out["days_to_earnings"] = (e_dt - datetime.date.today()).days
    except Exception:
        pass

    return out

# --- DYNAMIC DATA LOADERS (2-MIN TTL) ---
@st.cache_data(ttl=120)
def fetch_json_list(filename):
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{filename}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                res = r.json()
                if isinstance(res, list) and len(res) > 0:
                    return res
        except Exception:
            pass

    if os.path.exists(filename):
        try:
            with open(filename, "r") as f:
                res = json.load(f)
                if isinstance(res, list) and len(res) > 0:
                    return res
        except Exception:
            pass

    return []

@st.cache_data(ttl=120)
def fetch_triple_history():
    if REMOTE_RAW_BASE:
        url = f"{REMOTE_RAW_BASE}/{TRIPLE_HISTORY_FILE}?nocache={int(datetime.datetime.now().timestamp())}"
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                res = r.json()
                if isinstance(res, dict):
                    return res
        except Exception:
            pass

    if os.path.exists(TRIPLE_HISTORY_FILE):
        try:
            with open(TRIPLE_HISTORY_FILE, "r") as f:
                res = json.load(f)
                if isinstance(res, dict):
                    return res
        except Exception:
            pass

    return {}

data = fetch_json_list(CONFLUENCE_FILE)
trump_data = fetch_json_list(TRUMP_FILE)
triple_history = fetch_triple_history()

def _is_generic_detail(text):
    t = str(text or "").strip().lower()
    return (not t) or t.startswith("no transactions >=") or t.startswith("recorded in triple signal snapshot")

def _extract_pillar1_from_snapshot(trk):
    if not isinstance(trk, dict):
        return None
    sig = (
        trk.get("pillar1_signal")
        or trk.get("quiver_signal")
        or trk.get("congress_signal")
        or trk.get("Quiver")
        or trk.get("OGE_Desk")
    )
    detail = (
        trk.get("pillar1_detail")
        or trk.get("quiver_detail")
        or trk.get("congress_detail")
        or trk.get("congress_reason")
        or trk.get("pillar1_reason")
        or trk.get("Quiver_Detail")
        or trk.get("OGE_Detail")
        or trk.get("oge_detail")
    )
    proof = (
        trk.get("pillar1_proof")
        or trk.get("quiver_proof")
        or trk.get("congress_proof")
        or trk.get("Quiver_Proof")
        or trk.get("OGE_Proof")
    )

    nested = trk.get("signal_details") or trk.get("signals") or trk.get("pillars")
    if isinstance(nested, dict):
        p1 = nested.get("pillar1") or nested.get("congress") or nested.get("quiver") or nested.get("oge")
        if isinstance(p1, dict):
            sig = sig or p1.get("signal") or p1.get("status")
            detail = detail or p1.get("detail") or p1.get("reason") or p1.get("summary") or p1.get("text")
            proof = proof or p1.get("proof") or p1.get("source")
        elif isinstance(p1, str) and not detail:
            detail = p1

    # Fallback: scan any string field in the snapshot for actual STOCK Act / Congress text
    if not detail:
        for k, v in trk.items():
            if isinstance(v, str) and any(tok in v for tok in ("STOCK Act", "House:", "Senate:", "OGE", "Purchase(s)", "Sale(s)")):
                detail = v
                break
            if isinstance(v, dict):
                for nk, nv in v.items():
                    if isinstance(nv, str) and any(tok in nv for tok in ("STOCK Act", "House:", "Senate:", "OGE", "Purchase(s)", "Sale(s)")):
                        detail = nv
                        break

    if not sig and trk.get("direction"):
        sig = "BUY" if "BUY" in str(trk.get("direction")).upper() else ("SELL" if "SELL" in str(trk.get("direction")).upper() else "NEUTRAL")

    if sig or detail or proof:
        return {
            "Quiver": str(sig or "NEUTRAL").upper(),
            "Quiver_Detail": detail or "",
            "Quiver_Proof": proof or "Triple Signal Snapshot",
        }
    return None

def _hydrate_item_from_snapshot(item, trk):
    """Hydrates Pillar 1 fields on any watchlist/radar record when live feed reports NEUTRAL."""
    if not isinstance(item, dict) or not isinstance(trk, dict):
        return item
    snap_p1 = _extract_pillar1_from_snapshot(trk)
    if not snap_p1:
        return item
    if str(item.get("Quiver", "NEUTRAL")).upper() == "NEUTRAL":
        item["Quiver"] = snap_p1["Quiver"]
        if snap_p1["Quiver_Detail"] and _is_generic_detail(item.get("Quiver_Detail")):
            item["Quiver_Detail"] = snap_p1["Quiver_Detail"]
        if not item.get("Quiver_Proof") or "No Match" in str(item.get("Quiver_Proof", "")):
            item["Quiver_Proof"] = snap_p1["Quiver_Proof"]
    if "OGE_Desk" in item and str(item.get("OGE_Desk", "NEUTRAL")).upper() == "NEUTRAL":
        item["OGE_Desk"] = snap_p1["Quiver"]
        if snap_p1["Quiver_Detail"] and _is_generic_detail(item.get("OGE_Detail")):
            item["OGE_Detail"] = snap_p1["Quiver_Detail"]
        if not item.get("OGE_Proof") or "No Match" in str(item.get("OGE_Proof", "")):
            item["OGE_Proof"] = snap_p1["Quiver_Proof"]
    direction = str(trk.get("direction", "")).upper()
    if direction == "TRIPLE BUY" and _safe_score(item) != 3:
        item["NetScore"] = 3
        item["Status"] = "Triple Buy Greenlight"
    elif direction == "TRIPLE SELL" and _safe_score(item) != -3:
        item["NetScore"] = -3
        item["Status"] = "Triple Sell Greenlight"
    return item

def _safe_score(item):
    try:
        return int(float(item.get("NetScore", 0)))
    except Exception:
        status_txt = str(item.get("Status", "")).upper()
        if "TRIPLE BUY" in status_txt:
            return 3
        if "TRIPLE SELL" in status_txt:
            return -3
        return 0

# Hydrate raw list views BEFORE building tables so Master Watchlist & Trump Watchlist always match
for item in data:
    sym = item.get("Ticker")
    if sym in triple_history:
        _hydrate_item_from_snapshot(item, triple_history[sym])

for t in trump_data:
    sym = t.get("Ticker")
    if sym in triple_history:
        _hydrate_item_from_snapshot(t, triple_history[sym])

# Merge both radars keeping the strongest active signal per ticker for Search & Watchlists
data_dict = {}
for item in data:
    data_dict[item["Ticker"]] = item
for t in trump_data:
    sym = t["Ticker"]
    normalized_t = {
        "Ticker": sym, "Name": t["Name"], "Ticker_Name": t.get("Ticker_Name", f"{sym} - {t['Name']}"),
        "Sector": t["Sector"], "Description": t["Description"],
        "Quiver": t.get("OGE_Desk", "NEUTRAL"), "Quiver_Detail": t.get("OGE_Detail", ""), "Quiver_Proof": t.get("OGE_Proof", "OGE Stream"),
        "OpenInsider": t.get("Trust_Form4", "NEUTRAL"), "OpenInsider_Detail": t.get("Trust_Detail", ""), "OpenInsider_Proof": t.get("Trust_Proof", "Form 4 Stream"),
        "WhaleWisdom": t.get("Affiliated_Whales", "NEUTRAL"), "Whale_Detail": t.get("Whale_Detail", ""), "WhaleWisdom_Proof": t.get("Whale_Proof", "13F Stream"),
        "NetScore": t.get("NetScore", 0), "Status": t.get("Status", "Neutral Hold")
    }
    if sym in triple_history:
        _hydrate_item_from_snapshot(normalized_t, triple_history[sym])
    if sym not in data_dict or abs(_safe_score(normalized_t)) > abs(_safe_score(data_dict[sym])):
        data_dict[sym] = normalized_t

for trk_sym, trk in triple_history.items():
    snap_p1 = _extract_pillar1_from_snapshot(trk)
    if trk_sym not in data_dict:
        sig_status = "Triple Buy Greenlight" if trk.get("direction") == "TRIPLE BUY" else "Triple Sell Greenlight"
        sig_score = 3 if trk.get("direction") == "TRIPLE BUY" else -3
        p1_sig = snap_p1["Quiver"] if snap_p1 else "NEUTRAL"
        p1_det = (snap_p1["Quiver_Detail"] if snap_p1 and snap_p1["Quiver_Detail"] else f"Initial {trk.get('direction')} recorded on {trk.get('entry_date')}; daily price tracking remains active.")
        p1_prf = snap_p1["Quiver_Proof"] if snap_p1 else "Triple Signal Tracker"
        synthetic = {
            "Ticker": trk_sym,
            "Name": trk.get("name", trk_sym),
            "Ticker_Name": f"{trk_sym} - {trk.get('name', trk_sym)}",
            "Sector": trk.get("sector", "US Equity"),
            "Description": f"Active {trk.get('direction')} performance tracker initiated on {trk.get('entry_date')} at ${trk.get('entry_price', 0):.2f} (tracking daily until opposite triple signal fires).",
            "Quiver": p1_sig, "Quiver_Detail": p1_det,
            "Quiver_Proof": p1_prf,
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": f"Entry Price: ${trk.get('entry_price', 0):.2f} | Current: ${trk.get('current_price', 0):.2f}",
            "OpenInsider_Proof": "Triple Signal Tracker",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Tracking continues until opposite triple signal occurs.",
            "WhaleWisdom_Proof": "Triple Signal Tracker",
            "NetScore": sig_score,
            "Status": sig_status
        }
        data_dict[trk_sym] = synthetic
        data.insert(0, synthetic)
    else:
        _hydrate_item_from_snapshot(data_dict[trk_sym], trk)

def resolve_and_fetch_ticker(user_query):
    raw_query = user_query.strip().upper().replace("^", "")
    if not raw_query:
        return None
    if raw_query in SEARCH_ALIASES:
        raw_query = SEARCH_ALIASES[raw_query]
    if raw_query in data_dict:
        item = dict(data_dict[raw_query])
        _hydrate_item_from_snapshot(item, triple_history.get(raw_query))
        return item
    for sym, item in data_dict.items():
        comp_name = item.get("Name", "").upper().replace("^", "")
        if raw_query in comp_name:
            merged = dict(item)
            _hydrate_item_from_snapshot(merged, triple_history.get(sym))
            return merged
    yf = query_yahoo_finance(user_query)
    if yf.get("valid"):
        root_sym = yf["Ticker"].replace("^", "")
        if root_sym in data_dict:
            item = dict(data_dict[root_sym])
            _hydrate_item_from_snapshot(item, triple_history.get(root_sym))
            return item
        snap_p1 = _extract_pillar1_from_snapshot(triple_history.get(root_sym))
        return {
            "Ticker": root_sym, "Name": yf["Name"], "Ticker_Name": f"{root_sym} - {yf['Name']}", "Sector": yf["Sector"],
            "Description": f"Verified public corporation via Yahoo Finance ({yf['Sector']}). Active entity not currently matching calibrated 3-pillar confluence thresholds.",
            "Quiver": snap_p1["Quiver"] if snap_p1 else "NEUTRAL",
            "Quiver_Detail": (snap_p1["Quiver_Detail"] if snap_p1 and snap_p1["Quiver_Detail"] else "No transactions >= $50,001 filed under STOCK Act or OGE 278-T in current 45-day window."),
            "Quiver_Proof": snap_p1["Quiver_Proof"] if snap_p1 else "Regulatory Portal (>= $50,001): No Match",
            "OpenInsider": "NEUTRAL", "OpenInsider_Detail": "No discretionary open-market Form 4 cluster buys/sales >= $100,000 ($50K+ per leg) in current 45-day window.",
            "OpenInsider_Proof": "SEC EDGAR Form 4 (>= $100K Cluster): No Match",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "No 13F position >= $10M (or 1.0%+ portfolio weight) or 5%+ Schedule 13D/13G filing in current window.",
            "WhaleWisdom_Proof": "SEC 13F / 13D-13G: No Match",
            "NetScore": 3 if (snap_p1 and snap_p1["Quiver"] == "BUY") else 0,
            "Status": "Triple Buy Greenlight" if (snap_p1 and snap_p1["Quiver"] == "BUY") else "Neutral Hold"
        }
    return {"Ticker": raw_query, "Name": None, "valid": False}

# --- SIDEBAR NAVIGATION & AUTO-SYNC STATUS ---
all_users = load_all_portfolios()
st.sidebar.title("👤 Active Trader Profile")
current_user = st.sidebar.selectbox("Select User Profile", ["Jonathan", "Mark"])

if "active_user" not in st.session_state or st.session_state.active_user != current_user:
    st.session_state.active_user = current_user
    st.session_state.user_portfolio = all_users.get(current_user, {})

if get_github_token() and REPO_SLUG:
    st.sidebar.caption("☁️ Cloud Watchlist Auto-Save: **Active**")
else:
    st.sidebar.caption("⚠️ Add `GITHUB_TOKEN` in Streamlit Secrets for permanent cloud auto-save.")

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

def render_pretrade_checklist(sym, item, score):
    """Displays supporting vs. conflicting pre-trade checks strictly on Triple (+3 / -3) signals."""
    if score not in (3, -3):
        return

    is_buy = (score == 3)
    trk = triple_history.get(sym, {})
    entry_px = float(trk.get("entry_price", 0.0) or 0.0)
    entry_date = trk.get("entry_date", "N/A")
    ctx = fetch_pretrade_context(sym)
    live_px = ctx.get("live_price") or float(trk.get("current_price", 0.0) or 0.0)
    e_date = ctx.get("earnings_date")
    dte = ctx.get("days_to_earnings")

    supporting = []
    conflicting = []

    if entry_px > 0 and live_px > 0:
        drift_pct = round(((live_px - entry_px) / entry_px) * 100.0, 2)
        if is_buy:
            if drift_pct <= 5.0:
                supporting.append(f'<span class="checklist-ok">✓ Entry Drift:</span> Live ${live_px:,.2f} vs Entry ${entry_px:,.2f} ({drift_pct:+.2f}%) — still near initial signal.')
            else:
                conflicting.append(f'<span class="checklist-risk">✗ Extended Move:</span> Live ${live_px:,.2f} is {drift_pct:+.2f}% above Entry ${entry_px:,.2f} — chasing risk elevated.')
        else:
            if drift_pct >= -5.0:
                supporting.append(f'<span class="checklist-ok">✓ Entry Drift:</span> Live ${live_px:,.2f} vs Entry ${entry_px:,.2f} ({drift_pct:+.2f}%) — still near initial signal.')
            else:
                conflicting.append(f'<span class="checklist-risk">✗ Extended Drop:</span> Live ${live_px:,.2f} is {drift_pct:+.2f}% below Entry ${entry_px:,.2f} — move may already be priced in.')
    else:
        conflicting.append('<span class="checklist-warn">⚠ Entry Drift:</span> Live or entry price unavailable — verify quote before ordering.')

    p1_det = str(item.get("Quiver_Detail") or item.get("OGE_Detail") or "")
    p1_prf = str(item.get("Quiver_Proof") or item.get("OGE_Proof") or "")
    if "Snapshot" in p1_prf or "snapshot" in p1_det.lower():
        conflicting.append(f'<span class="checklist-warn">⚠ Filing Persistence:</span> Pillar 1 hydrated from saved signal snapshot ({entry_date}) — double-check latest live portal.')
    elif "$15,001" in p1_det:
        conflicting.append('<span class="checklist-warn">⚠ Lower Bracket:</span> Pillar 1 includes a $15K–$50K bracket filing — weigh alongside Insider/Whale dollar size.')
    else:
        supporting.append('<span class="checklist-ok">✓ Pillar 1 Live:</span> Congress/OGE trigger present in current feed.')

    if e_date and dte is not None and dte >= 0:
        if dte <= 14:
            conflicting.append(f'<span class="checklist-risk">✗ Binary Event Soon:</span> Next earnings on <b>{e_date}</b> ({dte}d away) — consider sizing or waiting.')
        else:
            supporting.append(f'<span class="checklist-ok">✓ Earnings Runway:</span> Next earnings on <b>{e_date}</b> ({dte}d away).')
    else:
        conflicting.append('<span class="checklist-warn">⚠ Earnings Date:</span> Could not confirm next earnings date — verify before trading.')

    sup_html = "<br>".join(supporting) if supporting else "<i>None confirmed.</i>"
    con_html = "<br>".join(conflicting) if conflicting else "<i>No conflicts flagged.</i>"

    st.markdown(
        f'<div class="checklist-box">'
        f'<b>🧾 Pre-Trade Decision Checklist ({sym} — {"TRIPLE BUY" if is_buy else "TRIPLE SELL"})</b>'
        f'<div style="display:flex; gap:18px; flex-wrap:wrap; margin-top:6px;">'
        f'<div style="flex:1; min-width:240px;"><b>Supporting Data</b><br>{sup_html}</div>'
        f'<div style="flex:1; min-width:240px;"><b>Conflicting / Risk Checks</b><br>{con_html}</div>'
        f'</div></div>',
        unsafe_allow_html=True
    )

def render_triple_signal_chart(sym):
    """
    Renders a compact, centered day-to-day Altair line chart with discrete day markers,
    dashed signal entry baseline, and interactive hover tooltips.
    """
    trk = triple_history.get(sym)
    if not trk:
        return

    direction = trk.get("direction", "TRIPLE BUY")
    entry_date = trk.get("entry_date", "")
    entry_px = float(trk.get("entry_price", 0.0))
    curr_px = float(trk.get("current_price", entry_px))
    diff_dlr = float(trk.get("price_change_dollar", 0.0))
    raw_pct = float(trk.get("price_change_pct", 0.0))
    sig_ret = float(trk.get("signal_return_pct", 0.0))
    days_cnt = int(trk.get("days_tracked", 0))
    series = trk.get("daily_series", [])
    closed_prev = trk.get("closed_previous")

    is_buy = direction == "TRIPLE BUY"
    line_color = "#00B347" if is_buy else "#D72638"
    icon = "🟢" if is_buy else "🔴"
    ret_color = "#00B347" if sig_ret >= 0 else "#D72638"
    sign_dlr = "+" if diff_dlr >= 0 else ""
    sign_ret = "+" if sig_ret >= 0 else ""

    if closed_prev and isinstance(closed_prev, dict):
        rt_ret = float(closed_prev.get("round_trip_return_pct", 0.0))
        rt_sign = "+" if rt_ret >= 0 else ""
        st.markdown(
            f'<div class="roundtrip-banner">'
            f'🏁 <b>Previous Round-Trip Completed:</b> {closed_prev.get("closed_direction")} '
            f'({closed_prev.get("entry_date")} @ ${float(closed_prev.get("entry_price", 0)):,.2f} &rarr; '
            f'{closed_prev.get("exit_date")} @ ${float(closed_prev.get("exit_price", 0)):,.2f}, '
            f'{closed_prev.get("days_held", 0)}d held) &nbsp;|&nbsp; '
            f'Completed Return: <b>{rt_sign}{rt_ret:.2f}%</b>'
            f'</div>',
            unsafe_allow_html=True
        )

    daily_map = {}
    for pt in series:
        d_key = str(pt.get("date", ""))[:10]
        if d_key:
            daily_map[d_key] = float(pt.get("close", entry_px))

    if entry_date and entry_date[:10] not in daily_map:
        daily_map[entry_date[:10]] = entry_px

    sorted_days = sorted(daily_map.items())

    plot_rows = []
    for idx, (d_str, close_val) in enumerate(sorted_days):
        dlr_chg = round(close_val - entry_px, 2)
        pct_chg = round(((close_val - entry_px) / entry_px) * 100, 2) if entry_px > 0 else 0.0
        strat_pct = pct_chg if is_buy else round(-pct_chg, 2)
        plot_rows.append({
            "DayLabel": f"Day {idx} ({d_str[5:]})",
            "Date": d_str,
            "Close": round(close_val, 2),
            "Entry": round(entry_px, 2),
            "MoveDollar": f"{'+' if dlr_chg >= 0 else ''}${dlr_chg:,.2f}",
            "StrategyReturn": f"{'+' if strat_pct >= 0 else ''}{strat_pct:.2f}%"
        })

    if len(plot_rows) == 1:
        r0 = plot_rows[0]
        plot_rows = [
            {
                "DayLabel": f"Entry ({r0['Date'][5:]})",
                "Date": r0["Date"],
                "Close": round(entry_px, 2),
                "Entry": round(entry_px, 2),
                "MoveDollar": "$0.00",
                "StrategyReturn": "0.00%"
            },
            {
                "DayLabel": f"Latest ({r0['Date'][5:]})",
                "Date": r0["Date"],
                "Close": r0["Close"],
                "Entry": round(entry_px, 2),
                "MoveDollar": r0["MoveDollar"],
                "StrategyReturn": r0["StrategyReturn"]
            }
        ]

    chart_df = pd.DataFrame(plot_rows)

    all_vals = list(chart_df["Close"]) + [entry_px]
    min_v, max_v = min(all_vals), max(all_vals)
    spread = max(max_v - min_v, entry_px * 0.04)
    mid_v = (min_v + max_v) / 2.0
    y_min = round(mid_v - spread * 0.85, 2)
    y_max = round(mid_v + spread * 0.85, 2)

    st.markdown("<div style='margin-top:8px;'></div>", unsafe_allow_html=True)
    chart_col, stats_col = st.columns([2.2, 1.3])

    with chart_col:
        base = alt.Chart(chart_df).encode(
            x=alt.X(
                "DayLabel:N",
                sort=None,
                title=None,
                axis=alt.Axis(labelAngle=0, labelFontSize=11, ticks=False, domainColor="rgba(128,128,128,0.3)")
            ),
            y=alt.Y(
                "Close:Q",
                title="Price ($)",
                scale=alt.Scale(domain=[y_min, y_max], zero=False),
                axis=alt.Axis(format="$,.2f", tickCount=4, labelFontSize=10, titleFontSize=11, gridColor="rgba(128,128,128,0.15)")
            )
        )

        entry_rule = alt.Chart(pd.DataFrame({"Entry": [entry_px]})).mark_rule(
            color="#8b949e",
            strokeDash=[4, 4],
            strokeWidth=1.4
        ).encode(y="Entry:Q")

        area = base.mark_area(
            color=line_color,
            opacity=0.10,
            interpolate="monotone"
        ).encode(
            y=alt.Y("Close:Q", scale=alt.Scale(domain=[y_min, y_max], zero=False)),
            y2=alt.value(125)
        )

        line = base.mark_line(
            color=line_color,
            strokeWidth=2.5,
            interpolate="monotone"
        )

        points = base.mark_circle(
            color=line_color,
            size=65,
            opacity=1.0,
            stroke="#ffffff",
            strokeWidth=1.2
        ).encode(
            tooltip=[
                alt.Tooltip("Date:N", title="Trading Date"),
                alt.Tooltip("Close:Q", title="Close Price", format="$,.2f"),
                alt.Tooltip("Entry:Q", title="Signal Entry", format="$,.2f"),
                alt.Tooltip("MoveDollar:N", title="Price Change"),
                alt.Tooltip("StrategyReturn:N", title="Signal Return")
            ]
        )

        layered = (entry_rule + area + line + points).properties(height=125).configure_view(strokeWidth=0)
        st.altair_chart(layered, use_container_width=True)

    with stats_col:
        st.markdown(
            f'<div class="tracker-stats-panel">'
            f'<b>{icon} {direction} Tracker</b> <span style="opacity:0.75;">(Day {days_cnt})</span><br>'
            f'• Signal Date: <b>{entry_date}</b><br>'
            f'• Entry Baseline: <b>${entry_px:,.2f}</b><br>'
            f'• Latest Close: <b>${curr_px:,.2f}</b> ({sign_dlr}${diff_dlr:,.2f})<br>'
            f'• Strategy Return: <b style="color:{ret_color};">{sign_ret}{sig_ret:.2f}%</b>'
            f'</div>',
            unsafe_allow_html=True
        )

def render_ticker_card(item, key_prefix="live", f1_label="🏛 Congress & Gov (STOCK Act)", f2_label="👔 Corporate Insiders (OpenInsider)", f3_label="🐋 Institutional Whales (13F / 13D)", f1_key="Quiver", f2_key="OpenInsider", f3_key="WhaleWisdom", f1_det="Quiver_Detail", f2_det="OpenInsider_Detail", f3_det="Whale_Detail", f1_prf="Quiver_Proof", f2_prf="OpenInsider_Proof", f3_prf="WhaleWisdom_Proof"):
    sym = item["Ticker"].replace("^", "")
    name = item.get("Name", sym)
    score = _safe_score(item)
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

    render_pretrade_checklist(sym, item, score)
    render_triple_signal_chart(sym)

    btn_col1, btn_col2, status_col = st.columns([1.2, 1.2, 4])
    with btn_col1:
        if st.button(f"💼 + Holding", key=f"{key_prefix}_hold_{sym}", use_container_width=True):
            st.session_state.user_portfolio[sym] = {
                "Type": "Holding",
                "Notes": f"Added {datetime.datetime.now().strftime('%Y-%m-%d')}"
            }
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.rerun()
    with btn_col2:
        if st.button(f"👀 + Watching", key=f"{key_prefix}_watch_{sym}", use_container_width=True):
            st.session_state.user_portfolio[sym] = {
                "Type": "Watching",
                "Notes": f"Added {datetime.datetime.now().strftime('%Y-%m-%d')}"
            }
            save_portfolio(current_user, st.session_state.user_portfolio)
            st.rerun()
    with status_col:
        if sym in st.session_state.user_portfolio:
            current_status = st.session_state.user_portfolio[sym]["Type"]
            sync_badge = "☁️ Auto-Saved to Cloud" if st.session_state.get("last_watchlist_sync_ok", bool(get_github_token())) else "💾 Saved"
            st.markdown(
                f"<span style='font-size:0.9rem; line-height:2.4; color:var(--text-color);'>{sync_badge} in <b>{current_user}</b>'s list as: <b>{current_status}</b></span>",
                unsafe_allow_html=True
            )
    st.markdown("<div style='margin-bottom: 22px;'></div>", unsafe_allow_html=True)

# --- METRIC CARDS & FILTERS ---
if "active_filter" not in st.session_state:
    st.session_state.active_filter = "ALL"

if nav_selection == "🦅 Trump Confluence Radar":
    st.title("🦅 Trump Confluence Radar")
    st.caption(f"Active Profile: **{current_user}** | Auto-Refresh: **Every 30 Minutes** | Policy-Calibrated Stream Ingestion")
elif nav_selection == f"💼 {current_user}'s Watchlist & Holdings":
    st.title(f"💼 {current_user}'s Watchlist and Holdings")
    st.caption(f"Active Profile: **{current_user}** | Fully Automated Cloud Persistence | Stays Saved Until Manually Removed")
else:
    st.title("📡 Live Market Confluence Radar")
    st.caption(f"Active Profile: **{current_user}** | Auto-Refresh: **Every 30 Minutes** | Live Stream Ingestion")

active_universe = data if nav_selection == "🌐 Live Market Confluence Radar" else (trump_data if nav_selection == "🦅 Trump Confluence Radar" else data)
scores = [_safe_score(item) for item in active_universe]
triple_buys = sum(1 for s in scores if s == 3)
triple_sells = sum(1 for s in scores if s == -3)
warnings = sum(1 for s in scores if s in [-1, -2])
watch = sum(1 for s in scores if s in [0, 1, 2])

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
        return [item for item in dataset if _safe_score(item) == 3]
    elif f == "SELL":
        return [item for item in dataset if _safe_score(item) == -3]
    elif f == "WARN":
        return [item for item in dataset if _safe_score(item) in [-1, -2]]
    elif f == "WATCH":
        return [item for item in dataset if _safe_score(item) in [0, 1, 2]]
    return dataset

# --- ROUTING VIEWS ---
if nav_selection == "🌐 Live Market Confluence Radar":
    with st.expander("ℹ️ How The Live Market Confluence Stack Operates (The 3 Pillars & Conviction Thresholds)", expanded=True):
        st.markdown(
            '<div class="threshold-banner">'
            '<b>🎯 Active Market Confluence Thresholds (45-Day Rolling Window):</b> '
            '<b>Pillar 1 (Congress):</b> <code>$50,001+</code> STOCK Act bracket &nbsp;|&nbsp; '
            '<b>Pillar 2 (Corporate Insiders):</b> <code>$100,000+</code> multi-insider open-market cluster (<code>$50,000+</code> min per executive leg) &nbsp;|&nbsp; '
            '<b>Pillar 3 (Institutional Whales):</b> <code>$10,000,000+</code> position value (or <code>&ge; 1.0%</code> of fund portfolio) on Form 13F, OR any <code>5%+</code> beneficial ownership stake on SEC Schedule 13D/13G. '
            '<i>When a Triple (+3 / -3) fires, a day-to-day closing price line chart tracks performance from the initial signal price until the opposite triple occurs (triggering a Full Round-Trip Telegram alert).</i>'
            '</div>',
            unsafe_allow_html=True
        )
        c_tool1, c_tool2, c_tool3 = st.columns(3)
        with c_tool1:
            st.markdown("""
            **🏛️ Pillar 1: Congress & Gov (STOCK Act PTRs)**
            * **Minimum Threshold:** **`$50,001+`** disclosed transaction bracket (`$50,001–$100,000` up to `$50M+`).
            * **What We Hunt For:** Official U.S. House Clerk and Senate eFD Periodic Transaction Reports filed within 45 days.
            * **Why This Filter:** Over 85% of Congressional filings sit in the bottom two brackets (`$1,001–$15,000` and `$15,001–$50,000`), reflecting routine financial adviser rebalancing. Enforcing `$50,001+` isolates deliberate, high-conviction Capitol Hill bets.
            """)
        with c_tool2:
            st.markdown("""
            **👔 Pillar 2: Corporate Insiders (OpenInsider & SEC Form 4)**
            * **Minimum Threshold:** **`$100,000+` combined cluster value** across multiple insiders (with at least **`$50,000+` per individual executive leg**).
            * **What We Hunt For:** Discretionary open-market Form 4 purchases (`P - Purchase`) or unscheduled sales (`S - Sale`) by C-suite officers and board directors—excluding automated 10b5-1 plans and stock compensation grants.
            * **Why This Filter:** Requiring multiple insiders to commit `$50K+` each (`$100K+` total) captures mid-cap and large-cap leadership conviction while filtering out token `$5,000–$15,000` buys.
            """)
        with c_tool3:
            st.markdown("""
            **🐋 Pillar 3: Institutional Whales (13F & Schedule 13D/13G)**
            * **Minimum Threshold:** **`$10,000,000+` position value (or `>= 1.0%` of fund AUM)** on Form 13F-HR, OR a **`5%+` beneficial ownership stake** on SEC Schedule 13D/13G.
            * **What We Hunt For:** New buys, major adds, or sharp reductions by top superinvestor funds alongside real-time 5%+ activist/institutional stake filings.
            * **Why This Filter:** On multi-billion-dollar funds, sub-$10M trades are rounding errors. Requiring `$10M+` (or `1.0%+` portfolio weight) ensures genuine institutional sponsorship.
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
            render_ticker_card(
                item, key_prefix="feed",
                f1_label="🏛 Congress & Gov (>= $50K)",
                f2_label="👔 Corporate Insiders (>= $100K Cluster)",
                f3_label="🐋 Institutional Whales (>= $10M / 5%+)"
            )

elif nav_selection == "🦅 Trump Confluence Radar":
    with st.expander("ℹ️ How The Trump Confluence Stack Operates (Policy-Calibrated Pillars & Lowered Thresholds)", expanded=True):
        st.markdown(
            '<div class="threshold-banner">'
            '<b>🦅 Active Trump Policy & Entity Thresholds (45-Day Rolling Window):</b> '
            '<b>Pillar 1 (OGE 278-T & Oversight):</b> <code>$15,001+</code> bracket &nbsp;|&nbsp; '
            '<b>Pillar 2 (Revocable Trust & Entity Insiders):</b> <code>$50,000+</code> single or cluster C-suite Form 4 trade (plus any direct <code>DJT</code> Trust filing) &nbsp;|&nbsp; '
            '<b>Pillar 3 (Affiliated Whale Desks):</b> <code>$2,000,000+</code> position value (or <code>&ge; 0.5%</code> of fund portfolio) on Form 13F, OR any <code>5%+</code> Schedule 13D/13G stake. '
            '<i>Tracks an 18-stock core policy watchlist plus dynamic multi-pillar movers, with day-to-day chart tracking and Full Round-Trip alerts on Triple reversals.</i>'
            '</div>',
            unsafe_allow_html=True
        )
        t1, t2, t3 = st.columns(3)
        with t1:
            st.markdown("""
            **🏛️ Pillar 1: OGE Form 278-T & Congressional Oversight**
            * **Minimum Threshold:** **`$15,001+`** disclosed transaction bracket (`$15,001–$50,000` and `$50,001+` tiers).
            * **What We Hunt For:** Executive branch Periodic Transaction Reports (OGE Form 278-T) and Congressional STOCK Act filings across defense, crypto, energy, space, and border-enforcement committees.
            * **Why This Filter:** Lowered from `$50K` to `$15,001+` so early policy-aligned positioning across Capitol Hill and federal disclosures triggers immediately while still excluding micro-trades (`$1,001–$15,000`).
            """)
        with t2:
            st.markdown("""
            **👔 Pillar 2: Revocable Trust & Entity Insiders**
            * **Minimum Threshold:** **`$50,000+`** single or cluster open-market Form 4 trade (plus **any direct `DJT` Trust Form 4 / Schedule 13D filing** under `CIK 0001849635`).
            * **What We Hunt For:** Direct controlling-trust filings on Trump Media (`DJT`) and C-suite open-market purchases/sales across defense, digital asset, energy, and federal contracting equities.
            * **Why This Filter:** Unlike the broad market radar (which requires a multi-insider cluster), single executives at policy-exposed firms frequently act alone—lowering the floor to `$50,000+` captures individual executive conviction immediately.
            """)
        with t3:
            st.markdown("""
            **🐋 Affiliated Whale Desks & Policy Funds**
            * **Minimum Threshold:** **`$2,000,000+` position value (or `>= 0.5%` of fund AUM)** on Form 13F-HR, OR a **`5%+` beneficial ownership stake** on SEC Schedule 13D/13G.
            * **What We Hunt For:** Institutional capital rotation into Trump-aligned policy sectors (defense primes, digital assets, domestic energy, private corrections, commercial space) plus dynamic multi-pillar movers.
            * **Why This Filter:** Lowered from `$10M` to `$2,000,000+` (`0.5%+` weight) so mid-cap policy plays (`GEO`, `CXW`, `RKLB`, `HOOD`) trigger when institutional desks initiate high-conviction starter positions.
            """)

    if not trump_data:
        st.warning("⚠️ No Trump confluence data loaded. The automated ingestion workflow is compiling `trump_live.json` in your repository.")
    else:
        filtered_trump_data = filter_dataset(trump_data)
        st.subheader("🦅 Trump Entity & Policy Confluence Watchlist (Sorted by Active Signal Strength)")
        if filtered_trump_data:
            tdf = pd.DataFrame(filtered_trump_data)
            t_display_cols = ["Ticker_Name", "Sector", "Status", "OGE_Desk", "Trust_Form4", "Affiliated_Whales", "NetScore"]
            st.dataframe(format_dataframe(tdf[t_display_cols]).rename(columns={"Ticker_Name": "Company & Ticker"}), use_container_width=True, hide_index=True)
        for item in filtered_trump_data:
            render_ticker_card(
                item, key_prefix="trump",
                f1_label="🏛 OGE Desk & Oversight (>= $15K)",
                f2_label="👔 Revocable Trust & Insiders (>= $50K)",
                f3_label="🐋 Affiliated Whale Desks (>= $2M / 5%+)",
                f1_key="OGE_Desk", f2_key="Trust_Form4", f3_key="Affiliated_Whales",
                f1_det="OGE_Detail", f2_det="Trust_Detail", f3_det="Whale_Detail",
                f1_prf="OGE_Proof", f2_prf="Trust_Proof", f3_prf="Whale_Proof"
            )

else:
    user_dict = st.session_state.user_portfolio

    if not user_dict:
        st.info(f"No custom positions saved yet for **{current_user}**. Click '+ Holding' or '+ Watching' directly on any card from search or radar—your list auto-saves automatically across all refreshes.")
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
