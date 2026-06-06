"""
MongoDB Setup Script
Creates all collections, indexes, and seeds demo data for Tether
"""
import asyncio
from datetime import datetime, timedelta
from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "tether")


async def setup_database():
    """Setup MongoDB collections and indexes"""
    
    print(f"Connecting to MongoDB Atlas...")
    client = AsyncIOMotorClient(MONGODB_URI)
    db = client[MONGODB_DB_NAME]
    
    # Verify connection
    await client.admin.command("ping")
    print(f"✅ Connected to database: {MONGODB_DB_NAME}")
    
    # ========================================
    # CREATE COLLECTIONS
    # ========================================
    collections_to_create = [
        "doctors",
        "patients", 
        "calls",
        "workflows",
        "notifications",
        "embeddings"
    ]
    
    existing_collections = await db.list_collection_names()
    
    for collection_name in collections_to_create:
        if collection_name not in existing_collections:
            await db.create_collection(collection_name)
            print(f"✅ Created collection: {collection_name}")
        else:
            print(f"⏭️  Collection already exists: {collection_name}")
    
    # ========================================
    # CREATE INDEXES
    # ========================================
    print("\n📊 Creating indexes...")
    
    # Doctors indexes
    await db.doctors.create_index("email", unique=True)
    print("✅ Index: doctors.email (unique)")
    
    # Patients indexes
    await db.patients.create_index("doctor_id")
    await db.patients.create_index("phone")
    await db.patients.create_index([("doctor_id", 1), ("last_name", 1)])
    print("✅ Indexes: patients.doctor_id, patients.phone, patients.(doctor_id, last_name)")
    
    # Calls indexes
    await db.calls.create_index("patient_id")
    await db.calls.create_index("doctor_id")
    await db.calls.create_index("workflow_id")
    await db.calls.create_index([("doctor_id", 1), ("created_at", -1)])
    print("✅ Indexes: calls.patient_id, calls.doctor_id, calls.workflow_id")
    
    # Workflows indexes
    await db.workflows.create_index("patient_id")
    await db.workflows.create_index("doctor_id")
    await db.workflows.create_index("status")
    await db.workflows.create_index([("status", 1), ("scheduled_for", 1)])
    print("✅ Indexes: workflows.patient_id, workflows.status, workflows.(status, scheduled_for)")
    
    # Notifications indexes
    await db.notifications.create_index("doctor_id")
    await db.notifications.create_index([("doctor_id", 1), ("read", 1)])
    await db.notifications.create_index([("doctor_id", 1), ("created_at", -1)])
    print("✅ Indexes: notifications.doctor_id, notifications.(doctor_id, read)")
    
    # Embeddings indexes
    await db.embeddings.create_index("patient_id")
    await db.embeddings.create_index([("patient_id", 1), ("source_type", 1)])
    print("✅ Indexes: embeddings.patient_id, embeddings.(patient_id, source_type)")
    
    # ========================================
    # SEED DEMO DATA
    # ========================================
    print("\n🌱 Seeding demo data...")
    
    SEED_DOCTOR_EMAIL = "omansh.bainsla@tether.health"
    LEGACY_DOCTOR_EMAIL = "dr.chen@tether.health"

    existing_doctor = await db.doctors.find_one({"email": SEED_DOCTOR_EMAIL})
    if not existing_doctor:
        existing_doctor = await db.doctors.find_one({"email": LEGACY_DOCTOR_EMAIL})

    if existing_doctor:
        doctor_id = str(existing_doctor["_id"])
        # Upgrade legacy demo doctor (Sarah Chen) to Omansh Bainsla in place.
        if existing_doctor.get("email") == LEGACY_DOCTOR_EMAIL or (
            existing_doctor.get("first_name") == "Sarah"
            and existing_doctor.get("last_name") == "Chen"
        ):
            await db.doctors.update_one(
                {"_id": existing_doctor["_id"]},
                {
                    "$set": {
                        "email": SEED_DOCTOR_EMAIL,
                        "first_name": "Omansh",
                        "last_name": "Bainsla",
                        "name": "Omansh Bainsla",
                        "specialty": existing_doctor.get("specialty") or "Internal Medicine",
                        "updated_at": datetime.utcnow(),
                    }
                },
            )
            print(f"✅ Updated demo doctor to Omansh Bainsla ({doctor_id})")
        else:
            print(f"⏭️  Demo doctor already exists: {doctor_id}")
    else:
        # Create demo doctor
        doctor_result = await db.doctors.insert_one({
            "email": SEED_DOCTOR_EMAIL,
            "first_name": "Omansh",
            "last_name": "Bainsla",
            "name": "Omansh Bainsla",
            "specialty": "Internal Medicine",
            "phone": "+14155551234",
            "created_at": datetime.utcnow(),
            "settings": {
                "notification_email": True,
                "notification_push": True,
                "default_check_in_frequency": "weekly",
                "default_call_time": "morning",
                "max_retry_attempts": 3,
                "weekly_call_target": 35,
                "notification_critical": True,
                "notification_call_completion": True,
                "notification_daily_summary": False,
            },
        })
        doctor_id = str(doctor_result.inserted_id)
        print(f"✅ Created demo doctor: Omansh Bainsla ({doctor_id})")
    
    # Check if demo patients already exist
    existing_patients = await db.patients.count_documents({"doctor_id": doctor_id})
    
    if existing_patients > 0:
        print(f"⏭️  Demo patients already exist: {existing_patients} patients")
    else:
        # Create demo patients
        demo_patients = [
            {
                "doctor_id": doctor_id,
                "first_name": "John",
                "last_name": "Smith",
                "phone": "+14155550001",
                "email": "john.smith@email.com",
                "date_of_birth": datetime(1958, 3, 15),
                "language": "en",
                "conditions": ["Type 2 Diabetes", "Hypertension", "Recent hip replacement"],
                "medications": [
                    {"name": "Metformin", "dosage": "500mg", "frequency": "2x daily", "start_date": datetime(2023, 1, 1)},
                    {"name": "Lisinopril", "dosage": "10mg", "frequency": "1x daily", "start_date": datetime(2023, 1, 1)},
                    {"name": "Oxycodone", "dosage": "5mg", "frequency": "as needed", "start_date": datetime(2026, 1, 3)}
                ],
                "allergies": ["Penicillin"],
                "recent_procedures": [
                    {"name": "Hip Replacement Surgery", "date": datetime(2026, 1, 3), "notes": "Left hip, successful"}
                ],
                "check_in_frequency": "daily",
                "preferred_call_time": "morning",
                "availability": [
                    {"day_of_week": 1, "start_time": "09:00", "end_time": "12:00"},
                    {"day_of_week": 2, "start_time": "09:00", "end_time": "12:00"},
                    {"day_of_week": 3, "start_time": "09:00", "end_time": "12:00"},
                    {"day_of_week": 4, "start_time": "09:00", "end_time": "12:00"},
                    {"day_of_week": 5, "start_time": "09:00", "end_time": "12:00"},
                ],
                "latest_pain_level": 7,
                "latest_sentiment": "concerned",
                "risk_score": 72,
                "last_call_date": datetime.utcnow() - timedelta(hours=2),
                "next_scheduled_call": datetime.utcnow() + timedelta(days=1),
                "notes": [
                    {"content": "Post-op day 7. Recovery on track but pain management needs attention.", "created_at": datetime.utcnow() - timedelta(days=1)},
                    {"content": "Consider adjusting pain management if pain continues >7/10 for 48 hours.", "created_at": datetime.utcnow() - timedelta(hours=2)}
                ],
                "created_at": datetime.utcnow() - timedelta(days=7),
                "updated_at": datetime.utcnow()
            },
            {
                "doctor_id": doctor_id,
                "first_name": "Mary",
                "last_name": "Johnson",
                "phone": "+14155550002",
                "email": "mary.johnson@email.com",
                "date_of_birth": datetime(1965, 7, 22),
                "language": "en",
                "conditions": ["Breast Cancer (remission)", "Anxiety"],
                "medications": [
                    {"name": "Tamoxifen", "dosage": "20mg", "frequency": "1x daily", "start_date": datetime(2024, 6, 1)},
                    {"name": "Sertraline", "dosage": "50mg", "frequency": "1x daily", "start_date": datetime(2024, 8, 1)}
                ],
                "allergies": [],
                "recent_procedures": [],
                "check_in_frequency": "weekly",
                "preferred_call_time": "afternoon",
                "availability": [
                    {"day_of_week": 1, "start_time": "14:00", "end_time": "17:00"},
                    {"day_of_week": 3, "start_time": "14:00", "end_time": "17:00"},
                    {"day_of_week": 5, "start_time": "14:00", "end_time": "17:00"},
                ],
                "latest_pain_level": 2,
                "latest_sentiment": "positive",
                "risk_score": 25,
                "last_call_date": datetime.utcnow() - timedelta(days=3),
                "next_scheduled_call": datetime.utcnow() + timedelta(days=4),
                "notes": [
                    {"content": "Doing well on current medication regimen. Energy levels improving.", "created_at": datetime.utcnow() - timedelta(days=3)}
                ],
                "created_at": datetime.utcnow() - timedelta(days=180),
                "updated_at": datetime.utcnow() - timedelta(days=3)
            },
            {
                "doctor_id": doctor_id,
                "first_name": "Robert",
                "last_name": "Lee",
                "phone": "+14155550003",
                "email": "robert.lee@email.com",
                "date_of_birth": datetime(1972, 11, 8),
                "language": "en",
                "conditions": ["Chronic Back Pain", "High Cholesterol"],
                "medications": [
                    {"name": "Gabapentin", "dosage": "300mg", "frequency": "3x daily", "start_date": datetime(2025, 3, 1)},
                    {"name": "Atorvastatin", "dosage": "20mg", "frequency": "1x daily", "start_date": datetime(2024, 1, 1)}
                ],
                "allergies": ["Sulfa drugs"],
                "recent_procedures": [],
                "check_in_frequency": "biweekly",
                "preferred_call_time": "morning",
                "availability": [
                    {"day_of_week": 2, "start_time": "08:00", "end_time": "10:00"},
                    {"day_of_week": 4, "start_time": "08:00", "end_time": "10:00"},
                ],
                "latest_pain_level": 4,
                "latest_sentiment": "neutral",
                "risk_score": 35,
                "last_call_date": datetime.utcnow() - timedelta(days=7),
                "next_scheduled_call": datetime.utcnow() + timedelta(days=7),
                "notes": [
                    {"content": "Pain stable with current medication. Continue monitoring.", "created_at": datetime.utcnow() - timedelta(days=7)}
                ],
                "created_at": datetime.utcnow() - timedelta(days=300),
                "updated_at": datetime.utcnow() - timedelta(days=7)
            },
            {
                "doctor_id": doctor_id,
                "first_name": "Lisa",
                "last_name": "Chen",
                "phone": "+14155550004",
                "email": "lisa.chen@email.com",
                "date_of_birth": datetime(1980, 4, 30),
                "language": "zh",
                "conditions": ["Gestational Diabetes (monitoring)", "Pregnancy"],
                "medications": [
                    {"name": "Prenatal Vitamins", "dosage": "1 tablet", "frequency": "1x daily", "start_date": datetime(2025, 9, 1)},
                    {"name": "Insulin (if needed)", "dosage": "as directed", "frequency": "as needed", "start_date": datetime(2025, 11, 1)}
                ],
                "allergies": [],
                "recent_procedures": [],
                "check_in_frequency": "weekly",
                "preferred_call_time": "afternoon",
                "availability": [
                    {"day_of_week": 1, "start_time": "13:00", "end_time": "16:00"},
                    {"day_of_week": 2, "start_time": "13:00", "end_time": "16:00"},
                    {"day_of_week": 3, "start_time": "13:00", "end_time": "16:00"},
                    {"day_of_week": 4, "start_time": "13:00", "end_time": "16:00"},
                    {"day_of_week": 5, "start_time": "13:00", "end_time": "16:00"},
                ],
                "latest_pain_level": 1,
                "latest_sentiment": "positive",
                "risk_score": 40,
                "last_call_date": datetime.utcnow() - timedelta(days=5),
                "next_scheduled_call": datetime.utcnow() + timedelta(days=2),
                "notes": [
                    {"content": "Blood sugar levels stable. Continue current diet plan.", "created_at": datetime.utcnow() - timedelta(days=5)}
                ],
                "created_at": datetime.utcnow() - timedelta(days=60),
                "updated_at": datetime.utcnow() - timedelta(days=5)
            },
            {
                "doctor_id": doctor_id,
                "first_name": "James",
                "last_name": "Wilson",
                "phone": "+14155550005",
                "email": "james.wilson@email.com",
                "date_of_birth": datetime(1955, 9, 12),
                "language": "en",
                "conditions": ["COPD", "Atrial Fibrillation"],
                "medications": [
                    {"name": "Albuterol Inhaler", "dosage": "2 puffs", "frequency": "as needed", "start_date": datetime(2022, 1, 1)},
                    {"name": "Tiotropium", "dosage": "18mcg", "frequency": "1x daily", "start_date": datetime(2022, 1, 1)},
                    {"name": "Apixaban", "dosage": "5mg", "frequency": "2x daily", "start_date": datetime(2023, 6, 1)}
                ],
                "allergies": ["Aspirin"],
                "recent_procedures": [],
                "check_in_frequency": "weekly",
                "preferred_call_time": "morning",
                "availability": [
                    {"day_of_week": 1, "start_time": "10:00", "end_time": "12:00"},
                    {"day_of_week": 3, "start_time": "10:00", "end_time": "12:00"},
                    {"day_of_week": 5, "start_time": "10:00", "end_time": "12:00"},
                ],
                "latest_pain_level": 3,
                "latest_sentiment": "concerned",
                "risk_score": 55,
                "last_call_date": datetime.utcnow() - timedelta(days=2),
                "next_scheduled_call": datetime.utcnow() + timedelta(hours=6),
                "notes": [
                    {"content": "Slightly increased shortness of breath. Monitor closely.", "created_at": datetime.utcnow() - timedelta(days=2)}
                ],
                "created_at": datetime.utcnow() - timedelta(days=400),
                "updated_at": datetime.utcnow() - timedelta(days=2)
            }
        ]
        
        result = await db.patients.insert_many(demo_patients)
        print(f"✅ Created {len(result.inserted_ids)} demo patients")
        
        # Get patient IDs for creating sample calls
        patient_ids = [str(id) for id in result.inserted_ids]
        
        # Create some sample completed calls
        sample_calls = [
            {
                "patient_id": patient_ids[0],  # John Smith
                "doctor_id": doctor_id,
                "workflow_id": "sample_workflow_1",
                "vapi_call_id": "sample_vapi_1",
                "status": "completed",
                "direction": "outbound",
                "start_time": datetime.utcnow() - timedelta(hours=2, minutes=30),
                "end_time": datetime.utcnow() - timedelta(hours=2, minutes=25),
                "duration": 300,
                "transcript": "Assistant: Hi John, this is Riley calling from Omansh Bainsla's office. I'm here for a quick check-in to pass updates to your care team — I can't book appointments on this line. How are you feeling today?\n\nPatient: Hi, I'm doing okay but the pain in my hip has been pretty bad.\n\nAssistant: I'm sorry to hear that. On a scale of 1 to 10, how would you rate your pain right now?\n\nPatient: I'd say about a 7. The pills aren't working like they used to.\n\nAssistant: I've noted that. Are you experiencing any other symptoms?\n\nPatient: I couldn't sleep at all last night because of the pain. I'm really tired.\n\nAssistant: I understand. I'll make sure Omansh Bainsla knows about this. Is there anything else you'd like me to pass along?\n\nPatient: Can you ask if I can get something stronger for the pain?\n\nAssistant: I'll definitely pass that question along. They'll follow up with you about your pain management. If you need to book a visit, the front desk handles scheduling — I can note that you'd like a callback about timing.\n\nPatient: Okay, that works.\n\nAssistant: Thank you, John. I'll pass everything along. Take care.",
                "summary": "Patient reported increased pain (7/10) in hip area. Current pain medication not providing adequate relief. Patient requesting stronger pain management options. Sleep disrupted due to pain. Agreed office can follow up on scheduling separately.",
                "extracted_data": {
                    "pain_level": 7,
                    "sentiment": "concerned",
                    "medication_adherence": "taking as prescribed",
                    "side_effects": [],
                    "new_symptoms": ["sleep disruption", "fatigue"],
                    "patient_questions": ["Can I get something stronger for the pain?"],
                    "appointment_requested": False,
                    "key_quotes": ["The pills aren't working like they used to", "I couldn't sleep at all last night because of the pain"]
                },
                "urgency_score": 72,
                "urgency_level": "high",
                "escalated": True,
                "escalation_reason": "High pain level reported: 7/10",
                "created_at": datetime.utcnow() - timedelta(hours=2)
            },
            {
                "patient_id": patient_ids[1],  # Mary Johnson
                "doctor_id": doctor_id,
                "workflow_id": "sample_workflow_2",
                "vapi_call_id": "sample_vapi_2",
                "status": "completed",
                "direction": "outbound",
                "start_time": datetime.utcnow() - timedelta(days=3, hours=2),
                "end_time": datetime.utcnow() - timedelta(days=3, hours=1, minutes=56),
                "duration": 240,
                "transcript": "Assistant: Hi Mary, this is the health assistant from Omansh Bainsla's office. How are you doing today?\n\nPatient: I'm doing really well, actually! Much better than last month.\n\nAssistant: That's wonderful to hear! How is your energy level?\n\nPatient: So much better. I've been able to go for walks again.\n\nAssistant: That's great progress. How about any pain - on a scale of 1 to 10?\n\nPatient: Maybe a 2. Just some minor aches.\n\nAssistant: Good. Are you taking your medications as prescribed?\n\nPatient: Yes, every day without fail.\n\nAssistant: Excellent. Any side effects or concerns?\n\nPatient: No, everything seems fine.\n\nAssistant: Perfect. I'll let Omansh Bainsla know you're doing well. Take care!",
                "summary": "Patient doing well. Energy levels significantly improved, able to resume walking. Minimal pain (2/10). Medication adherence excellent with no side effects reported.",
                "extracted_data": {
                    "pain_level": 2,
                    "sentiment": "positive",
                    "medication_adherence": "taking as prescribed",
                    "side_effects": [],
                    "new_symptoms": [],
                    "patient_questions": [],
                    "appointment_requested": False,
                    "key_quotes": ["I'm doing really well, actually!", "I've been able to go for walks again"]
                },
                "urgency_score": 15,
                "urgency_level": "low",
                "escalated": False,
                "escalation_reason": None,
                "created_at": datetime.utcnow() - timedelta(days=3)
            }
        ]
        
        await db.calls.insert_many(sample_calls)
        print(f"✅ Created {len(sample_calls)} sample call records")
        
        # Create sample notifications
        sample_notifications = [
            {
                "doctor_id": doctor_id,
                "patient_id": patient_ids[0],
                "call_id": "sample_call_1",
                "type": "escalation",
                "urgency_level": "high",
                "title": "High Pain Alert: John Smith",
                "message": "Patient reported pain level 7/10. Current pain medication not providing adequate relief. Requested stronger pain management.",
                "read": False,
                "resolved": False,
                "created_at": datetime.utcnow() - timedelta(hours=2)
            },
            {
                "doctor_id": doctor_id,
                "patient_id": patient_ids[0],
                "call_id": "sample_call_1",
                "type": "call_completed",
                "urgency_level": "medium",
                "title": "Check-in logged: John Smith",
                "message": "Pain level and medication question recorded for provider review.",
                "read": False,
                "resolved": False,
                "created_at": datetime.utcnow() - timedelta(hours=2)
            },
            {
                "doctor_id": doctor_id,
                "patient_id": patient_ids[1],
                "call_id": "sample_call_2",
                "type": "call_completed",
                "urgency_level": "low",
                "title": "Check-in Complete: Mary Johnson",
                "message": "Weekly check-in completed. Patient doing well, no concerns.",
                "read": True,
                "resolved": True,
                "resolved_at": datetime.utcnow() - timedelta(days=2),
                "created_at": datetime.utcnow() - timedelta(days=3)
            }
        ]
        
        await db.notifications.insert_many(sample_notifications)
        print(f"✅ Created {len(sample_notifications)} sample notifications")
    
    # ========================================
    # SUMMARY
    # ========================================
    print("\n" + "="*50)
    print("✅ DATABASE SETUP COMPLETE!")
    print("="*50)
    
    # Print collection counts
    print("\n📊 Collection Summary:")
    for collection_name in collections_to_create:
        count = await db[collection_name].count_documents({})
        print(f"   {collection_name}: {count} documents")
    
    print("\n🔑 Demo Login:")
    print("   Email: omansh.bainsla@tether.health")
    print(f"   Doctor ID: {doctor_id}")
    
    client.close()
    print("\n✅ MongoDB connection closed.")


if __name__ == "__main__":
    asyncio.run(setup_database())

