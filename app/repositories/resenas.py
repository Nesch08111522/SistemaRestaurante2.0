# app/repositories/resenas.py
"""
Repositorio de public.resenas.
Columnas del .sql:
  id_resena, id_restaurante, id_usuario, calificacion,
  comentario, creado_en, actualizado_en
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.repository import PostgresRepository, shared_transaction


class ResenasRepository(PostgresRepository):
    table = "public.resenas"
    columns = frozenset({
        "id_resena", "id_restaurante", "id_usuario", "calificacion",
        "comentario", "creado_en", "actualizado_en",
    })

    @classmethod
    def get_by_id(cls, item_id: int) -> dict[str, Any] | None:
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT * FROM {cls.table} WHERE id_resena=%s",
                (int(item_id),),
            )
            return cur.fetchone()

    @classmethod
    def list_by_restaurante(
        cls, id_restaurante: int, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        from app.repositories.resena_seguimiento import ReviewTracking
        enabled = ReviewTracking.available()
        visibility = "AND NOT EXISTS (SELECT 1 FROM public.resena_moderacion_estado s WHERE s.id_resena=resenas.id_resena AND s.estado='oculta') " if enabled else ""
        verified = ", EXISTS(SELECT 1 FROM public.pedidos_mercado p JOIN public.web_pedidos_control w ON w.id_pedido=p.id_pedido WHERE p.id_usuario=resenas.id_usuario AND p.id_restaurante=resenas.id_restaurante AND p.estado='delivered' AND p.creado_en<=resenas.creado_en) AS pedido_registrado" if enabled else ""
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT resenas.* {verified} FROM {cls.table} WHERE id_restaurante=%s {visibility}"
                f"ORDER BY creado_en DESC NULLS LAST, id_resena DESC LIMIT %s",
                (int(id_restaurante), int(limit)),
            )
            return list(cur.fetchall())

    @classmethod
    def list_by_usuario(
        cls, id_usuario: int, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT * FROM {cls.table} WHERE id_usuario=%s "
                f"ORDER BY creado_en DESC NULLS LAST LIMIT %s",
                (int(id_usuario), int(limit)),
            )
            return list(cur.fetchall())

    @classmethod
    def exists_for(
        cls, id_usuario: int, id_restaurante: int
    ) -> bool:
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT 1 FROM {cls.table} "
                f"WHERE id_usuario=%s AND id_restaurante=%s LIMIT 1",
                (int(id_usuario), int(id_restaurante)),
            )
            return cur.fetchone() is not None

    @classmethod
    def get_for_user_restaurant(
        cls, id_usuario: int, id_restaurante: int, *, lock: bool = False
    ) -> dict[str, Any] | None:
        suffix = " FOR UPDATE" if lock else ""
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT * FROM {cls.table} WHERE id_usuario=%s "
                f"AND id_restaurante=%s ORDER BY id_resena DESC LIMIT 1{suffix}",
                (int(id_usuario), int(id_restaurante)),
            )
            return cur.fetchone()

    @classmethod
    def insert(
        cls,
        *,
        id_restaurante: int,
        id_usuario: int,
        calificacion: int,
        comentario: str | None = None,
    ) -> dict[str, Any]:
        if not 1 <= int(calificacion) <= 5:
            raise ValueError("Calificación debe estar entre 1 y 5.")
        now = datetime.now(timezone.utc)
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"INSERT INTO {cls.table} "
                "(id_restaurante, id_usuario, calificacion, comentario, "
                " creado_en, actualizado_en) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
                (
                    int(id_restaurante), int(id_usuario), int(calificacion),
                    comentario, now, now,
                ),
            )
            return cur.fetchone()

    @classmethod
    def update_fields(cls, id_resena: int, values: dict[str, Any]) -> dict[str, Any] | None:
        allowed = cls.columns - {"id_resena", "id_restaurante", "id_usuario", "creado_en"}
        payload = {k: v for k, v in values.items() if k in allowed}
        if not payload:
            return cls.get_by_id(id_resena)
        if "calificacion" in payload and not 1 <= int(payload["calificacion"]) <= 5:
            raise ValueError("Calificación debe estar entre 1 y 5.")
        payload["actualizado_en"] = datetime.now(timezone.utc)
        names = list(payload)
        assignments = ",".join(f"{name}=%s" for name in names)
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"UPDATE {cls.table} SET {assignments} "
                f"WHERE id_resena=%s RETURNING *",
                tuple(payload[name] for name in names) + (int(id_resena),),
            )
            return cur.fetchone()

    @classmethod
    def average_for_restaurante(cls, id_restaurante: int) -> dict[str, Any]:
        from app.repositories.resena_seguimiento import ReviewTracking
        visibility = "AND NOT EXISTS (SELECT 1 FROM public.resena_moderacion_estado s WHERE s.id_resena=resenas.id_resena AND s.estado='oculta') " if ReviewTracking.available() else ""
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT COUNT(*) AS total, "
                f"COALESCE(AVG(calificacion),0) AS promedio "
                f"FROM {cls.table} WHERE id_restaurante=%s {visibility}",
                (int(id_restaurante),),
            )
            row = cur.fetchone()
            return {
                "total_resenas": int(row["total"]) if row else 0,
                "promedio_calificacion": float(row["promedio"]) if row else 0.0,
            }
