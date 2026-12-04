from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from crud.users import create_user, get_user_by_email
from dependencies import get_session
from models.users import User
from schemas.users import UserCreate, UserRead
from utils.email import send_email_async
from utils.security import verify_password

router = APIRouter(
    prefix="/users",
    tags=["users"],
    responses={404: {"description": "Not found"}},
)


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register_user(
    user: UserCreate,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
) -> User:
    existing_user = get_user_by_email(session, str(user.email))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    try:
        created_user = create_user(
            session=session,
            email=str(user.email),
            password=user.password,
        )
    except IntegrityError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from error

    background_tasks.add_task(
        send_email_async,
        subject="Welcome",
        recipient=user.email,
        body="Your account has been successfully registered.",
    )

    return created_user


# Endpoint to login user


@router.post("/login", response_model=UserRead)
def login_user(
    user: UserCreate,
    session: Session = Depends(get_session),
) -> User:
    existing_user = get_user_by_email(session, str(user.email))
    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Creditials mistake",
        )

    if not verify_password(user.password, existing_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password",
        )

    return existing_user
