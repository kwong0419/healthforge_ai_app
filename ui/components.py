import copy
import html
from typing import Dict, Any, List, Tuple
import streamlit as st

from services.exercise_links import exercise_demo_url
from services.planner import HealthForgePlanner, failed_safety_audit
from ui.alerts import show_error_alert


def render_brand(app_name: str, hero: bool = False) -> None:
    """The site's name set as a logo, e.g. "HEALTHFORGE AI" with "AI" in the accent color."""
    name, _, last = app_name.rpartition(" ")
    if name and last.upper() == "AI":
        text = f'{html.escape(name)} <span class="hf-brand-ai">{html.escape(last)}</span>'
    else:
        text = html.escape(app_name)
    css_class = "hf-brand hf-brand-hero" if hero else "hf-brand"
    st.markdown(f'<div class="{css_class}">{text}</div>', unsafe_allow_html=True)


def render_header(app_name: str, tagline: str) -> None:
    render_brand(app_name, hero=True)
    st.caption(tagline)


AGE_RANGES = ["18-24", "25-34", "35-44", "45-54", "55+"]
GENDERS = ["Prefer not to say", "Female", "Male", "Non-binary", "Other"]
EXPERIENCE_LEVELS = ["Beginner", "Intermediate", "Advanced"]
GOALS = [
    "Build muscle",
    "Lose fat",
    "Improve general health",
    "Increase strength",
    "Improve endurance",
]
SESSION_LENGTHS = ["30-45 minutes", "45-60 minutes", "60-75 minutes", "75+ minutes"]
EQUIPMENT_OPTIONS = [
    "None (bodyweight only)",
    "Dumbbells",
    "Barbell",
    "Machines",
    "Resistance bands",
    "Kettlebells",
    "Cable stack",
]
DIET_PREFERENCES = [
    "No specific preference",
    "High-protein omnivore",
    "Vegetarian",
    "Vegan",
    "Pescatarian",
    "Halal",
    "Kosher",
]

# Form defaults, keyed by profile field. A loaded plan replaces these with its own
# profile (see set_profile_form_values).
PROFILE_FORM_DEFAULTS: Dict[str, Any] = {
    "name": "",
    "age_range": "25-34",
    "gender": "Prefer not to say",
    "experience_level": "Beginner",
    "primary_goal": "Build muscle",
    "secondary_goal": "None",
    "days_per_week": 4,
    "session_length": "45-60 minutes",
    "equipment": ["None (bodyweight only)"],
    "limitations": "",
    "diet_preference": "High-protein omnivore",
    "diet_restrictions": "",
    "schedule": "",
    "notes": "",
}

_SELECT_OPTIONS = {
    "age_range": AGE_RANGES,
    "gender": GENDERS,
    "experience_level": EXPERIENCE_LEVELS,
    "primary_goal": GOALS,
    "secondary_goal": ["None"] + GOALS,
    "session_length": SESSION_LENGTHS,
    "diet_preference": DIET_PREFERENCES,
}


def _form_key(field: str) -> str:
    # The version changes whenever a saved plan is loaded, so every field becomes a
    # brand-new widget that starts from the loaded value. This also discards anything
    # typed into the form but never submitted.
    return f"form_{field}_v{st.session_state.get('profile_form_version', 0)}"


def _form_values() -> Dict[str, Any]:
    return st.session_state.get("profile_form_values", PROFILE_FORM_DEFAULTS)


def set_profile_form_values(profile: Dict[str, Any]) -> None:
    """
    Prefills the profile form from a saved profile. Must run before the form
    renders. Values that no longer match the form's options fall back to defaults.
    """
    values = dict(PROFILE_FORM_DEFAULTS)
    for field in PROFILE_FORM_DEFAULTS:
        value = profile.get(field)
        if field == "secondary_goal" and not value:
            value = "None"

        if field in _SELECT_OPTIONS:
            if value not in _SELECT_OPTIONS[field]:
                continue
        elif field == "equipment":
            if not isinstance(value, list):
                continue
            value = [v for v in value if v in EQUIPMENT_OPTIONS]
        elif field == "days_per_week":
            if not isinstance(value, int) or not 2 <= value <= 7:
                continue
        elif not isinstance(value, str):
            continue

        values[field] = value

    # Values are passed to the widgets as their starting values rather than set through
    # st.session_state: Streamlit 1.40 can show text areas blank when their value is
    # changed through session state after the first load.
    st.session_state.profile_form_values = values
    st.session_state.profile_form_version = st.session_state.get("profile_form_version", 0) + 1


