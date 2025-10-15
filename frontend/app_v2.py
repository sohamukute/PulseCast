"""
PulseCast — Complete Streamlit Dashboard (Soft-Pop Theme).

Full-featured frontend that communicates with the FastAPI backend
via REST API calls. Features:
  - Demo Mode: synthetic NPCI-calibrated data
  - Upload Mode: CSV file upload with auto-detection
  - Compare Mode: multi-merchant side-by-side analysis
  - Full Pipeline: orchestrated forecast + insights
  - Export: downloadable JSON/CSV reports
  - Festival calendar with live API
  - Surge detection & alerts engine
  - Savings simulator
  - Salary day detection
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

# Ensure project root is on path for imports
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st

from frontend.theme import GLOBAL_CSS, COLORS
from frontend.api_client import (
    get_health,
    clear_cache,
    get_demo,
    upload_csv,
    run_pipeline,
    compare_merchants,
    get_festivals,
    export_report,
)
from frontend.charts import (
    plot_historical,
    plot_forecast,
    plot_revenue_forecast,
    plot_weekly_pattern,
    plot_monthly_heatmap,
    plot_surge_timeline,
    plot_comparison_forecasts,
    plot_comparison_bars,
)
from frontend.widgets import (
    render_stat_cards,
    render_extended_stats,
    render_forecast_cards,
    render_peak_low_cards,
    render_savings,
    render_alerts,
    render_salary_info,
    render_festival_calendar,
    render_health_badge,
    render_rankings,
    render_festival_impact,
    render_surge_summary,
    render_pipeline_meta,
)


# ── Page Config ──────────────────────────────────────────────────────

st.set_page_config(
    page_title="PulseCast — UPI Merchant Forecaster",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inject soft-pop theme CSS
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


# ── Hero ─────────────────────────────────────────────────────────────

st.markdown("""
<div class="hero">
    <h1>📊 PulseCast</h1>
    <div class="subtitle">UPI Merchant Transaction Volume Forecaster</div>
    <div>
        <span class="tech-badge">TimesFM (ICML 2024)</span>
        <span class="tech-badge">Festival-Aware</span>
        <span class="tech-badge">Holiday Intervention</span>
        <span class="tech-badge">Salary Detection</span>
    </div>
