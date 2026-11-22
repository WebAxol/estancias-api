from src.infrastructure.security.bcrypt_password_hasher import BcryptPasswordHasher

hasher = BcryptPasswordHasher(rounds=4)


def test_hash_verifies_and_is_salted():
    h1, h2 = hasher.hash("secret"), hasher.hash("secret")
    assert h1 != h2 and h1 != "secret"
    assert hasher.verify("secret", h1)


def test_wrong_password_and_malformed_hash_return_false():
    assert not hasher.verify("nope", hasher.hash("secret"))
    assert not hasher.verify("secret", "not-a-bcrypt-hash")


def test_long_password_does_not_raise():
    assert hasher.verify("x" * 100, hasher.hash("x" * 100))
