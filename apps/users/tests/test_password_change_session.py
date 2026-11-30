"""O'z parolini o'zgartirgan foydalanuvchi shu qurilmada login holatida qoladi.

Muammo (prod, imtihon payti): admin vaqtinchalik parol berganda `must_change_password=true`
bo'ladi va front birinchi kirishda parolni majburan almashtiradi. Backend esa parol
almashganda HAMMA sessiyani, shu jumladan joriysini ham bekor qilardi va yangi token
bermasdi. Access token tugashi bilan (30 daqiqa) refresh 401 qaytarib, student imtihon
o'rtasida login sahifasiga otilib ketardi.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from apps.users.services import issue_temporary_password
from apps.users.tests.factories import DEFAULT_PASSWORD, AdminFactory, StudentFactory

pytestmark = pytest.mark.django_db
NEW_PASSWORD = "Yangi-Parol-2026"


def _login(user, password=DEFAULT_PASSWORD) -> dict:
    response = APIClient().post(
        "/api/v1/auth/login",
        {"username_or_email": user.username, "password": password},
        format="json",
    )
    assert response.status_code == 200, response.content
    return response.json()


def _change_password(tokens, current) -> int:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access_token']}")
    return client.post(
        "/api/v1/profile/change-password",
        {
            "current_password": current,
            "new_password": NEW_PASSWORD,
            "confirm_new_password": NEW_PASSWORD,
        },
        format="json",
    ).status_code


def _refresh(refresh_token) -> int:
    return (
        APIClient()
        .post("/api/v1/auth/refresh", {"refresh_token": refresh_token}, format="json")
        .status_code
    )


def _age_sessions(user, hours=1) -> None:
    """Boshqa qurilmadagi sessiyani "oldinroq ochilgan" qilib qo'yadi."""
    OutstandingToken.objects.filter(user=user).update(
        created_at=timezone.now() - timedelta(hours=hours)
    )


def test_forced_password_change_keeps_exam_session_alive():
    student = StudentFactory()
    temp, _, _ = issue_temporary_password(user=student, actor=AdminFactory())
    tokens = _login(student, temp)
    assert tokens["must_change_password"] is True

    assert _change_password(tokens, temp) == 204
    # 30 daqiqadan keyin front refresh qiladi — endi 200, student imtihonda qoladi.
    assert _refresh(tokens["refresh_token"]) == 200
    student.refresh_from_db()
    assert student.must_change_password is False
    assert student.temporary_password_expires_at is None


def test_other_devices_are_still_logged_out():
    student = StudentFactory()
    other_device = _login(student)
    _age_sessions(student)  # boshqa qurilma bir soat oldin kirgan
    this_device = _login(student)

    assert _change_password(this_device, DEFAULT_PASSWORD) == 204
    assert _refresh(this_device["refresh_token"]) == 200
    assert _refresh(other_device["refresh_token"]) == 401


def test_session_after_token_rotation_is_kept(monkeypatch):
    """Joriy qurilma tokenini keyinroq refresh qilgan bo'lsa ham saqlanadi.

    Login 1 soat oldin bo'lgandek qilinadi: joriy sessiya login vaqti bo'yicha emas,
    shu access token bilan birga yaratilgan (rotation) refresh bo'yicha topilishi kerak.
    """
    from rest_framework_simplejwt import tokens

    student = StudentFactory()
    an_hour_ago = timezone.now() - timedelta(hours=1)
    monkeypatch.setattr(tokens, "aware_utcnow", lambda: an_hour_ago)
    first = _login(student)
    monkeypatch.undo()
    rotated = APIClient().post(
        "/api/v1/auth/refresh", {"refresh_token": first["refresh_token"]}, format="json"
    )
    assert rotated.status_code == 200
    tokens_after = rotated.json()

    assert _change_password(tokens_after, DEFAULT_PASSWORD) == 204
    assert _refresh(tokens_after["refresh_token"]) == 200


def test_unmatched_session_falls_back_to_revoking_everything():
    """Joriy sessiyani aniqlab bo'lmasa — xavfsiz tomonga: hammasi bekor qilinadi."""
    student = StudentFactory()
    tokens = _login(student)
    _age_sessions(student)  # access `iat` bilan mos refresh yo'q

    assert _change_password(tokens, DEFAULT_PASSWORD) == 204
    assert _refresh(tokens["refresh_token"]) == 401


def test_new_password_works_and_old_one_does_not():
    student = StudentFactory()
    assert _change_password(_login(student), DEFAULT_PASSWORD) == 204
    assert (
        APIClient()
        .post(
            "/api/v1/auth/login",
            {"username_or_email": student.username, "password": DEFAULT_PASSWORD},
            format="json",
        )
        .status_code
        == 401
    )
    _login(student, NEW_PASSWORD)
