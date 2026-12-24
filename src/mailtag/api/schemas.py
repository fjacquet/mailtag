"""Request/response Pydantic models for the MailTag webhook API.

All models include json_schema_extra with realistic examples for Swagger UI.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ClassifyRequest(BaseModel):
    """Single email classification request."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "msg_id": "12345",
                    "subject": "Your invoice #INV-2024-001",
                    "sender_address": "billing@example.com",
                    "sender_name": "Billing Department",
                    "body": "Please find attached your invoice for January 2024.",
                }
            ]
        }
    )

    msg_id: str = Field(..., description="Unique message identifier (IMAP UID or Gmail message ID)")
    subject: str = Field(..., description="Email subject line")
    sender_address: str = Field(..., description="Sender email address")
    sender_name: str = Field(default="", description="Sender display name")
    body: str = Field(default="", description="Email body text (plain text preferred)")


class ClassifyResponse(BaseModel):
    """Classification result for a single email."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "msg_id": "12345",
                    "category": "Banque & Placements",
                }
            ]
        }
    )

    msg_id: str = Field(..., description="Message identifier from the request")
    category: str = Field(..., description="Assigned category (folder path)")


class ClassifyBatchRequest(BaseModel):
    """Batch classification request."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "emails": [
                        {
                            "msg_id": "12345",
                            "subject": "Your invoice #INV-2024-001",
                            "sender_address": "billing@example.com",
                            "sender_name": "Billing Dept",
                        },
                        {
                            "msg_id": "12346",
                            "subject": "Welcome to our newsletter",
                            "sender_address": "news@company.com",
                            "sender_name": "Company News",
                        },
                    ]
                }
            ]
        }
    )

    emails: list[ClassifyRequest] = Field(..., min_length=1, description="List of emails to classify")


class ClassifyBatchResponse(BaseModel):
    """Batch classification results."""

    results: list[ClassifyResponse] = Field(..., description="Classification results in input order")
    total: int = Field(..., description="Total number of emails processed")
    classified: int = Field(..., description="Number successfully classified (excluding unclassified/errors)")


class ClassifyAndMoveRequest(BaseModel):
    """Request to classify and move an email via a provider."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "msg_id": "12345",
                    "subject": "Your invoice #INV-2024-001",
                    "sender_address": "billing@example.com",
                    "sender_name": "Billing Department",
                    "body": "Please find attached your invoice.",
                    "provider": "imap",
                }
            ]
        }
    )

    msg_id: str = Field(
        ...,
        pattern="^[0-9a-fA-F]+$",  # one mail: IMAP would also take a range such as 1:*
        description="INBOX UID (IMAP) or message id (Gmail)",
    )
    subject: str = Field(..., description="Email subject line")
    sender_address: str = Field(..., description="Sender email address")
    sender_name: str = Field(default="", description="Sender display name")
    body: str = Field(default="", description="Email body text")
    message_id: str = Field(default="", description="Message-ID header; needed to archive the email later")
    has_unsubscribe: bool = Field(default=False, description="The email has a List-Unsubscribe header")
    is_bulk: bool = Field(default=False, description="The email has Precedence: bulk/list")
    provider: str = Field(
        ..., pattern="^(imap|gmail)$", description="Provider to use for moving (imap or gmail)"
    )


class ClassifyAndMoveResponse(BaseModel):
    """Response after classifying and moving an email."""

    msg_id: str = Field(..., description="Message identifier from the request")
    category: str = Field(..., description="Assigned category")
    moved: bool = Field(..., description="Whether the email was successfully moved")
    error: str | None = Field(default=None, description="Error message if move failed")


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = Field(..., description="Server status: ok or initializing")
    version: str = Field(..., description="API version")
    uptime_seconds: float = Field(..., description="Server uptime in seconds")
    classifier_ready: bool = Field(..., description="Whether the classifier is initialized")


class StatusResponse(BaseModel):
    """Detailed status response with system information."""

    status: str = Field(..., description="Server status")
    version: str = Field(..., description="API version")
    uptime_seconds: float = Field(..., description="Server uptime in seconds")
    classifier_ready: bool = Field(..., description="Whether the classifier is initialized")
    categories_count: int = Field(..., description="Number of known classification categories")
    providers: dict[str, bool] = Field(..., description="Available providers and their configuration status")


class ErrorResponse(BaseModel):
    """Structured error response."""

    detail: str = Field(..., description="Human-readable error description")
    error_code: str = Field(..., description="Machine-readable error code")


class RunStatus(BaseModel):
    """State of the last (or current) classification run."""

    state: Literal["idle", "running", "ok", "error"] = Field(..., description="idle, running, ok or error")
    provider: str | None = Field(default=None, description="imap, gmail or all")
    validate_only: bool | None = Field(default=None, serialization_alias="validate", description="Dry run")
    started_at: str | None = Field(default=None, description="UTC start time (ISO 8601)")
    finished_at: str | None = Field(default=None, description="UTC end time (ISO 8601)")
    error: str | None = Field(default=None, description="Errors logged or raised during the run")
    sorted: int = Field(default=0, description="Mails moved to an action folder with a category")
    review: int = Field(default=0, description="Mails moved to `5-A revoir`")
    archived: int = Field(default=0, description="Read mails archived into their category folder")
