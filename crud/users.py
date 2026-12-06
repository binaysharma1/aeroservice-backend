from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session, select

from models.users import User
from utils.security import hash_password


def get_user_by_email(session: Session, email: str) -> User | None:
    normalized_email = email.strip().lower()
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


def update_user_password(
    session: Session,
    user: User,
    new_password: str,
    commit: bool = True,
) -> User:
    user.hashed_password = hash_password(new_password)
    session.add(user)
    if commit:
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise
        session.refresh(user)
    return user
