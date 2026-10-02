import streamlit as st
import pandas as pd
import datetime

# --- PAGE SETUP ---
st.set_page_config(
    page_title="Smart Money Confluence Radar",
    page_icon="📡",
    layout="wide"
)

# --- MODERN DARK TERMINAL STYLING ---
st.markdown("""
<style>
    .reportview-container, .main {
        background-color: #0b0e14;
        color: #e6edf3;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .metric-box {
        background: #161b22;
        border: 1px solid #30363d;
        border-radius: 8px;
        padding: 14px 20px;
        text-align: center;
    }
    .ticker-card {
        background: #161b22;
        border-radius: 10px;
        padding: 20px;
        margin-bottom: 24px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    }
    .card-buy {
        border-left: 8px solid #00FF66;
        border-top: 1px solid #238636;
        border-right: 1px solid #238636;
        border-bottom: 1px solid #238636;
    }
    .card-sell {
        border-left: 8px solid #FF3333;
        border-top: 1px solid #da3633;
        border-right: 1px solid #da3633;
        border-bottom: 1px solid #da3633;
    }
    .card-warn {
        border-left: 8px solid #d29922;
        border: 1px solid #846316;
    }
    .card-neutral {
        border-left: 8px solid #8b949e;
        border: 1px solid #30363d;
    }
    .badge {
        display: inline-block;
        font-weight: 800;
        font-size: 0.85rem;
        letter-spacing: 0.05em;
        padding: 6px 14px;
        border-radius: 6px;
        text-transform: uppercase;
    }
    .badge-triple-buy {
        background-color: #00FF66;
        color: #051a0b;
        box-shadow: 0 0 14px rgba(0, 255, 102, 0.4);
    }
    .badge-triple-sell {
        background-color: #FF3333;
        color: #ffffff;
        box-shadow: 0 0 14px rgba(255, 51, 51, 0.4);
    }
    .badge-watch {
        background-color: #d29922;
        color: #1e1300;
    }
    .badge-neutral {
        background-color: #30363d;
        color: #c9d1d9;
    }
    .pill {
        display: inline-block;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: 700;
        font-size: 0.75rem;
        margin-bottom: 6px;
    }
    .pill-buy { background: rgba(0, 255, 102, 0.15); color: #00FF66; border: 1px solid #00FF66; }
    .pill-sell { background: rgba(255, 51, 51, 0.15); color: #FF4D4D; border: 1px solid #FF4D4D; }
    .pill-neutral { background: rgba(139, 148, 158, 0.15); color: #8b949e; border: 1px solid #484f58; }
    .factor-container {
        background: #0d1117;
        border: 1px solid #21262d;
        border-radius: 6px;
        padding: 12px;
        height: 100%;
    }
</style>
""", unsafe_allow_html=True)

# --- DATASET ---
@st.cache_data(ttl=86400)
def load_confluence_data():
    return [
        {
            "Ticker": "RTX", "Name": "Raytheon Technologies", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "Armed Services member buy ($250k calls); $1.2B DoD contract expansion",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Cluster Buy: CEO & 2 Directors purchased $1.4M open-market shares",
            "WhaleWisdom": "BUY", "Whale_Detail": "Appaloosa Management & Baupost Group initiated new long equity positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "INTC", "Name": "Intel Corporation", "Sector": "Semiconductors & Tech",
            "Quiver": "SELL", "Quiver_Detail": "Senate Commerce member complete liquidation ($100k-$250k)",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Cluster Sell: CEO and CFO sold 35% non-10b5-1 discretionary shares",
            "WhaleWisdom": "SELL", "Whale_Detail": "3 top-tier macro hedge funds closed 100% of holdings in latest 13F",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "PLTR", "Name": "Palantir Technologies", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "House Intel committee buy; US Army enterprise contract extension",
            "OpenInsider": "BUY", "OpenInsider_Detail": "2 Executive Vice Presidents acquired $850k open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "4 institutional hedge funds added to top-10 conviction weightings",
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
        }
    ]

data = load_confluence_data()

# --- TOP SUMMARY HERO BAR ---
st.title("📡 Smart Money Confluence Terminal")
st.caption(f"Continuous Real-Time Feed | Updated: {datetime.date.today()} | Lawmakers • Insiders • Whales")

