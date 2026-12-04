# Informe de caching — Brasaland

Rama: `feature/caching-optimisation`

Este informe documenta qué se cacheó en el monorepo de Brasaland, dónde, por cuánto tiempo y por qué. También documenta lo que se consideró y se decidió **no** cachear. Todas las decisiones se tomaron después de medir.

---

## 1. Cómo se midió

**Middleware de timing.** Se agregó un middleware en `services/api/main.py` que registra en consola el método, la ruta, el código de estado y la duración de cada petición:

```
GET /inventory/products → 200 | 57.8ms
```

**Entorno.** API corriendo con `uvicorn` en un solo proceso, en GitHub Codespaces, en modo desarrollo. El inventario está en Supabase (PostgreSQL vía SQLModel) y los incidentes en TinyDB (`db.json`). Los tiempos del middleware miden solo el trabajo del servidor. Los tiempos que muestra el navegador incluyen además el viaje por el túnel de Codespaces (entre 150 y 390 ms adicionales).

**Carga realista de datos.** Con pocos registros todo respondía rápido y no se podía justificar ninguna caché. Por eso se crearon dos seeds de carga, en archivos nuevos y sin modificar los seeds existentes:

Seed | Qué carga | Antes | Después

`services/api/inventory/seed_load.py` | Insumos de un restaurante a la brasa (6 categorías, CO y US) con entradas y salidas repartidas en 12 meses y en los 14 locales. El stock nunca queda negativo. | 6 insumos, 8 movimientos | 206 insumos, ~35.000 movimientos (~20.000 entradas y ~15.000 salidas)

`scripts/seed_incidents_load.py` | Incidentes con descripciones realistas, repartidos en 14 sucursales, todas las categorías y orígenes, con estados variados (~70 % resueltos) y fechas de 24 meses. | 96 incidentes | 10.096 incidentes

Los dos seeds usan semilla fija (`random.seed(42)`), marcan sus registros con el prefijo `LOAD-` y no cargan nada si ya existen datos `LOAD-`.

---

## 2. Auditoría de endpoints del backend

Se relevaron los 32 endpoints de la API. Para cada candidato se evaluó **costo** (cuánto tarda), **frecuencia** (cuántas veces se llama) y **estabilidad** (cada cuánto cambian los datos).

Endpoint | Costo medido | Frecuencia | Estabilidad | ¿Depende del usuario? | Decisión

`GET /inventory/products` | 51–66 ms (tras el seed) y creciente | Alta: lo usan 3 pantallas | Cambia solo con movimientos de stock | No | **Cachear**

`GET /api/incidents/summary` | 99–206 ms (tras el seed) | Media: pantalla de resumen | Cambia solo al crear un incidente o cambiar su estado | No | **Cachear**

`GET /auth/me`, `GET /profiles/me` | No medido | Alta | — | **Sí** | No cachear (ver sección 6)

`GET /api/incidents` (lista) | 568–839 ms en el navegador, 146 kB | Media | Cambia seguido | No | No cachear (ver sección 6)

`GET /inventory/orders` | No medido | Baja | Cambia con cada movimiento | No | No cachear (ver sección 6)

`GET /suppliers` | No medido (15 proveedores) | Media | Baja | No | No cachear: con 15 registros el costo no lo justifica

`GET /api/incidents/results/export` | — | Baja | Estado en memoria | Sí | No cachear

`POST`, `PATCH`, `PUT`, `DELETE` | — | — | Escriben datos | — | Nunca se cachean; algunos invalidan

---

## 3. Decisiones en el backend

### Herramienta elegida: FastAPICache con `InMemoryBackend`

- Biblioteca `fastapi-cache2` 0.2.2, inicializada en el `lifespan` de `main.py` con `InMemoryBackend` y `prefix="brasaland-cache"`.
- Se usa el patrón **Cache-Aside con TTL**: si hay una copia vigente se devuelve (HIT); si no, se consulta la base, se guarda la respuesta y se devuelve (MISS).
- Se eligió `InMemoryBackend` porque hoy la API corre en un solo proceso. Redis sería necesario con varios workers (ver sección 5).
- **Se descartó `lru_cache`** porque no tiene TTL: el stock y el resumen cambian, y sin vencimiento una copia vieja viviría hasta reiniciar la API.

### Clave de caché personalizada (`services/api/cache_keys.py`)

```
def shared_key_builder(func, namespace="", *, request=None, response=None, args=(), kwargs=None):
    return f"{namespace}:{func.__name__}:{request.url.query}"
```