def render_user_profile_form(submit_label: str = "Generate Plan", caption: str = "") -> Dict[str, Any]:
    st.subheader("Your Profile")
    if caption:
        st.caption(caption)
    v = _form_values()

    def select(label: str, field: str) -> str:
        options = _SELECT_OPTIONS[field]
        return st.selectbox(label, options, index=options.index(v[field]), key=_form_key(field))

    with st.form("user_profile_form"):
        name = st.text_input("Name (optional)", value=v["name"], key=_form_key("name"))
        age_range = select("Age range", "age_range")
        gender = select("Gender (optional)", "gender")
        experience_level = select("Training experience", "experience_level")
        primary_goal = select("Primary goal", "primary_goal")
        secondary_goal = select("Secondary goal (optional)", "secondary_goal")
        days_per_week = st.slider(
            "Training days per week", 2, 7, value=v["days_per_week"], key=_form_key("days_per_week")
        )
        session_length = select("Typical session length", "session_length")
        equipment = st.multiselect(
            "Equipment available", EQUIPMENT_OPTIONS, default=v["equipment"], key=_form_key("equipment")
        )
        limitations = st.text_area(
            "Injuries / limitations (non-medical description)",
            value=v["limitations"],
            placeholder="E.g., mild knee discomfort with deep squats, avoid overhead pressing, etc.",
            key=_form_key("limitations"),
        )
        diet_preference = select("Dietary preference", "diet_preference")
        diet_restrictions = st.text_input(
            "Dietary restrictions",
            value=v["diet_restrictions"],
            placeholder="E.g., lactose intolerant, gluten-free, nut allergy (do NOT ask for medical treatment).",
            key=_form_key("diet_restrictions"),
        )
        schedule = st.text_area(
            "Typical weekly schedule / constraints",
            value=v["schedule"],
            placeholder="E.g., office job 9-5, can train mornings or evenings, weekends more flexible.",
            key=_form_key("schedule"),
        )
        notes = st.text_area(
            "Additional notes or preferences",
            value=v["notes"],
            placeholder="E.g., prefer dumbbells over barbells, like group classes, hate running, etc.",
            key=_form_key("notes"),
        )

        submitted = st.form_submit_button(submit_label, type="primary")

        profile = {
            "name": name,
            "age_range": age_range,
            "gender": gender,
            "experience_level": experience_level,
            "primary_goal": primary_goal,
            "secondary_goal": secondary_goal if secondary_goal != "None" else "",
            "days_per_week": days_per_week,
            "session_length": session_length,
            "equipment": equipment,
            "limitations": limitations,
            "diet_preference": diet_preference,
            "diet_restrictions": diet_restrictions,
            "schedule": schedule,
            "notes": notes,
        }

        return profile, submitted


def render_plan(plan: Dict[str, Any]) -> None:
    summary = plan.get("summary", "")
    workout_plan = plan.get("workout_plan", {})
    nutrition_plan = plan.get("nutrition_plan", {})
    habits = plan.get("habits_and_lifestyle", {})
    disclaimers = plan.get("disclaimers", [])

    st.subheader("Overview")
    _render_profile_chips(st.session_state.get("profile") or {})
    st.write(summary)

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Workouts", "Nutrition", "Habits", "Disclaimers"]
    )

    with tab1:
        _render_workout_tab(plan, workout_plan)

    with tab2:
        _render_nutrition_tab(nutrition_plan)

    with tab3:
        _render_habits_tab(habits)

    with tab4:
        _render_disclaimers_tab(disclaimers)


def _dismiss_coach_reply() -> None:
    st.session_state.coach_reply = None


COACH_REPLY_KEY = "hf_coach_reply"


