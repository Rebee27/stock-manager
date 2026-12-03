from flask import Flask, render_template, request, redirect, session
# Flask --> clasa principală a aplicației web
# render_template --> funcția care ne permite să folosim fișiere HTML
# request --> funcția care ne permite să preluăm datele dintr-un formular
# redirect --> funcția care ne permite să redirecționăm utilizatorul către o altă pagină
import sqlite3
# sqlite3 --> modulul care ne permite să lucrăm cu baza de date SQLite
import unicodedata
import os
from dotenv import load_dotenv

from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

import csv
import io
from flask import Response

load_dotenv()  # Încarcă variabilele de mediu din fișierul .env

app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.secret_key = os.getenv('SECRET_KEY', 'dev-fallback-key')
DB_PATH = os.getenv('DATABASE_PATH', 'stock.db')

def get_db_connection():
    conn = sqlite3.connect(DB_PATH) # deschide conexiunea la baza de date
    conn.row_factory = sqlite3.Row # permite accesarea coloanelor din baza de date ca și cum ar fi atribute ale unui obiect
    conn.execute('PRAGMA foreign_keys = ON;')
    return conn # returnează obiectul de conexiune creat


# Această funcție creează automat tabelul orders dacă el nu există deja în stock.db
def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            price REAL NOT NULL DEFAULT 0
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('manager', 'user'))
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            total_price REAL NOT NULL,
            created_by INTEGER,
            date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL,
            FOREIGN KEY (created_by) REFERENCES users(id)
        )
    ''')

    existing_users = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    if existing_users == 0:
        conn.executemany(
            'INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)',
            [
                ('admin', generate_password_hash('admin123'), 'manager'),
                ('operator', generate_password_hash('user123'), 'user')
            ]
        )

    conn.commit()
    conn.close()

# Apelăm funcția imediat aici, ca să se creeze tabelul la pornirea serverului
init_db()

def normalize_text(text):
    if not text:
        return ""
    nfkd_form = unicodedata.normalize('NFKD', text)
    only_ascii = "".join([c for c in nfkd_form if not unicodedata.combining(c)])
    return only_ascii.lower()


# --- RUTA DE REGISTER ---
@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if len(username) < 3:
            error = "Username-ul trebuie să aibă cel puțin 3 caractere."
        elif len(password) < 6:
            error = "Parola trebuie să aibă cel puțin 6 caractere."
        elif password != confirm_password:
            error = "Parolele nu coincid."
        else:
            conn = get_db_connection()
            try:
                conn.execute(
                    'INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)',
                    (username, generate_password_hash(password), 'user')
                )
                conn.commit()
                user = conn.execute(
                    'SELECT * FROM users WHERE username = ?',
                    (username,)
                ).fetchone()
                conn.close()

                session['user_id'] = user['id']
                session['username'] = user['username']
                session['user_role'] = user['role']
                return redirect('/')
            except sqlite3.IntegrityError:
                conn.close()
                error = "Acest username este deja folosit."

    return render_template('register.html', error=error)


# --- RUTA DE LOGIN ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        conn = get_db_connection()
        user = conn.execute(
            'SELECT * FROM users WHERE username = ?',
            (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['user_role'] = user['role']
            return redirect('/')
        else:
            error = "Utilizator sau parolă incorectă."

    return render_template('login.html', error=error)

# --- RUTA DE LOGOUT ---
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')



@app.route('/') # accesarea paginii principale a aplicației web
def index():
    if 'user_role' not in session:
        return redirect('/login')

    raw_search = request.args.get('search', '')  # Preluăm textul căutat
    filter_status = request.args.get('filter', 'all')  # Preluăm filtrul de stoc

    search_query = normalize_text(raw_search)

    conn = get_db_connection()

    query = 'SELECT * FROM products WHERE 1=1'
    params = []

    if filter_status == 'low':
        query += ' AND quantity <= 10'
    elif filter_status == 'out':
        query += ' AND quantity == 0'

    products = conn.execute(query, params).fetchall()
    conn.close()

    if search_query:
        filtered_products = []
        for p in products:
            normalized_product_name = normalize_text(p['name'])
            if search_query in normalized_product_name:
                filtered_products.append(p)
        products = filtered_products

    return render_template('index.html', products=products, product_to_edit=None, search=search_query, filter_status=filter_status)


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated_function


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect('/login')
            if session.get('user_role') not in allowed_roles:
                return "Acces interzis! Nu ai permisiunea necesară.", 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator


# Ruta nouă pentru salvarea datelor din formular (Adăugare)
@app.route('/add', methods=['POST'])
@role_required('manager')
def add_product():
    name = request.form['name'] # preia valoarea câmpului "name" din formular
    raw_quantity = request.form.get('quantity', '').strip()
    raw_price = request.form.get('price', '').strip().replace(',', '.')

    if not name:
        return "Numele produsului este obligatoriu!", 400

    try:
        quantity = int(raw_quantity)
    except (ValueError, TypeError):
        return "Cantitate invalidă!", 400

    try:
        price = float(raw_price)
    except (ValueError, TypeError):
        return "Preț invalid!", 400

    if quantity < 0:
        return "Cantitate invalidă! Cantitatea nu poate fi negativă.", 400

    if price < 0:
        return "Preț invalid! Prețul nu poate fi negativ.", 400

    conn = get_db_connection() # deschide conexiunea la baza de date
    conn.execute('INSERT INTO products (name, quantity, price) VALUES (?, ?, ?)',
                 (name, quantity, price)) # introduce datele în baza de date
    conn.commit() # salvează modificările în baza de date
    conn.close() # inchide conexiunea la baza de date
    
    return redirect('/') # redirecționează utilizatorul către pagina principală

@app.route('/edit/<int:id>')
@role_required('manager')
def edit_product(id):
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products').fetchall()
    product_to_edit = conn.execute('SELECT * FROM products WHERE id = ?', (id,)).fetchone()
    conn.close()
    return render_template('index.html', products=products, product_to_edit=product_to_edit)

@app.route('/update/<int:id>', methods=['POST'])
@role_required('manager')   
def update_product(id):
    name = request.form['name']
    raw_quantity = request.form.get('quantity', '').strip()
    raw_price = request.form.get('price', '').strip().replace(',', '.')
    
    if not name:
        return "Numele produsului este obligatoriu!", 400
    
    try:
        quantity = int(raw_quantity)
    except (ValueError, TypeError):
        return "Cantitate invalidă!", 400
    
    try:
        price = float(raw_price)
    except (ValueError, TypeError):
        return "Preț invalid!", 400
    
    if quantity < 0:
        return "Cantitate invalidă! Cantitatea nu poate fi negativă.", 400
    
    if price < 0:
        return "Preț invalid! Prețul nu poate fi negativ.", 400
    

    conn = get_db_connection()
    conn.execute('UPDATE products SET name = ?, quantity = ?, price = ? WHERE id = ?',
                 (name, quantity, price, id))
    conn.commit()
    conn.close()
    
    return redirect('/')

@app.route('/delete/<int:id>', methods=['POST'])
@role_required('manager')
def delete_product(id):
    conn = get_db_connection()
    try:
        cur = conn.execute('DELETE FROM products WHERE id = ?', (id,))
        conn.commit()
        if cur.rowcount == 0:
            conn.close()
            return "Produsul nu există!", 404
    except sqlite3.IntegrityError:
        conn.rollback()
        conn.close()
        return "Nu poți șterge acest produs deoarece are comenzi asociate în istoric.", 400
    conn.close()
    return redirect('/')

@app.context_processor
def inject_low_stock_count():
    try:
        conn = get_db_connection()
        count = conn.execute('SELECT COUNT(*) FROM products WHERE quantity <= 5').fetchone()[0]
        conn.close()
    except:
        count = 0
    return dict(low_stock_count=count)

@app.route('/order/<int:id>', methods=['POST'])
@login_required
def create_order(id):
    try:
        order_qty = int(request.form.get('order_quantity', 0))
    except (ValueError, TypeError):
        return "Cantitate invalidă!", 400

    if order_qty <= 0:
        return "Cantitatea comandată trebuie să fie mai mare decât 0!", 400

    conn = get_db_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        product = conn.execute('SELECT * FROM products WHERE id = ?', (id,)).fetchone()

        if not product:
            conn.execute('ROLLBACK')
            return "Produsul nu există!", 404

        if product['quantity'] < order_qty:
            conn.execute('ROLLBACK')
            return "Stoc insuficient!", 400

        new_quantity = product['quantity'] - order_qty
        unit_price = float(product['price'])
        total_price = round(order_qty * unit_price, 2)
        created_by = session.get('user_id')

        conn.execute(
            'UPDATE products SET quantity = ? WHERE id = ?',
            (new_quantity, id)
        )
        conn.execute(
            '''INSERT INTO orders
               (product_id, product_name, quantity, unit_price, total_price, created_by)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (id, product['name'], order_qty, unit_price, total_price, created_by)
        )
        conn.execute('COMMIT')
    except Exception:
        conn.execute('ROLLBACK')
        raise
    finally:
        conn.close()

    return redirect('/')

