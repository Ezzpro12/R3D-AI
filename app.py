import os, io, re, base64, json, uuid
import streamlit as st
from types import SimpleNamespace
from PIL import Image, ImageOps
from groq import Groq
from ddgs import DDGS

GROQ_KEY = st.secrets["GROQ_API_KEY"]
VISION_MODEL = "qwen/qwen3.8-27b"
TEXT_MODEL = "openai/gpt-oss-120b"

user_avatar = "👤"
model_icon = "logo.png" if os.path.exists("logo.png") else "🔴"
st.set_page_config(page_title="R3D AI", page_icon=model_icon)
st.markdown("""<style>
[data-testid="stToolbarActions"], [data-testid="stMainMenu"] {display: none;}
.stButton button, .stFormSubmitButton button {border-radius: 12px; transition: 0.2s;}
.stButton button:hover {border-color: #ff3b4e; transform: translateY(-1px);}
section[data-testid="stSidebar"] {border-right: 1px solid #3a1a1f;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 16px;}
</style>""", unsafe_allow_html=True)

col1, col2 = st.columns([1, 7])
with col1:
    if os.path.exists("logo.png"):
        st.image("logo.png", width=65)
    else:
        st.markdown("# 🔴")
with col2:
    st.title("R3D AI")
    st.caption("Your smart assistant powered by verified sources")

client = Groq(api_key=GROQ_KEY)

# حيلة: أيقونة R3D للتطبيق المتثبت بدل أيقونة Streamlit
ICON_JS = """
export default function ({ data }) {
  const w = window.top, d = w.document, start = w.location.origin + "/";
  const manifest = {
    id: "/r3d-ai", name: "R3D AI", short_name: "R3D AI", scope: start,
    start_url: start + "?embed=true&embed_options=dark_theme",
    display: "standalone", background_color: "#000000", theme_color: "#000000",
    icons: [{ src: data.icon, sizes: "512x512", type: "image/png" }]
  };
  d.querySelectorAll('link[rel="manifest"], link[rel="apple-touch-icon"]').forEach((e) => e.remove());
  const add = (rel, href) => {
    const l = d.createElement("link"); l.rel = rel; l.href = href; d.head.appendChild(l);
  };
  add("manifest", URL.createObjectURL(new Blob([JSON.stringify(manifest)], { type: "application/manifest+json" })));
  add("apple-touch-icon", data.icon);
}
"""
if os.path.exists("logo.png"):
    buf = io.BytesIO()
    Image.open("logo.png").convert("RGBA").resize((512, 512)).save(buf, "PNG")
    icon = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    st.components.v2.component("r3d_icon", js=ICON_JS)(key="icon", data={"icon": icon})


def image_url(f):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(f.getvalue()))).convert("RGB")
    img.thumbnail((1800, 1800))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def read_file(f):
    if (f.type or "").startswith(("video/", "audio/")):
        t = client.audio.transcriptions.create(file=(f.name, f.getvalue()), model="whisper-large-v3")
        return "كلام الفيديو/الصوت: " + t.text
    return f.getvalue().decode("utf-8", errors="ignore")[:20000]


if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat_id" not in st.session_state:
    st.session_state.chat_id = uuid.uuid4().hex
# كل زائر بيشوف محادثاته بس
if "chats" not in st.session_state:
    st.session_state.chats = {}
    st.session_state.titles = {}
chats, titles = st.session_state.chats, st.session_state.titles

# حفظ المحادثات في متصفح كل زائر
STORE_JS = """
export default function ({ data, setStateValue }) {
  if (data.save === null) setStateValue("stored", localStorage.getItem("r3d_chats") || "{}");
  else localStorage.setItem("r3d_chats", data.save);
}
"""
store = st.components.v2.component("r3d_store", js=STORE_JS)
if not st.session_state.get("loaded"):
    result = store(key="store", data={"save": None}, on_stored_change=lambda: None)
    if result.stored is not None:
        saved = json.loads(result.stored)
        chats.update(saved.get("chats", {}))
        titles.update(saved.get("titles", {}))
        st.session_state.projects = saved.get("projects", {})
        st.session_state.chat_project = saved.get("chat_project", {})
        st.session_state.pro_code = saved.get("pro", "")
        st.session_state.loaded = True
        st.rerun()


