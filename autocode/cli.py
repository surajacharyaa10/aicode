import argparse
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from core.agent_ops import ask_project, repair_project

IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", ".autocode_backups"}

class ProjectWatcher(FileSystemEventHandler):
    def __init__(self, project, command):
        self.project = project
        self.command = command
        self.changed = set()
        self.last_change = 0
        self.lock = threading.Lock()

    def _accept(self, path):
        p = Path(path)
        try:
            rel = p.resolve().relative_to(self.project)
        except Exception:
            return False
        return p.suffix == ".py" and not any(x in IGNORED for x in rel.parts)

    def on_modified(self, event):
        if not event.is_directory and self._accept(event.src_path):
            with self.lock:
                self.changed.add(Path(event.src_path).resolve())
                self.last_change = time.time()

    def on_created(self, event):
        self.on_modified(event)

    def on_moved(self, event):
        if not event.is_directory and self._accept(event.dest_path):
            with self.lock:
                self.changed.add(Path(event.dest_path).resolve())
                self.last_change = time.time()

    def take_ready(self):
        with self.lock:
            if not self.changed or time.time() - self.last_change < 1.5:
                return []
            items = sorted(self.changed)
            self.changed.clear()
            return items

def run_check(project, command):
    try:
        result = subprocess.run(command, cwd=project, shell=True, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=180)
        return result.returncode, result.stdout[-12000:]
    except subprocess.TimeoutExpired as exc:
        return 124, (exc.stdout or "") + "\nCheck command timed out after 180 seconds."
    except Exception as exc:
        return 1, str(exc)

