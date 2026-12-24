"""Tests for the MailTag webhook API."""

import json
import threading
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from mailtag.api.dependencies import app_state
from mailtag.config import WebhookConfig

TEST_API_KEY = "test-api-key-12345"


@pytest.fixture
def mock_classifier():
    """Create a mock Classifier."""
    classifier = MagicMock()
    classifier.categories = ["Finance/Invoices", "Services/Email", "Shopping/Online"]
    classifier.classify_detailed.return_value = [("Finance/Invoices", False)]
    return classifier


def _make_client(mock_classifier, api_key):
    """Create a TestClient with mocked app_state and config."""
    original_init = app_state.initialize

    def mock_initialize():
        app_state.classifier = mock_classifier

    app_state.initialize = mock_initialize

    mock_config = MagicMock()
    mock_config.webhook = WebhookConfig(api_key=api_key, max_batch_size=5)
    mock_config.imap = MagicMock(host="imap.test.com")
    mock_config.gmail = MagicMock(credentials_file="creds.json")
    mock_config.fast_parse = MagicMock()
    mock_config.taxonomy = MagicMock(pending_archive_file="db/pending_archive.json")

    with (
        patch("mailtag.api.CONFIG", mock_config),
        patch("mailtag.api.routes.classify.CONFIG", mock_config),
        patch("mailtag.api.routes.health.CONFIG", mock_config),
    ):
        from mailtag.api import create_app

        app = create_app()
        with TestClient(app) as client:
            yield client

    # Restore original initialize and reset state
    app_state.initialize = original_init
    app_state.classifier = None


@pytest.fixture
def api_client(mock_classifier):
    """Create a test client with mocked dependencies and API key auth."""
    yield from _make_client(mock_classifier, TEST_API_KEY)


@pytest.fixture
def api_client_no_auth(mock_classifier):
    """Create a test client without API key auth."""
    yield from _make_client(mock_classifier, "")


def _auth_headers():
    return {"X-API-Key": TEST_API_KEY}


def _sample_email():
    return {
        "msg_id": "12345",
        "subject": "Your Invoice #001",
        "sender_address": "billing@example.com",
        "sender_name": "Billing Dept",
        "body": "Please find your invoice attached.",
    }


@pytest.fixture
def move_env(tmp_path):
    provider = MagicMock()
    provider.connect.return_value.__enter__ = MagicMock(return_value=provider)
    provider.connect.return_value.__exit__ = MagicMock(return_value=False)
    pending_file = tmp_path / "pending.json"
    with (
        patch("mailtag.api.routes.classify.ImapService", return_value=provider) as imap_cls,
        patch("mailtag.api.routes.classify.GmailApiService", return_value=provider) as gmail_cls,
        patch("mailtag.api.routes.classify.pending_archive_path", return_value=pending_file),
    ):
        yield provider, imap_cls, gmail_cls, pending_file


def _move_payload(provider="imap", **extra):
    payload = _sample_email() | {"provider": provider, "message_id": "<m@x>", "is_bulk": True}
    return payload | extra


# --- Health endpoint tests ---


class TestHealth:
    def test_health_no_auth_required(self, api_client):
        """Health endpoint should work without API key."""
        response = api_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["classifier_ready"] is True
        assert "version" in data
        assert "uptime_seconds" in data

    def test_status_requires_auth(self, api_client):
        """Status endpoint should require API key."""
        response = api_client.get("/api/v1/status")
        assert response.status_code == 401

    def test_status_with_auth(self, api_client):
        """Status endpoint returns detailed info with valid key."""
        response = api_client.get("/api/v1/status", headers=_auth_headers())
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["categories_count"] == 3
        assert "providers" in data


# --- Authentication tests ---


class TestAuth:
    def test_classify_requires_auth(self, api_client):
        """Classify endpoint should reject requests without API key."""
        response = api_client.post("/api/v1/classify", json=_sample_email())
        assert response.status_code == 401

    def test_classify_invalid_key(self, api_client):
        """Classify endpoint should reject invalid API key."""
        response = api_client.post(
            "/api/v1/classify",
            json=_sample_email(),
            headers={"X-API-Key": "wrong-key"},
        )
        assert response.status_code == 401

    def test_no_auth_mode(self, api_client_no_auth):
        """When no API key is configured, requests should pass without auth."""
        response = api_client_no_auth.post("/api/v1/classify", json=_sample_email())
        assert response.status_code == 200


# --- Classify endpoint tests ---


