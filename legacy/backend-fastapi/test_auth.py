"""Auth and ownership tests. Uses a locally generated RSA key and an in-memory Mongo
(mongomock), so no Clerk account or database is needed. Real Clerk JWKS fetching is
NOT exercised here; it must be verified against a real Clerk instance."""
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import jwt
import mongomock
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import auth
from config import settings
from server import app
from routers import timetables as tt_router

ISSUER = "https://example.clerk.accounts.dev"


def _key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


SIGNING_KEY = _key()
OTHER_KEY = _key()


def make_token(sub="user_a", key=SIGNING_KEY, iss=ISSUER, exp_in=300, **extra):
    claims = {"sub": sub, "iss": iss, "exp": int(time.time()) + exp_in, "iat": int(time.time()), **extra}
    return jwt.encode(claims, key, algorithm="RS256")


def hdr(token):
    return {"Authorization": f"Bearer {token}"}


class AuthTestBase(unittest.TestCase):
    def setUp(self):
        self._orig = (settings.CLERK_ISSUER, settings.CLERK_AUTHORIZED_PARTIES, settings.ADMIN_USER_IDS)
        settings.CLERK_ISSUER = ISSUER
        settings.CLERK_AUTHORIZED_PARTIES = []
        settings.ADMIN_USER_IDS = ["admin_1"]
        # Verify against the public half of the local key instead of fetching a JWKS.
        self._orig_key_fn = auth._signing_key_for
        auth._signing_key_for = lambda token: SIGNING_KEY.public_key()
        self.coll = mongomock.MongoClient().db.timetables
        self._orig_coll = tt_router.timetables_collection
        tt_router.timetables_collection = lambda: self.coll
        self.client = TestClient(app)

    def tearDown(self):
        settings.CLERK_ISSUER, settings.CLERK_AUTHORIZED_PARTIES, settings.ADMIN_USER_IDS = self._orig
        auth._signing_key_for = self._orig_key_fn
        tt_router.timetables_collection = self._orig_coll


class TestTokenVerification(AuthTestBase):
    def test_missing_token_rejected(self):
        self.assertEqual(self.client.get("/get-timetables/user_a").status_code, 401)

    def test_expired_token_rejected(self):
        r = self.client.get("/get-timetables/user_a", headers=hdr(make_token(exp_in=-600)))
        self.assertEqual(r.status_code, 401)

    def test_wrong_issuer_rejected(self):
        r = self.client.get("/get-timetables/user_a", headers=hdr(make_token(iss="https://evil.example")))
        self.assertEqual(r.status_code, 401)

    def test_token_signed_with_other_key_rejected(self):
        r = self.client.get("/get-timetables/user_a", headers=hdr(make_token(key=OTHER_KEY)))
        self.assertEqual(r.status_code, 401)

    def test_authorized_party_enforced(self):
        settings.CLERK_AUTHORIZED_PARTIES = ["http://localhost:5173"]
        self.assertEqual(
            self.client.get("/get-timetables/user_a", headers=hdr(make_token(azp="http://evil"))).status_code, 401)
        self.assertEqual(
            self.client.get("/get-timetables/user_a", headers=hdr(make_token(azp="http://localhost:5173"))).status_code, 200)

    def test_unconfigured_issuer_fails_closed(self):
        settings.CLERK_ISSUER = None
        self.assertEqual(self.client.get("/get-timetables/user_a", headers=hdr(make_token())).status_code, 500)

    def test_generate_and_validate_require_auth(self):
        self.assertEqual(self.client.post("/generate", json={}).status_code, 401)
        self.assertEqual(self.client.post("/validate-edit", json={}).status_code, 401)