def title_of(cid):
    return titles.get(cid) or chats[cid][0]["content"][:30]


# وضع Pro: الأكواد متخزنة في Secrets
code = st.sidebar.text_input("كود Pro", type="password", key="pro_code").strip()
is_pro = bool(code) and code in st.secrets.get("PRO_CODES", [])
if is_pro:
    st.sidebar.success("⭐ Pro شغال")
elif code:
    st.sidebar.error("الكود غلط")

if st.sidebar.button("+ New chat"):
    st.session_state.page = "chat"
    st.session_state.chat_id = uuid.uuid4().hex
    st.session_state.messages = []

projects = st.session_state.setdefault("projects", {})
chat_project = st.session_state.setdefault("chat_project", {})

# حفظ اختيارات الصفحات حتى وهي مقفولة
for k, v in {"project": "الكل", "web_on": True, "teacher": False, "roblox": False,
             "double_check": False, "code_mode": False}.items():
    st.session_state[k] = st.session_state.get(k, v)


def go(name):
    st.session_state.page = name


def ask(text):
    st.session_state.queued = text
    st.session_state.page = "chat"


for name, label in [("projects", "📁 Projects"), ("library", "📚 Library"), ("code", "💻 Code"),
                    ("explore", "🧭 Explore"), ("plugins", "🔌 Plugins"), ("upgrade", "⭐ Upgrade")]:
    st.sidebar.button(label, key="nav_" + name, on_click=go, args=(name,), width="stretch",
                      type="primary" if st.session_state.get("page") == name else "secondary")

project, web_on, teacher = st.session_state.project, st.session_state.web_on, st.session_state.teacher
roblox, double_check, code_mode = st.session_state.roblox, st.session_state.double_check, st.session_state.code_mode

query = st.sidebar.text_input("🔍 Search", placeholder="دور في المحادثات").strip().lower()

for cid in reversed(list(chats)):
    if project != "الكل" and chat_project.get(cid) != project:
        continue
    if query and query not in (title_of(cid) + " ".join(m["content"] for m in chats[cid])).lower():
        continue
    if st.sidebar.button(title_of(cid), key=cid, width="stretch"):
        st.session_state.page = "chat"
        st.session_state.chat_id = cid
        st.session_state.messages = chats[cid]

current = st.session_state.chat_id
if current in chats:
    st.sidebar.divider()
    new_name = st.sidebar.text_input("اسم المحادثة", title_of(current), key="name_" + current)
    if st.sidebar.button("✏️ تغيير الاسم") and new_name.strip():
        titles[current] = new_name.strip()
        st.rerun()
    if st.sidebar.button("🗑️ مسح المحادثة"):
        del chats[current]
        st.session_state.chat_id = uuid.uuid4().hex
        st.session_state.messages = []
        st.rerun()

media = st.session_state.setdefault("media", {})


def show_media(items):
    for kind, data in items:
        if kind.startswith("image/"):
            st.image(data, width=300)
        elif kind.startswith("video/"):
            st.video(data, format=kind)
        elif kind.startswith("audio/"):
            st.audio(data, format=kind)


def persist():
    if st.session_state.get("loaded"):
        store(key="store", data={"save": json.dumps(
            {"chats": chats, "titles": titles, "pro": st.session_state.get("pro_code", ""),
             "projects": projects, "chat_project": chat_project}, ensure_ascii=False)},
              on_stored_change=lambda: None)