@app.route('/orders')
@login_required
def view_orders():
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT o.*, u.username AS ordered_by
        FROM orders o
        LEFT JOIN users u ON o.created_by = u.id
        ORDER BY o.id DESC
    ''').fetchall()
    conn.close()
    return render_template('orders.html', orders=orders)


@app.route('/export/orders.csv')
@login_required
def export_orders_csv():
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT o.id, o.product_id, o.product_name, o.quantity,
               o.unit_price, o.total_price, u.username AS ordered_by, o.date
        FROM orders o
        LEFT JOIN users u ON o.created_by = u.id
        ORDER BY o.id DESC
    ''').fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Product ID', 'Product Name', 'Quantity', 'Unit Price', 'Total Price', 'Ordered By', 'Date'])

    for o in orders:
        writer.writerow([
            o['id'],
            o['product_id'],
            o['product_name'],
            o['quantity'],
            o['unit_price'],
            o['total_price'],
            o['ordered_by'] or '',
            o['date']
        ])

    return Response(
        output.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename=orders_history.csv'}
    )


@app.route('/export/products.csv')
@role_required('manager')
def export_products_csv():
    conn = get_db_connection()
    products = conn.execute('SELECT id, name, quantity, price FROM products ORDER BY id ASC').fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Name', 'Quantity', 'Price'])

    for p in products:
        writer.writerow([p['id'], p['name'], p['quantity'], p['price']])

    return Response(
        output.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename=products_stock.csv'}
    )

if __name__ == '__main__':
    app.run(debug=True)