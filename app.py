import os, base64
import streamlit as st
from groq import Groq
from ddgs import DDGS

GROQ_KEY = st.secrets["GROQ_API_KEY"]

user_avatar = "👤"
model_icon = "logo.png" if os.path.exists("logo.png") else "🔴"
st.set_page_config(page_title="R3D AI", page_icon=model_icon)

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

@st.cache_data(ttl=3600)
def get_active_models(_client):
    all_ids = [m.id for m in _client.models.list().data if not any(x in m.id.lower() for x in ["whisper", "guard", "tts", "embed"])]
    text_m = next((m for m in all_ids if "70b" in m or "gpt-oss" in m or "qwen" in m or "llama" in m), all_ids[0])
    vis_m = next((m for m in all_ids if "vision" in m or "scout" in m or "maverick" in m), text_m)
    return text_m, vis_m

if "messages" not in st.session_state:
    st.session_state.messages = []

import json, uuid, pathlib
class Memory:
    def __init__(self, name):
        self.name = name
    def exists(self):
        return self.name in st.session_state
    def read_text(self, encoding=None):
        return st.session_state[self.name]
    def write_text(self, text, encoding=None):
        st.session_state[self.name] = text
    def with_name(self, name):
        return Memory(name)

CHATS = Memory("chats.json")

def load_chats():
    if CHATS.exists():
        return json.loads(CHATS.read_text(encoding="utf-8"))
    return {}

def save_chat():
    chats = load_chats()
    chats[st.session_state.chat_id] = st.session_state.messages
    CHATS.write_text(json.dumps(chats, ensure_ascii=False), encoding="utf-8")

if "chat_id" not in st.session_state:
    st.session_state.chat_id = uuid.uuid4().hex

if st.sidebar.button("+ New chat"):
    st.session_state.chat_id = uuid.uuid4().hex
    st.session_state.messages = []

def load_titles():
    if TITLES.exists():
        return json.loads(TITLES.read_text(encoding="utf-8"))
    return {}

def save_titles(titles):
    TITLES.write_text(json.dumps(titles, ensure_ascii=False), encoding="utf-8")

TITLES = CHATS.with_name("titles.json")
chats, titles = load_chats(), load_titles()
for cid, msgs in reversed(list(chats.items())):
    if st.sidebar.button(titles.get(cid) or msgs[0]["content"][:30], key=cid):
        st.session_state.chat_id = cid
        st.session_state.messages = msgs

current = st.session_state.chat_id
if current in chats:
    st.sidebar.divider()
    new_name = st.sidebar.text_input("اسم المحادثة", titles.get(current) or chats[current][0]["content"][:30], key="name_" + current)
    if st.sidebar.button("✏️ تغيير الاسم") and new_name.strip():
        titles[current] = new_name.strip()
        save_titles(titles)
        st.rerun()
    if st.sidebar.button("🗑️ مسح المحادثة"):
        del chats[current]
        CHATS.write_text(json.dumps(chats, ensure_ascii=False), encoding="utf-8")
        st.session_state.chat_id = uuid.uuid4().hex
        st.session_state.messages = []
        st.rerun()

for msg in st.session_state.messages:
    av = model_icon if msg["role"] == "assistant" else user_avatar
    with st.chat_message(msg["role"], avatar=av):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask R3D anything...", accept_file="multiple")
if prompt:
    text = prompt.text or "Analyze the attached file(s)."
    files = prompt.files
    label = text + (f" [{len(files)} file(s) attached]" if files else "")
    st.session_state.messages.append({"role": "user", "content": label})
    with st.chat_message("user", avatar=user_avatar):
        st.markdown(label)
    with st.chat_message("assistant", avatar=model_icon):
        with st.spinner("R3D is thinking..."):
            sys_inst = 'You are R3D AI. Never use LaTeX, write math as plain text. Reply in the language of the user. Base factual claims on the search results when given. If they do not answer the question, or you are not sure, say so clearly. Never invent facts, numbers or links. For greetings just greet back briefly.'
            try:
                text_model, vision_model = get_active_models(client)
                if files and any(f.type.startswith("image/") for f in files):
                    content = [{"type": "text", "text": text}]
                    for f in files:
                        if f.type.startswith("image/"):
                            b64 = base64.b64encode(f.read()).decode("utf-8")
                            content.append({"type": "image_url", "image_url": {"url": f"data:{f.type};base64,{b64}"}})
                    resp = client.chat.completions.create(model=vision_model, messages=[{"role": "system", "content": sys_inst}, {"role": "user", "content": content}])
                    answer = resp.choices[0].message.content
                else:
                    sources_txt, links = "", []
                    try:
                        res = [r for r in (DDGS().text(text, max_results=8) if len(text.strip()) > 12 else []) if not any(b in r['href'] for b in ('spotify', 'tiktok', 'youtube', 'pinterest'))][:5]
                        for r in res:
                            sources_txt += f"- {r['title']}: {r['body']}\n"
                            links.append(f"- [{r['title']}]({r['href']})")
                    except Exception:
                        pass
                    file_txt = ""
                    for f in files:
                        file_txt += f"\n[File: {f.name}]\n{f.read().decode('utf-8', 'errors=ignore')[:20000]}"
                    full_prompt = f"QUESTION: {text}\n{file_txt}\n\nSEARCH RESULTS:\n{sources_txt}" if sources_txt or file_txt else text
                    resp = client.chat.completions.create(model='openai/gpt-oss-120b', temperature=0.2, messages=[{"role": "system", "content": sys_inst}, *st.session_state.messages[-7:-1], {"role": "user", "content": full_prompt}])
                    answer = resp.choices[0].message.content
                    if links:
                        answer += "\n\n**Sources:**\n" + "\n".join(links)
            except Exception as e:
                answer = f"Error: {e}"
        st.markdown(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})
        save_chat()
        st.rerun()




