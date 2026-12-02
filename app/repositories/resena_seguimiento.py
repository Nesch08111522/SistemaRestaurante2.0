"""Review visibility, moderation audit and anchor metadata in PostgreSQL."""
from app.db.repository import shared_transaction


class ReviewTracking:
    @staticmethod
    def available():
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.resena_moderacion_estado') IS NOT NULL AS available")
            return bool(cur.fetchone()['available'])

    @staticmethod
    def list_admin(review_id=None):
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute("""SELECT r.id_resena,r.id_restaurante,r.id_usuario,r.calificacion,r.comentario,r.creado_en,r.actualizado_en,
                n.nombre AS restaurante,COALESCE(s.estado,'publicada') AS visibilidad,s.motivo,s.detalle,
                a.estado AS ancla_estado,a.hash_canonico,a.hash_transaccion,a.creado_en AS ancla_fecha,
                EXISTS(SELECT 1 FROM public.pedidos_mercado p JOIN public.web_pedidos_control w ON w.id_pedido=p.id_pedido
                    WHERE p.id_usuario=r.id_usuario AND p.id_restaurante=r.id_restaurante AND p.estado='delivered' AND p.creado_en<=r.creado_en) AS pedido_registrado,
                (SELECT COUNT(*) FROM public.resena_moderacion_eventos e WHERE e.id_resena=r.id_resena AND e.accion IN ('reportar','apelar')) AS reportes
                FROM public.resenas r JOIN public.restaurantes n USING(id_restaurante)
                LEFT JOIN public.resena_moderacion_estado s USING(id_resena)
                LEFT JOIN LATERAL (SELECT estado,hash_canonico,hash_transaccion,creado_en FROM public.anclas_trazabilidad
                  WHERE tipo_recurso='resena' AND id_recurso=r.id_resena ORDER BY id_ancla DESC LIMIT 1) a ON true
                WHERE (%s::bigint IS NULL OR r.id_resena=%s)
                ORDER BY r.actualizado_en DESC NULLS LAST,r.id_resena DESC LIMIT 200""", (review_id,review_id))
            return list(cur.fetchall())

    @staticmethod
    def detail(review_id):
        rows = ReviewTracking.list_admin(review_id)
        return next((row for row in rows if row['id_resena'] == review_id), None)

    @staticmethod
    def history(review_id):
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute("""SELECT e.id_evento,e.id_resena,e.id_actor,e.accion,e.motivo,e.detalle,e.creado_en,
                a.estado AS ancla_estado,a.hash_canonico AS ancla_hash,a.hash_transaccion AS ancla_transaccion
                FROM public.resena_moderacion_eventos e LEFT JOIN LATERAL (
                    SELECT estado,hash_canonico,hash_transaccion FROM public.anclas_trazabilidad
                    WHERE tipo_recurso='moderacion_resena' AND id_recurso=e.id_evento ORDER BY id_ancla DESC LIMIT 1
                ) a ON true WHERE e.id_resena=%s ORDER BY e.id_evento DESC""", (review_id,))
            return list(cur.fetchall())

    @staticmethod
    def anchors(review_id):
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute("SELECT id_ancla,hash_canonico,hash_previo,hash_transaccion,estado,creado_en,actualizado_en FROM public.anclas_trazabilidad WHERE tipo_recurso='resena' AND id_recurso=%s ORDER BY id_ancla DESC", (review_id,))
            return list(cur.fetchall())

    @staticmethod
    def versions(review_id):
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute('SELECT calificacion,comentario,hash_canonico,fecha_version,guardada_en FROM public.resena_versiones WHERE id_resena=%s ORDER BY id_version DESC', (review_id,))
            return list(cur.fetchall())

    @staticmethod
    def own_states(user_id):
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute("SELECT s.id_resena,s.estado,s.motivo,s.detalle FROM public.resena_moderacion_estado s JOIN public.resenas r USING(id_resena) WHERE r.id_usuario=%s", (user_id,))
            return {row['id_resena']: row for row in cur.fetchall()}

    @staticmethod
    def action(review_id, actor_id, action, reason, detail, *, author_only=False):
        with shared_transaction() as conn, conn.cursor() as cur:
            cur.execute('SELECT id_usuario FROM public.resenas WHERE id_resena=%s FOR UPDATE', (review_id,))
            review = cur.fetchone()
            if not review or (author_only and review['id_usuario'] != actor_id):
                return False
            cur.execute("SELECT estado FROM public.resena_moderacion_estado WHERE id_resena=%s", (review_id,))
            row = cur.fetchone()
            state = row['estado'] if row else 'publicada'
            if (action == 'ocultar' and state != 'publicada') or (action in ('restaurar','apelar') and state != 'oculta'):
                raise ValueError('El estado cambió o la reseña no está oculta. Actualiza la página.')
            if action == 'restaurar':
                cur.execute("""SELECT id_actor FROM public.resena_moderacion_eventos
                    WHERE id_resena=%s AND accion='ocultar' ORDER BY id_evento DESC LIMIT 1""", (review_id,))
                last_hide = cur.fetchone()
                cur.execute("""SELECT 1 FROM public.resena_moderacion_eventos WHERE id_resena=%s AND accion='apelar'
                    AND id_evento > COALESCE((SELECT MAX(id_evento) FROM public.resena_moderacion_eventos WHERE id_resena=%s AND accion='ocultar'),0) LIMIT 1""", (review_id,review_id))
                if cur.fetchone() and last_hide and last_hide['id_actor'] == actor_id:
                    raise ValueError('Una apelación debe ser revisada por un administrador distinto del que ocultó la reseña.')
            if action in ('ocultar', 'restaurar'):
                new_state = 'oculta' if action == 'ocultar' else 'publicada'
                cur.execute("""INSERT INTO public.resena_moderacion_estado(id_resena,estado,motivo,detalle)
                    VALUES(%s,%s,%s,%s) ON CONFLICT(id_resena) DO UPDATE SET estado=EXCLUDED.estado,
                    motivo=EXCLUDED.motivo,detalle=EXCLUDED.detalle,actualizado_en=now()""", (review_id,new_state,reason,detail))
            cur.execute("INSERT INTO public.resena_moderacion_eventos(id_resena,id_actor,accion,motivo,detalle) VALUES(%s,%s,%s,%s,%s) RETURNING *", (review_id,actor_id,action,reason,detail))
            event = cur.fetchone()
            if action in ('ocultar', 'restaurar'):
                # The decision, its visibility change and pending anchor share
                # the same transaction: failures roll the whole decision back.
                from app.services.traceability import enqueue_moderation
                enqueue_moderation(event)
            return True
