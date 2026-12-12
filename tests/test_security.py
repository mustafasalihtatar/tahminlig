from app.security import hash_password, verify_password


def test_password_hash_and_verify():
    stored = hash_password("gizli-sifre")
    assert verify_password("gizli-sifre", stored)
    assert not verify_password("yanlis", stored)


def test_same_password_gets_different_hash_because_of_salt():
    assert hash_password("ayni") != hash_password("ayni")
