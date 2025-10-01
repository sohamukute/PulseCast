"""
Impact Metric Cards for PulseCast dashboard.
"""

from __future__ import annotations

import streamlit as st


def render_stats_cards(stats: dict) -> None:
    """Render summary statistics as metric cards."""
    if not stats:
        st.warning("No statistics available")
        return

    cols = st.columns(4)

    with cols[0]:
        st.metric(
            label="📅 Total Days",
            value=f"{stats.get('total_days', 0):,}",
        )

    with cols[1]:
        st.metric(
            label="🔢 Total Transactions",
            value=f"{stats.get('total_transactions', 0):,}",
        )

    with cols[2]:
        st.metric(
            label="💰 Total Revenue",
            value=f"₹{stats.get('total_revenue', 0):,.0f}",
        )

    with cols[3]:
        st.metric(
            label="📊 Avg Daily Txns",
            value=f"{stats.get('avg_daily_txns', 0):.1f}",
        )

    cols2 = st.columns(4)

    with cols2[0]:
        st.metric(
            label="📈 Avg Daily Revenue",
            value=f"₹{stats.get('avg_daily_revenue', 0):,.0f}",
        )

    with cols2[1]:
        st.metric(
            label="🔺 Max Daily Txns",
            value=f"{stats.get('max_daily_txns', 0):,}",
        )

    with cols2[2]:
        st.metric(
            label="📅 Weekday Avg",
            value=f"{stats.get('weekday_avg', 0):.1f}",
        )

    with cols2[3]:
        st.metric(
            label="🏖️ Weekend Avg",
            value=f"{stats.get('weekend_avg', 0):.1f}",
        )


def render_salary_day_card(summary: dict) -> None:
    """Render salary-day detection results."""
    if not summary.get("detected"):
        st.info(
            "🔍 **No recurring salary-day pattern detected.** "
            "This could be because the data doesn't have enough history "
            "or the merchant doesn't have a strong payday pattern."
        )
        return

    days = summary.get("salary_days", [])
    days_str = ", ".join([f"**{d}{'st' if d == 1 else 'th'}**" for d in days])

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            label="💰 Detected Salary Days",
            value=f"Day {', '.join(str(d) for d in days)}",
        )

    with col2:
        st.metric(
            label="📈 Salary-Day Avg Txns",
            value=f"{summary.get('avg_salary_day_txns', 0):.1f}",
        )

    with col3:
        st.metric(
            label="📊 Spike Ratio",
            value=f"{summary.get('avg_spike_ratio', 0):.2f}×",
            help="How many times higher salary-day transactions are vs normal days",
        )

    st.caption(
        f"Auto-detected from historical data using autocorrelation analysis. "
        f"Salary days ({days_str} of each month) show "
        f"{summary.get('avg_spike_ratio', 0):.1f}× normal transaction volume."
    )


def render_forecast_summary_cards(summary: dict) -> None:
    """Render forecast summary as metric cards."""
    if not summary:
        return

    cols = st.columns(4)

    with cols[0]:
        st.metric(
            label="🔮 Predicted 30d Txns",
            value=f"{summary.get('predicted_30d_txns', 0):,}",
        )

    with cols[1]:
        st.metric(
            label="💰 Predicted 30d Revenue",
            value=f"₹{summary.get('predicted_30d_revenue', 0):,.0f}",
        )

    with cols[2]:
        fc_vs_hist = summary.get("forecast_vs_historical", {})
        change = fc_vs_hist.get("change_pct", 0)
        st.metric(
            label="📊 Forecast vs Historical",
            value=f"{fc_vs_hist.get('forecast_avg', 0):.1f}",
            delta=f"{change:+.1f}%",
        )

    with cols[3]:
        trend = summary.get("trend", {})
        direction = trend.get("direction", "stable")
        icon = "📈" if direction == "up" else "📉" if direction == "down" else "➡️"
        st.metric(
            label=f"{icon} Forecast Trend",
            value=direction.title(),
            delta=f"{trend.get('magnitude_pct', 0):+.1f}%",
        )

    # Peak and low days
    col1, col2 = st.columns(2)
    peak = summary.get("peak_day", {})
    low = summary.get("low_day", {})

    with col1:
        if peak.get("date"):
            st.metric(
                label="🔺 Peak Day",
                value=f"{peak['date']}",
                delta=f"~{peak.get('predicted_txns', 0):.0f} txns",
            )

    with col2:
        if low.get("date"):
            st.metric(
                label="🔻 Low Day",
                value=f"{low['date']}",
                delta=f"~{low.get('predicted_txns', 0):.0f} txns",
                delta_color="inverse",
            )


def render_savings_cards(savings: dict) -> None:
    """Render savings estimate cards."""
    if not savings:
        return

    st.markdown("#### 💡 Estimated Savings from Forecasting")

    cols = st.columns(3)

    with cols[0]:
        st.metric(
            label="📅 Monthly Savings",
            value=f"₹{savings.get('total_monthly_savings', 0):,.0f}",
        )

    with cols[1]:
        st.metric(
            label="📆 Annual Savings",
            value=f"₹{savings.get('total_annual_savings', 0):,.0f}",
        )

    with cols[2]:
        st.metric(
            label="📊 Savings as % of Revenue",
            value=f"{savings.get('savings_as_pct_revenue', 0):.1f}%",
        )

    # Breakdown
    breakdown = savings.get("breakdown", {})
    if breakdown:
        cols2 = st.columns(4)
        items = [
            ("🏦", "Loan Avoidance", "emergency_loan_avoidance"),
            ("📦", "Stockout Prevention", "stockout_prevention"),
            ("📋", "Inventory Opt.", "inventory_optimisation"),
            ("🎉", "Festival Prep", "festival_preparation"),
        ]
        for i, (icon, label, key) in enumerate(items):
            with cols2[i]:
                item = breakdown.get(key, {})
                monthly = item.get("monthly", 0)
                st.metric(
                    label=f"{icon} {label}",
                    value=f"₹{monthly:,.0f}/mo",
                    help=item.get("description", ""),
                )


def render_before_after_cards(festival_impacts: list[dict]) -> None:
    """Render before/after festival impact cards."""
    if not festival_impacts:
        st.info("No festival impact data available for the selected data range.")
        return

    # Filter to impacts with actual data
    valid = [f for f in festival_impacts if f.get("festival_day_txns") is not None]
    if not valid:
        st.info("Festival days are outside the historical data range.")
        return

    # Show top impacts (high and medium)
    important = [f for f in valid if f.get("impact_category") in ("high", "medium")]
    if not important:
        important = valid[:5]

    for fest in important[:6]:
        cat = fest.get("impact_category", "low")
        icon = {"high": "🔴", "medium": "🟠", "low": "🟢"}.get(cat, "🟢")

        with st.expander(f"{icon} {fest['name']} ({fest['date']})", expanded=(cat == "high")):
            cols = st.columns(4)

            with cols[0]:
                bl = fest.get("baseline_avg")
                st.metric(
                    label="📊 Baseline Avg",
                    value=f"{bl:.1f}" if bl else "N/A",
                    help="Average daily txns in the 14 days before pre-holiday window",
                )

            with cols[1]:
                pre = fest.get("pre_holiday_avg")
                pre_m = fest.get("pre_multiplier")
                st.metric(
                    label="⬆️ Pre-Holiday Avg",
                    value=f"{pre:.1f}" if pre else "N/A",
                    delta=f"{pre_m:.2f}×" if pre_m else None,
                )

            with cols[2]:
                fd = fest.get("festival_day_txns")
                fm = fest.get("festival_multiplier")
                st.metric(
                    label="🎉 Festival Day",
                    value=f"{fd:,}" if fd is not None else "N/A",
                    delta=f"{fm:.2f}×" if fm else None,
                )

            with cols[3]:
                post = fest.get("post_holiday_avg")
                post_m = fest.get("post_multiplier")
                st.metric(
                    label="⬇️ Post-Holiday Avg",
                    value=f"{post:.1f}" if post else "N/A",
                    delta=f"{post_m:.2f}×" if post_m else None,
                    delta_color="inverse",
                )