def render_coach_reply(reply: Dict[str, Any], fresh: bool = False) -> str:
    """
    Shows the coach's answer to the user's feedback: what they asked, the coach's note,
    and the list of changes (worked out by comparing the plans, see services/plan_diff).
    When `fresh` (just updated), it pops in with a glow and a toast. Returns the key of
    its container, for scrolling to it.
    """
    changes = reply.get("changes") or []
    change_count = sum(len(lines) for _, lines in changes)
    # A different key for a fresh reply makes Streamlit draw it anew, so the pop-in plays.
    key = f"{COACH_REPLY_KEY}_fresh" if fresh else COACH_REPLY_KEY
    if fresh:
        st.toast(
            f"Your coach made {change_count} change{'' if change_count == 1 else 's'} to your plan"
            if change_count else "Your coach replied",
            icon="✨",
        )

    with st.container(key=key):
        badge = (
            f'<span class="hf-reply-count">{change_count} change{"" if change_count == 1 else "s"}</span>'
            if change_count else '<span class="hf-reply-count">No changes</span>'
        )
        st.markdown(
            f'<div class="hf-reply-head"><span class="hf-reply-icon">💬</span>'
            f'<span class="hf-reply-title">Your coach updated your plan</span>{badge}</div>'
            if change_count else
            f'<div class="hf-reply-head"><span class="hf-reply-icon">💬</span>'
            f'<span class="hf-reply-title">Your coach replied</span>{badge}</div>',
            unsafe_allow_html=True,
        )
        asked = reply.get("asked", "")
        if len(asked) > 220:
            asked = asked[:219].rstrip() + "…"
        st.markdown(f'<div class="hf-asked">You asked: “{html.escape(asked)}”</div>', unsafe_allow_html=True)

        note = reply.get("note") or "Here's what changed in your plan."
        paragraphs = "".join(f"<p>{html.escape(p)}</p>" for p in note.split("\n") if p.strip())
        st.markdown(f'<div class="hf-coach-note">{paragraphs}</div>', unsafe_allow_html=True)

        if changes:
            parts = ['<div class="hf-change-head">What changed</div>']
            for title, lines in changes:
                items = "".join(f"<li>{html.escape(line)}</li>" for line in lines)
                parts.append(f'<div class="hf-change-title">{html.escape(title)}</div><ul class="hf-change-list">{items}</ul>')
            st.markdown("".join(parts), unsafe_allow_html=True)
        else:
            st.info(
                "Nothing in your workouts, meals or habits changed. Try naming the exercise "
                "or meal you want changed, e.g. \"replace overhead press, it hurts my shoulder\".",
                icon="ℹ️",
            )
        st.button("Got it", key="coach_reply_dismiss", on_click=_dismiss_coach_reply)
    return key


def _chips(texts: List[str]) -> str:
    return "".join(f'<span class="hf-chip">{html.escape(t)}</span>' for t in texts if t)


def _render_profile_chips(profile: Dict[str, Any]) -> None:
    days = profile.get("days_per_week")
    chips = _chips([
        f"🗓️ {days} days a week" if days else "",
        f"⏱️ {profile['session_length']}" if profile.get("session_length") else "",
        f"🎯 {profile['primary_goal']}" if profile.get("primary_goal") else "",
        f"💪 {profile['experience_level']}" if profile.get("experience_level") else "",
    ])
    if chips:
        st.markdown(f'<div class="hf-chips">{chips}</div>', unsafe_allow_html=True)


# ---------- Choosing items to swap ----------
# Ticked items are kept in st.session_state.swap_picks ({id: name}) rather than only in
# the checkboxes, because a checkbox forgets its tick while its day isn't on screen.

def _picks() -> Dict[str, str]:
    return st.session_state.setdefault("swap_picks", {})


def _pick_key(item_id: str, name: str) -> str:
    # Includes the name so a swapped-in item starts unticked, and a version that
    # clear_swap_selection bumps to untick everything.
    version = st.session_state.get("swap_tick_version", 0)
    return f"swap_pick_{item_id}_{name}_v{version}"


def _sync_pick(item_id: str, name: str, key: str) -> None:
    if st.session_state.get(key):
        _picks()[item_id] = name
    else:
        _picks().pop(item_id, None)


def _render_pick_box(item_id: str, name: str, label: str) -> None:
    key = _pick_key(item_id, name)
    st.checkbox(label, key=key, value=_picks().get(item_id) == name,
                on_change=_sync_pick, args=(item_id, name, key))


def _drop_picks(prefix: str) -> None:
    """Unticks every item whose id starts with prefix ("d" exercises, "m" meals)."""
    for item_id in [i for i in _picks() if i.startswith(prefix)]:
        del _picks()[item_id]
    st.session_state.swap_tick_version = st.session_state.get("swap_tick_version", 0) + 1


def clear_swap_selection() -> None:
    """Unticks every exercise and meal."""
    _drop_picks("")


def selected_swap_ids(plan: Dict[str, Any]) -> List[str]:
    """
    Exercises ticked for swapping in the Workouts tab, as "d<day>e<exercise>" ids.
    """
    selected = []
    for d, day in enumerate(plan.get("workout_plan", {}).get("weekly_split", [])):
        for e, ex in enumerate(day.get("exercises", [])):
            if isinstance(ex, dict) and _picks().get(f"d{d}e{e}") == ex.get("name", ""):
                selected.append(f"d{d}e{e}")
    return selected


