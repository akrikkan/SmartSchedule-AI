
"""Phase 1E: Database Repository Interface & In-Memory Dry-Run Repository.

Provides:
  1. InMemoryRepository: In-memory store simulating MongoDB collections.
  2. Unique constraint enforcement.
  3. Immutable timetable version protection.
  4. Thread-safe repository operations.
  5. Atomic transactions with rollback support.
  6. SafetyGuard: Prevents unauthorized live database writes.
"""

from __future__ import annotations

import copy
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
from threading import RLock
from typing import Any, Iterator

from phase1.database.indexes import COLLECTION_INDEXES


class LiveDatabaseWriteProhibitedError(RuntimeError):
    """Raised when an unauthorized live database write is attempted."""
    pass


class UniqueConstraintViolationError(ValueError):
    """Raised when an operation violates a unique index constraint."""
    pass


class ImmutableVersionError(RuntimeError):
    """Raised when an update is attempted on an immutable timetable version."""
    pass


def to_dict(obj: Any) -> dict[str, Any]:
    """Convert a dataclass or dictionary to a dictionary."""
    if is_dataclass(obj):
        return asdict(obj)

    if isinstance(obj, dict):
        return copy.deepcopy(obj)

    raise TypeError(f"Expected dataclass or dict, got {type(obj)}")


