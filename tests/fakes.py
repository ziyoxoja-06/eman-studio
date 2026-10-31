"""Testlar uchun umumiy soxta GibLab (CDP o'rniga)."""
import json
import os
import time

from modules.stanok_jonatish import js_steps as JS


class FakeCdp:
    """GibLab sahifasining xatti-harakatini taqlid qiladi. Ssenariy fayl nomidan olinadi."""

    def __init__(self, log=lambda m: None):
        self.dialogs, self.pops, self.pp, self.stem, self.out = [], [], False, "", ""

    def start(self, url, show=False):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def close(self):
        pass

    def _write(self, n):
        d = os.path.join(self.out, self.stem)
        os.makedirs(d, exist_ok=True)
        for i in range(n):
            with open(os.path.join(d, f"part{i}.xnc"), "w") as f:
                f.write(str(time.time()))

    def run(self, body, timeout=120):
        if body == JS.CLOSE_PROJECT or body.startswith("await G.until"):
            return {}
        if JS.OPEN_PROJECT in body:
            paths = json.loads(body[len("const PATHS="):body.index(";" + JS.OPEN_PROJECT)])
            self.stem = os.path.splitext(paths[-1].rsplit("/", 1)[-1])[0]
            return {"xnc": 0 if "noxnc" in self.stem else 2}
        if JS.PREPARE_PP in body:
            self.out = FakeCdp.output_dir
            self.pp = True
            return {"ops": 2, "uniform": True}
        if body == JS.CLICK_OK:
            if "err" in self.stem:
                self._write(1)
                self.pops = [{"text": "Ошибка: инструмент не найден", "btns": ["Ok"]}]
            elif os.path.isdir(os.path.join(self.out, self.stem)):
                self.pops = [{"text": "Файлы/папки уже существуют. Перезаписать?", "btns": ["Перезаписать", "Отмена"]}]
            else:
                self._write(3)
                self.dialogs.append("Файлы созданы успешно")   # tizim alert'i (CDP yopgan)
            return {"value": 1}
        if body == JS.STATUS:
            return {"pp": self.pp, "pops": list(self.pops)}
        if "__esAlerts" in body:
            return {"value": []}
        if JS.CLICK_POPUP in body:
            names = json.loads(body.split("const NAMES=")[1].split(";")[0])
            if self.pops and "уже существуют" in self.pops[0]["text"] and names[0] == "Перезаписать":
                self._write(3)
            self.pops = []
            return {"clicked": True}
        if body == JS.CANCEL_PP:
            self.pp = False
            return {}
        raise AssertionError("kutilmagan JS: " + body[:60])


def make_project(root, rel, products=("Kuxnya_1",)):
    """GibLab .project ko'rinishidagi kichik XML (izdeliya nomlari bilan)."""
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    goods = "".join(f'<good typeId="product" id="{i}" name="{n}"/>' for i, n in enumerate(products, 1))
    with open(p, "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?><project name="test">{goods}</project>')
    return p
