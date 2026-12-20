"""Route tests for the budget application."""

from __future__ import annotations

import csv
import io
import re
from datetime import date

from app import create_app
from app.i18n import t

ROW = 'data-testid="transaction-row"'


def make_client(tmp_path):
    """Create a test client backed by an isolated database."""
    return create_app(str(tmp_path / "test.db")).test_client()


def current_month() -> tuple[str, str]:
    """Return the current month and today's ISO date."""
    today = date.today()
    return today.strftime("%Y-%m"), today.isoformat()


def tx_data(**overrides: str) -> dict[str, str]:
    """Return valid transaction form data with optional overrides."""
    _, day = current_month()
    data = {
        "date": day,
        "category": "food",
        "amount": "500",
        "kind": "expense",
        "note": "lunch",
    }
    data.update(overrides)
    return data


def element_text(page: str, testid: str) -> str:
    """Return the text content of the element with the given test id."""
    pattern = rf'data-testid="{testid}"[^>]*>([^<]*)<'
    match = re.search(pattern, page)
    return match.group(1).strip() if match else ""


def row_count(page: str) -> int:
    """Return the number of transaction rows in a page."""
    return page.count(ROW)


def export_rows(client) -> list[list[str]]:
    """Return the data rows of the CSV export."""
    response = client.get("/export.csv")
    reader = csv.reader(io.StringIO(response.get_data(as_text=True)))
    return list(reader)[1:]


