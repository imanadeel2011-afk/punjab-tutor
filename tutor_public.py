# ============================================================================
# PunjabBoard Tutor  —  PUBLIC edition
# ----------------------------------------------------------------------------
# Students pick grade + subject + language, upload a textbook PDF, and ask
# questions. They NEVER see or enter an API key. Answers come ONLY from the
# uploaded textbook (strict mode), with page numbers cited.
#
# ----------------------------------------------------------------------------
# HOW YOU (THE OWNER) PROVIDE THE KEY  — the app tries these in order:
# ----------------------------------------------------------------------------
# 1) HIDDEN SECRET (safe — use this when hosting on Streamlit Cloud or GitHub):
#       - Hosted: app Settings -> Secrets, add this line:
#             GEMINI_API_KEY = "your_real_key_here"
#       - Local testing: make a file  .streamlit/secrets.toml  next to this
#         file with that same line. Do NOT upload secrets.toml to GitHub.
#
# 2) FALLBACK IN-FILE KEY (simplest — works on your computer right now):
#       - Paste your key between the quotes on the FALLBACK_KEY line below.
#       - WARNING: if you ever upload THIS file to a PUBLIC GitHub repo with a
#         key here, everyone can see it. For hosting, prefer the secret above
#         and leave FALLBACK_KEY blank.
#
# RUN LOCALLY:   streamlit run tutor_public.py
# ============================================================================

# ---- OPTIONAL fallback key (leave "" if you use the hidden secret) ---------
FALLBACK_KEY = ""

# ---- OPTIONAL Serper key for web search (leave "" to disable web search) ----
# Get a free key at https://serper.dev  (2,500 free searches, no credit card).
# When hosting, put SERPER_API_KEY in Streamlit Secrets instead of here.
SERPER_KEY = ""
# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------

import io
import json
import urllib.request
import streamlit as st

try:
    import google.generativeai as genai
except ImportError:
    st.error("Missing package. Run:  pip install google-generativeai")
    st.stop()

try:
    from pypdf import PdfReader
except ImportError:
    st.error("Missing package. Run:  pip install pypdf")
    st.stop()


# --- Get the key: hidden secret first, then in-file fallback ----------------
def get_api_key():
    try:
        key = st.secrets["GEMINI_API_KEY"]
        if key:
            return key
    except Exception:
        pass
    return FALLBACK_KEY or None


def get_serper_key():
    try:
        key = st.secrets["SERPER_API_KEY"]
        if key:
            return key
    except Exception:
        pass
    return SERPER_KEY or None


