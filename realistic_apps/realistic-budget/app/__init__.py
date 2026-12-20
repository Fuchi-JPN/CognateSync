"""Budget tracking application."""

from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import date

from flask import Flask, Response, abort, redirect, render_template, request

from app.i18n import t

CATEGORIES = ("food", "transport", "housing", "entertainment", "other")
KINDS = ("income", "expense")
CSV_HEADER = ["date", "category", "amount", "kind", "note"]
_MONTH_RE = re.compile(r"^[0-9]{4}-[0-9]{2}$")
_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_INT_RE = re.compile(r"^[0-9]+$")


def _current_month() -> str:
    """Return the current month as YYYY-MM."""
    return date.today().strftime("%Y-%m")


def _shift_month(month: str, offset: int) -> str:
    """Return the month shifted by the given number of months."""
    total = int(month[:4]) * 12 + int(month[5:7]) - 1 + offset
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def _valid_month(value: str) -> bool:
    """Return True when value is a YYYY-MM month."""
    if not _MONTH_RE.match(value):
        return False
    return 1 <= int(value[5:7]) <= 12


def _valid_date(value: str) -> bool:
    """Return True when value is a real YYYY-MM-DD date."""
    if not _DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _parse_int(value: str, minimum: int) -> int | None:
    """Parse an integer at or above minimum, or return None."""
    if not _INT_RE.match(value):
        return None
    number = int(value)
    return number if number >= minimum else None


def _raw_form(form: Mapping[str, str], keys: tuple[str, ...]) -> dict[str, str]:
    """Return stripped raw values for the requested form fields."""
    return {key: (form.get(key) or "").strip() for key in keys}


def _flag_message(flag: str | None) -> str | None:
    """Resolve a redirect flag to its translated message."""
    if flag == "created":
        return t("spec.message.m001")
    if flag == "updated":
        return t("spec.message.m002")
    if flag == "deleted":
        return t("spec.message.m003")
    if flag == "budget_saved":
        return t("spec.message.m007")
    if flag == "imported":
        return t("spec.message.m010")
    if flag == "import_invalid":
        return t("spec.message.m011")
    return None


def _category_labels() -> dict[str, str]:
    """Return translated labels keyed by category identifier."""
    return {
        "food": t("category.food"),
        "transport": t("category.transport"),
        "housing": t("category.housing"),
        "entertainment": t("category.entertainment"),
        "other": t("category.other"),
    }


def _kind_labels() -> dict[str, str]:
    """Return translated labels keyed by transaction kind."""
    return {"income": t("kind.income"), "expense": t("kind.expense")}


def _validate_transaction(
    form: Mapping[str, str],
) -> tuple[dict[str, object] | None, str | None]:
    """Validate transaction fields and return the values or an error message."""
    values = _raw_form(form, ("date", "category", "kind", "amount", "note"))
    amount = _parse_int(values["amount"], 1)
    if amount is None:
        return None, t("spec.message.m004")
    if not _valid_date(values["date"]):
        return None, t("spec.message.m005")
    if values["category"] not in CATEGORIES:
        return None, t("spec.message.m006")
    if values["kind"] not in KINDS:
        return None, t("error.kind")
    return {
        "date": values["date"],
        "category": values["category"],
        "amount": amount,
        "kind": values["kind"],
        "note": values["note"],
    }, None


