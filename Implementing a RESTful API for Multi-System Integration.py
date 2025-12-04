#!/usr/bin/env python
# coding: utf-8

# In[1]:


# Install dependencies
get_ipython().system('pip install flask flask-restx flask-cors requests')


# In[2]:


# Import libraries
import json
import uuid
import threading
import time
from datetime import datetime, timedelta
from functools import wraps
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict, field

# Flask imports
from flask import Flask, request, jsonify
from flask_restx import Api, Resource, fields, reqparse
from flask_cors import CORS

print("Libraries imported successfully!")


# In[3]:


# Data Models
@dataclass
class Book:
    id: str
    title: str
    author: str
    isbn: str
    price: float
    stock_quantity: int
    category: str

@dataclass 
class OrderItem:
    book_id: str
    quantity: int
    price: float
    total: float = 0.0

@dataclass
class Order:
    id: str
    customer_id: str
    items: List[OrderItem]
    total_amount: float
    status: str  # pending, paid, shipped, delivered, cancelled
    payment_status: str  # pending, completed, failed, refunded
    created_at: str
    updated_at: Optional[str] = None

@dataclass
class Payment:
    id: str
    order_id: str
    amount: float
    payment_method: str  # credit_card, debit_card, cash
    status: str  # pending, completed, failed
    transaction_id: Optional[str]
    processed_at: str

@dataclass
class Delivery:
    id: str
    order_id: str
    customer_address: str
    customer_name: str
    customer_phone: str
    status: str  # pending, shipped, in_transit, delivered
    tracking_number: Optional[str]
    estimated_delivery: Optional[str]
    created_at: str
    updated_at: Optional[str] = None

print("Data models defined successfully!")


# In[4]:


# Mock Database
class MockDatabase:
    def __init__(self):
        self.books = [
            Book(
                id="1", 
                title="The Great Gatsby", 
                author="F. Scott Fitzgerald",
                isbn="9780743273565", 
                price=12.99, 
                stock_quantity=50,
                category="Fiction"
            ),
            Book(
                id="2", 
                title="To Kill a Mockingbird", 
                author="Harper Lee",
                isbn="9780061120084", 
                price=14.99, 
                stock_quantity=30,
                category="Fiction"
            ),
            Book(
                id="3", 
                title="1984", 
                author="George Orwell",
                isbn="9780451524935", 
                price=10.99, 
                stock_quantity=25,
                category="Science Fiction"
            ),
            Book(
                id="4", 
                title="The Hobbit", 
                author="J.R.R. Tolkien",
                isbn="9780547928227", 
                price=15.99, 
                stock_quantity=40,
                category="Fantasy"
            ),
            Book(
                id="5", 
                title="Pride and Prejudice", 
                author="Jane Austen",
                isbn="9781503290563", 
                price=9.99, 
                stock_quantity=35,
                category="Classic"
            )
        ]
        self.orders = []
        self.payments = []
        self.deliveries = []

# Initialize database
db = MockDatabase()

print(f" Mock database initialized with {len(db.books)} books")
print(f" Sample book: '{db.books[0].title}' by {db.books[0].author} - ${db.books[0].price}")


# In[5]:


# Authentication Setup
API_KEYS = {
    "inventory_system": "inventory-secret-2024",
    "sales_system": "sales-secret-2024", 
    "delivery_system": "delivery-secret-2024",
    "admin": "bookstore-admin-2024"
}

