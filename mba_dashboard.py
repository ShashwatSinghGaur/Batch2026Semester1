import re
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="MBA Result Analytics Dashboard", layout="wide")
st.title("MBA Result Analytics Dashboard")
st.markdown("Batch 2026-28, Semester I: analysis of all MBA divisions")

FILE_PATH = "MBA_2026-28_Sem1_All_Divisions.xlsx"

# Every subject is mandatory this year. A subject with CA and ETE is failed if
# either is below 25. A CA-only subject is failed below half of its maximum.
PASS_CA = 25
PASS_ETE = 25


@st.cache_data
def load_data():
    df = pd.read_excel(FILE_PATH, sheet_name="Result")
    info = pd.read_excel(FILE_PATH, sheet_name="Subjects").set_index("Code")
    return df, info


def convert_marks(value):
    """Handles XX and UM (count as 0) and grace marks such as 17@8 or 6^19."""
    if pd.isna(value) or str(value).strip().upper() in ("XX", "UM"):
        return 0
    return sum(int(float(part)) for part in re.split(r"[@^]", str(value).strip()))


df, info = load_data()
SUBJECTS = list(info.index)
CA_ONLY = set(info[info["ETE"] == "No"].index)
MAX_MARKS = {s: 100 for s in SUBJECTS}
MAX_MARKS.update({"AIFMAN": 50, "PPPU": 50})

df["GPA"] = pd.to_numeric(df["GPA"], errors="coerce")
subject_columns = [c for c in df.columns if c.endswith(("_CA", "_ETE"))]
for col in subject_columns:
    df[col] = df[col].apply(convert_marks)


def subject_total(data, s):
    return data[f"{s}_CA"] + (0 if s in CA_ONLY else data[f"{s}_ETE"])


def subject_failed(data, s):
    if s in CA_ONLY:
        return data[f"{s}_CA"] < MAX_MARKS[s] / 2
    return (data[f"{s}_CA"] < PASS_CA) | (data[f"{s}_ETE"] < PASS_ETE)


# Computed once for all students, so both pages can use it
for s in SUBJECTS:
    df[f"{s}_Total"] = subject_total(df, s)
df["Failed_Subjects"] = sum(subject_failed(df, s).astype(int) for s in SUBJECTS)

page = st.sidebar.radio("Select Page", ["Dashboard Analytics", "Student Analytics"])

st.sidebar.header("Filters")
divisions = sorted(df["Division"].unique())
selected = st.sidebar.multiselect("Select Division", divisions, default=divisions)
filtered_df = df[df["Division"].isin(selected)].copy()

if filtered_df.empty:
    st.warning("Select at least one division in the sidebar.")
    st.stop()


def bar(data, x, y, title, **kwargs):
    fig = px.bar(data, x=x, y=y, text_auto=".3~g", title=title, **kwargs)
    if x == "Division":
        fig.update_xaxes(type="category")
    st.plotly_chart(fig, use_container_width=True)


if page == "Dashboard Analytics":

    pass_percent = round((filtered_df["Result"] == "Yes").mean() * 100, 2)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Students", len(filtered_df))
    c2.metric("Average GPA", round(filtered_df["GPA"].mean(), 2))
    c3.metric("Pass Percentage", f"{pass_percent}%")
    c4.metric("Highest GPA", filtered_df["GPA"].max())
    st.caption("Average GPA includes unsuccessful students, whose GPA is 0.")
    st.divider()

    st.subheader("Division-wise Average GPA")
    division_gpa = (filtered_df.groupby("Division")["GPA"].mean()
                    .reset_index().sort_values("GPA", ascending=False))
    bar(division_gpa, "Division", "GPA", "Average GPA by Division")

    st.subheader("Best Performing Division")
    best = division_gpa.iloc[0]
    st.success(f"Division {int(best['Division'])} has the highest average GPA "
               f"of {best['GPA']:.2f}")

    st.subheader("Subject-wise Average Marks by Division")
    col = st.selectbox("Select Subject", subject_columns)
    st.caption(info.loc[col.rsplit("_", 1)[0], "Subject"])
    bar(filtered_df.groupby("Division")[col].mean().reset_index(),
        "Division", col, f"{col}: average marks by division")

    st.subheader("Top 80 Students")
    st.dataframe(
        filtered_df.sort_values("GPA", ascending=False)
        [["Roll No.", "Name", "Division", "GPA"]].head(80),
        use_container_width=True, hide_index=True)

    st.subheader("Pass vs Fail Analysis")
    pass_fail = filtered_df["Result"].value_counts().reset_index()
    pass_fail.columns = ["Result", "Count"]
    st.plotly_chart(px.pie(pass_fail, names="Result", values="Count",
                           title="Pass vs Fail Distribution"),
                    use_container_width=True)

    st.subheader("Highest Scoring Division per Subject")
    summary = []
    for s in SUBJECTS:
        avg = filtered_df.groupby("Division")[f"{s}_Total"].mean()
        summary.append({"Subject": info.loc[s, "Subject"],
                        "Top Division": avg.idxmax(),
                        "Average Marks": round(avg.max(), 2),
                        "Out of": MAX_MARKS[s]})
    st.dataframe(pd.DataFrame(summary), use_container_width=True, hide_index=True)

    st.subheader("Failure Analytics")
    unsuccessful = (filtered_df[filtered_df["Result"] == "No"]
                    .groupby("Division").size()
                    .reset_index(name="Unsuccessful Students")
                    .sort_values("Unsuccessful Students", ascending=False))
    bar(unsuccessful, "Division", "Unsuccessful Students",
        "Number of Unsuccessful Students by Division")

    st.subheader("Students with Highest Failed Subjects")
    st.dataframe(
        filtered_df[["Name", "Division", "Failed_Subjects", "GPA"]]
        .sort_values("Failed_Subjects", ascending=False).head(20),
        use_container_width=True, hide_index=True)

    fails = pd.DataFrame([{
        "Subject": s,
        "Enrolled Students": len(filtered_df),
        "Failed Students": int(subject_failed(filtered_df, s).sum()),
        "Failure %": round(subject_failed(filtered_df, s).mean() * 100, 2),
    } for s in SUBJECTS]).sort_values("Failure %", ascending=False)
    bar(fails, "Subject", "Failure %", "Subject Failure %")
    worst = fails.iloc[0]
    st.error(f"Most difficult subject: **{info.loc[worst['Subject'], 'Subject']}** "
             f"with {worst['Failure %']}% failure rate "
             f"({worst['Failed Students']} of {worst['Enrolled Students']} students).")

    st.subheader("GPA Distribution")
    st.plotly_chart(px.histogram(filtered_df, x="GPA", nbins=20,
                                 title="Distribution of GPA"),
                    use_container_width=True)

    st.subheader("AI-style Academic Recommendations")
    # Percentages, because subjects have different maximum marks
    means = {s: filtered_df[f"{s}_Total"].mean() / MAX_MARKS[s] for s in SUBJECTS}
    recs = [
        f"Students are weakest in **{info.loc[min(means, key=means.get), 'Subject']}**. "
        "Additional academic support is recommended.",
        f"Strongest overall performance observed in "
        f"**{info.loc[max(means, key=means.get), 'Subject']}**.",
        f"Division **{int(division_gpa.iloc[-1]['Division'])}** requires mentoring: "
        "lowest average GPA.",
        "Overall pass percentage is below 75%. Faculty intervention is recommended."
        if pass_percent < 75 else
        "Overall academic performance is healthy across divisions.",
    ]
    for rec in recs:
        st.info(rec)

    st.subheader("Download Filtered Dataset")
    st.download_button("Download CSV",
                       filtered_df.to_csv(index=False).encode("utf-8"),
                       "filtered_mba_results.csv", "text/csv")
    st.divider()
    st.caption("MBA Result Analytics Dashboard")

