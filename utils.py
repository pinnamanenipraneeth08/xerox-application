"""
Utility functions for the Xerox & Printing Service Application
"""

from functools import wraps
from flask import flash, redirect, url_for, request, abort
from flask_login import current_user
from models import (
    db, User, UserRole, AccountStatus, AuditLog, 
    Order, OrderFile, WalletTransaction, Notification
)
from config import Config
from datetime import datetime, timezone
import os
import secrets
import string
import json
from werkzeug.utils import secure_filename


def role_required(*roles):
    """Decorator to require specific user roles"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('auth.login'))
            
            if current_user.role not in roles:
                flash('You do not have permission to access this page.', 'danger')
                abort(403)
            
            if current_user.account_status != AccountStatus.ACTIVE:
                flash('Your account is not active. Please contact support.', 'warning')
                return redirect(url_for('auth.login'))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def admin_required(f):
    """Decorator to require admin role"""
    return role_required(UserRole.ADMIN)(f)


def shop_owner_required(f):
    """Decorator to require shop owner role"""
    return role_required(UserRole.SHOP_OWNER, UserRole.ADMIN)(f)


def delivery_partner_required(f):
    """Decorator to require delivery partner role"""
    return role_required(UserRole.DELIVERY_PARTNER, UserRole.ADMIN)(f)


def customer_required(f):
    """Decorator to require customer role"""
    return role_required(UserRole.CUSTOMER, UserRole.ADMIN)(f)


def log_activity(action, entity_type=None, entity_id=None, details=None, user_id=None):
    """Log user activity for audit trail"""
    log = AuditLog(
        user_id=user_id or (current_user.id if current_user.is_authenticated else None),
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=json.dumps(details) if details else None,
        ip_address=request.remote_addr if request else None,
        user_agent=request.user_agent.string if request else None
    )
    db.session.add(log)
    db.session.commit()
    return log


def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in Config.ALLOWED_EXTENSIONS


def get_file_extension(filename):
    """Get file extension"""
    if '.' in filename:
        return filename.rsplit('.', 1)[1].lower()
    return ''


def generate_unique_filename(original_filename):
    """Generate a unique filename for storage"""
    ext = get_file_extension(original_filename)
    random_name = ''.join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(32))
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
    return f"{timestamp}_{random_name}.{ext}"


def calculate_file_cost(file_type, pages, copies=1, print_type='single_sided', color=False):
    """Calculate cost for printing a file"""
    pricing = Config.PRICING
    
    # Base cost per page based on file type
    base_cost = pricing.get(f'{file_type}_per_page', pricing['pdf_per_page'])
    
    # Calculate total pages
    total_pages = pages * copies
    
    # Double-sided discount
    if print_type == 'double_sided':
        total_pages = (total_pages + 1) // 2  # Halve the pages for double-sided
        base_cost = base_cost * (1 - pricing['double_sided_discount'])
    
    # Color printing multiplier
    if color:
        base_cost = base_cost * pricing['color_multiplier']
    
    return round(total_pages * base_cost, 2)


def calculate_delivery_cost(delivery_type):
    """Calculate delivery cost based on type"""
    return Config.DELIVERY_PRICING.get(delivery_type, 0)


def calculate_order_total(files, print_type, spiral_binding, delivery_type, delivery_required, color=False):
    """Calculate total order cost"""
    printing_cost = 0
    for file in files:
        printing_cost += calculate_file_cost(
            file['type'], 
            file['pages'], 
            file.get('copies', 1),
            print_type,
            color
        )
    
    binding_cost = Config.PRICING['spiral_binding'] if spiral_binding else 0
    delivery_cost = calculate_delivery_cost(delivery_type) if delivery_required else 0
    
    total = printing_cost + binding_cost + delivery_cost
    
    return {
        'printing_cost': round(printing_cost, 2),
        'binding_cost': round(binding_cost, 2),
        'delivery_cost': round(delivery_cost, 2),
        'total': round(total, 2)
    }


def get_page_count_from_pdf(filepath):
    """Get page count from PDF file"""
    try:
        import PyPDF2
        with open(filepath, 'rb') as f:
            pdf = PyPDF2.PdfReader(f)
            return len(pdf.pages)
    except Exception as e:
        print(f"Error reading PDF: {e}")
        return 1


def get_page_count_from_docx(filepath):
    """Estimate page count from DOCX file (rough estimate)"""
    try:
        from docx import Document
        doc = Document(filepath)
        
        # Count paragraphs and estimate pages (rough estimate: 40 lines per page)
        total_lines = 0
        for para in doc.paragraphs:
            text = para.text
            lines = len(text) // 80 + 1 if text else 0
            total_lines += lines
        
        return max(1, total_lines // 40)
    except Exception as e:
        print(f"Error reading DOCX: {e}")
        return 1


def get_page_count(filepath, file_type):
    """Get page count based on file type"""
    if file_type == 'pdf':
        return get_page_count_from_pdf(filepath)
    elif file_type in ['doc', 'docx']:
        return get_page_count_from_docx(filepath)
    else:
        return 1


def create_notification(user_id, title, message, notification_type='system', related_entity=None, related_id=None):
    """Create a notification for a user"""
    notification = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        related_entity=related_entity,
        related_id=related_id
    )
    db.session.add(notification)
    db.session.commit()
    return notification


def add_wallet_transaction(user_id, amount, transaction_type, description=None, reference_id=None, auto_commit=True):
    """Add a wallet transaction and update user balance"""
    user = User.query.get(user_id)
    if not user:
        return None
    
    if transaction_type in ['credit', 'refund', 'tip']:
        user.wallet_balance += amount
    elif transaction_type in ['debit', 'withdrawal']:
        if user.wallet_balance < amount:
            return None  # Insufficient balance
        user.wallet_balance -= amount
    
    transaction = WalletTransaction(
        user_id=user_id,
        transaction_type=transaction_type,
        amount=amount,
        balance_after=user.wallet_balance,
        description=description,
        reference_id=reference_id
    )
    db.session.add(transaction)
    if auto_commit:
        db.session.commit()
    
    return transaction


def validate_password(password):
    """Validate password strength"""
    if len(password) < Config.PASSWORD_MIN_LENGTH:
        return False, f"Password must be at least {Config.PASSWORD_MIN_LENGTH} characters long."
    
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter."
    
    if not any(c.islower() for c in password):
        return False, "Password must contain at least one lowercase letter."
    
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one digit."
    
    if not any(c in '!@#$%^&*()_+-=[]{}|;:,.<>?' for c in password):
        return False, "Password must contain at least one special character."
    
    return True, "Password is valid."


def validate_phone(phone):
    """Validate phone number"""
    # Remove any spaces or dashes
    phone = ''.join(c for c in phone if c.isdigit() or c == '+')
    
    if len(phone) < 10 or len(phone) > 15:
        return False, "Phone number must be between 10 and 15 digits."
    
    return True, phone


def validate_email(email):
    """Basic email validation"""
    import re
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    if re.match(pattern, email):
        return True, "Email is valid."
    return False, "Invalid email format."


def parse_custom_pages(custom_pages_str, total_pages):
    """Parse custom page selection string and return list of pages"""
    pages = set()
    parts = custom_pages_str.split(',')
    
    for part in parts:
        part = part.strip()
        if '-' in part:
            try:
                start, end = map(int, part.split('-'))
                start = max(1, min(start, total_pages))
                end = max(1, min(end, total_pages))
                pages.update(range(start, end + 1))
            except ValueError:
                continue
        else:
            try:
                page = int(part)
                if 1 <= page <= total_pages:
                    pages.add(page)
            except ValueError:
                continue
    
    return sorted(list(pages))


def format_currency(amount):
    """Format amount as currency"""
    return f"₹{amount:.2f}"


def get_time_ago(dt):
    """Get human-readable time difference"""
    now = datetime.now(timezone.utc)
    diff = now - dt
    
    seconds = diff.total_seconds()
    
    if seconds < 60:
        return "just now"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    elif seconds < 86400:
        hours = int(seconds // 3600)
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    elif seconds < 604800:
        days = int(seconds // 86400)
        return f"{days} day{'s' if days > 1 else ''} ago"
    else:
        return dt.strftime('%d %b %Y')


def scan_file_for_viruses(filepath):
    """
    Placeholder for virus scanning functionality.
    In production, integrate with ClamAV or similar.
    """
    # For demo purposes, always return clean
    # In production, implement actual virus scanning
    return True, "File is clean"


def calculate_platform_commission(order_total, commission_percentage=None):
    """Calculate platform commission from order"""
    if commission_percentage is None:
        commission_percentage = Config.PLATFORM_COMMISSION
    
    return round(order_total * commission_percentage / 100, 2)


def get_available_shops(city=None, delivery_type=None):
    """Get list of available shops"""
    from models import Shop, ShopAvailability, DeliveryType
    
    query = Shop.query.filter(Shop.availability == ShopAvailability.OPEN)
    
    if city:
        query = query.filter(Shop.city.ilike(f'%{city}%'))
    
    if delivery_type == DeliveryType.RUSH:
        query = query.filter(Shop.supports_rush_orders == True)
    
    return query.all()


def get_available_delivery_partners(customer_gender, pickup_location=None):
    """Get list of available delivery partners matching gender"""
    from models import DeliveryPartner, Gender
    
    query = DeliveryPartner.query.filter(
        DeliveryPartner.is_available == True,
        DeliveryPartner.is_online == True,
        DeliveryPartner.is_verified == True
    )
    
    # Filter by matching gender
    partners = query.all()
    matching_partners = [p for p in partners if p.can_deliver_to(customer_gender)]
    
    return matching_partners


def generate_otp(length=6):
    """Generate a random OTP"""
    return ''.join(secrets.choice(string.digits) for _ in range(length))
