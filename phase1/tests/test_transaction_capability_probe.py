import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "tools" / "transaction_capability_probe.py"
SPEC = importlib.util.spec_from_file_location("transaction_capability_probe", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class FakeSession:
    def __init__(self, database):
        self.database = database
        self.in_transaction = False
        self.abort_success = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def start_transaction(self):
        self.in_transaction = True

    def abort_transaction(self):
        if not self.abort_success:
            raise RuntimeError("abort failed")
        for collection in self.database.collections.values():
            collection.documents = [
                document
                for document in collection.documents
                if not document.get(MODULE.PROBE_FIELD)
            ]
        self.in_transaction = False


class FakeCollection:
    def __init__(self, session):
        self.session = session
        self.documents = []
        self.fail_probe_insert = False
        self.fail_delete = False
        self.hide_owner = False
        self.delete_filters = []

    def insert_one(self, document, session=None):
        if document.get(MODULE.PROBE_FIELD) and self.fail_probe_insert:
            raise RuntimeError("insert failed")
        self.documents.append(dict(document))

    def count_documents(self, query):
        if MODULE.OWNERSHIP_FIELD in query and self.hide_owner:
            return 0
        return sum(all(document.get(key) == value for key, value in query.items())
                   for document in self.documents)

    def delete_one(self, query):
        self.delete_filters.append(dict(query))
        if self.fail_delete:
            raise RuntimeError("cleanup failed")
        self.documents = [
            document for document in self.documents
            if not all(document.get(key) == value for key, value in query.items())
        ]


class FakeDatabase:
    def __init__(self):
        self.collections = {}
        self.next_collection = None

    def __getitem__(self, name):
        if name not in self.collections:
            self.collections[name] = FakeCollection(self.session)
        return self.collections[name]

    def list_collection_names(self):
        return list(self.collections)


class FakeClient:
    def __init__(self, *_args, **_kwargs):
        self.database = FakeDatabase()
        self.database.session = FakeSession(self.database)
        self.session = self.database.session
        self.closed = False

    def __getitem__(self, _name):
        return self.database

    def start_session(self):
        return self.session

    def close(self):
        self.closed = True


class TransactionProbeTests(unittest.TestCase):
    def setUp(self):
        self.original_client = MODULE.MongoClient
        self.client = FakeClient()
        MODULE.MongoClient = lambda *_args, **_kwargs: self.client

    def tearDown(self):
        MODULE.MongoClient = self.original_client

    def run_probe(self, **kwargs):
        return MODULE.run_disposable_probe(
            "unused",
            "smartschedule_test_local",
            "DISPOSABLE_ONLY",
            True,
            **kwargs,
        )

    def test_requires_explicit_confirmation_and_disposable_setting(self):
        self.assertIn("unverified", MODULE.run_disposable_probe(
            "unused", "smartschedule_test_local", "DISPOSABLE_ONLY"
        ))
        self.assertIn("unverified", MODULE.run_disposable_probe(
            "unused", "smartschedule_test_local", "", True
        ))

    def test_rejects_production_and_non_test_database_names(self):
        for name in ("timetableDB", "smartschedule", "smartschedule_biometric", "school_backup"):
            result = MODULE.run_disposable_probe("unused", name, "DISPOSABLE_ONLY", True)
            self.assertIn("unverified", result)

    def test_successful_abort_verifies_rollback_and_cleans_only_marker(self):
        result = self.run_probe()
        self.assertEqual(result, "verified")
        self.assertEqual(len(self.client.database.collections), 1)
        collection = next(iter(self.client.database.collections.values()))
        self.assertEqual(collection.documents, [])
        self.assertEqual(len(collection.delete_filters), 1)
        self.assertEqual(
            set(collection.delete_filters[0]),
            {MODULE.OWNERSHIP_FIELD},
        )

    def test_failed_abort_is_reported_without_cleanup(self):
        self.client.session.abort_success = False
        result = self.run_probe()
        self.assertIn("abort_failed", result)
        collection = next(iter(self.client.database.collections.values()))
        self.assertEqual(collection.delete_filters, [])

    def test_insert_failure_aborts_and_cleans_owned_marker(self):
        original_getitem = FakeDatabase.__getitem__

        def configured_getitem(database, name):
            collection = original_getitem(database, name)
            collection.fail_probe_insert = True
            return collection

        FakeDatabase.__getitem__ = configured_getitem
        try:
            result = self.run_probe()
        finally:
            FakeDatabase.__getitem__ = original_getitem
        self.assertIn("RuntimeError", result)
        collection = next(iter(self.client.database.collections.values()))
        self.assertEqual(collection.documents, [])

    def test_existing_collection_collision_never_deletes_it(self):
        self.client.database.collections["inventory_probe_collision"] = FakeCollection(self.client.session)
        original_uuid = MODULE.uuid.uuid4
        MODULE.uuid.uuid4 = lambda: type("Uuid", (), {"hex": "collision"})()
        try:
            result = self.run_probe()
        finally:
            MODULE.uuid.uuid4 = original_uuid
        self.assertIn("already exists", result)
        self.assertIn("inventory_probe_collision", self.client.database.collections)

    def test_ownership_verification_failure_refuses_cleanup(self):
        original_getitem = FakeDatabase.__getitem__

        def configured_getitem(database, name):
            collection = original_getitem(database, name)
            collection.hide_owner = True
            return collection

        FakeDatabase.__getitem__ = configured_getitem
        try:
            result = self.run_probe()
        finally:
            FakeDatabase.__getitem__ = original_getitem
        self.assertIn("ownership was not verified", result)
        collection = next(iter(self.client.database.collections.values()))
        self.assertEqual(collection.delete_filters, [])

    def test_cleanup_failure_is_reported(self):
        original_getitem = FakeDatabase.__getitem__

        def configured_getitem(database, name):
            collection = original_getitem(database, name)
            collection.fail_delete = True
            return collection

        FakeDatabase.__getitem__ = configured_getitem
        try:
            result = self.run_probe()
        finally:
            FakeDatabase.__getitem__ = original_getitem
        self.assertIn("cleanup_failed", result)


if __name__ == "__main__":
    unittest.main()
