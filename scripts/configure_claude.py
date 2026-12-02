"""Run locally in a terminal. Never paste the key in chat or a shell command."""
from getpass import getpass
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
key = getpass("Paste your Anthropic (Claude) API key (hidden), then press Enter: ").strip()
if not key or any(c.isspace() for c in key) or len(key) > 1000:
    raise SystemExit("Key was empty or malformed; nothing saved.")
if not key.startswith("sk-ant-"):
    raise SystemExit("That does not look like an Anthropic API key (they start with sk-ant-); nothing saved.")
lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
lines = [line for line in lines if not line.startswith("ANTHROPIC_API_KEY=")]
lines.append("ANTHROPIC_API_KEY=" + key)
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Claude key saved in the ignored local .env file. No API request was made. Restart the showcase if running.")
