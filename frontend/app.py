"""
PulseCast — Streamlit Dashboard (CP5+CP6: Production Frontend).

Features:
  - CSV upload with auto-detection
  - Demo mode with synthetic NPCI-calibrated data
  - Historical transaction visualization (Plotly)
  - Festival calendar overlay (live API)
  - Salary-day detection display
  - 30-day forecast with confidence intervals (TimesFM / statistical)
  - Surge detection timeline
  - Festival before/after impact analysis
  - Actionable alerts engine
  - Financial savings simulator
  - Multi-merchant comparison view (NEW CP6)
  - Downloadable JSON/CSV reports (NEW CP6)
  - API pipeline integration (NEW CP5)
  - Parameter tuning sidebar (NEW CP6)
"""

from __future__ import annotations

import asyncio
import io
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Add project root to path for imports
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.config import get_settings
from backend.services.csv_parser import CSVParser
from backend.services.festival_api import get_festival_service
from backend.services.salary_detection import detect_salary_days, get_salary_day_summary
from backend.services.intelligence import (
    compute_basic_stats,
    compute_full_insights,
)
from backend.services.forecaster import TimesFMForecaster
from backend.data.synthetic import SyntheticGenerator, get_available_profiles
from frontend.components.charts import (
    plot_historical,
    plot_weekly_pattern,
    plot_monthly_heatmap,
    plot_forecast,
    plot_surge_timeline,
    plot_comparison,
)
from frontend.components.cards import (
    render_stats_cards,
    render_salary_day_card,
    render_forecast_summary_cards,
    render_savings_cards,
    render_before_after_cards,
)
from frontend.components.alerts import render_festival_calendar, render_alerts

# ── Page Config ──────────────────────────────────────────────────────

