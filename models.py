"""
Database Models for Xerox & Printing Service Application
Defines all SQL models with relationships and security features
"""

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, timezone
import secrets
import string
from enum import Enum

db = SQLAlchemy()


# ============== ENUMS ==============

class UserRole(Enum):
    CUSTOMER = 'customer'
    SHOP_OWNER = 'shop_owner'
    DELIVERY_PARTNER = 'delivery_partner'
    ADMIN = 'admin'


class Gender(Enum):
    MALE = 'male'
    FEMALE = 'female'
    OTHER = 'other'


class OrderStatus(Enum):
    PENDING_PAYMENT = 'pending_payment'
    PAID = 'paid'
    ACCEPTED = 'accepted'
    PRINTING = 'printing'
    READY = 'ready'
    PICKED_UP = 'picked_up'
    ON_THE_WAY = 'on_the_way'
    DELIVERED = 'delivered'
    CANCELLED = 'cancelled'
    REFUNDED = 'refunded'


class DeliveryType(Enum):
    STANDARD = 'standard'
    EXPRESS = 'express'
    RUSH = 'rush'
    PICKUP = 'pickup'


class PrintType(Enum):
    SINGLE_SIDED = 'single_sided'
    DOUBLE_SIDED = 'double_sided'


class PageSelection(Enum):
    ALL = 'all'
    ODD = 'odd'
    EVEN = 'even'
    CUSTOM = 'custom'


class ComplaintStatus(Enum):
    OPEN = 'open'
    UNDER_REVIEW = 'under_review'
    RESOLVED = 'resolved'
    ESCALATED = 'escalated'
    CLOSED = 'closed'


class AccountStatus(Enum):
    PENDING = 'pending'
    ACTIVE = 'active'
    SUSPENDED = 'suspended'
    BANNED = 'banned'


class PaymentStatus(Enum):
    PENDING = 'pending'
    COMPLETED = 'completed'
    FAILED = 'failed'
    REFUNDED = 'refunded'


class ShopAvailability(Enum):
    OPEN = 'open'
    TEMPORARILY_UNAVAILABLE = 'temporarily_unavailable'
    CLOSED = 'closed'


# ============== MODELS ==============

class User(UserMixin, db.Model):
    """User model - base for all user types"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(15), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    gender = db.Column(db.Enum(Gender), nullable=False)
    year_of_birth = db.Column(db.Integer, nullable=True)
    
    role = db.Column(db.Enum(UserRole), nullable=False, default=UserRole.CUSTOMER)
    account_status = db.Column(db.Enum(AccountStatus), nullable=False, default=AccountStatus.PENDING)
    
    # Security fields
    email_verified = db.Column(db.Boolean, default=False)
    phone_verified = db.Column(db.Boolean, default=False)
    terms_accepted = db.Column(db.Boolean, default=False)
    terms_accepted_at = db.Column(db.DateTime, nullable=True)
    
    # Login tracking
    failed_login_attempts = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)
    last_login = db.Column(db.DateTime, nullable=True)
    last_login_ip = db.Column(db.String(50), nullable=True)
    
    # Profile
    profile_image = db.Column(db.String(255), nullable=True)
    address = db.Column(db.Text, nullable=True)
    city = db.Column(db.String(100), nullable=True)
    state = db.Column(db.String(100), nullable=True)
    pincode = db.Column(db.String(10), nullable=True)
    
    # Trust & Rating
    trust_score = db.Column(db.Float, default=5.0)
    total_ratings = db.Column(db.Integer, default=0)
    average_rating = db.Column(db.Float, default=0.0)
    
    # Wallet
    wallet_balance = db.Column(db.Float, default=0.0)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    orders = db.relationship('Order', backref='customer', lazy='dynamic', foreign_keys='Order.customer_id')
    ratings_given = db.relationship('Rating', backref='rater', lazy='dynamic', foreign_keys='Rating.rater_id')
    ratings_received = db.relationship('Rating', backref='ratee', lazy='dynamic', foreign_keys='Rating.ratee_id')
    complaints_filed = db.relationship('Complaint', backref='complainant', lazy='dynamic', foreign_keys='Complaint.complainant_id')
    audit_logs = db.relationship('AuditLog', backref='user', lazy='dynamic')
    notifications = db.relationship('Notification', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        """Hash and set the password"""
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        """Check if password matches"""
        return check_password_hash(self.password_hash, password)
    
    def is_locked(self):
        """Check if account is temporarily locked"""
        if self.locked_until and self.locked_until > datetime.now(timezone.utc):
            return True
        return False
    
    def lock_account(self, duration_minutes=30):
        """Lock account for specified duration"""
        self.locked_until = datetime.now(timezone.utc) + timedelta(minutes=duration_minutes)
    
    def unlock_account(self):
        """Unlock account and reset failed attempts"""
        self.locked_until = None
        self.failed_login_attempts = 0
    
    def increment_failed_login(self):
        """Increment failed login attempts"""
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= 5:
            self.lock_account()
    
    @property
    def full_name(self):
        """Get user's full name as property"""
        return f"{self.first_name} {self.last_name}"
    
    def get_full_name(self):
        """Get user's full name"""
        return f"{self.first_name} {self.last_name}"
    
    def can_see_contact(self, other_user, platform_mature=False):
        """Check if this user can see another user's contact details"""
        if self.role == UserRole.ADMIN:
            return True
        if not platform_mature:
            return True
        return False
    
    def update_average_rating(self):
        """Update average rating from all ratings received"""
        ratings = Rating.query.filter_by(ratee_id=self.id).all()
        if ratings:
            self.total_ratings = len(ratings)
            self.average_rating = sum(r.rating for r in ratings) / len(ratings)
        else:
            self.total_ratings = 0
            self.average_rating = 0.0
    
    def __repr__(self):
        return f'<User {self.email} ({self.role.value})>'