def selected_meal_swap_ids(plan: Dict[str, Any]) -> List[str]:
    """
    Meals ticked for swapping in the Nutrition tab, as "m<meal>" ids.
    """
    meals = plan.get("nutrition_plan", {}).get("daily_structure", [])
    return [
        f"m{m}" for m, meal in enumerate(meals)
        if isinstance(meal, dict) and _picks().get(f"m{m}") == meal.get("example", "")
    ]


def _on_swap_toggle(key: str, prefix: str) -> None:
    if not st.session_state.get(key):
        _drop_picks(prefix)  # Turning swap mode off unticks that tab's items


def _render_swap_toggle(label: str, key: str, prefix: str) -> bool:
    return st.toggle(label, key=key, on_change=_on_swap_toggle, args=(key, prefix))


# ---------- Workouts ----------

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _day_label(day: Dict[str, Any], index: int) -> str:
    """A short name for the day picker, e.g. "Mon", or "Day 2" if no weekday is given."""
    text = str(day.get("day", "")).lower()
    for weekday in _WEEKDAYS:
        if weekday.lower() in text:
            return weekday[:3]
    return f"Day {index + 1}"


def _render_workout_tab(plan: Dict[str, Any], workout_plan: Dict[str, Any]) -> None:
    weekly_split = workout_plan.get("weekly_split", [])
    progression_notes = workout_plan.get("progression_notes", "")

    if not weekly_split:
        st.info("No workout plan available.")
        return

    _render_safety_check_prompt(plan)

    with st.container(key="hf_inline_workout_bar"):
        days_col, swap_col = st.columns([2, 1], vertical_alignment="center")
        with days_col, st.container(key="hf_day_picker"):
            d = st.radio(
                "Day", list(range(len(weekly_split))), horizontal=True,
                format_func=lambda i: _day_label(weekly_split[i], i), key="workout_day_pick",
                label_visibility="collapsed",
            )
        with swap_col:
            swap_mode = _render_swap_toggle("Swap", "swap_mode_workouts", "d")
    if swap_mode:
        st.caption("☑️ Tick exercises you'd like replaced (on any day), then choose "
                   "**Find replacements** below.")

    _render_day_card(plan, d, weekly_split[d], swap_mode)

    if progression_notes:
        st.markdown("#### Progression Notes")
        st.write(progression_notes)


def _render_day_card(plan: Dict[str, Any], d: int, day: Dict[str, Any], swap_mode: bool) -> None:
    exercises = day.get("exercises", [])
    with st.container(border=True):
        if st.session_state.get("editing_day") == d:
            _render_day_editor(plan, d)
            return
        with st.container(key=f"hf_inline_day_head_{d}"):
            title_col, edit_col = st.columns([3, 1], vertical_alignment="center")
            count = len(exercises)
            subtitle = " · ".join(
                p for p in [day.get("focus", ""), f"{count} exercise{'' if count == 1 else 's'}"] if p
            )
            title_col.markdown(
                f'<p class="hf-day-title">{html.escape(str(day.get("day", "Day")))}</p>'
                f'<p class="hf-day-sub">{html.escape(subtitle)}</p>',
                unsafe_allow_html=True,
            )
            edit_col.button("✏️ Edit", key=f"edit_day_{d}", help="Change this day's exercises yourself",
                            on_click=_start_editing, args=(d, day), use_container_width=True)

        for e, ex in enumerate(exercises):
            if not isinstance(ex, dict):
                st.markdown(f'<div class="hf-item">{html.escape(str(ex))}</div>', unsafe_allow_html=True)
                continue
            name = str(ex.get("name", "Exercise"))
            dose = f"{ex.get('sets', '')} × {ex.get('reps', '')}".strip(" ×")
            notes = str(ex.get("notes", "") or "")
            if swap_mode:
                _render_pick_box(f"d{d}e{e}", ex.get("name", ""), f"**{name}** · {dose}" if dose else f"**{name}**")
                if notes:
                    st.caption(notes)
                continue
            st.markdown(
                '<div class="hf-item"><div class="hf-item-top">'
                f'<span class="hf-item-name">{html.escape(name)}</span>'
                + (f'<span class="hf-chip">{html.escape(dose)}</span>' if dose else "")
                + f'<a class="hf-demo" href="{html.escape(exercise_demo_url(name))}" target="_blank" '
                'rel="noopener">▶️ Demo</a></div>'
                + (f'<div class="hf-item-notes">{html.escape(notes)}</div>' if notes else "")
                + "</div>",
                unsafe_allow_html=True,
            )