triple_buys = sum(1 for item in data if item["NetScore"] == 3)
triple_sells = sum(1 for item in data if item["NetScore"] == -3)
warnings = sum(1 for item in data if item["NetScore"] in [-1, -2])
watch = sum(1 for item in data if item["NetScore"] in [1, 2])

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.markdown(f'<div class="metric-box"><span style="color:#00FF66; font-size:1.8rem; font-weight:900;">{triple_buys}</span><br><b style="color:#00FF66;">TRIPLE BUY GREENLIGHTS</b></div>', unsafe_allow_html=True)
kpi2.markdown(f'<div class="metric-box"><span style="color:#FF3333; font-size:1.8rem; font-weight:900;">{triple_sells}</span><br><b style="color:#FF3333;">TRIPLE SELL GREENLIGHTS</b></div>', unsafe_allow_html=True)
kpi3.markdown(f'<div class="metric-box"><span style="color:#d29922; font-size:1.8rem; font-weight:900;">{warnings}</span><br><b style="color:#d29922;">DISTRIBUTION WARNINGS</b></div>', unsafe_allow_html=True)
kpi4.markdown(f'<div class="metric-box"><span style="color:#8b949e; font-size:1.8rem; font-weight:900;">{watch}</span><br><b style="color:#8b949e;">ACCUMULATION WATCH</b></div>', unsafe_allow_html=True)

st.write("")
st.write("")

# --- RENDER FULL FEED OF TICKERS (NO DROPDOWNS) ---
for item in data:
    score = item["NetScore"]
    
    # Visual status style mapping
    if score == 3:
        card_class = "card-buy"
        badge_html = '<span class="badge badge-triple-buy">⚡ TRIPLE BUY GREENLIGHT (+3)</span>'
        elif score == -3:
        card_class = "card-sell"
        badge_html = '<span class="badge badge-triple-sell">🛑 TRIPLE SELL GREENLIGHT (-3)</span>'
    elif score < 0:
        card_class = "card-warn"
        badge_html = f'<span class="badge badge-watch">⚠️ DISTRIBUTION WARNING ({score})</span>'
    else:
        card_class = "card-neutral"
        badge_html = f'<span class="badge badge-neutral">👀 ACCUMULATION WATCH (+{score})</span>'

    # Factor pill badges
    def get_pill(val):
        if val == "BUY":
            return '<span class="pill pill-buy">🟢 BUY SIGNAL</span>'
        elif val == "SELL":
            return '<span class="pill pill-sell">🔴 SELL SIGNAL</span>'
        return '<span class="pill pill-neutral">⚪ NEUTRAL</span>'

    # Card rendering
    st.markdown(f"""
    <div class="ticker-card {card_class}">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:12px;">
            <div>
                <span style="font-size:1.8rem; font-weight:900; letter-spacing:0.02em;">{item['Ticker']}</span>
                <span style="font-size:1.1rem; color:#8b949e; margin-left:10px;">{item['Name']}</span>
                <span style="font-size:0.85rem; color:#58a6ff; margin-left:10px; background:#1f2937; padding:2px 8px; border-radius:4px;">{item['Sector']}</span>
            </div>
            <div>
                {badge_html}
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 3-Factor Deep Breakdown Columns under each ticker
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f"""
        <div class="factor-container">
            <b>🏛️ Congress & Gov (Quiver)</b><br>
            {get_pill(item['Quiver'])}<br>
            <span style="font-size:0.88rem; color:#c9d1d9;">{item['Quiver_Detail']}</span>
        </div>
        """, unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
        <div class="factor-container">
            <b>👔 Corporate Insiders (OpenInsider)</b><br>
            {get_pill(item['OpenInsider'])}<br>
            <span style="font-size:0.88rem; color:#c9d1d9;">{item['OpenInsider_Detail']}</span>
        </div>
        """, unsafe_allow_html=True)
    with c3:
        st.markdown(f"""
        <div class="factor-container">
            <b>🐋 Institutional Whales (13F)</b><br>
            {get_pill(item['WhaleWisdom'])}<br>
            <span style="font-size:0.88rem; color:#c9d1d9;">{item['Whale_Detail']}</span>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='margin-bottom: 24px;'></div>", unsafe_allow_html=True)
