import hashlib
import io
import re
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
from docx import Document

TEXT_EXTS = {".txt", ".md", ".py", ".js", ".jsx", ".ts", ".tsx", ".json",
".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv", ".html", ".css", ".sql",
".sh", ".java", ".c", ".cpp", ".h", ".go", ".rs", ".rb", ".php"}

def split_chunks(text, size=1400, overlap=180):
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind("\n", start, end)
            if boundary > start + size // 2:
                end = boundary
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks

def extract_file(filename, raw):
    name = filename.lower()
    if name.endswith(".pdf"):
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
    elif name.endswith(".docx"):
        doc = Document(io.BytesIO(raw))
        text = "\n".join(p.text for p in doc.paragraphs)
    else:
        ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
        if ext not in TEXT_EXTS:
            raise ValueError("Unsupported file type.")
        text = raw.decode("utf-8", errors="replace")
    if not text.strip():
        raise ValueError("No readable text found.")
    return text

def fetch_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Use a valid http(s) URL.")
    response = requests.get(url, timeout=20, headers={"User-Agent": "AutoCodeAI/1.0"})
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else parsed.netloc
    text = soup.get_text("\n", strip=True)
    if len(text) < 80:
        raise ValueError("Not enough readable text. The page may require login or JavaScript.")
    return title, text

def source_id(kind, origin):
    return hashlib.sha256((kind + "|" + origin).encode()).hexdigest()
