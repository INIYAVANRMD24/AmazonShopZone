const firebaseConfig = {
  apiKey: "AIzaSyDExP27PUj-ra5vL3tF9ZXwKI15ETfBJMo",
  authDomain: "shopzone-orders-93c8d.firebaseapp.com",
  projectId: "shopzone-orders-93c8d",
  storageBucket: "shopzone-orders-93c8d.firebasestorage.app",
  messagingSenderId: "1071467177142",
  appId: "1:1071467177142:web:c24a4605cbe45369d87217",
  measurementId: "G-EV125VTHC3"
};

// Initialize Firebase
let db, auth;

function initApp() {
    try {
        // Check if Firebase is already initialized
        if (!firebase.apps.length) {
            firebase.initializeApp(firebaseConfig);
        }
        
        db = firebase.firestore();
        auth = firebase.auth();
        
        console.log('Firebase initialized successfully');
    } catch (error) {
        console.error('Firebase initialization error:', error);
        showToast('Error connecting to database', 'error');
    }
}

// ============================================
// 2. AUTHENTICATION FUNCTIONS
// ============================================

/**
 * Sign up new user
 */
/**
 * Sign up new user - FIXED VERSION
 */
async function signupUser(email, password, name, phone, address) {
    try {
        console.log('Starting signup process...');
        
        // Step 1: Create user in Firebase Auth
        const userCredential = await auth.createUserWithEmailAndPassword(email, password);
        const user = userCredential.user;
        console.log('User created in Auth:', user.uid);
        
        // Step 2: Update display name
        await user.updateProfile({
            displayName: name
        });
        console.log('Display name updated');
        
        // Step 3: Store user data in Firestore
        const userData = {
            email: email,
            name: name,
            phone: phone,
            address: address,
            role: 'customer',  // Default role
            createdAt: firebase.firestore.FieldValue.serverTimestamp()
        };
        
        console.log('Saving user data to Firestore...');
        
        await db.collection('users').doc(user.uid).set(userData);
        
        console.log('User data saved to Firestore successfully!');
        
        return user;
        
    } catch (error) {
        console.error('Signup error:', error);
        console.error('Error code:', error.code);
        console.error('Error message:', error.message);
        throw error;
    }
}

/**
 * Login existing user
 */
async function loginUser(email, password) {
    try {
        const userCredential = await auth.signInWithEmailAndPassword(email, password);
        return userCredential.user;
    } catch (error) {
        console.error('Login error:', error);
        throw error;
    }
}

/**
 * Google Sign In
 */
async function googleSignIn() {
    try {
        const provider = new firebase.auth.GoogleAuthProvider();
        const result = await auth.signInWithPopup(provider);
        const user = result.user;
        
        // Check if user document exists, if not create one
        const userDoc = await db.collection('users').doc(user.uid).get();
        
        if (!userDoc.exists) {
            await db.collection('users').doc(user.uid).set({
                email: user.email,
                name: user.displayName,
                phone: user.phoneNumber || '',
                address: '',
                createdAt: firebase.firestore.FieldValue.serverTimestamp(),
                role: 'customer'
            });
        }
        
        return user;
    } catch (error) {
        console.error('Google sign in error:', error);
        throw error;
    }
}

/**
 * Logout user
 */
async function logoutUser() {
    try {
        await auth.signOut();
        return true;
    } catch (error) {
        console.error('Logout error:', error);
        throw error;
    }
}

/**
 * Get user details from Firestore
 */
async function getUserDetails(userId) {
    try {
        const doc = await db.collection('users').doc(userId).get();
        if (doc.exists) {
            return { id: doc.id, ...doc.data() };
        }
        return null;
    } catch (error) {
        console.error('Error getting user details:', error);
        return null;
    }
}

// ============================================
// 3. ORDER FUNCTIONS
// ============================================

/**
 * Get orders for current user
 */
