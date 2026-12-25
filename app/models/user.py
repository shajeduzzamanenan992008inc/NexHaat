from datetime import UTC, datetime

from flask_login import UserMixin
from sqlalchemy.orm import validates
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db

VALID_USER_ROLES = {"customer", "seller", "rider", "admin", "super_admin", "support"}


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="customer", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    preferred_locale = db.Column(db.String(12), nullable=True)
    auth_version = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    password_reset_hash = db.Column(db.String(64), nullable=True)
    password_reset_expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    password_reset_sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    password_reset_attempts = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    __table_args__ = (
        db.CheckConstraint(
            "role IN ('customer', 'seller', 'rider', 'admin', 'super_admin', 'support')",
            name="ck_user_role_valid",
        ),
        db.CheckConstraint("auth_version >= 0", name="ck_user_auth_version_nonnegative"),
        db.CheckConstraint(
            "password_reset_attempts >= 0", name="ck_user_password_reset_attempts_nonnegative"
        ),
    )

    @property
    def is_staff(self):
        return self.role in {"admin", "super_admin", "support"}

    @validates("email")
    def validate_email(self, key, value):
        email = (value or "").strip().lower()
        if not email or "@" not in email:
            raise ValueError("Email address must be provided and valid.")
        return email

    customer_profile = db.relationship(
        "CustomerProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    admin_profile = db.relationship(
        "AdminProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    seller_profile = db.relationship(
        "SellerProfile", back_populates="user", uselist=False, cascade="all, delete-orphan",
        foreign_keys="SellerProfile.user_id",
    )
    rider_profile = db.relationship(
        "RiderProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    orders = db.relationship(
        "Order", backref="user", lazy="dynamic", foreign_keys="Order.user_id", passive_deletes=True
    )
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan",
        order_by="Notification.created_at.desc()",
    )
    wishlist_items = db.relationship(
        "WishlistItem", back_populates="user", cascade="all, delete-orphan",
        order_by="WishlistItem.created_at.desc()",
    )
    saved_addresses = db.relationship(
        "CustomerSavedAddress", back_populates="user", cascade="all, delete-orphan",
        order_by="CustomerSavedAddress.created_at.asc(), CustomerSavedAddress.id.asc()",
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_totp_enabled(self):
        return bool(self.two_factor and self.two_factor.enabled)



class CustomerProfile(TimestampMixin, db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    phone_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    profile_image = db.Column(db.String(255), nullable=True)

    user = db.relationship("User", back_populates="customer_profile")
    address = db.relationship(
        "CustomerAddress", back_populates="customer", uselist=False, cascade="all, delete-orphan"
    )


class CustomerAddress(TimestampMixin, db.Model):
    __tablename__ = "addresses"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="CASCADE"), unique=True, nullable=False)
    address_line = db.Column(db.Text, nullable=False)
    city = db.Column(db.String(100), nullable=False)

    customer = db.relationship("CustomerProfile", back_populates="address")


class CustomerSavedAddress(TimestampMixin, db.Model):
    """Multi-address delivery book owned by one user (label, map pin, GPS).

    This is additive to the single ``addresses`` profile row so existing
    profile, checkout and historical order snapshots keep working unchanged.
    """

    __tablename__ = "customer_saved_addresses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label = db.Column(db.String(20), nullable=False, default="Home", server_default="Home")
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    country = db.Column(db.String(80), nullable=False, default="Bangladesh", server_default="Bangladesh")
    division = db.Column(db.String(100), nullable=True)
    district = db.Column(db.String(100), nullable=True)
    upazila = db.Column(db.String(100), nullable=True)
    area = db.Column(db.String(200), nullable=True)
    address_line = db.Column(db.Text, nullable=True)
    postal_code = db.Column(db.String(20), nullable=True)
    landmark = db.Column(db.String(200), nullable=True)
    delivery_instructions = db.Column(db.String(500), nullable=True)
    latitude = db.Column(db.Numeric(10, 7), nullable=True)
    longitude = db.Column(db.Numeric(10, 7), nullable=True)
    place_id = db.Column(db.String(255), nullable=True)
    is_default = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    __table_args__ = (
        db.CheckConstraint(
            "label IN ('Home', 'Work', 'Other')", name="ck_saved_address_label_valid"
        ),
        db.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_saved_address_coords_paired",
        ),
        db.CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_saved_address_latitude_range",
        ),
        db.CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_saved_address_longitude_range",
        ),
        db.Index("ix_saved_addresses_user_default", "user_id", "is_default"),
    )

    user = db.relationship("User", back_populates="saved_addresses")


class AdminProfile(TimestampMixin, db.Model):
    __tablename__ = "admins"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    profile_image = db.Column(db.String(255), nullable=True)

    user = db.relationship("User", back_populates="admin_profile")


class SellerProfile(TimestampMixin, db.Model):
    __tablename__ = "seller_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    store_name = db.Column(db.String(120), nullable=False)
    contact_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    business_address = db.Column(db.String(500), nullable=True)
    approval_status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_note = db.Column(db.String(500), nullable=True)
    __table_args__ = (
        db.CheckConstraint(
            "approval_status IN ('pending', 'approved', 'rejected', 'suspended')",
            name="ck_seller_profile_status_valid",
        ),
        db.Index("ix_seller_profiles_status_created", "approval_status", "created_at"),
    )

    user = db.relationship("User", back_populates="seller_profile", foreign_keys=[user_id])
    reviewer = db.relationship("User", foreign_keys=[reviewed_by_id])


class RiderProfile(TimestampMixin, db.Model):
    __tablename__ = "rider_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    availability_status = db.Column(db.String(20), nullable=False, default="offline")
    __table_args__ = (
        db.CheckConstraint(
            "availability_status IN ('offline', 'available', 'busy', 'suspended')",
            name="ck_rider_profile_status_valid",
        ),
    )

    user = db.relationship("User", back_populates="rider_profile")


class AccountInvitation(TimestampMixin, db.Model):
    __tablename__ = "account_invitations"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)
    token_digest = db.Column(db.String(64), nullable=False, unique=True)
    invited_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    accepted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    locale = db.Column(db.String(12), nullable=True)
    __table_args__ = (
        db.CheckConstraint("role IN ('rider', 'admin')", name="ck_account_invitation_role_valid"),
        db.Index("ix_account_invitations_pending_email", "email", "accepted_at", "expires_at"),
    )

    inviter = db.relationship("User", foreign_keys=[invited_by_id])


class AppSetting(db.Model):
    __tablename__ = "app_settings"

    id = db.Column(db.Integer, primary_key=True)
    app_name = db.Column(db.String(120), nullable=False, default="NexHaat")
    logo_path = db.Column(db.String(255), nullable=True)
    commission_rate_percent = db.Column(db.Numeric(5, 2), nullable=True)
    seller_return_window_days = db.Column(db.Integer, nullable=False, default=14, server_default="14")
