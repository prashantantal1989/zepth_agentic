from dataclasses import dataclass


@dataclass
class AuthConfig:
    email: str
    password: str
    subdomain: str
    base_url: str
    platform: str = "web"
    refresh_buffer: int = 120


def transform_login_response(raw: dict) -> dict:
    """Strip the 50+ field Zepth login response down to 10 clean fields."""
    if raw.get("status") != "success" or not raw.get("data"):
        raise ValueError(raw.get("message", "Login failed"))

    user = raw["data"][0]

    return {
        "user_id": user["id"],
        "first_name": user.get("first_name", ""),
        "last_name": user.get("last_name", ""),
        "subdomain": user.get("subdomain", ""),
        "client_id": user.get("client"),
        "default_client_id": user.get("default_client"),
        "token": user["token"],
        "refresh_token": user["refresh_token"],
        "token_expiry": user["token_expiry"],
        "is_admin": bool(user.get("isadmin", 0)),
    }