class InMemoryRepository:
    """Thread-safe in-memory repository for testing and dry-run operations."""

    def __init__(self, tenant_id: str = "school_default") -> None:
        self.tenant_id = tenant_id
        self._lock = RLock()

        self._custom_indexes: dict[str, list[dict[str, Any]]] = {}

        self._collections: dict[str, list[dict[str, Any]]] = {
            collection: []
            for collection in COLLECTION_INDEXES.keys()
        }

        self._immutable_versions: set[str] = set()

    @contextmanager
    def atomic(self) -> Iterator[None]:
        """
        Execute multiple repository operations as one transaction.

        All changes are rolled back if an exception occurs.

        Nested transactions are supported through RLock.
        """
        with self._lock:
            collections_snapshot = copy.deepcopy(self._collections)
            indexes_snapshot = copy.deepcopy(self._custom_indexes)
            immutable_snapshot = copy.deepcopy(self._immutable_versions)

            try:
                yield

            except BaseException:
                self._collections = collections_snapshot
                self._custom_indexes = indexes_snapshot
                self._immutable_versions = immutable_snapshot
                raise

    def register_collection(
        self,
        collection_name: str,
        indexes: list[dict[str, Any]] | None = None,
    ) -> None:
        """Register a collection with optional custom indexes."""
        with self._lock:
            if collection_name not in self._collections:
                self._collections[collection_name] = []

            if indexes is not None:
                self._custom_indexes[collection_name] = copy.deepcopy(indexes)

    def _matches_filter(
        self,
        doc: dict[str, Any],
        filter_dict: dict[str, Any],
    ) -> bool:
        """Match a document using exact values and list membership."""
        for key, expected in filter_dict.items():
            if key not in doc:
                return False

            actual = doc[key]

            if isinstance(actual, list):
                if isinstance(expected, list):
                    if not set(expected).issubset(set(actual)):
                        return False
                elif expected not in actual:
                    return False

            elif actual != expected:
                return False

        return True

    def _check_unique_constraints(
        self,
        collection: str,
        new_doc: dict[str, Any],
        exclude_index: int | None = None,
    ) -> None:
        """
        Validate unique indexes.

        exclude_index allows an existing document to be excluded
        when validating an update.
        """
        indexes = (
            self._custom_indexes.get(collection)
            or COLLECTION_INDEXES.get(collection, [])
        )

        existing_docs = self._collections.get(collection, [])

        for index in indexes:
            if not index.get("unique"):
                continue

            keys = index["keys"]
            is_sparse = index.get("sparse", False)

            key_values: dict[str, Any] = {}
            skip_check = False

            for key_field, _ in keys:
                value = new_doc.get(key_field)

                if value is None and is_sparse:
                    skip_check = True
                    break

                key_values[key_field] = value

            if skip_check:
                continue

            for position, existing in enumerate(existing_docs):
                if position == exclude_index:
                    continue

                matches = all(
                    existing.get(key) == value
                    for key, value in key_values.items()
                )

                if matches:
                    raise UniqueConstraintViolationError(
                        f"Unique constraint '{index['name']}' violated "
                        f"in collection '{collection}' "
                        f"for keys {key_values}"
                    )

    def insert_one(
        self,
        collection: str,
        doc: Any,
    ) -> dict[str, Any]:
        """Validate and insert one document."""
        with self._lock:
            if hasattr(doc, "validate") and callable(doc.validate):
                doc.validate()

            doc_dict = to_dict(doc)

            if collection == "timetable_lessons":
                version_id = doc_dict.get("version_id")

                if version_id in self._immutable_versions:
                    raise ImmutableVersionError(
                        "Cannot insert lessons into locked immutable "
                        f"timetable version '{version_id}'"
                    )

            if collection not in self._collections:
                self._collections[collection] = []

            self._check_unique_constraints(collection, doc_dict)

            self._collections[collection].append(
                copy.deepcopy(doc_dict)
            )

            if (
                collection == "timetable_versions"
                and doc_dict.get("is_immutable")
            ):
                self._immutable_versions.add(
                    doc_dict.get("version_id")
                )

            return copy.deepcopy(doc_dict)

    def insert_many(
        self,
        collection: str,
        docs: list[Any],
    ) -> list[dict[str, Any]]:
        """Insert multiple documents atomically."""
        with self.atomic():
            return [
                self.insert_one(collection, doc)
                for doc in docs
            ]

    def find(
        self,
        collection: str,
        filter_dict: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Find documents matching the supplied filter."""
        with self._lock:
            docs = self._collections.get(collection, [])

            if not filter_dict:
                return copy.deepcopy(docs)

            matched = [
                doc
                for doc in docs
                if self._matches_filter(doc, filter_dict)
            ]

            return copy.deepcopy(matched)

    def find_one(
        self,
        collection: str,
        filter_dict: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Find the first matching document."""
        with self._lock:
            docs = self._collections.get(collection, [])

            for doc in docs:
                if self._matches_filter(doc, filter_dict):
                    return copy.deepcopy(doc)

            return None

    def count_documents(
        self,
        collection: str,
        filter_dict: dict[str, Any] | None = None,
    ) -> int:
        """Count documents in a collection."""
        with self._lock:
            if not filter_dict:
                return len(self._collections.get(collection, []))

            return len(self.find(collection, filter_dict))

    def update_one(
        self,
        collection: str,
        filter_dict: dict[str, Any],
        update_fields: dict[str, Any],
    ) -> bool:
        """Update the first matching document."""
        with self._lock:
            docs = self._collections.get(collection, [])

            for position, document in enumerate(docs):
                if not self._matches_filter(document, filter_dict):
                    continue

                updated = copy.deepcopy(document)
                updated.update(copy.deepcopy(update_fields))

                if collection == "timetable_lessons":
                    old_version_id = document.get("version_id")
                    new_version_id = updated.get("version_id")

                    if (
                        old_version_id in self._immutable_versions
                        or new_version_id in self._immutable_versions
                    ):
                        raise ImmutableVersionError(
                            "Cannot update lessons belonging to "
                            "or move lessons into a locked immutable "
                            "timetable version."
                        )

                self._check_unique_constraints(
                    collection,
                    updated,
                    exclude_index=position,
                )

                docs[position] = updated

                return True

            return False

    def clear(self) -> None:
        """Clear all in-memory collections and immutable-version locks."""
        with self._lock:
            for collection in self._collections:
                self._collections[collection] = []

            self._immutable_versions.clear()


class LiveDatabaseGuard:
    """Prevent unauthorized writes to live databases."""

    @staticmethod
    def assert_write_permitted(target_db: str) -> None:
        if target_db == "timetableDB":
            raise LiveDatabaseWriteProhibitedError(
                "CRITICAL SAFETY VIOLATION: 'timetableDB' is legacy "
                "and strictly READ-ONLY. No writes are permitted."
            )

        if target_db == "smartschedule":
            raise LiveDatabaseWriteProhibitedError(
                "Live MongoDB writes to 'smartschedule' require "
                "explicit user approval. Phase 1E must execute "
                "in dry-run mode only."
            )

        raise LiveDatabaseWriteProhibitedError(
            f"Unauthorized database target: {target_db}"
        )
