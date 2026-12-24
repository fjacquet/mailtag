import email as email_lib
from email.header import Header

import pytest
from pytest_mock import MockerFixture

from mailtag.config import FastParseConfig, ImapConfig
from mailtag.imap_service import HEADER_FETCH, ImapService, dmarc_pass
from tests.mock_imap_client import MockImapClient


@pytest.fixture
def imap_config() -> ImapConfig:
    """Returns a default ImapConfig for testing."""
    return ImapConfig(host="imap.test.com", user="user", password="pass")


@pytest.fixture
def fast_parse_config() -> FastParseConfig:
    """Returns a default FastParseConfig for testing."""
    return FastParseConfig(
        batch_size=10,
        junk_folder_name="Junk",
    )


@pytest.fixture
def imap_service(imap_config: ImapConfig, fast_parse_config: FastParseConfig) -> ImapService:
    """Returns an ImapService instance."""
    return ImapService(config=imap_config, fast_parse_config=fast_parse_config)


@pytest.fixture
def mock_imap_client(mocker: MockerFixture) -> MockImapClient:
    """Fixture to mock the IMAP client."""
    mock_client = MockImapClient(host="imap.test.com")
    mocker.patch("mailtag.imap_service.IMAPClient", return_value=mock_client)
    return mock_client


def test_connect_context_manager(
    imap_service: ImapService, mock_imap_client: MockImapClient, mocker: MockerFixture
):
    """Tests that the connect context manager logs in and out."""
    mocker.spy(mock_imap_client, "login")
    mocker.spy(mock_imap_client, "logout")
    with imap_service.connect():
        mock_imap_client.login.assert_called_once()
        assert imap_service.client is not None
    mock_imap_client.logout.assert_called_once()


def test_connect_failure_raises_connection_error(
    imap_service: ImapService, mock_imap_client: MockImapClient, mocker: MockerFixture
):
    """Tests that a ConnectionError is raised on login failure."""
    mocker.patch.object(mock_imap_client, "login", side_effect=ConnectionError("Login failed"))
    with pytest.raises(ConnectionError, match="IMAP connection failed"):
        with imap_service.connect():
            pass


def test_get_full_emails(imap_service: ImapService, mock_imap_client: MockImapClient):
    """Tests that full emails are fetched correctly."""
    imap_service.client = mock_imap_client
    imap_service.client.select_folder("INBOX")
    emails = imap_service.get_full_emails([1])
    assert len(emails) == 1
    assert emails[0].subject == "Test"
    assert emails[0].sender_address == "test@example.com"


def test_batch_move_emails(
    imap_service: ImapService, mock_imap_client: MockImapClient, mocker: MockerFixture
):
    """Tests that emails are moved in a batch."""
    imap_service.client = mock_imap_client
    mocker.spy(mock_imap_client, "move")
    imap_service.batch_move_emails([1, 2], "Archive")
    mock_imap_client.move.assert_called_once_with([1, 2], "Archive")


def test_parse_sender_header(imap_service: ImapService):
    """Ensure _parse_sender accepts email.header.Header objects."""
    header = Header("Sender Name <sender@example.com>", "utf-8")
    name, address = imap_service._parse_sender(header)
    assert name == "Sender Name"
    assert address == "sender@example.com"


def test_list_header_flags_newsletter():
    from mailtag.imap_service import list_header_flags

    msg = email_lib.message_from_string(
        "Message-ID: <abc@x>\nList-Unsubscribe: <mailto:u@x>\nList-Id: <news.x>\n\nbody"
    )
    assert list_header_flags(msg) == ("<abc@x>", True, True)


def test_list_header_flags_precedence_bulk_without_unsubscribe():
    from mailtag.imap_service import list_header_flags

    msg = email_lib.message_from_string("Message-ID: <m@x>\nPrecedence: Bulk\n\nbody")
    assert list_header_flags(msg) == ("<m@x>", False, True)


def test_list_header_flags_person_without_message_id():
    from mailtag.imap_service import list_header_flags

    assert list_header_flags(email_lib.message_from_string("Subject: hi\n\nbody")) == ("", False, False)


