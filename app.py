import streamlit as st
import google.generativeai as genai
from PIL import Image
import os
import re
import html
from datetime import datetime
import pandas as pd
import sqlite3
import plotly.express as px
import time
# pyrefly: ignore [missing-import]
from dotenv import load_dotenv
import io
import csv

# Page configuration
st.set_page_config(
    page_title="FoodGuard — Allergy & Performance Nutrition",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load environment variables
load_dotenv()

# Configure Gemini API
api_key = os.getenv("GOOGLE_API_KEY")
if api_key:
    genai.configure(api_key=api_key)
else:
    st.error("API Key not found. Please ensure .env is correctly setup.")


# --- Design System & Custom CSS ---
def inject_custom_css():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        :root {
            --fg-canvas: #F5F7F5;
            --fg-surface: #FFFFFF;
            --fg-sidebar: #EEF2EE;
            --fg-border: #DCE3DD;
            --fg-border-strong: #C4D0C6;
            --fg-pine: #14532D;
            --fg-pine-hover: #166534;
            --fg-teal: #0D9488;
            --fg-teal-soft: #E6F7F5;
            --fg-emerald-soft: #ECFDF5;
            --fg-emerald-text: #065F46;
            --fg-amber: #D97706;
            --fg-amber-soft: #FFFBEB;
            --fg-crimson: #B91C1C;
            --fg-crimson-soft: #FEF2F2;
            --fg-crimson-border: #FECACA;
            --fg-ink: #11181C;
            --fg-muted: #526067;
            --fg-radius-lg: 16px;
            --fg-radius-md: 12px;
            --fg-radius-sm: 8px;
            --fg-shadow-sm: 0 1px 2px rgba(17, 24, 28, 0.04), 0 1px 3px rgba(17, 24, 28, 0.03);
            --fg-shadow-md: 0 4px 14px rgba(17, 24, 28, 0.06), 0 1px 3px rgba(17, 24, 28, 0.04);
        }

        /* Base Typography & Canvas */
        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
            color: var(--fg-ink);
        }

        .stApp {
            background-color: var(--fg-canvas);
        }

        /* Tighten top page padding and keep consistent width across all tabs */
        .block-container {
            width: 100% !important;
            padding-top: 1.75rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1240px !important;
        }

        header[data-testid="stHeader"] {
            background: rgba(245, 247, 245, 0.85) !important;
            backdrop-filter: blur(8px);
        }

        /* Sidebar Styling */
        section[data-testid="stSidebar"] {
            background-color: var(--fg-sidebar) !important;
            border-right: 1px solid var(--fg-border) !important;
        }

        section[data-testid="stSidebar"] > div:first-child {
            padding-top: 1.25rem !important;
            padding-bottom: 1.5rem !important;
        }

        .fg-sidebar-brand {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 0.25rem 0 1rem 0;
            margin-bottom: 0.75rem;
            border-bottom: 1px solid var(--fg-border);
        }

        .fg-brand-mark {
            width: 34px;
            height: 34px;
            border-radius: 10px;
            background: var(--fg-pine);
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 16px;
            letter-spacing: -0.02em;
            box-shadow: 0 2px 6px rgba(20, 83, 45, 0.25);
            flex-shrink: 0;
        }

        .fg-brand-title {
            font-size: 1.05rem;
            font-weight: 800;
            color: var(--fg-ink);
            letter-spacing: -0.02em;
            line-height: 1.1;
        }

        .fg-brand-sub {
            font-size: 0.75rem;
            color: var(--fg-muted);
            font-weight: 500;
        }

        /* Sidebar Expanders */
        section[data-testid="stSidebar"] div[data-testid="stExpander"] {
            background: var(--fg-surface) !important;
            border: 1px solid var(--fg-border) !important;
            border-radius: var(--fg-radius-md) !important;
            margin-bottom: 0.65rem !important;
            box-shadow: var(--fg-shadow-sm);
            overflow: hidden;
        }

        section[data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            padding: 0.7rem 0.9rem !important;
            font-weight: 600 !important;
            font-size: 0.9rem !important;
            color: var(--fg-ink) !important;
        }

        section[data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover {
            background-color: #F8FAF8 !important;
            color: var(--fg-pine) !important;
        }

        /* Native Bordered Containers -> Elevated Cards */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: var(--fg-surface) !important;
            border: 1px solid var(--fg-border) !important;
            border-radius: var(--fg-radius-lg) !important;
            padding: 1.25rem 1.35rem !important;
            box-shadow: var(--fg-shadow-sm) !important;
        }

        /* Headings */
        h1, h2, h3 {
            font-family: 'Plus Jakarta Sans', sans-serif !important;
            letter-spacing: -0.025em !important;
            color: var(--fg-ink) !important;
        }

        /* Buttons — Primary & Secondary */
        .stButton > button,
        .stDownloadButton > button,
        .stFormSubmitButton > button {
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.9rem !important;
            padding: 0.55rem 1.1rem !important;
            transition: background-color 0.18s ease, border-color 0.18s ease, transform 0.15s ease, box-shadow 0.18s ease !important;
            border: 1px solid var(--fg-border-strong) !important;
            background-color: var(--fg-surface) !important;
            color: var(--fg-ink) !important;
            box-shadow: 0 1px 2px rgba(17, 24, 28, 0.04) !important;
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover,
        .stFormSubmitButton > button:hover {
            border-color: var(--fg-pine) !important;
            color: var(--fg-pine) !important;
            background-color: #F2F7F3 !important;
            transform: translateY(-1px);
            box-shadow: 0 3px 8px rgba(20, 83, 45, 0.1) !important;
        }

        .stButton > button[kind="primary"],
        .stDownloadButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"],
        .stFormSubmitButton > button {
            background-color: var(--fg-pine) !important;
            border-color: var(--fg-pine) !important;
            color: #FFFFFF !important;
            box-shadow: 0 2px 6px rgba(20, 83, 45, 0.22) !important;
        }

        .stButton > button[kind="primary"]:hover,
        .stDownloadButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button:hover {
            background-color: var(--fg-pine-hover) !important;
            border-color: var(--fg-pine-hover) !important;
            color: #FFFFFF !important;
            transform: translateY(-1px);
            box-shadow: 0 5px 14px rgba(20, 83, 45, 0.28) !important;
        }

        /* Inputs & Selects */
        div[data-baseweb="input"] {
            background-color: transparent !important;
            border: none !important;
            box-shadow: none !important;
        }

        div[data-baseweb="base-input"],
        .stTextArea textarea,
        div[data-baseweb="select"] > div {
            width: 100% !important;
            border-radius: 10px !important;
            border: 1px solid var(--fg-border-strong) !important;
            background-color: #FAFBF9 !important;
            color: var(--fg-ink) !important;
            transition: border-color 0.16s ease, box-shadow 0.16s ease !important;
            overflow: hidden;
        }

        div[data-baseweb="base-input"] input {
            background-color: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: var(--fg-ink) !important;
        }

        div[data-baseweb="base-input"]:focus-within,
        .stTextArea textarea:focus,
        div[data-baseweb="select"] > div:focus-within {
            border-color: var(--fg-pine) !important;
            background-color: #FFFFFF !important;
            box-shadow: 0 0 0 3px rgba(20, 83, 45, 0.12) !important;
        }

        /* Tabs — Clean Segmented Underline with Pine Accent */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.4rem;
            background-color: var(--fg-sidebar);
            padding: 0.35rem;
            border-radius: 12px;
            border: 1px solid var(--fg-border);
            margin-bottom: 1.15rem;
        }

        .stTabs [data-baseweb="tab"] {
            border-radius: 9px !important;
            padding: 0.55rem 1.1rem !important;
            font-weight: 600 !important;
            font-size: 0.92rem !important;
            color: var(--fg-muted) !important;
            background-color: transparent !important;
            border: none !important;
            transition: background-color 0.16s ease, color 0.16s ease !important;
        }

        .stTabs [data-baseweb="tab"]:hover {
            color: var(--fg-ink) !important;
            background-color: rgba(255, 255, 255, 0.65) !important;
        }

        .stTabs [aria-selected="true"] {
            background-color: var(--fg-surface) !important;
            color: var(--fg-pine) !important;
            box-shadow: 0 1px 4px rgba(17, 24, 28, 0.08) !important;
        }

        .stTabs [data-baseweb="tab-highlight"],
        .stTabs [data-baseweb="tab-border"] {
            display: none !important;
        }

        /* Dashboard Header Banner */
        .fg-page-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            margin-bottom: 1.25rem;
        }

        .fg-greeting-title {
            font-size: 1.85rem;
            font-weight: 800;
            color: var(--fg-ink);
            letter-spacing: -0.03em;
            margin: 0;
            line-height: 1.15;
        }

        .fg-greeting-sub {
            font-size: 0.92rem;
            color: var(--fg-muted);
            margin: 0.25rem 0 0 0;
        }

        .fg-header-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            align-items: center;
        }

        .fg-pill {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 0.35rem 0.75rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
            border: 1px solid var(--fg-border);
            background: var(--fg-surface);
            color: var(--fg-ink);
        }

        .fg-pill-pine {
            background: var(--fg-emerald-soft);
            border-color: #A7F3D0;
            color: var(--fg-emerald-text);
        }

        .fg-pill-crimson {
            background: var(--fg-crimson-soft);
            border-color: var(--fg-crimson-border);
            color: var(--fg-crimson);
        }

        /* Responsive Stat Grid (No truncation!) */
        .fg-stat-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 0.9rem;
            margin-bottom: 1.35rem;
        }

        .fg-stat-card {
            background: var(--fg-surface);
            border: 1px solid var(--fg-border);
            border-radius: var(--fg-radius-md);
            padding: 1rem 1.15rem;
            box-shadow: var(--fg-shadow-sm);
            display: flex;
            flex-direction: column;
            gap: 0.35rem;
        }

        .fg-stat-label {
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--fg-muted);
        }

        .fg-stat-value {
            font-size: 1.5rem;
            font-weight: 800;
            color: var(--fg-ink);
            letter-spacing: -0.025em;
            font-variant-numeric: tabular-nums;
            line-height: 1.2;
        }

        .fg-stat-meta {
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--fg-muted);
        }

        .fg-stat-meta.ok {
            color: var(--fg-emerald-text);
        }

        .fg-stat-meta.warn {
            color: var(--fg-amber);
        }

        .fg-stat-meta.danger {
            color: var(--fg-crimson);
        }

        /* Custom Daily Sugar Tracker Bar */
        .fg-sugar-header {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-bottom: 0.65rem;
        }

        .fg-card-title {
            font-size: 1.05rem;
            font-weight: 700;
            color: var(--fg-ink);
            letter-spacing: -0.015em;
            margin: 0;
        }

        .fg-sugar-numbers {
            font-size: 0.9rem;
            font-weight: 700;
            font-variant-numeric: tabular-nums;
            color: var(--fg-ink);
        }

        .fg-sugar-numbers span {
            color: var(--fg-muted);
            font-weight: 500;
        }

        .fg-progress-track {
            width: 100%;
            height: 11px;
            background: #E6ECE7;
            border-radius: 999px;
            overflow: hidden;
            margin-bottom: 0.65rem;
        }

        .fg-progress-fill {
            height: 100%;
            border-radius: 999px;
            transition: width 0.35s ease;
        }

        .fg-sugar-status {
            font-size: 0.86rem;
            font-weight: 500;
            margin: 0;
        }

        /* Empty States */
        .fg-empty-state {
            background: #F8FAF8;
            border: 1px dashed var(--fg-border-strong);
            border-radius: var(--fg-radius-md);
            padding: 1.75rem 1.5rem;
            text-align: left;
            color: var(--fg-muted);
        }

        .fg-empty-title {
            font-size: 0.98rem;
            font-weight: 700;
            color: var(--fg-ink);
            margin: 0 0 0.4rem 0;
        }

        .fg-empty-body {
            font-size: 0.88rem;
            line-height: 1.55;
            margin: 0;
            color: var(--fg-muted);
        }

        .fg-checklist {
            margin: 0.85rem 0 0 0;
            padding: 0;
            list-style: none;
            display: grid;
            gap: 0.4rem;
            font-size: 0.85rem;
            color: var(--fg-ink);
        }

        /* Medical Chef Card — Hero Emergency Print Design */
        .fg-chef-card {
            background: #FFFFFF;
            border: 2px solid var(--fg-crimson);
            border-radius: var(--fg-radius-lg);
            overflow: hidden;
            box-shadow: var(--fg-shadow-md);
            width: 100%;
            margin: 0.25rem 0 0.85rem 0;
        }

        .fg-chef-banner {
            background: var(--fg-crimson);
            color: #FFFFFF !important;
            padding: 1.15rem 1.5rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.5rem;
        }

        .fg-chef-banner-title {
            font-size: 1.2rem;
            font-weight: 800;
            letter-spacing: 0.01em;
            margin: 0;
            color: #FFFFFF !important;
        }

        .fg-chef-banner-badge {
            background: rgba(255, 255, 255, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.35);
            padding: 0.25rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            color: #FFFFFF;
        }

        .fg-chef-body {
            padding: 1.5rem;
        }

        .fg-chef-meta-row {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 1.25rem;
            margin-bottom: 1.25rem;
        }

        .fg-chef-field-label {
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--fg-muted);
            margin-bottom: 0.35rem;
        }

        .fg-chef-guest-name {
            font-size: 1.45rem;
            font-weight: 800;
            color: var(--fg-ink);
            margin: 0;
        }

        .fg-allergen-list {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: 0.25rem;
        }

        .fg-allergen-pill {
            display: inline-flex;
            align-items: center;
            padding: 0.4rem 0.85rem;
            border-radius: 8px;
            background: var(--fg-crimson-soft);
            border: 1.5px solid #F87171;
            color: #991B1B;
            font-size: 0.95rem;
            font-weight: 700;
        }

        .fg-allergen-none {
            font-size: 0.92rem;
            color: var(--fg-muted);
            font-style: italic;
        }

        .fg-chef-protocol {
            background: #FEF2F2;
            border-left: 4px solid var(--fg-crimson);
            border-radius: 0 10px 10px 0;
            padding: 0.95rem 1.15rem;
            color: #7F1D1D;
            font-size: 0.94rem;
            font-weight: 600;
            line-height: 1.5;
        }

        .fg-chef-tip {
            font-size: 0.85rem;
            color: var(--fg-muted);
            margin-top: 0.35rem;
            max-width: 780px;
        }

        /* Login Screen Hero */
        .fg-auth-wrap {
            max-width: 520px;
            margin: 1.75rem auto 0 auto;
        }

        .fg-auth-hero {
            text-align: left;
            margin-bottom: 1.25rem;
        }

        .fg-auth-logo {
            display: inline-flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 1rem;
        }

        .fg-auth-title {
            font-size: 2rem;
            font-weight: 800;
            color: var(--fg-ink);
            letter-spacing: -0.03em;
            line-height: 1.15;
            margin: 0 0 0.45rem 0;
        }

        .fg-auth-sub {
            font-size: 0.98rem;
            color: var(--fg-muted);
            line-height: 1.5;
            margin: 0;
        }

        .fg-auth-features {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: 1rem;
        }

        /* Footer Health Tip */
        .fg-tip-banner {
            background: var(--fg-surface);
            border: 1px solid var(--fg-border);
            border-left: 4px solid var(--fg-pine);
            border-radius: var(--fg-radius-md);
            padding: 1rem 1.25rem;
            margin-top: 1.5rem;
            box-shadow: var(--fg-shadow-sm);
            display: flex;
            flex-direction: column;
            gap: 0.25rem;
        }

        .fg-tip-label {
            font-size: 0.8rem;
            font-weight: 700;
            color: var(--fg-pine);
        }

        .fg-tip-text {
            font-size: 0.92rem;
            color: var(--fg-ink);
            line-height: 1.55;
            margin: 0;
        }

        /* Streamlit Form container styling */
        div[data-testid="stForm"] {
            background: var(--fg-surface) !important;
            border: 1px solid var(--fg-border) !important;
            border-radius: var(--fg-radius-lg) !important;
            padding: 1.5rem !important;
            box-shadow: var(--fg-shadow-md) !important;
        }

        /* Chat messages styling */
        div[data-testid="stChatMessage"] {
            background: #FAFBF9 !important;
            border: 1px solid var(--fg-border) !important;
            border-radius: var(--fg-radius-md) !important;
            padding: 0.85rem 1rem !important;
            margin-bottom: 0.6rem !important;
        }

        /* Dataframe border radius */
        div[data-testid="stDataFrame"] {
            border-radius: var(--fg-radius-md);
            overflow: hidden;
            border: 1px solid var(--fg-border);
        }

        /* Respect reduced motion */
        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                transition: none !important;
                animation: none !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_custom_css()


