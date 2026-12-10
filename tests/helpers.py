from mailroom.auth_deps import active_user
from mailroom.models import User, UserRole


def make_user(session, username="tester", role=UserRole.USER, **kw) -> User:
    """A user row without the cost of real password hashing (tests of login use the real thing)."""
    user = User(username=username, display_name=username.title(), password_hash="not-a-real-hash", role=role, **kw)
    session.add(user)
    session.commit()
    return user


def get_or_make_user(session, username="tester", role=UserRole.USER) -> User:
    user = session.query(User).filter_by(username=username).one_or_none()
    return user or make_user(session, username, role)


def as_user(app, session, username="tester", role=UserRole.USER) -> User:
    """Make every protected route of `app` act as this user, without going through the login form. The default user is
    also the default owner of documents made by `make_doc`, so single-user tests need no extra wiring."""
    user = get_or_make_user(session, username, role)
    app.dependency_overrides[active_user] = lambda: user
    return user
