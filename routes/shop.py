"""
Shop Owner Routes
Handles order management, printing operations, earnings
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request, send_file, current_app
from flask_login import login_required, current_user
from datetime import datetime, timedelta, timezone
import os

from models import (
    db, User, UserRole, Order, OrderFile, OrderStatus, DeliveryType,
    Shop, ShopAvailability, Payment, Rating, Notification, DeliveryPartner,
    WalletTransaction, AccountStatus, Gender
)
from utils import (
    shop_owner_required, log_activity, create_notification, 
    add_wallet_transaction, format_currency, calculate_platform_commission
)
from config import Config

shop_bp = Blueprint('shop', __name__)


@shop_bp.route('/dashboard')
@login_required
@shop_owner_required
def dashboard():
    """Shop owner dashboard"""
    # Get or create shop
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if not shop:
        flash('Please complete your shop setup first.', 'warning')
        return redirect(url_for('shop.setup'))
    
    # Get today's orders
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Get pending orders count
    pending_orders_count = Order.query.filter(
        Order.shop_id == shop.id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.ACCEPTED])
    ).count()
    
    # Get pending orders list (incoming orders)
    incoming_orders = Order.query.filter(
        Order.shop_id == shop.id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.ACCEPTED])
    ).order_by(Order.priority_score.desc()).all()
    
    # Get orders in progress (printing)
    printing_orders_count = Order.query.filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.PRINTING
    ).count()
    
    # Get ready orders
    ready_orders = Order.query.filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.READY
    ).all()
    
    # Completed today
    completed_today = Order.query.filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).count()
    
    # Today's earnings
    today_earnings = db.session.query(db.func.sum(Order.shop_earnings)).filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).scalar() or 0
    
    # Unread notifications
    unread_notifications = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()
    
    # Build stats dictionary for template
    stats = {
        'pending_orders': pending_orders_count,
        'printing_orders': printing_orders_count,
        'completed_today': completed_today,
        'today_earnings': today_earnings
    }
    
    return render_template('shop/dashboard.html',
                         shop=shop,
                         stats=stats,
                         incoming_orders=incoming_orders,
                         ready_orders=ready_orders,
                         unread_notifications=unread_notifications)


@shop_bp.route('/setup', methods=['GET', 'POST'])
@login_required
@shop_owner_required
def setup():
    """Shop setup/edit"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if request.method == 'POST':
        shop_name = request.form.get('shop_name', '').strip()
        description = request.form.get('description', '').strip()
        address = request.form.get('address', '').strip()
        city = request.form.get('city', '').strip()
        state = request.form.get('state', '').strip()
        pincode = request.form.get('pincode', '').strip()
        
        supports_color = request.form.get('supports_color', 'no') == 'yes'
        supports_binding = request.form.get('supports_binding', 'no') == 'yes'
        supports_rush = request.form.get('supports_rush', 'no') == 'yes'
        
        if not all([shop_name, address, city, state, pincode]):
            flash('Please fill all required fields.', 'danger')
            return render_template('shop/setup.html', shop=shop)
        
        if shop:
            shop.shop_name = shop_name
            shop.description = description
            shop.address = address
            shop.city = city
            shop.state = state
            shop.pincode = pincode
            shop.supports_color_printing = supports_color
            shop.supports_spiral_binding = supports_binding
            shop.supports_rush_orders = supports_rush
        else:
            shop = Shop(
                owner_id=current_user.id,
                shop_name=shop_name,
                description=description,
                address=address,
                city=city,
                state=state,
                pincode=pincode,
                supports_color_printing=supports_color,
                supports_spiral_binding=supports_binding,
                supports_rush_orders=supports_rush,
                availability=ShopAvailability.OPEN
            )
            db.session.add(shop)
        
        db.session.commit()
        
        log_activity('shop_setup', entity_type='shop', entity_id=shop.id)
        flash('Shop details saved successfully!', 'success')
        return redirect(url_for('shop.dashboard'))
    
    return render_template('shop/setup.html', shop=shop)