else:
    st.title("Student Analytics Portal")
    division = st.selectbox("Select Division", sorted(filtered_df["Division"].unique()))
    group = filtered_df[filtered_df["Division"] == division].copy()

    labels = {r["Roll No."]: f"{r['Name']} ({r['Roll No.']})"
              for _, r in group.sort_values("Name").iterrows()}
    roll = st.selectbox("Select Student", list(labels), format_func=labels.get)
    student = group[group["Roll No."] == roll].iloc[0]
    name = student["Name"]
    failed = int(student["Failed_Subjects"])

    st.subheader(f"Student Report : {name}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("GPA", student["GPA"])
    c2.metric("Division", int(student["Division"]))
    c3.metric("Result", student["Result"])
    c4.metric("Failed Subjects", failed)

    st.subheader("Subject-wise Performance")
    subject_df = pd.DataFrame([{
        "Subject": s,
        "CA": student[f"{s}_CA"],
        "ETE": None if s in CA_ONLY else student[f"{s}_ETE"],
        "Total": student[f"{s}_Total"],
        "Out of": MAX_MARKS[s],
        "Percentage": round(student[f"{s}_Total"] / MAX_MARKS[s] * 100, 1),
        "Result": "FAIL" if subject_failed(student, s) else "PASS",
    } for s in SUBJECTS])
    st.dataframe(subject_df, use_container_width=True, hide_index=True)
    bar(subject_df, "Subject", "Total", "Student Subject-wise Total Marks")

    st.subheader("Comparison with Division Average")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=SUBJECTS, y=subject_df["Total"], name="Student"))
    fig.add_trace(go.Bar(x=SUBJECTS, name="Division Average",
                         y=[round(group[f"{s}_Total"].mean(), 2) for s in SUBJECTS]))
    fig.update_layout(barmode="group", title="Student vs Division Average")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Student Rank")
    if student["Result"] == "Yes":
        rank = int((group["GPA"] > student["GPA"]).sum()) + 1
        st.success(f"{name} is ranked #{rank} in Division {int(division)}")
    else:
        st.info("No rank: the result is unsuccessful, so the GPA is 0.")

    st.subheader("Strengths & Weaknesses")
    best = subject_df.loc[subject_df["Percentage"].idxmax()]
    weak = subject_df.loc[subject_df["Percentage"].idxmin()]
    st.info(f"Strongest Subject: {info.loc[best['Subject'], 'Subject']} "
            f"({best['Total']} of {best['Out of']})")
    st.warning(f"Weakest Subject: {info.loc[weak['Subject'], 'Subject']} "
               f"({weak['Total']} of {weak['Out of']})")

    st.subheader("Failed Subjects")
    failed_df = subject_df[subject_df["Result"] == "FAIL"]
    if failed_df.empty:
        st.success("No failed subjects")
    else:
        st.dataframe(failed_df, use_container_width=True, hide_index=True)

    st.subheader("AI Recommendations")
    gpa = student["GPA"]
    recs = ["Excellent academic performance." if gpa >= 8 else
            "Good performance with improvement scope." if gpa >= 6 else
            "Student requires academic mentoring."]
    if failed > 0:
        recs.append(f"Student has failed in {failed} subject(s).")
    recs.append(f"Focus more on {info.loc[weak['Subject'], 'Subject']}.")
    recs.append(f"Maintain strong performance in {info.loc[best['Subject'], 'Subject']}.")
    for rec in recs:
        st.info(rec)
