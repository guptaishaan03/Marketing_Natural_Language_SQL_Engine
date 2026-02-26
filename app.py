"""
Streamlit UI for Affiliati NL-to-SQL.
Run: streamlit run app.py
"""
import csv
import io
import re
import streamlit as st
import requests

API_URL = "http://localhost:8000"  # FastAPI must be running

STOPWORDS = {"how", "what", "show", "list", "total", "the", "a", "an", "did", "we", "get", "our", "all", "by", "for", "in", "of", "to", "and", "or", "is", "are", "was", "were", "have", "has", "had"}


def _two_word_summary(question: str) -> str:
    """Extract a 2-word summary from the question."""
    words = re.findall(r"\b\w+\b", question.lower())
    meaningful = [w for w in words if w not in STOPWORDS][:2]
    return " ".join(meaningful).title() or question[:20] if question else "Query"


def _send_feedback(question: str, sql: str | None, positive: bool):
    """Send feedback to API."""
    try:
        requests.post(
            f"{API_URL}/feedback",
            json={"question": question, "sql": sql, "positive": positive},
            timeout=5,
        )
    except Exception:
        pass


def _build_csv(question: str, sql: str | None, results: list[dict], feedback: str | None) -> str:
    """Build CSV with NL query, SQL, feedback, and result rows."""
    buf = io.StringIO()
    if results:
        cols = list(results[0].keys())
        extra = ["natural_language_query", "sql_query", "feedback"]
        w = csv.DictWriter(buf, fieldnames=extra + cols, extrasaction="ignore")
        w.writeheader()
        for i, row in enumerate(results):
            r = dict(row)
            r["natural_language_query"] = question if i == 0 else ""
            r["sql_query"] = (sql or "") if i == 0 else ""
            r["feedback"] = (feedback or "") if i == 0 else ""
            w.writerow(r)
    return buf.getvalue()


st.set_page_config(page_title="Affiliati NL-to-SQL", page_icon="📊", layout="centered")
st.title("📊 Affiliati Conversational Analytics")
st.caption("Ask business questions in plain English → get SQL insights")

# Session state
if "past_results" not in st.session_state:
    st.session_state.past_results = []
if "current_result" not in st.session_state:
    st.session_state.current_result = None
if "current_feedback" not in st.session_state:
    st.session_state.current_feedback = None
if "last_processed_question" not in st.session_state:
    st.session_state.last_processed_question = None

question = st.text_input(
    "Your question",
    placeholder="e.g. How many leads did we get last week?",
    max_chars=500,
)

# Only call API when question changed (avoid re-calling on feedback click)
q = question.strip() if question else ""
is_new_question = q and q != st.session_state.last_processed_question

if is_new_question:
    with st.spinner("Validating → Generating SQL → Executing..."):
        try:
            r = requests.post(f"{API_URL}/query", json={"question": q}, timeout=60)
            r.raise_for_status()
            data = r.json()
        except requests.exceptions.ConnectionError:
            st.error("Cannot connect to API. Start it with: `uvicorn src.main:app --reload`")
            st.stop()
        except requests.exceptions.Timeout:
            st.error("Request timed out. Try a simpler question.")
            st.stop()
        except Exception as e:
            st.error(f"Error: {e}")
            st.stop()

    st.session_state.last_processed_question = q

    # Move previous result to past before overwriting
    prev = st.session_state.current_result
    if prev and prev.get("question") != q:
        st.session_state.past_results.append({
            "question": prev["question"],
            "sql": prev.get("sql"),
            "results": prev.get("results", []),
            "row_count": prev.get("row_count", 0),
            "two_word": _two_word_summary(prev["question"]),
            "feedback": st.session_state.current_feedback,
        })
        st.session_state.current_feedback = None

    st.session_state.current_result = {
        "question": q,
        "sql": data.get("sql"),
        "results": data.get("results") or [],
        "row_count": data.get("row_count", 0),
        "error": data.get("error"),
        "success": data.get("success", False),
    }

# --- Pending section ---
cur = st.session_state.current_result
if cur:
    st.divider()
    st.subheader("📋 Pending")
    if cur.get("error"):
        st.warning(cur["error"])
    if cur.get("sql"):
        with st.expander("Generated SQL", expanded=cur.get("success", True)):
            st.code(cur["sql"], language="sql")
    if cur.get("results"):
        st.dataframe(cur["results"], use_container_width=True)
        st.caption(f"✓ {cur['row_count']} row(s)")

        # Download CSV: only when >= 5 results
        if cur["row_count"] >= 5:
            fb_label = (
                "positive" if st.session_state.current_feedback is True
                else "negative" if st.session_state.current_feedback is False
                else ""
            )
            csv_content = _build_csv(
                cur["question"],
                cur.get("sql"),
                cur["results"],
                fb_label,
            )
            st.download_button(
                "📥 Download CSV",
                csv_content,
                file_name="query_results.csv",
                mime="text/csv",
                key="dl_pending",
            )

        # Feedback
        st.caption("Was this helpful?")
        col1, col2, col3 = st.columns([1, 1, 4])
        with col1:
            if st.button("👍 Yes", key="fb_yes"):
                _send_feedback(cur["question"], cur.get("sql"), True)
                st.session_state.current_feedback = True
                st.success("Thanks!")
        with col2:
            if st.button("👎 No", key="fb_no"):
                _send_feedback(cur["question"], cur.get("sql"), False)
                st.session_state.current_feedback = False
                st.info("We'll improve. Try rephrasing.")

# --- Past results section ---
if st.session_state.past_results:
    st.divider()
    st.subheader("📚 Past results")
    for i, pr in enumerate(reversed(st.session_state.past_results)):
        with st.expander(f"**{pr['two_word']}** — {pr['row_count']} row(s)"):
            if pr.get("sql"):
                st.code(pr["sql"], language="sql")
            if pr.get("results"):
                st.dataframe(pr["results"], use_container_width=True)
                # Download CSV for past results with >= 5 rows
                if pr["row_count"] >= 5:
                    fb_label = (
                        "positive" if pr.get("feedback") is True
                        else "negative" if pr.get("feedback") is False
                        else ""
                    )
                    csv_content = _build_csv(
                        pr["question"],
                        pr.get("sql"),
                        pr["results"],
                        fb_label,
                    )
                    st.download_button(
                        "📥 Download CSV",
                        csv_content,
                        file_name=f"query_results_{pr['two_word'].replace(' ', '_')}.csv",
                        mime="text/csv",
                        key=f"dl_past_{i}",
                    )

st.divider()
st.markdown("**Try these questions:**")
for q in [
    "How many leads did we get last week?",
    "How many active affiliates do we have?",
    "Total commissions paid this month",
    "List all campaigns in the fintech vertical",
    "What was our click-to-lead conversion rate last month?",
    "Top 5 affiliates by total leads",
    "Leads per day for the last 7 days",
    "Average fraud score by affiliate",
    "Total revenue by vertical this year",
]:
    st.code(q, language=None)
