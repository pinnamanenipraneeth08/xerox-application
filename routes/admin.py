"""
Admin Routes
Handles user management, order monitoring, complaints, system controls
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timedelta, timezone
from sqlalchemy import func

from models import (
    db, User, UserRole, Order, OrderStatus, DeliveryType, DeliveryPartner,
    Shop, ShopAvailability, Rating, Notification, WalletTransaction,
    Complaint, ComplaintStatus, ComplaintMessage, AccountStatus, Gender,
    AuditLog, Payment, PaymentStatus, SystemSetting, Announcement
)
from utils import admin_required, log_activity, create_notification, format_currency
from config import Config

admin_bp = Blueprint('admin', __name__)


@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    """Admin dashboard with overview stats"""
    # User stats
    total_users = User.query.count()
    total_customers = User.query.filter_by(role=UserRole.CUSTOMER).count()
    total_shop_owners = User.query.filter_by(role=UserRole.SHOP_OWNER).count()
    total_delivery_partners = User.query.filter_by(role=UserRole.DELIVERY_PARTNER).count()
    
    # Pending approvals
    pending_users = User.query.filter_by(account_status=AccountStatus.PENDING).count()
    
    # Order stats
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)
    
    total_orders = Order.query.count()
    today_orders = Order.query.filter(Order.created_at >= today_start).count()
    active_orders = Order.query.filter(
        Order.status.notin_([OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.REFUNDED])
    ).count()
    
    # Revenue stats - Total amount collected from customers (paid orders)
    total_revenue = db.session.query(func.sum(Order.total_amount)).filter(
        Order.status == OrderStatus.DELIVERED
    ).scalar() or 0
    
    today_revenue = db.session.query(func.sum(Order.total_amount)).filter(
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).scalar() or 0
    
    # This week's revenue from customers
    week_revenue = db.session.query(func.sum(Order.total_amount)).filter(
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= week_start
    ).scalar() or 0
    
    # This month's revenue from customers
    month_revenue = db.session.query(func.sum(Order.total_amount)).filter(
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= month_start
    ).scalar() or 0
    
    # Total amount from all paid orders (including pending delivery)
    total_collected = db.session.query(func.sum(Order.total_amount)).filter(
        Order.status.notin_([OrderStatus.PENDING_PAYMENT, OrderStatus.CANCELLED, OrderStatus.REFUNDED])
    ).scalar() or 0
    
    platform_earnings = db.session.query(func.sum(Order.platform_commission)).filter(
        Order.status == OrderStatus.DELIVERED
    ).scalar() or 0
    
    # Shop earnings total
    total_shop_earnings = db.session.query(func.sum(Order.shop_earnings)).filter(
        Order.status == OrderStatus.DELIVERED
    ).scalar() or 0
    
    # Delivery earnings total
    total_delivery_earnings = db.session.query(func.sum(Order.delivery_earnings)).filter(
        Order.status == OrderStatus.DELIVERED
    ).scalar() or 0
    
    # Top spending customers
    top_customers = db.session.query(
        User.id,
        User.first_name,
        User.last_name,
        User.email,
        func.count(Order.id).label('order_count'),
        func.sum(Order.total_amount).label('total_spent')
    ).join(Order, Order.customer_id == User.id).filter(
        Order.status == OrderStatus.DELIVERED
    ).group_by(User.id).order_by(func.sum(Order.total_amount).desc()).limit(5).all()
    
    # Complaints
    open_complaints = Complaint.query.filter(
        Complaint.status.in_([ComplaintStatus.OPEN, ComplaintStatus.UNDER_REVIEW])
    ).count()
    
    # Online shops and delivery partners
    online_shops = Shop.query.filter_by(availability=ShopAvailability.OPEN).count()
    online_partners = DeliveryPartner.query.filter_by(is_available=True).count()
    
    # Recent activity
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(10).all()
    recent_complaints = Complaint.query.order_by(Complaint.created_at.desc()).limit(5).all()
    
    # Pending users for approval
    pending_users_list = User.query.filter_by(account_status=AccountStatus.PENDING).limit(10).all()
    
    # Build stats dictionary for template
    stats = {
        'total_users': total_users,
        'customers': total_customers,
        'shops': total_shop_owners,
        'delivery_partners': total_delivery_partners,
        'pending_approvals': pending_users,
        'total_orders': total_orders,
        'orders_today': today_orders,
        'active_orders': active_orders,
        'total_revenue': total_revenue,
        'today_revenue': today_revenue,
        'week_revenue': week_revenue,
        'month_revenue': month_revenue,
        'total_collected': total_collected,
        'platform_earnings': platform_earnings,
        'shop_earnings': total_shop_earnings,
        'delivery_earnings': total_delivery_earnings,
        'pending_complaints': open_complaints,
        'online_shops': online_shops,
        'online_partners': online_partners
    }
    
    return render_template('admin/dashboard.html',
                         stats=stats,
                         recent_orders=recent_orders,
                         recent_complaints=recent_complaints,
                         top_customers=top_customers,
                         pending_users=pending_users_list)


# ============== USER MANAGEMENT ==============

@admin_bp.route('/users')
@login_required
@admin_required
def users():
    """User management"""
    page = request.args.get('page', 1, type=int)
    role_filter = request.args.get('role', '')
    status_filter = request.args.get('status', '')
    search = request.args.get('search', '')
    
    query = User.query
    
    if role_filter:
        try:
            query = query.filter_by(role=UserRole(role_filter))
        except ValueError:
            pass
    
    if status_filter:
        try:
            query = query.filter_by(account_status=AccountStatus(status_filter))
        except ValueError:
            pass
    
    if search:
        query = query.filter(
            db.or_(
                User.email.ilike(f'%{search}%'),
                User.first_name.ilike(f'%{search}%'),
                User.last_name.ilike(f'%{search}%'),
                User.phone.ilike(f'%{search}%')
            )
        )
    
    users = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/users.html',
                         users=users,
                         UserRole=UserRole,
                         AccountStatus=AccountStatus)


@admin_bp.route('/users/pending')
@login_required
@admin_required
def pending_users():
    """View pending user approvals"""
    users = User.query.filter_by(account_status=AccountStatus.PENDING)\
        .order_by(User.created_at.desc()).all()
    
    return render_template('admin/pending_users.html', users=users)


@admin_bp.route('/user/<int:user_id>')
@login_required
@admin_required
def user_detail(user_id):
    """View user details"""
    user = User.query.get_or_404(user_id)
    
    # Get user's orders if customer
    orders = []
    if user.role == UserRole.CUSTOMER:
        orders = Order.query.filter_by(customer_id=user.id)\
            .order_by(Order.created_at.desc()).limit(10).all()
    
    # Get shop details if shop owner
    shop = None
    if user.role == UserRole.SHOP_OWNER:
        shop = Shop.query.filter_by(owner_id=user.id).first()
    
    # Get delivery partner details
    delivery_partner = None
    if user.role == UserRole.DELIVERY_PARTNER:
        delivery_partner = DeliveryPartner.query.filter_by(user_id=user.id).first()
    
    # Get recent activity
    audit_logs = AuditLog.query.filter_by(user_id=user.id)\
        .order_by(AuditLog.created_at.desc()).limit(20).all()
    
    # Get complaints
    complaints = Complaint.query.filter(
        db.or_(Complaint.complainant_id == user.id, Complaint.accused_id == user.id)
    ).order_by(Complaint.created_at.desc()).limit(10).all()
    
    return render_template('admin/user_detail.html',
                         user=user,
                         orders=orders,
                         shop=shop,
                         delivery_partner=delivery_partner,
                         audit_logs=audit_logs,
                         complaints=complaints)


@admin_bp.route('/user/<int:user_id>/approve', methods=['POST'])
@login_required
@admin_required
def approve_user(user_id):
    """Approve a pending user"""
    user = User.query.get_or_404(user_id)
    
    if user.account_status != AccountStatus.PENDING:
        flash('User is not pending approval.', 'warning')
        return redirect(url_for('admin.user_detail', user_id=user_id))
    
    user.account_status = AccountStatus.ACTIVE
    
    # Verify delivery partner if applicable
    if user.role == UserRole.DELIVERY_PARTNER:
        partner = DeliveryPartner.query.filter_by(user_id=user.id).first()
        if partner:
            partner.is_verified = True
            partner.verified_at = datetime.now(timezone.utc)
    
    # Verify shop if applicable
    if user.role == UserRole.SHOP_OWNER:
        shop = Shop.query.filter_by(owner_id=user.id).first()
        if shop:
            shop.is_verified = True
            shop.verified_at = datetime.now(timezone.utc)
    
    db.session.commit()
    
    create_notification(
        user.id,
        'Account Approved',
        'Your account has been approved! You can now use all features.',
        'system'
    )
    
    log_activity('user_approved', entity_type='user', entity_id=user.id)
    flash(f'User {user.get_full_name()} has been approved.', 'success')
    
    return redirect(url_for('admin.pending_users'))


@admin_bp.route('/user/<int:user_id>/suspend', methods=['POST'])
@login_required
@admin_required
def suspend_user(user_id):
    """Suspend a user"""
    user = User.query.get_or_404(user_id)
    
    if user.role == UserRole.ADMIN:
        flash('Cannot suspend admin accounts.', 'danger')
        return redirect(url_for('admin.user_detail', user_id=user_id))
    
    reason = request.form.get('reason', 'Policy violation')
    
    user.account_status = AccountStatus.SUSPENDED
    db.session.commit()
    
    create_notification(
        user.id,
        'Account Suspended',
        f'Your account has been suspended. Reason: {reason}',
        'system'
    )
    
    log_activity('user_suspended', entity_type='user', entity_id=user.id,
                details={'reason': reason})
    flash(f'User {user.get_full_name()} has been suspended.', 'warning')
    
    return redirect(url_for('admin.user_detail', user_id=user_id))


@admin_bp.route('/user/<int:user_id>/activate', methods=['POST'])
@login_required
@admin_required
def activate_user(user_id):
    """Reactivate a suspended user"""
    user = User.query.get_or_404(user_id)
    
    user.account_status = AccountStatus.ACTIVE
    db.session.commit()
    
    create_notification(
        user.id,
        'Account Reactivated',
        'Your account has been reactivated. Welcome back!',
        'system'
    )
    
    log_activity('user_activated', entity_type='user', entity_id=user.id)
    flash(f'User {user.get_full_name()} has been activated.', 'success')
    
    return redirect(url_for('admin.user_detail', user_id=user_id))


@admin_bp.route('/user/<int:user_id>/ban', methods=['POST'])
@login_required
@admin_required
def ban_user(user_id):
    """Permanently ban a user"""
    user = User.query.get_or_404(user_id)
    
    if user.role == UserRole.ADMIN:
        flash('Cannot ban admin accounts.', 'danger')
        return redirect(url_for('admin.user_detail', user_id=user_id))
    
    reason = request.form.get('reason', 'Severe policy violation')
    
    user.account_status = AccountStatus.BANNED
    db.session.commit()
    
    create_notification(
        user.id,
        'Account Banned',
        f'Your account has been permanently banned. Reason: {reason}',
        'system'
    )
    
    log_activity('user_banned', entity_type='user', entity_id=user.id,
                details={'reason': reason})
    flash(f'User {user.get_full_name()} has been banned.', 'danger')
    
    return redirect(url_for('admin.user_detail', user_id=user_id))


# ============== ORDER MANAGEMENT ==============

@admin_bp.route('/orders')
@login_required
@admin_required
def orders():
    """View all orders"""
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    delivery_filter = request.args.get('delivery_type', '')
    search = request.args.get('search', '')
    
    query = Order.query
    
    if status_filter:
        try:
            query = query.filter_by(status=OrderStatus(status_filter))
        except ValueError:
            pass
    
    if delivery_filter:
        try:
            query = query.filter_by(delivery_type=DeliveryType(delivery_filter))
        except ValueError:
            pass
    
    if search:
        query = query.filter(Order.order_number.ilike(f'%{search}%'))
    
    orders = query.order_by(Order.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/orders.html',
                         orders=orders,
                         OrderStatus=OrderStatus,
                         DeliveryType=DeliveryType)


@admin_bp.route('/order/<int:order_id>')
@login_required
@admin_required
def order_detail(order_id):
    """View order details"""
    order = Order.query.get_or_404(order_id)
    
    # Get payments
    payments = Payment.query.filter_by(order_id=order.id).all()
    
    # Get ratings
    ratings = Rating.query.filter_by(order_id=order.id).all()
    
    return render_template('admin/order_detail.html',
                         order=order,
                         payments=payments,
                         ratings=ratings)


@admin_bp.route('/order/<int:order_id>/reassign-shop', methods=['POST'])
@login_required
@admin_required
def reassign_shop(order_id):
    """Reassign order to a different shop"""
    order = Order.query.get_or_404(order_id)
    new_shop_id = request.form.get('shop_id', type=int)
    
    if not new_shop_id:
        flash('Please select a shop.', 'danger')
        return redirect(url_for('admin.order_detail', order_id=order_id))
    
    new_shop = Shop.query.get_or_404(new_shop_id)
    
    old_shop = order.shop
    order.shop_id = new_shop.id
    
    db.session.commit()
    
    # Notify relevant parties
    if old_shop:
        create_notification(
            old_shop.owner_id,
            'Order Reassigned',
            f'Order {order.order_number} has been reassigned to another shop.',
            'order',
            'order',
            order.id
        )
    
    create_notification(
        new_shop.owner_id,
        'New Order Assigned',
        f'Order {order.order_number} has been assigned to your shop.',
        'order',
        'order',
        order.id
    )
    
    create_notification(
        order.customer_id,
        'Order Shop Changed',
        f'Your order {order.order_number} has been assigned to a different shop.',
        'order',
        'order',
        order.id
    )
    
    log_activity('order_shop_reassigned', entity_type='order', entity_id=order.id,
                details={'old_shop_id': old_shop.id if old_shop else None, 'new_shop_id': new_shop.id})
    flash('Order reassigned successfully.', 'success')
    
    return redirect(url_for('admin.order_detail', order_id=order_id))


@admin_bp.route('/order/<int:order_id>/reassign-delivery', methods=['POST'])
@login_required
@admin_required
def reassign_delivery(order_id):
    """Reassign order to a different delivery partner"""
    order = Order.query.get_or_404(order_id)
    new_partner_id = request.form.get('partner_id', type=int)
    
    if not new_partner_id:
        flash('Please select a delivery partner.', 'danger')
        return redirect(url_for('admin.order_detail', order_id=order_id))
    
    new_partner = DeliveryPartner.query.get_or_404(new_partner_id)
    
    old_partner = order.delivery_partner
    order.delivery_partner_id = new_partner.id
    
    db.session.commit()
    
    # Notify relevant parties
    if old_partner:
        create_notification(
            old_partner.user_id,
            'Delivery Reassigned',
            f'Delivery for order {order.order_number} has been reassigned.',
            'delivery',
            'order',
            order.id
        )
    
    create_notification(
        new_partner.user_id,
        'New Delivery Assigned',
        f'Order {order.order_number} has been assigned to you for delivery.',
        'delivery',
        'order',
        order.id
    )
    
    log_activity('order_delivery_reassigned', entity_type='order', entity_id=order.id,
                details={'old_partner_id': old_partner.id if old_partner else None, 
                        'new_partner_id': new_partner.id})
    flash('Delivery partner reassigned successfully.', 'success')
    
    return redirect(url_for('admin.order_detail', order_id=order_id))


@admin_bp.route('/order/<int:order_id>/update-status', methods=['POST'])
@login_required
@admin_required
def admin_update_order_status(order_id):
    """Admin update order status"""
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get('status', '').strip()
    
    if not new_status:
        flash('Please select a status.', 'danger')
        return redirect(url_for('admin.order_detail', order_id=order_id))
    
    try:
        old_status = order.status
        order.status = OrderStatus(new_status)
        
        # Update timestamps based on status
        now = datetime.now(timezone.utc)
        if new_status == 'paid' and not order.paid_at:
            order.paid_at = now
        elif new_status == 'accepted' and not order.accepted_at:
            order.accepted_at = now
        elif new_status in ['printing', 'ready'] and not order.printed_at:
            order.printed_at = now
        elif new_status == 'delivered' and not order.delivered_at:
            order.delivered_at = now
        
        db.session.commit()
        
        # Notify customer
        create_notification(
            order.customer_id,
            'Order Status Updated',
            f'Your order {order.order_number} status has been updated to: {new_status.replace("_", " ").title()}',
            'order',
            'order',
            order.id
        )
        
        log_activity('order_status_updated', entity_type='order', entity_id=order.id,
                    details={'old_status': old_status.value, 'new_status': new_status})
        flash(f'Order status updated to {new_status.replace("_", " ").title()}.', 'success')
    except ValueError:
        flash('Invalid status.', 'danger')
    
    return redirect(url_for('admin.order_detail', order_id=order_id))


@admin_bp.route('/order/<int:order_id>/cancel', methods=['POST'])
@login_required
@admin_required
def admin_cancel_order(order_id):
    """Admin cancel an order"""
    order = Order.query.get_or_404(order_id)
    reason = request.form.get('reason', 'Cancelled by admin')
    
    if order.status == OrderStatus.DELIVERED:
        flash('Cannot cancel delivered orders.', 'danger')
        return redirect(url_for('admin.order_detail', order_id=order_id))
    
    # Process refund if paid
    if order.status not in [OrderStatus.PENDING_PAYMENT, OrderStatus.CANCELLED]:
        from utils import add_wallet_transaction
        add_wallet_transaction(
            order.customer_id,
            order.total_amount,
            'refund',
            f'Refund for cancelled order {order.order_number}: {reason}',
            order.order_number
        )
    
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = datetime.now(timezone.utc)
    
    db.session.commit()
    
    create_notification(
        order.customer_id,
        'Order Cancelled',
        f'Your order {order.order_number} has been cancelled. Reason: {reason}',
        'order',
        'order',
        order.id
    )
    
    log_activity('order_admin_cancelled', entity_type='order', entity_id=order.id,
                details={'reason': reason})
    flash('Order cancelled and refund processed.', 'success')
    
    return redirect(url_for('admin.order_detail', order_id=order_id))


# ============== COMPLAINT MANAGEMENT ==============

@admin_bp.route('/complaints')
@login_required
@admin_required
def complaints():
    """View all complaints"""
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    priority_filter = request.args.get('priority', '')
    
    query = Complaint.query
    
    if status_filter:
        try:
            query = query.filter_by(status=ComplaintStatus(status_filter))
        except ValueError:
            pass
    
    if priority_filter:
        query = query.filter_by(priority=priority_filter)
    
    complaints = query.order_by(Complaint.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/complaints.html',
                         complaints=complaints,
                         ComplaintStatus=ComplaintStatus)


@admin_bp.route('/complaint/<int:complaint_id>')
@login_required
@admin_required
def complaint_detail(complaint_id):
    """View complaint details"""
    complaint = Complaint.query.get_or_404(complaint_id)
    messages = ComplaintMessage.query.filter_by(complaint_id=complaint.id)\
        .order_by(ComplaintMessage.created_at.asc()).all()
    
    return render_template('admin/complaint_detail.html',
                         complaint=complaint,
                         messages=messages)


@admin_bp.route('/complaint/<int:complaint_id>/update', methods=['POST'])
@login_required
@admin_required
def update_complaint(complaint_id):
    """Update complaint status"""
    complaint = Complaint.query.get_or_404(complaint_id)
    
    status = request.form.get('status')
    priority = request.form.get('priority', complaint.priority)
    resolution = request.form.get('resolution', '')
    action = request.form.get('action', '')
    
    try:
        complaint.status = ComplaintStatus(status)
    except ValueError:
        flash('Invalid status.', 'danger')
        return redirect(url_for('admin.complaint_detail', complaint_id=complaint_id))
    
    complaint.priority = priority
    complaint.assigned_to = current_user.id
    
    if resolution:
        complaint.resolution = resolution
    
    if action:
        complaint.action_taken = action
        
        # Take action on accused if applicable
        if complaint.accused_id and action in ['warning', 'suspension', 'ban']:
            accused = User.query.get(complaint.accused_id)
            if accused:
                if action == 'suspension':
                    accused.account_status = AccountStatus.SUSPENDED
                elif action == 'ban':
                    accused.account_status = AccountStatus.BANNED
                
                create_notification(
                    accused.id,
                    f'Account {action.title()}',
                    f'Action taken due to complaint {complaint.complaint_number}',
                    'system'
                )
    
    if complaint.status == ComplaintStatus.RESOLVED:
        complaint.resolved_at = datetime.now(timezone.utc)
    
    db.session.commit()
    
    # Notify complainant
    create_notification(
        complaint.complainant_id,
        'Complaint Updated',
        f'Your complaint {complaint.complaint_number} status: {complaint.status.value}',
        'system',
        'complaint',
        complaint.id
    )
    
    log_activity('complaint_updated', entity_type='complaint', entity_id=complaint.id,
                details={'status': status, 'action': action})
    flash('Complaint updated successfully.', 'success')
    
    return redirect(url_for('admin.complaint_detail', complaint_id=complaint_id))


@admin_bp.route('/complaint/<int:complaint_id>/add-message', methods=['POST'])
@login_required
@admin_required
def add_complaint_message(complaint_id):
    """Add a message to complaint"""
    complaint = Complaint.query.get_or_404(complaint_id)
    
    message_text = request.form.get('message', '').strip()
    is_internal = request.form.get('is_internal', 'no') == 'yes'
    
    if not message_text:
        flash('Please enter a message.', 'danger')
        return redirect(url_for('admin.complaint_detail', complaint_id=complaint_id))
    
    message = ComplaintMessage(
        complaint_id=complaint.id,
        sender_id=current_user.id,
        message=message_text,
        is_internal=is_internal
    )
    
    db.session.add(message)
    db.session.commit()
    
    # Notify complainant if not internal
    if not is_internal:
        create_notification(
            complaint.complainant_id,
            'New Response on Complaint',
            f'There is a new response on your complaint {complaint.complaint_number}',
            'system',
            'complaint',
            complaint.id
        )
    
    flash('Message added.', 'success')
    return redirect(url_for('admin.complaint_detail', complaint_id=complaint_id))


# ============== RATINGS MANAGEMENT ==============

@admin_bp.route('/ratings')
@login_required
@admin_required
def ratings():
    """Manage ratings"""
    page = request.args.get('page', 1, type=int)
    flagged_only = request.args.get('flagged', '') == 'true'
    
    query = Rating.query
    
    if flagged_only:
        query = query.filter_by(flagged=True)
    
    ratings = query.order_by(Rating.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/ratings.html', ratings=ratings)


@admin_bp.route('/rating/<int:rating_id>/hide', methods=['POST'])
@login_required
@admin_required
def hide_rating(rating_id):
    """Hide a rating"""
    rating = Rating.query.get_or_404(rating_id)
    
    rating.is_visible = False
    rating.flagged = True
    rating.flagged_reason = request.form.get('reason', 'Hidden by admin')
    
    db.session.commit()
    
    log_activity('rating_hidden', entity_type='rating', entity_id=rating.id)
    flash('Rating hidden.', 'success')
    
    return redirect(url_for('admin.ratings'))


@admin_bp.route('/rating/<int:rating_id>/show', methods=['POST'])
@login_required
@admin_required
def show_rating(rating_id):
    """Show a hidden rating"""
    rating = Rating.query.get_or_404(rating_id)
    
    rating.is_visible = True
    rating.flagged = False
    
    db.session.commit()
    
    log_activity('rating_shown', entity_type='rating', entity_id=rating.id)
    flash('Rating is now visible.', 'success')
    
    return redirect(url_for('admin.ratings'))


# ============== SHOPS MANAGEMENT ==============

@admin_bp.route('/shops')
@login_required
@admin_required
def shops():
    """View all shops"""
    page = request.args.get('page', 1, type=int)
    
    shops = Shop.query.order_by(Shop.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/shops.html', shops=shops)


@admin_bp.route('/shop/<int:shop_id>')
@login_required
@admin_required
def shop_detail(shop_id):
    """View shop details"""
    shop = Shop.query.get_or_404(shop_id)
    
    # Recent orders
    orders = Order.query.filter_by(shop_id=shop.id)\
        .order_by(Order.created_at.desc()).limit(20).all()
    
    return render_template('admin/shop_detail.html', shop=shop, orders=orders)


# ============== DELIVERY PARTNERS MANAGEMENT ==============

@admin_bp.route('/delivery-partners')
@login_required
@admin_required
def delivery_partners():
    """View all delivery partners"""
    page = request.args.get('page', 1, type=int)
    
    partners = DeliveryPartner.query.order_by(DeliveryPartner.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    # Get real-time order statistics
    # Orders ready for pickup (waiting for delivery partner)
    ready_for_pickup = Order.query.filter(
        Order.status == OrderStatus.READY,
        Order.delivery_required == True,
        Order.delivery_partner_id == None
    ).count()
    
    # Orders being delivered (in transit)
    in_transit = Order.query.filter(
        Order.status.in_([OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY])
    ).count()
    
    # Active deliveries today
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    deliveries_today = Order.query.filter(
        Order.delivered_at >= today_start,
        Order.status == OrderStatus.DELIVERED
    ).count()
    
    # Online partners count
    online_partners = DeliveryPartner.query.filter_by(is_online=True, is_available=True).count()
    
    # Real-time orders needing delivery
    live_orders = Order.query.filter(
        Order.delivery_required == True,
        Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY])
    ).order_by(Order.created_at.desc()).limit(10).all()
    
    return render_template('admin/delivery_partners.html', 
                         partners=partners,
                         ready_for_pickup=ready_for_pickup,
                         in_transit=in_transit,
                         deliveries_today=deliveries_today,
                         online_partners=online_partners,
                         live_orders=live_orders)


@admin_bp.route('/delivery-partner/<int:partner_id>')
@login_required
@admin_required
def delivery_partner_detail(partner_id):
    """View delivery partner details"""
    partner = DeliveryPartner.query.get_or_404(partner_id)
    
    # Recent deliveries
    deliveries = Order.query.filter_by(delivery_partner_id=partner.id)\
        .order_by(Order.created_at.desc()).limit(20).all()
    
    return render_template('admin/delivery_partner_detail.html', 
                         partner=partner, deliveries=deliveries)


@admin_bp.route('/delivery-partner/<int:partner_id>/verify', methods=['POST'])
@login_required
@admin_required
def verify_delivery_partner(partner_id):
    """Verify a delivery partner"""
    partner = DeliveryPartner.query.get_or_404(partner_id)
    
    partner.is_verified = True
    partner.verified_at = datetime.now(timezone.utc)
    partner.background_check_passed = True
    
    db.session.commit()
    
    create_notification(
        partner.user_id,
        'Profile Verified',
        'Your delivery partner profile has been verified. You can now accept deliveries!',
        'system'
    )
    
    log_activity('delivery_partner_verified', entity_type='delivery_partner', entity_id=partner.id)
    flash('Delivery partner verified.', 'success')
    
    return redirect(url_for('admin.delivery_partner_detail', partner_id=partner_id))


# ============== AUDIT LOGS ==============

@admin_bp.route('/audit-logs')
@login_required
@admin_required
def audit_logs():
    """View audit logs"""
    page = request.args.get('page', 1, type=int)
    action_filter = request.args.get('action', '')
    
    query = AuditLog.query
    
    if action_filter:
        query = query.filter(AuditLog.action.ilike(f'%{action_filter}%'))
    
    logs = query.order_by(AuditLog.created_at.desc()).paginate(
        page=page, per_page=50, error_out=False
    )
    
    return render_template('admin/audit_logs.html', logs=logs)


# ============== SYSTEM SETTINGS ==============

@admin_bp.route('/settings', methods=['GET', 'POST'])
@login_required
@admin_required
def settings():
    """System settings"""
    if request.method == 'POST':
        # Update settings
        for key in request.form:
            if key.startswith('setting_'):
                setting_key = key.replace('setting_', '')
                value = request.form.get(key)
                
                setting = SystemSetting.query.filter_by(key=setting_key).first()
                if setting:
                    setting.value = value
                    setting.updated_by = current_user.id
                else:
                    setting = SystemSetting(
                        key=setting_key,
                        value=value,
                        updated_by=current_user.id
                    )
                    db.session.add(setting)
        
        db.session.commit()
        
        log_activity('settings_updated')
        flash('Settings saved.', 'success')
        return redirect(url_for('admin.settings'))
    
    settings = SystemSetting.query.all()
    return render_template('admin/settings.html', settings=settings)


# ============== ANNOUNCEMENTS ==============

@admin_bp.route('/announcements')
@login_required
@admin_required
def announcements():
    """View announcements"""
    announcements = Announcement.query.order_by(Announcement.created_at.desc()).all()
    return render_template('admin/announcements.html', announcements=announcements)


@admin_bp.route('/announcements/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_announcement():
    """Create a new announcement"""
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        target_roles = request.form.getlist('target_roles')
        
        if not title or not content:
            flash('Title and content are required.', 'danger')
            return render_template('admin/create_announcement.html')
        
        announcement = Announcement(
            title=title,
            content=content,
            target_roles=','.join(target_roles) if target_roles else None,
            is_active=True,
            created_by=current_user.id
        )
        
        db.session.add(announcement)
        db.session.commit()
        
        log_activity('announcement_created', entity_type='announcement', entity_id=announcement.id)
        flash('Announcement created.', 'success')
        return redirect(url_for('admin.announcements'))
    
    return render_template('admin/create_announcement.html', UserRole=UserRole)


@admin_bp.route('/analytics')
@login_required
@admin_required
def analytics():
    """Analytics dashboard"""
    # Date ranges
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    last_7_days = today - timedelta(days=7)
    last_30_days = today - timedelta(days=30)
    
    # Orders by status
    order_stats = db.session.query(
        Order.status, func.count(Order.id)
    ).group_by(Order.status).all()
    
    # Daily orders for last 7 days
    daily_orders = db.session.query(
        func.date(Order.created_at), func.count(Order.id)
    ).filter(Order.created_at >= last_7_days)\
        .group_by(func.date(Order.created_at)).all()
    
    # Revenue by day for last 30 days
    daily_revenue = db.session.query(
        func.date(Order.delivered_at), func.sum(Order.total_amount)
    ).filter(
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= last_30_days
    ).group_by(func.date(Order.delivered_at)).all()
    
    # Top shops
    top_shops = db.session.query(
        Shop, func.count(Order.id).label('order_count')
    ).join(Order, Shop.id == Order.shop_id)\
        .filter(Order.status == OrderStatus.DELIVERED)\
        .group_by(Shop.id)\
        .order_by(func.count(Order.id).desc())\
        .limit(10).all()
    
    # Top delivery partners
    top_partners = db.session.query(
        DeliveryPartner, func.count(Order.id).label('delivery_count')
    ).join(Order, DeliveryPartner.id == Order.delivery_partner_id)\
        .filter(Order.status == OrderStatus.DELIVERED)\
        .group_by(DeliveryPartner.id)\
        .order_by(func.count(Order.id).desc())\
        .limit(10).all()
    
    return render_template('admin/analytics.html',
                         order_stats=order_stats,
                         daily_orders=daily_orders,
                         daily_revenue=daily_revenue,
                         top_shops=top_shops,
                         top_partners=top_partners)
