from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session

from crud.otp_store import (
    delete_otp_record,
    get_otp_record,
    record_failed_otp_attempt,
    upsert_otp_record,
)
from crud.users import get_user_by_email, update_user_password
from dependencies import get_current_user, get_session
from models.otp import EmailOTP
from models.users import User
from schemas.users import (
    ForgotPasswordRequest,
    MessageResponse,
    OTPVerifyInput,
    RegisterOTPResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserRead,
)
from utils.email import send_login_alert, send_otp_email
from utils.otp import (
    MAX_OTP_ATTEMPTS,
    generate_otp_code,
    is_otp_expired,
    verify_otp_code,
)
from utils.security import hash_password, verify_password, create_access_token

router = APIRouter(prefix="/users", tags=["users"])


def _normalized_email(email: str) -> str:
    return email.strip().lower()


def _get_verified_otp(
    session: Session,
    email: str,
    otp_code: str,
    purpose: str,
    invalid_detail: str = "Invalid or expired OTP",
    expired_detail: str = "Invalid or expired OTP",
    locked_detail: str = "Too many invalid OTP attempts",
) -> EmailOTP:
    otp_record = get_otp_record(session, email, purpose)
    if otp_record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=invalid_detail,
        )

    if is_otp_expired(otp_record.expires_at):
        delete_otp_record(session, otp_record)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=expired_detail,
        )

    if otp_record.attempts >= MAX_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=locked_detail,
        )

    if not verify_otp_code(otp_code, email, otp_record.code_hash):
        record_failed_otp_attempt(session, otp_record)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=invalid_detail,
        )

    return otp_record


@router.post(
    "/register/request-otp",
    response_model=RegisterOTPResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_registration_otp(
    payload: UserCreate,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
) -> RegisterOTPResponse:
    email = _normalized_email(str(payload.email))
    if get_user_by_email(session, email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    otp_code = generate_otp_code()
    pending_password_hash = hash_password(payload.password)
    upsert_otp_record(
        session,
        email,
        otp_code,
        purpose="register",
        pending_password_hash=pending_password_hash,
    )
    background_tasks.add_task(
        send_otp_email,
        email=email,
        code=otp_code,
        purpose="register",
    )
    return RegisterOTPResponse(
        message="A registration verification code has been sent.",
        email=email,
    )


@router.post(
    "/register/verify-otp",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def verify_register_otp(
    payload: OTPVerifyInput,
    session: Annotated[Session, Depends(get_session)],
) -> User:
    email = _normalized_email(str(payload.email))
    if get_user_by_email(session, email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    otp_record = _get_verified_otp(session, email, payload.otp_code, "register")

    if otp_record.pending_password_hash is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pending registration data missing",
        )

    user = User(email=email, hashed_password=otp_record.pending_password_hash)
    session.add(user)
    session.delete(otp_record)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from error

    session.refresh(user)
    return user


@router.post("/login", response_model=UserRead)
def login(
    payload: UserLogin,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
) -> User:
    email = _normalized_email(str(payload.email))
    user = get_user_by_email(session, email)
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    background_tasks.add_task(
        send_login_alert,
        email=user.email,
        username=user.email,
    )
    return user


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
) -> MessageResponse:
    email = _normalized_email(str(payload.email))
    if get_user_by_email(session, email):
        otp_code = generate_otp_code()
        upsert_otp_record(
            session,
            email,
            otp_code,
            purpose="reset",
            pending_password_hash=None,
        )
        background_tasks.add_task(
            send_otp_email,
            email=email,
            code=otp_code,
            purpose="reset",
        )

    return MessageResponse(
        message="If that email is registered, a password reset code has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    session: Annotated[Session, Depends(get_session)],
) -> MessageResponse:
    email = _normalized_email(str(payload.email))
    otp_record = _get_verified_otp(
        session,
        email,
        payload.otp_code,
        "reset",
        invalid_detail="Invalid or expired OTP code",
        expired_detail="OTP code has expired",
        locked_detail="Too many failed OTP attempts",
    )
    user = get_user_by_email(session, email)
    if user is None:
        delete_otp_record(session, otp_record)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP code",
        )

    update_user_password(session, user, payload.new_password, commit=False)
    delete_otp_record(session, otp_record, commit=False)
    try:
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    return MessageResponse(message="Password has been reset successfully.")


@router.post("/token", response_model=TokenResponse)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
    email = _normalized_email(form_data.username)
    user = get_user_by_email(session, email)
    if (
        user is None
        or not user.is_active
        or not verify_password(form_data.password, user.hashed_password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    access_token = create_access_token(data={"sub": user.email})
    return TokenResponse(access_token=access_token)


@router.get("/me", response_model=UserRead)
def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    return current_user