def require_api_key(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get('X-API-Key')
        if not api_key:
            return {'error': 'API key is required'}, 401
        if api_key not in API_KEYS.values():
            return {'error': 'Invalid API key'}, 401
        return f(*args, **kwargs)
    return decorated_function

print("Authentication setup complete!")
print("Available API Keys:")
for system, key in API_KEYS.items():
    print(f"  {system}: {key}")


# In[6]:


# Flask Application Setup
app = Flask(__name__)
CORS(app)  # Enable CORS

# Create RESTX API
api = Api(app, 
          version='1.0', 
          title='Bookstore Management API',
          description='Complete API for Inventory, Sales, and Delivery Systems',
          doc='/docs/',
          prefix='/api/v1')

print(" Flask application initialized!")
print(" API Documentation will be available at: http://127.0.0.1:5000/docs/")


# In[7]:


# Swagger Documentation Models
# Book model
book_model = api.model('Book', {
    'id': fields.String(required=True, description='Book ID'),
    'title': fields.String(required=True, description='Book title'),
    'author': fields.String(required=True, description='Book author'),
    'isbn': fields.String(required=True, description='ISBN'),
    'price': fields.Float(required=True, description='Price'),
    'stock_quantity': fields.Integer(required=True, description='Stock quantity'),
    'category': fields.String(required=True, description='Category')
})

# Order item model
order_item_model = api.model('OrderItem', {
    'book_id': fields.String(required=True, description='Book ID'),
    'quantity': fields.Integer(required=True, description='Quantity', min=1)
})

# Order model
order_model = api.model('Order', {
    'customer_id': fields.String(required=True, description='Customer ID'),
    'items': fields.List(fields.Nested(order_item_model), required=True, description='Order items')
})

# Payment model
payment_model = api.model('Payment', {
    'payment_method': fields.String(required=True, description='Payment method', 
                                   enum=['credit_card', 'debit_card', 'cash']),
    'card_number': fields.String(description='Card number (for card payments)'),
    'expiry_date': fields.String(description='Expiry date MM/YY'),
    'cvv': fields.String(description='CVV')
})

# Delivery model
delivery_model = api.model('Delivery', {
    'order_id': fields.String(required=True, description='Order ID'),
    'customer_address': fields.String(required=True, description='Delivery address'),
    'customer_name': fields.String(required=True, description='Customer name'),
    'customer_phone': fields.String(required=True, description='Customer phone')
})

# Delivery update model
delivery_update_model = api.model('DeliveryUpdate', {
    'status': fields.String(required=True, description='Delivery status', 
                           enum=['pending', 'shipped', 'in_transit', 'delivered'])
})

# Create namespaces
inventory_ns = api.namespace('inventory', description='Inventory System Operations')
sales_ns = api.namespace('sales', description='Sales System Operations') 
delivery_ns = api.namespace('delivery', description='Delivery System Operations')

print("API models and namespaces created for Swagger documentation")


# In[8]:


# Inventory System API
@inventory_ns.route('/books')
class BookCollection(Resource):
    @inventory_ns.doc('list_books', description='Get all books from inventory')
    @inventory_ns.marshal_list_with(book_model)
    @require_api_key
    def get(self):
        """Get all books"""
        return [asdict(book) for book in db.books]

@inventory_ns.route('/books/<string:book_id>')
@inventory_ns.response(404, 'Book not found')
@inventory_ns.param('book_id', 'The book identifier')
class BookResource(Resource):
    @inventory_ns.doc('get_book', description='Get book details by ID')
    @inventory_ns.marshal_with(book_model)
    @require_api_key
    def get(self, book_id):
        """Get book by ID"""
        book = next((b for b in db.books if b.id == book_id), None)
        if not book:
            api.abort(404, f"Book {book_id} not found")
        return asdict(book)

@inventory_ns.route('/books/search')
class BookSearch(Resource):
    @inventory_ns.doc('search_books', description='Search books by criteria')
    @inventory_ns.expect(api.model('SearchParams', {
        'title': fields.String(description='Title contains'),
        'author': fields.String(description='Author name'),
        'category': fields.String(description='Book category'),
        'min_price': fields.Float(description='Minimum price'),
        'max_price': fields.Float(description='Maximum price')
    }))
    @require_api_key
    def post(self):
        """Search books"""
        data = request.json or {}
        filtered_books = db.books
        
        if 'title' in data:
            filtered_books = [b for b in filtered_books if data['title'].lower() in b.title.lower()]
        
        if 'author' in data:
            filtered_books = [b for b in filtered_books if data['author'].lower() in b.author.lower()]
        
        if 'category' in data:
            filtered_books = [b for b in filtered_books if b.category.lower() == data['category'].lower()]
        
        if 'min_price' in data:
            filtered_books = [b for b in filtered_books if b.price >= data['min_price']]
        
        if 'max_price' in data:
            filtered_books = [b for b in filtered_books if b.price <= data['max_price']]
        
        return [asdict(book) for book in filtered_books]

@inventory_ns.route('/books/<string:book_id>/stock')
@inventory_ns.param('book_id', 'The book identifier')
class BookStock(Resource):
    @inventory_ns.doc('update_stock', description='Update book stock quantity')
    @inventory_ns.expect(api.model('StockUpdate', {
        'quantity': fields.Integer(required=True, description='New stock quantity', min=0)
    }))
    @require_api_key
    def put(self, book_id):
        """Update stock"""
        book = next((b for b in db.books if b.id == book_id), None)
        if not book:
            return {'error': f"Book {book_id} not found"}, 404
        
        data = request.json
        if 'quantity' not in data:
            return {'error': 'Quantity is required'}, 400
        
        book.stock_quantity = data['quantity']
        return {
            'message': 'Stock updated successfully',
            'book_id': book_id,
            'new_stock': book.stock_quantity
        }

print("Inventory System endpoints created")
print("   GET    /api/v1/inventory/books")
print("   GET    /api/v1/inventory/books/{book_id}")
print("   POST   /api/v1/inventory/books/search")
print("   PUT    /api/v1/inventory/books/{book_id}/stock")


# In[9]:


# Sales System API
@sales_ns.route('/orders')
class OrderCollection(Resource):
    @sales_ns.doc('list_orders', description='Get all orders')
    @require_api_key
    def get(self):
        """Get all orders"""
        orders_data = []
        for order in db.orders:
            order_dict = asdict(order)
            order_dict['items'] = [asdict(item) for item in order.items]
            orders_data.append(order_dict)
        
        return {
            'count': len(orders_data),
            'orders': orders_data
        }

    @sales_ns.doc('create_order', description='Place a new order')
    @sales_ns.expect(order_model)
    @sales_ns.response(201, 'Order created successfully')
    @require_api_key
    def post(self):
        """Create order"""
        data = request.json
        
        # Validation
        if 'customer_id' not in data or 'items' not in data:
            return {'error': 'customer_id and items are required'}, 400
        
        if not isinstance(data['items'], list) or len(data['items']) == 0:
            return {'error': 'items must be a non-empty list'}, 400
        
        # Process items
        total_amount = 0
        order_items = []
        
        for item_data in data['items']:
            if 'book_id' not in item_data or 'quantity' not in item_data:
                return {'error': 'Each item must have book_id and quantity'}, 400
            
            book = next((b for b in db.books if b.id == item_data['book_id']), None)
            if not book:
                return {'error': f"Book {item_data['book_id']} not found"}, 404
            
            if book.stock_quantity < item_data['quantity']:
                return {'error': f"Insufficient stock for '{book.title}'. Available: {book.stock_quantity}"}, 400
            
            item_total = book.price * item_data['quantity']
            total_amount += item_total
            
            order_items.append(OrderItem(
                book_id=item_data['book_id'],
                quantity=item_data['quantity'],
                price=book.price,
                total=item_total
            ))
        
        # Create order
        order = Order(
            id=str(uuid.uuid4()),
            customer_id=data['customer_id'],
            items=order_items,
            total_amount=total_amount,
            status='pending',
            payment_status='pending',
            created_at=datetime.now().isoformat()
        )
        
        db.orders.append(order)
        
        return {
            'message': 'Order created successfully',
            'order_id': order.id,
            'total_amount': total_amount,
            'items': [asdict(item) for item in order.items],
            'next_step': f'Process payment at POST /api/v1/sales/orders/{order.id}/pay'
        }, 201

@sales_ns.route('/orders/<string:order_id>')
@sales_ns.param('order_id', 'The order identifier')
class OrderResource(Resource):
    @sales_ns.doc('get_order', description='Get order details')
    @require_api_key
    def get(self, order_id):
        """Get order by ID"""
        order = next((o for o in db.orders if o.id == order_id), None)
        if not order:
            return {'error': f"Order {order_id} not found"}, 404
        
        order_dict = asdict(order)
        order_dict['items'] = [asdict(item) for item in order.items]
        
        # Get payment if exists
        payment = next((p for p in db.payments if p.order_id == order_id), None)
        if payment:
            order_dict['payment'] = asdict(payment)
        
        return order_dict

@sales_ns.route('/orders/<string:order_id>/pay')
@sales_ns.param('order_id', 'The order identifier')
class OrderPayment(Resource):
    @sales_ns.doc('process_payment', description='Process payment for an order')
    @sales_ns.expect(payment_model)
    @require_api_key
    def post(self, order_id):
        """Process payment"""
        order = next((o for o in db.orders if o.id == order_id), None)
        if not order:
            return {'error': f"Order {order_id} not found"}, 404
        
        if order.payment_status == 'completed':
            return {'error': 'Payment already processed for this order'}, 400
        
        if order.status == 'cancelled':
            return {'error': 'Cannot process payment for cancelled order'}, 400
        
        data = request.json
        
        # Validate payment method
        valid_methods = ['credit_card', 'debit_card', 'cash']
        if 'payment_method' not in data or data['payment_method'] not in valid_methods:
            return {'error': f'payment_method must be one of: {valid_methods}'}, 400
        
        # Simulate payment processing
        import random
        payment_successful = random.random() > 0.1  # 90% success rate
        
        if payment_successful:
            payment_status = 'completed'
            order_status = 'paid'
            transaction_id = f"TXN{str(uuid.uuid4())[:8].upper()}"
        else:
            payment_status = 'failed'
            order_status = 'pending'
            transaction_id = None
        
        # Create payment record
        payment = Payment(
            id=str(uuid.uuid4()),
            order_id=order_id,
            amount=order.total_amount,
            payment_method=data['payment_method'],
            status=payment_status,
            transaction_id=transaction_id,
            processed_at=datetime.now().isoformat()
        )
        
        db.payments.append(payment)
        
        # Update order
        order.payment_status = payment_status
        order.status = order_status
        order.updated_at = datetime.now().isoformat()
        
        # If payment successful, update inventory
        if payment_status == 'completed':
            for item in order.items:
                book = next((b for b in db.books if b.id == item.book_id), None)
                if book:
                    book.stock_quantity -= item.quantity
        
        return {
            'message': 'Payment processed',
            'payment_id': payment.id,
            'status': payment_status,
            'transaction_id': transaction_id,
            'amount': order.total_amount,
            'next_step': f'Create delivery at POST /api/v1/delivery/' if payment_status == 'completed' else 'Payment failed, please retry'
        }

@sales_ns.route('/orders/<string:order_id>/cancel')
@sales_ns.param('order_id', 'The order identifier')
class OrderCancel(Resource):
    @sales_ns.doc('cancel_order', description='Cancel an order')
    @require_api_key
    def post(self, order_id):
        """Cancel order"""
        order = next((o for o in db.orders if o.id == order_id), None)
        if not order:
            return {'error': f"Order {order_id} not found"}, 404
        
        if order.status == 'cancelled':
            return {'error': 'Order is already cancelled'}, 400
        
        if order.status == 'delivered':
            return {'error': 'Cannot cancel delivered order'}, 400
        
        # Restore inventory if payment was completed
        if order.payment_status == 'completed':
            for item in order.items:
                book = next((b for b in db.books if b.id == item.book_id), None)
                if book:
                    book.stock_quantity += item.quantity
        
        order.status = 'cancelled'
        order.payment_status = 'refunded' if order.payment_status == 'completed' else 'cancelled'
        order.updated_at = datetime.now().isoformat()
        
        return {
            'message': 'Order cancelled successfully',
            'order_id': order_id,
            'status': order.status
        }

print("Sales System endpoints created")
print("   GET    /api/v1/sales/orders")
print("   POST   /api/v1/sales/orders")
print("   GET    /api/v1/sales/orders/{order_id}")
print("   POST   /api/v1/sales/orders/{order_id}/pay")
print("   POST   /api/v1/sales/orders/{order_id}/cancel")


# In[10]:


# System Status Endpoint
@api.route('/status')
class SystemStatus(Resource):
    def get(self):
        """Get system status"""
        return {
            'status': 'operational',
            'timestamp': datetime.now().isoformat(),
            'version': '1.0',
            'systems': {
                'inventory': {
                    'books_count': len(db.books),
                    'total_stock': sum(b.stock_quantity for b in db.books),
                    'low_stock': sum(1 for b in db.books if b.stock_quantity < 10)
                },
                'sales': {
                    'orders_count': len(db.orders),
                    'pending_orders': sum(1 for o in db.orders if o.status == 'pending'),
                    'total_revenue': sum(o.total_amount for o in db.orders if o.payment_status == 'completed'),
                    'avg_order_value': sum(o.total_amount for o in db.orders if o.payment_status == 'completed') / max(1, len([o for o in db.orders if o.payment_status == 'completed']))
                },
                'delivery': {
                    'deliveries_count': len(db.deliveries),
                    'pending_deliveries': sum(1 for d in db.deliveries if d.status == 'pending'),
                    'delivered_count': sum(1 for d in db.deliveries if d.status == 'delivered')
                }
            },
            'endpoints': {
                'documentation': '/docs/',
                'inventory': '/api/v1/inventory/',
                'sales': '/api/v1/sales/',
                'delivery': '/api/v1/delivery/'
            },
            'authentication': 'Use X-API-Key header with valid key'
        }

print("System status endpoint created")
print("   GET /api/v1/status - Check system health and statistics")


# In[11]:


# Start Flask Server
def run_flask_app():
    """Run Flask app in background thread"""
    print("Starting Bookstore Management API Server...")
    print("=" * 60)
    print("API Documentation: http://127.0.0.1:5000/docs/")
    print("System Status:    http://127.0.0.1:5000/api/v1/status")
    print("=" * 60)
    print("\n Available API Keys for Testing:")
    for system, key in API_KEYS.items():
        print(f"   • {system:20} → {key}")
    
    print("\n Test with curl commands:")
    print("""   # Check system status
   curl -X GET "http://127.0.0.1:5000/api/v1/status" \\
        -H "X-API-Key: bookstore-admin-2024"
   
   # Get all books
   curl -X GET "http://127.0.0.1:5000/api/v1/inventory/books" \\
        -H "X-API-Key: inventory-secret-2024"
   
   # Place an order
   curl -X POST "http://127.0.0.1:5000/api/v1/sales/orders" \\
        -H "Content-Type: application/json" \\
        -H "X-API-Key: sales-secret-2024" \\
        -d '{"customer_id": "test_customer", "items": [{"book_id": "1", "quantity": 2}]}'""")
    print("\n" + "=" * 60)
    
    # Run Flask app
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)