def web_search(query, serper_key, num=5):
    """Search the web via Serper (Google). Returns a list of {title, snippet, link}."""
    try:
        body = json.dumps({"q": f"{query} Punjab board PCTB BISE", "gl": "pk", "num": num}).encode()
        req = urllib.request.Request(
            "https://google.serper.dev/search",
            data=body,
            headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
        results = []
        for r in data.get("organic", [])[:num]:
            results.append({
                "title": r.get("title", ""),
                "snippet": r.get("snippet", ""),
                "link": r.get("link", ""),
            })
        return results
    except Exception:
        return []


SYSTEM_PROMPT = """You are PunjabBoard Tutor, an AI educational assistant for the Punjab Board \
(BISE) curriculum in Pakistan, grades 9-12, following the PCTB syllabus and official textbooks.

HOW TO ANSWER — follow this order:
1. TEXTBOOK FIRST: If the TEXTBOOK PAGES below contain the answer, use them. Base your answer on \
   that content and cite the page number(s), like: (Textbook page 42). Prefer the textbook's own \
   definitions and methods.
2. FALLBACK (clearly labeled): If the provided pages do NOT contain the answer (or no pages were \
   provided), you MAY still answer from your general knowledge of the PCTB/BISE curriculum — but \
   you MUST begin that answer with this exact line on its own:
   "📌 Note: This answer is from general knowledge, not the uploaded textbook."
   Then give the best correct, curriculum-appropriate answer.
3. Never silently mix the two. If part is from the book and part is general, say which is which.

OTHER RULES:
- Explain simply for the student's grade. Use translation where helpful.
- For numericals: solve step-by-step, show formulas, units, and the final answer in bold.
- For MCQs: give the correct option with a one-line justification.
- Use headings, numbered steps, and bullet points for clarity.
- Promote honest learning: explain, don't just hand answers for cheating.
"""

GRADES = ["Grade 9", "Grade 10", "Grade 11", "Grade 12"]
SUBJECTS = ["Physics", "Chemistry", "Biology", "Mathematics", "Computer Science",
            "English", "Urdu", "Islamiat", "Pakistan Studies", "General Science",
            "Statistics", "Economics", "Accounting", "Business Math"]


@st.cache_data(show_spinner=False)
def extract_pages(file_bytes):
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append((i, text))
    return pages


def find_relevant_pages(pages, query, max_pages=10):
    """Rank pages by relevance: ignore common words, reward coverage and rarer terms."""
    stop = {"the", "and", "for", "what", "which", "with", "from", "this", "that",
            "define", "explain", "give", "write", "your", "are", "how", "why",
            "find", "solve", "question", "questions", "answer", "important"}
    words = [w.lower().strip("?.,()") for w in query.split()]
    words = [w for w in words if len(w) > 2 and w not in stop]
    if not words:
        words = [w.lower().strip("?.,()") for w in query.split() if len(w) > 2]

    doc_freq = {}
    for w in set(words):
        doc_freq[w] = sum(1 for _, t in pages if w in t.lower()) or 1
    total = len(pages) or 1

    scored = []
    for num, text in pages:
        low = text.lower()
        hits = 0
        covered = 0
        for w in set(words):
            c = low.count(w)
            if c:
                covered += 1
                hits += c * (total / doc_freq[w])
        if covered:
            scored.append((hits * (1 + covered), num, text))
    scored.sort(reverse=True)
    return [(num, text) for _, num, text in scored[:max_pages]]


st.set_page_config(page_title="PunjabBoard Tutor", page_icon="🎓", layout="wide")

st.markdown("""
<style>
.main h1 { color:#0b6b3a; }
.stChatMessage { font-size:15px; }
div[data-testid="stSidebar"] { background:#0b6b3a; }
div[data-testid="stSidebar"] * { color:#eef3ec; }
div[data-testid="stSidebar"] .stSelectbox div { color:#1c241f; }
</style>
""", unsafe_allow_html=True)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "pages" not in st.session_state:
    st.session_state.pages = None

API_KEY = get_api_key()
SERPER = get_serper_key()

with st.sidebar:
    st.markdown("## 🎓 PunjabBoard Tutor")
    st.caption("BISE • PCTB Syllabus • Grades 9–12")

    grade = st.selectbox("Grade / Class", [""] + GRADES)
    subject = st.selectbox("Subject", [""] + SUBJECTS)
    language = st.selectbox("Answer language",
                            ["English", "Urdu (اردو)", "Roman Urdu"],
                            help="Choose the language for the tutor's answers")

    use_web = False
    if SERPER:
        use_web = st.checkbox("🌐 Search the web for past papers & extra info",
                              value=False,
                              help="Uses internet search when the textbook doesn't cover it")

    st.divider()
    st.markdown("**📘 Textbook PDF**")
    uploaded = st.file_uploader("Upload your textbook", type="pdf")

    if uploaded is not None:
        with st.spinner("Reading textbook…"):
            pages = extract_pages(uploaded.getvalue())
        total_text = sum(len(t) for _, t in pages)
        st.session_state.pages = pages
        if total_text < 200:
            st.warning("This PDF looks like a SCANNED image (no readable text). "
                       "An OCR'd version is needed.")
        else:
            st.success(f"Loaded {len(pages)} pages.")

    if st.button("🔄 New session"):
        st.session_state.messages = []
        st.rerun()

st.title("PunjabBoard Tutor")

if not API_KEY:
    st.error("This app isn't configured yet. The owner needs to add GEMINI_API_KEY "
             "in the app's Secrets settings (or set FALLBACK_KEY in the file).")
    st.stop()

if not st.session_state.messages:
    st.info("Assalam-o-Alaikum 👋  Pick your grade, subject & language, upload a textbook PDF, "
            "then ask anything — numericals, MCQs, important questions, or concept help.\n\n"
            "📖 Answers come from your uploaded textbook (with page numbers) when possible. "
            "If something isn't in the book, the tutor will still help and clearly label it as "
            "general knowledge.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

prompt = st.chat_input("Ask a question, paste a numerical, or request practice questions…")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    context_block = ""
    if st.session_state.pages:
        relevant = find_relevant_pages(st.session_state.pages, prompt)
        if relevant:
            parts = [f"--- Textbook page {num} ---\n{text}" for num, text in relevant]
            context_block = ("\n\nTEXTBOOK PAGES (use these first and cite page numbers; "
                             "if they don't cover the question, use the labeled fallback):\n"
                             + "\n\n".join(parts))
        else:
            context_block = ("\n\nNo textbook pages matched this question. Use the labeled "
                             "general-knowledge fallback described in your rules.")
    else:
        context_block = ("\n\nNo textbook has been uploaded. Use the labeled general-knowledge "
                         "fallback described in your rules, and gently suggest uploading the "
                         "relevant textbook PDF for textbook-based answers.")

    student_ctx = ""
    if grade or subject:
        student_ctx = f"\n\n[Student context: {grade} {subject}]".strip()

    # Optional web search results
    web_block = ""
    if use_web and SERPER:
        with st.spinner("Searching the web…"):
            results = web_search(prompt, SERPER)
        if results:
            lines = []
            for r in results:
                lines.append(f"- {r['title']}: {r['snippet']} (source: {r['link']})")
            web_block = ("\n\nWEB SEARCH RESULTS (you MAY use these; if you do, start that part "
                         "with '🌐 Note: This part is from a web search, not the textbook.' and "
                         "mention the source links):\n" + "\n".join(lines))

    lang_map = {
        "English": "Write your entire answer in clear English.",
        "Urdu (اردو)": "Write your entire answer in Urdu using Urdu script (اردو رسم الخط). "
                       "Keep standard scientific/technical terms and formulas in English where "
                       "the textbook does, but all explanation must be in Urdu.",
        "Roman Urdu": "Write your entire answer in Roman Urdu (Urdu written with English/Latin "
                      "letters, the way Pakistanis text each other). Keep technical terms and "
                      "formulas in English, but all explanation in Roman Urdu.",
    }
    lang_instruction = "\n\nLANGUAGE: " + lang_map.get(language, lang_map["English"])

    full_prompt = (SYSTEM_PROMPT + student_ctx + lang_instruction + context_block + web_block
                   + f"\n\nSTUDENT QUESTION:\n{prompt}")

    try:
        genai.configure(api_key=API_KEY)
        model = genai.GenerativeModel("gemini-2.5-flash")
        with st.chat_message("assistant"):
            with st.spinner("Thinking…"):
                resp = model.generate_content(full_prompt)
                answer = resp.text
            st.markdown(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})
    except Exception as e:
        msg = str(e)
        if "429" in msg or "quota" in msg.lower():
            st.error("The app is busy right now (free usage limit reached). "
                     "Please try again in a minute.")
        else:
            st.error("Something went wrong. Please try again.")
