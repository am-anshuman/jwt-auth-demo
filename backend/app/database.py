import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import settings

logger = logging.getLogger(__name__)

client: Optional[AsyncIOMotorClient] = None
db: Optional[AsyncIOMotorDatabase] = None


async def connect_to_mongo() -> None:
    global client, db
    client = AsyncIOMotorClient(settings.mongodb_url, tz_aware=True)
    db = client[settings.mongodb_db_name]

    # Enforced at the DB level, not just app level - protects against races.
    await db.users.create_index("username", unique=True)
    await db.users.create_index("email", unique=True)
    await db.refresh_tokens.create_index("token_hash", unique=True)
    # TTL index: MongoDB automatically deletes expired refresh tokens for us.
    await db.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)

    logger.info("Connected to MongoDB (db=%s)", settings.mongodb_db_name)


async def close_mongo_connection() -> None:
    if client:
        client.close()
        logger.info("MongoDB connection closed")


def get_db() -> AsyncIOMotorDatabase:
    if db is None:
        raise RuntimeError("Database not initialized - did startup run correctly?")
    return db
