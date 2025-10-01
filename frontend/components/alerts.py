"""
Alert Display Components for PulseCast dashboard.
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st


def render_festival_calendar(festival_dates: dict[str, dict]) -> None:
    """Render festival calendar from live API data."""
    if not festival_dates:
        st.warning(
            "No festival data available. "
            "Set `CALENDARIFIC_API_KEY` in `.env` to enable live festival fetching."
        )
        return

    # Group by impact category
    high = []
    medium = []
    low = []

    for d_str, info in sorted(festival_dates.items()):
        entry = {"date": d_str, **info}
        cat = info.get("impact_category", "low")
        if cat == "high":
            high.append(entry)
        elif cat == "medium":
            medium.append(entry)
        else:
            low.append(entry)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("### 🔴 High Impact")
        if high:
            for f in high:
                _render_festival_item(f, "🔴")
        else:
            st.caption("No high-impact festivals in range")

    with col2:
        st.markdown("### 🟠 Medium Impact")
        if medium:
            for f in medium:
                _render_festival_item(f, "🟠")
        else:
            st.caption("No medium-impact festivals in range")

    with col3:
        st.markdown("### 🟢 Low Impact")
        if low:
            for f in low[:15]:  # Limit display
                _render_festival_item(f, "🟢")
            if len(low) > 15:
                st.caption(f"... and {len(low) - 15} more")
        else:
            st.caption("No low-impact festivals in range")

    st.caption(
        f"Total: {len(festival_dates)} festivals/holidays | "
        f"High: {len(high)} · Medium: {len(medium)} · Low: {len(low)} | "
        f"Source: Live API (Calendarific + Nager.Date)"
    )


def _render_festival_item(festival: dict, icon: str) -> None:
    """Render a single festival item."""
    name = festival.get("name", "Unknown")
    d_str = festival.get("date", "")
    mult = festival.get("impact_multiplier", 1.0)

    try:
        d = datetime.strptime(d_str, "%Y-%m-%d")
        formatted = d.strftime("%b %d, %Y")
    except (ValueError, TypeError):
        formatted = d_str

    st.markdown(
        f"{icon} **{name}**  \n"
        f"📅 {formatted} · Impact: {mult:.1f}×"
    )


def render_alerts(alerts: list[dict]) -> None:
    """Render actionable business alerts."""
    if not alerts:
        st.success("✅ No active alerts — business as usual!")
        return

    # Group by priority
    high = [a for a in alerts if a.get("priority") == "high"]
    medium = [a for a in alerts if a.get("priority") == "medium"]
    low = [a for a in alerts if a.get("priority") == "low"]

    if high:
        for a in high:
            st.error(f"{a.get('icon', '🔴')} {a['message']}")

    if medium:
        for a in medium:
            st.warning(f"{a.get('icon', '🟠')} {a['message']}")

    if low:
        for a in low:
            st.info(f"{a.get('icon', '🟢')} {a['message']}")

    st.caption(
        f"Total alerts: {len(alerts)} "
        f"(🔴 {len(high)} high · 🟠 {len(medium)} medium · 🟢 {len(low)} low)"
    )
