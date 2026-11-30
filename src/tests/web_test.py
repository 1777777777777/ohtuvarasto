import re

import pytest

from web import create_app


@pytest.fixture
def database_path(tmp_path):
    return tmp_path / "warehouses.sqlite3"


@pytest.fixture
def client(database_path):
    app = create_app(database_path)
    app.testing = True
    return app.test_client()


def submit(client, path, **fields):
    page = client.get("/").text
    token = re.search(r'name="form_token" value="([^"]+)"', page)[1]
    return client.post(path, data={"form_token": token, **fields})


def create_warehouse(client, name="Tools", capacity="10"):
    result = submit(client, "/warehouses", name=name, capacity=capacity)
    assert result.status_code == 303
    assert result.location == "/"


def inventory_rows(page):
    return re.findall(
        r'<th scope="row"[^>]*>([^<]+)</th>\s*'
        r'<td[^>]*>(\d+)</td>\s*'
        r'<td[^>]*>(\d+)</td>\s*'
        r'<td[^>]*>(\d+)</td>',
        page,
    )


def test_lists_warehouses_and_starts_stock_at_zero(client):
    assert "No warehouses yet." in client.get("/").text
    create_warehouse(client, " Tools ")
    create_warehouse(client, "Parts", "25")

    page = client.get("/").text
    assert inventory_rows(page) == [
        ("Tools", "0", "10", "10"), ("Parts", "0", "25", "25"),
    ]
    assert 'action="/warehouses/1/stock"' in page
    assert 'action="/warehouses/2/delete"' in page


def test_renders_stock_controls_and_serves_stylesheet(client):
    create_warehouse(client)
    page = client.get("/").text
    assert 'type="submit"' in page
    assert 'name="action" value="add"' in page
    assert 'name="action" value="remove"' in page
    assert 'rel="stylesheet" href="/static/warehouses.css"' in page
    response = client.get("/static/warehouses.css")
    assert response.status_code == 200
    assert response.mimetype == "text/css"


def test_inventory_has_a_fixed_size_and_truncates_overflow(client):
    long_name = "x" * 100
    max_capacity = str(2**53 - 1)
    create_warehouse(client, long_name, max_capacity)

    page = client.get("/").text
    assert "<colgroup>" in page
    assert f'title="{long_name}"' in page
    assert f'title="{max_capacity}"' in page

    css = client.get("/static/warehouses.css").text
    assert "table-layout: fixed" in css
    assert "text-overflow: ellipsis" in css
    assert "white-space: nowrap" in css


def test_adds_and_removes_stock_and_saves_it_across_restarts(
    client, database_path,
):
    create_warehouse(client)
    path = "/warehouses/1/stock"
    assert submit(client, path, action="add", quantity="10").status_code == 303
    assert inventory_rows(client.get("/").text) == [("Tools", "10", "10", "0")]
    result = submit(client, path, action="remove", quantity="3")
    assert result.status_code == 303

    page = create_app(database_path).test_client().get("/").text
    assert inventory_rows(page) == [("Tools", "7", "10", "3")]


def test_deletes_only_the_selected_warehouse(client):
    create_warehouse(client, "Tools")
    create_warehouse(client, "Parts")
    result = submit(client, "/warehouses/1/delete")
    assert result.status_code == 303

    page = client.get("/").text
    assert inventory_rows(page) == [("Parts", "0", "10", "10")]
    assert submit(client, "/warehouses/1/delete").status_code == 404
    result = submit(client, "/warehouses/1/stock", action="add", quantity="1")
    assert result.status_code == 404


@pytest.mark.parametrize(("name", "capacity"), [
    (" ", "10"), ("x" * 101, "10"), ("Tools", "0"), ("Tools", "-1"),
    ("Tools", "1.5"), ("Tools", "abc"), ("Tools", "9007199254740992"),
])
def test_rejects_invalid_warehouse(client, name, capacity):
    result = submit(client, "/warehouses", name=name, capacity=capacity)
    assert result.status_code == 400
    assert 'role="alert"' in result.text
    assert "No warehouses yet." in client.get("/").text


@pytest.mark.parametrize(("action", "quantity", "error"), [
    ("add", "7", "Not enough space"),
    ("remove", "5", "Not enough items"),
    ("add", "0", "Enter a positive whole number"),
    ("remove", "-1", "Enter a positive whole number"),
    ("other", "1", "Enter a positive whole number"),
])
def test_rejects_invalid_stock_changes(client, action, quantity, error):
    create_warehouse(client)
    path = "/warehouses/1/stock"
    assert submit(client, path, action="add", quantity="4").status_code == 303
    result = submit(client, path, action=action, quantity=quantity)
    assert result.status_code == 400
    assert error in result.text
    assert inventory_rows(client.get("/").text) == [("Tools", "4", "10", "6")]


def test_mutations_require_post_and_a_valid_form_token(client):
    create_warehouse(client)
    path = "/warehouses/1/delete"
    assert client.get(path).status_code == 405
    assert client.post(path).status_code == 400
    assert inventory_rows(client.get("/").text) == [("Tools", "0", "10", "10")]


def test_warehouse_names_are_escaped(client):
    create_warehouse(client, "<b>Tools</b>")
    page = client.get("/").text
    assert "<b>Tools</b>" not in page
    assert "&lt;b&gt;Tools&lt;/b&gt;" in page