</div>
""", unsafe_allow_html=True)

st.divider()


# ── Sidebar ──────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown(f"### ⚙️ Configuration")

    # Health status
    health = get_health()
    render_health_badge(health)
    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Mode selection
    mode = st.radio(
        "📌 Data Source",
        ["🎭 Demo Mode", "📁 Upload CSV", "🔄 Compare Merchants"],
        index=0,
        help="Demo: synthetic NPCI data · Upload: your UPI exports · Compare: multi-merchant",
    )

    st.divider()

    # Mode-specific controls
    if mode == "🎭 Demo Mode":
        merchant_type = st.selectbox(
            "🏪 Merchant Type",
            ["kirana", "restaurant", "pharmacy", "general"],
            format_func=lambda x: {
                "kirana": "🏪 Kirana — Neighborhood grocery",
                "restaurant": "🍽️ Restaurant — Food stall",
                "pharmacy": "💊 Pharmacy — Medical store",
                "general": "🏬 General — Small merchant",
            }[x],
        )
        history_days = st.slider("📅 History Days", 90, 730, 365, step=30)
        forecast_horizon = st.slider("🔮 Forecast Horizon", 7, 90, 30, step=7)

        st.divider()
        include_festivals = st.toggle("🎉 Festival Detection", value=True)
        include_salary = st.toggle("💳 Salary Day Detection", value=True)

    elif mode == "📁 Upload CSV":
        uploaded_file = st.file_uploader(
            "📄 Upload UPI CSV",
            type=["csv"],
            help="Supports PhonePe, Paytm, GPay, generic UPI exports",
        )
        forecast_horizon = st.slider("🔮 Forecast Horizon", 7, 90, 30, step=7)
        include_festivals = st.toggle("🎉 Festival Detection", value=True)
        include_salary = st.toggle("💳 Salary Day Detection", value=True)

    else:  # Compare
        available_types = ["kirana", "restaurant", "pharmacy", "general"]
        selected_types = st.multiselect(
            "🏪 Merchant Types",
            available_types,
            default=["kirana", "restaurant"],
            help="Select 2+ types to compare",
        )
        compare_days = st.slider("📅 History Days", 90, 730, 365, step=30)
        compare_horizon = st.slider("🔮 Forecast Horizon", 7, 90, 30, step=7)

    st.divider()

    # Cache control
    if st.button("🗑️ Clear Cache", use_container_width=True):
        try:
            result = clear_cache()
            st.success(f"Cache cleared ({result.get('cleared', 0)} entries)")
        except Exception as e:
            st.error(f"Failed: {e}")

    # About
    with st.expander("ℹ️ About PulseCast"):
        cache = health.get("cache", {})
        engines = health.get("engines", {})
        st.markdown(f"""
        **Version:** {health.get('version', '?')}

        **Engines:**
        - TimesFM: {'✅' if engines.get('timesfm_available') else '❌'}
        - Statistical: ✅

        **Cache:** {cache.get('size', 0)}/{cache.get('max_size', 256)}
        entries · {cache.get('hit_rate_pct', 0):.0f}% hit rate
        """)


# ══════════════════════════════════════════════════════════════════════
# MAIN CONTENT AREA
# ══════════════════════════════════════════════════════════════════════


# ── DEMO MODE ────────────────────────────────────────────────────────

if mode == "🎭 Demo Mode":
    with st.spinner("Generating synthetic data & running pipeline..."):
        try:
            # Get demo data
            demo = get_demo(merchant_type, history_days)
            daily_data = demo["daily_data"]
            summary = demo["summary"]

            # Run full pipeline
            pipeline = run_pipeline(
                daily_data=daily_data,
                horizon=forecast_horizon,
                include_festivals=include_festivals,
                include_salary_detection=include_salary,
                merchant_type=merchant_type,
                use_cache=True,
            )
        except Exception as e:
            st.error(f"⚠️ Backend error: {e}")
            st.info("Make sure the backend server is running: `uvicorn backend.main:app`")
            st.stop()

    # ── Summary Stats ────────────────────────────────────────────────
    st.markdown(f"### 📋 {merchant_type.title()} Merchant — {history_days} Day Overview")
    render_stat_cards(summary)

    st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

    insights = pipeline.get("insights", {})
    basic_stats = insights.get("basic_stats", {})
    if basic_stats:
        render_extended_stats(basic_stats)

    st.divider()

    # ── Historical Chart ─────────────────────────────────────────────
    st.markdown("### 📈 Historical Transactions")
    festival_dates = pipeline.get("festivals", {})
    fig_hist = plot_historical(daily_data, festival_dates)
    st.plotly_chart(fig_hist, use_container_width=True)

    # Weekly + Heatmap side-by-side
    c1, c2 = st.columns(2)
    with c1:
        fig_weekly = plot_weekly_pattern(daily_data)
        st.plotly_chart(fig_weekly, use_container_width=True)
    with c2:
        fig_heatmap = plot_monthly_heatmap(daily_data)
        st.plotly_chart(fig_heatmap, use_container_width=True)

    st.divider()

    # ── Salary Day Detection ─────────────────────────────────────────
    salary_summary = pipeline.get("salary_summary", {})
    if salary_summary and salary_summary.get("detected"):
        st.markdown("### 💳 Salary Day Detection")
        render_salary_info(salary_summary)
        st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

    # ── Festival Calendar ────────────────────────────────────────────
    if include_festivals:
        with st.expander("🎉 Festival Calendar", expanded=False):
            try:
                year = date.today().year
                fest_data = get_festivals(year)
                render_festival_calendar(fest_data.get("festivals", []))
                st.caption(f"Source: {fest_data.get('source', 'N/A')} · {fest_data.get('count', 0)} festivals")
            except Exception:
                st.info("Festival data unavailable.")

    st.divider()

    # ── Forecast ─────────────────────────────────────────────────────
    forecast = pipeline.get("forecast", {})
    if forecast and forecast.get("dates"):
        st.markdown(f"### 🔮 {forecast_horizon}-Day Forecast")

        # Forecast summary cards
        forecast_summary = insights.get("forecast_summary", {})
        if forecast_summary:
            render_forecast_cards(forecast_summary)
            st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
            render_peak_low_cards(forecast_summary)

        st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

        # Forecast chart
        fig_fc = plot_forecast(daily_data, forecast)
        st.plotly_chart(fig_fc, use_container_width=True)

        # Revenue forecast
        if "revenue_mean" in forecast:
            fig_rev = plot_revenue_forecast(daily_data, forecast)
            st.plotly_chart(fig_rev, use_container_width=True)

        st.divider()

    # ── Alerts ───────────────────────────────────────────────────────
    alerts = insights.get("alerts", [])
    if alerts:
        st.markdown(f"### 🚨 Alerts ({len(alerts)})")
        render_alerts(alerts)
        st.divider()

    # ── Surge Detection ──────────────────────────────────────────────
    surges = insights.get("surges", [])
    st.markdown("### ⚡ Surge Detection")
    render_surge_summary(surges)
    if surges:
        fig_surge = plot_surge_timeline(daily_data, surges)
        st.plotly_chart(fig_surge, use_container_width=True)

    st.divider()

    # ── Festival Impact ──────────────────────────────────────────────
    festival_impact = insights.get("festival_impact", [])
    if festival_impact:
        st.markdown("### 🎉 Festival Impact Analysis")
        render_festival_impact(festival_impact)
        st.divider()

    # ── Savings Simulator ────────────────────────────────────────────
    savings = insights.get("savings", {})
    if savings:
        st.markdown("### 💰 Financial Savings Simulator")
        render_savings(savings)
        st.divider()

    # ── Pipeline Metadata ────────────────────────────────────────────
    meta = pipeline.get("meta", {})
    if meta:
        with st.expander("⚙️ Pipeline Metadata", expanded=False):
            render_pipeline_meta(meta)

    # ── Export ────────────────────────────────────────────────────────
    st.markdown("### 📥 Export Report")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("📄 Download JSON Report", use_container_width=True):
            try:
                resp = export_report(
                    daily_data=daily_data,
                    forecast=forecast,
                    fmt="json",
                    insights=insights,
                    summary=summary,
                    merchant_type=merchant_type,
                )
                st.download_button(
                    "💾 Save JSON",
                    data=resp.content,
                    file_name=f"pulsecast_{merchant_type}_report.json",
                    mime="application/json",
                    use_container_width=True,
                )
            except Exception as e:
                st.error(f"Export failed: {e}")

    with c2:
        if st.button("📊 Download CSV Report", use_container_width=True):
            try:
                resp = export_report(
                    daily_data=daily_data,
                    forecast=forecast,
                    fmt="csv",
                    merchant_type=merchant_type,
                )
                st.download_button(
                    "💾 Save CSV",
                    data=resp.content,
                    file_name=f"pulsecast_{merchant_type}_report.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            except Exception as e:
                st.error(f"Export failed: {e}")


# ── UPLOAD CSV MODE ──────────────────────────────────────────────────

elif mode == "📁 Upload CSV":
    st.markdown("### 📁 Upload UPI Transaction CSV")
    st.markdown(f"""
    <div class="pulse-card">
        <div class="card-label">Supported Formats</div>
        <div style="margin-top: 8px; font-size: 0.9rem; line-height: 1.6;">
            <strong>PhonePe:</strong> <code>Date, Amount, Status</code><br>
            <strong>Paytm:</strong> <code>Transaction Date, Transaction Amount</code><br>
            <strong>GPay:</strong> <code>date, amount</code><br>
            <strong>Generic:</strong> Any CSV with a date column and an amount/value column
        </div>
    </div>
    """, unsafe_allow_html=True)

    if "uploaded_file" in dir() and uploaded_file is not None:
        with st.spinner("Parsing CSV and running analysis pipeline..."):
            try:
                # Upload and parse
                file_bytes = uploaded_file.read()
                upload_result = upload_csv(file_bytes, uploaded_file.name)
                daily_data = upload_result["daily_data"]
                summary = upload_result["summary"]

                # Run pipeline
                pipeline = run_pipeline(
                    daily_data=daily_data,
                    horizon=forecast_horizon,
                    include_festivals=include_festivals,
                    include_salary_detection=include_salary,
                    use_cache=True,
                )
            except Exception as e:
                st.error(f"⚠️ Error: {e}")
                st.stop()

        # ── Summary ──────────────────────────────────────────────────
        st.markdown("### 📋 Uploaded Data Overview")
        render_stat_cards(summary)
        st.divider()

        insights = pipeline.get("insights", {})

        # ── Historical Chart ─────────────────────────────────────────
        st.markdown("### 📈 Transaction History")
        fig_hist = plot_historical(daily_data, pipeline.get("festivals", {}))
        st.plotly_chart(fig_hist, use_container_width=True)

        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(plot_weekly_pattern(daily_data), use_container_width=True)
        with c2:
            st.plotly_chart(plot_monthly_heatmap(daily_data), use_container_width=True)

        st.divider()

        # ── Salary Detection ─────────────────────────────────────────
        salary_summary = pipeline.get("salary_summary", {})
        if salary_summary and salary_summary.get("detected"):
            st.markdown("### 💳 Salary Day Detection")
            render_salary_info(salary_summary)
            st.divider()

        # ── Forecast ─────────────────────────────────────────────────
        forecast = pipeline.get("forecast", {})
        if forecast and forecast.get("dates"):
            st.markdown(f"### 🔮 {forecast_horizon}-Day Forecast")
            forecast_summary = insights.get("forecast_summary", {})
            if forecast_summary:
                render_forecast_cards(forecast_summary)
                render_peak_low_cards(forecast_summary)

            fig_fc = plot_forecast(daily_data, forecast)
            st.plotly_chart(fig_fc, use_container_width=True)

            if "revenue_mean" in forecast:
                fig_rev = plot_revenue_forecast(daily_data, forecast)
                st.plotly_chart(fig_rev, use_container_width=True)

            st.divider()

        # ── Alerts ───────────────────────────────────────────────────
        alerts = insights.get("alerts", [])
        if alerts:
            st.markdown(f"### 🚨 Alerts ({len(alerts)})")
            render_alerts(alerts)
            st.divider()

        # ── Surge Detection ──────────────────────────────────────────
        surges = insights.get("surges", [])
        st.markdown("### ⚡ Surge Detection")
        render_surge_summary(surges)
        if surges:
            fig_surge = plot_surge_timeline(daily_data, surges)
            st.plotly_chart(fig_surge, use_container_width=True)

        st.divider()

        # ── Savings ──────────────────────────────────────────────────
        savings = insights.get("savings", {})
        if savings:
            st.markdown("### 💰 Financial Savings Simulator")
            render_savings(savings)
            st.divider()

        # ── Export ───────────────────────────────────────────────────
        st.markdown("### 📥 Export Report")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("📄 JSON Report", key="upload_json", use_container_width=True):
                try:
                    resp = export_report(daily_data=daily_data, forecast=forecast, fmt="json", insights=insights)
                    st.download_button("💾 Save JSON", data=resp.content, file_name="pulsecast_report.json", mime="application/json")
                except Exception as e:
                    st.error(str(e))
        with c2:
            if st.button("📊 CSV Report", key="upload_csv_export", use_container_width=True):
                try:
                    resp = export_report(daily_data=daily_data, forecast=forecast, fmt="csv")
                    st.download_button("💾 Save CSV", data=resp.content, file_name="pulsecast_report.csv", mime="text/csv")
                except Exception as e:
                    st.error(str(e))

        # ── Pipeline Meta ────────────────────────────────────────────
        meta = pipeline.get("meta", {})
        if meta:
            with st.expander("⚙️ Pipeline Metadata"):
                render_pipeline_meta(meta)

    else:
        # Empty state
        st.markdown(f"""
        <div style="text-align: center; padding: 60px 20px;">
            <div style="font-size: 4rem; margin-bottom: 16px;">📁</div>
            <h3 style="color: {COLORS['muted_fg']};">Upload a CSV to get started</h3>
            <p style="color: {COLORS['muted_fg']}; font-size: 0.9rem;">
                Use the file uploader in the sidebar to analyze your UPI transaction data.
            </p>
        </div>
        """, unsafe_allow_html=True)


# ── COMPARE MERCHANTS MODE ───────────────────────────────────────────

elif mode == "🔄 Compare Merchants":
    st.markdown("### 🔄 Multi-Merchant Comparison")

    if len(selected_types) < 2:
        st.warning("Select at least 2 merchant types in the sidebar.")
        st.stop()

    with st.spinner(f"Comparing {len(selected_types)} merchant types..."):
        try:
            result = compare_merchants(
                merchant_types=selected_types,
                days=compare_days,
                horizon=compare_horizon,
            )
        except Exception as e:
            st.error(f"⚠️ Comparison failed: {e}")
            st.stop()

    merchants = result.get("merchants", [])
    comparison = result.get("comparison", {})

    # ── Rankings ──────────────────────────────────────────────────────
    c1, c2 = st.columns([1, 2])

    with c1:
        render_rankings(comparison)

    with c2:
        # Summary comparison bars
        fig_bars = plot_comparison_bars(merchants)
        st.plotly_chart(fig_bars, use_container_width=True)

    st.divider()

    # ── Forecast Overlay ─────────────────────────────────────────────
    st.markdown("### 🔮 Forecast Comparison")
    fig_comp = plot_comparison_forecasts(merchants)
    st.plotly_chart(fig_comp, use_container_width=True)

    st.divider()

    # ── Individual Merchant Details ───────────────────────────────────
    st.markdown("### 📊 Individual Merchant Details")

    tabs = st.tabs([m["merchant_type"].title() for m in merchants])

    for tab, m in zip(tabs, merchants):
        with tab:
            mtype = m["merchant_type"]
            summary = m.get("summary", {})
            fc_summary = m.get("forecast_summary", {})

            # Stats
            cols = st.columns(4)
            with cols[0]:
                st.metric("Total Transactions", f"{summary.get('total_transactions', 0):,}")
            with cols[1]:
                st.metric("Avg Daily Txns", f"{summary.get('avg_daily_txns', 0):.1f}")
            with cols[2]:
                st.metric("Total Revenue", f"₹{summary.get('total_revenue', 0):,.0f}")
            with cols[3]:
                st.metric("Engine", m.get("engine", "N/A"))

            # Forecast summary
            if fc_summary:
                st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.metric(
                        "Predicted 30d Txns",
                        f"{fc_summary.get('predicted_30d_txns', 0):,}"
                    )
                with c2:
                    st.metric(
                        "Predicted 30d Revenue",
                        f"₹{fc_summary.get('predicted_30d_revenue', 0):,.0f}"
                    )
                with c3:
                    trend = fc_summary.get("trend", {})
                    direction = trend.get("direction", "stable")
                    mag = trend.get("magnitude_pct", 0)
                    st.metric("Trend", f"{direction.title()}", delta=f"{mag:+.1f}%")

            # Salary days
            salary = m.get("salary_days", [])
            if salary:
                st.info(f"💳 Salary days detected: Day {', '.join(str(d) for d in salary)}")


# ══════════════════════════════════════════════════════════════════════
# FOOTER
# ══════════════════════════════════════════════════════════════════════

st.markdown("<div style='height: 40px;'></div>", unsafe_allow_html=True)
st.divider()
st.markdown(f"""
<div style="text-align: center; padding: 16px 0;">
    <span style="color: {COLORS['muted_fg']}; font-size: 0.85rem;">
        PulseCast v2.0 · Built with FastAPI + Streamlit + TimesFM
        · <a href="http://127.0.0.1:8000/docs" target="_blank" style="color: {COLORS['primary']};">API Docs</a>
        · <a href="http://127.0.0.1:8000/redoc" target="_blank" style="color: {COLORS['primary']};">ReDoc</a>
    </span>
</div>
""", unsafe_allow_html=True)
