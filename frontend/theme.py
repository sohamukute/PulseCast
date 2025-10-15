"""
PulseCast — Soft-Pop Theme System.

Colors extracted from tweakcn.com/editor/theme?theme=soft-pop
Applied via Streamlit's custom CSS injection.
"""

# ── Soft-Pop Color Palette ───────────────────────────────────────────

COLORS = {
    # Primary
    "primary": "#4f46e5",
    "primary_fg": "#ffffff",
    # Secondary
    "secondary": "#14b8a6",
    "secondary_fg": "#ffffff",
    # Accent
    "accent": "#f59e0b",
    "accent_fg": "#000000",
    # Base
    "background": "#f7f9f3",
    "foreground": "#000000",
    # Card
    "card_bg": "#ffffff",
    "card_fg": "#000000",
    # Muted
    "muted": "#f0f0f0",
    "muted_fg": "#333333",
    # Destructive
    "destructive": "#ef4444",
    "destructive_fg": "#ffffff",
    # Border & Input
    "border": "#e2e2e2",
    "input": "#737373",
    "ring": "#a5b4fc",
    # Chart palette
    "chart_1": "#4f46e5",
    "chart_2": "#14b8a6",
    "chart_3": "#f59e0b",
    "chart_4": "#ec4899",
    "chart_5": "#22c55e",
    # Sidebar
    "sidebar_bg": "#f7f9f3",
    "sidebar_primary": "#4f46e5",
    # Extended
    "success": "#22c55e",
    "warning": "#f59e0b",
    "info": "#3b82f6",
}

# Chart color sequence for Plotly
CHART_COLORS = [
    COLORS["chart_1"],
    COLORS["chart_2"],
    COLORS["chart_3"],
    COLORS["chart_4"],
    COLORS["chart_5"],
]

# ── CSS Injection ────────────────────────────────────────────────────