# Start server in background thread
import threading
flask_thread = threading.Thread(target=run_flask_app, daemon=True)
flask_thread.start()

# Give server time to start
time.sleep(3)
print("Flask server is running in the background!")
print(" Keep this notebook running to keep the API server alive.")


# In[12]:


# Test API with Python
import requests

BASE_URL = "http://127.0.0.1:5000/api/v1"

def test_system_status():
    """Test system status endpoint"""
    print("Testing System Status...")
    headers = {"X-API-Key": "bookstore-admin-2024"}
    response = requests.get(f"{BASE_URL}/status", headers=headers)
    
    if response.status_code == 200:
        data = response.json()
        print(f" System Status: {data['status']}")
        print(f" Books in inventory: {data['systems']['inventory']['books_count']}")
        print(f" Total revenue: ${data['systems']['sales']['total_revenue']:.2f}")
    else:
        print(f" Error: {response.status_code}")
    
    return response.status_code == 200

def test_inventory_system():
    """Test inventory endpoints"""
    print("\nTesting Inventory System...")
    headers = {"X-API-Key": "inventory-secret-2024"}
    
    # Get all books
    response = requests.get(f"{BASE_URL}/inventory/books", headers=headers)
    if response.status_code == 200:
        books = response.json()
        print(f" Retrieved {len(books)} books")
        
        # Get first book details
        if books:
            book_id = books[0]['id']
            response = requests.get(f"{BASE_URL}/inventory/books/{book_id}", headers=headers)
            if response.status_code == 200:
                book = response.json()
                print(f" Book details: '{book['title']}' by {book['author']}")
    else:
        print(f" Error getting books: {response.status_code}")

