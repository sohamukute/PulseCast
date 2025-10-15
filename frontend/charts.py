"""
PulseCast — Chart Components (Soft-Pop Theme).

All Plotly charts follow the soft-pop color palette.
"""

from __future__ import annotations

import plotly.graph_objects as go
import pandas as pd
import numpy as np
from frontend.theme import COLORS, CHART_COLORS


# ── Plotly Layout Defaults ───────────────────────────────────────────

def _base_layout(**overrides) -> dict:
    """Base Plotly layout with soft-pop theme."""
    layout = dict(
        font=dict(family="Inter, sans-serif", color=COLORS["foreground"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=40, r=20, t=40, b=40),
        legend=dict(
            bgcolor="rgba(255,255,255,0.8)",
            bordercolor=COLORS["border"],
            borderwidth=1,
            font=dict(size=12),
        ),
        xaxis=dict(
            gridcolor=COLORS["muted"],
            linecolor=COLORS["border"],
            zerolinecolor=COLORS["border"],
        ),
        yaxis=dict(
            gridcolor=COLORS["muted"],
            linecolor=COLORS["border"],
            zerolinecolor=COLORS["border"],
        ),
        hoverlabel=dict(
            bgcolor=COLORS["card_bg"],
            bordercolor=COLORS["border"],
            font=dict(family="Inter, sans-serif", size=13),
        ),
    )
    layout.update(overrides)
    return layout


# ── Historical Transactions Chart ────────────────────────────────────

def plot_historical(
    daily_data: list[dict],
    festival_dates: dict | None = None,
    title: str = "Daily Transaction Volume",
) -> go.Figure:
    """Line chart of historical txn_count with optional festival markers."""
    df = pd.DataFrame(daily_data)
    df["date"] = pd.to_datetime(df["date"])

    fig = go.Figure()

    # Revenue area (secondary axis)
    if "revenue" in df.columns:
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["revenue"],
            name="Revenue (₹)",
            fill="tozeroy",
            fillcolor="rgba(20, 184, 166, 0.08)",
            line=dict(color=COLORS["chart_2"], width=1.5),
            yaxis="y2",
            hovertemplate="₹%{y:,.0f}<extra>Revenue</extra>",
        ))

    # Transaction count line
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["txn_count"],
        name="Transactions",
        line=dict(color=COLORS["chart_1"], width=2.5),
        hovertemplate="%{y:,.0f} txns<extra></extra>",
    ))

    # 7-day rolling average
    if len(df) > 7:
        rolling = df["txn_count"].rolling(7, center=True).mean()
        fig.add_trace(go.Scatter(
            x=df["date"], y=rolling,
            name="7-day Avg",
            line=dict(color=COLORS["accent"], width=2, dash="dot"),
            hovertemplate="%{y:.0f} (7d avg)<extra></extra>",
        ))

    # Festival markers
    if festival_dates:
        for date_str, info in festival_dates.items():
            fig.add_vline(
                x=date_str,
                line_dash="dash",
                line_color=COLORS["chart_4"],
                line_width=1,
                annotation_text=info.get("name", "")[:12],
                annotation_position="top",
                annotation_font=dict(size=9, color=COLORS["chart_4"]),
            )

    fig.update_layout(**_base_layout(
        title=dict(text=title, font=dict(size=16, weight=600)),
        height=380,
        yaxis=dict(title="Transactions", gridcolor=COLORS["muted"]),
        yaxis2=dict(
            title="Revenue (₹)",
            overlaying="y",
            side="right",
            showgrid=False,
        ),
        hovermode="x unified",
    ))

    return fig


# ── Forecast Chart ───────────────────────────────────────────────────