async function getUserOrders(userId) {
    try {
        const snapshot = await db.collection('orders')
            .where('userId', '==', userId)
            .orderBy('orderDate', 'desc')
            .get();
        
        const orders = [];
        snapshot.forEach(doc => {
            orders.push({ id: doc.id, ...doc.data() });
        });
        
        return orders;
    } catch (error) {
        console.error('Error getting orders:', error);
        
        // If index doesn't exist, get orders without ordering
        if (error.code === 'failed-precondition') {
            const snapshot = await db.collection('orders')
                .where('userId', '==', userId)
                .get();
            
            const orders = [];
            snapshot.forEach(doc => {
                orders.push({ id: doc.id, ...doc.data() });
            });
            
            // Sort manually
            orders.sort((a, b) => {
                const dateA = a.orderDate?.toDate ? a.orderDate.toDate() : new Date(a.orderDate);
                const dateB = b.orderDate?.toDate ? b.orderDate.toDate() : new Date(b.orderDate);
                return dateB - dateA;
            });
            
            return orders;
        }
        
        return [];
    }
}

/**
 * Get all orders (admin)
 */
async function getAllOrders() {
    try {
        const snapshot = await db.collection('orders')
            .orderBy('orderDate', 'desc')
            .get();
        
        const orders = [];
        snapshot.forEach(doc => {
            orders.push({ id: doc.id, ...doc.data() });
        });
        
        return orders;
    } catch (error) {
        console.error('Error getting all orders:', error);
        
        // If index doesn't exist, get orders without ordering
        const snapshot = await db.collection('orders').get();
        
        const orders = [];
        snapshot.forEach(doc => {
            orders.push({ id: doc.id, ...doc.data() });
        });
        
        // Sort manually
        orders.sort((a, b) => {
            const dateA = a.orderDate?.toDate ? a.orderDate.toDate() : new Date(a.orderDate);
            const dateB = b.orderDate?.toDate ? b.orderDate.toDate() : new Date(b.orderDate);
            return dateB - dateA;
        });
        
        return orders;
    }
}

/**
 * Get single order by ID
 */
async function getOrderById(orderId) {
    try {
        const doc = await db.collection('orders').doc(orderId).get();
        if (doc.exists) {
            return { id: doc.id, ...doc.data() };
        }
        return null;
    } catch (error) {
        console.error('Error getting order:', error);
        return null;
    }
}

/**
 * Cancel an order
 */
async function cancelOrder(orderId, reason) {
    try {
        await db.collection('orders').doc(orderId).update({
            status: 'cancelled',
            cancelReason: reason,
            cancelledAt: firebase.firestore.FieldValue.serverTimestamp(),
            cancellable: false
        });
        
        return true;
    } catch (error) {
        console.error('Error cancelling order:', error);
        throw error;
    }
}

/**
 * Update order status (admin)
 */
async function updateOrder(orderId, newStatus, location = '') {
    try {
        const order = await getOrderById(orderId);
        
        const trackingEvent = {
            status: newStatus,
            timestamp: new Date(),
            location: location || getLocationForStatus(newStatus)
        };
        
        const updateData = {
            status: newStatus,
            trackingHistory: firebase.firestore.FieldValue.arrayUnion(trackingEvent)
        };
        
        // Set delivery date if delivered
        if (newStatus === 'delivered') {
            updateData.deliveryDate = firebase.firestore.FieldValue.serverTimestamp();
            updateData.cancellable = false;
        }
        
        // Update cancellable status
        if (newStatus === 'shipped' || newStatus === 'out_for_delivery') {
            updateData.cancellable = false;
        }
        
        await db.collection('orders').doc(orderId).update(updateData);
        
        return true;
    } catch (error) {
        console.error('Error updating order:', error);
        throw error;
    }
}

/**
 * Get location text based on status
 */
function getLocationForStatus(status) {
    const locations = {
        'pending': 'Order Received',
        'confirmed': 'Warehouse - Processing',
        'shipped': 'Distribution Center',
        'out_for_delivery': 'Local Delivery Hub',
        'delivered': 'Delivered to Address'
    };
    return locations[status] || '';
}

/**
 * Get all users (admin)
 */
async function getAllUsers() {
    try {
        const snapshot = await db.collection('users').get();
        
        const users = [];
        for (const doc of snapshot.docs) {
            const userData = { id: doc.id, ...doc.data() };
            
            // Get order count for each user
            const ordersSnapshot = await db.collection('orders')
                .where('userId', '==', doc.id)
                .get();
            
            userData.orderCount = ordersSnapshot.size;
            users.push(userData);
        }
        
        return users;
    } catch (error) {
        console.error('Error getting users:', error);
        return [];
    }
}

