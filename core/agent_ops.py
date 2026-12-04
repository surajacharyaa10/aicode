import os
import shutil
from datetime import datetime
from pathlib import Path

from core.groq_client import ask_groq, parse_repair_json
from database.mongodb import search_chunks

def _project_files(project, max_files=30):
    result = []
    ignored = {".git", ".venv", "venv", "__pycache__", "node_modules", ".autocode_backups"}
    for path in Path(project).rglob("*.py"):
        if any(part in ignored for part in path.parts):
            continue
        try:
            if path.stat().st_size <= 100_000:
                result.append(path)
        except OSError:
            pass
        if len(result) >= max_files:
            break
    return result

def ask_project(project, question):
    files = _project_files(project)
    excerpts = []
    for path in files[:12]:
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
            excerpts.append(f"FILE {path.relative_to(project)}\n{content[:3500]}")
        except OSError:
            continue
    docs = search_chunks(question, limit=5)
    doc_context = "\n\n".join(f"{d.get('source_name')}\n{d.get('text','')[:1400]}" for d in docs)
    prompt = f"PROJECT FILES:\n{''.join(excerpts)}\n\nSAVED DOCUMENTATION:\n{doc_context}\n\nUSER QUESTION:\n{question}"
    return ask_groq([
        {"role": "system", "content": "You are AutoCode AI, a careful software engineering assistant. Explain uncertainty. Do not claim you edited files."},
        {"role": "user", "content": prompt},
    ])

def repair_project(project, changed_path, error_text, apply=True):
    project = Path(project).resolve()
    if changed_path is None:
        # Select a likely file mentioned in traceback, otherwise require a changed file.
        import re
        match = re.search(r'File "([^"]+\.py)"', error_text)
        if match:
            candidate = Path(match.group(1))
            if not candidate.is_absolute():
                candidate = project / candidate
            changed_path = candidate.resolve()
    if changed_path is None:
        raise RuntimeError("I could not identify the file to repair. Save the failing Python file again, then type 'fix it'.")
    target = Path(changed_path).resolve()
    try:
        target.relative_to(project)
    except ValueError:
        raise RuntimeError("Refusing to edit a file outside the selected project.")
    if target.suffix != ".py" or not target.is_file():
        raise RuntimeError("Repair is currently limited to existing Python files.")
    current = target.read_text(encoding="utf-8")
    docs = search_chunks(error_text + "\n" + current[:2500], limit=4)
    context = "\n\n".join(f"Reference: {d.get('source_name')}\n{d.get('text','')[:1400]}" for d in docs)
    prompt = f'''Fix the Python error. Return ONLY JSON with keys "explanation" and "replacement".
The replacement must be the complete corrected file contents. Preserve behavior and avoid unrelated refactors.
Do not add secrets, shell commands, destructive actions, or fake dependencies.

FILE: {target.relative_to(project)}
ERROR:
{error_text[-9000:]}

RELEVANT DOCUMENTATION:
{context[:5000]}

CURRENT FILE:
{current[:18000]}
'''
    raw = ask_groq([
        {"role": "system", "content": "You are an expert Python debugging agent. Return strict JSON only."},
        {"role": "user", "content": prompt},
    ], max_tokens=6000, temperature=0.1)
    parsed = parse_repair_json(raw)
    result = {"explanation": parsed["explanation"], "replacement": parsed["replacement"],
              "file": str(target.relative_to(project)), "backup": None}
    if apply:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup = project / ".autocode_backups" / stamp / target.relative_to(project)
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backup)
        target.write_text(parsed["replacement"], encoding="utf-8")
        result["backup"] = str(backup)
    return result

def restore_backup(project, backup, relative_file):
    target = Path(project) / relative_file
    shutil.copy2(backup, target)
