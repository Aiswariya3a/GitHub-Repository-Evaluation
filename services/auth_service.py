import logging
import os
import re
import secrets

from flask_login import LoginManager, UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from repositories import UserRepository

logger = logging.getLogger(__name__)


class User(UserMixin):
    """Flask-Login User model wrapping a users table row."""

    def __init__(self, row):
        self.id = str(row["id"])
        self.email = row.get("email", "")
        self.display_name = row.get("display_name", "")
        self.department = row.get("department", "")
        self.role = row.get("role_name", "")
        self._is_active = bool(row.get("is_active", True))
        self.force_password_change = row.get("force_password_change", False)

    @property
    def is_active(self):
        # UserMixin defines is_active as a read-only property, so it can't be
        # assigned in __init__; override it to reflect the users.is_active column.
        return self._is_active

    def get_id(self):
        return self.id

    def is_admin(self):
        return self.role == "admin"


class AuthService:
    """Authentication service with Flask-Login integration, bootstrap admin, and password management."""

    def __init__(self, repository=None, login_manager=None):
        self.repository = repository or UserRepository()
        self._login_manager = login_manager

    # ── App Initialization ────────────────────────────────────────────

    def init_app(self, app):
        """Create and configure LoginManager, register user_loader, bootstrap admin."""
        login_manager = LoginManager()
        login_manager.init_app(app)
        login_manager.login_view = "auth.login_page"
        login_manager.login_message_category = "info"

        @login_manager.user_loader
        def load_user(user_id):
            row = self.repository.get_by_id_with_role(user_id)
            if row is None:
                return None
            if not row.get("is_active", True):
                return None
            return User(row)

        self._login_manager = login_manager
        self.bootstrap_admin(app)

    # ── Bootstrap Admin ───────────────────────────────────────────────

    def bootstrap_admin(self, app):
        """Create admin account from ADMIN_EMAIL / ADMIN_PASSWORD env vars on first startup.

        Also backfills existing HITL records with the admin's user ID.
        """
        admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
        admin_password = os.getenv("ADMIN_PASSWORD", "")

        if not admin_email or not admin_password:
            logger.warning("ADMIN_EMAIL or ADMIN_PASSWORD not set — skipping bootstrap admin creation")
            return

        valid, msg = self._validate_password_complexity(admin_password)
        if not valid:
            logger.error("ADMIN_PASSWORD does not meet complexity requirements: %s", msg)
            return

        with app.app_context():
            if self.repository.count_users() > 0:
                logger.info("Users already exist — skipping bootstrap admin")
                return

            role_row = self.repository.get_role_by_name("admin")
            if role_row is None:
                logger.error("admin role not found in database — run migration_004_auth.sql first")
                return

            password_hash = generate_password_hash(admin_password, method="pbkdf2:sha256")
            user = self.repository.create(
                email=admin_email,
                password_hash=password_hash,
                display_name="Administrator",
                department="",
                role_id=role_row["id"],
                is_active=True,
                force_password_change=False,
            )
            admin_id = user["id"]
            logger.info("Bootstrap admin created: %s (%s)", admin_email, admin_id)

            # Backfill existing HITL records
            try:
                session_count = self.repository.backfill_session_ownership(admin_id).rowcount
                hitl_counts = self.repository.backfill_hitl_performed_by(admin_id)
                logger.info(
                    "Backfill complete: %d sessions, %d audit_log, %d score_overrides, %d review_queue",
                    session_count,
                    hitl_counts.get("audit_log", 0),
                    hitl_counts.get("score_overrides", 0),
                    hitl_counts.get("review_queue", 0),
                )
            except Exception as exc:
                logger.warning("Backfill failed (non-fatal): %s", exc)

    # ── Authentication ────────────────────────────────────────────────

    def authenticate(self, email, password):
        """Validate credentials and return a User object or None."""
        email = email.strip().lower()
        row = self.repository.get_by_email(email)
        if row is None:
            return None
        if not row.get("is_active", True):
            return None
        if not check_password_hash(row["password_hash"], password):
            return None
        # Re-fetch with role for the User object
        row_with_role = self.repository.get_by_id_with_role(row["id"])
        return User(row_with_role)

    # ── Password Management ───────────────────────────────────────────

    def change_password(self, user_id, current_password, new_password):
        """Change password after verifying current password. Returns (success, message)."""
        row = self.repository.get_by_id(user_id)
        if row is None:
            return False, "User not found."
        if not check_password_hash(row["password_hash"], current_password):
            return False, "Current password is incorrect."
        valid, msg = self._validate_password_complexity(new_password)
        if not valid:
            return False, msg
        new_hash = generate_password_hash(new_password, method="pbkdf2:sha256")
        self.repository.set_password(user_id, new_hash)
        self.repository.clear_password_change_flag(user_id)
        return True, "Password changed successfully."

    # ── Admin User Management ─────────────────────────────────────────

    def admin_create_instructor(self, admin_user, email, display_name, department):
        """Admin-only: create a new instructor account with a temporary password.
        Returns (True, temp_password) or (False, error_msg).
        """
        if not admin_user.is_admin():
            return False, "Admin access required."
        email = email.strip().lower()
        if not email or "@" not in email or "." not in email:
            return False, "Invalid email address."
        if not display_name.strip():
            return False, "Display name is required."
        # Check for existing user
        existing = self.repository.get_by_email(email)
        if existing is not None:
            return False, "A user with this email already exists."
        temp_password = secrets.token_urlsafe(12)
        password_hash = generate_password_hash(temp_password, method="pbkdf2:sha256")
        try:
            self.repository.create_instructor(email, password_hash, display_name.strip(), department.strip())
            return True, temp_password
        except RuntimeError as exc:
            return False, str(exc)

    def admin_list_users(self, admin_user):
        """Admin-only: list all users with role info."""
        if not admin_user.is_admin():
            return []
        return self.repository.list_users()

    def admin_toggle_active(self, admin_user, target_user_id):
        """Admin-only: toggle is_active for a user.
        Returns (True, new_status_message) or (False, error_msg).
        """
        if not admin_user.is_admin():
            return False, "Admin access required."
        target = self.repository.get_by_id_with_role(target_user_id)
        if target is None:
            return False, "User not found."
        if target["role_name"] == "admin":
            return False, "The admin account cannot be disabled."
        new_status = not target["is_active"]
        self.repository.set_active(target_user_id, new_status)
        status_label = "enabled" if new_status else "disabled"
        return True, f"User {status_label} successfully."

    def admin_reset_password(self, admin_user, target_user_id):
        """Admin-only: generate a temporary password and force change on next login.
        Returns (True, temp_password) or (False, error_msg).
        """
        if not admin_user.is_admin():
            return False, "Admin access required."
        temp_password = secrets.token_urlsafe(12)
        new_hash = generate_password_hash(temp_password, method="pbkdf2:sha256")
        self.repository.set_password(target_user_id, new_hash)
        # Force password change on next login
        self.repository.set_active(target_user_id, True)
        # Use raw SQL to set force_password_change — repository.set_active doesn't touch that flag
        from database import connect
        with connect() as db:
            db.execute(
                "UPDATE users SET force_password_change=TRUE, updated_at=now() WHERE id=%s",
                (target_user_id,),
            )
        return True, temp_password

    def admin_set_active(self, admin_user, target_user_id, is_active):
        """Admin-only: enable or disable a user account."""
        if not admin_user.is_admin():
            return False, "Admin access required."
        self.repository.set_active(target_user_id, is_active)
        return True, "User status updated."

    # ── User Listing ──────────────────────────────────────────────────

    def list_users(self):
        return self.repository.list_users()

    def user_loader(self, user_id):
        """Direct user loader for template access."""
        row = self.repository.get_by_id_with_role(user_id)
        if row is None:
            return None
        if not row.get("is_active", True):
            return None
        return User(row)

    # ── Password Validation ───────────────────────────────────────────

    @staticmethod
    def _validate_password_complexity(password):
        """Validate password meets complexity requirements.
        Returns (True, "") or (False, error_message).
        """
        if len(password) < 8:
            return False, "Password must be at least 8 characters long."
        if not re.search(r"[A-Z]", password):
            return False, "Password must contain at least one uppercase letter."
        if not re.search(r"[a-z]", password):
            return False, "Password must contain at least one lowercase letter."
        if not re.search(r"\d", password):
            return False, "Password must contain at least one digit."
        return True, ""