class TestOwnership(AuthTestBase):
    def _add(self, sub, **doc):
        return self.client.post("/add", json={"title": "T", "userId": "spoofed", **doc}, headers=hdr(make_token(sub)))

    def test_owner_is_taken_from_token_not_body(self):
        r = self._add("user_a")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["userId"], "user_a")

    def test_cannot_list_other_users_timetables(self):
        self._add("user_b")
        r = self.client.get("/get-timetables/user_b", headers=hdr(make_token("user_a")))
        self.assertEqual(r.status_code, 403)

    def test_list_own(self):
        self._add("user_a")
        r = self.client.get("/get-timetables/user_a", headers=hdr(make_token("user_a")))
        self.assertEqual(len(r.json()), 1)

    def test_get_timetable_by_id_for_owner(self):
        created = self._add("user_a").json()
        r = self.client.get(f"/get-timetable/{created['_id']}", headers=hdr(make_token("user_a")))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["_id"], created["_id"])
        self.assertEqual(r.json()["userId"], "user_a")

    def test_cannot_get_another_users_timetable_by_id(self):
        created = self._add("user_b").json()
        r = self.client.get(f"/get-timetable/{created['_id']}", headers=hdr(make_token("user_a")))
        self.assertEqual(r.status_code, 404)

    def test_get_timetable_rejects_bad_id(self):
        r = self.client.get("/get-timetable/not-an-id", headers=hdr(make_token("user_a")))
        self.assertEqual(r.status_code, 400)

    def test_admin_can_list_any(self):
        self._add("user_b")
        r = self.client.get("/get-timetables/user_b", headers=hdr(make_token("admin_1")))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 1)

    def test_role_claim_grants_admin(self):
        self._add("user_b")
        r = self.client.get("/get-timetables/user_b", headers=hdr(make_token("someone", role="admin")))
        self.assertEqual(r.status_code, 200)

    def test_cannot_delete_or_update_other_users_timetable(self):
        tid = self._add("user_b").json()["_id"]
        a = hdr(make_token("user_a"))
        self.assertEqual(self.client.delete(f"/delete-timetable/{tid}", headers=a).status_code, 404)
        body = {"class_timetable": {}, "teacher_timetable": {}, "teacherData": []}
        self.assertEqual(self.client.put(f"/update-timetable/{tid}", json=body, headers=a).status_code, 404)
        self.assertEqual(self.coll.count_documents({}), 1)  # still there

    def test_owner_can_update_and_delete(self):
        tid = self._add("user_a").json()["_id"]
        a = hdr(make_token("user_a"))
        body = {"class_timetable": {"10A": []}, "teacher_timetable": {}, "teacherData": [], "title": "New"}
        r = self.client.put(f"/update-timetable/{tid}", json=body, headers=a)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["title"], "New")
        self.assertEqual(self.client.delete(f"/delete-timetable/{tid}", headers=a).status_code, 200)

    def test_bad_id_and_missing_fields(self):
        a = hdr(make_token("user_a"))
        self.assertEqual(self.client.delete("/delete-timetable/not-an-id", headers=a).status_code, 400)
        tid = self._add("user_a").json()["_id"]
        self.assertEqual(self.client.put(f"/update-timetable/{tid}", json={}, headers=a).status_code, 422)

    def test_generate_works_when_authenticated(self):
        body = {
            "workingDays": 1, "periods": 2, "classes": ["10A"], "subjects": ["Math"], "userId": "user_a",
            "teachers": [{"name": "T1", "subjects": ["Math"], "mainSubject": "Math",
                          "periods": [{"class_name": "10A", "subject": "Math", "noOfPeriods": 1}]}],
        }
        r = self.client.post("/generate", json=body, headers=hdr(make_token("user_a")))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "FEASIBLE")

    def test_generate_does_not_block_health_endpoint(self):
        body = {
            "workingDays": 1,
            "periods": 2,
            "classes": ["10A"],
            "subjects": ["Math"],
            "userId": "user_a",
            "teachers": [
                {
                    "name": "T1",
                    "subjects": ["Math"],
                    "mainSubject": "Math",
                    "periods": [
                        {
                            "class_name": "10A",
                            "subject": "Math",
                            "noOfPeriods": 1,
                        }
                    ],
                }
            ],
        }
        solver_started = Event()
        release_solver = Event()
        original_generator = tt_router.generate_from_input

        def blocking_generator(*args, **kwargs):
            solver_started.set()
            if not release_solver.wait(timeout=5):
                raise TimeoutError("Test solver was not released.")
            return (
                SimpleNamespace(data={"10A": [["Math(T1)", "Free"]]}),
                SimpleNamespace(data={"T1": [["Math - 10A", "Free"]]}),
            )

        tt_router.generate_from_input = blocking_generator

        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                generate_future = executor.submit(
                    self.client.post,
                    "/generate",
                    json=body,
                    headers=hdr(make_token("user_a")),
                )
                self.assertTrue(solver_started.wait(timeout=5))
                health_future = executor.submit(self.client.get, "/")

                try:
                    health_response = health_future.result(timeout=2)
                finally:
                    release_solver.set()

                generate_response = generate_future.result(timeout=5)
        finally:
            tt_router.generate_from_input = original_generator
            release_solver.set()

        self.assertEqual(health_response.status_code, 200)
        self.assertEqual(generate_response.status_code, 200)

    def test_generate_save_load_and_edit_validation_workflow(self):
        token_headers = hdr(make_token("user_a"))
        generation_body = {
            "workingDays": 1, "periods": 2, "classes": ["10A"], "subjects": ["Math"], "userId": "user_a",
            "title": "Integration timetable",
            "teachers": [{"name": "T1", "subjects": ["Math"], "mainSubject": "Math",
                          "periods": [{"class_name": "10A", "subject": "Math", "noOfPeriods": 1}]}],
        }
        generated = self.client.post("/generate", json=generation_body, headers=token_headers)
        self.assertEqual(generated.status_code, 200)
        generated_data = generated.json()
        self.assertEqual(generated_data["status"], "FEASIBLE")

        saved = self.client.post("/add", json=generated_data, headers=token_headers)
        self.assertEqual(saved.status_code, 200)
        timetable_id = saved.json()["_id"]

        loaded = self.client.get(f"/get-timetable/{timetable_id}", headers=token_headers)
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(loaded.json()["class_timetable"], generated_data["class_timetable"])

        edited_class_timetable = loaded.json()["class_timetable"]
        class_slots = edited_class_timetable["10A"][0]
        occupied_period = next(i for i, entry in enumerate(class_slots) if entry != "Free")
        free_period = next(i for i, entry in enumerate(class_slots) if entry == "Free")
        class_slots[occupied_period], class_slots[free_period] = class_slots[free_period], class_slots[occupied_period]
        edited_teacher_timetable = {"T1": [["Free", "Free"]]}
        for period, entry in enumerate(class_slots):
            if entry != "Free":
                subject, teacher_name = entry.rsplit("(", 1)
                edited_teacher_timetable[teacher_name[:-1]][0][period] = f"{subject} - 10A"

        validation_body = {
            "class_timetable": edited_class_timetable,
            "teacher_timetable": edited_teacher_timetable,
            "workingDays": 1, "periods": 2, "classes": ["10A"], "subjects": ["Math"],
            "teachers": generation_body["teachers"],
        }
        checked = self.client.post("/validate-edit", json=validation_body, headers=token_headers)
        self.assertEqual(checked.status_code, 200)
        self.assertTrue(checked.json()["valid"])

        updated = self.client.put(
            f"/update-timetable/{timetable_id}",
            json={"class_timetable": edited_class_timetable,
                  "teacher_timetable": edited_teacher_timetable,
                  "teacherData": loaded.json()["teacherData"], "title": "Validated timetable"},
            headers=token_headers,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["title"], "Validated timetable")
        self.assertEqual(updated.json()["class_timetable"], edited_class_timetable)


if __name__ == "__main__":
    unittest.main()
