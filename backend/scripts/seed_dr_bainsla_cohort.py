"""
Populate Omansh Bainsla's practice with many patients + scheduled workflows.

Usage (from backend/ with .env loaded):
  python3.11 scripts/seed_dr_bainsla_cohort.py

Clears existing patients (and their calls/workflows/notifications/embeddings) for
that doctor only, then inserts a fresh cohort. Doctor profile is untouched.

Scheduled slot wall times are in APP_TIMEZONE (default America/New_York); values
stored in Mongo are UTC instants (naive UTC), consistent with the API.
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.time_utils import app_tz, et_calendar_day_bounds_utc, naive_utc_now

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "tether")
DOCTOR_EMAIL = os.getenv("SEED_DOCTOR_EMAIL", "omansh.bainsla@tether.health")


def _med(name: str, dose: str, freq: str, start: datetime) -> dict:
    return {"name": name, "dosage": dose, "frequency": freq, "start_date": start}


def _patient(
    doctor_id: str,
    first: str,
    last: str,
    phone_suffix: str,
    dob: datetime,
    language: str,
    conditions: list,
    medications: list,
    allergies: list,
    frequency: str,
    pref: str,
    risk: int,
    pain: Optional[int],
    sentiment: Optional[str],
    days_ago_created: int,
) -> dict:
    now = naive_utc_now()
    return {
        "doctor_id": doctor_id,
        "first_name": first,
        "last_name": last,
        "phone": f"+1415600{phone_suffix}",
        "email": f"{first.lower()}.{last.lower()}@example.com",
        "date_of_birth": dob,
        "language": language,
        "conditions": conditions,
        "medications": medications,
        "allergies": allergies,
        "recent_procedures": [],
        "check_in_frequency": frequency,
        "preferred_call_time": pref,
        "availability": [],
        "latest_pain_level": pain,
        "latest_sentiment": sentiment,
        "risk_score": risk,
        "last_call_date": now - timedelta(days=min(days_ago_created, 5)),
        "next_scheduled_call": now + timedelta(days=1 + (hash(phone_suffix) % 5)),
        "notes": [
            {
                "content": f"Seeded chart note for {first} {last}.",
                "created_at": now - timedelta(days=1),
            }
        ],
        "created_at": now - timedelta(days=days_ago_created),
        "updated_at": now,
    }


def _workflow(
    patient_id: str,
    doctor_id: str,
    scheduled_for: datetime,
    status: str,
    current_step: str,
    reason: str,
    planning_type: str = "calendar",
    completed_at: Optional[datetime] = None,
) -> dict:
    now = naive_utc_now()
    doc = {
        "patient_id": patient_id,
        "doctor_id": doctor_id,
        "status": status,
        "current_step": current_step,
        "scheduled_for": scheduled_for,
        "attempt_number": 1,
        "max_attempts": 3,
        "checkpoints": [],
        "reasoning_log": [],
        "reason": reason,
        "planning_type": planning_type,
        "created_at": now - timedelta(days=2),
        "updated_at": now,
    }
    if completed_at is not None:
        doc["completed_at"] = completed_at
    return doc


async def main() -> None:
    if not MONGODB_URI:
        print("MONGODB_URI missing", file=sys.stderr)
        sys.exit(1)

    client = AsyncIOMotorClient(MONGODB_URI)
    db = client[MONGODB_DB_NAME]
    await client.admin.command("ping")

    doc = await db.doctors.find_one({"email": DOCTOR_EMAIL})
    if not doc:
        doc = await db.doctors.find_one({})
    if not doc:
        print("No doctor found. Run setup_mongodb.py first.", file=sys.stderr)
        sys.exit(1)

    doctor_id = str(doc["_id"])
    print(f"Doctor: {doc.get('name', doc.get('email'))} ({doctor_id})")

    # Idempotent: clear this doctor's patients + operational rows (re-run safe).
    cursor = db.patients.find({"doctor_id": doctor_id}, {"_id": 1})
    old_pids = [str(p["_id"]) async for p in cursor]

    r0 = await db.workflows.delete_many({"doctor_id": doctor_id})
    r1 = await db.calls.delete_many({"doctor_id": doctor_id})
    r2 = await db.notifications.delete_many({"doctor_id": doctor_id})
    r3 = 0
    if old_pids:
        r3 = (await db.embeddings.delete_many({"patient_id": {"$in": old_pids}})).deleted_count
    r4 = await db.patients.delete_many({"doctor_id": doctor_id})
    print(
        f"Cleared: workflows={r0.deleted_count} calls={r1.deleted_count} "
        f"notifications={r2.deleted_count} embeddings={r3} patients={r4.deleted_count}"
    )

    now = naive_utc_now()
    today_start_utc, today_next_utc = et_calendar_day_bounds_utc(now)
    tz = app_tz()
    today_et_midnight = today_start_utc.replace(tzinfo=timezone.utc).astimezone(tz)

    base = datetime(2020, 1, 1)
    patients_data = [
        ("Elena", "Morales", "101", datetime(1962, 4, 11), "es", ["Hypertension", "CKD stage 2"], [_med("Losartan", "50mg", "daily", base)], ["Shellfish"], "weekly", "morning", 48, 4, "concerned", 120),
        ("Marcus", "Thompson", "102", datetime(1971, 8, 2), "en", ["Type 2 Diabetes"], [_med("Metformin", "1000mg", "2x daily", base)], [], "weekly", "afternoon", 38, 5, "neutral", 200),
        ("Priya", "Nair", "103", datetime(1988, 1, 19), "en", ["Hypothyroidism"], [_med("Levothyroxine", "75mcg", "daily", base)], [], "biweekly", "morning", 22, 2, "positive", 90),
        ("Wei", "Zhang", "104", datetime(1954, 12, 3), "zh", ["CAD", "Hyperlipidemia"], [_med("Atorvastatin", "40mg", "daily", base), _med("Metoprolol", "25mg", "2x daily", base)], ["Iodine"], "weekly", "morning", 61, 3, "neutral", 300),
        ("Sofia", "Rossi", "105", datetime(1992, 6, 25), "en", ["Asthma"], [_med("Montelukast", "10mg", "daily", base), _med("Albuterol", "90mcg", "prn", base)], [], "weekly", "evening", 33, 2, "positive", 45),
        ("Daniel", "Okonkwo", "106", datetime(1967, 3, 14), "en", ["Hypertension", "OSA"], [_med("CPAP", "nightly", "nightly", base)], [], "weekly", "morning", 44, 6, "concerned", 60),
        ("Hannah", "Berg", "107", datetime(1979, 9, 30), "en", ["Migraine"], [_med("Sumatriptan", "50mg", "prn", base)], ["Codeine"], "biweekly", "afternoon", 41, 5, "neutral", 75),
        ("Carlos", "Vega", "108", datetime(1959, 2, 7), "en", ["CHF", "Type 2 Diabetes"], [_med("Empagliflozin", "10mg", "daily", base), _med("Carvedilol", "12.5mg", "2x daily", base)], [], "daily", "morning", 68, 6, "distressed", 14),
        ("Amira", "Hassan", "109", datetime(1984, 11, 22), "en", ["Postpartum monitoring"], [_med("Fe supplement", "325mg", "daily", base)], [], "weekly", "afternoon", 28, 3, "positive", 30),
        ("Victor", "Nguyen", "110", datetime(1963, 5, 18), "en", ["COPD"], [_med("Tiotropium", "18mcg", "daily", base)], ["Sulfa"], "weekly", "morning", 52, 4, "concerned", 180),
        ("Grace", "O'Connor", "111", datetime(1995, 7, 8), "en", ["Anxiety", "GERD"], [_med("Sertraline", "100mg", "daily", base), _med("Omeprazole", "20mg", "daily", base)], [], "weekly", "evening", 36, 4, "neutral", 100),
        ("Ibrahim", "Diallo", "112", datetime(1951, 10, 1), "en", ["Afib", "Hypertension"], [_med("Apixaban", "5mg", "2x daily", base)], ["Aspirin"], "weekly", "morning", 59, 3, "neutral", 400),
        ("Nina", "Petrov", "113", datetime(1976, 2, 28), "en", ["Rheumatoid arthritis"], [_med("Methotrexate", "15mg", "weekly", base)], [], "weekly", "morning", 47, 5, "concerned", 220),
        ("Omar", "Farah", "114", datetime(1981, 12, 12), "en", ["Pre-diabetes"], [_med("Lifestyle", "n/a", "ongoing", base)], [], "biweekly", "afternoon", 26, 2, "positive", 40),
        ("Teresa", "Silva", "115", datetime(1968, 4, 5), "en", ["Osteoarthritis"], [_med("Meloxicam", "15mg", "daily", base)], [], "weekly", "morning", 39, 5, "neutral", 150),
        ("Kevin", "Park", "116", datetime(1990, 8, 16), "en", ["ADHD", "Insomnia"], [_med("Atomoxetine", "40mg", "daily", base)], [], "weekly", "evening", 31, 3, "neutral", 55),
        ("Ruth", "Goldman", "117", datetime(1949, 3, 21), "en", ["Parkinson's"], [_med("Carbidopa/Levodopa", "25/100", "3x daily", base)], [], "weekly", "morning", 64, 4, "concerned", 500),
        ("Yuki", "Tanaka", "118", datetime(1973, 6, 9), "en", ["Hypertension"], [_med("Amlodipine", "5mg", "daily", base)], [], "weekly", "morning", 29, 2, "positive", 130),
        ("Fatima", "El-Amin", "119", datetime(1986, 1, 30), "en", ["Gestational diabetes follow-up"], [_med("Metformin", "500mg", "2x daily", base)], [], "weekly", "afternoon", 43, 3, "neutral", 25),
        ("Greg", "Walsh", "120", datetime(1956, 9, 9), "en", ["CKD", "Anemia"], [_med("Epoetin", "as directed", "weekly", base)], [], "weekly", "morning", 56, 5, "concerned", 90),
    ]

    pdocs = [
        _patient(doctor_id, *row) for row in patients_data
    ]

    ins = await db.patients.insert_many(pdocs)
    pids = [str(x) for x in ins.inserted_ids]
    print(f"Inserted {len(pids)} patients")

    workflows = []
    reasons = [
        "Routine check-in",
        "Post-op follow-up",
        "Medication review",
        "Pain assessment",
        "Blood pressure check",
        "Diabetes monitoring",
        "Mental health screen",
        "Care coordination",
    ]

    # Today: staggered times in local (ET) morning/afternoon, stored as UTC
    for i, pid in enumerate(pids):
        h = 8 + (i % 10)
        m = (i * 7) % 60
        t_et = today_et_midnight + timedelta(hours=h, minutes=m)
        t = t_et.astimezone(timezone.utc).replace(tzinfo=None)
        if t < now:
            t = now + timedelta(minutes=30 + i * 5)
        if t >= today_next_utc:
            t_et_fb = today_et_midnight + timedelta(hours=14, minutes=i)
            t = t_et_fb.astimezone(timezone.utc).replace(tzinfo=None)
        workflows.append(
            _workflow(
                pid,
                doctor_id,
                t,
                "SCHEDULED",
                "waiting",
                reasons[i % len(reasons)],
            )
        )

    for i in range(min(8, len(pids))):
        t2_et = today_et_midnight + timedelta(hours=16, minutes=15 * i)
        t2 = t2_et.astimezone(timezone.utc).replace(tzinfo=None)
        if t2 <= now:
            t2 = now + timedelta(hours=1, minutes=i * 10)
        workflows.append(
            _workflow(
                pids[i],
                doctor_id,
                t2,
                "SCHEDULED",
                "waiting",
                "Afternoon slot — vitals",
            )
        )

    for day in range(1, 8):
        for j in range(3):
            idx = (day * 3 + j) % len(pids)
            when_et = today_et_midnight + timedelta(days=day, hours=9 + j * 2, minutes=30)
            when = when_et.astimezone(timezone.utc).replace(tzinfo=None)
            st = "SCHEDULED" if when > now + timedelta(hours=1) else "COMPLETE"
            cs = "waiting" if st == "SCHEDULED" else "finished"
            comp = None if st == "SCHEDULED" else when + timedelta(minutes=12)
            workflows.append(
                _workflow(
                    pids[idx],
                    doctor_id,
                    when,
                    st,
                    cs,
                    f"Week plan day +{day}",
                    completed_at=comp,
                )
            )

    for k in range(6):
        when_et = today_et_midnight - timedelta(days=k, hours=3)
        when = when_et.astimezone(timezone.utc).replace(tzinfo=None)
        workflows.append(
            _workflow(
                pids[k % len(pids)],
                doctor_id,
                when,
                "COMPLETE",
                "finished",
                "Completed check-in",
                completed_at=when + timedelta(minutes=8),
            )
        )

    wres = await db.workflows.insert_many(workflows)
    print(f"Inserted {len(wres.inserted_ids)} workflows")

    client.close()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