# --- Database Setup ---
DB_PATH = "health_app.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT,
            name TEXT,
            age INTEGER,
            weight INTEGER,
            sugar_goal INTEGER,
            common_allergies TEXT,
            custom_allergies TEXT
        )
        """
    )
    try:
        c.execute("ALTER TABLE users ADD COLUMN travel_mode INTEGER DEFAULT 0")
        c.execute("ALTER TABLE users ADD COLUMN travel_language TEXT DEFAULT 'Spanish'")
    except sqlite3.OperationalError:
        pass

    try:
        c.execute("ALTER TABLE users ADD COLUMN fitness_profile TEXT DEFAULT 'Custom (Use Chat)'")
    except sqlite3.OperationalError:
        pass

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS food_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            timestamp TEXT,
            food_name TEXT,
            sugar INTEGER,
            safety_status TEXT
        )
        """
    )
    try:
        c.execute("ALTER TABLE food_logs ADD COLUMN date_logged TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


init_db()


def get_user(username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username=?", (username,))
    user = c.fetchone()
    conn.close()
    return user


def save_user(
    username,
    password,
    name,
    age,
    weight,
    sugar_goal,
    common_al,
    custom_al,
    travel_mode,
    travel_lang,
    fitness_profile="Custom (Use Chat)",
):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO users (username, password, name, age, weight, sugar_goal, common_allergies, custom_allergies, travel_mode, travel_language, fitness_profile)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(username) DO UPDATE SET
            password=excluded.password,
            name=excluded.name,
            age=excluded.age,
            weight=excluded.weight,
            sugar_goal=excluded.sugar_goal,
            common_allergies=excluded.common_allergies,
            custom_allergies=excluded.custom_allergies,
            travel_mode=excluded.travel_mode,
            travel_language=excluded.travel_language,
            fitness_profile=excluded.fitness_profile
        """,
        (
            username,
            password,
            name,
            age,
            weight,
            sugar_goal,
            common_al,
            custom_al,
            travel_mode,
            travel_lang,
            fitness_profile,
        ),
    )
    conn.commit()
    conn.close()


def update_fitness_profile(username, profile_text):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET fitness_profile=? WHERE username=?", (profile_text, username))
    conn.commit()
    conn.close()


def get_daily_logs(username, date_str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT timestamp, food_name, sugar, safety_status FROM food_logs WHERE username=? AND (date_logged=? OR date_logged IS NULL) ORDER BY id ASC",
        (username, date_str),
    )
    logs = c.fetchall()
    conn.close()
    return [
        {"Time": row[0], "Food Name": row[1], "Sugar (g)": row[2], "Safety Status": row[3]}
        for row in logs
    ]


def get_weekly_sugar(username):
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        f"SELECT COALESCE(date_logged, '{datetime.now().strftime('%Y-%m-%d')}') as Date, SUM(sugar) as Total_Sugar FROM food_logs WHERE username=? GROUP BY Date ORDER BY Date ASC LIMIT 7",
        conn,
        params=(username,),
    )
    conn.close()
    return df


def add_log(username, timestamp, food_name, sugar, safety_status):
    date_logged = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO food_logs (username, timestamp, food_name, sugar, safety_status, date_logged) VALUES (?, ?, ?, ?, ?, ?)",
        (username, timestamp, food_name, sugar, safety_status, date_logged),
    )
    conn.commit()
    conn.close()


def clear_daily_logs(username, date_str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "DELETE FROM food_logs WHERE username=? AND (date_logged=? OR date_logged IS NULL)",
        (username, date_str),
    )
    conn.commit()
    conn.close()


def get_all_logs(username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT timestamp, date_logged, food_name, sugar, safety_status FROM food_logs WHERE username=? ORDER BY date_logged ASC, id ASC",
        (username,),
    )
    logs = c.fetchall()
    conn.close()
    return logs


def convert_logs_to_csv(logs):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Time", "Food Name", "Sugar (g)", "Safety Status"])
    for row in logs:
        time_logged, date_logged, food_name, sugar, safety_status = row
        writer.writerow([date_logged, time_logged, food_name, sugar, safety_status])
    return output.getvalue()


def generate_health_tip(name, age, weight, total_sugar, sugar_goal):
    display_name = name if name.strip() else "Guest"
    if age < 18:
        return f"Hey {display_name} (Age {age}), pair steady proteins with complex carbs today to fuel growth, focus, and recovery."
    elif total_sugar > sugar_goal:
        return f"Hey {display_name}, your sugar intake is at {total_sugar}g today (above your {sugar_goal}g target). Drink extra water and lean toward protein-rich meals for the rest of the day."
    else:
        return f"Hey {display_name}, you're right on track at {weight} lbs. Keeping meals balanced with fiber and protein helps maintain steady energy."


def generate_coach_intro(archetype, name, age, weight):
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        prompt = f"""
        You are an expert AI Fitness & Health Coach.
        Generate a personalized fitness plan for:
        - Name: {name if name.strip() else "Guest"}
        - Age: {age} years old
        - Weight: {weight} lbs
        - Chosen Athletic Goal/Archetype: {archetype}

        Please outline:
        1. A target workout split (detailed weekly schedule, exercise types, sets/reps guidance, and focus areas).
        2. A macro-nutrient strategy (recommended daily intake, protein/carb/fat targets, hydration advice, and key meal timing tips).

        Ensure the layout is highly professional, clean, and styled with Markdown tables, bold headers, and bullet points. Do not include any HTML tags.
        """
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Error generating plan: {e}"


def run_food_analysis(
    *,
    user_age,
    user_weight,
    sugar_goal,
    total_sugar,
    all_tracked_allergies,
    travel_mode,
    travel_language,
    active_fitness_profile,
    text_food=None,
    image_obj=None,
):
    model = genai.GenerativeModel("gemini-2.5-flash")
    allergies_str = ", ".join(all_tracked_allergies) if all_tracked_allergies else "None selected"
    has_tracked_allergies = len(all_tracked_allergies) > 0
    travel_prompt = (
        f"If Travel Mode is ON, provide the Food Identification and Allergy Warning in BOTH English and {travel_language}."
        if travel_mode
        else ""
    )
    remaining_sugar = sugar_goal - total_sugar

    if text_food is not None:
        source_line = f"The user is asking for nutrition details on: {text_food}."
        step_one = "1. Identify the food item."
        step_two_verb = "typically present in this food"
        step_four = "4. Estimate the grams of sugar in a standard serving of this food item. Provide the number clearly."
    else:
        source_line = "Analyze the food shown in the attached image."
        step_one = "1. Identify the food in this image."
        step_two_verb = "present in the food"
        step_four = "4. Estimate the grams of sugar in this food item. Provide the number clearly."

    prompt = f"""
    You are a professional nutrition, allergy, and fitness assistant.

    The user has the following profile:
    - Age: {user_age}
    - Weight: {user_weight} lbs
    - Daily Sugar Goal: {sugar_goal}g
    - Remaining Sugar for the day: {remaining_sugar}g
    - Active Fitness Archetype / Goal: {active_fitness_profile}

    {source_line}

    {step_one}
    2. Check for the user's actively tracked allergies: {allergies_str}.
       Are any of these specific tracked allergies {step_two_verb}? If yes, list them and wrap them in **bold red** HTML (e.g. <b><span style='color:#B91C1C;'>Dairy</span></b>).
    3. Are there any other common major allergens present? List them.
    {step_four}
    5. Provide a 2-sentence 'Meal Plan Tip' that explicitly grades whether this food supports or hinders the user's active fitness profile/goals (e.g., bodybuilder needing protein, soccer player needing carbs, weight loss needing calorie deficit). Give concrete advice.
    6. Provide a section or bullet point called 'Safe Performance Portion'. In this bullet, read the user's remaining sugar goal for the day ({remaining_sugar}g). If this analyzed food is high in sugar, you must calculate and display a strict portion limit to stay under their remaining sugar goal. For example: 'To stay on track for your {active_fitness_profile} goals and remain under your sugar limit, restrict your portion to exactly 1 Oreo cookie (7g of sugar), leaving you with Xg remaining for the day.' Make sure the calculation is mathematically sound based on {remaining_sugar}g remaining. If the food is low in sugar, advise on a standard athletic portion that fits within their {remaining_sugar}g daily limit.

    {travel_prompt}

    Format the response with clean headers and bullet points.
    At the very absolute end of your response, output these exact flags on new lines. Do not put them in markdown blocks:
    If ANY of the user's tracked allergies ({allergies_str}) are present, write: YES_USER_ALLERGY
    If NONE are present, write: NO_USER_ALLERGY
    SUGAR_EXTRACTED: [number] (e.g. SUGAR_EXTRACTED: 14) representing the estimated sugar in grams.
    FOOD_NAME: [name] (e.g. FOOD_NAME: Chocolate Chip Cookie) representing the primary food item name.
    """

    payload = [prompt, image_obj] if image_obj is not None else prompt
    response = model.generate_content(payload)
    text_response = response.text

    alert_ui = "info"
    if "YES_USER_ALLERGY" in text_response and has_tracked_allergies:
        alert_ui = "error"
    elif "NO_USER_ALLERGY" in text_response and has_tracked_allergies:
        alert_ui = "success"

    clean_response = (
        text_response.replace("YES_USER_ALLERGY", "").replace("NO_USER_ALLERGY", "").strip()
    )

    extracted_grams = 0
    sugar_match = re.search(r"SUGAR_EXTRACTED:\s*(\d+)", clean_response)
    if sugar_match:
        extracted_grams = int(sugar_match.group(1))
        clean_response = re.sub(r"SUGAR_EXTRACTED:\s*\d+", "", clean_response).strip()

    food_name = text_food.strip() if text_food else "Unknown"
    name_match = re.search(r"FOOD_NAME:\s*(.+)", clean_response)
    if name_match:
        food_name = name_match.group(1).strip()
        clean_response = re.sub(r"FOOD_NAME:.*", "", clean_response).strip()

    safety_status = "Allergen Found" if alert_ui == "error" else "Safe"
    return clean_response, alert_ui, extracted_grams, food_name, safety_status


def handle_coach_message(user_msg, display_name, user_age, user_weight, current_profile):
    st.session_state.chat_history.append({"role": "user", "content": user_msg})
    with st.spinner("Coach is reviewing your profile..."):
        try:
            model = genai.GenerativeModel("gemini-2.5-flash")
            history_context = "\n".join(
                [f"{m['role'].capitalize()}: {m['content']}" for m in st.session_state.chat_history]
            )
            coach_prompt = f"""
            You are an expert AI Fitness & Health Coach.

            The user has the following profile details:
            - Name: {display_name}
            - Age: {user_age} years old
            - Weight: {user_weight} lbs
            - Active Goal/Routine summary: {current_profile}

            Conversation History:
            {history_context}

            Respond to the user's latest request in a supportive, professional, and health-focused tone. Provide concrete adjustments, workout alternatives, or nutritional guidelines as requested.

            At the very end of your response (on a new line, not in a block), if the user's conversation indicates a shift or refinement in their specific training goals, routine, or injury-related modifications, output this exact tag representing their new summarized athletic routine/goal profile:
            UPDATED_FITNESS_PROFILE: [Short summary of the new/updated goal or profile]
            Example: UPDATED_FITNESS_PROFILE: Basketball training split adjusted for sore knee, focusing on quad/glute stability and low-impact cardio.
            """
            response = model.generate_content(coach_prompt)
            ai_response_text = response.text

            updated_goal = None
            goal_match = re.search(r"UPDATED_FITNESS_PROFILE:\s*(.+)", ai_response_text)
            if goal_match:
                updated_goal = goal_match.group(1).strip()
                ai_response_text = re.sub(
                    r"UPDATED_FITNESS_PROFILE:.*", "", ai_response_text
                ).strip()

            st.session_state.chat_history.append(
                {"role": "assistant", "content": ai_response_text}
            )

            if updated_goal:
                st.session_state.fitness_profile = updated_goal
                update_fitness_profile(st.session_state.username, updated_goal)

            st.rerun()
        except Exception as e:
            st.error(f"Error communicating with Gemini AI: {e}", icon=":material/error:")


# Initialize session state tracking
if "analyzed_image_id" not in st.session_state:
    st.session_state.analyzed_image_id = None
if "last_analysis_text" not in st.session_state:
    st.session_state.last_analysis_text = ""
if "last_alert_ui" not in st.session_state:
    st.session_state.last_alert_ui = None
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "fitness_profile" not in st.session_state:
    st.session_state.fitness_profile = "Custom (Use Chat)"
if "coach_intro_plan" not in st.session_state:
    st.session_state.coach_intro_plan = ""
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []


def clear_custom():
    st.session_state.custom_allergies_text = ""


today_date_str = datetime.now().strftime("%Y-%m-%d")

# --- Authentication Flow ---
login_placeholder = st.empty()
if not st.session_state.logged_in:
    with login_placeholder.container():
        _, center_col, _ = st.columns([0.85, 2.3, 0.85])
        with center_col:
            st.markdown(
                '<div class="fg-auth-wrap">'
                '<div class="fg-auth-hero">'
                '<div class="fg-auth-logo">'
                '<div class="fg-brand-mark">FG</div>'
                '<div>'
                '<div class="fg-brand-title">FoodGuard</div>'
                '<div class="fg-brand-sub">Allergy safety &amp; athletic nutrition</div>'
                '</div>'
                '</div>'
                '<h1 class="fg-auth-title">Sign in to your health profile</h1>'
                '<p class="fg-auth-sub">Enter an existing account or choose a new username to create one automatically.</p>'
                '<div class="fg-auth-features">'
                '<span class="fg-pill fg-pill-pine">Allergen scanner</span>'
                '<span class="fg-pill">Medical chef card</span>'
                '<span class="fg-pill">AI fitness coach</span>'
                '</div>'
                '</div>'
                '</div>',
                unsafe_allow_html=True,
            )

            with st.form("login_form"):
                username_input = st.text_input("Username", placeholder="Enter your username")
                password_input = st.text_input(
                    "Password", type="password", placeholder="Enter your password"
                )
                submitted = st.form_submit_button(
                    "Sign in or create account", type="primary", use_container_width=True
                )

                if submitted:
                    if username_input and password_input:
                        user_data = get_user(username_input)
                        login_success = False

                        if user_data:
                            if user_data[1] == password_input:
                                st.session_state.username = username_input
                                st.session_state.password = password_input
                                st.session_state.user_name_input = user_data[2]
                                st.session_state.user_age_input = user_data[3]
                                st.session_state.user_weight_input = user_data[4]
                                st.session_state.sugar_goal_input = user_data[5]
                                st.session_state.common_allergies_str = user_data[6]
                                st.session_state.custom_allergies_text = user_data[7]
                                st.session_state.travel_mode_input = (
                                    bool(user_data[8]) if len(user_data) > 8 else False
                                )
                                st.session_state.travel_lang_input = (
                                    user_data[9] if len(user_data) > 9 else "Spanish"
                                )
                                st.session_state.fitness_profile = (
                                    user_data[10] if len(user_data) > 10 else "Custom (Use Chat)"
                                )
                                login_success = True
                            else:
                                st.error("Incorrect password. Check your password and try again.", icon=":material/error:")
                        else:
                            save_user(
                                username_input,
                                password_input,
                                "",
                                30,
                                150,
                                50,
                                "",
                                "",
                                0,
                                "Spanish",
                                "Custom (Use Chat)",
                            )
                            st.session_state.username = username_input
                            st.session_state.password = password_input
                            st.session_state.user_name_input = ""
                            st.session_state.user_age_input = 30
                            st.session_state.user_weight_input = 150
                            st.session_state.sugar_goal_input = 50
                            st.session_state.common_allergies_str = ""
                            st.session_state.custom_allergies_text = ""
                            st.session_state.travel_mode_input = False
                            st.session_state.travel_lang_input = "Spanish"
                            st.session_state.fitness_profile = "Custom (Use Chat)"
                            login_success = True

                        if login_success:
                            login_placeholder.empty()
                            with login_placeholder.container():
                                _, splash_col, _ = st.columns([1, 1.45, 1])
                                with splash_col:
                                    st.success(
                                        "Signed in. Loading your profile...",
                                        icon=":material/check_circle:",
                                    )
                                    with st.container(border=True):
                                        st.markdown("#### :material/lightbulb: Nutrition note")
                                        st.write(
                                            "Drinking a glass of water 30 minutes before meals supports digestion and steady energy."
                                        )
                                    time.sleep(1.2)

                            st.session_state.logged_in = True
                            st.rerun()
                    else:
                        st.error(
                            "Enter both a username and a password to continue.",
                            icon=":material/warning:",
                        )

else:
    # Pull user history dynamically every render
    daily_log = get_daily_logs(st.session_state.username, today_date_str)
    total_sugar = sum(log["Sugar (g)"] for log in daily_log)

    # --- Sidebar: Compact Profile & Controls ---
    with st.sidebar:
        st.markdown(
            """
            <div class="fg-sidebar-brand">
                <div class="fg-brand-mark">FG</div>
                <div>
                    <div class="fg-brand-title">FoodGuard</div>
                    <div class="fg-brand-sub">Profile &amp; safety controls</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Group 1: Personal Profile
        with st.expander(":material/account_circle: Personal Profile", expanded=True):
            user_name = st.text_input("Name", value=st.session_state.get("user_name_input", ""))
            col_age, col_wt = st.columns(2)
            with col_age:
                user_age = st.number_input(
                    "Age",
                    min_value=0,
                    max_value=120,
                    value=st.session_state.get("user_age_input", 30),
                    step=1,
                )
            with col_wt:
                user_weight = st.number_input(
                    "Weight (lbs)",
                    min_value=0,
                    max_value=500,
                    value=st.session_state.get("user_weight_input", 150),
                    step=1,
                )

        # Parse stored common allergies
        stored_common = st.session_state.get("common_allergies_str", "").split(",")
        stored_common = [x.strip() for x in stored_common if x.strip()]

        # Group 2: Safety & Allergies
        with st.expander(":material/security: Safety Profile"):
            show_common_b = len(stored_common) > 0
            show_common = st.checkbox("Show Common Allergies", value=show_common_b)
            selected_common_allergies = []

            if show_common:
                st.caption("Select all allergens to flag automatically:")
                c1, c2 = st.columns(2)
                with c1:
                    peanuts = st.checkbox("Peanuts", value=("Peanuts" in stored_common))
                    dairy = st.checkbox("Dairy", value=("Dairy" in stored_common))
                    soy = st.checkbox("Soy", value=("Soy" in stored_common))
                with c2:
                    tree_nuts = st.checkbox("Tree Nuts", value=("Tree Nuts" in stored_common))
                    gluten = st.checkbox("Gluten", value=("Gluten" in stored_common))
                    shellfish = st.checkbox("Shellfish", value=("Shellfish" in stored_common))

                if peanuts:
                    selected_common_allergies.append("Peanuts")
                if tree_nuts:
                    selected_common_allergies.append("Tree Nuts")
                if dairy:
                    selected_common_allergies.append("Dairy")
                if gluten:
                    selected_common_allergies.append("Gluten")
                if soy:
                    selected_common_allergies.append("Soy")
                if shellfish:
                    selected_common_allergies.append("Shellfish")

            st.text_area(
                "Other allergies or intolerances",
                key="custom_allergies_text",
                placeholder="e.g. strawberries, kiwi",
                height=72,
            )

            if st.session_state.custom_allergies_text.strip():
                st.button("Clear custom list", on_click=clear_custom, use_container_width=True)

            checked_custom_allergies = []
            if st.session_state.custom_allergies_text.strip():
                st.caption("Active custom tags:")
                custom_items = [
                    item.strip()
                    for item in st.session_state.custom_allergies_text.split(",")
                    if item.strip()
                ]
                seen = set()
                unique_custom_items = [x for x in custom_items if not (x in seen or seen.add(x))]

                for item in unique_custom_items:
                    is_checked = st.checkbox(item, value=True, key=f"custom_chk_{item}")
                    if is_checked:
                        checked_custom_allergies.append(item)

            st.markdown("**:material/translate: Travel Mode**")
            travel_mode = st.toggle(
                "Translate warnings", value=st.session_state.get("travel_mode_input", False)
            )
            travel_lang_list = ["Spanish", "French", "Japanese", "German", "Hindi"]
            target_lang = st.session_state.get("travel_lang_input", "Spanish")
            travel_language = st.selectbox(
                "Language",
                travel_lang_list,
                index=travel_lang_list.index(
                    target_lang if target_lang in travel_lang_list else "Spanish"
                ),
            )

        all_tracked_allergies = selected_common_allergies + checked_custom_allergies

        # Group 3: Nutrition Goals
        with st.expander(":material/monitoring: Nutrition Goals"):
            sugar_goal = st.number_input(
                "Daily Sugar Goal (grams)",
                min_value=1,
                value=st.session_state.get("sugar_goal_input", 50),
                step=1,
            )

            col_rg1, col_rg2 = st.columns(2)
            with col_rg1:
                if st.button("Reset Sugar", use_container_width=True):
                    clear_daily_logs(st.session_state.username, today_date_str)
                    st.session_state.analyzed_image_id = None
                    st.session_state.last_analysis_text = ""
                    st.session_state.last_alert_ui = None
                    st.rerun()
            with col_rg2:
                if st.button("Clear Log", use_container_width=True):
                    clear_daily_logs(st.session_state.username, today_date_str)
                    st.session_state.analyzed_image_id = None
                    st.session_state.last_analysis_text = ""
                    st.session_state.last_alert_ui = None
                    st.rerun()

        st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)
        if st.button("Log out", icon=":material/logout:", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.username = None
            st.session_state.password = None
            st.session_state.analyzed_image_id = None
            st.session_state.last_analysis_text = ""
            st.session_state.last_alert_ui = None
            st.rerun()

    # Automatically persist changes back to the database
    current_common_str = ",".join(selected_common_allergies)
    save_user(
        st.session_state.username,
        st.session_state.password,
        user_name,
        user_age,
        user_weight,
        sugar_goal,
        current_common_str,
        st.session_state.custom_allergies_text,
        int(travel_mode),
        travel_language,
        st.session_state.get("fitness_profile", "Custom (Use Chat)"),
    )

    # --- Main Page Header & Responsive Stat Strip ---
    display_name = user_name.strip() if user_name.strip() != "" else "Guest"
    safe_display_name = html.escape(display_name)
    active_goal = st.session_state.get("fitness_profile", "Custom (Use Chat)")
    short_goal = active_goal.split("(")[0].strip() if "(" in active_goal else active_goal
    if len(short_goal) > 28:
        short_goal = short_goal[:26].rstrip() + "…"
    safe_short_goal = html.escape(short_goal)

    remaining_sugar = sugar_goal - total_sugar
    pct_used = min(int((total_sugar / sugar_goal) * 100), 100) if sugar_goal > 0 else 0

    if total_sugar > sugar_goal:
        sugar_meta_class = "danger"
        sugar_meta_text = f"{abs(remaining_sugar)}g over daily limit"
        bar_color = "#B91C1C"
    elif pct_used >= 75:
        sugar_meta_class = "warn"
        sugar_meta_text = f"{remaining_sugar}g remaining ({pct_used}% used)"
        bar_color = "#D97706"
    else:
        sugar_meta_class = "ok"
        sugar_meta_text = f"{remaining_sugar}g remaining today"
        bar_color = "#14532D"

    allergy_count = len(all_tracked_allergies)
    if allergy_count > 0:
        allergy_preview = ", ".join(all_tracked_allergies[:2])
        if allergy_count > 2:
            allergy_preview += f" +{allergy_count - 2}"
        allergy_pill_html = f'<span class="fg-pill fg-pill-crimson">{allergy_count} tracked {"allergen" if allergy_count == 1 else "allergens"}</span>'
    else:
        allergy_preview = "None selected"
        allergy_pill_html = '<span class="fg-pill">No active allergens</span>'

    travel_pill_html = (
        f'<span class="fg-pill fg-pill-pine">Travel: {html.escape(travel_language)}</span>'
        if travel_mode
        else ""
    )

    st.markdown(
        f'<div class="fg-page-header">'
        f'<div>'
        f'<h1 class="fg-greeting-title">Welcome back, {safe_display_name}</h1>'
        f'<p class="fg-greeting-sub">Check food safety, manage daily sugar, and stay aligned with your training goals.</p>'
        f'</div>'
        f'<div class="fg-header-pills">{allergy_pill_html}{travel_pill_html}</div>'
        f'</div>'
        f'<div class="fg-stat-grid">'
        f'<div class="fg-stat-card">'
        f'<div class="fg-stat-label">Sugar consumed today</div>'
        f'<div class="fg-stat-value">{total_sugar}g <span style="font-size:0.95rem;font-weight:500;color:#526067;">/ {sugar_goal}g</span></div>'
        f'<div class="fg-stat-meta {sugar_meta_class}">{sugar_meta_text}</div>'
        f'</div>'
        f'<div class="fg-stat-card">'
        f'<div class="fg-stat-label">Tracked allergens</div>'
        f'<div class="fg-stat-value">{allergy_count}</div>'
        f'<div class="fg-stat-meta">{html.escape(allergy_preview)}</div>'
        f'</div>'
        f'<div class="fg-stat-card">'
        f'<div class="fg-stat-label">Active athletic goal</div>'
        f'<div class="fg-stat-value" style="font-size:1.15rem;padding-top:0.2rem;">{safe_short_goal}</div>'
        f'<div class="fg-stat-meta">Synced with food scanner</div>'
        f'</div>'
        f'<div class="fg-stat-card">'
        f'<div class="fg-stat-label">Profile snapshot</div>'
        f'<div class="fg-stat-value">{user_age} yrs</div>'
        f'<div class="fg-stat-meta">{user_weight} lbs &bull; {len(daily_log)} {"item" if len(daily_log) == 1 else "items"} logged today</div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # --- Main App Tabs ---
    main_tab1, main_tab2, main_tab3 = st.tabs(
        [
            ":material/photo_camera: Scan Food",
            ":material/badge: Medical Chef Card",
            ":material/fitness_center: AI Coach",
        ]
    )

    with main_tab1:
        # --- Daily Sugar Tracker Card ---
        with st.container(border=True):
            status_msg = (
                f"You have exceeded your daily sugar limit by {abs(remaining_sugar)}g."
                if total_sugar > sugar_goal
                else f"You have {remaining_sugar}g left in your daily sugar allowance."
            )
            st.markdown(
                f"""
                <div class="fg-sugar-header">
                    <h3 class="fg-card-title">Daily sugar budget</h3>
                    <div class="fg-sugar-numbers">{total_sugar}g <span>of {sugar_goal}g ({pct_used}%)</span></div>
                </div>
                <div class="fg-progress-track">
                    <div class="fg-progress-fill" style="width: {pct_used}%; background-color: {bar_color};"></div>
                </div>
                <p class="fg-sugar-status" style="color: {bar_color};">{status_msg}</p>
                """,
                unsafe_allow_html=True,
            )

        # --- Food Input & Analysis Columns ---
        cam_col, res_col = st.columns([1, 1.1], gap="medium")

        with cam_col:
            with st.container(border=True):
                st.markdown("#### :material/search: Check a food item")
                text_food = st.text_input(
                    "Or type the food item name (Text Search)",
                    placeholder="e.g. Peanut Butter Cookie, Oreo, Acai Bowl",
                )
                analyze_btn = st.button(
                    "Analyze Text",
                    type="primary",
                    icon=":material/auto_awesome:",
                    use_container_width=True,
                )

                if analyze_btn and text_food.strip():
                    with st.spinner("Analyzing typed food item..."):
                        try:
                            (
                                clean_response,
                                alert_ui,
                                extracted_grams,
                                food_name,
                                safety_status,
                            ) = run_food_analysis(
                                user_age=user_age,
                                user_weight=user_weight,
                                sugar_goal=sugar_goal,
                                total_sugar=total_sugar,
                                all_tracked_allergies=all_tracked_allergies,
                                travel_mode=travel_mode,
                                travel_language=travel_language,
                                active_fitness_profile=active_goal,
                                text_food=text_food,
                            )
                            add_log(
                                username=st.session_state.username,
                                timestamp=datetime.now().strftime("%I:%M %p"),
                                food_name=food_name,
                                sugar=extracted_grams,
                                safety_status=safety_status,
                            )
                            st.session_state.analyzed_image_id = "TEXT_SEARCH_" + text_food
                            st.session_state.last_analysis_text = clean_response
                            st.session_state.last_alert_ui = alert_ui
                            st.rerun()
                        except Exception as e:
                            st.error(f"Could not analyze food item: {e}", icon=":material/error:")

                st.markdown("<div style='height: 0.75rem'></div>", unsafe_allow_html=True)
                st.markdown("#### :material/photo_camera: Food Camera")
                camera_image = st.camera_input("Take a picture of the food")

                if camera_image is not None:
                    st.image(camera_image, caption="Captured photo", use_container_width=True)

        with res_col:
            with st.container(border=True):
                st.markdown("#### :material/troubleshoot: Analysis Results")

                # Trigger image analysis if a new photo was captured
                if camera_image is not None:
                    img_bytes = camera_image.getvalue()
                    img_id = hash(img_bytes)

                    if img_id != st.session_state.analyzed_image_id:
                        with st.spinner("Analyzing photo against your profile..."):
                            try:
                                img = Image.open(camera_image)
                                (
                                    clean_response,
                                    alert_ui,
                                    extracted_grams,
                                    food_name,
                                    safety_status,
                                ) = run_food_analysis(
                                    user_age=user_age,
                                    user_weight=user_weight,
                                    sugar_goal=sugar_goal,
                                    total_sugar=total_sugar,
                                    all_tracked_allergies=all_tracked_allergies,
                                    travel_mode=travel_mode,
                                    travel_language=travel_language,
                                    active_fitness_profile=active_goal,
                                    image_obj=img,
                                )
                                add_log(
                                    username=st.session_state.username,
                                    timestamp=datetime.now().strftime("%I:%M %p"),
                                    food_name=food_name,
                                    sugar=extracted_grams,
                                    safety_status=safety_status,
                                )
                                st.session_state.analyzed_image_id = img_id
                                st.session_state.last_analysis_text = clean_response
                                st.session_state.last_alert_ui = alert_ui
                                st.rerun()
                            except Exception as e:
                                st.error(
                                    f"An error occurred with the Gemini API: {e}",
                                    icon=":material/error:",
                                )

                # Render stored results or helpful empty state
                if st.session_state.get("last_analysis_text"):
                    alert_type = st.session_state.last_alert_ui
                    if alert_type == "error":
                        st.error(
                            "High-priority warning: this food likely contains one or more of your tracked allergens.",
                            icon=":material/warning:",
                        )
                    elif alert_type == "success":
                        st.success(
                            "None of your tracked allergens were detected. Always double-check labels and ingredients.",
                            icon=":material/check_circle:",
                        )
                    else:
                        st.info(
                            "No allergens are currently selected in your Safety Profile. Showing nutrition breakdown below.",
                            icon=":material/info:",
                        )

                    st.markdown(st.session_state.last_analysis_text, unsafe_allow_html=True)
                else:
                    st.markdown(
                        f"""
                        <div class="fg-empty-state">
                            <p class="fg-empty-title">Ready to check your next meal</p>
                            <p class="fg-empty-body">Type any food name or snap a quick photo on the left. FoodGuard evaluates every item against your profile:</p>
                            <ul class="fg-checklist">
                                <li>&bull; <strong>Allergy check:</strong> flags {html.escape(allergy_preview)}</li>
                                <li>&bull; <strong>Sugar estimate:</strong> updates your {remaining_sugar}g remaining budget</li>
                                <li>&bull; <strong>Safe performance portion:</strong> tailored for {safe_short_goal}</li>
                            </ul>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        # --- History & Trends Card ---
        st.markdown("<div style='height: 0.65rem'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            data_tab1, data_tab2 = st.tabs(
                [":material/history: Daily History", ":material/show_chart: Nutrition Trends"]
            )

            with data_tab1:
                if len(daily_log) > 0:
                    df = pd.DataFrame(daily_log)
                    st.dataframe(df, use_container_width=True, hide_index=True)
                else:
                    st.markdown(
                        """
                        <div class="fg-empty-state">
                            <p class="fg-empty-title">No meals logged today</p>
                            <p class="fg-empty-body">Analyze a food item above to automatically record its sugar content and allergen status here.</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            with data_tab2:
                weekly_df = get_weekly_sugar(st.session_state.username)
                if len(weekly_df) > 0:
                    # Format date labels cleanly as categorical strings so single-day logs never render sub-millisecond ticks
                    weekly_df["Date_Label"] = pd.to_datetime(weekly_df["Date"]).dt.strftime(
                        "%b %d, %Y"
                    )
                    fig = px.bar(
                        weekly_df,
                        x="Date_Label",
                        y="Total_Sugar",
                        text="Total_Sugar",
                        title="Daily Sugar Intake (g)",
                        labels={"Total_Sugar": "Sugar (g)", "Date_Label": "Date"},
                        color_discrete_sequence=["#14532D"],
                    )
                    fig.update_traces(
                        texttemplate="%{text}g",
                        textposition="outside",
                        marker_line_width=0,
                        width=0.45 if len(weekly_df) <= 3 else None,
                    )
                    fig.add_hline(
                        y=sugar_goal,
                        line_dash="dash",
                        line_color="#D97706",
                        line_width=2,
                        annotation_text=f"Daily goal ({sugar_goal}g)",
                        annotation_position="top right",
                        annotation_font_color="#B45309",
                    )
                    fig.update_layout(
                        xaxis_type="category",
                        plot_bgcolor="rgba(0,0,0,0)",
                        paper_bgcolor="rgba(0,0,0,0)",
                        font=dict(family="Plus Jakarta Sans, sans-serif", color="#11181C"),
                        title_font=dict(size=16, color="#11181C"),
                        yaxis=dict(
                            gridcolor="#E6ECE7",
                            zerolinecolor="#DCE3DD",
                            range=[0, max(float(weekly_df["Total_Sugar"].max()), float(sugar_goal)) * 1.2],
                        ),
                        xaxis=dict(showgrid=False),
                        margin=dict(l=20, r=20, t=48, b=24),
                        height=340,
                    )
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.markdown(
                        """
                        <div class="fg-empty-state">
                            <p class="fg-empty-title">No trend data yet</p>
                            <p class="fg-empty-body">Log your first meal to start tracking daily sugar intake against your goal.</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                all_logs = get_all_logs(st.session_state.username)
                if len(all_logs) > 0:
                    csv_data = convert_logs_to_csv(all_logs)
                    st.download_button(
                        label="Export Health Report (CSV)",
                        data=csv_data,
                        file_name="my_health_report.csv",
                        mime="text/csv",
                        icon=":material/download:",
                        type="primary",
                        use_container_width=True,
                    )

    with main_tab2:
        # --- Emergency Medical Chef Card (Hero Print-Ready Design) ---
        if all_tracked_allergies:
            allergen_pills = "".join(
                f'<span class="fg-allergen-pill">{html.escape(item)}</span>'
                for item in all_tracked_allergies
            )
        else:
            allergen_pills = '<span class="fg-allergen-none">No allergens selected — open Safety Profile in the sidebar to add yours.</span>'

        travel_note_html = (
            f'<div style="margin-top:0.85rem;font-size:0.85rem;color:#526067;"><strong>Travel translation active:</strong> {html.escape(travel_language)}</div>'
            if travel_mode
            else ""
        )

        st.markdown(
            f'<div class="fg-chef-card">'
            f'<div class="fg-chef-banner">'
            f'<div class="fg-chef-banner-title">ALLERGY ALERT — ATTENTION CHEF</div>'
            f'<span class="fg-chef-banner-badge">Severe Medical Allergy</span>'
            f'</div>'
            f'<div class="fg-chef-body">'
            f'<div class="fg-chef-meta-row">'
            f'<div>'
            f'<div class="fg-chef-field-label">Guest name</div>'
            f'<p class="fg-chef-guest-name">{safe_display_name}</p>'
            f'</div>'
            f'<div>'
            f'<div class="fg-chef-field-label">Life-threatening allergies</div>'
            f'<div class="fg-allergen-list">{allergen_pills}</div>'
            f'</div>'
            f'</div>'
            f'<div class="fg-chef-protocol">'
            f'Please use clean utensils, separate prep surfaces, and fresh gloves to prevent any cross-contamination with the ingredients listed above.'
            f'</div>'
            f'{travel_note_html}'
            f'</div>'
            f'</div>'
            f'<p class="fg-chef-tip">Tip: Take a screenshot of this card on your phone to show your server or kitchen staff.</p>',
            unsafe_allow_html=True,
        )

    with main_tab3:
        archetype_options = [
            "Custom (Use Chat)",
            "Soccer Player (Endurance & Agility)",
            "Basketball Player (Explosive Power & Strength)",
            "Bodybuilder (Muscle Hypertrophy)",
            "Distance Runner (Stamina)",
            "Weight Loss Focus",
            "Volleyball Player (Vertical Leap, Strength & Agility)",
        ]

        current_profile = st.session_state.get("fitness_profile", "Custom (Use Chat)")
        default_idx = (
            archetype_options.index(current_profile)
            if current_profile in archetype_options
            else 0
        )

        with st.container(border=True):
            st.markdown("#### :material/fitness_center: Athletic Profile & Training Plan")
            selected_archetype = st.selectbox(
                "Select Athletic Archetype / Goal",
                archetype_options,
                index=default_idx,
            )

            # Sync and initialization logic when changing the dropdown selection
            if selected_archetype != current_profile:
                if selected_archetype != "Custom (Use Chat)":
                    st.session_state.fitness_profile = selected_archetype
                    update_fitness_profile(st.session_state.username, selected_archetype)
                    with st.spinner("Designing your personalized program..."):
                        st.session_state.coach_intro_plan = generate_coach_intro(
                            selected_archetype, display_name, user_age, user_weight
                        )
                    st.session_state.chat_history = []
                    st.rerun()
                elif current_profile in archetype_options and current_profile != "Custom (Use Chat)":
                    st.session_state.fitness_profile = "Custom (Use Chat)"
                    update_fitness_profile(st.session_state.username, "Custom (Use Chat)")
                    st.session_state.coach_intro_plan = ""
                    st.session_state.chat_history = []
                    st.rerun()

            if selected_archetype != "Custom (Use Chat)" and not st.session_state.get(
                "coach_intro_plan"
            ):
                with st.spinner("Designing your personalized program..."):
                    st.session_state.coach_intro_plan = generate_coach_intro(
                        selected_archetype, display_name, user_age, user_weight
                    )
                st.rerun()

            if current_profile not in archetype_options:
                st.info(
                    f"Active custom goal: {current_profile}",
                    icon=":material/ads_click:",
                )

            if st.session_state.get("coach_intro_plan"):
                st.markdown("##### :material/assignment: Core Program Overview")
                st.markdown(st.session_state.coach_intro_plan)

        st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("#### :material/forum: Chat with AI Coach")

            if not st.session_state.chat_history:
                st.markdown(
                    """
                    <div class="fg-empty-state" style="margin-bottom: 0.9rem;">
                        <p class="fg-empty-title">Ask for custom workouts, recovery tweaks, or game-day fuel</p>
                        <p class="fg-empty-body">Try one of the starter prompts below or type your own question. Any goal shifts are saved automatically and synced with your Food Scanner.</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                q1, q2, q3 = st.columns(3)
                with q1:
                    if st.button("Adjust routine for a sore knee", use_container_width=True):
                        handle_coach_message(
                            "Adjust my current training routine for a sore knee while keeping me athletic.",
                            display_name,
                            user_age,
                            user_weight,
                            current_profile,
                        )
                with q2:
                    if st.button("Best post-practice snack", use_container_width=True):
                        handle_coach_message(
                            "Recommend a safe, allergy-friendly post-practice snack that fits my sugar budget and fitness goal.",
                            display_name,
                            user_age,
                            user_weight,
                            current_profile,
                        )
                with q3:
                    if st.button("15-min pre-game warm-up", use_container_width=True):
                        handle_coach_message(
                            "Build a 15-minute dynamic pre-game warm-up tailored to my athletic profile.",
                            display_name,
                            user_age,
                            user_weight,
                            current_profile,
                        )
            else:
                for msg in st.session_state.chat_history:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])

            user_msg = st.chat_input(
                "Ask your coach to adjust your plan, suggest meals, or handle an injury..."
            )
            if user_msg:
                handle_coach_message(
                    user_msg, display_name, user_age, user_weight, current_profile
                )

    # --- Compact Footer Health Tip ---
    tip = generate_health_tip(display_name, user_age, user_weight, total_sugar, sugar_goal)
    st.markdown(
        f"""
        <div class="fg-tip-banner">
            <div class="fg-tip-label">Daily Health Tip</div>
            <p class="fg-tip-text">{html.escape(tip)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
