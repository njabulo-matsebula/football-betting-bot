import pandas as pd
import numpy as np
from scipy.stats import poisson
import streamlit as st
from datetime import datetime
import altair as alt
import json
from streamlit_lottie import st_lottie

# =============================
# PAGE CONFIG (MOBILE FRIENDLY)
# =============================
st.set_page_config(
    page_title="⚽ Football Betting Bot",
    page_icon="🎯",
    layout="centered",  # ✅ better for mobile
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
button {width: 100%;}
</style>
""", unsafe_allow_html=True)

# =============================
# LOAD LOCAL SOCCER ANIMATION
# =============================
try:
    with open("soccer.json", "r") as f:
        st_lottie(json.load(f), height=180)
except:
    st.info("⚽ Soccer animation not found (soccer.json)")

# =============================
# SYSTEM CONTROLS
# =============================
MIN_VALUE_EDGE = 0.05
MAX_STAKE_PCT = 0.03
MAX_DRAWDOWN_PCT = 0.25

# =============================
# SIDEBAR (MOBILE SAFE)
# =============================
with st.sidebar:
    st.header("⚙️ Risk Controls")
    MIN_VALUE_EDGE = st.slider("Min Value Edge", 0.0, 0.2, MIN_VALUE_EDGE, 0.01)
    MAX_STAKE_PCT = st.slider("Max Stake %", 0.0, 0.1, MAX_STAKE_PCT, 0.01)
    MAX_DRAWDOWN_PCT = st.slider("Max Drawdown %", 0.0, 0.5, MAX_DRAWDOWN_PCT, 0.01)

# =============================
# PROBABILITY ENGINE
# =============================
def poisson_prob(lmbda, k):
    return poisson.pmf(k, lmbda)

def calculate_1X2(home_avg, away_avg):
    home = draw = away = 0
    for h in range(6):
        for a in range(6):
            p = poisson_prob(home_avg, h) * poisson_prob(away_avg, a)
            if h > a:
                home += p
            elif h == a:
                draw += p
            else:
                away += p
    return home, draw, away

def value(prob, odds):
    return prob * odds - 1

def decide(values):
    best_market = max(values, key=values.get)
    best_value = values[best_market]

    if best_value >= 0.15:
        return best_market, 0.03, "🔥 HIGH"
    elif best_value >= 0.10:
        return best_market, 0.02, "⚡ MEDIUM"
    elif best_value >= MIN_VALUE_EDGE:
        return best_market, 0.01, "✨ LOW"
    else:
        return "NONE", 0.0, "❌ SKIP"

# =============================
# HEADER
# =============================
st.title("🎯 Football Betting Bot – v1.3")

starting_bankroll = st.number_input("💰 Starting Bankroll", value=10000.0)
bankroll = st.number_input("🏦 Current Bankroll", value=10000.0)

drawdown = (starting_bankroll - bankroll) / starting_bankroll if starting_bankroll else 0
if drawdown >= MAX_DRAWDOWN_PCT:
    st.error("🚨 MAX DRAWDOWN HIT – BETTING HALTED")
    st.stop()

# =============================
# SAMPLE CSV DOWNLOAD
# =============================
sample_csv = """HomeTeam,AwayTeam,HomeGoalsAvg,AwayGoalsAvg,OddsHome,OddsDraw,OddsAway,OddsOver25,OddsBTTS
PSG,Lille,2.5,1.2,1.28,5.00,7.20,1.30,1.80
Monaco,Lorient,1.8,1.3,1.50,3.80,5.00,1.95,1.70
"""
st.download_button("📥 Download Sample CSV", sample_csv, "sample_matches.csv")

# =============================
# INLINE MATCH ENTRY
# =============================
st.subheader("📝 Add Match")

if "matches" not in st.session_state:
    st.session_state.matches = []

with st.form("add_match"):
    h = st.text_input("Home Team")
    a = st.text_input("Away Team")
    hg = st.number_input("Home Avg Goals", value=1.5)
    ag = st.number_input("Away Avg Goals", value=1.2)
    oh = st.number_input("Odds Home", value=1.5)
    od = st.number_input("Odds Draw", value=3.8)
    oa = st.number_input("Odds Away", value=5.0)
    o25 = st.number_input("Odds Over 2.5", value=1.95)
    btts = st.number_input("Odds BTTS", value=1.7)
    submit = st.form_submit_button("➕ Add")

    if submit:
        st.session_state.matches.append({
            "HomeTeam": h, "AwayTeam": a,
            "HomeGoalsAvg": hg, "AwayGoalsAvg": ag,
            "OddsHome": oh, "OddsDraw": od, "OddsAway": oa,
            "OddsOver25": o25, "OddsBTTS": btts
        })
        st.success("✅ Match added")

# =============================
# CSV UPLOAD
# =============================
uploaded = st.file_uploader("📂 Upload CSV", type="csv")

matches = pd.DataFrame(st.session_state.matches)
if uploaded:
    matches = pd.concat([matches, pd.read_csv(uploaded)], ignore_index=True)

# =============================
# BET ENGINE
# =============================
if not matches.empty:
    results = []

    for i, row in matches.iterrows():
        home_p, draw_p, away_p = calculate_1X2(row.HomeGoalsAvg, row.AwayGoalsAvg)

        values = {
            "HOME": value(home_p, row.OddsHome),
            "DRAW": value(draw_p, row.OddsDraw),
            "AWAY": value(away_p, row.OddsAway),
            "OVER 2.5": value(
                1 - sum(poisson.pmf(k, row.HomeGoalsAvg + row.AwayGoalsAvg) for k in [0,1,2]),
                row.OddsOver25
            ),
            "BTTS YES": value(
                (1 - poisson.pmf(0, row.HomeGoalsAvg)) *
                (1 - poisson.pmf(0, row.AwayGoalsAvg)),
                row.OddsBTTS
            )
        }

        best_bet, stake_pct, confidence = decide(values)
        stake = bankroll * stake_pct

        odds_map = {
            "HOME": row.OddsHome,
            "DRAW": row.OddsDraw,
            "AWAY": row.OddsAway,
            "OVER 2.5": row.OddsOver25,
            "BTTS YES": row.OddsBTTS
        }

        result = st.selectbox(
            f"{row.HomeTeam} vs {row.AwayTeam} → {best_bet}",
            ["PENDING", "WIN", "LOSS"],
            key=i
        )

        pnl = 0
        if result == "WIN":
            pnl = stake * (odds_map.get(best_bet, 1) - 1)
        elif result == "LOSS":
            pnl = -stake

        results.append({
            "Match": f"{row.HomeTeam} vs {row.AwayTeam}",
            "Bet": best_bet,
            "Stake": round(stake, 2),
            "Result": result,
            "P&L": round(pnl, 2),
            "Confidence": confidence
        })

    df = pd.DataFrame(results)
    df["Equity"] = starting_bankroll + df["P&L"].cumsum()

    st.subheader("📊 Results")
    st.dataframe(df)

    st.metric("💵 Total P&L", f"{df['P&L'].sum():.2f}")
    st.metric("📈 ROI %", f"{(df['P&L'].sum()/starting_bankroll)*100:.2f}%")

    st.subheader("📈 Equity Curve")
    st.altair_chart(
        alt.Chart(df.reset_index()).mark_line(point=True).encode(
            x="index",
            y="Equity",
            tooltip=["Match", "P&L", "Equity"]
        ),
        use_container_width=True
    )

    st.download_button("💾 Download Bet Log", df.to_csv(index=False), "bet_log_v1_3.csv")

st.markdown("⚡ **v1.3 – Mobile-Friendly & Stable**")
