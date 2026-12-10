"""Generate a source-supported tutorial example using the production renderer."""
from pathlib import Path
from backend.short_render import render, tutorial_beats

SCRIPT = {
    "title": "SQL｜LEFT JOIN",
    "hook": "想保留左表所有資料？先理解 LEFT JOIN。",
    "scenes": [
        {"narration": "LEFT JOIN 會保留左表的每一筆資料，即使右表找不到配對。"},
        {"narration": "如果右表沒有對應的資料，右表的欄位會填入 NULL。"},
        {"narration": "記住兩個重點：左表完整保留，右表沒有配對就填入 NULL。"},
    ],
}

if __name__ == "__main__":
    path = Path("data/releases/focusflow-tutorial.mp4")
    print(render(tutorial_beats(SCRIPT), path, title=SCRIPT["title"]), "ms", path)
