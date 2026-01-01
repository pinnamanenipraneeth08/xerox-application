"""
Delivery Partner Routes
Handles gig selection, delivery management, earnings
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from datetime import datetime, timedelta, timezone

from models import (
    db, User, UserRole, Order, OrderStatus, DeliveryType, DeliveryPartner,
    Shop, Rating, Notification, WalletTransaction, AccountStatus, Gender
)
from utils import (
    delivery_partner_required, log_activity, create_notification,
    add_wallet_transaction, format_currency
)
from config import Config

delivery_bp = Blueprint('delivery', __name__)


@delivery_bp.route('/dashboard')
@login_required
@delivery_partner_required
def dashboard():
    """Delivery partner dashboard"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        flash('Please complete your profile setup first.', 'warning')
        return redirect(url_for('delivery.setup'))
    
    # Today's stats
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    today_deliveries = Order.query.filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).count()
    
    today_earnings = db.session.query(db.func.sum(Order.delivery_earnings)).filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).scalar() or 0
    
    # Active deliveries (assigned to this partner)
    active_deliveries = Order.query.filter(
        Order.delivery_partner_id == partner.id,
        Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY])
    ).all()
    
    # Get the first active delivery for the prominent display
    active_delivery = active_deliveries[0] if active_deliveries else None
    
    # Available gigs (orders ready for pickup, not assigned to any delivery partner)
    available_gigs = []
    if partner.is_verified and partner.is_online and partner.is_available:
        gig_query = Order.query.join(User, Order.customer_id == User.id).filter(
            Order.status == OrderStatus.READY,
            Order.delivery_required == True,
            Order.delivery_partner_id == None
        )
        
        # Filter by delivery partner's city if available
        if current_user.city:
            gig_query = gig_query.filter(
                db.or_(
                    Order.delivery_city.ilike(f'%{current_user.city}%'),
                    User.city.ilike(f'%{current_user.city}%')
                )
            )
        
        all_gigs = gig_query.order_by(Order.priority_score.desc()).limit(10).all()
        
        # Filter by gender matching
        available_gigs = [
            order for order in all_gigs 
            if partner.can_deliver_to(order.customer.gender)
        ]
    
    # Unread notifications
    unread_notifications = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()
    
    # Build stats dictionary for template
    stats = {
        'active_delivery': len(active_deliveries),
        'completed_today': today_deliveries,
        'today_earnings': today_earnings
    }
    
    return render_template('delivery/dashboard.html',
                         partner=partner,
                         stats=stats,
                         today_deliveries=today_deliveries,
                         today_earnings=today_earnings,
                         active_deliveries=active_deliveries,
                         active_delivery=active_delivery,
                         available_gigs=available_gigs,
                         unread_notifications=unread_notifications)


@delivery_bp.route('/setup', methods=['GET', 'POST'])
@login_required
@delivery_partner_required
def setup():
    """Delivery partner profile setup"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if request.method == 'POST':
        vehicle_type = request.form.get('vehicle_type', '').strip()
        vehicle_number = request.form.get('vehicle_number', '').strip()
        license_number = request.form.get('license_number', '').strip()
        id_proof_type = request.form.get('id_proof_type', '').strip()
        id_proof_number = request.form.get('id_proof_number', '').strip()
        
        if partner:
            partner.vehicle_type = vehicle_type
            partner.vehicle_number = vehicle_number
            partner.license_number = license_number
            partner.id_proof_type = id_proof_type
            partner.id_proof_number = id_proof_number
        else:
            partner = DeliveryPartner(
                user_id=current_user.id,
                vehicle_type=vehicle_type,
                vehicle_number=vehicle_number,
                license_number=license_number,
                id_proof_type=id_proof_type,
                id_proof_number=id_proof_number,
                is_available=True,
                is_online=False
            )
            db.session.add(partner)
        
        db.session.commit()
        
        log_activity('delivery_partner_setup', entity_type='delivery_partner', entity_id=partner.id)
        flash('Profile saved successfully!', 'success')
        return redirect(url_for('delivery.dashboard'))
    
    return render_template('delivery/setup.html', partner=partner)


@delivery_bp.route('/toggle-online', methods=['POST'])
@login_required
@delivery_partner_required
def toggle_online():
    """Toggle online status"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    
    if not partner.is_verified:
        flash('Your profile is not verified yet. Please wait for admin approval.', 'warning')
        return redirect(url_for('delivery.dashboard'))
    
    partner.is_online = not partner.is_online
    db.session.commit()
    
    status = 'online' if partner.is_online else 'offline'
    log_activity('delivery_partner_status_change', details={'status': status})
    flash(f'You are now {status}!', 'success')
    
    return redirect(url_for('delivery.dashboard'))


