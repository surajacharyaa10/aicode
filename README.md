# AutoCode AI — CLI coding agent + watcher + web knowledge dashboard

## What it does

- Start an interactive terminal agent with `python -m autocode`.
- Type `fix it`, `explain`, `ask ...`, `status`, `help`, or `exit`.
- Watches the selected project for saved Python files.
- Runs your configured test/check command when a Python file changes.
- Reports errors. It does not edit files merely because an error appears.
- When you type `fix it`, it asks Groq for a full-file correction, creates a backup, applies the change, and reruns the check. Use `--no-auto-apply` to preview only.
- Optional Streamlit website for uploading docs and importing public documentation URLs into MongoDB.

## Install (macOS)

```bash
cd AutoCode_AI_Full
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your MongoDB Atlas URI and a **new** Groq API key. Do not reuse a key that was exposed in source code or chat. In Atlas, create a database user and allow your Mac's IP address.

## Start CLI

From the project folder:

```bash
python -m autocode ~/Projects/YOUR_PROJECT
```

Or activate the environment and install the command:

```bash
pip install -e .
autocode ~/Projects/YOUR_PROJECT
```

Then type commands:

```text
help
status
ask how does authentication work in this project?
fix it
explain
exit
```

Default check command is `python3 -m compileall -q .`. To run tests instead:

```bash
python -m autocode ~/Projects/YOUR_PROJECT --command "pytest -q"
```

Use `--no-auto-apply` to show the proposed full-file replacement without writing it. By default, `fix it` creates a backup then applies the repair and reruns the check. A backup is stored under `.autocode_backups/` in the project.

## Optional web dashboard

In another terminal, activate `.venv`, then:

```bash
streamlit run web/app.py
```

Open the local URL printed by Streamlit. Upload PDF, DOCX, TXT, MD, and source files, or add a public documentation URL. The extracted content is stored in MongoDB and can be used by CLI and web chat.

## Important limits and safety

- The local CLI/watch process runs on your Mac. A hosted website cannot directly access your Mac's filesystem.
- Watcher triggers the configured check command after saved Python files change. It does not read private IDE diagnostics panels.
- Only ordinary public HTML documentation pages can be imported; login-protected and JavaScript-rendered pages may not extract.
- This first version uses keyword matching against MongoDB chunks, not vector embeddings.
- Your source code, error output, and relevant documentation can be sent to Groq for analysis. Do not include secrets, credentials, private keys, or `.env` in project context.
- The configured check command runs as a shell command on your machine. Only use commands and project folders you trust.
- AI changes can introduce bugs. Keep Git commits/backups and review changes.
# aicode