@shop_bp.route('/availability', methods=['POST'])
@login_required
@shop_owner_required
def set_availability():
    """Set shop availability"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    
    availability = request.form.get('availability', 'open')
    
    try:
        shop.availability = ShopAvailability(availability)
        db.session.commit()
        
        log_activity('shop_availability_changed', entity_type='shop', 
                    entity_id=shop.id, details={'status': availability})
        flash(f'Shop availability updated to: {availability.replace("_", " ").title()}', 'success')
    except ValueError:
        flash('Invalid availability status.', 'danger')
    
    return redirect(url_for('shop.dashboard'))


@shop_bp.route('/toggle-availability', methods=['POST'])
@login_required
@shop_owner_required
def toggle_availability():
    """Toggle shop availability between online and offline"""
    from flask import jsonify
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    
    # Toggle between OPEN and CLOSED
    if shop.availability == ShopAvailability.OPEN:
        shop.availability = ShopAvailability.CLOSED
    else:
        shop.availability = ShopAvailability.OPEN
    
    db.session.commit()
    
    log_activity('shop_availability_toggled', entity_type='shop', 
                entity_id=shop.id, details={'status': shop.availability.value})
    
    return jsonify({
        'success': True,
        'availability': shop.availability.value
    })


@shop_bp.route('/orders')
@login_required
@shop_owner_required
def orders():
    """All orders for the shop"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if not shop:
        flash('Please complete your shop setup first.', 'warning')
        return redirect(url_for('shop.setup'))
    
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    delivery_filter = request.args.get('delivery_type', '')
    
    query = Order.query.filter_by(shop_id=shop.id)
    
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
    
    orders = query.order_by(Order.priority_score.desc(), Order.created_at.desc())\
        .paginate(page=page, per_page=Config.ORDERS_PER_PAGE, error_out=False)
    
    return render_template('shop/orders.html', 
                         orders=orders,
                         OrderStatus=OrderStatus,
                         DeliveryType=DeliveryType)