@delivery_bp.route('/toggle-availability', methods=['POST'])
@login_required
@delivery_partner_required
def toggle_availability():
    """Toggle availability for new orders"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    
    partner.is_available = not partner.is_available
    db.session.commit()
    
    status = 'available' if partner.is_available else 'not available'
    flash(f'You are now {status} for new orders!', 'success')
    
    return redirect(url_for('delivery.dashboard'))


@delivery_bp.route('/gigs')
@login_required
@delivery_partner_required
def gigs():
    """Available delivery gigs"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        return redirect(url_for('delivery.setup'))
    
    if not partner.is_verified:
        flash('Your profile is not verified yet. Please wait for admin approval.', 'warning')
        return render_template('delivery/gigs.html', available_gigs=[], partner=partner)
    
    if not partner.is_online or not partner.is_available:
        flash('Go online and set yourself as available to see delivery gigs.', 'info')
        return render_template('delivery/gigs.html', available_gigs=[], partner=partner)
    
    # Get filter parameters
    city_filter = request.args.get('city', '').strip()
    pincode_filter = request.args.get('pincode', '').strip()
    delivery_type_filter = request.args.get('delivery_type', '').strip()
    
    # Base query - orders ready for delivery without assigned delivery partner
    query = Order.query.join(User, Order.customer_id == User.id).filter(
        Order.status == OrderStatus.READY,
        Order.delivery_required == True,
        Order.delivery_partner_id == None
    )
    
    # Filter by city
    if city_filter:
        query = query.filter(
            db.or_(
                Order.delivery_city.ilike(f'%{city_filter}%'),
                User.city.ilike(f'%{city_filter}%')
            )
        )
    elif current_user.city:
        # Default: show orders from delivery partner's city
        query = query.filter(
            db.or_(
                Order.delivery_city.ilike(f'%{current_user.city}%'),
                User.city.ilike(f'%{current_user.city}%')
            )
        )
    
    # Filter by pincode
    if pincode_filter:
        query = query.filter(
            db.or_(
                Order.delivery_pincode.ilike(f'%{pincode_filter}%'),
                User.pincode.ilike(f'%{pincode_filter}%')
            )
        )
    
    # Filter by delivery type
    if delivery_type_filter:
        try:
            query = query.filter(Order.delivery_type == DeliveryType(delivery_type_filter))
        except ValueError:
            pass
    
    available_gigs = query.order_by(Order.priority_score.desc()).all()
    
    # Filter by gender matching
    matching_gigs = [
        order for order in available_gigs 
        if partner.can_deliver_to(order.customer.gender)
    ]
    
    return render_template('delivery/gigs.html', 
                         available_gigs=matching_gigs,
                         partner=partner)


