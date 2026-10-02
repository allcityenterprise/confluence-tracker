import streamlit as st
import pandas as pd
import datetime

# 1. Page Configuration
st.set_page_config(
    page_title="Insider & Political Confluence Monitor",
    page_icon="📡",
    layout="wide"
)

# 2. Dataset Definition
@st.cache_data(ttl=86400)
def load_confluence_data():
    data = [
        {
            "Ticker": "RTX", "Name": "Raytheon Technologies", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "Armed Services committee buy ($250k calls); $1.2B DoD contract",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Cluster Buy: CEO & 2 Directors purchased $1.4M open-market",
            "WhaleWisdom": "BUY", "Whale_Detail": "Appaloosa & Baupost Group initiated new long positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "INTC", "Name": "Intel Corporation", "Sector": "Semiconductors & Tech",
            "Quiver": "SELL", "Quiver_Detail": "Senate Commerce member complete liquidation ($100k-$250k)",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Cluster Sell: CEO/CFO sold 35% discretionary non-10b5-1 shares",
            "WhaleWisdom": "SELL", "Whale_Detail": "3 tracking macro funds liquidated 100% of holdings in 13F",
            "NetScore": -3, "Status": "Triple Sell Greenlight"
        },
        {
            "Ticker": "PLTR", "Name": "Palantir Technologies", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "House Intel committee buy; US Army prime contract extension",
            "OpenInsider": "BUY", "OpenInsider_Detail": "2 EVPs acquired $850k open-market equity",
            "WhaleWisdom": "BUY", "Whale_Detail": "4 institutional hedge funds added to top 10 conviction holdings",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "MRVL", "Name": "Marvell Technology", "Sector": "Semiconductors & Tech",
            "Quiver": "SELL", "Quiver_Detail": "Net sell disclosures filed by House members over 30 days",
            "OpenInsider": "SELL", "OpenInsider_Detail": "Director & VP discretionary open-market sales",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Aggregate 13F positions trimmed slightly (-8%)",
            "NetScore": -2, "Status": "Distribution Warning"
        },
        {
            "Ticker": "LMT", "Name": "Lockheed Martin", "Sector": "Aerospace & Defense",
            "Quiver": "BUY", "Quiver_Detail": "Appropriations member purchase; Navy hypersonic award",
            "OpenInsider": "BUY", "OpenInsider_Detail": "CFO & 1 Director bought $920k open-market",
            "WhaleWisdom": "BUY", "Whale_Detail": "Scion & Citadel initiated positions",
            "NetScore": 3, "Status": "Triple Buy Greenlight"
        },
        {
            "Ticker": "JPM", "Name": "JPMorgan Chase", "Sector": "Financials",
            "Quiver": "NEUTRAL", "Quiver_Detail": "No congressional activity in 60 days",
            "OpenInsider": "BUY", "OpenInsider_Detail": "Director open-market purchase $600k",
            "WhaleWisdom": "NEUTRAL", "Whale_Detail": "Routine quarterly portfolio rebalancing",
            "NetScore": 1, "Status": "Accumulation Watch"
        }
    ]
    return pd.DataFrame(data)

df = load_confluence_data()

# 3. Header & Metrics
st.title("📡 Smart Money Confluence Terminal")
st.caption(f"Last updated: {datetime.date.today()} | Monitoring: Congress (Quiver), Insiders (Form 4), Whales (13F)")

col1, col2, col3, col4 = st.columns(4)
col1.metric("🟢 Triple Buy Greenlights", len(df[df["NetScore"] == 3]))
col2.metric("🔴 Triple Sell Greenlights", len(df[df["NetScore"] == -3]))
col3.metric("⚠️ Distribution Warnings", len(df[df["NetScore"].isin([-1, -2])]))
col4.metric("👀 Accumulation Watch", len(df[df["NetScore"].isin([1, 2])]))
# 4. Filters (Defining f_col1 and f_col2 here)
f_col1, f_col2 = st.columns([1, 1])
with f_col1:
    signal_filter = st.selectbox("Signal State", ["All Signals", "Buy Greenlights (+3)", "Sell Greenlights (-3)", "Distribution Warnings (-1 to -2)", "Watchlist (1 to 2)"])
with f_col2:
    sectors = ["All"] + list(df["Sector"].unique())
    sector_filter = st.selectbox("Sector", sectors)

# 5. Filtering Logic
filtered_df = df.copy()
if signal_filter == "Buy Greenlights (+3)":
    filtered_df = filtered_df[filtered_df["NetScore"] == 3]
elif signal_filter == "Sell Greenlights (-3)":
    filtered_df = filtered_df[filtered_df["NetScore"] == -3]
elif signal_filter == "Distribution Warnings (-1 to -2)":
    filtered_df = filtered_df[filtered_df["NetScore"].isin([-1, -2])]
elif signal_filter == "Watchlist (1 to 2)":
    filtered_df = filtered_df[filtered_df["NetScore"].isin([1, 2])]

if sector_filter != "All":
    filtered_df = filtered_df[filtered_df["Sector"] == sector_filter]

# 6. Primary Output Table
st.subheader("Active Confluence Matrix")
display_cols = ["Ticker", "Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore"]
st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)

# 7. Detail Breakdown Card
st.subheader("Deep Factor Intelligence")
if not filtered_df.empty:
    selected_ticker = st.selectbox("Select Ticker for Detailed Breakdown", filtered_df["Ticker"].unique())
    row = df[df["Ticker"] == selected_ticker].iloc[0]
    st.markdown(f"### {row['Ticker']} - {row['Name']} ({row['Sector']})")
    st.write(f"Overall Confluence Status: {row['Status']} | Score: {row['NetScore']}")
    
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("🏛️ Quiver Quantitative (Congress)")
        st.info(row["Quiver_Detail"])
    with c2:
        st.markdown("👔 OpenInsider (Form 4 Clusters)")
        st.info(row["OpenInsider_Detail"])
    with c3:
        st.markdown("🐋 WhaleWisdom / Dataroma (13F)")
        st.info(row["Whale_Detail"])
else:
    st.warning("No tickers match the selected filters.")
st.divider()
