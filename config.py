"""
Application Configuration
Secure Multi-Role Xerox & Printing Service Web Application
"""

import os
from datetime import timedelta

class Config:
    """Base configuration class"""
    
    # Secret key for session management
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-super-secret-key-change-in-production-2024'
    
    # Database configuration
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///xerox_service.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Session configuration
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    
    # File upload configuration
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB max file size
    MAX_FILES_PER_ORDER = 7
    ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'txt', 'rtf', 'odt'}
    
    # Pricing configuration (in currency units)
    PRICING = {
        'pdf_per_page': 1.00,
        'doc_per_page': 1.50,
        'docx_per_page': 1.50,
        'txt_per_page': 0.75,
        'rtf_per_page': 1.25,
        'odt_per_page': 1.25,
        'double_sided_discount': 0.20,  # 20% discount for double-sided
        'spiral_binding': 25.00,
        'color_multiplier': 3.0,  # Color printing costs 3x
    }
    
    # Delivery pricing
    DELIVERY_PRICING = {
        'standard': 30.00,     # 1-2 days
        'express': 60.00,      # 24 hours
        'rush': 100.00,        # 1-2 hours
    }
    
    # Delivery time descriptions
    DELIVERY_TIMES = {
        'standard': '1-2 business days',
        'express': 'Within 24 hours',
        'rush': 'Within 1-2 hours',
    }
    
    # Order timeout (minutes)
    PAYMENT_TIMEOUT = 30
    ORDER_ACCEPTANCE_TIMEOUT = 15
    
    # Security settings
    PASSWORD_MIN_LENGTH = 8
    MAX_LOGIN_ATTEMPTS = 5
    LOCKOUT_DURATION = timedelta(minutes=30)
    
    # Hide contact details after this many days
    CONTACT_HIDE_DAYS = 30
    
    # OTP settings
    OTP_EXPIRY_MINUTES = 10
    OTP_LENGTH = 6
    
    # Pagination
    ORDERS_PER_PAGE = 10
    
    # Commission percentage (for shop owners)
    PLATFORM_COMMISSION = 10  # 10%


class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    SESSION_COOKIE_SECURE = False


class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    

class TestingConfig(Config):
    """Testing configuration"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///test_xerox_service.db'


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