@delivery_bp.route('/gig/<int:order_id>/accept', methods=['POST'])
@login_required
@delivery_partner_required
def accept_gig(order_id):
    """Accept a delivery gig"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    order = Order.query.get_or_404(order_id)
    
    # Validate
    if order.status != OrderStatus.READY or order.delivery_partner_id is not None:
        flash('This delivery is no longer available.', 'danger')
        return redirect(url_for('delivery.gigs'))
    
    if not partner.is_verified or not partner.is_online or not partner.is_available:
        flash('You cannot accept gigs in your current status.', 'danger')
        return redirect(url_for('delivery.gigs'))
    
    # Check gender matching
    if not partner.can_deliver_to(order.customer.gender):
        flash('You cannot accept this delivery due to safety guidelines.', 'danger')
        return redirect(url_for('delivery.gigs'))
    
    # Assign delivery partner
    order.delivery_partner_id = partner.id
    
    # Calculate delivery earnings
    order.delivery_earnings = order.delivery_cost * 0.8  # 80% to delivery partner
    
    partner.total_deliveries += 1
    
    db.session.commit()
    
    # Notify customer
    create_notification(
        order.customer_id,
        'Delivery Partner Assigned',
        f'A delivery partner has been assigned to your order {order.order_number}.',
        'delivery',
        order.id
    )
    
    # Notify shop
    create_notification(
        order.shop.owner_id,
        'Delivery Partner Assigned',
        f'A delivery partner is assigned for order {order.order_number}.',
        'delivery',
        order.id
    )
    
    log_activity('gig_accepted', entity_type='order', entity_id=order.id)
    flash(f'Delivery for order {order.order_number} accepted!', 'success')
    
    return redirect(url_for('delivery.delivery_detail', order_id=order.id))


@delivery_bp.route('/delivery/<int:order_id>')
@login_required
@delivery_partner_required
def delivery_detail(order_id):
    """View delivery details"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, delivery_partner_id=partner.id).first_or_404()
    
    return render_template('delivery/delivery_detail.html', order=order, partner=partner)


@delivery_bp.route('/delivery/<int:order_id>/picked-up', methods=['POST'])
@login_required
@delivery_partner_required
def mark_picked_up(order_id):
    """Mark order as picked up from shop"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, delivery_partner_id=partner.id).first_or_404()
    
    if order.status != OrderStatus.READY:
        flash('Cannot update this delivery.', 'danger')
        return redirect(url_for('delivery.delivery_detail', order_id=order_id))
    
    order.status = OrderStatus.PICKED_UP
    order.picked_up_at = datetime.now(timezone.utc)
    
    db.session.commit()
    
    create_notification(
        order.customer_id,
        'Order Picked Up',
        f'Your order {order.order_number} has been picked up for delivery.',
        'delivery',
        order.id
    )
    
    log_activity('delivery_picked_up', entity_type='order', entity_id=order.id)
    flash('Order marked as picked up!', 'success')
    
    return redirect(url_for('delivery.delivery_detail', order_id=order_id))


@delivery_bp.route('/delivery/<int:order_id>/on-the-way', methods=['POST'])
@login_required
@delivery_partner_required
def mark_on_the_way(order_id):
    """Mark order as on the way"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, delivery_partner_id=partner.id).first_or_404()
    
    if order.status != OrderStatus.PICKED_UP:
        flash('Cannot update this delivery.', 'danger')
        return redirect(url_for('delivery.delivery_detail', order_id=order_id))
    
    order.status = OrderStatus.ON_THE_WAY
    
    # Generate delivery OTP for customer verification
    otp = order.generate_delivery_otp()
    
    db.session.commit()
    
    create_notification(
        order.customer_id,
        'Order On The Way',
        f'Your order {order.order_number} is on the way! Your delivery OTP is: {otp}',
        'delivery',
        order.id
    )
    
    log_activity('delivery_on_the_way', entity_type='order', entity_id=order.id)
    flash('Order marked as on the way!', 'success')
    
    return redirect(url_for('delivery.delivery_detail', order_id=order_id))


