from concurrent.futures import ThreadPoolExecutor

import pytest

from piolet import orders

ALICE = "33600000001"
BOB = "33600000002"


@pytest.fixture
def db():
    connection = orders.connect(":memory:")
    yield connection
    connection.close()


def stock(db, ref):
    return orders.get_product(db, ref)["stock"]


@pytest.mark.parametrize(
    "ref, surface, pieces", [("STD", "7", 3), ("STD", "6", 2), ("MINI", "7", 5), ("MINI", "4.5", 3)]
)
def test_surface_is_rounded_up_to_whole_boards(db, ref, surface, pieces):
    assert orders.pieces_for_surface(db, ref, surface) == pieces


def test_customer_changes_their_mind_then_orders(db):
    pieces = orders.pieces_for_surface(db, "STD", "7")
    assert orders.create_quote(db, ALICE, {"STD": pieces}) == (1, None)
    assert "Total à payer : 27,60 €" in orders.quote_text(db, ALICE, 1)

    assert orders.create_quote(db, ALICE, {"HYD": 5}) == (2, 1)
    assert orders.quote_text(db, ALICE, 2, replaced=1) == (
        "*Devis 2*\n_Remplace le devis 1_\n\n"
        "• *Plaque hydrofuge grand format* (HYD)\n   5 pièces à 14,80 € chacune\n\n"
        "*Total à payer : 74,00 €*\n\n"
        "Pour commander, écrivez ou dites « *Je valide le devis 2* ».\n"
        "Vous pouvez aussi modifier la demande ou répondre « *Annuler* »."
    )
    assert stock(db, "HYD") == 12

    with pytest.raises(orders.OrderError, match="n'est plus valable"):
        orders.confirm_quote(db, ALICE, 1)
    orders.confirm_quote(db, ALICE, 2)
    assert stock(db, "HYD") == 7
    assert stock(db, "STD") == 40


def test_confirming_twice_reserves_once(db):
    orders.create_quote(db, ALICE, {"HYD": 5})
    orders.confirm_quote(db, ALICE, 1)
    orders.confirm_quote(db, ALICE, 1)
    assert stock(db, "HYD") == 7


def test_quote_can_cover_several_products(db):
    orders.create_quote(db, ALICE, {"STD": 2, "MINI": 1})
    assert "Total à payer : 27,30 €" in orders.quote_text(db, ALICE, 1)


def test_nothing_is_reserved_when_one_line_is_short(db):
    orders.create_quote(db, ALICE, {"STD": 2, "HYD": 10})
    orders.create_quote(db, BOB, {"HYD": 5})
    orders.confirm_quote(db, BOB, 1)
    with pytest.raises(orders.OrderError, match="il en reste 7"):
        orders.confirm_quote(db, ALICE, 1)
    assert stock(db, "STD") == 40
    assert stock(db, "HYD") == 7


def test_refused_request_keeps_the_open_quote(db):
    orders.create_quote(db, ALICE, {"STD": 1})
    with pytest.raises(orders.OrderError):
        orders.create_quote(db, ALICE, {"HYD": 13})
    orders.confirm_quote(db, ALICE, 1)


@pytest.mark.parametrize("quantities", [{}, {"STD": 0}, {"STD": -2}, {"WOOD": 1}])
def test_invalid_requests_are_refused(db, quantities):
    with pytest.raises(orders.OrderError):
        orders.create_quote(db, ALICE, quantities)


def test_cancelled_quote_cannot_be_confirmed(db):
    orders.create_quote(db, ALICE, {"STD": 1})
    assert orders.cancel_quote(db, ALICE) == 1
    with pytest.raises(orders.OrderError):
        orders.confirm_quote(db, ALICE, 1)
    with pytest.raises(orders.OrderError):
        orders.cancel_quote(db, ALICE)


def test_customers_cannot_confirm_each_other_quotes(db):
    orders.create_quote(db, ALICE, {"STD": 1})
    with pytest.raises(orders.OrderError):
        orders.confirm_quote(db, BOB, 1)


def test_stock_survives_a_restart(tmp_path):
    path = tmp_path / "piolet.db"
    db = orders.connect(path)
    orders.create_quote(db, ALICE, {"HYD": 5})
    orders.confirm_quote(db, ALICE, 1)
    db.close()
    db = orders.connect(path)
    assert stock(db, "HYD") == 7
    db.close()


def test_simultaneous_orders_never_oversell(tmp_path):
    path = tmp_path / "piolet.db"
    customers = [f"3360000{n:04d}" for n in range(6)]
    db = orders.connect(path)
    for customer in customers:
        orders.create_quote(db, customer, {"HYD": 5})

    def confirm(customer):
        connection = orders.connect(path)
        try:
            orders.confirm_quote(connection, customer, 1)
            return True
        except orders.OrderError:
            return False
        finally:
            connection.close()

    with ThreadPoolExecutor(len(customers)) as pool:
        confirmed = list(pool.map(confirm, customers))
    assert confirmed.count(True) == 2
    assert stock(db, "HYD") == 2
    db.close()
