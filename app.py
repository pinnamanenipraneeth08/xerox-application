"""
Main Application Entry Point
Secure Multi-Role Xerox & Printing Service Web Application
"""

from flask import Flask, render_template, redirect, url_for, flash, request, session
from flask_login import LoginManager, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from datetime import datetime, timezone
import os

from config import config
from models import db, User, UserRole, AccountStatus

# Initialize Flask extensions
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_name='default'):
    """Application factory"""
    app = Flask(__name__)
    
    # Load configuration
    app.config.from_object(config[config_name])
    
    # Ensure upload folder exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    
    # Configure login manager
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    # Register blueprints
    from routes.auth import auth_bp
    from routes.customer import customer_bp
    from routes.shop import shop_bp
    from routes.delivery import delivery_bp
    from routes.admin import admin_bp
    from routes.api import api_bp
    
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(customer_bp, url_prefix='/customer')
    app.register_blueprint(shop_bp, url_prefix='/shop')
    app.register_blueprint(delivery_bp, url_prefix='/delivery')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(api_bp, url_prefix='/api')
    
    # Context processors
    @app.context_processor
    def inject_now():
        return {'now': datetime.now(timezone.utc)}
    
    @app.context_processor
    def inject_user_role():
        return {'UserRole': UserRole}
    
    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template('errors/403.html'), 403
    
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template('errors/500.html'), 500
    
    # Root route - redirect based on role
    @app.route('/')
    def index():
        if current_user.is_authenticated:
            return redirect_to_dashboard()
        return render_template('index.html')
    
    @app.route('/dashboard')
    @login_required
    def dashboard():
        return redirect_to_dashboard()
    
    def redirect_to_dashboard():
        """Redirect to appropriate dashboard based on user role"""
        if current_user.role == UserRole.CUSTOMER:
            return redirect(url_for('customer.dashboard'))
        elif current_user.role == UserRole.SHOP_OWNER:
            return redirect(url_for('shop.dashboard'))
        elif current_user.role == UserRole.DELIVERY_PARTNER:
            return redirect(url_for('delivery.dashboard'))
        elif current_user.role == UserRole.ADMIN:
            return redirect(url_for('admin.dashboard'))
        return redirect(url_for('auth.login'))
    
    # Health check endpoint
    @app.route('/health')
    def health_check():
        return {'status': 'healthy', 'timestamp': datetime.now(timezone.utc).isoformat()}
    
    # Create database tables
    with app.app_context():
        db.create_all()
        
        # Create default admin user if not exists
        admin = User.query.filter_by(role=UserRole.ADMIN).first()
        if not admin:
            from models import Gender, AccountStatus
            admin = User(
                email='admin@xeroxservice.com',
                phone='1234567890',
                first_name='System',
                last_name='Administrator',
                gender=Gender.OTHER,
                role=UserRole.ADMIN,
                account_status=AccountStatus.ACTIVE,
                email_verified=True,
                phone_verified=True,
                terms_accepted=True,
                terms_accepted_at=datetime.now(timezone.utc)
            )
            admin.set_password('Admin@123')
            db.session.add(admin)
            db.session.commit()
            print("Default admin user created: admin@xeroxservice.com / Admin@123")
    
    return app


# Application instance
app = create_app(os.environ.get('FLASK_CONFIG') or 'development')


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
