-- Allow moderation decision anchors without altering existing anchor records.
BEGIN;
ALTER TABLE public.anclas_trazabilidad DROP CONSTRAINT IF EXISTS anclas_trazabilidad_tipo_recurso_check;
ALTER TABLE public.anclas_trazabilidad ADD CONSTRAINT anclas_trazabilidad_tipo_recurso_check
 CHECK (tipo_recurso IN ('resena', 'decision_ia', 'moderacion_resena'));
COMMIT;
