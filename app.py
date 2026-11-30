    story.append(Spacer(1, 12))
    story.append(Paragraph("This report contains automated writing-review prompts only. It is not a plagiarism score, source verification, or AI-authorship assessment.", styles["BodyText"]))
    story.append(Spacer(1, 14))
    if not findings:
        story.append(Paragraph("No review prompts were triggered by the app's simple heuristics. This does not guarantee the document is error-free.", styles["BodyText"]))
    for idx, (text, _) in enumerate(paragraphs):
        escaped_text = html.escape(text).replace("\n", "<br/>")
        story.append(Paragraph(f"<b>Paragraph {idx+1}</b>: {escaped_text}", styles["BodyText"]))
        for note in findings.get(idx, []):
            story.append(Paragraph("<b>Review prompt:</b> " + html.escape(note), styles["ReviewNote"]))
        story.append(Spacer(1, 9))
    pdf.build(story)
    return buf.getvalue()


def build_result(upload):
    paragraphs = extract_paragraphs(upload)
    findings = {i: review_paragraph(text) for i, (text, _) in enumerate(paragraphs)}
    findings = {i: notes for i, notes in findings.items() if notes}
    full_text = "\n".join(text for text, _ in paragraphs)
    word_count = len(re.findall(r"\b\w+\b", full_text))
    sid = "WR-" + uuid.uuid4().hex[:8].upper()
    created = datetime.datetime.now().strftime("%B %d, %Y at %I:%M %p")
    user = st.session_state.get("current_user", "User")
    docx_bytes = make_annotated_docx(paragraphs, findings, upload.name)
    pdf_bytes = make_pdf(paragraphs, findings, upload.name, user, sid, created)
    return {"paragraphs": paragraphs, "findings": findings, "word_count": word_count, "submission_id": sid, "created": created, "filename": upload.name, "docx": docx_bytes, "pdf": pdf_bytes, "review_count": len(findings)}


if not authenticate():
    st.stop()

current_user = st.session_state.get("current_user", "User")
with st.sidebar:
    st.markdown(f"### 👤 {current_user}")
    st.caption("Writing review prototype")
    if st.button("Logout", use_container_width=True):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if st.session_state.get("is_admin", False):
    st.title("🛠️ Admin Dashboard")
    st.warning("This prototype does not store a global submission log or uploaded documents. It only retains records in each active session.")
    tab1, tab2 = st.tabs(["Overview", "Configured users"])
    with tab1:
        st.metric("Configured student accounts", len(st.secrets.get("users", {})))
        st.markdown("### App capabilities")
        st.write("• Paragraph-level heuristic writing review")
        st.write("• Highlighted Word report and PDF report")
        st.write("• Session-only student history")
        st.write("• No external source matching or AI-authorship scoring")
    with tab2:
        st.markdown("### Usernames")
        users = st.secrets.get("users", {})
        if users:
            for name in users.keys():
                st.write(f"- {name}")
        else:
            st.info("No student users configured in Secrets.")
        st.caption("Passwords are not displayed.")
    st.stop()

st.title("📝 Writing Review Checker")
st.markdown(f"### Welcome, {current_user}!")
st.info("Upload a DOCX for basic writing and citation-review prompts. This tool does not check against external databases or detect AI authorship.")

uploaded = st.file_uploader("Upload a Word document (.docx)", type=["docx"])
if uploaded:
    st.success(f"Uploaded: {uploaded.name}")
    if st.button("Review document", type="primary", use_container_width=True):
        with st.spinner("Reviewing paragraphs…"):
            try:
                result = build_result(uploaded)
                st.session_state.setdefault("history", [])
                st.session_state.history.insert(0, result)
                st.session_state.history = st.session_state.history[:10]
                st.session_state.current_result = result
            except Exception as exc:
                st.error(f"Could not process document: {exc}")

result = st.session_state.get("current_result")
if result:
    st.divider()
    st.success("Review completed")
    c1, c2, c3 = st.columns(3)
    c1.metric("Word count", result["word_count"])
    c2.metric("Paragraphs needing review", result["review_count"])
    c3.metric("Submission ID", result["submission_id"])
    st.markdown("### Download reports")
    c1, c2 = st.columns(2)
    with c1:
        st.download_button("📄 Highlighted Word document", data=result["docx"], file_name=f"Writing_Review_{result['submission_id']}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)
    with c2:
        st.download_button("📕 Review PDF", data=result["pdf"], file_name=f"Writing_Review_{result['submission_id']}.pdf", mime="application/pdf", use_container_width=True)
    st.caption(f"Processed: {result['created']} | {result['filename']}")
    st.markdown("### Passage review")
    if not result["findings"]:
        st.success("No review prompts were triggered. This is not a guarantee that the document is error-free.")
    for i, (text, _) in enumerate(result["paragraphs"]):
        notes = result["findings"].get(i, [])
        with st.expander(f"Paragraph {i+1}" + (" — needs review" if notes else ""), expanded=bool(notes)):
            st.write(text)
            if notes:
                for note in notes:
                    st.markdown(f"<div class='review-card'>🟠 {html.escape(note)}</div>", unsafe_allow_html=True)
            else:
                st.caption("No heuristic review prompt for this paragraph.")

with st.expander("My recent session history"):
    history = st.session_state.get("history", [])
    if not history:
        st.caption("Your history will appear here during this session.")
    else:
        for item in history:
            st.write(f"**{item['submission_id']}** — {item['filename']} — {item['created']} — {item['review_count']} paragraph(s) flagged for review")

st.divider()
st.caption("Writing Review Checker | Automated suggestions may be inaccurate. Review your work and citations carefully.")
