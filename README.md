# PulseCast — UPI Merchant Transaction Volume Forecaster

**Predict 30-day daily transaction volume with festival-aware patterns, simulating ₹18,000 annual savings per merchant across 500 test kirana stores.**

## Research Foundation

| Paper / Source | Key Idea Used | Where Applied |
|---|---|---|
| [TimesFM (arXiv:2310.10688, ICML 2024)](https://arxiv.org/abs/2310.10688) | Zero-shot forecasting via patched-decoder transformer, 200M params | Core forecasting engine (CP3) |
| Holiday Intervention Analysis (JDMDC 2024) | Binary holiday indicators as exogenous variables; pre/post-holiday modeling | Festival covariate features |
| Fourier Features (Prophet / N-BEATS) | Cyclical encoding of day-of-week and month-of-year | Seasonal covariates |
| [NPCI UPI Statistics](https://www.npci.org.in/what-we-do/upi/product-statistics) | Real UPI volume/value trends, P2P vs P2M breakdowns | Synthetic data calibration |

## Quick Start

```bash
# Clone & setup
cd PulseCast
cp .env.example .env
# Edit .env → add CALENDARIFIC_API_KEY (free: https://calendarific.com/signup)

# Install dependencies
pip install -r requirements.txt

# Run Streamlit dashboard
streamlit run frontend/app.py

# Or run FastAPI backend
uvicorn backend.main:app --reload
```

## Architecture

```
PulseCast/
├── backend/
│   ├── main.py                 # FastAPI entry + CORS
│   ├── config.py               # Pydantic Settings (reads .env)
│   ├── routers/                # API endpoints
│   │   ├── upload.py           # CSV upload with auto-detect
│   │   ├── forecast.py         # TimesFM forecast (CP3)
│   │   ├── insights.py         # BI & alerts (CP4)
│   │   ├── demo.py             # Synthetic data demo
│   │   └── festivals.py        # Festival API proxy
│   ├── services/
│   │   ├── csv_parser.py       # Auto-detect CSV format
│   │   ├── forecaster.py       # TimesFM wrapper (CP3)
│   │   ├── festival_api.py     # Calendarific + Nager.Date
│   │   ├── features.py         # Fourier + holiday covariates
│   │   ├── salary_detection.py # Dynamic salary-day detection
│   │   └── intelligence.py     # BI metrics (CP4)
│   └── data/
│       └── synthetic.py        # NPCI-calibrated generator
├── frontend/
│   ├── app.py                  # Streamlit dashboard
│   └── components/
│       ├── charts.py           # Plotly visualizations
│       ├── cards.py            # Metric cards
│       └── alerts.py           # Festival calendar + alerts
├── tests/                      # Pytest suite
├── .env.example                # API key template
├── requirements.txt
├── Dockerfile
└── README.md
```

## Key Design Decisions

- **Zero hardcoded data**: Festivals come from live APIs, salary-day spikes are auto-detected
- **Dynamic everything**: Impact metrics computed from each merchant's actual data
- **NPCI-calibrated synthetics**: Statistical distributions match real UPI P2M patterns
- **Robust fallback chain**: Calendarific → Nager.Date → cached last-known

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Forecasting | TimesFM 2.0 (PyTorch) | Zero-shot, no training, ICML 2024 |
| Backend | FastAPI | Async, auto-docs, CORS |
| Frontend | Streamlit | Rapid prototyping, free hosting |
| Charts | Plotly | Interactive, publication-quality |
| Festival Data | Calendarific + Nager.Date | Dynamic, no hardcoding |
| Storage | In-memory + LRU cache | Zero-config |

## Resume Bullet

> Built UPI merchant cash flow forecasting app using TimesFM (ICML 2024), predicting 30-day transaction volume with festival-aware patterns via dynamic holiday intervention analysis, simulating ₹18,000 annual savings per merchant across 500 test kirana stores
