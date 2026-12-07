# AURA EPI · Contrato de intercambio semanal v1

Registro público inicialmente vacío. No contiene datos de vigilancia reales. MOTHER consulta `feeds/registry.json` al abrirse, al recuperar el foco y al solicitar actualización. No es un servicio en segundo plano.

## Paquetes de serie

Una sola definición de caso incidente y un territorio por paquete; conteos nuevos semanales (no acumulados). El piloto acepta exclusivamente el indicador `incident_cases` y el sistema de semanas epidemiológicas de México `MX_SE`. Años 1980–2026; SE 1–53. No se verifica todavía el calendario oficial de cada año; una SE ausente no es cero. Las detecciones, consultas, egresos y defunciones requieren contratos separados; no se pueden etiquetar como casos incidentes por conveniencia.

Campos obligatorios, sin otros campos:
- schema: aura.epi.weekly.v1
- series_id: identificador estable y único (ASCII, hasta 80 caracteres)
- source_system: sistema de origen, p. ej. CAHOS o AERIS
- indicator_id, indicator_label: código y nombre del indicador
- territory_id, territory_label: código y nombre de territorio
- definition: definición del caso y alcance de la serie (sin información personal)
- measure: incident_cases
- week_system: MX_SE
- revision: entero positivo creciente
- updated_at: fecha UTC ISO 8601, segundos completos (YYYY-MM-DDTHH:mm:ssZ)
- data_class: observed_aggregate o synthetic
- quality: provisional o reviewed (declarado por quien aporta el paquete, no validado clínicamente por MOTHER)
- publication: local_aggregate o public_aggregate
- records: arreglo de 1–3000 objetos {year, week, cases}, todos enteros, sin duplicados; casos de 0 a 100000000.

Las revisiones son instantáneas completas, no incrementos; una corrección reemplaza la serie y se registra el número de semanas añadidas, modificadas o retiradas. Una revisión anterior o la misma revisión con contenido distinto se rechaza durante la sesión. Si cambia la definición, fuente, indicador, territorio, medida, calendario o clase de datos, use un identificador nuevo. Los cambios de etiqueta no alteran identidad. No incluir datos nominales, identificadores, folios o metadatos personales. No publicar agregados con riesgo de reidentificación: la validación de estructura no acredita anonimización ni autorización.

## Registro público

```json
{"schema":"aura.epi.registry.v1","revision":1,"updated_at":"2026-12-06T00:00:00Z","packages":[]}
```

Hasta 30 series y 3 MB. Solo paquetes con data_class=observed_aggregate, quality=reviewed y publication=public_aggregate. Estos valores son declaraciones, no prueba de aprobación. La publicación requiere revisión institucional y autorización previa, incluso para datos agregados. El registro tiene versión creciente y cada serie su revisión propia. Se valida la totalidad antes de aceptar una actualización; una serie retirada deja de estar disponible como activa. No hay escrituras automáticas en GitHub ni Supabase desde MOTHER.

## Privacidad y alcance

Los paquetes locales se procesan en memoria del navegador y se pierden al cerrar o recargar; se pueden exportar con el análisis activo. No hay almacenamiento permanente ni sincronización de fuentes externas. La historia de versiones del registro público se conserva en GitHub; las comprobaciones de regresión de revisión se realizan dentro de la sesión. La bitácora temporal no sustituye una auditoría institucional. Un error de lectura conserva la última versión aceptada con aviso de desactualización; nunca convierte desconocidos en cero.

ORACLE usa años anteriores al año objetivo; la comparación descriptiva contra P90 no es alerta de brote. Los casos no equivalen a demanda de traslados. Toda conversión de demanda, capacidad y tiempos del piloto es una hipótesis de planeación, no decisión clínica ni autorización operativa.
