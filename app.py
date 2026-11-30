import streamlit as st
import io, re, uuid, datetime, html
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

st.set_page_config(page_title="Academic Writing Review", page_icon="📝", layout="wide")
st.markdown("""<style>
[data-testid="stAppViewContainer"]{background:#f7f8fb}
.block-container{max-width:1100px;padding-top:2rem}
h1,h2,h3{color:#16324f}
</style>""", unsafe_allow_html=True)

def authenticate():
    if "authenticated" not in st.session_state: st.session_state.authenticated=False
    if st.session_state.authenticated: return True
    st.title("📝 Academic Writing Review")
    st.subheader("Login")
    with st.form("login"):
        username=st.text_input("Username")
        password=st.text_input("Password",type="password")
        submitted=st.form_submit_button("Login")
    if submitted:
        users=st.secrets.get("users",{})
        if username=="admin" and password==st.secrets.get("admin_password",""):
            st.session_state.authenticated=True; st.session_state.current_user="admin"; st.session_state.is_admin=True
        elif username in users and users[username]==password:
            st.session_state.authenticated=True; st.session_state.current_user=username; st.session_state.is_admin=False
        else: st.error("Login failed. Check your username and password.")
        st.rerun()
    st.caption("Account access is configured by the app administrator.")
    return False

