from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    activate_user,
    create_reset_token,
    create_user_with_activation,
    delete_record,
    get_token_record,
    get_user_by_email,
    set_user_password,
    AlreadyExistsError,
)
from database import get_db
from dependencies import get_current_user
from email_service import (
    send_activation_email,
    send_password_reset_email,
)
from models import ActivationToken, PasswordResetToken, User
from schemas import (
    ActivationRequest,
    Message,
    PasswordResetComplete,
    PasswordResetRequest,
    Token,
    UserCreate,
    UserRead,
)
from security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    is_expired,
    verify_password,
)

router = APIRouter()

INVALID_ACTIVATION = "Invalid or expired activation token."
INVALID_RESET = "Invalid email or token."


@router.post("/register", response_model=UserRead, status_code=201)
async def register(
        user: UserCreate,
        background_tasks: BackgroundTasks,
        db: AsyncSession = Depends(get_db),
):
    if await get_user_by_email(db, user.email):
        raise HTTPException(
            status_code=400, detail="Email already registered"
        )
    try:
        db_user, token = await create_user_with_activation(db, user)
    except AlreadyExistsError:
        raise HTTPException(
            status_code=400, detail="Email already registered"
        ) from None
    background_tasks.add_task(send_activation_email, user.email, token)
    return db_user


@router.post("/activate", response_model=Message)
async def activate(
        data: ActivationRequest,
        db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_email(db, data.email)
    record = (
        await get_token_record(db, ActivationToken, user.id, data.token)
        if user else None
    )

    if record is None:
        raise HTTPException(status_code=400, detail=INVALID_ACTIVATION)
    if is_expired(record.expires_at):
        await delete_record(db, record)
        raise HTTPException(status_code=400, detail=INVALID_ACTIVATION)
    if user.is_active:
        raise HTTPException(
            status_code=400, detail="User account is already active."
        )

    await activate_user(db, user, record)
    return {"message": "User account activated successfully."}


@router.post("/login", response_model=Token)
async def login(
        form: OAuth2PasswordRequestForm = Depends(),
        db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_email(db, form.username)
    if user is None or not verify_password(
            form.password, user.hashed_password
    ):
        raise HTTPException(
            status_code=401, detail="Invalid email or password"
        )
    if not user.is_active:
        raise HTTPException(
            status_code=403, detail="User account is not activated."
        )

    token = create_access_token(
        data={"sub": user.email},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {"access_token": token, "token_type": "bearer"}


@router.post("/password-reset/request", response_model=Message)
async def request_password_reset(
        data: PasswordResetRequest,
        background_tasks: BackgroundTasks,
        db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_email(db, data.email)
    if user is not None and user.is_active:
        token = await create_reset_token(db, user.id)
        background_tasks.add_task(
            send_password_reset_email, user.email, token
        )

    return {
        "message": "If you are registered, you will receive an email "
                   "with instructions."
    }


@router.post("/password-reset/complete", response_model=Message)
async def complete_password_reset(
        data: PasswordResetComplete,
        db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_email(db, data.email)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail=INVALID_RESET)

    record = await get_token_record(
        db, PasswordResetToken, user.id, data.token
    )
    if record is None:
        raise HTTPException(status_code=400, detail=INVALID_RESET)
    if is_expired(record.expires_at):
        await delete_record(db, record)
        raise HTTPException(status_code=400, detail=INVALID_RESET)

    await set_user_password(db, user, data.password, record)
    return {"message": "Password reset successfully."}


@router.get("/me", response_model=UserRead)
async def read_me(current_user: User = Depends(get_current_user)):
    return current_user