# ---------- Editing a day ----------

_EDIT_FIELDS = ("name", "sets", "reps", "notes")


def _edit_key(field: str, row_id: int) -> str:
    return f"edit_{field}_{row_id}"


def _start_editing(day_index: int, day: Dict[str, Any]) -> None:
    """Switches one day's card to the editor, filled in with its current exercises."""
    st.session_state.editing_day = day_index
    st.session_state[f"edit_focus_{day_index}"] = str(day.get("focus", ""))
    st.session_state.edit_rows = []
    st.session_state.edit_new_rows = set()
    for ex in day.get("exercises", []):
        ex = ex if isinstance(ex, dict) else {"name": str(ex)}
        _add_edit_row({field: ex.get(field, "") for field in _EDIT_FIELDS}, new=False)


def _add_edit_row(values: Dict[str, Any] | None = None, new: bool = True) -> None:
    # Ids are never reused, so a new row never picks up an old row's typing.
    row_id = st.session_state.get("edit_next_row_id", 0)
    st.session_state.edit_next_row_id = row_id + 1
    for field in _EDIT_FIELDS:
        value = (values or {}).get(field, "")
        st.session_state[_edit_key(field, row_id)] = "" if value is None else str(value)
    st.session_state.edit_rows.append(row_id)
    if new:
        st.session_state.edit_new_rows.add(row_id)  # Starts opened, ready to fill in


def _move_edit_row(position: int, step: int) -> None:
    rows = st.session_state.edit_rows
    target = position + step
    if 0 <= target < len(rows):
        rows[position], rows[target] = rows[target], rows[position]


def _remove_edit_row(position: int) -> None:
    st.session_state.edit_rows.pop(position)


def _edit_row_title(row_id: int) -> str:
    name = st.session_state.get(_edit_key("name", row_id), "").strip() or "New exercise"
    dose = f"{st.session_state.get(_edit_key('sets', row_id), '').strip()} × " \
           f"{st.session_state.get(_edit_key('reps', row_id), '').strip()}".strip(" ×")
    return f"{name} · {dose}" if dose else name


def _stop_editing() -> None:
    st.session_state.editing_day = None


def _render_day_editor(plan: Dict[str, Any], day_index: int) -> None:
    """
    Lets the user change one day's focus and exercises directly, with no AI involved.
    Each exercise opens to plain fields, so it's easy to edit on a phone too.

    (This replaces the day's card rather than opening in st.dialog: in Streamlit 1.40,
    tapping Save in a dialog while a text box still has focus breaks the page.)
    """
    day = plan["workout_plan"]["weekly_split"][day_index]
    if "edit_rows" not in st.session_state:
        _start_editing(day_index, day)  # e.g. the editor was open before a page reload
    st.markdown(f'<p class="hf-day-title">✏️ Editing {html.escape(str(day.get("day", "Day")))}</p>',
                unsafe_allow_html=True)
    st.text_input("Focus", key=f"edit_focus_{day_index}")

    rows = st.session_state.edit_rows
    for position, row_id in enumerate(rows):
        with st.expander(_edit_row_title(row_id), expanded=row_id in st.session_state.edit_new_rows):
            # Labels must stay the same as rows move, or Streamlit resets the field.
            st.text_input("Exercise", key=_edit_key("name", row_id), placeholder="e.g. Romanian Deadlift")
            with st.container(key=f"hf_inline_edit_fields_{row_id}"):
                sets_col, reps_col = st.columns(2)
                sets_col.text_input("Sets", key=_edit_key("sets", row_id), placeholder="e.g. 3")
                reps_col.text_input("Reps", key=_edit_key("reps", row_id), placeholder="e.g. 8-12 or 30s")
            st.text_input("Notes", key=_edit_key("notes", row_id), placeholder="Optional")
            with st.container(key=f"hf_inline_edit_buttons_{row_id}"):
                up_col, down_col, remove_col = st.columns(3)
                up_col.button("⬆️", key=f"edit_up_{row_id}", help="Move up", disabled=position == 0,
                              on_click=_move_edit_row, args=(position, -1), use_container_width=True)
                down_col.button("⬇️", key=f"edit_down_{row_id}", help="Move down",
                                disabled=position == len(rows) - 1,
                                on_click=_move_edit_row, args=(position, 1), use_container_width=True)
                remove_col.button("🗑️", key=f"edit_remove_{row_id}", help="Remove this exercise",
                                  on_click=_remove_edit_row, args=(position,), use_container_width=True)

    st.button("➕ Add an exercise", key=f"edit_add_{day_index}", on_click=_add_edit_row,
              use_container_width=True)

    with st.container(key=f"hf_inline_edit_actions_{day_index}"):
        cancel_col, save_col = st.columns(2)
        cancel_col.button("Cancel", key=f"edit_cancel_{day_index}", on_click=_stop_editing,
                          use_container_width=True)
        save = save_col.button("💾 Save", type="primary", key=f"edit_save_{day_index}",
                               use_container_width=True)
    if save:
        exercises = _exercises_from_rows([
            {field: st.session_state.get(_edit_key(field, row_id), "") for field in _EDIT_FIELDS}
            for row_id in rows
        ])
        if not exercises:
            st.error("Add at least one exercise before saving.", icon="🚨")
            return
        new_plan = copy.deepcopy(plan)
        new_day = new_plan["workout_plan"]["weekly_split"][day_index]
        new_day["focus"] = st.session_state.get(f"edit_focus_{day_index}", "").strip()
        new_day["exercises"] = exercises
        _stop_editing()
        if new_plan != plan:
            st.session_state.plan = new_plan
            st.session_state.unchecked_plan = new_plan  # Shows the safety-check prompt
            st.session_state.flash_message = f"✏️ Saved your changes to {day.get('day', 'this day')}."
            _drop_picks("d")  # Exercise positions may have changed
        st.rerun()


