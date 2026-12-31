"""Enterprise dark-navy and crisp-white design system for NEXCHAIN AI."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

NAVY = "#0B1F3A"
NAVY_SOFT = "#16325C"
PRIMARY = "#1D4ED8"
TEAL = "#0F766E"
AMBER = "#D97706"
CRIMSON = "#DC2626"
SLATE_900 = "#0F172A"
SLATE_600 = "#475569"
SLATE_400 = "#94A3B8"
BORDER = "#E2E8F0"
BG_PAGE = "#F4F6FA"
WHITE = "#FFFFFF"

PALETTE = [PRIMARY, TEAL, AMBER, "#6366F1", CRIMSON, "#0891B2", "#64748B"]


def inject_enterprise_css() -> None:
    """Apply clean, readable dark-navy sidebar & crisp white workspace styling."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        }}

        .stApp {{
            background-color: {BG_PAGE};
            color: {SLATE_900};
        }}

        /* Enterprise dark-navy sidebar */
        section[data-testid="stSidebar"] {{
            background-color: {NAVY};
            border-right: 1px solid #08172B;
        }}
        section[data-testid="stSidebar"] * {{
            color: #E2E8F0 !important;
        }}
        section[data-testid="stSidebar"] .stRadio label {{
            padding: 6px 10px;
            border-radius: 6px;
            transition: background-color 0.15s ease;
        }}
        section[data-testid="stSidebar"] .stRadio label:hover {{
            background-color: {NAVY_SOFT};
        }}
        section[data-testid="stSidebar"] hr {{
            border-color: rgba(226, 232, 240, 0.18);
        }}

        /* Clean main header band */
        .nx-header {{
            background: {NAVY};
            color: {WHITE};
            padding: 20px 26px;
            border-radius: 10px;
            margin-bottom: 18px;
            border-left: 5px solid {PRIMARY};
        }}
        .nx-header h1 {{
            color: {WHITE};
            font-size: 1.55rem;
            font-weight: 700;
            margin: 0 0 4px 0;
            letter-spacing: -0.02em;
        }}
        .nx-header p {{
            color: #CBD5E1;
            font-size: 0.92rem;
            margin: 0;
        }}

        /* KPI cards */
        .nx-kpi {{
            background: {WHITE};
            border: 1px solid {BORDER};
            border-top: 3px solid {PRIMARY};
            border-radius: 8px;
            padding: 14px 16px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            height: 100%;
        }}
        .nx-kpi.teal {{ border-top-color: {TEAL}; }}
        .nx-kpi.amber {{ border-top-color: {AMBER}; }}
        .nx-kpi.crimson {{ border-top-color: {CRIMSON}; }}
        .nx-kpi.navy {{ border-top-color: {NAVY}; }}
        .nx-kpi-label {{
            font-size: 0.74rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {SLATE_600};
            margin-bottom: 6px;
        }}
        .nx-kpi-value {{
            font-size: 1.48rem;
            font-weight: 700;
            color: {SLATE_900};
            line-height: 1.15;
        }}
        .nx-kpi-sub {{
            font-size: 0.78rem;
            color: {SLATE_600};
            margin-top: 4px;
        }}

        /* Content cards & callouts */
        .nx-card {{
            background: {WHITE};
            border: 1px solid {BORDER};
            border-radius: 8px;
            padding: 16px 20px;
            margin-bottom: 14px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }}
        .nx-callout {{
            background: #EFF6FF;
            border-left: 4px solid {PRIMARY};
            border-radius: 6px;
            padding: 12px 16px;
            color: {SLATE_900};
            font-size: 0.88rem;
            margin: 10px 0 16px 0;
        }}
        .nx-callout.warn {{
            background: #FFFBEB;
            border-left-color: {AMBER};
        }}
        .nx-callout.danger {{
            background: #FEF2F2;
            border-left-color: {CRIMSON};
        }}
        .nx-callout.success {{
            background: #F0FDFA;
            border-left-color: {TEAL};
        }}

        /* Priority badges */
        .nx-badge {{
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}
        .nx-badge-critical {{ background: #FEE2E2; color: #991B1B; }}
        .nx-badge-high {{ background: #FEF3C7; color: #92400E; }}
        .nx-badge-medium {{ background: #DBEAFE; color: #1E40AF; }}

        /* Reduce excessive top padding */
        .block-container {{
            padding-top: 1.4rem;
            padding-bottom: 2rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="nx-header">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, sub: str = "", accent: str = "") -> None:
    accent_cls = f" {accent}" if accent else ""
    st.markdown(
        f"""
        <div class="nx-kpi{accent_cls}">
            <div class="nx-kpi-label">{label}</div>
            <div class="nx-kpi-value">{value}</div>
            <div class="nx-kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_fig(fig: go.Figure, title: str = "", height: int = 360) -> go.Figure:
    """Apply consistent crisp enterprise Plotly styling."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=NAVY, family="Inter, sans-serif"), x=0.01),
        height=height,
        margin=dict(l=16, r=16, t=44 if title else 20, b=16),
        paper_bgcolor=WHITE,
        plot_bgcolor=WHITE,
        font=dict(color=SLATE_900, size=12, family="Inter, sans-serif"),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1.0, font=dict(size=11)),
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, linecolor=BORDER, tickfont=dict(size=11, color=SLATE_600))
    fig.update_yaxes(gridcolor="#F1F5F9", linecolor=BORDER, tickfont=dict(size=11, color=SLATE_600))
    return fig
