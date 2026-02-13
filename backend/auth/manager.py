import logging
import threading
import time

import httpx

from backend.auth.schemas import AuthConfig, transform_login_response

logger = logging.getLogger(__name__)


class AuthManager:
    """Centralized, thread-safe authentication for all Zepth API calls."""

    def __init__(self, config: AuthConfig):
        self.config = config
        self._token: str | None = None
        self._refresh_token: str | None = None
        self._token_expiry: float = 0
        self._user_id: int | None = None
        self._client_id: int | None = None
        self._lock = threading.Lock()
        self._http = httpx.Client(
            timeout=httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=30.0),
        )

    # -- public API ----------------------------------------------------------

    def login(self) -> dict:
        """Authenticate with Zepth and store tokens. Returns cleaned user info."""
        logger.info("Authenticating with Zepth as %s", self.config.email)
        resp = self._http.post(
            f"{self.config.base_url}/users/login",
            json={
                "email": self.config.email,
                "password": self.config.password,
                "subdomain": self.config.subdomain,
                "platform": self.config.platform,
            },
        )
        resp.raise_for_status()
        clean = transform_login_response(resp.json())

        self._token = clean["token"]
        self._refresh_token = clean["refresh_token"]
        self._token_expiry = clean["token_expiry"]
        self._user_id = clean["user_id"]
        self._client_id = clean["client_id"]

        logger.info("Authenticated – user_id=%s, expiry=%s", self._user_id, self._token_expiry)
        return clean

    def get_valid_token(self) -> str:
        """Return a valid access token, proactively refreshing if near expiry."""
        with self._lock:
            remaining = self._token_expiry - time.time()
            if remaining <= self.config.refresh_buffer:
                logger.info("Token expires in %.0fs – refreshing", remaining)
                self._do_refresh()
            return self._token

    def get_auth_headers(self) -> dict:
        """Return headers dict ready for authenticated API calls."""
        token = self.get_valid_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @property
    def user_id(self) -> int | None:
        return self._user_id

    @property
    def client_id(self) -> int | None:
        return self._client_id

    @property
    def is_authenticated(self) -> bool:
        return self._token is not None

    def close(self) -> None:
        self._http.close()

    # -- internals ------------------------------------------------------------

    def _do_refresh(self) -> None:
        """Refresh the access token. Falls back to full re-login on failure."""
        try:
            resp = self._http.post(
                f"{self.config.base_url}/users/refresh",
                json={"refresh_token": self._refresh_token},
            )
            if resp.status_code == 200:
                data = resp.json()["data"]
                self._token = data["token"]
                self._token_expiry = data["token_expiry"]
                logger.info("Token refreshed – new expiry=%s", self._token_expiry)
            else:
                logger.warning("Refresh failed (status %s) – falling back to login", resp.status_code)
                self.login()
        except Exception:
            logger.exception("Refresh error – falling back to login")
            self.login()
