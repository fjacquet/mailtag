import pytest
from pytest_mock import MockerFixture

import mailtag.gmail_auth as gmail_auth

pytestmark = pytest.mark.skipif(
    not gmail_auth.GOOGLE_DEPS_AVAILABLE, reason="Google API libraries are not installed"
)

get_gmail_service = gmail_auth.get_gmail_service


class TestGmailAuth:
    def test_get_gmail_service_with_token(self, mocker: MockerFixture):
        """Tests that the service is built correctly when a valid token exists."""
        mocker.patch("mailtag.gmail_auth.os.path.exists", return_value=True)
        mock_creds = mocker.patch("mailtag.gmail_auth.Credentials.from_authorized_user_file")
        mock_creds.return_value.valid = True
        mock_creds.return_value.expired = False
        mock_creds.return_value.refresh_token = True
        mock_build = mocker.patch("mailtag.gmail_auth.build")

        get_gmail_service("creds.json", "token.json")

        mock_creds.assert_called_once_with("token.json", ["https://www.googleapis.com/auth/gmail.modify"])
        mock_build.assert_called_once()

    def test_get_gmail_service_no_token(self, mocker: MockerFixture, tmp_path):
        """Tests the OAuth flow when no token exists."""
        credentials, token = tmp_path / "creds.json", tmp_path / "token.json"
        credentials.write_text("{}")
        flow = mocker.patch("mailtag.gmail_auth.InstalledAppFlow.from_client_secrets_file")
        flow.return_value.run_local_server.return_value.to_json.return_value = '{"token": "t"}'
        mock_build = mocker.patch("mailtag.gmail_auth.build")

        get_gmail_service(str(credentials), str(token), interactive=True)

        flow.assert_called_once_with(str(credentials), ["https://www.googleapis.com/auth/gmail.modify"])
        flow.return_value.run_local_server.assert_called_once_with(port=0)
        assert token.read_text() == '{"token": "t"}'
        assert token.stat().st_mode & 0o777 == 0o600
        mock_build.assert_called_once()

    def test_no_browser_without_a_person(self, mocker: MockerFixture, tmp_path):
        """A server or a scheduled run must fail, not wait forever for a login."""
        credentials = tmp_path / "creds.json"
        credentials.write_text("{}")
        flow = mocker.patch("mailtag.gmail_auth.InstalledAppFlow.from_client_secrets_file")

        with pytest.raises(ConnectionError, match="--provider gmail"):
            get_gmail_service(str(credentials), str(tmp_path / "token.json"))

        flow.assert_not_called()

    def test_get_gmail_service_no_credentials(self, mocker: MockerFixture):
        """Tests that None is returned when the credentials file is missing."""
        mocker.patch("mailtag.gmail_auth.os.path.exists", side_effect=[False, False])
        service = get_gmail_service("creds.json", "token.json")
        assert service is None

    def test_get_gmail_service_refresh_token(self, mocker: MockerFixture, tmp_path):
        """An expired token is refreshed, and its file becomes private."""
        token = tmp_path / "token.json"
        token.write_text("old")
        token.chmod(0o644)
        from_file = mocker.patch("mailtag.gmail_auth.Credentials.from_authorized_user_file")
        creds = from_file.return_value
        creds.valid, creds.expired, creds.refresh_token = False, True, True
        creds.to_json.return_value = "new"
        mock_build = mocker.patch("mailtag.gmail_auth.build")
        mocker.patch("mailtag.gmail_auth.Request")

        get_gmail_service("creds.json", str(token))

        creds.refresh.assert_called_once()
        assert token.read_text() == "new"
        assert token.stat().st_mode & 0o777 == 0o600
        mock_build.assert_called_once()
