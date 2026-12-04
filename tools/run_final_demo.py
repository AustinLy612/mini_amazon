"""Run the app against the final demo database without editing .flaskenv.

    python tools/run_final_demo.py            # http://127.0.0.1:5080
Environment variables already set (DB_NAME, PORT, ...) take precedence.
"""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DB_NAME', 'mini_amazon_final_demo')

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / '.flaskenv', override=False)

from app import create_app  # noqa: E402

if __name__ == '__main__':
    create_app().run(host='127.0.0.1', port=int(os.environ.get('PORT', '5080')), debug=False)
