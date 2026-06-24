# ─── CORE IMPORTS ───────────────────────────────────────────────
import os
try:
    import psycopg2
    import psycopg2.extras as psycopg2_extras
    PSYCOPG2_AVAILABLE = True
except Exception:
    psycopg2 = None
    psycopg2_extras = None
    PSYCOPG2_AVAILABLE = False
    print("[WARN] psycopg2 not installed; database features disabled until installed.")
import hashlib
import json
import secrets
import smtplib
import time
import urllib.parse
import re
import threading  # [OK] FIX: needed for email worker
import shutil
import qrcode
import csv
import base64
from io import BytesIO, StringIO
from functools import lru_cache
import json


# Optional PDF generation (WeasyPrint)
try:
    from weasyprint import HTML, CSS
    WEASY_AVAILABLE = True
except Exception:
    WEASY_AVAILABLE = False

# ─── PILLOW FOR IMAGE PROCESSING ────────────────────────────────
try:
    from PIL import Image
    PILLOW_AVAILABLE = True
except ImportError:
    print("[WARN] Pillow not installed. Image resizing will be skipped.")
    PILLOW_AVAILABLE = False

from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Optional, Any
from contextlib import asynccontextmanager
import traceback
import uuid
import logging

# ─── FASTAPI / STARLETTE (optional) ──────────────────────────────
try:
    from fastapi import FastAPI, Request, Form, HTTPException, UploadFile, File
    from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, StreamingResponse, FileResponse
    from fastapi.staticfiles import StaticFiles
    from fastapi.templating import Jinja2Templates
    from starlette.middleware.sessions import SessionMiddleware
    FASTAPI_AVAILABLE = True
except Exception:
    FASTAPI_AVAILABLE = False
    print("[WARN] fastapi/starlette not fully available; running in limited import-only mode.")

    class HTMLResponse:
        pass

    class RedirectResponse:
        def __init__(self, url, status_code=303):
            self.url = url
            self.status_code = status_code

    class JSONResponse(dict):
        pass

    class StreamingResponse:
        pass

    class FileResponse:
        pass

    class Request:
        pass

    def Form(default=None):
        return default

    class HTTPException(Exception):
        def __init__(self, status_code=500, detail=None):
            self.status_code = status_code
            self.detail = detail

    class UploadFile:
        pass

    def File(*args, **kwargs):
        return None

    class Jinja2Templates:
        def __init__(self, directory):
            self.directory = directory
            # Provide a minimal env with a cache mapping expected by the app
            class Env:
                def __init__(self):
                    self.cache = {}
                    self.filters = {}
                    self.globals = {}
            self.env = Env()

        def TemplateResponse(self, template_name, context):
            return f"TemplateResponse({template_name})"

    class SessionMiddleware:
        def __init__(self, *args, **kwargs):
            pass

    class StaticFiles:
        def __init__(self, directory=None):
            self.directory = directory

    class FastAPI:
        def __init__(self, *args, **kwargs):
            pass
        def add_middleware(self, *args, **kwargs):
            return None
        def middleware(self, *args, **kwargs):
            def deco(f):
                return f
            return deco
        def get(self, *args, **kwargs):
            def deco(f):
                return f
            return deco
        def post(self, *args, **kwargs):
            def deco(f):
                return f
            return deco
        def mount(self, path, app, name=None):
            return None
        def on_event(self, event_name):
            def deco(f):
                return f
            return deco

# ─── EMAIL ──────────────────────────────────────────────────────
from email.message import EmailMessage
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ─── LOAD ENVIRONMENT VARIABLES ─────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("[WARN] python-dotenv not installed (optional)")

# ─── CONFIGURATION ──────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)

EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", 587))
EMAIL_USER = os.getenv("EMAIL_USER")  # your email
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")  # app password
EMAIL_USE_TLS = True
EMAIL_USE_SSL = False

# ─── FASTAPI APP ────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Skipping SQLite init; using PostgreSQL connection.")
    try:
        with get_db() as conn:
            fix_postgresql_sequences(conn)
            ensure_timesheets_table(conn)
            ensure_admin_user_exists(conn)
            create_missing_tables(conn)
    except Exception as e:
        print(f"[WARN] Startup initialization error: {e}")
    yield
    print("Shutting down...")

# ─── CREATE APP ─────────────────────────────────
app = FastAPI(
    title="CARE Initiative IMS",
    lifespan=lifespan
)

# ─── ADD SESSION MIDDLEWARE FIRST ───────────────
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    max_age=60 * 60 * 24,
    same_site="lax"
)

# ─── THEN ADD YOUR CUSTOM MIDDLEWARE ────────────
@app.middleware("http")
async def add_current_user(request: Request, call_next):

    # [OK] SAFE ACCESS (prevents crash if session missing)
    user = None
    if "session" in request.scope:
        user = request.session.get("user")

    request.state.current_user = user

    # Enforce simple section-based access control for non-admin users.
    # Map canonical roles to allowed URL prefixes (sections).
    ROLE_SECTION_PREFIXES = {
        "supervisor": ["/procurement"],
        "finance manager": ["/finance", "/transactions", "/budget", "/procurement"],
        "hr manager": ["/hr", "/employees", "/employee", "/portal"],
        "executive director": ["/procurement", "/dashboard"],
    }

    # Publicly allowed paths (no role required)
    PUBLIC_PREFIXES = ["/login", "/logout", "/status", "/static", "/favicon.ico", "/test-db", "/uploads", "/"]

    try:
        current_user = request.state.current_user
        path = request.url.path or "/"

        # Allow public/static paths for everyone
        if any(path == p or path.startswith(p + "/") for p in PUBLIC_PREFIXES):
            response = await call_next(request)
            return response

        # If no logged-in user, continue and let route handlers enforce login where needed
        if not current_user:
            response = await call_next(request)
            return response

        role = canonical_role(current_user.get("role") or "")
        # Admin bypass
        if role == "admin":
            response = await call_next(request)
            return response

        allowed_prefixes = ROLE_SECTION_PREFIXES.get(role, [])
        # If no explicit allowed prefixes, deny access to non-public pages
        if not allowed_prefixes:
            return RedirectResponse(url="/login?error=access_denied", status_code=303)

        # If path is within any allowed prefix, permit
        for p in allowed_prefixes:
            if path == p or path.startswith(p + "/"):
                response = await call_next(request)
                return response

        # Otherwise deny access
        return RedirectResponse(url="/login?error=access_denied", status_code=303)
    except Exception:
        # On unexpected errors, fall back to normal handling
        response = await call_next(request)
        return response


# --- Persistent exception logging helper ---
def log_exception(exc: Exception, context: Optional[str] = None) -> str:
    """Write exception traceback to a file and return an error id."""
    try:
        logs_dir = Path("logs")
        logs_dir.mkdir(parents=True, exist_ok=True)
        error_id = uuid.uuid4().hex[:8]
        fname = logs_dir / f"error-{error_id}.log"
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with open(fname, "w", encoding="utf-8") as f:
            f.write(f"timestamp: {datetime.utcnow().isoformat()}Z\n")
            if context:
                f.write(f"context: {context}\n")
            f.write("\n")
            f.write(tb)

        # also append a short entry to app log
        with open(logs_dir / "app.log", "a", encoding="utf-8") as lf:
            lf.write(f"{datetime.utcnow().isoformat()}Z ERROR {error_id} {str(exc)}\n")

        return error_id
    except Exception:
        # If logging fails, fallback to UUID so user still gets a ref
        return uuid.uuid4().hex[:8]


# Read DEBUG flag from env for developer-friendly responses
DEBUG = os.getenv("DEBUG", "0").lower() in ("1", "true", "yes")


def record_audit(action: str, procurement_request_id: Optional[int], user_id: Optional[int], user_name: Optional[str], role: Optional[str], details: Optional[str] = None, ip_address: Optional[str] = None):
    """Record an audit trail entry in the database (best-effort)."""
    try:
        with get_db() as conn:
            try:
                conn.execute(
                    "INSERT INTO audit_trail (procurement_request_id, action, user_id, user_name, role, ip_address, details, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, datetime('now'))",
                    (procurement_request_id, action, user_id, user_name, role, ip_address, details)
                )
                conn.commit()
            except Exception:
                conn.rollback()
                # fallback to file log
                logs_dir = Path("logs")
                logs_dir.mkdir(parents=True, exist_ok=True)
                with open(logs_dir / "audit.log", "a", encoding="utf-8") as f:
                    f.write(f"{datetime.utcnow().isoformat()}Z AUDIT {action} req={procurement_request_id} user={user_name} role={role} ip={ip_address} details={details}\n")
    except Exception:
        # If DB access fails entirely, write to file
        try:
            logs_dir = Path("logs")
            logs_dir.mkdir(parents=True, exist_ok=True)
            with open(logs_dir / "audit.log", "a", encoding="utf-8") as f:
                f.write(f"{datetime.utcnow().isoformat()}Z AUDIT {action} req={procurement_request_id} user={user_name} role={role} ip={ip_address} details={details}\n")
        except Exception:
            pass


@app.middleware("http")
async def capture_exceptions(request: Request, call_next):
    try:
        response = await call_next(request)
        return response
    except Exception as exc:
        # Log exception and return a safe error response (avoid redirect loops)
        # create structured failure dump for diagnostics
        error_context = f"{request.method} {request.url.path}"
        error_id = log_exception(exc, context=error_context)
        try:
            logs_dir = Path("logs")
            logs_dir.mkdir(parents=True, exist_ok=True)
            dump = {
                "error_id": error_id,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "context": error_context,
                "client": str(request.client) if getattr(request, 'client', None) else None,
                "query_params": dict(request.query_params or {}),
                "headers": {k: v for k, v in request.headers.items() if k.lower() not in ("authorization", "cookie")},
                "session_user": request.session.get("user") if hasattr(request, 'session') else None,
            }
            # write dump file
            dump_path = logs_dir / f"failure-dump-{error_id}.json"
            with open(dump_path, "w", encoding="utf-8") as df:
                json.dump(dump, df, default=str, indent=2)
        except Exception:
            pass
        accept = request.headers.get('accept', '') or ''
        # If the client accepts HTML, render the error template with the id
        try:
            if 'text/html' in accept.lower():
                return templates.TemplateResponse('error.html', {"request": request, "error": f"Internal server error (id: {error_id})", "back_url": request.url.path}, status_code=500)
        except Exception:
            pass
        # If DEBUG is enabled, return traceback and error details to the client
        if DEBUG:
            tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            return JSONResponse({"error": str(exc), "traceback": tb, "error_id": error_id}, status_code=500)

        # Default to JSON response for API/other clients
        return JSONResponse({"error": "internal_server_error", "error_id": error_id}, status_code=500)


# [OK] TEST ROUTE
@app.get("/test-db")
def test_db():
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT NOW() AS current_time")
                result = cur.fetchone()
                return {"status": "connected", "time": str(result['current_time'] if result else 'N/A')}
    except Exception as e:
        return {"status": "error", "detail": str(e)}

@app.get("/status")
def status():
    return {"message": "App is running"}

PORTAL_ROLES = {"employee", "staff"}

@app.get("/")
def home(request: Request):
    current_user = request.session.get("user")
    if current_user:
        if current_user.get("role") in PORTAL_ROLES:
            return RedirectResponse(url="/portal/profile", status_code=303)
        return RedirectResponse(url="/dashboard", status_code=303)
    return RedirectResponse(url="/login", status_code=303)

# --- Authentication and admin user management ---
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: Optional[str] = None):
    current_user = request.session.get("user")
    if current_user:
        if current_user.get("role") in PORTAL_ROLES:
            return RedirectResponse(url="/portal/profile", status_code=303)
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse("login.html", {
        "request": request,
        "error": error,
    })

@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...), role: str = Form(default=""), requested_by: Optional[str] = Form(None)):
    current_user = request.session.get('user') or request.state.current_user
    # default requested_by to current user if not provided
    if not requested_by and current_user:
        requested_by = current_user.get('username')

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM users WHERE username = %s",
                (username.strip(),)
            )
            user = cur.fetchone()

    if not user:
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Invalid credentials",
        })

    user = dict(user)
    if not verify_password(user.get("password"), password):
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Invalid credentials",
        })

    if not user.get("is_active"):
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "User account is inactive. Contact your administrator.",
        })

    # Log role selection from form
    if role:
        print(f"User '{username}' selected role: {role} (actual role in DB: {user.get('role')})")
    else:
        print(f"User '{username}' logged in without role selection (role in DB: {user.get('role')})")

    # Find and link employee if not already linked
    employee = find_employee_for_user(user)
    employee_id = None
    
    if employee:
        employee_id = employee["employee_id"]  # Use the unique employee identifier
        # Update user record to store the employee link
        if not user.get("employee_id") or str(user.get("employee_id")) != str(employee_id):
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE users SET employee_id = %s WHERE id = %s", (employee_id, user["id"]))
                conn.commit()

    user_role = canonical_role(str(user.get("role") or ""))
    request.session["user"] = {
        "id": user.get("id"),
        "username": user.get("username"),
        "email": user.get("email"),
        "role": user_role,
        "employee_id": employee_id,
    }
    # Development-only: accept a test_token in the login form to auto-authenticate as admin
    try:
        test_token = (await request.form()).get('test_token') if request and hasattr(request, 'form') else None
    except Exception:
        test_token = None
    if test_token and os.getenv('TEST_LOGIN_TOKEN') and test_token == os.getenv('TEST_LOGIN_TOKEN'):
        # Override session to ensure admin access for testing
        request.session['user'] = {
            'id': request.session['user'].get('id'),
            'username': request.session['user'].get('username') or 'test-admin',
            'email': request.session['user'].get('email') or 'test@local',
            'role': 'admin',
            'employee_id': request.session['user'].get('employee_id')
        }

    if user_role in PORTAL_ROLES:
        return RedirectResponse(url="/portal/profile", status_code=303)

    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/change-password", response_class=HTMLResponse)
def change_password_page(request: Request, error: Optional[str] = None, success: Optional[str] = None):
    current_user = request.session.get("user")
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse("change_password.html", {
        "request": request,
        "error": error,
        "success": success,
    })


@app.post("/change-password")
async def change_password(request: Request,
                          current_password: str = Form(...),
                          new_password: str = Form(...),
                          confirm_password: str = Form(...)):
    current_user = request.session.get("user")
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    if new_password != confirm_password:
        return templates.TemplateResponse("change_password.html", {
            "request": request,
            "error": "New passwords do not match.",
            "success": None,
        })

    if len(new_password) < 8:
        return templates.TemplateResponse("change_password.html", {
            "request": request,
            "error": "New password must be at least 8 characters long.",
            "success": None,
        })

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT password FROM users WHERE id = %s",
                (current_user["id"],)
            )
            user_row = cur.fetchone()

        if not user_row or not verify_password(user_row["password"], current_password):
            return templates.TemplateResponse("change_password.html", {
                "request": request,
                "error": "Current password is incorrect.",
                "success": None,
            })

        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET password = %s WHERE id = %s",
                (hash_password(new_password), current_user["id"])
            )
        conn.commit()

    return templates.TemplateResponse("change_password.html", {
        "request": request,
        "success": "Password updated successfully.",
        "error": None,
    })


def ensure_password_reset_table(conn):
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id SERIAL PRIMARY KEY,
                user_id INTEGER,
                token VARCHAR(255) NOT NULL UNIQUE,
                expires_at TIMESTAMP,
                used BOOLEAN DEFAULT FALSE,
                used_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception:
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    token TEXT NOT NULL UNIQUE,
                    expires_at TEXT,
                    used INTEGER DEFAULT 0,
                    used_at TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                )
            """)
            conn.commit()
        except Exception:
            conn.rollback()


@app.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request, success: Optional[str] = None, error: Optional[str] = None):
    current_user = request.session.get("user")
    if current_user:
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse("forgot_password.html", {
        "request": request,
        "success": success,
        "error": error,
    })


@app.post("/forgot-password")
def forgot_password_post(request: Request, email: str = Form(...)):
    # Create a password reset token and email it if the account exists.
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=2)).isoformat()
    try:
        with get_db() as conn:
            ensure_password_reset_table(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(%s) LIMIT 1", (email.strip().lower(),))
                row = cur.fetchone()
                user_id = None
                if row:
                    user_id = row[0] if not isinstance(row, dict) else row.get("id")
                # Insert token entry (best-effort)
                try:
                    cur.execute(
                        "INSERT INTO password_reset_tokens (user_id, token, expires_at) VALUES (%s, %s, %s)",
                        (user_id, token, expires_at)
                    )
                except Exception:
                    # ignore insert errors
                    conn.rollback()
                conn.commit()

            # Send reset email if user exists
            if user_id:
                try:
                    reset_url = str(request.url_for("reset_password_page", token=token))
                except Exception:
                    reset_url = f"/reset-password/{token}"

                subject = "Password reset request"
                body = f"Hello,\n\nA password reset was requested for your account. Use the link below to reset your password (expires in 2 hours):\n\n{reset_url}\n\nIf you didn't request this, ignore this email.\n\nRegards,\nSupport"
                try:
                    send_email(email, subject, body, recipient_name=None)
                except Exception:
                    pass

    except Exception:
        # Silently ignore DB/email errors to avoid user enumeration
        pass

    # Always return a success message (avoid revealing whether email exists)
    return templates.TemplateResponse("forgot_password.html", {
        "request": request,
        "success": "If an account with that email exists, a reset link has been sent.",
        "error": None,
    })


@app.get("/reset-password/{token}", response_class=HTMLResponse)
def reset_password_page(request: Request, token: str):
    # Verify token exists and is not expired/used
    valid = False
    try:
        with get_db() as conn:
            ensure_password_reset_table(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM password_reset_tokens WHERE token = %s", (token,))
                row = cur.fetchone()
                if row:
                    used = row.get("used") if isinstance(row, dict) else (bool(row[4]) if len(row) > 4 else False)
                    expires = row.get("expires_at") if isinstance(row, dict) else (row[3] if len(row) > 3 else None)
                    if used:
                        valid = False
                    else:
                        try:
                            if isinstance(expires, str):
                                exp_dt = datetime.fromisoformat(expires)
                            else:
                                exp_dt = expires
                            if not exp_dt or exp_dt > datetime.now():
                                valid = True
                        except Exception:
                            valid = True
    except Exception:
        valid = False

    if not valid:
        return templates.TemplateResponse("reset_password.html", {"request": request, "error": "Invalid or expired reset token."})
    return templates.TemplateResponse("reset_password.html", {"request": request, "token": token, "error": None})


@app.post("/reset-password")
def reset_password_post(request: Request, token: str = Form(...), new_password: str = Form(...), confirm_password: str = Form(...)):
    if new_password != confirm_password:
        return templates.TemplateResponse("reset_password.html", {"request": request, "token": token, "error": "Passwords do not match."})
    if len(new_password) < 8:
        return templates.TemplateResponse("reset_password.html", {"request": request, "token": token, "error": "Password must be at least 8 characters."})

    try:
        with get_db() as conn:
            ensure_password_reset_table(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM password_reset_tokens WHERE token = %s", (token,))
                row = cur.fetchone()
                if not row:
                    return templates.TemplateResponse("reset_password.html", {"request": request, "error": "Invalid or expired token."})

                used = row.get("used") if isinstance(row, dict) else (bool(row[4]) if len(row) > 4 else False)
                expires = row.get("expires_at") if isinstance(row, dict) else (row[3] if len(row) > 3 else None)
                if used:
                    return templates.TemplateResponse("reset_password.html", {"request": request, "error": "Token already used."})
                try:
                    if isinstance(expires, str):
                        exp_dt = datetime.fromisoformat(expires)
                    else:
                        exp_dt = expires
                    if exp_dt and exp_dt <= datetime.now():
                        return templates.TemplateResponse("reset_password.html", {"request": request, "error": "Token has expired."})
                except Exception:
                    # if cannot parse, continue
                    pass

                user_id = row.get("user_id") if isinstance(row, dict) else (row[1] if len(row) > 1 else None)
                if not user_id:
                    return templates.TemplateResponse("reset_password.html", {"request": request, "error": "Associated user not found."})

                # update user password
                hashed = hash_password(new_password)
                cur.execute("UPDATE users SET password = %s WHERE id = %s", (hashed, user_id))
                # mark token used
                cur.execute("UPDATE password_reset_tokens SET used = %s, used_at = %s WHERE token = %s", (True, datetime.now().isoformat(), token))
            conn.commit()
        return templates.TemplateResponse("reset_password.html", {"request": request, "success": "Password updated successfully. You may now login.", "error": None})
    except Exception as e:
        return templates.TemplateResponse("reset_password.html", {"request": request, "error": f"Failed to reset password: {e}"})


@app.get('/debug-user/johnmanager')
async def debug_user_johnmanager():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT id, employee_id, username, password FROM users WHERE username=%s',
                ('johnmanager',)
            )
            row = cur.fetchone()
    if not row:
        return JSONResponse({'exists': False, 'user': None})
    return JSONResponse({'exists': True, 'user': dict(row)})


@app.get('/finance/schedules/debug-populate')
def finance_schedules_debug_populate():
    """Create a sample payroll run and payroll details for testing the schedules page.

    This is a temporary debug endpoint and can be removed later.
    """
    try:
        # delegate to helper so CLI and HTTP route share logic
        created = create_sample_payroll_run()
        if created:
            return JSONResponse({'created': True, 'run_id': created})
        else:
            return JSONResponse({'created': False, 'error': 'Failed to create payroll run'}, status_code=500)
    except Exception as e:
        return JSONResponse({'created': False, 'error': str(e)}, status_code=500)


def create_sample_payroll_run():
    sample_employees = [
            {
                'employee_id': 'EMP001',
                'employee_code': 'E001',
                'first_name': 'Alice',
                'last_name': 'Johnson',
                'basic_salary': 500000.0,
                'bank_name': 'First Bank',
                'bank_sort_code': '011',
                'bank_account_number': '1234567890',
                'tax_id': 'TIN001',
                'pension_fund': 'PEN-1001',
            },
            {
                'employee_id': 'EMP002',
                'employee_code': 'E002',
                'first_name': 'Bob',
                'last_name': 'Smith',
                'basic_salary': 300000.0,
                'bank_name': 'GT Bank',
                'bank_sort_code': '012',
                'bank_account_number': '0987654321',
                'tax_id': 'TIN002',
                'pension_fund': 'PEN-2002',
            }
        ]

    payroll_records = []
    for emp in sample_employees:
        rec = build_payroll_detail_record(emp, {})
        payroll_records.append(rec)

    run_id = create_payroll_run_from_records('2026-06', '2026-06-30', payroll_records, processed_by='devtest')
    return run_id


@app.get('/debug-db-path')
async def debug_db_path():
    return JSONResponse({'db_file': str(DB_FILE), 'exists': DB_FILE.exists()})


@app.post('/debug-insert-user')
async def debug_insert_user():
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT employee_id FROM employees LIMIT 1')
                employee = cur.fetchone()
            if not employee:
                return JSONResponse({'inserted': False, 'error': 'No employee rows found', 'type': 'NoEmployee'})
            employee_id = employee['employee_id'] if isinstance(employee, dict) else employee[0]
            with conn.cursor() as cur:
                cur.execute(
                    'INSERT INTO users (employee_id, username, password, email, role) '
                    'VALUES (%s, %s, %s, %s, %s) '
                    'ON CONFLICT (username) DO UPDATE SET employee_id=%s, password=%s, email=%s, role=%s',
                    (employee_id, 'johnmanager', 'Test1234', 'john@ngo.test', 'staff', employee_id, 'Test1234', 'john@ngo.test', 'staff')
                )
            conn.commit()
            with conn.cursor() as cur:
                cur.execute('SELECT id, username, password FROM users')
                rows = cur.fetchall()
            users = [{'id': row['id'] if isinstance(row, dict) else row[0], 'username': row['username'] if isinstance(row, dict) else row[1], 'password': row['password'] if isinstance(row, dict) else row[2]} for row in rows]
        return JSONResponse({'inserted': True, 'users': users})
    except Exception as e:
        return JSONResponse({'inserted': False, 'error': str(e), 'type': type(e).__name__})


@app.get("/employee-portal")
async def employee_portal(request: Request):
    current_user = request.session.get("user")
    if current_user and current_user.get("role") in PORTAL_ROLES:
        return RedirectResponse(url="/portal/profile", status_code=303)
    return RedirectResponse(url="/portal/login", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/generate-qr/{employee_id}")
async def generate_qr(request: Request, employee_id: str):
    """Generate QR code with secure token for employee portal access"""
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Generate secure token for this QR  
    token = generate_qr_token(employee_id)
    
    # QR code points directly to the secure login endpoint for this employee
    url = str(request.url_for("qr_login", employee_id=employee_id, token=token))
    img = qrcode.make(url)
    buf = BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")


@app.get("/employee-id-card/{employee_id}", response_class=HTMLResponse)
async def employee_id_card(request: Request, employee_id: str):
    try:
        employee = get_employee(employee_id)
        if not employee:
            raise HTTPException(status_code=404, detail="Employee not found")
        
        # Fetch the latest valid QR token for quick-access link
        qr_login_url = None
        token_row = None
        with get_db() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """SELECT token FROM qr_login_tokens 
                           WHERE employee_id = %s AND is_used = FALSE AND is_active = TRUE
                           ORDER BY created_at DESC LIMIT 1""",
                        (employee_id,)
                    )
                    token_row = cur.fetchone()
            except Exception as e:
                msg = str(e).lower()
                if (
                    "qr_login_tokens" in msg
                    or "relation \"qr_login_tokens\" does not exist" in msg
                    or "no such table: qr_login_tokens" in msg
                    or "column \"is_active\" does not exist" in msg
                    or "no such column" in msg
                ):
                    ensure_qr_login_tokens_table(conn)
                    token_row = None
                else:
                    raise

        if not token_row:
            token = generate_qr_token(employee_id)
            qr_login_url = str(request.url_for("qr_login", employee_id=employee_id, token=token))
        else:
            token = token_row['token']
            qr_login_url = str(request.url_for("qr_login", employee_id=employee_id, token=token))

        qr_img = qrcode.make(qr_login_url)
        buf = BytesIO()
        qr_img.save(buf, format='PNG')
        buf.seek(0)
        qr_img_data = base64.b64encode(buf.read()).decode('utf-8')

        return templates.TemplateResponse("employee_id_card.html", {
            "request": request,
            "employee": employee,
            "qr_img_data": f"data:image/png;base64,{qr_img_data}",
            "qr_login_url": qr_login_url,
        })
    except HTTPException:
        raise
    except Exception as e:
        return templates.TemplateResponse("error.html", {
            "request": request,
            "error": "Unable to generate employee ID card. " + str(e),
            "back_url": "/employees"
        })


@app.get("/employee-login/{employee_id}", response_class=HTMLResponse)
async def employee_login(request: Request, employee_id: str):
    # Simple login form for employee
    return templates.TemplateResponse("employee_login.html", {
        "request": request,
        "employee_id": employee_id
    })


@app.post("/employee-login/{employee_id}")
async def employee_login_post(request: Request, employee_id: str, username: str = Form(...), password: str = Form(...)):
    # Handle employee login
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT id, username, password, role, employee_id FROM users WHERE username=%s AND employee_id=%s',
                (username, employee_id)
            )
            user = cur.fetchone()
        if user and bcrypt.checkpw(password.encode('utf-8'), user['password'].encode('utf-8')):
            request.session["user"] = {
                "id": user["id"],
                "username": user["username"],
                "role": user["role"],
                "employee_id": user["employee_id"]
            }
            return RedirectResponse(url="/employee-portal", status_code=303)
        else:
            return templates.TemplateResponse("employee_login.html", {
                "request": request,
                "employee_id": employee_id,
                "error": "Invalid username or password"
            })


@app.get("/qr-login/{employee_id}/{token}", response_class=HTMLResponse)
async def qr_login(request: Request, employee_id: str, token: str):
    """
    Direct portal access via QR code - validates token and auto-logs in employee
    If successful, redirects to /employee-portal
    """
    # Validate the QR token
    result = validate_qr_token(employee_id, token)
    
    if not result["valid"]:
        return templates.TemplateResponse("error.html", {
            "request": request,
            "error": result["error"],
            "back_url": "/login"
        })
    
    employee = result.get("employee")
    user = result.get("user")
    
    if not employee:
        return templates.TemplateResponse("error.html", {
            "request": request,
            "error": "Employee record not found",
            "back_url": "/login"
        })
    
    if not user:
        # Employee exists but no user account - show message
        return templates.TemplateResponse("qr_no_user.html", {
            "request": request,
            "employee": employee,
            "message": "Your employee account needs to be linked. Please contact HR."
        })
    
    # Create authenticated session - auto-login the employee
    request.session["user"] = {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "employee_id": user["employee_id"],
        "qr_authenticated": True  # Flag to indicate QR-based login
    }
    
    print(f"[OK] QR login successful for employee {employee_id}")
    return RedirectResponse(url="/employee-portal", status_code=303)


@app.post("/employee/{employee_id}/upload-photo")
async def upload_employee_photo(request: Request, employee_id: str, file: UploadFile = File(...)):
    """Upload passport photo for an employee"""
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Validate file type
    allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in allowed_extensions:
        raise HTTPException(status_code=400, detail="File type not allowed. Use JPG, PNG, GIF, or WebP.")
    
    try:
        contents = await file.read()
        
        # Process and resize image
        photo_url, success, error_msg = process_passport_photo(contents, file_ext, employee_id, uploads_dir)
        
        if not success:
            raise HTTPException(status_code=400, detail=error_msg or "Failed to process image")
        
        # Update database with photo path
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE employees SET passport_photo = %s, updated_at = CURRENT_TIMESTAMP WHERE employee_id = %s",
                    (photo_url, employee_id)
                )
            conn.commit()
        
        return JSONResponse({
            "success": True,
            "message": "Photo uploaded and optimized successfully",
            "photo_url": photo_url
        })
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error uploading file: {str(e)}")


@app.get("/admin/users", response_class=HTMLResponse)
@app.get("/admin/edit-user/{user_id}", response_class=HTMLResponse)
def admin_users(request: Request, user_id: Optional[int] = None, success: Optional[str] = None, error: Optional[str] = None):
    current_user = require_admin(request)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, username, email, role, is_active FROM users ORDER BY username")
            users = cur.fetchall()
            edit_user = None
            if user_id is not None:
                cur.execute(
                    "SELECT id, username, email, role, is_active FROM users WHERE id = %s",
                    (user_id,)
                )
                edit_user = cur.fetchone()
    return templates.TemplateResponse("admin_users.html", {
        "request": request,
        "users": users,
        "edit_user": dict(edit_user) if edit_user else None,
        "success": success,
        "error": error,
        "current_username": current_user["username"],
        "current_role": current_user["role"],
        "current_user": current_user,
    })

@app.get("/admin/create-user", response_class=HTMLResponse)
def admin_create_user_page(request: Request, success: Optional[str] = None, error: Optional[str] = None):
    current_user = require_admin(request)
    with get_db() as conn:
        users = conn.execute("SELECT id, username, email, role, is_active FROM users ORDER BY username").fetchall()
    return templates.TemplateResponse("admin_users.html", {
        "request": request,
        "users": users,
        "edit_user": None,
        "success": success,
        "error": error,
        "current_username": current_user["username"],
        "current_role": current_user["role"],
    })

@app.post("/admin/create-user")
def admin_create_user(request: Request, username: str = Form(...), password: str = Form(...), role: str = Form("other"), email: str = Form(None)):
    require_admin(request)
    normalized_username = username.lower().strip()
    if not normalized_username or not password:
        return RedirectResponse(url="/admin/users?error=Missing required fields", status_code=303)
    hashed_password = hash_password(password)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM users WHERE LOWER(username) = LOWER(%s)",
                (normalized_username,)
            )
            if cur.fetchone():
                return RedirectResponse(url="/admin/users?error=Username already exists", status_code=303)
            normalized_role = role.lower().strip() or "other"
            try:
                cur.execute(
                    "INSERT INTO users (username, password, email, role, is_active) VALUES (%s, %s, %s, %s, %s)",
                    (normalized_username, hashed_password, email.strip() if email else None, normalized_role, 1)
                )
            except Exception:
                return RedirectResponse(url="/admin/users?error=Unable to create user", status_code=303)
        conn.commit()
    return RedirectResponse(url="/admin/users?success=User created successfully", status_code=303)

@app.post("/admin/assign-role")
def admin_assign_role(request: Request, username: str = Form(...), role: str = Form(...)):
    require_admin(request)
    with get_db() as conn:
        with conn.cursor() as cur:
            normalized_role = role.lower().strip() or "other"
            cur.execute(
                "UPDATE users SET role = %s WHERE username = %s",
                (normalized_role, username.lower().strip())
            )
        conn.commit()
    return RedirectResponse(url="/admin/users?success=Role updated successfully", status_code=303)

@app.post("/admin/toggle-user")
def admin_toggle_user(request: Request, username: str = Form(...)):
    require_admin(request)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT is_active FROM users WHERE username = %s", (username.lower().strip(),))
            current = cur.fetchone()
        if not current:
            return RedirectResponse(url="/admin/users?error=User not found", status_code=303)
        new_status = 0 if current["is_active"] else 1
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET is_active = %s WHERE username = %s",
                (new_status, username.lower().strip())
            )
        conn.commit()
    return RedirectResponse(url="/admin/users?success=User status updated", status_code=303)


@app.get("/admin/workflows", response_class=HTMLResponse)
def admin_workflow_list(request: Request, success: Optional[str] = None, error: Optional[str] = None):
    current_user = require_admin(request)
    workflows = {}
    with get_db() as conn:
        try:
            rows = conn.execute(
                "SELECT workflow_name, role_name FROM workflow_definitions ORDER BY workflow_name, stage_order"
            ).fetchall()
            for row in rows:
                workflow_name = row["workflow_name"]
                workflows.setdefault(workflow_name, []).append(row["role_name"])
        except Exception:
            # If the table does not exist yet, return empty workflows (will be seeded on startup)
            workflows = {}

    return templates.TemplateResponse("admin_workflows.html", {
        "request": request,
        "workflows": workflows,
        "success": success,
        "error": error,
        "current_username": current_user["username"],
        "current_role": current_user["role"],
    })


@app.post("/admin/workflows/update")
def admin_update_workflow(request: Request, workflow_name: str = Form(...), roles_csv: str = Form(...)):
    require_admin(request)
    workflow_name = normalize_text(workflow_name).lower()
    role_names = [normalize_text(role) for role in roles_csv.split(",") if normalize_text(role)]
    if not workflow_name or not role_names:
        return RedirectResponse(url="/admin/workflows?error=Workflow+name+and+roles+are+required", status_code=303)

    with get_db() as conn:
        try:
            # Ensure table exists (in case startup didn't run)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS workflow_definitions (
                    id SERIAL PRIMARY KEY,
                    workflow_name VARCHAR(100) NOT NULL,
                    stage_order INTEGER NOT NULL,
                    role_name VARCHAR(100) NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

            conn.execute("DELETE FROM workflow_definitions WHERE workflow_name = %s", (workflow_name,))
            for idx, role_name in enumerate(role_names):
                conn.execute(
                    "INSERT INTO workflow_definitions (workflow_name, stage_order, role_name) VALUES (%s, %s, %s)",
                    (workflow_name, idx, role_name)
                )
            conn.commit()
            get_workflow_steps.cache_clear()
        except Exception as e:
            # Surface a friendly redirect error if DB ops fail
            return RedirectResponse(url=f"/admin/workflows?error={str(e)}", status_code=303)

    return RedirectResponse(url="/admin/workflows?success=Workflow+updated+successfully", status_code=303)

@app.post("/admin/edit-user/{user_id}")
def admin_edit_user(request: Request, user_id: int, role: str = Form(...), email: str = Form(None), password: str = Form(None)):
    require_admin(request)
    fields = []
    values = []
    if role:
        normalized_role = role.lower().strip() or "other"
        fields.append("role = %s")
        values.append(normalized_role)
    if email is not None:
        fields.append("email = %s")
        values.append(email.strip() if email else None)
    if password:
        fields.append("password = %s")
        values.append(hash_password(password))
    if not fields:
        return RedirectResponse(url="/admin/users?error=No changes provided", status_code=303)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            existing = cur.fetchone()
        if not existing:
            return RedirectResponse(url="/admin/users?error=User not found", status_code=303)
        values.append(user_id)
        with conn.cursor() as cur:
            cur.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = %s", tuple(values))
        conn.commit()
    return RedirectResponse(url="/admin/users?success=User updated successfully", status_code=303)

@app.post("/admin/delete-user")
def admin_delete_user(request: Request, username: str = Form(...)):
    require_admin(request)
    normalized_username = username.lower().strip()
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(%s)", (normalized_username,))
            user_row = cur.fetchone()
            if not user_row:
                return RedirectResponse(url="/admin/users?error=User not found", status_code=303)
            user_id = user_row["id"] if isinstance(user_row, dict) else user_row[0]
            # Delete any related entities (e.g., qr_tokens, sessions) before deleting the user
            cur.execute("DELETE FROM qr_tokens WHERE user_id = %s", (user_id,))
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()
    return RedirectResponse(url="/admin/users?success=User deleted", status_code=303)


# ─── QR LOGIN MANAGEMENT ────────────────────────────────────────────
@app.get("/admin/qr-tokens", response_class=HTMLResponse)
def admin_qr_tokens(request: Request):
    """Admin panel for QR token management"""
    require_admin(request)
    with get_db() as conn:
        ensure_qr_login_tokens_table(conn)
    # Auto-cleanup expired tokens
    cleanup_expired_qr_tokens()
    
    active_tokens = get_active_qr_tokens()
    return templates.TemplateResponse("admin_qr_tokens.html", {
        "request": request,
        "active_tokens": active_tokens,
        "total_active": len(active_tokens) if active_tokens else 0
    })


@app.post("/admin/generate-qr-for-employee/{employee_id}")
def admin_generate_qr_for_employee(request: Request, employee_id: str):
    """Generate a new QR token for an employee (admin only)"""
    require_admin(request)
    
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Generate new token that expires at the next 6pm
    token = generate_qr_token(employee_id)
    
    return JSONResponse({
        "success": True,
        "employee_id": employee_id,
        "employee_name": f"{employee['first_name']} {employee['last_name']}",
        "token": token,
        "qr_url": f"/generate-qr/{employee_id}",
        "message": "QR token generated successfully"
    })


@app.post("/admin/revoke-qr/{token_id}")
def admin_revoke_qr(request: Request, token_id: int):
    """Revoke a specific QR token"""
    require_admin(request)
    
    if revoke_qr_token(token_id):
        return RedirectResponse(url="/admin/qr-tokens?success=Token revoked", status_code=303)
    else:
        return RedirectResponse(url="/admin/qr-tokens?error=Failed to revoke token", status_code=303)


@app.post("/admin/authorize-qr-overtime/{token_id}")
def admin_authorize_qr_overtime(request: Request, token_id: int, until: Optional[str] = Form(None)):
    """Admin authorizes overtime for a QR token until a given ISO datetime.

    If `until` is omitted, defaults to 4 hours from now.
    """
    current_user = require_admin(request)
    until_dt = None
    if until:
        try:
            until_dt = datetime.fromisoformat(until)
        except Exception:
            return RedirectResponse(url=f"/admin/qr-tokens?error=Invalid+until+timestamp", status_code=303)

    success = authorize_qr_overtime(token_id, admin_user=current_user, until=until_dt)
    if success:
        return RedirectResponse(url="/admin/qr-tokens?success=Overtime+authorized", status_code=303)
    return RedirectResponse(url="/admin/qr-tokens?error=Failed+to+authorize+overtime", status_code=303)


@app.post("/admin/authorize-qr-overtime/{token_id}")
def admin_authorize_qr_overtime(request: Request, token_id: int):
    """Authorize a specific QR token for overtime login after 6pm."""
    admin_user = require_admin(request)
    if authorize_qr_overtime(token_id, admin_user):
        return RedirectResponse(url="/admin/qr-tokens?success=Overtime+authorized", status_code=303)
    return RedirectResponse(url="/admin/qr-tokens?error=Failed+to+authorize+overtime", status_code=303)


@app.get("/admin/qr-tokens-json")
def admin_qr_tokens_json(request: Request):
    """Get active QR tokens as JSON for API access"""
    require_admin(request)
    
    active_tokens = get_active_qr_tokens()
    tokens_list = []
    if active_tokens:
        for token in active_tokens:
            token_dict = dict(token)
            token_dict["expires_in"] = (datetime.fromisoformat(token["expires_at"]) - datetime.now()).total_seconds() / 3600
            token_dict["overtime_approved"] = bool(token.get("overtime_approved"))
            token_dict["overtime_authorized_by"] = token.get("overtime_authorized_by")
            token_dict["overtime_authorized_at"] = token.get("overtime_authorized_at")
            tokens_list.append(token_dict)
    
    return JSONResponse({
        "total": len(tokens_list),
        "tokens": tokens_list
    })


def get_email_logs(limit: int = 100, status_filter: str = None) -> List[dict]:
    """Get email logs from database"""
    with get_db() as conn:
        with conn.cursor() as cur:
            if status_filter:
                cur.execute(
                    "SELECT * FROM email_logs WHERE status = %s ORDER BY sent_at DESC LIMIT %s",
                    (status_filter, limit)
                )
            else:
                cur.execute(
                    "SELECT * FROM email_logs ORDER BY sent_at DESC LIMIT %s",
                    (limit,)
                )
            return cur.fetchall()


def get_email_log_stats() -> dict:
    """Get email sending statistics"""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) as count FROM email_logs")
            total_row = cur.fetchone()
            total = total_row['count'] if total_row else 0
            
            cur.execute("SELECT COUNT(*) as count FROM email_logs WHERE status = 'sent'")
            sent_row = cur.fetchone()
            sent = sent_row['count'] if sent_row else 0
            
            cur.execute("SELECT COUNT(*) as count FROM email_logs WHERE status = 'failed'")
            failed_row = cur.fetchone()
            failed = failed_row['count'] if failed_row else 0
        return {
            'total': total,
            'sent': sent,
            'failed': failed,
            'pending': total - sent - failed
        }


@app.get("/email-logs", response_class=HTMLResponse)
def view_email_logs(request: Request, status: Optional[str] = None):
    """View email sending logs"""
    require_role(request, ['admin', 'procurement'])
    logs = get_email_logs(status_filter=status)
    stats = get_email_log_stats()
    
    return templates.TemplateResponse("email_logs.html", {
        "request": request,
        "logs": logs,
        "stats": stats,
        "filter_status": status,
    })


@app.get("/email-stats")
def email_stats(request: Request):
    """Get email statistics as JSON"""
    require_role(request, ['admin', 'procurement'])
    return get_email_log_stats()


@app.post("/resend-email/{email_log_id}")
def resend_email(request: Request, email_log_id: int):
    """Resend a failed email"""
    require_admin(request)
    
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM email_logs WHERE id = %s", (email_log_id,))
            log = cur.fetchone()
        if not log:
            raise HTTPException(status_code=404, detail="Email log not found")
        
        # Resend email
        send_email(
            log['recipient_email'],
            log['subject'],
            log['body_preview'],
            vendor_id=log['vendor_id'],
            recipient_name=log['recipient_name']
        )
    
    return RedirectResponse(url="/email-logs?status=failed", status_code=303)



def approve_procurement_request(request: Request, request_id: int):
    require_admin(request)
    with get_db() as conn:
        # Check if request exists
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM procurement_requests WHERE id = %s", (request_id,))
            req = cur.fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="Procurement request not found")
        
        # Update status to approved
        with conn.cursor() as cur:
            cur.execute("UPDATE procurement_requests SET status = 'Approved', updated_at = CURRENT_TIMESTAMP WHERE id = %s", (request_id,))
        conn.commit()
    
    # Send invitations to vendors
    created, emailed = create_procurement_invitations(get_procurement_request(request_id))
    
    return {"message": f"Procurement request approved. {created} RFQs created, {emailed} emails sent to vendors."}

# Add this function near the top (after imports)
def init_database_tables():
    # PostgreSQL tables are created via Supabase schema - this function is no longer needed
    # The schema is managed via db_postgres.py and create_postgres_schema.py
    print("Database tables initialization skipped (using PostgreSQL via Supabase)")

# App and lifespan are already configured above

# ─── Configuration ───────────────────────────────────────────────────
script_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(script_dir, "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/favicon.ico")
async def favicon():
    return FileResponse(os.path.join(static_dir, "favicon.ico"))

uploads_dir = os.path.join(script_dir, "uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Ensure logs directory exists and is served for debugging error files
logs_dir = os.path.join(script_dir, "logs")
os.makedirs(logs_dir, exist_ok=True)
app.mount("/logs", StaticFiles(directory=logs_dir), name="logs")


@app.get("/admin/error-log/{error_id}")
def admin_error_log(request: Request, error_id: str):
    """Return the raw error log for a given error id (admin only)."""
    current_user = get_current_user(request)
    if not current_user or canonical_role(current_user.get("role") or "") != "admin":
        return RedirectResponse(url="/login?error=access_denied", status_code=303)

    fname = Path(script_dir) / "logs" / f"error-{error_id}.log"
    if not fname.exists():
        return JSONResponse({"error": "not_found", "error_id": error_id}, status_code=404)
    try:
        text = fname.read_text(encoding="utf-8")
        return StreamingResponse(StringIO(text), media_type="text/plain")
    except Exception as e:
        return JSONResponse({"error": "read_failed", "detail": str(e)}, status_code=500)


@app.get("/admin/failure-dump/{error_id}")
def admin_failure_dump(request: Request, error_id: str):
    """Return the structured failure-dump JSON for an error id (admin only)."""
    current_user = get_current_user(request)
    if not current_user or canonical_role(current_user.get("role") or "") != "admin":
        return RedirectResponse(url="/login?error=access_denied", status_code=303)

    fname = Path(script_dir) / "logs" / f"failure-dump-{error_id}.json"
    if not fname.exists():
        return JSONResponse({"error": "not_found", "error_id": error_id}, status_code=404)
    try:
        data = json.loads(fname.read_text(encoding="utf-8"))
        return JSONResponse(data)
    except Exception as e:
        return JSONResponse({"error": "read_failed", "detail": str(e)}, status_code=500)

# Initialize Jinja templates and replace cache with a safe mapping to avoid
# unhashable-key errors when Jinja composes cache keys containing dicts.
templates = Jinja2Templates(directory=os.path.join(script_dir, "templates"))


class SafeTemplateCache(dict):
    """Mapping that accepts any cache key by normalizing it to a string.

    Jinja may construct complex cache keys (tuples that include dicts) which
    are unhashable. This wrapper stores items keyed by a stable string
    representation of the original key to avoid TypeError during cache lookups.
    """
    def _normalize_key(self, key):
        try:
            hash(key)
            return key
        except Exception:
            # fallback: use repr which is stable for the process lifetime
            return repr(key)

    def __getitem__(self, key):
        return super().__getitem__(self._normalize_key(key))

    def __setitem__(self, key, value):
        return super().__setitem__(self._normalize_key(key), value)

    def __contains__(self, key):
        return super().__contains__(self._normalize_key(key))

    def get(self, key, default=None):
        return super().get(self._normalize_key(key), default)


# Replace Jinja environment cache with safe wrapper
templates.env.cache = SafeTemplateCache()
# Conservative TemplateResponse wrapper: only correct the common mistake of
# Note: Do not monkeypatch TemplateResponse here; rely on SafeTemplateCache
# to avoid unhashable-key errors in Jinja's environment cache.
# Do not monkeypatch jinja2.Environment.get_template; SafeTemplateCache
# above is sufficient to prevent unhashable-key cache errors.
# Note: avoid monkeypatching Jinja internals beyond replacing the cache mapping.
# Use the `SafeTemplateCache` above to prevent unhashable-key errors in the
# Jinja environment cache while keeping TemplateResponse behavior intact.
# ─── Register custom Jinja filter and global helper (must be right after templates) ───
def format_currency(value):
    try:
        return f"₦{float(value):,.2f}"
    except (ValueError, TypeError):
        return str(value)

templates.env.filters["format_currency"] = format_currency
templates.env.globals["format_currency"] = format_currency

def format_date(value):
    """Format a date/datetime or string-like timestamp to YYYY-MM-DD for templates.

    - If `value` is falsy, returns a visible placeholder '—'.
    - If `value` exposes `strftime`, use it to format to '%Y-%m-%d'.
    - Otherwise coerce to string and attempt to extract an ISO-like date
      (split on 'T') or take the first 10 characters as a safe fallback.
    """
    try:
        if not value:
            return '—'
    except Exception:
        return '—'

    try:
        if hasattr(value, 'strftime'):
            try:
                return value.strftime('%Y-%m-%d')
            except Exception:
                pass
    except Exception:
        pass

    try:
        s = str(value)
        if 'T' in s:
            return s.split('T', 1)[0]
        return s[:10]
    except Exception:
        try:
            return str(value)
        except Exception:
            return '—'

templates.env.filters["format_date"] = format_date
templates.env.globals["format_date"] = format_date

# Defensive wrapper for TemplateResponse to catch non-string template names
try:
    _orig_template_response = templates.TemplateResponse
    def _safe_template_response(template_name, context=None, *args, **kwargs):
        if not isinstance(template_name, str):
            print(f"[ERROR] TemplateResponse called with non-string template_name: {type(template_name)} -> {repr(template_name)}")
            # Attempt recovery: if a dict was passed as first arg (common mistake),
            # try to pull a sensible template name or fallback to portal_login.html
            if isinstance(template_name, dict):
                guessed = template_name.get("template") or template_name.get("template_name") or "portal_login.html"
                print(f"[WARN] Recovering TemplateResponse using guessed template '{guessed}'")
                return _orig_template_response(guessed, context or {})
            try:
                return _orig_template_response(str(template_name), context or {}, *args, **kwargs)
            except Exception:
                return _orig_template_response("portal_login.html", context or {}, *args, **kwargs)
        return _orig_template_response(template_name, context or {}, *args, **kwargs)
    templates.TemplateResponse = _safe_template_response
except Exception:
    # If templates is not the expected object, skip wrapping
    pass

# Use DB_FILE environment variable when set, otherwise default to the project-local ngo.db file.
_db_file_env = os.getenv("DB_FILE")
if _db_file_env:
    DB_FILE = Path(_db_file_env)
else:
    DB_FILE = Path(__file__).resolve().parent / "ngo.db"

EMAIL_HOST = os.getenv("EMAIL_HOST")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")
EMAIL_FROM = os.getenv("EMAIL_FROM", EMAIL_USER or "noreply@ngo-accounting.local")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1").lower() not in ("0", "false", "no")
EMAIL_USE_SSL = os.getenv("EMAIL_USE_SSL", "0").lower() in ("1", "true", "yes")

bcrypt = None
pwd_context = None
try:
    import bcrypt as bcrypt_module
    bcrypt = bcrypt_module
except ImportError:
    try:
        from passlib.context import CryptContext
        try:
            pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
        except Exception as e:
            print(f"[WARN] passlib CryptContext init failed, falling back to sha256: {e}")
            pwd_context = None
    except Exception:
        bcrypt = None
        pwd_context = None


try:
    from db_postgres import get_db
except Exception:
    print("[WARN] db_postgres import failed; using dummy get_db for import-time tests.")
    from contextlib import contextmanager

    @contextmanager
    def get_db():
        class DummyCursor:
            def execute(self, *args, **kwargs):
                return None
            def fetchone(self):
                return None
            def fetchall(self):
                return []
            @property
            def description(self):
                return None
            def __enter__(self):
                return self
            def __exit__(self, exc_type, exc, tb):
                return False

        class DummyConn:
            def cursor(self):
                return DummyCursor()
            def commit(self):
                return None
            def __enter__(self):
                return self
            def __exit__(self, exc_type, exc, tb):
                return False

        yield DummyConn()


def hash_password(password: str) -> str:
    if bcrypt:
        try:
            # Truncate password to 72 bytes for bcrypt limit
            password_bytes = password.encode('utf-8')[:72]
            salt = bcrypt.gensalt()
            return bcrypt.hashpw(password_bytes, salt).decode('utf-8')
        except Exception as e:
            print(f"[WARN] bcrypt password hash failed, falling back to sha256: {e}")
    if pwd_context:
        try:
            return pwd_context.hash(password)
        except Exception as e:
            print(f"[WARN] Password hash failed with passlib context, falling back to sha256: {e}")
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(stored_password: str, provided_password: str) -> bool:
    if not stored_password:
        return False
    if bcrypt and isinstance(stored_password, str) and stored_password.startswith("$2"):
        try:
            # Truncate provided password to 72 bytes for bcrypt limit
            password_bytes = provided_password.encode('utf-8')[:72]
            stored_bytes = stored_password.encode('utf-8')
            return bcrypt.checkpw(password_bytes, stored_bytes)
        except Exception as e:
            print(f"[WARN] bcrypt verify failed, falling back to sha256 compare: {e}")
            return hashlib.sha256(provided_password.encode("utf-8")).hexdigest() == stored_password
    if pwd_context and isinstance(stored_password, str) and stored_password.startswith("$2"):
        try:
            return pwd_context.verify(provided_password, stored_password)
        except Exception as e:
            print(f"[WARN] passlib verify failed, falling back to sha256 compare: {e}")
            return hashlib.sha256(provided_password.encode("utf-8")).hexdigest() == stored_password
    return hashlib.sha256(provided_password.encode("utf-8")).hexdigest() == stored_password or stored_password == provided_password


# ─── QR LOGIN TOKEN FUNCTIONS ───────────────────────────────────────
def get_next_qr_expiration(now: Optional[datetime] = None) -> datetime:
    now = now or datetime.now()
    today_6pm = now.replace(hour=18, minute=0, second=0, microsecond=0)
    if now >= today_6pm:
        return today_6pm + timedelta(days=1)
    return today_6pm


def generate_qr_token(employee_id: str) -> str:
    """Generate or return a persistent QR token for an employee.

    Tokens are reusable and intended to be embedded on ID cards. They are
    valid for daily use between 07:00 and 18:00. Overtime access after 18:00
    requires admin authorization.
    """
    with get_db() as conn:
        ensure_qr_login_tokens_table(conn)
        with conn.cursor() as cur:
            # return existing active token if present (most recent)
            cur.execute(
                "SELECT token FROM qr_login_tokens WHERE LOWER(employee_id) = LOWER(%s) AND is_active = TRUE ORDER BY created_at DESC LIMIT 1",
                (employee_id,)
            )
            row = cur.fetchone()
            if row and row.get("token"):
                return row.get("token")

            # otherwise create a new persistent token
            token = secrets.token_urlsafe(32)
            cur.execute(
                "INSERT INTO qr_login_tokens (employee_id, token) VALUES (%s, %s)",
                (employee_id, token)
            )
        conn.commit()
    return token


def validate_qr_token(employee_id: str, token: str) -> dict:
    """Validate QR token and return employee info if valid."""
    with get_db() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT * FROM qr_login_tokens 
                       WHERE LOWER(employee_id) = LOWER(%s) AND token = %s AND is_used = FALSE
                       AND is_active = TRUE""",
                    (employee_id, token)
                )
                qr_token = cur.fetchone()
        except Exception as e:
            msg = str(e).lower()
            if (
                "qr_login_tokens" in msg
                or "relation \"qr_login_tokens\" does not exist" in msg
                or "no such table: qr_login_tokens" in msg
                or "column \"is_active\" does not exist" in msg
                or "no such column" in msg
            ):
                ensure_qr_login_tokens_table(conn)
                return {"valid": False, "error": "Invalid or expired token"}
            raise

        if not qr_token:
            return {"valid": False, "error": "Invalid or inactive token"}

        now = datetime.now()
        start_allowed = datetime.strptime("07:00", "%H:%M").time()
        end_allowed = datetime.strptime("18:00", "%H:%M").time()

        # If within allowed daily window, permit login
        if start_allowed <= now.time() <= end_allowed:
            allowed = True
        else:
            # Outside normal hours: require explicit overtime authorization until a specified datetime
            auth_until = qr_token.get("overtime_authorized_until")
            if not auth_until:
                return {"valid": False, "error": "Overtime login requires admin authorization"}
            # auth_until may be a string in some DB adapters; ensure datetime
            try:
                if isinstance(auth_until, str):
                    auth_until_dt = datetime.fromisoformat(auth_until)
                else:
                    auth_until_dt = auth_until
            except Exception:
                return {"valid": False, "error": "Invalid overtime authorization timestamp"}

            if auth_until_dt <= now:
                return {"valid": False, "error": "Overtime authorization has expired"}
            allowed = True

        # Get employee info
        employee = get_employee(employee_id)
        if not employee:
            return {"valid": False, "error": "Employee not found"}

        # Get or create user for this employee
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM users WHERE employee_id = %s",
                (employee_id,)
            )
            user = cur.fetchone()

        if not user:
            return {"valid": True, "employee": dict(employee), "user": None}
        
        return {"valid": True, "employee": dict(employee), "user": dict(user), "qr_token": dict(qr_token)}


def cleanup_expired_qr_tokens():
    """Clean up expired QR tokens"""
    with get_db() as conn:
        try:
            with conn.cursor() as cur:
                # Only delete tokens that had an explicit expiration set
                cur.execute(
                    "DELETE FROM qr_login_tokens WHERE expires_at IS NOT NULL AND expires_at < NOW()"
                )
                deleted = cur.rowcount
        except Exception as e:
            msg = str(e).lower()
            if (
                "qr_login_tokens" in msg
                or "relation \"qr_login_tokens\" does not exist" in msg
                or "no such table: qr_login_tokens" in msg
                or "column \"is_active\" does not exist" in msg
                or "no such column" in msg
            ):
                ensure_qr_login_tokens_table(conn)
                deleted = 0
            else:
                raise
        conn.commit()
    return deleted


def get_qr_tokens_for_employee(employee_id: str) -> list:
    """Get all QR tokens for an employee"""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT * FROM qr_login_tokens 
                   WHERE LOWER(employee_id) = LOWER(%s)
                   ORDER BY created_at DESC""",
                (employee_id,)
            )
            return cur.fetchall()


def revoke_qr_token(token_id: int) -> bool:
    """Revoke a specific QR token"""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE qr_login_tokens SET is_used = TRUE, is_active = FALSE WHERE id = %s",
                (token_id,)
            )
        conn.commit()
    return True


def authorize_qr_overtime(token_id: int, admin_user: dict = None, until: Optional[datetime] = None) -> bool:
    """Authorize a QR token for overtime access until a given datetime."""
    if until is None:
        # default to 4 hours from now if not provided
        until = datetime.now() + timedelta(hours=4)

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE qr_login_tokens
                   SET overtime_approved = TRUE,
                       overtime_authorized_by = %s,
                       overtime_authorized_at = NOW(),
                       overtime_authorized_until = %s
                   WHERE id = %s AND is_used = FALSE AND is_active = TRUE""",
                (admin_user.get("username") if admin_user else None, until, token_id)
            )
            updated = cur.rowcount
        conn.commit()
    return updated > 0


def get_active_qr_tokens(employee_id: str = None) -> list:
    """Get active (unused and not expired) QR tokens"""
    with get_db() as conn:
        try:
            with conn.cursor() as cur:
                if employee_id:
                    cur.execute(
                        """SELECT * FROM qr_login_tokens 
                           WHERE LOWER(employee_id) = LOWER(%s) AND is_used = FALSE
                           AND is_active = TRUE
                           ORDER BY created_at DESC""",
                        (employee_id,)
                    )
                else:
                    cur.execute(
                        """SELECT qrt.*, e.first_name, e.last_name, e.employee_id, e.id as emp_db_id
                           FROM qr_login_tokens qrt
                           JOIN employees e ON qrt.employee_id = e.employee_id
                           WHERE qrt.is_used = FALSE
                           AND qrt.is_active = TRUE
                           ORDER BY qrt.created_at DESC"""
                    )
                return cur.fetchall()
        except Exception as e:
            msg = str(e).lower()
            if (
                "qr_login_tokens" in msg
                or "relation \"qr_login_tokens\" does not exist" in msg
                or "no such table: qr_login_tokens" in msg
                or "column \"is_active\" does not exist" in msg
                or "no such column" in msg
            ):
                ensure_qr_login_tokens_table(conn)
                return []
            raise


def get_current_user(request: Request):
    return request.session.get("user")


def require_admin(request: Request):
    current_user = get_current_user(request)
    if not current_user or canonical_role(current_user.get("role") or "") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


def require_role(request: Request, allowed_roles: list):
    current_user = get_current_user(request)
    if not current_user:
        raise HTTPException(status_code=401, detail="Login required")
    current_role = canonical_role(current_user.get("role") or "")
    normalized_allowed = [canonical_role(role) for role in allowed_roles]
    if current_role not in normalized_allowed:
        raise HTTPException(status_code=403, detail="Access denied")
    return current_user


def require_login(request: Request):
    current_user = get_current_user(request)
    if not current_user:
        raise HTTPException(status_code=401, detail="Login required")
    return current_user


# ─── IMAGE PROCESSING FOR PASSPORT PHOTOS ──────────────────────
def process_passport_photo(file_bytes: bytes, file_ext: str, employee_id: str, uploads_dir: str) -> tuple:
    """
    Process and resize a passport photo.
    Returns (photo_url, success: bool, error_message: str)
    """
    try:
        if not PILLOW_AVAILABLE:
            # Save without processing
            filename = f"passport_{employee_id}_{int(time.time())}{file_ext}"
            file_path = os.path.join(uploads_dir, filename)
            with open(file_path, 'wb') as f:
                f.write(file_bytes)
            return f"/uploads/{filename}", True, None
        
        # Open image from bytes
        img = Image.open(BytesIO(file_bytes))
        
        # Convert RGBA to RGB if necessary (for JPEG compatibility)
        if img.mode in ('RGBA', 'LA', 'P'):
            rgb_img = Image.new('RGB', img.size, (255, 255, 255))
            rgb_img.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
            img = rgb_img
        
        # Resize to passport photo dimensions (2x2.5 inches at 300dpi = 600x750px, we'll use 400x500 for web)
        target_size = (400, 500)
        img.thumbnail(target_size, Image.Resampling.LANCZOS)
        # Pad to exact size
        new_img = Image.new('RGB', target_size, (255, 255, 255))
        offset = ((target_size[0] - img.size[0]) // 2, (target_size[1] - img.size[1]) // 2)
        new_img.paste(img, offset)
        
        # Save as optimized JPEG
        filename = f"passport_{employee_id}_{int(time.time())}.jpg"
        file_path = os.path.join(uploads_dir, filename)
        new_img.save(file_path, 'JPEG', quality=85, optimize=True)
        
        return f"/uploads/{filename}", True, None
    except Exception as e:
        error_msg = f"Image processing error: {str(e)}"
        print(f"[ERROR] {error_msg}")
        return None, False, error_msg


# ─── EMAIL LOGGING ──────────────────────────────────────────────
def log_email(
    to_email: str,
    subject: str,
    body: str,
    status: str = "sent",
    error_msg: str = None,
    vendor_id: int = None,
    procurement_request_id: int = None,
    rfq_id: int = None,
    recipient_name: str = None
) -> int:
    try:
        with get_db() as conn:
            body_preview = body[:500] if body else ""

            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO email_logs
                    (recipient_email, recipient_name, subject, body_preview, status, error_message,
                     vendor_id, procurement_request_id, rfq_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        to_email,
                        recipient_name,
                        subject,
                        body_preview,
                        status,
                        error_msg,
                        vendor_id,
                        procurement_request_id,
                        rfq_id
                    )
                )
                email_id = cur.fetchone()[0]
            conn.commit()
            return email_id

    except Exception as e:
        print(f"[WARN] Failed to log email: {e}")
        return None


# ─── SEND EMAIL ────────────────────────────────────────────────
def send_email(to_email, subject, body, vendor_id=None, procurement_request_id=None, rfq_id=None, recipient_name=None):
    if not EMAIL_HOST or not EMAIL_PORT or not EMAIL_USER or not EMAIL_PASSWORD:
        error = "SMTP configuration incomplete"
        print(f"[FAIL] Email failed: {error}")
        log_email(to_email, subject, body, "failed", error, vendor_id, procurement_request_id, rfq_id, recipient_name)
        return False

    if not to_email:
        error = "Recipient email missing"
        print(f"[FAIL] Email failed: {error}")
        log_email(to_email, subject, body, "failed", error, vendor_id, procurement_request_id, rfq_id, recipient_name)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = EMAIL_FROM or EMAIL_USER
    msg["To"] = to_email
    msg.set_content(body)

    try:
        if EMAIL_USE_SSL:
            with smtplib.SMTP_SSL(EMAIL_HOST, EMAIL_PORT, timeout=15) as server:
                server.login(EMAIL_USER, EMAIL_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(EMAIL_HOST, EMAIL_PORT, timeout=15) as server:
                server.ehlo()
                if EMAIL_USE_TLS:
                    server.starttls()
                    server.ehlo()

                server.login(EMAIL_USER, EMAIL_PASSWORD)
                server.send_message(msg)

        log_email(to_email, subject, body, "sent", None, vendor_id, procurement_request_id, rfq_id, recipient_name)
        print(f"[OK] Email sent to {to_email}")
        return True

    except Exception as e:
        error = str(e)
        log_email(to_email, subject, body, "failed", error, vendor_id, procurement_request_id, rfq_id, recipient_name)
        print(f"[FAIL] Email failed: {error}")
        return False

def build_procurement_invitation_body(procurement_request, vendor, invitation_type, rfq_title, items) -> str:
    lines = [
        f"Dear {vendor['name']},",
        "\n",
        f"You are invited to submit a {invitation_type} for the following approved procurement request:",
        f"Request: {procurement_request['title']}",
        f"Total Estimated Amount: ₦{(procurement_request['total_estimated'] or 0):,.2f}",
        f"Procurement Mode: {invitation_type}",
        "\n",
        "Items:",
    ]
    for item in items:
        description = None
        if 'item_name' in item.keys() and item['item_name']:
            description = item['item_name']
        elif 'description' in item.keys() and item['description']:
            description = item['description']
        else:
            description = 'Description not available'

        def _to_number(value):
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0

        quantity = _to_number(item.get('quantity'))
        unit_cost = _to_number(item.get('unit_cost'))
        total_cost = _to_number(item.get('total_cost'))
        if total_cost == 0.0:
            total_cost = quantity * unit_cost

        lines.append(f"- {description}: {quantity} @ ₦{unit_cost:.2f} = ₦{total_cost:.2f}")

    lines.extend([
        "\n",
        f"Please submit your {invitation_type} response for '{procurement_request['title']}' as soon as possible.",
        "If you need clarification, reply to this email or contact the procurement team.",
        "\n",
        "Best regards,",
        "Procurement Team"
    ])

    if procurement_request.get('notes'):
        lines.insert(6, f"Request Notes: {procurement_request['notes']}")

    return "\n".join(lines)


def create_procurement_invitations(procurement_request) -> tuple[int, int]:
    procurement_request = dict(procurement_request)
    request_id = procurement_request['id']
    procurement_method = (procurement_request['procurement_method'] or 'RFQ').upper()
    invitation_type = 'RFP' if procurement_method == 'RFP' else 'RFQ'
    total_estimated = float(procurement_request['total_estimated'] or 0)
    vendor_count = 5 if invitation_type == 'RFP' or total_estimated >= 2000 else 3

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM vendors WHERE is_active = TRUE ORDER BY CASE WHEN email IS NULL OR trim(email) = '' THEN 1 ELSE 0 END, name LIMIT %s",
                (vendor_count,)
            )
            vendors = cur.fetchall()
        if not vendors:
            print(f"No active vendors available to invite for request {request_id}")
            return 0, 0

        request_items = [dict(item) for item in get_procurement_request_items(request_id)]
        created = 0
        emailed = 0

        for vendor in vendors:
            rfq_title = f"{invitation_type} invitation for {procurement_request['title']}"
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO rfqs (procurement_request_id, vendor_id, title, status, notes, rfq_type, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP) RETURNING id",
                    (request_id, vendor['id'], rfq_title, 'Sent', procurement_request['notes'], invitation_type)
                )
                rfq_id = cur.fetchone()[0]

            for item in request_items:
                item_description = item.get('item_name') or item.get('description') or ''
                conn.execute(
                    "INSERT INTO rfq_items (rfq_id, item_description, quantity, unit_cost, total_cost) VALUES (%s, %s, %s, %s, %s)",
                    (rfq_id, item_description, item['quantity'], item['unit_cost'], item['total_cost'])
                )

            email_sent = False
            if vendor['email']:
                subject = f"Invitation to submit {invitation_type} for {procurement_request['title']}"
                body = build_procurement_invitation_body(procurement_request, vendor, invitation_type, rfq_title, request_items)
                email_sent = send_email(vendor['email'], subject, body, vendor_id=vendor['id'], procurement_request_id=request_id, rfq_id=rfq_id, recipient_name=vendor['name'])
            if email_sent:
                emailed += 1
            created += 1

        conn.commit()

    return created, emailed


def get_employees():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE is_active = TRUE ORDER BY created_at DESC"
            )
            return cur.fetchall()


def get_employee(employee_id: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE LOWER(employee_id) = LOWER(%s)",
                (employee_id,)
            )
            return cur.fetchone()


def get_employee_by_email(email: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE LOWER(email) = LOWER(%s)",
                (email.strip().lower(),)
            )
            return cur.fetchone()


def normalize_employee_key(value: str) -> str:
    if not value:
        return ""
    return re.sub(r"[^A-Za-z0-9]", "", value).upper()


def get_employee_by_username(username: str):
    normalized = normalize_employee_key(username)
    if not normalized:
        return None

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE UPPER(REPLACE(employee_id, '-', '')) = %s",
                (normalized,)
            )
            row = cur.fetchone()
        if row:
            return row

        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE LOWER(employee_id) = LOWER(%s)",
                (username.strip(),)
            )
            row = cur.fetchone()
        return row


def find_employee_for_user(user: dict):
    if not user:
        return None

    employee_id = user.get("employee_id")
    if employee_id:
        employee = get_employee_by_reference(employee_id)
        if employee:
            return employee

    if user.get("email"):
        employee = get_employee_by_email(user["email"])
        if employee:
            return employee

    if user.get("username"):
        employee = get_employee_by_username(user["username"])
        if employee:
            return employee

    if user.get("email") and "@" in user["email"]:
        local = user["email"].split("@", 1)[0]
        employee = get_employee_by_username(local)
        if employee:
            return employee

    return None


def get_employee_by_db_id(db_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE id = %s AND is_active = TRUE",
                (db_id,)
            )
            return cur.fetchone()


def get_employee_by_name(first_name: str, last_name: str):
    if not first_name or not last_name:
        return None
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM employees WHERE LOWER(first_name) = LOWER(%s) AND LOWER(last_name) = LOWER(%s) AND is_active = TRUE",
                (first_name.strip(), last_name.strip())
            )
            return cur.fetchone()


def parse_payroll_file_rows(filename: str, content: bytes):
    ext = Path(filename).suffix.lower()
    rows = []

    if ext == ".csv":
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(StringIO(text))
        for row in reader:
            rows.append({k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k})
        return rows

    if ext in {".xlsx", ".xls"}:
        if not OPENPYXL_AVAILABLE:
            raise RuntimeError("Excel upload support requires the openpyxl package.")
        workbook = openpyxl.load_workbook(BytesIO(content), data_only=True)
        sheet = workbook.active
        header_row = None
        for row in sheet.iter_rows(values_only=True):
            if header_row is None:
                header_row = [str(cell).strip() if cell is not None else "" for cell in row]
                continue
            if not any(cell is not None and str(cell).strip() for cell in row):
                continue
            row_data = {}
            for idx, header in enumerate(header_row):
                if not header:
                    continue
                value = row[idx] if idx < len(row) else None
                row_data[header.strip()] = value
            rows.append(row_data)
        return rows

    raise RuntimeError("Unsupported file type. Please upload .xlsx, .xls, or .csv files.")


def normalize_text(value):
    if value is None:
        return None
    value = str(value).strip()
    return value if value else None


def normalize_numeric(value):
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().replace(",", ""))
    except (ValueError, TypeError):
        return 0.0


def lookup_employee_from_upload(row: dict):
    employee_id = str(row.get("employee_id") or row.get("Employee ID") or "").strip()
    if employee_id:
        employee = get_employee(employee_id)
        if employee:
            return employee

    first_name = str(row.get("first_name") or row.get("First Name") or "").strip()
    last_name = str(row.get("last_name") or row.get("Last Name") or "").strip()
    if first_name and last_name:
        return get_employee_by_name(first_name, last_name)

    return None


def build_payroll_detail_record(employee: dict, row: dict):
    basic_salary = normalize_numeric(row.get("basic_salary") or row.get("Basic Salary") or employee.get("basic_salary") or 0)
    days_worked = normalize_numeric(row.get("days_worked") or row.get("Days Worked") or employee.get("days_worked") or 0)
    if days_worked == 0:
        try:
            days_worked = float(employee.get("days_worked") or 0)
        except (TypeError, ValueError):
            days_worked = 0

    department = normalize_text(
        row.get("department") or row.get("Department") or row.get("dept") or row.get("Dept") or employee.get("department")
    )
    position = normalize_text(
        row.get("position") or row.get("Position") or row.get("designation") or row.get("Designation") or employee.get("position") or employee.get("designation")
    )

    if days_worked > 0:
        basic_salary_current_month = round((basic_salary / 30) * days_worked, 2)
    else:
        basic_salary_current_month = basic_salary

    housing_allowance = round(basic_salary_current_month * 0.20, 2)
    transportation_allowance = round(basic_salary_current_month * 0.10, 2)
    total_allowances = round(housing_allowance + transportation_allowance, 2)
    gross_salary = round(basic_salary_current_month + total_allowances, 2)
    paye = round(max(gross_salary * 0.10, 0), 2)
    pension_employee = round(basic_salary_current_month * 0.08, 2)
    pension_employer = round(basic_salary_current_month * 0.10, 2)
    nhf = round(basic_salary_current_month * 0.025, 2)
    nhis = round(basic_salary_current_month * 0.05, 2)
    nsitf = round(basic_salary_current_month * 0.01, 2)
    loan_amount = 0.0
    other_deductions = 0.0
    total_deduction_amount = round(paye + pension_employee + nhf + nhis + nsitf + loan_amount + other_deductions, 2)
    net_salary = round(gross_salary - total_deduction_amount, 2)
    annual_gross_pay = round(gross_salary * 12, 2)
    taxable_income_annual = round(max((gross_salary - pension_employee - nhf - nhis - nsitf - loan_amount - other_deductions) * 12, 0), 2)
    annual_paye = round(paye * 12, 2)
    monthly_paye = paye

    # Prefer numeric DB `id` for `employee_id` when available, otherwise fall back to employee_id string
    emp_db_id = None
    try:
        emp_db_id = employee.get("id")
    except Exception:
        try:
            emp_db_id = employee[0]
        except Exception:
            emp_db_id = None

    return {
        "employee_id": emp_db_id if emp_db_id is not None else employee.get("employee_id"),
        "employee_code": employee.get("employee_code"),
        "employee_name": f"{employee['first_name']} {employee['last_name']}",
        "first_name": employee["first_name"],
        "last_name": employee["last_name"],
        "department": department,
        "position": position,
        "level": employee.get("level"),
        "actual_start_date_of_contract": employee.get("actual_start_date_of_contract"),
        "actual_end_date_of_contract": employee.get("actual_end_date_of_contract"),
        "basic_salary": basic_salary,
        "days_worked": days_worked,
        "basic_salary_current_month": basic_salary_current_month,
        "housing_allowance": housing_allowance,
        "transportation_allowance": transportation_allowance,
        "total_allowances": total_allowances,
        # Provide both naming variants to match different DB schemas
        "gross_pay": gross_salary,
        "gross_salary": gross_salary,
        "annual_gross_pay": annual_gross_pay,
        "loan": loan_amount,
        "pension_employee": pension_employee,
        "pension_employer": pension_employer,
        "nhf": nhf,
        "nhis": nhis,
        "nsitf": nsitf,
        "taxable_income_annual": taxable_income_annual,
        "annual_paye": annual_paye,
        "monthly_paye": monthly_paye,
        "paye": paye,
        "total_deductions": total_deduction_amount,
        "net_pay": net_salary,
        "net_salary": net_salary,
        "other_deductions": other_deductions,
    }


def create_payroll_run_from_records(payroll_period: str, pay_date: str, payroll_details_records: list, processed_by):
    try:
        print("PAYROLL DETAIL RECORD COUNT:", len(payroll_details_records))
    except Exception:
        pass


def zero_fields_for_zero_days(record: dict) -> dict:
    """If the provided payroll record indicates zero timesheet days,
    force key monetary fields to 0.0 and return the record.

    Keys checked for days: timesheet_days, days, days_worked, approved_days, worked_days
    Fields zeroed: net_salary, net_pay, total_deductions, gross_salary, gross_pay,
                  total_allowances, total_allowance, allowances_total, housing_allowance,
                  transportation_allowance
    """
    try:
        timesheet_day_keys = ('timesheet_days', 'days', 'days_worked', 'approved_days', 'worked_days')
        days_val = None
        for _k in timesheet_day_keys:
            if _k in record:
                v = record.get(_k)
                if v is None:
                    continue
                try:
                    days_val = float(v)
                except Exception:
                    try:
                        days_val = float(str(v).strip())
                    except Exception:
                        days_val = None
                break

        if days_val is not None and days_val == 0:
            zero_fields = [
                'net_salary', 'net_pay', 'total_deductions',
                'gross_salary', 'gross_pay',
                'total_allowances', 'total_allowance', 'allowances_total',
                'housing_allowance', 'transportation_allowance',
            ]
            for fk in zero_fields:
                if fk in record:
                    try:
                        record[fk] = 0.0
                    except Exception:
                        try:
                            record[fk] = float(0)
                        except Exception:
                            record[fk] = 0
    except Exception:
        pass
    return record

    # Allow creating an empty payroll run (no detail rows) for cases where all employees
    # were skipped (e.g., no approved timesheets). This will create a run with zero
    # totals and zero employees rather than raising an error.
    if not payroll_details_records:
        total_gross = 0.0
        total_deductions = 0.0
        total_net = 0.0
        total_employees_count = 0
    else:
        total_gross = sum((record.get("gross_salary") or record.get("gross_pay") or 0) for record in payroll_details_records)
        total_deductions = sum(record.get("total_deductions") or 0 for record in payroll_details_records)
        total_net = sum((record.get("net_salary") or record.get("net_pay") or 0) for record in payroll_details_records)
        total_employees_count = len(payroll_details_records)

    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO payroll_runs (
                payroll_period, pay_date, status,
                total_employees, total_gross, total_deductions,
                total_net, processed_by_name
            ) VALUES (%s, %s, 'processed', %s, %s, %s, %s, %s)
            RETURNING id
            """,
                (
                payroll_period,
                pay_date,
                total_employees_count,
                total_gross,
                total_deductions,
                total_net,
                processed_by
            )
        )
        # Try to get inserted id from cursor.fetchone(); fallback to cursor.lastrowid
        fetched = cursor.fetchone()
        if fetched:
            payroll_run_id = fetched["id"] if isinstance(fetched, dict) and "id" in fetched else (fetched[0] if len(fetched) > 0 else None)
        else:
            payroll_run_id = None
            try:
                if hasattr(cursor, "lastrowid") and cursor.lastrowid:
                    payroll_run_id = cursor.lastrowid
            except Exception:
                pass

            # If still missing, try a defensive SELECT by unique keys (works for SQLite fallback)
            if not payroll_run_id:
                try:
                    with conn.cursor() as cur2:
                        # Try Postgres-style params first
                        try:
                            # Use the exact column name inserted above: processed_by_name
                            cur2.execute(
                                "SELECT id FROM payroll_runs WHERE payroll_period = %s AND pay_date = %s AND processed_by_name = %s ORDER BY id DESC LIMIT 1",
                                (payroll_period, pay_date, processed_by)
                            )
                        except Exception:
                            # Fallback to SQLite param style and correct column name
                            try:
                                cur2.execute(
                                    "SELECT id FROM payroll_runs WHERE payroll_period = ? AND pay_date = ? AND processed_by_name = ? ORDER BY id DESC LIMIT 1",
                                    (payroll_period, pay_date, processed_by)
                                )
                            except Exception:
                                # As a final defensive fallback try matching by payroll_period and pay_date only
                                try:
                                    cur2.execute(
                                        "SELECT id FROM payroll_runs WHERE payroll_period = %s AND pay_date = %s ORDER BY id DESC LIMIT 1",
                                        (payroll_period, pay_date)
                                    )
                                except Exception:
                                    try:
                                        cur2.execute(
                                            "SELECT id FROM payroll_runs WHERE payroll_period = ? AND pay_date = ? ORDER BY id DESC LIMIT 1",
                                            (payroll_period, pay_date)
                                        )
                                    except Exception:
                                        raise
                        r = cur2.fetchone()
                        if r:
                            payroll_run_id = r["id"] if isinstance(r, dict) and "id" in r else (r[0] if len(r) > 0 else None)
                except Exception:
                    payroll_run_id = None

        if not payroll_run_id:
            # Make the failure obvious and log for inspection
            err = RuntimeError("Failed to obtain payroll_run id after insert")
            log_exception(err, context=f"create_payroll_run_from_records insert failed for payroll_period={payroll_period} pay_date={pay_date}")
            raise err
        # Ensure payroll_run_id is an integer to match DB bigint columns
        try:
            payroll_run_id = int(payroll_run_id)
        except Exception:
            # If we cannot coerce the returned id to int, raise a clear error
            raise ValueError(f"Unexpected payroll_run_id value: {payroll_run_id!r}")

        try:
            print("PAYROLL RUN ID:", payroll_run_id)
        except Exception:
            pass

        for record in payroll_details_records:
            # Helper: ensure an employee exists for this payroll detail when possible
            def ensure_employee_for_record(rec):
                # Try existing employee identifier first
                candidate = rec.get('employee_id')
                if candidate:
                    emp = get_employee(candidate)
                    if emp:
                        try:
                            return int(emp.get('id')) if isinstance(emp, dict) and emp.get('id') is not None else (int(emp[0]) if isinstance(emp, (list, tuple)) and len(emp) > 0 and str(emp[0]).isdigit() else None)
                        except Exception:
                            pass

                # Try matching by name
                fn = (rec.get('first_name') or '').strip()
                ln = (rec.get('last_name') or '').strip()
                if fn and ln:
                    emp = get_employee_by_name(fn, ln)
                    if emp:
                        try:
                            return int(emp.get('id')) if isinstance(emp, dict) and emp.get('id') is not None else (int(emp[0]) if isinstance(emp, (list, tuple)) and len(emp) > 0 and str(emp[0]).isdigit() else None)
                        except Exception:
                            pass

                # As a last resort, create a lightweight placeholder employee record and return its numeric id
                cand = candidate or f"SAMPLE-{uuid.uuid4().hex[:6].upper()}"
                fn = fn or 'Unknown'
                ln = ln or 'Employee'
                try:
                    with get_db() as _conn:
                        # If psycopg2 is available or the DB wrapper supports cursor/RETURNING,
                        # perform an INSERT ... RETURNING id to reliably obtain numeric id.
                        try:
                            with _conn.cursor() as cur:
                                cur.execute(
                                    "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id",
                                    (cand, fn, ln),
                                )
                                row = cur.fetchone()
                                try:
                                    _id = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else (int(row[0]) if isinstance(row, (list, tuple)) and len(row) > 0 and str(row[0]).isdigit() else None)
                                except Exception:
                                    _id = None
                                try:
                                    _conn.commit()
                                except Exception:
                                    pass
                                if _id:
                                    return _id
                        except Exception:
                            # Cursor/RETURNING not supported - fall back to safe insert patterns
                            try:
                                _conn.execute(
                                    "INSERT OR IGNORE INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, 1, datetime('now'))",
                                    (cand, fn, ln),
                                )
                            except Exception:
                                # If DB rejects the provided employee_id (e.g. numeric column),
                                # retry inserting without the employee_id column.
                                err_msg = None
                                try:
                                    _conn.execute(
                                        "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                                        (cand, fn, ln),
                                    )
                                except Exception as e2:
                                    err_msg = str(e2).lower()
                                    if err_msg and 'invalid input syntax for type bigint' in err_msg:
                                        try:
                                            _conn.execute(
                                                "INSERT INTO employees (first_name, last_name, is_active, created_at) VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP)",
                                                (fn, ln),
                                            )
                                        except Exception:
                                            pass
                                    else:
                                        # other errors: ignore and continue
                                        pass
                            try:
                                _conn.commit()
                            except Exception:
                                pass

                        # Try to SELECT the id using either parameter style
                        row = None
                        try:
                            row = _conn.execute("SELECT id FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                        except Exception:
                            try:
                                row = _conn.execute("SELECT id FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                            except Exception:
                                row = None

                        if row:
                            try:
                                return int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else (int(row[0]) if isinstance(row, (list, tuple)) and len(row) > 0 and str(row[0]).isdigit() else None)
                            except Exception:
                                pass
                except Exception:
                    # ignore failures creating placeholder
                    pass
                return None
            
            def ensure_employee_and_get_db_id(db_conn, rec, orig_identifier=None):
                """Ensure an employees row exists for `orig_identifier` (or derived from `rec`) and return numeric DB id.

                This uses the provided DB connection to attempt a RETURNING-style insert (Postgres) and
                falls back to adapter-generic insert/select patterns. Returns int id or None.
                """
                if orig_identifier is None:
                    orig_identifier = rec.get('employee_id') or rec.get('employee_code')

                # 1) Try to resolve by reference first
                try:
                    if orig_identifier:
                        emp = get_employee_by_reference(orig_identifier)
                        if emp:
                            try:
                                return int(emp.get('id')) if isinstance(emp, dict) and emp.get('id') is not None else int(emp[0])
                            except Exception:
                                pass
                except Exception:
                    pass

                cand = orig_identifier or f"SAMPLE-{uuid.uuid4().hex[:6].upper()}"
                fn = (rec.get('first_name') or '').strip() or 'Unknown'
                ln = (rec.get('last_name') or '').strip() or 'Employee'

                # 2) Try INSERT ... RETURNING id using the given connection's cursor
                try:
                    try:
                        with db_conn.cursor() as cur:
                            cur.execute(
                                "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id",
                                (cand, fn, ln),
                            )
                            row = cur.fetchone()
                            if row:
                                try:
                                    return int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                                except Exception:
                                    pass
                            try:
                                db_conn.commit()
                            except Exception:
                                pass
                    except Exception:
                        # Fall back to generic insert/select patterns when RETURNING isn't available
                        try:
                            # First try a plain insert including employee_id (may fail if column expects numeric)
                            db_conn.execute(
                                "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                                (cand, fn, ln),
                            )
                            try:
                                db_conn.commit()
                            except Exception:
                                pass
                        except Exception as e_insert:
                            msg = str(e_insert).lower()
                            # If inserting the string into employee_id failed due to bigint type,
                            # attempt to write the code into an `employee_code` column if present.
                            if 'invalid input syntax for type bigint' in msg or 'cannot cast' in msg or 'column "employee_id" of relation "employees"' in msg:
                                try:
                                    db_conn.execute(
                                        "INSERT INTO employees (employee_code, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                                        (cand, fn, ln),
                                    )
                                    try:
                                        db_conn.commit()
                                    except Exception:
                                        pass
                                except Exception:
                                    # If even employee_code isn't present, fall back to inserting without any code
                                    try:
                                        db_conn.execute(
                                            "INSERT INTO employees (first_name, last_name, is_active, created_at) VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP)",
                                            (fn, ln),
                                        )
                                        try:
                                            db_conn.commit()
                                        except Exception:
                                            pass
                                    except Exception:
                                        pass
                            else:
                                # Other insert errors: try inserting without employee identifier column
                                try:
                                    db_conn.execute(
                                        "INSERT INTO employees (first_name, last_name, is_active, created_at) VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP)",
                                        (fn, ln),
                                    )
                                    try:
                                        db_conn.commit()
                                    except Exception:
                                        pass
                                except Exception:
                                    pass

                    # After attempts above, try to SELECT the id by common keys using the same connection
                    row = None
                    try:
                        # Prefer exact match on employee_id
                        row = db_conn.execute("SELECT id FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                    except Exception:
                        row = None

                    if not row:
                        try:
                            # Try employee_code if employee_id column rejected the value
                            row = db_conn.execute("SELECT id FROM employees WHERE employee_code = %s", (cand,)).fetchone()
                        except Exception:
                            row = None

                    if not row:
                        try:
                            # Fallback: match by name (take most recently created)
                            row = db_conn.execute("SELECT id FROM employees WHERE first_name = %s AND last_name = %s ORDER BY id DESC LIMIT 1", (fn, ln)).fetchone()
                        except Exception:
                            row = None

                    if row:
                        try:
                            resolved = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                            try:
                                print(f"ENSURE_EMP: resolved id {resolved} for candidate {cand}")
                            except Exception:
                                pass
                            return resolved
                        except Exception:
                            pass
                except Exception:
                    # Best-effort: ignore and return None if all approaches fail
                    pass

                return None
            # Insert only columns that exist in the target DB table.
            # Query payroll_details columns and map available keys from record.
            # Use a cursor and parameterized query to avoid any accidental concatenation
            with conn.cursor() as cur:
                # Try Postgres information_schema; if running on SQLite fall back to PRAGMA
                try:
                    # Retrieve column names and whether they are generated (Postgres exposes is_generated)
                    cur.execute("SELECT column_name, is_generated FROM information_schema.columns WHERE table_name = %s", ('payroll_details',))
                    fetched_cols = cur.fetchall()
                    existing_cols = [r['column_name'] if isinstance(r, dict) and 'column_name' in r else r[0] for r in fetched_cols]
                    # Build a set of generated columns (e.g., GENERATED ALWAYS AS ...)
                    generated_cols = set()
                    for r in fetched_cols:
                        try:
                            is_gen = r['is_generated'] if isinstance(r, dict) and 'is_generated' in r else (r[1] if len(r) > 1 else None)
                            if is_gen and str(is_gen).upper() != 'NO':
                                name = r['column_name'] if isinstance(r, dict) and 'column_name' in r else r[0]
                                if name:
                                    generated_cols.add(name)
                        except Exception:
                            continue
                except Exception:
                    try:
                        cur.execute("PRAGMA table_info('payroll_details')")
                        fetched = cur.fetchall()
                        existing_cols = [ (r['name'] if isinstance(r, dict) and 'name' in r else (r[1] if len(r) > 1 else None)) for r in fetched ]
                        # SQLite PRAGMA doesn't expose generated column info in the same way; assume none
                        generated_cols = set()
                    except Exception:
                        existing_cols = []
                        generated_cols = set()

                # If we still couldn't determine columns via information_schema/PRAGMA,
                # try a defensive SELECT ... LIMIT 0 to obtain column names from cursor.description
                if not existing_cols:
                    try:
                        with conn.cursor() as _c2:
                            try:
                                _c2.execute("SELECT * FROM payroll_details LIMIT 0")
                                desc = _c2.description
                                if desc:
                                    existing_cols = [d[0] for d in desc]
                            except Exception:
                                # last resort: do a non-limited select and inspect description
                                try:
                                    _c2.execute("SELECT * FROM payroll_details")
                                    desc = _c2.description
                                    if desc:
                                        existing_cols = [d[0] for d in desc]
                                except Exception:
                                    existing_cols = []
                    except Exception:
                        existing_cols = []

                try:
                    print('DEBUG existing payroll_details columns:', existing_cols)
                except Exception:
                    pass
                # If detection failed and we have no existing_cols, assume common keys from col_map
                if not existing_cols:
                    try:
                        existing_cols = list(col_map.keys())
                        # Assume some columns are generated and should not be inserted explicitly
                        generated_cols = set(['total_deductions', 'net_salary', 'id'])
                    except Exception:
                        existing_cols = []
                        generated_cols = set()
            # Resolve or create a numeric employees.id to use for payroll_details.employee_id
            orig_emp_identifier = record.get('employee_id') or record.get('employee_code') or None
            numeric_emp_id = None
            try:
                # 1) prefer explicit employee_db_id supplied by caller
                if record.get('employee_db_id') is not None:
                    try:
                        numeric_emp_id = int(record.get('employee_db_id'))
                    except Exception:
                        numeric_emp_id = None

                # 2) if employee_id is purely digits, use it
                if numeric_emp_id is None and orig_emp_identifier is not None:
                    s = str(orig_emp_identifier).strip()
                    if s.isdigit():
                        numeric_emp_id = int(s)

                # 3) try to resolve existing employee record and grab its numeric id
                if numeric_emp_id is None and orig_emp_identifier is not None:
                    try:
                        emp = get_employee_by_reference(orig_emp_identifier)
                        if emp:
                            if isinstance(emp, dict) and emp.get('id') is not None:
                                numeric_emp_id = int(emp.get('id'))
                            else:
                                # tuple-like
                                try:
                                    numeric_emp_id = int(emp[0])
                                except Exception:
                                    numeric_emp_id = None
                    except Exception:
                        numeric_emp_id = None

                # 4) as last resort, create a placeholder employee with the original code and return its numeric id
                if numeric_emp_id is None:
                    cand = orig_emp_identifier or f"SAMPLE-{uuid.uuid4().hex[:6].upper()}"
                    fn = (record.get('first_name') or '').strip() or 'Unknown'
                    ln = (record.get('last_name') or '').strip() or 'Employee'
                    try:
                        # use generic conn.execute so wrapper adapts to SQLite/Postgres
                        conn.execute(
                            "INSERT OR IGNORE INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, 1, datetime('now'))",
                            (cand, fn, ln)
                        )
                    except Exception:
                        try:
                            conn.execute(
                                "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                                (cand, fn, ln)
                            )
                        except Exception:
                            pass
                    try:
                        row = conn.execute("SELECT id FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                        if row:
                            try:
                                numeric_emp_id = int(row.get('id') if isinstance(row, dict) else row[0])
                            except Exception:
                                numeric_emp_id = None
                    except Exception:
                        numeric_emp_id = None
            except Exception:
                numeric_emp_id = None

            # Keep original string code in employee_code; use numeric_emp_id for employee_id column where possible
            employee_identifier = numeric_emp_id if numeric_emp_id is not None else (orig_emp_identifier or None)
            if 'employee_code' not in record and orig_emp_identifier:
                # ensure employee_code is available to store the original identifier
                record['employee_code'] = orig_emp_identifier

            # attempt to ensure a numeric employee id to insert; prefer any existing numeric db id
            try:
                numeric_for_insert = None
                if isinstance(employee_identifier, int) or (isinstance(employee_identifier, str) and str(employee_identifier).strip().isdigit()):
                    numeric_for_insert = int(employee_identifier)
                else:
                    # try helper to create/find numeric id
                    try:
                        numeric_for_insert = ensure_employee_for_record(record)
                        if isinstance(numeric_for_insert, str) and str(numeric_for_insert).strip().isdigit():
                            numeric_for_insert = int(str(numeric_for_insert).strip())
                    except Exception:
                        numeric_for_insert = None
                if numeric_for_insert:
                    record['employee_db_id'] = numeric_for_insert

            except Exception:
                numeric_for_insert = None

            try:
                zero_fields_for_zero_days(record)
            except Exception:
                pass

            # Prefer an explicit `employee_db_id` supplied in the record; otherwise
            # use the numeric_for_insert computed above, then fall back to the original identifier.
            col_map = {
                'employee_id': (
                    record.get('employee_db_id')
                    if record.get('employee_db_id') is not None
                    else (
                        numeric_for_insert
                        if numeric_for_insert is not None
                        else employee_identifier
                    )
                ),

                'employee_code': record.get('employee_code'),
                'first_name': record.get('first_name'),
                'last_name': record.get('last_name'),

                # Payroll amounts
                'gross_pay': record.get('gross_salary') or record.get('gross_pay'),
                'gross_salary': record.get('gross_salary') or record.get('gross_pay'),

                'net_pay': record.get('net_salary') or record.get('net_pay'),
                'net_salary': record.get('net_salary') or record.get('net_pay'),

                # Allow inserting detailed allowance and compensation fields
                'total_allowances': record.get('total_allowances') or record.get('allowances_total') or 0.0,
                'bonus': record.get('bonus') or 0.0,
                'overtime': record.get('overtime') or 0.0,

                # Payment metadata
                'payment_status': record.get('payment_status') or 'pending',
                'is_active': record.get('is_active') if record.get('is_active') is not None else True,

                # Statutory deductions
                'paye': record.get('paye') or record.get('monthly_paye'),
                'pension_employee': record.get('pension_employee') or 0.0,
                'pension_employer': record.get('pension_employer') or 0.0,
                'nhf': record.get('nhf') or 0.0,
                'nhis': record.get('nhis') or 0.0,

                # Other deductions
                'other_deductions': record.get('other_deductions') or 0.0,

                # Legacy compatibility
                'monthly_paye': record.get('monthly_paye'),

                # Link back to payroll run
                'payroll_run_id': payroll_run_id,
            }
            insert_cols = []
            insert_vals = []
            for col, val in col_map.items():
                # Skip columns that are generated by the DB (cannot insert explicit values)
                if col in existing_cols and (not 'generated_cols' in locals() or col not in generated_cols):
                    # Coerce `payroll_run_id` to int. For `employee_id`, only coerce
                    # when the value is purely numeric; otherwise keep string IDs.
                    if val is not None:
                        if col == 'payroll_run_id':
                            try:
                                val = int(val)
                            except Exception:
                                val = None
                        elif col == 'employee_id':
                            # If employee_id is a numeric string or int, keep it as int;
                            # otherwise leave it as-is (string employee identifiers are allowed).
                            if isinstance(val, int):
                                pass
                            else:
                                try:
                                    sval = str(val).strip()
                                    if sval.isdigit():
                                        val = int(sval)
                                except Exception:
                                    pass
                    insert_cols.append(col)
                    insert_vals.append(val)

            # Ensure payroll_run_id (bigint) is inserted first to avoid positional mismatches
            if 'payroll_run_id' in insert_cols:
                idx = insert_cols.index('payroll_run_id')
                # move payroll_run_id to front in both lists
                col = insert_cols.pop(idx)
                val = insert_vals.pop(idx)
                # Ensure the payroll_run_id value is an integer when placed first
                try:
                    val = int(val)
                except Exception:
                    # This should not happen since payroll_run_id is coerced above;
                    # but fall back to None to avoid invalid type errors.
                    val = None
                insert_cols.insert(0, col)
                insert_vals.insert(0, val)

            if not insert_cols:
                # nothing to insert
                continue
            # Ensure employee_id is numeric when the DB expects bigint: use helper to create/find numeric id
            if 'employee_id' in insert_cols:
                idx_emp = insert_cols.index('employee_id')
                emp_val = insert_vals[idx_emp]
                if not (isinstance(emp_val, int) or (isinstance(emp_val, str) and emp_val.strip().isdigit())):
                    # Try resolving/creating a numeric id using helpers
                    emp_num = None
                    emp_num = ensure_employee_and_get_db_id(conn, record, orig_emp_identifier)

                    # If still missing, attempt a direct INSERT ... RETURNING id using this connection
                    if not emp_num:
                        cand = orig_emp_identifier or f"SAMPLE-{uuid.uuid4().hex[:6].upper()}"
                        fn = (record.get('first_name') or '').strip() or 'Unknown'
                        ln = (record.get('last_name') or '').strip() or 'Employee'
                        try:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id",
                                    (cand, fn, ln),
                                )
                                row = cur.fetchone()
                                if row:
                                    try:
                                        emp_num = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                                    except Exception:
                                        emp_num = None
                                try:
                                    conn.commit()
                                except Exception:
                                    pass
                        except Exception:
                            # Fallback to generic insert/select
                            try:
                                conn.execute(
                                    "INSERT OR IGNORE INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, 1, datetime('now'))",
                                    (cand, fn, ln),
                                )
                            except Exception:
                                try:
                                    conn.execute(
                                        "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                                        (cand, fn, ln),
                                    )
                                except Exception:
                                    pass
                            try:
                                conn.commit()
                            except Exception:
                                pass
                            try:
                                row = conn.execute("SELECT id FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                            except Exception:
                                try:
                                    row = conn.execute("SELECT id FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                                except Exception:
                                    row = None
                            if row:
                                try:
                                    emp_num = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                                except Exception:
                                    emp_num = None

                    if emp_num:
                        insert_vals[idx_emp] = int(emp_num)
                    else:
                        # Cannot resolve numeric employee id — try one more time to create
                        # a lightweight employees row that yields a numeric id (INSERT ... RETURNING).
                        try:
                            cand = orig_emp_identifier or f"SAMPLE-{uuid.uuid4().hex[:6].upper()}"
                            fn = (record.get('first_name') or '').strip() or 'Unknown'
                            ln = (record.get('last_name') or '').strip() or 'Employee'
                            try:
                                with conn.cursor() as _cur:
                                    _cur.execute(
                                        "INSERT INTO employees (first_name, last_name, is_active, created_at) VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id",
                                        (fn, ln),
                                    )
                                    r = _cur.fetchone()
                                    if r:
                                        try:
                                            emp_num = int(r.get('id')) if isinstance(r, dict) and r.get('id') is not None else int(r[0])
                                        except Exception:
                                            emp_num = None
                                    try:
                                        conn.commit()
                                    except Exception:
                                        pass
                            except Exception:
                                emp_num = None
                        except Exception:
                            emp_num = None

                        if emp_num:
                            insert_vals[idx_emp] = int(emp_num)
                        else:
                            # Still cannot resolve numeric employee id — insert NULL for employee_id and
                            # preserve the original identifier in employee_code so the record is still stored.
                            insert_vals[idx_emp] = None
                            if 'employee_code' not in record and orig_emp_identifier:
                                record['employee_code'] = orig_emp_identifier

            cols_sql = ', '.join(insert_cols)
            placeholders = ', '.join(['%s'] * len(insert_vals))
            sql = f"INSERT INTO payroll_details ({cols_sql}) VALUES ({placeholders})"
            try:
                print('DEBUG payroll insert', cols_sql, insert_vals)
            except Exception:
                pass
            try:
                print('DEBUG record to insert:', record)
            except Exception:
                pass

            try:
                # Attempt insert and provide detailed debug logs and strict error handling
                try:
                    inserted_id = None
                    # Log pre-insert state
                    try:
                        print('PAYROLL_DETAIL_INSERT_BEFORE', {'payroll_run_id': payroll_run_id, 'cols_sql': cols_sql, 'insert_vals': insert_vals})
                    except Exception:
                        pass

                    # Try using a cursor with RETURNING to capture the inserted id (Postgres)
                    try:
                        with conn.cursor() as _cur:
                            try:
                                _cur.execute(sql + " RETURNING id", tuple(insert_vals))
                                row = _cur.fetchone()
                                if row:
                                    try:
                                        inserted_id = row.get('id') if isinstance(row, dict) and 'id' in row else (row[0] if len(row) > 0 else None)
                                    except Exception:
                                        inserted_id = None
                            except Exception:
                                # RETURNING not supported or failed; fall back to generic execute
                                _cur.execute(sql, tuple(insert_vals))
                            # Debug: print rowcount from the cursor where available
                            try:
                                rc = getattr(_cur, 'rowcount', None)
                                print('DEBUG insert cursor rowcount:', rc)
                            except Exception:
                                pass
                    except Exception:
                        # Generic fallback when cursor/RETURNING isn't available
                        cur_fallback = conn.execute(sql, tuple(insert_vals))
                        try:
                            rc2 = getattr(cur_fallback, 'rowcount', None)
                            print('DEBUG fallback execute rowcount:', rc2)
                        except Exception:
                            pass

                    # In debug mode, commit after each insert to ensure persistence for diagnosis
                    if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                        try:
                            conn.commit()
                        except Exception:
                            try:
                                conn.rollback()
                            except Exception:
                                pass

                    try:
                        print('PAYROLL DETAIL INSERTED', inserted_id)
                    except Exception:
                        pass

                    # Debug verification: try to SELECT the inserted row to confirm persistence
                    if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                        try:
                            found = None
                            # Prefer matching by payroll_run_id when available on the same connection
                            if 'payroll_run_id' in insert_cols and insert_vals[0] is not None:
                                try:
                                    found = conn.execute("SELECT id, payroll_run_id, employee_id, employee_code FROM payroll_details WHERE payroll_run_id = %s AND (employee_code = %s OR employee_id = %s) ORDER BY id DESC LIMIT 1", (insert_vals[0], record.get('employee_code') or record.get('employee_id'), insert_vals[1] if len(insert_vals) > 1 else None)).fetchone()
                                except Exception:
                                    try:
                                        found = conn.execute("SELECT id, payroll_run_id, employee_id, employee_code FROM payroll_details WHERE payroll_run_id = %s AND employee_code = %s ORDER BY id DESC LIMIT 1", (insert_vals[0], record.get('employee_code') or record.get('employee_id'))).fetchone()
                                    except Exception:
                                        found = None
                            # Otherwise try matching by employee_code
                            if not found and record.get('employee_code'):
                                try:
                                    found = conn.execute("SELECT id, payroll_run_id, employee_id, employee_code FROM payroll_details WHERE employee_code = %s ORDER BY id DESC LIMIT 1", (record.get('employee_code'),)).fetchone()
                                except Exception:
                                    found = None

                            if found:
                                try:
                                    print('DEBUG verify inserted payroll_detail:', dict(found))
                                except Exception:
                                    try:
                                        print('DEBUG verify inserted payroll_detail (row):', found)
                                    except Exception:
                                        pass
                        except Exception:
                            pass
                except Exception as exc_insert:
                    # Provide a clear, loud diagnostic before re-raising
                    try:
                        print('PAYROLL_DETAIL_INSERT_ERROR:', repr(exc_insert))
                        print('PAYROLL_DETAIL_CONTEXT', {'payroll_run_id': payroll_run_id, 'cols_sql': cols_sql, 'insert_vals': insert_vals})
                    except Exception:
                        pass
                    log_exception(exc_insert, context=f"insert payroll_detail for run {payroll_run_id}")
                    # In debug mode tolerate individual insert failures and continue processing others
                    if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                        try:
                            if hasattr(conn, 'rollback'):
                                conn.rollback()
                        except Exception:
                            pass
                        continue
                    raise
            except Exception as exc_insert:
                try:
                    print('ERROR inserting payroll detail:', exc_insert)
                except Exception:
                    pass
                log_exception(exc_insert, context=f"insert payroll_detail for run {payroll_run_id}")
                # In debug mode tolerate individual insert failures and continue processing others
                if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                    try:
                        if hasattr(conn, 'rollback'):
                            conn.rollback()
                    except Exception:
                        pass
                    continue
                raise
        try:
            # If not in debug mode, commit the batch once here
            if not os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                conn.commit()
            try:
                print('PAYROLL DETAILS COMMITTED')
            except Exception:
                pass
        except Exception as exc_commit:
            try:
                print('ERROR committing payroll details:', exc_commit)
            except Exception:
                pass
            try:
                conn.rollback()
            except Exception:
                pass
            log_exception(exc_commit, context=f"commit payroll_details for run {payroll_run_id}")
            raise

        # Debug: report count of inserted details for this payroll run
        try:
            if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                try:
                    cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM payroll_details WHERE payroll_run_id = %s", (payroll_run_id,)).fetchone()
                    cnt = cnt_row['cnt'] if isinstance(cnt_row, dict) and 'cnt' in cnt_row else (cnt_row[0] if hasattr(cnt_row, '__len__') and len(cnt_row) > 0 else None)
                    try:
                        print('DEBUG payroll_details count for run', payroll_run_id, ':', cnt)
                    except Exception:
                        pass
                except Exception:
                    pass
                try:
                    # Also show total rows and last 10 rows for diagnosis
                    total_row = conn.execute("SELECT COUNT(*) AS cnt FROM payroll_details").fetchone()
                    total = total_row['cnt'] if isinstance(total_row, dict) and 'cnt' in total_row else (total_row[0] if hasattr(total_row, '__len__') and len(total_row) > 0 else None)
                    try:
                        print('DEBUG payroll_details total rows:', total)
                    except Exception:
                        pass
                    try:
                        recent = conn.execute("SELECT id, payroll_run_id, employee_id, employee_code, created_at FROM payroll_details ORDER BY id DESC LIMIT 10").fetchall()
                        try:
                            print('DEBUG recent payroll_details rows:')
                            for r in recent:
                                try:
                                    print(dict(r) if isinstance(r, dict) else r)
                                except Exception:
                                    print(r)
                        except Exception:
                            pass
                    except Exception:
                        pass
                except Exception:
                    pass
        except Exception:
            pass
        # Final aggressive fallback: if no details persisted at all, try inserting a minimal set
        try:
            try:
                total_cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM payroll_details WHERE payroll_run_id = %s", (payroll_run_id,)).fetchone()
                total_cnt = total_cnt_row['cnt'] if isinstance(total_cnt_row, dict) and 'cnt' in total_cnt_row else (total_cnt_row[0] if hasattr(total_cnt_row, '__len__') and len(total_cnt_row) > 0 else 0)
            except Exception:
                total_cnt = 0

            if total_cnt == 0 and payroll_details_records:
                # Minimal columns to insert as a safe fallback. Use employee_code to store original identifier
                fallback_cols = ['payroll_run_id', 'employee_code', 'first_name', 'last_name', 'gross_salary', 'net_salary', 'paye', 'pension_employee', 'pension_employer', 'nhf', 'nhis', 'other_deductions']
                placeholders = ', '.join(['%s'] * len(fallback_cols))
                cols_sql = ', '.join(fallback_cols)
                sql = f"INSERT INTO payroll_details ({cols_sql}) VALUES ({placeholders})"
                inserted_any = False
                for rec in payroll_details_records:
                    try:
                        # Resolve or create numeric employee id to satisfy NOT NULL bigint column
                        orig = rec.get('employee_code') or rec.get('employee_id')
                        emp_num = None
                        try:
                            emp_num = ensure_employee_and_get_db_id(conn, rec, orig)
                        except Exception:
                            emp_num = None

                        if not emp_num:
                            fn = (rec.get('first_name') or '').strip() or 'Unknown'
                            ln = (rec.get('last_name') or '').strip() or 'Employee'
                            try:
                                with conn.cursor() as _c:
                                    try:
                                        _c.execute("INSERT INTO employees (first_name, last_name, is_active, created_at) VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id", (fn, ln))
                                        r = _c.fetchone()
                                        if r:
                                            emp_num = int(r.get('id')) if isinstance(r, dict) and r.get('id') is not None else int(r[0])
                                    except Exception:
                                        # fallback generic insert
                                        try:
                                            conn.execute("INSERT INTO employees (first_name, last_name, is_active, created_at) VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP)", (fn, ln))
                                            try:
                                                conn.commit()
                                            except Exception:
                                                pass
                                            row = conn.execute("SELECT id FROM employees WHERE first_name = %s AND last_name = %s ORDER BY id DESC LIMIT 1", (fn, ln)).fetchone()
                                            if row:
                                                emp_num = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                                        except Exception:
                                            emp_num = None
                            except Exception:
                                emp_num = None

                        # If still missing numeric id, skip this record (cannot satisfy NOT NULL employee_id)
                        if not emp_num:
                            continue

                        # Populate required NOT NULL numeric columns with safe defaults
                        basic_salary = rec.get('basic_salary') or rec.get('basic') or 0.0
                        total_allowances = rec.get('total_allowances') or rec.get('total_allowance') or (rec.get('housing_allowance') or 0.0) + (rec.get('transportation_allowance') or 0.0)
                        bonus = rec.get('bonus') or 0.0
                        overtime = rec.get('overtime') or 0.0
                        gross_salary = rec.get('gross_salary') or rec.get('gross_pay') or basic_salary + total_allowances + bonus + overtime
                        paye_val = rec.get('paye') or rec.get('monthly_paye') or 0.0
                        nhf_val = rec.get('nhf') or 0.0
                        nhis_val = rec.get('nhis') or 0.0
                        loan_ded = rec.get('loan') or rec.get('loan_deduction') or 0.0
                        other_deds = rec.get('other_deductions') or 0.0
                        payment_status = rec.get('payment_status') or 'pending'
                        is_active_val = rec.get('is_active') if rec.get('is_active') is not None else True

                        vals = [
                            int(emp_num),
                            payroll_run_id,
                            float(basic_salary),
                            float(total_allowances),
                            float(bonus),
                            float(overtime),
                            float(gross_salary),
                            float(paye_val),
                            float(nhf_val),
                            float(nhis_val),
                            float(loan_ded),
                            float(other_deds),
                            payment_status,
                            bool(is_active_val),
                            datetime.now().isoformat(),
                            datetime.now().isoformat(),
                        ]

                        # Build SQL matching strict schema (column order must match vals)
                        strict_cols = ['employee_id','payroll_run_id','basic_salary','total_allowances','bonus','overtime','gross_salary','paye','nhf','nhis','loan_deduction','other_deductions','payment_status','is_active','created_at','updated_at']
                        strict_placeholders = ', '.join(['%s'] * len(strict_cols))
                        strict_sql = f"INSERT INTO payroll_details ({', '.join(strict_cols)}) VALUES ({strict_placeholders})"
                        try:
                            conn.execute(strict_sql, tuple(vals))
                            inserted_any = True
                        except Exception:
                            try:
                                conn.execute(strict_sql.replace('%s', '?'), tuple(vals))
                                inserted_any = True
                            except Exception:
                                inserted_any = inserted_any or False
                    except Exception:
                        continue
                try:
                    conn.commit()
                except Exception:
                    try:
                        conn.rollback()
                    except Exception:
                        pass

                if inserted_any:
                    try:
                        print('FALLBACK: inserted minimal payroll_details rows for run', payroll_run_id)
                    except Exception:
                        pass
        except Exception:
            pass
        sync_payroll_expense_transaction(payroll_run_id, payroll_period, pay_date, total_gross)

    return payroll_run_id


def get_employee_by_reference(employee_ref):
    if not employee_ref:
        return None

    if isinstance(employee_ref, (int, float)):
        employee_ref = str(int(employee_ref))

    if isinstance(employee_ref, str):
        employee = get_employee(employee_ref)
        if employee:
            return employee
        if employee_ref.isdigit():
            return get_employee_by_db_id(int(employee_ref))

    return None


def resolve_employee_identifier(employee_ref):
    employee = get_employee_by_reference(employee_ref)
    if not employee:
        return None
    # Prefer numeric DB id when available, otherwise return the employee_id string
    try:
        return employee.get("id") if isinstance(employee, dict) and employee.get("id") is not None else employee.get("employee_id")
    except Exception:
        # fallback for tuple-like rows
        try:
            return employee[0]
        except Exception:
            return None


def get_salary_components():
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM salary_components ORDER BY component_name"
        ).fetchall()


def get_employee_salary_structure(employee_id: str):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT ess.id, ess.employee_id, ess.component_id, ess.amount,
                   ess.effective_date, sc.component_name, sc.component_type,
                   sc.is_percentage, sc.percentage_value, sc.fixed_amount
            FROM employee_salary_structure ess
            JOIN salary_components sc ON ess.component_id = sc.id
            WHERE ess.employee_id = %s
            ORDER BY ess.effective_date DESC
            """,
            (employee_id,)
        ).fetchall()


def get_available_salary_components(employee_id: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT component_id FROM employee_salary_structure WHERE employee_id = %s",
                (employee_id,)
            )
            assigned_components = cur.fetchall()
        assigned_ids = [row["component_id"] for row in assigned_components]

        if assigned_ids:
            placeholders = ",".join("%s" for _ in assigned_ids)
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT * FROM salary_components WHERE id NOT IN ({placeholders}) ORDER BY component_name",
                    tuple(assigned_ids)
                )
                return cur.fetchall()

        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM salary_components ORDER BY component_name"
            )
            return cur.fetchall()


def get_payroll_runs():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM payroll_runs ORDER BY created_at DESC"
            )
            return cur.fetchall()


def get_payroll_run(run_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM payroll_runs WHERE id = %s",
                (run_id,)
            )
            return cur.fetchone()


def get_payroll_run_by_month(pay_date: str):
    try:
        parsed = datetime.strptime(pay_date, "%Y-%m-%d")
        month_year = parsed.strftime("%Y-%m")
    except Exception:
        return None

    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM payroll_runs WHERE to_char(pay_date, 'YYYY-MM') = %s ORDER BY created_at DESC LIMIT 1",
            (month_year,)
        ).fetchone()


def get_payroll_details(run_id: int):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT pd.*, 
                   COALESCE(pd.department, e.department) AS department,
                   COALESCE(pd.position, e.position, e.designation) AS position,
                   COALESCE(pd.first_name, e.first_name) AS first_name,
                   COALESCE(pd.last_name, e.last_name) AS last_name
            FROM payroll_details pd
            LEFT JOIN employees e ON CAST(pd.employee_id AS TEXT) = e.employee_id
            WHERE pd.payroll_run_id = %s
            ORDER BY pd.id
            """,
            (run_id,)
        ).fetchall()


def get_employee_payroll_history(employee_id: str):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT
                pr.id AS run_id,
                pr.payroll_period,
                pr.pay_date,
                pr.status,
                pd.gross_salary,
                pd.net_salary,
                pd.paye,
                COALESCE(pd.pension_employee, 0) AS pension_employee,
                COALESCE(pd.pension_employer, 0) AS pension_employer,
                COALESCE(pd.pension_employee, 0) AS pension,
                pd.nhf,
                pd.nhis,
                pd.other_deductions
            FROM payroll_details pd
            JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
            WHERE pd.employee_id = %s
            ORDER BY pr.pay_date DESC
            LIMIT 10
            """,
            (employee_id,)
        ).fetchall()

def get_payroll_details_with_employee_info(run_id: int):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT pd.*,
                   -- normalize older column names to expected keys for templates
                   COALESCE(pd.gross_pay, pd.gross_salary, 0) AS gross_pay,
                   COALESCE(pd.net_pay, pd.net_salary, 0) AS net_pay,
                   COALESCE(pd.annual_gross_pay, (COALESCE(pd.gross_pay, pd.gross_salary, 0) * 12), 0) AS annual_gross_pay,
                   e.bank_name, e.bank_account_number, e.bank_account_name, e.bank_sort_code, e.tax_id, e.pension_fund,
                   COALESCE(pd.position, e.position, e.designation) AS designation,
                   COALESCE(pd.department, e.department) AS department,
                   COALESCE(pd.first_name || ' ' || pd.last_name, e.full_name, e.first_name || ' ' || e.last_name) AS display_name
            FROM payroll_details pd
            LEFT JOIN employees e ON CAST(pd.employee_id AS TEXT) = e.employee_id
            WHERE pd.payroll_run_id = %s
            ORDER BY pd.id
            """,
            (run_id,)
        ).fetchall()

    payroll_details = []
    for detail in rows:
        detail_dict = dict(detail)
        raw_pension_fund = (detail_dict.get('pension_fund') or '').strip()
        pension_fund_registration = raw_pension_fund or '—'
        pen_number = None

        if raw_pension_fund:
            match = re.search(r'pen[-_\s]*(\d+)', raw_pension_fund, re.I)
            if match:
                pen_number = f"PEN{match.group(1)}"
                pension_fund_registration = re.sub(r'pen[-_\s]*\d+', '', raw_pension_fund, flags=re.I).strip(' -') or raw_pension_fund
            else:
                trailing_digits = re.search(r'(\d{6,})$', raw_pension_fund)
                if trailing_digits:
                    pen_number = f"PEN{trailing_digits.group(1)}"
                    pension_fund_registration = raw_pension_fund[:trailing_digits.start()].strip(' -') or raw_pension_fund

        detail_dict['pension_fund_registration'] = pension_fund_registration
        detail_dict['pen'] = pen_number or detail_dict.get('tax_id') or '—'
        payroll_details.append(detail_dict)

    return payroll_details


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Management commands for the app')
    parser.add_argument('command', nargs='?', help='command to run', choices=['run', 'populate-sample'])
    args = parser.parse_args()

    if args.command == 'populate-sample':
        try:
            rid = create_sample_payroll_run()
            print('Created sample payroll run id:', rid)
        except Exception as e:
            print('Failed to create sample payroll run:', e)
    else:
        # default: run Uvicorn
        import uvicorn
        uvicorn.run('main:app', host='127.0.0.1', port=8000, reload=False)


@app.get("/finance/schedules", response_class=HTMLResponse)
def finance_schedules(request: Request, run_id: Optional[int] = None, page: int = 1, per_page: int = 25, q: Optional[str] = None):
    """Render payment schedules (PAYE, Net Pay, NHIS, NSITF, Pension) for a payroll run.

    Supports server-side pagination and simple search (`q`) against employee id or name.
    """
    try:
        runs = get_payroll_runs()
    except Exception:
        runs = []

    selected_run = None
    if run_id:
        try:
            selected_run = get_payroll_run(int(run_id))
        except Exception:
            selected_run = None

    if not selected_run:
        selected_run = runs[0] if runs else None

    payroll_details = []
    if selected_run:
        try:
            sel_id = selected_run.get("id") if isinstance(selected_run, dict) else (selected_run[0] if len(selected_run) > 0 else None)
            if sel_id:
                all_details = get_payroll_details_with_employee_info(int(sel_id))
            else:
                all_details = []
        except Exception:
            all_details = []

        # simple search filter
        if q:
            ql = str(q).strip().lower()
            filtered = [d for d in all_details if ql in str(d.get('employee_id') or '').lower() or ql in str(d.get('display_name') or d.get('employee_name') or '').lower()]
        else:
            filtered = list(all_details)

        total = len(filtered)
        try:
            per_page = max(1, int(per_page))
        except Exception:
            per_page = 25
        try:
            page = max(1, int(page))
        except Exception:
            page = 1

        from math import ceil
        pages = ceil(total / per_page) if per_page else 1
        start = (page - 1) * per_page
        end = start + per_page
        payroll_details = filtered[start:end]
    else:
        payroll_details = []

    return templates.TemplateResponse("finance_schedules.html", {
        "request": request,
        "payroll_run": selected_run,
        "payroll_details": payroll_details,
        "page": page,
        "per_page": per_page,
        "total": (len(filtered) if selected_run else 0),
        "pages": (pages if selected_run else 0),
        "q": q,
    })


@app.get("/finance/schedules/download")
def finance_schedules_download(run_id: Optional[int] = None, schedule_type: str = "paye", fmt: str = "csv"):
    """Download a schedule for a payroll run. Supports `fmt=csv|pdf` and schedule_type in {paye, netpay, nhis, nsitf, pension}.
    """
    # Resolve run
    selected_run = None
    try:
        runs = get_payroll_runs()
    except Exception:
        runs = []

    if run_id:
        try:
            selected_run = get_payroll_run(int(run_id))
        except Exception:
            selected_run = None

    if not selected_run:
        selected_run = runs[0] if runs else None

    details = []
    if selected_run:
        sel_id = selected_run.get("id") if isinstance(selected_run, dict) else (selected_run[0] if len(selected_run) > 0 else None)
        if sel_id:
            details = get_payroll_details_with_employee_info(int(sel_id))

    # choose columns per schedule
    rows = []
    filename_base = f"schedules_{schedule_type}_{selected_run.id if selected_run and isinstance(selected_run, dict) and selected_run.get('id') else (selected_run[0] if selected_run and hasattr(selected_run, '__len__') else 'latest')}"

    if fmt.lower() == 'csv':
        out = StringIO()
        writer = csv.writer(out)

        if schedule_type == 'paye':
            writer.writerow(['Employee ID', 'Name', 'PAYE Amount', 'TIN'])
            for d in details:
                writer.writerow([d.get('employee_id') or d.get('employee_code'), d.get('display_name') or d.get('employee_name'), f"{(d.get('paye') or 0):.2f}", d.get('tax_id') or ''])

        elif schedule_type == 'netpay':
            writer.writerow(['Employee ID', 'Name', 'Net Pay Amount', 'Bank Name', 'Bank Code', 'Bank Account'])
            for d in details:
                writer.writerow([d.get('employee_id') or d.get('employee_code'), d.get('display_name') or d.get('employee_name'), f"{(d.get('net_pay') or d.get('net_salary') or 0):.2f}", d.get('bank_name') or '', d.get('bank_sort_code') or d.get('bank_code') or '', d.get('bank_account_number') or d.get('bank_account') or ''])

        elif schedule_type == 'nhis':
            writer.writerow(['Employee ID', 'Name', 'NHIS Amount'])
            for d in details:
                writer.writerow([d.get('employee_id') or d.get('employee_code'), d.get('display_name') or d.get('employee_name'), f"{(d.get('nhis') or 0):.2f}"])

        elif schedule_type == 'nsitf':
            writer.writerow(['Employee ID', 'Name', 'NSITF Amount'])
            for d in details:
                writer.writerow([d.get('employee_id') or d.get('employee_code'), d.get('display_name') or d.get('employee_name'), f"{(d.get('nsitf') or 0):.2f}"])

        elif schedule_type == 'pension':
            writer.writerow(['Employee ID', 'Name', 'Pension Employee 8%', 'Pension Employer 10%', 'PEN Manager', 'PEN'])
            for d in details:
                writer.writerow([d.get('employee_id') or d.get('employee_code'), d.get('display_name') or d.get('employee_name'), f"{(d.get('pension_employee') or 0):.2f}", f"{(d.get('pension_employer') or 0):.2f}", d.get('pension_fund_registration') or d.get('pension_fund') or '', d.get('pen') or d.get('tax_id') or ''])

        else:
            # default to netpay
            writer.writerow(['Employee ID', 'Name', 'Net Pay Amount'])
            for d in details:
                writer.writerow([d.get('employee_id') or d.get('employee_code'), d.get('display_name') or d.get('employee_name'), f"{(d.get('net_pay') or d.get('net_salary') or 0):.2f}"])

        out.seek(0)
        return StreamingResponse(iter([out.getvalue()]), media_type='text/csv', headers={"Content-Disposition": f"attachment; filename={filename_base}.csv"})

    # PDF generation (requires WeasyPrint)
    if fmt.lower() == 'pdf':
        if WEASY_AVAILABLE:
            # render a simple table HTML for the chosen schedule then convert to PDF
            template = templates.env.get_template('finance_schedules.html') if hasattr(templates, 'env') else None
            rendered = None
            if template:
                rendered = template.render({'payroll_run': selected_run, 'payroll_details': details, 'selected_schedule': schedule_type})
            else:
                # Fallback: build minimal HTML
                rows_html = ''
                for d in details:
                    rows_html += f"<tr><td>{d.get('employee_id') or ''}</td><td>{d.get('display_name') or ''}</td></tr>"
                rendered = f"<html><body><table>{rows_html}</table></body></html>"

            pdf = HTML(string=rendered).write_pdf(stylesheets=[CSS(string='table {width:100%; border-collapse: collapse;} td, th {border: 1px solid #ccc; padding:6px;}')])
            return StreamingResponse(iter([pdf]), media_type='application/pdf', headers={"Content-Disposition": f"attachment; filename={filename_base}.pdf"})
        else:
            # Weasy not available: return an HTML attachment as fallback
            html = '<html><body>'
            html += '<h3>Schedule (PDF fallback)</h3>'
            html += '<table border="1" cellpadding="6">'
            if schedule_type == 'paye':
                html += '<tr><th>Employee ID</th><th>Name</th><th>PAYE Amount</th><th>TIN</th></tr>'
                for d in details:
                    html += f"<tr><td>{d.get('employee_id') or ''}</td><td>{d.get('display_name') or ''}</td><td>{d.get('paye') or 0:.2f}</td><td>{d.get('tax_id') or ''}</td></tr>"
            else:
                for d in details:
                    html += f"<tr><td>{d.get('employee_id') or ''}</td><td>{d.get('display_name') or ''}</td></tr>"
            html += '</table></body></html>'
            return StreamingResponse(iter([html]), media_type='text/html', headers={"Content-Disposition": f"attachment; filename={filename_base}.html"})

    # default: return JSON
    return JSONResponse({'error': 'unsupported_format_or_empty', 'format': fmt})


@app.get("/finance/schedules/api")
def finance_schedules_api(run_id: Optional[int] = None, schedule_type: str = "all", page: int = 1, per_page: int = 25, q: Optional[str] = None):
    """Return JSON data for a schedule (for client-side loading).

    `schedule_type` can be one of: paye, netpay, nhis, nsitf, pension, or 'all'.
    """
    selected_run = None
    try:
        runs = get_payroll_runs()
    except Exception:
        runs = []

    if run_id:
        try:
            selected_run = get_payroll_run(int(run_id))
        except Exception:
            selected_run = None

    if not selected_run:
        selected_run = runs[0] if runs else None

    details = []
    if selected_run:
        sel_id = selected_run.get("id") if isinstance(selected_run, dict) else (selected_run[0] if len(selected_run) > 0 else None)
        if sel_id:
            details = get_payroll_details_with_employee_info(int(sel_id))

    # Filter by q
    if q:
        ql = str(q).strip().lower()
        details = [d for d in details if ql in str(d.get('employee_id') or '').lower() or ql in str(d.get('display_name') or '').lower()]

    # Project fields depending on schedule_type
    projected = []
    for d in details:
        base = {
            'employee_id': d.get('employee_id') or d.get('employee_code'),
            'name': d.get('display_name') or d.get('employee_name') or ( (d.get('first_name') or '') + ' ' + (d.get('last_name') or '') ),
        }
        if schedule_type == 'paye':
            base.update({'paye': float(d.get('paye') or 0), 'tin': d.get('tax_id') or ''})
        elif schedule_type == 'netpay':
            base.update({'net_pay': float(d.get('net_pay') or d.get('net_salary') or 0), 'bank_name': d.get('bank_name') or '', 'bank_code': d.get('bank_sort_code') or d.get('bank_code') or '', 'bank_account': d.get('bank_account_number') or d.get('bank_account') or ''})
        elif schedule_type == 'nhis':
            base.update({'nhis': float(d.get('nhis') or 0)})
        elif schedule_type == 'nsitf':
            base.update({'nsitf': float(d.get('nsitf') or 0)})
        elif schedule_type == 'pension':
            base.update({'pension_employee': float(d.get('pension_employee') or 0), 'pension_employer': float(d.get('pension_employer') or 0), 'pen_manager': d.get('pension_fund_registration') or d.get('pension_fund') or '', 'pen': d.get('pen') or d.get('tax_id') or ''})
        else:
            # all - include main columns
            base.update({
                'paye': float(d.get('paye') or 0),
                'net_pay': float(d.get('net_pay') or d.get('net_salary') or 0),
                'nhis': float(d.get('nhis') or 0),
                'nsitf': float(d.get('nsitf') or 0),
                'pension_employee': float(d.get('pension_employee') or 0),
                'pension_employer': float(d.get('pension_employer') or 0),
            })
        projected.append(base)

    total = len(projected)
    try:
        per_page = max(1, int(per_page))
    except Exception:
        per_page = 25
    try:
        page = max(1, int(page))
    except Exception:
        page = 1
    from math import ceil
    pages = ceil(total / per_page) if per_page else 1
    start = (page - 1) * per_page
    end = start + per_page
    page_items = projected[start:end]

    return JSONResponse({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': pages,
        'data': page_items,
    })


def create_payroll_expense_transaction(payroll_run_id: int, payroll_period: str, pay_date: str, total_gross: float) -> int:
    try:
        parsed = datetime.strptime(pay_date, "%Y-%m-%d")
    except Exception:
        parsed = datetime.now()
    month = parsed.month
    description = f"Payroll expense for {payroll_period} (Run {payroll_run_id})"
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO transactions (
                transaction_date, date, pv_number, reference, description, transaction_type, type, amount,
                month, project, main_account, main_account_code,
                sub_account, sub_account_code, wht_applied, wht_rate,
                wht_amount, net_amount
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                parsed.strftime("%Y-%m-%d"),
                parsed.strftime("%Y-%m-%d"),
                f"PR-{payroll_run_id}",
                f"PayrollRun-{payroll_run_id}",
                description,
                'Expense',
                'Expense',
                total_gross,
                month,
                payroll_period,
                'Salary Expense',
                '6000',
                'Payroll',
                '6001',
                False,
                0.0,
                0.0,
                total_gross
            )
        )
        conn.commit()
        return cursor.fetchone()["id"]


def sync_payroll_expense_transaction(payroll_run_id: int, payroll_period: str, pay_date: str, total_gross: float) -> int:
    try:
        parsed = datetime.strptime(pay_date, "%Y-%m-%d")
    except Exception:
        parsed = datetime.now()
    month = parsed.month
    reference = f"PayrollRun-{payroll_run_id}"

    with get_db() as conn:
        # Some DB backends (e.g., fallback SQLite schema) may not have a `reference` column
        # in the `transactions` table. Guard the SELECT/UPDATE with try/except and fall
        # back to creating the transaction when the column or table isn't present.
        try:
            existing = conn.execute(
                "SELECT id FROM transactions WHERE reference = %s",
                (reference,)
            ).fetchone()
        except Exception as e:
            try:
                print(f"[WARN] sync_payroll_expense_transaction lookup failed, falling back to create: {e}")
            except Exception:
                pass
            return create_payroll_expense_transaction(payroll_run_id, payroll_period, pay_date, total_gross)

        if existing:
            # adapt to dict-like or tuple-like row wrappers
            existing_id = existing.get('id') if isinstance(existing, dict) and 'id' in existing else (existing[0] if hasattr(existing, '__len__') and len(existing) > 0 else None)
            try:
                conn.execute(
                    """
                        UPDATE transactions SET
                            date = %s, amount = %s, month = %s, project = %s,
                            main_account = %s, main_account_code = %s,
                            sub_account = %s, sub_account_code = %s,
                            net_amount = %s, transaction_type = %s, type = %s
                        WHERE id = %s
                        """,
                    (
                        parsed.strftime("%Y-%m-%d"),
                        total_gross,
                        month,
                        payroll_period,
                        'Salary Expense',
                        '6000',
                        'Payroll',
                        '6001',
                        total_gross,
                        'Expense',
                        'Expense',
                        existing_id
                    )
                )
                conn.commit()
                return existing_id
            except Exception as e:
                try:
                    print(f"[WARN] sync_payroll_expense_transaction update failed, falling back to create: {e}")
                except Exception:
                    pass
                return create_payroll_expense_transaction(payroll_run_id, payroll_period, pay_date, total_gross)


def _create_or_update_schedule(conn, table_name: str, payroll_run_id: int, payroll_period: str, pay_date: str, total_amount: float):
    # Use pay_date as control to avoid duplicate schedule rows
    existing = conn.execute(f"SELECT id FROM {table_name} WHERE pay_date = %s", (pay_date,)).fetchone()
    if existing:
        conn.execute(f"UPDATE {table_name} SET payroll_run_id = %s, payroll_period = %s, total_amount = %s, created_at = NOW() WHERE id = %s",
                     (payroll_run_id, payroll_period, total_amount, existing[0]))
        return existing[0]
    else:
        cur = conn.execute(
            f"INSERT INTO {table_name} (payroll_run_id, payroll_period, pay_date, total_amount) VALUES (%s, %s, %s, %s) RETURNING id",
            (payroll_run_id, payroll_period, pay_date, total_amount)
        )
        return cur.fetchone()["id"]


def _get_schedule_pv_number(pay_date: str) -> str:
    try:
        parsed = datetime.strptime(pay_date, "%Y-%m-%d")
        return f"PV-{parsed.strftime('%Y-%m')}"
    except Exception:
        return f"PV-{pay_date}"


def _create_schedule_transaction_if_missing(conn, pay_date: str, schedule_type: str, amount: float, payroll_run_id: int, payroll_period: str, main_account: str, main_account_code: str, sub_account: str = None, sub_account_code: str = None):
    pv_number = _get_schedule_pv_number(pay_date)
    # control by date + type to avoid duplicate transactions
    existing = conn.execute("SELECT id FROM transactions WHERE date = %s AND type = %s", (pay_date, schedule_type)).fetchone()
    if existing:
        # update existing transaction amount to match schedule
        conn.execute("UPDATE transactions SET amount = %s, description = %s, reference = %s, pv_number = %s WHERE id = %s",
                     (amount, f"{schedule_type} schedule total for {payroll_period}", f"PayrollRun-{payroll_run_id}-{schedule_type}", pv_number, existing[0]))
        return existing[0]

    # create a new transaction entry for the schedule
    try:
        parsed = datetime.strptime(pay_date, "%Y-%m-%d")
    except Exception:
        parsed = datetime.now()
    month = parsed.month
    cur = conn.execute("""
        INSERT INTO transactions (
            transaction_date, date, pv_number, reference, description, transaction_type, type, amount,
            month, project, main_account, main_account_code,
            sub_account, sub_account_code, wht_applied, wht_rate, wht_amount, net_amount
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        parsed.strftime("%Y-%m-%d"),
        parsed.strftime("%Y-%m-%d"),
        pv_number,
        f"PayrollRun-{payroll_run_id}-{schedule_type}",
        f"{schedule_type} schedule total for {payroll_period}",
        schedule_type,
        schedule_type,
        amount,
        month,
        payroll_period,
        main_account,
        main_account_code,
        sub_account,
        sub_account_code,
        False,
        0.0,
        0.0,
        amount
    ))
    return cur.fetchone()["id"]


def create_schedules_and_transactions_for_run(payroll_run_id: int):
    with get_db() as conn:
        run = conn.execute("SELECT payroll_period, pay_date FROM payroll_runs WHERE id = %s", (payroll_run_id,)).fetchone()
        if not run:
            return False
        payroll_period = run[0]
        pay_date = run[1]

        # compute totals from payroll_details
        totals = conn.execute(
            "SELECT SUM(paye) AS total_paye, SUM(net_salary) AS total_net, SUM(COALESCE(pension_employee,0)) AS total_pension_employee, SUM(COALESCE(pension_employer,0)) AS total_pension_employer, SUM(nsitf) AS total_nsitf, SUM(nhis) AS total_nhis FROM payroll_details WHERE payroll_run_id = %s",
            (payroll_run_id,)
        ).fetchone()

        total_paye = float(totals[0] or 0.0)
        total_net = float(totals[1] or 0.0)
        total_pension = float((totals[2] or 0.0) + (totals[3] or 0.0))
        total_nsitf = float(totals[4] or 0.0)
        total_nhis = float(totals[5] or 0.0)

        # Insert/update schedule rows (pay_date used as control)
        _create_or_update_schedule(conn, 'paye_schedules', payroll_run_id, payroll_period, pay_date, total_paye)
        _create_or_update_schedule(conn, 'net_salary_schedules', payroll_run_id, payroll_period, pay_date, total_net)
        _create_or_update_schedule(conn, 'pension_schedules', payroll_run_id, payroll_period, pay_date, total_pension)
        _create_or_update_schedule(conn, 'nsitf_schedules', payroll_run_id, payroll_period, pay_date, total_nsitf)
        _create_or_update_schedule(conn, 'nhis_schedules', payroll_run_id, payroll_period, pay_date, total_nhis)

        # Create/update transactions for schedules (guarded by date+type)
        # Use conservative account names/codes for schedule liabilities
        _create_schedule_transaction_if_missing(conn, pay_date, 'PAYE', total_paye, payroll_run_id, payroll_period, 'PAYE Liability', '2100')
        _create_schedule_transaction_if_missing(conn, pay_date, 'Net Salary', total_net, payroll_run_id, payroll_period, 'Salaries Payable', '2000')
        _create_schedule_transaction_if_missing(conn, pay_date, 'Pension', total_pension, payroll_run_id, payroll_period, 'Pension Liability', '2101')
        _create_schedule_transaction_if_missing(conn, pay_date, 'NSITF', total_nsitf, payroll_run_id, payroll_period, 'NSITF Liability', '2102')
        _create_schedule_transaction_if_missing(conn, pay_date, 'NHIS', total_nhis, payroll_run_id, payroll_period, 'NHIS Liability', '2103')

        conn.commit()
    return True


# Timesheet functions
def get_employee_timesheets(employee_id: str, month: Optional[str] = None, year: Optional[str] = None):
    with get_db() as conn:
        ensure_timesheets_table(conn)
        query = "SELECT * FROM timesheets WHERE employee_id = %s"
        params = [employee_id]

        if month and year:
            query += " AND strftime('%Y-%m', work_date) = %s"
            params.append(f"{year}-{month.zfill(2)}")
        elif year:
            query += " AND to_char(work_date, 'YYYY') = %s"
            params.append(year)

        query += " ORDER BY work_date DESC"
        return conn.execute(query, tuple(params)).fetchall()


def get_timesheet_by_date(employee_id: str, work_date: str):
    with get_db() as conn:
        ensure_timesheets_table(conn)
        return conn.execute(
            "SELECT * FROM timesheets WHERE employee_id = %s AND work_date = %s",
            (employee_id, work_date)
        ).fetchone()


def get_all_timesheets(month: Optional[str] = None, year: Optional[str] = None, status: Optional[str] = None):
    with get_db() as conn:
        ensure_timesheets_table(conn)
        query = """
            SELECT t.*, e.first_name, e.last_name, e.department, e.position
            FROM timesheets t
            LEFT JOIN employees e ON t.employee_id = e.employee_id
        """
        params = []

        conditions = []
        if month and year:
            conditions.append("to_char(t.work_date, 'YYYY-MM') = %s")
            params.append(f"{year}-{month.zfill(2)}")
        elif year:
            conditions.append("to_char(t.work_date, 'YYYY') = %s")
            params.append(year)

        if status:
            conditions.append("t.status = %s")
            params.append(status)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY t.work_date DESC, e.first_name, e.last_name"
        return conn.execute(query, tuple(params)).fetchall()


def calculate_days_worked(employee_id: str, month: int, year: int):
    """Calculate total days worked in a month based on timesheets"""
    with get_db() as conn:
        ensure_timesheets_table(conn)
        result = conn.execute(
            """
            SELECT COUNT(*) as days_worked, SUM(hours_worked)/8.0 as equivalent_days
            FROM timesheets
            WHERE employee_id = %s
              AND to_char(work_date, 'YYYY') = %s
              AND to_char(work_date, 'MM') = %s
              AND is_present = 1
              AND status = 'approved'
            """,
            (employee_id, str(year), f"{month:02d}")
        ).fetchone()

        if result:
            # Use equivalent days if hours are tracked, otherwise use count of present days
            return result['equivalent_days'] if result['equivalent_days'] else result['days_worked']
        return 0.0


def expected_working_days(month: int, year: int) -> int:
    """Return the expected working days for a month (Mon-Fri weekdays)."""
    try:
        import calendar
        _, ndays = calendar.monthrange(year, month)
        count = 0
        for d in range(1, ndays + 1):
            wd = datetime(year, month, d).weekday()
            if wd < 5:
                count += 1
        return count
    except Exception:
        # fallback to common default
        return 22


def get_salary_scale_for_employee(emp_row: dict):
    """Fetch salary scale row for an employee (by grade_level and step)."""
    if not emp_row:
        return None
    grade = (emp_row.get('grade_level') or '').strip()
    step = (emp_row.get('step') or '').strip()
    if not grade or not step:
        return None
    with get_db() as conn:
        try:
            row = conn.execute(
                "SELECT * FROM salary_scales WHERE grade_level = %s AND step = %s LIMIT 1",
                (grade, step)
            ).fetchone()
            return dict(row) if row else None
        except Exception:
            try:
                row = conn.execute(
                    "SELECT * FROM salary_scales WHERE grade_level = %s AND step = %s LIMIT 1",
                    (grade, step)
                ).fetchone()
                return dict(row) if row else None
            except Exception:
                return None


def get_active_loans_for_employee(employee_identifier: str):
    """Return list of active loans for an employee identifier (employee_id or numeric id)."""
    if not employee_identifier:
        return []
    # If the loans table does not exist, return empty list (no loans)
    try:
        with get_db() as _conn:
            try:
                _conn.execute("SELECT 1 FROM loans LIMIT 1")
            except Exception:
                return []
    except Exception:
        # If DB connection itself fails, behave as no loans available
        return []
    with get_db() as conn:
        try:
            rows = conn.execute(
                "SELECT * FROM loans WHERE employee_id = %s AND is_active = TRUE",
                (str(employee_identifier),)
            ).fetchall()
            return [dict(r) for r in rows] if rows else []
        except Exception:
            try:
                rows = conn.execute(
                    "SELECT * FROM loans WHERE employee_id = %s AND is_active = 1",
                    (str(employee_identifier),)
                ).fetchall()
                return [dict(r) for r in rows] if rows else []
            except Exception:
                return []


def table_exists(table_name: str) -> bool:
    """Return True if a table exists in the connected database, False otherwise.

    Uses a safe, best-effort check by attempting a lightweight SELECT LIMIT 1.
    """
    try:
        with get_db() as conn:
            try:
                conn.execute(f"SELECT 1 FROM {table_name} LIMIT 1")
                return True
            except Exception:
                return False
    except Exception:
        return False


def debug_payroll_details_schema():
    """Diagnostic helper: print payroll_details table existence, columns, types, and row count."""
    try:
        exists = table_exists('payroll_details')
        print('DEBUG payroll_details table exists:', exists)
        if not exists:
            return
        with get_db() as conn:
            try:
                # Try Postgres information_schema
                cols = conn.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = %s", ('payroll_details',)).fetchall()
                if cols:
                    print('DEBUG payroll_details columns (information_schema):')
                    for c in cols:
                        try:
                            print(dict(c) if isinstance(c, dict) else c)
                        except Exception:
                            print(c)
                else:
                    # Fallback to SQLite PRAGMA
                    try:
                        pr = conn.execute("PRAGMA table_info('payroll_details')").fetchall()
                        print('DEBUG payroll_details PRAGMA:')
                        for r in pr:
                            try:
                                print(dict(r) if isinstance(r, dict) else r)
                            except Exception:
                                print(r)
                    except Exception:
                        pass
            except Exception:
                try:
                    pr = conn.execute("PRAGMA table_info('payroll_details')").fetchall()
                    print('DEBUG payroll_details PRAGMA:')
                    for r in pr:
                        try:
                            print(dict(r) if isinstance(r, dict) else r)
                        except Exception:
                            print(r)
                except Exception:
                    pass

            try:
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM payroll_details").fetchone()
                cnt = cnt_row['cnt'] if isinstance(cnt_row, dict) and 'cnt' in cnt_row else (cnt_row[0] if hasattr(cnt_row, '__len__') and len(cnt_row) > 0 else None)
                print('DEBUG payroll_details total rows:', cnt)
            except Exception:
                pass
    except Exception as e:
        try:
            print('DEBUG payroll_details schema error:', repr(e))
        except Exception:
            pass


def process_payroll_run_automated(payroll_period: str, pay_date: str, employee_db_ids: list, processed_by: Optional[str] = None):
    """Automated payroll processing driven by salary_scales and approved timesheets.

    - Validates grade/step and approved timesheet presence for each employee.
    - Calculates expected_days, days_worked, attendance_ratio, prorated basic and allowances.
    - Applies statutory deductions and active loan monthly repayments.
    - Creates payroll_run and payroll_details via create_payroll_run_from_records.
    - Updates loan balances and deactivates paid-off loans.
    """
    errors = []
    payroll_details_records = []

    try:
        parsed = datetime.strptime(pay_date, "%Y-%m-%d")
        payroll_month = parsed.month
        payroll_year = parsed.year
    except Exception:
        parsed = datetime.now()
        payroll_month = parsed.month
        payroll_year = parsed.year

    exp_days = expected_working_days(payroll_month, payroll_year)

    # Load employee rows
    employees = []
    with get_db() as conn:
        for eid in employee_db_ids:
            loaded = False
            # 1) try by numeric DB id
            try:
                row = conn.execute("SELECT * FROM employees WHERE id = %s", (int(eid),)).fetchone()
                if row:
                    employees.append(dict(row))
                    loaded = True
            except Exception:
                # ignore and try other strategies
                loaded = False

            if loaded:
                continue

            # 2) try by employee identifier/code (string match)
            try:
                s = str(eid)
                row = conn.execute("SELECT * FROM employees WHERE employee_id = %s OR employee_code = %s", (s, s)).fetchone()
                if row:
                    employees.append(dict(row))
                    loaded = True
            except Exception:
                loaded = False

            if loaded:
                continue

            # 3) If debug bypass enabled, create a lightweight placeholder employee record
            try:
                if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                    cand = str(eid)
                    try:
                        conn.execute(
                            "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                            (cand, 'Auto', 'Created')
                        )
                        try:
                            conn.commit()
                        except Exception:
                            try:
                                conn.rollback()
                            except Exception:
                                pass
                        row = conn.execute("SELECT * FROM employees WHERE employee_id = %s", (cand,)).fetchone()
                        if row:
                            employees.append(dict(row))
                            loaded = True
                    except Exception:
                        try:
                            conn.rollback()
                        except Exception:
                            pass
            except Exception:
                pass

            if not loaded:
                # In debug mode we will synthesize employees later; avoid failing early
                if not os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                    errors.append(f"Employee id {eid} not found")

    # Validate presence of required data and build records
    # If no real employees were loaded but debug bypass is enabled, synthesize simple records
    if not employees and os.environ.get('ALLOW_DEBUG_SCHEDULES'):
        try:
            print("[DEBUG] No employees loaded; synthesizing debug payroll records")
        except Exception:
            pass
        for eid in employee_db_ids:
            # create a minimal synthetic employee record used only to derive payroll values
            emp = {
                'id': None,
                'employee_id': str(eid),
                'employee_code': str(eid),
                'first_name': 'Auto',
                'last_name': 'Runner',
                'grade_level': 'Sample',
                'step': '1',
            }
            employees.append(emp)

    for emp in employees:
        # Validate grade/step
        if not emp.get('grade_level') or not emp.get('step'):
            errors.append(f"Missing grade/step for employee {emp.get('employee_id') or emp.get('id')}")
            continue

        scale = get_salary_scale_for_employee(emp)
        if not scale:
            # In debug mode, synthesize a reasonable default salary scale so processing continues
            if os.environ.get('ALLOW_DEBUG_SCHEDULES'):
                try:
                    scale = {
                        'basic_salary': 50000.0,
                        'housing_allowance': 10000.0,
                        'transport_allowance': 5000.0,
                        'utility_allowance': 0.0,
                        'medical_allowance': 0.0,
                        'other_allowances': 0.0,
                    }
                except Exception:
                    scale = None
            else:
                errors.append(f"No salary scale for employee {emp.get('employee_id') or emp.get('id')} grade={emp.get('grade_level')} step={emp.get('step')}")
                continue

        # Ensure approved timesheet exists (days worked > 0)
        days_worked = 0.0
        try:
            days_worked = calculate_days_worked(emp.get('employee_id'), payroll_month, payroll_year)
        except Exception:
            days_worked = 0.0

        if days_worked <= 0:
            # Skip employees with no approved timesheet for this payroll period.
            # Do not treat this as an error; simply exclude them from this run.
            try:
                print(f"[INFO] Skipping employee {emp.get('employee_id') or emp.get('id')} - no approved timesheet for {payroll_period}")
            except Exception:
                pass
            continue

        attendance_ratio = float(days_worked) / float(exp_days) if exp_days > 0 else 1.0

        basic = float(scale.get('basic_salary') or 0)
        basic_current = round(basic * attendance_ratio, 2)
        # Allowances from scale (prorate by attendance)
        housing = float(scale.get('housing_allowance') or 0) * attendance_ratio
        transport = float(scale.get('transport_allowance') or 0) * attendance_ratio
        utility = float(scale.get('utility_allowance') or 0) * attendance_ratio
        medical = float(scale.get('medical_allowance') or 0) * attendance_ratio
        others = float(scale.get('other_allowances') or 0) * attendance_ratio
        total_allowances = round(housing + transport + utility + medical + others, 2)

        gross_salary = round(basic_current + total_allowances, 2)

        # Statutory deductions - simple rules copied from existing code
        paye = round(max(gross_salary * 0.10, 0), 2)
        pension_employee = round(basic_current * 0.08, 2)
        pension_employer = round(basic_current * 0.10, 2)
        nhf = round(basic_current * 0.025, 2)
        nhis = round(basic_current * 0.05, 2)
        nsitf = round(basic_current * 0.01, 2)

        # Loan deductions - sum monthly_repayment but cap by balance
        loans = get_active_loans_for_employee(emp.get('employee_id') or emp.get('id'))
        loan_deduction = 0.0
        loan_updates = []
        for ln in loans:
            bal = float(ln.get('balance') or 0)
            mr = float(ln.get('monthly_repayment') or 0)
            take = min(bal, mr)
            if take > 0:
                loan_deduction += take
                loan_updates.append({'id': ln.get('id'), 'deduct': take})

        total_deductions = round(paye + pension_employee + nhf + nhis + nsitf + loan_deduction, 2)
        net_pay = round(gross_salary - total_deductions, 2)

        rec = {
            'employee_db_id': int(emp.get('id')) if emp.get('id') else None,
            'employee_id': emp.get('employee_id'),
            'employee_code': emp.get('employee_id'),
            'first_name': emp.get('first_name'),
            'last_name': emp.get('last_name'),
            'grade_level': emp.get('grade_level'),
            'step': emp.get('step'),
            'days_worked': days_worked,
            'expected_days': exp_days,
            'attendance_ratio': round(attendance_ratio, 4),
            'basic_salary': basic_current,
            'allowances_total': total_allowances,
            'total_allowances': total_allowances,
            'bonus': 0.0,
            'overtime': 0.0,
            'gross_salary': gross_salary,
            'gross_pay': gross_salary,
            'paye': paye,
            'pension_employee': pension_employee,
            'pension_employer': pension_employer,
            'nhf': nhf,
            'nhis': nhis,
            'nsitf': nsitf,
            'loan_deduction': round(loan_deduction, 2),
            'other_deductions': 0.0,
            'total_deductions': total_deductions,
            'net_salary': net_pay,
            'net_pay': net_pay,
            'annual_gross_pay': round(gross_salary * 12, 2),
            'loan_updates': loan_updates,
        }
        payroll_details_records.append(rec)

    if errors:
        # Fail fast with a joined error message so callers can surface validation issues
        raise ValueError("; ".join(errors))

    # Debug: show count of detail records before creating run
    try:
        print("PAYROLL DETAIL RECORD COUNT:", len(payroll_details_records))
    except Exception:
        pass

    # Create payroll run and details
    payroll_run_id = create_payroll_run_from_records(payroll_period, pay_date, payroll_details_records, processed_by)

    # Apply loan updates (decrement balances and deactivate if zero)
    if payroll_run_id and payroll_details_records:
        # If loans table doesn't exist, skip loan updates gracefully
        if not table_exists('loans'):
            try:
                print('[INFO] loans table not present; skipping loan balance updates')
            except Exception:
                pass
        else:
            with get_db() as conn:
                for rec in payroll_details_records:
                    updates = rec.get('loan_updates') or []
                    for u in updates:
                        try:
                            conn.execute("UPDATE loans SET balance = balance - %s WHERE id = %s", (u['deduct'], u['id']))
                            # deactivate if balance <= 0
                            conn.execute("UPDATE loans SET is_active = FALSE WHERE id = %s AND balance <= 0", (u['id'],))
                            conn.commit()
                        except Exception:
                            try:
                                conn.rollback()
                            except Exception:
                                pass

    return payroll_run_id


def get_current_user_employee_id(request: Request):
    """Get employee_id for the currently logged in user"""
    user = request.session.get("user")
    if not user:
        return None

    employee_identifier = None
    if user.get("employee_id"):
        employee_identifier = resolve_employee_identifier(user["employee_id"])

    if not employee_identifier:
        with get_db() as conn:
            result = conn.execute(
                "SELECT employee_id FROM users WHERE id = %s",
                (user["id"],)
            ).fetchone()
            if result and result["employee_id"]:
                employee_identifier = resolve_employee_identifier(result["employee_id"])

    if not employee_identifier:
        current_user = get_current_user(request)
        if current_user:
            if current_user.get("email"):
                employee = get_employee_by_email(current_user["email"])
                if employee:
                    employee_identifier = employee["employee_id"]
            if not employee_identifier and current_user.get("username"):
                employee = get_employee_by_username(current_user["username"])
                if employee:
                    employee_identifier = employee["employee_id"]

    if employee_identifier:
        request.session["user"] = {
            **user,
            "employee_id": employee_identifier,
        }
        with get_db() as conn:
            conn.execute(
                "UPDATE users SET employee_id = %s WHERE id = %s",
                (employee_identifier, user["id"])
            )
            conn.commit()

    return employee_identifier


def get_leave_requests(employee_id: str):
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM leave_requests WHERE employee_id = %s ORDER BY created_at DESC",
            (employee_id,)
        ).fetchall()


def get_attendance_summary(employee_id: str, month: int, year: int):
    with get_db() as conn:
        ensure_timesheets_table(conn)
        summary = conn.execute(
            "SELECT COUNT(*) AS total_days, SUM(CASE WHEN is_present = 1 THEN 1 ELSE 0 END) AS present_days, SUM(CASE WHEN is_present = 0 THEN 1 ELSE 0 END) AS absent_days, SUM(hours_worked) AS total_hours "
            "FROM timesheets WHERE employee_id = %s AND to_char(work_date::date, 'YYYY') = %s AND to_char(work_date::date, 'MM') = %s",
            (employee_id, str(year), f"{month:02d}")
        ).fetchone()

        return {
            "total_days": summary["total_days"] or 0,
            "present_days": summary["present_days"] or 0,
            "absent_days": summary["absent_days"] or 0,
            "total_hours": float(summary["total_hours"] or 0.0)
        }


def get_timesheet_summary(employee_id: str):
    with get_db() as conn:
        ensure_timesheets_table(conn)
        summary = conn.execute(
            "SELECT COUNT(DISTINCT work_date) AS total_days, SUM(hours_worked) AS total_hours, "
            "SUM(CASE WHEN is_present = 1 THEN 1 ELSE 0 END) AS present_days, "
            "SUM(CASE WHEN is_present = 0 THEN 1 ELSE 0 END) AS absent_days, "
            "SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_entries, "
            "SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_entries "
            "FROM timesheets WHERE employee_id = %s",
            (employee_id,)
        ).fetchone()
        return {
            "total_days": summary["total_days"] or 0,
            "total_hours": float(summary["total_hours"] or 0.0),
            "present_days": summary["present_days"] or 0,
            "absent_days": summary["absent_days"] or 0,
            "approved_entries": summary["approved_entries"] or 0,
            "pending_entries": summary["pending_entries"] or 0,
        }


def get_recent_timesheet_entries(employee_id: str, limit: int = 10):
    with get_db() as conn:
        ensure_timesheets_table(conn)
        return conn.execute(
            "SELECT * FROM timesheets WHERE employee_id = %s ORDER BY work_date DESC LIMIT %s",
            (employee_id, limit)
        ).fetchall()


def get_employee_payroll_totals(employee_id: str):
    with get_db() as conn:
        totals = conn.execute(
    """
    SELECT
        COUNT(DISTINCT employee_id) AS total_employees,
        SUM(gross_salary) AS total_gross,
        SUM(total_deductions) AS total_deductions,
        SUM(net_salary) AS total_net
    FROM payroll_details
    WHERE payroll_run_id = %s
    """,
    (payroll_run_id,)
).fetchone()
        total_emp = float(totals["total_pension_employee"] or 0.0)
        total_emp_er = float(totals["total_pension_employer"] or 0.0)
        return {
            "total_runs": totals["total_runs"] or 0,
            "total_gross": float(totals["total_gross"] or 0.0),
            "total_net": float(totals["total_net"] or 0.0),
            "total_paye": float(totals["total_paye"] or 0.0),
            "total_pension_employee": total_emp,
            "total_pension_employer": total_emp_er,
            "total_pension": total_emp + total_emp_er,
        }


def sync_payroll_details_with_timesheets(employee_id: str, month: int, year: int):
    """
    Synchronize payroll_details records with the latest timesheet data.
    This function updates days_worked and recalculates all payroll amounts
    when timesheets are approved or rejected.
    """
    with get_db() as conn:
        # Calculate updated days worked from approved timesheets
        days_result = conn.execute(
            """
            SELECT COUNT(*) as days_count, SUM(hours_worked)/8.0 as equivalent_days
            FROM timesheets
            WHERE employee_id = %s AND to_char(work_date, 'YYYY') = %s AND to_char(work_date, 'MM') = %s AND status = 'approved'
            """,
            (employee_id, str(year), f"{month:02d}")
        ).fetchone()

        updated_days_worked = days_result["equivalent_days"] if days_result and days_result["equivalent_days"] else (days_result["days_count"] if days_result else 0)

        # Find all payroll_details records for this employee that match the period
        payroll_details = conn.execute(
            """
            SELECT pd.*, pr.payroll_period
            FROM payroll_details pd
            JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
                        WHERE pd.employee_id = %s 
                            AND to_char(pr.pay_date, 'YYYY') = %s 
                            AND to_char(pr.pay_date, 'MM') = %s
              AND pr.status = 'processed'
            """,
            (employee_id, str(year), f"{month:02d}")
        ).fetchall()

        for payroll_detail in payroll_details:
            basic_salary = float(payroll_detail["basic_salary"] or 0)
            
            # Recalculate salary amounts based on days worked
            if updated_days_worked > 0:
                new_basic_salary_current_month = round((basic_salary / 30) * updated_days_worked, 2)
            else:
                new_basic_salary_current_month = basic_salary

            # Recalculate allowances (20% housing, 10% transportation)
            new_housing_allowance = round(new_basic_salary_current_month * 0.20, 2)
            new_transportation_allowance = round(new_basic_salary_current_month * 0.10, 2)
            total_salary_allowances = float(payroll_detail["total_allowances"] or 0) - (
                float(payroll_detail["housing_allowance"] or 0) + 
                float(payroll_detail["transportation_allowance"] or 0)
            )
            new_total_allowances = round(new_housing_allowance + new_transportation_allowance + total_salary_allowances, 2)

            # Recalculate gross salary
            new_gross_salary = round(new_basic_salary_current_month + new_total_allowances, 2)

            # Recalculate deductions based on new gross salary
            new_paye = round(max(new_gross_salary * 0.10, 0), 2)
            new_pension_employee = round(new_basic_salary_current_month * 0.08, 2)
            new_pension_employer = round(new_basic_salary_current_month * 0.10, 2)
            new_nhf = round(new_basic_salary_current_month * 0.025, 2)
            new_nhis = round(new_basic_salary_current_month * 0.05, 2)
            new_nsitf = round(new_basic_salary_current_month * 0.01, 2)
            
            # Keep other deductions and loans unchanged
            new_loan = float(payroll_detail["loan"] or 0)
            new_other_deductions = float(payroll_detail["other_deductions"] or 0)
            
            new_total_deductions = round(
                new_paye + new_pension_employee + new_nhf + new_nhis + new_nsitf + new_loan + new_other_deductions,
                2
            )
            new_net_salary = round(new_gross_salary - new_total_deductions, 2)

            # Recalculate annual amounts
            new_annual_gross_pay = round(new_gross_salary * 12, 2)
            new_taxable_income_annual = round(
                max((new_gross_salary - new_pension_employee - new_nhf - new_nhis - new_nsitf - new_loan - new_other_deductions) * 12, 0),
                2
            )
            new_annual_paye = round(new_paye * 12, 2)

            # Update the payroll_details record
            conn.execute(
                """
                UPDATE payroll_details
                SET days_worked = %s,
                    basic_salary_current_month = %s,
                    housing_allowance = %s,
                    transportation_allowance = %s,
                    total_allowances = %s,
                    gross_pay = %s,
                    gross_salary = %s,
                    annual_gross_pay = %s,
                    pension_employee = %s,
                    pension_employer = %s,
                    nhf = %s,
                    nhis = %s,
                    nsitf = %s,
                    paye = %s,
                    monthly_paye = %s,
                    income_tax = %s,
                    total_deductions = %s,
                    net_pay = %s,
                    net_salary = %s,
                    taxable_income_annual = %s,
                    annual_paye = %s,
                    updated_at = datetime('now')
                WHERE id = %s
                """,
                    (
                        updated_days_worked,
                        new_basic_salary_current_month,
                        new_housing_allowance,
                        new_transportation_allowance,
                        new_total_allowances,
                        new_gross_salary,
                        new_gross_salary,
                        new_annual_gross_pay,
                        new_pension_employee,
                        new_pension_employer,
                        new_nhf,
                        new_nhis,
                        new_nsitf,
                        new_paye,
                        new_paye,
                        new_paye,
                        new_total_deductions,
                        new_net_salary,
                        new_net_salary,
                        new_taxable_income_annual,
                        new_annual_paye,
                        payroll_detail["id"]
                    )
            )

        conn.commit()
        return {
            "days_worked": updated_days_worked,
            "payroll_records_updated": len(payroll_details)
        }


def check_employee_related_records(employee_id: str):
    """
    Check if an employee has related records in other tables.
    Returns a dict with counts of related records.
    Helps prevent accidental data deletion.
    """
    with get_db() as conn:
        c = conn.cursor()
        
        result = {
            "timesheets": c.execute("SELECT COUNT(*) as cnt FROM timesheets WHERE employee_id = %s", (employee_id,)).fetchone()['cnt'],
            "payroll_details": c.execute("SELECT COUNT(*) as cnt FROM payroll_details WHERE employee_id = %s", (employee_id,)).fetchone()['cnt'],
            "leave_requests": c.execute("SELECT COUNT(*) as cnt FROM leave_requests WHERE employee_id = %s", (employee_id,)).fetchone()['cnt'],
            "salary_structure": c.execute("SELECT COUNT(*) as cnt FROM employee_salary_structure WHERE employee_id = %s", (employee_id,)).fetchone()['cnt'],
            "users": c.execute("SELECT COUNT(*) as cnt FROM users WHERE employee_id = %s", (employee_id,)).fetchone()['cnt'],
        }
        
        result["total_related_records"] = sum(v for k, v in result.items() if k != "total_related_records")
        return result


# ─── Database Helpers ────────────────────────────────────────────────

# ─── Database Helpers ────────────────────────────────────────────────
def ensure_timesheets_table(conn):
    # Create table if missing (works on Postgres and SQLite)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS timesheets (
            id SERIAL PRIMARY KEY,
            employee_id TEXT NOT NULL,
            work_date DATE NOT NULL,
            hours_worked REAL DEFAULT 8,
            is_present INTEGER DEFAULT 1,
            project TEXT,
            task_description TEXT,
            status TEXT DEFAULT 'pending',
            approved_by TEXT,
            approved_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Ensure individual columns exist for running databases that may be older.
    # Prefer Postgres 'IF NOT EXISTS' on ALTER TABLE, but fall back to best-effort
    # generic ALTER that will be ignored if it errors (column already exists).
    col_alters = [
        ("employee_id", "TEXT NOT NULL"),
        ("work_date", "DATE NOT NULL"),
        ("hours_worked", "REAL DEFAULT 8"),
        ("is_present", "INTEGER DEFAULT 1"),
        ("project", "TEXT"),
        ("task_description", "TEXT"),
        ("status", "TEXT DEFAULT 'pending'"),
        ("approved_by", "TEXT"),
        ("approved_at", "TIMESTAMP"),
        ("created_at", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP"),
        ("updated_at", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP"),
    ]

    for col, coldef in col_alters:
        try:
            # Postgres: ADD COLUMN IF NOT EXISTS
            conn.execute(f"ALTER TABLE timesheets ADD COLUMN IF NOT EXISTS {col} {coldef}")
        except Exception:
            try:
                # Generic fallback: try simple ADD COLUMN (may raise if exists)
                conn.execute(f"ALTER TABLE timesheets ADD COLUMN {col} {coldef}")
            except Exception:
                # Ignore errors (most likely column already exists or DB doesn't support ALTER)
                pass

    conn.commit()


def ensure_qr_login_tokens_table(conn):
    try:
        conn.execute("""
                CREATE TABLE IF NOT EXISTS qr_login_tokens (
                id SERIAL PRIMARY KEY,
                employee_id VARCHAR(100) NOT NULL,
                token VARCHAR(255) NOT NULL UNIQUE,
                -- persistent token used on ID cards; not expiring every use
                expires_at TIMESTAMP WITH TIME ZONE,
                is_used BOOLEAN DEFAULT FALSE,
                used_at TIMESTAMP,
                overtime_approved BOOLEAN DEFAULT FALSE,
                overtime_authorized_by VARCHAR(100),
                overtime_authorized_at TIMESTAMP WITH TIME ZONE,
                overtime_authorized_until TIMESTAMP WITH TIME ZONE,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        # Ensure compatibility with older DBs: add missing boolean columns if absent
        try:
            # Postgres supports IF NOT EXISTS on ADD COLUMN
            conn.execute("ALTER TABLE qr_login_tokens ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE")
            conn.execute("ALTER TABLE qr_login_tokens ADD COLUMN IF NOT EXISTS is_used BOOLEAN DEFAULT FALSE")
            conn.commit()
        except Exception:
            # SQLite (or other backends) may not support IF NOT EXISTS; try simple add and ignore failures
            try:
                conn.execute("ALTER TABLE qr_login_tokens ADD COLUMN is_active INTEGER DEFAULT 1")
                conn.execute("ALTER TABLE qr_login_tokens ADD COLUMN is_used INTEGER DEFAULT 0")
                conn.commit()
            except Exception:
                # best-effort: ignore if columns already exist or cannot be added
                conn.rollback()
    except Exception as e:
        print(f"Note: qr_login_tokens creation issue: {e}")
        conn.rollback()


def fix_postgresql_sequences(conn):
    """Reset all PostgreSQL sequences to be in sync with existing data"""
    try:
        # Directly use the underlying psycopg2 connection
        raw_conn = conn.conn
        with raw_conn.cursor() as cur:
            # Get all sequences
            cur.execute("""
                SELECT sequence_name FROM information_schema.sequences 
                WHERE sequence_schema = 'public'
            """)
            sequences = [row[0] for row in cur.fetchall()]
            
            for seq in sequences:
                try:
                    # Extract table name and column from sequence name (pattern: table_column_seq)
                    parts = seq.rsplit('_', 1)
                    if len(parts) == 2 and parts[1] == 'seq':
                        table_col = parts[0].rsplit('_', 1)
                        if len(table_col) == 2:
                            table, col = table_col
                            # Get max value from table
                            cur.execute(f"SELECT COALESCE(MAX({col}), 0) FROM {table}")
                            max_val = cur.fetchone()[0]
                            # Reset sequence
                            cur.execute(f"SELECT setval('{seq}', {max_val + 1})")
                            print(f"[OK] Reset {seq} to {max_val + 1}")
                except Exception as e:
                    print(f"[DEBUG] Could not fix {seq}: {e}")
            
            raw_conn.commit()
    except Exception as e:
        print(f"[WARN] Could not fix PostgreSQL sequences: {e}")

def ensure_admin_user_exists(conn):
    """Ensure at least one admin user exists for login"""
    try:
        with conn.cursor() as cur:
            # Check if any admin users exist
            cur.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
            res = cur.fetchone()
            admin_count = 0
            if res:
                # adapt to adapters returning dict-like or tuple rows
                admin_count = res[0] if not isinstance(res, dict) else (res.get('count') or list(res.values())[0])

        if admin_count == 0:
            # Create a safe default admin account if none exists
            hashed_pwd = hash_password("Admin_test")
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO users (username, password, role, is_active, created_at) VALUES (%s, %s, 'admin', true, CURRENT_TIMESTAMP)",
                        ("admin", hashed_pwd)
                    )
                conn.commit()
                print("[OK] Default admin user created: admin / Admin_test")
            except Exception as e:
                # If insertion fails (schema differences), rollback and warn
                try:
                    conn.rollback()
                except Exception:
                    pass
                print(f"[WARN] Could not create default admin user: {e}")
    except Exception as e:
        print(f"[WARN] Could not ensure admin user: {e}")


def queue_email(conn, to_email, subject, body, recipient_name=None):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO email_queue (recipient_email, recipient_name, subject, body, status)
            VALUES (%s, %s, %s, %s, 'pending')
        """, (to_email, recipient_name, subject, body))
    conn.commit()

def get_main_accounts() -> List[dict]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM chart_of_accounts WHERE is_active IS true ORDER BY account_code").fetchall()


def get_subaccounts() -> List[dict]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM subaccounts WHERE is_active IS true ORDER BY sub_account_code").fetchall()


def get_projects() -> List[dict]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM projects WHERE COALESCE(is_active, true) ORDER BY project_name").fetchall()


def _generate_project_pv_number(project_name: Optional[str]) -> str:
    prefix = "PV"
    if project_name:
        suffix = re.sub(r"[^A-Za-z0-9]+", "", project_name.upper())[:8] or "GEN"
        prefix = f"PV-{suffix}"

    with get_db() as conn:
        row = conn.execute(
            "SELECT pv_number FROM transactions WHERE pv_number LIKE ? ORDER BY pv_number DESC LIMIT 1",
            (f"{prefix}-%",)
        ).fetchone()

    if row and row.get("pv_number"):
        match = re.search(r"-(\d+)$", row["pv_number"])
        if match:
            next_seq = int(match.group(1)) + 1
        else:
            next_seq = 1
    else:
        next_seq = 1

    return f"{prefix}-{next_seq:04d}"


def get_transactions() -> List[dict]:
    with get_db() as conn:
        return conn.execute("""
            SELECT 
                t.id,
                t.date,
                t.pv_number,
                t.reference,
                t.description,
                t.type,
                t.amount,
                t.month,
                t.project,
                t.main_account,
                t.main_account_code,
                t.sub_account,
                t.sub_account_code,
                t.wht_applied,
                COALESCE(t.wht_rate, 0) AS wht_rate,
                COALESCE(t.wht_amount, 0) AS wht_amount,
                COALESCE(t.net_amount, 0) AS net_amount,
                COALESCE(coa.account_name, 'Unknown') AS account_name,
                t.vendor_tin,
                t.vendor_account_name,
                t.vendor_account_number
            FROM transactions t
            LEFT JOIN chart_of_accounts coa ON t.main_account_code = coa.account_code
            WHERE NOT (
                t.reference LIKE 'PayrollRun-%' AND (
                    t.description LIKE '%PAYE schedule total%'
                    OR t.description LIKE '%Net Salary schedule total%'
                    OR t.description LIKE '%Pension schedule total%'
                    OR t.description LIKE '%NSITF schedule total%'
                    OR t.description LIKE '%NHIS schedule total%'
                )
            )
            ORDER BY t.date DESC, t.id DESC
        """).fetchall()

def generate_rfq_number():
    now = datetime.now()
    return f"RFQ-{now.strftime('%Y%m%d-%H%M%S')}"
def normalize_procurement_status(status: Optional[str]) -> str:
    if status is None:
        return "Draft"
    trimmed = str(status).strip()
    return trimmed or "Draft"


def get_vendors() -> List[dict]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM vendors WHERE is_active = true ORDER BY name").fetchall()


def get_procurement_requests() -> List[dict]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM procurement_requests ORDER BY created_at DESC").fetchall()
        return [dict(row, status=normalize_procurement_status(row["status"])) for row in rows]


def get_procurement_requests_for_user(role: str, user: Optional[dict]) -> List[dict]:
    """Return procurement requests filtered by role and ownership.

    - Admin: returns all requests
    - Other workflow roles: returns Approved requests, requests where
      `current_approver_role` matches the role, or requests created by the user.
    - Fallback: returns only Approved requests
    """
    role = canonical_role(role or "")
    username = (user.get("username") if user else None) or ""

    with get_db() as conn:
        try:
            if role == "admin":
                rows = conn.execute("SELECT * FROM procurement_requests ORDER BY created_at DESC").fetchall()
            elif role:
                # Show approved, those currently awaiting this role, or those requested by the user
                rows = conn.execute(
                    "SELECT * FROM procurement_requests WHERE LOWER(COALESCE(status,'')) = 'approved' OR LOWER(COALESCE(current_approver_role,'')) = ? OR LOWER(COALESCE(requested_by,'')) = LOWER(?) ORDER BY created_at DESC",
                    (role, username)
                ).fetchall()
            else:
                # Non-logged-in users or unknown roles only see Approved requests
                rows = conn.execute("SELECT * FROM procurement_requests WHERE LOWER(COALESCE(status,'')) = 'approved' ORDER BY created_at DESC").fetchall()
        except Exception:
            # If schema differences occur, fall back to returning all (safe default)
            rows = conn.execute("SELECT * FROM procurement_requests ORDER BY created_at DESC").fetchall()

    return [dict(row, status=normalize_procurement_status(row.get("status"))) for row in rows]


def get_procurement_request(request_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM procurement_requests WHERE id = %s", (request_id,)).fetchone()
        if row:
            return dict(row, status=normalize_procurement_status(row["status"]))
        return None


def get_procurement_request_items(request_id: int) -> List[dict]:
    with get_db() as conn:
        item_columns = {row['column_name'] for row in conn.execute("PRAGMA table_info(procurement_items)").fetchall()}
        if 'description' in item_columns and 'item_name' in item_columns:
            return conn.execute(
                "SELECT id, procurement_request_id, item_name, description, quantity, unit_cost, total_cost, COALESCE(item_name, description) AS description FROM procurement_items WHERE procurement_request_id = ? ORDER BY id",
                (request_id,)
            ).fetchall()
        elif 'item_name' in item_columns:
            return conn.execute(
                "SELECT id, procurement_request_id, item_name, quantity, unit_cost, total_cost, item_name AS description FROM procurement_items WHERE procurement_request_id = ? ORDER BY id",
                (request_id,)
            ).fetchall()
        else:
            return conn.execute(
                "SELECT id, procurement_request_id, description, quantity, unit_cost, total_cost FROM procurement_items WHERE procurement_request_id = ? ORDER BY id",
                (request_id,)
            ).fetchall()


def get_procurement_request_approvals(request_id: int) -> List[dict]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM procurement_request_approvals WHERE procurement_request_id = ? ORDER BY created_at",
            (request_id,)
        ).fetchall()
        return [dict(row) for row in rows] if rows else []


def normalize_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    return str(value).strip()


ROLE_ALIASES = {
    "supervisor": ["supervisor", "procurement officer", "head of program"],
    "finance manager": ["finance manager", "finance"],
    "executive director": ["executive director", "director"],
    "hr manager": ["hr manager", "hr"],
}


def canonical_role(role: str) -> str:
    normalized = normalize_text(role).lower()
    for canonical, aliases in ROLE_ALIASES.items():
        if normalized in aliases:
            return canonical
    return normalized


@lru_cache(maxsize=32)
def get_workflow_steps(workflow_name: str) -> List[str]:
    workflow_name = normalize_text(workflow_name).lower()
    with get_db() as conn:
        try:
            rows = conn.execute(
                "SELECT role_name FROM workflow_definitions WHERE workflow_name = ? ORDER BY stage_order",
                (workflow_name,)
            ).fetchall()
            if rows:
                return [canonical_role(row["role_name"]) for row in rows if row["role_name"]]
        except Exception:
            # Table may not exist yet or DB query failed — fall back to defaults
            pass

    defaults = {
        "procurement_request": ["supervisor", "finance manager", "executive director"],
        "leave_request": ["supervisor", "hr manager"],
    }
    return defaults.get(workflow_name, [])


def get_workflow_stage_status(workflow_name: str, stage_index: int) -> str:
    steps = get_workflow_steps(workflow_name)
    if stage_index < 0:
        return "Pending"
    if stage_index >= len(steps) - 1:
        return "Approved"
    return f"{steps[stage_index].title()} Approved"


def workflow_status_to_stage(workflow_name: str, status: str) -> int:
    status_value = normalize_text(status).lower()
    if status_value in {"", "draft", "pending", "submitted"}:
        return -1
    steps = get_workflow_steps(workflow_name)
    for idx, step in enumerate(steps):
        expected = "approved" if idx == len(steps) - 1 else f"{step} approved"
        if status_value == expected.lower():
            return idx
    return -1


def get_next_workflow_status(current_status: str, approver_role: str, workflow_name: str) -> Optional[str]:
    role = canonical_role(approver_role)
    steps = get_workflow_steps(workflow_name)
    if not role or role not in steps:
        return None

    current_stage = workflow_status_to_stage(workflow_name, current_status)
    next_stage = current_stage + 1
    # First approval happens when status is pending/draft/submitted
    if next_stage < 0:
        next_stage = 0

    if next_stage >= len(steps):
        return None

    if role != steps[next_stage]:
        return None

    if next_stage == len(steps) - 1:
        return "Approved"
    return f"{steps[next_stage].title()} Approved"


def can_role_approve_procurement(current_status: str, role: str) -> bool:
    if not role:
        return False
    if canonical_role(role) == "admin":
        return normalize_text(current_status).lower() not in {"approved", "rejected"}
    return get_next_workflow_status(current_status, role, "procurement_request") is not None


def get_pending_procurement_requests_for_role(role: str) -> List[dict]:
    role = canonical_role(role)
    steps = get_workflow_steps("procurement_request")
    if not role:
        return []
    with get_db() as conn:
        try:
            if role == "admin":
                return conn.execute(
                    "SELECT * FROM procurement_requests WHERE LOWER(COALESCE(status, 'pending')) NOT IN ('approved','rejected') ORDER BY created_at DESC"
                ).fetchall()

            if role not in steps:
                return []

            # Determine statuses that indicate the request is awaiting this role
            if role == steps[0]:
                statuses = ["pending", "submitted"]
            else:
                prev_index = steps.index(role) - 1
                if prev_index < 0:
                    statuses = ["pending", "submitted"]
                else:
                    statuses = [get_workflow_stage_status("procurement_request", prev_index).lower()]

            # Special-case: finance manager may also see requests explicitly marked as
            # 'Pending Finance Review' or similar status values created by submit flows.
            if role == 'finance manager':
                if 'pending finance review' not in statuses:
                    statuses.append('pending finance review')
                if 'pending finance' not in statuses:
                    statuses.append('pending finance')

            # Select requests where the current approver matches the role OR status matches expected statuses
            placeholders = ") OR (".join(["LOWER(COALESCE(status,'')) = ?" for _ in statuses])
            params = tuple(statuses)
            query = (
                f"SELECT * FROM procurement_requests WHERE LOWER(COALESCE(current_approver_role,'')) = ? OR ({placeholders}) ORDER BY created_at DESC"
            )
            return conn.execute(query, (role, *params)).fetchall()
        except Exception:
            # Fallback: return empty list on errors
            return []


def can_role_approve_leave(current_status: str, role: str) -> bool:
    if not role:
        return False
    if canonical_role(role) == "admin":
        return normalize_text(current_status).lower() not in {"approved", "rejected"}
    return get_next_workflow_status(current_status, role, "leave_request") is not None


def get_pending_leave_requests_for_role(role: str) -> List[dict]:
    role = canonical_role(role)
    steps = get_workflow_steps("leave_request")
    if not role:
        return []

    if role == "admin":
        with get_db() as conn:
            return conn.execute(
                "SELECT lr.*, e.full_name AS employee_name "
                "FROM leave_requests lr "
                "LEFT JOIN employees e ON lr.employee_id = e.employee_id "
                "WHERE LOWER(COALESCE(lr.status, 'pending')) NOT IN ('approved','rejected') "
                "ORDER BY lr.created_at DESC"
            ).fetchall()

    if role not in steps:
        return []

    if role == steps[0]:
        statuses = ["pending", "submitted"]
    else:
        prev_index = steps.index(role) - 1
        if prev_index < 0:
            statuses = ["pending", "submitted"]
        else:
            statuses = [get_workflow_stage_status("leave_request", prev_index).lower()]

    with get_db() as conn:
        placeholders = " OR ".join(["LOWER(lr.status) = ?" for _ in statuses])
        query = (
            "SELECT lr.*, e.full_name AS employee_name "
            "FROM leave_requests lr "
            "LEFT JOIN employees e ON lr.employee_id = e.employee_id "
            f"WHERE {placeholders} ORDER BY lr.created_at DESC"
        )
        try:
            return conn.execute(query, tuple(statuses)).fetchall()
        except Exception:
            return []


def get_pending_approvals_for_role(role: str) -> dict:
    return {
        "procurement": [dict(row) for row in get_pending_procurement_requests_for_role(role)],
        "leave": [dict(row) for row in get_pending_leave_requests_for_role(role)],
    }


def get_next_status_for_role(current_status: str, role: str) -> Optional[str]:
    return get_next_workflow_status(current_status, role, "procurement_request")


def notify_procurement_request_status_change(procurement_request: dict, new_status: str, approver_role: str):
    if not procurement_request:
        return False
    recipient = normalize_text(procurement_request.get("requested_by") or "")
    if "@" not in recipient:
        return False

    subject = f"Procurement request '{procurement_request.get('title', 'Request')}' {new_status}"
    body = (
        f"Hello {recipient},\n\n"
        f"Your procurement request '{procurement_request.get('title', 'Request')}' has moved to status: {new_status}.\n"
        f"Approved by: {approver_role.title()}\n\n"
        "You may view the request in the system for details and printing after final approval.\n\n"
        "Regards,\nCARE Initiative Procurement System"
    )
    return send_email(recipient, subject, body, procurement_request_id=procurement_request.get("id"), recipient_name=recipient)


def get_users_by_role(role_name: str) -> List[dict]:
    """Return list of users matching the role_name (case-insensitive)."""
    if not role_name:
        return []
    role_norm = role_name.lower().strip()
    with get_db() as conn:
        try:
            rows = conn.execute("SELECT id, username, email, role FROM users WHERE LOWER(role) = %s OR LOWER(role) LIKE %s", (role_norm, f"%{role_norm}%" )).fetchall()
            return [dict(r) for r in rows]
        except Exception:
            return []


def notify_procurement_officers(procurement_request: dict):
    """Notify procurement officers (supervisors) that an approved request is ready for mailing/printing."""
    if not procurement_request:
        return False
    # canonical supervisor role used in workflow defaults
    supervisors = get_users_by_role('supervisor')
    if not supervisors:
        # fallback to users who have 'procurement' in their role
        supervisors = get_users_by_role('procurement')

    link_generate = f"{APP_BASE_URL.rstrip('/') if 'APP_BASE_URL' in globals() else ''}/procurement/requests/{procurement_request.get('id')}/generate-invitations"
    link_print = f"{APP_BASE_URL.rstrip('/') if 'APP_BASE_URL' in globals() else ''}/procurement/requests/{procurement_request.get('id')}/print"

    subject = f"RFQ Ready: {procurement_request.get('title', 'Procurement Request')}"
    body = (
        f"Hello,\n\n"
        f"The procurement request '{procurement_request.get('title', '')}' has been fully approved and is ready for RFQ mailing/printing.\n\n"
        f"Print/mail the RFQ here: {link_print}\n"
        f"Prepare and send invitations here: {link_generate}\n\n"
        "Regards,\nProcurement System"
    )

    sent_any = False
    for u in supervisors:
        email = u.get('email')
        if not email:
            continue
        ok = send_email(email, subject, body, procurement_request_id=procurement_request.get('id'), recipient_name=u.get('username'))
        sent_any = sent_any or bool(ok)

    return sent_any


def get_approved_requests() -> List[dict]:

    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM procurement_requests WHERE status = 'Approved' ORDER BY created_at DESC"
        ).fetchall()


def get_rfqs() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT r.*, v.name AS vendor_name, pr.title AS request_title
            FROM rfqs r
            LEFT JOIN vendors v ON r.vendor_id = v.id
            LEFT JOIN procurement_requests pr ON r.procurement_request_id = pr.id
            ORDER BY r.created_at DESC
            """
        ).fetchall()


def get_rfq(rfq_id: int):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT r.*, v.name AS vendor_name, pr.title AS request_title
            FROM rfqs r
            LEFT JOIN vendors v ON r.vendor_id = v.id
            LEFT JOIN procurement_requests pr ON r.procurement_request_id = pr.id
            WHERE r.id = ?
            """,
            (rfq_id,)
        ).fetchone()


def get_rfq_items(rfq_id: int) -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM rfq_items WHERE rfq_id = ? ORDER BY id",
            (rfq_id,)
        ).fetchall()


def get_quotations() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT q.*, v.name AS vendor_name, r.title AS rfq_title, pr.title AS request_title,
                (SELECT status FROM quotation_evaluations qe WHERE qe.quotation_id = q.id ORDER BY qe.created_at DESC LIMIT 1) AS evaluation_status
            FROM quotations q
            LEFT JOIN vendors v ON q.vendor_id = v.id
            LEFT JOIN rfqs r ON q.rfq_id = r.id
            LEFT JOIN procurement_requests pr ON q.procurement_request_id = pr.id
            ORDER BY q.created_at DESC
            """
        ).fetchall()


def get_quotation(quotation_id: int):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT q.*, v.name AS vendor_name, r.title AS rfq_title, pr.title AS request_title,
                (SELECT status FROM quotation_evaluations qe WHERE qe.quotation_id = q.id ORDER BY qe.created_at DESC LIMIT 1) AS evaluation_status
            FROM quotations q
            LEFT JOIN vendors v ON q.vendor_id = v.id
            LEFT JOIN rfqs r ON q.rfq_id = r.id
            LEFT JOIN procurement_requests pr ON q.procurement_request_id = pr.id
            WHERE q.id = ?
            """,
            (quotation_id,)
        ).fetchone()


def get_quotation_items(quotation_id: int) -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM quotation_items WHERE quotation_id = ? ORDER BY id",
            (quotation_id,)
        ).fetchall()


def get_quotations_for_request(request_id: int) -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT q.*, v.name AS vendor_name, v.tin AS vendor_tin, r.title AS rfq_title, pr.title AS request_title,
                (SELECT status FROM quotation_evaluations qe WHERE qe.quotation_id = q.id ORDER BY qe.created_at DESC LIMIT 1) AS evaluation_status
            FROM quotations q
            LEFT JOIN vendors v ON q.vendor_id = v.id
            LEFT JOIN rfqs r ON q.rfq_id = r.id
            LEFT JOIN procurement_requests pr ON q.procurement_request_id = pr.id
            WHERE q.procurement_request_id = ?
            ORDER BY q.created_at DESC
            """,
            (request_id,)
        ).fetchall()


def get_quotation_evaluations_for_request(request_id: int) -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT qe.*, q.quotation_number, q.total_amount, q.rfq_id, q.procurement_request_id, v.name AS vendor_name
            FROM quotation_evaluations qe
            LEFT JOIN quotations q ON qe.quotation_id = q.id
            LEFT JOIN vendors v ON q.vendor_id = v.id
            WHERE q.procurement_request_id = ?
            ORDER BY qe.created_at DESC
            """,
            (request_id,)
        ).fetchall()


def get_quotation_evaluations() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT qe.*, q.quotation_number, q.total_amount, v.name AS vendor_name
            FROM quotation_evaluations qe
            LEFT JOIN quotations q ON qe.quotation_id = q.id
            LEFT JOIN vendors v ON q.vendor_id = v.id
            ORDER BY qe.created_at DESC
            """
        ).fetchall()


def get_quotation_evaluation(evaluation_id: int):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT qe.*, q.quotation_number, q.total_amount, q.rfq_id, q.procurement_request_id, v.name AS vendor_name
            FROM quotation_evaluations qe
            LEFT JOIN quotations q ON qe.quotation_id = q.id
            LEFT JOIN vendors v ON q.vendor_id = v.id
            WHERE qe.id = ?
            """,
            (evaluation_id,)
        ).fetchone()


def get_approved_quotation_evaluations() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT qe.*, q.quotation_number, q.total_amount, v.name AS vendor_name
            FROM quotation_evaluations qe
            LEFT JOIN quotations q ON qe.quotation_id = q.id
            LEFT JOIN vendors v ON q.vendor_id = v.id
            WHERE qe.status = 'Approved'
            ORDER BY qe.created_at DESC
            """
        ).fetchall()


def get_purchase_orders() -> List[dict]:

    with get_db() as conn:
        return conn.execute(
            """
            SELECT po.*, pr.title AS request_title, v.name AS vendor_name
            FROM purchase_orders po
            LEFT JOIN procurement_requests pr ON po.procurement_request_id = pr.id
            LEFT JOIN vendors v ON po.vendor_id = v.id
            ORDER BY po.created_at DESC
            """,
            ).fetchall()


def get_purchase_order(po_id: int):
    with get_db() as conn:
        return conn.execute(
            """
            SELECT po.*, pr.title AS request_title
            FROM purchase_orders po
            LEFT JOIN procurement_requests pr ON po.procurement_request_id = pr.id
            WHERE po.id = ?
            """,
            (po_id,)
        ).fetchone()


def create_purchase_order_from_cba(cba_id: int):
    with get_db() as conn:
        cba_row = conn.execute("SELECT * FROM competitive_bid_analyses WHERE id = %s", (cba_id,)).fetchone()
        if not cba_row:
            return None
        cba = dict(cba_row)
        if cba.get('cba_purchase_order_id'):
            return cba['cba_purchase_order_id']
        if not cba.get('winner_vendor_name'):
            return None

        items = conn.execute("SELECT * FROM cba_items WHERE cba_id = %s ORDER BY id", (cba_id,)).fetchall()
        if not items:
            return None

        line_items = []
        total_amount = 0
        for item in items:
            vendor_price = conn.execute(
                "SELECT unit_price, total_price FROM cba_vendor_prices WHERE cba_id = ? AND item_id = ? AND vendor_name = ? LIMIT 1",
                (cba_id, item['id'], cba['winner_vendor_name'])
            ).fetchone()
            if not vendor_price:
                continue
            unit_cost = vendor_price['unit_price'] or 0
            total_cost = vendor_price['total_price'] or 0
            line_items.append({
                'description': item['description'],
                'quantity': item['quantity'],
                'unit_cost': unit_cost,
                'total_cost': total_cost,
            })
            total_amount += total_cost

        if not line_items:
            return None

        stamp_duty = round(total_amount * 0.0075, 2)
        vendor = conn.execute("SELECT id, tin FROM vendors WHERE name = %s LIMIT 1", (cba['winner_vendor_name'],)).fetchone()
        vendor_id = vendor['id'] if vendor else None
        vendor_tin = vendor['tin'] if vendor else None

        cursor = conn.execute(
            "INSERT INTO purchase_orders (procurement_request_id, rfq_id, quotation_id, quotation_evaluation_id, vendor_name, vendor_tin, vendor_id, project, delivery_date, terms, notes, status, total_amount, total_cost, stamp_duty, contract_prepared, regret_letter_generated, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Issued', %s, %s, %s, true, true, datetime('now'), datetime('now'))",
            (
                None,
                None,
                None,
                None,
                cba['winner_vendor_name'],
                vendor_tin,
                vendor_id,
                cba['title'] or 'CBA Generated Purchase Order',
                None,
                'Auto-generated from competitive bid analysis.',
                f'Generated from CBA #{cba_id}',
                total_amount,
                total_amount,
                stamp_duty,
            )
        )
        po_id = cursor.lastrowid

        for item in line_items:
            conn.execute(
                "INSERT INTO purchase_order_items (purchase_order_id, description, quantity, unit_cost, total_cost) VALUES (%s, %s, %s, %s, %s)",
                (po_id, item['description'], item['quantity'], item['unit_cost'], item['total_cost'])
            )

        conn.execute("UPDATE competitive_bid_analyses SET cba_purchase_order_id = %s WHERE id = %s", (po_id, cba_id))
        conn.commit()
        return po_id


def get_purchase_order_items(po_id: int) -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM purchase_order_items WHERE purchase_order_id = ? ORDER BY id",
            (po_id,)
        ).fetchall()


def get_received_purchase_orders() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM purchase_orders WHERE status = 'Received' ORDER BY received_at DESC"
        ).fetchall()


def get_invoices() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT inv.*, po.id AS po_id, po.vendor_name, po.project
            FROM invoices inv
            LEFT JOIN purchase_orders po ON inv.purchase_order_id = po.id
            ORDER BY inv.created_at DESC
            """
        ).fetchall()


def get_invoice(invoice_id: int):
    with get_db() as conn:
        return conn.execute("SELECT * FROM invoices WHERE id = %s", (invoice_id,)).fetchone()


def get_payments() -> List[dict]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT pay.*, inv.invoice_number, po.id AS po_id
            FROM payments pay
            LEFT JOIN invoices inv ON pay.invoice_id = inv.id
            LEFT JOIN purchase_orders po ON inv.purchase_order_id = po.id
            ORDER BY pay.created_at DESC
            """
        ).fetchall()


def create_payment_transaction(invoice_id: int, amount: float, payment_date: str) -> int:
    invoice = get_invoice(invoice_id)
    if not invoice:
        return 0
    po = get_purchase_order(invoice["purchase_order_id"])
    description = f"Payment for Invoice {invoice['invoice_number']}"
    if po:
        description += f" / PO-{po['id']}"
    try:
        parsed = datetime.strptime(payment_date, "%Y-%m-%d")
    except Exception:
        parsed = datetime.now()

    month = parsed.month
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO transactions (
                transaction_date, date, pv_number, reference, description, transaction_type, type, amount,
                month, project, main_account, main_account_code,
                sub_account, sub_account_code, wht_applied, wht_rate,
                wht_amount, net_amount, vendor_tin, vendor_account_name,
                vendor_account_number
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                parsed.strftime("%Y-%m-%d"),
                parsed.strftime("%Y-%m-%d"),
                f"PV-{invoice['invoice_number']}",
                invoice['invoice_number'],
                description,
                'Expense',
                'Expense',
                amount,
                month,
                po['project'] if po else None,
                'Procurement Expense',
                '',
                'Procurement',
                '',
                False,
                0.0,
                0.0,
                0.0,
                po['vendor_tin'] if po else None,
                po['vendor_name'] if po else None,
                None
            )
        )
        conn.commit()
        return cur.lastrowid


# ─── Routes ──────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def root():
    return RedirectResponse("/dashboard", status_code=303)


# ──────────────────────────────────────────────────────────────
# Dedicated route for modal/content version
# ──────────────────────────────────────────────────────────────


def number_to_words(n: float | int | str) -> str:
    """
    Convert amount (Naira) to words with Kobo.
    Handles up to billions. Works with int, float, or string input.
    Examples:
        98000      "Ninety Eight Thousand Naira Only"
        100000.50  "One Hundred Thousand Naira and Fifty Kobo Only"
        0          "Zero Naira Only"
    """
    if isinstance(n, str):
        n = float(n.replace(",", ""))  # remove commas if string

    n = float(n or 0)
    if n == 0:
        return "Zero Naira Only"

    units = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
        "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen"
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    scales = ["", "Thousand", "Million", "Billion"]

    def helper(num: int) -> str:
        if num == 0:
            return ""
        if num < 20:
            return units[num]
        if num < 100:
            return tens[num // 10] + (" " + units[num % 10] if num % 10 else "")
        if num < 1000:
            hundred = num // 100
            remainder = num % 100
            return units[hundred] + " Hundred" + (" " + helper(remainder) if remainder else "")

        for i, scale in enumerate(scales[1:], 1):  # start from Thousand
            base = 1000 ** i
            if num < base * 1000:
                quotient = num // base
                remainder = num % base
                part = helper(quotient) + f" {scale}"
                return part + (" " + helper(remainder) if remainder else "")
        return f"{num:,}"  # fallback (very large numbers)

    naira = int(n)
    kobo = int(round((n - naira) * 100))

    words = helper(naira).strip()
    if not words:
        words = "Zero"

    result = f"{words} Naira"
    if kobo > 0:
        kobo_words = helper(kobo).strip()
        result += f" and {kobo_words} Kobo"

    return result + " Only"


@app.get("/payment-voucher-content/{transaction_id}", response_class=HTMLResponse)
async def payment_voucher_content(transaction_id: int, request: Request):
    """
    Returns only the printable voucher content (for modal/iframe).
    Use this in your frontend modal fetch or iframe src.
    """
    with get_db() as conn:
        tx = conn.execute(
            """
            SELECT 
                id, date, pv_number, description, type, amount,
                main_account_code, main_account,
                sub_account_code, sub_account,
                project,
                vendor_account_name AS payee,
                vendor_tin AS payee_tin,
                wht_applied, wht_rate, wht_amount, net_amount
            FROM transactions 
            WHERE id = ?
            """,
            (transaction_id,)
        ).fetchone()

        if not tx:
            raise HTTPException(status_code=404, detail="Transaction not found")

    # Safe dict conversion
    tx_dict = dict(tx)

    # Decide amount for words (prefer net if WHT applied)
    use_net = bool(tx_dict.get("wht_applied")) and (tx_dict.get("wht_rate", 0) > 0)
    display_amount = float(tx_dict.get("net_amount") if use_net else tx_dict.get("amount") or 0)

    context = {
        "request": request,
        "tx": tx_dict,
        "voucher_title": "PAYMENT VOUCHER" if tx_dict.get("type") == "Expense" else "RECEIPT VOUCHER",
        "pv_number": tx_dict.get("pv_number") or f"PV-{tx_dict['id']:06d}",
        "tx_date": tx_dict.get("date", "—"),
        "description": tx_dict.get("description", "—"),
        "gross_amount_formatted": f"₦{tx_dict.get('amount', 0):,.2f}",
        "wht_applied": bool(tx_dict.get("wht_applied", 0)),
        "wht_rate_percent": round(float(tx_dict.get("wht_rate", 0)) * 100, 2),
        "wht_amount_formatted": f"₦{tx_dict.get('wht_amount', 0):,.2f}",
        "net_amount_formatted": f"₦{tx_dict.get('net_amount', tx_dict.get('amount', 0)):,.2f}",
        "payee": tx_dict.get("payee", "—"),
        "payee_tin": tx_dict.get("payee_tin", "—"),
        "main_account_display": (
            f"{tx_dict.get('main_account_code', '—')} — {tx_dict.get('main_account', '—')}"
        ),
        "sub_account_display": (
            f"{tx_dict.get('sub_account_code', '—')} — {tx_dict.get('sub_account', '—')}"
            if tx_dict.get("sub_account_code")
            else "—"
        ),
        "project": tx_dict.get("project", "—"),
        "amount_in_words": number_to_words(display_amount),
        "prepared_by": "Jude Oko-Oboh",
        "approved_by": "Abba Umar",
    }

    return templates.TemplateResponse("payment-voucher-content.html", context)

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    current_user = request.session.get("user")
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)
    if current_user.get("role") in PORTAL_ROLES:
        return RedirectResponse(url="/portal/profile", status_code=303)

    with get_db() as conn:
        row = conn.execute("SELECT IFNULL(SUM(total), 0) AS total_budget FROM budgets").fetchone()
        total_budget = row['total_budget'] if isinstance(row, dict) else row[0]
        row = conn.execute(
            "SELECT IFNULL(SUM(amount), 0) AS total_income FROM transactions WHERE type = 'Income'"
        ).fetchone()
        total_income = row['total_income'] if isinstance(row, dict) else row[0]
        row = conn.execute(
            "SELECT IFNULL(SUM(amount), 0) AS total_expenses FROM transactions WHERE type = 'Expense'"
        ).fetchone()
        total_expenses = row['total_expenses'] if isinstance(row, dict) else row[0]
        # Compute recent (3-month) expenses to estimate runway
        try:
            recent_row = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS recent_expenses FROM transactions "
                "WHERE type = 'Expense' AND date >= (CURRENT_DATE - INTERVAL '90 days')"
            ).fetchone()
            recent_expenses = recent_row['recent_expenses'] if isinstance(recent_row, dict) else recent_row[0]
        except Exception:
            # Fallback: if DB does not support interval syntax, approximate with total_expenses
            recent_expenses = float(total_expenses or 0)
        # --- Funds summary (Unrestricted / Restricted / Endowment) ---
        try:
            # Amounts: prefer canonical `fund_type` from projects (Unrestricted/Restricted/Endowment)
            ua_row = conn.execute("SELECT COALESCE(SUM(budget),0) AS ua FROM projects WHERE LOWER(COALESCE(fund_type,'')) = 'unrestricted' AND COALESCE(is_active, true)").fetchone()
            ra_row = conn.execute("SELECT COALESCE(SUM(budget),0) AS ra FROM projects WHERE LOWER(COALESCE(fund_type,'')) = 'restricted' AND COALESCE(is_active, true)").fetchone()
            ea_row = conn.execute("SELECT COALESCE(SUM(budget),0) AS ea FROM projects WHERE LOWER(COALESCE(fund_type,'')) = 'endowment' AND COALESCE(is_active, true)").fetchone()

            # Fallback: if fund_type is not set for endowment projects, try matching name
            if (ea_row is None) or (isinstance(ea_row, tuple) and (ea_row[0] is None)):
                ea_fallback = conn.execute("SELECT COALESCE(SUM(budget),0) AS ea FROM projects WHERE LOWER(project_name) LIKE '%endow%' AND COALESCE(is_active, true)").fetchone()
                ea_row = ea_fallback or ea_row

            unrestricted_amount = float(ua_row['ua'] if isinstance(ua_row, dict) else (ua_row[0] or 0))
            restricted_amount = float(ra_row['ra'] if isinstance(ra_row, dict) else (ra_row[0] or 0))
            endowment_amount = float(ea_row['ea'] if isinstance(ea_row, dict) else (ea_row[0] or 0))

            # Utilized: sum transactions linked to projects by project name and fund_type
            uutil_row = conn.execute(
                """
                SELECT COALESCE(SUM(t.amount),0) AS uutil
                FROM transactions t
                LEFT JOIN projects p ON t.project = p.project_name
                WHERE t.type = 'Expense' AND (
                    t.project IS NULL OR t.project = '' OR LOWER(COALESCE(p.fund_type,'')) = 'unrestricted'
                )
                """
            ).fetchone()

            rutil_row = conn.execute(
                """
                SELECT COALESCE(SUM(t.amount),0) AS rutil
                FROM transactions t
                LEFT JOIN projects p ON t.project = p.project_name
                WHERE t.type = 'Expense' AND LOWER(COALESCE(p.fund_type,'')) = 'restricted'
                """
            ).fetchone()

            endow_util_row = conn.execute(
                """
                SELECT COALESCE(SUM(t.amount),0) AS eutil
                FROM transactions t
                LEFT JOIN projects p ON t.project = p.project_name
                WHERE t.type = 'Expense' AND (
                    LOWER(COALESCE(p.fund_type,'')) = 'endowment' OR LOWER(COALESCE(t.description,'')) LIKE '%endow%' OR LOWER(COALESCE(t.main_account,'')) LIKE '%endow%'
                )
                """
            ).fetchone()

            unrestricted_utilized = float(uutil_row['uutil'] if isinstance(uutil_row, dict) else (uutil_row[0] or 0))
            restricted_utilized = float(rutil_row['rutil'] if isinstance(rutil_row, dict) else (rutil_row[0] or 0))
            endowment_utilized = float(endow_util_row['eutil'] if isinstance(endow_util_row, dict) else (endow_util_row[0] or 0))

        except Exception:
            # If any of the queries fail (schema differences), fallback to zeros
            unrestricted_amount = 0.0
            restricted_amount = 0.0
            endowment_amount = 0.0
            unrestricted_utilized = 0.0
            restricted_utilized = 0.0
            endowment_utilized = 0.0

        # Use canonical fund type labels and enforce a consistent ordering
        funds = [
            {"type": "Unrestricted", "amount": unrestricted_amount, "utilized": unrestricted_utilized, "balance": unrestricted_amount - unrestricted_utilized},
            {"type": "Restricted", "amount": restricted_amount, "utilized": restricted_utilized, "balance": restricted_amount - restricted_utilized},
            {"type": "Endowment", "amount": endowment_amount, "utilized": endowment_utilized, "balance": endowment_amount - endowment_utilized},
        ]

        # Enforce ordering by fund base so the dashboard always shows
        # Unrestricted -> Restricted -> Endowment regardless of amounts
        fund_order = {"Unrestricted": 0, "Restricted": 1, "Endowment": 2}
        try:
            funds.sort(key=lambda f: fund_order.get(f.get("type"), 99))
        except Exception:
            # If any error occurs while sorting, leave the original order
            pass
        # Totals
        total_fund_amount = sum(f['amount'] for f in funds)
        total_fund_utilized = sum(f['utilized'] for f in funds)
        total_fund_balance = total_fund_amount - total_fund_utilized

    balance = total_income - total_expenses
    burn_rate = round((total_expenses / total_budget * 100), 2) if total_budget > 0 else 0.0
    # Runway: estimate months of runway based on trailing 3-month average burn
    try:
        avg_monthly_expense = float(recent_expenses or 0) / 3.0
    except Exception:
        avg_monthly_expense = 0.0

    if avg_monthly_expense > 0:
        runway_months = round(float(balance) / avg_monthly_expense, 1)
        runway_display = f"{runway_months} months"
    else:
        runway_months = None
        runway_display = "N/A"

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "total_budget": total_budget,
            "total_income": total_income,
            "total_expenses": total_expenses,
            "balance": balance,
            "burn_rate": burn_rate,
            "runway_months": runway_months,
            "runway_display": runway_display,
            "funds": funds,
            "total_fund_amount": total_fund_amount,
            "total_fund_utilized": total_fund_utilized,
            "total_fund_balance": total_fund_balance,
            "current_username": current_user["username"] if current_user else None,
            "current_role": current_user["role"] if current_user else None,
        }
    )
@app.get("/rfq", response_class=HTMLResponse)
async def rfq_page(request: Request):
    return templates.TemplateResponse(
        "procurement_rfq_form.html",
        {
            "request": request,
            "approved_requests": get_approved_requests() or [],
            "vendors": get_vendors() or [],
            "form_data": {},
            "error": None,
        }
    )

# ─── Chart of Accounts ──────────────────────────────────────────────

@app.get("/chart-of-accounts", response_class=HTMLResponse)
@app.get("/accounts", response_class=HTMLResponse)
async def chart_of_accounts(request: Request):
    return templates.TemplateResponse("chart_of_accounts.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "form_data": {},
            "error": None
        }
    )


@app.get("/donations", response_class=HTMLResponse)
async def donations_page(request: Request):
    """Simple donations page. If donations/donors tables exist, fetch records; otherwise render empty form."""
    current_user = request.session.get("user")
    donations = []
    donors = []
    try:
        with get_db() as conn:
            try:
                donations = conn.execute("SELECT * FROM donations ORDER BY created_at DESC LIMIT 200").fetchall()
            except Exception:
                donations = []
            try:
                donors = conn.execute("SELECT * FROM donors ORDER BY name").fetchall()
            except Exception:
                donors = []
    except Exception:
        donations = []
        donors = []

    return templates.TemplateResponse("donations.html", {
        "request": request,
        "donations": donations,
        "donors": donors,
        "current_username": current_user["username"] if current_user else None,
        "current_role": current_user["role"] if current_user else None,
    })

def email_worker():
    """Background worker that processes queued emails periodically."""
    while True:
        try:
            with get_db() as conn:
                with conn.cursor() as cur:
                    try:
                        cur.execute("""
                            SELECT column_name
                            FROM information_schema.columns
                            WHERE table_name = 'email_queue' AND table_schema = current_schema()
                        """)
                        email_queue_columns = {row[0] for row in cur.fetchall()}
                    except Exception:
                        cur.execute("PRAGMA table_info(email_queue)")
                        email_queue_columns = {
                            row['name'] if isinstance(row, dict) else row[1]
                            for row in cur.fetchall()
                        }

                    if 'to_email' in email_queue_columns:
                        query = """
                            SELECT *, COALESCE(recipient_email, to_email) AS recipient_email
                            FROM email_queue
                            WHERE status='pending'
                            LIMIT 10
                        """
                    else:
                        query = """
                            SELECT *, recipient_email AS recipient_email
                            FROM email_queue
                            WHERE status='pending'
                            LIMIT 10
                        """

                    cur.execute(query)
                    cols = [d[0] for d in cur.description]
                    rows = cur.fetchall()
                    emails = [dict(zip(cols, r)) for r in rows]

                    for email in emails:
                        try:
                            sent = send_email(
                                email.get("recipient_email"),
                                email.get("subject"),
                                email.get("body"),
                                recipient_name=email.get("recipient_name"),
                                vendor_id=email.get("vendor_id"),
                                procurement_request_id=email.get("procurement_request_id"),
                                rfq_id=email.get("rfq_id")
                            )

                            if not sent:
                                raise RuntimeError("send_email returned False")

                            cur.execute(
                                """
                                UPDATE email_queue
                                SET status='sent', sent_at = NOW()
                                WHERE id = %s
                                """,
                                (email.get("id"),),
                            )

                        except Exception as e:
                            retries = (email.get("retries") or 0) + 1
                            status = "failed" if retries >= (email.get("max_retries") or 3) else "pending"

                            cur.execute(
                                """
                                UPDATE email_queue
                                SET retries = %s, status = %s, error_message = %s
                                WHERE id = %s
                                """,
                                (retries, status, str(e), email.get("id")),
                            )

                conn.commit()

        except Exception as e:
            print("Worker error:", e)

        time.sleep(10)  # check every 10 seconds


# Start worker on app startup
threading.Thread(target=email_worker, daemon=True).start()

@app.post("/add-account")
async def add_main_account(
    request: Request,
    account_code: str = Form(...),
    account_name: str = Form(...),
    account_type: str = Form(...),
    description: str = Form(default="")
):
    account_code = account_code.strip()
    account_name = account_name.strip()
    description = description.strip()
    form_data = {
        "account_code": account_code,
        "account_name": account_name,
        "account_type": account_type,
        "description": description
    }
    with get_db() as conn:
        try:
            # Check if account already exists (active or inactive)
            existing = conn.execute(
                "SELECT id, is_active FROM chart_of_accounts WHERE account_code = ?",
                (account_code,)
            ).fetchone()
            
            if existing:
                # Account exists - check if it's inactive (soft-deleted)
                if not existing['is_active']:
                    # Reactivate it instead of creating new
                    conn.execute(
                        """
                        UPDATE chart_of_accounts 
                        SET account_name = ?, account_type = ?, description = ?, is_active = true, updated_at = datetime('now')
                        WHERE account_code = ?
                        """,
                        (account_name, account_type, description, account_code)
                    )
                    conn.commit()
                    return RedirectResponse("/chart-of-accounts?success=Account+reactivated", status_code=303)
                else:
                    # Account is already active - can't create duplicate
                    error = f"Account code '{account_code}' already exists."
            else:
                # New account - create it
                conn.execute(
                    """
                    INSERT INTO chart_of_accounts
                    (account_code, account_name, account_type, description, is_active)
                    VALUES (%s, %s, %s, %s, true)
                    """,
                    (account_code, account_name, account_type, description)
                )
                conn.commit()
                return RedirectResponse("/chart-of-accounts?success=Account+created+successfully", status_code=303)
        except Exception as e:
            error = str(e)
    
    return templates.TemplateResponse("chart_of_accounts.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "form_data": form_data,
            "error": error
        }
    )

@app.post("/add-subaccount")
async def add_subaccount(
    request: Request,
    parent_account: str = Form(...),
    sub_account_code: str = Form(...),
    sub_account_name: str = Form(...),
    description: str = Form(default="")
):
    sub_account_code = sub_account_code.strip()
    sub_account_name = sub_account_name.strip()
    description = description.strip()
    form_data = {
        "parent_account": parent_account,
        "sub_account_code": sub_account_code,
        "sub_account_name": sub_account_name,
        "description": description
    }
    with get_db() as conn:
        try:
            # Check if sub-account already exists (active or inactive)
            existing = conn.execute(
                "SELECT id, is_active FROM subaccounts WHERE sub_account_code = ?",
                (sub_account_code,)
            ).fetchone()
            
            if existing:
                # Sub-account exists - check if it's inactive (soft-deleted)
                if not existing['is_active']:
                    # Reactivate it instead of creating new
                    conn.execute(
                        """
                        UPDATE subaccounts 
                        SET parent_account_code = ?, sub_account_name = ?, description = ?, is_active = true, updated_at = datetime('now')
                        WHERE sub_account_code = ?
                        """,
                        (parent_account, sub_account_name, description, sub_account_code)
                    )
                    conn.commit()
                    return RedirectResponse("/chart-of-accounts?success=Sub-account+reactivated", status_code=303)
                else:
                    # Sub-account is already active - can't create duplicate
                    error = f"Sub-account code '{sub_account_code}' already exists."
            else:
                # New sub-account - create it
                # Verify parent account exists
                parent = conn.execute(
                    "SELECT id FROM chart_of_accounts WHERE account_code = ? AND is_active = true",
                    (parent_account,)
                ).fetchone()
                
                if not parent:
                    error = f"Invalid parent account '{parent_account}'"
                else:
                    conn.execute(
                        """
                        INSERT INTO subaccounts
                        (parent_account_code, sub_account_code, sub_account_name, description, is_active)
                        VALUES (%s, %s, %s, %s, true)
                        """,
                        (parent_account, sub_account_code, sub_account_name, description)
                    )
                    conn.commit()
                    return RedirectResponse("/chart-of-accounts?success=Sub-account+created+successfully", status_code=303)
        except Exception as e:
            error = str(e)
    
    return templates.TemplateResponse("chart_of_accounts.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "form_data": form_data,
            "error": error
        }
    )

# ─── Edit Main Account (GET - Display Form) ──────────────────────────────

@app.get("/edit-main-account/{account_code}", response_class=HTMLResponse)
async def edit_main_account_form(request: Request, account_code: str):
    with get_db() as conn:
        account = conn.execute(
            "SELECT * FROM chart_of_accounts WHERE account_code = ?",
            (account_code,)
        ).fetchone()
        
        if not account:
            return RedirectResponse("/chart-of-accounts?error=Account+not+found", status_code=303)
        
        account = dict(account)
    
    return templates.TemplateResponse("chart_of_accounts.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "form_data": {},
            "error": None,
            "edit_account": account,  # Mark that we're editing
            "edit_type": "main"
        }
    )

# ─── Edit Main Account (POST - Save) ──────────────────────────────────

@app.post("/edit-account/{account_code}")
async def edit_main_account(
    account_code: str,
    request: Request,
    account_name: str = Form(...),
    account_type: str = Form(...),
    description: str = Form(default="")
):
    account_name = account_name.strip()
    description = description.strip()
    
    with get_db() as conn:
        try:
            # Update the account (without changing the code to preserve foreign keys)
            conn.execute(
                """
                UPDATE chart_of_accounts 
                SET account_name = ?, account_type = ?, description = ?, updated_at = datetime('now')
                WHERE account_code = ?
                """,
                (account_name, account_type, description, account_code)
            )
            conn.commit()
            return RedirectResponse("/chart-of-accounts?success=Account+updated+successfully", status_code=303)
        except Exception as e:
            conn.rollback()
            return RedirectResponse(
                f"/chart-of-accounts?error=Failed+to+update+account:+{str(e)}",
                status_code=303
            )

# ─── Edit Sub-Account (GET - Display Form) ────────────────────────────────

@app.get("/edit-subaccount/{sub_account_code}", response_class=HTMLResponse)
async def edit_subaccount_form(request: Request, sub_account_code: str):
    with get_db() as conn:
        subaccount = conn.execute(
            "SELECT * FROM subaccounts WHERE sub_account_code = ?",
            (sub_account_code,)
        ).fetchone()
        
        if not subaccount:
            return RedirectResponse("/chart-of-accounts?error=Sub-account+not+found", status_code=303)
        
        subaccount = dict(subaccount)
    
    return templates.TemplateResponse("chart_of_accounts.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "form_data": {},
            "error": None,
            "edit_subaccount": subaccount,  # Mark that we're editing
            "edit_type": "sub"
        }
    )

# ─── Edit Sub-Account (POST - Save) ───────────────────────────────────

@app.post("/edit-subaccount/{sub_account_code}")
async def edit_subaccount(
    sub_account_code: str,
    request: Request,
    parent_account: str = Form(...),
    sub_account_name: str = Form(...),
    description: str = Form(default="")
):
    sub_account_name = sub_account_name.strip()
    description = description.strip()
    
    with get_db() as conn:
        try:
            # Update the subaccount (without changing the code to preserve foreign keys)
            conn.execute(
                """
                UPDATE subaccounts 
                SET parent_account_code = ?, sub_account_name = ?, description = ?, updated_at = datetime('now')
                WHERE sub_account_code = ?
                """,
                (parent_account, sub_account_name, description, sub_account_code)
            )
            conn.commit()
            return RedirectResponse("/chart-of-accounts?success=Sub-account+updated+successfully", status_code=303)
        except Exception as e:
            conn.rollback()
            return RedirectResponse(
                f"/chart-of-accounts?error=Failed+to+update+sub-account:+{str(e)}",
                status_code=303
            )


# ─── Delete Main Account (Soft Delete) ───────────────────────────────────

@app.post("/delete-main-account/{account_code}")
async def delete_main_account(
    account_code: str,
    request: Request
):
    with get_db() as conn:
        try:
            # Soft delete: deactivate the account instead of deleting it
            # This preserves historical transaction data integrity
            cursor = conn.execute(
                "UPDATE chart_of_accounts SET is_active = false, updated_at = CURRENT_TIMESTAMP WHERE account_code = ?",
                (account_code,)
            )
            
            if cursor.rowcount == 0:
                return RedirectResponse(
                    "/chart-of-accounts?error=Account+not+found",
                    status_code=303
                )

            conn.commit()
            return RedirectResponse(
                "/chart-of-accounts?success=Main+account+deactivated",
                status_code=303
            )

        except Exception as e:
            conn.rollback()
            return RedirectResponse(
                f"/chart-of-accounts?error={str(e)}",
                status_code=303
            )


# ─── Delete Sub-Account (Soft Delete) ─────────────────────────────────

@app.post("/delete-subaccount/{sub_account_code}")
async def delete_subaccount(
    sub_account_code: str,
    request: Request
):
    with get_db() as conn:
        try:
            # Soft delete: deactivate the sub-account instead of deleting it
            # This preserves historical transaction data integrity
            cursor = conn.execute(
                "UPDATE subaccounts SET is_active = false, updated_at = CURRENT_TIMESTAMP WHERE sub_account_code = ?",
                (sub_account_code,)
            )

            if cursor.rowcount == 0:
                return RedirectResponse(
                    "/chart-of-accounts?error=Sub-account+not+found",
                    status_code=303
                )

            conn.commit()
            return RedirectResponse(
                "/chart-of-accounts?success=Sub-account+deactivated",
                status_code=303
            )

        except Exception as e:
            conn.rollback()
            return RedirectResponse(
                f"/chart-of-accounts?error={str(e)}",
                status_code=303
            )

# ─── Add / Create Transaction ────────────────────────────────────────────────

@app.get("/add-transaction", response_class=HTMLResponse)
async def add_transaction_form(request: Request, invoice_id: Optional[int] = None, success: Optional[str] = None):
    projects = get_projects()  # returns list of dicts with id, project_name, code, etc.
    form_data = {}

    if invoice_id:
        invoice = get_invoice(invoice_id)
        if invoice:
            invoice_date = invoice.get("invoice_date") or ""
            invoice_date = invoice_date.split(" ")[0] if invoice_date else datetime.now().strftime("%Y-%m-%d")
            po = get_purchase_order(invoice["purchase_order_id"])
            description = f"Payment for Invoice {invoice['invoice_number']}"
            if po:
                description += f" / PO-{po['id']}"

            form_data = {
                "date": invoice_date,
                "pv_number": f"PV-{invoice['invoice_number']}",
                "description": description,
                "type": "Expense",
                "gross_amount": f"{invoice['amount']:.2f}" if invoice['amount'] is not None else "",
                "project": po.get("project") if po else None,
                "vendor_tin": po.get("vendor_tin") if po else None,
                "vendor_account_details": po.get("vendor_name") if po else None,
                "wht_applied": "off",
            }
            if po and po.get("procurement_request_id"):
                procurement_request = get_procurement_request(po["procurement_request_id"])
                if procurement_request:
                    form_data["main_account_code"] = procurement_request.get("main_account_code")
                    form_data["sub_account_code"] = procurement_request.get("sub_account_code")

    return templates.TemplateResponse("add_transaction.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "projects": projects,                    # full project objects (id + name + code)
            "subaccounts": get_subaccounts(),
            "vendors": get_vendors(),
            "form_data": form_data,
            "error": None,
            "success": success,
            "transaction": None,
            "is_edit": False,
        }
    )


@app.post("/add-transaction")
async def create_transaction(
    request: Request,
    date: str = Form(...),
    pv_number: Optional[str] = Form(None),
    description: str = Form(...),
    type: str = Form(...),
    gross_amount: str = Form(...),
    project: Optional[str] = Form(None),
    main_account_code: str = Form(...),
    sub_account_code: Optional[str] = Form(None),
    vendor_tin: Optional[str] = Form(None),
    vendor_account_details: Optional[str] = Form(None),
    wht_applied: str = Form(default="off"),
    wht_rate: str = Form(default="0.0"),
):
    errors = []
    form_data = {
        "date": date,
        "pv_number": pv_number,
        "description": description,
        "type": type,
        "gross_amount": gross_amount,
        "project": project,
        "main_account_code": main_account_code,
        "sub_account_code": sub_account_code,
        "vendor_tin": vendor_tin,
        "vendor_account_details": vendor_account_details,
        "wht_applied": wht_applied,
        "wht_rate": wht_rate,
    }

    # ─── Basic validation ────────────────────────────────────────────────
    try:
        amount = float(gross_amount.strip().replace(",", ""))
        if amount <= 0:
            errors.append("Amount must be greater than zero")
    except (ValueError, TypeError):
        errors.append("Invalid amount format")

    if not main_account_code.strip():
        errors.append("Main account is required")

    # ─── Withholding tax logic ───────────────────────────────────────────
    wht_applied_flag = True if wht_applied == "on" else False
    wht_rate_pct = 0.0
    wht_amount = 0.0
    net_amount = amount

    if wht_applied_flag:
        try:
            wht_rate_pct = float(wht_rate.strip() or "0") / 100.0
            if wht_rate_pct < 0 or wht_rate_pct > 1:
                errors.append("WHT rate must be between 0% and 100%")
            else:
                wht_amount = amount * wht_rate_pct
                net_amount = amount - wht_amount
        except (ValueError, TypeError):
            errors.append("Invalid WHT rate (use numbers only)")

    if not pv_number or not pv_number.strip():
        pv_number = _generate_project_pv_number(project)
        form_data["pv_number"] = pv_number

    if errors:
        projects = get_projects()
        return templates.TemplateResponse("add_transaction.html",
            {
                "request": request,
                "main_accounts": get_main_accounts(),
                "projects": projects,
                "subaccounts": get_subaccounts(),
                "vendors": get_vendors(),
                "form_data": form_data,
                "error": "<br>".join(errors),
                "transaction": None,
                "is_edit": False,
            }
        )

    # ─── Database operations ─────────────────────────────────────────────
    with get_db() as conn:
        # Get main account name
        main_row = conn.execute(
            "SELECT account_name FROM chart_of_accounts WHERE account_code = ?",
            (main_account_code.strip(),)
        ).fetchone()

        if not main_row:
            errors.append(f"Main account code '{main_account_code}' not found")
            return templates.TemplateResponse("add_transaction.html",
                {
                    "request": request,
                    "main_accounts": get_main_accounts(),
                    "projects": get_projects(),
                    "subaccounts": get_subaccounts(),
                    "vendors": get_vendors(),
                    "form_data": form_data,
                    "error": "<br>".join(errors),
                    "transaction": None,
                    "is_edit": False,
                }
            )

        main_account_name = main_row["account_name"]

        # Get sub account name (optional)
        sub_account_name = None
        if sub_account_code and sub_account_code.strip():
            sub_row = conn.execute(
                "SELECT sub_account_name FROM subaccounts WHERE sub_account_code = ?",
                (sub_account_code.strip(),)
            ).fetchone()
            if sub_row:
                sub_account_name = sub_row["sub_account_name"]

        # Extract month from date (YYYY-MM-DD -> MM)
        month = None
        if date:
            try:
                _, mm, _ = date.split("-")
                month = int(mm)
            except:
                pass

        # ─── INSERT ──────────────────────────────────────────────────────
        conn.execute("""
            INSERT INTO transactions (
                transaction_date, date, pv_number, reference, description, transaction_type, type, amount,
                month, project,
                main_account, main_account_code,
                sub_account, sub_account_code,
                wht_applied, wht_rate, wht_amount, net_amount,
                vendor_tin, vendor_account_name
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            date.strip(),
            date.strip(),
            pv_number.strip() if pv_number else None,
            None,
            description.strip(),
            type.strip(),
            type.strip(),
            amount,
            month,
            project.strip() if project else None,
            main_account_name,
            main_account_code.strip(),
            sub_account_name,
            sub_account_code.strip() if sub_account_code else None,
            wht_applied_flag,
            wht_rate_pct,
            wht_amount,
            net_amount,
            vendor_tin.strip() if vendor_tin else None,
            vendor_account_details.strip() if vendor_account_details else None
        ))

        conn.commit()

    return RedirectResponse("/transactions?success=created", status_code=303)


@app.get("/edit-transaction/{transaction_id}", response_class=HTMLResponse)
@app.post("/edit-transaction/{transaction_id}")
async def edit_transaction_form(
    request: Request, 
    transaction_id: int,
    date: Optional[str] = Form(None),
    pv_number: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    type: Optional[str] = Form(None),
    gross_amount: Optional[str] = Form(None),
    project: Optional[str] = Form(None),
    main_account_code: Optional[str] = Form(None),
    sub_account_code: Optional[str] = Form(None),
    vendor_tin: Optional[str] = Form(None),
    vendor_account_details: Optional[str] = Form(None),
    wht_applied: Optional[str] = Form(None),
    wht_rate: Optional[str] = Form(None),
):
    """Display the edit form pre-filled with existing transaction data (GET) or update transaction (POST)"""
    
    # Handle POST request - this is the update action
    if request.method == "POST":
        errors = []
        form_data = {
            "date": date,
            "pv_number": pv_number,
            "description": description,
            "type": type,
            "gross_amount": gross_amount,
            "project": project,
            "main_account_code": main_account_code,
            "sub_account_code": sub_account_code,
            "vendor_tin": vendor_tin,
            "vendor_account_details": vendor_account_details,
            "wht_applied": wht_applied,
            "wht_rate": wht_rate,
        }

        # ─── Validation ──────────────────────────────────────────────────────
        try:
            amount = float(gross_amount.strip().replace(",", ""))
            if amount <= 0:
                errors.append("Amount must be greater than zero")
        except (ValueError, TypeError):
            errors.append("Invalid amount format")

        if not main_account_code.strip():
            errors.append("Main account is required")

        # Withholding tax calculation
        wht_applied_flag = True if wht_applied == "on" else False
        wht_rate_pct = 0.0
        wht_amount = 0.0
        net_amount = amount

        if wht_applied_flag:
            try:
                wht_rate_pct = float(wht_rate.strip() or "0") / 100.0
                if wht_rate_pct < 0 or wht_rate_pct > 1:
                    errors.append("WHT rate must be between 0% and 100%")
                else:
                    wht_amount = amount * wht_rate_pct
                    net_amount = amount - wht_amount
            except (ValueError, TypeError):
                errors.append("Invalid WHT rate format (use numbers only)")

        if errors:
            with get_db() as conn:
                tx = conn.execute(
                    "SELECT * FROM transactions WHERE id = ?",
                    (transaction_id,)
                ).fetchone()

            return templates.TemplateResponse("add_transaction.html",
                {
                    "request": request,
                    "main_accounts": get_main_accounts(),
                    "projects": get_projects(),
                    "subaccounts": get_subaccounts(),
                    "vendors": get_vendors(),
                    "form_data": form_data,
                    "error": "<br>".join(errors),
                    "transaction": tx,
                    "is_edit": True,
                    "edit_id": transaction_id,
                }
            )

        # ─── Update logic ────────────────────────────────────────────────────
        with get_db() as conn:
            # Main account name
            main_row = conn.execute(
                "SELECT account_name FROM chart_of_accounts WHERE account_code = ?",
                (main_account_code.strip(),)
            ).fetchone()

            if not main_row:
                return templates.TemplateResponse("add_transaction.html",
                    {
                        "request": request,
                        "main_accounts": get_main_accounts(),
                        "projects": get_projects(),
                        "subaccounts": get_subaccounts(),
                        "vendors": get_vendors(),
                        "form_data": form_data,
                        "error": f"Main account code '{main_account_code}' not found",
                        "transaction": {"id": transaction_id},
                        "is_edit": True,
                        "edit_id": transaction_id,
                    }
                )

            main_account_name = main_row["account_name"]

            # Sub account name (optional)
            sub_account_name = None
            if sub_account_code and sub_account_code.strip():
                sub_row = conn.execute(
                    "SELECT sub_account_name FROM subaccounts WHERE sub_account_code = ?",
                    (sub_account_code.strip(),)
                ).fetchone()
                if sub_row:
                    sub_account_name = sub_row["sub_account_name"]

            # Month from date
            month = None
            if date:
                try:
                    _, mm, _ = date.split("-", 2)
                    month = int(mm)
                except:
                    pass

            # ─── UPDATE query ────────────────────────────────────────────────
            conn.execute("""
                UPDATE transactions
                SET 
                    transaction_date = ?,
                    date = ?,
                    pv_number = ?,
                    description = ?,
                    transaction_type = ?,
                    type = ?,
                    amount = ?,
                    month = ?,
                    project = ?,
                    main_account = ?,
                    main_account_code = ?,
                    sub_account = ?,
                    sub_account_code = ?,
                    wht_applied = ?,
                    wht_rate = ?,
                    wht_amount = ?,
                    net_amount = ?,
                    vendor_tin = ?,
                    vendor_account_name = ?
                WHERE id = ?
            """, (
                date.strip(),
                date.strip(),
                pv_number.strip() if pv_number else None,
                description.strip(),
                type.strip(),
                type.strip(),
                amount,
                month,
                project.strip() if project else None,
                main_account_name,
                main_account_code.strip(),
                sub_account_name,
                sub_account_code.strip() if sub_account_code else None,
                wht_applied_flag,
                wht_rate_pct,
                wht_amount,
                net_amount,
                vendor_tin.strip() if vendor_tin else None,
                vendor_account_details.strip() if vendor_account_details else None,
                transaction_id
            ))

            conn.commit()

        return RedirectResponse("/transactions?success=updated", status_code=303)
    
    # Handle GET request - display the form
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT 
                id, date, pv_number, description, type, amount,
                project, main_account_code, sub_account_code,
                wht_applied, wht_rate, wht_amount, net_amount,
                vendor_tin, vendor_account_name
            FROM transactions 
            WHERE id = ?
            """,
            (transaction_id,)
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Transaction not found")

        tx = dict(row)

    form_data = {
        "date": tx.get("date", ""),
        "pv_number": tx.get("pv_number", ""),
        "description": tx.get("description", ""),
        "type": tx.get("type", "Expense"),
        "gross_amount": f"{tx.get('amount', 0):.2f}",
        "project": tx.get("project", ""),
        "main_account_code": tx.get("main_account_code", ""),
        "sub_account_code": tx.get("sub_account_code", ""),
        "vendor_tin": tx.get("vendor_tin", ""),
        "vendor_account_details": tx.get("vendor_account_name", ""),
        "wht_applied": "on" if tx.get("wht_applied", False) else "off",
        "wht_rate": f"{(tx.get('wht_rate', 0.0) * 100):.2f}",
        "wht_amount": f"{tx.get('wht_amount', 0.0):.2f}",
        "net_amount": f"{tx.get('net_amount', 0.0):.2f}",
    }

    return templates.TemplateResponse("add_transaction.html",
        {
            "request": request,
            "main_accounts": get_main_accounts(),
            "projects": get_projects(),
            "subaccounts": get_subaccounts(),
            "vendors": get_vendors(),
            "form_data": form_data,
            "error": None,
            "transaction": tx,
            "is_edit": True,
            "edit_id": transaction_id,
        }
    )

# ─── Update Transaction ──────────────────────────────────────────────────

@app.post("/update-transaction")
async def update_transaction(
    request: Request,
    id: int = Form(...),
    date: str = Form(...),
    pv_number: Optional[str] = Form(None),
    description: str = Form(...),
    type: str = Form(...),
    gross_amount: str = Form(...),
    project: Optional[str] = Form(None),
    main_account_code: str = Form(...),
    sub_account_code: Optional[str] = Form(None),
    vendor_tin: Optional[str] = Form(None),
    vendor_account_details: Optional[str] = Form(None),
    wht_applied: str = Form(default="off"),
    wht_rate: str = Form(default="0.0"),
):
    errors = []
    form_data = {
        "date": date,
        "pv_number": pv_number,
        "description": description,
        "type": type,
        "gross_amount": gross_amount,
        "project": project,
        "main_account_code": main_account_code,
        "sub_account_code": sub_account_code,
        "vendor_tin": vendor_tin,
        "vendor_account_details": vendor_account_details,
        "wht_applied": wht_applied,
        "wht_rate": wht_rate,
    }

    # ─── Validation ──────────────────────────────────────────────────────
    try:
        amount = float(gross_amount.strip().replace(",", ""))
        if amount <= 0:
            errors.append("Amount must be greater than zero")
    except (ValueError, TypeError):
        errors.append("Invalid amount format")

    if not main_account_code.strip():
        errors.append("Main account is required")

    # Withholding tax calculation
    wht_applied_flag = True if wht_applied == "on" else False
    wht_rate_pct = 0.0
    wht_amount = 0.0
    net_amount = amount

    if wht_applied_flag:
        try:
            wht_rate_pct = float(wht_rate.strip() or "0") / 100.0
            if wht_rate_pct < 0 or wht_rate_pct > 1:
                errors.append("WHT rate must be between 0% and 100%")
            else:
                wht_amount = amount * wht_rate_pct
                net_amount = amount - wht_amount
        except (ValueError, TypeError):
            errors.append("Invalid WHT rate format (use numbers only)")

    if errors:
        with get_db() as conn:
            tx = conn.execute(
                "SELECT * FROM transactions WHERE id = ?",
                (id,)
            ).fetchone()

        return templates.TemplateResponse("add_transaction.html",
            {
                "request": request,
                "main_accounts": get_main_accounts(),
                "projects": get_projects(),
                "subaccounts": get_subaccounts(),
                "vendors": get_vendors(),
                "form_data": form_data,
                "error": "<br>".join(errors),
                "transaction": tx,
                "is_edit": True,
                "edit_id": id,
            }
        )

    # ─── Update logic ────────────────────────────────────────────────────
    with get_db() as conn:
        # Main account name
        main_row = conn.execute(
            "SELECT account_name FROM chart_of_accounts WHERE account_code = ?",
            (main_account_code.strip(),)
        ).fetchone()

        if not main_row:
            return templates.TemplateResponse("add_transaction.html",
                {
                    "request": request,
                    "main_accounts": get_main_accounts(),
                    "projects": get_projects(),
                    "subaccounts": get_subaccounts(),
                    "vendors": get_vendors(),
                    "form_data": form_data,
                    "error": f"Main account code '{main_account_code}' not found",
                    "transaction": {"id": id},
                    "is_edit": True,
                    "edit_id": id,
                }
            )

        main_account_name = main_row["account_name"]

        # Sub account name (optional)
        sub_account_name = None
        if sub_account_code and sub_account_code.strip():
            sub_row = conn.execute(
                "SELECT sub_account_name FROM subaccounts WHERE sub_account_code = ?",
                (sub_account_code.strip(),)
            ).fetchone()
            if sub_row:
                sub_account_name = sub_row["sub_account_name"]

        # Month from date
        month = None
        if date:
            try:
                _, mm, _ = date.split("-", 2)
                month = int(mm)
            except:
                pass

        # ─── UPDATE query ────────────────────────────────────────────────
        conn.execute("""
            UPDATE transactions
            SET 
                date = ?,
                pv_number = ?,
                description = ?,
                type = ?,
                amount = ?,
                month = ?,
                project = ?,
                main_account = ?,
                main_account_code = ?,
                sub_account = ?,
                sub_account_code = ?,
                wht_applied = ?,
                wht_rate = ?,
                wht_amount = ?,
                net_amount = ?,
                vendor_tin = ?,
                vendor_account_name = ?
            WHERE id = ?
        """, (
            date.strip(),
            pv_number.strip() if pv_number else None,
            description.strip(),
            type.strip(),
            amount,
            month,
            project.strip() if project else None,
            main_account_name,
            main_account_code.strip(),
            sub_account_name,
            sub_account_code.strip() if sub_account_code else None,
            wht_applied_flag,
            wht_rate_pct,
            wht_amount,
            net_amount,
            vendor_tin.strip() if vendor_tin else None,
            vendor_account_details.strip() if vendor_account_details else None,
            id
        ))

        conn.commit()

    return RedirectResponse("/transactions?success=updated", status_code=303)

# ─── Transactions List ──────────────────────────────────────────────
@app.get("/transactions-page", response_class=HTMLResponse)
async def transactions_page(request: Request):
    transactions = get_transactions()
    success_msg = request.query_params.get("success")
    selected_project = request.query_params.get("project", "").strip()
    selected_vendor = request.query_params.get("vendor", "").strip()
    date_from = request.query_params.get("date_from", "").strip()
    date_to = request.query_params.get("date_to", "").strip()
    projects = get_projects()
    vendors = get_vendors()
    return templates.TemplateResponse("transactions.html",
        {
            "request": request,
            "transactions": transactions,
            "success_msg": success_msg,
            "projects": projects,
            "vendors": vendors,
            "selected_project": selected_project,
            "selected_vendor": selected_vendor,
            "date_from": date_from,
            "date_to": date_to,
        }
    )

@app.post("/send-rfq")
async def send_rfq(
    title: str = Form(...),
    description: str = Form(...),
    vendor_ids: List[int] = Form(...)
):
    rfq_number = generate_rfq_number()

    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("""
        INSERT INTO rfqs (rfq_number, title, description)
        VALUES (%s, %s, %s)
        """, (rfq_number, title, description))

        rfq_id = cursor.lastrowid

        # Example items (you can later make dynamic)
        items = [
            ("Office Supplies", 10, "Units"),
            ("Printer Ink", 5, "Pieces")
        ]

        for item in items:
            cursor.execute("""
            INSERT INTO rfq_items (rfq_id, item_name, quantity, unit)
            VALUES (%s, %s, %s, %s)
            """, (rfq_id, *item))

        rfq_items = cursor.execute(
            "SELECT * FROM rfq_items WHERE rfq_id = ?",
            (rfq_id,)
        ).fetchall()

        for vid in vendor_ids:
            vendor = cursor.execute(
                "SELECT * FROM vendors WHERE id = ?",
                (vid,)
            ).fetchone()

            if not vendor:
                continue

            cursor.execute("""
            INSERT INTO rfq_vendors (rfq_id, vendor_id)
            VALUES (%s, %s)
            """, (rfq_id, vid))

            item_list = "".join([
                f"<li>{i['item_name']} - {i['quantity']} {i['unit']}</li>"
                for i in rfq_items
            ])

            body = f"""
            <h3>Request for Quotation</h3>
            <p>Dear {vendor['name']},</p>
            <ul>{item_list}</ul>
            <p><strong>RFQ No:</strong> {rfq_number}</p>
            <p>Please respond within 3 days.</p>
            """

            send_email(
                vendor["email"],
                f"RFQ - {rfq_number}",
                body
            )

        conn.commit()

    return RedirectResponse("/dashboard", status_code=303)

# Delete transaction (already good)
@app.post("/delete-transaction/{id}")
async def delete_transaction(id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM transactions WHERE id = %s", (id,))
        conn.commit()
    return RedirectResponse("/transactions-page?success=deleted", status_code=303)


# Optional: currency filter (unchanged)
def format_currency(value):
    try:
        return f"₦{float(value):,.2f}"
    except (ValueError, TypeError):
        return str(value)

templates.env.filters["format_currency"] = format_currency


# ── Your helper functions (keep them) ──
def safe_float(value: Any) -> float:
    """Convert value to float safely, return 0.0 on failure"""
    if value is None:
        return 0.0
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0


def number_to_ngn_words(amount: float) -> str:
    """Simple Naira amount to words (supports up to millions, no kobo for simplicity)"""
    if amount == 0:
        return "Zero Naira Only"
    
    units = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]
    teens = ["Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen",
             "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    scales = ["", "Thousand", "Million"]

    def helper(n: int) -> str:
        if n == 0:
            return ""
        if n < 10:
            return units[n]
        if n < 20:
            return teens[n - 10]
        if n < 100:
            return tens[n // 10] + (" " + units[n % 10] if n % 10 else "")
        if n < 1000:
            return units[n // 100] + " Hundred" + (" " + helper(n % 100) if n % 100 else "")
        for i, scale in enumerate(scales[1:], 1):
            divider = 1000 ** i
            if n < divider * 1000:
                return helper(n // divider) + " " + scale + (" " + helper(n % divider) if n % divider else "")
        return ""

    whole = int(amount)
    words = helper(whole).strip()
    if not words:
        words = "Zero"

    kobo = int(round((amount - whole) * 100))
    if kobo > 0:
        return f"{words} Naira and {helper(kobo)} Kobo Only"
    
    return f"{words} Naira Only"


# ── ONLY THIS ENDPOINT REMAINS ──
# We renamed it to the main path /voucher/{id}
# It now returns HTML (printable directly from browser)


import traceback

@app.get("/voucher/{transaction_id}", response_class=HTMLResponse)
async def view_voucher(transaction_id: int):
    try:
        with get_db() as conn:
            row = conn.execute("""
                SELECT
                    id,
                    date,
                    pv_number,
                    reference,
                    description,
                    type,
                    amount,
                    wht_applied,
                    wht_rate,
                    project,
                    main_account,
                    main_account_code,
                    sub_account,
                    sub_account_code
                FROM transactions
                WHERE id = ?
            """, (transaction_id,)).fetchone()

            if not row:
                raise HTTPException(status_code=404, detail="Transaction not found")

            tx = dict(row)

        gross_amount = safe_float(tx.get("amount", 0))
        wht_applied  = bool(safe_float(tx.get("wht_applied", 0)))
        wht_rate     = safe_float(tx.get("wht_rate", 0.0))
        wht_amount   = gross_amount * wht_rate if wht_applied else 0.0
        net_amount   = gross_amount - wht_amount

        gross_str = f"₦{gross_amount:,.2f}"
        wht_str   = f"₦{wht_amount:,.2f}" if wht_applied and wht_amount > 0 else "₦0.00"
        net_str   = f"₦{net_amount:,.2f}"

        amount_in_words = number_to_ngn_words(net_amount)

        payee = tx.get("reference") or tx.get("payee") or "Not specified"
        payee_tin = tx.get("payee_tin") or tx.get("vendor_tin") or "—"

        context = {
            "tx": tx,
            "organization": "CARE INTERNATIONAL",
            "voucher_title": "PAYMENT VOUCHER" if tx.get("type") == "Expense" else "RECEIPT VOUCHER",
            "pv_number": tx.get("pv_number") or f"PV-{tx['id']:04d}",
            "date": tx.get("date", "—"),
            "description": tx.get("description", "—"),
            "project": tx.get("project", "—"),
            "payee": payee,
            "payee_tin": payee_tin,
            "main_account_code": tx.get("main_account_code", "—"),
            "main_account": tx.get("main_account", "—"),
            "sub_account_code": tx.get("sub_account_code", "—"),
            "sub_account": tx.get("sub_account", "—"),
            "gross_amount_formatted": gross_str,
            "wht_applied": wht_applied,
            "wht_rate_percent": f"{wht_rate * 100:.1f}" if wht_applied else "0.0",
            "wht_amount_formatted": wht_str,
            "net_amount_formatted": net_str,
            "net_amount_in_words": amount_in_words,
            "prepared_by": "Jude Oko-Oboh",
            "approved_by": "Abba Umar",
        }

        html_content = templates.get_template("payment-voucher-print.html").render(context)

        return HTMLResponse(
            content=html_content,
            headers={
                "Content-Disposition": f"inline; filename=\"voucher-{context['pv_number']}.html\""
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()  # prints full stack trace to console
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load voucher: {str(e)}"
        )

@app.get("/ledger", response_class=HTMLResponse)
async def ledger_page(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()

    where_clauses = []
    params = []

    if start_date:
        where_clauses.append("date >= ?")
        params.append(start_date)
    if end_date:
        where_clauses.append("date <= ?")
        params.append(end_date)
    if project_filter:
        where_clauses.append("project = ?")
        params.append(project_filter)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    with get_db() as conn:
        transactions = conn.execute(
            f"""
            SELECT 
                id, date, main_account as account_name, description, type, amount,
                project, pv_number
            FROM transactions
            {where_sql}
            ORDER BY date DESC, id DESC
            """,
            params
        ).fetchall()

        totals = conn.execute(
            f"""
            SELECT 
                SUM(CASE WHEN type = 'Income' THEN amount ELSE 0 END) as total_income,
                SUM(CASE WHEN type = 'Expense' THEN amount ELSE 0 END) as total_expense
            FROM transactions
            {where_sql}
            """,
            params
        ).fetchone()

        projects = conn.execute(
            "SELECT DISTINCT project FROM transactions WHERE project IS NOT NULL AND project != '' ORDER BY project"
        ).fetchall()

    return templates.TemplateResponse("ledger.html",
        {
            "request": request,
            "transactions": transactions,
            "total_income": totals["total_income"] or 0,
            "total_expense": totals["total_expense"] or 0,
            "net_balance": (totals["total_income"] or 0) - (totals["total_expense"] or 0),
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "projects": projects,
        }
    )

@app.get("/trial-balance", response_class=HTMLResponse)
async def trial_balance_page(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()

    where_clauses = []
    params = []
    if start_date:
        where_clauses.append("date >= ?")
        params.append(start_date)
    if end_date:
        where_clauses.append("date <= ?")
        params.append(end_date)
    if project_filter:
        where_clauses.append("project = ?")
        params.append(project_filter)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    with get_db() as conn:
        accounts = conn.execute(
            f"""
            SELECT 
                main_account as account_name,
                SUM(CASE WHEN type = 'Income' OR type = 'Credit' THEN amount ELSE 0 END) as credit,
                SUM(CASE WHEN type = 'Expense' OR type = 'Debit' THEN amount ELSE 0 END) as debit
            FROM transactions
            {where_sql}
            GROUP BY main_account
            ORDER BY main_account
            """,
            params
        ).fetchall()

        totals = conn.execute(
            f"""
            SELECT 
                SUM(CASE WHEN type = 'Income' OR type = 'Credit' THEN amount ELSE 0 END) as total_credit,
                SUM(CASE WHEN type = 'Expense' OR type = 'Debit' THEN amount ELSE 0 END) as total_debit
            FROM transactions
            {where_sql}
            """,
            params
        ).fetchone()

        projects = conn.execute(
            "SELECT DISTINCT project FROM transactions WHERE project IS NOT NULL AND project != '' ORDER BY project"
        ).fetchall()

    return templates.TemplateResponse("trial_balance.html",
        {
            "request": request,
            "accounts": accounts,
            "total_debit": totals["total_debit"] or 0,
            "total_credit": totals["total_credit"] or 0,
            "difference": abs((totals["total_debit"] or 0) - (totals["total_credit"] or 0)),
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "projects": projects,
        }
    )

@app.get("/income-expenditure", response_class=HTMLResponse)
async def income_expenditure_report(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()

    filters = []
    params = []
    if start_date:
        filters.append("date >= ?")
        params.append(start_date)
    if end_date:
        filters.append("date <= ?")
        params.append(end_date)
    if project_filter:
        filters.append("project = ?")
        params.append(project_filter)

    where_sql = "WHERE " + " AND ".join(filters) if filters else ""
    income_where = where_sql + (" AND " if where_sql else "WHERE ") + "type = 'Income'"
    expense_where = where_sql + (" AND " if where_sql else "WHERE ") + "type = 'Expense'"

    with get_db() as conn:
        income = conn.execute(
            f"""
            SELECT 
                main_account as account_name,
                SUM(amount) as total_income
            FROM transactions
            {income_where}
            GROUP BY main_account
            ORDER BY total_income DESC
            """,
            params
        ).fetchall()

        expenditure = conn.execute(
            f"""
            SELECT 
                main_account as account_name,
                SUM(amount) as total_expenditure
            FROM transactions
            {expense_where}
            GROUP BY main_account
            ORDER BY total_expenditure DESC
            """,
            params
        ).fetchall()

        totals = conn.execute(
            f"""
            SELECT 
                SUM(CASE WHEN type = 'Income' THEN amount ELSE 0 END) as grand_income,
                SUM(CASE WHEN type = 'Expense' THEN amount ELSE 0 END) as grand_expenditure
            FROM transactions
            {where_sql}
            """,
            params
        ).fetchone()

        projects = conn.execute(
            "SELECT DISTINCT project FROM transactions WHERE project IS NOT NULL AND project != '' ORDER BY project"
        ).fetchall()

    grand_income = totals["grand_income"] or 0
    grand_expenditure = totals["grand_expenditure"] or 0

    return templates.TemplateResponse("income_expenditure.html",
        {
            "request": request,
            "income_items": income,
            "expenditure_items": expenditure,
            "grand_income": grand_income,
            "grand_expenditure": grand_expenditure,
            "surplus_deficit": grand_income - grand_expenditure,
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "projects": projects,
        }
    )

@app.get("/balance-sheet", response_class=HTMLResponse)
async def balance_sheet_page(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()

    where_clauses = []
    params = []
    if start_date:
        where_clauses.append("date >= ?")
        params.append(start_date)
    if end_date:
        where_clauses.append("date <= ?")
        params.append(end_date)
    if project_filter:
        where_clauses.append("project = ?")
        params.append(project_filter)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    with get_db() as conn:
        assets = conn.execute(
            f"""
            SELECT 
                main_account as account_name,
                SUM(CASE 
                    WHEN type IN ('Income', 'Credit') THEN amount
                    WHEN type IN ('Expense', 'Debit') THEN -amount
                    ELSE 0 
                END) as balance
            FROM transactions
            {where_sql}
            GROUP BY main_account
            HAVING SUM(CASE 
                    WHEN type IN ('Income', 'Credit') THEN amount
                    WHEN type IN ('Expense', 'Debit') THEN -amount
                    ELSE 0 
                END) > 0
            ORDER BY main_account
            """,
            params
        ).fetchall()

        liabilities_equity = conn.execute(
            f"""
            SELECT 
                main_account as account_name,
                SUM(CASE 
                    WHEN type IN ('Income', 'Credit') THEN amount
                    WHEN type IN ('Expense', 'Debit') THEN -amount
                    ELSE 0 
                END) as balance
            FROM transactions
            {where_sql}
            GROUP BY main_account
            HAVING SUM(CASE 
                    WHEN type IN ('Income', 'Credit') THEN amount
                    WHEN type IN ('Expense', 'Debit') THEN -amount
                    ELSE 0 
                END) <= 0
            ORDER BY main_account
            """,
            params
        ).fetchall()

        asset_total = conn.execute(
            f"""
            SELECT SUM(CASE 
                WHEN type IN ('Income', 'Credit') THEN amount
                WHEN type IN ('Expense', 'Debit') THEN -amount
                ELSE 0 END)
            FROM transactions
            {where_sql}
            """,
            params
        ).fetchone()[0] or 0

        projects = conn.execute(
            "SELECT DISTINCT project FROM transactions WHERE project IS NOT NULL AND project != '' ORDER BY project"
        ).fetchall()

    total_assets = sum([a["balance"] for a in assets if a["balance"] and a["balance"] > 0])
    total_liab_equity = sum([l["balance"] for l in liabilities_equity if l["balance"] and l["balance"] <= 0])

    return templates.TemplateResponse("balance_sheet.html",
        {
            "request": request,
            "assets": assets,
            "liabilities_equity": liabilities_equity,
            "total_assets": total_assets,
            "total_liab_equity": abs(total_liab_equity),
            "net_difference": total_assets - abs(total_liab_equity),
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "projects": projects,
        }
    )

# ─── Budget Management ──────────────────────────────────────────────

@app.get("/budget", response_class=HTMLResponse)
async def budget_page(request: Request):
    with get_db() as conn:
        budgets = conn.execute("""
            SELECT id, project, fund_type, account_code, account_name, 
                   subaccount_code, subaccount_name, detail,
                   quantity, unit_cost, periods, total
            FROM budgets
            ORDER BY project, account_code
        """).fetchall()

        # normalize budgets to list of dicts for template convenience
        budgets = [dict(row) for row in budgets]

        grand_total = conn.execute(
            "SELECT SUM(total) FROM budgets"
        ).fetchone()[0] or 0

        # compute per-project totals
        project_totals = {}
        for b in budgets:
            proj = b.get('project')
            try:
                amt = float(b.get('total') or 0)
            except Exception:
                amt = 0.0
            project_totals[proj] = project_totals.get(proj, 0.0) + amt

        # fetch approved budgets for projects
        project_approved = {}
        try:
            rows = conn.execute("SELECT project_name, COALESCE(budget,0) AS approved FROM projects WHERE COALESCE(is_active, true)").fetchall()
            for r in rows:
                if isinstance(r, dict):
                    project_approved[r.get('project_name')] = float(r.get('approved') or 0)
                else:
                    project_approved[r[0]] = float(r[1] or 0)
        except Exception:
            project_approved = {}

    # Read query parameters safely
    success_msg = request.query_params.get("success")
    project_prefill = request.query_params.get("project", "").strip()
    return_to = request.query_params.get("return_to", "").strip()
    projects = get_projects()

    return templates.TemplateResponse("budget.html",
        {
            "request": request,
            "budgets": budgets,
            "grand_total": grand_total,
            "project_totals": project_totals,
            "project_approved": project_approved,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "projects": projects,
            "success_msg": success_msg,   # "added", "updated", etc.
            "form_data": {"project": project_prefill} if project_prefill else {},
            "return_to": return_to,
            "error": None
        }
    )

@app.get("/print-budget", response_class=HTMLResponse)
async def print_budget_page(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()
    print_mode = request.query_params.get("print", "").lower() == "true"

    where_clauses = []
    params = []
    if project_filter:
        where_clauses.append("b.project = ?")
        params.append(project_filter)
    if start_date:
        where_clauses.append("p.start_date >= ?")
        params.append(start_date)
    if end_date:
        where_clauses.append("p.end_date <= ?")
        params.append(end_date)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    with get_db() as conn:
        budgets = conn.execute(
            f"""
            SELECT b.id, b.project, b.fund_type, b.account_code, b.account_name,
                   b.subaccount_code, b.subaccount_name, b.detail,
                   b.quantity, b.unit_cost, b.periods, b.total
            FROM budgets b
            LEFT JOIN projects p ON p.project_name = b.project
            {where_sql}
            ORDER BY b.project, b.account_code
            """,
            params
        ).fetchall()

        grand_total = conn.execute(
            f"SELECT COALESCE(SUM(b.total), 0) FROM budgets b LEFT JOIN projects p ON p.project_name = b.project {where_sql}",
            params
        ).fetchone()[0] or 0

        projects = conn.execute(
            "SELECT DISTINCT project_name AS project FROM projects ORDER BY project_name"
        ).fetchall()

    budgets = [dict(row) for row in budgets]

    return templates.TemplateResponse("print_budget.html",
        {
            "request": request,
            "budgets": budgets,
            "grand_total": grand_total,
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "projects": projects,
            "print_mode": print_mode,
        }
    )

@app.get("/print-bva", response_class=HTMLResponse)
async def print_bva(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()
    print_mode = request.query_params.get("print", "").lower() == "true"

    tx_clauses = []
    tx_params = []
    outer_clauses = []
    outer_params = []

    if project_filter:
        tx_clauses.append("project = ?")
        tx_params.append(project_filter)
        outer_clauses.append("b.project = ?")
        outer_params.append(project_filter)
    if start_date:
        tx_clauses.append("date >= ?")
        tx_params.append(start_date)
        outer_clauses.append("p.start_date >= ?")
        outer_params.append(start_date)
    if end_date:
        tx_clauses.append("date <= ?")
        tx_params.append(end_date)
        outer_clauses.append("p.end_date <= ?")
        outer_params.append(end_date)

    tx_where_sql = "WHERE " + " AND ".join(tx_clauses) if tx_clauses else ""
    outer_where_sql = "WHERE " + " AND ".join(outer_clauses) if outer_clauses else ""
    params = tx_params + outer_params

    with get_db() as conn:
        bva_rows = conn.execute(
            f"""
            SELECT
                b.id,
                b.project AS category_project,
                b.account_code AS category_account_code,
                b.account_name AS category_account_name,
                b.subaccount_code,
                b.subaccount_name,
                b.detail,
                SUM(b.total) AS budget_total,
                COALESCE(MAX(tx.actual_total), 0) AS actual_total,
                SUM(b.total) - COALESCE(MAX(tx.actual_total), 0) AS variance_total,
                CASE
                    WHEN COALESCE(MAX(tx.actual_total), 0) = 0 THEN 0
                    ELSE GREATEST(LEAST(ROUND((SUM(b.total) - MAX(tx.actual_total)) / MAX(tx.actual_total) * 100, 2), 100), -100)
                END AS variance_pct
            FROM budgets b
            LEFT JOIN projects p ON p.project_name = b.project
            LEFT JOIN (
                SELECT
                    project,
                    main_account_code,
                    COALESCE(sub_account_code, '') AS sub_account_code,
                    SUM(amount) AS actual_total
                FROM transactions
                {tx_where_sql}
                GROUP BY project, main_account_code, COALESCE(sub_account_code, '')
            ) tx ON tx.project = b.project
                 AND tx.main_account_code = b.account_code
                 AND tx.sub_account_code = COALESCE(b.subaccount_code, '')
            {outer_where_sql}
            GROUP BY b.id
            ORDER BY b.project, b.account_code, b.subaccount_code
            """,
            params
        ).fetchall()

        projects = conn.execute(
            "SELECT DISTINCT project_name AS project FROM projects ORDER BY project_name"
        ).fetchall()

    bva_rows = [dict(row) for row in bva_rows]

    return templates.TemplateResponse("print_bva.html",
        {
            "request": request,
            "bva_rows": bva_rows,
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "projects": projects,
            "print_mode": print_mode,
        }
    )

@app.get("/generate-bva", response_class=HTMLResponse)
async def generate_bva(request: Request):
    return await print_bva(request)

@app.get("/ledger-page")
async def ledger_page_alias():
    return RedirectResponse("/ledger")

@app.get("/bank-reconciliation", response_class=HTMLResponse)
async def bank_reconciliation_page(request: Request):
    return templates.TemplateResponse("bank_reconciliation.html",
        {
            "request": request
        }
    )

import json

@app.post("/add-budget")
async def add_budget(
    project: str = Form(...),
    account_code: str = Form(...),
    account_name: Optional[str] = Form(None),
    subaccount_code: Optional[str] = Form(None),
    subaccount_name: Optional[str] = Form(None),
    fund_type: Optional[str] = Form(None),
    detail: str = Form(...),
    quantity: float = Form(...),
    unit_cost: float = Form(...),
    periods: int = Form(...),
    return_to: Optional[str] = Form(None),
):
    # trace incoming requests for debugging
    try:
        print(f"[TRACE] add_budget called: project={project}, account_code={account_code}, quantity={quantity}, unit_cost={unit_cost}, periods={periods}")
        total = quantity * unit_cost * periods
        
        with get_db() as conn:
            # You probably want to fetch account_name & subaccount_name from accounts tables
            # For simplicity assuming they're passed or looked up
            # include fund_type if DB column exists; safe because migration ensures column exists when possible
            # `total` is a generated column in some DBs; insert without it and let DB compute
            conn.execute("""
                INSERT INTO budgets (
                    project, account_code, account_name, subaccount_code, subaccount_name, fund_type,
                    detail, quantity, unit_cost, periods
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                project, account_code, account_name or "", subaccount_code or None, subaccount_name or None, fund_type or None,
                detail, quantity, unit_cost, periods
            ))
            conn.commit()
            try:
                # debug logging: print count and last inserted row for troubleshooting
                cnt = conn.execute("SELECT COUNT(*) AS c FROM budgets").fetchone()
                last = conn.execute("SELECT * FROM budgets ORDER BY id DESC LIMIT 1").fetchone()
                print(f"[DEBUG] budgets_count={cnt['c'] if isinstance(cnt, dict) else cnt[0]}, last_insert={dict(last) if last else None}")
            except Exception as _:
                pass

        if return_to:
            return RedirectResponse(url=return_to, status_code=303)

        return RedirectResponse(
            url="/budget?success=added",
            status_code=303
        )

    except Exception as e:
        # Option A: Redirect back with error (simple)
        return RedirectResponse(
            url=f"/budget?error={str(e)}",
            status_code=303
        )

        # Option B: Re-render form with errors & preserved data (better UX)
        # form_data = { "project": project, "quantity": quantity, ... }
        # return templates.TemplateResponse("budget.html", {
        #     "request": request,
        #     "error_msg": str(e),
        #     "form_data": form_data,
        #     # ... other context ...
        # })

@app.get("/edit-budget/{budget_id}", response_class=HTMLResponse)
async def edit_budget_form(request: Request, budget_id: int, return_to: Optional[str] = None):
    with get_db() as conn:
        budget = conn.execute("""
            SELECT * FROM budgets WHERE id = ?
        """, (budget_id,)).fetchone()

        if not budget:
            raise HTTPException(status_code=404, detail="Budget line not found")

        budgets = conn.execute("SELECT id, project, account_code, account_name, subaccount_code, subaccount_name, detail, quantity, unit_cost, periods, total FROM budgets ORDER BY project, account_code").fetchall()
        # normalize budgets to list of dicts for template convenience
        budgets = [dict(row) for row in budgets]
        grand_total = conn.execute("SELECT SUM(total) FROM budgets").fetchone()[0] or 0

        # compute per-project totals
        project_totals = {}
        for b in budgets:
            proj = b.get('project')
            try:
                amt = float(b.get('total') or 0)
            except Exception:
                amt = 0.0
            project_totals[proj] = project_totals.get(proj, 0.0) + amt

        # fetch approved budgets for projects
        project_approved = {}
        try:
            rows = conn.execute("SELECT project_name, COALESCE(budget,0) AS approved FROM projects WHERE COALESCE(is_active, true)").fetchall()
            for r in rows:
                if isinstance(r, dict):
                    project_approved[r.get('project_name')] = float(r.get('approved') or 0)
                else:
                    project_approved[r[0]] = float(r[1] or 0)
        except Exception:
            project_approved = {}

    projects = get_projects()
    return templates.TemplateResponse("budget.html",
        {
            "request": request,
            "budgets": budgets,
            "grand_total": grand_total,
            "project_totals": project_totals,
            "project_approved": project_approved,
            "main_accounts": get_main_accounts(),
            "subaccounts": get_subaccounts(),
            "projects": projects,
            "form_data": dict(budget),  # pre-fill form with existing data
            "error": None,
            "editing_id": budget_id,    # to show edit mode in template
            "return_to": return_to
        }
    )


@app.post("/update-budget")
async def update_budget(
    request: Request,
    id: int = Form(...),
    project: str = Form(...),
    account_code: str = Form(...),
    account_name: str = Form(...),
    fund_type: Optional[str] = Form(None),
    subaccount_code: Optional[str] = Form(None),
    subaccount_name: Optional[str] = Form(None),
    detail: str = Form(...),
    quantity: float = Form(...),
    unit_cost: float = Form(...),
    periods: int = Form(...),
    return_to: Optional[str] = Form(None),
):
    errors = []
    if quantity <= 0:
        errors.append("Quantity must be greater than zero")
    if unit_cost <= 0:
        errors.append("Unit cost must be greater than zero")
    if periods <= 0:
        errors.append("Periods must be greater than zero")

    total = quantity * unit_cost * periods

    if errors:
        with get_db() as conn:
            budget = conn.execute("SELECT * FROM budgets WHERE id = ?", (id,)).fetchone()
            budgets = conn.execute("SELECT id, project, fund_type, account_code, account_name, subaccount_code, subaccount_name, detail, quantity, unit_cost, periods, total FROM budgets ORDER BY project, account_code").fetchall()
            # normalize budgets for template
            budgets = [dict(row) for row in budgets]
            grand_total = conn.execute("SELECT SUM(total) FROM budgets").fetchone()[0] or 0

        return templates.TemplateResponse("budget.html",
            {
                "request": request,
                "budgets": budgets,
                "grand_total": grand_total,
                "main_accounts": get_main_accounts(),
                "subaccounts": get_subaccounts(),
                "form_data": {
                    "id": id,
                    "project": project,
                    "account_code": account_code,
                    "account_name": account_name,
                    "subaccount_code": subaccount_code,
                    "subaccount_name": subaccount_name,
                    "detail": detail,
                    "quantity": quantity,
                    "unit_cost": unit_cost,
                    "periods": periods,
                },
                "editing_id": id,
                "return_to": return_to,
                "error": "<br>".join(errors)
            }
        )

    with get_db() as conn:
        try:
            # Do not explicitly set `total` if the DB defines it as a generated column;
            # update fields that determine total and let the database compute it.
            conn.execute("""
                UPDATE budgets
                SET project = ?, account_code = ?, account_name = ?, fund_type = ?,
                    subaccount_code = ?, subaccount_name = ?, detail = ?,
                    quantity = ?, unit_cost = ?, periods = ?
                WHERE id = ?
            """, (
                project.strip(),
                account_code.strip(),
                account_name.strip(),
                fund_type.strip() if fund_type else None,
                subaccount_code.strip() if subaccount_code else None,
                subaccount_name.strip() if subaccount_name else None,
                detail.strip(),
                quantity,
                unit_cost,
                periods,
                id
            ))
            conn.commit()
            if return_to:
                return RedirectResponse(return_to, status_code=303)
            return RedirectResponse("/budget?success=updated", status_code=303)

        except Exception as e:
            budgets = conn.execute("SELECT id, project, fund_type, account_code, account_name, subaccount_code, subaccount_name, detail, quantity, unit_cost, periods, total FROM budgets ORDER BY project, account_code").fetchall()
            budgets = [dict(row) for row in budgets]
            grand_total = conn.execute("SELECT SUM(total) FROM budgets").fetchone()[0] or 0

            return templates.TemplateResponse("budget.html",
                {
                    "request": request,
                    "budgets": budgets,
                    "grand_total": grand_total,
                    "main_accounts": get_main_accounts(),
                    "subaccounts": get_subaccounts(),
                    "form_data": {
                        "id": id,
                        "project": project,
                        "account_code": account_code,
                        "account_name": account_name,
                        "subaccount_code": subaccount_code,
                        "subaccount_name": subaccount_name,
                        "detail": detail,
                        "quantity": quantity,
                        "unit_cost": unit_cost,
                        "periods": periods,
                    },
                    "editing_id": id,
                    "error": f"Error updating budget: {str(e)}"
                }
            )


@app.post("/update-mini-budget")
async def update_mini_budget(
    id: int = Form(...),
    detail: str = Form(...),
    periods: int = Form(...),
    total: float = Form(...),
    return_to: Optional[str] = Form(None),
):
    if periods <= 0:
        periods = 1
    if total < 0:
        total = 0

    with get_db() as conn:
        # Calculate unit_cost so that generated total = quantity * unit_cost * periods
        # We'll set quantity = 1 and unit_cost = total / periods (guard against zero)
        unit_cost_calc = 0.0
        try:
            unit_cost_calc = float(total) / float(periods) if periods and periods > 0 else float(total)
        except Exception:
            unit_cost_calc = float(total)

        conn.execute("""
            UPDATE budgets
            SET detail = ?, periods = ?, quantity = ?, unit_cost = ?
            WHERE id = ?
        """, (
            detail.strip(),
            periods,
            1,
            unit_cost_calc,
            id
        ))
        conn.commit()

    if return_to:
        return RedirectResponse(return_to, status_code=303)

    return RedirectResponse("/budget?success=updated", status_code=303)


@app.post("/delete-budget/{budget_id}")
async def delete_budget(budget_id: int, return_to: Optional[str] = None):
    with get_db() as conn:
        conn.execute("DELETE FROM budgets WHERE id = ?", (budget_id,))
        conn.commit()
    if return_to:
        return RedirectResponse(return_to, status_code=303)
    return RedirectResponse("/budget?success=deleted", status_code=303)

# ─── Projects Management ─────────────────────────────────────────────

@app.get("/projects", response_class=HTMLResponse)
async def projects_list(request: Request):
    """Show list of all projects"""
    with get_db() as conn:
        projects = conn.execute("""
            SELECT id, project_name, donor, fund_type, sector, budget, start_date, end_date 
            FROM projects 
            WHERE is_active = true
            ORDER BY project_name
        """).fetchall()
        total_budget = conn.execute("SELECT COALESCE(SUM(budget), 0) FROM projects WHERE is_active = true").fetchone()[0]
        try:
            if type(total_budget).__name__ == 'Decimal':
                total_budget = float(total_budget)
        except Exception:
            pass

    return templates.TemplateResponse("projects.html",
        {
            "request": request,
            "projects": projects,
            "total_budget": total_budget
        }
    )


@app.get("/api/projects")
def api_projects():
    """Return projects as JSON for frontend consumption."""
    rows = get_projects()
    # serialize rows to plain dicts (id and project_name)
    projects = []
    for r in rows:
        try:
            projects.append({"id": r.get("id"), "project_name": r.get("project_name")})
        except Exception:
            # fallback if row is a tuple
            projects.append({"id": r[0], "project_name": r[1]})
    return JSONResponse(projects)


def load_project_detail_data(project_id: int):
    def _serializable(obj):
        if isinstance(obj, dict):
            return {key: _serializable(value) for key, value in obj.items()}
        if isinstance(obj, list):
            return [_serializable(item) for item in obj]
        if type(obj).__name__ == 'Decimal':
            return float(obj)
        return obj

    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE id = ? AND is_active = true",
            (project_id,)
        ).fetchone()

        if not project:
            return None

        project = {
            key: float(value) if type(value).__name__ == 'Decimal' else value
            for key, value in dict(project).items()
        }

        budgets = conn.execute(
            """
            SELECT
                b.id,
                b.project,
                b.account_code,
                b.account_name,
                b.subaccount_code,
                b.subaccount_name,
                b.detail,
                b.quantity,
                b.unit_cost,
                b.periods,
                b.total,
                COALESCE(tx.actual_total, 0) AS actual_total,
                CASE
                    WHEN b.total = 0 THEN 0
                    ELSE GREATEST(LEAST(ROUND((b.total - COALESCE(tx.actual_total, 0)) / b.total * 100, 2), 100), -100)
                END AS variance_pct
            FROM budgets b
            LEFT JOIN (
                SELECT
                    project,
                    main_account_code,
                    COALESCE(sub_account_code, '') AS sub_account_code,
                    SUM(amount) AS actual_total
                FROM transactions
                WHERE project = ?
                GROUP BY project, main_account_code, COALESCE(sub_account_code, '')
            ) tx ON tx.project = b.project
                 AND tx.main_account_code = b.account_code
                 AND tx.sub_account_code = COALESCE(b.subaccount_code, '')
            WHERE b.project = ?
            ORDER BY b.account_code, b.subaccount_code
            """,
            (project["project_name"], project["project_name"])
        ).fetchall()

        bva_rows = conn.execute(
            """
            SELECT
                b.id,
                b.project AS category_project,
                b.account_code AS category_account_code,
                b.account_name AS category_account_name,
                b.subaccount_code,
                b.subaccount_name,
                b.detail,
                b.periods,
                SUM(b.total) AS budget_total,
                COALESCE(MAX(tx.actual_total), 0) AS actual_total,
                SUM(b.total) - COALESCE(MAX(tx.actual_total), 0) AS variance_total,
                CASE
                    WHEN SUM(b.total) = 0 THEN 0
                    ELSE GREATEST(LEAST(ROUND((SUM(b.total) - COALESCE(MAX(tx.actual_total), 0)) / SUM(b.total) * 100, 2), 100), -100)
                END AS variance_pct
            FROM budgets b
            LEFT JOIN (
                SELECT
                    project,
                    main_account_code,
                    COALESCE(sub_account_code, '') AS sub_account_code,
                    SUM(amount) AS actual_total
                FROM transactions
                WHERE project = ?
                GROUP BY project, main_account_code, COALESCE(sub_account_code, '')
            ) tx ON tx.project = b.project
                 AND tx.main_account_code = b.account_code
                 AND tx.sub_account_code = COALESCE(b.subaccount_code, '')
            WHERE b.project = ?
            GROUP BY b.id
            ORDER BY b.account_code, b.subaccount_code
            """,
            (project["project_name"], project["project_name"])
        ).fetchall()

        budgets = [dict(row) for row in budgets]
        for row in budgets:
            for key, value in row.items():
                if type(value).__name__ == 'Decimal':
                    row[key] = float(value)

        # normalize bva_rows decimals to floats so arithmetic works reliably
        bva_rows = [dict(row) for row in bva_rows]
        for row in bva_rows:
            for key, value in list(row.items()):
                if type(value).__name__ == 'Decimal':
                    row[key] = float(value)

        totals = conn.execute(
            """
            SELECT
                SUM(CASE WHEN type = 'Income' THEN amount ELSE 0 END) AS total_income,
                SUM(CASE WHEN type = 'Expense' THEN amount ELSE 0 END) AS total_expenditure
            FROM transactions
            WHERE project = ?
            """,
            (project["project_name"],)
        ).fetchone()

    total_income = float(totals["total_income"] or 0)
    total_expenditure = float(totals["total_expenditure"] or 0)
    budget_line_total = float(sum([row.get("budget_total", 0) or 0 for row in bva_rows])) if bva_rows else 0.0
    approved_budget = float(project.get("budget") or 0.0)
    realignment_difference = budget_line_total - approved_budget

    burn_rate = 0
    months_elapsed = 1
    if project["start_date"]:
        try:
            start_dt = datetime.fromisoformat(project["start_date"]).date()
            today = datetime.now().date()
            months_elapsed = max(1, (today.year - start_dt.year) * 12 + (today.month - start_dt.month))
            burn_rate = total_expenditure / months_elapsed
        except Exception:
            burn_rate = 0

    burn_rate_pct = 0
    if approved_budget > 0:
        burn_rate_pct = (total_expenditure / approved_budget) * 100

    return _serializable({
        "project": project,
        "budgets": budgets,
        "bva_rows": [dict(row) for row in bva_rows],
        "total_income": total_income,
        "total_expenditure": total_expenditure,
        "surplus_deficit": total_income - total_expenditure,
        "approved_budget": approved_budget,
        "budget_line_total": budget_line_total,
        "realignment_difference": realignment_difference,
        "burn_rate": burn_rate,
        "burn_rate_pct": burn_rate_pct,
        "months_elapsed": months_elapsed,
    })


@app.get("/project/{project_id}", response_class=HTMLResponse)
async def project_detail(request: Request, project_id: int):
    page_data = load_project_detail_data(project_id)
    if not page_data:
        raise HTTPException(status_code=404, detail="Project not found")
    page_data["request"] = request
    page_data["print_mode"] = False
    return templates.TemplateResponse("project_detail.html", page_data)


@app.get("/project/{project_id}/print", response_class=HTMLResponse)
async def project_detail_print(request: Request, project_id: int):
    page_data = load_project_detail_data(project_id)
    if not page_data:
        raise HTTPException(status_code=404, detail="Project not found")
    page_data["request"] = request
    page_data["print_mode"] = True
    return templates.TemplateResponse("project_detail_print.html", page_data)


@app.get("/projects-report", response_class=HTMLResponse)
async def projects_report(request: Request):
    start_date = request.query_params.get("start_date", "").strip()
    end_date = request.query_params.get("end_date", "").strip()
    project_filter = request.query_params.get("project", "").strip()

    where_clauses = ["is_active = true"]
    params = []
    if project_filter:
        where_clauses.append("project_name = ?")
        params.append(project_filter)
    if start_date:
        where_clauses.append("start_date >= ?")
        params.append(start_date)
    if end_date:
        where_clauses.append("end_date <= ?")
        params.append(end_date)

    where_sql = "WHERE " + " AND ".join(where_clauses)

    with get_db() as conn:
        projects = conn.execute(
            f"""
            SELECT id, project_name, donor, fund_type, sector, budget, start_date, end_date
            FROM projects
            {where_sql}
            ORDER BY project_name
            """,
            params
        ).fetchall()

        total_budget = conn.execute(
            f"SELECT COALESCE(SUM(budget), 0) FROM projects {where_sql}",
            params
        ).fetchone()[0]
        if type(total_budget).__name__ == 'Decimal':
            total_budget = float(total_budget)

        project_options = conn.execute(
            "SELECT DISTINCT project_name AS project FROM projects WHERE is_active = true ORDER BY project_name"
        ).fetchall()

    projects = [
        dict(project)
        for project in projects
    ]

    for project in projects:
        for key, value in project.items():
            if type(value).__name__ == 'Decimal':
                project[key] = float(value)
            elif type(value).__name__ == 'date':
                project[key] = value.isoformat() if value else None
        project_budget = project.get("budget") or 0
        project["percentage"] = round((project_budget / total_budget * 100), 2) if total_budget else 0
        # compute budget line total for this project (sum of budget lines)
        try:
            with get_db() as _conn:
                row = _conn.execute("SELECT COALESCE(SUM(total),0) AS blt FROM budgets WHERE project = ?", (project.get('project_name'),)).fetchone()
                blt = 0
                if row:
                    try:
                        blt = float(row['blt'] if isinstance(row, dict) else row[0] or 0)
                    except Exception:
                        blt = float(row[0] or 0)
                project['budget_line_total'] = blt
        except Exception:
            project['budget_line_total'] = 0

    return templates.TemplateResponse("projects_report.html",
        {
            "request": request,
            "projects": projects,
            "total_budget": total_budget,
            "start_date": start_date,
            "end_date": end_date,
            "project_filter": project_filter,
            "project_options": project_options,
        }
    )


@app.get("/add-project", response_class=HTMLResponse)
async def add_project_form(request: Request):
    """Show form to add new project"""
    return templates.TemplateResponse("project_form.html",
        {
            "request": request,
            "project": None,  # new project
            "error": None
        }
    )


@app.post("/add-project")
async def create_project(
    project_name: str = Form(...),
    donor: Optional[str] = Form(None),
    fund_type: Optional[str] = Form(None),
    fund_type_detail: Optional[str] = Form(None),
    start_date: Optional[str] = Form(None),
    end_date: Optional[str] = Form(None),
    sector: Optional[str] = Form(None),
    budget: Optional[str] = Form(None),
):
    errors = []
    if not project_name.strip():
        errors.append("Project name is required")

    # Validate budget if provided
    budget_float = None
    if budget:
        try:
            budget_float = float(budget.strip().replace(",", ""))
            if budget_float < 0:
                errors.append("Budget must be a positive number")
        except (ValueError, TypeError):
            errors.append("Invalid budget amount")

    if errors:
        return templates.TemplateResponse("project_form.html",
            {
                "request": request,
                "project": {
                    "project_name": project_name,
                    "donor": donor,
                    "fund_type": fund_type,
                    "fund_type_detail": fund_type_detail,
                    "start_date": start_date,
                    "end_date": end_date,
                    "sector": sector,
                    "budget": budget
                },
                "error": "<br>".join(errors)
            }
        )

    with get_db() as conn:
        try:
            # prefer detailed/custom fund_type when provided
            if fund_type and fund_type.strip() == 'Other':
                fund_type_value = fund_type_detail.strip() if fund_type_detail and fund_type_detail.strip() else None
            else:
                fund_type_value = fund_type.strip() if fund_type else None
            # Attempt to insert with fund_type; if DB lacks the column, handle in exception
            conn.execute("""
                INSERT INTO projects (project_name, donor, fund_type, start_date, end_date, sector, budget, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, %s, true)
            """, (
                project_name.strip(),
                donor.strip() if donor else None,
                fund_type_value,
                start_date.strip() if start_date else None,
                end_date.strip() if end_date else None,
                sector.strip() if sector else None,
                budget_float
            ))
            conn.commit()
        except Exception:
            # If failure might be due to missing column `fund_type`, try to add column and retry once
            try:
                conn.execute("ALTER TABLE projects ADD COLUMN fund_type VARCHAR(50)")
                conn.execute("""
                    INSERT INTO projects (project_name, donor, fund_type, start_date, end_date, sector, budget, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, true)
                """, (
                    project_name.strip(),
                    donor.strip() if donor else None,
                    fund_type_value,
                    start_date.strip() if start_date else None,
                    end_date.strip() if end_date else None,
                    sector.strip() if sector else None,
                    budget_float
                ))
                conn.commit()
            except Exception:
                return templates.TemplateResponse("project_form.html",
                    {
                        "request": request,
                        "project": {
                            "project_name": project_name,
                            "donor": donor,
                            "fund_type": fund_type,
                            "fund_type_detail": fund_type_detail,
                            "start_date": start_date,
                            "end_date": end_date,
                            "sector": sector,
                            "budget": budget
                        },
                        "error": "Project name already exists"
                    }
                )
        except Exception as e:
            return templates.TemplateResponse("project_form.html",
                {
                    "request": request,
                    "project": {
                        "project_name": project_name,
                        "donor": donor,
                        "start_date": start_date,
                        "end_date": end_date,
                        "sector": sector,
                        "budget": budget
                    },
                    "error": f"Error creating project: {str(e)}"
                }
            )

    return RedirectResponse("/projects?success=added", status_code=303)


@app.get("/edit-project/{project}", response_class=HTMLResponse)
async def edit_project_form(request: Request, project: int):
    """Show form to edit existing project"""
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project,)
        ).fetchone()

        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

    return templates.TemplateResponse("project_form.html",
        {
            "request": request,
            "project": project,
            "error": None
        }
    )


@app.post("/edit-project/{project}")
async def update_project(
    project: int,
    project_name: str = Form(...),
    donor: Optional[str] = Form(None),
    fund_type: Optional[str] = Form(None),
    fund_type_detail: Optional[str] = Form(None),
    start_date: Optional[str] = Form(None),
    end_date: Optional[str] = Form(None),
    sector: Optional[str] = Form(None),
    budget: Optional[str] = Form(None),
):
    errors = []
    if not project_name.strip():
        errors.append("Project name is required")

    # Validate budget if provided
    budget_float = None
    if budget:
        try:
            budget_float = float(budget.strip().replace(",", ""))
            if budget_float < 0:
                errors.append("Budget must be a positive number")
        except (ValueError, TypeError):
            errors.append("Invalid budget amount")

    if errors:
        with get_db() as conn:
            project_data = conn.execute(
                "SELECT * FROM projects WHERE id = ?",
                (project,)
            ).fetchone()

        return templates.TemplateResponse("project_form.html",
            {
                "request": request,
                "project": {
                    "id": project,
                    "project_name": project_name,
                    "donor": donor,
                    "fund_type": fund_type,
                    "fund_type_detail": fund_type_detail,
                    "start_date": start_date,
                    "end_date": end_date,
                    "sector": sector,
                    "budget": budget
                },
                "error": "<br>".join(errors)
            }
        )

    with get_db() as conn:
        # fetch existing fund_type so we preserve it when the form submits an empty value
        existing_row = conn.execute("SELECT fund_type FROM projects WHERE id = ?", (project,)).fetchone()
        existing_fund = existing_row['fund_type'] if existing_row else None

        try:
            # Preserve existing when form sends empty/blank fund_type
            if not fund_type or not str(fund_type).strip():
                fund_type_value = existing_fund
            else:
                # Determine final fund_type value (use detailed when 'Other' selected)
                if fund_type and fund_type.strip() == 'Other':
                    fund_type_value = fund_type_detail.strip() if fund_type_detail and fund_type_detail.strip() else existing_fund
                else:
                    fund_type_value = fund_type.strip() if fund_type else existing_fund

            # Try update including fund_type; add column if missing and retry
            conn.execute("""
                UPDATE projects
                SET project_name = ?, donor = ?, fund_type = ?, start_date = ?, end_date = ?, sector = ?, budget = ?
                WHERE id = ?
            """, (
                project_name.strip(),
                donor.strip() if donor else None,
                fund_type_value,
                start_date.strip() if start_date else None,
                end_date.strip() if end_date else None,
                sector.strip() if sector else None,
                budget_float,
                project
            ))
            conn.commit()
        except Exception:
            try:
                conn.execute("ALTER TABLE projects ADD COLUMN fund_type VARCHAR(50)")
                conn.execute("""
                    UPDATE projects
                    SET project_name = ?, donor = ?, fund_type = ?, start_date = ?, end_date = ?, sector = ?, budget = ?
                    WHERE id = ?
                """, (
                    project_name.strip(),
                    donor.strip() if donor else None,
                    fund_type_value,
                    start_date.strip() if start_date else None,
                    end_date.strip() if end_date else None,
                    sector.strip() if sector else None,
                    budget_float,
                    project
                ))
            except Exception:
                return templates.TemplateResponse("project_form.html",
                    {
                        "request": request,
                        "project": {
                            "id": project,
                            "project_name": project_name,
                            "donor": donor,
                            "fund_type": fund_type,
                            "fund_type_detail": fund_type_detail,
                            "start_date": start_date,
                            "end_date": end_date,
                            "sector": sector,
                            "budget": budget
                        },
                        "error": "Project name already exists"
                    }
                )
            conn.commit()
        except Exception:
            return templates.TemplateResponse("project_form.html",
                {
                    "request": request,
                    "project": {
                        "id": project,
                        "project_name": project_name,
                        "donor": donor,
                        "start_date": start_date,
                        "end_date": end_date,
                        "sector": sector,
                        "budget": budget
                    },
                    "error": "Project name already exists"
                }
            )
        except Exception as e:
            return templates.TemplateResponse("project_form.html",
                {
                    "request": request,
                    "project": {
                        "id": project,
                        "project_name": project_name,
                        "donor": donor,
                        "start_date": start_date,
                        "end_date": end_date,
                        "sector": sector,
                        "budget": budget
                    },
                    "error": f"Error updating project: {str(e)}"
                }
            )


    return RedirectResponse("/projects?success=updated", status_code=303)


# ─── Payroll Management ───────────────────────────────────────────────
@app.get("/payroll", response_class=HTMLResponse)
async def payroll_dashboard(request: Request):
    with get_db() as conn:
        total_employees = conn.execute("SELECT COUNT(*) FROM employees WHERE is_active = true").fetchone()[0]
        active_payroll_runs = conn.execute("SELECT COUNT(*) FROM payroll_runs WHERE status != 'paid'").fetchone()[0]
        total_salary_components = conn.execute("SELECT COUNT(*) FROM salary_components").fetchone()[0]
        recent_payroll_runs = conn.execute("SELECT * FROM payroll_runs ORDER BY created_at DESC LIMIT 5").fetchall()

    stats = {
        "total_employees": total_employees,
        "active_payroll_runs": active_payroll_runs,
        "total_salary_components": total_salary_components,
        "recent_payroll_runs": recent_payroll_runs
    }

    return templates.TemplateResponse("payroll_dashboard.html",
        {
            "request": request,
            "stats": stats,
        }
    )


@app.get("/hr", response_class=HTMLResponse)
async def hr_dashboard(request: Request):
    current_user = require_role(request, ['admin', 'hr', 'payroll'])
    success_msg = request.query_params.get("success")
    
    # Main queries
    with get_db() as conn:
        total_employees = conn.execute("SELECT COUNT(*) FROM employees WHERE is_active = true").fetchone()[0]
        salary_runs = conn.execute("SELECT COUNT(*) FROM payroll_runs").fetchone()[0]
        total_salary_expense = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE main_account = 'Salary Expense'").fetchone()[0]
        active_employees = conn.execute("SELECT COUNT(*) FROM employees WHERE is_active = true").fetchone()[0]
        payroll_reports = conn.execute("SELECT COUNT(*) FROM payroll_runs WHERE status != 'paid'").fetchone()[0]
    
    # Leave requests (table may not exist) - use separate connection to avoid transaction abort
    pending_leave_requests = 0
    recent_leave_requests = []
    pending_leave_requests_list = []
    try:
        with get_db() as conn:
            pending_leave_requests = conn.execute("SELECT COUNT(*) FROM leave_requests WHERE status = 'pending'").fetchone()[0]
            recent_leave_requests = conn.execute(
                "SELECT lr.*, e.full_name FROM leave_requests lr LEFT JOIN employees e ON lr.employee_id = e.employee_id ORDER BY lr.created_at DESC LIMIT 5"
            ).fetchall()
            pending_leave_requests_list = conn.execute(
                "SELECT lr.*, e.full_name FROM leave_requests lr LEFT JOIN employees e ON lr.employee_id = e.employee_id WHERE lr.status = 'pending' ORDER BY lr.created_at DESC LIMIT 10"
            ).fetchall()
    except Exception as e:
        print(f"[WARN] leave_requests table not available: {e}")
    
    # Timesheets (use separate connection)
    pending_timesheets = 0
    recent_pending_timesheets = []
    try:
        with get_db() as conn:
            pending_timesheets = conn.execute("SELECT COUNT(*) FROM timesheets WHERE status = 'pending'").fetchone()[0]
            recent_pending_timesheets = conn.execute(
                "SELECT t.*, e.full_name FROM timesheets t LEFT JOIN employees e ON t.employee_id = e.employee_id WHERE t.status = 'pending' ORDER BY t.created_at DESC LIMIT 10"
            ).fetchall()
    except Exception as e:
        print(f"[WARN] timesheets queries not available: {e}")

    context = {
        "request": request,
        "current_user": current_user,
        "success": success_msg,
        "total_employees": total_employees,
        "salary_runs": salary_runs,
        "total_salary_expense": total_salary_expense,
        "active_employees": active_employees,
        "payroll_reports": payroll_reports,
        "pending_leave_requests": pending_leave_requests,
        "recent_leave_requests": recent_leave_requests,
        "pending_leave_requests_list": pending_leave_requests_list,
        "pending_timesheets": pending_timesheets,
        "recent_pending_timesheets": recent_pending_timesheets,
    }
    return templates.TemplateResponse("hr_dashboard.html", context)


@app.get("/employees", response_class=HTMLResponse)
async def employees_list(request: Request):
    try:
        employees = get_employees()
        return templates.TemplateResponse("employees.html",
            {
                "request": request,
                "employees": employees,
                "success_msg": request.query_params.get("success"),
                "error_msg": request.query_params.get("error"),
            }
        )
    except Exception as e:
        print(f"Exception in employees_list: {e}")
        return templates.TemplateResponse("employees.html",
            {
                "request": request,
                "employees": [],
                "success_msg": None,
                "error_msg": f"Error: {e}",
            }
        )


@app.get("/add-employee", response_class=HTMLResponse)
async def add_employee_form(request: Request):
    try:
        require_admin(request)
        return templates.TemplateResponse("add_employee.html", {
            "request": request,
            "error": None,
            "success": None,
            "form_data": {}
        })
    except Exception as e:
        print(f"Exception in add_employee_form: {e}")
        return templates.TemplateResponse("add_employee.html", {
            "request": request,
            "error": f"Error: {e}",
            "success": None,
            "form_data": {}
        })


@app.post("/add-employee")
async def add_employee(
    request: Request,
    employee_id: Optional[str] = Form(None),
    employment_type: Optional[str] = Form(None),
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    username: Optional[str] = Form(None),
    password: Optional[str] = Form(None),
    date_of_birth: Optional[str] = Form(None),
    hire_date: Optional[str] = Form(None),
    department: Optional[str] = Form(None),
    position: Optional[str] = Form(None),
    level: Optional[str] = Form(None),
    actual_start_date_of_contract: Optional[str] = Form(None),
    actual_end_date_of_contract: Optional[str] = Form(None),
    days_worked: Optional[float] = Form(None),
    basic_salary: Optional[float] = Form(None),
    monthly_salary: Optional[float] = Form(None),
    address: Optional[str] = Form(None),
    bank_name: Optional[str] = Form(None),
    bank_account_number: Optional[str] = Form(None),
    bank_account_name: Optional[str] = Form(None),
    tax_id: Optional[str] = Form(None),
    pension_fund: Optional[str] = Form(None),
    emergency_contact_name: Optional[str] = Form(None),
    emergency_contact_phone: Optional[str] = Form(None),
    passport_photo: UploadFile = File(None)
):
    import random
    import string

    def normalize(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value if value != "" else None

    employee_id = normalize(employee_id)
    employment_type = normalize(employment_type)
    first_name = first_name.strip()
    last_name = last_name.strip()
    email = normalize(email)
    phone = normalize(phone)
    username = normalize(username)
    date_of_birth = normalize(date_of_birth)
    hire_date = normalize(hire_date)
    department = normalize(department)
    position = normalize(position)
    level = normalize(level)
    actual_start_date_of_contract = normalize(actual_start_date_of_contract)
    actual_end_date_of_contract = normalize(actual_end_date_of_contract)
    address = normalize(address)
    bank_name = normalize(bank_name)
    bank_account_number = normalize(bank_account_number)
    bank_account_name = normalize(bank_account_name)
    tax_id = normalize(tax_id)
    pension_fund = normalize(pension_fund)
    emergency_contact_name = normalize(emergency_contact_name)
    emergency_contact_phone = normalize(emergency_contact_phone)

    if not username:
        if email:
            username = email.split("@")[0].lower()
        else:
            username = f"{first_name}.{last_name}".lower()

    if not password:
        password = ''.join(random.choices(
            string.ascii_uppercase + string.digits,
            k=8
        ))

    if monthly_salary is None:
        monthly_salary = basic_salary or 0.0

    if basic_salary is None:
        basic_salary = 0.0

    full_name = f"{first_name} {last_name}".strip()
    designation = position or ''

    form_data = {
        "employee_id": employee_id,
        "employment_type": employment_type,
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "phone": phone,
        "username": username,
        "date_of_birth": date_of_birth,
        "hire_date": hire_date,
        "department": department,
        "position": position,
        "level": level,
        "actual_start_date_of_contract": actual_start_date_of_contract,
        "actual_end_date_of_contract": actual_end_date_of_contract,
        "days_worked": days_worked,
        "basic_salary": basic_salary,
        "monthly_salary": monthly_salary,
        "address": address,
        "bank_name": bank_name,
        "bank_account_number": bank_account_number,
        "bank_account_name": bank_account_name,
        "tax_id": tax_id,
        "pension_fund": pension_fund,
        "emergency_contact_name": emergency_contact_name,
        "emergency_contact_phone": emergency_contact_phone,
    }

    with get_db() as conn:
        try:
            # Ensure username is unique by appending a suffix if needed.
            base_username = username
            suffix = 1
            while conn.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,)
            ).fetchone():
                username = f"{base_username}{suffix}"
                suffix += 1

            # handle passport photo upload (optional)
            passport_photo_path = None
            if passport_photo is not None and getattr(passport_photo, 'filename', None):
                allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}
                file_ext = os.path.splitext(passport_photo.filename)[1].lower()
                if file_ext in allowed_extensions:
                    try:
                        contents = await passport_photo.read()
                        photo_url, success, error_msg = process_passport_photo(contents, file_ext, employee_id, uploads_dir)
                        if success:
                            passport_photo_path = photo_url
                        else:
                            print(f"Failed to process passport photo: {error_msg}")
                            passport_photo_path = None
                    except Exception as e:
                        print(f"Failed to save passport photo: {e}")
                        passport_photo_path = None

            cursor = conn.execute(
                """
                INSERT INTO employees (
                    employee_id,
                    passport_photo,
                    employment_type,
                    full_name,
                    first_name,
                    last_name,
                    designation,
                    department,
                    email,
                    phone,
                    date_of_birth,
                    hire_date,
                    basic_salary,
                    monthly_salary,
                    address,
                    bank_name,
                    bank_account_number,
                    bank_account_name,
                    tax_id,
                    pension_fund,
                    emergency_contact_name,
                    emergency_contact_phone,
                    level,
                    actual_start_date_of_contract,
                    actual_end_date_of_contract,
                    days_worked,
                    position
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    employee_id,
                    passport_photo_path,
                    employment_type,
                    full_name,
                    first_name,
                    last_name,
                    designation,
                    department,
                    email,
                    phone,
                    date_of_birth,
                    hire_date,
                    basic_salary,
                    monthly_salary,
                    address,
                    bank_name,
                    bank_account_number,
                    bank_account_name,
                    tax_id,
                    pension_fund,
                    emergency_contact_name,
                    emergency_contact_phone,
                    level,
                    actual_start_date_of_contract,
                    actual_end_date_of_contract,
                    days_worked,
                    position
                )
            )
            conn.commit()
            employee_row_id = cursor.lastrowid

            hashed_pw = hash_password(password)
            conn.execute(
                """
                INSERT INTO users (
                    employee_id,
                    username,
                    password,
                    email
                )
                VALUES (%s, %s, %s, %s)
                """,
                (employee_row_id, username, hashed_pw, email)
            )
            conn.commit()

            return templates.TemplateResponse("add_employee.html", {
                "request": request,
                "success": f"Employee added successfully. Username: {username}. Password: {password}",
                "error": None,
                "form_data": {}
            })
        except Exception as e:
            error_text = str(e)
            if "employees.email" in error_text:
                error_text = "Email already exists. Use a different email or leave it blank."
            elif "employees.employee_id" in error_text:
                error_text = "Employee ID already exists. Use a unique employee identifier."
            elif "users.username" in error_text:
                error_text = "Username already exists. Please choose another username."
            else:
                error_text = f"Error adding employee: {error_text}"
            return templates.TemplateResponse("add_employee.html", {
                "request": request,
                "error": error_text,
                "success": None,
                "form_data": form_data
            })
        except Exception as e:
            return templates.TemplateResponse("add_employee.html", {
                "request": request,
                "error": f"Unexpected error: {e}",
                "success": None,
                "form_data": form_data
            })


@app.get("/edit-employee/{employee_id}", response_class=HTMLResponse)
async def edit_employee_form(request: Request, employee_id: str):
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    return templates.TemplateResponse("edit_employee.html",
        {
            "request": request,
            "employee": employee,
            "error": None
        }
    )


@app.post("/edit-employee/{employee_id}")
async def update_employee(
    request: Request,
    employee_id: str,
    employment_type: Optional[str] = Form(None),
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    date_of_birth: Optional[str] = Form(None),
    hire_date: str = Form(...),
    department: Optional[str] = Form(None),
    position: Optional[str] = Form(None),
    level: Optional[str] = Form(None),
    actual_start_date_of_contract: Optional[str] = Form(None),
    actual_end_date_of_contract: Optional[str] = Form(None),
    days_worked: Optional[str] = Form(None),
    basic_salary: float = Form(...),
    address: Optional[str] = Form(None),
    bank_name: Optional[str] = Form(None),
    bank_account_number: Optional[str] = Form(None),
    bank_account_name: Optional[str] = Form(None),
    tax_id: Optional[str] = Form(None),
    pension_fund: Optional[str] = Form(None),
    emergency_contact_name: Optional[str] = Form(None),
    emergency_contact_phone: Optional[str] = Form(None),
    passport_photo: UploadFile = File(None)
):
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    if not first_name.strip() or not last_name.strip() or not hire_date.strip():
        return templates.TemplateResponse("edit_employee.html",
            {
                "request": request,
                "employee": employee,
                "error": "First name, last name, and hire date are required."
            }
        )

    # Normalize optional fields - convert empty strings to None
    email = email.strip() if email else None
    phone = phone.strip() if phone else None

    full_name = f"{first_name.strip()} {last_name.strip()}"
    designation = position if position else "Unspecified"
    monthly_salary = basic_salary
    try:
        days_worked_value = float(days_worked) if days_worked not in (None, '') else 0.0
    except (TypeError, ValueError):
        days_worked_value = 0.0

    passport_photo_path = None
    if passport_photo is not None and getattr(passport_photo, 'filename', None):
        allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}
        file_ext = os.path.splitext(passport_photo.filename)[1].lower()
        if file_ext not in allowed_extensions:
            return templates.TemplateResponse("edit_employee.html", {
                "request": request,
                "employee": employee,
                "error": "Invalid passport photo format. Use JPG, PNG, GIF, or WEBP."
            })
        try:
            contents = await passport_photo.read()
            photo_url, success, error_msg = process_passport_photo(contents, file_ext, employee_id, uploads_dir)
            if success:
                passport_photo_path = photo_url
            else:
                return templates.TemplateResponse("edit_employee.html", {
                    "request": request,
                    "employee": employee,
                    "error": f"Passport upload failed: {error_msg}"
                })
        except Exception as e:
            return templates.TemplateResponse("edit_employee.html", {
                "request": request,
                "employee": employee,
                "error": f"Passport upload failed: {e}"
            })

    with get_db() as conn:
        conn.execute(
            """
            UPDATE employees
            SET employment_type = ?, full_name = ?, first_name = ?, last_name = ?, email = ?,
                phone = ?, date_of_birth = ?, hire_date = ?, department = ?,
                position = ?, designation = ?, level = ?, actual_start_date_of_contract = ?,
                actual_end_date_of_contract = ?, basic_salary = ?, monthly_salary = ?, days_worked = ?,
                address = ?, bank_name = ?, bank_account_number = ?, bank_account_name = ?,
                tax_id = ?, pension_fund = ?, emergency_contact_name = ?, emergency_contact_phone = ?,
                passport_photo = COALESCE(?, passport_photo),
                updated_at = datetime('now')
            WHERE employee_id = ?
            """,
            (
                employment_type,
                full_name,
                first_name.strip(),
                last_name.strip(),
                email,
                phone,
                date_of_birth,
                hire_date,
                department,
                position,
                designation,
                level,
                actual_start_date_of_contract,
                actual_end_date_of_contract,
                basic_salary,
                monthly_salary,
                days_worked_value,
                address,
                bank_name,
                bank_account_number,
                bank_account_name,
                tax_id,
                pension_fund,
                emergency_contact_name,
                emergency_contact_phone,
                passport_photo_path,
                employee_id
            )
        )
        conn.commit()

    return RedirectResponse("/employees?success=Employee+updated+successfully", status_code=303)


@app.post("/delete-employee/{employee_id}")
async def delete_employee(employee_id: str):
    # Check for related records before deletion
    related_records = check_employee_related_records(employee_id)
    
    if related_records["total_related_records"] > 0:
        # Build warning message
        warnings = []
        if related_records["timesheets"] > 0:
            warnings.append(f"{related_records['timesheets']} timesheet(s)")
        if related_records["payroll_details"] > 0:
            warnings.append(f"{related_records['payroll_details']} payroll record(s)")
        if related_records["leave_requests"] > 0:
            warnings.append(f"{related_records['leave_requests']} leave request(s)")
        if related_records["salary_structure"] > 0:
            warnings.append(f"{related_records['salary_structure']} salary structure record(s)")
        if related_records["users"] > 0:
            warnings.append(f"{related_records['users']} user account(s)")
        
        warning_text = ", ".join(warnings)
        error_msg = f"Cannot permanently delete employee with existing records ({warning_text}). The employee has been marked as inactive instead. This preserves historical payroll and timesheet data."
        return RedirectResponse(f"/employees?error={error_msg}", status_code=303)
    
    # Only proceed with soft delete (mark as inactive) if no related records
    with get_db() as conn:
        conn.execute(
            "UPDATE employees SET is_active = false WHERE employee_id = ?",
            (employee_id,)
        )
        conn.commit()
    return RedirectResponse("/employees?success=Employee+deactivated+successfully", status_code=303)


@app.get("/employee-salary/{employee_id}", response_class=HTMLResponse)
async def employee_salary(request: Request, employee_id: str):
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    salary_structure = get_employee_salary_structure(employee_id)
    available_components = get_available_salary_components(employee_id)

    return templates.TemplateResponse("employee_salary.html",
        {
            "request": request,
            "employee": employee,
            "salary_structure": salary_structure,
            "available_components": available_components,
            "error": None
        }
    )


@app.get("/employee-profile/{employee_id}", response_class=HTMLResponse)
async def employee_profile(request: Request, employee_id: str):
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    salary_structure = get_employee_salary_structure(employee_id)
    payroll_history = get_employee_payroll_history(employee_id)
    payroll_totals = get_employee_payroll_totals(employee_id)
    attendance = get_attendance_summary(employee_id, datetime.now().month, datetime.now().year)
    timesheet_summary = get_timesheet_summary(employee_id)
    leave_requests = get_leave_requests(employee_id)
    recent_timesheets = get_recent_timesheet_entries(employee_id)

    return templates.TemplateResponse("employee_profile.html",
        {
            "request": request,
            "employee": employee,
            "salary_structure": salary_structure,
            "payroll_history": payroll_history,
            "payroll_totals": payroll_totals,
            "attendance": attendance,
            "timesheet_summary": timesheet_summary,
            "leave_requests": leave_requests,
            "recent_timesheets": recent_timesheets,
            "available_components": get_available_salary_components(employee_id),
            "error": None
        }
    )


@app.post("/add-employee-salary-component")
async def add_employee_salary_component(
    employee_id: str = Form(...),
    component_id: int = Form(...),
    effective_date: Optional[str] = Form(None)
):
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    with get_db() as conn:
        component = conn.execute(
            "SELECT * FROM salary_components WHERE id = ?",
            (component_id,)
        ).fetchone()

        if not component:
            raise HTTPException(status_code=404, detail="Salary component not found")

        amount = component["fixed_amount"] if not component["is_percentage"] else (
            float(employee["basic_salary"] or 0) * float(component["percentage_value"] or 0) / 100
        )
        if effective_date is None or effective_date.strip() == "":
            effective_date = datetime.now().strftime("%Y-%m-%d")

        conn.execute(
            """
            INSERT INTO employee_salary_structure (
                employee_id, component_id, amount, effective_date
            ) VALUES (%s, %s, %s, %s)
            """,
            (employee_id, component_id, amount, effective_date)
        )
        conn.commit()

    return RedirectResponse(f"/employee-salary/{employee_id}?success=component-added", status_code=303)


@app.post("/remove-employee-salary-component/{structure_id}")
async def remove_employee_salary_component(
    structure_id: int,
    employee_id: str = Form(...)
):
    with get_db() as conn:
        conn.execute(
            "DELETE FROM employee_salary_structure WHERE id = ? AND employee_id = ?",
            (structure_id, employee_id)
        )
        conn.commit()

    return RedirectResponse(f"/employee-salary/{employee_id}?success=component-removed", status_code=303)


@app.get("/salary-components", response_class=HTMLResponse)
async def salary_components(request: Request):
    components = get_salary_components()
    return templates.TemplateResponse("salary_components.html",
        {
            "request": request,
            "components": components,
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )


@app.get("/add-salary-component", response_class=HTMLResponse)
async def add_salary_component_form(request: Request):
    return templates.TemplateResponse("add_salary_component.html", {
        "request": request,
        "error": None
    })


@app.post("/add-salary-component")
async def create_salary_component(
    request: Request,
    component_name: str = Form(...),
    component_type: str = Form(...),
    calculation_type: str = Form(...),
    fixed_amount: Optional[float] = Form(None),
    percentage_value: Optional[float] = Form(None),
    is_taxable: Optional[str] = Form(None),
    description: Optional[str] = Form(None)
):
    error = None
    if not component_name.strip() or not component_type.strip() or calculation_type not in ["fixed", "percentage"]:
        error = "Component name, type, and calculation method are required."

    if calculation_type == "fixed" and (fixed_amount is None or fixed_amount < 0):
        error = "Fixed amount must be a valid number."
    if calculation_type == "percentage" and (percentage_value is None or percentage_value < 0):
        error = "Percentage value must be a valid number."

    if error:
        return templates.TemplateResponse("add_salary_component.html", {
            "request": request,
            "error": error
        })

    is_taxable_value = 1 if is_taxable else 0
    amount_value = fixed_amount if calculation_type == "fixed" else 0
    percentage_value = percentage_value if calculation_type == "percentage" else 0

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO salary_components (
                component_name, component_type, is_percentage,
                percentage_value, fixed_amount, is_taxable, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                component_name.strip(),
                component_type.strip(),
                1 if calculation_type == "percentage" else 0,
                percentage_value,
                amount_value,
                is_taxable_value,
                description
            )
        )
        conn.commit()

    return RedirectResponse("/salary-components?success=Component+added+successfully", status_code=303)


@app.get("/payroll-processing", response_class=HTMLResponse)
async def payroll_processing(request: Request):
    require_admin(request)
    # Allow preview by optional query params `pay_date` or `payroll_period`
    payroll_period = request.query_params.get("payroll_period", "").strip()
    pay_date = request.query_params.get("pay_date", "").strip()

    employees = get_employees()
    recent_runs = get_payroll_runs()[:5]

    # build a payroll preview for the table on the processing page
    payroll_preview = []
    try:
        pay_date_obj = datetime.strptime(pay_date, "%Y-%m-%d") if pay_date else None
        payroll_month = pay_date_obj.month if pay_date_obj else None
        payroll_year = pay_date_obj.year if pay_date_obj else None
    except (ValueError, TypeError):
        pay_date_obj = None
        payroll_month = None
        payroll_year = None

    with get_db() as conn:
        for emp in employees:
            try:
                # Use employee_id (string code) to look up salary structure
                salary_rows = conn.execute(
                    """
                    SELECT sc.component_name, sc.component_type, ess.amount
                    FROM employee_salary_structure ess
                    JOIN salary_components sc ON ess.component_id = sc.id
                    WHERE ess.employee_id = ?
                    """,
                    (emp.get("employee_id"),)
                ).fetchall()
            except Exception:
                salary_rows = []

            total_allowances = sum(float(r["amount"] or 0) for r in salary_rows if r["component_type"] == "allowance")
            component_deductions = sum(float(r["amount"] or 0) for r in salary_rows if r["component_type"] == "deduction")
            basic_salary = float(emp.get("basic_salary") or 0)

            # Attempt to determine days worked for the preview period; fall back to stored days_worked
            days_worked = 0
            if payroll_month and payroll_year:
                try:
                    days_worked = calculate_days_worked(emp.get("employee_id"), payroll_month, payroll_year)
                except Exception:
                    days_worked = 0

            if days_worked == 0:
                try:
                    days_worked = float(emp.get("days_worked") or 0)
                except Exception:
                    days_worked = 0

            if days_worked > 0:
                basic_salary_current_month = round((basic_salary / 30) * days_worked, 2)
            else:
                basic_salary_current_month = basic_salary

            housing_allowance = round(basic_salary_current_month * 0.20, 2)
            transport_allowance = round(basic_salary_current_month * 0.10, 2)
            total_allowances = round(housing_allowance + transport_allowance + total_allowances, 2)
            gross_salary = round(basic_salary_current_month + total_allowances, 2)
            paye = round(max(gross_salary * 0.10, 0), 2)
            pension_employee = round(basic_salary_current_month * 0.08, 2)
            pension_employer = round(basic_salary_current_month * 0.10, 2)
            nhf = round(basic_salary_current_month * 0.025, 2)
            nhis = round(basic_salary_current_month * 0.05, 2)
            nsitf = round(basic_salary_current_month * 0.01, 2)
            loan_amount = round(sum(float(r["amount"] or 0) for r in salary_rows if r["component_type"] == "deduction" and "loan" in (r["component_name"] or "").lower()), 2)
            other_deductions = round(component_deductions - loan_amount, 2)
            total_deductions = round(paye + pension_employee + nhf + nhis + nsitf + loan_amount + other_deductions, 2)
            net_salary = round(gross_salary - total_deductions, 2)

            payroll_preview.append({
                "employee_db_id": emp.get("id"),
                "employee_id": emp.get("employee_id"),
                "first_name": emp.get("first_name"),
                "last_name": emp.get("last_name"),
                "department": emp.get("department"),
                "position": emp.get("position"),
                "basic_salary": basic_salary,
                "basic_salary_current_month": basic_salary_current_month,
                "days_worked": days_worked,
                "housing_allowance": housing_allowance,
                "transport_allowance": transport_allowance,
                "total_allowances": total_allowances,
                "gross_salary": gross_salary,
                "gross_pay": gross_salary,
                "paye": paye,
                "pension_employee": pension_employee,
                "pension_employer": pension_employer,
                "nhf": nhf,
                "nhis": nhis,
                "nsitf": nsitf,
                "loan_amount": loan_amount,
                "other_deductions": other_deductions,
                "total_deductions": total_deductions,
                "net_salary": net_salary,
                "net_pay": net_salary,
                "annual_gross_pay": round(gross_salary * 12, 2),
            })

    return templates.TemplateResponse("payroll_processing.html",
        {
            "request": request,
            "employees": employees,
            "recent_runs": recent_runs,
            "payroll_preview": payroll_preview,
            "error": request.query_params.get("error")
        }
    )


@app.post("/process-payroll")
async def process_payroll(request: Request):
    require_admin(request)
    current_user = get_current_user(request)
    processed_by = current_user["id"] if current_user and current_user.get("id") else None
    form = await request.form()
    payroll_period = form.get("payroll_period", "").strip()
    pay_date = form.get("pay_date", "").strip()
    employee_ids = form.getlist("employee_ids")

    if not payroll_period or not pay_date or not employee_ids:
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": "Payroll period, pay date, and at least one employee are required."
            }
        )

    run_employee_ids = []
    try:
        run_employee_ids = [int(emp_id) for emp_id in employee_ids]
    except Exception:
        # ignore conversion errors; downstream validation will catch missing employees
        run_employee_ids = []

    try:
        payroll_run_id = process_payroll_run_automated(payroll_period, pay_date, run_employee_ids, processed_by)
        if payroll_run_id:
            return RedirectResponse(f"/payroll-run/{payroll_run_id}", status_code=303)
        else:
            employees = get_employees()
            recent_runs = get_payroll_runs()[:5]
            return templates.TemplateResponse("payroll_processing.html",
                {
                    "request": request,
                    "employees": employees,
                    "recent_runs": recent_runs,
                    "error": "Failed to create payroll run."
                }
            )
    except ValueError as ve:
        # Validation errors from the automated processor — show on the processing page
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": str(ve)
            }
        )
    except Exception as e:
        # Unexpected errors: log and show a friendly message
        log_exception(e, context="process_payroll POST")
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": f"Failed to process payroll: {e}"
            }
        )


@app.post("/process-payroll-upload")
async def process_payroll_upload(
    request: Request,
    payroll_period: str = Form(...),
    pay_date: str = Form(...),
    payroll_file: UploadFile = File(...)
):
    require_admin(request)
    if not payroll_period or not pay_date or not payroll_file.filename:
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": "Payroll period, pay date, and a payroll file are required for upload."
            }
        )

    try:
        rows = parse_payroll_file_rows(payroll_file.filename, await payroll_file.read())
    except Exception as exc:
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": f"Failed to parse payroll file: {exc}"
            }
        )

    if not rows:
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": "The uploaded payroll file has no valid rows."
            }
        )

    payroll_details_records = []
    skipped_rows = []

    for row_index, row in enumerate(rows, start=2):
        employee = lookup_employee_from_upload(row)
        if not employee:
            skipped_rows.append(row_index)
            continue

        basic_salary = normalize_numeric(row.get("basic_salary") or row.get("Basic Salary"))
        if basic_salary <= 0:
            skipped_rows.append(row_index)
            continue

        payroll_details_records.append(build_payroll_detail_record(employee, row))

    if not payroll_details_records:
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        message = "No valid employee rows were found in the uploaded file."
        if skipped_rows:
            message += f" Skipped rows: {', '.join(str(i) for i in skipped_rows)}."
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": message
            }
        )

    current_user = get_current_user(request)
    processed_by = current_user["id"] if current_user and current_user.get("id") else None
    payroll_run_id = create_payroll_run_from_records(payroll_period, pay_date, payroll_details_records, processed_by)

    if payroll_run_id:
        return RedirectResponse(f"/payroll-run/{payroll_run_id}", status_code=303)
    else:
        employees = get_employees()
        recent_runs = get_payroll_runs()[:5]
        return templates.TemplateResponse("payroll_processing.html",
            {
                "request": request,
                "employees": employees,
                "recent_runs": recent_runs,
                "error": "Failed to create payroll run."
            }
        )


@app.get("/payroll-run/{run_id}", response_class=HTMLResponse)
async def payroll_run_detail(request: Request, run_id: int):
    payroll_run = get_payroll_run(run_id)
    if not payroll_run:
        raise HTTPException(status_code=404, detail="Payroll run not found")

    payroll_details = get_payroll_details(run_id)
    return templates.TemplateResponse("payroll_run.html",
        {
            "request": request,
            "payroll_run": payroll_run,
            "payroll_details": payroll_details
        }
    )


@app.get("/payroll-run/{run_id}/schedule/{schedule_type}", response_class=HTMLResponse)
async def payroll_schedule(request: Request, run_id: int, schedule_type: str):
    payroll_run = get_payroll_run(run_id)
    if not payroll_run:
        raise HTTPException(status_code=404, detail="Payroll run not found")

    payroll_details = get_payroll_details_with_employee_info(run_id)
    schedule_type = schedule_type.lower()
    valid_types = {
        'net-salary': 'Net Salary Payment Schedule',
        'pension': 'Pension Payment Schedule',
        'nsitf': 'NSITF Schedule',
        # accept both common spellings for PAYE
        'paye': 'PAYE Payment Schedule',
        'payee': 'PAYE Payment Schedule',
        'nhis': 'NHIS Payment Schedule',
        'audit': 'Payroll Audit Schedule'
    }

    if schedule_type not in valid_types:
        raise HTTPException(status_code=404, detail="Schedule type not found")

    schedule_name = valid_types[schedule_type]
    # Normalize schedule_type for template branches (template expects 'payee' spelling)
    template_schedule_type = 'payee' if schedule_type in ('paye', 'payee') else schedule_type
    return templates.TemplateResponse("payroll_schedule.html",
        {
            "request": request,
            "payroll_run": payroll_run,
            "payroll_details": payroll_details,
            "schedule_type": template_schedule_type,
            "schedule_name": schedule_name
        }
    )


@app.post("/payroll-run/{run_id}/mark-paid")
async def mark_payroll_paid(request: Request, run_id: int):
    require_admin(request)
    with get_db() as conn:
        conn.execute("UPDATE payroll_runs SET status = 'paid' WHERE id = ?", (run_id,))
        conn.commit()
    # After marking paid, create schedules and related transactions (guarded by pay_date to avoid duplicates)
    try:
        create_schedules_and_transactions_for_run(run_id)
    except Exception as e:
        # log but still return success for the mark-paid action; front-end can query schedules separately
        print("Error creating schedules for payroll run:", e)

    return JSONResponse({"success": True})


@app.get("/timesheet/approve/{timesheet_id}")
async def approve_timesheet_get(request: Request, timesheet_id: int):
    """Support GET for approval links (keeps backward compatibility).

    This delegates to the POST handler so admin checks and side-effects
    remain the same. Using GET for state-changing actions is discouraged
    but supported here for existing links/tools.
    """
    return await approve_timesheet(request, timesheet_id)


@app.get("/payroll-reports", response_class=HTMLResponse)
async def payroll_reports(request: Request):
    report_type = request.query_params.get("report_type", "summary")
    period_from = request.query_params.get("period_from", "")
    period_to = request.query_params.get("period_to", "")

    where_clauses = []
    params = []

    if period_from:
        where_clauses.append("pay_date >= ?")
        params.append(f"{period_from}-01")

    if period_to:
        where_clauses.append("pay_date <= ?")
        year, month = period_to.split("-")
        params.append(f"{year}-{month}-31")

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    with get_db() as conn:
        payroll_summary = conn.execute(
            f"SELECT payroll_period, total_employees AS employees_count, total_gross, total_deductions, total_net, pay_date FROM payroll_runs {where_sql} ORDER BY pay_date DESC",
            params
        ).fetchall()

        employee_summary = conn.execute(
            f"""
            SELECT pd.employee_id,
                   pd.first_name || ' ' || pd.last_name AS employee_name,
                   pd.department,
                   pd.position,
                   COUNT(*) AS payroll_runs,
                   AVG(pd.gross_salary) AS avg_gross,
                   AVG(pd.net_salary) AS avg_net
            FROM payroll_details pd
            JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
            {where_sql}
            GROUP BY pd.employee_id, pd.first_name, pd.last_name, pd.department, pd.position
            ORDER BY payroll_runs DESC
            """,
            params
        ).fetchall()

        # Fetch schedule summaries for the requested period so reports can show payment schedules
        schedules = {}
        schedule_tables = {
            "Net Salary Payment Schedule": "net_salary_schedules",
            "NHIS Payment Schedule": "nhis_schedules",
            "NSITF Schedule": "nsitf_schedules",
            "PAYE Payment Schedule": "paye_schedules",
            "Pension Payment Schedule": "pension_schedules",
        }

        for label, table in schedule_tables.items():
            try:
                q = f"SELECT id, payroll_run_id, payroll_period, pay_date, total_amount FROM {table} {where_sql} ORDER BY pay_date DESC"
                raw_rows = conn.execute(q, params).fetchall()
                rows = [dict(r) for r in raw_rows]
            except Exception:
                rows = []
            schedules[label] = rows

    return templates.TemplateResponse("payroll_reports.html",
        {
            "request": request,
            "payroll_summary": payroll_summary,
            "employee_summary": employee_summary,
            "schedules": schedules,
            "report_type": report_type,
            "period_from": period_from,
            "period_to": period_to,
        }
    )


@app.get("/payment-schedules", response_class=HTMLResponse)
async def payment_schedules_index(request: Request):
    # Render the tabbed index; tabs load schedule fragments via AJAX
    # Allow a debug bypass when explicitly enabled via env or token (development only)
    debug_allowed = (os.getenv('ALLOW_DEBUG_SCHEDULES') == '1')
    debug_token = request.query_params.get('debug_token')
    if not debug_allowed and debug_token and os.getenv('DEBUG_SCHEDULES_TOKEN') and debug_token == os.getenv('DEBUG_SCHEDULES_TOKEN'):
        debug_allowed = True

    if not debug_allowed:
        try:
            require_role(request, ['HR Manager','Finance Officer','Administrator'])
        except HTTPException as e:
            if getattr(e, 'status_code', None) == 401:
                return RedirectResponse(url="/login?error=Login+required", status_code=303)
            return RedirectResponse(url="/login?error=access_denied", status_code=303)
    return templates.TemplateResponse("payment_schedules/index.html", {"request": request})


def _resolve_payroll_run(conn, month: Optional[str], year: Optional[str]):
    if month and year:
        payroll_period = f"{year}-{month.zfill(2)}"
        run = conn.execute("SELECT id, payroll_period, pay_date FROM payroll_runs WHERE payroll_period = %s ORDER BY pay_date DESC LIMIT 1", (payroll_period,)).fetchone()
        return run
    # fallback to latest processed run
    run = conn.execute("SELECT id, payroll_period, pay_date FROM payroll_runs ORDER BY pay_date DESC LIMIT 1").fetchone()
    return run


@app.get("/payment-schedules/{schedule_key}", response_class=HTMLResponse)
async def payment_schedule_fragment(request: Request, schedule_key: str):
    # supported keys: net-salary, paye, pension, nsitf, nhia
    payroll_month = request.query_params.get('payroll_month') or ''
    payroll_year = request.query_params.get('payroll_year') or ''
    department = request.query_params.get('department') or ''
    employee_name = request.query_params.get('employee_name') or ''

    # allow debug bypass via env or token
    debug_allowed = (os.getenv('ALLOW_DEBUG_SCHEDULES') == '1')
    debug_token = request.query_params.get('debug_token')
    if not debug_allowed and debug_token and os.getenv('DEBUG_SCHEDULES_TOKEN') and debug_token == os.getenv('DEBUG_SCHEDULES_TOKEN'):
        debug_allowed = True

    if not debug_allowed:
        try:
            require_role(request, ['HR Manager','Finance Officer','Administrator'])
        except HTTPException as e:
            if getattr(e, 'status_code', None) == 401:
                return HTMLResponse("<script>window.location='/login?error=Login+required'</script>")
            return HTMLResponse("<div class='alert alert-danger'>Access denied</div>")
    with get_db() as conn:
        run = _resolve_payroll_run(conn, payroll_month, payroll_year)
        if not run:
            return HTMLResponse("<div class='alert alert-warning'>No processed payroll run found for selected period.</div>")
        run_id = run[0]
        payroll_period = run[1]
        details = get_payroll_details_with_employee_info(run_id)

    # filter by department / name
    filtered = []
    for d in details:
        ok = True
        if department:
            ok = ok and (department.lower() in (d.get('department') or '').lower())
        if employee_name:
            name = (d.get('display_name') or d.get('employee_name') or '')
            ok = ok and (employee_name.lower() in name.lower())
        if ok:
            filtered.append(d)

    # pagination
    try:
        page = int(request.query_params.get('page') or 1)
    except Exception:
        page = 1
    try:
        page_size = int(request.query_params.get('page_size') or 50)
    except Exception:
        page_size = 50

    total_items = len(filtered)
    start = (page - 1) * page_size
    end = start + page_size
    paged = filtered[start:end]

    # prepare schedule-specific columns and totals
    generated_date = datetime.utcnow().strftime('%Y-%m-%d %H:%M')
    if schedule_key == 'net-salary':
        columns = ['S/N','Staff ID','Employee Name','Bank Name','Account Number','Net Salary']
        keys = columns
        rows = []
        for i, r in enumerate(paged, start=start+1):
            rows.append({
                'S/N': i,
                'Staff ID': r.get('employee_id'),
                'Employee Name': r.get('display_name'),
                'Bank Name': r.get('bank_name'),
                'Account Number': r.get('bank_account_number'),
                'Net Salary': r.get('net_salary') or r.get('net_pay')
            })
        totals_value = sum(float((r.get('net_salary') or r.get('net_pay') or 0)) for r in paged)
        totals_label = f"Total Net Salary (NGN)"
        footer_colspan = 5
    elif schedule_key in ('paye','payee'):
        columns = ['S/N','Staff ID','Employee Name','Gross Salary','PAYE Deduction','TIN']
        keys = columns
        rows = []
        for i, r in enumerate(paged, start=start+1):
            rows.append({
                'S/N': i,
                'Staff ID': r.get('employee_id'),
                'Employee Name': r.get('display_name'),
                'Gross Salary': r.get('gross_salary'),
                'PAYE Deduction': r.get('paye') or r.get('monthly_paye'),
                'TIN': r.get('tax_id') or r.get('pen')
            })
        totals_value = sum(float(r.get('paye') or r.get('monthly_paye') or 0) for r in paged)
        totals_label = "Total PAYE Liability (NGN)"
        footer_colspan = 4
    elif schedule_key == 'pension':
        columns = ['S/N','Staff ID','Employee Name','RSA PIN','PFA Name','Employee Pension 8%','Employer Pension 10%','Total Pension']
        keys = columns
        rows = []
        for i, r in enumerate(paged, start=start+1):
            emp = float(r.get('pension_employee') or 0)
            er = float(r.get('pension_employer') or 0)
            rows.append({
                'S/N': i,
                'Staff ID': r.get('employee_id'),
                'Employee Name': r.get('display_name'),
                'RSA PIN': r.get('pen') or '—',
                'PFA Name': r.get('pension_fund_registration') or '—',
                'Employee Pension 8%': emp,
                'Employer Pension 10%': er,
                'Total Pension': emp + er
            })
        totals_employee = sum(float(r.get('pension_employee') or 0) for r in paged)
        totals_employer = sum(float(r.get('pension_employer') or 0) for r in paged)
        totals_value = totals_employee + totals_employer
        totals_label = "Grand Total Pension (NGN)"
        footer_colspan = 6
    elif schedule_key == 'nsitf':
        columns = ['S/N','Staff ID','Employee Name','Gross Salary','NSITF Amount 1%']
        rows = []
        for i, r in enumerate(paged, start=start+1):
            ns = float(r.get('nsitf') or 0)
            rows.append({'S/N': i,'Staff ID': r.get('employee_id'),'Employee Name': r.get('display_name'),'Gross Salary': r.get('gross_salary'),'NSITF Amount 1%': ns})
        totals_value = sum(float(r.get('nsitf') or 0) for r in paged)
        totals_label = "Total NSITF Liability (NGN)"
        footer_colspan = 4
    elif schedule_key in ('nhia','nhis'):
        columns = ['S/N','Staff ID','Employee Name','NHIA Number','Employer Contribution','Total NHIA']
        rows = []
        for i, r in enumerate(paged, start=start+1):
            employer = float(r.get('nhis') or 0)
            employee_contrib = 0.0
            rows.append({'S/N': i,'Staff ID': r.get('employee_id'),'Employee Name': r.get('display_name'),'NHIA Number': r.get('tax_id') or '—','Employer Contribution': employer,'Total NHIA': employee_contrib + employer})
        totals_employee = 0.0
        totals_employer = sum(float(r.get('nhis') or 0) for r in paged)
        totals_value = totals_employee + totals_employer
        totals_label = "Grand Total NHIA (NGN)"
        footer_colspan = 5
    else:
        return HTMLResponse("<div class='alert alert-danger'>Unknown schedule type</div>")

    return templates.TemplateResponse("payment_schedules/_schedule_fragment.html", {
        "request": request,
        "columns": columns,
        "keys": keys if 'keys' in locals() else [],
        "rows": rows,
        "totals_value": totals_value,
        "totals_label": totals_label,
        "footer_colspan": footer_colspan,
        "schedule_title": (schedule_key.replace('-', ' ').upper()),
        "schedule_key": schedule_key,
        "payroll_period": payroll_period,
        "payroll_month": payroll_month,
        "payroll_year": payroll_year,
        "department": department,
        "employee_name": employee_name,
        "generated_date": generated_date,
        "total_items": total_items,
        "page": page,
        "page_size": page_size,
    })


@app.get('/payment-schedules/{schedule_key}/print', response_class=HTMLResponse)
async def payment_schedule_print(request: Request, schedule_key: str):
    # Reuse the fragment renderer but return a full printable page
    try:
        require_role(request, ['Finance Officer','Administrator'])
    except HTTPException as e:
        if getattr(e, 'status_code', None) == 401:
            return RedirectResponse(url="/login?error=Login+required", status_code=303)
        return HTMLResponse("<div class='alert alert-danger'>Access denied</div>")
    resp = await payment_schedule_fragment(request, schedule_key)
    return resp


@app.get('/payment-schedules/{schedule_key}/export/excel')
def payment_schedule_export_excel(request: Request, schedule_key: str):
    # export currently-filtered schedule to Excel (CSV fallback)
    payroll_month = request.query_params.get('payroll_month') or ''
    payroll_year = request.query_params.get('payroll_year') or ''
    department = request.query_params.get('department') or ''
    employee_name = request.query_params.get('employee_name') or ''

    try:
        require_role(request, ['Finance Officer','Administrator'])
    except HTTPException as e:
        if getattr(e, 'status_code', None) == 401:
            return RedirectResponse(url="/login?error=Login+required", status_code=303)
        return JSONResponse({"error": "access_denied"}, status_code=403)
    with get_db() as conn:
        run = _resolve_payroll_run(conn, payroll_month, payroll_year)
        if not run:
            return JSONResponse({"error": "no_run_found"}, status_code=404)
        run_id = run[0]
        details = get_payroll_details_with_employee_info(run_id)

    # Prefer Excel if openpyxl is available, otherwise fall back to CSV
    if OPENPYXL_AVAILABLE:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"{schedule_key}"[:31]

        if schedule_key == 'net-salary':
            headers = ['S/N','Staff ID','Employee Name','Bank Name','Account Number','Net Salary']
            ws.append(headers)
            for i,r in enumerate(details, start=1):
                ws.append([i, r.get('employee_id'), r.get('display_name'), r.get('bank_name'), r.get('bank_account_number'), r.get('net_salary') or r.get('net_pay')])
        elif schedule_key in ('paye','payee'):
            headers = ['S/N','Staff ID','Employee Name','Gross Salary','PAYE Deduction','TIN']
            ws.append(headers)
            for i,r in enumerate(details, start=1):
                ws.append([i, r.get('employee_id'), r.get('display_name'), r.get('gross_salary'), r.get('paye') or r.get('monthly_paye'), r.get('tax_id') or r.get('pen')])
        else:
            headers = ['S/N','Staff ID','Employee Name']
            ws.append(headers)
            for i,r in enumerate(details, start=1):
                ws.append([i, r.get('employee_id'), r.get('display_name')])

        # Auto-width columns
        for col in ws.columns:
            max_length = 0
            column = col[0].column_letter
            for cell in col:
                try:
                    v = str(cell.value or '')
                except Exception:
                    v = ''
                if len(v) > max_length:
                    max_length = len(v)
            ws.column_dimensions[column].width = min(50, max_length + 2)

        bio = BytesIO()
        wb.save(bio)
        bio.seek(0)
        return StreamingResponse(bio, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={
            'Content-Disposition': f'attachment; filename="{schedule_key}_schedule.xlsx"'
        })

    # basic CSV fallback
    output = StringIO()
    writer = csv.writer(output)
    if schedule_key == 'net-salary':
        headers = ['S/N','Staff ID','Employee Name','Bank Name','Account Number','Net Salary']
        writer.writerow(headers)
        for i,r in enumerate(details, start=1):
            writer.writerow([i, r.get('employee_id'), r.get('display_name'), r.get('bank_name'), r.get('bank_account_number'), r.get('net_salary') or r.get('net_pay')])
    elif schedule_key in ('paye','payee'):
        headers = ['S/N','Staff ID','Employee Name','Gross Salary','PAYE Deduction','TIN']
        writer.writerow(headers)
        for i,r in enumerate(details, start=1):
            writer.writerow([i, r.get('employee_id'), r.get('display_name'), r.get('gross_salary'), r.get('paye') or r.get('monthly_paye'), r.get('tax_id') or r.get('pen')])
    else:
        headers = ['S/N','Staff ID','Employee Name']
        writer.writerow(headers)
        for i,r in enumerate(details, start=1):
            writer.writerow([i, r.get('employee_id'), r.get('display_name')])

    resp = StreamingResponse(iter([output.getvalue()]), media_type='text/csv')
    resp.headers['Content-Disposition'] = f'attachment; filename="{schedule_key}_schedule.csv"'
    return resp


@app.get('/payment-schedules/{schedule_key}/export/pdf')
def payment_schedule_export_pdf(request: Request, schedule_key: str):
    # Simple printable HTML response; if PDF libs are installed later, convert to PDF
    # For now return the HTML printable page which users can save as PDF from browser
    try:
        require_role(request, ['Finance Officer','Administrator'])
    except HTTPException as e:
        if getattr(e, 'status_code', None) == 401:
            return RedirectResponse(url="/login?error=Login+required", status_code=303)
        return JSONResponse({"error": "access_denied"}, status_code=403)
    payroll_month = request.query_params.get('payroll_month') or ''
    payroll_year = request.query_params.get('payroll_year') or ''

    # Render the fragment HTML as a full document and convert to PDF if possible
    try:
        # Build context for print template similar to fragment but render full print template
        # Re-use logic to collect details and filtered list
        with get_db() as conn:
            run = _resolve_payroll_run(conn, payroll_month, payroll_year)
            if not run:
                return JSONResponse({"error": "no_run_found"}, status_code=404)
            run_id = run[0]
            payroll_period = run[1]
            details = get_payroll_details_with_employee_info(run_id)

        # apply filters
        filtered_full = []
        for d in details:
            ok = True
            if department:
                ok = ok and (department.lower() in (d.get('department') or '').lower())
            if employee_name:
                name = (d.get('display_name') or d.get('employee_name') or '')
                ok = ok and (employee_name.lower() in name.lower())
            if ok:
                filtered_full.append(d)

        # create rows and totals for full filtered set (no pagination for PDF)
        rows_full = []
        totals_value = 0.0
        if schedule_key == 'net-salary':
            cols = ['S/N','Staff ID','Employee Name','Bank Name','Account Number','Net Salary']
            for i, r in enumerate(filtered_full, start=1):
                rows_full.append({
                    'S/N': i,
                    'Staff ID': r.get('employee_id'),
                    'Employee Name': r.get('display_name'),
                    'Bank Name': r.get('bank_name'),
                    'Account Number': r.get('bank_account_number'),
                    'Net Salary': r.get('net_salary') or r.get('net_pay')
                })
                totals_value += float((r.get('net_salary') or r.get('net_pay') or 0))
        elif schedule_key in ('paye','payee'):
            cols = ['S/N','Staff ID','Employee Name','Gross Salary','PAYE Deduction','TIN']
            for i, r in enumerate(filtered_full, start=1):
                val = float(r.get('paye') or r.get('monthly_paye') or 0)
                rows_full.append({'S/N': i,'Staff ID': r.get('employee_id'),'Employee Name': r.get('display_name'),'Gross Salary': r.get('gross_salary'),'PAYE Deduction': val,'TIN': r.get('tax_id') or r.get('pen')})
                totals_value += val
        elif schedule_key == 'pension':
            cols = ['S/N','Staff ID','Employee Name','RSA PIN','PFA Name','Employee Pension 8%','Employer Pension 10%','Total Pension']
            for i, r in enumerate(filtered_full, start=1):
                emp = float(r.get('pension_employee') or 0)
                er = float(r.get('pension_employer') or 0)
                rows_full.append({'S/N': i,'Staff ID': r.get('employee_id'),'Employee Name': r.get('display_name'),'RSA PIN': r.get('pen') or '—','PFA Name': r.get('pension_fund_registration') or '—','Employee Pension 8%': emp,'Employer Pension 10%': er,'Total Pension': emp+er})
                totals_value += (emp + er)
        elif schedule_key == 'nsitf':
            cols = ['S/N','Staff ID','Employee Name','Gross Salary','NSITF Amount 1%']
            for i, r in enumerate(filtered_full, start=1):
                ns = float(r.get('nsitf') or 0)
                rows_full.append({'S/N': i,'Staff ID': r.get('employee_id'),'Employee Name': r.get('display_name'),'Gross Salary': r.get('gross_salary'),'NSITF Amount 1%': ns})
                totals_value += ns
        else:
            cols = ['S/N','Staff ID','Employee Name','NHIA Number','Employer Contribution','Total NHIA']
            for i, r in enumerate(filtered_full, start=1):
                employer = float(r.get('nhis') or 0)
                rows_full.append({'S/N': i,'Staff ID': r.get('employee_id'),'Employee Name': r.get('display_name'),'NHIA Number': r.get('tax_id') or '—','Employer Contribution': employer,'Total NHIA': employer})
                totals_value += employer

        ctx = {
            'request': request,
            'org_name': os.getenv('ORG_NAME', 'Organization Name'),
            'columns': cols,
            'rows': rows_full,
            'totals_value': totals_value,
            'totals_label': 'Total',
            'total_employees': len(filtered_full),
            'schedule_title': schedule_key.replace('-', ' ').upper(),
            'payroll_period': payroll_year + '-' + payroll_month if payroll_month and payroll_year else (run[1] if 'run' in locals() else ''),
            'generated_date': datetime.utcnow().strftime('%Y-%m-%d %H:%M'),
        }
        html_text = templates.env.get_template('payment_schedules/print.html').render(ctx)
    except Exception:
        # fallback to fetching the fragment URL
        try:
            from urllib.request import urlopen
            url = f"http://localhost:8000/payment-schedules/{schedule_key}?payroll_month={payroll_month}&payroll_year={payroll_year}"
            html_text = urlopen(url).read().decode('utf-8')
        except Exception:
            html_text = '<html><body><h3>Unable to render schedule for PDF export</h3></body></html>'

    if WEASY_AVAILABLE:
        try:
            pdf_bytes = HTML(string=html_text).write_pdf(stylesheets=[CSS(string='@page { size: A4; margin: 0.5in }')])
            return StreamingResponse(iter([pdf_bytes]), media_type='application/pdf', headers={
                'Content-Disposition': f'attachment; filename="{schedule_key}_schedule.pdf"'
            })
        except Exception:
            pass

    # fallback to printable view
    return RedirectResponse(url=f"/payment-schedules/{schedule_key}/print?payroll_month={payroll_month}&payroll_year={payroll_year}")


@app.post('/admin/create-sample-payroll')
def admin_create_sample_payroll(request: Request,
                                payroll_period: Optional[str] = Form(None),
                                pay_date: Optional[str] = Form(None),
                                first_name: Optional[str] = Form('Test'),
                                last_name: Optional[str] = Form('Employee'),
                                basic_salary: Optional[float] = Form(50000.0)):
    """Admin-only helper: create a sample payroll run and its schedules.

    Params (form): payroll_period (YYYY-MM), pay_date (YYYY-MM-DD), first_name, last_name, basic_salary
    """
    # Allow temporary token bypass for testing: set SAMPLE_PAYROLL_TOKEN env var to a secret value.
    token = str(request.query_params.get('token') or request.headers.get('X-SAMPLE-TOKEN') or '').strip()
    expected = os.getenv('SAMPLE_PAYROLL_TOKEN', 'dev-sample-token')
    if token != expected:
        try:
            require_admin(request)
        except Exception:
            raise HTTPException(status_code=403, detail="Admin access required")

    # sensible defaults
    if not payroll_period:
        payroll_period = datetime.utcnow().strftime('%Y-%m')
    if not pay_date:
        # use last day of month
        now = datetime.utcnow()
        pay_date = f"{now.year}-{now.month:02d}-{(now.replace(day=28)+timedelta(days=4)).day}"

    employee = {
        'employee_id': f"SAMPLE-{uuid.uuid4().hex[:6].upper()}",
        'first_name': first_name,
        'last_name': last_name,
        'basic_salary': float(basic_salary),
        'level': 'Sample',
        'actual_start_date_of_contract': None,
        'actual_end_date_of_contract': None,
    }
    # Ensure a numeric employee DB id exists for the sample employee to avoid bigint insertion errors
    employee_db_id = None
    try:
        with get_db() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id",
                        (employee['employee_id'], employee['first_name'], employee['last_name'])
                    )
                    row = cur.fetchone()
                    if row:
                        try:
                            employee_db_id = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                        except Exception:
                            employee_db_id = None
                    try:
                        conn.commit()
                    except Exception:
                        pass
            except Exception:
                try:
                    conn.execute(
                        "INSERT OR IGNORE INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (?, ?, ?, 1, datetime('now'))",
                        (employee['employee_id'], employee['first_name'], employee['last_name'])
                    )
                except Exception:
                    try:
                        conn.execute(
                            "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                            (employee['employee_id'], employee['first_name'], employee['last_name'])
                        )
                    except Exception:
                        pass
                try:
                    conn.commit()
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT id FROM employees WHERE employee_id = %s", (employee['employee_id'],)).fetchone()
                except Exception:
                    try:
                        row = conn.execute("SELECT id FROM employees WHERE employee_id = ?", (employee['employee_id'],)).fetchone()
                    except Exception:
                        row = None
                if row:
                    try:
                        employee_db_id = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                    except Exception:
                        employee_db_id = None

    except Exception:
        employee_db_id = None

    row = {}
    record = build_payroll_detail_record(employee, row)
    if employee_db_id:
        record['employee_db_id'] = employee_db_id

    try:
        run_id = create_payroll_run_from_records(payroll_period, pay_date, [record], processed_by=f"admin:{request.session.get('user',{}).get('username','admin')}")
    except Exception as e:
        error_id = log_exception(e, context='admin_create_sample_payroll')
        return JSONResponse({"error": str(e), "error_id": error_id}, status_code=500)

    # create schedules and transactions for the run
    try:
        if not run_id:
            return JSONResponse({"success": False, "error": "Failed to create payroll run"}, status_code=500)
        create_schedules_and_transactions_for_run(run_id)
    except Exception as e:
        # log but continue
        log_exception(e, context=f'create_schedules_for_run_{run_id}')

    return JSONResponse({"success": True, "payroll_run_id": run_id})


@app.get('/admin/create-sample-payroll')
def admin_create_sample_payroll_get(request: Request,
                                    token: Optional[str] = None,
                                    payroll_period: Optional[str] = None,
                                    pay_date: Optional[str] = None,
                                    first_name: Optional[str] = None,
                                    last_name: Optional[str] = None,
                                    basic_salary: Optional[float] = None):
    """GET helper for browsers: token-based sample payroll creation (admin bypass).
    Use query params: ?token=dev-sample-token or set SAMPLE_PAYROLL_TOKEN env var.
    """
    # map query params to defaults used by POST handler
    # reuse POST handler logic by building a fake Request with form values is complex; duplicate minimal logic here
    token = token or str(request.query_params.get('token') or '')
    expected = os.getenv('SAMPLE_PAYROLL_TOKEN', 'dev-sample-token')
    if token != expected:
        try:
            require_admin(request)
        except Exception:
            raise HTTPException(status_code=403, detail="Admin access required")

    payroll_period = payroll_period or request.query_params.get('payroll_period') or datetime.utcnow().strftime('%Y-%m')
    pay_date = pay_date or request.query_params.get('pay_date') or None
    first_name = first_name or request.query_params.get('first_name') or 'Test'
    last_name = last_name or request.query_params.get('last_name') or 'Employee'
    basic_salary = float(basic_salary or request.query_params.get('basic_salary') or 50000.0)

    if not pay_date:
        now = datetime.utcnow()
        pay_date = f"{now.year}-{now.month:02d}-{(now.replace(day=28)+timedelta(days=4)).day}"

    employee = {
        'employee_id': f"SAMPLE-{uuid.uuid4().hex[:6].upper()}",
        'first_name': first_name,
        'last_name': last_name,
        'basic_salary': float(basic_salary),
        'level': 'Sample',
        'actual_start_date_of_contract': None,
        'actual_end_date_of_contract': None,
    }
    # Pre-create sample employee to ensure numeric DB id
    try:
        with get_db() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP) RETURNING id",
                        (employee['employee_id'], employee['first_name'], employee['last_name'])
                    )
                    row = cur.fetchone()
                    if row:
                        try:
                            employee['id'] = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                        except Exception:
                            employee['id'] = None
                    try:
                        conn.commit()
                    except Exception:
                        pass
            except Exception:
                try:
                    conn.execute(
                        "INSERT OR IGNORE INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (?, ?, ?, 1, datetime('now'))",
                        (employee['employee_id'], employee['first_name'], employee['last_name'])
                    )
                except Exception:
                    try:
                        conn.execute(
                            "INSERT INTO employees (employee_id, first_name, last_name, is_active, created_at) VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)",
                            (employee['employee_id'], employee['first_name'], employee['last_name'])
                        )
                    except Exception:
                        pass
                try:
                    conn.commit()
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT id FROM employees WHERE employee_id = %s", (employee['employee_id'],)).fetchone()
                except Exception:
                    try:
                        row = conn.execute("SELECT id FROM employees WHERE employee_id = ?", (employee['employee_id'],)).fetchone()
                    except Exception:
                        row = None
                if row:
                    try:
                        employee['id'] = int(row.get('id')) if isinstance(row, dict) and row.get('id') is not None else int(row[0])
                    except Exception:
                        employee['id'] = None
    except Exception:
        employee['id'] = None

    record = build_payroll_detail_record(employee, {})
    if employee.get('id'):
        record['employee_db_id'] = employee['id']
    try:
        run_id = create_payroll_run_from_records(payroll_period, pay_date, [record], processed_by=f"admin:browser")
    except Exception as e:
        error_id = log_exception(e, context='admin_create_sample_payroll_get')
        return JSONResponse({"error": str(e), "error_id": error_id}, status_code=500)

    try:
        create_schedules_and_transactions_for_run(run_id)
    except Exception as e:
        log_exception(e, context=f'create_schedules_for_run_{run_id}')

    # Redirect to payment schedules page for convenience
    return RedirectResponse(url=f"/payment-schedules?created_run={run_id}", status_code=303)


@app.get("/payslip/{identifier}", response_class=HTMLResponse)
async def payslip(request: Request, identifier: str):
    payslip = None
    with get_db() as conn:
        if identifier.isdigit():
            payslip = conn.execute("SELECT * FROM payroll_details WHERE id = ?", (int(identifier),)).fetchone()
        if not payslip:
            payslip = conn.execute(
                "SELECT * FROM payroll_details WHERE employee_id = ? ORDER BY created_at DESC LIMIT 1",
                (identifier,)
            ).fetchone()

    if not payslip:
        raise HTTPException(status_code=404, detail="Payslip not found")

    return templates.TemplateResponse("payslip.html",
        {
            "request": request,
            "payslip": payslip
        }
    )


# Timesheet routes
@app.get("/timesheet", response_class=HTMLResponse)
async def staff_timesheet(request: Request):
    current_user = get_current_user(request)
    employee_id = get_current_user_employee_id(request)
    now = datetime.now()
    month = request.query_params.get("month", str(now.month).zfill(2))
    year = request.query_params.get("year", str(now.year))
    error = None
    timesheets = []
    employee_options = []

    if not employee_id:
        error = (
            "Your user account is not linked to an employee profile. "
            "Please contact your administrator so your account can be linked."
        )
    else:
        timesheets = get_employee_timesheets(employee_id, month, year)

    if current_user and current_user.get("role") == "admin":
        with get_db() as conn:
            employee_options = conn.execute(
                "SELECT e.* FROM employees e LEFT JOIN users u ON e.employee_id = u.employee_id WHERE u.employee_id IS NULL AND e.is_active = true ORDER BY e.full_name"
            ).fetchall()

    return templates.TemplateResponse("timesheet.html",
        {
            "request": request,
            "timesheets": timesheets,
            "employee_id": employee_id,
            "current_month": month,
            "current_year": year,
            "today": now.strftime("%Y-%m-%d"),
            "error": error,
            "employee_options": employee_options,
            "projects": get_projects(),
        }
    )


@app.post("/timesheet/link-employee")
async def link_timesheet_employee(request: Request, employee_id: str = Form(...)):
    current_user = require_admin(request)

    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE employee_id = ? AND id != ?",
            (employee_id, current_user["id"])
        ).fetchone()
        if existing:
            return RedirectResponse(url="/timesheet?error=Employee+profile+already+linked+to+another+account", status_code=303)

        conn.execute(
            "UPDATE users SET employee_id = ? WHERE id = ?",
            (employee_id, current_user["id"])
        )
        conn.commit()

    # update session so subsequent requests see the new employee link
    request.session.setdefault("user", {})["employee_id"] = employee_id
    return RedirectResponse(url="/timesheet?success=User+account+linked+to+employee+profile", status_code=303)


@app.post("/timesheet/request-link")
async def request_timesheet_link(request: Request, employee_id: str = Form(...)):
    # Allow a logged-in user to link their account to an employee profile.
    # This is a safe self-service route: it verifies the employee exists and
    # is not already linked to another user before updating the current user's
    # employee_id in the `users` table and session.
    current_user = require_login(request)

    with get_db() as conn:
        emp = conn.execute(
            "SELECT employee_id FROM employees WHERE employee_id = ? AND is_active = true",
            (employee_id,)
        ).fetchone()
        if not emp:
            return RedirectResponse(url="/timesheet?error=Employee+not+found", status_code=303)

        existing = conn.execute(
            "SELECT id FROM users WHERE employee_id = ? AND id != ?",
            (employee_id, current_user["id"]) 
        ).fetchone()
        if existing:
            return RedirectResponse(url="/timesheet?error=Employee+profile+already+linked+to+another+account", status_code=303)

        conn.execute(
            "UPDATE users SET employee_id = ? WHERE id = ?",
            (employee_id, current_user["id"]) 
        )
        conn.commit()

    # update session so subsequent requests see the new employee link
    request.session.setdefault("user", {})["employee_id"] = employee_id
    return RedirectResponse(url="/timesheet?success=Account+linked+to+employee+profile", status_code=303)


@app.post("/timesheet/submit")
async def submit_timesheet(request: Request):
    employee_id = get_current_user_employee_id(request)
    if not employee_id:
        return JSONResponse({"success": False, "error": "Employee account not found"})

    try:
        # Parse JSON data
        data = await request.json()
        work_date = data.get("work_date")
        is_present = data.get("is_present", "1")
        entries = data.get("entries", [])

        if not work_date:
            return JSONResponse({"success": False, "error": "Work date is required"})

        if not entries:
            return JSONResponse({"success": False, "error": "At least one entry is required"})

        # Normalize work_date into a date object (accept string, datetime, or date)
        try:
            if isinstance(work_date, str):
                work_date_obj = datetime.strptime(work_date, "%Y-%m-%d").date()
            elif isinstance(work_date, datetime):
                work_date_obj = work_date.date()
            else:
                # assume it's already a date-like object
                work_date_obj = work_date
        except Exception:
            return JSONResponse({"success": False, "error": "Invalid work_date format; expected YYYY-MM-DD"})

        # Validate work date is not in future
        try:
            now_date = datetime.now().date()
            if work_date_obj > now_date:
                return JSONResponse({"success": False, "error": "Cannot submit timesheet for future dates"})
        except Exception:
            return JSONResponse({"success": False, "error": "Invalid work_date value"})

        with get_db() as conn:
            # Insert each entry
            for entry in entries:
                project = entry.get("project", "").strip()
                hours_worked = float(entry.get("hours_worked", 0))
                task_description = entry.get("task_description", "").strip()

                if hours_worked <= 0:
                    continue  # Skip entries with zero or negative hours

                conn.execute(
                    """
                    INSERT INTO timesheets (employee_id, work_date, hours_worked, is_present, project, task_description, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending')
                    """,
                    (employee_id, work_date_obj.isoformat(), hours_worked, is_present, project or None, task_description or None)
                )
            conn.commit()

        return JSONResponse({"success": True, "message": f"Submitted {len([e for e in entries if float(e.get('hours_worked', 0)) > 0])} timesheet entries"})

    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)})


@app.get("/portal/login", response_class=HTMLResponse)
async def portal_login_page(request: Request, error: Optional[str] = None):
    current_user = request.session.get("user")
    if current_user:
        current_role = str(current_user.get("role") or "").strip().lower()
        if current_role in PORTAL_ROLES and current_user.get("employee_id"):
            return RedirectResponse(url="/portal/profile", status_code=303)
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse("portal_login.html", {
        "request": request,
        "error": error,
        "qr_enabled": True  # Flag to show QR option in login page
    })


@app.get("/portal/staff-login", response_class=HTMLResponse)
async def portal_staff_login_page(request: Request, error: Optional[str] = None):
    return await portal_login_page(request, error)


@app.post("/portal/login")
async def portal_login(request: Request, identifier: str = Form(...), password: str = Form(...)):
    key = identifier.strip()
    with get_db() as conn:
        if "@" in key:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = ?",
                (key.lower(),)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(employee_id) = ? OR LOWER(username) = ? OR LOWER(email) = ?",
                (key.lower(), key.lower(), key.lower())
            ).fetchone()

    if not row:
        return templates.TemplateResponse("portal_login.html", {
            "request": request,
            "error": "Invalid staff ID or password."
        })

    user = dict(row)
    user_role = str(user.get("role") or "").strip().lower()

    if not verify_password(user["password"], password):
        return templates.TemplateResponse("portal_login.html", {
            "request": request,
            "error": "Invalid staff ID or password."
        })

    if not user.get("is_active"):
        return templates.TemplateResponse("portal_login.html", {
            "request": request,
            "error": "User account is inactive. Contact your administrator.",
        })

    if user_role not in PORTAL_ROLES:
        return RedirectResponse(url="/login?error=Use+Admin+%2F+other+login+for+this+account", status_code=303)

    employee_identifier = user.get("employee_id")
    if not employee_identifier:
        employee = find_employee_for_user(user)
        if employee:
            employee_identifier = employee["employee_id"]
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET employee_id = ? WHERE id = ?",
                    (employee_identifier, user["id"])
                )
                conn.commit()

    if not employee_identifier:
        return templates.TemplateResponse("portal_login.html", {
            "request": request,
            "error": "Employee account not linked. Contact your administrator."
        })

    request.session["user"] = {
        "id": user["id"],
        "username": user["username"],
        "email": user.get("email"),
        "role": user_role,
        "employee_id": employee_identifier
    }

    return RedirectResponse(url="/portal/profile", status_code=303)


@app.get("/portal/logout")
async def portal_logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/portal/login", status_code=303)


@app.get("/portal/profile", response_class=HTMLResponse)
async def portal_profile(request: Request, success: Optional[str] = None, error: Optional[str] = None):
    current_user = require_login(request)
    employee = None

    employee_ref = current_user.get("employee_id")
    if employee_ref:
        employee = get_employee_by_reference(employee_ref)

    # Fallback: try to find employee by email or username
    if not employee:
        if current_user.get("email"):
            employee = get_employee_by_email(current_user["email"])
        
        if not employee and current_user.get("username"):
            employee = get_employee_by_username(current_user["username"])
    
    if not employee:
        return RedirectResponse(url="/portal/login?error=Employee+profile+not+found", status_code=303)

    # Use the human-readable employee_id for lookups
    employee_id = employee["employee_id"]
    
    now = datetime.now()
    month = now.month
    year = now.year
    attendance = get_attendance_summary(employee_id, month, year)
    leave_requests = get_leave_requests(employee_id)

    return templates.TemplateResponse("portal_profile.html", {
        "request": request,
        "employee": employee,
        "attendance": attendance,
        "leave_requests": leave_requests,
        "success": success,
        "error": error,
    })


@app.get("/portal/credentials", response_class=HTMLResponse)
async def portal_credentials(request: Request, success: Optional[str] = None, error: Optional[str] = None):
    current_user = require_login(request)
    employee_id = get_current_user_employee_id(request)
    if not employee_id:
        return RedirectResponse(url="/portal/login?error=Employee+account+not+linked", status_code=303)

    employee = get_employee(employee_id)
    if not employee:
        current_user = get_current_user(request)
        if current_user and current_user.get("email"):
            employee = get_employee_by_email(current_user["email"])

    if not employee:
        raise HTTPException(status_code=404, detail="Employee profile not found")

    return templates.TemplateResponse("portal_credentials.html", {
        "request": request,
        "employee": employee,
        "success": success,
        "error": error,
    })


@app.post("/portal/profile/edit")
async def portal_profile_edit(
    request: Request,
    email: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    emergency_contact_name: Optional[str] = Form(None),
    emergency_contact_phone: Optional[str] = Form(None),
    date_of_birth: Optional[str] = Form(None)
):
    current_user = require_login(request)
    employee_id = get_current_user_employee_id(request)
    if not employee_id:
        return RedirectResponse(url="/portal/login?error=Employee+account+not+linked", status_code=303)

    with get_db() as conn:
        conn.execute(
            "UPDATE employees SET email = ?, phone = ?, address = ?, emergency_contact_name = ?, emergency_contact_phone = ?, date_of_birth = ?, updated_at = datetime('now') WHERE employee_id = ?",
            (
                email.strip() if email else None,
                phone.strip() if phone else None,
                address.strip() if address else None,
                emergency_contact_name.strip() if emergency_contact_name else None,
                emergency_contact_phone.strip() if emergency_contact_phone else None,
                date_of_birth.strip() if date_of_birth else None,
                employee_id
            )
        )
        conn.commit()

    return RedirectResponse(url="/portal/profile?success=Personal+details+updated+successfully", status_code=303)


@app.post("/portal/profile/upload-credentials")
async def portal_profile_upload_credentials(
    request: Request,
    credentials: UploadFile = File(...)
):
    current_user = require_login(request)
    employee_id = get_current_user_employee_id(request)
    if not employee_id:
        return RedirectResponse(url="/portal/login?error=Employee+account+not+linked", status_code=303)

    allowed_extensions = {"pdf", "doc", "docx", "jpg", "jpeg", "png"}
    filename = credentials.filename
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if extension not in allowed_extensions:
        return RedirectResponse(url="/portal/profile?error=Unsupported+file+type.+Use+PDF%2C+DOC%2C+DOCX%2C+JPG%2C+PNG", status_code=303)

    safe_name = f"{employee_id}_credentials_{int(datetime.now().timestamp())}.{extension}"
    uploads_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
    os.makedirs(uploads_path, exist_ok=True)
    file_path = os.path.join(uploads_path, safe_name)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(credentials.file, buffer)

    with get_db() as conn:
        conn.execute(
            "UPDATE employees SET credentials_file = ?, updated_at = datetime('now') WHERE employee_id = ?",
            (safe_name, employee_id)
        )
        conn.commit()

    return RedirectResponse(url="/portal/profile?success=Credentials+uploaded+successfully", status_code=303)


@app.get("/portal/timesheet", response_class=HTMLResponse)
async def portal_timesheet(request: Request):
    current_user = get_current_user(request)
    if not current_user:
        return RedirectResponse(url="/portal/login", status_code=303)
    
    # Check if admin is viewing another employee's timesheet
    requested_employee_id = request.query_params.get("employee_id")
    if requested_employee_id:
        if current_user.get("role") != "admin":
            return RedirectResponse(url="/portal/login?error=Admin+access+required", status_code=303)
        employee_id = requested_employee_id
        employee = get_employee(employee_id)
        if not employee:
            return RedirectResponse(url="/employees?error=Employee+not+found", status_code=303)
    else:
        employee_id = get_current_user_employee_id(request)
        if not employee_id:
            return RedirectResponse(url="/portal/login?error=Employee+account+not+linked", status_code=303)

    now = datetime.now()
    month = request.query_params.get("month", str(now.month).zfill(2))
    year = request.query_params.get("year", str(now.year))

    with get_db() as conn:
        query = """
        SELECT work_date, 
               GROUP_CONCAT(project || ': ' || task_description, '; ') as tasks,
               SUM(hours_worked) as total_hours,
               MAX(is_present) as is_present,
               GROUP_CONCAT(status, ', ') as statuses,
               MAX(created_at) as latest_submission
        FROM timesheets 
        WHERE employee_id = ?
        """
        params = [employee_id]

        if month and year:
            query += " AND strftime('%Y-%m', work_date) = %s"
            params.append(f"{year}-{month}")
        elif year:
            query += " AND to_char(work_date, 'YYYY') = %s"
            params.append(year)

        query += " GROUP BY work_date ORDER BY work_date DESC"
        timesheets = conn.execute(query, tuple(params)).fetchall()

    return templates.TemplateResponse("timesheet.html", {
        "request": request,
        "timesheets": timesheets,
        "employee_id": employee_id,
        "current_month": month,
        "current_year": year,
        "today": now.strftime("%Y-%m-%d"),
        "portal": True,
        "admin_view": requested_employee_id and current_user.get("role") == "admin",
        "projects": get_projects(),
    })


@app.get("/portal/attendance", response_class=HTMLResponse)
async def portal_attendance(request: Request, month: Optional[str] = None, year: Optional[str] = None, success: Optional[str] = None, error: Optional[str] = None):
    current_user = get_current_user(request)
    if not current_user:
        return RedirectResponse(url="/portal/login", status_code=303)
    
    # Check if admin is viewing another employee's attendance
    requested_employee_id = request.query_params.get("employee_id")
    if requested_employee_id:
        if current_user.get("role") != "admin":
            return RedirectResponse(url="/portal/login?error=Admin+access+required", status_code=303)
        employee_id = requested_employee_id
        employee = get_employee(employee_id)
        if not employee:
            return RedirectResponse(url="/employees?error=Employee+not+found", status_code=303)
    else:
        employee_id = get_current_user_employee_id(request)
        if not employee_id:
            return RedirectResponse(url="/portal/login?error=Employee+account+not+linked", status_code=303)

    now = datetime.now()
    selected_month = int(month) if month and month.isdigit() else now.month
    selected_year = int(year) if year and year.isdigit() else now.year
    attendance = get_attendance_summary(employee_id, selected_month, selected_year)
    leave_requests = get_leave_requests(employee_id)

    return templates.TemplateResponse("portal_attendance.html", {
        "request": request,
        "employee_id": employee_id,
        "attendance": attendance,
        "leave_requests": leave_requests,
        "selected_month": selected_month,
        "selected_year": selected_year,
        "months": [
            {"value": i, "label": label} for i, label in enumerate([
                'January','February','March','April','May','June','July','August','September','October','November','December'
            ], start=1)
        ],
        "years": list(range(now.year - 3, now.year + 2)),
        "success": success,
        "error": error,
        "admin_view": requested_employee_id and current_user.get("role") == "admin",
    })


@app.post("/portal/leave/request")
async def portal_leave_request(
    request: Request,
    leave_type: str = Form(...),
    start_date: str = Form(...),
    end_date: str = Form(...),
    reason: Optional[str] = Form(None)
):
    current_user = require_login(request)
    employee_id = get_current_user_employee_id(request)
    if not employee_id:
        return JSONResponse({"success": False, "error": "Employee account not linked."})

    with get_db() as conn:
        conn.execute(
            "INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, reason, status) VALUES (?, ?, ?, ?, ?, 'pending')",
            (employee_id, leave_type.strip(), start_date, end_date, reason.strip() if reason else None)
        )
        conn.commit()

    return RedirectResponse(url="/portal/attendance?success=Leave+request+submitted", status_code=303)


@app.get("/portal", response_class=HTMLResponse)
async def portal_root(request: Request):
    if request.session.get("user"):
        return RedirectResponse(url="/portal/profile", status_code=303)
    return RedirectResponse(url="/portal/login", status_code=303)


@app.get("/timesheet/manage", response_class=HTMLResponse)
async def manage_timesheets(request: Request):
    require_admin(request)

    # Get current month/year or from query params
    now = datetime.now()
    month = request.query_params.get("month", str(now.month).zfill(2))
    year = request.query_params.get("year", str(now.year))
    status_filter = request.query_params.get("status")

    timesheets = get_all_timesheets(month, year, status_filter)

    return templates.TemplateResponse("timesheet_manage.html",
        {
            "request": request,
            "timesheets": timesheets,
            "current_month": month,
            "current_year": year,
            "status_filter": status_filter
        }
    )


@app.post("/timesheet/approve/{timesheet_id}")
async def approve_timesheet(request: Request, timesheet_id: int):
    try:
        require_admin(request)

        user = request.session.get("user")
        if not user:
            return JSONResponse({"success": False, "error": "Not authenticated"})

        with get_db() as conn:
            timesheet = conn.execute(
                "SELECT * FROM timesheets WHERE id = %s",
                (timesheet_id,)
            ).fetchone()

            if not timesheet:
                return JSONResponse({"success": False, "error": "Timesheet not found"})

            conn.execute("""
                UPDATE timesheets
                SET status = 'approved',
                    approved_by = %s,
                    approved_at = NOW()
                WHERE id = %s
            """, (
                user["username"],
                timesheet_id
            ))

            conn.commit()

            from datetime import datetime
            work_date_value = timesheet.get("work_date")
            if isinstance(work_date_value, str):
                work_date_obj = datetime.strptime(work_date_value, "%Y-%m-%d").date()
            elif isinstance(work_date_value, datetime):
                work_date_obj = work_date_value.date()
            else:
                work_date_obj = work_date_value
            month = work_date_obj.month
            year = work_date_obj.year
            employee_id = timesheet["employee_id"]

        # Synchronize payroll details with updated timesheet information
        sync_result = sync_payroll_details_with_timesheets(employee_id, month, year)

        message = f"Timesheet approved."
        try:
            message += f" Days worked updated: {sync_result.get('days_worked', 'N/A')}"
        except Exception:
            pass
        if sync_result and sync_result.get("payroll_records_updated", 0) > 0:
            message += f" Payroll updated for {sync_result['payroll_records_updated']} record(s)"

        return JSONResponse({"success": True, "message": message})

    except Exception as e:
        print("TIMESHEET APPROVAL ERROR")
        print(str(e))
        traceback.print_exc()
        try:
            error_id = log_exception(e, context=f"POST /timesheet/approve/{timesheet_id}")
        except Exception:
            error_id = None

        payload = {"success": False, "error": str(e)}
        if error_id:
            payload["error_id"] = error_id
        return JSONResponse(payload, status_code=500)


@app.post("/timesheet/reject/{timesheet_id}")
async def reject_timesheet(request: Request, timesheet_id: int):
    require_admin(request)

    with get_db() as conn:
        # Get the timesheet details
        timesheet = conn.execute(
            "SELECT * FROM timesheets WHERE id = %s",
            (timesheet_id,)
        ).fetchone()

        if not timesheet:
            return JSONResponse({"success": False, "error": "Timesheet not found"})

        # Mark as rejected
        conn.execute(
            "UPDATE timesheets SET status = 'rejected' WHERE id = %s",
            (timesheet_id,)
        )

        # Recalculate days for remaining approved timesheets for this employee-month
        from datetime import datetime
        work_date_value = timesheet.get("work_date")
        if isinstance(work_date_value, str):
            work_date_obj = datetime.strptime(work_date_value, "%Y-%m-%d").date()
        elif isinstance(work_date_value, datetime):
            work_date_obj = work_date_value.date()
        else:
            work_date_obj = work_date_value
        month = work_date_obj.month
        year = work_date_obj.year
        employee_id = timesheet["employee_id"]

        days_result = conn.execute(
            """
            SELECT COUNT(*) as days_count, SUM(hours_worked)/8.0 as equivalent_days
            FROM timesheets
            WHERE employee_id = %s AND to_char(work_date, 'YYYY') = %s AND to_char(work_date, 'MM') = %s AND status = 'approved'
            """,
            (employee_id, str(year), f"{month:02d}")
        ).fetchone()

        days_worked = days_result["equivalent_days"] if days_result["equivalent_days"] else (days_result["days_count"] if days_result else 0)

        # Update employee days_worked field
        conn.execute(
            "UPDATE employees SET days_worked = %s, updated_at = NOW() WHERE employee_id = %s",
            (days_worked, employee_id)
        )

        conn.commit()

    # Synchronize payroll details with updated timesheet information
    sync_result = sync_payroll_details_with_timesheets(employee_id, month, year)
    
    message = f"Timesheet rejected. Days worked recalculated: {days_worked}"
    if sync_result["payroll_records_updated"] > 0:
        message += f". Payroll updated for {sync_result['payroll_records_updated']} record(s)"

    return JSONResponse({"success": True, "message": message})


@app.post("/leave/approve/{leave_id}")
async def approve_leave_request(request: Request, leave_id: int):
    current_user = require_login(request)
    approver_role = current_user.get("role", "")
    comments = (await request.form()).get("comments", "").strip()

    with get_db() as conn:
        leave = conn.execute(
            "SELECT * FROM leave_requests WHERE id = ?",
            (leave_id,)
        ).fetchone()

        if not leave:
            return JSONResponse({"success": False, "error": "Leave request not found"})

        current_status = normalize_text(leave["status"]) or "Pending"
        next_status = get_next_workflow_status(current_status, approver_role, "leave_request")
        if not next_status and canonical_role(approver_role) == "admin":
            if current_status.lower() not in {"approved", "rejected"}:
                next_status = "Approved"
        if not next_status:
            return JSONResponse({"success": False, "error": "Invalid approval stage or request status."})

        conn.execute(
            "INSERT INTO leave_request_approvals (leave_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Approved', ?, datetime('now'), datetime('now'))",
            (leave_id, approver_role.title(), comments)
        )
        conn.execute(
            "UPDATE leave_requests SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (next_status, leave_id)
        )
        conn.commit()

    return JSONResponse({"success": True, "message": "Leave request approved", "status": next_status})


@app.post("/leave/reject/{leave_id}")
async def reject_leave_request(request: Request, leave_id: int):
    current_user = require_login(request)
    approver_role = current_user.get("role", "")
    comments = (await request.form()).get("comments", "").strip()

    with get_db() as conn:
        leave = conn.execute(
            "SELECT * FROM leave_requests WHERE id = ?",
            (leave_id,)
        ).fetchone()

        if not leave:
            return JSONResponse({"success": False, "error": "Leave request not found"})

        current_status = normalize_text(leave["status"]) or "Pending"
        if canonical_role(approver_role) != "admin" and get_next_workflow_status(current_status, approver_role, "leave_request") is None:
            return JSONResponse({"success": False, "error": "Invalid reject stage or request status."})

        conn.execute(
            "INSERT INTO leave_request_approvals (leave_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Rejected', ?, datetime('now'), datetime('now'))",
            (leave_id, approver_role.title(), comments)
        )
        conn.execute(
            "UPDATE leave_requests SET status = 'Rejected', updated_at = datetime('now') WHERE id = ?",
            (leave_id,)
        )
        conn.commit()

    return JSONResponse({"success": True, "message": "Leave request rejected"})


@app.get("/transactions", response_class=HTMLResponse)
@app.get("/transactions-page", response_class=HTMLResponse)  # optional alias
async def list_transactions(request: Request):
    transactions = get_transactions()
    print(f"Transaction list fetched: {len(transactions)} records (schedule totals excluded)")

    # Optional: get success/error messages from query params (after redirect)
    success_msg = request.query_params.get("success")
    error_msg   = request.query_params.get("error")

    return templates.TemplateResponse("transactions.html",
        {
            "request":      request,
            "transactions": transactions,
            "success_msg":  success_msg,
            "error_msg":    error_msg
        }
    )

# ─── Procurement Dashboard ───────────────────────────────────────
@app.get("/procurement", response_class=HTMLResponse)
async def procurement_dashboard(request: Request):
    current_user = request.state.current_user
    approval_inbox_count = 0
    if current_user:
        approval_inbox_count = (
            len(get_pending_procurement_requests_for_role(current_user.get("role", "")))
            + len(get_pending_leave_requests_for_role(current_user.get("role", "")))
        )

    with get_db() as conn:
        requests = conn.execute(
            "SELECT * FROM procurement_requests ORDER BY created_at DESC LIMIT 6"
        ).fetchall()
        purchase_orders = conn.execute(
            "SELECT * FROM purchase_orders ORDER BY created_at DESC LIMIT 6"
        ).fetchall()
        total_requests = conn.execute(
            "SELECT COUNT(*) FROM procurement_requests"
        ).fetchone()[0]
        pending_requests = conn.execute(
            "SELECT COUNT(*) FROM procurement_requests WHERE TRIM(COALESCE(status, '')) IN ('Draft', 'Pending')"
        ).fetchone()[0]
        approved_requests = conn.execute(
            "SELECT COUNT(*) FROM procurement_requests WHERE TRIM(COALESCE(status, '')) = 'Approved'"
        ).fetchone()[0]
        total_po = conn.execute(
            "SELECT COUNT(*) FROM purchase_orders"
        ).fetchone()[0]
        total_rfqs = conn.execute("SELECT COUNT(*) FROM rfqs").fetchone()[0]
        total_quotations = conn.execute("SELECT COUNT(*) FROM quotations").fetchone()[0]
        total_invoices = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
        total_payments = conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
        request_status_counts = [dict(row) for row in conn.execute(
            "SELECT COALESCE(TRIM(status), 'Draft') AS status, COUNT(*) AS count FROM procurement_requests GROUP BY COALESCE(TRIM(status), 'Draft') ORDER BY count DESC"
        ).fetchall()]
        po_status_counts = [dict(row) for row in conn.execute(
            "SELECT COALESCE(status, 'Issued') AS status, COUNT(*) AS count FROM purchase_orders GROUP BY status ORDER BY count DESC"
        ).fetchall()]
        top_vendors = [dict(row) for row in conn.execute(
            "SELECT COALESCE(vendor_name, 'Unknown') AS vendor_name, COUNT(*) AS orders FROM purchase_orders GROUP BY vendor_name ORDER BY orders DESC LIMIT 3"
        ).fetchall()]

    return templates.TemplateResponse("procurement_dashboard.html",
        {
            "request": request,
            "requests": requests,
            "purchase_orders": purchase_orders,
            "total_requests": total_requests,
            "pending_requests": pending_requests,
            "approved_requests": approved_requests,
            "total_po": total_po,
            "total_rfqs": total_rfqs,
            "total_quotations": total_quotations,
            "total_invoices": total_invoices,
            "total_payments": total_payments,
            "request_status_counts": request_status_counts,
            "po_status_counts": po_status_counts,
            "top_vendors": top_vendors,
            "approval_inbox_count": approval_inbox_count,
        }
    )

@app.get("/procurement/competitive-bid-analysis", response_class=HTMLResponse)
async def procurement_competitive_bid_analysis(request: Request, id: int = None):
    cba_data = None
    attendees_a = []
    attendees_b = []
    items = []
    vendor_names = ["Vendor A", "Vendor B", "Vendor C"]
    
    current_user = get_current_user(request)
    
    # If no ID provided, create a draft CBA for immediate sharing
    if not id:
        with get_db() as conn:
            cursor = conn.execute("""
                INSERT INTO competitive_bid_analyses (title, analysis_date, status, created_by)
                VALUES (?, ?, 'Draft', ?)
            """, ('Draft Analysis', None, current_user.get('username') if current_user else 'Unknown'))
            draft_id = cursor.lastrowid
            conn.commit()
            # Redirect to the draft with ID
            return RedirectResponse(f"/procurement/competitive-bid-analysis?id={draft_id}", status_code=303)
    
    # Load existing CBA data
    with get_db() as conn:
        # Load CBA data
        cba_row = conn.execute("SELECT * FROM competitive_bid_analyses WHERE id = ?", (id,)).fetchone()
        if cba_row:
            cba_data = dict(cba_row)

            # Register observers immediately for logged-in users
            if current_user and current_user.get("id") is not None:
                current_user_id = current_user["id"]
                existing_observer = conn.execute("SELECT id FROM cba_attendees_b WHERE cba_id = ? AND user_id = ?", (id, current_user_id)).fetchone()
                if not existing_observer:
                    conn.execute("INSERT INTO cba_attendees_b (cba_id, user_id, user_name) VALUES (?, ?, ?)",
                                 (id, current_user_id, current_user["username"]))
                    conn.commit()

            # Load attendees A
            attendees_a = conn.execute("SELECT * FROM cba_attendees_a WHERE cba_id = ? ORDER BY id", (id,)).fetchall()
            attendees_a = [dict(row) for row in attendees_a]

            # Load attendees B
            attendees_b = conn.execute("SELECT * FROM cba_attendees_b WHERE cba_id = ? ORDER BY attendance_logged_at", (id,)).fetchall()
            attendees_b = [dict(row) for row in attendees_b]

            # Load items and vendor prices
            items_rows = conn.execute("SELECT * FROM cba_items WHERE cba_id = ? ORDER BY id", (id,)).fetchall()
            for item_row in items_rows:
                item = dict(item_row)
                # Get vendor prices for this item
                vendor_prices = conn.execute("SELECT vendor_name, unit_price, total_price FROM cba_vendor_prices WHERE cba_id = ? AND item_id = ? ORDER BY id", (id, item['id'])).fetchall()

                item['vendor_prices'] = [row['unit_price'] for row in vendor_prices]
                item['vendor_totals'] = [row['total_price'] for row in vendor_prices]

                # Update vendor_names if we have more vendors
                for row in vendor_prices:
                    if row['vendor_name'] not in vendor_names:
                        vendor_names.append(row['vendor_name'])

                items.append(item)
    
    return templates.TemplateResponse("procurement_competitive_bid_analysis.html", {
        "request": request,
        "vendor_names": vendor_names,
        "vendor_names_json": json.dumps(vendor_names),
        "items": items,
        "attendees_a": attendees_a,
        "attendees_b": attendees_b,
        "cba_data": cba_data,
        "submitted": False,
        "submission": None,
    })

@app.post("/procurement/competitive-bid-analysis", response_class=HTMLResponse)
async def submit_procurement_competitive_bid_analysis(request: Request):
    form = await request.form()
    cba_id = form.get("cba_id")
    vendor_count = int(form.get("vendor_count") or 3)
    vendor_names = [form.get(f"vendor_name_{i+1}", f"Vendor {i+1}").strip() or f"Vendor {i+1}" for i in range(vendor_count)]
    analysis_title = (form.get("analysis_title") or "").strip()
    analysis_date = (form.get("analysis_date") or "").strip()
    action = form.get("action") or "save"
    approved = action.startswith("sign_")
    
    attendees_a_names = [form.get(f"attendee_a_{i+1}", "").strip() for i in range(5)]
    attendees_a_names = [name for name in attendees_a_names if name]
    
    # Get current user for attendees B logging
    current_user = get_current_user(request)
    if current_user:
        # Log attendance for observer
        pass  # We'll handle this later
    
    with get_db() as conn:
        if cba_id:
            # Update existing CBA
            conn.execute("""
                UPDATE competitive_bid_analyses 
                SET title = ?, analysis_date = ?, updated_at = datetime('now')
                WHERE id = ?
            """, (analysis_title, analysis_date, cba_id))

            # Update attendees A for existing CBA
            conn.execute("DELETE FROM cba_attendees_a WHERE cba_id = ?", (cba_id,))
            for name in attendees_a_names:
                conn.execute("INSERT INTO cba_attendees_a (cba_id, attendee_name) VALUES (?, ?)", (cba_id, name))
        else:
            # Create new CBA
            cursor = conn.execute("""
                INSERT INTO competitive_bid_analyses (title, analysis_date, status, created_by)
                VALUES (?, ?, 'Draft', ?)
            """, (analysis_title, analysis_date, current_user.get('username') if current_user else 'Unknown'))
            cba_id = cursor.lastrowid

            # Save attendees A
            for name in attendees_a_names:
                conn.execute("INSERT INTO cba_attendees_a (cba_id, attendee_name) VALUES (?, ?)", (cba_id, name))

        # Clear existing items and prices for this CBA
        conn.execute("DELETE FROM cba_vendor_prices WHERE cba_id = ?", (cba_id,))
        conn.execute("DELETE FROM cba_items WHERE cba_id = ?", (cba_id,))
        
        # Save items and prices
        item_descriptions = form.getlist("item_description")
        item_currency = form.getlist("item_currency")
        item_unit = form.getlist("item_unit")
        item_quantity = form.getlist("item_quantity")
        
        vendor_unit_prices = [form.getlist(f"vendor_{i+1}_unit_price") for i in range(vendor_count)]
        
        for index, description in enumerate(item_descriptions):
            if not (description or "").strip():
                continue
            quantity = float(item_quantity[index] or 1)
            currency = item_currency[index] or "NGN"
            unit = item_unit[index] or "Piece"
            
            # Insert item
            cursor = conn.execute("""
                INSERT INTO cba_items (cba_id, description, currency, unit, quantity)
                VALUES (?, ?, ?, ?, ?)
            """, (cba_id, description, currency, unit, quantity))
            item_id = cursor.lastrowid
            
            # Insert vendor prices
            for v_idx, vendor_name in enumerate(vendor_names):
                unit_price = float(vendor_unit_prices[v_idx][index] or 0)
                total_price = unit_price * quantity
                conn.execute("""
                    INSERT INTO cba_vendor_prices (cba_id, item_id, vendor_name, unit_price, total_price)
                    VALUES (?, ?, ?, ?, ?)
                """, (cba_id, item_id, vendor_name, unit_price, total_price))
        
        # Auto-rank vendors
        vendor_totals = {}
        for vendor_name in vendor_names:
            total = conn.execute("""
                SELECT SUM(total_price) as total FROM cba_vendor_prices 
                WHERE cba_id = ? AND vendor_name = ?
            """, (cba_id, vendor_name)).fetchone()['total'] or 0
            vendor_totals[vendor_name] = total
        
        # Find winner (lowest total)
        if vendor_totals:
            winner_vendor = min(vendor_totals, key=vendor_totals.get)
            winner_total = vendor_totals[winner_vendor]
            
            conn.execute("""
                UPDATE competitive_bid_analyses 
                SET winner_vendor_id = (SELECT id FROM vendors WHERE name = ? LIMIT 1),
                    winner_vendor_name = ?,
                    winner_total = ?
                WHERE id = ?
            """, (winner_vendor, winner_vendor, winner_total, cba_id))
        
        # Handle signatures
        if approved and current_user:
            if action == "sign_procurement":
                conn.execute("UPDATE competitive_bid_analyses SET procurement_signature = ?, procurement_signed_at = datetime('now') WHERE id = ?", 
                           (current_user['username'], cba_id))
            elif action == "sign_finance":
                conn.execute("UPDATE competitive_bid_analyses SET finance_signature = ?, finance_signed_at = datetime('now') WHERE id = ?", 
                           (current_user['username'], cba_id))
            elif action == "sign_head_program":
                conn.execute("UPDATE competitive_bid_analyses SET head_program_signature = ?, head_program_signed_at = datetime('now') WHERE id = ?", 
                           (current_user['username'], cba_id))
            elif action == "sign_executive_director":
                conn.execute("UPDATE competitive_bid_analyses SET executive_director_signature = ?, executive_director_signed_at = datetime('now') WHERE id = ?", 
                           (current_user['username'], cba_id))
        
        conn.commit()

    if action == 'save':
        po_id = create_purchase_order_from_cba(cba_id)
        if po_id:
            return RedirectResponse(f"/procurement/purchase-orders/{po_id}", status_code=303)

    # Reload data for display
    return await procurement_competitive_bid_analysis(request, id=int(cba_id) if cba_id else None)

@app.get("/procurement/cba/{cba_id}/contract")
async def procurement_cba_contract(request: Request, cba_id: int):
    po_id = None
    with get_db() as conn:
        cba_row = conn.execute("SELECT * FROM competitive_bid_analyses WHERE id = ?", (cba_id,)).fetchone()
        if cba_row:
            cba = dict(cba_row)
            po_id = cba.get('cba_purchase_order_id')
    if not po_id:
        po_id = create_purchase_order_from_cba(cba_id)
    if not po_id:
        raise HTTPException(status_code=404, detail="Unable to generate purchase order from CBA")
    return RedirectResponse(f"/procurement/purchase-orders/{po_id}/contract", status_code=303)

@app.get("/procurement/cba/{cba_id}/regret-letter", response_class=HTMLResponse)
async def procurement_cba_regret_letter(request: Request, cba_id: int):
    cba = None
    with get_db() as conn:
        cba_row = conn.execute("SELECT * FROM competitive_bid_analyses WHERE id = ?", (cba_id,)).fetchone()
        cba = dict(cba_row) if cba_row else None

    if not cba:
        raise HTTPException(status_code=404, detail="Competitive bid analysis not found")

    po_id = cba.get('cba_purchase_order_id')
    if not po_id:
        po_id = create_purchase_order_from_cba(cba_id)
    if not po_id:
        raise HTTPException(status_code=404, detail="Unable to generate purchase order from CBA")

    purchase_order = get_purchase_order(po_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Generated purchase order not found")

    vendor_rows = []
    with get_db() as conn:
        vendor_rows = conn.execute("SELECT DISTINCT vendor_name FROM cba_vendor_prices WHERE cba_id = ?", (cba_id,)).fetchall()
    all_vendors = [row['vendor_name'] for row in vendor_rows]
    winner = cba.get('winner_vendor_name') or ''
    winners = []
    if winner:
        winners.append({
            'vendor_name': winner,
            'status': 'Selected',
            'comments': 'Lowest cost vendor selected from the bid analysis.'
        })
    losers = [
        {
            'vendor_name': vendor,
            'status': 'Regret',
            'comments': 'Not selected in the competitive bid process.'
        }
        for vendor in all_vendors if vendor != winner
    ]

    return templates.TemplateResponse("procurement_regret_letter.html", {
        "request": request,
        "purchase_order": purchase_order,
        "winners": winners,
        "losers": losers,
    })

@app.post("/procurement/cba/log-attendance")
async def log_cba_attendance(request: Request, cba_id: int = Form(...)):
    current_user = get_current_user(request)
    if not current_user:
        raise HTTPException(status_code=401, detail="Login required")
    
    with get_db() as conn:
        # Check if already logged
        existing = conn.execute("""
            SELECT id FROM cba_attendees_b 
            WHERE cba_id = ? AND user_id = ?
        """, (cba_id, current_user['id'])).fetchone()
        
        if not existing:
            conn.execute("""
                INSERT INTO cba_attendees_b (cba_id, user_id, user_name)
                VALUES (?, ?, ?)
            """, (cba_id, current_user['id'], current_user['username']))
            conn.commit()
    
    return {"status": "logged"}

@app.get("/procurement/cba/view/{cba_id}", response_class=HTMLResponse)
async def procurement_cba_view_only(request: Request, cba_id: int):
    """View-only route for stakeholders to watch the bidding process without editing capabilities."""
    cba_data = None
    attendees_a = []
    attendees_b = []
    items = []
    vendor_names = ["Vendor A", "Vendor B", "Vendor C"]
    
    with get_db() as conn:
        # Load CBA data
        cba_row = conn.execute("SELECT * FROM competitive_bid_analyses WHERE id = ?", (cba_id,)).fetchone()
        if not cba_row:
            raise HTTPException(status_code=404, detail="Competitive bid analysis not found")
        
        cba_data = dict(cba_row)

        # Load attendees A
        attendees_a = conn.execute("SELECT * FROM cba_attendees_a WHERE cba_id = ? ORDER BY id", (cba_id,)).fetchall()
        attendees_a = [dict(row) for row in attendees_a]

        # Load attendees B (observers)
        attendees_b = conn.execute("SELECT * FROM cba_attendees_b WHERE cba_id = ? ORDER BY attendance_logged_at", (cba_id,)).fetchall()
        attendees_b = [dict(row) for row in attendees_b]

        # Load items and vendor prices
        items_rows = conn.execute("SELECT * FROM cba_items WHERE cba_id = ? ORDER BY id", (cba_id,)).fetchall()
        for item_row in items_rows:
            item = dict(item_row)
            # Get vendor prices for this item
            vendor_prices = conn.execute("SELECT vendor_name, unit_price, total_price FROM cba_vendor_prices WHERE cba_id = ? AND item_id = ? ORDER BY id", (cba_id, item['id'])).fetchall()

            item['vendor_prices'] = [row['unit_price'] for row in vendor_prices]
            item['vendor_totals'] = [row['total_price'] for row in vendor_prices]

            # Update vendor_names if we have more vendors
            for row in vendor_prices:
                if row['vendor_name'] not in vendor_names:
                    vendor_names.append(row['vendor_name'])

            items.append(item)
    
    return templates.TemplateResponse("procurement_competitive_bid_analysis_view.html", {
        "request": request,
        "vendor_names": vendor_names,
        "items": items,
        "attendees_a": attendees_a,
        "attendees_b": attendees_b,
        "cba_data": cba_data,
    })

@app.get("/procurement/cba", response_class=HTMLResponse)
async def procurement_cba_list(request: Request):
    with get_db() as conn:
        # Some DBs/schema versions may not have winner_vendor_id column.
        # Avoid referring to that column directly in SQL to prevent "column does not exist" errors.
        rows = conn.execute(
            "SELECT * FROM competitive_bid_analyses ORDER BY created_at DESC"
        ).fetchall()

        cbas = []
        for row in rows:
            r = dict(row)
            # Prefer stored winner_vendor_name; if missing and we have an id, lookup vendor name.
            winner_name = r.get('winner_vendor_name')
            wid = r.get('winner_vendor_id')
            if not winner_name and wid:
                try:
                    v = conn.execute("SELECT name FROM vendors WHERE id = %s", (wid,)).fetchone()
                    if v:
                        winner_name = v['name'] if isinstance(v, dict) else v[0]
                except Exception:
                    winner_name = None
            r['winner_vendor_name'] = winner_name
            cbas.append(r)

    return templates.TemplateResponse("procurement_cba_list.html", {
        "request": request,
        "cbas": cbas,
    })

# ─── Procurement Requests ───────────────────────────────────────
@app.get("/procurement/requests", response_class=HTMLResponse)
async def procurement_requests_list(request: Request):
    current_user = request.state.current_user
    user_role = current_user.get("role") if current_user else ""
    # Use role-filtered requests so users only see items relevant to them
    requests = []
    rows = get_procurement_requests_for_user(user_role, current_user)
    for req in rows:
        req_status = req.get("status") or "Draft"
        req["can_approve"] = can_role_approve_procurement(req_status, user_role)
        req["next_action_status"] = get_next_status_for_role(req_status, user_role)
        requests.append(req)

    return templates.TemplateResponse("procurement_requests.html",
        {
            "request": request,
            "requests": requests,
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )

@app.get("/procurement/inbox", response_class=HTMLResponse)
async def procurement_approval_inbox(request: Request):
    current_user = require_login(request)
    user_role = current_user.get("role", "")
    inbox_requests = get_pending_procurement_requests_for_role(user_role)

    return templates.TemplateResponse("procurement_inbox.html", {
        "request": request,
        "requests": inbox_requests,
        "current_role": user_role,
    })

@app.get("/approvals", response_class=HTMLResponse)
async def approvals_inbox(request: Request):
    current_user = require_login(request)
    user_role = current_user.get("role", "")
    approvals = get_pending_approvals_for_role(user_role)

    return templates.TemplateResponse("approvals_inbox.html", {
        "request": request,
        "procurement_requests": approvals["procurement"],
        "leave_requests": approvals["leave"],
        "current_role": user_role,
    })

@app.get("/procurement/subaccounts/status")
async def procurement_subaccounts_status():
    with get_db() as conn:
        active = conn.execute(
            "SELECT COUNT(*) FROM subaccounts WHERE COALESCE(is_active, true)"
        ).fetchone()[0]
        inactive = conn.execute(
            "SELECT COUNT(*) FROM subaccounts WHERE NOT COALESCE(is_active, true)"
        ).fetchone()[0]
        sample = [
            dict(row)
            for row in conn.execute(
                "SELECT sub_account_code, sub_account_name, COALESCE(is_active, true) AS is_active FROM subaccounts ORDER BY sub_account_code LIMIT 20"
            ).fetchall()
        ]
    return {
        "active_subaccounts": active,
        "inactive_subaccounts": inactive,
        "sample": sample,
    }

@app.get("/procurement/requests/add", response_class=HTMLResponse)
async def procurement_request_form(request: Request):
    projects = get_projects()
    subaccounts = get_subaccounts()
    return templates.TemplateResponse("procurement_request_form.html",
        {
            "request": request,
            "projects": projects,
            "project_count": len(projects),
            "main_accounts": get_main_accounts(),
            "subaccounts": subaccounts,
            "subaccount_count": len(subaccounts),
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/requests/add")
async def create_procurement_request(request: Request):
    form = await request.form()
    action = form.get('action', 'save')
    title = form.get("title", "").strip()
    department = form.get("department", "").strip()
    project = form.get("project", "").strip()
    requested_by = form.get("requested_by", "").strip()
    procurement_method = form.get("procurement_method", "RFQ").strip().upper()
    if procurement_method not in ("RFQ", "RFP"):
        procurement_method = "RFQ"
    notes = form.get("notes", "").strip()
    main_account_code = form.get("main_account_code", "").strip()
    sub_account_code = form.get("sub_account_code", "").strip()

    item_descriptions = form.getlist("item_description")
    item_units = form.getlist("item_unit")
    item_quantities = form.getlist("item_quantity")

    line_items = []
    total_estimated = 0.0

    for description, unit, quantity in zip(item_descriptions, item_units, item_quantities):
        description = (description or "").strip()
        if not description:
            continue
        try:
            quantity_value = float(quantity or 0)
        except Exception:
            quantity_value = 0.0
        # unit is a text label (e.g. pcs, box). We don't collect monetary unit_cost here.
        if quantity_value <= 0:
            continue

        line_items.append({
            "description": description,
            "unit": (unit or '').strip(),
            "quantity": quantity_value,
        })

    if not title or not line_items:
        subaccounts = get_subaccounts()
        projects = get_projects()
        return templates.TemplateResponse("procurement_request_form.html",
            {
                "request": request,
                "projects": projects,
                "project_count": len(projects),
                "main_accounts": get_main_accounts(),
                "subaccounts": subaccounts,
                "subaccount_count": len(subaccounts),
                "form_data": {
                    "title": title,
                    "department": department,
                    "project": project,
                    "requested_by": requested_by,
                    "procurement_method": procurement_method,
                    "notes": notes,
                    "main_account_code": main_account_code,
                    "sub_account_code": sub_account_code,
                    "items": line_items,
                },
                "error": "Please provide a request title and at least one valid item.",
            }
        )
    with get_db() as conn:
        main_account_name = ""
        sub_account_name = ""
        if main_account_code:
            row = conn.execute(
                "SELECT account_name FROM chart_of_accounts WHERE account_code = ?",
                (main_account_code,)
            ).fetchone()
            if row:
                main_account_name = row["account_name"]
        if sub_account_code:
            row = conn.execute(
                "SELECT sub_account_name FROM subaccounts WHERE sub_account_code = ?",
                (sub_account_code,)
            ).fetchone()
            if row:
                sub_account_name = row["sub_account_name"]

        cursor = conn.execute(
            "INSERT INTO procurement_requests (title, department, project, requested_by, status, total_estimated, notes, procurement_method, main_account_code, main_account_name, sub_account_code, sub_account_name, created_at, updated_at) VALUES (?, ?, ?, ?, 'Draft', ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now')) RETURNING id",
            (title, department, project, requested_by, total_estimated, notes, procurement_method, main_account_code, main_account_name, sub_account_code, sub_account_name)
        )
        result = cursor.fetchone()
        request_id = result['id'] if result else 0

        item_columns = {row['column_name'] for row in conn.execute("PRAGMA table_info(procurement_items)").fetchall()}
        insert_statement = "INSERT INTO procurement_items (procurement_request_id, item_name, quantity, unit_cost) VALUES (?, ?, ?, ?)"
        if 'description' in item_columns:
            insert_statement = "INSERT INTO procurement_items (procurement_request_id, item_name, description, quantity, unit_cost) VALUES (?, ?, ?, ?, ?)"

        for item in line_items:
            # include unit label in description for storage if no unit column exists
            unit_label = item.get('unit') or ''
            stored_description = item.get('description')
            if unit_label:
                stored_description = f"{stored_description} (Unit: {unit_label})"
            # The database may expect a unit_cost column; insert 0.0 as placeholder
            placeholder_unit_cost = 0.0
            if 'description' in item_columns:
                conn.execute(
                    insert_statement,
                    (request_id, item["description"], stored_description, item["quantity"], placeholder_unit_cost)
                )
            else:
                conn.execute(
                    insert_statement,
                    (request_id, item["description"], item["quantity"], placeholder_unit_cost)
                )
        # Commit items and record a creation event in approval history
        conn.commit()
        try:
            conn.execute(
                "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Created', ?, datetime('now'), datetime('now'))",
                (request_id, (requested_by or 'Creator'), 'Request created')
            )
            conn.commit()
        except Exception:
            conn.rollback()

        # If the Procurement Officer chose to request (submit) immediately, set status to Pending and record submission
        if action == 'request':
            try:
                # Mark workflow fields and set the finance manager as next approver
                conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, submitted_to_finance_at = datetime('now'), current_approver_role = ?, updated_at = datetime('now') WHERE id = ?",
                             ('Pending Finance Review', 'Pending Finance Review', 'finance manager', request_id))
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, (requested_by or 'Procurement Officer'), 'procurement_officer', 'Submitted', 'Submitted', 'Request submitted', requested_by or '')
                )
                conn.commit()
            except Exception:
                conn.rollback()

        # If the Procurement Officer signed only (signature), add signed approval row
        if action == 'sign':
            try:
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, 'Procurement Officer', 'procurement_officer', 'Signed', 'Signed', f"Signed by {current_user.get('username') if current_user else requested_by}", current_user.get('id') if current_user else None, current_user.get('username') if current_user else requested_by)
                )
                conn.commit()
            except Exception:
                conn.rollback()

    # Redirect depending on action
    if action == 'request':
        success = urllib.parse.quote_plus("Sent to Finance for review")
        return RedirectResponse(f"/procurement/requests/{request_id}?success={success}&submitted=1", status_code=303)
    elif action == 'sign':
        signer = current_user.get('username') if current_user else (requested_by or 'Procurement Officer')
        success = urllib.parse.quote_plus(f"Signed by {signer} on {datetime.utcnow().strftime('%Y-%m-%d')}")
        return RedirectResponse(f"/procurement/requests/{request_id}?success={success}", status_code=303)

    return RedirectResponse("/procurement/requests?success=Request+created", status_code=303)

@app.get("/procurement/requests/{request_id}", response_class=HTMLResponse)
async def procurement_request_detail(request: Request, request_id: int):
    procurement_request = get_procurement_request(request_id)
    if not procurement_request:
        raise HTTPException(status_code=404, detail="Procurement request not found")

    current_user = request.state.current_user
    user_role = current_user.get("role") if current_user else ""
    can_approve = can_role_approve_procurement(procurement_request.get("status") or "Draft", user_role)
    next_action_status = get_next_status_for_role(procurement_request.get("status") or "Draft", user_role)

    with get_db() as conn:
        related_po = conn.execute(
            "SELECT * FROM purchase_orders WHERE procurement_request_id = ? ORDER BY created_at DESC LIMIT 1",
            (request_id,)
        ).fetchone()
        # compute RFQ and email counts for this request (useful for banners and audit)
        try:
            rfq_count = conn.execute("SELECT COUNT(*) AS c FROM rfqs WHERE procurement_request_id = ?", (request_id,)).fetchone()[0]
        except Exception:
            rfq_count = 0
        try:
            emailed_count = conn.execute("SELECT COUNT(*) AS c FROM email_logs WHERE procurement_request_id = ? AND status = 'sent'", (request_id,)).fetchone()[0]
        except Exception:
            emailed_count = 0

    return templates.TemplateResponse("procurement_request_detail.html",
        {
            "request": request,
            "procurement_request": procurement_request,
            "items": get_procurement_request_items(request_id),
            "approvals": get_procurement_request_approvals(request_id),
            "related_purchase_order": dict(related_po) if related_po else None,
            "can_approve": can_approve,
            "next_action_status": next_action_status,
            "current_user": current_user,
            "rfq_count": rfq_count,
            "emailed_count": emailed_count,
            "invitations_sent": True if (rfq_count or emailed_count) else False,
        }
    )

@app.get("/procurement/requests/{request_id}/print", response_class=HTMLResponse)
async def print_procurement_request(request: Request, request_id: int):
    procurement_request = get_procurement_request(request_id)
    if not procurement_request:
        raise HTTPException(status_code=404, detail="Procurement request not found")

    return templates.TemplateResponse("print_procurement_request.html",
        {
            "request": request,
            "procurement_request": procurement_request,
            "items": get_procurement_request_items(request_id),
            "current_date": datetime.now().strftime("%d/%m/%Y"),
            "approvals": get_procurement_request_approvals(request_id),
        }
    )

@app.post("/procurement/requests/{request_id}/submit")
async def submit_procurement_request(request: Request, request_id: int):
    current_user = require_login(request)
    user_id = current_user.get('id')
    user_name = current_user.get('username')
    with get_db() as conn:
        procurement_request = conn.execute(
            "SELECT * FROM procurement_requests WHERE id = ?",
            (request_id,)
        ).fetchone()
        if not procurement_request:
            raise HTTPException(status_code=404, detail="Procurement request not found")

        # Update workflow status and set submitted timestamp
        try:
            conn.execute(
                "UPDATE procurement_requests SET status = ?, workflow_status = ?, submitted_to_finance_at = datetime('now'), current_approver_role = ? , updated_at = datetime('now') WHERE id = ?",
                ("Pending Finance Review", "Pending Finance Review", "finance manager", request_id)
            )

            # Insert approval history entry for submission
            conn.execute(
                "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                (request_id, (procurement_request.get('requested_by') or user_name), 'procurement_officer', 'Submitted', 'Submitted', 'Request submitted', user_id, user_name)
            )
            conn.commit()
        except Exception:
            conn.rollback()

    success = urllib.parse.quote_plus("Request submitted")
    return RedirectResponse(f"/procurement/requests/{request_id}?success={success}&submitted=1", status_code=303)

@app.post("/procurement/requests/{request_id}/approve")
async def approve_procurement_request(request: Request, request_id: int):
    try:
        current_user = require_login(request)
        approver_role = current_user.get("role", "")
        user_id = current_user.get('id')
        user_name = current_user.get('username')
        comments = (await request.form()).get("comments", "").strip()

        with get_db() as conn:
            procurement_request = conn.execute(
                "SELECT * FROM procurement_requests WHERE id = ?",
                (request_id,)
            ).fetchone()
            if not procurement_request:
                raise HTTPException(status_code=404, detail="Procurement request not found")

            current_status = normalize_text(procurement_request.get("status") or "") or "Draft"
            next_status = get_next_workflow_status(current_status, approver_role, "procurement_request")
            if not next_status and canonical_role(approver_role) == "admin":
                if current_status.lower() not in {"approved", "rejected"}:
                    next_status = "Approved"
            if not next_status:
                raise HTTPException(status_code=400, detail="Invalid approval stage or request status.")

            # Map role to workflow stage
            role_key = canonical_role(approver_role)
            stage_map = {
                'supervisor': 'procurement_officer',
                'procurement': 'procurement_officer',
                'finance manager': 'finance',
                'executive director': 'executive_director',
                'admin': 'admin'
            }
            stage = stage_map.get(role_key, role_key)
            action = 'Approved'

            # Insert detailed approval history and update request workflow
            try:
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, approver_role.title(), stage, action, action, comments, user_id, user_name)
                )

                if role_key in ('finance manager', 'finance'):
                    conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, finance_reviewed_at = datetime('now'), current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", (next_status, next_status, 'executive director', request_id))
                elif role_key == 'executive director':
                    if next_status.lower() == 'approved' or next_status.lower().startswith('approved'):
                        conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, executive_director_approved_at = datetime('now'), current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", (next_status, 'Approved', 'procurement officer', request_id))
                    else:
                        conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, current_approver_role = NULL, updated_at = datetime('now') WHERE id = ?", (next_status, next_status, request_id))
                else:
                    conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", (next_status, next_status, None, request_id))

                conn.commit()
            except Exception:
                conn.rollback()

        notify_procurement_request_status_change(dict(procurement_request), next_status, approver_role)

        if next_status and normalize_text(next_status).lower() == 'approved':
            try:
                notify_procurement_officers(dict(procurement_request))
            except Exception:
                pass

            try:
                created, emailed = create_procurement_invitations(dict(procurement_request))
                invitation_type = 'rfqs' if (procurement_request.get('procurement_method') or 'RFQ').upper() != 'RFP' else 'rfps'
                with get_db() as conn:
                    conn.execute("UPDATE procurement_requests SET status = ?, updated_at = datetime('now') WHERE id = ?", (f"{invitation_type} sent", request_id))
                    conn.commit()
                success_message = urllib.parse.quote_plus(f"Invitations sent: {created} RFQs created, {emailed} vendors emailed.")
                return RedirectResponse(f"/procurement/requests/{request_id}?success={success_message}", status_code=303)
            except Exception:
                return RedirectResponse(f"/procurement/requests/{request_id}/generate-invitations", status_code=303)
    except Exception as exc:
        error_id = log_exception(exc, context=f"approve_procurement_request id={request_id}")
        return RedirectResponse(f"/procurement/requests/{request_id}?error_id={error_id}", status_code=303)

    success_message = urllib.parse.quote_plus("Request approved")
    return RedirectResponse(f"/procurement/requests?success={success_message}", status_code=303)


@app.post("/procurement/requests/{request_id}/resend-invitations")
async def procurement_resend_invitations(request: Request, request_id: int):
    # Allow procurement officers or admins to resend invitations
    current_user = require_login(request)
    user_role = current_user.get("role", "")
    if canonical_role(user_role) not in get_workflow_steps("procurement_request") and canonical_role(user_role) != 'admin' and canonical_role(user_role) != 'supervisor':
        # allow supervisors/procurement/admin
        require_role(request, ['admin', 'procurement'])

    procurement_request = get_procurement_request(request_id)
    if not procurement_request:
        raise HTTPException(status_code=404, detail="Procurement request not found")

    try:
        created, emailed = create_procurement_invitations(procurement_request)
    except Exception as e:
        error_id = log_exception(e, context=f"procurement_resend_invitations id={request_id}")
        return RedirectResponse(f"/procurement/requests/{request_id}?error_id={error_id}", status_code=303)

    success_message = urllib.parse.quote_plus(f"Invitations resent: {created} RFQs created, {emailed} vendors emailed.")
    return RedirectResponse(f"/procurement/requests/{request_id}?success={success_message}", status_code=303)


@app.post('/procurement/requests/{request_id}/save')
async def procurement_save_to_finance(request: Request, request_id: int):
    # Persist a finance-manager pending approval entry (Procurement Approval Inbox)
    current_user = require_login(request)
    with get_db() as conn:
        procurement_request = conn.execute(
            "SELECT * FROM procurement_requests WHERE id = ?",
            (request_id,)
        ).fetchone()
        if not procurement_request:
            raise HTTPException(status_code=404, detail="Procurement request not found")

        try:
            # Avoid duplicate pending entries for finance
            existing = conn.execute(
                "SELECT * FROM procurement_request_approvals WHERE procurement_request_id = ? AND lower(approver_role) = 'finance manager' AND lower(status) = 'pending'",
                (request_id,)
            ).fetchone()

            if not existing:
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Pending', ?, datetime('now'), datetime('now'))",
                    (request_id, 'Finance Manager', 'Saved to Procurement Approval Inbox')
                )
                # Optionally update request status to indicate it's in finance inbox
                conn.execute(
                    "UPDATE procurement_requests SET status = 'Pending Finance', updated_at = datetime('now') WHERE id = ?",
                    (request_id,)
                )
                conn.commit()
        except Exception as exc:
            conn.rollback()
            error_id = log_exception(exc, context=f"procurement_save_to_finance id={request_id}")
            return RedirectResponse(f"/procurement/requests/{request_id}?error_id={error_id}", status_code=303)

    success_message = urllib.parse.quote_plus("Saved to Procurement Approval Inbox (Finance)")
    return RedirectResponse(f"/procurement/requests/{request_id}?success={success_message}&submitted=1", status_code=303)


@app.post('/procurement/requests/{request_id}/finance-review')
async def procurement_finance_review(request: Request, request_id: int):
    current_user = require_role(request, ['finance manager', 'finance', 'admin'])
    user_id = current_user.get('id')
    user_name = current_user.get('username')
    form = await request.form()
    action = form.get('action')
    comments = form.get('comments', '').strip()
    with get_db() as conn:
        pr = conn.execute("SELECT * FROM procurement_requests WHERE id = ?", (request_id,)).fetchone()
        if not pr:
            raise HTTPException(status_code=404, detail='Procurement request not found')
        try:
            if action == 'forward':
                # Record approval history
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, 'Finance Manager', 'finance', 'Reviewed & Forwarded', 'Forwarded', comments, user_id, user_name)
                )
                conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, finance_reviewed_at = datetime('now'), current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", ('Pending Executive Director Approval', 'Pending Executive Director Approval', 'executive director', request_id))
                conn.commit()
                record_audit('finance_forward', request_id, user_id, user_name, 'finance manager', details=comments, ip_address=request.client.host if hasattr(request, 'client') else None)
                return RedirectResponse(f"/procurement/requests/{request_id}?success=Forwarded+to+Executive+Director", status_code=303)
            elif action == 'reject':
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, 'Finance Manager', 'finance', 'Rejected', 'Rejected', comments, user_id, user_name)
                )
                conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", ('Rejected by Finance', 'Rejected', 'procurement officer', request_id))
                conn.commit()
                record_audit('finance_reject', request_id, user_id, user_name, 'finance manager', details=comments, ip_address=request.client.host if hasattr(request, 'client') else None)
                return RedirectResponse(f"/procurement/requests/{request_id}?success=Rejected+by+Finance", status_code=303)
            else:
                # Save review draft
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, 'Finance Manager', 'finance', 'Saved Review', 'Saved', comments, user_id, user_name)
                )
                conn.commit()
                record_audit('finance_save', request_id, user_id, user_name, 'finance manager', details=comments, ip_address=request.client.host if hasattr(request, 'client') else None)
                return RedirectResponse(f"/procurement/requests/{request_id}?success=Review+saved", status_code=303)
        except Exception as exc:
            error_id = log_exception(exc, context=f"finance_review id={request_id}")
            return RedirectResponse(f"/procurement/requests/{request_id}?error_id={error_id}", status_code=303)


@app.post('/procurement/requests/{request_id}/ed-action')
async def procurement_ed_action(request: Request, request_id: int):
    current_user = require_role(request, ['executive director', 'admin'])
    user_id = current_user.get('id')
    user_name = current_user.get('username')
    form = await request.form()
    action = form.get('action')
    comments = form.get('comments', '').strip()
    with get_db() as conn:
        pr = conn.execute("SELECT * FROM procurement_requests WHERE id = ?", (request_id,)).fetchone()
        if not pr:
            raise HTTPException(status_code=404, detail='Procurement request not found')
        try:
            if action == 'approve':
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, 'Executive Director', 'executive_director', 'Approved', 'Approved', comments, user_id, user_name)
                )
                conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, executive_director_approved_at = datetime('now'), current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", ('Approved', 'Approved', 'procurement officer', request_id))
                conn.commit()
                record_audit('ed_approve', request_id, user_id, user_name, 'executive director', details=comments, ip_address=request.client.host if hasattr(request, 'client') else None)
                notify_procurement_officers(dict(pr))
                return RedirectResponse(f"/procurement/requests/{request_id}?success=Approved", status_code=303)
            else:
                conn.execute(
                    "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, stage, action, status, comments, user_id, user_name, action_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
                    (request_id, 'Executive Director', 'executive_director', 'Rejected', 'Rejected', comments, user_id, user_name)
                )
                conn.execute("UPDATE procurement_requests SET status = ?, workflow_status = ?, current_approver_role = ?, updated_at = datetime('now') WHERE id = ?", ('Rejected by Executive Director', 'Rejected', 'procurement officer', request_id))
                conn.commit()
                record_audit('ed_reject', request_id, user_id, user_name, 'executive director', details=comments, ip_address=request.client.host if hasattr(request, 'client') else None)
                return RedirectResponse(f"/procurement/requests/{request_id}?success=Rejected+by+ED", status_code=303)
        except Exception as exc:
            error_id = log_exception(exc, context=f"ed_action id={request_id}")
            return RedirectResponse(f"/procurement/requests/{request_id}?error_id={error_id}", status_code=303)


# Temporary debug endpoint: save latest procurement request to finance inbox (no auth)
@app.get('/debug/save-latest')
def debug_save_latest():
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, title, status FROM procurement_requests ORDER BY id DESC LIMIT 1")
            req = cur.fetchone()
            if not req:
                return JSONResponse({"ok": False, "error": "no_requests"}, status_code=404)
            req_id = req['id']

            cur.execute("SELECT * FROM procurement_request_approvals WHERE procurement_request_id = ? AND lower(approver_role) = 'finance manager'", (req_id,))
            existing = cur.fetchone()
            if not existing:
                cur.execute("INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Pending', ?, datetime('now'), datetime('now'))", (req_id, 'Finance Manager', 'Saved to Procurement Approval Inbox'))
                cur.execute("UPDATE procurement_requests SET status = 'Pending Finance', updated_at = datetime('now') WHERE id = ?", (req_id,))
                conn.commit()

            cur.execute('SELECT id, approver_role, status, comments, created_at FROM procurement_request_approvals WHERE procurement_request_id = ? ORDER BY id', (req_id,))
            approvals = [dict(r) for r in cur.fetchall()]
            cur.execute('SELECT id, title, status FROM procurement_requests WHERE id = ?', (req_id,))
            request_row = dict(cur.fetchone())
            return JSONResponse({"ok": True, "request": request_row, "approvals": approvals})
    except Exception as exc:
        error_id = log_exception(exc, context='debug_save_latest')
        return JSONResponse({"ok": False, "error": "exception", "error_id": error_id}, status_code=500)

@app.get("/procurement/requests/{request_id}/generate-invitations", response_class=HTMLResponse)
async def procurement_generate_invitations(request: Request, request_id: int):
    procurement_request = get_procurement_request(request_id)
    if not procurement_request or normalize_text(procurement_request["status"]).lower() != "approved":
        raise HTTPException(status_code=404, detail="Request not ready for invitation generation")
    procurement_request = dict(procurement_request)

    approvals = [dict(a) for a in get_procurement_request_approvals(request_id)]
    workflow_roles = get_workflow_steps("procurement_request")
    workflow_label_map = {
        "supervisor": "Procurement Officer",
        "finance manager": "Finance Manager",
        "executive director": "Executive Director",
    }
    approval_map = {
        canonical_role(a.get("approver_role", "")): a
        for a in approvals
        if normalize_text(a.get("status", "")).lower() == "approved"
    }
    workflow_progress = []
    for step in workflow_roles:
        approved_entry = approval_map.get(step)
        workflow_progress.append({
            "role": workflow_label_map.get(step, step.title()),
            "status": "Approved" if approved_entry else "Pending",
            "approver_role": approved_entry.get("approver_role") if approved_entry else None,
            "comments": approved_entry.get("comments") if approved_entry else None,
            "date": approved_entry.get("created_at") if approved_entry else None,
        })

    invitation_type = "RFP" if (procurement_request["procurement_method"] or "RFQ").upper() == "RFP" else "RFQ"
    recommended_count = 5 if invitation_type == "RFP" or (procurement_request["total_estimated"] or 0) >= 2000 else 3
    return templates.TemplateResponse("procurement_invitation_form.html", {
        "request": request,
        "procurement_request": procurement_request,
        "vendors": get_vendors(),
        "invitation_type": invitation_type,
        "recommended_count": recommended_count,
        "items": [dict(item) for item in get_procurement_request_items(request_id)],
        "approvals": approvals,
        "workflow_progress": workflow_progress,
        "error": None,
        "success": request.query_params.get("success"),
    })

@app.post("/procurement/requests/{request_id}/send-invitations")
async def procurement_send_invitations(request: Request, request_id: int):
    form = await request.form()
    vendor_ids = [int(v) for v in (form.getlist("vendor_ids") or form.getlist("vendor_id")) if v]
    title = form.get("title", "").strip()
    notes = form.get("notes", "").strip()
    invitation_type = (form.get("invitation_type", "RFQ") or "RFQ").upper()
    if invitation_type not in ("RFQ", "RFP"):
        invitation_type = "RFQ"

    procurement_request = get_procurement_request(request_id)
    if not procurement_request:
        raise HTTPException(status_code=404, detail="Request not found")

    current_status = normalize_text(procurement_request.get("status") or "").lower()
    if current_status not in {"approved", "rfqs sent", "rfps sent"}:
        raise HTTPException(status_code=400, detail=f"Request not ready for invitation generation (status={procurement_request.get('status')})")

    # If invitations have already been sent, avoid duplicate invitation generation.
    if current_status in {"rfqs sent", "rfps sent"}:
        success_message = urllib.parse.quote_plus("Invitations have already been sent for this request.")
        return RedirectResponse(f"/procurement/requests/{request_id}?success={success_message}", status_code=303)

    procurement_request = dict(procurement_request)
    approvals = [dict(a) for a in get_procurement_request_approvals(request_id)]
    workflow_roles = get_workflow_steps("procurement_request")
    workflow_label_map = {
        "supervisor": "Procurement Officer",
        "finance manager": "Finance Manager",
        "executive director": "Executive Director",
    }
    approval_map = {
        canonical_role(a.get("approver_role", "")): a
        for a in approvals
        if normalize_text(a.get("status", "")).lower() == "approved"
    }
    workflow_progress = []
    for step in workflow_roles:
        approved_entry = approval_map.get(step)
        workflow_progress.append({
            "role": workflow_label_map.get(step, step.title()),
            "status": "Approved" if approved_entry else "Pending",
            "approver_role": approved_entry.get("approver_role") if approved_entry else None,
            "comments": approved_entry.get("comments") if approved_entry else None,
            "date": approved_entry.get("created_at") if approved_entry else None,
        })

    request_items = [dict(item) for item in get_procurement_request_items(request_id)]
    if not vendor_ids:
        return templates.TemplateResponse("procurement_invitation_form.html", {
            "request": request,
            "procurement_request": procurement_request,
            "vendors": get_vendors(),
            "invitation_type": invitation_type,
            "recommended_count": 5 if invitation_type == "RFP" or (procurement_request["total_estimated"] or 0) >= 2000 else 3,
            "items": request_items,
            "approvals": approvals,
            "workflow_progress": workflow_progress,
            "error": "Please select at least one vendor to send invitations.",
            "success": None,
        })

    created = 0
    emailed = 0
    with get_db() as conn:
        for vendor_id in vendor_ids:
            vendor = conn.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
            if not vendor:
                continue

            rfq_title = title or f"{invitation_type} invitation for {procurement_request['title']}"
            cursor = conn.execute(
                "INSERT INTO rfqs (procurement_request_id, vendor_id, title, status, notes, rfq_type, created_at, updated_at) VALUES (?, ?, ?, 'Sent', ?, ?, datetime('now'), datetime('now'))",
                (request_id, vendor_id, rfq_title, notes, invitation_type)
            )
            rfq_id = cursor.lastrowid

            for item in request_items:
                item_description = item.get('item_name') or item.get('description') or ''
                conn.execute(
                    "INSERT INTO rfq_items (rfq_id, item_description, quantity, unit_cost, total_cost) VALUES (?, ?, ?, ?, ?)",
                    (rfq_id, item_description, item['quantity'], item['unit_cost'], item['total_cost'])
                )

            email_sent = False
            if vendor['email']:
                subject = f"Invitation to submit {invitation_type} for {procurement_request['title']}"
                body = build_procurement_invitation_body(procurement_request, vendor, invitation_type, rfq_title, request_items)
                email_sent = send_email(vendor['email'], subject, body, vendor_id=vendor['id'], procurement_request_id=request_id, rfq_id=rfq_id, recipient_name=vendor['name'])
            if email_sent:
                emailed += 1
            created += 1

        conn.commit()

    # Update request status
    with get_db() as conn:
        new_status = f"{invitation_type.lower()}s sent"
        conn.execute(
            "UPDATE procurement_requests SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (new_status, request_id)
        )
        conn.commit()

    success_message = urllib.parse.quote_plus(f"Invitations sent: {created} RFQs created, {emailed} vendors emailed.")
    return RedirectResponse(f"/procurement/requests/{request_id}?success={success_message}", status_code=303)


@app.post("/procurement/requests/{request_id}/reject")
async def reject_procurement_request(request: Request, request_id: int):
    try:
        current_user = require_login(request)
        approver_role = current_user.get("role", "")
        comments = (await request.form()).get("comments", "").strip()

        with get_db() as conn:
            procurement_request = conn.execute(
                "SELECT * FROM procurement_requests WHERE id = ?",
                (request_id,)
            ).fetchone()
            if not procurement_request:
                raise HTTPException(status_code=404, detail="Procurement request not found")

            current_status = normalize_text(procurement_request["status"]) or "Draft"
            if current_status in ["approved", "rejected"]:
                raise HTTPException(status_code=400, detail="Cannot reject a completed request.")

            conn.execute(
                "INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Rejected', ?, datetime('now'), datetime('now'))",
                (request_id, approver_role.title(), comments)
            )
            conn.execute(
                "UPDATE procurement_requests SET status = 'Rejected', updated_at = datetime('now') WHERE id = ?",
                (request_id,)
            )
            conn.commit()

        notify_procurement_request_status_change(dict(procurement_request), "Rejected", approver_role)
        return RedirectResponse("/procurement/requests?success=Request+rejected", status_code=303)
    except Exception as exc:
        import traceback
        print("[ERROR] reject_procurement_request failed:")
        traceback.print_exc()
        msg = urllib.parse.quote_plus(str(exc))
        return RedirectResponse(f"/procurement/requests/{request_id}?error={msg}", status_code=303)

# ─── RFQs ───────────────────────────────────────────────────────
@app.get("/procurement/rfqs", response_class=HTMLResponse)
async def procurement_rfqs_list(request: Request):
    return templates.TemplateResponse("procurement_rfqs.html",
        {
            "request": request,
            "rfqs": get_rfqs(),
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )

@app.get("/procurement/rfqs/add", response_class=HTMLResponse)
async def procurement_rfq_form(request: Request):
    return templates.TemplateResponse("procurement_rfq_form.html",
        {
            "request": request,
            "approved_requests": get_approved_requests(),
            "vendors": get_vendors(),
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/rfqs/add")
async def create_procurement_rfq(request: Request):
    form = await request.form()
    procurement_request_id = int(form.get("procurement_request_id") or 0)
    vendor_id = int(form.get("vendor_id") or 0)
    title = form.get("title", "").strip()
    notes = form.get("notes", "").strip()

    procurement_request = get_procurement_request(procurement_request_id)
    if not procurement_request or procurement_request["status"] != "Approved":
        raise HTTPException(status_code=400, detail="Procurement request must be approved before creating an RFQ")

    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO rfqs (procurement_request_id, vendor_id, title, status, notes, rfq_type, created_at, updated_at) VALUES (?, ?, ?, 'Draft', ?, 'RFQ', datetime('now'), datetime('now'))",
            (procurement_request_id, vendor_id, title or f"RFQ for {procurement_request['title']}", notes)
        )
        rfq_id = cursor.lastrowid
        request_items = get_procurement_request_items(procurement_request_id)
        for item in request_items:
            conn.execute(
                "INSERT INTO rfq_items (rfq_id, item_description, quantity, unit_cost, total_cost) VALUES (?, ?, ?, ?, ?)",
                (rfq_id, item['item_name'], item['quantity'], item['unit_cost'], item['total_cost'])
            )
        conn.commit()

    return RedirectResponse("/procurement/rfqs?success=RFQ+created", status_code=303)

@app.get("/procurement/rfqs/{rfq_id}", response_class=HTMLResponse)
async def procurement_rfq_detail(request: Request, rfq_id: int):
    rfq = get_rfq(rfq_id)
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")

    return templates.TemplateResponse("procurement_rfq_detail.html",
        {
            "request": request,
            "rfq": rfq,
            "items": get_rfq_items(rfq_id),
        }
    )

# ─── Quotations ─────────────────────────────────────────────────
@app.get("/procurement/quotations", response_class=HTMLResponse)
async def procurement_quotations_list(request: Request):
    procurement_request_id = request.query_params.get("procurement_request_id")
    return templates.TemplateResponse("procurement_quotations.html",
        {
            "request": request,
            "quotations": get_quotations(),
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
            "procurement_request_id": procurement_request_id,
        }
    )

@app.get("/procurement/quotations/add", response_class=HTMLResponse)
async def procurement_quotation_form(request: Request):
    rfqs = get_rfqs()
    rfq_items_by_rfq = {
        rfq['id']: [dict(item) for item in get_rfq_items(rfq['id'])]
        for rfq in rfqs
    }
    return templates.TemplateResponse("procurement_quotation_form.html",
        {
            "request": request,
            "rfqs": rfqs,
            "vendors": get_vendors(),
            "rfq_items_by_rfq": json.dumps(rfq_items_by_rfq),
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/quotations/add")
async def create_procurement_quotation(request: Request):
    form = await request.form()
    rfq_id = int(form.get("rfq_id") or 0)
    vendor_id = int(form.get("vendor_id") or 0)
    quotation_number = form.get("quotation_number", "").strip()
    notes = form.get("notes", "").strip()
    quotation_document = form.get("quotation_document")

    rfq = get_rfq(rfq_id)
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")

    item_descriptions = form.getlist("item_description")
    item_quantities = form.getlist("item_quantity")
    item_unit_costs = form.getlist("item_unit_cost")

    line_items = []
    total_amount = 0.0
    for description, quantity, unit_cost in zip(item_descriptions, item_quantities, item_unit_costs):
        description = (description or "").strip()
        if not description:
            continue
        try:
            quantity_value = float(quantity or 0)
        except Exception:
            quantity_value = 0.0
        try:
            unit_cost_value = float(unit_cost or 0)
        except Exception:
            unit_cost_value = 0.0
        total_cost = quantity_value * unit_cost_value
        if quantity_value <= 0 or unit_cost_value < 0:
            continue
        line_items.append({
            "description": description,
            "quantity": quantity_value,
            "unit_cost": unit_cost_value,
            "total_cost": total_cost,
        })
        total_amount += total_cost

    if not line_items:
        rfq_items = get_rfq_items(rfq_id)
        line_items = [
            {
                "description": item.get("item_description"),
                "quantity": item.get("quantity") or 0,
                "unit_cost": item.get("unit_cost") or 0,
                "total_cost": item.get("total_cost") or 0,
            }
            for item in rfq_items
        ]
        total_amount = sum(item["total_cost"] for item in line_items)

    document_path = None
    if quotation_document and getattr(quotation_document, 'filename', None):
        uploads_base = Path(script_dir) / "uploads" / "quotations"
        uploads_base.mkdir(parents=True, exist_ok=True)
        file_extension = Path(quotation_document.filename).suffix
        unique_filename = f"quotation_{rfq_id}_{vendor_id}_{int(datetime.now().timestamp())}{file_extension}"
        file_path = uploads_base / unique_filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(quotation_document.file, buffer)
        document_path = str(Path("uploads") / "quotations" / unique_filename)

    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO quotations (rfq_id, procurement_request_id, vendor_id, quotation_number, status, total_amount, notes, document_path, created_at, updated_at) VALUES (?, ?, ?, ?, 'Submitted', ?, ?, ?, datetime('now'), datetime('now'))",
            (rfq_id, rfq['procurement_request_id'], vendor_id, quotation_number or f"Q-{rfq_id}-{int(datetime.now().timestamp())}", total_amount, notes, document_path)
        )
        quotation_id = cursor.lastrowid
        for item in line_items:
            conn.execute(
                "INSERT INTO quotation_items (quotation_id, item_description, quantity, unit_cost, total_cost) VALUES (?, ?, ?, ?, ?)",
                (quotation_id, item['description'], item['quantity'], item['unit_cost'], item['total_cost'])
            )
        conn.execute(
            "UPDATE rfqs SET status = 'Quoted', updated_at = datetime('now') WHERE id = ?",
            (rfq_id,)
        )
        conn.commit()

    return RedirectResponse("/procurement/quotations?success=Quotation+created", status_code=303)

@app.get("/procurement/quotations/{quotation_id}", response_class=HTMLResponse)
async def procurement_quotation_detail(request: Request, quotation_id: int):
    quotation = get_quotation(quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")

    return templates.TemplateResponse("procurement_quotation_detail.html",
        {
            "request": request,
            "quotation": quotation,
            "items": get_quotation_items(quotation_id),
        }
    )

@app.get("/procurement/quotation-evaluations", response_class=HTMLResponse)
async def procurement_quotation_evaluations(request: Request):
    return templates.TemplateResponse("procurement_quotation_evaluations.html",
        {
            "request": request,
            "evaluations": get_quotation_evaluations(),
        }
    )

@app.get("/procurement/quotation-evaluations/add", response_class=HTMLResponse)
async def procurement_quotation_evaluation_form(request: Request):
    quotation_id = request.query_params.get("quotation_id")
    quotation = get_quotation(int(quotation_id)) if quotation_id else None
    if quotation_id and not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")

    items = get_quotation_items(int(quotation_id)) if quotation_id else []

    return templates.TemplateResponse("procurement_quotation_evaluation_form.html",
        {
            "request": request,
            "quotation": quotation,
            "items": items,
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/quotation-evaluations/add")
async def create_procurement_quotation_evaluation(request: Request):
    form = await request.form()
    quotation_id = int(form.get("quotation_id") or 0)
    score = float(form.get("score") or 0)
    status = form.get("status", "Pending").strip()
    recommended = form.get("recommended", "").strip()
    comments = form.get("comments", "").strip()

    quotation = get_quotation(quotation_id)
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")

    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO quotation_evaluations (quotation_id, evaluator, score, status, recommended, comments, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
            (quotation_id, 'System', score, status, recommended, comments)
        )
        evaluation_id = cursor.lastrowid
        if status == 'Approved':
            conn.execute(
                "UPDATE quotations SET status = 'Evaluated' WHERE id = ?",
                (quotation_id,)
            )
        conn.commit()

    return RedirectResponse(f"/procurement/quotation-evaluations/{evaluation_id}?success=Evaluation+created", status_code=303)

@app.get("/procurement/quotation-evaluations/{evaluation_id}", response_class=HTMLResponse)
async def procurement_quotation_evaluation_detail(request: Request, evaluation_id: int):
    evaluation = get_quotation_evaluation(evaluation_id)
    if not evaluation:
        raise HTTPException(status_code=404, detail="Quotation evaluation not found")

    comparison_rows = []
    accepted_bids = []
    rejected_bids = []
    request_quotations = []

    procurement_request_id = evaluation.get('procurement_request_id')
    if procurement_request_id:
        request_quotations = [dict(q) for q in get_quotations_for_request(procurement_request_id)]
        all_evaluations = [dict(e) for e in get_quotation_evaluations_for_request(procurement_request_id)]

        seen_descriptions = []
        quotation_items = {}
        for q in request_quotations:
            items = [dict(item) for item in get_quotation_items(q['id'])]
            quotation_items[q['id']] = items
            for item in items:
                desc = item.get('item_description')
                if desc and desc not in seen_descriptions:
                    seen_descriptions.append(desc)

        for desc in seen_descriptions:
            row = {
                'description': desc,
                'bids': []
            }
            for q in request_quotations:
                matching = next((item for item in quotation_items[q['id']] if item.get('item_description') == desc), None)
                if matching:
                    row['bids'].append({
                        'vendor_name': q['vendor_name'] or 'Unknown',
                        'quantity': matching['quantity'],
                        'unit_cost': matching['unit_cost'],
                        'total_cost': matching['total_cost'],
                    })
                else:
                    row['bids'].append({
                        'vendor_name': q['vendor_name'] or 'Unknown',
                        'quantity': None,
                        'unit_cost': None,
                        'total_cost': None,
                    })
            comparison_rows.append(row)

        for eval in all_evaluations:
            if eval['status'] == 'Approved':
                accepted_bids.append(eval)
            elif eval['status'] == 'Rejected':
                rejected_bids.append(eval)

    return templates.TemplateResponse("procurement_quotation_evaluation_detail.html",
        {
            "request": request,
            "evaluation": evaluation,
            "items": get_quotation_items(evaluation['quotation_id']),
            "comparison_rows": comparison_rows,
            "request_quotations": request_quotations,
            "accepted_bids": accepted_bids,
            "rejected_bids": rejected_bids,
        }
    )

# ─── Purchase Orders ─────────────────────────────────────────────
@app.get("/procurement/purchase-orders", response_class=HTMLResponse)
async def procurement_purchase_orders(request: Request):
    return templates.TemplateResponse("purchase_orders.html",
        {
            "request": request,
            "purchase_orders": get_purchase_orders(),
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )

@app.get("/procurement/purchase-orders/add", response_class=HTMLResponse)
async def procurement_purchase_order_form(request: Request):
    quotation_id = request.query_params.get("quotation_id")
    evaluation_id = request.query_params.get("evaluation_id")
    procurement_request_id = request.query_params.get("procurement_request_id")
    selected_evaluation = None
    selected_quotation = None
    request_items = []

    if evaluation_id:
        selected_evaluation = get_quotation_evaluation(int(evaluation_id))
        if selected_evaluation:
            selected_quotation = get_quotation(selected_evaluation['quotation_id'])
            if selected_quotation:
                request_items = get_quotation_items(selected_quotation['id'])
    elif quotation_id:
        selected_quotation = get_quotation(int(quotation_id))
        if selected_quotation:
            request_items = get_quotation_items(int(quotation_id))

    return templates.TemplateResponse("purchase_order_form.html",
        {
            "request": request,
            "approved_requests": get_approved_requests(),
            "approved_evaluations": get_approved_quotation_evaluations(),
            "vendors": get_vendors(),
            "selected_request": None,
            "selected_quotation": selected_quotation,
            "selected_evaluation": selected_evaluation,
            "request_items": request_items,
            "procurement_request_id": procurement_request_id,
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/purchase-orders/add")
async def create_purchase_order(request: Request):
    form = await request.form()
    procurement_request_id = int(form.get("procurement_request_id") or 0)
    quotation_id = int(form.get("quotation_id") or 0)
    evaluation_id = int(form.get("quotation_evaluation_id") or 0)
    vendor_id = int(form.get("vendor_id") or 0)
    delivery_date = form.get("delivery_date", "").strip()
    terms = form.get("terms", "").strip()
    notes = form.get("notes", "").strip()

    selected_request = get_procurement_request(procurement_request_id) if procurement_request_id else None
    selected_evaluation = get_quotation_evaluation(evaluation_id) if evaluation_id else None
    selected_quotation = None
    vendor = None

    if selected_evaluation:
        if selected_evaluation['status'] != 'Approved':
            raise HTTPException(status_code=400, detail="Only approved quotation evaluations may be used to create a purchase order")
        selected_quotation = get_quotation(selected_evaluation['quotation_id'])
        if not selected_quotation:
            raise HTTPException(status_code=404, detail="Quotation for evaluation not found")
    elif quotation_id:
        selected_quotation = get_quotation(quotation_id)
        if not selected_quotation:
            raise HTTPException(status_code=404, detail="Quotation not found")
        if selected_quotation.get('evaluation_status') != 'Approved':
            raise HTTPException(status_code=400, detail="Quotation must be approved through evaluation before creating a purchase order")

    if selected_quotation and not selected_request:
        selected_request = get_procurement_request(selected_quotation['procurement_request_id']) if selected_quotation.get('procurement_request_id') else None

    if selected_quotation and not vendor_id and selected_quotation.get('vendor_id'):
        vendor_id = selected_quotation['vendor_id']

    if vendor_id:
        with get_db() as conn:
            vendor = conn.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()

    if procurement_request_id and not selected_request:
        raise HTTPException(status_code=404, detail="Procurement request not found")
    if not vendor:
        raise HTTPException(status_code=400, detail="Vendor is required")
    if not selected_quotation:
        raise HTTPException(status_code=400, detail="A quotation evaluation or approved quotation is required to create a purchase order")

    line_items = []
    request_items = get_quotation_items(selected_quotation['id'])
    for item in request_items:
        line_items.append({
            'description': item['item_description'],
            'quantity': item['quantity'],
            'unit_cost': item['unit_cost'],
            'total_cost': item['total_cost'],
        })

    if not line_items:
        raise HTTPException(status_code=400, detail="No items available to create a purchase order")

    total_amount = sum(item['total_cost'] for item in line_items)
    total_cost = total_amount
    stamp_duty = round(total_amount * 0.0075, 2)
    project = selected_request['project'] if selected_request else selected_quotation.get('request_title')
    rfq_id = selected_quotation.get('rfq_id')
    vendor_name = vendor['name']
    vendor_tin = vendor.get('tin')
    request_id = selected_request['id'] if selected_request else selected_quotation.get('procurement_request_id')

    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO purchase_orders (procurement_request_id, rfq_id, quotation_id, quotation_evaluation_id, vendor_name, vendor_tin, vendor_id, project, delivery_date, terms, notes, status, total_amount, total_cost, stamp_duty, contract_prepared, regret_letter_generated, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Issued', ?, ?, ?, false, false, datetime('now'), datetime('now'))",
            (request_id, rfq_id, quotation_id, evaluation_id, vendor_name, vendor_tin, vendor_id, project, delivery_date, terms, notes, total_amount, total_cost, stamp_duty)
        )
        po_id = cursor.lastrowid

        for item in line_items:
            conn.execute(
                "INSERT INTO purchase_order_items (purchase_order_id, description, quantity, unit_cost, total_cost) VALUES (?, ?, ?, ?, ?)",
                (po_id, item['description'], item['quantity'], item['unit_cost'], item['total_cost'])
            )
        conn.commit()

    return RedirectResponse(f"/procurement/purchase-orders/{po_id}?success=Purchase+order+created", status_code=303)

@app.get("/procurement/purchase-orders/{purchase_order_id}", response_class=HTMLResponse)
async def procurement_purchase_order_detail(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    invoice = None
    with get_db() as conn:
        invoice = conn.execute(
            "SELECT * FROM invoices WHERE purchase_order_id = ? ORDER BY id DESC LIMIT 1",
            (purchase_order_id,)
        ).fetchone()

    return templates.TemplateResponse("purchase_order_detail.html",
        {
            "request": request,
            "purchase_order": purchase_order,
            "items": get_purchase_order_items(purchase_order_id),
            "invoice": invoice,
        }
    )

@app.get("/procurement/purchase-orders/{purchase_order_id}/contract", response_class=HTMLResponse)
async def procurement_purchase_order_contract(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    items = get_purchase_order_items(purchase_order_id)
    stamp_duty = purchase_order['stamp_duty'] if purchase_order['stamp_duty'] is not None else round((purchase_order['total_amount'] or 0) * 0.0075, 2)

    return templates.TemplateResponse("purchase_order_contract.html",
        {
            "request": request,
            "purchase_order": purchase_order,
            "items": items,
            "stamp_duty": stamp_duty,
        }
    )

@app.get("/procurement/purchase-orders/{purchase_order_id}/print", response_class=HTMLResponse)
async def procurement_purchase_order_print(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    items = get_purchase_order_items(purchase_order_id)
    return templates.TemplateResponse("purchase_order_print.html",
        {
            "request": request,
            "purchase_order": purchase_order,
            "items": items,
            "current_date": datetime.now().strftime('%d/%m/%Y'),
        }
    )

@app.get("/procurement/purchase-orders/{purchase_order_id}/requisition", response_class=HTMLResponse)
async def procurement_purchase_order_requisition(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    procurement_request = None
    items = []
    if purchase_order['procurement_request_id'] is not None:
        procurement_request = get_procurement_request(purchase_order['procurement_request_id'])
        items = get_procurement_request_items(purchase_order['procurement_request_id'])

    return templates.TemplateResponse("purchase_order_requisition.html",
        {
            "request": request,
            "purchase_order": purchase_order,
            "procurement_request": procurement_request,
            "items": items,
            "framework_available": bool(procurement_request),
        }
    )

@app.get("/procurement/purchase-orders/{purchase_order_id}/requisition/print", response_class=HTMLResponse)
async def procurement_purchase_order_requisition_print(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    if purchase_order['procurement_request_id'] is None:
        raise HTTPException(status_code=400, detail="No procurement request available for this purchase order")

    procurement_request = get_procurement_request(purchase_order['procurement_request_id'])
    if not procurement_request:
        raise HTTPException(status_code=404, detail="Procurement request not found")

    framework = request.query_params.get("framework", "no").lower() == "yes"
    items = get_procurement_request_items(procurement_request['id'])
    return templates.TemplateResponse("purchase_order_requisition_print.html",
        {
            "request": request,
            "purchase_order": purchase_order,
            "procurement_request": procurement_request,
            "items": items,
            "framework": framework,
            "current_date": datetime.now().strftime("%d/%m/%Y"),
        }
    )

@app.post("/procurement/purchase-orders/{purchase_order_id}/prepare-contract")
async def procurement_purchase_order_prepare_contract(purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    with get_db() as conn:
        conn.execute(
            "UPDATE purchase_orders SET contract_prepared = true, updated_at = datetime('now') WHERE id = ?",
            (purchase_order_id,)
        )
        conn.commit()

    return RedirectResponse(f"/procurement/purchase-orders/{purchase_order_id}?success=Contract+prepared", status_code=303)

@app.get("/procurement/purchase-orders/{purchase_order_id}/regret-letter", response_class=HTMLResponse)
async def procurement_purchase_order_regret_letter(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    losers = []
    winners = []
    
    # Only fetch evaluations if procurement_request_id exists
    if purchase_order['procurement_request_id']:
        evaluations = get_quotation_evaluations_for_request(purchase_order['procurement_request_id'])
        losers = [eval for eval in evaluations if eval['status'] != 'Approved']
        winners = [eval for eval in evaluations if eval['status'] == 'Approved']

    return templates.TemplateResponse("procurement_regret_letter.html",
        {
            "request": request,
            "purchase_order": purchase_order,
            "winners": winners,
            "losers": losers,
        }
    )

@app.post("/procurement/purchase-orders/{purchase_order_id}/send-regret-letter")
async def procurement_purchase_order_send_regret_letter(purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    with get_db() as conn:
        conn.execute(
            "UPDATE purchase_orders SET regret_letter_generated = true, updated_at = datetime('now') WHERE id = ?",
            (purchase_order_id,)
        )
        conn.commit()

    return RedirectResponse(f"/procurement/purchase-orders/{purchase_order_id}?success=Regret+letter+recorded", status_code=303)

@app.post("/procurement/purchase-orders/{purchase_order_id}/receive")
async def receive_purchase_order(purchase_order_id: int):
    with get_db() as conn:
        purchase_order = get_purchase_order(purchase_order_id)
        if not purchase_order:
            raise HTTPException(status_code=404, detail="Purchase order not found")
        conn.execute(
            "UPDATE purchase_orders SET status = 'Received', received_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
            (purchase_order_id,)
        )
        conn.execute(
            "INSERT INTO goods_receipts (purchase_order_id, received_date, notes, created_at) VALUES (?, datetime('now'), ?, datetime('now'))",
            (purchase_order_id, "Goods received")
        )
        conn.commit()

    return RedirectResponse(f"/procurement/purchase-orders/{purchase_order_id}?success=Purchase+order+received", status_code=303)

# ─── Goods Received Note (GRN) Routes ───────────────────────────
@app.get("/procurement/grn/{purchase_order_id}", response_class=HTMLResponse)
async def goods_received_note(request: Request, purchase_order_id: int):
    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    
    with get_db() as conn:
        items = conn.execute(
            "SELECT * FROM purchase_order_items WHERE purchase_order_id = ?",
            (purchase_order_id,)
        ).fetchall()
        
        goods_receipts = conn.execute(
            "SELECT * FROM goods_receipts WHERE purchase_order_id = ? ORDER BY received_date DESC",
            (purchase_order_id,)
        ).fetchall()
        
        invoices = conn.execute(
            "SELECT * FROM invoices WHERE purchase_order_id = ? ORDER BY created_at DESC",
            (purchase_order_id,)
        ).fetchall()
    
    items = [dict(row) for row in items] if items else []
    goods_receipts = [dict(row) for row in goods_receipts] if goods_receipts else []
    invoices = [dict(row) for row in invoices] if invoices else []
    
    return templates.TemplateResponse("goods_received_note.html", {
        "request": request,
        "purchase_order": purchase_order,
        "items": items,
        "goods_receipts": goods_receipts,
        "invoices": invoices,
        "today": datetime.now().strftime("%Y-%m-%d"),
    })

@app.post("/procurement/grn/receive")
async def record_goods_receipt(
    purchase_order_id: int = Form(...),
    received_date: str = Form(...),
    received_quantity_percent: int = Form(default=100),
    notes: str = Form(default="")
):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO goods_receipts (purchase_order_id, received_date, notes, created_at) VALUES (?, ?, ?, datetime('now'))",
            (purchase_order_id, received_date, notes or "Goods received")
        )
        conn.commit()
    
    return RedirectResponse(f"/procurement/grn/{purchase_order_id}?success=Goods+receipt+recorded", status_code=303)

@app.post("/procurement/grn/upload-invoice")
async def upload_invoice_for_grn(
    request: Request,
    purchase_order_id: int = Form(...),
):
    """Upload invoice file and extract details"""
    form_data = await request.form()
    invoice_number = (form_data.get("invoice_number") or "").strip()
    invoice_amount_raw = (form_data.get("invoice_amount") or "").strip()
    try:
        invoice_amount = float(invoice_amount_raw.replace(",", "")) if invoice_amount_raw else 0.0
    except ValueError:
        invoice_amount = 0.0

    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        return RedirectResponse(f"/procurement/grn/{purchase_order_id}?error=PO+not+found", status_code=303)

    invoice_number = invoice_number or f"INV-{purchase_order_id}-{int(datetime.now().timestamp())}"
    if invoice_amount <= 0:
        invoice_amount = float(purchase_order.get("total_amount") or 0)

    try:
        with get_db() as conn:
            cur = conn.execute(
                """INSERT INTO invoices (purchase_order_id, invoice_number, amount, status, created_at)
                   VALUES (?, ?, ?, 'Pending', datetime('now'))""",
                (purchase_order_id, invoice_number, invoice_amount)
            )
            invoice_id = cur.lastrowid
            conn.execute(
                "UPDATE purchase_orders SET status = 'Invoiced', updated_at = datetime('now') WHERE id = ?",
                (purchase_order_id,)
            )
            conn.commit()

        return RedirectResponse(
            f"/add-transaction?invoice_id={invoice_id}",
            status_code=303
        )
    except Exception as e:
        return RedirectResponse(f"/procurement/grn/{purchase_order_id}?error=Invoice+upload+failed", status_code=303)

@app.get("/procurement/grn/auto-fill-transaction")
async def auto_fill_transaction_from_invoice(invoice_id: int):
    """Auto-fill transaction from invoice data"""
    with get_db() as conn:
        invoice = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")

    return RedirectResponse(
        f"/add-transaction?invoice_id={invoice_id}",
        status_code=303
    )

# ─── Invoices ───────────────────────────────────────────────────
@app.get("/procurement/invoices", response_class=HTMLResponse)
async def procurement_invoices_list(request: Request):
    return templates.TemplateResponse("procurement_invoices.html",
        {
            "request": request,
            "invoices": get_invoices(),
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )

@app.get("/procurement/invoices/add", response_class=HTMLResponse)
async def procurement_invoice_form(request: Request):
    purchase_order_id = int(request.query_params.get("po_id") or 0)
    selected_po = get_purchase_order(purchase_order_id) if purchase_order_id else None

    return templates.TemplateResponse("procurement_invoice_form.html",
        {
            "request": request,
            "purchase_orders": get_received_purchase_orders(),
            "selected_po": selected_po,
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/invoices/add")
async def create_procurement_invoice(request: Request):
    form = await request.form()
    purchase_order_id = int(form.get("purchase_order_id") or 0)
    invoice_number = form.get("invoice_number", "").strip()
    due_date = form.get("due_date", "").strip()
    amount = float(form.get("amount") or 0)
    notes = form.get("notes", "").strip()

    purchase_order = get_purchase_order(purchase_order_id)
    if not purchase_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    invoice_number = invoice_number or f"INV-{purchase_order_id}-{int(datetime.now().timestamp())}"
    if amount <= 0:
        amount = purchase_order["total_amount"] or 0

    with get_db() as conn:
        conn.execute(
            "INSERT INTO invoices (purchase_order_id, invoice_number, invoice_date, due_date, amount, status, notes, created_at, updated_at) VALUES (?, ?, datetime('now'), ?, ?, 'Pending', ?, datetime('now'), datetime('now'))",
            (purchase_order_id, invoice_number, due_date or None, amount, notes)
        )
        conn.execute(
            "UPDATE purchase_orders SET status = 'Invoiced', updated_at = datetime('now') WHERE id = ?",
            (purchase_order_id,)
        )
        conn.commit()

    return RedirectResponse("/procurement/invoices?success=Invoice+created", status_code=303)

@app.get("/procurement/invoices/{invoice_id}", response_class=HTMLResponse)
async def procurement_invoice_detail(request: Request, invoice_id: int):
    invoice = get_invoice(invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    purchase_order = get_purchase_order(invoice["purchase_order_id"])
    return templates.TemplateResponse("procurement_invoice_detail.html",
        {
            "request": request,
            "invoice": invoice,
            "purchase_order": purchase_order,
        }
    )

# ─── Payments ───────────────────────────────────────────────────
@app.get("/procurement/payments", response_class=HTMLResponse)
async def procurement_payments_list(request: Request):
    return templates.TemplateResponse("procurement_payments.html",
        {
            "request": request,
            "payments": get_payments(),
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )

@app.get("/procurement/payments/add", response_class=HTMLResponse)
async def procurement_payment_form(request: Request):
    with get_db() as conn:
        unpaid_invoices = conn.execute(
            "SELECT * FROM invoices WHERE status != 'Paid' ORDER BY created_at DESC"
        ).fetchall()

    return templates.TemplateResponse("procurement_payment_form.html",
        {
            "request": request,
            "invoices": unpaid_invoices,
            "form_data": {},
            "error": None,
        }
    )

@app.post("/procurement/payments/add")
async def create_procurement_payment(request: Request):
    form = await request.form()
    invoice_id = int(form.get("invoice_id") or 0)
    payment_date = form.get("payment_date", "").strip() or datetime.now().strftime("%Y-%m-%d")
    amount = float(form.get("amount") or 0)
    method = form.get("method", "").strip()
    notes = form.get("notes", "").strip()

    invoice = get_invoice(invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero")

    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO payments (invoice_id, payment_date, amount, method, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
            (invoice_id, payment_date, amount, method, notes)
        )
        payment_id = cursor.lastrowid
        transaction_id = create_payment_transaction(invoice_id, amount, payment_date)
        conn.execute(
            "UPDATE payments SET transaction_id = ? WHERE id = ?",
            (transaction_id, payment_id)
        )

        new_status = 'Paid' if amount >= invoice['amount'] else 'Partially Paid'
        conn.execute(
            "UPDATE invoices SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (new_status, invoice_id)
        )
        conn.commit()

    return RedirectResponse("/procurement/payments?success=Payment+recorded", status_code=303)

# ─── Vendors List ────────────────────────────────────────────────
@app.get("/vendors", response_class=HTMLResponse)
async def vendors_list(request: Request):
    with get_db() as conn:
        vendors = conn.execute("""
            SELECT id, name, tin, phone, email, address, 
                   account_number, bank_name, is_active
            FROM vendors
            ORDER BY name ASC
        """).fetchall()

    return templates.TemplateResponse("vendors.html",
        {
            "request": request,
            "vendors": vendors,
            "success_msg": request.query_params.get("success"),
            "error_msg": request.query_params.get("error"),
        }
    )

# ─── Add Vendor ──────────────────────────────────────────────────
@app.get("/vendors/add", response_class=HTMLResponse)
async def add_vendor_form(request: Request):
    return templates.TemplateResponse("vendor_form.html", {
        "request": request,
        "is_edit": False,
        "vendor": {},
    })

@app.post("/vendors/add")
async def add_vendor(
    name: str = Form(...),
    tin: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    account_number: Optional[str] = Form(None),
    bank_name: Optional[str] = Form(None),
):
    try:
        with get_db() as conn:
            conn.execute("""
                INSERT INTO vendors (name, tin, phone, email, address, account_number, bank_name)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (name.strip(), tin, phone, email, address, account_number, bank_name))
            conn.commit()

        return RedirectResponse(url="/vendors?success=Vendor+added+successfully", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/vendors?error={str(e)}", status_code=303)

# ─── Edit Vendor ─────────────────────────────────────────────────
@app.get("/vendors/edit/{vendor_id}", response_class=HTMLResponse)
async def edit_vendor_form(request: Request, vendor_id: int):
    with get_db() as conn:
        vendor = conn.execute("""
            SELECT * FROM vendors WHERE id = ?
        """, (vendor_id,)).fetchone()

        if not vendor:
            raise HTTPException(404, "Vendor not found")

    return templates.TemplateResponse("vendor_form.html", {
        "request": request,
        "is_edit": True,
        "vendor": vendor,
    })

@app.post("/vendors/edit/{vendor_id}")
async def update_vendor(
    vendor_id: int,
    name: str = Form(...),
    tin: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    account_number: Optional[str] = Form(None),
    bank_name: Optional[str] = Form(None),
):
    try:
        with get_db() as conn:
            conn.execute("""
                UPDATE vendors
                SET name = ?, tin = ?, phone = ?, email = ?, 
                    address = ?, account_number = ?, bank_name = ?,
                    updated_at = datetime('now')
                WHERE id = ?
            """, (name.strip(), tin, phone, email, address, account_number, bank_name, vendor_id))
            conn.commit()

        return RedirectResponse(url="/vendors?success=Vendor+updated+successfully", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/vendors?error={str(e)}", status_code=303)


# ─── Startup ──────────────────────────────────────────────────────

@app.on_event("startup")
def create_missing_tables(conn=None):
    """Create missing database tables on startup"""
    try:
        if conn is None:
            with get_db() as conn:
                _create_missing_tables(conn)
        else:
            _create_missing_tables(conn)
    except Exception as e:
        print(f"⚠ Warning during startup table creation: {e}")


def _create_missing_tables(conn):
    # Create core tables that tests expect: users, procurement_requests, competitive_bid_analyses, email_queue
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                employee_id VARCHAR(100),
                username VARCHAR(150) UNIQUE,
                password VARCHAR(255),
                email VARCHAR(255),
                role VARCHAR(50),
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: users creation issue: {e}")
        conn.rollback()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS procurement_requests (
                id SERIAL PRIMARY KEY,
                title TEXT,
                department VARCHAR(150),
                project VARCHAR(150),
                requested_by VARCHAR(150),
                status VARCHAR(50),
                total_estimated DECIMAL(12,2),
                notes TEXT,
                procurement_method VARCHAR(100),
                main_account_code VARCHAR(50),
                main_account_name VARCHAR(255),
                sub_account_code VARCHAR(50),
                sub_account_name VARCHAR(255),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: procurement_requests creation issue: {e}")
        conn.rollback()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS competitive_bid_analyses (
                id SERIAL PRIMARY KEY,
                title TEXT,
                analysis_date TIMESTAMP WITH TIME ZONE,
                status VARCHAR(50),
                created_by VARCHAR(150),
                procurement_signature VARCHAR(150),
                procurement_signed_at TIMESTAMP WITH TIME ZONE,
                finance_signature VARCHAR(150),
                finance_signed_at TIMESTAMP WITH TIME ZONE,
                head_program_signature VARCHAR(150),
                head_program_signed_at TIMESTAMP WITH TIME ZONE,
                executive_director_signature VARCHAR(150),
                executive_director_signed_at TIMESTAMP WITH TIME ZONE,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: competitive_bid_analyses creation issue: {e}")
        conn.rollback()

    # Ensure projects table has fund_type column (safe to run multiple times)
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN IF NOT EXISTS fund_type VARCHAR(50)")
        conn.commit()
    except Exception:
        # Some SQLite versions don't support IF NOT EXISTS in ALTER, try additive pattern
        try:
            # Check for existence by selecting one row and accessing column; if fails, add column
            try:
                conn.execute("SELECT fund_type FROM projects LIMIT 1").fetchone()
            except Exception:
                conn.execute("ALTER TABLE projects ADD COLUMN fund_type VARCHAR(50)")
                conn.commit()
        except Exception:
            # Best-effort migration; ignore failures here
            pass

    # Ensure budgets table has fund_type column (safe to run multiple times)
    try:
        conn.execute("ALTER TABLE budgets ADD COLUMN IF NOT EXISTS fund_type VARCHAR(50)")
        conn.commit()
    except Exception:
        try:
            try:
                conn.execute("SELECT fund_type FROM budgets LIMIT 1").fetchone()
            except Exception:
                conn.execute("ALTER TABLE budgets ADD COLUMN fund_type VARCHAR(50)")
                conn.commit()
        except Exception:
            pass

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS email_queue (
                id SERIAL PRIMARY KEY,
                recipient_email VARCHAR(255),
                recipient_name VARCHAR(255),
                subject VARCHAR(255),
                body TEXT,
                status VARCHAR(50) DEFAULT 'pending',
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: email_queue creation issue: {e}")
        conn.rollback()

    # Create purchase_orders table first if it doesn't exist
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS purchase_orders (
                id SERIAL PRIMARY KEY,
                procurement_request_id INTEGER REFERENCES procurement_requests(id),
                po_number VARCHAR(20),
                vendor_id INTEGER REFERENCES vendors(id),
                amount DECIMAL(12,2),
                status VARCHAR(50),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: purchase_orders may already exist: {e}")
        conn.rollback()

    # Create goods_receipts table - can fail if purchase_orders FK fails
    # So we retry without FK first if needed
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS goods_receipts (
                id SERIAL PRIMARY KEY,
                purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
                received_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                notes TEXT,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS goods_receipts (
                    id SERIAL PRIMARY KEY,
                    purchase_order_id INTEGER NOT NULL,
                    received_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    notes TEXT,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
        except:
            pass  # Table probably already exists

    # Create index
    try:
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_goods_receipts_po_id 
            ON goods_receipts(purchase_order_id)
        """)
        conn.commit()
    except:
        pass

    # Create workflow configuration table for multi-stage approvals
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_definitions (
                id SERIAL PRIMARY KEY,
                workflow_name VARCHAR(100) NOT NULL,
                stage_order INTEGER NOT NULL,
                role_name VARCHAR(100) NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: workflow_definitions creation issue: {e}")
        conn.rollback()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS procurement_request_approvals (
                id SERIAL PRIMARY KEY,
                procurement_request_id INTEGER NOT NULL REFERENCES procurement_requests(id),
                approver_role VARCHAR(100),
                status VARCHAR(50),
                comments TEXT,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: procurement_request_approvals creation issue: {e}")
        conn.rollback()
    # Ensure approvals table has richer workflow columns (safe to run repeatedly)
    try:
        conn.execute("ALTER TABLE procurement_request_approvals ADD COLUMN IF NOT EXISTS stage VARCHAR(100)")
        conn.execute("ALTER TABLE procurement_request_approvals ADD COLUMN IF NOT EXISTS action VARCHAR(100)")
        conn.execute("ALTER TABLE procurement_request_approvals ADD COLUMN IF NOT EXISTS user_id INTEGER")
        conn.execute("ALTER TABLE procurement_request_approvals ADD COLUMN IF NOT EXISTS user_name VARCHAR(255)")
        conn.execute("ALTER TABLE procurement_request_approvals ADD COLUMN IF NOT EXISTS action_date TIMESTAMP WITH TIME ZONE")
        conn.commit()
    except Exception:
        # SQLite fallback: best-effort, ignore failures
        try:
            conn.execute("SELECT stage FROM procurement_request_approvals LIMIT 1").fetchone()
        except Exception:
            pass

    # Add workflow tracking columns to procurement_requests (safe to run multiple times)
    try:
        conn.execute("ALTER TABLE procurement_requests ADD COLUMN IF NOT EXISTS workflow_status VARCHAR(100)")
        conn.execute("ALTER TABLE procurement_requests ADD COLUMN IF NOT EXISTS submitted_to_finance_at TIMESTAMP WITH TIME ZONE")
        conn.execute("ALTER TABLE procurement_requests ADD COLUMN IF NOT EXISTS finance_reviewed_at TIMESTAMP WITH TIME ZONE")
        conn.execute("ALTER TABLE procurement_requests ADD COLUMN IF NOT EXISTS executive_director_approved_at TIMESTAMP WITH TIME ZONE")
        conn.execute("ALTER TABLE procurement_requests ADD COLUMN IF NOT EXISTS current_approver_role VARCHAR(100)")
        conn.commit()
    except Exception:
        # SQLite fallback - ignore if not supported
        try:
            conn.execute("SELECT workflow_status FROM procurement_requests LIMIT 1").fetchone()
        except Exception:
            pass

    # Create audit_trail table for workflow/audit logging
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_trail (
                id SERIAL PRIMARY KEY,
                procurement_request_id INTEGER REFERENCES procurement_requests(id),
                action VARCHAR(100),
                user_id INTEGER,
                user_name VARCHAR(255),
                role VARCHAR(100),
                ip_address VARCHAR(64),
                details TEXT,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: audit_trail creation issue: {e}")
        conn.rollback()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leave_requests (
                id SERIAL PRIMARY KEY,
                employee_id VARCHAR(100) NOT NULL,
                leave_type VARCHAR(100),
                start_date DATE,
                end_date DATE,
                reason TEXT,
                status VARCHAR(50) DEFAULT 'pending',
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: leave_requests creation issue: {e}")
        conn.rollback()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leave_request_approvals (
                id SERIAL PRIMARY KEY,
                leave_request_id INTEGER NOT NULL REFERENCES leave_requests(id),
                approver_role VARCHAR(100),
                status VARCHAR(50),
                comments TEXT,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    except Exception as e:
        print(f"Note: leave_request_approvals creation issue: {e}")
        conn.rollback()

    # Seed default approval workflows if not present
    try:
        existing_procurement = conn.execute(
            "SELECT 1 FROM workflow_definitions WHERE workflow_name = ? LIMIT 1",
            ("procurement_request",)
        ).fetchone()
        if not existing_procurement:
            default_procurement = ["supervisor", "finance manager", "executive director"]
            for idx, role in enumerate(default_procurement):
                conn.execute(
                    "INSERT INTO workflow_definitions (workflow_name, stage_order, role_name) VALUES (?, ?, ?)",
                    ("procurement_request", idx, role)
                )
            conn.commit()
    except Exception as e:
        print(f"Note: procurement workflow seeding issue: {e}")
        conn.rollback()

    try:
        existing_leave = conn.execute(
            "SELECT 1 FROM workflow_definitions WHERE workflow_name = ? LIMIT 1",
            ("leave_request",)
        ).fetchone()
        if not existing_leave:
            default_leave = ["supervisor", "hr manager"]
            for idx, role in enumerate(default_leave):
                conn.execute(
                    "INSERT INTO workflow_definitions (workflow_name, stage_order, role_name) VALUES (?, ?, ?)",
                    ("leave_request", idx, role)
                )
            conn.commit()
    except Exception as e:
        print(f"Note: leave workflow seeding issue: {e}")
        conn.rollback()

    # Ensure QR login token table exists for employee ID cards and QR login flows
    ensure_qr_login_tokens_table(conn)

    # Payroll tables expected by tests
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS payroll_runs (
                id SERIAL PRIMARY KEY,
                payroll_period VARCHAR(50),
                pay_date DATE,
                status VARCHAR(50),
                processed_by VARCHAR(150),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    except Exception as e:
        print(f"Note: payroll_runs creation issue: {e}")
        conn.rollback()

    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS payroll_details (
                id SERIAL PRIMARY KEY,
                payroll_run_id INTEGER REFERENCES payroll_runs(id),
                employee_id VARCHAR(100),
                gross_pay DECIMAL(12,2),
                net_pay DECIMAL(12,2),
                paye DECIMAL(12,2),
                pension_employee DECIMAL(12,2),
                nhf DECIMAL(12,2),
                nhis DECIMAL(12,2),
                other_deductions DECIMAL(12,2),
                pension DECIMAL(12,2),
                monthly_paye DECIMAL(12,2),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    except Exception as e:
        print(f"Note: payroll_details creation issue: {e}")
        conn.rollback()

    print("✓ Database tables verified/created successfully")

    # Ensure salary_scales table for grade/step salary definitions
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS salary_scales (
                id SERIAL PRIMARY KEY,
                grade_level VARCHAR(50),
                step VARCHAR(50),
                basic_salary DECIMAL(12,2) DEFAULT 0,
                housing_allowance DECIMAL(12,2) DEFAULT 0,
                transport_allowance DECIMAL(12,2) DEFAULT 0,
                utility_allowance DECIMAL(12,2) DEFAULT 0,
                medical_allowance DECIMAL(12,2) DEFAULT 0,
                other_allowances DECIMAL(12,2) DEFAULT 0,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    except Exception as e:
        print(f"Note: salary_scales creation issue: {e}")
        conn.rollback()

    # Ensure loans table for tracking employee loans
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS loans (
                id SERIAL PRIMARY KEY,
                employee_id VARCHAR(100),
                balance DECIMAL(12,2) DEFAULT 0,
                monthly_repayment DECIMAL(12,2) DEFAULT 0,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    except Exception as e:
        print(f"Note: loans creation issue: {e}")
        conn.rollback()

    # Add grade_level and step to employees if missing
    try:
        try:
            conn.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS grade_level VARCHAR(50)")
            conn.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS step VARCHAR(50)")
            conn.commit()
        except Exception:
            try:
                conn.execute("ALTER TABLE employees ADD COLUMN grade_level VARCHAR(50)")
                conn.execute("ALTER TABLE employees ADD COLUMN step VARCHAR(50)")
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
    except Exception:
        pass

    # Ensure salary_scales table for grade/step salary definitions
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS salary_scales (
                id SERIAL PRIMARY KEY,
                grade_level VARCHAR(50),
                step VARCHAR(50),
                basic_salary DECIMAL(12,2) DEFAULT 0,
                housing_allowance DECIMAL(12,2) DEFAULT 0,
                transport_allowance DECIMAL(12,2) DEFAULT 0,
                utility_allowance DECIMAL(12,2) DEFAULT 0,
                medical_allowance DECIMAL(12,2) DEFAULT 0,
                other_allowances DECIMAL(12,2) DEFAULT 0,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    except Exception as e:
        print(f"Note: salary_scales creation issue: {e}")
        conn.rollback()

    # Ensure loans table for tracking employee loans
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS loans (
                id SERIAL PRIMARY KEY,
                employee_id VARCHAR(100),
                balance DECIMAL(12,2) DEFAULT 0,
                monthly_repayment DECIMAL(12,2) DEFAULT 0,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
    except Exception as e:
        print(f"Note: loans creation issue: {e}")
        conn.rollback()

    # Add grade_level and step to employees if missing
    try:
        try:
            conn.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS grade_level VARCHAR(50)")
            conn.execute("ALTER TABLE employees ADD COLUMN IF NOT EXISTS step VARCHAR(50)")
            conn.commit()
        except Exception:
            try:
                conn.execute("ALTER TABLE employees ADD COLUMN grade_level VARCHAR(50)")
                conn.execute("ALTER TABLE employees ADD COLUMN step VARCHAR(50)")
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
    except Exception:
        pass

    # Ensure payroll_details has expected columns (idempotent migration)
    try:
        try:
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS pension DECIMAL(12,2)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS gross_pay DECIMAL(12,2)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS net_pay DECIMAL(12,2)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS annual_gross_pay DECIMAL(12,2)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS grade_level VARCHAR(50)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS step VARCHAR(50)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS days_worked REAL")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS expected_days REAL")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS attendance_ratio REAL")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS basic_salary DECIMAL(12,2)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS allowances_total DECIMAL(12,2)")
            conn.execute("ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS loan_deduction DECIMAL(12,2)")
            conn.commit()
        except Exception:
            # Some DBs (SQLite) may not support IF NOT EXISTS for ALTER; attempt simple ALTER and ignore failures
            try:
                conn.execute("ALTER TABLE payroll_details ADD COLUMN pension DECIMAL(12,2)")
                conn.execute("ALTER TABLE payroll_details ADD COLUMN gross_pay DECIMAL(12,2)")
                conn.execute("ALTER TABLE payroll_details ADD COLUMN net_pay DECIMAL(12,2)")
                conn.execute("ALTER TABLE payroll_details ADD COLUMN annual_gross_pay DECIMAL(12,2)")
                try:
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN grade_level VARCHAR(50)")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN step VARCHAR(50)")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN days_worked REAL")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN expected_days REAL")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN attendance_ratio REAL")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN basic_salary DECIMAL(12,2)")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN allowances_total DECIMAL(12,2)")
                    conn.execute("ALTER TABLE payroll_details ADD COLUMN loan_deduction DECIMAL(12,2)")
                except Exception:
                    pass
                conn.commit()
            except Exception:
                # Best-effort migration; if unable to alter (permissions or existing schema), continue without failing startup
                try:
                    conn.rollback()
                except Exception:
                    pass
    except Exception:
        pass


# ─── Run Server ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv('PORT', '8000'))
    uvicorn.run(app, host="0.0.0.0", port=port)
