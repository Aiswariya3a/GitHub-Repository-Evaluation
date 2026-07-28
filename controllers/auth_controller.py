from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required, login_user, logout_user

from .common import services

auth_controller = Blueprint("auth", __name__, url_prefix="/auth")


@auth_controller.get("/login")
def login_page():
    return render_template("login.html")


@auth_controller.post("/api/auth/login")
def login_api():
    body = request.get_json(silent=True) or {}
    email = body.get("email", "")
    password = body.get("password", "")
    if not email or not password:
        return jsonify(error="Email and password are required."), 400
    user = services().auth.authenticate(email, password)
    if user is None:
        return jsonify(error="Invalid email or password."), 401
    login_user(user, remember=False)
    return jsonify(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        force_password_change=user.force_password_change,
    )


@auth_controller.post("/api/auth/logout")
@login_required
def logout_api():
    logout_user()
    return jsonify(ok=True)


@auth_controller.get("/api/auth/me")
@login_required
def me_api():
    return jsonify(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
        department=current_user.department,
        role=current_user.role,
        force_password_change=current_user.force_password_change,
    )


@auth_controller.post("/api/auth/change-password")
@login_required
def change_password_api():
    body = request.get_json(silent=True) or {}
    current_password = body.get("current_password", "")
    new_password = body.get("new_password", "")
    if not current_password or not new_password:
        return jsonify(error="current_password and new_password are required."), 400
    success, msg = services().auth.change_password(
        current_user.id, current_password, new_password,
    )
    if not success:
        return jsonify(error=msg), 400
    return jsonify(ok=True, message=msg)


class AuthController:
    blueprint = auth_controller
