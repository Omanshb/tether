"""
MongoDB connection management using Motor (async driver).

All durable app state (patients, calls, workflows, doctor profile, notifications,
embeddings) lives in MongoDB. Restarting the API or Next.js does not clear it.
"""
import logging
import re
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)


def _masked_mongodb_uri(uri: str) -> str:
    """Redact userinfo for logs (mongodb+srv://user:pass@host → mongodb+srv://***@host)."""
    if not uri:
        return "(empty)"
    # user:pass@ between scheme:// and host
    return re.sub(r"(://)([^/@]+)(@)", r"\1***\3", uri, count=1)


class MongoDB:
    client: Optional[AsyncIOMotorClient] = None
    db: Optional[AsyncIOMotorDatabase] = None


mongodb = MongoDB()


async def connect_to_mongo():
    """Connect to MongoDB (Atlas or self-hosted). Single source of truth for persisted data."""
    mongodb.client = AsyncIOMotorClient(settings.MONGODB_URI)
    mongodb.db = mongodb.client[settings.MONGODB_DB_NAME]

    await mongodb.client.admin.command("ping")
    logger.info(
        "MongoDB ready — db=%s uri=%s (patients/calls/workflows/doctors/notifications/embeddings persist here; restarting the app does not erase data).",
        settings.MONGODB_DB_NAME,
        _masked_mongodb_uri(settings.MONGODB_URI),
    )


async def close_mongo_connection():
    """Close MongoDB connection"""
    if mongodb.client:
        mongodb.client.close()
        print("MongoDB connection closed")


def get_database() -> AsyncIOMotorDatabase:
    """Get database instance"""
    if mongodb.db is None:
        raise RuntimeError("MongoDB not connected")
    return mongodb.db


# Collection accessors
def get_patients_collection():
    return get_database()["patients"]


def get_calls_collection():
    return get_database()["calls"]


def get_workflows_collection():
    return get_database()["workflows"]


def get_notifications_collection():
    return get_database()["notifications"]


def get_embeddings_collection():
    return get_database()["embeddings"]


def get_doctors_collection():
    return get_database()["doctors"]

