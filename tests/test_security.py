import pytest

from mailroom import security


def test_hash_verifies_only_the_right_password():
    h = security.hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert security.verify_password(h, "correct horse battery")
    assert not security.verify_password(h, "correct horse batterY")
    assert not security.verify_password(h, "")


def test_same_password_gives_different_hashes():           # a random salt per hash
    assert security.hash_password("correct horse battery") != security.hash_password("correct horse battery")


def test_garbage_hash_is_just_a_failed_login_not_a_crash():
    assert security.verify_password("not a hash", "whatever") is False
    assert security.verify_password("", "whatever") is False


def test_old_parameters_are_flagged_for_rehash():
    from argon2 import PasswordHasher
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("correct horse battery")
    assert security.needs_rehash(weak)
    assert not security.needs_rehash(security.hash_password("correct horse battery"))


@pytest.mark.parametrize("password,fragment", [
    ("short", "at least 12"),
    ("x" * 129, "at most 128"),
    ("Password1234", "too easy"),                  # case-insensitive match of a common password
    ("alice.example", None),                       # fine in general...
])
def test_password_policy(password, fragment):
    problem = security.password_problem(password)
    assert (fragment in problem) if fragment else problem is None


def test_password_may_not_equal_the_username():
    assert "too easy" in security.password_problem("alice-the-admin", username="Alice-The-Admin")
    assert security.password_problem("alice-the-admin", username="alice") is None


def test_long_passphrases_without_symbols_are_fine():
    assert security.password_problem("correct horse battery staple") is None


def test_tokens_are_unique_and_stored_only_as_hashes():
    a, b = security.new_token(), security.new_token()
    assert a != b and len(a) >= 43
    assert security.token_id(a) == security.token_id(a)
    assert security.token_id(a) != a and len(security.token_id(a)) == 64