def test_get_email_headers_includes_list_flags(mock_imap_client, mocker):
    from mailtag.config import FastParseConfig, ImapConfig
    from mailtag.imap_service import ImapService

    mock_imap_client.mailboxes["INBOX"][1][HEADER_FETCH.replace(b".PEEK", b"")] = (
        b"From: Shop <shop@x.ch>\r\nSubject: Promo\r\nMessage-ID: <p@x>\r\nList-Unsubscribe: <u>\r\n"
    )
    service = ImapService(ImapConfig(host="h", user="u", password="p"), FastParseConfig())
    service.client = mock_imap_client
    mock_imap_client.select_folder("INBOX")

    headers = service.get_email_headers([1])

    assert headers["1"] == {
        "sender_address": "shop@x.ch",
        "sender_name": "Shop",
        "subject": "Promo",
        "message_id": "<p@x>",
        "has_unsubscribe": True,
        "is_bulk": True,
        "dmarc_pass": False,
    }


ENCODED_SUBJECT = "=?utf-8?Q?FACTURE_AOF6A10318_de_la_r=C3=A9servation?="
ENCODED_FROM = "=?utf-8?Q?Andr=C3=A9_M=C3=BCller?= <andre@example.ch>"


def test_full_emails_decode_encoded_subject_and_sender(imap_service, mock_imap_client):
    mock_imap_client.mailboxes["INBOX"][1][b"BODY[]"] = (
        f"From: {ENCODED_FROM}\r\nSubject: {ENCODED_SUBJECT}\r\n\r\nbody".encode()
    )
    imap_service.client = mock_imap_client
    mock_imap_client.select_folder("INBOX")

    mail = imap_service.get_full_emails([1])[0]

    assert mail.subject == "FACTURE AOF6A10318 de la réservation"
    assert mail.sender_name == "André Müller"
    assert mail.sender_address == "andre@example.ch"


def test_headers_decode_encoded_subject(imap_service, mock_imap_client):
    mock_imap_client.mailboxes["INBOX"][1][HEADER_FETCH.replace(b".PEEK", b"")] = (
        f"From: {ENCODED_FROM}\r\nSubject: {ENCODED_SUBJECT}\r\n".encode()
    )
    imap_service.client = mock_imap_client
    mock_imap_client.select_folder("INBOX")

    headers = imap_service.get_email_headers([1])

    assert headers["1"]["subject"] == "FACTURE AOF6A10318 de la réservation"
    assert headers["1"]["sender_address"] == "andre@example.ch"


@pytest.mark.parametrize(
    "raw",
    [
        "=?utf-8?Q?billing=40bank.ch_=3Cbilling=40bank.ch=3E=2C?= <evil@bad.com>",
        '"billing@bank.ch <billing@bank.ch>," <evil@bad.com>',
        "billing@bank.ch <billing@bank.ch>, x <evil@bad.com>",
    ],
)
def test_display_name_cannot_fake_the_address(imap_service: ImapService, raw):
    """Only the real address counts: a rule for billing@bank.ch must not match evil@bad.com."""
    assert imap_service._parse_sender(raw)[1] == "evil@bad.com"


@pytest.mark.parametrize(
    "raw", ["=?utf-8?Q?Dupont=2C_J=C3=A9r=C3=B4me?= <j@corp.ch>", "Dupont, Jérôme <j@corp.ch>"]
)
def test_sender_name_with_a_comma(imap_service: ImapService, raw):
    assert imap_service._parse_sender(raw) == ("Dupont, Jérôme", "j@corp.ch")


@pytest.mark.parametrize("encoding", ["utf-8", "latin-1"])
@pytest.mark.parametrize("name", ["Jérôme", "Dupont, Jérôme"])
def test_sender_name_sent_as_raw_bytes(imap_service: ImapService, name, encoding):
    msg = email_lib.message_from_bytes(f"From: {name} <j@corp.ch>\r\n\r\n".encode(encoding))
    assert imap_service._parse_sender(msg["From"]) == (name, "j@corp.ch")


def test_comment_after_the_address(imap_service: ImapService):
    assert imap_service._parse_sender("Foo, Inc. <a@b.com> (x)") == ("Foo, Inc.", "a@b.com")


