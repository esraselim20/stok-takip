import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auth, services as svc  # noqa: E402
from core.db import Database  # noqa: E402


def rid():
    return uuid.uuid4().hex


@pytest.fixture(autouse=True)
def fast_hash(monkeypatch):
    """Testlerde parola özeti hızlı olsun."""
    monkeypatch.setattr(auth, "ITERATIONS", 1000)


@pytest.fixture
def db(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'test.db'}")
    database.init_local_schema()
    return database


@pytest.fixture
def world(db):
    """Küçük bir test dünyası: 3 depo, 4 raf, 2 ürün, 1 sorumlu, 2 personel."""
    svc.initial_setup(db, "sorumlu1", "Sema Sorumlu", "parola1234", load_demo=False)
    manager = svc.authenticate(db, "sorumlu1", "parola1234")
    for name in ("Ana Depo", "Hat Deposu", "Uzak Depo"):
        svc.create_warehouse(db, manager, name)
    wh = {w["name"]: w["id"] for w in svc.accessible_warehouses(db, manager)}
    svc.create_location(db, manager, wh["Ana Depo"], "A-01")
    svc.create_location(db, manager, wh["Ana Depo"], "A-02")
    svc.create_location(db, manager, wh["Hat Deposu"], "H-01")
    svc.create_location(db, manager, wh["Uzak Depo"], "U-01")
    loc = {l["code"]: l["id"] for l in svc.list_locations(db)}
    svc.create_product(db, manager, "VID-001", "Cıvata", "adet", 10)
    svc.create_product(db, manager, "YAG-001", "Yağ", "lt", 5)
    prod = {p["code"]: p["id"] for p in svc.list_products(db)}
    svc.create_user(db, manager, "ali", "Ali Personel", "personel", "parola1234",
                    [wh["Ana Depo"], wh["Hat Deposu"]])
    svc.create_user(db, manager, "veli", "Veli Personel", "personel", "parola1234",
                    [wh["Ana Depo"]])
    return SimpleNamespace(
        db=db, manager=manager, wh=wh, loc=loc, prod=prod,
        ali=svc.authenticate(db, "ali", "parola1234"),
        veli=svc.authenticate(db, "veli", "parola1234"),
    )


def stock_of(w, product_code, location_code):
    return svc.current_stock(w.db, None, w.prod[product_code], w.loc[location_code])


def count_rows(db, table):
    with db.transaction(readonly=True) as tx:
        return tx.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]