@delivery_bp.route('/delivery/<int:order_id>/deliver', methods=['POST'])
@login_required
@delivery_partner_required
def complete_delivery(order_id):
    """Complete delivery with OTP verification"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, delivery_partner_id=partner.id).first_or_404()
    
    if order.status != OrderStatus.ON_THE_WAY:
        flash('Cannot complete this delivery.', 'danger')
        return redirect(url_for('delivery.delivery_detail', order_id=order_id))
    
    otp = request.form.get('otp', '').strip()
    
    if not order.verify_delivery_otp(otp):
        flash('Invalid or expired OTP. Please try again.', 'danger')
        return redirect(url_for('delivery.delivery_detail', order_id=order_id))
    
    try:
        delivery_remarks = request.form.get('remarks', '').strip()
        
        order.status = OrderStatus.DELIVERED
        order.delivered_at = datetime.now(timezone.utc)
        order.delivery_remarks = delivery_remarks
        order.delivery_otp_verified = True
        
        # Credit earnings to delivery partner
        partner.completed_deliveries += 1
        partner.total_earnings += order.delivery_earnings or 0
        
        if order.delivery_earnings and order.delivery_earnings > 0:
            add_wallet_transaction(
                current_user.id,
                order.delivery_earnings,
                'credit',
                f'Delivery earnings for order {order.order_number}',
                order.order_number,
                auto_commit=False
            )
        
        # Update shop stats
        if order.shop:
            order.shop.completed_orders += 1
            order.shop.total_earnings += order.shop_earnings or 0
            
            if order.shop_earnings and order.shop_earnings > 0:
                add_wallet_transaction(
                    order.shop.owner_id,
                    order.shop_earnings,
                    'credit',
                    f'Shop earnings for order {order.order_number}',
                    order.order_number,
                    auto_commit=False
                )
        
        db.session.commit()
        
        create_notification(
            order.customer_id,
            'Order Delivered',
            f'Your order {order.order_number} has been delivered successfully!',
            'delivery',
            order.id
        )
        
        log_activity('delivery_completed', entity_type='order', entity_id=order.id)
        flash(f'Delivery completed! Earnings: {format_currency(order.delivery_earnings or 0)}', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error completing delivery: {str(e)}', 'danger')
        return redirect(url_for('delivery.delivery_detail', order_id=order_id))
    
    return redirect(url_for('delivery.dashboard'))


@delivery_bp.route('/active-deliveries')
@login_required
@delivery_partner_required
def active_deliveries():
    """View all active deliveries"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        return redirect(url_for('delivery.setup'))
    
    active = Order.query.filter(
        Order.delivery_partner_id == partner.id,
        Order.status.in_([OrderStatus.READY, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY])
    ).order_by(Order.priority_score.desc()).all()
    
    return render_template('delivery/active_deliveries.html', deliveries=active)