El constructor de claves por defecto hashea los argumentos del endpoint. En el inventario uno de esos argumentos es la `session` de la base de datos, que es un objeto distinto en cada petición. Con la clave por defecto, la caché nunca encontraría una coincidencia y siempre daría MISS. La clave personalizada usa el namespace, el nombre de la función y los parámetros de la URL, sin la `session`.

La clave **no incluye al usuario** porque las dos respuestas son idénticas para todos los usuarios (ver sección 7).

### Endpoint 1: `GET /inventory/products`

 | 

**Costo** | Hace 3 consultas a Supabase (insumos + `SUM` de entradas agrupado + `SUM` de salidas agrupado) y calcula el stock en Python en cada petición.

**Frecuencia** | Alta: lo usan la lista de insumos y los formularios de entrada y salida.

**TTL** | **30 segundos** (`@cache(expire=30, namespace="inventory")`).

**Invalidación** | `FastAPICache.clear("inventory")` en `POST /inventory/products`, `POST /inventory/orders/inbound` y `POST /inventory/orders/outbound`, después de que el `commit` salga bien. Si la salida se rechaza por falta de stock (400), no se invalida porque nada cambió.

Medición | Tiempo

Antes del seed (6 insumos) | 37.7–40.1 ms

Después del seed, sin caché | 51.4–65.6 ms

Con caché — MISS | 57.8 ms

Con caché — **HIT** | **1.8–3.8 ms**

Primera petición tras reiniciar la API (MISS + conexión en frío a Supabase) | 416.1 ms

PostgreSQL agrega 35.000 filas con eficiencia, por eso el costo subió solo un ~40 % con el seed. La caché se justifica sobre todo por la **frecuencia** y porque el costo **crece con el tiempo**: las entradas y salidas nunca se borran, así que cada mes hay más filas para sumar.

### Endpoint 2: `GET /api/incidents/summary`

 | 

**Costo** | TinyDB lee y procesa el archivo `db.json` completo en cada petición para calcular KPIs y desgloses por estado, categoría, origen y sucursal.

**Frecuencia** | Media: pantalla de resumen del gestor de incidencias.

**TTL** | **60 segundos** (`@cache(expire=60, namespace="incidents")`).

**Invalidación** | `FastAPICache.clear("incidents")` en `POST /api/incidents` y `PATCH /api/incidents/{id}/status`, después de guardar. Si hay error de validación, transición no permitida o incidente inexistente, no se invalida.

Medición | Tiempo

Antes del seed (96 incidentes) | 1.5–3.8 ms

Después del seed, sin caché (10.096 incidentes) | 99.0–206.1 ms

Con caché — MISS | 75.5–150.1 ms

Con caché — **HIT** | **0.8–0.9 ms**

Con 96 incidentes este endpoint **no** justificaba caché. Con un volumen realista (14 sucursales durante 2 años) pasó a ser el endpoint más caro de los dos.

### Invalidación desde endpoints `def`

Todos los endpoints involucrados están definidos con `def`, no con `async def`, porque la `session` de SQLModel es síncrona: pasarlos a `async def` bloquearía el event loop mientras se espera a la base. Como `FastAPICache.clear` es asíncrona y no se puede usar `await` dentro de un `def`, se llama con `anyio.from_thread.run(FastAPICache.clear, "inventory")`. Esto funciona porque FastAPI ejecuta los endpoints `def` en hilos de `anyio`.

### Verificación de la invalidación

- **Incidentes:** el resumen devolvía `total: 10096`. Después de `POST /api/incidents` (201), el siguiente `GET` dio `x-fastapi-cache: MISS` con `total: 10097`, y los contadores de estado, categoría, origen y sucursal subieron en 1.
- **Inventario:** la pechuga de pollo tenía 709,84 kg. Después de registrar una salida de 10 kg desde el backoffice, la lista mostró 699,84 kg.
- Un `POST` de incidente rechazado con 400 no borró la caché.

---

## 4. Decisiones en el frontend (backoffice)

El trabajo de frontend se hizo solo en el backoffice (`uis/backoffice`, Next.js). El sitio corporativo (`uis/website`) está hecho en HTML, sin React, así que `next/dynamic` y `useMemo` no aplican ahí.

### Lazy loading con `next/dynamic`

`next/dynamic` es la forma de Next.js de usar `React.lazy` + `Suspense`: separa el componente en un archivo JavaScript aparte que se descarga recién cuando se muestra.

