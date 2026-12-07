from pathlib import Path
import json, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from main import research
print(json.dumps(research(),indent=2))