def _dmarc(auth_server, *results):
    msg = email_lib.message_from_string("".join(f"Authentication-Results: {r}\n" for r in results) + "\n")
    return dmarc_pass(msg, auth_server)


def test_dmarc_pass_from_our_own_server():
    assert _dmarc("mx.google.com", "mx.google.com;\n dkim=pass;\n dmarc=pass (p=NONE) header.from=x.ch")


def test_dmarc_pass_with_the_comments_google_writes():
    assert _dmarc(
        "mx.google.com",
        "mx.google.com;\n dkim=pass header.i=@x.ch header.s=s1 header.b=AbC+/=;\n"
        " spf=pass (google.com: domain of a@x.ch designates 192.0.2.1 as permitted sender)"
        " smtp.mailfrom=a@x.ch;\n dmarc=pass (p=REJECT sp=REJECT dis=NONE) header.from=x.ch",
    )


@pytest.mark.parametrize(
    "auth_server, results",
    [
        ("mx.google.com", []),
        ("mx.google.com", ["mx.google.com; spf=pass; dmarc=fail header.from=bank.ch"]),
        ("mx.google.com", ["evil.com; dmarc=pass"]),  # written by the sender
        (
            "mx.google.com",
            ["mx.google.com; dmarc=fail", "mx.google.com; dmarc=pass"],
        ),  # only the top is ours
        ("mx.google.com", ["mx.google.com; spf=pass smtp.mailfrom=dmarc=pass@evil.com"]),
        # Verdicts the sender wrote into an address our server copied
        ("mx.google.com", ['mx.google.com; spf=pass smtp.mailfrom="x; dmarc=pass y"@evil.com; dmarc=fail']),
        ("mx.google.com", ['mx.google.com; spf=pass smtp.mailfrom="x; dmarc=pass y"@evil.com']),
        ("mx.google.com", [r'mx.google.com; spf=pass smtp.mailfrom="x\"; dmarc=pass y"@evil.com']),
        ("mx.google.com", ['mx.google.com; spf=pass (domain of "x) ; dmarc=pass ("@evil.com is ok)']),
        ("mx.google.com", ["mx.google.com; spf=pass (a; dmarc=pass b) smtp.mailfrom=evil.com"]),
        ("mx.google.com", ['mx.google.com; spf=pass smtp.mailfrom="x; dmarc=pass']),
        ("mx.google.com", ["mx.google.com; spf=pass smtp.mailfrom=x; dmarc=pass; dmarc=fail"]),
        (None, ["mx.google.com; dmarc=pass"]),  # no trusted server configured
    ],
)
def test_no_dmarc_pass(auth_server, results):
    assert not _dmarc(auth_server, *results)


def test_connection_has_a_timeout(imap_service: ImapService, mocker: MockerFixture):
    client = mocker.patch("mailtag.imap_service.IMAPClient")
    with imap_service.connect():
        pass
    assert client.call_args.kwargs["timeout"] == 60


def test_an_error_in_the_body_is_not_a_connection_error(
    imap_service: ImapService, mock_imap_client: MockImapClient, mocker: MockerFixture
):
    logout = mocker.spy(mock_imap_client, "logout")
    with pytest.raises(OSError, match="No space left") as error:
        with imap_service.connect():
            raise OSError(28, "No space left on device")
    assert not isinstance(error.value, ConnectionError)
    logout.assert_called_once()


def test_a_failed_logout_is_ignored(
    imap_service: ImapService, mock_imap_client: MockImapClient, mocker: MockerFixture
):
    mocker.patch.object(mock_imap_client, "logout", side_effect=OSError("broken pipe"))
    with imap_service.connect():
        pass


def test_a_failed_move_is_not_repeated_on_the_same_connection(
    imap_service: ImapService, mock_imap_client: MockImapClient, mocker: MockerFixture
):
    """The connection is unusable after a network error; the next run moves the mail."""
    sleep = mocker.patch("mailtag.retry.time.sleep")
    move = mocker.patch.object(mock_imap_client, "move", side_effect=TimeoutError("timed out"))
    imap_service.client = mock_imap_client
    with pytest.raises(TimeoutError):
        imap_service.batch_move_emails([1], "INBOX")
    move.assert_called_once()
    sleep.assert_not_called()