Componente | Archivo | Por qué diferirlo | Evidencia (pestaña Network)

`SupplierForm` | `suppliers/page.tsx` | No se ve al abrir la página, solo después de tocar "Registrar proveedor". Ya se renderizaba con `{showForm && ...}`. Tiene un `loading` ("Cargando formulario…"). | Al tocar el botón se descarga un script nuevo de 4.0 kB.

`ConfirmDialog` | `suppliers/SupplierRow.tsx` | Solo aparece al tocar eliminar. **Hubo que agregar `{confirmOpen && ...}`**: antes el diálogo existía siempre oculto en cada fila, y así se habría descargado igual al cargar la página. | Al tocar eliminar se pide el script del diálogo (304 cuando el navegador ya lo tenía).

**Beneficio estimado:** chico, unos pocos kB (medidos en modo desarrollo, sin la compresión de producción). Ninguno de los dos componentes usa librerías pesadas. Se aplicó como buena práctica: si el formulario crece (por ejemplo, con un selector de mapas), la carga inicial de Proveedores no se ve afectada.

### `useMemo` en la lista de insumos

**Archivo:** `inventory/products/page.tsx`

La página no tenía ningún cálculo costoso en el cliente, porque los filtros los resolvía la API. Se agregó una funcionalidad útil para Brasaland, un **buscador por nombre o SKU y un selector de orden** (nombre A-Z, stock ascendente, stock descendente), y el filtrado y ordenado se memoiza:

```
const visibleIngredients = useMemo(() => {
  // filtra por nombre o SKU y ordena una copia ([...filtered]) para no mutar el estado
}, [ingredients, searchQuery, sortKey]);
```

- **Dependencias:** `ingredients` (datos de la API), `searchQuery` (texto buscado) y `sortKey` (orden elegido). Son las tres únicas cosas que cambian el resultado.
- **Por qué:** React vuelve a renderizar con cada tecla del buscador. Sin `useMemo`, cada render recorre y ordena los 206 insumos aunque el cambio no tenga que ver con la lista.
- **Verificación:** al escribir "pollo" la lista pasó de 206 a 5 insumos; al cambiar el orden entre ascendente y descendente, la lista se invirtió. Eso confirma que el array de dependencias es correcto.
- **Beneficio estimado:** con 206 insumos filtrar y ordenar toma menos de 1 ms, así que el ahorro hoy es chico. Crece con la cantidad de insumos y de renders.

### Revalidación con ETag (`cache: "no-cache"`)

Durante las pruebas se detectó que FastAPICache, además de cachear en el servidor, manda al navegador `cache-control: max-age=<TTL>` y un `etag`, y que Next.js los reenvía a través de sus `rewrites`. Esto se comprobó con `curl` contra el puerto 3000. Sin cambios, el navegador habría reutilizado su copia durante el `max-age` y mostrado **stock viejo después de un movimiento**, aunque la API ya hubiera invalidado su caché.

Solución: se agregó `cache: "no-cache"` al `fetch` de `listIngredients` y del resumen de incidentes. Con esta opción el navegador puede guardar la respuesta, pero **siempre consulta a la API antes de usarla** enviando el ETag (solicitud condicional). La API responde:

- **304 Not Modified (0.5 kB)** si los datos no cambiaron, o
- **200 con los datos nuevos (5.2 kB)** si cambiaron.

Así se combinan las dos capas: FastAPICache ahorra cálculo en el servidor y el ETag ahorra datos en la red. Se descartó `cache: "no-store"` porque envía `Cache-Control: no-cache` a la API y FastAPICache ignora su caché ante ese encabezado. Se comprobó: con "Disable cache" activado en las herramientas del navegador, todas las peticiones daban MISS.

---

## 5. Intercambios reconocidos (frescura vs. rendimiento)

### Stock de inventario: TTL de 30 segundos

El stock es el dato más delicado del proyecto: se usa para decidir si se puede registrar una salida. Por eso tiene el TTL más corto. La desactualización posible es acotada por tres mecanismos:

1. **Invalidación por evento:** cada entrada, salida o insumo nuevo borra la caché inmediatamente. El TTL es solo una red de seguridad para cambios que no pasen por la API.
2. **La validación no usa la caché:** `POST /inventory/orders/outbound` calcula el stock contra la base real antes de aprobar una salida. Una copia vieja nunca puede hacer que se apruebe una salida sin stock.
3. **El navegador revalida siempre** (`cache: "no-cache"`), así que no suma una segunda ventana de datos viejos.

