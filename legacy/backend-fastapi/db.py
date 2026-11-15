"""MongoDB access. The client is created lazily so imports never need a live DB."""
import pymongo
from config import settings

_client = None


def get_client():
    global _client
    if _client is None:
        if not settings.MONGO_URI:
            raise RuntimeError("MONGO_URI is not set. Copy .env.example to .env and configure it.")
        kwargs = {"tls": True, "tlsAllowInvalidCertificates": False} if settings.MONGO_TLS else {}
        _client = pymongo.MongoClient(settings.MONGO_URI, **kwargs)
    return _client


def get_db():
    return get_client()[settings.MONGO_DB_NAME]


def get_timetables():
    return get_db()["timetables"]