def plot_forecast(
    daily_data: list[dict],
    forecast: dict,
    title: str = "Transaction Forecast",
) -> go.Figure:
    """Historical + forecast with confidence bands."""
    df = pd.DataFrame(daily_data)
    df["date"] = pd.to_datetime(df["date"])

    fig = go.Figure()

    # Historical
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["txn_count"],
        name="Historical",
        line=dict(color=COLORS["chart_1"], width=2),
        hovertemplate="%{y:,.0f} txns<extra>Historical</extra>",
    ))

    # Forecast dates
    fc_dates = pd.to_datetime(forecast["dates"])
    fc_mean = forecast["mean"]

    # 80% confidence band
    fig.add_trace(go.Scatter(
        x=list(fc_dates) + list(fc_dates[::-1]),
        y=list(forecast["upper_80"]) + list(forecast["lower_80"][::-1]),
        fill="toself",
        fillcolor="rgba(20, 184, 166, 0.10)",
        line=dict(color="rgba(0,0,0,0)"),
        name="80% CI",
        hoverinfo="skip",
        showlegend=True,
    ))

    # 50% confidence band
    if "upper_50" in forecast and "lower_50" in forecast:
        fig.add_trace(go.Scatter(
            x=list(fc_dates) + list(fc_dates[::-1]),
            y=list(forecast["upper_50"]) + list(forecast["lower_50"][::-1]),
            fill="toself",
            fillcolor="rgba(20, 184, 166, 0.19)",
            line=dict(color="rgba(0,0,0,0)"),
            name="50% CI",
            hoverinfo="skip",
            showlegend=True,
        ))

    # Forecast mean line
    fig.add_trace(go.Scatter(
        x=fc_dates, y=fc_mean,
        name="Forecast",
        line=dict(color=COLORS["chart_2"], width=2.5, dash="dot"),
        hovertemplate="%{y:.0f} predicted<extra>Forecast</extra>",
    ))

    # Connector line
    if len(df) > 0:
        fig.add_trace(go.Scatter(
            x=[df["date"].iloc[-1], fc_dates[0]],
            y=[df["txn_count"].iloc[-1], fc_mean[0]],
            line=dict(color=COLORS["muted_fg"], width=1.5, dash="dot"),
            showlegend=False,
            hoverinfo="skip",
        ))

    fig.update_layout(**_base_layout(
        title=dict(text=title, font=dict(size=16, weight=600)),
        height=400,
        yaxis=dict(title="Transactions"),
        hovermode="x unified",
    ))

    return fig


# ── Revenue Forecast Chart ───────────────────────────────────────────

def plot_revenue_forecast(
    daily_data: list[dict],
    forecast: dict,
) -> go.Figure:
    """Revenue historical + forecast."""
    df = pd.DataFrame(daily_data)
    df["date"] = pd.to_datetime(df["date"])

    fig = go.Figure()

    if "revenue" in df.columns:
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["revenue"],
            name="Historical Revenue",
            line=dict(color=COLORS["chart_3"], width=2),
            hovertemplate="₹%{y:,.0f}<extra>Historical</extra>",
        ))

    if "revenue_mean" in forecast:
        fc_dates = pd.to_datetime(forecast["dates"])
        fig.add_trace(go.Scatter(
            x=fc_dates, y=forecast["revenue_mean"],
            name="Forecast Revenue",
            line=dict(color=COLORS["chart_4"], width=2.5, dash="dot"),
            hovertemplate="₹%{y:,.0f}<extra>Forecast</extra>",
        ))

    fig.update_layout(**_base_layout(
        title=dict(text="Revenue Forecast", font=dict(size=16, weight=600)),
        height=350,
        yaxis=dict(title="Revenue (₹)"),
        hovermode="x unified",
    ))

    return fig


# ── Weekly Pattern Chart ─────────────────────────────────────────────

def plot_weekly_pattern(daily_data: list[dict]) -> go.Figure:
    """Bar chart of average transactions by day of week."""
    df = pd.DataFrame(daily_data)
    df["date"] = pd.to_datetime(df["date"])
    df["dow"] = df["date"].dt.day_name()
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    avg = df.groupby("dow")["txn_count"].mean().reindex(day_order)

    colors = [COLORS["chart_1"]] * 5 + [COLORS["chart_2"]] * 2  # weekday vs weekend

    fig = go.Figure(go.Bar(
        x=[d[:3] for d in day_order],
        y=avg.values,
        marker_color=colors,
        marker_line_width=0,
        hovertemplate="%{x}: %{y:.0f} avg txns<extra></extra>",
    ))

    fig.update_layout(**_base_layout(
        title=dict(text="Weekly Pattern", font=dict(size=14, weight=600)),
        height=300,
        yaxis=dict(title="Avg Transactions"),
        showlegend=False,
    ))
    fig.update_traces(marker_cornerradius=6)

    return fig


# ── Monthly Heatmap ──────────────────────────────────────────────────

