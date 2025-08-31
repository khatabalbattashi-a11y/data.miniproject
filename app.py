# app.py
# Streamlit Railway Analytics Dashboard

import io
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
from datetime import datetime

st.set_page_config(page_title="Railway Analytics", page_icon="🚆", layout="wide")

# =========================
# Helpers
# =========================
@st.cache_data(show_spinner=False)
def load_file(uploaded):
    if uploaded is None:
        return None
    name = uploaded.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(uploaded)
    if name.endswith(".xlsx") or name.endswith(".xls"):
        return pd.read_excel(uploaded)
    # Try to sniff as CSV
    try:
        data = uploaded.read()
        return pd.read_csv(io.BytesIO(data))
    except Exception:
        uploaded.seek(0)
        return pd.read_excel(uploaded)

def ensure_datetime(df, col):
    if col and col in df.columns:
        if not np.issubdtype(df[col].dtype, np.datetime64):
            try:
                df[col] = pd.to_datetime(df[col], errors="coerce")
            except Exception:
                pass
    return df

def fmt_money(x):
    try:
        return f"{x:,.2f}"
    except Exception:
        return x

# =========================
# Sidebar – Data & Mappings
# =========================
st.sidebar.header("📄 Data")
uploaded = st.sidebar.file_uploader("Upload a CSV or Excel file", type=["csv", "xlsx", "xls"])

df = load_file(uploaded)
if df is None:
    st.title("🚆 Railway Analytics Dashboard")
    st.info("Upload your dataset from the sidebar to get started.")
    st.markdown(
        """
        **Tips**
        - Typical columns: *date/time*, *ticket price or revenue*, *ticket type*, *class*, *departure station*, *arrival station*.
        - After upload, map your columns in the sidebar.
        """
    )
    st.stop()

st.sidebar.caption(f"Detected columns: {', '.join(df.columns.astype(str))}")

st.sidebar.header("🗂️ Column Mapping")
date_col = st.sidebar.selectbox("Date/Time column", ["(none)"] + list(df.columns), index=0)
price_col = st.sidebar.selectbox("Price/Revenue column", ["(none)"] + list(df.columns), index=0)
ticket_type_col = st.sidebar.selectbox("Ticket Type column", ["(none)"] + list(df.columns), index=0)
class_col = st.sidebar.selectbox("Class column", ["(none)"] + list(df.columns), index=0)
dep_col = st.sidebar.selectbox("Departure Station column", ["(none)"] + list(df.columns), index=0)
arr_col = st.sidebar.selectbox("Arrival Station column", ["(none)"] + list(df.columns), index=0)
route_name = st.sidebar.text_input("Route column name (auto-created as Dep → Arr)", value="route")

# Clean/prepare
if date_col != "(none)":
    df = ensure_datetime(df.copy(), date_col)
else:
    df = df.copy()

# Create route column if both ends exist
if dep_col != "(none)" and arr_col != "(none)":
    df[route_name] = df[dep_col].astype(str) + " → " + df[arr_col].astype(str)

# Numeric price
if price_col != "(none)":
    df[price_col] = pd.to_numeric(df[price_col], errors="coerce")

# =========================
# Global Filters
# =========================
st.sidebar.header("🔎 Filters")

# Date range filter
if date_col != "(none)" and pd.api.types.is_datetime64_any_dtype(df[date_col]):
    min_d, max_d = df[date_col].min(), df[date_col].max()
    start, end = st.sidebar.date_input(
        "Date range",
        value=(min_d.date() if pd.notna(min_d) else None, max_d.date() if pd.notna(max_d) else None),
        min_value=min_d.date() if pd.notna(min_d) else None,
        max_value=max_d.date() if pd.notna(max_d) else None
    )
    if start and end:
        mask = (df[date_col].dt.date >= start) & (df[date_col].dt.date <= end)
        df = df.loc[mask]

# Categorical filters
def multiselect_filter(label, colname):
    if colname == "(none)" or colname not in df.columns:
        return df
    vals = sorted([str(x) for x in df[colname].dropna().unique().tolist()])[:5000]
    selected = st.sidebar.multiselect(label, vals, default=vals[:25] if len(vals) > 25 else vals)
    return df[df[colname].astype(str).isin(selected)]

df = multiselect_filter("Ticket Types", ticket_type_col)
df = multiselect_filter("Classes", class_col)
df = multiselect_filter("Departure Stations", dep_col)
df = multiselect_filter("Arrival Stations", arr_col)

# =========================
# Header & KPIs
# =========================
st.title("🚆 Railway Analytics Dashboard")

