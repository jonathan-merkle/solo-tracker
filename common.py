import random

import streamlit as st
from supabase import create_client


@st.cache_resource
def get_supabase():
    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"]
    )


supabase = get_supabase()


def load_games():
    response = (
        supabase
        .table("games")
        .select("*")
        .order("game_name")
        .execute()
    )
    return response.data or []


def load_plays():
    plays = []
    page_size = 1000
    offset = 0

    # Supabase caps each request (default 1000 rows), so page through all plays
    while True:
        batch = (
            supabase
            .table("plays")
            .select("game_id, play_date, result")
            .order("id")
            .range(offset, offset + page_size - 1)
            .execute()
            .data
        ) or []
        plays.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size

    return plays


@st.cache_data(ttl=60)
def load_setup_groups():
    """Returns {game_id: [group, ...]} for games that have setup picks."""
    try:
        rows = (
            supabase
            .table("setup_groups")
            .select("*")
            .order("sort_order")
            .execute()
            .data
        ) or []
    except Exception:
        return {}

    by_game = {}
    for row in rows:
        by_game.setdefault(str(row["game_id"]), []).append(row)
    return by_game


def generate_setup_picks(game, groups):
    options = (
        supabase
        .table("setup_options")
        .select("pool, name")
        .eq("game_id", game["id"])
        .execute()
        .data
    ) or []

    pools = {}
    for option in options:
        pools.setdefault(option["pool"], []).append(option["name"])

    picked_by_group = {}
    results = []
    for group in groups:
        available = list(pools.get(group["pool"], []))
        excluded = picked_by_group.get(group.get("exclude_group_id"), [])
        available = [name for name in available if name not in excluded]
        picks = random.sample(available, min(group["pick_count"], len(available)))
        picked_by_group[group["id"]] = picks
        results.append((group["label"], picks))
    return results


@st.dialog("Setup Picks")
def setup_picks_dialog(game, groups):

    state_key = f"setup_picks_{game['id']}"

    if state_key not in st.session_state:
        st.session_state[state_key] = generate_setup_picks(game, groups)

    st.subheader(game["game_name"])

    if st.button("🔄 Re-roll", key=f"reroll_{game['id']}"):
        st.session_state[state_key] = generate_setup_picks(game, groups)

    for label, picks in st.session_state[state_key]:
        st.markdown(f"**{label}**")
        if picks:
            st.markdown("\n".join(f"- {name}" for name in picks))
        else:
            st.caption("No options available")


@st.dialog("Record Play")
def record_play_dialog(game):

    with st.form(f"play_form_{game['id']}"):

        st.subheader(game["game_name"])

        play_date = st.date_input("Play Date")

        result = st.selectbox(
            "Result",
            ["Win", "Loss", "Finished"]
        )

        # Text input because mobile number keypads often lack a minus sign
        score_text = st.text_input(
            "Score",
            value="0"
        )

        play_notes = st.text_area("Notes")

        save_play = st.form_submit_button("Save Play")

        if save_play:

            try:
                score = int(score_text.strip().replace("−", "-"))
            except ValueError:
                st.error("Score must be a whole number, e.g. -5 or 42.")
                st.stop()

            supabase.table("plays").insert({
                "game_id": game["id"],
                "play_date": str(play_date),
                "result": result,
                "score": score,
                "notes": play_notes
            }).execute()

            st.success("Play recorded!")
            st.rerun()
