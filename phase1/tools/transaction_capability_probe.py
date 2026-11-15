"""Optional transaction probe for an explicitly disposable MongoDB database.

The probe creates a uniquely named collection only after confirming that it
does not exist. It writes an ownership marker, tests an abort, and removes
only that marker after successful rollback verification. It never drops a
collection.
"""
from __future__ import annotations

import os
import uuid

from pymongo import MongoClient

PRODUCTION_DATABASES = {
    "timetabledb",
    "smartschedule",
    "smartschedule_biometric",
}
OWNERSHIP_FIELD = "_smart_schedule_probe_owner"
PROBE_FIELD = "_smart_schedule_probe_document"


def _configuration_is_explicitly_disposable(
    database_name: str,
    confirmation: str,
    disposable_database: bool,
) -> bool:
    return (
        disposable_database
        and confirmation == "DISPOSABLE_ONLY"
        and database_name.lower() not in PRODUCTION_DATABASES
        and database_name.startswith("smartschedule_test_")
    )


def run_disposable_probe(
    uri: str,
    database_name: str,
    confirmation: str = "",
    disposable_database: bool = False,
) -> str:
    if not _configuration_is_explicitly_disposable(
        database_name, confirmation, disposable_database
    ):
        return (
            "unverified: explicit disposable database configuration and "
            "confirmation are required; a name prefix is not proof"
        )

    client = MongoClient(
        uri,
        serverSelectionTimeoutMS=5000,
        appname="SmartScheduleTransactionProbe",
    )
    collection_name = f"inventory_probe_{uuid.uuid4().hex}"
    owner_marker = uuid.uuid4().hex
    database = client[database_name]
    collection = None
    ownership_established = False
    transaction_aborted = False
    try:
        if collection_name in database.list_collection_names():
            return "unverified: generated collection already exists; no cleanup attempted"

        collection = database[collection_name]
        collection.insert_one({OWNERSHIP_FIELD: owner_marker})
        ownership_established = True

        with client.start_session() as session:
            session.start_transaction()
            try:
                collection.insert_one({PROBE_FIELD: True}, session=session)
            except Exception:
                try:
                    session.abort_transaction()
                except Exception as abort_error:
                    return f"unsupported_or_unverified: abort_failed:{type(abort_error).__name__}"
                transaction_aborted = True
                try:
                    collection.delete_one({OWNERSHIP_FIELD: owner_marker})
                except Exception as cleanup_error:
                    return f"unsupported_or_unverified: cleanup_failed:{type(cleanup_error).__name__}"
                raise
            else:
                try:
                    session.abort_transaction()
                    transaction_aborted = True
                except Exception as abort_error:
                    return f"unsupported_or_unverified: abort_failed:{type(abort_error).__name__}"

        if collection.count_documents({PROBE_FIELD: True}) != 0:
            return "unsupported_or_unverified: transaction rollback was not verified"

        owner_count = collection.count_documents({OWNERSHIP_FIELD: owner_marker})
        if owner_count != 1:
            return "unsupported_or_unverified: collection ownership was not verified"

        try:
            collection.delete_one({OWNERSHIP_FIELD: owner_marker})
        except Exception as cleanup_error:
            return f"unsupported_or_unverified: cleanup_failed:{type(cleanup_error).__name__}"
        if collection.count_documents({OWNERSHIP_FIELD: owner_marker}) != 0:
            return "unsupported_or_unverified: ownership cleanup was not verified"
        return "verified"
    except Exception as exc:
        if ownership_established and not transaction_aborted:
            return (
                f"unsupported_or_unverified: {type(exc).__name__}; "
                "cleanup_refused: transaction abort was not verified; manual review required"
            )
        return f"unsupported_or_unverified: {type(exc).__name__}"
    finally:
        client.close()


def main() -> int:
    uri = os.getenv("SMARTSCHEDULE_TEST_MONGO_URI")
    database = os.getenv("SMARTSCHEDULE_TEST_MONGO_DB")
    confirmation = os.getenv("SMARTSCHEDULE_TRANSACTION_PROBE_CONFIRM", "")
    disposable = os.getenv("SMARTSCHEDULE_TEST_MONGO_DISPOSABLE", "").lower() == "true"
    if not uri or not database or not confirmation or not disposable:
        print("unverified: disposable settings and explicit confirmation are required")
        return 0
    print(run_disposable_probe(uri, database, confirmation, disposable))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