def test_sales_system():
    """Test sales system with full order flow"""
    print("\nTesting Sales System...")
    sales_headers = {
        "X-API-Key": "sales-secret-2024",
        "Content-Type": "application/json"
    }
    
    # Create an order
    order_data = {
        "customer_id": "jupyter_test_user",
        "items": [
            {"book_id": "1", "quantity": 1},
            {"book_id": "3", "quantity": 2}
        ]
    }
    
    response = requests.post(f"{BASE_URL}/sales/orders", 
                           json=order_data, 
                           headers=sales_headers)
    
    if response.status_code == 201:
        order_result = response.json()
        order_id = order_result['order_id']
        print(f" Order created: {order_id}")
        print(f"   Total amount: ${order_result['total_amount']}")
        
        # Process payment
        payment_data = {
            "payment_method": "credit_card",
            "card_number": "4111111111111111",
            "expiry_date": "12/25",
            "cvv": "123"
        }
        
        response = requests.post(f"{BASE_URL}/sales/orders/{order_id}/pay",
                               json=payment_data,
                               headers=sales_headers)
        
        if response.status_code == 200:
            payment_result = response.json()
            print(f" Payment processed: {payment_result['status']}")
            
            # Return order_id for delivery testing
            return order_id if payment_result['status'] == 'completed' else None
        else:
            print(f" Payment failed: {response.json()}")
    else:
        print(f" Order creation failed: {response.json()}")
    
    return None