// ============================================
// 4. SAMPLE DATA FUNCTIONS
// ============================================

/**
 * Create sample orders for demo
 */
async function createSampleOrders() {
    const user = auth.currentUser;
    if (!user) return;
    
    const userDetails = await getUserDetails(user.uid);
    const address = userDetails?.address || '123 Main Street, New York, NY 10001';
    
    const sampleProducts = [
        {
            name: 'Apple iPhone 15 Pro Max - 256GB',
            price: 1199.99,
            image: 'https://images.unsplash.com/photo-1695048133142-1a20484d2569?w=400',
            quantity: 1
        },
        {
            name: 'Sony WH-1000XM5 Wireless Headphones',
            price: 349.99,
            image: 'https://images.unsplash.com/photo-1618366712010-f4ae9c647dcb?w=400',
            quantity: 1
        },
        {
            name: 'MacBook Pro 14" M3 Pro - 512GB',
            price: 1999.99,
            image: 'https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=400',
            quantity: 1
        },
        {
            name: 'Samsung 65" 4K QLED Smart TV',
            price: 1299.99,
            image: 'https://images.unsplash.com/photo-1593359677879-a4bb92f829d1?w=400',
            quantity: 1
        },
        {
            name: 'Nike Air Max 270 Running Shoes',
            price: 150.00,
            image: 'https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=400',
            quantity: 2
        },
        {
            name: 'Kindle Paperwhite 11th Gen',
            price: 139.99,
            image: 'https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?w=400',
            quantity: 1
        },
        {
            name: 'Instant Pot Duo 7-in-1 Electric Pressure Cooker',
            price: 89.99,
            image: 'https://images.unsplash.com/photo-1585515320310-259814833e62?w=400',
            quantity: 1
        },
        {
            name: 'Logitech MX Master 3S Wireless Mouse',
            price: 99.99,
            image: 'https://images.unsplash.com/photo-1527864550417-7fd91fc51a46?w=400',
            quantity: 1
        }
    ];
    
    const statuses = ['pending', 'confirmed', 'shipped', 'out_for_delivery', 'delivered', 'cancelled'];
    const paymentMethods = ['Credit Card (**** 4242)', 'Debit Card (**** 8888)', 'PayPal', 'Apple Pay', 'Google Pay'];
    
    // Create 5 sample orders
    for (let i = 0; i < 5; i++) {
        // Random items (1-3 items per order)
        const numItems = Math.floor(Math.random() * 3) + 1;
        const items = [];
        const usedIndexes = new Set();
        
        for (let j = 0; j < numItems; j++) {
            let index;
            do {
                index = Math.floor(Math.random() * sampleProducts.length);
            } while (usedIndexes.has(index));
            usedIndexes.add(index);
            items.push({ ...sampleProducts[index] });
        }
        
        const totalAmount = items.reduce((sum, item) => sum + (item.price * item.quantity), 0) + 5.99; // Add shipping
        const status = statuses[i % statuses.length];
        const orderDate = new Date();
        orderDate.setDate(orderDate.getDate() - (i * 3 + Math.floor(Math.random() * 5))); // Spread orders over time
        
        const expectedDelivery = new Date(orderDate);
        expectedDelivery.setDate(expectedDelivery.getDate() + 5 + Math.floor(Math.random() * 3));
        
        // Create tracking history based on status
        const trackingHistory = createTrackingHistory(status, orderDate);
        
        const order = {
            userId: user.uid,
            customerName: userDetails?.name || user.displayName || 'Customer',
            customerEmail: user.email,
            items: items,
            totalAmount: parseFloat(totalAmount.toFixed(2)),
            status: status,
            orderDate: firebase.firestore.Timestamp.fromDate(orderDate),
            expectedDelivery: firebase.firestore.Timestamp.fromDate(expectedDelivery),
            deliveryDate: status === 'delivered' ? firebase.firestore.Timestamp.fromDate(expectedDelivery) : null,
            shippingAddress: address,
            paymentMethod: paymentMethods[Math.floor(Math.random() * paymentMethods.length)],
            trackingHistory: trackingHistory,
            cancellable: status === 'pending' || status === 'confirmed',
            cancelReason: status === 'cancelled' ? 'Changed my mind' : null,
            cancelledAt: status === 'cancelled' ? firebase.firestore.Timestamp.fromDate(new Date()) : null
        };
        
        await db.collection('orders').add(order);
    }
    
    console.log('Sample orders created successfully');
}

