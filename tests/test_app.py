import pytest
import app as app_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_stock.db"
    monkeypatch.setattr(app_module, "DB_PATH", str(db_file))
    app_module.app.config["TESTING"] = True
    app_module.init_db()

    with app_module.app.test_client() as client:
        yield client


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=True)


def test_requires_login_on_index_and_orders(client):
    res_index = client.get("/")
    assert res_index.status_code == 302
    assert "/login" in res_index.headers["Location"]

    res_orders = client.get("/orders")
    assert res_orders.status_code == 302
    assert "/login" in res_orders.headers["Location"]


def test_user_cannot_add_product_but_manager_can(client):
    login(client, "operator", "user123")
    res_forbidden = client.post("/add", data={"name": "Caiet", "quantity": "10", "price": "12.5"})
    assert res_forbidden.status_code == 403

    client.get("/logout")
    login(client, "admin", "admin123")
    res_ok = client.post("/add", data={"name": "Caiet", "quantity": "10", "price": "12.5"}, follow_redirects=True)
    assert res_ok.status_code == 200
    assert b"Caiet" in res_ok.data


def test_order_decreases_stock_and_records_order(client):
    login(client, "admin", "admin123")
    client.post("/add", data={"name": "Radieră", "quantity": "8", "price": "3.5"})

    res_order = client.post("/order/1", data={"order_quantity": "3"}, follow_redirects=True)
    assert res_order.status_code == 200

    conn = app_module.get_db_connection()
    product = conn.execute("SELECT quantity FROM products WHERE id = 1").fetchone()
    order = conn.execute("SELECT product_name, quantity, unit_price, total_price, created_by FROM orders").fetchone()
    conn.close()

    assert product["quantity"] == 5
    assert order["product_name"] == "Radieră"
    assert order["quantity"] == 3
    assert order["unit_price"] == 3.5
    assert order["total_price"] == 10.5
    assert order["created_by"] is not None


def test_order_rejects_more_than_stock(client):
    login(client, "admin", "admin123")
    client.post("/add", data={"name": "Pix", "quantity": "2", "price": "5.0"})

    res = client.post("/order/1", data={"order_quantity": "5"})
    assert res.status_code == 400

    conn = app_module.get_db_connection()
    product = conn.execute("SELECT quantity FROM products WHERE id = 1").fetchone()
    orders_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    conn.close()

    assert product["quantity"] == 2
    assert orders_count == 0


def test_search_is_case_and_diacritic_insensitive(client):
    login(client, "admin", "admin123")
    client.post("/add", data={"name": "Radieră", "quantity": "6", "price": "4.0"})

    res = client.get("/?search=RADIERA&filter=all")
    assert res.status_code == 200
    assert "Radieră".encode("utf-8") in res.data


def test_export_orders_csv(client):
    login(client, "admin", "admin123")
    client.post("/add", data={"name": "Creion", "quantity": "10", "price": "2.0"})
    client.post("/order/1", data={"order_quantity": "2"})

    res = client.get("/export/orders.csv")
    assert res.status_code == 200
    assert "text/csv" in res.headers["Content-Type"]
    assert b"Creion" in res.data