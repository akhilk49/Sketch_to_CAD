"""The real web app on its own port and storage, so test sessions never mix with the founder's."""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import uvicorn  # noqa: E402
from sketch_to_cad.claude_provider import ClaudeRepairProvider  # noqa: E402
from sketch_to_cad.showcase import create_app  # noqa: E402

if __name__ == "__main__":
    out = ROOT / "outputs/workflow50" / os.environ.get("ROUND", "")
    out.mkdir(parents=True, exist_ok=True)
    normalize = ClaudeRepairProvider.normalize

    def keep_reply(self, text):              # test only: a paid reply that the app refuses can still be studied
        (out / "replies").mkdir(exist_ok=True)
        (out / "replies" / f"{time.time_ns()}.json").write_text(text or "", encoding="utf-8")
        return normalize(self, text)
    ClaudeRepairProvider.normalize = keep_reply
    uvicorn.run(create_app(out / "app", out / "app_mcp"), host="127.0.0.1", port=8791, log_level="warning")
