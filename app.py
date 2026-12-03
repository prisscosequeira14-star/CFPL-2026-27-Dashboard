import calendar
from io import BytesIO
from datetime import timedelta
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st

# ============================================================
# CFPL 2026/27 CONFIGURATION
# ============================================================

LEAGUE_ID = 402686
LEAGUE_NAME = "CHINCHINIM FPL 26/27 by ABSgym"
FPL_API = "https://fantasy.premierleague.com/api"
TIMEOUT = 30

st.set_page_config(
    page_title="CFPL 2026/27",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ============================================================
# DESIGN / HEADER FIX
# ============================================================

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.5rem !important;
            padding-bottom: 3rem;
            max-width: 1450px;
        }

        header[data-testid="stHeader"] {
            background: transparent;
        }

        .cfpl-header {
            width: 100%;
            padding: 22px 25px;
            border-radius: 16px;
            background: linear-gradient(135deg, #111827, #1f2937);
            color: white;
            margin-bottom: 22px;
            box-sizing: border-box;
        }

        .cfpl-title {
            font-size: 34px;
            font-weight: 800;
            line-height: 1.2;
            margin: 0;
        }

        .cfpl-subtitle {
            font-size: 16px;
            margin-top: 8px;
            opacity: 0.88;
        }

        .winner-card {
            padding: 24px;
            border-radius: 16px;
            border: 1px solid #e5e7eb;
            background: #fafafa;
            margin: 12px 0 20px 0;
        }

        .winner-label {
            font-size: 14px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 1px;
        }

        .winner-name {
            font-size: 30px;
            font-weight: 800;
            margin-top: 6px;
        }

        .winner-team {
            font-size: 18px;
            margin-top: 4px;
        }

        @media (max-width: 700px) {
            .block-container {
                padding-top: 1rem !important;
                padding-left: 0.8rem !important;
                padding-right: 0.8rem !important;
            }

            .cfpl-header {
                padding: 18px;
            }

            .cfpl-title {
                font-size: 25px;
            }

            .cfpl-subtitle {
                font-size: 14px;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="cfpl-header">
        <div class="cfpl-title">{LEAGUE_NAME}</div>
        <div class="cfpl-subtitle">
            Automatic league standings &bull; Gameweek scores &bull;
            Manager of the Month &bull; Hall of Fame
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# API FUNCTIONS
# ============================================================

def get_json(url):
    response = requests.get(
        url,
        timeout=TIMEOUT,
        headers={"User-Agent": "Mozilla/5.0 CFPL-Dashboard"},
    )
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=300, show_spinner=False)
def get_bootstrap():
    return get_json(f"{FPL_API}/bootstrap-static/")


@st.cache_data(ttl=300, show_spinner=False)
def get_all_league_entries():
    all_results = []
    page = 1
    league_info = {}

    while True:
        data = get_json(
            f"{FPL_API}/leagues-classic/{LEAGUE_ID}/standings/?page_standings={page}"
        )

        if page == 1:
            league_info = data.get("league", {})

        standings = data.get("standings", {})
        all_results.extend(standings.get("results", []))

        if not standings.get("has_next", False):
            break

        page += 1

    return league_info, all_results


@st.cache_data(ttl=300, show_spinner=False)
def get_manager_history(entry_id):
    return get_json(f"{FPL_API}/entry/{entry_id}/history/")


def latest_finished_gameweek(events):
    finished = [
        event["id"]
        for event in events
        if event.get("finished") is True
        or event.get("data_checked") is True
    ]

    return max(finished) if finished else 0


def event_month(event):
    deadline = event.get("deadline_time")

    if not deadline:
        return None, None

    dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    return dt.year, dt.month


def gameweek_name(gw):
    return f"GW{gw}"


# ============================================================
# LOAD DATA
# ============================================================

try:
    bootstrap = get_bootstrap()
    events = bootstrap.get("events", [])

    league_info, entries = get_all_league_entries()

except Exception as error:
    st.error(
        "The FPL website could not be reached at the moment. "
        "Please try Refresh again shortly."
    )
    st.exception(error)
    st.stop()


latest_gw = latest_finished_gameweek(events)
current_gw = max([e["id"] for e in events if e.get("is_current")], default=latest_gw)
display_gw = max(latest_gw, current_gw)

if latest_gw == 0:
    st.warning("No completed FPL gameweek has been detected yet.")


# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:
    st.header("CFPL Controls")
    st.write(f"League ID: {LEAGUE_ID}")

    deduct_hits = st.toggle(
        "Deduct transfer hits",
        value=True,
        help=(
            "When ON, paid transfer points are deducted from each "
            "manager's Gameweek and Manager-of-the-Month score."
        ),
    )

    if st.button("Refresh FPL data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.divider()
    st.caption("Data source: Fantasy Premier League public endpoints.")
    st.caption("Data is cached for 5 minutes to avoid excessive API requests.")


# ============================================================
# CURRENT STANDINGS
# ============================================================

standings_rows = []

for item in entries:
    standings_rows.append(
        {
            "Rank": item.get("rank"),
            "Team": item.get("entry_name", ""),
            "Manager": item.get("player_name", ""),
            "Points": item.get("total", 0),
            "Entry ID": item.get("entry"),
        }
    )

standings_df = pd.DataFrame(standings_rows)

if not standings_df.empty:
    standings_df["Points"] = pd.to_numeric(
        standings_df["Points"], errors="coerce"
    ).fillna(0).astype(int)

    standings_df = standings_df.sort_values(
        ["Points", "Rank"],
        ascending=[False, True],
    ).reset_index(drop=True)

    standings_df["Rank"] = range(1, len(standings_df) + 1)


# ============================================================
# TOP SUMMARY
# ============================================================

if not standings_df.empty:
    leader = standings_df.iloc[0]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Managers", len(standings_df))
    c2.metric(
        "Latest Gameweek",
       gameweek_name(display_gw) if display_gw else "-",
    )
    c3.metric("League leader", leader["Team"])
    c4.metric("Leader points", int(leader["Points"]))


# ============================================================
# BUILD MANAGER GAMEWEEK HISTORY
# ============================================================

@st.cache_data(ttl=300, show_spinner=False)
def build_histories(entry_ids):
    output = {}

    for entry_id in entry_ids:
        try:
            history = get_manager_history(int(entry_id))
            output[int(entry_id)] = history.get("current", [])
        except Exception:
            output[int(entry_id)] = []

    return output


entry_ids = (
    standings_df["Entry ID"].dropna().astype(int).tolist()
    if not standings_df.empty
    else []
)

with st.spinner("Loading CFPL manager scores..."):
    histories = build_histories(entry_ids)


# ============================================================
# SCORE HELPERS
# ============================================================

manager_lookup = {}

for _, row in standings_df.iterrows():
    manager_lookup[int(row["Entry ID"])] = {
        "Team": row["Team"],
        "Manager": row["Manager"],
    }


def manager_gw_score(history_row, deduct_transfer_hits=True):
    points = int(history_row.get("points", 0) or 0)
    hit = int(history_row.get("event_transfers_cost", 0) or 0)

    if deduct_transfer_hits:
        return points - hit

    return points


def gameweek_table(gw_number):
    rows = []

    for entry_id, history in histories.items():
        gw_row = next(
            (
                h for h in history
                if int(h.get("event", 0)) == int(gw_number)
            ),
            None,
        )

        if gw_row is None:
            continue

        info = manager_lookup.get(entry_id, {})

        rows.append(
            {
                "Team": info.get("Team", ""),
                "Manager": info.get("Manager", ""),
                "GW Points": manager_gw_score(
                    gw_row,
                    deduct_transfer_hits=deduct_hits,
                ),
                "Raw Points": int(gw_row.get("points", 0) or 0),
                "Transfer Hit": int(
                    gw_row.get("event_transfers_cost", 0) or 0
                ),
            }
        )

    df = pd.DataFrame(rows)

    if not df.empty:
        df = df.sort_values(
            ["GW Points", "Raw Points"],
            ascending=[False, False],
        ).reset_index(drop=True)

        df.insert(0, "Rank", range(1, len(df) + 1))

    return df


# ============================================================
# MONTH FUNCTIONS
# ============================================================

finished_events = [
    event
    for event in events
    if event.get("finished") is True
]


def available_months():
    months = {}

    # Build month groups from all gameweeks that have started,
    # including the current/latest gameweek.
    for event in events:
        gw = int(event.get("id", 0))

        if gw > latest_gw:
            continue

        year, month = event_month(event)

        if year and month:
            key = (year, month)

            if key not in months:
                months[key] = []

            months[key].append(gw)

    return months

month_map = available_months()


def month_label(key):
    year, month = key
    return f"{calendar.month_name[month]} {year}"


def monthly_table(month_key):
    gw_numbers = month_map.get(month_key, [])
    rows = []

    for entry_id, history in histories.items():
        total = 0
        played = 0

        for gw in gw_numbers:
            gw_row = next(
                (
                    h for h in history
                    if int(h.get("event", 0)) == int(gw)
                ),
                None,
            )

            if gw_row is not None:
                total += manager_gw_score(
                    gw_row,
                    deduct_transfer_hits=deduct_hits,
                )
                played += 1

        if played > 0:
            info = manager_lookup.get(entry_id, {})

            rows.append(
                {"Entry": entry_id,
                    "Team": info.get("Team", ""),
                    "Manager": info.get("Manager", ""),
                    "Month Points": total,
                    "Gameweeks": played,
                }
            )

    df = pd.DataFrame(rows)

    if not df.empty:
        df = df.sort_values(
            ["Month Points", "Team"],
            ascending=[False, True],
        ).reset_index(drop=True)

        df.insert(0, "Rank", range(1, len(df) + 1))

    return df


# ============================================================
# TABS
# ============================================================

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "Standings",
        "Gameweek",
        "Manager of the Month",
        "Hall of Fame",
        "Warrior Fc - Top 10 Tracker",
    ]
)


# ============================================================
# TAB 1 - STANDINGS
# ============================================================

with tab1:
    st.subheader("Current League Standings")

    display_standings = standings_df[
        ["Rank", "Team", "Manager", "Points"]
    ].copy()

    st.dataframe(
        display_standings,
        hide_index=True,
        use_container_width=True,
        height=650,
    )


# ============================================================
# TAB 2 - GAMEWEEK
# ============================================================

with tab2:
    st.subheader("Gameweek Results")

        # LIVE CURRENT GAMEWEEK
    if current_gw > latest_gw:
        st.markdown(f"### 🔴 LIVE {gameweek_name(current_gw)} Standings")
        st.caption(
            "Live scores are provisional and may change until the gameweek is completed."
        )

        live_gw_df = gameweek_table(current_gw)

        if not live_gw_df.empty:
            st.dataframe(
                live_gw_df,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info(
                f"{gameweek_name(current_gw)} scores are not available yet."
            )

        st.divider()

    completed_gws = sorted(
        [event["id"] for event in finished_events],
        reverse=True,
    )

    if completed_gws:
        selected_gw = st.selectbox(
            "Select completed Gameweek",
            completed_gws,
            index=0,
            format_func=lambda x: gameweek_name(x),
        )

        gw_df = gameweek_table(selected_gw)

        st.markdown(f"### {gameweek_name(selected_gw)} Ranking")

        if gw_df.empty:
            st.info(
                "No manager history is available for this Gameweek yet. "
                "Try Refresh FPL data shortly."
            )
        else:
            show_columns = [
                "Rank",
                "Team",
                "Manager",
                "GW Points",
            ]

            if deduct_hits:
                show_columns.append("Transfer Hit")

            st.dataframe(
                gw_df[show_columns],
                hide_index=True,
                use_container_width=True,
                height=650,
            )

            winner = gw_df.iloc[0]

            st.success(
                f"{gameweek_name(selected_gw)} leader: "
                f"{winner['Manager']} - {winner['Team']} "
                f"with {int(winner['GW Points'])} points."
            )

    else:
        st.info("There are no completed Gameweeks yet.")


# ============================================================
# TAB 3 - MANAGER OF THE MONTH
# ============================================================

with tab3:
    st.subheader("Manager of the Month")

    sorted_months = sorted(month_map.keys(), reverse=True)

    if sorted_months:
        selected_month = st.selectbox(
            "Select month",
            sorted_months,
            index=0,
            format_func=month_label,
            key="motm_month",
        )

        motm_df = monthly_table(selected_month)

        month_gws = month_map[selected_month]

        st.caption(
            "Gameweeks counted: "
            + ", ".join(gameweek_name(gw) for gw in month_gws)
        )

        if not motm_df.empty:
            winner = motm_df.iloc[0]

            st.markdown(
                f"""
                <div class="winner-card">
                    <div class="winner-label">
                        Manager of the Month - {month_label(selected_month)}
                    </div>
                    <div class="winner-name">
                        {winner["Manager"]}
                    </div>
                    <div class="winner-team">
                        {winner["Team"]} &mdash;
                        {int(winner["Month Points"])} points
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.dataframe(
                motm_df[
                    [
                        "Rank",
                        "Team",
                        "Manager",
                        "Month Points",
                        "Gameweeks",
                    ]
                ],
                hide_index=True,
                use_container_width=True,
                height=650,
            )

        else:
            st.info("No monthly results are available.")

    else:
        st.info("No completed monthly results are available yet.")


# ============================================================
# TAB 4 - HALL OF FAME
# ============================================================

with tab4:
    st.subheader("Manager of the Month Hall of Fame")

    hall_rows = []

    # Find the month containing the latest/current gameweek
    current_month_key = None

    for month_key, month_gws in month_map.items():
        if latest_gw in month_gws:
            current_month_key = month_key
            break

    # -----------------------------
    # COMPLETED MONTHS - HALL OF FAME
    # -----------------------------
    for month_key in sorted(month_map.keys()):

        # Do not put the current month into Hall of Fame yet
        if month_key == current_month_key:
            continue

        df = monthly_table(month_key)

        if not df.empty:
            winner = df.iloc[0]

            hall_rows.append(
                {
                    "Month": month_label(month_key),
                    "Manager": winner["Manager"],
                    "Team": winner["Team"],
                    "Points": int(winner["Month Points"]),
                    "Gameweeks": ", ".join(
                        gameweek_name(gw)
                        for gw in month_map[month_key]
                    ),
                }
            )

    if hall_rows:
        hall_df = pd.DataFrame(hall_rows)

        st.dataframe(
            hall_df,
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info("No completed monthly winners yet.")

    # -----------------------------
    # CURRENT MONTH - LIVE TOP 3
    # -----------------------------
    if current_month_key is not None:

        st.divider()

        st.subheader(
            f"{month_label(current_month_key)} — LIVE Manager of the Month Race"
        )

        current_df = monthly_table(current_month_key)

        if not current_df.empty:

            # Get all Gameweeks belonging to the current month
            current_gws = month_map.get(current_month_key, [])

            # Build GW-by-GW columns for every manager
            live_rows = []

            for _, manager_row in current_df.iterrows():

                entry_id = manager_row["Entry"]
                history = histories.get(entry_id, [])

                row = {
                    "Manager": manager_row["Manager"],
                    "Team": manager_row["Team"],
                }

                total_points = 0

                for gw in current_gws:
                    gw_row = next(
                        (
                            h for h in history
                            if int(h.get("event", 0)) == int(gw)
                        ),
                        None,
                    )

                    gw_points = (
                        int(gw_row.get("points", 0))
                        if gw_row
                        else 0
                    )

                    row[f"GW{gw}"] = gw_points
                    total_points += gw_points

                row["Total Points"] = total_points
                live_rows.append(row)

            live_df = pd.DataFrame(live_rows)

            # Rank managers by total September points
            live_df = live_df.sort_values(
                "Total Points",
                ascending=False
            ).reset_index(drop=True)

            # Keep Top 3
            live_top3 = live_df.head(3).copy()

            positions = ["1st", "2nd", "3rd"]
            live_top3.insert(
                0,
                "Position",
                positions[:len(live_top3)]
            )

            # Arrange columns
            gw_columns = [f"GW{gw}" for gw in current_gws]

            live_top3 = live_top3[
                ["Position", "Manager", "Team"]
                + gw_columns
                + ["Total Points"]
            ]

            st.dataframe(
                live_top3,
                hide_index=True,
                use_container_width=True,
            )

            st.caption(
                "Live standings — Gameweek scores are added automatically "
                "and Total Points determines the Manager of the Month ranking."
            )

        else:
            st.info("Current month standings are not available yet.")        
         



# ============================================================
# TAB 5 - WARRIOR FC TOP 10 TRACKER
# ============================================================

@st.cache_data(ttl=300, show_spinner=False)
def get_entry_picks(entry_id, gw):
    return get_json(f"{FPL_API}/entry/{int(entry_id)}/event/{int(gw)}/picks/")


def safe_player_name(player):
    return player.get("web_name") or player.get("second_name") or str(player.get("id"))


with tab5:
    st.subheader("Warrior Fc - Road to Top 10")
    st.caption("League comparisons use public FPL data. Rival selections are available only after the relevant gameweek deadline.")
    if standings_df.empty:
        st.info("No league standings are available yet.")
    else:
        team_options = standings_df[["Entry ID", "Team", "Manager"]].dropna(subset=["Entry ID"]).copy()
        team_options["Entry ID"] = team_options["Entry ID"].astype(int)
        options = team_options["Entry ID"].tolist()
        default_candidates = team_options[team_options["Team"].str.casefold() == "warrior fc"]
        default_entry = int(default_candidates.iloc[0]["Entry ID"]) if not default_candidates.empty else options[0]
        chosen_id = st.selectbox(
            "Your FPL team", options,
            index=options.index(default_entry),
            format_func=lambda entry_id: next(
                (f"{r['Team']} — {r['Manager']} (ID {entry_id})" for _, r in team_options.iterrows() if int(r["Entry ID"]) == entry_id),
                str(entry_id),
            ),
            key="tracker_team",
        )
        user_row = standings_df[standings_df["Entry ID"] == chosen_id].iloc[0]
        target_row = standings_df.iloc[min(9, len(standings_df) - 1)]
        gap = max(0, int(target_row["Points"]) - int(user_row["Points"]))
        a, b, c, d = st.columns(4)
        a.metric("Your rank", int(user_row["Rank"]))
        b.metric("Your points", int(user_row["Points"]))
        c.metric("10th-place points" if len(standings_df) >= 10 else "Last available rank points", int(target_row["Points"]))
        d.metric("Points behind target", gap)
        st.caption("A points tie may not move you ahead because FPL uses tie-break rules. Rivals also keep scoring.")
        st.markdown("#### Top 10 comparison")
        rivals = standings_df.head(10).copy()
        rivals["Points ahead of you"] = rivals["Points"] - int(user_row["Points"])
        st.dataframe(rivals[["Rank", "Team", "Manager", "Points", "Points ahead of you"]], hide_index=True, use_container_width=True)

        if latest_gw < 1:
            st.info("Rival squad comparisons will appear after the first completed gameweek.")
        else:
            completed = sorted([int(e["id"]) for e in events if e.get("finished")], reverse=True)
            gw_to_check = st.selectbox("Completed gameweek for squad comparison", completed, key="tracker_gw") if completed else latest_gw
            st.caption(f"GW{gw_to_check} selections are historical snapshots, not necessarily the teams managers will field next week.")
            player_info = {int(p["id"]): p for p in bootstrap.get("elements", [])}
            compare_ids = list(dict.fromkeys([chosen_id] + rivals["Entry ID"].astype(int).tolist()))
            picks_by_entry = {}
            failures = []
            with st.spinner("Loading manager squads and captain selections..."):
                for entry_id in compare_ids:
                    try:
                        picks_by_entry[entry_id] = get_entry_picks(entry_id, gw_to_check)
                    except Exception as exc:
                        failures.append(entry_id)
            if failures:
                st.warning(f"Could not retrieve {len(failures)} manager squad(s). Ownership figures below use only successfully loaded rivals.")
            own = picks_by_entry.get(chosen_id)
            loaded_rivals = [(int(row["Entry ID"]), row["Team"]) for _, row in rivals.iterrows() if int(row["Entry ID"]) in picks_by_entry]
            if not own:
                st.info("Your squad could not be loaded. Try refreshing the app or select your correct FPL team.")
            elif not loaded_rivals:
                st.info("No rival squad data could be loaded.")
            else:
                my_ids = {int(p["element"]) for p in own.get("picks", [])}
                ownership = {}
                for rival_id, _ in loaded_rivals:
                    for pick in picks_by_entry[rival_id].get("picks", []):
                        pid = int(pick["element"])
                        ownership[pid] = ownership.get(pid, 0) + 1
                denominator = len(loaded_rivals)
                ownership_rows = []
                for pid, count in ownership.items():
                    player = player_info.get(pid, {})
                    ownership_rows.append({
                        "Player": safe_player_name(player),
                        "Top 10 owners": count,
                        "Ownership %": round(100 * count / denominator, 1),
                        "In your squad": "Yes" if pid in my_ids else "No",
                    })
                own_df = pd.DataFrame(ownership_rows).sort_values(["Top 10 owners", "Player"], ascending=[False, True])
                st.markdown("#### Most-owned players among top 10")
                st.dataframe(own_df.head(25), hide_index=True, use_container_width=True)
                st.markdown("#### Potential differentials in your squad")
                diff_rows = []
                for pid in my_ids:
                    player = player_info.get(pid, {})
                    diff_rows.append({
                        "Player": safe_player_name(player),
                        "Top 10 owners": ownership.get(pid, 0),
                        "Ownership %": round(100 * ownership.get(pid, 0) / denominator, 1),
                    })
                st.dataframe(pd.DataFrame(diff_rows).sort_values(["Top 10 owners", "Player"]), hide_index=True, use_container_width=True)
                st.caption("Low ownership is not proof a player will score more. Check form, fixtures, minutes, injuries and price before transferring.")

                st.markdown("#### Captains and chips")
                captain_rows = []
                for rival_id, team_name in loaded_rivals:
                    snapshot = picks_by_entry[rival_id]
                    captain = next((p for p in snapshot.get("picks", []) if p.get("is_captain")), None)
                    vice = next((p for p in snapshot.get("picks", []) if p.get("is_vice_captain")), None)
                    captain_rows.append({
                        "Team": team_name,
                        "Captain": safe_player_name(player_info.get(int(captain["element"]), {})) if captain else "Unknown",
                        "Vice-captain": safe_player_name(player_info.get(int(vice["element"]), {})) if vice else "Unknown",
                        "Chip used this GW": snapshot.get("active_chip") or "None",
                    })
                st.dataframe(pd.DataFrame(captain_rows), hide_index=True, use_container_width=True)
                chip_rows = []
                for rival_id, team_name in loaded_rivals:
                    hist = histories.get(rival_id, [])
                    # Chip history is a separate field in /entry/{id}/history/, not in 'current'.
                    try:
                        full_hist = get_manager_history(rival_id)
                        chips = full_hist.get("chips", [])
                        chip_rows.append({"Team": team_name, "Chips used": ", ".join(f"{x.get('name')} (GW{x.get('event')})" for x in chips) or "None recorded"})
                    except Exception:
                        chip_rows.append({"Team": team_name, "Chips used": "Unavailable"})
                st.markdown("#### Rival chip history")
                st.dataframe(pd.DataFrame(chip_rows), hide_index=True, use_container_width=True)
                # Download a weekly snapshot without additional API calls.
                st.divider()
                st.subheader("Download Weekly FPL Analysis")
                next_event = next((e for e in events if e.get("is_next")), {})
                deadline = next_event.get("deadline_time")
                deadline_ist = (datetime.fromisoformat(deadline.replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %I:%M %p IST") if deadline else "Unavailable")
                teams = {t["id"]: t.get("short_name", "") for t in bootstrap.get("teams", [])}
                positions = {t["id"]: t.get("singular_name_short", "") for t in bootstrap.get("element_types", [])}
                squad_rows = []
                for pick in own.get("picks", []):
                    pid = int(pick["element"])
                    player = player_info.get(pid, {})
                    squad_rows.append({"Player ID": pid, "Player": safe_player_name(player), "Club": teams.get(player.get("team"), ""), "Position": positions.get(player.get("element_type"), ""), "Selection order": pick.get("position"), "Multiplier": pick.get("multiplier"), "Captain": pick.get("is_captain"), "Vice captain": pick.get("is_vice_captain"), "Current market price (£m)": player["now_cost"]/10 if player.get("now_cost") is not None else None, "Form": player.get("form"), "Total points": player.get("total_points"), "Minutes": player.get("minutes"), "Status": player.get("status"), "News": player.get("news"), "Rival owners": ownership.get(pid, 0)})
                summary = pd.DataFrame([{"Team": user_row["Team"], "Entry ID": chosen_id, "Rank": int(user_row["Rank"]), "Points": int(user_row["Points"]), "Target rank": min(10, len(standings_df)), "Target points": int(target_row["Points"]), "Gap": gap, "Squad snapshot GW": gw_to_check, "Rivals loaded": denominator, "Next GW": next_event.get("id"), "Deadline IST": deadline_ist, "Exported UTC": datetime.now(timezone.utc).isoformat(), "Limitations": "Historical picks; market prices are not selling prices. Current bank, free transfers and unpublished picks are not verified."}])
                all_players = pd.DataFrame([{"Player ID": pid, "Player": safe_player_name(p), "Club": teams.get(p.get("team"), ""), "Position": positions.get(p.get("element_type"), ""), "Market price (£m)": p["now_cost"]/10 if p.get("now_cost") is not None else None, "Form": p.get("form"), "Total points": p.get("total_points"), "Minutes": p.get("minutes"), "Status": p.get("status"), "News": p.get("news"), "Rival owners": ownership.get(pid, 0)} for pid,p in player_info.items()])
                rival_squads = pd.DataFrame([{"Team": name, "Player ID": pick["element"], "Player": safe_player_name(player_info.get(int(pick["element"]), {})), "Selection order": pick.get("position"), "Multiplier": pick.get("multiplier"), "Captain": pick.get("is_captain")} for rid,name in loaded_rivals for pick in picks_by_entry[rid].get("picks", [])])
                sheets = {"Summary": summary, "Top 10": rivals, "Your squad": pd.DataFrame(squad_rows), "Ownership": own_df, "Differentials": pd.DataFrame(diff_rows), "Captains": pd.DataFrame(captain_rows), "Chip history": pd.DataFrame(chip_rows), "Rival squads": rival_squads, "Player market": all_players}
                try:
                    fixtures = get_json(f"{FPL_API}/fixtures/") if st.checkbox("Include upcoming fixtures in report", value=False, key="export_fixtures") else []
                    if fixtures:
                        sheets["Upcoming fixtures"] = pd.DataFrame([{"GW": f.get("event"), "Home": teams.get(f.get("team_h")), "Away": teams.get(f.get("team_a")), "Kickoff UTC": f.get("kickoff_time"), "Home difficulty": f.get("team_h_difficulty"), "Away difficulty": f.get("team_a_difficulty")} for f in fixtures if not f.get("finished")])
                except Exception:
                    st.warning("Fixtures unavailable; other report data is still available.")
                try:
                    output = BytesIO()
                    with pd.ExcelWriter(output, engine="openpyxl") as writer:
                        for sheet_name, frame in sheets.items():
                            frame.to_excel(writer, sheet_name=sheet_name, index=False)
                            ws = writer.sheets[sheet_name]
                            ws.freeze_panes = "A2"
                            ws.auto_filter.ref = ws.dimensions
                            from openpyxl.styles import Font, PatternFill
                            for cell in ws[1]:
                                cell.font = Font(bold=True, color="FFFFFF")
                                cell.fill = PatternFill("solid", fgColor="37003C")
                            for column in ws.columns:
                                ws.column_dimensions[column[0].column_letter].width = min(65, max(14, max(len(str(c.value or "")) for c in column)+2))
                    st.download_button("Download Weekly FPL Analysis (Excel)", data=output.getvalue(), file_name=f"CFPL_Weekly_Analysis_GW{gw_to_check}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="weekly_excel_download")
                except ImportError:
                    st.warning("Excel export requires openpyxl. Add openpyxl>=3.1,<4 to requirements.txt.")
                except Exception as exc:
                    st.warning(f"Excel export unavailable: {exc}")

                st.info("Transfer recommendations need current selling prices, bank balance, free transfers and injury/fixture checks. This tab does not claim that historical squad ownership predicts future points.")

# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    f"{LEAGUE_NAME} | League ID {LEAGUE_ID} | "
    "Unofficial community dashboard using Fantasy Premier League data."
)
