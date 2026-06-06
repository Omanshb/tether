"""
Remove all patient-related documents while keeping doctor profile(s).

Clears: patients, calls, workflows, notifications, embeddings.
Does NOT touch: doctors

Usage (from repo root or backend/):
  python3.11 scripts/clear_patient_related_data.py
"""
import asyncio
import os
import sys

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "tether")

COLLECTIONS_TO_CLEAR = (
    "patients",
    "calls",
    "workflows",
    "notifications",
    "embeddings",
)


async def main() -> None:
    if not MONGODB_URI:
        print("MONGODB_URI is not set.", file=sys.stderr)
        sys.exit(1)

    client = AsyncIOMotorClient(MONGODB_URI)
    db = client[MONGODB_DB_NAME]
    await client.admin.command("ping")
    print(f"Connected to {MONGODB_DB_NAME}")

    total = 0
    for name in COLLECTIONS_TO_CLEAR:
        if name not in await db.list_collection_names():
            print(f"  {name}: (missing, skip)")
            continue
        result = await db[name].delete_many({})
        n = result.deleted_count
        total += n
        print(f"  {name}: deleted {n}")

    print(f"Done. Removed {total} documents (doctors unchanged).")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
