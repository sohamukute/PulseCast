"""
Plotly Chart Builders for PulseCast dashboard.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def plot_historical(
    daily_data: pd.DataFrame,
    festival_dates: dict[str, dict] | None = None,
    rolling_window: int = 7,
) -> go.Figure:
    """
    Historical transaction trends with:
      - Daily txn_count (bar)
      - Rolling average (line)
      - Festival markers (vertical lines)
      - Revenue on secondary y-axis
    """
    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")

    df["txn_rolling"] = df["txn_count"].rolling(window=rolling_window, min_periods=1).mean()
    df["rev_rolling"] = df["revenue"].rolling(window=rolling_window, min_periods=1).mean()

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        row_heights=[0.6, 0.4],
        subplot_titles=("Daily Transactions", "Daily Revenue (₹)"),
    )

    # Transaction bars
    fig.add_trace(
        go.Bar(
            x=df["date"],
            y=df["txn_count"],
            name="Daily Txns",
            marker_color="rgba(99, 110, 250, 0.4)",
            hovertemplate="Date: %{x}<br>Txns: %{y}<extra></extra>",
        ),
        row=1, col=1,
    )

    # Rolling average
    fig.add_trace(
        go.Scatter(
            x=df["date"],
            y=df["txn_rolling"],
            name=f"{rolling_window}-day Avg",
            line=dict(color="#636EFA", width=2),
            hovertemplate="Date: %{x}<br>Avg: %{y:.1f}<extra></extra>",
        ),
        row=1, col=1,
    )

    # Revenue
    fig.add_trace(
        go.Bar(
            x=df["date"],
            y=df["revenue"],
            name="Daily Revenue",
            marker_color="rgba(0, 204, 150, 0.4)",
            hovertemplate="Date: %{x}<br>₹%{y:,.0f}<extra></extra>",
        ),
        row=2, col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=df["date"],
            y=df["rev_rolling"],
            name=f"Revenue {rolling_window}-day Avg",
            line=dict(color="#00CC96", width=2),
            hovertemplate="Date: %{x}<br>₹%{y:,.0f}<extra></extra>",
        ),
        row=2, col=1,
    )

    # Festival markers
    if festival_dates:
        date_min = df["date"].min()
        date_max = df["date"].max()

        for d_str, info in festival_dates.items():
            try:
                d = pd.Timestamp(d_str)
                if date_min <= d <= date_max:
                    category = info.get("impact_category", "low")
                    color = {"high": "red", "medium": "orange", "low": "gray"}.get(category, "gray")
                    opacity = {"high": 0.7, "medium": 0.5, "low": 0.3}.get(category, 0.3)

                    for row in [1, 2]:
                        fig.add_vline(
                            x=d,
                            line_dash="dot",
                            line_color=color,
                            opacity=opacity,
                            row=row, col=1,
                        )

                    # Annotation only for high-impact festivals
                    if category == "high":
                        fig.add_annotation(
                            x=d,
                            y=1.05,
                            yref="paper",
                            text=info.get("name", ""),
                            showarrow=False,
                            font=dict(size=9, color=color),
                            textangle=-45,
                        )
            except Exception:
                continue

    fig.update_layout(
        height=550,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=60, b=20),
        hovermode="x unified",
    )

    fig.update_xaxes(title_text="Date", row=2, col=1)
    fig.update_yaxes(title_text="Transactions", row=1, col=1)
    fig.update_yaxes(title_text="Revenue (₹)", row=2, col=1)

    return fig


def plot_weekly_pattern(daily_data: pd.DataFrame) -> go.Figure:
    """Bar chart showing average txn_count by day of week."""
    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["dow"] = df["date"].dt.dayofweek
    df["dow_name"] = df["date"].dt.day_name()

    weekly = df.groupby("dow").agg(
        avg_txns=("txn_count", "mean"),
        avg_rev=("revenue", "mean"),
        dow_name=("dow_name", "first"),
    ).reset_index()

    colors = ["#636EFA"] * 5 + ["#EF553B"] * 2  # Red for weekends

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=weekly["dow_name"],
        y=weekly["avg_txns"],
        marker_color=colors,
        text=weekly["avg_txns"].round(1),
        textposition="outside",
        hovertemplate="%{x}<br>Avg: %{y:.1f} txns<extra></extra>",
    ))

    fig.update_layout(
        height=350,
        yaxis_title="Avg Daily Transactions",
        showlegend=False,
        margin=dict(l=40, r=20, t=20, b=40),
    )

    return fig


def plot_monthly_heatmap(daily_data: pd.DataFrame) -> go.Figure:
    """Heatmap of avg transaction count by month × day-of-month ranges."""
    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.month
    df["month_name"] = df["date"].dt.strftime("%b")
    df["dom_bin"] = pd.cut(
        df["date"].dt.day,
        bins=[0, 7, 14, 21, 31],
        labels=["1-7", "8-14", "15-21", "22-31"],
    )

    pivot = df.groupby(["month_name", "dom_bin"], observed=True)["txn_count"].mean().reset_index()
    pivot_table = pivot.pivot(index="dom_bin", columns="month_name", values="txn_count")

    # Order months properly
    month_order = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    available_months = [m for m in month_order if m in pivot_table.columns]
    pivot_table = pivot_table[available_months]

    fig = go.Figure(data=go.Heatmap(
        z=pivot_table.values,
        x=pivot_table.columns.tolist(),
        y=pivot_table.index.tolist(),
        colorscale="Blues",
        hovertemplate="Month: %{x}<br>Days: %{y}<br>Avg Txns: %{z:.1f}<extra></extra>",
    ))

    fig.update_layout(
        height=350,
        xaxis_title="Month",
        yaxis_title="Day Range",
        margin=dict(l=60, r=20, t=20, b=40),
    )

    return fig


def plot_forecast(
    daily_data: pd.DataFrame,
    forecast_data: dict,
    festival_dates: dict[str, dict] | None = None,
    show_history_days: int = 60,
) -> go.Figure:
    """
    Forecast chart with:
      - Last N days of historical data (grey bars)
      - 30-day forecast mean line
      - 80% confidence band (light fill)
      - 50% confidence band (darker fill)
      - Festival markers on forecast period
    """
    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")

    # Trim history for visual clarity
    if len(df) > show_history_days:
        df = df.tail(show_history_days)

    fc_dates = pd.to_datetime(forecast_data["dates"])
    fc_mean = forecast_data["mean"]
    fc_lower80 = forecast_data["lower_80"]
    fc_upper80 = forecast_data["upper_80"]
    fc_lower50 = forecast_data["lower_50"]
    fc_upper50 = forecast_data["upper_50"]

    fig = go.Figure()

    # Historical bars
    fig.add_trace(go.Bar(
        x=df["date"],
        y=df["txn_count"],
        name="Historical",
        marker_color="rgba(150, 150, 170, 0.4)",
        hovertemplate="Date: %{x}<br>Txns: %{y}<extra></extra>",
    ))

    # Historical 7-day rolling average
    rolling = df["txn_count"].rolling(window=7, min_periods=1).mean()
    fig.add_trace(go.Scatter(
        x=df["date"],
        y=rolling,
        name="7-day Avg",
        line=dict(color="rgba(100, 100, 120, 0.6)", width=1.5, dash="dot"),
        hovertemplate="Date: %{x}<br>Avg: %{y:.1f}<extra></extra>",
    ))

    # 80% confidence band
    fig.add_trace(go.Scatter(
        x=list(fc_dates) + list(fc_dates[::-1]),
        y=list(fc_upper80) + list(fc_lower80[::-1]),
        fill="toself",
        fillcolor="rgba(99, 110, 250, 0.1)",
        line=dict(color="rgba(0,0,0,0)"),
        name="80% CI",
        showlegend=True,
        hoverinfo="skip",
    ))

    # 50% confidence band
    fig.add_trace(go.Scatter(
        x=list(fc_dates) + list(fc_dates[::-1]),
        y=list(fc_upper50) + list(fc_lower50[::-1]),
        fill="toself",
        fillcolor="rgba(99, 110, 250, 0.2)",
        line=dict(color="rgba(0,0,0,0)"),
        name="50% CI",
        showlegend=True,
        hoverinfo="skip",
    ))

    # Forecast mean line
    fig.add_trace(go.Scatter(
        x=fc_dates,
        y=fc_mean,
        name="Forecast",
        line=dict(color="#636EFA", width=2.5),
        mode="lines+markers",
        marker=dict(size=4),
        hovertemplate="Date: %{x}<br>Predicted: %{y:.1f}<extra></extra>",
    ))

    # Vertical line at forecast start
    fig.add_vline(
        x=fc_dates[0],
        line_dash="dash",
        line_color="rgba(255, 100, 100, 0.5)",
        annotation_text="Forecast →",
        annotation_position="top left",
    )

    # Festival markers on forecast period
    if festival_dates:
        for d_str, info in festival_dates.items():
            try:
                d = pd.Timestamp(d_str)
                if fc_dates.min() <= d <= fc_dates.max():
                    cat = info.get("impact_category", "low")
                    color = {"high": "red", "medium": "orange", "low": "gray"}.get(cat, "gray")
                    fig.add_vline(
                        x=d, line_dash="dot", line_color=color, opacity=0.7,
                    )
                    if cat in ("high", "medium"):
                        fig.add_annotation(
                            x=d, y=1.05, yref="paper",
                            text=info.get("name", "")[:20],
                            showarrow=False,
                            font=dict(size=9, color=color),
                            textangle=-45,
                        )
            except Exception:
                continue

    engine_label = forecast_data.get("engine", "unknown").upper()
    holiday_tag = " + Holiday Adj." if forecast_data.get("holiday_adjusted") else ""

    fig.update_layout(
        height=500,
        title=dict(
            text=f"30-Day Forecast ({engine_label}{holiday_tag})",
            font=dict(size=16),
        ),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=80, b=20),
        hovermode="x unified",
        yaxis_title="Transactions",
        xaxis_title="Date",
    )

    return fig


def plot_surge_timeline(
    daily_data: pd.DataFrame,
    surges: list[dict],
) -> go.Figure:
    """Plot transaction timeline with surge events highlighted."""
    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df["date"],
        y=df["txn_count"],
        name="Daily Txns",
        line=dict(color="rgba(99, 110, 250, 0.5)", width=1),
        fill="tozeroy",
        fillcolor="rgba(99, 110, 250, 0.1)",
    ))

    if surges:
        surge_dates = pd.to_datetime([s["date"] for s in surges])
        surge_txns = [s["txn_count"] for s in surges]
        severities = [s.get("severity", "moderate") for s in surges]
        colors = [
            "red" if s == "extreme" else "orange" if s == "high" else "yellow"
            for s in severities
        ]

        fig.add_trace(go.Scatter(
            x=surge_dates,
            y=surge_txns,
            mode="markers",
            name="Surges",
            marker=dict(
                size=10,
                color=colors,
                symbol="triangle-up",
                line=dict(width=1, color="black"),
            ),
            hovertemplate="Date: %{x}<br>Txns: %{y}<br>Surge!<extra></extra>",
        ))

    fig.update_layout(
        height=350,
        title="Surge Detection Timeline",
        showlegend=True,
        margin=dict(l=40, r=20, t=50, b=20),
        hovermode="x unified",
    )

    return fig


def plot_comparison(comparison_results: dict) -> go.Figure:
    """
    Multi-merchant forecast comparison chart.

    Args:
        comparison_results: {merchant_type: {"data": df, "forecast": fc_result, "stats": dict}}

    Returns side-by-side forecast lines.
    """
    from plotly.subplots import make_subplots

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.10,
        row_heights=[0.5, 0.5],
        subplot_titles=("Forecast: Predicted Transactions", "Historical: Avg Daily Transactions"),
    )

    _COLORS = ["#636EFA", "#EF553B", "#00CC96", "#AB63FA", "#FFA15A", "#19D3F3"]

    for i, (mtype, data) in enumerate(comparison_results.items()):
        color = _COLORS[i % len(_COLORS)]
        fc = data["forecast"]

        # Forecast line
        if fc.get("dates") and fc.get("mean"):
            fig.add_trace(
                go.Scatter(
                    x=pd.to_datetime(fc["dates"]),
                    y=fc["mean"],
                    name=f"{mtype.title()} (forecast)",
                    line=dict(color=color, width=2),
                    hovertemplate=f"{mtype.title()}<br>Date: %{{x}}<br>Txns: %{{y:.0f}}<extra></extra>",
                ),
                row=1, col=1,
            )

        # Historical rolling average (last 90 days)
        df = data["data"].copy()
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date")
        if len(df) > 90:
            df = df.tail(90)

        rolling = df["txn_count"].rolling(window=7, min_periods=1).mean()
        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=rolling,
                name=f"{mtype.title()} (historical)",
                line=dict(color=color, width=1.5, dash="dot"),
                hovertemplate=f"{mtype.title()}<br>Date: %{{x}}<br>7d Avg: %{{y:.0f}}<extra></extra>",
            ),
            row=2, col=1,
        )

    fig.update_layout(
        height=600,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=80, b=20),
        hovermode="x unified",
    )

    fig.update_xaxes(title_text="Date", row=2, col=1)
    fig.update_yaxes(title_text="Predicted Txns", row=1, col=1)
    fig.update_yaxes(title_text="Historical Txns", row=2, col=1)

    return fig