left, mid, right, right2 = st.columns(4)
with left:
    st.metric("Total Records", f"{len(df):,}")
with mid:
    if price_col != "(none)" and price_col in df.columns:
        total_rev = float(np.nansum(df[price_col].values))
        st.metric("Total Revenue", fmt_money(total_rev))
    else:
        st.metric("Total Revenue", "—")
with right:
    if price_col != "(none)" and price_col in df.columns:
        avg_price = float(np.nanmean(df[price_col].values)) if len(df) else 0.0
        st.metric("Avg Ticket Price", fmt_money(avg_price))
    else:
        st.metric("Avg Ticket Price", "—")
with right2:
    if date_col != "(none)" and date_col in df.columns and pd.api.types.is_datetime64_any_dtype(df[date_col]):
        st.metric("Date Span", f"{df[date_col].min().date()} → {df[date_col].max().date()}")
    else:
        st.metric("Date Span", "—")

st.divider()

# =========================
# Time Series
# =========================
# =========================
# Time Series (improved)
# =========================
st.subheader("📈 Sales / Revenue Over Time")

# Let user optionally pick a time-of-day column to combine with the date
time_only_col = st.selectbox(
    "Optional time-of-day column to combine with Date/Time",
    ["(none)"] + list(df.columns),
    index=0
)

# Build a proper datetime index
dt_series = None
if date_col != "(none)" and date_col in df.columns:
    if time_only_col != "(none)" and time_only_col in df.columns:
        # combine date + time-of-day
        dt_series = pd.to_datetime(
            df[date_col].dt.date.astype(str) + " " + df[time_only_col].astype(str),
            errors="coerce"
        )
    else:
        # just use the date column (must be datetime)
        dt_series = df[date_col] if pd.api.types.is_datetime64_any_dtype(df[date_col]) else pd.to_datetime(df[date_col], errors="coerce")

if dt_series is not None and dt_series.notna().any():
    # choose frequency and aggregation
    freq = st.selectbox("Resample frequency", ["H - Hourly", "D - Daily", "W - Weekly", "M - Monthly"], index=2)
    rule = freq.split(" - ")[0]
    agg_mode = st.radio("Aggregation", ["sum", "mean"], index=0, horizontal=True)

    # choose Y
    y_options = []
    if price_col != "(none)" and price_col in df.columns:
        y_options.append(price_col)
    y_options = y_options or ["(count)"]
    y_col = st.selectbox("Y-axis", y_options, index=0)

    dft = df.copy()
    dft["_dt"] = dt_series

    dft = dft.dropna(subset=["_dt"]).set_index("_dt")

    if y_col == "(count)":
        ts = dft.resample(rule).size().rename("count").reset_index()
        fig = px.line(ts, x="_dt", y="count", markers=True)
    else:
        if agg_mode == "sum":
            ts = dft.resample(rule)[y_col].sum().reset_index()
        else:
            ts = dft.resample(rule)[y_col].mean().reset_index()
        fig = px.line(ts, x="_dt", y=y_col, markers=True)

    fig.update_layout(xaxis_title="Date/Time")
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Pick a real date column (and optionally a time-of-day column) to build a proper timeline.")

# =========================
# Revenue by Ticket Type & Class
# =========================
st.subheader("💳 Revenue by Ticket Type & Class")
if price_col != "(none)" and price_col in df.columns:
    cols = []
    if ticket_type_col != "(none)" and ticket_type_col in df.columns: cols.append(ticket_type_col)
    if class_col != "(none)" and class_col in df.columns: cols.append(class_col)

    if cols:
        pivot = df.pivot_table(index=cols, values=price_col, aggfunc="sum").reset_index()
        fig_bar = px.bar(pivot, x=cols[0], y=price_col, color=cols[1] if len(cols) > 1 else None,
                         barmode="group", title="Revenue Breakdown")
        st.plotly_chart(fig_bar, use_container_width=True)

        # Share (percentage)
        total = pivot[price_col].sum()
        if ticket_type_col != "(none)" and ticket_type_col in df.columns:
            by_type = pivot.groupby(ticket_type_col)[price_col].sum().reset_index()
            by_type["share_%"] = (by_type[price_col] / total * 100).round(2)
            c1, c2 = st.columns(2)
            with c1:
                fig_pie = px.pie(by_type, names=ticket_type_col, values=price_col, title="Share by Ticket Type")
                st.plotly_chart(fig_pie, use_container_width=True)
            if class_col != "(none)" and class_col in df.columns:
                with c2:
                    by_class = pivot.groupby(class_col)[price_col].sum().reset_index()
                    fig_pie2 = px.pie(by_class, names=class_col, values=price_col, title="Share by Class")
                    st.plotly_chart(fig_pie2, use_container_width=True)
    else:
        st.info("Map at least one of: Ticket Type or Class to see this section.")
