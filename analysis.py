"""Итоги выбранного периода и независимый расчёт за календарный месяц."""
from datetime import timedelta
from html import escape
from datetime import datetime

from journal import ALL_CATEGORIES, CATEGORIES, current_period, format_amount


def totals(rows):
    amounts = dict.fromkeys(CATEGORIES, 0)
    for row in rows:
        amounts[row.data.category] += row.data.kopecks
    return amounts


def previous(day):
    first = day.replace(day=1)
    return first - timedelta(days=1) if first.toordinal() > 1 else None


def warning(total, budget):
    if budget is None:
        return "Без лимита", "Укажите сумму, чтобы следить за остатком."
    if total > budget:
        return "Перерасход", "Лимит превышен на " + money(total - budget)
    if total == budget:
        return "Лимит исчерпан", "Свободных средств в бюджете нет."
    if total * 100 >= budget * 80:
        return "Осталось 20% или меньше", "Проверьте ближайшие покупки."
    return "В пределах бюджета", "Доступно ещё " + money(budget - total)


def money(value):
    return format_amount(value) + " ₽"


class Month:
    def __init__(self, journal, day):
        self.start, self.end = current_period(day)
        self.key = day.isoformat()[:7]
        self.rows = journal.select(self.start, self.end, ALL_CATEGORIES)
        self.amounts = totals(self.rows)
        self.total = sum(self.amounts.values())
        n = len(self.rows)
        # Половина копейки округляется вверх без перехода к float.
        self.average = (self.total * 2 + n) // (2 * n) if n else 0
        top = max(self.amounts.values())
        self.leaders = ", ".join(k for k, v in self.amounts.items() if v == top and v)
        self.budget = journal.budget(day)
        self.state, self.advice = warning(self.total, self.budget)
        self.balance = self.budget - self.total if self.budget else None
        last = previous(day)
        before = journal.select(*current_period(last), ALL_CATEGORIES) if last else []
        self.comparison = "Нет записей за прошлый месяц"
        if before:
            diff = self.total - sum(r.data.kopecks for r in before)
            self.comparison = ("+" if diff > 0 else "") + money(diff) + " к прошлому месяцу"

    def facts(self):
        return [
            ("Операций", str(len(self.rows))), ("Расходы", money(self.total)),
            ("Средний расход", money(self.average) if self.rows else "—"),
            ("Больше всего", self.leaders or "—"),
            ("Бюджет", money(self.budget) if self.budget else "Не задан"),
            ("Остаток", money(self.balance) if self.budget else "—"),
            ("Сравнение", self.comparison), (self.state, self.advice)
        ]

    def export(self, folder):
        folder.mkdir(exist_ok=True, parents=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        path = folder / f"{self.key}_{stamp}.html"
        text = f"""<!doctype html><html lang="ru"><meta charset="utf-8">
        <title>Расходы за {self.key}</title>
        <style>body{{max-width:900px;margin:4% auto;padding:0 20px;color:#193249;font:17px 'Segoe UI',sans-serif}}
        table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #dae3ea;overflow-wrap:anywhere}}
        td:last-child,th:last-child{{text-align:right;white-space:nowrap}}h2{{color:#007365}}tr{{break-inside:avoid}}</style>
        <body>Учёт личных расходов 2.0<h1>{self.start:%d.%m.%Y} — {self.end:%d.%m.%Y}</h1><table>"""
        for name, value in self.facts():
            text += f"<tr><td>{name}</td><td>{value}</td></tr>"
        text += "</table><h2>По категориям</h2><table>"
        for name, value in self.amounts.items():
            text += f"<tr><td>{name}</td><td>{money(value)}</td></tr>"
        text += "</table><h2>Журнал</h2><table><tr><th>Дата</th><th>Категория</th><th>Комментарий</th><th>Сумма</th></tr>"
        for row in self.rows:
            item = row.data
            text += (f"<tr><td>{item.day:%d.%m.%Y}</td><td>{item.category}</td>"
                     f"<td>{escape(item.note)}</td><td>{money(item.kopecks)}</td></tr>")
        with path.open("x", encoding="utf-8") as file:
            file.write(text + "</table></body></html>")
        return path