def _exercises_from_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Turns the editor's fields into plan exercises, skipping rows with no name."""
    exercises = []
    for row in rows:
        values = {field: str(row.get(field) or "").strip() for field in _EDIT_FIELDS}
        if not values["name"]:
            continue  # Blank rows are ignored
        if values["sets"].isdigit():
            values["sets"] = int(values["sets"])
        exercises.append(values)
    return exercises


def _render_safety_check_prompt(plan: Dict[str, Any]) -> None:
    """
    After the user edits exercises themselves, offers to run the same Safety Audit that
    AI-made changes get. Disappears once the plan changes again or is checked.
    """
    if st.session_state.get("unchecked_plan") is not plan:
        return
    st.info(
        "You've edited your workouts. Your own edits aren't safety-checked automatically; "
        "run a check to make sure they still suit your injuries and experience.",
        icon="🛡️",
    )
    if st.button("🛡️ Safety-check my plan", key="safety_check_edits"):
        with st.spinner("Running the safety check..."):
            try:
                checked = HealthForgePlanner().safety_check(st.session_state.profile, copy.deepcopy(plan))
                st.session_state.plan = checked
                st.session_state.flash_message = (
                    "🛡️ The safety check flagged a concern. See the warning above your plan."
                    if failed_safety_audit(checked) else "🛡️ Your edited plan passed the safety check."
                )
                st.rerun()
            except Exception as e:
                show_error_alert("safety-check your plan", e)


# ---------- Replacement choices ----------

def describe_swap_item(plan: Dict[str, Any], item_id: str) -> str:
    """What an exercise ("d0e1") or meal ("m1") id currently is, e.g. "Goblet Squat"."""
    try:
        if item_id.startswith("d"):
            d, e = map(int, item_id[1:].split("e"))
            ex = plan["workout_plan"]["weekly_split"][d]["exercises"][e]
            return ex.get("name", "Exercise") if isinstance(ex, dict) else str(ex)
        meal = plan["nutrition_plan"]["daily_structure"][int(item_id[1:])]
        return f"{meal.get('meal', 'Meal')}: {meal.get('example', '')}" if isinstance(meal, dict) else str(meal)
    except (KeyError, IndexError, ValueError):
        return item_id


