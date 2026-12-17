# PegaFinder MVP Plan (Local + Telegram)

## 1) Objetivo

Construir un sistema local (corriendo en tu PC) que:

1. Busque ofertas laborales en Santiago y Concepcion.
2. Las clasifique por ajuste real a tu perfil.
3. Adapte CV/carta sin mentir.
4. Prepare y gestione postulaciones por correo.
5. Notifique y permita aprobacion por Telegram.

Enfoque: **low-cost, profesional, auditable y escalable**.

## 2) Alcance del MVP (7 dias)

- Ingesta de ofertas desde fuentes definidas y permitidas.
- Ejecucion principal en 2 corridas al dia.
- Normalizacion de datos y deduplicacion.
- Scoring de ajuste (fit score) configurable.
- Generacion de CV/correo por vacante con reglas de honestidad.
- Digest por Telegram con maximo 20 ofertas por corrida.
- Solo enviar ofertas con score >= score_minimo; no rellenar cupo con ofertas de bajo score.
- Si solo 1 oferta supera el score minimo, se envia solo 1.
- Flujo de aprobacion por Telegram antes del envio (accion Apply/Discard).
- Tracking de estados (detected, reviewed, applied, interview, rejected, offer).
- Tolerancia a cierres inesperados y recuperacion al reiniciar.

## 3) Arquitectura propuesta

### 3.1 Componentes

- `collector`: obtiene ofertas de cada fuente.
- `normalizer`: estandariza campos.
- `deduplicator`: evita repetidos con hash.
- `ranker`: calcula puntaje de ajuste y razones.
- `tailor`: adapta CV y cover letter sin inventar experiencia.
- `outreach`: crea borrador de correo o envio con limites.
- `telegram_bot`: comandos, alertas, aprobaciones.
- `tracker`: guarda eventos y metricas.

### 3.2 Stack tecnico

- Python 3.11
- FastAPI
- APScheduler
- SQLite (MVP local)
- python-telegram-bot (long polling)
- httpx + BeautifulSoup + feedparser
- IA Router (multi proveedor con fallback)

## 4) Fuentes laborales (MVP)

Prioridad por seguridad legal y estabilidad:

1. **Alertas por email** (LinkedIn Jobs, Get on Board, Laborum, Computrabajo, Trabajando).
   - Metodo: parsear correo entrante con filtros/labels.
   - Ventaja: bajo riesgo de bloqueo y menos scraping.

2. **Feeds/RSS o endpoints publicos** (donde existan y sean permitidos).
   - Metodo: consumo periodico por HTTP con rate limits.

3. **Paginas de empleo con acceso publico permitido**.
   - Metodo: fetch HTML + parser robusto por selector.
   - Regla: respetar robots/TOS y limites de frecuencia.

4. **Career pages de empresas objetivo**.
   - Metodo: conectores dedicados por empresa.

> Nota: evitar automatizacion agresiva en plataformas que la prohiben.

## 5) Como buscara ofertas la IA

La IA **no navega libremente** ni ejecuta acciones fuera de reglas. Se usa como asistente de clasificacion y redaccion.

### 5.1 Pipeline de busqueda

1. Scheduler dispara colectores en 2 corridas al dia (ej. 08:30 y 18:00 hora Chile).
2. Cada colector obtiene ofertas segun filtros:
   - ciudades: Santiago, Concepcion
   - palabras clave por rol objetivo
   - modalidad (remoto/hibrido/presencial)
   - rango salarial (si disponible)
3. Normalizador transforma todo a un esquema comun.
4. Deduplicador descarta repetidos por URL/hash semantico.
5. Ranker calcula score y explicaciones.
6. Telegram envia digest por corrida con maximo 20 ofertas sobre umbral.
7. El sistema no completa el cupo con ofertas bajo umbral.

### 5.2 Rol de la IA dentro del pipeline

- Extraer skills y requisitos desde la descripcion.
- Comparar con `master_profile` (fuente de verdad de tu experiencia).
- Sugerir ajustes de CV/correo con evidencia.
- Generar resumen ejecutivo de cada oferta.

### 5.3 Reglas de seguridad de contenido

- No inventar experiencia, tecnologias, logros o estudios.
- No afirmar seniority no respaldado.
- Si falta evidencia, usar redaccion honesta (interes/aprendizaje).
- Guardar trazabilidad: cambio propuesto + razon + evidencia.

## 6) Plan de implementacion (7 dias)

### Dia 1
- Estructura repo, configuracion, `.env.example`, logging, CI basica y recovery state.

### Dia 2
- Colectores iniciales (email + 1 fuente publica), normalizacion y deduplicacion.

### Dia 3
- Scoring v1 configurable y endpoint de top ofertas.

### Dia 4
- Modulo de tailoring con reglas de honestidad y trazabilidad.

### Dia 5
- Bot Telegram (`/top`, `/review`, `/approve`, `/discard`, `/status`) + accion rapida Apply/Discard.

### Dia 6
- Gmail (modo borrador + envio limitado) y tracking de aplicaciones.

### Dia 7
- Hardening (retries, rate limit, alertas, idempotencia), dashboard sutil de salud y docs de portfolio.

## 7) Costos estimados

- Infra local: USD 0
- IA: USD 0-20 (free tiers + fallback pago)
- Correo: USD 0 con Gmail personal
- Total MVP: USD 0-20/mes

## 8) Definition of Done (MVP)

- Corre localmente al iniciar Windows.
- Procesa ofertas de Santiago/Concepcion de forma periodica.
- Muestra ranking y razones por Telegram.
- Genera CV/correo adaptado sin mentir.
- Requiere aprobacion humana antes de enviar.
- Guarda historial y metricas para iterar mejoras.
- Puede reiniciar sin duplicar envios ni perder estado.

## 9) Comandos de prueba utiles

- Probar lectura de correos y scoring:
  - `pegafinder fetch-linkedin --project-root . --max-emails 30 --show-reviewed-limit 10`
- Probar criterios con casos simulados (sin Gmail):
  - `pegafinder test-scoring --project-root .`
- Probar mensaje de Telegram sin enviar:
  - `pegafinder send-digest --project-root . --max-emails 30 --dry-run`
- Probar envio de Telegram con datos fake (sin Gmail):
  - `pegafinder send-digest-test --project-root . --dry-run --total-messages 3`
- Escuchar clicks de botones de Telegram y guardarlos localmente:
  - `pegafinder listen-buttons --project-root . --duration-seconds 120`
- Procesar clicks y generar borradores de correo:
  - `pegafinder process-decisions --project-root .`

## 10) Dashboard local

- Abrir dashboard grafico:
  - `pegafinder dashboard --project-root .`
- El dashboard incluye:
  - estado general (digest, decisiones, borradores)
  - ejecucion de modulos de prueba desde `config/dashboard_modules.yaml`
  - escucha de botones con modo continuo seguro por ciclos
  - consola en vivo para debug
