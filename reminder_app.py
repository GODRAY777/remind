import streamlit as st
import smtplib
import json
import re
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from groq import Groq
 
# ── page config ────────────────────────────────────────────────────────────────
st.set_page_config(page_title="RemindAI", page_icon="⚡", layout="centered")
 
# ── custom css ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;500&display=swap');
 
* { font-family: 'DM Sans', sans-serif; }
 
.stApp { background: #0a0a0a; color: #f0f0f0; }
 
h1, h2, h3 { font-family: 'Space Mono', monospace !important; }
 
.big-title {
  font-family: 'Space Mono', monospace;
  font-size: 2.4rem;
  font-weight: 700;
  letter-spacing: -1px;
  background: linear-gradient(90deg, #fff 60%, #555);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  margin-bottom: 0;
}
 
.sub { color: #555; font-size: 0.9rem; margin-top: 2px; margin-bottom: 2rem; }
 
div[data-testid="stFileUploader"] {
  border: 1px dashed #2a2a2a;
  border-radius: 10px;
  padding: 1rem;
  background: #111;
}
 
.stTextInput input, .stTextInput input:focus {
  background: #111 !important;
  border: 1px solid #222 !important;
  border-radius: 8px !important;
  color: #f0f0f0 !important;
}
 
.stButton button {
  background: #f0f0f0 !important;
  color: #0a0a0a !important;
  font-family: 'Space Mono', monospace !important;
  font-size: 0.8rem !important;
  border-radius: 8px !important;
  border: none !important;
  padding: 0.6rem 1.4rem !important;
  letter-spacing: 0.5px;
  transition: opacity 0.2s;
}
.stButton button:hover { opacity: 0.85; }
 
.reminder-card {
  background: #111;
  border: 1px solid #1e1e1e;
  border-radius: 10px;
  padding: 1rem 1.2rem;
  margin-bottom: 0.6rem;
}
.reminder-card .task { font-size: 0.95rem; font-weight: 500; color: #f0f0f0; }
.reminder-card .meta { font-size: 0.78rem; color: #555; margin-top: 4px; }
.pill {
  display: inline-block;
  font-family: 'Space Mono', monospace;
  font-size: 0.65rem;
  padding: 2px 8px;
  border-radius: 4px;
  margin-right: 6px;
  background: #1a1a1a;
  color: #888;
  border: 1px solid #222;
}
.sent-ok { color: #4ade80; font-family: 'Space Mono', monospace; font-size: 0.8rem; }
.err { color: #f87171; font-family: 'Space Mono', monospace; font-size: 0.8rem; }
.divider { border: none; border-top: 1px solid #1a1a1a; margin: 1.5rem 0; }
</style>
""", unsafe_allow_html=True)
 
 
# ── helpers ────────────────────────────────────────────────────────────────────
def read_file(uploaded):
    """Extract plain text from uploaded PDF or TXT."""
    if uploaded.type == "application/pdf":
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=uploaded.read(), filetype="pdf")
            return "\n".join(p.get_text() for p in doc)
        except ImportError:
            st.error("Install PyMuPDF:  pip install pymupdf")
            return ""
    return uploaded.read().decode("utf-8", errors="ignore")
 
 
def extract_reminders(text: str, api_key: str) -> list[dict]:
    """Call Groq → get structured reminders."""
    client = Groq(api_key=api_key)
    prompt = f"""
You are a reminder extraction assistant.
Read the document below and extract every actionable reminder, deadline, or follow-up.
Return ONLY a valid JSON array — no markdown, no explanation.
Each item must have exactly these keys: "task", "deadline", "context".
If a field is unknown use "—".
 
Document:
\"\"\"
{text[:6000]}
\"\"\"
"""
    res = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=1500,
    )
    raw = res.choices[0].message.content.strip()
    # strip markdown fences if present
    raw = re.sub(r"^```[a-z]*\n?|```$", "", raw, flags=re.MULTILINE).strip()
    return json.loads(raw)
 
 
def send_email(sender: str, password: str, recipient: str, reminders: list[dict]):
    """Send a clean plain-text + HTML digest email."""
    subject = f"⚡ {len(reminders)} Reminder(s) from RemindAI"
 
    rows = "\n".join(
        f"  • {r['task']}  |  {r['deadline']}  |  {r['context']}"
        for r in reminders
    )
    plain = f"Your RemindAI digest\n\n{rows}\n\n— RemindAI"
 
    html_rows = "".join(f"""
      <tr>
        <td style="padding:10px 12px;border-bottom:1px solid #1e1e1e;color:#f0f0f0">{r['task']}</td>
        <td style="padding:10px 12px;border-bottom:1px solid #1e1e1e;color:#888;font-family:monospace;font-size:12px">{r['deadline']}</td>
        <td style="padding:10px 12px;border-bottom:1px solid #1e1e1e;color:#666;font-size:12px">{r['context']}</td>
      </tr>""" for r in reminders)
 
    html = f"""
    <div style="background:#0a0a0a;padding:32px;font-family:'DM Sans',sans-serif;max-width:580px;margin:auto">
      <p style="font-family:monospace;font-size:22px;font-weight:700;color:#f0f0f0;margin-bottom:4px">⚡ RemindAI</p>
      <p style="color:#555;font-size:13px;margin-top:0">Your document digest — {len(reminders)} item(s)</p>
      <table width="100%" cellspacing="0" style="border:1px solid #1e1e1e;border-radius:8px;overflow:hidden;margin-top:20px">
        <thead>
          <tr style="background:#111">
            <th style="padding:10px 12px;text-align:left;color:#555;font-size:11px;font-family:monospace;text-transform:uppercase">Task</th>
            <th style="padding:10px 12px;text-align:left;color:#555;font-size:11px;font-family:monospace;text-transform:uppercase">Deadline</th>
            <th style="padding:10px 12px;text-align:left;color:#555;font-size:11px;font-family:monospace;text-transform:uppercase">Context</th>
          </tr>
        </thead>
        <tbody>{html_rows}</tbody>
      </table>
      <p style="color:#333;font-size:11px;margin-top:24px">sent by RemindAI · groq-powered</p>
    </div>"""
 
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html, "html"))
 
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as srv:
        srv.login(sender, password)
        srv.sendmail(sender, recipient, msg.as_string())
 
 
# ── ui ─────────────────────────────────────────────────────────────────────────
st.markdown('<p class="big-title">RemindAI ⚡</p>', unsafe_allow_html=True)
st.markdown('<p class="sub">drop a doc. get reminders. shoot an email.</p>', unsafe_allow_html=True)
 
# sidebar creds
with st.sidebar:
    st.markdown("### config")
    groq_key  = st.text_input("Groq API key",    type="password", placeholder="gsk_...")
    gmail_add = st.text_input("Gmail address",    placeholder="you@gmail.com")
    gmail_pwd = st.text_input("Gmail app password", type="password", placeholder="xxxx xxxx xxxx xxxx")
    st.caption("Use a Gmail [App Password](https://myaccount.google.com/apppasswords), not your real password.")
 
st.markdown('<hr class="divider">', unsafe_allow_html=True)
 
# upload
uploaded = st.file_uploader("upload document", type=["pdf", "txt"], label_visibility="collapsed")
 
if uploaded and groq_key:
    with st.spinner("reading doc..."):
        text = read_file(uploaded)
 
    if not text.strip():
        st.markdown('<p class="err">could not read file.</p>', unsafe_allow_html=True)
        st.stop()
 
    with st.spinner("extracting reminders via groq..."):
        try:
            reminders = extract_reminders(text, groq_key)
        except Exception as e:
            st.markdown(f'<p class="err">groq error: {e}</p>', unsafe_allow_html=True)
            st.stop()
 
    if not reminders:
        st.markdown('<p class="err">no reminders found in this doc.</p>', unsafe_allow_html=True)
        st.stop()
 
    st.markdown(f"**{len(reminders)} reminder(s) found**")
    st.markdown("")
 
    for r in reminders:
        st.markdown(f"""
        <div class="reminder-card">
          <div class="task">{r.get('task','—')}</div>
          <div class="meta">
            <span class="pill">deadline</span>{r.get('deadline','—')} &nbsp;
            <span class="pill">context</span>{r.get('context','—')}
          </div>
        </div>""", unsafe_allow_html=True)
 
    st.markdown('<hr class="divider">', unsafe_allow_html=True)
 
    to_email = st.text_input("send digest to →", placeholder="recipient@email.com")
 
    if st.button("SHOOT EMAIL ⚡"):
        if not (gmail_add and gmail_pwd):
            st.markdown('<p class="err">add gmail creds in the sidebar.</p>', unsafe_allow_html=True)
        elif not to_email:
            st.markdown('<p class="err">enter a recipient email.</p>', unsafe_allow_html=True)
        else:
            with st.spinner("sending..."):
                try:
                    send_email(gmail_add, gmail_pwd, to_email, reminders)
                    st.markdown(f'<p class="sent-ok">✓ sent {len(reminders)} reminders to {to_email}</p>', unsafe_allow_html=True)
                except Exception as e:
                    st.markdown(f'<p class="err">email error: {e}</p>', unsafe_allow_html=True)
 
elif uploaded and not groq_key:
    st.markdown('<p class="err">add your groq api key in the sidebar first.</p>', unsafe_allow_html=True)
 