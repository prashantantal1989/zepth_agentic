"""Lightweight auth wrapper that uses an already-authenticated user's JWT token.

Unlike AuthManager (which handles login/refresh from credentials), this class
simply wraps a token that the React frontend already obtained. It exposes the
same interface that doc_register tools expect (get_auth_headers, get_valid_token,
user_id) so tools work identically with either auth source.
"""

from __future__ import annotations


class UserTokenAuth:
    """Wraps a user's existing Zepth JWT for per-request tool calls."""

    def __init__(self, token: str, user_id: int, base_url: str, client_id: str = "", subdomain: str = ""):
        self._token = token
        self._user_id = user_id
        self.base_url = base_url
        self._client_id = client_id
        self.subdomain = subdomain

    def get_valid_token(self) -> str:
        return self._token

    def get_auth_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def client_id(self) -> str:
        return self._client_id

    @property
    def is_authenticated(self) -> bool:
        return bool(self._token)