def render_swap_choices(
    plan: Dict[str, Any], options: Dict[str, List[Dict[str, Any]]], version: int
) -> Tuple[str | None, Dict[str, Dict[str, Any]]]:
    """
    Shows the replacement options for each item. Returns ("apply", {id: chosen option}),
    ("cancel", {}), or (None, {}) while the user is still choosing.
    """
    choices = {}
    with st.container(border=True):
        st.markdown("### 🔄 Choose Your Replacements")
        for item_id, item_options in options.items():
            current = describe_swap_item(plan, item_id)
            if item_id.startswith("d"):
                labels = [f"**{o['name']}** · {o.get('sets', '')} × {o.get('reps', '')}" for o in item_options]
                captions = [o.get("notes", "") for o in item_options]
            else:
                labels = [f"**{o['example']}**" for o in item_options]
                captions = [
                    o.get("notes", "") + (f" Adds to grocery list: {', '.join(o['grocery_additions'])}."
                                          if o.get("grocery_additions") else "")
                    for o in item_options
                ]
            labels.append("Keep it as is")
            captions.append("")
            pick = st.radio(
                f"Replace **{current}** with:",
                range(len(labels)),
                format_func=lambda i, labels=labels: labels[i],
                captions=captions,
                key=f"swap_choice_{item_id}_v{version}",
            )
            if pick < len(item_options):
                choices[item_id] = item_options[pick]

        with st.container(key="hf_inline_swap_choice_actions"):
            cancel_col, apply_col = st.columns(2)
            cancel = cancel_col.button("Cancel", key="swap_cancel", use_container_width=True)
            apply = apply_col.button("✅ Apply", type="primary", key="swap_apply", use_container_width=True)
        if apply:
            return "apply", choices
        if cancel:
            return "cancel", {}
    return None, {}


# ---------- Nutrition ----------

def _render_nutrition_tab(nutrition_plan: Dict[str, Any]) -> None:
    philosophy = nutrition_plan.get("philosophy", "")
    daily_structure = nutrition_plan.get("daily_structure", [])
    grocery_list = nutrition_plan.get("grocery_list", [])

    if philosophy:
        st.markdown("### Nutrition Philosophy")
        st.write(philosophy)

    if daily_structure:
        with st.container(key="hf_inline_meals_head"):
            title_col, swap_col = st.columns([2, 1], vertical_alignment="center")
            title_col.markdown("### Daily Meals")
            with swap_col:
                swap_mode = _render_swap_toggle("Swap", "swap_mode_meals", "m")
        if swap_mode:
            st.caption("☑️ Tick meals you'd like replaced, then choose **Find replacements** below.")
        with st.container(border=True):
            items = []
            for m, meal in enumerate(daily_structure):
                if not isinstance(meal, dict):
                    items.append(f'<div class="hf-item">{html.escape(str(meal))}</div>')
                    continue
                slot = str(meal.get("meal", "Meal"))
                example = str(meal.get("example", ""))
                notes = str(meal.get("notes", "") or "")
                if swap_mode:
                    _render_pick_box(f"m{m}", meal.get("example", ""), f"**{slot}** · {example}")
                    if notes:
                        st.caption(notes)
                    continue
                items.append(
                    f'<div class="hf-item"><div class="hf-item-label">{html.escape(slot)}</div>'
                    f'<div class="hf-item-name">{html.escape(example)}</div>'
                    + (f'<div class="hf-item-notes">{html.escape(notes)}</div>' if notes else "")
                    + "</div>"
                )
            if items:
                st.markdown(f'<div class="hf-list">{"".join(items)}</div>', unsafe_allow_html=True)

    if grocery_list:
        st.markdown("### Grocery List")
        st.markdown(f'<div class="hf-chips">{_chips([str(i) for i in grocery_list])}</div>',
                    unsafe_allow_html=True)


def _render_habits_tab(habits: Dict[str, Any]) -> None:
    sleep = habits.get("sleep", [])
    stress = habits.get("stress_management", [])
    daily = habits.get("daily_habits", [])

    if sleep:
        st.markdown("### Sleep")
        for tip in sleep:
            st.markdown(f"- {tip}")

    if stress:
        st.markdown("### Stress Management")
        for tip in stress:
            st.markdown(f"- {tip}")

    if daily:
        st.markdown("### Daily Habits")
        for tip in daily:
            st.markdown(f"- {tip}")

    if not (sleep or stress or daily):
        st.info("No habit or lifestyle suggestions available.")


def _render_disclaimers_tab(disclaimers: Any) -> None:
    if not disclaimers:
        st.info("No disclaimers provided.")
        return

    st.markdown("### Safety & Disclaimers")
    for d in disclaimers:
        st.markdown(f"- {d}")