def test_delivery_system(order_id):
    """Test delivery system"""
    if not order_id:
        print("\n Cannot test delivery - no successful order")
        return
    
    print("\nTesting Delivery System...")
    delivery_headers = {
        "X-API-Key": "delivery-secret-2024",
        "Content-Type": "application/json"
    }
    
    # Create delivery
    delivery_data = {
        "order_id": order_id,
        "customer_address": "456 Jupyter Notebook St, Data Science City",
        "customer_name": "Test User",
        "customer_phone": "555-0123"
    }
    
    response = requests.post(f"{BASE_URL}/delivery/",
                           json=delivery_data,
                           headers=delivery_headers)
    
    if response.status_code == 201:
        delivery_result = response.json()
        delivery_id = delivery_result['delivery_id']
        tracking_number = delivery_result['tracking_number']
        
        print(f" Delivery created: {delivery_id}")
        print(f"   Tracking number: {tracking_number}")
        
        # Track delivery
        response = requests.get(f"{BASE_URL}/delivery/track/{tracking_number}",
                              headers=delivery_headers)
        
        if response.status_code == 200:
            print(f" Delivery tracked successfully")
            
        # Update delivery status
        update_data = {"status": "shipped"}
        response = requests.put(f"{BASE_URL}/delivery/{delivery_id}",
                              json=update_data,
                              headers=delivery_headers)
        
        if response.status_code == 200:
            print(f" Delivery status updated to: shipped")
    else:
        print(f" Delivery creation failed: {response.json()}")

