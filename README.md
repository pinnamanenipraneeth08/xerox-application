# PrintXero - Secure Multi-Role Xerox & Printing Service

<p align="center">
  <img src="static/images/logo.png" alt="PrintXero Logo" width="200">
</p>

<p align="center">
  <strong>A comprehensive, secure web application for document printing services with role-based access control, gender-based delivery matching, and complete order tracking.</strong>
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#installation">Installation</a> •
  <a href="#configuration">Configuration</a> •
  <a href="#usage">Usage</a> •
  <a href="#api-documentation">API</a> •
  <a href="#security">Security</a> •
  <a href="#contributing">Contributing</a>
</p>

---

## 📋 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Technology Stack](#technology-stack)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [User Roles](#user-roles)
- [API Documentation](#api-documentation)
- [Security Features](#security-features)
- [Database Schema](#database-schema)
- [Project Structure](#project-structure)
- [Testing](#testing)
- [Deployment](#deployment)
- [Contributing](#contributing)
- [License](#license)

---

## 🎯 Overview

PrintXero is a full-featured web application that connects customers who need document printing services with local print shops and delivery partners. The platform emphasizes security, privacy, role-based access control, and fair service delivery.

### Key Highlights

- **Multi-Role System**: Customer, Shop Owner, Delivery Partner, and Admin roles
- **Gender-Based Delivery Matching**: Female customers can request female delivery partners for added security
- **OTP Verification**: Secure order handoffs between shops and delivery partners
- **Real-Time Order Tracking**: Complete visibility from upload to delivery
- **Wallet System**: Built-in payment wallet for seamless transactions
- **Complaint Management**: Structured dispute resolution system

---

## ✨ Features

### For Customers
- 📤 **Document Upload**: Drag-and-drop file upload with multiple format support
- ⚙️ **Print Configuration**: Choose pages, copies, B&W/Color, single/double-sided, binding options
- 🚚 **Delivery Options**: Standard, Express, or Rush delivery with address management
- 💳 **Multiple Payment Methods**: Wallet and UPI payments
- 📍 **Real-Time Tracking**: Track order status from printing to delivery
- 🔐 **Delivery OTP**: Verify delivery with one-time password
- ⭐ **Rating & Reviews**: Rate shops and delivery partners
- 📝 **Complaint System**: File and track complaints

### For Shop Owners
- 📊 **Dashboard Analytics**: Track orders, earnings, and performance
- 📋 **Order Management**: Accept/reject orders, manage printing queue
- 💰 **Earnings Tracking**: Detailed revenue reports and wallet management
- 🏪 **Shop Profile**: Manage shop details, operating hours, and services
- 📈 **Performance Metrics**: View ratings and customer feedback

### For Delivery Partners
- 🟢 **Online/Offline Toggle**: Control availability
- 📦 **Gig Selection**: Browse and accept delivery gigs
- 🗺️ **Navigation Support**: Get pickup and delivery locations
- 🔢 **OTP Verification**: Enter OTP to confirm pickup and delivery
- 💵 **Earnings Dashboard**: Track completed deliveries and earnings
- 👤 **Gender-Based Matching**: Female partners matched with female customer requests

### For Administrators
- 👥 **User Management**: Approve, suspend, or manage all user accounts
- 🏪 **Shop Oversight**: Verify and manage registered shops
- 🚗 **Delivery Partner Management**: Approve and monitor delivery partners
- 📊 **System Analytics**: Comprehensive platform statistics
- 🚨 **Complaint Resolution**: Handle and resolve user complaints
- ⚙️ **System Settings**: Configure pricing, delivery options, and platform settings
- 📝 **Audit Logs**: Complete activity tracking for accountability

---

## 🛠️ Technology Stack

### Backend
- **Framework**: Flask 3.0 (Python)
- **Database**: SQLite (development) / PostgreSQL (production)
- **ORM**: SQLAlchemy 2.0
- **Authentication**: Flask-Login
- **Forms**: Flask-WTF, WTForms

### Frontend
- **CSS Framework**: Bootstrap 5.3.2
- **Icons**: Bootstrap Icons
- **JavaScript**: Vanilla JS with custom PrintXero library
- **Templates**: Jinja2

### Security
- **Password Hashing**: Werkzeug (PBKDF2-SHA256)
- **CSRF Protection**: Flask-WTF
- **Session Management**: Server-side sessions with secure cookies
- **Input Validation**: Server and client-side validation

---

## 📦 Installation

### Prerequisites
- Python 3.10 or higher
- pip (Python package manager)
- Git

### Step-by-Step Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/printxero.git
   cd printxero
   ```

2. **Create a virtual environment**
   ```bash
   # Windows
   python -m venv venv
   venv\Scripts\activate

   # Linux/Mac
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   # Copy the example environment file
   cp .env.example .env

   # Edit .env with your configuration
   # Required: SECRET_KEY, DATABASE_URL
   ```

5. **Initialize the database**
   ```bash
   # Option 1: Using Flask CLI
   flask db init
   flask db migrate -m "Initial migration"
   flask db upgrade

   # Option 2: Run the app (auto-creates tables)
   python app.py
   ```

6. **Create an admin user**
   ```bash
   flask create-admin --email admin@printxero.com --password yourpassword
   ```

7. **Run the application**
   ```bash
   # Development
   python app.py

   # Production (Linux/Mac)
   gunicorn -w 4 -b 0.0.0.0:5000 app:app

   # Production (Windows)
   waitress-serve --port=5000 app:app
   ```

8. **Access the application**
   ```
   Open http://localhost:5000 in your browser
   ```

---

## ⚙️ Configuration

### Environment Variables

Create a `.env` file in the project root:

```env
# Application
FLASK_APP=app.py
FLASK_ENV=development  # or 'production'
SECRET_KEY=your-super-secret-key-change-in-production

# Database
DATABASE_URL=sqlite:///printxero.db
# For PostgreSQL: postgresql://user:password@localhost/printxero

# Email (for notifications)
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USERNAME=your-email@gmail.com
MAIL_PASSWORD=your-app-password

# SMS Provider (optional)
SMS_PROVIDER=twilio
TWILIO_ACCOUNT_SID=your-sid
TWILIO_AUTH_TOKEN=your-token
TWILIO_PHONE_NUMBER=+1234567890

# Payment Gateway (optional)
RAZORPAY_KEY_ID=your-key
RAZORPAY_KEY_SECRET=your-secret

# File Upload
MAX_FILE_SIZE=26214400  # 25MB in bytes
UPLOAD_FOLDER=uploads
ALLOWED_EXTENSIONS=pdf,doc,docx,xls,xlsx,ppt,pptx,txt,jpg,jpeg,png,gif
```

### Pricing Configuration

Edit `config.py` to customize pricing:

```python
class Config:
    # Print Pricing (per page)
    PRICE_BW_SINGLE = 2.00      # Black & White, Single-sided
    PRICE_BW_DOUBLE = 3.00      # Black & White, Double-sided
    PRICE_COLOR_SINGLE = 10.00  # Color, Single-sided
    PRICE_COLOR_DOUBLE = 15.00  # Color, Double-sided

    # Binding Options
    BINDING_NONE = 0
    BINDING_SPIRAL = 30.00
    BINDING_HARDCOVER = 100.00
    BINDING_SOFTCOVER = 50.00

    # Delivery Options
    DELIVERY_STANDARD = 30.00   # 2-3 hours
    DELIVERY_EXPRESS = 60.00    # 1 hour
    DELIVERY_RUSH = 100.00      # 30 minutes
```

---

## 📖 Usage

### Customer Workflow

1. **Register/Login**: Create an account or sign in
2. **Upload Documents**: Drag and drop files to upload
3. **Configure Print Settings**: Choose paper type, copies, binding
4. **Select Delivery**: Pick delivery speed and enter address
5. **Make Payment**: Pay via wallet or UPI
6. **Track Order**: Monitor progress in real-time
7. **Receive Delivery**: Verify with OTP
8. **Rate & Review**: Provide feedback

### Shop Owner Workflow

1. **Register Shop**: Submit shop details for approval
2. **Wait for Approval**: Admin verifies shop information
3. **Go Online**: Set shop as available
4. **Accept Orders**: Review and accept incoming print orders
5. **Print Documents**: Download files and print as specified
6. **Mark Ready**: Update order status when printing is complete
7. **Handoff to Delivery**: Verify delivery partner with OTP

### Delivery Partner Workflow

1. **Register**: Submit ID proof and vehicle details
2. **Wait for Approval**: Admin verifies documents
3. **Go Online**: Toggle availability status
4. **Accept Gigs**: Browse and accept delivery assignments
5. **Pickup from Shop**: Enter OTP at shop for verification
6. **Deliver to Customer**: Navigate to delivery address
7. **Complete Delivery**: Customer enters OTP to confirm

---

## 👥 User Roles

| Role | Description | Key Permissions |
|------|-------------|-----------------|
| **Customer** | End users ordering prints | Upload files, place orders, track deliveries, file complaints |
| **Shop Owner** | Print shop operators | Accept orders, manage printing, verify pickups |
| **Delivery Partner** | Delivery personnel | Accept deliveries, pickup/deliver orders, verify with OTP |
| **Admin** | Platform administrators | Full access, user management, system settings, analytics |

---

## 🔌 API Documentation

### Authentication Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/login` | User login |
| POST | `/auth/register` | User registration |
| POST | `/auth/logout` | User logout |
| POST | `/auth/forgot-password` | Password reset request |

### Customer Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/customer/dashboard` | Customer dashboard |
| POST | `/customer/upload` | Upload documents |
| POST | `/customer/configure` | Configure print settings |
| GET | `/customer/orders` | List all orders |
| GET | `/customer/orders/<id>` | Order details |

### Shop Owner Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/shop/dashboard` | Shop dashboard |
| GET | `/shop/orders` | List shop orders |
| POST | `/shop/orders/<id>/accept` | Accept order |
| POST | `/shop/orders/<id>/status` | Update order status |

### Delivery Partner Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/delivery/dashboard` | Delivery dashboard |
| GET | `/delivery/gigs` | Available gigs |
| POST | `/delivery/gigs/<id>/accept` | Accept gig |
| POST | `/delivery/orders/<id>/pickup` | Verify pickup OTP |
| POST | `/delivery/orders/<id>/deliver` | Verify delivery OTP |

### Admin Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin/dashboard` | Admin dashboard |
| GET | `/admin/users` | Manage users |
| GET | `/admin/orders` | All orders |
| GET | `/admin/shops` | Manage shops |
| GET | `/admin/complaints` | Handle complaints |

### API Endpoints (JSON)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/orders/<id>/status` | Get order status |
| GET | `/api/wallet/balance` | Get wallet balance |
| POST | `/api/wallet/add` | Add funds to wallet |
| GET | `/api/notifications` | Get notifications |

---

## 🔒 Security Features

### Authentication & Authorization
- **Password Requirements**: Minimum 8 characters, uppercase, lowercase, number, special character
- **Password Hashing**: PBKDF2-SHA256 with salt
- **Session Security**: HTTP-only, secure cookies, session timeout
- **Role-Based Access Control (RBAC)**: Decorators enforce role permissions

### Data Protection
- **CSRF Protection**: All forms protected with CSRF tokens
- **SQL Injection Prevention**: Parameterized queries via SQLAlchemy
- **XSS Prevention**: Auto-escaping in Jinja2 templates
- **Input Validation**: Server-side validation for all inputs

### File Security
- **File Type Validation**: Magic number checking
- **File Size Limits**: 25MB maximum per file
- **Secure Storage**: Files stored with randomized names
- **Access Control**: Files accessible only to authorized users

### Delivery Safety
- **Gender-Based Matching**: Female customers can request female delivery partners
- **OTP Verification**: Two-factor verification for order handoffs
- **ID Verification**: Delivery partners require government ID

### Audit & Compliance
- **Activity Logging**: All actions logged with timestamps
- **Audit Trail**: Admin can review all system activities
- **Data Retention**: Configurable data retention policies

---

## 🗄️ Database Schema

### Core Models

```
┌─────────────┐     ┌─────────────┐     ┌─────────────────┐
│    User     │────<│    Order    │>────│   OrderFile     │
├─────────────┤     ├─────────────┤     ├─────────────────┤
│ id          │     │ id          │     │ id              │
│ email       │     │ user_id     │     │ order_id        │
│ password    │     │ shop_id     │     │ filename        │
│ role        │     │ delivery_id │     │ pages           │
│ gender      │     │ status      │     │ file_path       │
│ phone       │     │ total_cost  │     └─────────────────┘
└─────────────┘     │ otp_pickup  │
       │            │ otp_delivery│
       │            └─────────────┘
       │
       ├────────────┐
       │            │
┌──────▼──────┐ ┌───▼────────────┐
│    Shop     │ │ DeliveryPartner│
├─────────────┤ ├────────────────┤
│ id          │ │ id             │
│ owner_id    │ │ user_id        │
│ name        │ │ vehicle_type   │
│ address     │ │ is_online      │
│ is_verified │ │ is_verified    │
└─────────────┘ └────────────────┘
```

### Additional Models
- **Payment**: Transaction records
- **Rating**: User reviews and ratings
- **Complaint**: Dispute tracking
- **Notification**: User notifications
- **WalletTransaction**: Wallet history
- **AuditLog**: System activity logs

---

## 📁 Project Structure

```
printxero/
├── app.py                 # Application entry point
├── config.py              # Configuration settings
├── models.py              # Database models
├── utils.py               # Utility functions
├── requirements.txt       # Python dependencies
├── .env                   # Environment variables
│
├── routes/                # Route blueprints
│   ├── __init__.py
│   ├── auth.py           # Authentication routes
│   ├── customer.py       # Customer routes
│   ├── shop.py           # Shop owner routes
│   ├── delivery.py       # Delivery partner routes
│   ├── admin.py          # Admin routes
│   └── api.py            # API endpoints
│
├── templates/             # Jinja2 templates
│   ├── base.html         # Base template
│   ├── index.html        # Landing page
│   │
│   ├── auth/             # Authentication templates
│   │   ├── login.html
│   │   ├── register.html
│   │   └── ...
│   │
│   ├── customer/         # Customer templates
│   │   ├── dashboard.html
│   │   ├── upload.html
│   │   └── ...
│   │
│   ├── shop/             # Shop owner templates
│   │   ├── dashboard.html
│   │   └── ...
│   │
│   ├── delivery/         # Delivery partner templates
│   │   ├── dashboard.html
│   │   └── ...
│   │
│   ├── admin/            # Admin templates
│   │   ├── dashboard.html
│   │   └── ...
│   │
│   └── errors/           # Error pages
│       ├── 404.html
│       ├── 403.html
│       └── 500.html
│
├── static/               # Static files
│   ├── css/
│   │   └── style.css    # Custom styles
│   ├── js/
│   │   └── main.js      # JavaScript
│   └── images/          # Image assets
│
├── uploads/             # Uploaded files (gitignored)
│
└── tests/               # Test files
    ├── __init__.py
    ├── test_auth.py
    ├── test_customer.py
    └── ...
```

---

## 🧪 Testing

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/test_auth.py

# Run with verbose output
pytest -v
```

### Test Categories

- **Unit Tests**: Test individual functions and methods
- **Integration Tests**: Test route handlers and database operations
- **End-to-End Tests**: Test complete user workflows

---

## 🚀 Deployment

### Production Checklist

- [ ] Set `FLASK_ENV=production`
- [ ] Use a strong `SECRET_KEY`
- [ ] Configure production database (PostgreSQL recommended)
- [ ] Enable HTTPS
- [ ] Set up reverse proxy (Nginx)
- [ ] Configure email service
- [ ] Set up monitoring and logging
- [ ] Enable rate limiting
- [ ] Configure backup strategy

### Docker Deployment

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 5000

CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "app:app"]
```

```yaml
# docker-compose.yml
version: '3.8'
services:
  web:
    build: .
    ports:
      - "5000:5000"
    environment:
      - DATABASE_URL=postgresql://user:pass@db/printxero
    depends_on:
      - db
  db:
    image: postgres:15
    environment:
      - POSTGRES_DB=printxero
      - POSTGRES_USER=user
      - POSTGRES_PASSWORD=pass
```

---

## 🤝 Contributing

We welcome contributions! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Code Standards

- Follow PEP 8 for Python code
- Use meaningful variable and function names
- Write docstrings for all functions
- Include unit tests for new features

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 📞 Support

- **Email**: support@printxero.com
- **Documentation**: [docs.printxero.com](https://docs.printxero.com)
- **Issues**: [GitHub Issues](https://github.com/yourusername/printxero/issues)

---

<p align="center">
  Made with ❤️ by the PrintXero Team
</p>
