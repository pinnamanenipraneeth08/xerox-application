"""
API Routes
RESTful API endpoints for AJAX calls and integrations
"""

from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user
from datetime import datetime, timezone

from models import (
    db, User, UserRole, Order, OrderStatus, DeliveryType, DeliveryPartner,
    Shop, ShopAvailability, Notification, OrderFile
)
from utils import (
    role_required, log_activity, calculate_file_cost, calculate_order_total,
    get_available_shops, get_available_delivery_partners
)
from config import Config

api_bp = Blueprint('api', __name__)


@api_bp.route('/calculate-cost', methods=['POST'])
@login_required
def calculate_cost():
    """Calculate order cost based on configuration"""
    try:
        data = request.get_json()
        
        files = data.get('files', [])
        print_type = data.get('print_type', 'single_sided')
        spiral_binding = data.get('spiral_binding', False)
        delivery_type = data.get('delivery_type', 'standard')
        delivery_required = data.get('delivery_required', True)
        color_printing = data.get('color_printing', False)
        
        cost = calculate_order_total(
            files, print_type, spiral_binding, 
            delivery_type, delivery_required, color_printing
        )
        
        return jsonify({
            'success': True,
            'cost': cost
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400


@api_bp.route('/order/<int:order_id>/status')
@login_required
def get_order_status(order_id):
    """Get order status for tracking"""
    order = Order.query.get_or_404(order_id)
    
    # Verify access
    if current_user.role == UserRole.CUSTOMER and order.customer_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if current_user.role == UserRole.SHOP_OWNER:
        shop = Shop.query.filter_by(owner_id=current_user.id).first()
        if not shop or order.shop_id != shop.id:
            return jsonify({'error': 'Unauthorized'}), 403
    
    if current_user.role == UserRole.DELIVERY_PARTNER:
        partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
        if not partner or order.delivery_partner_id != partner.id:
            return jsonify({'error': 'Unauthorized'}), 403
    
    return jsonify({
        'order_number': order.order_number,
        'status': order.status.value,
        'created_at': order.created_at.isoformat(),
        'paid_at': order.paid_at.isoformat() if order.paid_at else None,
        'accepted_at': order.accepted_at.isoformat() if order.accepted_at else None,
        'printed_at': order.printed_at.isoformat() if order.printed_at else None,
        'picked_up_at': order.picked_up_at.isoformat() if order.picked_up_at else None,
        'delivered_at': order.delivered_at.isoformat() if order.delivered_at else None,
        'expected_delivery_at': order.expected_delivery_at.isoformat() if order.expected_delivery_at else None,
        'delivery_required': order.delivery_required,
        'shop_name': order.shop.shop_name if order.shop else None,
        'delivery_partner_name': order.delivery_partner.user.get_full_name() if order.delivery_partner else None
    })


@api_bp.route('/notifications')
@login_required
def get_notifications():
    """Get user notifications"""
    notifications = Notification.query.filter_by(user_id=current_user.id)\
        .order_by(Notification.created_at.desc()).limit(20).all()
    
    return jsonify({
        'notifications': [{
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.notification_type,
            'is_read': n.is_read,
            'created_at': n.created_at.isoformat()
        } for n in notifications],
        'unread_count': sum(1 for n in notifications if not n.is_read)
    })


@api_bp.route('/notifications/mark-read', methods=['POST'])
@login_required
def mark_notifications_read():
    """Mark notifications as read"""
    data = request.get_json()
    notification_ids = data.get('ids', [])
    
    if notification_ids:
        Notification.query.filter(
            Notification.id.in_(notification_ids),
            Notification.user_id == current_user.id
        ).update({
            'is_read': True,
            'read_at': datetime.now(timezone.utc)
        }, synchronize_session=False)
    else:
        # Mark all as read
        Notification.query.filter_by(user_id=current_user.id, is_read=False).update({
            'is_read': True,
            'read_at': datetime.now(timezone.utc)
        }, synchronize_session=False)
    
    db.session.commit()
    
    return jsonify({'success': True})


@api_bp.route('/shops/search')
@login_required
def search_shops():
    """Search for available shops by location"""
    location = request.args.get('location', '').strip()
    
    if not location:
        return jsonify({'shops': [], 'message': 'Please provide a location'})
    
    # Search by city or pincode
    query = Shop.query.filter(
        Shop.availability != ShopAvailability.CLOSED,
        db.or_(
            Shop.city.ilike(f'%{location}%'),
            Shop.pincode.ilike(f'%{location}%'),
            Shop.address.ilike(f'%{location}%')
        )
    ).order_by(
        db.case(
            (Shop.availability == ShopAvailability.OPEN, 1),
            (Shop.availability == ShopAvailability.TEMPORARILY_UNAVAILABLE, 2),
            else_=3
        )
    ).limit(10)
    
    shops = query.all()
    
    return jsonify({
        'shops': [{
            'id': s.id,
            'shop_name': s.shop_name,
            'address': s.address,
            'city': s.city,
            'pincode': s.pincode,
            'availability': s.availability.value,
            'supports_color': s.supports_color_printing,
            'supports_binding': s.supports_spiral_binding,
            'supports_rush': s.supports_rush_orders,
            'price_bw': s.price_per_page_bw or 2,
            'price_color': s.price_per_page_color or 10,
            'rating': s.average_rating or 0
        } for s in shops],
        'count': len(shops)
    })


@api_bp.route('/shops/available')
@login_required
def available_shops():
    """Get available shops"""
    city = request.args.get('city', '')
    delivery_type = request.args.get('delivery_type', '')
    
    shops = get_available_shops(city, DeliveryType(delivery_type) if delivery_type else None)
    
    return jsonify({
        'shops': [{
            'id': s.id,
            'name': s.shop_name,
            'address': s.address,
            'city': s.city,
            'rating': s.average_rating,
            'supports_color': s.supports_color_printing,
            'supports_binding': s.supports_spiral_binding,
            'supports_rush': s.supports_rush_orders
        } for s in shops]
    })


@api_bp.route('/delivery-partners/available')
@login_required
@role_required(UserRole.ADMIN, UserRole.SHOP_OWNER)
def available_delivery_partners():
    """Get available delivery partners for an order"""
    order_id = request.args.get('order_id', type=int)
    
    if not order_id:
        return jsonify({'error': 'Order ID required'}), 400
    
    order = Order.query.get_or_404(order_id)
    
    partners = get_available_delivery_partners(order.customer.gender)
    
    return jsonify({
        'partners': [{
            'id': p.id,
            'name': p.user.get_full_name(),
            'rating': p.average_rating,
            'completed_deliveries': p.completed_deliveries,
            'vehicle_type': p.vehicle_type
        } for p in partners]
    })


@api_bp.route('/pricing')
def get_pricing():
    """Get pricing information"""
    return jsonify({
        'file_types': Config.PRICING,
        'delivery': Config.DELIVERY_PRICING,
        'delivery_times': Config.DELIVERY_TIMES,
        'max_files': Config.MAX_FILES_PER_ORDER,
        'allowed_extensions': list(Config.ALLOWED_EXTENSIONS)
    })


@api_bp.route('/shop/toggle-availability', methods=['POST'])
@login_required
@role_required(UserRole.SHOP_OWNER)
def toggle_shop_availability():
    """Toggle shop availability via API"""
    shop = Shop.query.filter_by(owner_id=current_user.id).first()
    
    if not shop:
        return jsonify({'error': 'Shop not found'}), 404
    
    data = request.get_json()
    availability = data.get('availability', 'open')
    
    try:
        shop.availability = ShopAvailability(availability)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'availability': shop.availability.value
        })
    except ValueError:
        return jsonify({'error': 'Invalid availability status'}), 400