page = st.session_state.get("page", "chat")
if page != "chat":
    if page == "projects":
        st.header("📁 Projects")
        st.selectbox("المشروع الحالي", ["الكل"] + list(projects), key="project")
        with st.form("new_project", clear_on_submit=True):
            pname = st.text_input("اسم مشروع جديد").strip()
            rules = st.text_area("تعليمات المشروع", placeholder="مثلاً: اشرح ألماني لطالب أولى ثانوي")
            if st.form_submit_button("إنشاء المشروع", type="primary") and pname and pname != "الكل":
                projects[pname] = rules
                st.rerun()
        for pname, rules in projects.items():
            with st.container(border=True):
                st.subheader(pname)
                st.caption(rules or "من غير تعليمات")
    elif page == "library":
        st.header("📚 Library")
        blocks = [(cid, b) for cid, c in chats.items() for m in c if m["role"] == "assistant"
                  for b in re.findall(r"```(\w*)\n(.*?)```", m["content"], re.S)]
        if not blocks:
            st.info("الأكواد اللي R3D يكتبها هتتجمع هنا.")
        for cid, (lang, block) in reversed(blocks[-20:]):
            with st.expander(f"{lang or 'code'} • {title_of(cid)}"):
                st.code(block, language=lang or None)
    elif page == "code":
        st.header("💻 R3D Code")
        st.caption("اكتب المطلوب، و R3D يكتب الكود ويشرحه.")
        st.toggle("خلي وضع البرمجة شغال في الشات", key="code_mode")
        lang = st.selectbox("اللغة", ["Roblox Luau", "Python", "JavaScript", "HTML/CSS", "C++"])
        task = st.text_area("المطلوب أو الكود اللي فيه مشكلة", height=220)
        if st.button("اكتب / صلّح الكود", type="primary", width="stretch") and task.strip():
            ask(f"اعمل كود {lang} أو صلّحه:\n{task}")
            st.rerun()
    elif page == "explore":
        st.header("🧭 Explore")
        cards = [("🇩🇪 ألماني", "اختبرني بـ 5 أسئلة ألماني للمبتدئين، سؤال سؤال"),
                 ("💻 برمجة", "علمني JavaScript من الأول بتمرين صغير"),
                 ("🎮 Roblox", "اعمل سكريبت Roblox لباب يفتح ويقفل، وقولي أحطه فين"),
                 ("🧮 رياضيات", "اديني مسألة معادلات سهلة وصحح إجابتي")]
        cols = st.columns(2)
        for n, (head, idea) in enumerate(cards):
            with cols[n % 2].container(border=True):
                st.subheader(head)
                st.caption(idea)
                st.button("ابدأ", key=f"idea{n}", on_click=ask, args=(idea,), width="stretch")
    elif page == "plugins":
        st.header("🔌 Plugins")
        for key, head, info in [("web_on", "🌐 بحث الويب", "يدور على معلومات ويحط المصادر"),
                                ("teacher", "👨‍🏫 وضع المدرس", "يديك تلميح قبل الحل"),
                                ("roblox", "🎮 خبير Roblox", "سكريبتات Luau آمنة ومكانها"),
                                ("double_check", "✅ مراجعة مزدوجة", "يراجع إجابته (أبطأ)")]:
            with st.container(border=True):
                st.toggle(head, key=key)
                st.caption(info)
    elif page == "upgrade":
        st.header("⭐ اختار خطتك")
        free, pro = st.columns(2)
        with free.container(border=True):
            st.subheader("Free")
            st.title("0$")
            st.markdown("- أسئلة كتابة\n- بحث الويب\n- حفظ المحادثات\n- Projects و Code")
        with pro.container(border=True):
            st.subheader("⭐ R3D Pro")
            st.title("5$")
            st.markdown("- كل اللي في Free\n- صور وملفات وفيديو\n- كاميرا\n- تفكير أعمق")
            contact = st.secrets.get("UPGRADE_CONTACT", "")
            if is_pro:
                st.success("Pro شغال عندك")
            elif contact:
                st.info("للاشتراك (بموافقة ولي الأمر): " + contact)
            else:
                st.button("قريباً", disabled=True, width="stretch")
        st.caption("R3D ممكن يغلط، وفيه حد استخدام مشترك حتى في Pro.")
    persist()
    st.stop()

