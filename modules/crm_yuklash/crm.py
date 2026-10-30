"""EMAN CRM (crm.eman.uz) bilan ishlash: login, buyurtmalar ro'yxati, .project fayllar."""
import os
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, unquote

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://crm.eman.uz"
ORDER_LINK_RE = re.compile(r"/orders/view\?id=(\d+)")


class CrmError(Exception):
    pass


@dataclass
class ProjectFile:
    order_id: str
    name: str
    url: str


@dataclass
class Order:
    order_id: str
    status: str  # CRM dagi holat, masalan "На складе" ("" — aniqlanmadi)
    services: list[str] = field(default_factory=list)  # "Тип услуг": Распил, Сверление, ...


ORDER_STATUSES = [
    "Не принят", "Новый", "Подтвержден", "Обрабатывается", "Проверка",
    "Готово", "На складе", "Завершен", "Отменен", "Продажа",
]

# CRM dagi "Тип услуг" (kategoriya) lar
SERVICE_TYPES = [
    "Распил", "Конструктор мебели", "Кромка", "Кромкооблицовка прямая",
    "Кромкооблицовка криволинейная", "Кромкооблицовка утолщенная", "Кромка ташкаридан",
    "Сверление", "Фрезеровка", "Пазование", "Утолщёнка", "Упаковка", "Угловой распил",
]


def parse_order_list(html: str) -> list[Order]:
    """Buyurtmalar jadvalidan ID va "СТАТУС" ustunini oladi."""
    soup = BeautifulSoup(html, "html.parser")
    orders: list[Order] = []
    for table in soup.find_all("table"):
        header = table.find("tr")
        if not header:
            continue
        titles = [th.get_text(strip=True).upper() for th in header.find_all(["th", "td"])]
        status_idx = titles.index("СТАТУС") if "СТАТУС" in titles else None
        service_idx = titles.index("ТИП УСЛУГ") if "ТИП УСЛУГ" in titles else None
        for tr in table.find_all("tr"):
            link = tr.find("a", href=ORDER_LINK_RE)
            if not link:
                continue
            cells = tr.find_all("td", recursive=False)
            status = ""
            if status_idx is not None and status_idx < len(cells):
                status = cells[status_idx].get_text(" ", strip=True)
            services = []
            if service_idx is not None and service_idx < len(cells):
                # har bir qator: "Сверление - 28.10.2026"
                for line in cells[service_idx].get_text("\n", strip=True).split("\n"):
                    name = line.rsplit(" - ", 1)[0].strip()
                    if name and name not in services:
                        services.append(name)
            orders.append(Order(ORDER_LINK_RE.search(link["href"]).group(1), status, services))
    if not orders:  # jadval tuzilishi o'zgargan bo'lsa ham ID lar yo'qolmasin
        orders = [Order(oid, "") for oid in dict.fromkeys(ORDER_LINK_RE.findall(html))]
    return orders


class CrmClient:
    def __init__(self, base_url: str = BASE_URL, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) EmanAutoSync/1.0"
        )

    def _url(self, path: str) -> str:
        return urljoin(self.base_url + "/", path.lstrip("/"))

    def _get(self, path: str, **kw) -> requests.Response:
        r = self.session.get(self._url(path), timeout=self.timeout, **kw)
        r.raise_for_status()
        if "/login" in r.url and "/login" not in path:
            raise CrmError("Sessiya tugadi — qayta login qilish kerak")
        return r

    def login(self, username: str, password: str) -> None:
        r = self.session.get(self._url("/login"), timeout=self.timeout)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        csrf = soup.find("input", {"name": "_csrf"})
        if not csrf:
            raise CrmError("Login sahifasida _csrf topilmadi")
        r = self.session.post(
            self._url("/login"),
            data={
                "_csrf": csrf["value"],
                "LoginForm[username]": username,
                "LoginForm[password]": password,
                "LoginForm[rememberMe]": "1",
            },
            timeout=self.timeout,
        )
        r.raise_for_status()
        if "/login" in r.url or 'name="LoginForm[password]"' in r.text:
            raise CrmError("Login yoki parol noto'g'ri")

    def list_orders(self, max_pages: int = 5, per_page: int = 50, on_page=None) -> list[Order]:
        """Buyurtmalar ro'yxatidan ID va statuslarni yig'adi (tartib saqlanadi, takrorsiz)."""
        orders: list[Order] = []
        seen: set[str] = set()
        for page in range(1, max_pages + 1):
            r = self._get(f"/orders/index?page={page}&per-page={per_page}")
            page_orders = [o for o in parse_order_list(r.text) if o.order_id not in seen]
            if not page_orders:
                break
            for o in page_orders:
                seen.add(o.order_id)
                orders.append(o)
            if on_page:
                on_page(page, len(orders))
            if f"page={page + 1}" not in r.text:
                break
        return orders

    def find_order(self, order_id: str, fallback_pages: int = 10) -> Order | None:
        """Bitta buyurtmani (status va kategoriyalari bilan) topadi: avval ro'yxat filtri orqali,
        filtr ishlamasa — ro'yxat sahifalarini ko'rib chiqadi."""
        order_id = str(order_id).strip()
        r = self._get(f"/orders/index?OrderSearch%5Bid%5D={order_id}")
        found = parse_order_list(r.text)
        hit = next((o for o in found if o.order_id == order_id), None)
        if hit or len(found) <= 1:
            return hit
        for page in range(1, fallback_pages + 1):   # filtr e'tiborsiz qoldirilgan bo'lsa
            r = self._get(f"/orders/index?page={page}&per-page=50")
            orders = parse_order_list(r.text)
            hit = next((o for o in orders if o.order_id == order_id), None)
            if hit or not orders or f"page={page + 1}" not in r.text:
                return hit
        return None

    def project_files(self, order_id: str) -> list[ProjectFile]:
        r = self._get(f"/orders/view?id={order_id}")
        soup = BeautifulSoup(r.text, "html.parser")
        files = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not href.lower().split("?")[0].endswith(".project"):
                continue
            name = a.get_text(strip=True)
            if not name.lower().endswith(".project"):
                name = unquote(href.rsplit("/", 1)[-1])
            files.append(ProjectFile(order_id, name, self._url(href)))
        return files

    def download(self, url: str, dest_path: str) -> int:
        with self.session.get(url, timeout=self.timeout, stream=True) as r:
            r.raise_for_status()
            size = 0
            tmp = dest_path + ".part"
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(64 * 1024):
                    f.write(chunk)
                    size += len(chunk)
        os.replace(tmp, dest_path)
        return size
