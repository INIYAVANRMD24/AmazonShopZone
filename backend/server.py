"""
SHOPZONE - Amazon Clone Backend
Python Flask Server with Firebase Admin SDK

This backend provides:
1. REST API endpoints for orders
2. Firebase Admin SDK integration
3. Order management and tracking
4. User authentication verification
5. Admin operations
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from functools import wraps
import firebase_admin
from firebase_admin import credentials, firestore, auth
from datetime import datetime, timedelta
import os
import json
import uuid

# ============================================
# FLASK APP CONFIGURATION
# ============================================

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# ============================================
# FIREBASE ADMIN SDK INITIALIZATION
# ============================================

# Option 1: Using service account JSON file
# Download from Firebase Console > Project Settings > Service Accounts
# Save as 'serviceAccountKey.json' in the backend folder

SERVICE_ACCOUNT_PATH = 'serviceAccountKey.json'

def initialize_firebase():
    """Initialize Firebase Admin SDK"""
    try:
        if not firebase_admin._apps:
            if os.path.exists(SERVICE_ACCOUNT_PATH):
                cred = credentials.Certificate(SERVICE_ACCOUNT_PATH)
                firebase_admin.initialize_app(cred)
                print("✅ Firebase Admin SDK initialized with service account")
            else:
                # Initialize without credentials (uses default if deployed to Google Cloud)
                firebase_admin.initialize_app()
                print("✅ Firebase Admin SDK initialized with default credentials")
        
        return firestore.client()
    except Exception as e:
        print(f"❌ Firebase initialization error: {e}")
        return None

# Initialize Firestore
db = initialize_firebase()

# ============================================
# AUTHENTICATION MIDDLEWARE
# ============================================

def verify_token(f):
    """Decorator to verify Firebase ID token"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({'error': 'No token provided'}), 401
        
        token = auth_header.split('Bearer ')[1]
        
        try:
            decoded_token = auth.verify_id_token(token)
            request.user = decoded_token
            return f(*args, **kwargs)
        except Exception as e:
            return jsonify({'error': f'Invalid token: {str(e)}'}), 401
    
    return decorated_function

