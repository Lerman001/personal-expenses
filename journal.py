"""Проверка данных и операции с локальной базой расходов."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
import sqlite3


CATEGORIES = ("Продукты", "Транспорт", "Дом", "Учёба", "Досуг", "Другое")
ALL_CATEGORIES = "Все категории"
MAX_KOPECKS = 99_999_999


@dataclass(frozen=True)
class ExpenseData:
    day: date
    kopecks: int
    category: str
    note: str


@dataclass(frozen=True)
class Expense:
    id: int
    data: ExpenseData


def parse_date(text: str, field: str) -> date:
    text = text.strip()
    if not re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", text):
        raise ValueError(f"{field} — введите дату в формате ДД.ММ.ГГГГ.")
    day, month, year = map(int, text.split("."))
    try:
        return date(year, month, day)
    except ValueError:
        raise ValueError(f"{field} — такой даты нет.") from None


def parse_amount(text: str) -> int:
    value = re.fullmatch(r"([0-9]+)(?:[,.]([0-9]{1,2}))?", text.strip())
    if value is None:
        raise ValueError("Сумма — введите рубли и до двух знаков после запятой.")
    rubles = value[1].lstrip("0") or "0"
    if len(rubles) <= 6:
        kopecks = int(rubles) * 100 + int((value[2] or "").ljust(2, "0"))
        if 1 <= kopecks <= MAX_KOPECKS:
            return kopecks
    raise ValueError("Сумма — допустимо от 0,01 до 999 999,99 руб.")


def parse_expense(day: str, amount: str, category: str, note: str) -> ExpenseData:
    parsed_day = parse_date(day, "Дата расхода")
    if parsed_day > date.today():
        raise ValueError("Дата расхода — выберите сегодняшнюю или более раннюю дату.")
    kopecks = parse_amount(amount)
    if category not in CATEGORIES:
        raise ValueError("Категория — выберите значение из списка.")
    if len(note) > 200:
        raise ValueError("Комментарий — введите не более 200 символов.")
    return ExpenseData(parsed_day, kopecks, category, note)


def current_period(today: date) -> tuple[date, date]:
    return today.replace(day=1), today.replace(day=monthrange(today.year, today.month)[1])


def format_amount(kopecks: int, grouped: bool = True) -> str:
    whole, remainder = divmod(kopecks, 100)
    rubles = f"{whole:,}".replace(",", " ") if grouped else str(whole)
    return f"{rubles},{remainder:02}"


class Journal:
    def __init__(self, path: Path):
        path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        existed = path.exists()
        self.connection = sqlite3.connect(path, timeout=0.75)
        try:
            if not existed:
                allowed = ", ".join(f"'{name}'" for name in CATEGORIES)
                with self.connection:
                    self.connection.execute(f"""
                        CREATE TABLE IF NOT EXISTS expenses (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            expense_date TEXT NOT NULL,
                            kopecks INTEGER NOT NULL
                                CHECK (typeof(kopecks) = 'integer' AND kopecks BETWEEN 1 AND {MAX_KOPECKS}),
                            category TEXT NOT NULL CHECK (category IN ({allowed})),
                            note TEXT NOT NULL CHECK (length(note) <= 200)
                        )
                    """)
            self.connection.execute(
                "SELECT id, expense_date, kopecks, category, note FROM expenses LIMIT 0"
            )
            if self.connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("Проверка целостности базы не пройдена.")
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self.connection.close()

    @staticmethod
    def _values(data: ExpenseData) -> tuple[str, int, str, str]:
        return data.day.isoformat(), data.kopecks, data.category, data.note

    def add(self, data: ExpenseData) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO expenses (expense_date, kopecks, category, note) VALUES (?, ?, ?, ?)",
                self._values(data),
            )

    def update(self, expense_id: int, data: ExpenseData) -> None:
        with self.connection:
            result = self.connection.execute(
                "UPDATE expenses SET expense_date = ?, kopecks = ?, category = ?, note = ? WHERE id = ?",
                (*self._values(data), expense_id),
            )
        if result.rowcount == 0:
            raise ValueError("Эта запись уже удалена. Обновите список.")

    def delete(self, expense_id: int) -> None:
        with self.connection:
            result = self.connection.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        if result.rowcount == 0:
            raise ValueError("Эта запись уже удалена. Обновите список.")

    def select(self, start: date, end: date, category: str) -> list[Expense]:
        sql = (
            "SELECT id, expense_date, kopecks, category, note FROM expenses "
            "WHERE expense_date BETWEEN ? AND ?"
        )
        params = [start.isoformat(), end.isoformat()]
        if category != ALL_CATEGORIES:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY expense_date DESC, id DESC"
        return [
            Expense(key, ExpenseData(date.fromisoformat(day), kopecks, name, note))
            for key, day, kopecks, name, note in self.connection.execute(sql, params)
        ]

