from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from models.users import User
from utils.security import hash_password


def get_user_by_email(session: Session, email: str) -> User | None:
    normalized_email = email.lower()
    return session.exec(select(User).where(User.email == normalized_email)).first()


def create_user(session: Session, email: str, password: str) -> User:
    user = User(
        email=email.lower(),
        hashed_password=hash_password(password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise
    session.refresh(user)
    return user