for i, msg in enumerate(st.session_state.messages):
    av = model_icon if msg["role"] == "assistant" else user_avatar
    with st.chat_message(msg["role"], avatar=av):
        st.markdown(msg["content"])
        show_media(media.get((st.session_state.chat_id, i), []))

prompt = st.chat_input("Ask R3D anything...", accept_file="multiple")
if "queued" in st.session_state:
    prompt = SimpleNamespace(text=st.session_state.pop("queued"), files=[])
if is_pro and st.toggle("📷 الكاميرا"):
    shot = st.camera_input("صوّر الصفحة من قريب وفي نور كويس")
    if shot and st.button("ابعت الصورة وحلها"):
        prompt = SimpleNamespace(text="", files=[shot])
if prompt:
    text = prompt.text or "حل الأسئلة الموجودة في الملف المرفق واشرح الحل."
    files = prompt.files
    label = text + (f" [{len(files)} file(s) attached]" if files else "")
    history = st.session_state.messages[-6:]
    items = [(f.type or "", f.getvalue()) for f in files]
    media[(st.session_state.chat_id, len(st.session_state.messages))] = items
    st.session_state.messages.append({"role": "user", "content": label})
    with st.chat_message("user", avatar=user_avatar):
        st.markdown(label)
        show_media(items)
    with st.chat_message("assistant", avatar=model_icon):
        with st.spinner("R3D is thinking..."):
            sys_inst = ("You are R3D AI. Reply in the language of the user (Arabic if unsure). "
                        "Never use LaTeX, write math as plain text. Put code only in code blocks. "
                        "Use search results only when they are relevant; otherwise ignore them and answer from your own knowledge. "
                        "If you are not sure of a fact, or an image is unclear, say so. Never invent facts, numbers or links. "
                        "For homework, solve every question and explain it simply. "
                        "For greetings just greet back briefly. "
                        "Understand Egyptian colloquial Arabic and answer casual Egyptian messages in Egyptian Arabic. "
                        "'يسطا', 'يا عم', 'يا صاحبي' are just ways to call you (like 'bro'), not thanks: "
                        "reply like 'أيوه يا صاحبي، محتاج إيه؟'. Only say 'العفو' when the user actually thanks you. "
                        "In language exercises apply the target language's own grammar and idioms, never a word-for-word "
                        "translation from Arabic (German asks for a name with 'Wie', not 'Was'). "
                        "Check every answer again before replying. "
                        "The user often works in Roblox Studio: 'cmd bar' or 'command bar' means the Studio Command Bar "
                        "(write Luau, not Windows batch). If a request is unclear or lacks context, ask one short question "
                        "instead of guessing. "
                        "Try to help with any normal question on any topic; do not refuse just because it is "
                        "off-topic or casual. Politely decline only harmful or inappropriate requests.")
            if project != "الكل":
                sys_inst += f" Project instructions from the user: {projects.get(project, '')}"
            if code_mode:
                sys_inst += " Coding mode: give complete working code, then a short explanation."
            if teacher:
                sys_inst += " Teacher mode: give hints first and ask the user to try before giving the answer."
            if roblox:
                sys_inst += " Roblox expert mode: use Luau, say where each script goes, never trust values from the client."
            code_words = ("كود", "سكريبت", "اسكربت", "script", "cmd bar", "command bar", "local ", "function", "```")
            wants_code = code_mode or any(w in text.lower() for w in code_words)
            if wants_code:
                sys_inst += (" Before replying, trace the code step by step: check the logic does what was asked, "
                             "that only real APIs are used, and that it will not lag (no needless thousands of objects). "
                             "Fix problems first, keep the code as short and simple as possible.")
            try:
                if files and not is_pro:
                    raise ValueError("pro")
                images = [f for f in files if (f.type or "").startswith("image/")]
                file_txt = "".join(f"\n[File: {f.name}]\n{read_file(f)}" for f in files if f not in images)
                links = []
                # الأسئلة اللي بعد الصورة في نفس المحادثة لازم تشوف نفس الصورة
                saved_images = st.session_state.setdefault("images", {})
                if images:
                    saved_images[st.session_state.chat_id] = [image_url(f) for f in images[:3]]
                urls = saved_images.get(st.session_state.chat_id, []) if images or not files else []
                if urls:
                    model = VISION_MODEL
                    content = [{"type": "text", "text": text + file_txt + "\nرد باختصار: رقم السؤال، الإجابة، وسبب في سطر واحد."}]
                    for url in urls:
                        content.append({"type": "image_url", "image_url": {"url": url}})
                else:
                    model = TEXT_MODEL
                    sources_txt = ""
                    # البحث بس لما السؤال محتاج معلومة من النت
                    # نبحث في أسئلة المعلومات، مش في الكود والطلبات والكلام العادي
                    skip_words = ("اعمل", "اكتب", "حل ", "ترجم", "اعرب", "أعرب", "انت ", "أنت ", "كود",
                                  "سكريبت", "script", "```", "local ", "function")
                    low = text.lower()
                    if web_on and not files and len(low) > 12 and not code_mode and not any(w in low for w in skip_words):
                        try:
                            blocked = ("spotify", "tiktok", "youtube", "pinterest")
                            res = [r for r in DDGS().text(text, max_results=8)
                                   if not any(b in r["href"] for b in blocked)][:5]
                            for r in res:
                                sources_txt += f"- {r['title']}: {r['body']}\n"
                                links.append(f"- [{r['title']}]({r['href']})")
                        except Exception:
                            pass
                    content = f"QUESTION: {text}\n{file_txt}\n\nSEARCH RESULTS:\n{sources_txt}" if sources_txt or file_txt else text
                resp = client.chat.completions.create(
                    model=model, temperature=0.2,
                    # موديل الصور حده المجاني صغير، فالرد لازم يبقى قصير
                    **({"reasoning_effort": "none", "max_completion_tokens": 900} if model == VISION_MODEL
                       else {"reasoning_effort": "high" if is_pro or wants_code else "low"}),
                    messages=[{"role": "system", "content": sys_inst}, *history,
                              {"role": "user", "content": content}])
                answer = re.sub(r"(?s)<think>.*?</think>", "", resp.choices[0].message.content).strip()
                if double_check and not images:
                    try:
                        review = client.chat.completions.create(
                            model=TEXT_MODEL, temperature=0, reasoning_effort="high",
                            messages=[{"role": "system", "content": sys_inst}, *history,
                                      {"role": "user", "content": content},
                                      {"role": "assistant", "content": answer},
                                      {"role": "user", "content": "Check your answer above for factual, logic, grammar and code errors. "
                                                                  "Reply with the corrected final answer only, in the same language."}])
                        answer = re.sub(r"(?s)<think>.*?</think>", "", review.choices[0].message.content).strip() or answer
                    except Exception:
                        answer += "\n\n(المراجعة ما تمتش بسبب حد الاستخدام.)"
                if len(images) > 3:
                    answer += "\n\n(قريت أول 3 صور بس، ابعت الباقي في رسالة تانية.)"
                if links:
                    answer += "\n\n**Sources:**\n" + "\n".join(links)
            except Exception as e:
                if str(e) == "pro":
                    answer = "رفع الملفات والصور في Pro بس ⭐ اكتب الكود في القايمة اللي على الشمال."
                elif "429" in str(e):
                    answer = "وصلت للحد المجاني. استنى دقيقة وابعت تاني."
                else:
                    answer = f"Error: {e}"
        st.markdown(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})
        chats[st.session_state.chat_id] = st.session_state.messages
        if project != "الكل":
            chat_project[st.session_state.chat_id] = project
        st.rerun()

persist()