def extract_docx(upload):
    doc=Document(upload)
    paragraphs=[p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return paragraphs, doc

def review_text(paras):
    findings={}
    factual=re.compile(r'\b(according to|research shows|studies show|reported that|statistics|data indicate|increased|decreased|causes|results in|therefore)\b',re.I)
    citation=re.compile(r'\([^)]{2,80}\b(19|20)\d{2}\b[^)]*\)|\[\d+\]|https?://|doi:',re.I)
    for i,p in enumerate(paras):
        notes=[]
        words=p.split()
        if len(words)>=25 and factual.search(p) and not citation.search(p):
            notes.append("Check whether this factual/research claim needs a citation.")
        if len(words)>45 and not re.search(r'[.!?]["\']?$',p):
            notes.append("Check sentence boundaries and punctuation; this paragraph may contain a long sentence.")
        if len(words)>120: notes.append("Consider splitting this long paragraph into smaller paragraphs.")
        if re.search(r'\b(very|really|basically|actually|thing|stuff)\b',p,re.I):
            notes.append("Consider replacing vague or informal wording with precise terms.")
        if notes: findings[i]=notes
    return findings

def docx_report(paras,findings):
    d=Document(); d.add_heading("Writing Review Copy",0)
    d.add_paragraph("Automated prompts only. Not a plagiarism result or AI-authorship assessment.")
    for i,p in enumerate(paras):
        para=d.add_paragraph(p)
        if i in findings:
            for run in para.runs: run.font.highlight_color=WD_COLOR_INDEX.YELLOW
            d.add_paragraph("Review prompts: "+"; ".join(findings[i]))
    b=io.BytesIO(); d.save(b); return b.getvalue()

def pdf_report(paras,findings,filename,user,sid):
    b=io.BytesIO(); pdf=SimpleDocTemplate(b,pagesize=letter); styles=getSampleStyleSheet(); story=[]
    story.extend([Paragraph("Academic Writing Review",styles["Title"]),
        Paragraph(f"Filename: {html.escape(filename)} | User: {html.escape(user)} | ID: {sid}",styles["Normal"]),
        Spacer(1,12),Paragraph("This report does not compare against external sources or determine AI authorship. Suggestions are automated and should be checked.",styles["Normal"]),Spacer(1,12)])
    for i,p in enumerate(paras):
        story.append(Paragraph(f"<b>Paragraph {i+1}</b>: {html.escape(p)}",styles["BodyText"]))
        for note in findings.get(i,[]): story.append(Paragraph("<font color='#996515'><b>Review prompt:</b> "+html.escape(note)+"</font>",styles["BodyText"]))
        story.append(Spacer(1,8))
    pdf.build(story); return b.getvalue()

def save_db(record):
    try:
        cfg=st.secrets.get("supabase",{})
        if not cfg.get("url") or not cfg.get("service_key"): return False
        from supabase import create_client
        client=create_client(cfg["url"],cfg["service_key"])
        client.table("submissions").insert(record).execute()
        return True
    except Exception as e:
        st.session_state.db_error=str(e)
        return False

def get_db_records():
    try:
        cfg=st.secrets.get("supabase",{})
        if not cfg.get("url") or not cfg.get("service_key"): return None
        from supabase import create_client
        client=create_client(cfg["url"],cfg["service_key"])
        return client.table("submissions").select("*").order("submitted_at",desc=True).execute().data
    except Exception as e:
        st.session_state.db_error=str(e); return None

if not authenticate(): st.stop()
user=st.session_state.current_user
with st.sidebar:
    st.write("Logged in as:",user)
    if st.button("Log out"):
        for k in list(st.session_state.keys()): del st.session_state[k]
        st.rerun()

if st.session_state.get("is_admin"):
    st.title("🛠️ Admin Dashboard")
    records=get_db_records()
    users=st.secrets.get("users",{})
    st.metric("Configured student accounts",len(users))
    if records is not None:
        st.metric("Recorded submissions",len(records))
        st.subheader("Submission records")
        if records: st.dataframe(records,use_container_width=True)
        else: st.info("No records yet.")
    else:
        st.info("Connect Supabase to view persistent submission records. Session-independent statistics are unavailable until configured.")
    st.subheader("Configured accounts")
    st.write(list(users.keys()))
    st.caption("Passwords are not displayed. Add/remove accounts in Streamlit Cloud Secrets.")
    st.stop()

st.title("📝 Academic Writing Review")
st.write(f"Welcome, **{user}**.")
st.warning("Similarity checking and AI-authorship detection are not active in this build. It does not connect to Turnitin or any external database. AI detectors can be inaccurate; scores should not be treated as proof.")
tabs=st.tabs(["Document Review","Writing Assistant","My History","About"])

with tabs[0]:
    st.subheader("Review a Word document")
    uploaded=st.file_uploader("Upload a .docx file",type=["docx"],key="doc_upload")
    if uploaded and st.button("Review document",type="primary"):
        try:
            paras,_=extract_docx(uploaded)
            if not paras: st.error("No readable paragraph text was found.")
            else:
                findings=review_text(paras); sid="WR-"+uuid.uuid4().hex[:8].upper()
                created=datetime.datetime.now().isoformat(timespec="seconds")
                result={"submission_id":sid,"created":created,"filename":uploaded.name,"word_count":sum(len(p.split()) for p in paras),"review_count":len(findings),"findings":findings,"paras":paras,"docx":docx_report(paras,findings),"pdf":pdf_report(paras,findings,uploaded.name,user,sid)}
                st.session_state.setdefault("history",[]); st.session_state.history.insert(0,result); st.session_state.history=st.session_state.history[:20]
                st.session_state.current=result
                save_db({"submission_id":sid,"username":user,"filename":uploaded.name,"word_count":result["word_count"],"review_count":result["review_count"]})
        except Exception as e: st.error(f"Could not process document: {e}")
    result=st.session_state.get("current")
    if result:
        st.divider(); st.success("Review completed")
        c1,c2,c3=st.columns(3); c1.metric("Words",result["word_count"]); c2.metric("Paragraphs flagged for review",result["review_count"]); c3.metric("Review ID",result["submission_id"])
        st.subheader("Review prompts")
        if result["findings"]:
            for idx,notes in result["findings"].items():
                with st.expander(f"Paragraph {idx+1}"):
                    st.write(result["paras"][idx])
                    for n in notes: st.markdown("- "+n)
        else: st.info("No automated review prompts were triggered. This does not mean the document is error-free.")
        st.download_button("Download annotated Word review",result["docx"],file_name=f"Review_{result['submission_id']}.docx",mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        st.download_button("Download PDF report",result["pdf"],file_name=f"Review_{result['submission_id']}.pdf",mime="application/pdf")
        st.caption(f"{result['filename']} • {result['created']}")

with tabs[1]:
    st.subheader("Writing Assistant")
    st.caption("This offline helper offers basic formatting/phrase suggestions. It is not an AI rewrite service and does not aim to evade AI detectors.")
    text_input=st.text_area("Paste a passage",height=220,placeholder="Paste a paragraph to review.")
    if text_input:
        suggestions=[]
        replacements={" in order to ":" to ","due to the fact that ":"because ","a lot of ":"many ","very important":"important"}
        draft=text_input
        for old,new in replacements.items():
            if old.lower() in draft.lower():
                suggestions.append(f"Consider shortening or revising: “{old.strip()}” → “{new.strip()}”.")
                draft=re.sub(re.escape(old),new,draft,flags=re.I)
        if len(text_input.split())>45: suggestions.append("Consider splitting the passage if it contains multiple main ideas.")
        st.markdown("### Basic suggestions")
        if suggestions:
            for s in suggestions: st.write("•",s)
        else: st.write("No simple phrase suggestions were detected.")
        st.markdown("### Suggested phrase-level edits")
        st.text_area("Editable version",value=draft,height=180,key="assist_draft")
        st.info("Review suggestions yourself, preserve your intended meaning, and follow your institution's writing and AI-use policy.")

with tabs[2]:
    st.subheader("My History")
    history=st.session_state.get("history",[])
    records=get_db_records()
    if records is not None:
        mine=[r for r in records if r.get("username")==user]
        if mine: st.dataframe(mine,use_container_width=True)
        else: st.info("No saved database records for this account.")
    elif history:
        st.caption("Showing history from this active session only. Connect Supabase for persistent history.")
        st.dataframe([{"ID":r["submission_id"],"File":r["filename"],"Words":r["word_count"],"Review prompts":r["review_count"],"Date":r["created"]} for r in history],use_container_width=True)
    else: st.info("No reviewed documents yet.")

with tabs[3]:
    st.subheader("What is and isn't included")
    st.markdown("""
- **Writing review:** simple heuristic prompts about citations, long paragraphs, punctuation and vague wording.
- **Similarity checker:** not connected to Turnitin or any source-matching database. A real similarity API and authorization are needed.
- **AI writing indicator:** no AI-detection score is produced. AI detectors can misclassify text.
- **Writing assistant:** basic offline phrase suggestions only; no detector-evasion feature.
- **History:** session history by default; Supabase persistence is optional.
""")