else:
    st.info("Map the Price/Revenue column to see revenue breakdowns.")

# =========================
# Top Routes & Station Flow
# =========================
st.subheader("🛤️ Top Routes & Station Flow")
if route_name in df.columns or (dep_col in df.columns and arr_col in df.columns):
    route_col = route_name if route_name in df.columns else None
    if route_col is None and dep_col != "(none)" and arr_col != "(none)":
        df["_route_tmp"] = df[dep_col].astype(str) + " → " + df[arr_col].astype(str)
        route_col = "_route_tmp"

    topn = st.slider("Top N routes", 5, 50, 15)
    if price_col != "(none)" and price_col in df.columns:
        top_routes = (df.groupby(route_col)[price_col]
                        .sum()
                        .sort_values(ascending=False)
                        .head(topn)
                        .reset_index())
        fig_routes = px.bar(top_routes, x=route_col, y=price_col, title="Top Routes by Revenue")
    else:
        top_routes = (df[route_col].value_counts().head(topn).reset_index())
        top_routes.columns = [route_col, "count"]
        fig_routes = px.bar(top_routes, x=route_col, y="count", title="Top Routes by Trips")
    st.plotly_chart(fig_routes, use_container_width=True)

    # Station inflow/outflow counts
    if dep_col != "(none)" and arr_col != "(none)":
        c1, c2 = st.columns(2)
        with c1:
            outflow = df[dep_col].value_counts().head(topn).reset_index()
            outflow.columns = ["station", "departures"]
            fig_out = px.bar(outflow, x="station", y="departures", title="Top Departure Stations (count)")
            st.plotly_chart(fig_out, use_container_width=True)
        with c2:
            inflow = df[arr_col].value_counts().head(topn).reset_index()
            inflow.columns = ["station", "arrivals"]
            fig_in = px.bar(inflow, x="station", y="arrivals", title="Top Arrival Stations (count)")
            st.plotly_chart(fig_in, use_container_width=True)
else:
    st.info("Map Departure and Arrival columns to see routes and station flow.")

# =========================
# Distributions & Correlations  (UPDATED)
# =========================
st.subheader("📊 Distributions & Correlations")

# Create helper numeric columns so we always have >= 2 numeric fields
make_helpers = st.checkbox(
    "Create helper numeric columns (trip_count, month_num, weekday_num)",
    value=True,
    help="Adds simple numeric features so you always have at least two numeric columns."
)

if make_helpers:
    df["trip_count"] = 1
    if date_col != "(none)" and date_col in df.columns and pd.api.types.is_datetime64_any_dtype(df[date_col]):
        df["month_num"] = df[date_col].dt.month
        df["weekday_num"] = df[date_col].dt.weekday  # 0=Mon .. 6=Sun

numdf = df.select_dtypes(include="number").copy()

c1, c2 = st.columns(2)

with c1:
    numeric_cols = list(numdf.columns)
    if len(numeric_cols) == 0:
        st.info("No numeric columns found for histogram.")
    else:
        default_hist_col = price_col if (price_col in numeric_cols) else numeric_cols[0]
        hist_col = st.selectbox("Histogram column", numeric_cols,
                                index=numeric_cols.index(default_hist_col) if default_hist_col in numeric_cols else 0)
        st.plotly_chart(px.histogram(df, x=hist_col, nbins=40, title=f"Distribution: {hist_col}"),
                        use_container_width=True)

with c2:
    if len(numdf.columns) < 2:
        st.info("Need at least two numeric columns for a correlation heatmap.")
    else:
        defaults = [c for c in ["price", "Price", price_col, "trip_count", "month_num", "weekday_num"]
                    if c in numdf.columns]
        pick_cols = st.multiselect(
            "Numeric columns for correlation",
            options=list(numdf.columns),
            default=defaults if len(defaults) >= 2 else list(numdf.columns)[:2]
        )
        if len(pick_cols) >= 2:
            corr = numdf[pick_cols].corr(numeric_only=True)
            fig_heat = px.imshow(corr, text_auto=True, aspect="auto", title="Correlation Heatmap")
            st.plotly_chart(fig_heat, use_container_width=True)
        else:
            st.info("Select at least two numeric columns above to draw the heatmap.")

# =========================
# Raw Table (with filters)
# =========================
st.subheader("🧾 Data Preview")
st.dataframe(df.head(500))

st.caption("Tip: use the sidebar to map columns & filter the view. Export charts from the Plotly toolbar.")