@api_bp.route('/delivery/toggle-status', methods=['POST'])
@login_required
@role_required(UserRole.DELIVERY_PARTNER)
def toggle_delivery_status():
    """Toggle delivery partner online/availability status"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        return jsonify({'error': 'Profile not found'}), 404
    
    data = request.get_json()
    
    if 'is_online' in data:
        partner.is_online = data['is_online']
    
    if 'is_available' in data:
        partner.is_available = data['is_available']
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'is_online': partner.is_online,
        'is_available': partner.is_available
    })


@api_bp.route('/delivery/update-location', methods=['POST'])
@login_required
@role_required(UserRole.DELIVERY_PARTNER)
def update_location():
    """Update delivery partner's location"""
    partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    
    if not partner:
        return jsonify({'error': 'Profile not found'}), 404
    
    data = request.get_json()
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    
    if latitude and longitude:
        partner.current_latitude = latitude
        partner.current_longitude = longitude
        partner.last_location_update = datetime.now(timezone.utc)
        
        db.session.commit()
        
        return jsonify({'success': True})
    
    return jsonify({'error': 'Invalid location data'}), 400


@api_bp.route('/wallet/balance')
@login_required
def get_wallet_balance():
    """Get wallet balance"""
    return jsonify({
        'balance': current_user.wallet_balance
    })