def csv_upload(rows: list[list[str]], header: list[str] | None = None) -> io.BytesIO:
    """Build a CSV upload with the standard header."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header or ["date", "category", "amount", "kind", "note"])
    writer.writerows(rows)
    return io.BytesIO(buffer.getvalue().encode("utf-8"))


def post_import(client, upload: io.BytesIO):
    """Upload a CSV file and follow the redirect."""
    return client.post(
        "/import",
        data={"file": (upload, "transactions.csv")},
        follow_redirects=True,
    )


def esc(value: str) -> str:
    """Escape message text the same way Jinja autoescape does."""
    from markupsafe import escape

    return str(escape(value))


def test_message_area_present(tmp_path) -> None:
    """The message area is rendered on the dashboard."""
    client = make_client(tmp_path)
    page = client.get("/").get_data(as_text=True)
    assert 'data-testid="message"' in page


def test_create_transaction(tmp_path) -> None:
    """A valid transaction is saved and listed."""
    client = make_client(tmp_path)
    response = client.post("/transactions/new", data=tx_data(), follow_redirects=True)
    page = response.get_data(as_text=True)
    assert esc(t("spec.message.m001")) in page
    assert row_count(page) == 1
    assert "lunch" in page


def test_dashboard_totals(tmp_path) -> None:
    """The dashboard summarizes income, expense, and balance."""
    client = make_client(tmp_path)
    client.post(
        "/transactions/new",
        data=tx_data(amount="1000", kind="income", category="other", note="salary"),
    )
    client.post("/transactions/new", data=tx_data(amount="500"))
    page = client.get("/").get_data(as_text=True)
    assert element_text(page, "summary-income") == "1000"
    assert element_text(page, "summary-expense") == "500"
    assert element_text(page, "summary-balance") == "500"
    assert element_text(page, "category-total-food") == "500"
    assert element_text(page, "category-total-other") == "0"


def test_dashboard_month_query(tmp_path) -> None:
    """The dashboard shows only the requested month."""
    client = make_client(tmp_path)
    client.post("/transactions/new", data=tx_data(date="2024-01-15", amount="100"))
    page = client.get("/?month=2024-01").get_data(as_text=True)
    assert element_text(page, "summary-expense") == "100"
    page = client.get("/?month=2024-02").get_data(as_text=True)
    assert element_text(page, "summary-expense") == "0"


def test_amount_validation(tmp_path) -> None:
    """Invalid amounts are rejected with the amount message."""
    client = make_client(tmp_path)
    for value in ("0", "-1", "abc"):
        page = client.post(
            "/transactions/new", data=tx_data(amount=value), follow_redirects=True
        ).get_data(as_text=True)
        assert esc(t("spec.message.m004")) in page
    assert row_count(client.get("/transactions").get_data(as_text=True)) == 0


def test_date_validation(tmp_path) -> None:
    """An unreal date is rejected with the date message."""
    client = make_client(tmp_path)
    page = client.post(
        "/transactions/new", data=tx_data(date="2024-02-30"), follow_redirects=True
    ).get_data(as_text=True)
    assert esc(t("spec.message.m005")) in page
    assert row_count(client.get("/transactions").get_data(as_text=True)) == 0


def test_category_validation(tmp_path) -> None:
    """An unknown category is rejected with the category message."""
    client = make_client(tmp_path)
    page = client.post(
        "/transactions/new", data=tx_data(category="bogus"), follow_redirects=True
    ).get_data(as_text=True)
    assert esc(t("spec.message.m006")) in page
    assert row_count(client.get("/transactions").get_data(as_text=True)) == 0


def test_kind_validation(tmp_path) -> None:
    """An unknown kind is rejected."""
    client = make_client(tmp_path)
    page = client.post(
        "/transactions/new", data=tx_data(kind="bogus"), follow_redirects=True
    ).get_data(as_text=True)
    assert t("error.kind") in page
    assert row_count(client.get("/transactions").get_data(as_text=True)) == 0


def test_edit_transaction(tmp_path) -> None:
    """Editing a transaction updates the list."""
    client = make_client(tmp_path)
    client.post("/transactions/new", data=tx_data())
    assert client.get("/transactions/1/edit").status_code == 200
    page = client.post(
        "/transactions/1/edit",
        data=tx_data(amount="700", note="dinner"),
        follow_redirects=True,
    ).get_data(as_text=True)
    assert esc(t("spec.message.m002")) in page
    assert row_count(page) == 1
    assert "dinner" in page
    assert "700" in page


def test_missing_transaction(tmp_path) -> None:
    """Editing or deleting a missing transaction returns 404."""
    client = make_client(tmp_path)
    assert client.get("/transactions/999/edit").status_code == 404
    assert client.post("/transactions/999/edit", data=tx_data()).status_code == 404
    assert client.post("/transactions/999/delete").status_code == 404


def test_delete_transaction(tmp_path) -> None:
    """Deleting a transaction updates the list and the dashboard."""
    client = make_client(tmp_path)
    client.post("/transactions/new", data=tx_data())
    page = client.post(
        "/transactions/1/delete", follow_redirects=True
    ).get_data(as_text=True)
    assert esc(t("spec.message.m003")) in page
    assert row_count(page) == 0
    dashboard = client.get("/").get_data(as_text=True)
    assert element_text(dashboard, "summary-expense") == "0"


def test_budget_save_and_upsert(tmp_path) -> None:
    """A budget can be saved and updated."""
    client = make_client(tmp_path)
    month, _ = current_month()
    page = client.post(
        "/budgets",
        data={"month": month, "category": "food", "amount": "300"},
        follow_redirects=True,
    ).get_data(as_text=True)
    assert esc(t("spec.message.m007")) in page
    assert element_text(page, "budget-amount-food") == "300"
    page = client.post(
        "/budgets",
        data={"month": month, "category": "food", "amount": "600"},
        follow_redirects=True,
    ).get_data(as_text=True)
    assert element_text(page, "budget-amount-food") == "600"


def test_budget_zero_allowed(tmp_path) -> None:
    """A zero budget is accepted."""
    client = make_client(tmp_path)
    month, _ = current_month()
    page = client.post(
        "/budgets",
        data={"month": month, "category": "food", "amount": "0"},
        follow_redirects=True,
    ).get_data(as_text=True)
    assert esc(t("spec.message.m007")) in page
    assert element_text(page, "budget-amount-food") == "0"


def test_budget_amount_validation(tmp_path) -> None:
    """A negative budget is rejected."""
    client = make_client(tmp_path)
    month, _ = current_month()
    page = client.post(
        "/budgets",
        data={"month": month, "category": "food", "amount": "-1"},
        follow_redirects=True,
    ).get_data(as_text=True)
    assert t("error.budget_amount") in page
    page = client.get(f"/budgets?month={month}").get_data(as_text=True)
    assert element_text(page, "budget-amount-food") == ""


def test_budgets_listed_by_month(tmp_path) -> None:
    """Budgets are listed for the requested month."""
    client = make_client(tmp_path)
    client.post(
        "/budgets",
        data={"month": "2024-01", "category": "food", "amount": "300"},
    )
    page = client.get("/budgets?month=2024-01").get_data(as_text=True)
    assert element_text(page, "budget-amount-food") == "300"
    page = client.get("/budgets?month=2024-02").get_data(as_text=True)
    assert element_text(page, "budget-amount-food") == ""


def test_over_budget_warning(tmp_path) -> None:
    """Spending above a budget shows the warning."""
    client = make_client(tmp_path)
    month, _ = current_month()
    client.post("/transactions/new", data=tx_data(amount="500"))
    client.post(
        "/budgets", data={"month": month, "category": "food", "amount": "300"}
    )
    page = client.get("/").get_data(as_text=True)
    assert 'data-testid="budget-warning"' in page
    assert esc(t("spec.message.m008")) in page
    client.post(
        "/budgets", data={"month": month, "category": "food", "amount": "600"}
    )
    page = client.get("/").get_data(as_text=True)
    assert 'data-testid="budget-warning"' not in page


def test_transaction_filters(tmp_path) -> None:
    """The list filters by month, category, and kind."""
    client = make_client(tmp_path)
    client.post(
        "/transactions/new",
        data=tx_data(date="2024-01-05", amount="100", note="alpha"),
    )
    client.post(
        "/transactions/new",
        data=tx_data(
            date="2024-01-10", amount="200", kind="income", note="beta"
        ),
    )
    client.post(
        "/transactions/new",
        data=tx_data(date="2024-02-01", amount="300", note="gamma"),
    )
    page = client.get("/transactions?month=2024-01").get_data(as_text=True)
    assert row_count(page) == 2
    page = client.get("/transactions?category=food").get_data(as_text=True)
    assert row_count(page) == 3
    page = client.get("/transactions?kind=income").get_data(as_text=True)
    assert row_count(page) == 1
    page = client.get(
        "/transactions?month=2024-01&category=food&kind=expense"
    ).get_data(as_text=True)
    assert row_count(page) == 1


def test_transaction_order(tmp_path) -> None:
    """Same-day transactions are ordered by id descending."""
    client = make_client(tmp_path)
    client.post(
        "/transactions/new", data=tx_data(date="2024-01-05", note="alpha")
    )
    client.post(
        "/transactions/new", data=tx_data(date="2024-01-05", note="beta")
    )
    page = client.get("/transactions").get_data(as_text=True)
    assert page.index("beta") < page.index("alpha")


def test_empty_list_message(tmp_path) -> None:
    """An empty list shows the empty message."""
    client = make_client(tmp_path)
    page = client.get("/transactions").get_data(as_text=True)
    assert esc(t("spec.message.m009")) in page
    assert row_count(page) == 0


def test_export_csv(tmp_path) -> None:
    """The CSV export contains the header and all rows."""
    client = make_client(tmp_path)
    client.post(
        "/transactions/new",
        data=tx_data(date="2024-01-02", amount="100", note="alpha"),
    )
    client.post(
        "/transactions/new",
        data=tx_data(
            date="2024-01-01", amount="200", kind="income", category="other", note="beta"
        ),
    )
    response = client.get("/export.csv")
    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.get_data(as_text=True))))
    assert rows[0] == ["date", "category", "amount", "kind", "note"]
    assert rows[1] == ["2024-01-01", "other", "200", "income", "beta"]
    assert rows[2] == ["2024-01-02", "food", "100", "expense", "alpha"]


def test_import_csv(tmp_path) -> None:
    """A valid CSV file is imported completely."""
    client = make_client(tmp_path)
    upload = csv_upload(
        [
            ["2024-01-05", "food", "500", "expense", "alpha"],
            ["2024-01-06", "transport", "300", "income", "beta"],
        ]
    )
    page = post_import(client, upload).get_data(as_text=True)
    assert esc(t("spec.message.m010")) in page
    assert row_count(page) == 2
    assert len(export_rows(client)) == 2


def test_import_invalid_csv(tmp_path) -> None:
    """An invalid CSV file is rejected without inserting rows."""
    client = make_client(tmp_path)
    upload = csv_upload(
        [
            ["2024-01-05", "food", "500", "expense", "alpha"],
            ["2024-01-06", "food", "0", "expense", "beta"],
        ]
    )
    page = post_import(client, upload).get_data(as_text=True)
    assert esc(t("spec.message.m011")) in page
    assert row_count(page) == 0
    assert export_rows(client) == []


def test_import_bad_header(tmp_path) -> None:
    """A CSV file with a wrong header is rejected."""
    client = make_client(tmp_path)
    upload = csv_upload(
        [["2024-01-05", "food", "500", "expense", "alpha"]],
        header=["date", "category", "amount", "kind"],
    )
    page = post_import(client, upload).get_data(as_text=True)
    assert esc(t("spec.message.m011")) in page
    assert export_rows(client) == []


def test_persistence(tmp_path) -> None:
    """Data survives a new application instance."""
    path = str(tmp_path / "test.db")
    client = create_app(path).test_client()
    client.post("/transactions/new", data=tx_data())
    other = create_app(path).test_client()
    assert row_count(other.get("/transactions").get_data(as_text=True)) == 1