class Shop(db.Model):
    """Shop model for shop owners"""
    __tablename__ = 'shops'
    
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    shop_name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    
    address = db.Column(db.Text, nullable=False)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=False)
    pincode = db.Column(db.String(10), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    
    # Availability
    availability = db.Column(db.Enum(ShopAvailability), default=ShopAvailability.OPEN)
    opening_time = db.Column(db.Time, nullable=True)
    closing_time = db.Column(db.Time, nullable=True)
    
    # Capabilities
    supports_color_printing = db.Column(db.Boolean, default=True)
    supports_spiral_binding = db.Column(db.Boolean, default=True)
    supports_rush_orders = db.Column(db.Boolean, default=True)
    
    # Stats
    total_orders = db.Column(db.Integer, default=0)
    completed_orders = db.Column(db.Integer, default=0)
    total_earnings = db.Column(db.Float, default=0.0)
    average_rating = db.Column(db.Float, default=0.0)
    rating_count = db.Column(db.Integer, default=0)
    
    # Verification
    is_verified = db.Column(db.Boolean, default=False)
    verified_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    owner = db.relationship('User', backref='shops')
    orders = db.relationship('Order', backref='shop', lazy='dynamic')
    
    def is_available(self):
        """Check if shop is currently available for orders"""
        return self.availability == ShopAvailability.OPEN and self.owner.account_status == AccountStatus.ACTIVE
    
    def __repr__(self):
        return f'<Shop {self.shop_name}>'


class DeliveryPartner(db.Model):
    """Extended profile for delivery partners"""
    __tablename__ = 'delivery_partners'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    
    # Vehicle details
    vehicle_type = db.Column(db.String(50), nullable=True)
    vehicle_number = db.Column(db.String(20), nullable=True)
    
    # Documents
    license_number = db.Column(db.String(50), nullable=True)
    id_proof_type = db.Column(db.String(50), nullable=True)
    id_proof_number = db.Column(db.String(50), nullable=True)
    
    # Current location
    current_latitude = db.Column(db.Float, nullable=True)
    current_longitude = db.Column(db.Float, nullable=True)
    last_location_update = db.Column(db.DateTime, nullable=True)
    
    # Availability
    is_available = db.Column(db.Boolean, default=True)
    is_online = db.Column(db.Boolean, default=False)
    
    # Stats
    total_deliveries = db.Column(db.Integer, default=0)
    completed_deliveries = db.Column(db.Integer, default=0)
    total_earnings = db.Column(db.Float, default=0.0)
    total_tips = db.Column(db.Float, default=0.0)
    average_rating = db.Column(db.Float, default=0.0)
    rating_count = db.Column(db.Integer, default=0)
    
    # Verification
    is_verified = db.Column(db.Boolean, default=False)
    verified_at = db.Column(db.DateTime, nullable=True)
    background_check_passed = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = db.relationship('User', backref='delivery_profile')
    deliveries = db.relationship('Order', backref='delivery_partner', lazy='dynamic', foreign_keys='Order.delivery_partner_id')
    
    def can_deliver_to(self, customer_gender):
        """Check if this delivery partner can deliver to a customer based on gender matching"""
        partner_gender = self.user.gender
        
        # Gender matching rules
        if partner_gender == Gender.MALE and customer_gender == Gender.MALE:
            return True
        elif partner_gender == Gender.FEMALE and customer_gender == Gender.FEMALE:
            return True
        elif partner_gender == Gender.OTHER or customer_gender == Gender.OTHER:
            return True  # Allow OTHER gender to match with anyone
        return False
    
    def __repr__(self):
        return f'<DeliveryPartner {self.user.email}>'


class Order(db.Model):
    """Order model - central to the application"""
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(20), unique=True, nullable=False, index=True)
    
    # Participants
    customer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    shop_id = db.Column(db.Integer, db.ForeignKey('shops.id'), nullable=True)
    delivery_partner_id = db.Column(db.Integer, db.ForeignKey('delivery_partners.id'), nullable=True)
    
    # Status
    status = db.Column(db.Enum(OrderStatus), default=OrderStatus.PENDING_PAYMENT)
    
    # Delivery info
    delivery_required = db.Column(db.Boolean, default=True)
    delivery_type = db.Column(db.Enum(DeliveryType), default=DeliveryType.STANDARD)
    delivery_address = db.Column(db.Text, nullable=True)
    delivery_city = db.Column(db.String(100), nullable=True)
    delivery_state = db.Column(db.String(100), nullable=True)
    delivery_pincode = db.Column(db.String(10), nullable=True)
    delivery_latitude = db.Column(db.Float, nullable=True)
    delivery_longitude = db.Column(db.Float, nullable=True)
    
    # OTP for delivery verification
    delivery_otp = db.Column(db.String(10), nullable=True)
    delivery_otp_generated_at = db.Column(db.DateTime, nullable=True)
    delivery_otp_verified = db.Column(db.Boolean, default=False)
    
    # Cash on Delivery
    is_cod = db.Column(db.Boolean, default=False)
    cod_collected = db.Column(db.Boolean, default=False)
    
    # Pricing
    printing_cost = db.Column(db.Float, default=0.0)
    binding_cost = db.Column(db.Float, default=0.0)
    delivery_cost = db.Column(db.Float, default=0.0)
    tip_amount = db.Column(db.Float, default=0.0)
    total_amount = db.Column(db.Float, default=0.0)
    
    # Commission
    platform_commission = db.Column(db.Float, default=0.0)
    shop_earnings = db.Column(db.Float, default=0.0)
    delivery_earnings = db.Column(db.Float, default=0.0)
    
    # Print settings
    print_type = db.Column(db.Enum(PrintType), default=PrintType.SINGLE_SIDED)
    spiral_binding = db.Column(db.Boolean, default=False)
    color_printing = db.Column(db.Boolean, default=False)
    
    # Priority score (for ordering)
    priority_score = db.Column(db.Integer, default=0)
    
    # Remarks
    customer_remarks = db.Column(db.Text, nullable=True)
    shop_remarks = db.Column(db.Text, nullable=True)
    delivery_remarks = db.Column(db.Text, nullable=True)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    paid_at = db.Column(db.DateTime, nullable=True)
    accepted_at = db.Column(db.DateTime, nullable=True)
    printed_at = db.Column(db.DateTime, nullable=True)
    picked_up_at = db.Column(db.DateTime, nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    
    # Deadline based on delivery type
    expected_delivery_at = db.Column(db.DateTime, nullable=True)
    
    # Relationships
    files = db.relationship('OrderFile', backref='order', lazy='dynamic', cascade='all, delete-orphan')
    payments = db.relationship('Payment', backref='order', lazy='dynamic')
    
    @staticmethod
    def generate_order_number():
        """Generate unique order number"""
        prefix = datetime.now(timezone.utc).strftime('%Y%m%d')
        random_part = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        return f"ORD{prefix}{random_part}"
    
    def generate_delivery_otp(self):
        """Generate OTP for delivery verification"""
        self.delivery_otp = ''.join(secrets.choice(string.digits) for _ in range(6))
        self.delivery_otp_generated_at = datetime.now(timezone.utc)
        return self.delivery_otp
    
    def verify_delivery_otp(self, otp, expiry_minutes=10):
        """Verify delivery OTP"""
        if not self.delivery_otp or not self.delivery_otp_generated_at:
            return False
        
        # Handle timezone-naive datetime from database
        otp_time = self.delivery_otp_generated_at
        if otp_time.tzinfo is None:
            otp_time = otp_time.replace(tzinfo=timezone.utc)
        
        if datetime.now(timezone.utc) > otp_time + timedelta(minutes=expiry_minutes):
            return False
        
        if self.delivery_otp == otp:
            self.delivery_otp_verified = True
            return True
        return False
    
    def calculate_priority(self):
        """Calculate priority score based on delivery type and time"""
        base_priority = {
            DeliveryType.RUSH: 100,
            DeliveryType.EXPRESS: 50,
            DeliveryType.STANDARD: 10,
            DeliveryType.PICKUP: 5
        }
        self.priority_score = base_priority.get(self.delivery_type, 10)
        
        # Increase priority as deadline approaches
        if self.expected_delivery_at:
            time_remaining = (self.expected_delivery_at - datetime.now(timezone.utc)).total_seconds() / 3600
            if time_remaining < 1:
                self.priority_score += 50
            elif time_remaining < 2:
                self.priority_score += 30
            elif time_remaining < 6:
                self.priority_score += 10
    
    def calculate_expected_delivery(self):
        """Calculate expected delivery time based on delivery type"""
        if self.delivery_type == DeliveryType.RUSH:
            self.expected_delivery_at = datetime.now(timezone.utc) + timedelta(hours=2)
        elif self.delivery_type == DeliveryType.EXPRESS:
            self.expected_delivery_at = datetime.now(timezone.utc) + timedelta(hours=24)
        elif self.delivery_type == DeliveryType.STANDARD:
            self.expected_delivery_at = datetime.now(timezone.utc) + timedelta(days=2)
    
    def __repr__(self):
        return f'<Order {self.order_number}>'


class OrderFile(db.Model):
    """Files associated with an order"""
    __tablename__ = 'order_files'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    file_type = db.Column(db.String(10), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)  # in bytes
    
    # Page info
    total_pages = db.Column(db.Integer, default=1)
    page_selection = db.Column(db.Enum(PageSelection), default=PageSelection.ALL)
    custom_pages = db.Column(db.String(255), nullable=True)  # e.g., "1-3, 5, 8-10"
    pages_to_print = db.Column(db.Integer, default=1)
    
    # Copies
    copies = db.Column(db.Integer, default=1)
    
    # Security
    virus_scanned = db.Column(db.Boolean, default=False)
    scan_result = db.Column(db.String(50), nullable=True)
    
    # Cost for this file
    file_cost = db.Column(db.Float, default=0.0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def calculate_pages_to_print(self):
        """Calculate number of pages to print based on selection"""
        if self.page_selection == PageSelection.ALL:
            self.pages_to_print = self.total_pages
        elif self.page_selection == PageSelection.ODD:
            self.pages_to_print = (self.total_pages + 1) // 2
        elif self.page_selection == PageSelection.EVEN:
            self.pages_to_print = self.total_pages // 2
        elif self.page_selection == PageSelection.CUSTOM and self.custom_pages:
            # Parse custom pages like "1-3, 5, 8-10"
            count = 0
            for part in self.custom_pages.split(','):
                part = part.strip()
                if '-' in part:
                    start, end = map(int, part.split('-'))
                    count += end - start + 1
                else:
                    count += 1
            self.pages_to_print = count
    
    def __repr__(self):
        return f'<OrderFile {self.original_filename}>'


class Payment(db.Model):
    """Payment records"""
    __tablename__ = 'payments'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    transaction_id = db.Column(db.String(100), unique=True, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)  # wallet, upi, card
    
    amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.Enum(PaymentStatus), default=PaymentStatus.PENDING)
    
    # For refunds
    refund_amount = db.Column(db.Float, default=0.0)
    refund_reason = db.Column(db.Text, nullable=True)
    refunded_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship
    user = db.relationship('User', backref='payments')
    
    @staticmethod
    def generate_transaction_id():
        """Generate unique transaction ID"""
        prefix = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
        random_part = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
        return f"TXN{prefix}{random_part}"
    
    def __repr__(self):
        return f'<Payment {self.transaction_id}>'


class Rating(db.Model):
    """Ratings between users"""
    __tablename__ = 'ratings'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    rater_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    ratee_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    rating = db.Column(db.Float, nullable=False)  # 1-5
    comment = db.Column(db.Text, nullable=True)
    
    # Type of rating
    rating_type = db.Column(db.String(50), nullable=False)  # delivery, shop, customer
    
    # Moderation
    is_visible = db.Column(db.Boolean, default=True)
    flagged = db.Column(db.Boolean, default=False)
    flagged_reason = db.Column(db.String(255), nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship
    order = db.relationship('Order', backref='ratings')
    
    def __repr__(self):
        return f'<Rating {self.rating} from {self.rater_id} to {self.ratee_id}>'


class Complaint(db.Model):
    """Complaint/Issue records"""
    __tablename__ = 'complaints'
    
    id = db.Column(db.Integer, primary_key=True)
    complaint_number = db.Column(db.String(20), unique=True, nullable=False)
    
    complainant_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    accused_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True)
    
    subject = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), nullable=False)  # delivery, printing, payment, behavior, other
    
    status = db.Column(db.Enum(ComplaintStatus), default=ComplaintStatus.OPEN)
    priority = db.Column(db.String(20), default='normal')  # low, normal, high, critical
    
    # Resolution
    assigned_to = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    resolution = db.Column(db.Text, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    
    # Action taken
    action_taken = db.Column(db.String(100), nullable=True)  # warning, suspension, ban, none
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    accused = db.relationship('User', foreign_keys=[accused_id], backref='complaints_against')
    admin = db.relationship('User', foreign_keys=[assigned_to], backref='assigned_complaints')
    order = db.relationship('Order', backref='complaints')
    messages = db.relationship('ComplaintMessage', backref='complaint', lazy='dynamic', cascade='all, delete-orphan')
    
    @staticmethod
    def generate_complaint_number():
        """Generate unique complaint number"""
        prefix = datetime.now(timezone.utc).strftime('%Y%m%d')
        random_part = ''.join(secrets.choice(string.digits) for _ in range(6))
        return f"CMP{prefix}{random_part}"
    
    def __repr__(self):
        return f'<Complaint {self.complaint_number}>'


class ComplaintMessage(db.Model):
    """Messages within a complaint thread"""
    __tablename__ = 'complaint_messages'
    
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    message = db.Column(db.Text, nullable=False)
    is_internal = db.Column(db.Boolean, default=False)  # Internal admin notes
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    sender = db.relationship('User', backref='complaint_messages')
    
    def __repr__(self):
        return f'<ComplaintMessage {self.id}>'


class WalletTransaction(db.Model):
    """Wallet transaction records"""
    __tablename__ = 'wallet_transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    transaction_type = db.Column(db.String(50), nullable=False)  # credit, debit, refund, tip, withdrawal
    amount = db.Column(db.Float, nullable=False)
    balance_after = db.Column(db.Float, nullable=False)
    
    description = db.Column(db.String(255), nullable=True)
    reference_id = db.Column(db.String(100), nullable=True)  # Related order/payment ID
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref='wallet_transactions')
    
    def __repr__(self):
        return f'<WalletTransaction {self.transaction_type} {self.amount}>'