**Riesgo aceptado:** la caché vive en la memoria de un solo proceso. Si la API se ejecutara con varios workers, una invalidación en un worker no limpiaría la caché de los demás, y estos podrían servir stock de hasta 30 segundos atrás. Hoy la API corre con un solo proceso, así que el riesgo no aplica. Si se escala, el cambio es reemplazar `InMemoryBackend` por `RedisBackend` en `FastAPICache.init()`, sin tocar los decoradores ni la invalidación.

### Resumen de incidentes: TTL de 60 segundos

El resumen sirve para ver tendencias (cuántos incidentes abiertos hay, qué sucursal tiene más), no para decisiones al segundo. Que un KPI muestre los datos de hasta un minuto atrás es aceptable, y a cambio una pantalla que tardaba 99–206 ms responde en menos de 1 ms. Además, crear un incidente o cambiar su estado invalida la caché en el momento.

### Ventaja que se conserva

Un cliente que necesite datos frescos de forma explícita puede pedirlos enviando `Cache-Control: no-cache`: FastAPICache respeta ese encabezado y consulta la base.

---

## 6. Qué no se cacheó y por qué

Endpoint o componente | Motivo

`GET /auth/me`, `GET /profiles/me` | Devuelven los datos del usuario autenticado. Con una clave compartida, un usuario podría recibir el perfil de otro: sería una fuga de datos, no una mejora de rendimiento. Para cachearlos habría que incluir el ID del usuario en la clave, y su costo actual no lo justifica.

`GET /api/incidents` (lista completa) | Devuelve los 10.096 incidentes de una vez (146 kB, entre 568 y 839 ms en el navegador). Cada combinación de filtros (estado, origen, sucursal) generaría una entrada distinta, y los estados cambian seguido. El problema real es el tamaño de la respuesta: la solución es **paginar**, no cachear.

`GET /inventory/orders` (historial) | Cambia con cada movimiento de stock, así que se invalidaría constantemente. Al igual que la lista de incidentes, con el volumen actual necesita paginación.

`GET /suppliers` | Son 15 proveedores en TinyDB: con tan pocos registros, la caché solo agregaría complejidad.

`lru_cache` como herramienta | Sin TTL; solo sirve para datos que casi nunca cambian, como la configuración.

Sitio corporativo (`uis/website`) | Es HTML sin React: `next/dynamic` y `useMemo` no aplican.

`talent-pipeline-tracker` | Fuera del alcance de este proyecto.

---

## 7. Seguridad

- No se cachea ningún endpoint que devuelva datos de sesión o del usuario autenticado.
- Las dos respuestas cacheadas son idénticas para todos los usuarios: stock por insumo y totales de incidentes, sin datos personales. Por eso la clave compartida es segura.
- Toda entrada en caché tiene TTL (`expire=30` y `expire=60`).
- Toda escritura que afecta una lectura cacheada invalida su namespace.

---

## 8. Limitaciones y pendientes

- **Mediciones en desarrollo:** los tiempos son de un Codespace en modo desarrollo. En producción los valores absolutos cambiarían, pero la relación HIT/MISS se mantiene.
- **Orden por stock sin unidad:** el orden por stock compara números sin considerar la unidad (kg, litros, unidades).
- **Escritura en TinyDB:** `POST /api/incidents` tardó 321.8 ms con 10.096 incidentes, porque TinyDB reescribe el archivo completo en cada guardado. No es un problema de caché, pero muestra el límite de TinyDB con volumen.
- **Next.js 16.4.3:** `next build` avisa de una vulnerabilidad conocida. La actualización queda fuera del alcance de esta rama.
- **Avisos preexistentes:** el modo desarrollo del backoffice muestra avisos de "instant navigation" en páginas que no se modificaron (relacionados con `cacheComponents: true`). No afectan el funcionamiento.

---

## 9. Cómo reproducir

```
# API (desde la raíz)
cd services/api && uv run uvicorn main:app --reload --port 8000

# Seeds de carga (otra terminal)
cd services/api && uv run python -m inventory.seed_load
cd ../.. && uv run --project services/api python scripts/seed_incidents_load.py

# Comprobar HIT/MISS (ejecutar dos veces)
curl -s -i http://localhost:8000/api/incidents/summary
```

En la respuesta, el encabezado `x-fastapi-cache` indica `MISS` (fue a la base) o `HIT` (respondió la caché), y `cache-control: max-age` muestra los segundos de vida que le quedan a la copia.