class TestClassify:
    def test_classify_single_email(self, api_client, mock_classifier):
        """Classify a single email successfully."""
        response = api_client.post(
            "/api/v1/classify",
            json=_sample_email(),
            headers=_auth_headers(),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["msg_id"] == "12345"
        assert data["category"] == "Finance/Invoices"
        mock_classifier.classify_detailed.assert_called_once()
        mock_classifier.learn.assert_not_called()

    def test_classify_minimal_fields(self, api_client):
        """Classify with only required fields."""
        response = api_client.post(
            "/api/v1/classify",
            json={
                "msg_id": "1",
                "subject": "Test",
                "sender_address": "test@example.com",
            },
            headers=_auth_headers(),
        )
        assert response.status_code == 200

    def test_classify_missing_required_field(self, api_client):
        """Missing required fields should return 422."""
        response = api_client.post(
            "/api/v1/classify",
            json={"msg_id": "1"},
            headers=_auth_headers(),
        )
        assert response.status_code == 422


# --- Batch endpoint tests ---


class TestClassifyBatch:
    def test_classify_batch(self, api_client, mock_classifier):
        """Classify a batch of emails."""
        mock_classifier.classify_detailed.return_value = [
            ("Finance/Invoices", False),
            ("Services/Email", False),
        ]
        response = api_client.post(
            "/api/v1/classify-batch",
            json={
                "emails": [
                    _sample_email(),
                    {
                        "msg_id": "12346",
                        "subject": "Newsletter",
                        "sender_address": "news@company.com",
                        "sender_name": "News",
                    },
                ]
            },
            headers=_auth_headers(),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert len(data["results"]) == 2
        mock_classifier.classify_detailed.assert_called_once()
        mock_classifier.learn.assert_not_called()

    def test_classify_batch_exceeds_max(self, api_client):
        """Batch exceeding max_batch_size should return 400."""
        emails = [
            {"msg_id": str(i), "subject": f"Test {i}", "sender_address": f"user{i}@test.com"}
            for i in range(10)
        ]
        response = api_client.post(
            "/api/v1/classify-batch",
            json={"emails": emails},
            headers=_auth_headers(),
        )
        assert response.status_code == 400
        assert "exceeds maximum" in response.json()["detail"]

    def test_classify_batch_empty(self, api_client):
        """Empty batch should return 422 (min_length=1)."""
        response = api_client.post(
            "/api/v1/classify-batch",
            json={"emails": []},
            headers=_auth_headers(),
        )
        assert response.status_code == 422


# --- Classify-and-move endpoint tests ---


class TestClassifyAndMove:
    def test_routes_into_action_folder_and_records_category(self, api_client, mock_classifier, move_env):
        provider, imap_cls, _, pending_file = move_env
        mock_classifier.classify_detailed.return_value = [("Santé", False)]

        response = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())

        assert response.status_code == 200
        assert response.json() == {"msg_id": "12345", "category": "Santé", "moved": True, "error": None}
        imap_cls.assert_called_once()
        provider.client.select_folder.assert_called_once_with("INBOX")
        provider.batch_move_emails.assert_called_once_with(["12345"], "4-Pour info")
        assert json.loads(pending_file.read_text(encoding="utf-8"))["<m@x>"]["category"] == "Santé"

    def test_review_mail_gets_pending_entry(self, api_client, mock_classifier, move_env):
        provider, _, _, pending_file = move_env
        mock_classifier.classify_detailed.return_value = [("5-A revoir", False)]

        response = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())

        assert response.json()["moved"] is True
        provider.batch_move_emails.assert_called_once_with(["12345"], "5-A revoir")
        assert json.loads(pending_file.read_text(encoding="utf-8"))["<m@x>"]["category"] is None

    def test_gmail_goes_through_the_gmail_api(self, api_client, mock_classifier, move_env):
        _, imap_cls, gmail_cls, _ = move_env
        mock_classifier.classify_detailed.return_value = [("Santé", False)]

        response = api_client.post(
            "/api/v1/classify-and-move", json=_move_payload("gmail"), headers=_auth_headers()
        )

        assert response.status_code == 200
        gmail_cls.assert_called_once()
        imap_cls.assert_not_called()

    def test_failed_move_is_reported(self, api_client, mock_classifier, move_env):
        provider, _, _, pending_file = move_env
        mock_classifier.classify_detailed.return_value = [("Santé", False)]
        provider.batch_move_emails.side_effect = ConnectionError("down")

        response = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())

        assert response.json()["moved"] is False
        assert response.json()["error"] == "Move failed"
        assert not pending_file.exists()

    def test_agreement_is_learned_only_after_a_successful_move(self, api_client, mock_classifier, move_env):
        provider, _, _, _ = move_env
        mock_classifier.classify_detailed.return_value = [("Santé", True)]
        provider.batch_move_emails.side_effect = [ConnectionError("down"), None]

        failed = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())
        assert failed.json()["moved"] is False
        mock_classifier.learn.assert_not_called()

        moved = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())
        assert moved.json()["moved"] is True
        mock_classifier.learn.assert_called_once()

    def test_retry_of_an_already_filed_mail_is_not_learned_again(self, api_client, mock_classifier, move_env):
        mock_classifier.classify_detailed.return_value = [("Santé", True)]

        first = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())
        retry = api_client.post("/api/v1/classify-and-move", json=_move_payload(), headers=_auth_headers())

        assert first.json()["moved"] is True
        assert retry.json()["moved"] is True
        mock_classifier.learn.assert_called_once()

    def test_concurrent_moves_keep_every_pending_entry(self, api_client, mock_classifier, move_env):
        provider, _, _, pending_file = move_env
        mock_classifier.classify_detailed.return_value = [("Santé", False)]
        provider.batch_move_emails.side_effect = lambda *a: time.sleep(0.1)  # widens the load/save window
        headers = _auth_headers()

        def post(n):
            payload = _move_payload(message_id=f"<{n}@x>", msg_id=str(n))
            api_client.post("/api/v1/classify-and-move", json=payload, headers=headers)

        threads = [threading.Thread(target=post, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert set(json.loads(pending_file.read_text(encoding="utf-8"))) == {f"<{n}@x>" for n in range(4)}

    def test_legacy_labels_field_is_ignored(self, api_client, mock_classifier, move_env):
        mock_classifier.classify_detailed.return_value = [("Santé", False)]

        classify = api_client.post(
            "/api/v1/classify", json=_sample_email() | {"labels": ["INBOX"]}, headers=_auth_headers()
        )
        move = api_client.post(
            "/api/v1/classify-and-move", json=_move_payload(labels=["INBOX"]), headers=_auth_headers()
        )

        assert classify.status_code == 200
        assert move.status_code == 200

    def test_classify_and_move_disabled(self, api_client):
        """When allow_move is False, should return 403."""
        with patch("mailtag.api.routes.classify.CONFIG") as mock_config:
            mock_config.webhook = WebhookConfig(api_key=TEST_API_KEY, allow_move=False)
            payload = _sample_email()
            payload["provider"] = "imap"
            response = api_client.post(
                "/api/v1/classify-and-move",
                json=payload,
                headers=_auth_headers(),
            )
            assert response.status_code == 403

    def test_classify_and_move_invalid_provider(self, api_client):
        """Invalid provider should return 422 (regex validation)."""
        payload = _sample_email()
        payload["provider"] = "outlook"
        response = api_client.post(
            "/api/v1/classify-and-move",
            json=payload,
            headers=_auth_headers(),
        )
        assert response.status_code == 422

    @pytest.mark.parametrize("msg_id", ["1:*", "*", "1,2", ""])
    def test_classify_and_move_takes_one_mail_only(self, api_client, move_env, msg_id):
        """`1:*` is an IMAP range: it would move the whole inbox."""
        response = api_client.post(
            "/api/v1/classify-and-move", json=_move_payload(msg_id=msg_id), headers=_auth_headers()
        )
        assert response.status_code == 422
        move_env[0].batch_move_emails.assert_not_called()

    def test_classify_and_move_connection_error(self, api_client, mock_classifier):
        """Provider connection failure should return moved=False with error."""
        with patch("mailtag.api.routes.classify.ImapService") as mock_imap:
            mock_imap.return_value.connect.side_effect = ConnectionError("IMAP connection refused")

            payload = _sample_email()
            payload["provider"] = "imap"
            response = api_client.post(
                "/api/v1/classify-and-move",
                json=payload,
                headers=_auth_headers(),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["moved"] is False
            assert "connection refused" in data["error"].lower()


# --- classify-batch: taxonomy review category is not "classified" ---


class TestClassifyBatchTaxonomyReview:
    def test_review_category_not_counted_as_classified(self, api_client, mock_classifier):
        """mailtag.taxonomy.REVIEW ('5-A revoir') must not count towards `classified`."""
        mock_classifier.classify_detailed.return_value = [("Finance/Invoices", False), ("5-A revoir", False)]
        response = api_client.post(
            "/api/v1/classify-batch",
            json={
                "emails": [
                    _sample_email(),
                    {
                        "msg_id": "12346",
                        "subject": "Newsletter",
                        "sender_address": "news@company.com",
                        "sender_name": "News",
                    },
                ]
            },
            headers=_auth_headers(),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert data["classified"] == 1


# --- Swagger / OpenAPI tests ---


class TestSwagger:
    def test_openapi_schema(self, api_client):
        """OpenAPI schema should be accessible without auth."""
        response = api_client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert schema["info"]["title"] == "MailTag API"
        assert schema["info"]["version"] == "1.0.0"

    def test_docs_accessible(self, api_client):
        """Swagger UI should be accessible without auth."""
        response = api_client.get("/docs")
        assert response.status_code == 200

    def test_redoc_accessible(self, api_client):
        """ReDoc should be accessible without auth."""
        response = api_client.get("/redoc")
        assert response.status_code == 200

    def test_openapi_tags_present(self, api_client):
        """OpenAPI schema should have tag descriptions."""
        response = api_client.get("/openapi.json")
        schema = response.json()
        tag_names = [t["name"] for t in schema.get("tags", [])]
        assert "health" in tag_names
        assert "classification" in tag_names

    def test_openapi_has_classify_endpoint(self, api_client):
        """OpenAPI schema should document the classify endpoint."""
        response = api_client.get("/openapi.json")
        schema = response.json()
        assert "/api/v1/classify" in schema["paths"]
        assert "/api/v1/classify-batch" in schema["paths"]
        assert "/api/v1/classify-and-move" in schema["paths"]