/**
 * Create tracking history based on order status
 */
function createTrackingHistory(status, orderDate) {
    const history = [];
    const statusFlow = ['pending', 'confirmed', 'shipped', 'out_for_delivery', 'delivered'];
    const currentIndex = statusFlow.indexOf(status);
    
    if (status === 'cancelled') {
        history.push({
            status: 'pending',
            timestamp: orderDate,
            location: 'Order Received'
        });
        return history;
    }
    
    for (let i = 0; i <= currentIndex; i++) {
        const eventDate = new Date(orderDate);
        eventDate.setHours(eventDate.getHours() + (i * 12) + Math.floor(Math.random() * 6));
        
        history.push({
            status: statusFlow[i],
            timestamp: eventDate,
            location: getLocationForStatus(statusFlow[i])
        });
    }
    
    return history;
}

// ============================================
// 5. PRODUCT FUNCTIONS
// ============================================

/**
 * Load featured products for home page
 */
function loadFeaturedProducts() {
    const products = [
        {
            id: 1,
            name: 'Apple iPhone 15 Pro Max',
            price: 1199.99,
            image: 'https://images.unsplash.com/photo-1695048133142-1a20484d2569?w=400',
            rating: 4.8,
            reviews: 2547
        },
        {
            id: 2,
            name: 'Sony WH-1000XM5 Headphones',
            price: 349.99,
            image: 'https://images.unsplash.com/photo-1618366712010-f4ae9c647dcb?w=400',
            rating: 4.7,
            reviews: 1823
        },
        {
            id: 3,
            name: 'MacBook Pro 14" M3 Pro',
            price: 1999.99,
            image: 'https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=400',
            rating: 4.9,
            reviews: 987
        },
        {
            id: 4,
            name: 'Samsung 65" 4K Smart TV',
            price: 1299.99,
            image: 'https://images.unsplash.com/photo-1593359677879-a4bb92f829d1?w=400',
            rating: 4.6,
            reviews: 3421
        },
        {
            id: 5,
            name: 'Nike Air Max 270',
            price: 150.00,
            image: 'https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=400',
            rating: 4.5,
            reviews: 5678
        },
        {
            id: 6,
            name: 'Kindle Paperwhite',
            price: 139.99,
            image: 'https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?w=400',
            rating: 4.7,
            reviews: 4532
        },
        {
            id: 7,
            name: 'Instant Pot Duo 7-in-1',
            price: 89.99,
            image: 'https://images.unsplash.com/photo-1585515320310-259814833e62?w=400',
            rating: 4.8,
            reviews: 8976
        },
        {
            id: 8,
            name: 'Logitech MX Master 3S',
            price: 99.99,
            image: 'https://images.unsplash.com/photo-1527864550417-7fd91fc51a46?w=400',
            rating: 4.6,
            reviews: 2134
        }
    ];
    
    const container = document.getElementById('products-grid');
    if (!container) return;
    
    container.innerHTML = products.map(product => `
        <div class="product-card">
            <img src="${product.image}" alt="${product.name}">
            <div class="product-info">
                <h4>${product.name}</h4>
                <div class="product-rating">
                    ${generateStars(product.rating)}
                    <span>(${product.reviews.toLocaleString()})</span>
                </div>
                <div class="product-price">$${product.price.toFixed(2)}</div>
            </div>
        </div>
    `).join('');
}

/**
 * Generate star rating HTML
 */
function generateStars(rating) {
    const fullStars = Math.floor(rating);
    const hasHalfStar = rating % 1 >= 0.5;
    const emptyStars = 5 - fullStars - (hasHalfStar ? 1 : 0);
    
    let stars = '';
    
    for (let i = 0; i < fullStars; i++) {
        stars += '<i class="fas fa-star"></i>';
    }
    
    if (hasHalfStar) {
        stars += '<i class="fas fa-star-half-alt"></i>';
    }
    
    for (let i = 0; i < emptyStars; i++) {
        stars += '<i class="far fa-star"></i>';
    }
    
    return stars;
}