def plot_monthly_heatmap(daily_data: list[dict]) -> go.Figure:
    """Heatmap of transactions by month and day of week."""
    df = pd.DataFrame(daily_data)
    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.strftime("%b")
    df["dow"] = df["date"].dt.dayofweek

    pivot = df.pivot_table(
        values="txn_count", index="dow", columns="month", aggfunc="mean"
    )

    month_order = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    existing = [m for m in month_order if m in pivot.columns]
    pivot = pivot.reindex(columns=existing)

    dow_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    fig = go.Figure(go.Heatmap(
        z=pivot.values,
        x=existing,
        y=dow_labels[:len(pivot.index)],
        colorscale=[
            [0, COLORS["background"]],
            [0.5, "rgba(79, 70, 229, 0.38)"],
            [1, COLORS["chart_1"]],
        ],
        hovertemplate="Month: %{x}<br>Day: %{y}<br>Avg: %{z:.0f}<extra></extra>",
        showscale=False,
    ))

    fig.update_layout(**_base_layout(
        title=dict(text="Monthly Heatmap", font=dict(size=14, weight=600)),
        height=300,
    ))

    return fig


# ── Surge Timeline ───────────────────────────────────────────────────

def plot_surge_timeline(
    daily_data: list[dict],
    surges: list[dict],
) -> go.Figure:
    """Transaction line with surge events highlighted."""
    df = pd.DataFrame(daily_data)
    df["date"] = pd.to_datetime(df["date"])

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df["date"], y=df["txn_count"],
        name="Transactions",
        line=dict(color=COLORS["chart_1"], width=2),
        hovertemplate="%{y:,.0f}<extra></extra>",
    ))

    if surges:
        sdf = pd.DataFrame(surges)
        sdf["date"] = pd.to_datetime(sdf["date"])

        severity_colors = {
            "moderate": COLORS["warning"],
            "high": COLORS["chart_4"],
            "extreme": COLORS["destructive"],
        }

        for sev, color in severity_colors.items():
            mask = sdf["severity"] == sev
            if mask.any():
                subset = sdf[mask]
                fig.add_trace(go.Scatter(
                    x=subset["date"], y=subset["txn_count"],
                    mode="markers",
                    name=f"{sev.title()} Surge",
                    marker=dict(
                        color=color,
                        size=10 if sev == "extreme" else 8,
                        symbol="diamond" if sev == "extreme" else "circle",
                        line=dict(color="white", width=1.5),
                    ),
                    hovertemplate=f"%{{y:,.0f}} (z=%{{customdata:.1f}})<extra>{sev.title()}</extra>",
                    customdata=subset["z_score"],
                ))

    fig.update_layout(**_base_layout(
        title=dict(text="Surge Detection Timeline", font=dict(size=16, weight=600)),
        height=360,
        yaxis=dict(title="Transactions"),
        hovermode="x unified",
    ))

    return fig


# ── Comparison Chart ─────────────────────────────────────────────────

def plot_comparison_forecasts(merchants: list[dict]) -> go.Figure:
    """Overlay forecasts for multiple merchants."""
    fig = go.Figure()

    for i, m in enumerate(merchants):
        color = CHART_COLORS[i % len(CHART_COLORS)]
        dates = pd.to_datetime(m["forecast_dates"])
        fig.add_trace(go.Scatter(
            x=dates, y=m["forecast_mean"],
            name=m["merchant_type"].title(),
            line=dict(color=color, width=2.5),
            hovertemplate="%{y:.0f} txns<extra>" + m["merchant_type"].title() + "</extra>",
        ))

    fig.update_layout(**_base_layout(
        title=dict(text="Forecast Comparison", font=dict(size=16, weight=600)),
        height=380,
        yaxis=dict(title="Predicted Transactions"),
        hovermode="x unified",
    ))

    return fig


def plot_comparison_bars(merchants: list[dict]) -> go.Figure:
    """Side-by-side bar chart of merchant metrics."""
    names = [m["merchant_type"].title() for m in merchants]
    avg_txns = [m["summary"]["avg_daily_txns"] for m in merchants]
    avg_rev = [m["summary"]["avg_daily_revenue"] for m in merchants]

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=names, y=avg_txns,
        name="Avg Daily Txns",
        marker_color=COLORS["chart_1"],
        hovertemplate="%{y:.0f}<extra>Avg Txns</extra>",
    ))

    fig.add_trace(go.Bar(
        x=names, y=avg_rev,
        name="Avg Daily Revenue (₹)",
        marker_color=COLORS["chart_2"],
        yaxis="y2",
        hovertemplate="₹%{y:,.0f}<extra>Avg Revenue</extra>",
    ))

    fig.update_layout(**_base_layout(
        title=dict(text="Merchant Comparison", font=dict(size=16, weight=600)),
        height=350,
        barmode="group",
        yaxis=dict(title="Transactions"),
        yaxis2=dict(title="Revenue (₹)", overlaying="y", side="right"),
    ))
    fig.update_traces(marker_cornerradius=6)

    return fig