def plain(text):
    """Render a Markdown answer as plain terminal text."""
    out = text
    # Headings: "## Title" -> "TITLE"
    out = re.sub(r"^\s{0,3}#{1,6}\s+(.*)$", r"\1", out, flags=re.MULTILINE)
    # Horizontal rules and table separator rows
    out = re.sub(r"^\s*[-*_]{3,}\s*$", "", out, flags=re.MULTILINE)
    out = re.sub(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$", "", out, flags=re.MULTILINE)
    # Fenced code blocks: drop the ```lang / ``` fence markers, keep the code
    out = re.sub(r"^\s*```[^\n]*\n", "", out, flags=re.MULTILINE)
    out = re.sub(r"^\s*```\s*$", "", out, flags=re.MULTILINE)
    # Tables: " | a | b |" -> " - a, b"
    def _table_row(m):
        cells = [c.strip() for c in m.group(1).split("|")]
        return " - " + ", ".join(c for c in cells if c)
    out = re.sub(r"^\s*\|(.+)\|\s*$", _table_row, out, flags=re.MULTILINE)
    # Emphasis: **bold** and *italic* markers
    out = re.sub(r"\*\*(.+?)\*\*", r"\1", out)
    out = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", out)
    # Inline code
    out = re.sub(r"`([^`]+)`", r"\1", out)
    # Links [text](url) -> text (url)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", out)
    # Collapsing 3+ blank lines
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out

def main():
    parser = argparse.ArgumentParser(description="AutoCode AI terminal coding agent")
    parser.add_argument("project", nargs="?", default=".", help="Project directory to work in")
    parser.add_argument("--command", default="python3 -m compileall -q .",
                        help="Check command run after saved Python file changes")
    parser.add_argument("--no-auto-apply", action="store_true",
                        help="Preview proposed repair; do not modify project files")
    args = parser.parse_args()

    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        raise SystemExit(f"Project directory not found: {project}")

    print("\n╔══════════════════════════════════════════════╗")
    print("║              AutoCode AI Agent               ║")
    print("╚══════════════════════════════════════════════╝")

    # Connection Check
    try:
        from database.mongodb import db as _db_conn
        conn = _db_conn()
        print(f"🟢 Database : Connected ({conn.name})")
    except Exception as e:
        print(f"🔴 Database : Connection Failed ({e})")

    try:
        from config import get_credentials
        creds = get_credentials()
        if creds.get("groq_api_key"):
            print(f"🟢 API      : Configured (Groq, model {creds.get('groq_model')})")
        else:
            print("🟡 API      : No Groq key yet — set it in the web Settings tab or .env")
    except Exception as e:
        print(f"🔴 API      : Configuration Failed ({e})")

    print(f"Project : {project}")
    print(f"Watcher : active (Python files)")
    print(f"Check   : {args.command}")
    print("Mode    : preview only" if args.no_auto_apply else "Mode    : apply after you type 'fix it'")
    print("Type 'help' for commands. Type 'exit' to stop. Or just type a question.\n")

    watcher = ProjectWatcher(project, args.command)
    observer = Observer()
    observer.schedule(watcher, str(project), recursive=True)

    # Guard: don't spin up a recursive watcher over a giant tree (e.g. if the
    # folder resolved to a home directory). Count candidate files first.
    try:
        big = sum(1 for _ in project.rglob("*.py")) > 4000
        if big:
            print(f"⚠️  Watching {project} — that is a very large tree. Press Ctrl+C to cancel before it starts,")
            print("   or point 'codey' at a specific project folder instead of your home directory.\n")
    except OSError:
        pass

    try:
        try:
            observer.start()
        except KeyboardInterrupt:
            print("\nStopping AutoCode...")
            observer.stop()
            observer.join()
            return
        last_failure = ""
        last_changed = []
        while True:
            for changed in watcher.take_ready():
                rel = [str(p.relative_to(project)) for p in changed]
                print(f"\n[watcher] Saved Python file(s): {', '.join(rel)}")
                code, output = run_check(project, args.command)
                last_changed = changed
                if code == 0:
                    print("[watcher] Check passed.")
                    last_failure = ""
                else:
                    last_failure = output or f"Check exited with status {code}."
                    print("[watcher] Check FAILED. No files changed.")
                    print(last_failure[-5000:])
                    print("[agent] Type 'fix it' when you want me to attempt a repair.\n")

            try:
                command = input("you > ").strip()
            except EOFError:
                break
            if not command:
                continue
            lower = command.lower()

            if lower in {"exit", "quit", "q"}:
                break
            elif lower == "help":
                print("Commands: fix it | explain | ask <question> | status | check | help | exit")
                print("Or just type a question — anything else is sent to the agent.")
            elif lower == "status":
                print(f"Project: {project}\nWatcher: active\nPending changed files: {len(watcher.changed)}")
                print("Last check: failed" if last_failure else "Last check: no known failure")
            elif lower == "check":
                code, output = run_check(project, args.command)
                print(output or ("Check passed." if code == 0 else f"Check failed ({code})."))
                last_failure = output if code else ""
            elif lower.startswith("ask "):
                question = command[4:].strip()
                try:
                    print("\n" + plain(ask_project(project, question)) + "\n")
                except Exception as exc:
                    print(f"[error] {exc}")
            elif lower == "explain":
                target = last_changed[-1] if last_changed else None
                if not target:
                    print("No changed Python file recorded yet. Save a file first.")
                else:
                    try:
                        print("\n" + plain(ask_project(project, f"Explain this file: {target.relative_to(project)}")) + "\n")
                    except Exception as exc:
                        print(f"[error] {exc}")
            elif lower in {"fix it", "fix", "repair"}:
                if not last_failure:
                    code, output = run_check(project, args.command)
                    last_failure = output if code else ""
                if not last_failure:
                    print("No failing check output found. Save a file or run 'check' first.")
                    continue
                try:
                    changed_path = last_changed[-1] if last_changed else None
                    result = repair_project(project, changed_path, last_failure,
                                            apply=not args.no_auto_apply)
                    print("\n[diagnosis] " + plain(result["explanation"]))
                    if args.no_auto_apply:
                        print("\n[preview only] No file was changed. Replacement:\n")
                        print(result["replacement"])
                    else:
                        print(f"\n[agent] Updated {result['file']} (backup: {result['backup']})")
                        code, output = run_check(project, args.command)
                        if code == 0:
                            print("[agent] Repair verified: check passed.\n")
                            last_failure = ""
                        else:
                            print("[agent] Repair did not pass the check. Restoring original file.")
                            from core.agent_ops import restore_backup
                            restore_backup(project, result["backup"], result["file"])
                            print(output[-5000:])
                            last_failure = output
                except Exception as exc:
                    print(f"[repair error] {exc}")
            else:
                # Anything else is treated as a question to the agent.
                try:
                    print("\n" + plain(ask_project(project, command)) + "\n")
                except Exception as exc:
                    print(f"[error] {exc}")
    except KeyboardInterrupt:
        print("\nStopping AutoCode...")
    finally:
        observer.stop()
        observer.join()
    print("AutoCode stopped.")

if __name__ == "__main__":
    main()
