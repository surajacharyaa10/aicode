import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
import streamlit as st
from core.ingest import extract_file, fetch_url, split_chunks, source_id
from core.groq_client import ask_groq
from database.mongodb import save_source, list_sources, search_chunks, delete_source, get_db

st.set_page_config(page_title="AutoCode AI Knowledge", page_icon="🤖", layout="wide")
st.title("AutoCode AI — Knowledge Dashboard")
st.caption("Upload reference files and public documentation. The CLI agent can use the same MongoDB knowledge base.")
a, b, c = st.tabs(["Upload files", "Import URL", "Library & chat"])
with a:
    uploads = st.file_uploader("PDF, DOCX, TXT, MD, or source code", type=["pdf","docx","txt","md","py","js","ts","json","yaml","yml","csv","html","css","sql"], accept_multiple_files=True)
    if st.button("Index selected files", disabled=not uploads):
        for f in uploads or []:
            try:
                content = extract_file(f.name, f.getvalue())
                sid = source_id("upload", f.name)
                save_source(sid, f.name, "upload", f.name, content, split_chunks(content))
                st.success(f"Saved {f.name} to MongoDB.")
            except Exception as e:
                st.error(f"{f.name}: {e}")
with b:
    url = st.text_input("Public documentation URL", placeholder="https://...")
    if st.button("Import URL", disabled=not url.strip()):
        try:
            title, content = fetch_url(url.strip())
            save_source(source_id("url", url.strip()), title, "url", url.strip(), content, split_chunks(content))
            st.success(f"Saved {title} to MongoDB.")
        except Exception as e:
            st.error(str(e))
with c:
    st.subheader("Indexed sources")
    try:
        for s in list_sources():
            left, right = st.columns([5,1])
            left.write(f"**{s['name']}** — {s['kind']} · {s['text_chars']} chars")
            if right.button("Delete", key=s["source_id"]):
                delete_source(s["source_id"])
                st.rerun()
    except Exception as e:
        st.warning(str(e))
    st.divider()
    st.subheader("Ask your saved knowledge")
    q = st.chat_input("Ask a question about your uploaded docs...")
    if q:
        try:
            docs = search_chunks(q, 6)
            context = "\n\n".join(f"{d['source_name']}\n{d['text'][:1600]}" for d in docs)
            answer = ask_groq([
                {"role":"system","content":"Answer as a coding assistant. Ground answers in provided context and state when it is insufficient."},
                {"role":"user","content":f"CONTEXT:\n{context}\n\nQUESTION:\n{q}"}
            ])
            st.markdown(answer)
        except Exception as e:
            st.error(str(e))
