from mailroom.auth_deps import active_user
from mailroom.models import User, UserRole


def make_user(session, username="tester", role=UserRole.USER, **kw) -> User:
    """A user row without the cost of real password hashing (tests of login use the real thing)."""
    user = User(username=username, display_name=username.title(), password_hash="not-a-real-hash", role=role, **kw)
    session.add(user)
    session.commit()
    return user


def as_user(app, session, username="tester", role=UserRole.USER) -> User:
    """Make every protected route of `app` act as this user, without going through the login form."""
    user = make_user(session, username, role)
    app.dependency_overrides[active_user] = lambda: user
    return user
