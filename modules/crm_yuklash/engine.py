"""CRM'dan fayl yuklash: stanok profillari bo'yicha .project fayllarni yuklaydi.

CRM'ga bir marta kiriladi va buyurtmalar ro'yxati bir marta o'qiladi, so'ng har bir stanok
o'z filtri va papkalari bilan ishlanadi.
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from core.db import Database
from core.stanoks import Stanok
from modules.crm_yuklash.crm import CrmClient, Order

INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class OrderResult:
    stanok: str
    order_id: str
    status: str            # bor | yuklandi | yuklanadi | fayl yo'q | o'tkazildi | xato
    detail: str = ""
    paths: list[str] = field(default_factory=list)


@dataclass
class StanokReport:
    stanok: str
    total: int = 0
    present: int = 0
    downloaded: int = 0
    no_file: int = 0
    skipped: int = 0
    errors: int = 0
    new_files: list[str] = field(default_factory=list)   # "Stanokka jo'natish" shu fayllarni oladi


def scan_existing_ids(folders: list[str], candidate_ids: list[str], depth: int = 3) -> set[str]:
    """Papkalardagi (ichma-ich `depth` gacha) papka va fayl nomlarida uchragan ID larni qaytaradi."""
    names: list[str] = []
    for root_dir in folders:
        if not root_dir or not os.path.isdir(root_dir):
            continue
        base_depth = root_dir.rstrip("\\/").count(os.sep)
        for cur, dirs, files in os.walk(root_dir):
            names.extend(dirs)
            names.extend(files)
            if cur.count(os.sep) - base_depth >= depth - 1:
                dirs[:] = []
    nums_in_names = set(re.findall(r"\d+", "\n".join(names)))
    return {oid for oid in candidate_ids if oid in nums_in_names}


def safe_name(name: str) -> str:
    return INVALID_CHARS.sub("_", name).strip(" .") or "file.project"


def build_file_name(mode: str, order_id: str, original: str, index: int = 0) -> str:
    """1) asl nom  2) ID_asl nom  3) ID.project (bir nechta fayl bo'lsa ID_2.project ...)."""
    if mode == "original":
        return safe_name(original)
    if mode == "id":
        ext = os.path.splitext(original)[1] or ".project"
        return f"{order_id}{ext}" if index == 0 else f"{order_id}_{index + 1}{ext}"
    return safe_name(f"{order_id}_{original}")


def skip_reason(order: Order, st: Stanok) -> str:
    """Buyurtma bu stanok filtridan o'tmasa — sababi, o'tsa — bo'sh qator."""
    if order.status.casefold() in {s.casefold() for s in st.crm_skip_statuses}:
        return f"Status: {order.status}"
    wanted = {s.casefold() for s in st.crm_only_services}
    if wanted and not wanted & {s.casefold() for s in order.services}:
        return "Kategoriya: " + (", ".join(order.services) or "—")
    return ""


class CrmYuklash:
    def __init__(self, username: str, password: str, max_pages: int = 3, db: Database | None = None,
                 log=print, on_result=None, should_stop=lambda: False, source: str = "manual",
                 job_id: int | None = None, user: str = ""):
        self.username, self.password, self.max_pages = username, password, max_pages
        self.db = db
        self.log = log
        self.on_result = on_result or (lambda r: None)
        self.should_stop = should_stop
        self.source = source
        self.job_id = job_id
        self.user = user
        self.client = CrmClient()

    def run(self, stanoks: list[Stanok], dry_run: bool = False) -> list[StanokReport]:
        if not stanoks:
            raise ValueError("Hech qaysi stanok tanlanmagan")
        if not self.username or not self.password:
            raise ValueError("Sozlamalarda CRM login va parolini kiriting")
        for st in stanoks:
            problems = [e for e in st.validate() if e.startswith("CRM")]
            if problems:
                raise ValueError(f"{st.name}: {problems[0]}")
            if not os.path.isdir(st.crm_compare_dir):
                raise ValueError(f"{st.name}: solishtiriladigan papka topilmadi — {st.crm_compare_dir}")

        self.log("CRM ga ulanmoqda…")
        self.client.login(self.username, self.password)
        self.log("✔ Login muvaffaqiyatli")
        orders = self.client.list_orders(
            max_pages=self.max_pages,
            on_page=lambda p, n: self.log(f"  {p}-sahifa o'qildi, jami {n} ta buyurtma"))
        self.log(f"CRM da {len(orders)} ta buyurtma topildi")
        if orders and not any(o.status for o in orders):
            self.log("⚠ CRM jadvalida status ustuni topilmadi — status filtri ishlamadi")

        reports = []
        for st in stanoks:
            if self.should_stop():
                self.log("To'xtatildi.")
                break
            reports.append(self._run_stanok(st, orders, dry_run))
        return reports

    def download_order(self, st: Stanok, order_id: str) -> OrderResult:
        """Bitta buyurtma (bot uchun): stanok kategoriya filtri tekshiriladi, status filtri qo'llanmaydi.
        Fayl papkada bo'lsa qayta yuklanmaydi — mavjud yo'l qaytariladi."""
        if not self.username or not self.password:
            raise ValueError("Sozlamalarda CRM login va parolini kiriting")
        order_id = str(order_id).strip()
        self.client.login(self.username, self.password)
        order = self.client.find_order(order_id)
        if order is None:
            res = OrderResult(st.name, order_id, "xato", "CRM'da bunday faol buyurtma topilmadi")
            self._emit(res, False)
            return res
        wanted = {s.casefold() for s in st.crm_only_services}
        if wanted and not wanted & {s.casefold() for s in order.services}:
            res = OrderResult(st.name, order_id, "o'tkazildi",
                              f"Buyurtmada {', '.join(st.crm_only_services)} xizmati yo'q "
                              f"(bor: {', '.join(order.services) or '—'})")
            self.on_result(res)
            return res
        os.makedirs(st.crm_target_dir, exist_ok=True)
        res, paths = self._process(st, order_id)
        if res.status == "bor":   # oldin yuklangan — yo'llarini topib beramiz
            files = self.client.project_files(order_id)
            dest = os.path.join(st.crm_target_dir, order_id) if st.crm_id_subfolder else st.crm_target_dir
            paths = [os.path.join(dest, build_file_name(st.crm_name_mode, order_id, pf.name, i)) for i, pf in enumerate(files)]
            res.paths = [p for p in paths if os.path.exists(p)]
        self._emit(res, False)
        return res

    def _run_stanok(self, st: Stanok, orders: list[Order], dry_run: bool) -> StanokReport:
        self.log(f"── {st.name} ──")
        rep = StanokReport(st.name, total=len(orders))
        os.makedirs(st.crm_target_dir, exist_ok=True)
        candidates = []
        for o in orders:
            reason = skip_reason(o, st)
            if reason:
                rep.skipped += 1
                self._emit(OrderResult(st.name, o.order_id, "o'tkazildi", reason), dry_run)
            else:
                candidates.append(o.order_id)

        existing = scan_existing_ids([st.crm_compare_dir, st.crm_target_dir], candidates)
        missing = [i for i in candidates if i not in existing]
        for oid in candidates:
            if oid in existing:
                rep.present += 1
                self._emit(OrderResult(st.name, oid, "bor", "papkada mavjud"), dry_run)
        self.log(f"{st.name}: filtrdan o'tdi {len(candidates)}, papkada bor {len(existing)}, yo'q {len(missing)}")

        if dry_run:
            for oid in missing:
                self._emit(OrderResult(st.name, oid, "yuklanadi", "papkada yo'q"), dry_run)
            return rep

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(self._process, st, oid): oid for oid in missing}
            for fut in as_completed(futures):
                oid = futures[fut]
                try:
                    res, paths = fut.result()
                except Exception as e:  # tarmoq yoki disk xatosi — boshqa ID lar davom etadi
                    res, paths = OrderResult(st.name, oid, "xato", str(e)), []
                if res.status == "yuklandi":
                    rep.downloaded += 1
                    rep.new_files.extend(paths)
                elif res.status == "bor":
                    rep.present += 1
                elif res.status == "fayl yo'q":
                    rep.no_file += 1
                elif res.status == "xato":
                    rep.errors += 1
                self._emit(res, dry_run)
        self.log(f"✔ {st.name}: {rep.downloaded} ta yuklandi, {rep.no_file} tasida .project yo'q, {rep.errors} ta xato")
        return rep

    def _emit(self, res: OrderResult, dry_run: bool) -> None:
        self.on_result(res)
        # tarixga faqat haqiqiy natijalar yoziladi (tekshiruv va "bor/o'tkazildi" shovqin bo'lmasin)
        if self.db and not dry_run and res.status in ("yuklandi", "fayl yo'q", "xato"):
            self.db.execute("INSERT INTO history_crm(job_id, source, user, stanok, order_id, status, detail, paths) "
                            "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                            (self.job_id, self.source, self.user, res.stanok, res.order_id, res.status, res.detail,
                             "\n".join(res.paths)))

    def _process(self, st: Stanok, oid: str) -> tuple[OrderResult, list[str]]:
        if self.should_stop():
            return OrderResult(st.name, oid, "xato", "to'xtatildi"), []
        files = self.client.project_files(oid)
        if not files:
            return OrderResult(st.name, oid, "fayl yo'q", "CRM da .project biriktirilmagan"), []
        dest_dir = st.crm_target_dir
        if st.crm_id_subfolder:
            dest_dir = os.path.join(dest_dir, oid)
            os.makedirs(dest_dir, exist_ok=True)
        saved, paths, new = [], [], 0
        for i, pf in enumerate(files):
            fname = build_file_name(st.crm_name_mode, oid, pf.name, i)
            path = os.path.join(dest_dir, fname)
            if not os.path.exists(path):
                self.client.download(pf.url, path)
                new += 1
            saved.append(fname)
            paths.append(path)
        if not new:
            return OrderResult(st.name, oid, "bor", f"oldin yuklangan: {', '.join(saved)}"), []
        self.log(f"  ⬇ {st.name} / {oid}: {', '.join(saved)}")
        return OrderResult(st.name, oid, "yuklandi", ", ".join(saved), paths), paths