@shop_bp.route('/incoming-orders')
@login_required
@shop_owner_required
def incoming_orders():
    """New orders waiting to be accepted"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if not shop:
        return redirect(url_for('shop.setup'))
    
    # Get filter parameters
    city_filter = request.args.get('city', '').strip()
    pincode_filter = request.args.get('pincode', '').strip()
    delivery_type_filter = request.args.get('delivery_type', '').strip()
    page = request.args.get('page', 1, type=int)
    
    # Base query - paid orders that are either:
    # 1. Not yet assigned to any shop (shop_id is None) - pool orders
    # 2. Directly assigned to THIS shop by customer (shop_id == this shop's id)
    query = Order.query.filter(
        Order.status == OrderStatus.PAID,
        db.or_(
            Order.shop_id == None,
            Order.shop_id == shop.id
        )
    )
    
    # Filter by city (customer's city or delivery city)
    if city_filter:
        query = query.join(User, Order.customer_id == User.id).filter(
            db.or_(
                Order.delivery_city.ilike(f'%{city_filter}%'),
                User.city.ilike(f'%{city_filter}%')
            )
        )
    else:
        # By default, prioritize orders from the same city as the shop
        query = query.join(User, Order.customer_id == User.id).filter(
            db.or_(
                Order.delivery_city.ilike(f'%{shop.city}%'),
                User.city.ilike(f'%{shop.city}%'),
                Order.delivery_pincode.like(f'{shop.pincode[:3]}%'),
                User.pincode.like(f'{shop.pincode[:3]}%')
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
    
    # Check shop capabilities
    if not shop.supports_color_printing:
        query = query.filter(Order.color_printing == False)
    if not shop.supports_spiral_binding:
        query = query.filter(Order.spiral_binding == False)
    if not shop.supports_rush_orders:
        query = query.filter(Order.delivery_type != DeliveryType.RUSH)
    
    orders = query.order_by(Order.priority_score.desc(), Order.created_at.desc())\
        .paginate(page=page, per_page=12, error_out=False)
    
    return render_template('shop/incoming_orders.html', orders=orders, shop=shop)


@shop_bp.route('/order/<int:order_id>/accept', methods=['POST'])
@login_required
@shop_owner_required
def accept_order(order_id):
    """Accept an incoming order"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.get_or_404(order_id)
    
    # Check if order can be accepted
    # Order must be PAID status and either:
    # 1. Not assigned to any shop (shop_id is None) - pool order
    # 2. Already assigned to THIS shop (shop_id == shop.id) - direct order from customer
    if order.status != OrderStatus.PAID:
        flash('This order cannot be accepted. Order is not in PAID status.', 'danger')
        return redirect(url_for('shop.incoming_orders'))
    
    if order.shop_id is not None and order.shop_id != shop.id:
        flash('This order is assigned to another shop.', 'danger')
        return redirect(url_for('shop.incoming_orders'))
    
    # Check shop availability
    if shop.availability != ShopAvailability.OPEN:
        flash('Your shop is not available. Please update availability first.', 'warning')
        return redirect(url_for('shop.dashboard'))
    
    # Assign shop if not already assigned
    if order.shop_id is None:
        order.shop_id = shop.id
    
    order.status = OrderStatus.ACCEPTED
    order.accepted_at = datetime.now(timezone.utc)
    
    # Calculate shop earnings
    commission = calculate_platform_commission(order.printing_cost + order.binding_cost)
    order.platform_commission = commission
    order.shop_earnings = (order.printing_cost + order.binding_cost) - commission
    
    shop.total_orders += 1
    
    db.session.commit()
    
    # Notify customer
    create_notification(
        order.customer_id,
        'Order Accepted',
        f'Your order {order.order_number} has been accepted by {shop.shop_name}.',
        'order',
        order.id
    )
    
    log_activity('order_accepted', entity_type='order', entity_id=order.id)
    flash(f'Order {order.order_number} accepted successfully!', 'success')
    
    return redirect(url_for('shop.order_detail', order_id=order_id))


@shop_bp.route('/order/<int:order_id>')
@login_required
@shop_owner_required
def order_detail(order_id):
    """View order details"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    return render_template('shop/order_detail.html', order=order)


@shop_bp.route('/order/<int:order_id>/file/<int:file_id>/download')
@login_required
@shop_owner_required
def download_file(order_id, file_id):
    """Download a file for printing"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    order_file = OrderFile.query.filter_by(id=file_id, order_id=order.id).first_or_404()
    
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], order_file.stored_filename)
    
    if not os.path.exists(file_path):
        flash('File not found.', 'danger')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    log_activity('file_downloaded', entity_type='order_file', entity_id=file_id,
                details={'order_id': order_id})
    
    return send_file(file_path, 
                    download_name=order_file.original_filename,
                    as_attachment=True)


@shop_bp.route('/order/<int:order_id>/start-printing', methods=['POST'])
@login_required
@shop_owner_required
def start_printing(order_id):
    """Mark order as printing started"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    if order.status != OrderStatus.ACCEPTED:
        flash('Cannot start printing for this order.', 'danger')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    order.status = OrderStatus.PRINTING
    db.session.commit()
    
    create_notification(
        order.customer_id,
        'Printing Started',
        f'Your order {order.order_number} is now being printed.',
        'order',
        order.id
    )
    
    log_activity('printing_started', entity_type='order', entity_id=order.id)
    flash('Order marked as printing!', 'success')
    
    return redirect(url_for('shop.order_detail', order_id=order_id))


@shop_bp.route('/order/<int:order_id>/mark-ready', methods=['POST'])
@login_required
@shop_owner_required
def mark_ready(order_id):
    """Mark order as ready for pickup/delivery"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    if order.status != OrderStatus.PRINTING:
        flash('Cannot mark this order as ready.', 'danger')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    remarks = request.form.get('remarks', '').strip()
    
    order.status = OrderStatus.READY
    order.printed_at = datetime.now(timezone.utc)
    order.shop_remarks = remarks
    
    db.session.commit()
    
    # Notify customer
    if order.delivery_required:
        msg = f'Your order {order.order_number} is ready and will be picked up for delivery soon.'
    else:
        msg = f'Your order {order.order_number} is ready for pickup at {shop.shop_name}.'
    
    create_notification(
        order.customer_id,
        'Order Ready',
        msg,
        'order',
        order.id
    )
    
    log_activity('order_ready', entity_type='order', entity_id=order.id)
    flash('Order marked as ready!', 'success')
    
    return redirect(url_for('shop.order_detail', order_id=order_id))


@shop_bp.route('/order/<int:order_id>/hand-to-delivery', methods=['POST'])
@login_required
@shop_owner_required
def hand_to_delivery(order_id):
    """Mark order as handed to delivery partner"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    if order.status != OrderStatus.READY:
        flash('Order is not ready for handover.', 'danger')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    if not order.delivery_partner_id:
        flash('No delivery partner assigned to this order.', 'danger')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    order.status = OrderStatus.PICKED_UP
    order.picked_up_at = datetime.now(timezone.utc)
    
    db.session.commit()
    
    create_notification(
        order.customer_id,
        'Order Picked Up',
        f'Your order {order.order_number} has been picked up for delivery.',
        'order',
        order.id
    )
    
    log_activity('order_handed_to_delivery', entity_type='order', entity_id=order.id)
    flash('Order handed to delivery partner!', 'success')
    
    return redirect(url_for('shop.order_detail', order_id=order_id))


@shop_bp.route('/earnings')
@login_required
@shop_owner_required
def earnings():
    """Earnings dashboard"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if not shop:
        return redirect(url_for('shop.setup'))
    
    # Today's earnings
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    today_earnings = db.session.query(db.func.sum(Order.shop_earnings)).filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= today_start
    ).scalar() or 0
    
    # This week's earnings
    week_start = today_start - timedelta(days=today_start.weekday())
    
    week_earnings = db.session.query(db.func.sum(Order.shop_earnings)).filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= week_start
    ).scalar() or 0
    
    # This month's earnings
    month_start = today_start.replace(day=1)
    
    month_earnings = db.session.query(db.func.sum(Order.shop_earnings)).filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.DELIVERED,
        Order.delivered_at >= month_start
    ).scalar() or 0
    
    # Total earnings
    total_earnings = shop.total_earnings
    
    # Recent completed orders
    recent_orders = Order.query.filter(
        Order.shop_id == shop.id,
        Order.status == OrderStatus.DELIVERED
    ).order_by(Order.delivered_at.desc()).limit(20).all()
    
    return render_template('shop/earnings.html',
                         shop=shop,
                         today_earnings=today_earnings,
                         week_earnings=week_earnings,
                         month_earnings=month_earnings,
                         total_earnings=total_earnings,
                         recent_orders=recent_orders)