@api_bp.route('/user/profile')
@login_required
def get_profile():
    """Get current user profile"""
    return jsonify({
        'id': current_user.id,
        'email': current_user.email,
        'name': current_user.get_full_name(),
        'phone': current_user.phone,
        'role': current_user.role.value,
        'wallet_balance': current_user.wallet_balance,
        'average_rating': current_user.average_rating,
        'account_status': current_user.account_status.value
    })


@api_bp.route('/stats/dashboard')
@login_required
def dashboard_stats():
    """Get dashboard statistics based on role"""
    stats = {}
    
    if current_user.role == UserRole.CUSTOMER:
        stats['total_orders'] = Order.query.filter_by(customer_id=current_user.id).count()
        stats['active_orders'] = Order.query.filter(
            Order.customer_id == current_user.id,
            Order.status.notin_([OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.REFUNDED])
        ).count()
        
    elif current_user.role == UserRole.SHOP_OWNER:
        shop = Shop.query.filter_by(owner_id=current_user.id).first()
        if shop:
            stats['total_orders'] = shop.total_orders
            stats['completed_orders'] = shop.completed_orders
            stats['total_earnings'] = shop.total_earnings
            stats['pending_orders'] = Order.query.filter(
                Order.shop_id == shop.id,
                Order.status.in_([OrderStatus.PAID, OrderStatus.ACCEPTED, OrderStatus.PRINTING])
            ).count()
    
    elif current_user.role == UserRole.DELIVERY_PARTNER:
        partner = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
        if partner:
            stats['total_deliveries'] = partner.total_deliveries
            stats['completed_deliveries'] = partner.completed_deliveries
            stats['total_earnings'] = partner.total_earnings
            stats['total_tips'] = partner.total_tips
    
    return jsonify(stats)


@api_bp.route('/file/<int:file_id>/preview')
@login_required
def file_preview(file_id):
    """Get file preview info"""
    order_file = OrderFile.query.get_or_404(file_id)
    
    # Verify access
    order = order_file.order
    if current_user.role == UserRole.CUSTOMER and order.customer_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if current_user.role == UserRole.SHOP_OWNER:
        shop = Shop.query.filter_by(owner_id=current_user.id).first()
        if not shop or order.shop_id != shop.id:
            return jsonify({'error': 'Unauthorized'}), 403
    
    return jsonify({
        'id': order_file.id,
        'filename': order_file.original_filename,
        'file_type': order_file.file_type,
        'total_pages': order_file.total_pages,
        'pages_to_print': order_file.pages_to_print,
        'page_selection': order_file.page_selection.value,
        'custom_pages': order_file.custom_pages,
        'copies': order_file.copies,
        'file_cost': order_file.file_cost
    })
