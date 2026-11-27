import json, os, math, urllib.parse
from datetime import date, timedelta
import pandas as pd
import streamlit as st

st.set_page_config(page_title="AI Study Planner", page_icon="📚", layout="wide")
DATA_FILE = "data/study_plan.json"
os.makedirs("data", exist_ok=True)

# ---------- Fallback topics (jab AI key na ho) ----------
BUILTIN = {
    "math": ["Linear Equations", "Quadratic Formula", "Polynomials", "Trigonometry", "Coordinate Geometry",
             "Probability & Statistics", "Calculus Basics"],
    "science": ["Motion & Force", "Matter & Atoms", "Chemical Reactions", "Electricity", "Cells & Life Processes",
                "Energy & Waves", "Environment"],
    "comp": ["Python Basics", "Loops & Functions", "Data Structures", "OOP Concepts", "Databases & SQL",
             "Algorithms", "Web Basics"],
    "english": ["Grammar Rules", "Vocabulary", "Reading Comprehension", "Essay Writing", "Letter Writing"],
}
GENERIC = ["Basics & Fundamentals", "Core Concepts", "Important Formulas / Definitions", "Problem Solving",
           "Advanced Topics", "Previous Year Questions"]

def fallback_topics(subject, n):
    key = subject.lower()
    base = GENERIC
    for k, v in BUILTIN.items():
        if k in key or key in k:
            base = v
            break
    return [base[i % len(base)] for i in range(n)]

def ai_topics(subject, n, api_key):
    """Claude se topics maango. Fail ho to None."""
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-sonnet-4-6", max_tokens=1000,
            messages=[{"role": "user", "content":
                f"Give exactly {n} study topics for '{subject}' in logical learning order. "
                f"Reply ONLY a JSON list of strings, no markdown."}])
        txt = msg.content[0].text.replace("```json", "").replace("```", "").strip()
        out = json.loads(txt)
        return [str(x) for x in out][:n] + fallback_topics(subject, n)[len(out):n]
    except Exception as e:
        st.warning(f"AI use nahi ho paya ({subject}): {e}. Built-in topics use kiye.")
        return None

def yt_link(subject, topic):
    q = urllib.parse.quote_plus(f"{subject} {topic} tutorial")
    return f"https://www.youtube.com/results?search_query={q}"

def build_plan(user, subjects, weights, days, hours, start, api_key):
    topics = {}
    for s in subjects:
        t = ai_topics(s, days, api_key) if api_key else None
        topics[s] = t or fallback_topics(s, days)
    total_w = sum(weights[s] for s in subjects)
    tasks = []
    for d in range(days):
        for s in subjects:
            h = max(0.25, round(hours * weights[s] / total_w * 4) / 4)  # 15 min steps
            topic = "Full Revision + Mock Test" if d == days - 1 and days > 2 else topics[s][d]
            tasks.append({"id": f"{d}-{s}", "day": d + 1, "date": str(start + timedelta(days=d)),
                          "subject": s, "topic": topic, "hours": h, "done": False})
    return {"user": user, "subjects": subjects, "days": days, "hours": hours,
            "start": str(start), "tasks": tasks}

def save(plan):
    with open(DATA_FILE, "w") as f:
        json.dump(plan, f, indent=2)

def load():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE) as f:
            return json.load(f)
    return None

# ---------- UI ----------
st.title("📚 AI Study Planner")
st.caption("Your Personalized, Intelligent Learning Roadmap")

with st.sidebar:
    st.header("Step 1: Your Inputs")
    user = st.text_input("Name", "Rishabh")
    subj_txt = st.text_input("Subjects (comma se alag)", "Mathematics, Science, CompSci")
    days = st.slider("Duration (days)", 1, 30, 7)
    hours = st.slider("Daily study hours", 1.0, 12.0, 7.0, 0.5)
    start = st.date_input("Start date", date.today())
    subjects = [s.strip() for s in subj_txt.split(",") if s.strip()]
    weights = {}
    if subjects:
        st.markdown("**Difficulty / priority (1-5)**")
        for s in subjects:
            weights[s] = st.slider(s, 1, 5, 3, key=f"w_{s}")
    api_key = st.text_input("Anthropic API key (optional, AI topics ke liye)", type="password",
                            value=os.getenv("ANTHROPIC_API_KEY", ""))
    if st.button("✨ Generate My Plan", type="primary", use_container_width=True):
        if not subjects:
            st.error("Kam se kam 1 subject do.")
        else:
            with st.spinner("Plan ban raha hai..."):
                save(build_plan(user, subjects, weights, days, hours, start, api_key))
            st.success("Plan ready!")
            st.rerun()
    if st.button("🗑️ Reset plan", use_container_width=True):
        if os.path.exists(DATA_FILE):
            os.remove(DATA_FILE)
        st.rerun()

plan = load()
if not plan:
    st.info("👈 Sidebar me details bharo aur **Generate My Plan** dabao.")
    st.stop()

tasks = plan["tasks"]
df = pd.DataFrame(tasks)
done_pct = df["done"].mean() * 100
done_hours = df.loc[df["done"], "hours"].sum()

st.subheader(f"Step 2: Dashboard — {plan['user']}")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Subjects", len(plan["subjects"]))
c2.metric("Duration", f"{plan['days']} days")
c3.metric("Daily hours", plan["hours"])
c4.metric("Completed", f"{done_pct:.0f}%")
st.progress(done_pct / 100)
st.caption(f"{done_hours:.2f} / {df['hours'].sum():.2f} hours complete")

tab1, tab2, tab3 = st.tabs(["📅 Timetable & Tracker", "📈 Progress", "⬇️ Export"])

with tab1:
    changed = False
    for d in sorted(df["day"].unique()):
        day_tasks = [t for t in tasks if t["day"] == d]
        dn = sum(t["done"] for t in day_tasks)
        with st.expander(f"Day {d:02d} — {day_tasks[0]['date']}  ({dn}/{len(day_tasks)} done)",
                         expanded=(d == 1)):
            for t in day_tasks:
                a, b = st.columns([3, 2])
                new = a.checkbox(f"**{t['subject']}** — {t['topic']} ({t['hours']}h)",
                                 value=t["done"], key=t["id"])
                b.markdown(f"[▶ YouTube tutorials]({yt_link(t['subject'], t['topic'])})")
                if new != t["done"]:
                    t["done"] = new
                    changed = True
    if changed:
        save(plan)
        st.rerun()

with tab2:
    by_sub = df.groupby("subject").apply(
        lambda g: pd.Series({"Total h": g["hours"].sum(),
                             "Done h": g.loc[g["done"], "hours"].sum()}), include_groups=False)
    by_sub["Progress %"] = (by_sub["Done h"] / by_sub["Total h"] * 100).round(0)
    st.bar_chart(by_sub["Progress %"])
    st.dataframe(by_sub, use_container_width=True)
    by_day = df.groupby("day")["done"].mean().mul(100)
    st.line_chart(by_day)
    missed = df[(pd.to_datetime(df["date"]).dt.date < date.today()) & (~df["done"])]
    if len(missed):
        st.warning(f"⚠️ {len(missed)} task(s) miss ho gaye. Unhe aaj ya kal revise karo.")

with tab3:
    st.download_button("Download CSV", df.to_csv(index=False), "study_plan.csv", "text/csv")
    st.download_button("Download JSON", json.dumps(plan, indent=2), "study_plan.json")