def render_nutrition_from_image() -> Dict[str, Any] | None:
    """
    Renders an image upload interface for extracting nutrition data.
    Returns extracted macro data or None if no image processed.
    """
    st.subheader("📸 Log Meal from Photo (Beta)")
    st.write(
        "Upload a photo of a food label or your meal. Our AI will extract macros "
        "and help adjust your nutrition plan."
    )

    uploaded_file = st.file_uploader(
        "Choose a food image...",
        type=["jpg", "jpeg", "png"],
        key="nutrition_image_upload",
    )

    if uploaded_file is not None:
        # Display the image
        st.image(uploaded_file, caption="Uploaded meal photo", use_container_width=True)

        if st.button("Extract Nutrition Info", key="extract_macros_btn"):
            with st.spinner("Analyzing image with AI vision..."):
                try:
                    from services.vision_client import GeminiVisionClient
                    from config import GEMINI_API_KEY

                    if not GEMINI_API_KEY:
                        st.error(
                            "**Meal photo logging isn't available right now.** "
                            "The app isn't fully configured (missing API key).",
                            icon="🚨",
                        )
                        return None

                    # Read image bytes
                    image_bytes = uploaded_file.getvalue()
                    image_type = f"image/{uploaded_file.type.split('/')[-1]}"

                    # Extract macros
                    vision_client = GeminiVisionClient(GEMINI_API_KEY)
                    result = vision_client.extract_macros_from_image(
                        image_bytes, image_type
                    )

                    # Display results
                    if "error" in result:
                        st.warning(
                            f"**Couldn't analyze this photo.** {result['error']}\n\n"
                            "You can also describe the meal to your coach on the Coach page.",
                            icon="⚠️",
                        )
                        return None

                    # Show extracted data
                    col1, col2 = st.columns(2)
                    with col1:
                        st.metric("Protein", f"{result['protein_g']:.1f}g")
                        st.metric("Fat", f"{result['fat_g']:.1f}g")
                    with col2:
                        st.metric("Carbs", f"{result['carbs_g']:.1f}g")
                        st.metric("Calories", f"{result['calories']:.0f}")

                    st.write(f"**Food**: {result['food_description']}")
                    st.write(
                        f"**Confidence**: {result['confidence']} "
                        f"({result.get('notes', 'No notes')})"
                    )

                    # Store in session state so it survives the next rerun
                    st.session_state.extracted_macros = result

                    # Return macro data for plan adjustment
                    return result

                except Exception as e:
                    show_error_alert("analyze this photo", e)
                    return None

    return None


def render_meal_journal(meal_log: List[Dict[str, Any]]) -> None:
    """
    Renders the daily meal journal and running macro totals.
    meal_log is a list of dicts with keys:
      timestamp, food_description, calories, protein_g, carbs_g, fat_g, confidence, notes
    """
    st.markdown("---")
    st.subheader("📓 Today's Meal Journal")

    if not meal_log:
        st.info("No meals logged yet. Upload a food photo above and click **Update Plan with These Macros** to start tracking.")
        return

    # ── Clear log button ──────────────────────────────────────────────────────
    if st.button("🗑️ Clear Log", key="clear_meal_log_btn"):
        st.session_state.meal_log = []
        st.rerun()

    # ── Daily running totals ──────────────────────────────────────────────────
    total_cal     = sum(m.get("calories",  0) for m in meal_log)
    total_protein = sum(m.get("protein_g", 0) for m in meal_log)
    total_carbs   = sum(m.get("carbs_g",   0) for m in meal_log)
    total_fat     = sum(m.get("fat_g",     0) for m in meal_log)

    st.markdown("#### Daily Totals")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("🔥 Calories",  f"{total_cal:.0f} kcal")
    c2.metric("💪 Protein",   f"{total_protein:.1f} g")
    c3.metric("🌾 Carbs",     f"{total_carbs:.1f} g")
    c4.metric("🥑 Fat",       f"{total_fat:.1f} g")

    st.caption(f"{len(meal_log)} meal(s) logged today")

    # ── Per-meal cards ────────────────────────────────────────────────────────
    st.markdown("#### Logged Meals")
    for i, meal in enumerate(reversed(meal_log)):  # most recent first
        label = f"{meal.get('timestamp', '—')}  ·  {meal.get('food_description', 'Unknown food')}  ·  {meal.get('calories', 0):.0f} kcal"
        with st.expander(label, expanded=(i == 0)):
            mc1, mc2, mc3 = st.columns(3)
            mc1.metric("Protein", f"{meal.get('protein_g', 0):.1f} g")
            mc2.metric("Carbs",   f"{meal.get('carbs_g',   0):.1f} g")
            mc3.metric("Fat",     f"{meal.get('fat_g',     0):.1f} g")
            confidence = meal.get("confidence", "—")
            notes      = meal.get("notes", "")
            st.caption(f"Confidence: **{confidence}**{'  ·  ' + notes if notes else ''}")