// ============================================
// 6. TOAST NOTIFICATIONS
// ============================================

/**
 * Show toast notification
 */
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    
    const icons = {
        success: 'fa-check-circle',
        error: 'fa-times-circle',
        warning: 'fa-exclamation-triangle',
        info: 'fa-info-circle'
    };
    
    toast.innerHTML = `
        <i class="fas ${icons[type]} toast-icon"></i>
        <span class="toast-message">${message}</span>
        <button class="toast-close">&times;</button>
    `;
    
    container.appendChild(toast);
    
    // Close button
    toast.querySelector('.toast-close').addEventListener('click', () => {
        toast.remove();
    });
    
    // Auto remove after 5 seconds
    setTimeout(() => {
        if (toast.parentNode) {
            toast.style.animation = 'toastSlideOut 0.3s ease forwards';
            setTimeout(() => toast.remove(), 300);
        }
    }, 5000);
}

// Add slide out animation
const style = document.createElement('style');
style.textContent = `
    @keyframes toastSlideOut {
        from {
            opacity: 1;
            transform: translateX(0);
        }
        to {
            opacity: 0;
            transform: translateX(100%);
        }
    }
`;
document.head.appendChild(style);

// ============================================
// 7. UTILITY FUNCTIONS
// ============================================

/**
 * Format date for display
 */
function formatDate(date) {
    if (!date) return 'N/A';
    const d = date.toDate ? date.toDate() : new Date(date);
    return d.toLocaleDateString('en-US', {
        weekday: 'short',
        year: 'numeric',
        month: 'short',
        day: 'numeric'
    });
}

/**
 * Format date with time
 */
function formatDateTime(date) {
    if (!date) return 'N/A';
    const d = date.toDate ? date.toDate() : new Date(date);
    return d.toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    });
}

/**
 * Format status for display
 */
function formatStatus(status) {
    return status.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
}

/**
 * Get status class for styling
 */
function getStatusClass(status) {
    const classes = {
        'pending': 'status-pending',
        'confirmed': 'status-confirmed',
        'shipped': 'status-shipped',
        'out_for_delivery': 'status-out',
        'delivered': 'status-delivered',
        'cancelled': 'status-cancelled'
    };
    return classes[status] || 'status-pending';
}

/**
 * Generate unique order ID
 */
function generateOrderId() {
    return 'ORD-' + Date.now().toString(36).toUpperCase() + 
           Math.random().toString(36).substring(2, 7).toUpperCase();
}

/**
 * Debounce function for search
 */
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// ============================================
// 8. AUTH STATE OBSERVER
// ============================================

/**
 * Update UI based on auth state
 */
function updateAuthUI(user) {
    const authSection = document.getElementById('auth-section');
    const loginLink = document.getElementById('login-link');
    
    if (authSection && loginLink) {
        if (user) {
            loginLink.innerHTML = `
                <i class="fas fa-user"></i>
                <span>Hello, ${user.displayName || user.email.split('@')[0]}</span>
            `;
        } else {
            loginLink.innerHTML = `
                <i class="fas fa-user"></i>
                <span>Hello, Sign in</span>
            `;
        }
    }
}

// Listen for auth state changes globally
if (typeof firebase !== 'undefined') {
    document.addEventListener('DOMContentLoaded', () => {
        setTimeout(() => {
            if (firebase.apps.length > 0) {
                firebase.auth().onAuthStateChanged(updateAuthUI);
            }
        }, 100);
    });
}

// ============================================
// 9. EXPORT FOR MODULES (Optional)
// ============================================

// If using ES modules, uncomment below:
// export {
//     initApp,
//     signupUser,
//     loginUser,
//     googleSignIn,
//     logoutUser,
//     getUserDetails,
//     getUserOrders,
//     getAllOrders,
//     getOrderById,
//     cancelOrder,
//     updateOrder,
//     getAllUsers,
//     createSampleOrders,
//     showToast,
//     formatDate,
//     formatDateTime,
//     formatStatus,
//     getStatusClass
// };