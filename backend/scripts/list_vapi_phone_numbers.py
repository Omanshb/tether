#!/usr/bin/env python3
"""
List phone numbers on your Vapi account so you can set VAPI_PHONE_NUMBER_ID correctly.

Vapi returns this error until you use a **Twilio-imported** (BYO) number, not a free Vapi number:
  "Numbers Bought On Vapi Have A Daily Outbound Call Limit..."

Usage (from repo root or backend/):
  cd backend && .venv/bin/python scripts/list_vapi_phone_numbers.py

Uses VAPI_API_KEY from backend/.env (via dotenv).
"""
import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

KEY = (os.getenv("VAPI_API_KEY") or "").strip()
CURRENT = (os.getenv("VAPI_PHONE_NUMBER_ID") or "").strip()


def main() -> None:
    if not KEY:
        print("VAPI_API_KEY is missing from backend/.env", file=sys.stderr)
        sys.exit(1)

    r = httpx.get(
        "https://api.vapi.ai/phone-number",
        headers={"Authorization": f"Bearer {KEY}"},
        timeout=60.0,
    )
    if r.status_code != 200:
        print(f"Vapi error {r.status_code}: {r.text}", file=sys.stderr)
        sys.exit(1)

    data = r.json()
    rows = data if isinstance(data, list) else data.get("data") or data.get("phoneNumbers") or []
    if not isinstance(rows, list):
        print("Unexpected JSON shape; raw response:", file=sys.stderr)
        print(json.dumps(data, indent=2)[:4000], file=sys.stderr)
        sys.exit(1)

    if not rows:
        print("No phone numbers on this Vapi account. Add one in the Vapi dashboard.")
        sys.exit(0)

    print(f"{'id':<40}  {'provider':<22}  number / label")
    print("-" * 100)
    for row in rows:
        if not isinstance(row, dict):
            continue
        pid = row.get("id", "")
        prov = row.get("provider") or row.get("credentialProvider") or "?"
        num = row.get("number") or row.get("phoneNumber") or row.get("name") or ""
        mark = "  <-- matches VAPI_PHONE_NUMBER_ID in .env" if CURRENT and str(pid) == CURRENT else ""
        print(f"{str(pid):<40}  {str(prov):<22}  {num}{mark}")

    print()
    print(
        "For uncapped outbound: use an id whose provider is Twilio/BYO (not the default Vapi trial number). "
        "Copy that id into VAPI_PHONE_NUMBER_ID and restart the API."
    )
    if CURRENT:
        print(f"\nYour .env VAPI_PHONE_NUMBER_ID (prefix): {CURRENT[:8]}…")


if __name__ == "__main__":
    main()