# Run all tests
print("Running API Tests...")
print("=" * 60)

if test_system_status():
    test_inventory_system()
    order_id = test_sales_system()
    test_delivery_system(order_id)

print("\n" + "=" * 60)
print(" API Testing Complete!")
print(f" Access full documentation at: http://127.0.0.1:5000/docs/")


# In[ ]:


#  Interactive Dashboard
def display_dashboard():
    """Display system dashboard"""
    print("\n" + "=" * 60)
    print(" BOOKSTORE MANAGEMENT SYSTEM DASHBOARD")
    print("=" * 60)
    
    # Inventory Stats
    total_stock = sum(b.stock_quantity for b in db.books)
    low_stock = sum(1 for b in db.books if b.stock_quantity < 10)
    
    print(f"\n INVENTORY SYSTEM")
    print(f"   • Total Books: {len(db.books)}")
    print(f"   • Total Stock: {total_stock} items")
    print(f"   • Low Stock (<10): {low_stock} books")
    
    # Sales Stats
    total_orders = len(db.orders)
    pending_orders = sum(1 for o in db.orders if o.status == 'pending')
    completed_orders = sum(1 for o in db.orders if o.payment_status == 'completed')
    total_revenue = sum(o.total_amount for o in db.orders if o.payment_status == 'completed')
    
    print(f"\n SALES SYSTEM")
    print(f"   • Total Orders: {total_orders}")
    print(f"   • Pending Orders: {pending_orders}")
    print(f"   • Completed Orders: {completed_orders}")
    print(f"   • Total Revenue: ${total_revenue:.2f}")
    
    # Delivery Stats
    total_deliveries = len(db.deliveries)
    pending_deliveries = sum(1 for d in db.deliveries if d.status == 'pending')
    delivered_count = sum(1 for d in db.deliveries if d.status == 'delivered')
    
    print(f"\n DELIVERY SYSTEM")
    print(f"   • Total Deliveries: {total_deliveries}")
    print(f"   • Pending: {pending_deliveries}")
    print(f"   • Delivered: {delivered_count}")
    
    # Recent Activity
    print(f"\n RECENT ACTIVITY")
    if db.orders:
        recent_order = db.orders[-1]
        print(f"   • Last Order: {recent_order.id} (${recent_order.total_amount})")
    if db.deliveries:
        recent_delivery = db.deliveries[-1]
        print(f"   • Last Delivery: {recent_delivery.tracking_number} ({recent_delivery.status})")
    
    print("\n" + "=" * 60)
    print(" Quick Links:")
    print(f"   • API Docs: http://127.0.0.1:5000/docs/")
    print(f"   • System Status: http://127.0.0.1:5000/api/v1/status")
    print(f"   • Inventory: http://127.0.0.1:5000/api/v1/inventory/books")
    print("=" * 60)

