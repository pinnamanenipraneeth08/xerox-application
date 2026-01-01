"""
Customer Routes
Handles file upload, order creation, order history, ratings
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, current_app, send_file, session
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta, timezone
import os
import json
import secrets

from models import (
    db, User, UserRole, Order, OrderFile, OrderStatus, DeliveryType, 
    PrintType, PageSelection, Payment, PaymentStatus, Rating, Complaint,
    Shop, ShopAvailability, Notification, WalletTransaction, ComplaintStatus
)
from utils import (
    customer_required, log_activity, allowed_file, generate_unique_filename,
    get_file_extension, calculate_file_cost, calculate_delivery_cost,
    calculate_order_total, get_page_count, create_notification, 
    add_wallet_transaction, scan_file_for_viruses, format_currency
)
from config import Config

customer_bp = Blueprint('customer', __name__)


@customer_bp.route('/dashboard')
@login_required
@customer_required
def dashboard():
    """Customer dashboard"""
    # Get recent orders
    recent_orders = Order.query.filter_by(customer_id=current_user.id)\
        .order_by(Order.created_at.desc()).limit(5).all()
    
    # Get active/pending orders count
    pending_orders = Order.query.filter(
        Order.customer_id == current_user.id,
        Order.status.notin_([OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.REFUNDED])
    ).count()
    
    # Get total orders count
    total_orders = Order.query.filter_by(customer_id=current_user.id).count()
    
    # Get completed orders count
    completed_orders = Order.query.filter(
        Order.customer_id == current_user.id,
        Order.status == OrderStatus.DELIVERED
    ).count()
    
    # Calculate total spent
    total_spent = db.session.query(db.func.sum(Order.total_amount)).filter(
        Order.customer_id == current_user.id,
        Order.status == OrderStatus.DELIVERED
    ).scalar() or 0
    
    # Get unread notifications
    notifications = Notification.query.filter_by(
        user_id=current_user.id, 
        is_read=False
    ).order_by(Notification.created_at.desc()).limit(5).all()
    
    unread_notifications = len(notifications)
    
    # Build stats dictionary
    stats = {
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'completed_orders': completed_orders,
        'total_spent': total_spent
    }
    
    return render_template('customer/dashboard.html',
                         recent_orders=recent_orders,
                         stats=stats,
                         notifications=notifications,
                         unread_notifications=unread_notifications)


@customer_bp.route('/upload', methods=['GET', 'POST'])
@login_required
@customer_required
def upload():
    """File upload and order creation - Step 1"""
    if request.method == 'POST':
        # Check if files were uploaded
        if 'files' not in request.files:
            flash('No files uploaded.', 'danger')
            return render_template('customer/upload.html')
        
        files = request.files.getlist('files')
        
        if len(files) > Config.MAX_FILES_PER_ORDER:
            flash(f'Maximum {Config.MAX_FILES_PER_ORDER} files allowed per order.', 'danger')
            return render_template('customer/upload.html')
        
        uploaded_files = []
        
        for file in files:
            if file.filename == '':
                continue
            
            if not allowed_file(file.filename):
                flash(f'File type not allowed: {file.filename}', 'danger')
                continue
            
            # Generate unique filename
            original_filename = secure_filename(file.filename)
            stored_filename = generate_unique_filename(original_filename)
            file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], stored_filename)
            
            # Save file
            file.save(file_path)
            
            # Get file info
            file_size = os.path.getsize(file_path)
            file_type = get_file_extension(original_filename)
            
            # Scan for viruses
            is_safe, scan_result = scan_file_for_viruses(file_path)
            if not is_safe:
                os.remove(file_path)
                flash(f'File {original_filename} failed security scan.', 'danger')
                continue
            
            # Get page count
            page_count = get_page_count(file_path, file_type)
            
            uploaded_files.append({
                'original_filename': original_filename,
                'stored_filename': stored_filename,
                'file_type': file_type,
                'file_size': file_size,
                'page_count': page_count,
                'virus_scanned': True,
                'scan_result': scan_result
            })
        
        if not uploaded_files:
            flash('No valid files were uploaded.', 'danger')
            return render_template('customer/upload.html')
        
        # Store files info in session for next step
        session['uploaded_files'] = uploaded_files
        
        flash(f'{len(uploaded_files)} file(s) uploaded successfully!', 'success')
        return redirect(url_for('customer.configure_print'))
    
    return render_template('customer/upload.html', 
                         max_files=Config.MAX_FILES_PER_ORDER,
                         allowed_extensions=Config.ALLOWED_EXTENSIONS)


@customer_bp.route('/configure-print', methods=['GET', 'POST'])
@login_required
@customer_required
def configure_print():
    """Configure print settings - Step 2 & 3"""
    if 'uploaded_files' not in session:
        flash('Please upload files first.', 'warning')
        return redirect(url_for('customer.upload'))
    
    uploaded_files = session['uploaded_files']
    
    if request.method == 'POST':
        # Get print configuration for each file
        file_configs = []
        
        for i, file_info in enumerate(uploaded_files):
            page_selection = request.form.get(f'page_selection_{i}', 'all')
            custom_pages = request.form.get(f'custom_pages_{i}', '')
            copies = int(request.form.get(f'copies_{i}', 1))
            
            config = {
                **file_info,
                'page_selection': page_selection,
                'custom_pages': custom_pages if page_selection == 'custom' else '',
                'copies': max(1, min(copies, 100))  # Limit copies
            }
            
            # Calculate pages to print
            if page_selection == 'all':
                config['pages_to_print'] = file_info['page_count']
            elif page_selection == 'odd':
                config['pages_to_print'] = (file_info['page_count'] + 1) // 2
            elif page_selection == 'even':
                config['pages_to_print'] = file_info['page_count'] // 2
            elif page_selection == 'custom':
                # Parse custom pages
                from utils import parse_custom_pages
                pages = parse_custom_pages(custom_pages, file_info['page_count'])
                config['pages_to_print'] = len(pages)
            
            file_configs.append(config)
        
        # Get global print settings
        print_type = request.form.get('print_type', 'single_sided')
        spiral_binding = request.form.get('spiral_binding', 'no') == 'yes'
        color_printing = request.form.get('color_printing', 'no') == 'yes'
        
        # Store configuration in session
        session['file_configs'] = file_configs
        session['print_settings'] = {
            'print_type': print_type,
            'spiral_binding': spiral_binding,
            'color_printing': color_printing
        }
        
        return redirect(url_for('customer.delivery_options'))
    
    return render_template('customer/configure_print.html', 
                         files=uploaded_files,
                         pricing=Config.PRICING)


@customer_bp.route('/delivery-options', methods=['GET', 'POST'])
@login_required
@customer_required
def delivery_options():
    """Select delivery options - Step 4"""
    if 'file_configs' not in session or 'print_settings' not in session:
        flash('Please complete previous steps first.', 'warning')
        return redirect(url_for('customer.upload'))
    
    if request.method == 'POST':
        delivery_required = request.form.get('delivery_required', 'yes') == 'yes'
        delivery_type = request.form.get('delivery_type', 'standard')
        shop_id = request.form.get('shop_id', type=int)
        
        # Validate delivery type
        if delivery_required and delivery_type not in ['standard', 'express', 'rush']:
            delivery_type = 'standard'
        
        # For self-pickup, delivery type is pickup
        if not delivery_required:
            delivery_type = 'pickup'
        
        delivery_address = request.form.get('delivery_address', '')
        delivery_city = request.form.get('delivery_city', '')
        delivery_state = request.form.get('delivery_state', '')
        delivery_pincode = request.form.get('delivery_pincode', '')
        customer_remarks = request.form.get('delivery_instructions', '') or request.form.get('remarks', '')
        use_saved_address = request.form.get('use_saved_address', 'true') == 'true'
        
        # Use profile address if saved address is selected
        if delivery_required and use_saved_address:
            delivery_address = current_user.address or ''
            delivery_city = current_user.city or ''
            delivery_state = current_user.state or ''
            delivery_pincode = current_user.pincode or ''
        
        if delivery_required and not all([delivery_address, delivery_city, delivery_pincode]):
            flash('Please provide complete delivery address.', 'danger')
            # Get available shops for display
            shops = Shop.query.filter(
                Shop.availability != ShopAvailability.CLOSED
            ).order_by(Shop.city).limit(20).all()
            return render_template('customer/delivery_options.html',
                                 shops=shops,
                                 delivery_pricing=Config.DELIVERY_PRICING,
                                 delivery_times=Config.DELIVERY_TIMES)
        
        # Validate shop selection
        if shop_id:
            shop = Shop.query.get(shop_id)
            if not shop or shop.availability == ShopAvailability.CLOSED:
                flash('Selected shop is not available. Please choose another shop.', 'danger')
                shops = Shop.query.filter(
                    Shop.availability != ShopAvailability.CLOSED
                ).order_by(Shop.city).limit(20).all()
                return render_template('customer/delivery_options.html',
                                     shops=shops,
                                     delivery_pricing=Config.DELIVERY_PRICING,
                                     delivery_times=Config.DELIVERY_TIMES)
        
        session['delivery_options'] = {
            'delivery_required': delivery_required,
            'delivery_type': delivery_type,
            'shop_id': shop_id,
            'delivery_address': delivery_address,
            'delivery_city': delivery_city,
            'delivery_state': delivery_state,
            'delivery_pincode': delivery_pincode,
            'customer_remarks': customer_remarks
        }
        
        return redirect(url_for('customer.payment'))
    
    # Get available shops for display
    # First try to get shops in user's city
    user_city = current_user.city or ''
    if user_city:
        shops = Shop.query.filter(
            Shop.availability != ShopAvailability.CLOSED,
            Shop.city.ilike(f'%{user_city}%')
        ).order_by(
            db.case(
                (Shop.availability == ShopAvailability.OPEN, 1),
                (Shop.availability == ShopAvailability.TEMPORARILY_UNAVAILABLE, 2),
                else_=3
            )
        ).limit(10).all()
    else:
        shops = []
    
    # If no shops in user's city, get any available shops
    if not shops:
        shops = Shop.query.filter(
            Shop.availability != ShopAvailability.CLOSED
        ).order_by(
            db.case(
                (Shop.availability == ShopAvailability.OPEN, 1),
                (Shop.availability == ShopAvailability.TEMPORARILY_UNAVAILABLE, 2),
                else_=3
            )
        ).limit(10).all()
    
    return render_template('customer/delivery_options.html',
                         shops=shops,
                         delivery_pricing=Config.DELIVERY_PRICING,
                         delivery_times=Config.DELIVERY_TIMES,
                         user_address=current_user.address,
                         user_city=current_user.city,
                         user_state=current_user.state,
                         user_pincode=current_user.pincode)


@customer_bp.route('/payment', methods=['GET', 'POST'])
@login_required
@customer_required
def payment():
    """Payment page - Step 5"""
    if not all(key in session for key in ['file_configs', 'print_settings', 'delivery_options']):
        flash('Please complete previous steps first.', 'warning')
        return redirect(url_for('customer.upload'))
    
    file_configs = session['file_configs']
    print_settings = session['print_settings']
    delivery_options = session['delivery_options']
    
    # Calculate costs
    files_for_calc = [
        {
            'type': f['file_type'],
            'pages': f['pages_to_print'],
            'copies': f['copies']
        }
        for f in file_configs
    ]
    
    cost_breakdown = calculate_order_total(
        files_for_calc,
        print_settings['print_type'],
        print_settings['spiral_binding'],
        delivery_options['delivery_type'] if delivery_options['delivery_required'] else None,
        delivery_options['delivery_required'],
        print_settings['color_printing']
    )
    
    if request.method == 'POST':
        payment_method = request.form.get('payment_method', 'wallet')
        
        # Validate payment method
        if payment_method not in ['wallet', 'upi']:
            flash('Invalid payment method.', 'danger')
            return render_template('customer/payment.html',
                                 cost_breakdown=cost_breakdown,
                                 wallet_balance=current_user.wallet_balance)
        
        # Check wallet balance if paying with wallet
        if payment_method == 'wallet':
            if current_user.wallet_balance < cost_breakdown['total']:
                flash('Insufficient wallet balance.', 'danger')
                return render_template('customer/payment.html',
                                     cost_breakdown=cost_breakdown,
                                     wallet_balance=current_user.wallet_balance)
        
        # Create order
        order = Order(
            order_number=Order.generate_order_number(),
            customer_id=current_user.id,
            shop_id=delivery_options.get('shop_id'),  # Selected shop for the order
            status=OrderStatus.PENDING_PAYMENT,
            delivery_required=delivery_options['delivery_required'],
            delivery_type=DeliveryType(delivery_options['delivery_type']) if delivery_options['delivery_required'] else DeliveryType.PICKUP,
            delivery_address=delivery_options.get('delivery_address'),
            delivery_city=delivery_options.get('delivery_city'),
            delivery_state=delivery_options.get('delivery_state'),
            delivery_pincode=delivery_options.get('delivery_pincode'),
            printing_cost=cost_breakdown['printing_cost'],
            binding_cost=cost_breakdown['binding_cost'],
            delivery_cost=cost_breakdown['delivery_cost'],
            total_amount=cost_breakdown['total'],
            print_type=PrintType(print_settings['print_type']),
            spiral_binding=print_settings['spiral_binding'],
            color_printing=print_settings['color_printing'],
            customer_remarks=delivery_options.get('customer_remarks')
        )
        
        db.session.add(order)
        db.session.flush()  # Get order ID
        
        # Create order files
        for file_config in file_configs:
            order_file = OrderFile(
                order_id=order.id,
                original_filename=file_config['original_filename'],
                stored_filename=file_config['stored_filename'],
                file_type=file_config['file_type'],
                file_size=file_config['file_size'],
                total_pages=file_config['page_count'],
                page_selection=PageSelection(file_config['page_selection']),
                custom_pages=file_config.get('custom_pages'),
                pages_to_print=file_config['pages_to_print'],
                copies=file_config['copies'],
                virus_scanned=file_config['virus_scanned'],
                scan_result=file_config.get('scan_result'),
                file_cost=calculate_file_cost(
                    file_config['file_type'],
                    file_config['pages_to_print'],
                    file_config['copies'],
                    print_settings['print_type'],
                    print_settings['color_printing']
                )
            )
            db.session.add(order_file)
        
        # Process payment
        if payment_method == 'wallet':
            # Deduct from wallet
            transaction = add_wallet_transaction(
                current_user.id,
                cost_breakdown['total'],
                'debit',
                f'Payment for order {order.order_number}',
                order.order_number
            )
            
            if transaction:
                # Create payment record
                payment = Payment(
                    order_id=order.id,
                    user_id=current_user.id,
                    transaction_id=Payment.generate_transaction_id(),
                    payment_method='wallet',
                    amount=cost_breakdown['total'],
                    status=PaymentStatus.COMPLETED
                )
                db.session.add(payment)
                
                order.status = OrderStatus.PAID
                order.paid_at = datetime.now(timezone.utc)
                order.calculate_expected_delivery()
                order.calculate_priority()
                
                # Generate delivery OTP if delivery required
                if order.delivery_required:
                    order.generate_delivery_otp()
            else:
                flash('Payment failed. Please try again.', 'danger')
                db.session.rollback()
                return render_template('customer/payment.html',
                                     cost_breakdown=cost_breakdown,
                                     wallet_balance=current_user.wallet_balance)
        elif payment_method == 'cod':
            # Cash on Delivery - only for orders with delivery
            if not order.delivery_required:
                flash('Cash on Delivery is only available for delivery orders.', 'danger')
                return render_template('customer/payment.html',
                                     cost_breakdown=cost_breakdown,
                                     wallet_balance=current_user.wallet_balance)
            
            payment = Payment(
                order_id=order.id,
                user_id=current_user.id,
                transaction_id=Payment.generate_transaction_id(),
                payment_method='cod',
                amount=cost_breakdown['total'],
                status=PaymentStatus.PENDING  # COD is pending until delivery
            )
            db.session.add(payment)
            
            order.status = OrderStatus.PAID  # Mark as paid to process the order
            order.paid_at = datetime.now(timezone.utc)
            order.is_cod = True  # Mark as COD order
            order.calculate_expected_delivery()
            order.calculate_priority()
            
            if order.delivery_required:
                order.generate_delivery_otp()
        else:
            # UPI payment - simulated success for demo
            payment = Payment(
                order_id=order.id,
                user_id=current_user.id,
                transaction_id=Payment.generate_transaction_id(),
                payment_method='upi',
                amount=cost_breakdown['total'],
                status=PaymentStatus.COMPLETED
            )
            db.session.add(payment)
            
            order.status = OrderStatus.PAID
            order.paid_at = datetime.now(timezone.utc)
            order.calculate_expected_delivery()
            order.calculate_priority()
            
            if order.delivery_required:
                order.generate_delivery_otp()
        
        db.session.commit()
        
        # Clear session data
        for key in ['uploaded_files', 'file_configs', 'print_settings', 'delivery_options']:
            session.pop(key, None)
        
        log_activity('order_created', entity_type='order', entity_id=order.id,
                    details={'total': cost_breakdown['total'], 'payment_method': payment_method})
        
        # Create notification
        create_notification(
            current_user.id,
            'Order Placed Successfully',
            f'Your order {order.order_number} has been placed successfully. Total: {format_currency(order.total_amount)}',
            'order',
            'order',
            order.id
        )
        
        flash(f'Order placed successfully! Order Number: {order.order_number}', 'success')
        return redirect(url_for('customer.order_confirmation', order_id=order.id))
    
    return render_template('customer/payment.html',
                         cost_breakdown=cost_breakdown,
                         wallet_balance=current_user.wallet_balance,
                         file_configs=file_configs,
                         print_settings=print_settings,
                         delivery_options=delivery_options)


@customer_bp.route('/order-confirmation/<int:order_id>')
@login_required
@customer_required
def order_confirmation(order_id):
    """Order confirmation page"""
    order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first_or_404()
    return render_template('customer/order_confirmation.html', order=order)


@customer_bp.route('/orders')
@login_required
@customer_required
def orders():
    """Order history page"""
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    
    query = Order.query.filter_by(customer_id=current_user.id)
    
    if status_filter:
        try:
            status_enum = OrderStatus(status_filter)
            query = query.filter_by(status=status_enum)
        except ValueError:
            pass
    
    orders = query.order_by(Order.created_at.desc()).paginate(
        page=page, per_page=Config.ORDERS_PER_PAGE, error_out=False
    )
    
    return render_template('customer/orders.html', 
                         orders=orders,
                         OrderStatus=OrderStatus)


@customer_bp.route('/order/<int:order_id>')
@login_required
@customer_required
def order_detail(order_id):
    """Order detail page"""
    order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first_or_404()
    return render_template('customer/order_detail.html', order=order)


@customer_bp.route('/order/<int:order_id>/track')
@login_required
@customer_required
def track_order(order_id):
    """Track order status"""
    order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first_or_404()
    return render_template('customer/track_order.html', order=order)


@customer_bp.route('/order/<int:order_id>/cancel', methods=['POST'])
@login_required
@customer_required
def cancel_order(order_id):
    """Cancel an order"""
    order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first_or_404()
    
    # Only allow cancellation of pending/paid orders
    if order.status not in [OrderStatus.PENDING_PAYMENT, OrderStatus.PAID]:
        flash('This order cannot be cancelled.', 'danger')
        return redirect(url_for('customer.order_detail', order_id=order_id))
    
    # Process refund if paid
    if order.status == OrderStatus.PAID:
        add_wallet_transaction(
            current_user.id,
            order.total_amount,
            'refund',
            f'Refund for cancelled order {order.order_number}',
            order.order_number
        )
    
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = datetime.now(timezone.utc)
    db.session.commit()
    
    log_activity('order_cancelled', entity_type='order', entity_id=order.id)
    flash('Order cancelled successfully. Refund has been credited to your wallet.', 'success')
    
    return redirect(url_for('customer.order_detail', order_id=order_id))


@customer_bp.route('/order/<int:order_id>/rate', methods=['GET', 'POST'])
@login_required
@customer_required
def rate_order(order_id):
    """Rate shop owner and delivery partner"""
    order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first_or_404()
    
    if order.status != OrderStatus.DELIVERED:
        flash('You can only rate completed orders.', 'warning')
        return redirect(url_for('customer.order_detail', order_id=order_id))
    
    if request.method == 'POST':
        # Rate shop
        shop_rating_value = request.form.get('shop_rating', type=float)
        shop_comment = request.form.get('shop_comment', '')
        
        if shop_rating_value and 1 <= shop_rating_value <= 5:
            # Check if already rated
            existing_shop_rating = Rating.query.filter_by(
                order_id=order.id,
                rater_id=current_user.id,
                rating_type='shop'
            ).first()
            
            if not existing_shop_rating:
                shop_rating = Rating(
                    order_id=order.id,
                    rater_id=current_user.id,
                    ratee_id=order.shop.owner_id,
                    rating=shop_rating_value,
                    comment=shop_comment,
                    rating_type='shop'
                )
                db.session.add(shop_rating)
                
                # Update shop owner's rating
                order.shop.owner.update_average_rating()
        
        # Rate delivery partner if applicable
        if order.delivery_partner:
            delivery_rating_value = request.form.get('delivery_rating', type=float)
            delivery_comment = request.form.get('delivery_comment', '')
            tip_amount = request.form.get('tip_amount', type=float) or 0
            
            if delivery_rating_value and 1 <= delivery_rating_value <= 5:
                existing_delivery_rating = Rating.query.filter_by(
                    order_id=order.id,
                    rater_id=current_user.id,
                    rating_type='delivery'
                ).first()
                
                if not existing_delivery_rating:
                    delivery_rating = Rating(
                        order_id=order.id,
                        rater_id=current_user.id,
                        ratee_id=order.delivery_partner.user_id,
                        rating=delivery_rating_value,
                        comment=delivery_comment,
                        rating_type='delivery'
                    )
                    db.session.add(delivery_rating)
                    
                    # Update delivery partner's rating
                    order.delivery_partner.user.update_average_rating()
            
            # Process tip
            if tip_amount > 0 and current_user.wallet_balance >= tip_amount:
                add_wallet_transaction(
                    current_user.id,
                    tip_amount,
                    'debit',
                    f'Tip for delivery partner - Order {order.order_number}',
                    order.order_number
                )
                
                add_wallet_transaction(
                    order.delivery_partner.user_id,
                    tip_amount,
                    'tip',
                    f'Tip received for Order {order.order_number}',
                    order.order_number
                )
                
                order.tip_amount = tip_amount
                order.delivery_partner.total_tips += tip_amount
        
        db.session.commit()
        
        log_activity('order_rated', entity_type='order', entity_id=order.id)
        flash('Thank you for your feedback!', 'success')
        return redirect(url_for('customer.order_detail', order_id=order_id))
    
    return render_template('customer/rate_order.html', order=order)


@customer_bp.route('/complaints', methods=['GET', 'POST'])
@login_required
@customer_required
def complaints():
    """File a complaint"""
    if request.method == 'POST':
        order_id = request.form.get('order_id', type=int)
        subject = request.form.get('subject', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', 'other')
        
        if not subject or not description:
            flash('Please provide subject and description.', 'danger')
            return render_template('customer/complaints.html')
        
        # Verify order belongs to customer if provided
        order = None
        if order_id:
            order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first()
        
        complaint = Complaint(
            complaint_number=Complaint.generate_complaint_number(),
            complainant_id=current_user.id,
            order_id=order.id if order else None,
            subject=subject,
            description=description,
            category=category,
            status=ComplaintStatus.OPEN
        )
        
        db.session.add(complaint)
        db.session.commit()
        
        log_activity('complaint_filed', entity_type='complaint', entity_id=complaint.id)
        flash(f'Complaint submitted successfully. Reference: {complaint.complaint_number}', 'success')
        
        return redirect(url_for('customer.my_complaints'))
    
    # Get customer's orders for dropdown
    orders = Order.query.filter_by(customer_id=current_user.id).order_by(Order.created_at.desc()).all()
    
    return render_template('customer/complaints.html', orders=orders)


@customer_bp.route('/my-complaints')
@login_required
@customer_required
def my_complaints():
    """View filed complaints"""
    complaints = Complaint.query.filter_by(complainant_id=current_user.id)\
        .order_by(Complaint.created_at.desc()).all()
    return render_template('customer/my_complaints.html', complaints=complaints)


@customer_bp.route('/wallet')
@login_required
@customer_required
def wallet():
    """Wallet page"""
    transactions = WalletTransaction.query.filter_by(user_id=current_user.id)\
        .order_by(WalletTransaction.created_at.desc()).limit(20).all()
    
    return render_template('customer/wallet.html', 
                         transactions=transactions,
                         balance=current_user.wallet_balance)


@customer_bp.route('/wallet/add', methods=['POST'])
@login_required
@customer_required
def add_funds():
    """Add funds to wallet"""
    amount = request.form.get('amount', type=float)
    
    if not amount or amount <= 0:
        flash('Please enter a valid amount.', 'danger')
        return redirect(url_for('customer.wallet'))
    
    if amount > 10000:
        flash('Maximum amount per transaction is ₹10,000.', 'danger')
        return redirect(url_for('customer.wallet'))
    
    # Simulate successful payment
    add_wallet_transaction(
        current_user.id,
        amount,
        'credit',
        'Added funds to wallet',
        f'ADD_{secrets.token_hex(8).upper()}'
    )
    
    log_activity('wallet_topup', details={'amount': amount})
    flash(f'₹{amount:.2f} added to your wallet successfully!', 'success')
    
    return redirect(url_for('customer.wallet'))


@customer_bp.route('/notifications')
@login_required
@customer_required
def notifications():
    """View notifications"""
    notifications = Notification.query.filter_by(user_id=current_user.id)\
        .order_by(Notification.created_at.desc()).limit(50).all()
    
    # Mark as read
    for notif in notifications:
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(timezone.utc)
    db.session.commit()
    
    return render_template('customer/notifications.html', notifications=notifications)
