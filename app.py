with f_col1:
    signal_filter = st.selectbox("Signal State", ["All Signals", "Buy Greenlights (+3)", "Sell Greenlights (-3)", "Distribution Warnings (-1 to -2)", "Watchlist (1 to 2)"])
with f_col2:
    sectors = ["All"] + list(df["Sector"].unique())
    sector_filter = st.selectbox("Sector", sectors)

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

st.subheader("Active Confluence Matrix")
display_cols = ["Ticker", "Name", "Sector", "Status", "Quiver", "OpenInsider", "WhaleWisdom", "NetScore"]
st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)

st.subheader("Deep Factor Intelligence")
selected_ticker = st.selectbox("Select Ticker for Detailed Breakdown", filtered_df["Ticker"].unique())

if selected_ticker:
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