# Display dashboard
display_dashboard()


# In[ ]:


# Reset Database Function
#def reset_system():
    #"""Reset the entire system"""
    #global db
    #db = MockDatabase()
    #print("\n" + "=" * 60)
    #print(" SYSTEM RESET COMPLETE")
    #print("=" * 60)
    #print(" All data has been reset to initial state")
    #print(f" Books: {len(db.books)}")
    #print(f" Orders: {len(db.orders)}")
    #print(f" Deliveries: {len(db.deliveries)}")
    #print("=" * 60)
    #return True

# Uncomment to reset system
# reset_system()


# In[ ]:


# Sample API Usage Examples
print("SAMPLE API USAGE")
print("=" * 60)

print("\n1. GET ALL BOOKS:")
print("   curl -X GET 'http://127.0.0.1:5000/api/v1/inventory/books' \\")
print("        -H 'X-API-Key: inventory-secret-2024'")

print("\n2. SEARCH BOOKS:")
print("   curl -X POST 'http://127.0.0.1:5000/api/v1/inventory/books/search' \\")
print("        -H 'Content-Type: application/json' \\")
print("        -H 'X-API-Key: inventory-secret-2024' \\")
print("        -d '{\"category\": \"Fiction\", \"max_price\": 15}'")

print("\n3. PLACE AN ORDER:")
print("   curl -X POST 'http://127.0.0.1:5000/api/v1/sales/orders' \\")
print("        -H 'Content-Type: application/json' \\")
print("        -H 'X-API-Key: sales-secret-2024' \\")
print("        -d '{")
print("          \"customer_id\": \"john_doe\",")
print("          \"items\": [")
print("            {\"book_id\": \"1\", \"quantity\": 1},")
print("            {\"book_id\": \"2\", \"quantity\": 2}")
print("          ]")
print("        }'")

print("\n4. PROCESS PAYMENT:")
print("   curl -X POST 'http://127.0.0.1:5000/api/v1/sales/orders/ORDER_ID/pay' \\")
print("        -H 'Content-Type: application/json' \\")
print("        -H 'X-API-Key: sales-secret-2024' \\")
print("        -d '{")
print("          \"payment_method\": \"credit_card\",")
print("          \"card_number\": \"4111111111111111\",")
print("          \"expiry_date\": \"12/25\",")
print("          \"cvv\": \"123\"")
print("        }'")

