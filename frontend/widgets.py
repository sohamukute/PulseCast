"""
PulseCast — UI Widget Components (Soft-Pop Theme).

Reusable HTML card renderers, alerts, badges, etc.
"""

from __future__ import annotations

import streamlit as st
from frontend.theme import COLORS


# ── Stat Cards ───────────────────────────────────────────────────────

def render_stat_cards(summary: dict) -> None:
    """Render a row of key metric cards from summary data."""
    cols = st.columns(4)

    with cols[0]:
        st.metric(
            label="Total Transactions",
            value=f"{summary.get('total_transactions', 0):,}",
            delta=f"{summary.get('total_days', 0)} days",
        )
    with cols[1]:
        st.metric(
            label="Total Revenue",
            value=f"₹{summary.get('total_revenue', 0):,.0f}",
        )
    with cols[2]:
        st.metric(
            label="Avg Daily Txns",
            value=f"{summary.get('avg_daily_txns', 0):.1f}",
        )
    with cols[3]:
        st.metric(
            label="Avg Daily Revenue",
            value=f"₹{summary.get('avg_daily_revenue', 0):,.0f}",
        )


def render_extended_stats(stats: dict) -> None:
    """Render extended statistics (max, min, std, weekday/weekend split)."""
    cols = st.columns(4)
    with cols[0]:
        st.metric("Max Daily Txns", f"{stats.get('max_daily_txns', 0):,}")
    with cols[1]:
        st.metric("Min Daily Txns", f"{stats.get('min_daily_txns', 0):,}")
    with cols[2]:
        st.metric("Weekday Avg", f"{stats.get('weekday_avg', 0):.1f}")
    with cols[3]:
        st.metric("Weekend Avg", f"{stats.get('weekend_avg', 0):.1f}")


# ── Forecast Summary Cards ───────────────────────────────────────────

def render_forecast_cards(forecast_summary: dict) -> None:
    """Render forecast summary metrics."""
    cols = st.columns(4)

    with cols[0]:
        st.markdown(f"""
        <div class="pulse-card">
            <div class="card-label">Predicted 30d Transactions</div>
            <div class="card-value">{forecast_summary.get('predicted_30d_txns', 0):,}</div>
        </div>
        """, unsafe_allow_html=True)

    with cols[1]:
        st.markdown(f"""
        <div class="pulse-card">
            <div class="card-label">Predicted 30d Revenue</div>
            <div class="card-value">₹{forecast_summary.get('predicted_30d_revenue', 0):,.0f}</div>
        </div>
        """, unsafe_allow_html=True)

    with cols[2]:
        trend = forecast_summary.get("trend", {})
        direction = trend.get("direction", "stable")
        magnitude = trend.get("magnitude_pct", 0)
        icon = "📈" if direction == "up" else "📉" if direction == "down" else "➡️"
        delta_class = "positive" if direction == "up" else "negative" if direction == "down" else ""
        st.markdown(f"""
        <div class="pulse-card">
            <div class="card-label">Trend Direction</div>
            <div class="card-value">{icon} {direction.title()}</div>
            <div class="card-delta {delta_class}">{magnitude:+.1f}%</div>
        </div>
        """, unsafe_allow_html=True)

    with cols[3]:
        engine = forecast_summary.get("engine", "statistical")
        eng_icon = "🤖" if engine == "timesfm" else "📊"
        st.markdown(f"""
        <div class="pulse-card">
            <div class="card-label">Forecast Engine</div>
            <div class="card-value">{eng_icon} {engine.title()}</div>
        </div>
        """, unsafe_allow_html=True)


def render_peak_low_cards(forecast_summary: dict) -> None:
    """Render peak and low day cards."""
    peak = forecast_summary.get("peak_day", {})
    low = forecast_summary.get("low_day", {})

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"""
        <div class="pulse-card" style="border-left: 4px solid {COLORS['success']};">
            <div class="card-label">📈 Peak Forecast Day</div>
            <div class="card-value">{peak.get('predicted_txns', 0):.0f} txns</div>
            <div class="card-delta">{peak.get('date', 'N/A')}</div>
        </div>
        """, unsafe_allow_html=True)

    with c2:
        st.markdown(f"""
        <div class="pulse-card" style="border-left: 4px solid {COLORS['destructive']};">
            <div class="card-label">📉 Low Forecast Day</div>
            <div class="card-value">{low.get('predicted_txns', 0):.0f} txns</div>
            <div class="card-delta">{low.get('date', 'N/A')}</div>
        </div>
        """, unsafe_allow_html=True)


# ── Savings Cards ────────────────────────────────────────────────────

def render_savings(savings: dict) -> None:
    """Render savings analysis with breakdown."""
    annual = savings.get("total_annual_savings", 0)
    monthly = savings.get("total_monthly_savings", 0)
    pct = savings.get("savings_as_pct_revenue", 0)

    st.markdown(f"""
    <div class="savings-card">
        <h4>💰 Estimated Annual Savings</h4>
        <div class="amount">₹{annual:,.0f}</div>
        <div class="detail">₹{monthly:,.0f}/month · {pct:.1f}% of revenue</div>
    </div>
    """, unsafe_allow_html=True)

    breakdown = savings.get("breakdown", {})
    if breakdown:
        cols = st.columns(len(breakdown))
        icons = {
            "emergency_loan_avoidance": "🏦",
            "stockout_prevention": "📦",
            "inventory_optimisation": "📋",
            "festival_preparation": "🎉",
        }
        for i, (key, val) in enumerate(breakdown.items()):
            with cols[i]:
                icon = icons.get(key, "💡")
                name = key.replace("_", " ").title()
                st.markdown(f"""
                <div class="pulse-card">
                    <div class="card-label">{icon} {name}</div>
                    <div class="card-value">₹{val.get('monthly', 0):,.0f}</div>
                    <div class="card-delta" style="color: {COLORS['muted_fg']};">/month</div>
                </div>
                """, unsafe_allow_html=True)


# ── Alerts ───────────────────────────────────────────────────────────

def render_alerts(alerts: list[dict]) -> None:
    """Render alert cards with priority-based styling."""
    if not alerts:
        st.info("No alerts at this time.")
        return

    for alert in alerts:
        priority = alert.get("priority", "medium")
        icon = alert.get("icon", "ℹ️")
        msg = alert.get("message", "")
        date = alert.get("date", "")
        atype = alert.get("type", "")

        st.markdown(f"""
        <div class="alert-card {priority}">
            <div class="alert-header">
                <span style="font-size: 1.2rem;">{icon}</span>
                <span class="alert-priority">{priority.upper()}</span>
                <span style="font-size: 0.75rem; color: {COLORS['muted_fg']}; margin-left: auto;">{atype}</span>
            </div>
            <div class="alert-message">{msg}</div>
            <div class="alert-date">{date}</div>
        </div>
        """, unsafe_allow_html=True)


# ── Salary Day Card ──────────────────────────────────────────────────

def render_salary_info(salary_summary: dict) -> None:
    """Render salary day detection results."""
    if not salary_summary or not salary_summary.get("detected"):
        st.info("No salary-day patterns detected.")
        return

    days = salary_summary.get("salary_days", [])
    ratio = salary_summary.get("avg_spike_ratio", 0)
    avg_txns = salary_summary.get("avg_salary_day_txns", 0)

    day_str = ", ".join([f"Day {d}" for d in days])
    st.markdown(f"""
    <div class="pulse-card" style="border-left: 4px solid {COLORS['accent']};">
        <div class="card-label">💳 Salary Day Detection</div>
        <div class="card-value">{day_str}</div>
        <div class="card-delta" style="color: {COLORS['accent']};">
            {ratio:.1f}x spike · {avg_txns:.0f} avg txns on salary days
        </div>
    </div>
    """, unsafe_allow_html=True)


# ── Festival Calendar ────────────────────────────────────────────────

def render_festival_calendar(festivals: list[dict]) -> None:
    """Render upcoming festivals as a card list."""
    if not festivals:
        st.info("No festival data available.")
        return

    for f in festivals[:10]:
        name = f.get("name", "Unknown")
        date = f.get("date", {})
        date_str = date.get("iso", "") if isinstance(date, dict) else str(date)

        st.markdown(f"""
        <div class="pulse-card" style="padding: 10px 18px;">
            <div style="display: flex; align-items: center; justify-content: space-between;">
                <div>
                    <span style="font-size: 1rem;">🎉</span>
                    <strong style="margin-left: 6px;">{name}</strong>
                </div>
                <span style="color: {COLORS['muted_fg']}; font-size: 0.85rem;">{date_str}</span>
            </div>
        </div>
        """, unsafe_allow_html=True)


# ── Health Status Badge ──────────────────────────────────────────────

def render_health_badge(health: dict) -> None:
    """Render API health status badge in sidebar."""
    status = health.get("status", "unreachable")
    version = health.get("version", "?")

    if status == "healthy":
        st.markdown(f"""
        <div class="status-badge online">
            <span style="width: 8px; height: 8px; background: {COLORS['success']}; border-radius: 50%; display: inline-block;"></span>
            API Online · v{version}
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="status-badge offline">
            <span style="width: 8px; height: 8px; background: {COLORS['destructive']}; border-radius: 50%; display: inline-block;"></span>
            API Offline
        </div>
        """, unsafe_allow_html=True)


# ── Comparison Rankings Table ────────────────────────────────────────

def render_rankings(comparison: dict) -> None:
    """Render comparison rankings as a styled table."""
    rankings = comparison.get("rankings", {})

    st.markdown(f"""
    <div class="pulse-card" style="border-left: 4px solid {COLORS['primary']};">
        <div class="card-label">🏆 Rankings</div>
        <div style="margin-top: 8px;">
            <strong>Highest Volume:</strong> {comparison.get('highest_volume', 'N/A').title()}<br>
            <strong>Lowest Volume:</strong> {comparison.get('lowest_volume', 'N/A').title()}<br>
            <strong>Highest Growth:</strong> {(comparison.get('highest_growth') or 'N/A').title()}
        </div>
    </div>
    """, unsafe_allow_html=True)

    for category, data in rankings.items():
        if not data:
            continue
        name = category.replace("_", " ").title()
        rows = "".join([
            f"<tr><td><strong>{k.title()}</strong></td>"
            f"<td style='text-align: right;'>{v:,.1f}</td></tr>"
            for k, v in sorted(data.items(), key=lambda x: -x[1])
        ])
        st.markdown(f"""
        <table class="rank-table">
            <thead><tr><th>{name}</th><th style="text-align: right;">Value</th></tr></thead>
            <tbody>{rows}</tbody>
        </table>
        """, unsafe_allow_html=True)
        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)


# ── Festival Impact Cards ────────────────────────────────────────────

def render_festival_impact(impacts: list[dict]) -> None:
    """Render festival impact before/after analysis."""
    if not impacts:
        st.info("No festival impact data available.")
        return

    for imp in impacts[:6]:
        name = imp.get("name", "Festival")
        date = imp.get("date", "")
        baseline = imp.get("baseline_avg")
        fest_txns = imp.get("festival_day_txns")
        mult = imp.get("festival_multiplier")

        if baseline and fest_txns:
            change = ((fest_txns - baseline) / baseline * 100) if baseline > 0 else 0
            delta_class = "positive" if change > 0 else "negative"

            st.markdown(f"""
            <div class="pulse-card">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <div class="card-label">🎉 {name}</div>
                        <div class="card-value">{fest_txns:,.0f} txns</div>
                        <div class="card-delta {delta_class}">{change:+.1f}% vs baseline ({baseline:.0f})</div>
                    </div>
                    <div style="text-align: right;">
                        <div style="font-size: 0.78rem; color: {COLORS['muted_fg']};">{date}</div>
                        {'<div style="font-size: 0.85rem; font-weight: 600; color: ' + COLORS['accent'] + ';">' + f'{mult:.1f}x multiplier</div>' if mult else ''}
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)


# ── Surge Summary Cards ──────────────────────────────────────────────

def render_surge_summary(surges: list[dict]) -> None:
    """Summary cards for surge analysis."""
    if not surges:
        st.info("No surges detected in the data.")
        return

    total = len(surges)
    severities = {}
    for s in surges:
        sev = s.get("severity", "moderate")
        severities[sev] = severities.get(sev, 0) + 1

    cols = st.columns(4)
    with cols[0]:
        st.metric("Total Surges", total)
    with cols[1]:
        st.metric("Extreme", severities.get("extreme", 0))
    with cols[2]:
        st.metric("High", severities.get("high", 0))
    with cols[3]:
        st.metric("Moderate", severities.get("moderate", 0))


# ── Pipeline Meta Card ───────────────────────────────────────────────

def render_pipeline_meta(meta: dict) -> None:
    """Render pipeline execution metadata."""
    st.markdown(f"""
    <div class="pulse-card" style="background: {COLORS['muted']};">
        <div class="card-label">⚙️ Pipeline Metadata</div>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; margin-top: 8px;">
            <div><strong>Engine:</strong> {meta.get('engine', 'N/A')}</div>
            <div><strong>Horizon:</strong> {meta.get('horizon', 0)}d</div>
            <div><strong>Data Days:</strong> {meta.get('data_days', 0)}</div>
            <div><strong>Cache Hit:</strong> {'✅' if meta.get('cache_hit') else '❌'}</div>
            <div><strong>Festivals:</strong> {meta.get('festivals_count', 0)}</div>
            <div><strong>Salary Days:</strong> {meta.get('salary_days_detected', 0)}</div>
            <div><strong>Holiday Adj:</strong> {'✅' if meta.get('holiday_adjusted') else '❌'}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)
