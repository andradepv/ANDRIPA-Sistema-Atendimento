"""Quem atende cada mesa (ADR-0010): o atendente só vê, recebe e resolve as mesas dele.

Caixa e administrador veem tudo. Vale para o REST e para os eventos em tempo real.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from conftest import Actor, Customer, make_user, open_table, pg

from app.domain.states import attends_table
from app.realtime.manager import Conn, ConnectionManager

A, B = "aaaaaaaa-0000-0000-0000-000000000001", "bbbbbbbb-0000-0000-0000-000000000002"


@pytest.mark.parametrize(("role", "user", "mode", "attendant", "expected"), [
    ("ATENDENTE", A, "TODOS", None, True),
    ("ATENDENTE", A, "ATENDENTE", A, True),
    ("ATENDENTE", B, "ATENDENTE", A, False),
    ("ATENDENTE", A, "NENHUM", None, False),
    # Caixa e administrador recebem sempre, qualquer que seja a configuração da mesa.
    ("CAIXA", B, "ATENDENTE", A, True),
    ("CAIXA", B, "NENHUM", None, True),
    ("ADMIN", B, "NENHUM", None, True),
])
def test_attends_table_rule(role, user, mode, attendant, expected):
    assert attends_table(role, user, mode, attendant) is expected


def _users(world) -> dict[str, str]:
    return {u["username"]: u["id"] for u in world["admin"].get("/api/v1/admin/users").json()}


def _set_notify(world, table_id: str, **body):
    return world["admin"].patch(f"/api/v1/tables/{table_id}", json=body)


def test_table_notify_config_validation(world):
    tid = world["tables"][0][0]
    ids = _users(world)

    r = _set_notify(world, tid, notify_mode="ATENDENTE")
    assert r.status_code == 422 and r.json()["error"]["code"] == "notify_attendant_required"

    r = _set_notify(world, tid, notify_mode="ATENDENTE", notify_attendant_id=ids["caixa"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_attendant"

    r = _set_notify(world, tid, notify_mode="ATENDENTE", notify_attendant_id=str(uuid.uuid4()))
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_attendant"

    r = _set_notify(world, tid, notify_mode="ATENDENTE", notify_attendant_id=ids["atendente"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["notify_mode"] == "ATENDENTE" and body["notify_attendant_id"] == ids["atendente"]
    assert body["notify_attendant_name"].startswith("Atendente")

    # Outro modo limpa o atendente designado.
    body = _set_notify(world, tid, notify_mode="NENHUM").json()
    assert body["notify_mode"] == "NENHUM" and body["notify_attendant_id"] is None

    # Só quem gerencia mesas configura; atendente e caixa não.
    for who in ("atendente", "caixa"):
        assert world[who].patch(f"/api/v1/tables/{tid}", json={"notify_mode": "TODOS"}).status_code == 403


def _staff_conn(est, user_id: str, role: str) -> Conn:
    return Conn(ws=None, kind="staff", establishment_id=est, user_id=uuid.UUID(user_id), role=role)  # type: ignore[arg-type]


def _deliver(est, ev_type: str, data: dict, policy: dict, conns: dict[str, Conn]) -> dict[str, str | None]:
    """Entrega um evento e devolve, por conexão, o tipo recebido (None = nada chegou)."""
    m = ConnectionManager()
    for c in conns.values():
        m.add(c)
    ev = {"id": 1, "type": ev_type, "establishment_id": str(est), "session_id": None,
          "audience": ["staff"], "data": data, "policy": policy}
    asyncio.run(m.deliver(ev))
    return {name: (c.queue.get_nowait()["type"] if not c.queue.empty() else None) for name, c in conns.items()}


@pytest.fixture
def setup(client, world):
    """Mesa 1: só o "atendente" · Mesa 2: nenhum atendente · Mesa 3: todos. Chamados nas mesas 1 e 2."""
    make_user(world["est"], "ATENDENTE", "outro", pin="4444")
    world["outro"] = Actor(client, "outro", "4444")
    ids = _users(world)
    (t1, c1), (t2, c2), (t3, _) = world["tables"]
    assert _set_notify(world, t1, notify_mode="ATENDENTE", notify_attendant_id=ids["atendente"]).status_code == 200
    assert _set_notify(world, t2, notify_mode="NENHUM").status_code == 200
    open_table(world["admin"], t1)
    open_table(world["admin"], t2)
    calls = {}
    for tid, code in ((t1, c1), (t2, c2)):
        r = Customer(client, code).post("/api/v1/public/service-requests", json={"type": "CHAMAR_ATENDENTE"})
        assert r.status_code == 201, r.text
        calls[tid] = r.json()["id"]
    return {"ids": ids, "t1": t1, "t2": t2, "t3": t3, "calls": calls}


def _numbers(actor) -> list[int]:
    return [t["number"] for t in actor.get("/api/v1/tables").json()]


def _call_tables(actor) -> set[str]:
    return {r["table_id"] for r in actor.get("/api/v1/service-requests").json()["items"]}


def test_attendant_sees_only_own_tables(world, setup):
    assert _numbers(world["atendente"]) == [1, 3]
    assert _numbers(world["outro"]) == [3]
    assert _numbers(world["caixa"]) == [1, 2, 3]
    assert _numbers(world["admin"]) == [1, 2, 3]

    assert _call_tables(world["atendente"]) == {setup["t1"]}
    assert _call_tables(world["outro"]) == set()
    assert _call_tables(world["caixa"]) == {setup["t1"], setup["t2"]}


def test_attendant_cannot_act_on_other_tables(world, setup):
    outro = world["outro"]
    # Resolver chamado, ver atendimento ou liberar mesa de outro atendente: responde como inexistente.
    assert outro.post(f"/api/v1/service-requests/{setup['calls'][setup['t1']]}/complete").status_code == 404
    sid = next(t for t in world["admin"].get("/api/v1/tables").json() if t["id"] == setup["t1"])["session"]["id"]
    assert outro.get(f"/api/v1/table-sessions/{sid}").status_code == 404
    assert world["admin"].post(f"/api/v1/tables/{setup['t1']}/close", json={}).status_code == 200
    assert outro.post(f"/api/v1/tables/{setup['t1']}/open", json={}).status_code == 404
    # O designado consegue.
    assert world["atendente"].post(f"/api/v1/tables/{setup['t1']}/open", json={}).status_code == 201
    # Ninguém da equipe de atendimento age na mesa "nenhum atendente"; caixa sim.
    call2 = setup["calls"][setup["t2"]]
    assert world["atendente"].post(f"/api/v1/service-requests/{call2}/complete").status_code == 404
    assert world["caixa"].post(f"/api/v1/service-requests/{call2}/complete").status_code == 200


def test_realtime_only_reaches_who_attends_the_table(world, setup):
    """Configuração da mesa → outbox → filtro por conexão."""
    est, ids = world["est"], setup["ids"]
    with pg() as c:
        payload = c.execute("SELECT payload FROM outbox_events WHERE type = 'request.updated' "
                            "AND payload->'data'->'request'->>'table_id' = %s ORDER BY id DESC LIMIT 1",
                            (setup["t1"],)).fetchone()[0]
    policy = payload["policy"]
    assert policy == {"mode": "ATENDENTE", "attendant_id": ids["atendente"]}

    conns = lambda: {  # noqa: E731
        "designado": _staff_conn(est, ids["atendente"], "ATENDENTE"),
        "outro": _staff_conn(est, ids["outro"], "ATENDENTE"),
        "caixa": _staff_conn(est, ids["caixa"], "CAIXA"),
        "admin": _staff_conn(est, ids["admin"], "ADMIN"),
    }
    got = _deliver(est, "request.updated", payload["data"], policy, conns())
    assert got == {"designado": "request.updated", "outro": None, "caixa": "request.updated", "admin": "request.updated"}

    # Mudança na mesa chega como "table.hidden" para quem não a atende (o painel a remove da tela).
    got = _deliver(est, "table.updated", {"table": {"id": setup["t1"]}}, policy, conns())
    assert got == {"designado": "table.updated", "outro": "table.hidden", "caixa": "table.updated", "admin": "table.updated"}

    got = _deliver(est, "request.updated", {}, {"mode": "NENHUM", "attendant_id": None}, conns())
    assert got == {"designado": None, "outro": None, "caixa": "request.updated", "admin": "request.updated"}


@pytest.mark.parametrize("change", [{"active": False}, {"role": "CAIXA"}])
def test_attendant_leaving_returns_tables_to_everyone(world, change):
    """Atendente desativado ou promovido: a mesa não pode sumir de todos os atendentes por acidente."""
    tid = world["tables"][0][0]
    ids = _users(world)
    _set_notify(world, tid, notify_mode="ATENDENTE", notify_attendant_id=ids["atendente"])

    assert world["admin"].patch(f"/api/v1/admin/users/{ids['atendente']}", json=change).status_code == 200

    t = next(x for x in world["admin"].get("/api/v1/tables").json() if x["id"] == tid)
    assert t["notify_mode"] == "TODOS" and t["notify_attendant_id"] is None
