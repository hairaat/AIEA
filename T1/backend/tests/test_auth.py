from sqlalchemy import select

from app.models.user import User


def test_register_login_me_flow(client, db_session):
    email = "auth-user@example.com"
    password = "super-secret"

    register_response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert register_response.status_code == 201

    user = db_session.execute(select(User).where(User.email == email)).scalars().first()
    assert user is not None

    login_response = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert login_response.status_code == 200

    set_cookie_header = login_response.headers.get("set-cookie", "")
    assert "access_token=" in set_cookie_header
    assert "HttpOnly" in set_cookie_header

    me_response = client.get("/api/v1/auth/me")
    assert me_response.status_code == 200
    assert me_response.json()["email"] == email