print("\n5. CREATE DELIVERY:")
print("   curl -X POST 'http://127.0.0.1:5000/api/v1/delivery/' \\")
print("        -H 'Content-Type: application/json' \\")
print("        -H 'X-API-Key: delivery-secret-2024' \\")
print("        -d '{")
print("          \"order_id\": \"ORDER_ID\",")
print("          \"customer_address\": \"123 Main St\",")
print("          \"customer_name\": \"John Doe\",")
print("          \"customer_phone\": \"555-0123\"")
print("        }'")

print("\n6. TRACK DELIVERY:")
print("   curl -X GET 'http://127.0.0.1:5000/api/v1/delivery/track/TRACKING_NUMBER' \\")
print("        -H 'X-API-Key: delivery-secret-2024'")

print("\n" + "=" * 60)
print(" Tip: Replace ORDER_ID and TRACKING_NUMBER with actual values")


# In[ ]:


# Keep Server Running
print("SERVER STATUS")
print("=" * 60)
print("The Flask API server is running in the background.")
print("To keep it alive, DO NOT close this notebook.")
print("\nTo stop the server, interrupt the notebook kernel.")
print("\nCurrent server uptime:")

import time
start_time = time.time()

try:
    while True:
        elapsed = time.time() - start_time
        hours = int(elapsed // 3600)
        minutes = int((elapsed % 3600) // 60)
        seconds = int(elapsed % 60)
        
        # Clear line and print time
        print(f"\r  Server uptime: {hours:02d}:{minutes:02d}:{seconds:02d}", end="")
        time.sleep(1)
        
except KeyboardInterrupt:
    print("\n\n  Server monitoring stopped.")
    print(" The API server is still running in the background.")


# In[ ]:


# Quick Test Functions
def quick_test():
    #"""Run a quick test of all systems"""
    print(" Running Quick Test...")
    
    # Test inventory
    headers = {"X-API-Key": "inventory-secret-2024"}
    response = requests.get(f"{BASE_URL}/inventory/books", headers=headers)
    print(f" Inventory: {'' if response.status_code == 200 else ''} {len(response.json()) if response.status_code == 200 else 0} books")
    
    # Test sales
    headers = {"X-API-Key": "sales-secret-2024", "Content-Type": "application/json"}
    response = requests.get(f"{BASE_URL}/sales/orders", headers=headers)
    print(f" Sales: {'' if response.status_code == 200 else ''} {response.json()['count'] if response.status_code == 200 else 0} orders")
    
    # Test delivery
    headers = {"X-API-Key": "delivery-secret-2024"}
    response = requests.get(f"{BASE_URL}/delivery/", headers=headers)
    print(f" Delivery: {'' if response.status_code == 200 else ''} {len(response.json()) if response.status_code == 200 else 0} deliveries")
    
    # Test system status
    headers = {"X-API-Key": "bookstore-admin-2024"}
    response = requests.get(f"{BASE_URL}/status", headers=headers)
    print(f" System: {'' if response.status_code == 200 else ''} {response.json()['status'] if response.status_code == 200 else 'Error'}")
    
    print("\n All systems operational!" if response.status_code == 200 else "\n Some systems failed")

def create_sample_order():
    #"""Create a sample order for testing"""
    print("\n Creating Sample Order...")
    
    sales_headers = {
        "X-API-Key": "sales-secret-2024",
        "Content-Type": "application/json"
    }
    
    order_data = {
        "customer_id": "sample_customer_" + str(uuid.uuid4())[:8],
        "items": [
            {"book_id": "1", "quantity": 1},
            {"book_id": "4", "quantity": 1}
        ]
    }
    
    response = requests.post(f"{BASE_URL}/sales/orders", 
                           json=order_data, 
                           headers=sales_headers)
    
    if response.status_code == 201:
        result = response.json()
        print(f" Sample order created: {result['order_id']}")
        print(f"   Total: ${result['total_amount']}")
        return result['order_id']
    else:
        print(f" Failed: {response.json()}")
        return None

# Uncomment to run quick tests
# quick_test()
# order_id = create_sample_order()


# In[ ]:




