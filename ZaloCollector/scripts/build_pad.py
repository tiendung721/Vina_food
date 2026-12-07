"""Regenerate standalone PAD actions from core.js and current selectors, without secrets."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from collector_windows.agent.config import Config
from collector_windows.agent.pad import script
def main():
    c=Config()
    for name in ("probe","group_search","group_validate","scan_messages","history_scroll"):
        (ROOT/"collector_windows/javascript"/(name+".js")).write_text(script(c,name),encoding="utf-8")
    print("Standalone scripts regenerated from core.js; verify collection on the live PAD browser.")
if __name__=="__main__":main()