def create_app(db_path: str | None = None) -> Flask:
    """Create the budget application."""
    database = db_path if db_path is not None else os.environ.get("APP_DB", "app.db")
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t

    @contextmanager
    def connect() -> Iterator[sqlite3.Connection]:
        """Open a connection that closes when the context exits."""
        connection = sqlite3.connect(database)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    with connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                amount INTEGER NOT NULL,
                kind TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS budgets (
                month TEXT NOT NULL,
                category TEXT NOT NULL,
                amount INTEGER NOT NULL,
                UNIQUE (month, category)
            );
            """
        )
        connection.commit()

    def render(template_name: str, **context: object) -> str:
        """Render a template with shared labels and defaults."""
        context.setdefault("categories", CATEGORIES)
        context.setdefault("kinds", KINDS)
        context.setdefault("category_labels", _category_labels())
        context.setdefault("kind_labels", _kind_labels())
        context.setdefault("message", None)
        return render_template(template_name, **context)

    @app.route("/")
    def dashboard():
        """Render the monthly dashboard."""
        month = request.args.get("month", "").strip()
        if not _valid_month(month):
            month = _current_month()
        with connect() as connection:
            totals = connection.execute(
                "SELECT kind, COALESCE(SUM(amount), 0) AS total FROM transactions WHERE substr(date, 1, 7) = ? GROUP BY kind",
                (month,),
            ).fetchall()
            category_rows = connection.execute(
                "SELECT category, COALESCE(SUM(amount), 0) AS total FROM transactions WHERE substr(date, 1, 7) = ? AND kind = ? GROUP BY category",
                (month, "expense"),
            ).fetchall()
            budget_rows = connection.execute(
                "SELECT category, amount FROM budgets WHERE month = ?", (month,)
            ).fetchall()
            recent = connection.execute(
                "SELECT * FROM transactions WHERE substr(date, 1, 7) = ? ORDER BY date DESC, id DESC LIMIT ?",
                (month, 5),
            ).fetchall()
        totals_by_kind = {row["kind"]: row["total"] for row in totals}
        income = totals_by_kind.get("income", 0)
        expense = totals_by_kind.get("expense", 0)
        spent_by_category = {row["category"]: row["total"] for row in category_rows}
        category_totals = [
            {"category": category, "total": spent_by_category.get(category, 0)}
            for category in CATEGORIES
        ]
        warnings = []
        for row in budget_rows:
            spent = spent_by_category.get(row["category"], 0)
            if spent > row["amount"]:
                warnings.append(
                    {"category": row["category"], "spent": spent, "budget": row["amount"]}
                )
        return render(
            "index.html",
            month=month,
            previous_month=_shift_month(month, -1),
            next_month=_shift_month(month, 1),
            income=income,
            expense=expense,
            balance=income - expense,
            category_totals=category_totals,
            warnings=warnings,
            recent=recent,
            message=_flag_message(request.args.get("flag")),
        )

    @app.route("/transactions")
    def transactions():
        """Render the transaction list with optional filters."""
        month = request.args.get("month", "").strip()
        category = request.args.get("category", "").strip()
        kind = request.args.get("kind", "").strip()
        if not _valid_month(month):
            month = ""
        if category not in CATEGORIES:
            category = ""
        if kind not in KINDS:
            kind = ""
        with connect() as connection:
            rows = connection.execute(
                "SELECT * FROM transactions ORDER BY date DESC, id DESC"
            ).fetchall()
        shown = [
            row
            for row in rows
            if (not month or row["date"][:7] == month)
            and (not category or row["category"] == category)
            and (not kind or row["kind"] == kind)
        ]
        return render(
            "transactions.html",
            transactions=shown,
            filter_month=month,
            filter_category=category,
            filter_kind=kind,
            message=_flag_message(request.args.get("flag")),
        )

    @app.route("/transactions/new", methods=["GET", "POST"])
    def new_transaction():
        """Create a transaction."""
        if request.method == "POST":
            values, error = _validate_transaction(request.form)
            if error is not None:
                return render(
                    "transaction_form.html",
                    transaction=_raw_form(
                        request.form, ("date", "category", "kind", "amount", "note")
                    ),
                    form_action="/transactions/new",
                    is_edit=False,
                    message=error,
                )
            with connect() as connection:
                connection.execute(
                    "INSERT INTO transactions (date, category, amount, kind, note) VALUES (?, ?, ?, ?, ?)",
                    (
                        values["date"],
                        values["category"],
                        values["amount"],
                        values["kind"],
                        values["note"],
                    ),
                )
                connection.commit()
            return redirect("/transactions?flag=created")
        return render(
            "transaction_form.html",
            transaction={
                "date": date.today().isoformat(),
                "category": CATEGORIES[0],
                "kind": "expense",
                "amount": "",
                "note": "",
            },
            form_action="/transactions/new",
            is_edit=False,
        )

    @app.route("/transactions/<int:tx_id>/edit", methods=["GET", "POST"])
    def edit_transaction(tx_id: int):
        """Edit an existing transaction."""
        with connect() as connection:
            row = connection.execute(
                "SELECT * FROM transactions WHERE id = ?", (tx_id,)
            ).fetchone()
        if row is None:
            abort(404)
        action = f"/transactions/{tx_id}/edit"
        if request.method == "POST":
            values, error = _validate_transaction(request.form)
            if error is not None:
                return render(
                    "transaction_form.html",
                    transaction=_raw_form(
                        request.form, ("date", "category", "kind", "amount", "note")
                    ),
                    form_action=action,
                    is_edit=True,
                    message=error,
                )
            with connect() as connection:
                connection.execute(
                    "UPDATE transactions SET date = ?, category = ?, amount = ?, kind = ?, note = ? WHERE id = ?",
                    (
                        values["date"],
                        values["category"],
                        values["amount"],
                        values["kind"],
                        values["note"],
                        tx_id,
                    ),
                )
                connection.commit()
            return redirect("/transactions?flag=updated")
        return render(
            "transaction_form.html",
            transaction=row,
            form_action=action,
            is_edit=True,
        )

    @app.route("/transactions/<int:tx_id>/delete", methods=["POST"])
    def delete_transaction(tx_id: int):
        """Delete a transaction."""
        with connect() as connection:
            cursor = connection.execute(
                "DELETE FROM transactions WHERE id = ?", (tx_id,)
            )
            connection.commit()
            deleted = cursor.rowcount
        if deleted == 0:
            abort(404)
        return redirect("/transactions?flag=deleted")

    @app.route("/budgets", methods=["GET", "POST"])
    def budgets():
        """List monthly budgets and save one."""
        selected_month = request.args.get("month", "").strip()
        if not _valid_month(selected_month):
            selected_month = _current_month()
        message = _flag_message(request.args.get("flag"))
        form = {"month": selected_month, "category": CATEGORIES[0], "amount": ""}
        if request.method == "POST":
            form = _raw_form(request.form, ("month", "category", "amount"))
            amount: int | None = None
            error: str | None = None
            if not _valid_month(form["month"]):
                error = t("error.month")
            elif form["category"] not in CATEGORIES:
                error = t("spec.message.m006")
            else:
                amount = _parse_int(form["amount"], 0)
                if amount is None:
                    error = t("error.budget_amount")
            if error is None:
                with connect() as connection:
                    connection.execute(
                        "INSERT INTO budgets (month, category, amount) VALUES (?, ?, ?) ON CONFLICT(month, category) DO UPDATE SET amount = excluded.amount",
                        (form["month"], form["category"], amount),
                    )
                    connection.commit()
                return redirect(f"/budgets?month={form['month']}&flag=budget_saved")
            message = error
            if _valid_month(form["month"]):
                selected_month = form["month"]
        with connect() as connection:
            rows = connection.execute(
                "SELECT category, amount FROM budgets WHERE month = ?", (selected_month,)
            ).fetchall()
        amounts = {row["category"]: row["amount"] for row in rows}
        budget_rows = [
            {"category": category, "amount": amounts[category]}
            for category in CATEGORIES
            if category in amounts
        ]
        return render(
            "budgets.html",
            month=selected_month,
            previous_month=_shift_month(selected_month, -1),
            next_month=_shift_month(selected_month, 1),
            budgets=budget_rows,
            form=form,
            message=message,
        )

    @app.route("/export.csv")
    def export_csv():
        """Download all transactions as CSV."""
        with connect() as connection:
            rows = connection.execute(
                "SELECT date, category, amount, kind, note FROM transactions ORDER BY date, id"
            ).fetchall()
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        for row in rows:
            writer.writerow(
                [row["date"], row["category"], row["amount"], row["kind"], row["note"]]
            )
        return Response(buffer.getvalue(), mimetype="text/csv")

    @app.route("/import", methods=["POST"])
    def import_csv():
        """Import transactions from an uploaded CSV file."""
        upload = request.files.get("file")
        records: list[dict[str, object]] = []
        valid = upload is not None
        if valid:
            try:
                content = upload.read().decode("utf-8-sig")
                reader = csv.reader(io.StringIO(content))
                header = next(reader, None)
                if header is None or [cell.strip() for cell in header] != CSV_HEADER:
                    valid = False
                else:
                    for record in reader:
                        if not any(cell.strip() for cell in record):
                            continue
                        if len(record) not in (4, 5):
                            valid = False
                            break
                        cells = [cell.strip() for cell in record]
                        if len(cells) == 4:
                            cells.append("")
                        date_value, category, amount_text, kind, note = cells
                        amount = _parse_int(amount_text, 1)
                        if (
                            not _valid_date(date_value)
                            or category not in CATEGORIES
                            or kind not in KINDS
                            or amount is None
                        ):
                            valid = False
                            break
                        records.append(
                            {
                                "date": date_value,
                                "category": category,
                                "amount": amount,
                                "kind": kind,
                                "note": note,
                            }
                        )
            except (UnicodeDecodeError, csv.Error):
                valid = False
        if not valid:
            return redirect("/transactions?flag=import_invalid")
        with connect() as connection:
            connection.executemany(
                "INSERT INTO transactions (date, category, amount, kind, note) VALUES (:date, :category, :amount, :kind, :note)",
                records,
            )
            connection.commit()
        return redirect("/transactions?flag=imported")

    @app.errorhandler(404)
    def not_found(_error: Exception):
        """Render the not-found page."""
        return render("404.html"), 404

    return app