@delivery_bp.route('/earnings')
@login_required
@delivery_partner_required
def earnings():
    """Earnings dashboard"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        return redirect(url_for('delivery.setup'))
    
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)
    
    # Today's earnings
    today_earnings = db.session.query(db.func.sum(Order.delivery_earnings)).filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).scalar() or 0
    
    # Today's tips
    today_tips = db.session.query(db.func.sum(Order.tip_amount)).filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).scalar() or 0
    
    # Week's earnings
    week_earnings = db.session.query(db.func.sum(Order.delivery_earnings)).filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= week_start
    ).scalar() or 0
    
    # Month's earnings
    month_earnings = db.session.query(db.func.sum(Order.delivery_earnings)).filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= month_start
    ).scalar() or 0
    
    # Recent deliveries
    recent_deliveries = Order.query.filter(
        Order.delivery_partner_id == partner.id,
        Order.status == OrderStatus.DELIVERED
    ).order_by(Order.delivered_at.desc()).limit(20).all()
    
    return render_template('delivery/earnings.html',
                         partner=partner,
                         today_earnings=today_earnings,
                         today_tips=today_tips,
                         week_earnings=week_earnings,
                         month_earnings=month_earnings,
                         total_earnings=partner.total_earnings,
                         total_tips=partner.total_tips,
                         recent_deliveries=recent_deliveries)


@delivery_bp.route('/wallet')
@login_required
@delivery_partner_required
def wallet():
    """Wallet management"""
    transactions = WalletTransaction.query.filter_by(user_id=current_user.id)\
        .order_by(WalletTransaction.created_at.desc()).limit(50).all()
    
    return render_template('delivery/wallet.html',
                         transactions=transactions,
                         balance=current_user.wallet_balance)


@delivery_bp.route('/wallet/withdraw', methods=['POST'])
@login_required
@delivery_partner_required
def withdraw():
    """Withdraw funds from wallet"""
    amount = request.form.get('amount', type=float)
    
    if not amount or amount <= 0:
        flash('Please enter a valid amount.', 'danger')
        return redirect(url_for('delivery.wallet'))
    
    if amount > current_user.wallet_balance:
        flash('Insufficient balance.', 'danger')
        return redirect(url_for('delivery.wallet'))
    
    if amount < 100:
        flash('Minimum withdrawal amount is ₹100.', 'danger')
        return redirect(url_for('delivery.wallet'))
    
    # Process withdrawal (in production, integrate with payment gateway)
    add_wallet_transaction(
        current_user.id,
        amount,
        'withdrawal',
        'Wallet withdrawal'
    )
    
    log_activity('wallet_withdrawal', details={'amount': amount})
    flash(f'Withdrawal of {format_currency(amount)} initiated successfully!', 'success')
    
    return redirect(url_for('delivery.wallet'))


@delivery_bp.route('/delivery-history')
@login_required
@delivery_partner_required
def delivery_history():
    """Delivery history"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        return redirect(url_for('delivery.setup'))
    
    page = request.args.get('page', 1, type=int)
    
    deliveries = Order.query.filter_by(delivery_partner_id=partner.id)\
        .order_by(Order.created_at.desc())\
        .paginate(page=page, per_page=Config.ORDERS_PER_PAGE, error_out=False)
    
    return render_template('delivery/delivery_history.html', deliveries=deliveries)


@delivery_bp.route('/notifications')
@login_required
@delivery_partner_required
def notifications():
    """View notifications"""
    notifications = Notification.query.filter_by(user_id=current_user.id)\
        .order_by(Notification.created_at.desc()).limit(50).all()
    
    for notif in notifications:
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(timezone.utc)
    db.session.commit()
    
    return render_template('delivery/notifications.html', notifications=notifications)


@delivery_bp.route('/ratings')
@login_required
@delivery_partner_required
def ratings():
    """View ratings received"""
    ratings = Rating.query.filter_by(
        ratee_id=current_user.id,
        rating_type='delivery',
        is_visible=True
    ).order_by(Rating.created_at.desc()).all()
    
    return render_template('delivery/ratings.html', ratings=ratings)


@delivery_bp.route('/rate-customer/<int:order_id>', methods=['POST'])
@login_required
@delivery_partner_required
def rate_customer(order_id):
    """Rate customer after delivery"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, delivery_partner_id=partner.id).first_or_404()
    
    if order.status != OrderStatus.DELIVERED:
        flash('Cannot rate this order.', 'danger')
        return redirect(url_for('delivery.dashboard'))
    
    rating_value = request.form.get('rating', type=float)
    comment = request.form.get('comment', '').strip()
    
    if not rating_value or rating_value < 1 or rating_value > 5:
        flash('Please provide a valid rating (1-5).', 'danger')
        return redirect(url_for('delivery.delivery_detail', order_id=order_id))
    
    # Check if already rated
    existing_rating = Rating.query.filter_by(
        order_id=order.id,
        rater_id=current_user.id,
        rating_type='customer'
    ).first()
    
    if existing_rating:
        flash('You have already rated this customer.', 'info')
        return redirect(url_for('delivery.dashboard'))
    
    rating = Rating(
        order_id=order.id,
        rater_id=current_user.id,
        ratee_id=order.customer_id,
        rating=rating_value,
        comment=comment,
        rating_type='customer'
    )
    
    db.session.add(rating)
    order.customer.update_average_rating()
    db.session.commit()
    
    flash('Customer rated successfully!', 'success')
    return redirect(url_for('delivery.dashboard'))
