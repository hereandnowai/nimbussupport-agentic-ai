"""POST /api/login — exchanges a username/password for a bearer token,
used on every subsequent /api/chat/stream call."""
from fastapi import APIRouter, HTTPException  # APIRouter groups related endpoints; HTTPException returns proper error codes.
from pydantic import BaseModel  # Base class for describing and validating the shape of request/response data.
from app.auth import get_user, login  # Our own functions for checking passwords and looking users up by token.

router = APIRouter()  # Creates the group that the endpoints below get attached to.


class LoginRequest(BaseModel):  # Describes the JSON the browser must send to log in.
    username: str  # The account name, required and must be text.
    password: str  # The password, required and must be text.


class LoginResponse(BaseModel):  # Describes the JSON we send back after a successful login.
    token: str  # The pass the frontend must attach to every later request.
    display_name: str  # The friendly name to greet the user with in the UI.
    role: str  # Their permission level, so the UI can adapt what it shows.


@router.post("/login", response_model=LoginResponse)  # Registers a POST endpoint at /login whose reply must match LoginResponse.
def login_route(request: LoginRequest) -> LoginResponse:  # Runs when someone submits the login form; FastAPI validates the body for us.
    token = login(request.username, request.password)  # Checks the credentials and gets a token back, or None if they're wrong.
    if not token:  # If the credentials didn't check out...
        raise HTTPException(status_code=401, detail="Invalid username or password")  # ...reply with 401 Unauthorized instead of a token.
    user = get_user(token)  # Looks up the full user details that the fresh token now points to.
    assert user is not None  # A safety check for ourselves: we just made this token, so it must resolve.
    return LoginResponse(token=token, display_name=user.display_name, role=user.role)  # Sends the token and profile details back to the browser.