class Notification(db.Model):
    """User notifications"""
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50), nullable=False)  # order, payment, delivery, system
    
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime, nullable=True)
    
    # Link to related entity
    related_entity = db.Column(db.String(50), nullable=True)  # order, complaint, etc.
    related_id = db.Column(db.Integer, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Notification {self.title}>'


class AuditLog(db.Model):
    """Audit log for security and monitoring"""
    __tablename__ = 'audit_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    action = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(50), nullable=True)  # user, order, payment, etc.
    entity_id = db.Column(db.Integer, nullable=True)
    
    details = db.Column(db.Text, nullable=True)  # JSON string with additional details
    ip_address = db.Column(db.String(50), nullable=True)
    user_agent = db.Column(db.String(500), nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<AuditLog {self.action}>'


class SystemSetting(db.Model):
    """System configuration settings"""
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    def __repr__(self):
        return f'<SystemSetting {self.key}>'


class Announcement(db.Model):
    """Platform announcements"""
    __tablename__ = 'announcements'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    
    target_roles = db.Column(db.String(100), nullable=True)  # Comma-separated roles, null = all
    
    is_active = db.Column(db.Boolean, default=True)
    start_date = db.Column(db.DateTime, nullable=True)
    end_date = db.Column(db.DateTime, nullable=True)
    
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    creator = db.relationship('User', backref='announcements')
    
    def __repr__(self):
        return f'<Announcement {self.title}>'