def admin_required(f):
    """Decorator to check admin role"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not hasattr(request, 'user'):
            return jsonify({'error': 'Authentication required'}), 401
        
        # Check if user is admin (you can customize this logic)
        user_id = request.user['uid']
        user_doc = db.collection('users').document(user_id).get()
        
        if user_doc.exists:
            user_data = user_doc.to_dict()
            if user_data.get('role') == 'admin':
                return f(*args, **kwargs)
        
        return jsonify({'error': 'Admin access required'}), 403
    
    return decorated_function

# ============================================
# UTILITY FUNCTIONS
# ============================================

def generate_order_id():
    """Generate unique order ID"""
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    unique_id = str(uuid.uuid4())[:8].upper()
    return f"ORD-{timestamp}-{unique_id}"

def serialize_firestore_doc(doc):
    """Convert Firestore document to JSON-serializable dict"""
    data = doc.to_dict()
    data['id'] = doc.id
    
    # Convert Firestore timestamps to ISO format strings
    for key, value in data.items():
        if hasattr(value, 'isoformat'):
            data[key] = value.isoformat()
        elif hasattr(value, 'timestamp'):
            data[key] = datetime.fromtimestamp(value.timestamp()).isoformat()
    
    return data

# ============================================
# API ROUTES - HEALTH CHECK
# ============================================

@app.route('/')
def home():
    """API Health Check"""
    return jsonify({
        'status': 'ok',
        'message': 'ShopZone API Server Running',
        'version': '1.0.0',
        'endpoints': {
            'orders': '/api/orders',
            'users': '/api/users',
            'admin': '/api/admin'
        }
    })

@app.route('/api/health')
def health_check():
    """Detailed health check"""
    firebase_status = 'connected' if db else 'disconnected'
    
    return jsonify({
        'status': 'healthy',
        'firebase': firebase_status,
        'timestamp': datetime.now().isoformat()
    })

# ============================================
# API ROUTES - ORDERS
# ============================================

@app.route('/api/orders', methods=['GET'])
@verify_token
def get_user_orders():
    """Get orders for authenticated user"""
    try:
        user_id = request.user['uid']
        
        # Query orders for this user
        orders_ref = db.collection('orders').where('userId', '==', user_id)
        orders = orders_ref.stream()
        
        result = []
        for order in orders:
            order_data = serialize_firestore_doc(order)
            result.append(order_data)
        
        # Sort by order date (newest first)
        result.sort(key=lambda x: x.get('orderDate', ''), reverse=True)
        
        return jsonify({
            'success': True,
            'count': len(result),
            'orders': result
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<order_id>', methods=['GET'])
@verify_token
def get_order(order_id):
    """Get single order by ID"""
    try:
        user_id = request.user['uid']
        
        order_doc = db.collection('orders').document(order_id).get()
        
        if not order_doc.exists:
            return jsonify({'error': 'Order not found'}), 404
        
        order_data = serialize_firestore_doc(order_doc)
        
        # Check if order belongs to user (unless admin)
        if order_data.get('userId') != user_id:
            # Check if admin
            user_doc = db.collection('users').document(user_id).get()
            if not user_doc.exists or user_doc.to_dict().get('role') != 'admin':
                return jsonify({'error': 'Access denied'}), 403
        
        return jsonify({
            'success': True,
            'order': order_data
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders', methods=['POST'])
@verify_token
def create_order():
    """Create new order"""
    try:
        user_id = request.user['uid']
        data = request.json
        
        # Validate required fields
        required_fields = ['items', 'shippingAddress', 'paymentMethod']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        # Get user details
        user_doc = db.collection('users').document(user_id).get()
        user_data = user_doc.to_dict() if user_doc.exists else {}
        
        # Calculate total
        total_amount = sum(item['price'] * item.get('quantity', 1) for item in data['items'])
        total_amount += 5.99  # Shipping
        
        # Create order document
        order_data = {
            'userId': user_id,
            'customerName': user_data.get('name', 'Customer'),
            'customerEmail': request.user.get('email', ''),
            'items': data['items'],
            'totalAmount': round(total_amount, 2),
            'status': 'pending',
            'orderDate': firestore.SERVER_TIMESTAMP,
            'expectedDelivery': datetime.now() + timedelta(days=5),
            'shippingAddress': data['shippingAddress'],
            'paymentMethod': data['paymentMethod'],
            'trackingHistory': [{
                'status': 'pending',
                'timestamp': datetime.now().isoformat(),
                'location': 'Order Received'
            }],
            'cancellable': True
        }
        
        # Add to Firestore
        doc_ref = db.collection('orders').add(order_data)
        order_id = doc_ref[1].id
        
        return jsonify({
            'success': True,
            'message': 'Order created successfully',
            'orderId': order_id
        }), 201
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<order_id>/cancel', methods=['POST'])
@verify_token
def cancel_order(order_id):
    """Cancel an order"""
    try:
        user_id = request.user['uid']
        data = request.json or {}
        reason = data.get('reason', 'Customer requested cancellation')
        
        # Get order
        order_ref = db.collection('orders').document(order_id)
        order_doc = order_ref.get()
        
        if not order_doc.exists:
            return jsonify({'error': 'Order not found'}), 404
        
        order_data = order_doc.to_dict()
        
        # Verify ownership
        if order_data.get('userId') != user_id:
            return jsonify({'error': 'Access denied'}), 403
        
        # Check if cancellable
        if not order_data.get('cancellable', False):
            return jsonify({'error': 'Order cannot be cancelled'}), 400
        
        # Update order
        order_ref.update({
            'status': 'cancelled',
            'cancelReason': reason,
            'cancelledAt': firestore.SERVER_TIMESTAMP,
            'cancellable': False
        })
        
        return jsonify({
            'success': True,
            'message': 'Order cancelled successfully'
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<order_id>/track', methods=['GET'])
@verify_token
def track_order(order_id):
    """Get order tracking information"""
    try:
        order_doc = db.collection('orders').document(order_id).get()
        
        if not order_doc.exists:
            return jsonify({'error': 'Order not found'}), 404
        
        order_data = order_doc.to_dict()
        
        tracking_info = {
            'orderId': order_id,
            'status': order_data.get('status'),
            'trackingHistory': order_data.get('trackingHistory', []),
            'expectedDelivery': order_data.get('expectedDelivery'),
            'deliveryDate': order_data.get('deliveryDate'),
            'shippingAddress': order_data.get('shippingAddress')
        }
        
        return jsonify({
            'success': True,
            'tracking': tracking_info
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ============================================
# API ROUTES - ADMIN
# ============================================

@app.route('/api/admin/orders', methods=['GET'])
@verify_token
@admin_required
def admin_get_all_orders():
    """Get all orders (admin only)"""
    try:
        # Get query parameters for filtering
        status = request.args.get('status')
        limit = request.args.get('limit', 100, type=int)
        
        # Build query
        orders_ref = db.collection('orders')
        
        if status and status != 'all':
            orders_ref = orders_ref.where('status', '==', status)
        
        orders_ref = orders_ref.limit(limit)
        orders = orders_ref.stream()
        
        result = []
        for order in orders:
            result.append(serialize_firestore_doc(order))
        
        # Sort by order date
        result.sort(key=lambda x: x.get('orderDate', ''), reverse=True)
        
        return jsonify({
            'success': True,
            'count': len(result),
            'orders': result
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/orders/<order_id>/status', methods=['PUT'])
@verify_token
@admin_required
def admin_update_order_status(order_id):
    """Update order status (admin only)"""
    try:
        data = request.json
        new_status = data.get('status')
        location = data.get('location', '')
        
        if not new_status:
            return jsonify({'error': 'Status is required'}), 400
        
        valid_statuses = ['pending', 'confirmed', 'shipped', 'out_for_delivery', 'delivered', 'cancelled']
        if new_status not in valid_statuses:
            return jsonify({'error': f'Invalid status. Must be one of: {valid_statuses}'}), 400
        
        # Get order
        order_ref = db.collection('orders').document(order_id)
        order_doc = order_ref.get()
        
        if not order_doc.exists:
            return jsonify({'error': 'Order not found'}), 404
        
        # Create tracking event
        tracking_event = {
            'status': new_status,
            'timestamp': datetime.now().isoformat(),
            'location': location or get_location_for_status(new_status)
        }
        
        # Build update data
        update_data = {
            'status': new_status,
            'trackingHistory': firestore.ArrayUnion([tracking_event])
        }
        
        if new_status == 'delivered':
            update_data['deliveryDate'] = firestore.SERVER_TIMESTAMP
            update_data['cancellable'] = False
        elif new_status in ['shipped', 'out_for_delivery']:
            update_data['cancellable'] = False
        
        # Update order
        order_ref.update(update_data)
        
        return jsonify({
            'success': True,
            'message': f'Order status updated to {new_status}'
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/users', methods=['GET'])
@verify_token
@admin_required
def admin_get_all_users():
    """Get all users (admin only)"""
    try:
        users_ref = db.collection('users').stream()
        
        result = []
        for user in users_ref:
            user_data = serialize_firestore_doc(user)
            
            # Get order count
            orders_count = len(list(db.collection('orders')
                                   .where('userId', '==', user.id)
                                   .stream()))
            user_data['orderCount'] = orders_count
            
            result.append(user_data)
        
        return jsonify({
            'success': True,
            'count': len(result),
            'users': result
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/stats', methods=['GET'])
@verify_token
@admin_required
def admin_get_stats():
    """Get dashboard statistics (admin only)"""
    try:
        # Get all orders
        orders = list(db.collection('orders').stream())
        
        # Calculate stats
        total_orders = len(orders)
        total_revenue = 0
        status_counts = {
            'pending': 0,
            'confirmed': 0,
            'shipped': 0,
            'out_for_delivery': 0,
            'delivered': 0,
            'cancelled': 0
        }
        
        for order in orders:
            order_data = order.to_dict()
            status = order_data.get('status', 'pending')
            
            if status != 'cancelled':
                total_revenue += order_data.get('totalAmount', 0)
            
            if status in status_counts:
                status_counts[status] += 1
        
        # Get user count
        users_count = len(list(db.collection('users').stream()))
        
        return jsonify({
            'success': True,
            'stats': {
                'totalOrders': total_orders,
                'totalRevenue': round(total_revenue, 2),
                'totalUsers': users_count,
                'pendingOrders': status_counts['pending'] + status_counts['confirmed'],
                'statusDistribution': status_counts
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/simulate-delivery', methods=['POST'])
@verify_token
@admin_required
def admin_simulate_delivery():
    """Simulate delivery progress for pending orders (admin only)"""
    try:
        # Get pending orders
        orders = db.collection('orders').where('status', 'in', 
            ['pending', 'confirmed', 'shipped', 'out_for_delivery']).limit(5).stream()
        
        updated_count = 0
        
        for order in orders:
            order_data = order.to_dict()
            current_status = order_data.get('status')
            next_status = get_next_status(current_status)
            
            if next_status:
                tracking_event = {
                    'status': next_status,
                    'timestamp': datetime.now().isoformat(),
                    'location': get_location_for_status(next_status)
                }
                
                update_data = {
                    'status': next_status,
                    'trackingHistory': firestore.ArrayUnion([tracking_event])
                }
                
                if next_status == 'delivered':
                    update_data['deliveryDate'] = firestore.SERVER_TIMESTAMP
                    update_data['cancellable'] = False
                
                db.collection('orders').document(order.id).update(update_data)
                updated_count += 1
        
        return jsonify({
            'success': True,
            'message': f'Updated {updated_count} orders'
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ============================================
# HELPER FUNCTIONS
# ============================================

def get_next_status(current_status):
    """Get next status in the delivery flow"""
    status_flow = ['pending', 'confirmed', 'shipped', 'out_for_delivery', 'delivered']
    try:
        current_index = status_flow.index(current_status)
        if current_index < len(status_flow) - 1:
            return status_flow[current_index + 1]
    except ValueError:
        pass
    return None

def get_location_for_status(status):
    """Get location description for status"""
    locations = {
        'pending': 'Order Received',
        'confirmed': 'Warehouse - Processing',
        'shipped': 'Distribution Center - In Transit',
        'out_for_delivery': 'Local Delivery Hub - Out for Delivery',
        'delivered': 'Delivered to Address'
    }
    return locations.get(status, '')

# ============================================
# ERROR HANDLERS
# ============================================

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500

@app.errorhandler(400)
def bad_request(error):
    return jsonify({'error': 'Bad request'}), 400

@app.errorhandler(401)
def unauthorized(error):
    return jsonify({'error': 'Unauthorized'}), 401

@app.errorhandler(403)
def forbidden(error):
    return jsonify({'error': 'Forbidden'}), 403

# ============================================
# SAMPLE DATA GENERATION
# ============================================

@app.route('/api/admin/create-sample-data', methods=['POST'])
@verify_token
@admin_required
def create_sample_data():
    """Create sample orders for testing (admin only)"""
    try:
        data = request.json or {}
        user_id = data.get('userId') or request.user['uid']
        count = data.get('count', 5)
        
        # Sample products
        sample_products = [
            {
                'name': 'Apple iPhone 15 Pro Max - 256GB',
                'price': 1199.99,
                'image': 'https://images.unsplash.com/photo-1695048133142-1a20484d2569?w=400'
            },
            {
                'name': 'Sony WH-1000XM5 Wireless Headphones',
                'price': 349.99,
                'image': 'https://images.unsplash.com/photo-1618366712010-f4ae9c647dcb?w=400'
            },
            {
                'name': 'MacBook Pro 14" M3 Pro - 512GB',
                'price': 1999.99,
                'image': 'https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=400'
            },
            {
                'name': 'Samsung 65" 4K QLED Smart TV',
                'price': 1299.99,
                'image': 'https://images.unsplash.com/photo-1593359677879-a4bb92f829d1?w=400'
            },
            {
                'name': 'Nike Air Max 270 Running Shoes',
                'price': 150.00,
                'image': 'https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=400'
            },
            {
                'name': 'Kindle Paperwhite 11th Gen',
                'price': 139.99,
                'image': 'https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?w=400'
            },
            {
                'name': 'Instant Pot Duo 7-in-1 Pressure Cooker',
                'price': 89.99,
                'image': 'https://images.unsplash.com/photo-1585515320310-259814833e62?w=400'
            },
            {
                'name': 'Logitech MX Master 3S Wireless Mouse',
                'price': 99.99,
                'image': 'https://images.unsplash.com/photo-1527864550417-7fd91fc51a46?w=400'
            }
        ]
        
        statuses = ['pending', 'confirmed', 'shipped', 'out_for_delivery', 'delivered', 'cancelled']
        payment_methods = ['Credit Card (**** 4242)', 'Debit Card (**** 8888)', 
                          'PayPal', 'Apple Pay', 'Google Pay']
        
        # Get user info
        user_doc = db.collection('users').document(user_id).get()
        user_data = user_doc.to_dict() if user_doc.exists else {}
        
        created_orders = []
        
        import random
        
        for i in range(count):
            # Random items (1-3 items per order)
            num_items = random.randint(1, 3)
            items = random.sample(sample_products, num_items)
            
            for item in items:
                item['quantity'] = random.randint(1, 2)
            
            total_amount = sum(item['price'] * item['quantity'] for item in items) + 5.99
            status = statuses[i % len(statuses)]
            
            order_date = datetime.now() - timedelta(days=i * 3 + random.randint(0, 5))
            expected_delivery = order_date + timedelta(days=5 + random.randint(0, 3))
            
            # Create tracking history
            tracking_history = create_tracking_history(status, order_date)
            
            order_data = {
                'userId': user_id,
                'customerName': user_data.get('name', 'Customer'),
                'customerEmail': user_data.get('email', ''),
                'items': items,
                'totalAmount': round(total_amount, 2),
                'status': status,
                'orderDate': order_date,
                'expectedDelivery': expected_delivery,
                'deliveryDate': expected_delivery if status == 'delivered' else None,
                'shippingAddress': user_data.get('address', '123 Main St, New York, NY 10001'),
                'paymentMethod': random.choice(payment_methods),
                'trackingHistory': tracking_history,
                'cancellable': status in ['pending', 'confirmed'],
                'cancelReason': 'Changed my mind' if status == 'cancelled' else None,
                'cancelledAt': datetime.now() if status == 'cancelled' else None
            }
            
            doc_ref = db.collection('orders').add(order_data)
            created_orders.append(doc_ref[1].id)
        
        return jsonify({
            'success': True,
            'message': f'Created {len(created_orders)} sample orders',
            'orderIds': created_orders
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def create_tracking_history(status, order_date):
    """Create tracking history based on order status"""
    history = []
    status_flow = ['pending', 'confirmed', 'shipped', 'out_for_delivery', 'delivered']
    
    if status == 'cancelled':
        history.append({
            'status': 'pending',
            'timestamp': order_date.isoformat(),
            'location': 'Order Received'
        })
        history.append({
            'status': 'cancelled',
            'timestamp': (order_date + timedelta(hours=2)).isoformat(),
            'location': 'Cancelled by Customer'
        })
        return history
    
    try:
        current_index = status_flow.index(status)
    except ValueError:
        current_index = 0
    
    for i in range(current_index + 1):
        event_date = order_date + timedelta(hours=i * 12 + random.randint(0, 6))
        history.append({
            'status': status_flow[i],
            'timestamp': event_date.isoformat(),
            'location': get_location_for_status(status_flow[i])
        })
    
    return history


# ============================================
# RECEIPT/INVOICE GENERATION
# ============================================

@app.route('/api/orders/<order_id>/receipt', methods=['GET'])
@verify_token
def get_order_receipt(order_id):
    """Get receipt data for an order"""
    try:
        user_id = request.user['uid']
        
        # Get order
        order_doc = db.collection('orders').document(order_id).get()
        
        if not order_doc.exists:
            return jsonify({'error': 'Order not found'}), 404
        
        order_data = order_doc.to_dict()
        
        # Verify ownership or admin
        if order_data.get('userId') != user_id:
            user_doc = db.collection('users').document(user_id).get()
            if not user_doc.exists or user_doc.to_dict().get('role') != 'admin':
                return jsonify({'error': 'Access denied'}), 403
        
        # Get user details
        customer_doc = db.collection('users').document(order_data['userId']).get()
        customer_data = customer_doc.to_dict() if customer_doc.exists else {}
        
        # Calculate totals
        subtotal = sum(item['price'] * item.get('quantity', 1) for item in order_data['items'])
        shipping = 5.99
        tax = subtotal * 0.08
        total = subtotal + shipping + tax
        
        receipt = {
            'invoiceNumber': f"INV-{order_id[:8].upper()}",
            'orderId': order_id,
            'orderDate': order_data.get('orderDate'),
            'status': order_data.get('status'),
            'customer': {
                'name': customer_data.get('name', 'Customer'),
                'email': customer_data.get('email', order_data.get('customerEmail', '')),
                'phone': customer_data.get('phone', ''),
                'address': order_data.get('shippingAddress', '')
            },
            'items': order_data.get('items', []),
            'payment': {
                'method': order_data.get('paymentMethod', ''),
                'transactionId': f"TXN{datetime.now().strftime('%Y%m%d%H%M%S')}",
                'status': 'Paid'
            },
            'totals': {
                'subtotal': round(subtotal, 2),
                'shipping': round(shipping, 2),
                'tax': round(tax, 2),
                'total': round(total, 2)
            },
            'company': {
                'name': 'ShopZone',
                'address': '123 Commerce Street, New York, NY 10001',
                'email': 'support@shopzone.com',
                'phone': '+1 (800) 123-4567'
            }
        }
        
        return jsonify({
            'success': True,
            'receipt': receipt
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================
# SEARCH AND FILTER
# ============================================

@app.route('/api/orders/search', methods=['GET'])
@verify_token
def search_orders():
    """Search orders by various criteria"""
    try:
        user_id = request.user['uid']
        query = request.args.get('q', '').lower()
        status = request.args.get('status')
        date_from = request.args.get('from')
        date_to = request.args.get('to')
        
        # Get user's orders
        orders_ref = db.collection('orders').where('userId', '==', user_id)
        
        if status and status != 'all':
            orders_ref = orders_ref.where('status', '==', status)
        
        orders = orders_ref.stream()
        
        result = []
        for order in orders:
            order_data = serialize_firestore_doc(order)
            
            # Text search in items
            if query:
                items_text = ' '.join([item.get('name', '').lower() for item in order_data.get('items', [])])
                if query not in items_text and query not in order_data.get('id', '').lower():
                    continue
            
            # Date filtering
            if date_from:
                order_date = order_data.get('orderDate', '')
                if order_date and order_date < date_from:
                    continue
            
            if date_to:
                order_date = order_data.get('orderDate', '')
                if order_date and order_date > date_to:
                    continue
            
            result.append(order_data)
        
        return jsonify({
            'success': True,
            'count': len(result),
            'orders': result
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================
# NOTIFICATIONS (OPTIONAL)
# ============================================

@app.route('/api/notifications', methods=['GET'])
@verify_token
def get_notifications():
    """Get user notifications"""
    try:
        user_id = request.user['uid']
        
        # Get recent order updates as notifications
        orders = db.collection('orders').where('userId', '==', user_id).limit(10).stream()
        
        notifications = []
        for order in orders:
            order_data = order.to_dict()
            status = order_data.get('status')
            
            notification = {
                'id': order.id,
                'type': 'order_update',
                'title': get_notification_title(status),
                'message': get_notification_message(status, order.id),
                'orderId': order.id,
                'timestamp': order_data.get('orderDate'),
                'read': False
            }
            notifications.append(notification)
        
        return jsonify({
            'success': True,
            'notifications': notifications
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def get_notification_title(status):
    """Get notification title based on status"""
    titles = {
        'pending': 'Order Received',
        'confirmed': 'Order Confirmed',
        'shipped': 'Order Shipped',
        'out_for_delivery': 'Out for Delivery',
        'delivered': 'Order Delivered',
        'cancelled': 'Order Cancelled'
    }
    return titles.get(status, 'Order Update')


def get_notification_message(status, order_id):
    """Get notification message based on status"""
    messages = {
        'pending': f'Your order #{order_id[:8]} has been received and is being processed.',
        'confirmed': f'Great news! Your order #{order_id[:8]} has been confirmed.',
        'shipped': f'Your order #{order_id[:8]} is on its way!',
        'out_for_delivery': f'Your order #{order_id[:8]} is out for delivery today!',
        'delivered': f'Your order #{order_id[:8]} has been delivered. Enjoy!',
        'cancelled': f'Your order #{order_id[:8]} has been cancelled.'
    }
    return messages.get(status, f'Your order #{order_id[:8]} has been updated.')


# ============================================
# ANALYTICS ENDPOINTS
# ============================================

@app.route('/api/admin/analytics/sales', methods=['GET'])
@verify_token
@admin_required
def get_sales_analytics():
    """Get sales analytics (admin only)"""
    try:
        period = request.args.get('period', '30')  # days
        
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=int(period))
        
        # Get orders in date range
        orders = db.collection('orders').stream()
        
        daily_sales = {}
        total_revenue = 0
        total_orders = 0
        
        for order in orders:
            order_data = order.to_dict()
            order_date = order_data.get('orderDate')
            
            if order_date:
                if hasattr(order_date, 'timestamp'):
                    order_datetime = datetime.fromtimestamp(order_date.timestamp())
                else:
                    order_datetime = order_date
                
                if start_date <= order_datetime <= end_date:
                    date_key = order_datetime.strftime('%Y-%m-%d')
                    
                    if order_data.get('status') != 'cancelled':
                        amount = order_data.get('totalAmount', 0)
                        
                        if date_key not in daily_sales:
                            daily_sales[date_key] = {'revenue': 0, 'orders': 0}
                        
                        daily_sales[date_key]['revenue'] += amount
                        daily_sales[date_key]['orders'] += 1
                        total_revenue += amount
                        total_orders += 1
        
        # Sort by date
        sorted_sales = sorted(daily_sales.items())
        
        return jsonify({
            'success': True,
            'analytics': {
                'period': f'{period} days',
                'totalRevenue': round(total_revenue, 2),
                'totalOrders': total_orders,
                'averageOrderValue': round(total_revenue / total_orders, 2) if total_orders > 0 else 0,
                'dailySales': [
                    {'date': date, 'revenue': data['revenue'], 'orders': data['orders']}
                    for date, data in sorted_sales
                ]
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/analytics/products', methods=['GET'])
@verify_token
@admin_required
def get_product_analytics():
    """Get product analytics (admin only)"""
    try:
        # Get all orders
        orders = db.collection('orders').stream()
        
        product_stats = {}
        
        for order in orders:
            order_data = order.to_dict()
            
            if order_data.get('status') != 'cancelled':
                for item in order_data.get('items', []):
                    name = item.get('name', 'Unknown')
                    quantity = item.get('quantity', 1)
                    price = item.get('price', 0)
                    
                    if name not in product_stats:
                        product_stats[name] = {
                            'name': name,
                            'totalSold': 0,
                            'totalRevenue': 0,
                            'image': item.get('image', '')
                        }
                    
                    product_stats[name]['totalSold'] += quantity
                    product_stats[name]['totalRevenue'] += price * quantity
        
        # Sort by total sold
        top_products = sorted(
            product_stats.values(),
            key=lambda x: x['totalSold'],
            reverse=True
        )[:10]
        
        return jsonify({
            'success': True,
            'topProducts': top_products
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================
# MAIN ENTRY POINT
# ============================================

if __name__ == '__main__':
    import random  # Import for sample data generation
    
    print("""
    ╔═══════════════════════════════════════════╗
    ║         SHOPZONE API SERVER               ║
    ║         Amazon Clone Backend              ║
    ╠═══════════════════════════════════════════╣
    ║  Endpoints:                               ║
    ║  • GET  /                    - Home       ║
    ║  • GET  /api/health          - Health     ║
    ║  • GET  /api/orders          - Orders     ║
    ║  • POST /api/orders          - Create     ║
    ║  • GET  /api/orders/<id>     - Details    ║
    ║  • POST /api/orders/<id>/cancel - Cancel  ║
    ║  • GET  /api/orders/<id>/track  - Track   ║
    ║  • GET  /api/admin/orders    - All Orders ║
    ║  • PUT  /api/admin/orders/<id>/status     ║
    ║  • GET  /api/admin/users     - All Users  ║
    ║  • GET  /api/admin/stats     - Statistics ║
    ╚═══════════════════════════════════════════╝
    """)
    
    # Run Flask development server
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True
    )