st.set_page_config(
    page_title="PulseCast — UPI Merchant Forecaster",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Async helper ─────────────────────────────────────────────────────

def run_async(coro):
    """Run async coroutine from sync Streamlit context."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, coro).result()
        else:
            return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


# ── Hero Section ─────────────────────────────────────────────────────

st.markdown(
    """
    <div style="text-align: center; padding: 1rem 0;">
        <h1 style="margin-bottom: 0.2rem;">📊 PulseCast</h1>
        <p style="font-size: 1.2rem; color: #888;">
            UPI Merchant Transaction Volume Forecaster
        </p>
        <p style="font-size: 0.9rem; color: #666;">
            Powered by <a href="https://arxiv.org/abs/2310.10688" target="_blank">TimesFM</a> (ICML 2024) 
            · Festival-aware patterns · Dynamic holiday intervention
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

st.divider()

# ── Sidebar ──────────────────────────────────────────────────────────

with st.sidebar:
    st.header("🔧 Configuration")
    settings = get_settings()

    mode = st.radio(
        "Data Source",
        ["🎭 Demo Mode", "📁 Upload CSV", "🔄 Compare Merchants"],
        index=0,
        help="Demo generates NPCI-calibrated synthetic data. Upload your own UPI exports. Compare runs multi-merchant analysis.",
    )

    if mode == "🎭 Demo Mode":
        profiles = get_available_profiles()
        merchant_type = st.selectbox(
            "Merchant Type",
            list(profiles.keys()),
            format_func=lambda k: f"{k.title()} — {profiles[k]}",
        )
        n_days = st.slider("History (days)", 90, 730, 365, step=30)
    elif mode == "🔄 Compare Merchants":
        profiles = get_available_profiles()
        compare_types = st.multiselect(
            "Select Merchant Types",
            list(profiles.keys()),
            default=list(profiles.keys()),
            format_func=lambda k: k.title(),
        )
        n_days = st.slider("History (days)", 90, 730, 365, step=30)
        merchant_type = None
    else:
        merchant_type = None
        n_days = None

    st.divider()

    # ── Parameter Tuning ─────────────────────────────────────────
    st.subheader("⚙️ Forecast Parameters")
    forecast_horizon = st.slider(
        "Forecast Horizon (days)", 7, 90, settings.forecast_horizon, step=1,
        help="Number of days to forecast into the future",
    )
    surge_threshold = st.slider(
        "Surge Z-Score Threshold", 1.0, 4.0, settings.surge_z_threshold, step=0.1,
        help="Lower = more sensitive surge detection",
    )

    st.divider()

    # ── Export Format ────────────────────────────────────────────
    st.subheader("📥 Export Settings")
    export_format = st.radio(
        "Report Format", ["JSON", "CSV"], index=0, horizontal=True,
    )

    st.divider()
    st.caption(
        f"Country: {settings.country_code} · "
        f"Calendarific: {'✅' if settings.calendarific_api_key else '❌ (set in .env)'}"
    )
    st.caption("CP6: Production Dashboard + Full API Pipeline")


# ── Helper: Export data ──────────────────────────────────────────────

def build_export_data(daily_data, forecast_result, insights, summary, merchant_label):
    """Build export payload for download button."""
    records = daily_data.to_dict(orient="records")
    for r in records:
        r["date"] = r["date"].isoformat() if hasattr(r["date"], "isoformat") else str(r["date"])

    report = {
        "report_type": "PulseCast Forecast Report",
        "merchant_type": merchant_label,
        "summary": summary,
        "historical_data": {"days": len(records), "records": records},
        "forecast": forecast_result,
        "insights": insights,
    }
    return report


# ── Main Content ─────────────────────────────────────────────────────

daily_data: pd.DataFrame | None = None

if mode == "🎭 Demo Mode":
    with st.spinner("Generating NPCI-calibrated synthetic data..."):
        gen = SyntheticGenerator(seed=42)
        daily_data = run_async(gen.generate(
            merchant_type=merchant_type,
            n_days=n_days,
            end_date=date.today(),
        ))
        st.success(f"Generated {len(daily_data)} days of synthetic {merchant_type} data")

elif mode == "📁 Upload CSV":
    uploaded = st.file_uploader(
        "Upload UPI Transaction CSV",
        type=["csv"],
        help="Supports PhonePe, Paytm, GPay, and generic UPI exports",
    )
    if uploaded is not None:
        with st.spinner("Parsing CSV..."):
            try:
                parser = CSVParser()
                text = uploaded.read().decode("utf-8", errors="replace")
                daily_data = parser.parse(io.StringIO(text))
                merchant_type = "uploaded"
                st.success(f"Parsed {len(daily_data)} days of transaction data")
            except ValueError as e:
                st.error(f"CSV parsing failed: {e}")

elif mode == "🔄 Compare Merchants":
    if compare_types and len(compare_types) >= 2:
        with st.spinner(f"Running multi-merchant comparison ({len(compare_types)} types)..."):
            comparison_results = {}

            for mtype in compare_types:
                gen = SyntheticGenerator(seed=hash(mtype) % 10000)
                df = run_async(gen.generate(
                    merchant_type=mtype,
                    n_days=n_days,
                    end_date=date.today(),
                ))
                forecaster = TimesFMForecaster()
                fc = run_async(forecaster.forecast(
                    daily_data=df,
                    horizon=forecast_horizon,
                ))
                stats = compute_basic_stats(df)
                comparison_results[mtype] = {
                    "data": df,
                    "forecast": fc,
                    "stats": stats,
                }

            st.success(f"Compared {len(compare_types)} merchant types")

            # ── Comparison Dashboard ─────────────────────────────
            st.subheader("🔄 Multi-Merchant Comparison")

            # Summary metrics
            cols = st.columns(len(compare_types))
            for i, mtype in enumerate(compare_types):
                with cols[i]:
                    stats = comparison_results[mtype]["stats"]
                    st.markdown(f"### {mtype.title()}")
                    st.metric("Avg Daily Txns", f"{stats.get('avg_daily_txns', 0):.0f}")
                    st.metric("Avg Daily Revenue", f"₹{stats.get('avg_daily_revenue', 0):,.0f}")
                    fc = comparison_results[mtype]["forecast"]
                    fc_avg = sum(fc["mean"]) / len(fc["mean"]) if fc["mean"] else 0
                    st.metric("Forecast Avg", f"{fc_avg:.0f} txns/day")

            st.divider()

            # Comparison chart
            fig_compare = plot_comparison(comparison_results)
            st.plotly_chart(fig_compare, use_container_width=True)

            st.divider()

            # Rankings
            st.subheader("🏆 Rankings")
            rank_data = []
            for mtype in compare_types:
                s = comparison_results[mtype]["stats"]
                fc = comparison_results[mtype]["forecast"]
                fc_avg = sum(fc["mean"]) / len(fc["mean"]) if fc["mean"] else 0
                rank_data.append({
                    "Merchant": mtype.title(),
                    "Avg Daily Txns": s.get("avg_daily_txns", 0),
                    "Avg Daily Revenue": s.get("avg_daily_revenue", 0),
                    "Forecast Avg Txns": round(fc_avg, 1),
                    "Max Daily Txns": s.get("max_daily_txns", 0),
                })

            rank_df = pd.DataFrame(rank_data)
            rank_df = rank_df.sort_values("Avg Daily Txns", ascending=False)
            st.dataframe(rank_df, use_container_width=True, hide_index=True)

    else:
        st.info("Select at least 2 merchant types to compare.")


# ── Display Data ─────────────────────────────────────────────────────

if daily_data is not None and not daily_data.empty:

    # ── Summary Cards ────────────────────────────────────────────
    stats = compute_basic_stats(daily_data)
    render_stats_cards(stats)

    st.divider()

    # ── Historical Chart ─────────────────────────────────────────
    st.subheader("📈 Historical Transaction Trends")

    # Fetch festivals for chart overlay
    years = list(set(pd.to_datetime(daily_data["date"]).dt.year))
    festival_svc = get_festival_service()
    all_festivals = {}
    for year in years:
        try:
            year_fests = run_async(festival_svc.get_festival_dates(year))
            all_festivals.update(year_fests)
        except Exception:
            pass

    fig = plot_historical(daily_data, festival_dates=all_festivals)
    st.plotly_chart(fig, use_container_width=True)

    # ── Weekly Pattern ───────────────────────────────────────────
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("📅 Weekly Pattern")
        fig_weekly = plot_weekly_pattern(daily_data)
        st.plotly_chart(fig_weekly, use_container_width=True)

    with col2:
        st.subheader("🗓️ Monthly Heatmap")
        fig_monthly = plot_monthly_heatmap(daily_data)
        st.plotly_chart(fig_monthly, use_container_width=True)

    st.divider()

    # ── Salary Day Detection ─────────────────────────────────────
    st.subheader("💰 Salary-Day Detection")
    salary_days = detect_salary_days(daily_data)
    salary_summary = get_salary_day_summary(daily_data, salary_days)
    render_salary_day_card(salary_summary)

    st.divider()

    # ── Festival Calendar ────────────────────────────────────────
    st.subheader("🎉 Festival Calendar (Live from API)")
    render_festival_calendar(all_festivals)

    st.divider()

    # ── Forecast ─────────────────────────────────────────────────
    st.subheader(f"🔮 {forecast_horizon}-Day Forecast")

    with st.spinner("Running forecast engine..."):
        forecaster = TimesFMForecaster()
        forecast_result = run_async(forecaster.forecast(
            daily_data=daily_data,
            horizon=forecast_horizon,
            festival_dates=all_festivals if all_festivals else None,
            salary_days=salary_days if salary_days else None,
        ))

    engine_label = forecast_result.get("engine", "unknown").upper()
    holiday_tag = " · Holiday-adjusted" if forecast_result.get("holiday_adjusted") else ""
    st.success(
        f"Forecast generated: **{engine_label}** engine "
        f"({forecast_result.get('context_days', 0)} days context{holiday_tag})"
    )

    # Forecast summary cards
    from backend.services.intelligence import compute_forecast_summary
    fc_summary = compute_forecast_summary(daily_data, forecast_result)
    render_forecast_summary_cards(fc_summary)

    # Forecast chart
    fig_forecast = plot_forecast(
        daily_data, forecast_result, festival_dates=all_festivals
    )
    st.plotly_chart(fig_forecast, use_container_width=True)

    st.divider()

    # ── Business Intelligence ────────────────────────────────────
    st.subheader("📊 Business Intelligence")

    with st.spinner("Computing insights..."):
        insights = compute_full_insights(
            daily_data=daily_data,
            forecast_data=forecast_result,
            festival_dates=all_festivals if all_festivals else None,
            salary_days=salary_days if salary_days else None,
        )

    # ── Actionable Alerts ────────────────────────────────────────
    st.subheader("🚨 Actionable Alerts")
    render_alerts(insights.get("alerts", []))

    st.divider()

    # ── Surge Detection ──────────────────────────────────────────
    surges = insights.get("surges", [])
    if surges:
        st.subheader(f"⚡ Surge Detection ({len(surges)} events)")
        fig_surges = plot_surge_timeline(daily_data, surges)
        st.plotly_chart(fig_surges, use_container_width=True)
        st.divider()

    # ── Festival Impact Analysis ─────────────────────────────────
    festival_impacts = insights.get("festival_impact", [])
    if festival_impacts:
        st.subheader("🎉 Festival Before/After Impact")
        render_before_after_cards(festival_impacts)
        st.divider()

    # ── Savings Simulator ────────────────────────────────────────
    st.subheader("💰 Forecasting Savings Simulator")
    render_savings_cards(insights.get("savings", {}))

    st.divider()

    # ── Export / Download Section ─────────────────────────────────
    st.subheader("📥 Download Report")

    report_data = build_export_data(
        daily_data, forecast_result, insights, stats,
        merchant_type or "merchant",
    )

    col_dl1, col_dl2 = st.columns(2)

    with col_dl1:
        json_str = json.dumps(report_data, indent=2, default=str)
        st.download_button(
            label="📄 Download JSON Report",
            data=json_str,
            file_name=f"pulsecast_{merchant_type or 'report'}.json",
            mime="application/json",
            use_container_width=True,
        )

    with col_dl2:
        # Build CSV
        csv_lines = []
        csv_lines.append("# PulseCast Forecast Report")
        csv_lines.append(f"# Engine: {forecast_result.get('engine', 'unknown')}")
        csv_lines.append(f"# Holiday Adjusted: {forecast_result.get('holiday_adjusted', False)}")
        csv_lines.append("")
        csv_lines.append("date,predicted_txns,lower_80,upper_80,lower_50,upper_50,predicted_revenue")
        for i, d in enumerate(forecast_result.get("dates", [])):
            csv_lines.append(
                f"{d},"
                f"{forecast_result['mean'][i]},"
                f"{forecast_result['lower_80'][i]},"
                f"{forecast_result['upper_80'][i]},"
                f"{forecast_result['lower_50'][i]},"
                f"{forecast_result['upper_50'][i]},"
                f"{forecast_result['revenue_mean'][i]}"
            )
        csv_content = "\n".join(csv_lines)
        st.download_button(
            label="📊 Download CSV Forecast",
            data=csv_content,
            file_name=f"pulsecast_{merchant_type or 'forecast'}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.divider()

    # ── Research Section ─────────────────────────────────────────
    with st.expander("📚 Research & Methodology"):
        st.markdown(
            """
            ### Research Foundation

            | Paper / Source | Key Idea | Where Applied |
            |---|---|---|
            | [TimesFM (arXiv:2310.10688)](https://arxiv.org/abs/2310.10688) | Zero-shot forecasting via patched-decoder transformer | Core engine (CP3) |
            | Holiday Intervention Analysis (JDMDC 2024) | Binary holiday indicators + pre/post decay | Festival features |
            | Fourier Features (Prophet/N-BEATS) | Cyclical encoding of day/week/month | Seasonal covariates |
            | [NPCI UPI Statistics](https://www.npci.org.in/what-we-do/upi/product-statistics) | Real UPI volume trends, P2P vs P2M | Synthetic calibration |

            ### Architecture
            - **Data Layer (CP2):** CSV auto-detect parser, NPCI-calibrated synthetic generator,
              dynamic festival API integration (Calendarific + Nager.Date), salary-day detection
            - **Forecast Engine (CP3):** Dual-engine (TimesFM 2.0 / Statistical fallback)
              with Fourier + holiday post-hoc adjustment layer
            - **BI Layer (CP4):** Surge detection (z-score), alert engine,
              before/after festival impact, savings simulator
            - **API Layer (CP5):** Production FastAPI — pipeline, export, compare, middleware,
              LRU cache, rate limiter, structured logging
            - **Dashboard (CP6):** Streamlit with Plotly charts, parameter tuning,
              multi-merchant comparison, downloadable reports
            """
        )

    # ── API Info Footer ──────────────────────────────────────────
    with st.expander("🔗 API Endpoints (for developers)"):
        st.markdown(
            """
            | Endpoint | Method | Description |
            |---|---|---|
            | `/api/pipeline` | POST | Full orchestration — single call, complete result |
            | `/api/upload-csv` | POST | Upload CSV → parsed daily data |
            | `/api/demo` | GET | Generate NPCI-calibrated synthetic data |
            | `/api/forecast` | POST | Run TimesFM/Statistical forecast |
            | `/api/insights` | POST | Full BI insights (surges, alerts, savings) |
            | `/api/festivals/{year}` | GET | Live festival data |
            | `/api/compare` | POST | Multi-merchant side-by-side comparison |
            | `/api/export` | POST | Download JSON/CSV report |
            | `/api/health` | GET | System health + cache stats |
            | `/api/cache/clear` | POST | Clear forecast cache |

            Swagger UI: [/docs](/docs) · ReDoc: [/redoc](/redoc)
            """
        )

else:
    if mode != "🔄 Compare Merchants":
        st.info("👆 Select **Demo Mode** or **Upload CSV** in the sidebar to get started.")