@shop_bp.route('/order-history')
@login_required
@shop_owner_required
def order_history():
    """Complete order history"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if not shop:
        return redirect(url_for('shop.setup'))
    
    page = request.args.get('page', 1, type=int)
    
    orders = Order.query.filter_by(shop_id=shop.id)\
        .order_by(Order.created_at.desc())\
        .paginate(page=page, per_page=Config.ORDERS_PER_PAGE, error_out=False)
    
    return render_template('shop/order_history.html', orders=orders)


@shop_bp.route('/notifications')
@login_required
@shop_owner_required
def notifications():
    """View notifications"""
    notifications = Notification.query.filter_by(user_id=current_user.id)\
        .order_by(Notification.created_at.desc()).limit(50).all()
    
    for notif in notifications:
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(timezone.utc)
    db.session.commit()
    
    return render_template('shop/notifications.html', notifications=notifications)


@shop_bp.route('/ratings')
@login_required
@shop_owner_required
def ratings():
    """View ratings received"""
    ratings = Rating.query.filter_by(
        ratee_id=current_user.id,
        rating_type='shop',
        is_visible=True
    ).order_by(Rating.created_at.desc()).all()
    
    return render_template('shop/ratings.html', ratings=ratings)


@shop_bp.route('/order/<int:order_id>/download-all')
@login_required
@shop_owner_required
def download_all_files(order_id):
    """Download all files for an order as a zip"""
    import zipfile
    import io
    
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    # Create in-memory zip file
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for file in order.files:
            file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], file.file_path)
            if os.path.exists(file_path):
                zf.write(file_path, file.original_filename)
    
    memory_file.seek(0)
    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'order_{order.order_number}_files.zip'
    )


@shop_bp.route('/order/<int:order_id>/remarks', methods=['POST'])
@login_required
@shop_owner_required
def update_order_remarks(order_id):
    """Update shop remarks for an order"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    order.shop_remarks = request.form.get('shop_remarks', '')
    order.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    
    flash('Notes updated successfully!', 'success')
    return redirect(url_for('shop.order_detail', order_id=order_id))


@shop_bp.route('/order/<int:order_id>/reject', methods=['POST'])
@login_required
@shop_owner_required
def reject_order(order_id):
    """Reject an order"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    if order.status not in [OrderStatus.PAID, OrderStatus.ACCEPTED]:
        flash('This order cannot be rejected.', 'error')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    reject_reason = request.form.get('reject_reason', 'other')
    reject_notes = request.form.get('reject_notes', '')
    
    # Unassign from shop
    order.shop_id = None
    order.status = OrderStatus.PAID  # Reset to paid for reassignment
    order.shop_remarks = f"Rejected by shop. Reason: {reject_reason}. {reject_notes}"
    order.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    
    # Notify customer
    create_notification(
        order.customer_id,
        'Order Shop Changed',
        f'Your order {order.order_number} is being reassigned to another shop.',
        'order',
        order.id
    )
    
    log_activity('order_rejected', entity_type='order', entity_id=order.id)
    flash('Order rejected. It will be reassigned to another shop.', 'info')
    
    return redirect(url_for('shop.dashboard'))


@shop_bp.route('/order/<int:order_id>/complete-pickup', methods=['POST'])
@login_required
@shop_owner_required
def complete_pickup(order_id):
    """Complete a self-pickup order"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first_or_404()
    order = Order.query.filter_by(id=order_id, shop_id=shop.id).first_or_404()
    
    if order.status != OrderStatus.READY:
        flash('This order is not ready for pickup.', 'error')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    if order.delivery_required:
        flash('This order requires delivery, not pickup.', 'error')
        return redirect(url_for('shop.order_detail', order_id=order_id))
    
    order.status = OrderStatus.DELIVERED
    order.delivered_at = datetime.now(timezone.utc)
    order.updated_at = datetime.now(timezone.utc)
    
    # Add earnings to shop wallet
    if order.shop_earnings > 0:
        add_wallet_transaction(
            shop.owner_id,
            order.shop_earnings,
            'credit',
            f'Earnings from order {order.order_number}',
            order_id=order.id
        )
    
    db.session.commit()
    
    # Notify customer
    create_notification(
        order.customer_id,
        'Order Completed',
        f'Your order {order.order_number} has been picked up successfully!',
        'order',
        order.id
    )
    
    log_activity('order_pickup_completed', entity_type='order', entity_id=order.id)
    flash('Order pickup completed!', 'success')
    
    return redirect(url_for('shop.order_detail', order_id=order_id))

