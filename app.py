import streamlit as st
import io, re, uuid, datetime, html
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

st.set_page_config(page_title="Writing Review Checker", page_icon="📝", layout="wide")

st.markdown("""<style>
.block-container{padding-top:2rem;max-width:1150px}
.review-card{border-left:5px solid #D97706;background:#FFF7E6;padding:1rem;border-radius:8px;margin:.5rem 0}
.small-muted{color:#64748b;font-size:.9rem}
</style>""", unsafe_allow_html=True)

# This app provides transparent writing/citation review prompts only.
# It does NOT compare against external sources or determine AI authorship.
CITATION_RE = re.compile(r"\([^()]*\b(?:19|20)\d{2}\b[^()]*\)|\[[0-9,\- ]+\]|\b(?:et al\.|doi:|https?://)", re.I)
FACTUAL_CUES = re.compile(r"\b(?:according to|research shows|studies show|study found|reported that|data indicate|results showed|the literature|previous studies|significantly|therefore|thus|consequently|in recent years)\b", re.I)


def authenticate():
    if st.session_state.get("authenticated"):
        return True
    st.title("📝 Writing Review Checker")
    st.subheader("Login")
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login", use_container_width=True)
    if submitted:
        users = st.secrets.get("users", {})
        admin_pw = st.secrets.get("admin_password", "")
        if username == "admin" and admin_pw and password == admin_pw:
            st.session_state.authenticated = True
            st.session_state.current_user = "admin"
            st.session_state.is_admin = True
            st.rerun()
        elif username in users and password == users[username]:
            st.session_state.authenticated = True
            st.session_state.current_user = username
            st.session_state.is_admin = False
            st.rerun()
        else:
            st.error("Incorrect username or password.")
    st.info("For access, contact your instructor.")
    return False


def extract_paragraphs(upload):
    doc = Document(upload)
    return [(p.text, p.style.name if p.style else "Normal") for p in doc.paragraphs if p.text.strip()]


def review_paragraph(text):
    suggestions = []
    words = re.findall(r"\b\w+\b", text)
    if len(words) >= 25 and FACTUAL_CUES.search(text) and not CITATION_RE.search(text):
        suggestions.append("Consider checking whether this factual or research-related statement needs a citation.")
    if len(words) > 45 and not re.search(r"[.!?][\"')\]]?$", text.strip()):
        suggestions.append("Check whether this paragraph contains an incomplete sentence or needs punctuation.")
    if len(words) > 120:
        suggestions.append("Consider splitting this long paragraph into smaller paragraphs for readability.")
    if text.count("(") != text.count(")"):
        suggestions.append("Check whether parentheses are properly paired.")
    return suggestions


def make_annotated_docx(paragraphs, findings, filename):
    doc = Document()
    doc.add_heading("Writing Review Copy", 0)
    doc.add_paragraph(f"Original filename: {filename}")
    doc.add_paragraph("Review prompts are heuristic suggestions only. They do not establish plagiarism, misconduct, or AI authorship.")
    for idx, (text, style) in enumerate(paragraphs):
        p = doc.add_paragraph(style=style if style in [s.name for s in doc.styles] else "Normal")
        run = p.add_run(text)
        if findings.get(idx):
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
            note = doc.add_paragraph()
            nr = note.add_run("REVIEW PROMPT: " + " ".join(findings[idx]))
            nr.italic = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_pdf(paragraphs, findings, filename, user, submission_id, created):
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter, rightMargin=45, leftMargin=45, topMargin=45, bottomMargin=45)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReviewNote", parent=styles["BodyText"], textColor=colors.HexColor("#9A6700"), spaceAfter=8))
    story = [Paragraph("Writing Review Report", styles["Title"]), Spacer(1, 10)]
    metadata = f"File: {html.escape(filename)}<br/>User: {html.escape(user)}<br/>Submission ID: {submission_id}<br/>Generated: {created}"
    story.append(Paragraph(metadata, styles["Normal"]))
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
