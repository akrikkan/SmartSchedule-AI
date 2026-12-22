
"""AI endpoint authorization regression tests.

Tests the authentication and school-organization restrictions
on the AI endpoints without making real Gemini API requests.
"""

import time
import unittest

import jwt

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import auth
from config import settings
from server import app


ISSUER = "https://example.clerk.accounts.dev"
ORGANIZATION_ID = "org_test_school"

SIGNING_KEY = rsa.generate_private_key(
    public_exponent=65537,
    key_size=2048,
)


def make_token(
    sub="school_admin",
    role="admin",
    organization_id=ORGANIZATION_ID,
    organization_role="org:admin",
):
    claims = {
        "sub": sub,
        "iss": ISSUER,
        "exp": int(time.time()) + 300,
        "iat": int(time.time()),
        "role": role,
        "o": {
            "id": organization_id,
            "rol": organization_role,
        },
    }

    return jwt.encode(
        claims,
        SIGNING_KEY,
        algorithm="RS256",
    )


def headers(token):
    return {
        "Authorization": f"Bearer {token}"
    }


class TestAIEndpointAuthorization(unittest.TestCase):

    def setUp(self):
        self.original_settings = (
            settings.CLERK_ISSUER,
            settings.CLERK_AUTHORIZED_PARTIES,
            settings.ADMIN_USER_IDS,
            settings.CLERK_ORGANIZATION_ID,
        )

        self.original_signing_key = auth._signing_key_for

        settings.CLERK_ISSUER = ISSUER
        settings.CLERK_AUTHORIZED_PARTIES = []
        settings.ADMIN_USER_IDS = ["admin_1"]
        settings.CLERK_ORGANIZATION_ID = ORGANIZATION_ID

        auth._signing_key_for = (
            lambda token: SIGNING_KEY.public_key()
        )

        self.client = TestClient(app)

    def tearDown(self):
        (
            settings.CLERK_ISSUER,
            settings.CLERK_AUTHORIZED_PARTIES,
            settings.ADMIN_USER_IDS,
            settings.CLERK_ORGANIZATION_ID,
        ) = self.original_settings

        auth._signing_key_for = self.original_signing_key

        self.client.close()

    def test_ai_status_rejects_unauthenticated_request(self):
        response = self.client.get("/api/ai/status")

        self.assertEqual(response.status_code, 401)

    def test_workload_analytics_rejects_unauthenticated_request(self):
        response = self.client.get(
            "/api/ai/workload-analytics"
        )

        self.assertEqual(response.status_code, 401)

    def test_ai_chat_rejects_unauthenticated_request(self):
        response = self.client.post(
            "/api/ai/chat",
            json={
                "message": "Show the school workload."
            },
        )

        self.assertEqual(response.status_code, 401)

    def test_regular_school_member_cannot_access_ai_status(self):
        token = make_token(
            sub="school_member",
            role="user",
            organization_role="org:member",
        )

        response = self.client.get(
            "/api/ai/status",
            headers=headers(token),
        )

        self.assertEqual(response.status_code, 403)

    def test_regular_school_member_cannot_access_workload_analytics(self):
        token = make_token(
            sub="school_member",
            role="user",
            organization_role="org:member",
        )

        response = self.client.get(
            "/api/ai/workload-analytics",
            headers=headers(token),
        )

        self.assertEqual(response.status_code, 403)

    def test_regular_school_member_cannot_access_ai_chat(self):
        token = make_token(
            sub="school_member",
            role="user",
            organization_role="org:member",
        )

        response = self.client.post(
            "/api/ai/chat",
            json={
                "message": "Show the school workload."
            },
            headers=headers(token),
        )

        self.assertEqual(response.status_code, 403)

    def test_wrong_organization_cannot_access_ai_status(self):
        token = make_token(
            sub="other_school_admin",
            role="admin",
            organization_id="org_another_school",
            organization_role="org:admin",
        )

        response = self.client.get(
            "/api/ai/status",
            headers=headers(token),
        )

        self.assertEqual(response.status_code, 403)

    def test_valid_school_admin_can_access_ai_status(self):
        token = make_token()

        response = self.client.get(
            "/api/ai/status",
            headers=headers(token),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["read_only"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
