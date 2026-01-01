"""
Authentication Routes
Handles login, registration, logout, password reset
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash
from datetime import datetime, timezone
from models import db, User, UserRole, Gender, AccountStatus
from utils import validate_password, validate_email, validate_phone, log_activity

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        remember = request.form.get('remember', False)
        
        if not email or not password:
            flash('Please provide both email and password.', 'danger')
            return render_template('auth/login.html')
        
        user = User.query.filter_by(email=email).first()
        
        if not user:
            flash('Invalid email or password.', 'danger')
            log_activity('failed_login', details={'email': email, 'reason': 'user_not_found'})
            return render_template('auth/login.html')
        
        # Check if account is locked
        if user.is_locked():
            flash('Your account is temporarily locked. Please try again later.', 'danger')
            return render_template('auth/login.html')
        
        # Check password
        if not user.check_password(password):
            user.increment_failed_login()
            db.session.commit()
            flash('Invalid email or password.', 'danger')
            log_activity('failed_login', details={'email': email, 'reason': 'wrong_password'}, user_id=user.id)
            return render_template('auth/login.html')
        
        # Check account status
        if user.account_status == AccountStatus.PENDING:
            flash('Your account is pending approval. Please wait for admin verification.', 'warning')
            return render_template('auth/login.html')
        
        if user.account_status == AccountStatus.SUSPENDED:
            flash('Your account has been suspended. Please contact support.', 'danger')
            return render_template('auth/login.html')
        
        if user.account_status == AccountStatus.BANNED:
            flash('Your account has been banned. Please contact support.', 'danger')
            return render_template('auth/login.html')
        
        # Successful login
        user.unlock_account()
        user.last_login = datetime.now(timezone.utc)
        user.last_login_ip = request.remote_addr
        db.session.commit()
        
        login_user(user, remember=remember)
        log_activity('login', entity_type='user', entity_id=user.id)
        
        flash(f'Welcome back, {user.first_name}!', 'success')
        
        # Redirect to intended page or dashboard
        next_page = request.args.get('next')
        if next_page:
            return redirect(next_page)
        return redirect(url_for('dashboard'))
    
    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        full_name = request.form.get('full_name', '').strip()
        gender = request.form.get('gender', '')
        role = request.form.get('role', 'customer')
        terms = request.form.get('terms', False)
        address = request.form.get('address', '').strip()
        city = request.form.get('city', '').strip()
        pincode = request.form.get('pincode', '').strip()
        
        # Parse full name into first and last name
        name_parts = full_name.split(maxsplit=1)
        first_name = name_parts[0] if name_parts else ''
        last_name = name_parts[1] if len(name_parts) > 1 else ''
        
        # Validation
        errors = []
        
        if not all([email, phone, password, confirm_password, full_name, gender]):
            errors.append('All fields are required.')
        
        if password != confirm_password:
            errors.append('Passwords do not match.')
        
        valid, msg = validate_password(password)
        if not valid:
            errors.append(msg)
        
        valid, msg = validate_email(email)
        if not valid:
            errors.append(msg)
        
        valid, clean_phone = validate_phone(phone)
        if not valid:
            errors.append(clean_phone)
        else:
            phone = clean_phone
        
        if not terms:
            errors.append('You must accept the terms and conditions.')
        
        # Check if email already exists
        if User.query.filter_by(email=email).first():
            errors.append('This email is already registered.')
        
        # Validate gender
        try:
            gender_enum = Gender(gender)
        except ValueError:
            errors.append('Invalid gender selection.')
            gender_enum = None
        
        # Validate role
        valid_roles = ['customer', 'shop_owner', 'delivery_partner']
        if role not in valid_roles:
            errors.append('Invalid role selection.')
        
        if errors:
            for error in errors:
                flash(error, 'danger')
            return render_template('auth/register.html')
        
        # Map role string to enum
        role_map = {
            'customer': UserRole.CUSTOMER,
            'shop_owner': UserRole.SHOP_OWNER,
            'delivery_partner': UserRole.DELIVERY_PARTNER
        }
        
        # Determine initial account status
        # Customers are auto-approved, others need verification
        if role == 'customer':
            account_status = AccountStatus.ACTIVE
        else:
            account_status = AccountStatus.PENDING
        
        # Create user
        user = User(
            email=email,
            phone=phone,
            first_name=first_name,
            last_name=last_name if last_name else first_name,  # Use first_name if no last name provided
            gender=gender_enum,
            role=role_map[role],
            account_status=account_status,
            address=address,
            city=city,
            pincode=pincode,
            terms_accepted=True,
            terms_accepted_at=datetime.now(timezone.utc)
        )
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        log_activity('registration', entity_type='user', entity_id=user.id, 
                    details={'role': role, 'email': email})
        
        if account_status == AccountStatus.ACTIVE:
            flash('Registration successful! Please log in.', 'success')
        else:
            flash('Registration successful! Your account is pending admin approval.', 'info')
        
        return redirect(url_for('auth.login'))
    
    return render_template('auth/register.html')


@auth_bp.route('/logout')
@login_required
def logout():
    """User logout"""
    log_activity('logout', entity_type='user', entity_id=current_user.id)
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Password reset request"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        
        if not email:
            flash('Please provide your email address.', 'danger')
            return render_template('auth/forgot_password.html')
        
        user = User.query.filter_by(email=email).first()
        
        # Always show success message to prevent email enumeration
        flash('If an account exists with this email, you will receive password reset instructions.', 'info')
        
        if user:
            # In production, send email with reset link
            # For now, just log the activity
            log_activity('password_reset_request', entity_type='user', entity_id=user.id)
        
        return redirect(url_for('auth.login'))
    
    return render_template('auth/forgot_password.html')


@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    """User profile management"""
    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        phone = request.form.get('phone', '').strip()
        address = request.form.get('address', '').strip()
        city = request.form.get('city', '').strip()
        state = request.form.get('state', '').strip()
        pincode = request.form.get('pincode', '').strip()
        
        # Validate phone
        valid, clean_phone = validate_phone(phone)
        if not valid:
            flash(clean_phone, 'danger')
            return render_template('auth/profile.html')
        
        # Update user
        current_user.first_name = first_name
        current_user.last_name = last_name
        current_user.phone = clean_phone
        current_user.address = address
        current_user.city = city
        current_user.state = state
        current_user.pincode = pincode
        
        db.session.commit()
        
        log_activity('profile_update', entity_type='user', entity_id=current_user.id)
        flash('Profile updated successfully!', 'success')
        
        return redirect(url_for('auth.profile'))
    
    return render_template('auth/profile.html')


@auth_bp.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    """Change password"""
    if request.method == 'POST':
        current_password = request.form.get('current_password', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if not current_user.check_password(current_password):
            flash('Current password is incorrect.', 'danger')
            return render_template('auth/change_password.html')
        
        if new_password != confirm_password:
            flash('New passwords do not match.', 'danger')
            return render_template('auth/change_password.html')
        
        valid, msg = validate_password(new_password)
        if not valid:
            flash(msg, 'danger')
            return render_template('auth/change_password.html')
        
        current_user.set_password(new_password)
        db.session.commit()
        
        log_activity('password_change', entity_type='user', entity_id=current_user.id)
        flash('Password changed successfully!', 'success')
        
        return redirect(url_for('auth.profile'))
    
    return render_template('auth/change_password.html')


@auth_bp.route('/terms')
def terms():
    """Terms and conditions page"""
    return render_template('auth/terms.html')


@auth_bp.route('/about')
def about():
    """About us page"""
    return render_template('auth/about.html')
