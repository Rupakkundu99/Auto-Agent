"""Optional Streamlit dashboard.

Run via:  ``auto dashboard``  (or ``streamlit run auto/dashboard/app.py``).
Read-only view over the SQLite history: processed emails, tasks, scrapes.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly via `streamlit run auto/dashboard/app.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from auto.config import get_settings  # noqa: E402
from auto.storage.database import Database  # noqa: E402


@st.cache_resource
def _get_db() -> Database:
    return Database(get_settings().database_path())


def _df(db: Database, query: str) -> pd.DataFrame:
    rows = db.fetch_all(query)
    return pd.DataFrame(rows)


def main() -> None:
    st.set_page_config(page_title="Task Automation Agent", layout="wide")
    st.title("🤖 Task Automation Agent — Dashboard")

    settings = get_settings()
    db = _get_db()

    st.caption(
        f"LLM provider: **{settings.config.llm.provider}** · "
        f"Task backend: **{settings.config.tasks.backend}** · "
        f"DB: `{settings.database_path()}`"
    )

    tasks_df = _df(db, "SELECT * FROM tasks ORDER BY id DESC")
    emails_df = _df(db, "SELECT * FROM processed_emails ORDER BY id DESC")
    scrapes_df = _df(db, "SELECT * FROM scrapes ORDER BY id DESC")

    col1, col2, col3 = st.columns(3)
    col1.metric("Tasks", len(tasks_df))
    col2.metric("Processed emails", len(emails_df))
    col3.metric("Scrapes", len(scrapes_df))

    tab_tasks, tab_emails, tab_scrapes = st.tabs(
        ["📋 Tasks", "📧 Emails", "🌐 Scrapes"]
    )

    with tab_tasks:
        st.subheader("Tasks")
        if tasks_df.empty:
            st.info("No tasks yet. Run `auto email` to populate.")
        else:
            statuses = ["all"] + sorted(
                s for s in tasks_df["status"].dropna().unique()
            )
            choice = st.selectbox("Filter by status", statuses)
            view = (
                tasks_df
                if choice == "all"
                else tasks_df[tasks_df["status"] == choice]
            )
            st.dataframe(view, use_container_width=True, hide_index=True)

    with tab_emails:
        st.subheader("Processed emails")
        if emails_df.empty:
            st.info("No emails processed yet.")
        else:
            st.dataframe(emails_df, use_container_width=True, hide_index=True)

    with tab_scrapes:
        st.subheader("Scrapes")
        if scrapes_df.empty:
            st.info("No scrapes yet. Run `auto scrape <url> -i '...'`.")
        else:
            st.dataframe(scrapes_df, use_container_width=True, hide_index=True)
            selected = st.selectbox(
                "Inspect scrape rows (id)", scrapes_df["id"].tolist()
            )
            if selected is not None:
                rows = db.fetch_all(
                    "SELECT data_json FROM scrape_rows WHERE scrape_id = ?",
                    (int(selected),),
                )
                if rows:
                    import json

                    parsed = [json.loads(r["data_json"]) for r in rows]
                    st.dataframe(
                        pd.DataFrame(parsed),
                        use_container_width=True,
                        hide_index=True,
                    )


if __name__ == "__main__":
    main()