GLOBAL_CSS = f"""
<style>
/* ── Soft-Pop Theme ─────────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

:root {{
    --primary: {COLORS["primary"]};
    --primary-fg: {COLORS["primary_fg"]};
    --secondary: {COLORS["secondary"]};
    --accent: {COLORS["accent"]};
    --bg: {COLORS["background"]};
    --card-bg: {COLORS["card_bg"]};
    --muted: {COLORS["muted"]};
    --muted-fg: {COLORS["muted_fg"]};
    --border: {COLORS["border"]};
    --destructive: {COLORS["destructive"]};
    --success: {COLORS["success"]};
    --warning: {COLORS["warning"]};
    --ring: {COLORS["ring"]};
    --chart-1: {COLORS["chart_1"]};
    --chart-2: {COLORS["chart_2"]};
    --chart-3: {COLORS["chart_3"]};
    --chart-4: {COLORS["chart_4"]};
    --chart-5: {COLORS["chart_5"]};
}}

/* Global font */
html, body, [class*="css"] {{
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
}}

/* Background */
.stApp {{
    background-color: var(--bg) !important;
}}

/* Sidebar */
section[data-testid="stSidebar"] {{
    background-color: var(--bg) !important;
    border-right: 1px solid var(--border) !important;
}}

section[data-testid="stSidebar"] .stMarkdown h1,
section[data-testid="stSidebar"] .stMarkdown h2,
section[data-testid="stSidebar"] .stMarkdown h3 {{
    color: var(--primary) !important;
}}

/* Metric cards */
div[data-testid="stMetric"] {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px 20px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04);
    transition: all 0.2s ease;
}}

div[data-testid="stMetric"]:hover {{
    box-shadow: 0 4px 12px rgba(79, 70, 229, 0.12);
    transform: translateY(-1px);
}}

div[data-testid="stMetric"] label {{
    color: var(--muted-fg) !important;
    font-weight: 500 !important;
    font-size: 0.82rem !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}}

div[data-testid="stMetric"] [data-testid="stMetricValue"] {{
    color: var(--primary) !important;
    font-weight: 700 !important;
    font-size: 1.6rem !important;
}}

div[data-testid="stMetric"] [data-testid="stMetricDelta"] {{
    font-weight: 500 !important;
}}

/* Buttons */
.stButton > button {{
    background: var(--primary) !important;
    color: var(--primary-fg) !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    padding: 0.55rem 1.4rem !important;
    font-size: 0.88rem !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 1px 3px rgba(79, 70, 229, 0.2) !important;
}}

.stButton > button:hover {{
    background: #4338ca !important;
    box-shadow: 0 4px 12px rgba(79, 70, 229, 0.3) !important;
    transform: translateY(-1px) !important;
}}

/* Secondary buttons */
.stDownloadButton > button {{
    background: var(--secondary) !important;
    color: var(--secondary-fg) !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    padding: 0.55rem 1.4rem !important;
    box-shadow: 0 1px 3px rgba(20, 184, 166, 0.2) !important;
}}

.stDownloadButton > button:hover {{
    background: #0d9488 !important;
    box-shadow: 0 4px 12px rgba(20, 184, 166, 0.3) !important;
}}

/* Radio buttons & selectbox */
div[data-testid="stRadio"] label {{
    font-weight: 500 !important;
}}

/* Tabs */
button[data-baseweb="tab"] {{
    font-weight: 500 !important;
    font-size: 0.9rem !important;
}}

button[data-baseweb="tab"][aria-selected="true"] {{
    color: var(--primary) !important;
    border-bottom-color: var(--primary) !important;
}}

/* Expander */
details[data-testid="stExpander"] {{
    background: var(--card-bg) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04) !important;
}}

details[data-testid="stExpander"] summary {{
    font-weight: 600 !important;
}}

/* Info/Warning/Error boxes */
div[data-testid="stAlert"] {{
    border-radius: 10px !important;
    border-left-width: 4px !important;
}}

/* Headers */
h1 {{
    color: {COLORS["foreground"]} !important;
    font-weight: 800 !important;
    letter-spacing: -0.02em;
}}

h2 {{
    color: {COLORS["foreground"]} !important;
    font-weight: 700 !important;
    letter-spacing: -0.01em;
}}

h3 {{
    color: {COLORS["primary"]} !important;
    font-weight: 600 !important;
}}

/* Divider */
hr {{
    border-color: var(--border) !important;
    opacity: 0.5;
}}

/* Custom card component */
.pulse-card {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 20px 24px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04);
    margin-bottom: 12px;
    transition: all 0.2s ease;
}}

.pulse-card:hover {{
    box-shadow: 0 4px 16px rgba(79, 70, 229, 0.1);
}}

.pulse-card h4 {{
    margin: 0 0 8px 0;
    font-weight: 600;
    font-size: 1rem;
    color: var(--primary);
}}

.pulse-card .card-value {{
    font-size: 1.8rem;
    font-weight: 700;
    color: {COLORS["foreground"]};
    line-height: 1.2;
}}

.pulse-card .card-label {{
    font-size: 0.78rem;
    color: var(--muted-fg);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    font-weight: 500;
    margin-bottom: 4px;
}}

.pulse-card .card-delta {{
    font-size: 0.85rem;
    font-weight: 500;
    margin-top: 4px;
}}

.pulse-card .card-delta.positive {{ color: {COLORS["success"]}; }}
.pulse-card .card-delta.negative {{ color: {COLORS["destructive"]}; }}

/* Alert card component */
.alert-card {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-left: 4px solid var(--primary);
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 8px;
    transition: all 0.15s ease;
}}

.alert-card:hover {{
    box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}}

.alert-card.high {{ border-left-color: {COLORS["destructive"]}; }}
.alert-card.medium {{ border-left-color: {COLORS["warning"]}; }}
.alert-card.low {{ border-left-color: {COLORS["success"]}; }}

.alert-card .alert-header {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
}}

.alert-card .alert-priority {{
    font-size: 0.7rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 2px 8px;
    border-radius: 20px;
    display: inline-block;
}}

.alert-card.high .alert-priority {{
    background: #fef2f2;
    color: {COLORS["destructive"]};
}}

.alert-card.medium .alert-priority {{
    background: #fffbeb;
    color: #b45309;
}}

.alert-card.low .alert-priority {{
    background: #f0fdf4;
    color: #15803d;
}}

.alert-card .alert-message {{
    color: {COLORS["foreground"]};
    font-size: 0.9rem;
    line-height: 1.5;
}}

.alert-card .alert-date {{
    color: var(--muted-fg);
    font-size: 0.78rem;
    margin-top: 4px;
}}

/* Hero section */
.hero {{
    text-align: center;
    padding: 1.2rem 0 0.5rem 0;
}}

.hero h1 {{
    font-size: 2.4rem !important;
    font-weight: 800 !important;
    background: linear-gradient(135deg, {COLORS["primary"]}, {COLORS["secondary"]});
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    margin-bottom: 0.2rem;
}}

.hero .subtitle {{
    font-size: 1.1rem;
    color: var(--muted-fg);
    font-weight: 400;
    margin-bottom: 0.4rem;
}}

.hero .tech-badge {{
    display: inline-block;
    background: var(--muted);
    color: var(--muted-fg);
    padding: 3px 12px;
    border-radius: 20px;
    font-size: 0.78rem;
    font-weight: 500;
    margin: 2px 3px;
}}

/* Savings card */
.savings-card {{
    background: linear-gradient(135deg, {COLORS["primary"]}08, {COLORS["secondary"]}08);
    border: 1px solid {COLORS["primary"]}20;
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 12px;
}}

.savings-card h4 {{
    color: var(--primary);
    font-weight: 600;
    margin: 0 0 4px 0;
}}

.savings-card .amount {{
    font-size: 2rem;
    font-weight: 700;
    color: {COLORS["success"]};
}}

.savings-card .detail {{
    font-size: 0.85rem;
    color: var(--muted-fg);
    margin-top: 4px;
}}

/* Status badge */
.status-badge {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 12px;
    border-radius: 20px;
    font-size: 0.78rem;
    font-weight: 600;
}}

.status-badge.online {{
    background: #f0fdf4;
    color: #15803d;
}}

.status-badge.offline {{
    background: #fef2f2;
    color: {COLORS["destructive"]};
}}

/* Comparison table */
.rank-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid var(--border);
}}

.rank-table th {{
    background: var(--primary);
    color: var(--primary-fg);
    padding: 10px 16px;
    font-weight: 600;
    font-size: 0.82rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    text-align: left;
}}

.rank-table td {{
    padding: 10px 16px;
    border-bottom: 1px solid var(--border);
    font-size: 0.9rem;
}}

.rank-table tr:last-child td {{
    border-bottom: none;
}}

.rank-table tr:nth-child(even) {{
    background: {COLORS["muted"]}80;
}}

/* Scrollbar */
::-webkit-scrollbar {{
    width: 6px;
    height: 6px;
}}

::-webkit-scrollbar-track {{
    background: var(--muted);
    border-radius: 3px;
}}

::-webkit-scrollbar-thumb {{
    background: var(--border);
    border-radius: 3px;
}}

::-webkit-scrollbar-thumb:hover {{
    background: var(--input);
}}

/* Hide Streamlit branding */
#MainMenu {{ visibility: hidden; }}
footer {{ visibility: hidden; }}
header {{ visibility: hidden; }}
</style>
"""
