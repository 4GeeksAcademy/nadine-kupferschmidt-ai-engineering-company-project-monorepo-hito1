# Plan de Telemetría — Brasaland

> Documento de diseño. **No incluye código.** Define qué eventos va a emitir el sistema de inventario y el resto del backoffice de Brasaland, con qué estructura y cómo se entregan. Debe alcanzar para que otra persona del equipo instrumente los eventos sin hacer preguntas.
>
> Archivo complementario: [`event-schemas.json`](./event-schemas.json) (JSON Schema draft-07). Ambos archivos se mantienen sincronizados: mismos `event_type`, mismas propiedades y mismos campos obligatorios.

**Resumen:** 24 eventos (6 obligatorios del BRIEFING + 18 oportunidades identificadas) en 7 categorías. 6 se entregan como stream y 18 como batch.

---

## 1. Resumen ejecutivo

El sistema de inventario de Brasaland (API FastAPI + Supabase + backoffice Next.js) ya está en producción en los 14 locales, y cumple la regla de que el stock solo cambia a través de órdenes de entrada (`IngredientEntry`) y de salida (`IngredientExit`). Pero hoy el sistema **no deja ningún rastro analizable**: el único registro es una línea de texto por petición (`timing_middleware`), sin usuario ni identificador de petición.

Por eso hoy no podemos responder preguntas como:

- ¿Cuántas órdenes de salida se registran por día y por local?
- ¿Qué productos acumulan más errores de validación?
- ¿Hay usuarios intentando modificar el stock directamente?
- ¿Cuándo y dónde se queda un local sin un ingrediente clave?
- ¿Cuándo sube de forma anómala el precio de la carne?
- ¿Cuántos intentos de login fallidos hay por día? ¿Qué secciones del backoffice se usan? ¿Qué formularios se abandonan?

Este plan define un catálogo de eventos que responde esas preguntas. Cada evento existe porque alimenta una decisión concreta (regla de oro). Las 6 métricas obligatorias del BRIEFING son el piso; a su alrededor se suman oportunidades de autenticación, rendimiento, errores, navegación, proveedores e incidencias.

Estos eventos son la base de los próximos proyectos (captura, almacenamiento y reporte), y más adelante del dashboard operativo de Felipe y del reporte ejecutivo semanal de Mariana. Por eso todos los eventos de inventario llevan `location_id`, `country` y `timestamp`: así se pueden agregar por local, por país y por semana.

---

## 2. Métricas obligatorias (BRIEFING)

Los nombres de evento y de propiedades son **exactamente** los del BRIEFING.

| `event_type` | Se dispara cuando… | Fuente de datos | Punto del sistema | Entrega |
|---|---|---|---|---|
| `inbound_order_created` | Un local registra la llegada de mercancía de un proveedor | `IngredientEntry` + `Ingredient` | `POST /inventory/orders/inbound` | batch |
| `outbound_order_created` | Un local registra consumo de ingredientes para preparar platos | `IngredientExit` (`reason = consumption`) + `Ingredient` | `POST /inventory/orders/outbound` | batch |
| `stock_waste_registered` | Un local registra merma (vencido, error de cocina, pérdida o robo) | `IngredientExit` (`reason = waste`) + `Ingredient` | `POST /inventory/orders/outbound` | batch |
| `stock_threshold_triggered` | El stock de un producto en un local cae por debajo del mínimo | Stock calculado (entradas − salidas) por local | `create_outbound_order` | stream |
| `direct_stock_edit_rejected` | Alguien intenta modificar el stock fuera de una orden y se rechaza | Petición HTTP rechazada (405 / 422) | Middleware de `main.py` + `IngredientCreate` | batch |
| `ingredient_price_variance_detected` | El costo unitario de una entrada varía más de 10% respecto del histórico | `IngredientEntry.unit_cost` (campo nuevo) | `create_inbound_order` | stream |

Campos mínimos del BRIEFING en `properties` de los eventos de inventario: `location_id`, `country`, `product_id`, `product_category`, `quantity`, `unit`, `currency`, y `reason` en `outbound_order_created` y `stock_waste_registered`. Están en las seis métricas, salvo en `direct_stock_edit_rejected`, donde el intento rechazado no tiene cantidad ni orden (ver su detalle en la sección 8).

---

## 3. Mapa del flujo de inventario

Recorrido de un operador autenticado, desde que entra al backoffice hasta que completa una orden. Cada **P** es un punto de instrumentación.

```
[/login] ──P1──► [/inventory/products] ──P2──► [/inventory/orders/inbound | outbound]
                                                     │
                                       P3 (abandona) │ P4 (aviso de stock)
                                                     ▼
                                     POST /inventory/orders/{inbound|outbound}
                                                     │
                         ┌───────────────────────────┼──────────────────────────┐
                         ▼                           ▼                          ▼
                  P5 rechazo (400/404/422)   P6 orden guardada         P8 intento de editar
                                                     │                    stock directo
                                       ┌─────────────┴─────────────┐
                                       ▼                           ▼
                             P7a ¿cruzó el mínimo?        P7b ¿precio anómalo?
```

| Punto | Momento | Evento(s) |
|---|---|---|
| P1 | Login | `login_succeeded`, `login_failed` |
| P2 | Entra a la sección de inventario | `section_viewed` |
| P3 | Sale del formulario sin enviarlo | `order_form_abandoned` |
| P4 | El formulario de salida avisa que no hay tanto stock | `outbound_overstock_warning_shown` |
| P5 | La API rechaza la orden (validación fallida) | `order_validation_failed` |
| P6 | La orden se guarda | `inbound_order_created`, `outbound_order_created` o `stock_waste_registered` |
| P7a | Después de una salida, el stock del local cruza el mínimo | `stock_threshold_triggered` |
| P7b | Después de una entrada, el costo unitario se desvía más de 10% | `ingredient_price_variance_detected` |
| P8 | Intento de editar el stock sin una orden (rechazado) | `direct_stock_edit_rejected` |

Fuera del flujo de inventario, el resto del backoffice también se instrumenta: autenticación (sesión vencida, reset de contraseña, accesos denegados), rendimiento de API y páginas, errores, navegación, proveedores e incidencias.

---

## 4. Catálogo completo

**Obligatorio** = viene del BRIEFING (piso). **Identificado** = oportunidad propuesta por el equipo (exploración).

| # | `event_type` | Clase | Categoría | Lo emite | Entrega |
|---|---|---|---|---|---|
| 1 | `inbound_order_created` | obligatorio | Negocio / Inventario | backend | batch |
| 2 | `outbound_order_created` | obligatorio | Negocio / Inventario | backend | batch |
| 3 | `stock_waste_registered` | obligatorio | Negocio / Inventario | backend | batch |
| 4 | `stock_threshold_triggered` | obligatorio | Negocio / Inventario | backend | stream |
| 5 | `direct_stock_edit_rejected` | obligatorio | Negocio / Inventario | backend | batch |
| 6 | `ingredient_price_variance_detected` | obligatorio | Negocio / Inventario | backend | stream |
| 7 | `order_validation_failed` | identificado | Negocio / Inventario | backend | batch |
| 8 | `product_created` | identificado | Negocio / Inventario | backend | batch |
| 9 | `product_validation_failed` | identificado | Negocio / Inventario | backend | batch |
| 10 | `order_form_abandoned` | identificado | Navegación / Inventario | frontend | batch |
| 11 | `outbound_overstock_warning_shown` | identificado | Negocio / Inventario | frontend | batch |
| 12 | `login_succeeded` | identificado | Autenticación | backend | batch |
| 13 | `login_failed` | identificado | Autenticación | backend | stream |
| 14 | `session_expired` | identificado | Autenticación | frontend | batch |
| 15 | `password_reset_requested` | identificado | Autenticación | backend | batch |
| 16 | `password_reset_failed` | identificado | Autenticación | backend | batch |
| 17 | `access_denied` | identificado | Autenticación | backend | stream |
| 18 | `api_latency_recorded` | identificado | Rendimiento | backend | batch |
| 19 | `page_load_recorded` | identificado | Rendimiento | frontend | batch |
| 20 | `api_error_raised` | identificado | Errores | backend | stream |
| 21 | `frontend_error_caught` | identificado | Errores | frontend | stream |
| 22 | `section_viewed` | identificado | Navegación | frontend | batch |
| 23 | `supplier_rate_updated` | identificado | Proveedores | backend | batch |
| 24 | `incident_created` | identificado | Incidencias | backend | batch |

Categorías cubiertas: Negocio / Inventario, Autenticación, Rendimiento, Errores, Navegación, Proveedores, Incidencias.

---

## 5. Event Envelope

Todos los eventos usan el mismo sobre con **exactamente** estos 8 campos. No se agregan otros campos en el nivel superior.

| Campo | Tipo | Obligatorio | Cómo se obtiene |
|---|---|---|---|
| `eventId` | string (UUID v4) | sí | Se genera al crear el evento. Sirve para descartar duplicados si un evento se envía dos veces. |
| `timestamp` | string (ISO 8601, UTC) | sí | Momento en que ocurrió el hecho, con `Z` al final. Ej.: `2026-12-14T20:15:03.120Z`. La conversión a hora local se hace en el reporte, no acá. |
| `sessionId` | string | sí | El frontend genera un UUID al abrir el backoffice, lo guarda en `sessionStorage` y lo manda en el header `X-Session-Id`. La API lo copia en sus eventos. Si la petición no viene de un navegador, vale `server`. |
| `userId` | string | sí | `user_uuid` del operador autenticado (el mismo que se guarda en las órdenes). Si no hay usuario autenticado (login fallido, reset de contraseña), vale `anonymous`. **Nunca** el email ni el nombre. |
| `event_type` | string | sí | Formato `entidad_acción` en snake_case e inglés (ej. `stock_threshold_triggered`). |
| `schemaVersion` | string (semver) | sí | `1.0.0` para todos los eventos de este plan (ver sección 13). |
| `requestId` | string (UUID) | sí | El frontend genera uno por petición y lo manda en el header `X-Request-Id`. Si llega vacío, la API lo genera. La API lo incluye en sus logs (`api.timing` y errores) para unir frontend, API y logs. Los eventos solo de frontend (`section_viewed`, `page_load_recorded`, etc.) generan su propio UUID. |
| `properties` | object | sí | Datos propios del evento. **Solo** se aceptan las claves del allowlist de cada evento (sección 8). |

**Reglas del allowlist:**

1. Cada evento tiene una lista cerrada de claves en `properties`. En el esquema JSON esto es `"additionalProperties": false`.
2. Una clave nueva requiere actualizar este documento, `event-schemas.json` y `schemaVersion`.
3. Datos del envelope (`userId`, `sessionId`, etc.) **no** se repiten dentro de `properties`.
4. Claves prohibidas en cualquier evento: `password`, `token`, `access_token`, `email`, `name`, `full_name`, `phone`, `ip`, `user_agent`, `message`, `stack`, `body`.

**Ejemplo completo (`stock_waste_registered`):**

```json
{
  "eventId": "6f1c2b8e-3a4d-4e5f-9a1b-2c3d4e5f6a7b",
  "timestamp": "2026-12-14T20:15:03.120Z",
  "sessionId": "0b7d9e2a-1c3f-4a5b-8d6e-7f8091a2b3c4",
  "userId": "c2a4e6f8-0b1d-4c3e-9f5a-6b7c8d9e0f1a",
  "event_type": "stock_waste_registered",
  "schemaVersion": "1.0.0",
  "requestId": "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
  "properties": {
    "location_id": 3,
    "country": "CO",
    "product_id": 12,
    "product_category": "meat",
    "quantity": 2.5,
    "unit": "kg",
    "currency": "COP",
    "order_id": 481,
    "reason": "expired"
  }
}
```

---

## 6. Equivalencias entre el código y la telemetría

La telemetría usa los nombres del BRIEFING. Esta tabla dice de dónde sale cada uno en el código actual.

| Telemetría | Código actual | Notas |
|---|---|---|
| `product_id` | `Ingredient.id` / `ingredient_id` | Mismo valor, distinto nombre. |
| `product_category` | `Ingredient.category` | Valores del inventario: `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning`. **No** usar la taxonomía de proveedores (`carne`, `verduras_y_hortalizas`, …). |
| `unit` | `Ingredient.unit` | `kg`, `litro`, `unidad`. |
| `country` | `Ingredient.country` | `CO` / `US`. En proveedores (`Colombia` / `USA`) se normaliza a `CO` / `US`. |
| `currency` | — (se deduce) | `CO` → `COP`, `US` → `USD`. No es una conversión de moneda. |
| `location_id` | `IngredientEntry.location_id` / `IngredientExit.location_id` | Entero 1 a 14. |
| `order_id` | `IngredientEntry.id` / `IngredientExit.id` | Junto con el tipo de evento identifica la orden. |
| `supplier_name` | `IngredientEntry.supplier_name` | Texto libre (no hay FK a proveedores). |
| `reason` (salida) | `IngredientExit.reason` | `consumption` → `outbound_order_created`; `waste` → `stock_waste_registered`. |
| `reason` (merma) | `IngredientExit.waste_reason` (**nuevo**) | `expired`, `kitchen_error`, `theft_suspected`. |
| `unit_cost` | `IngredientEntry.unit_cost` (**nuevo**) | En la moneda del local. |
| `userId` (envelope) | `IngredientEntry.user_uuid` / `IngredientExit.user_uuid` | Solo en el envelope. |

---

## 7. Precondiciones: cambios necesarios antes de instrumentar

Comparado con el BRIEFING, el sistema actual no tiene algunos datos que piden las métricas obligatorias. Estos cambios se hacen en el proyecto de Captura, **antes** de emitir los eventos que dependen de ellos.

| # | Cambio | Por qué | Eventos que dependen de él |
|---|---|---|---|
| C1 | Agregar `waste_reason` (`expired`, `kitchen_error`, `theft_suspected`) a `IngredientExit` y al formulario de salida. Obligatorio cuando `reason = waste`. | Hoy la merma solo dice `waste`, sin motivo. | `stock_waste_registered` |
| C2 | Agregar `unit_cost` (número > 0) a `IngredientEntry` y al formulario de entrada. | Hoy las entradas no tienen precio. | `inbound_order_created`, `ingredient_price_variance_detected` |
| C3 | Calcular el stock **por producto y por local** (filtrando por `location_id`). | `compute_stock` hoy suma todos los locales juntos; el mínimo tiene sentido por local. | `stock_threshold_triggered` |
| C4 | Mover el mínimo al backend: un valor por unidad (`kg` 10, `litro` 5, `unidad` 50, iguales a `STOCK_THRESHOLDS.low` del frontend). Más adelante, un mínimo por producto y local. | Hoy el mínimo solo existe como color en la pantalla. | `stock_threshold_triggered` |
| C5 | Rechazar con 422 un `POST /inventory/products` que traiga `stock`, `current_stock` o `quantity` en el cuerpo. | Hoy Pydantic ignora esos campos en silencio y no se puede detectar el intento. | `direct_stock_edit_rejected` |
| C6 | Generar o leer `X-Request-Id` y `X-Session-Id` en un middleware de la API e incluir el `requestId` en los logs. | Hoy no hay identificador de petición. | Todos (envelope) |
| C7 | Agregar `uis/backoffice/app/error.tsx`. | Hoy no hay ningún manejador de errores de pantalla. | `frontend_error_caught` |

---

## 8. Detalle de eventos

### 1. `inbound_order_created`

- **Clase:** Obligatorio (BRIEFING)
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Un local registra la llegada de mercancía de un proveedor. Se emite después de que `create_inbound_order` guarda el `IngredientEntry` (respuesta 2xx).
- **Punto del sistema:** `POST /inventory/orders/inbound` → `create_inbound_order` en `services/api/routes/inventory.py`.
- **Regla de oro:** Capturamos `inbound_order_created` porque necesitamos saber **cuánto y qué se está comprando, por local y por proveedor**, lo que nos permite tomar la decisión de **consolidar compras entre locales para negociar mejores precios (Lucía)**.
- **Entrega:** **batch**. Lucía consolida y negocia compras con una frecuencia semanal; nadie tiene que reaccionar en minutos a una compra normal.
- **PII / sanitización:** Sin PII. El usuario que registró la orden va solo en `userId` del envelope, nunca en `properties`.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `location_id` | integer | sí | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `country` | string (enum): `CO`, `US` | sí | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | sí | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `quantity` | number | sí | no | Cantidad del movimiento, en la unidad del producto. |
| `unit` | string (enum): `kg`, `litro`, `unidad` | sí | no | Unidad de medida. En el código: `Ingredient.unit`. |
| `currency` | string (enum): `COP`, `USD` | sí | no | Moneda del local: CO → COP, US → USD. No se convierte nada. |
| `order_id` | integer | sí | no | ID de la orden creada (`IngredientEntry.id` o `IngredientExit.id`). |
| `supplier_name` | string | sí | no | Nombre del proveedor (empresa, no persona). En el código: `IngredientEntry.supplier_name`. |
| `unit_cost` | number | sí | no | Costo por unidad en la moneda del local. **Campo nuevo** que hay que agregar a la orden de entrada (ver precondiciones). |

### 2. `outbound_order_created`

- **Clase:** Obligatorio (BRIEFING)
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Un local registra consumo de ingredientes para preparar platos. Se emite después de guardar un `IngredientExit` con `reason = consumption`. Si la salida es merma, **no** se emite este evento sino `stock_waste_registered` (así el consumo no se cuenta dos veces).
- **Punto del sistema:** `POST /inventory/orders/outbound` → `create_outbound_order` en `services/api/routes/inventory.py`.
- **Regla de oro:** Capturamos `outbound_order_created` porque necesitamos saber **qué ingredientes se consumen más, y a qué ritmo, por local**, lo que nos permite tomar la decisión de **ajustar la sugerencia automática de pedidos a proveedores (Felipe)**.
- **Entrega:** **batch**. La sugerencia de pedidos se calcula con tendencias diarias/semanales; un consumo individual no requiere acción inmediata.
- **PII / sanitización:** Sin PII.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `location_id` | integer | sí | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `country` | string (enum): `CO`, `US` | sí | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | sí | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `quantity` | number | sí | no | Cantidad del movimiento, en la unidad del producto. |
| `unit` | string (enum): `kg`, `litro`, `unidad` | sí | no | Unidad de medida. En el código: `Ingredient.unit`. |
| `currency` | string (enum): `COP`, `USD` | sí | no | Moneda del local: CO → COP, US → USD. No se convierte nada. |
| `order_id` | integer | sí | no | ID de la orden creada (`IngredientEntry.id` o `IngredientExit.id`). |
| `reason` | string (enum): `consumption` | sí | no | Motivo de la salida. En este evento siempre vale `consumption`. |

### 3. `stock_waste_registered`

- **Clase:** Obligatorio (BRIEFING)
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Un local registra merma. Se emite después de guardar un `IngredientExit` con `reason = waste`.
- **Punto del sistema:** `POST /inventory/orders/outbound` → `create_outbound_order` (rama `reason = waste`). Formulario `OutboundOrderForm.tsx`.
- **Regla de oro:** Capturamos `stock_waste_registered` porque necesitamos saber **cuánto producto se pierde, por qué razón y en qué local**, lo que nos permite tomar la decisión de **priorizar auditorías de merma en los locales con peor indicador (Felipe)**.
- **Entrega:** **batch**. Las auditorías se planifican con el acumulado semanal por local; un registro aislado de merma no cambia la decisión en minutos.
- **PII / sanitización:** Sin PII. `theft_suspected` describe el producto, nunca a una persona: no se agrega ningún dato de empleados.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `location_id` | integer | sí | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `country` | string (enum): `CO`, `US` | sí | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | sí | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `quantity` | number | sí | no | Cantidad del movimiento, en la unidad del producto. |
| `unit` | string (enum): `kg`, `litro`, `unidad` | sí | no | Unidad de medida. En el código: `Ingredient.unit`. |
| `currency` | string (enum): `COP`, `USD` | sí | no | Moneda del local: CO → COP, US → USD. No se convierte nada. |
| `order_id` | integer | sí | no | ID de la orden creada (`IngredientEntry.id` o `IngredientExit.id`). |
| `reason` | string (enum): `expired`, `kitchen_error`, `theft_suspected` | sí | no | Motivo de la merma. **Campo nuevo** `waste_reason` en el formulario y en `IngredientExit` (ver precondiciones). |

### 4. `stock_threshold_triggered`

- **Clase:** Obligatorio (BRIEFING)
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Después de guardar una salida (consumo o merma), el stock de ese producto **en ese local** pasa de estar en el mínimo o por encima a quedar por debajo. Solo se emite en el cruce, no mientras siga por debajo.
- **Punto del sistema:** `create_outbound_order`: comparar stock antes y después de la salida contra el mínimo (ver precondiciones).
- **Regla de oro:** Capturamos `stock_threshold_triggered` porque necesitamos saber **con qué frecuencia un local se queda corto de un ingrediente clave**, lo que nos permite tomar la decisión de **ajustar el umbral mínimo o la frecuencia de reabastecimiento de ese producto**.
- **Entrega:** **stream**. Si un local se queda sin pollo, Operaciones tiene que reponer o redistribuir ese mismo día: la alerta pierde valor si llega horas después.
- **Throttle / debounce:** Debounce: como máximo 1 evento por `product_id` + `location_id` cada 15 minutos.
- **PII / sanitización:** Sin PII. `quantity` es la cantidad de la salida que provocó el cruce.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `location_id` | integer | sí | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `country` | string (enum): `CO`, `US` | sí | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | sí | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `quantity` | number | sí | no | Cantidad del movimiento, en la unidad del producto. |
| `unit` | string (enum): `kg`, `litro`, `unidad` | sí | no | Unidad de medida. En el código: `Ingredient.unit`. |
| `currency` | string (enum): `COP`, `USD` | sí | no | Moneda del local: CO → COP, US → USD. No se convierte nada. |
| `current_stock` | number | sí | no | Stock del producto en el local después de la salida. |
| `min_threshold` | number | sí | no | Mínimo configurado. Valor inicial por unidad: kg 10, litro 5, unidad 50. |

### 5. `direct_stock_edit_rejected`

- **Clase:** Obligatorio (BRIEFING)
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Alguien intenta cambiar el stock por fuera de una orden y la API lo rechaza: (a) `PUT`, `PATCH` o `DELETE` sobre `/inventory/products` o `/inventory/products/{ingredient_id}` (la API responde 405), o (b) `POST /inventory/products` con un campo `stock`, `current_stock` o `quantity` en el cuerpo (se rechaza con 422).
- **Punto del sistema:** Middleware HTTP de `services/api/main.py` (caso a) y validación de `IngredientCreate` en `services/api/inventory/schemas.py` (caso b).
- **Regla de oro:** Capturamos `direct_stock_edit_rejected` porque necesitamos saber **si el personal está intentando saltarse el control de trazabilidad**, lo que nos permite tomar la decisión de **reforzar capacitación o permisos en los locales donde esto ocurre con más frecuencia (Jake)**.
- **Entrega:** **batch**. La respuesta es capacitar o ajustar permisos, decisiones que se toman con el resumen semanal; el sistema ya bloquea el intento, no hay daño que frenar.
- **PII / sanitización:** Sin PII. El cuerpo de la petición **no** se copia: solo se registra que hubo un campo de stock.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `attempt_type` | string (enum): `method_not_allowed`, `stock_field_in_body` | sí | no | Cómo se intentó editar el stock. |
| `http_method` | string (enum): `POST`, `PUT`, `PATCH`, `DELETE` | sí | no | Método HTTP del intento. |
| `http_status` | integer | sí | no | Código con el que se rechazó (405 o 422). |
| `product_id` | integer | no | no | ID del ingrediente si viene en la URL. No existe en el caso (b). |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | no | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `country` | string (enum): `CO`, `US` | no | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |
| `location_id` | integer | no | no | Local, si el frontend lo envía. Hoy la edición de producto no tiene local. |

### 6. `ingredient_price_variance_detected`

- **Clase:** Obligatorio (BRIEFING)
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Al guardar una orden de entrada, su `unit_cost` difiere más de 10% (en más o en menos) del promedio de las últimas 5 entradas del mismo producto y el mismo proveedor. Si hay menos de 3 entradas previas, no se evalúa.
- **Punto del sistema:** `create_inbound_order`, después de guardar el `IngredientEntry`.
- **Regla de oro:** Capturamos `ingredient_price_variance_detected` porque necesitamos saber **cuándo un ingrediente clave (ej. carne) sube de precio de forma anómala**, lo que nos permite tomar la decisión de **alertar a Lucía y a Mariana para renegociar o buscar proveedor alterno**.
- **Entrega:** **stream**. La alerta tiene que llegar antes de la próxima compra a ese proveedor para poder renegociar; esperar al lote del día siguiente puede significar volver a pagar caro.
- **Throttle / debounce:** Debounce: como máximo 1 evento por `product_id` + `supplier_name` cada 24 horas.
- **PII / sanitización:** Sin PII.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `location_id` | integer | sí | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `country` | string (enum): `CO`, `US` | sí | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | sí | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `quantity` | number | sí | no | Cantidad del movimiento, en la unidad del producto. |
| `unit` | string (enum): `kg`, `litro`, `unidad` | sí | no | Unidad de medida. En el código: `Ingredient.unit`. |
| `currency` | string (enum): `COP`, `USD` | sí | no | Moneda del local: CO → COP, US → USD. No se convierte nada. |
| `supplier_name` | string | sí | no | Proveedor de la entrada. |
| `unit_cost` | number | sí | no | Costo por unidad de esta entrada. |
| `reference_unit_cost` | number | sí | no | Promedio de `unit_cost` de las últimas 5 entradas (misma moneda). |
| `variance_pct` | number | sí | no | Variación en %: (unit_cost − reference_unit_cost) / reference_unit_cost × 100. Positivo = subió. |

### 7. `order_validation_failed`

- **Clase:** Oportunidad identificada
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** La API rechaza una orden de entrada o salida (400, 404 o 422).
- **Punto del sistema:** `create_inbound_order` y `create_outbound_order`, en cada `HTTPException`, y el manejador de 422 de FastAPI para esas dos rutas.
- **Regla de oro:** Capturamos `order_validation_failed` porque necesitamos saber **qué errores cometen los operadores al cargar órdenes y con qué productos**, lo que nos permite tomar la decisión de **mejorar el formulario (validaciones, textos de ayuda) o capacitar en los locales con más errores**.
- **Entrega:** **batch**. Mejorar formularios o capacitar se decide con patrones acumulados, no con un error aislado.
- **PII / sanitización:** Sin PII. No se copia el mensaje de error ni el cuerpo de la petición.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `order_type` | string (enum): `inbound`, `outbound` | sí | no | Tipo de orden. |
| `failure_reason` | string (enum): `insufficient_stock`, `ingredient_not_found`, `invalid_quantity`, `invalid_location`, `missing_supplier`, `invalid_reason`, `other` | sí | no | Motivo normalizado del rechazo. |
| `http_status` | integer | sí | no | Código HTTP de la respuesta. |
| `product_id` | integer | no | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `location_id` | integer | no | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `requested_quantity` | number | no | no | Cantidad pedida (solo si es un número). |
| `available_stock` | number | no | no | Stock disponible (solo para `insufficient_stock`). |

### 8. `product_created`

- **Clase:** Oportunidad identificada
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** Se crea un ingrediente nuevo (respuesta 2xx de `create_product`).
- **Punto del sistema:** `POST /inventory/products` → `create_product`.
- **Regla de oro:** Capturamos `product_created` porque necesitamos saber **cómo crece el catálogo de ingredientes por país y categoría**, lo que nos permite tomar la decisión de **revisar si se están creando ingredientes duplicados con distinto nombre y unificar el catálogo**.
- **Entrega:** **batch**. La limpieza del catálogo es una tarea mensual; no hay urgencia operativa.
- **PII / sanitización:** Sin PII.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `product_category` | string (enum): `meat`, `produce`, `sauce`, `beverage`, `packaging`, `cleaning` | sí | no | Categoría del ingrediente. En el código: `Ingredient.category`. |
| `unit` | string (enum): `kg`, `litro`, `unidad` | sí | no | Unidad de medida. En el código: `Ingredient.unit`. |
| `country` | string (enum): `CO`, `US` | sí | no | País del local. Se toma de `Ingredient.country` (los locales no tienen país propio todavía). |

### 9. `product_validation_failed`

- **Clase:** Oportunidad identificada
- **Categoría:** Negocio / Inventario
- **Lo emite:** backend
- **Cuándo se dispara:** `POST /inventory/products` se rechaza por SKU duplicado (409) o por datos inválidos (422), excepto el caso de campo de stock (eso es `direct_stock_edit_rejected`).
- **Punto del sistema:** `create_product` y el manejador de 422 para esa ruta.
- **Regla de oro:** Capturamos `product_validation_failed` porque necesitamos saber **si los operadores intentan crear ingredientes que ya existen o cargan datos mal**, lo que nos permite tomar la decisión de **agregar búsqueda por SKU antes de crear o mejorar las listas de opciones del formulario**.
- **Entrega:** **batch**. Es una mejora de formulario, se decide con datos acumulados.
- **PII / sanitización:** Sin PII. No se registra el valor del SKU ni del nombre.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `failure_reason` | string (enum): `duplicate_sku`, `invalid_field` | sí | no | Motivo del rechazo. |
| `field_name` | string (enum): `name`, `sku`, `unit`, `category`, `country` | no | no | Campo que falló (solo para `invalid_field`). Nunca el valor. |
| `http_status` | integer | sí | no | Código HTTP de la respuesta. |

### 10. `order_form_abandoned`

- **Clase:** Oportunidad identificada
- **Categoría:** Navegación / Inventario
- **Lo emite:** frontend
- **Cuándo se dispara:** El operador escribió algo en el formulario de entrada o salida y salió de la página (o cerró la pestaña) sin enviarlo.
- **Punto del sistema:** `uis/backoffice/app/(authenticated)/inventory/orders/inbound/` y `.../outbound/` (formularios de orden).
- **Regla de oro:** Capturamos `order_form_abandoned` porque necesitamos saber **si hay órdenes que se empiezan y no se terminan, y en qué campo se traban**, lo que nos permite tomar la decisión de **simplificar el formulario o el campo donde más se abandona**.
- **Entrega:** **batch**. El rediseño de un formulario se decide con semanas de datos.
- **Throttle / debounce:** Como máximo 1 evento por visita al formulario.
- **PII / sanitización:** Sin PII. No se capturan los valores escritos.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `order_type` | string (enum): `inbound`, `outbound` | sí | no | Formulario abandonado. |
| `fields_completed` | integer | sí | no | Cantidad de campos con algún valor. |
| `last_field` | string (enum): `ingredient`, `quantity`, `location`, `supplier`, `reason`, `waste_reason`, `unit_cost` | no | no | Último campo que tocó (solo el nombre, nunca el valor). |
| `time_on_form_ms` | integer | sí | no | Tiempo desde que abrió el formulario. |

### 11. `outbound_overstock_warning_shown`

- **Clase:** Oportunidad identificada
- **Categoría:** Negocio / Inventario
- **Lo emite:** frontend
- **Cuándo se dispara:** El formulario de salida muestra el aviso de cantidad mayor al stock (`overStockMessage`).
- **Punto del sistema:** `OutboundOrderForm.tsx`.
- **Regla de oro:** Capturamos `outbound_overstock_warning_shown` porque necesitamos saber **cuántas veces el stock del sistema no coincide con lo que el local cree tener**, lo que nos permite tomar la decisión de **programar conteos físicos en los locales con más avisos o bloquear el envío en el formulario**.
- **Entrega:** **batch**. Los conteos físicos se planifican por semana.
- **Throttle / debounce:** Como máximo 1 evento por formulario y producto (aunque el aviso aparezca y desaparezca varias veces).
- **PII / sanitización:** Sin PII.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `product_id` | integer | sí | no | ID del ingrediente. En el código: `ingredient_id` / `Ingredient.id`. |
| `location_id` | integer | sí | no | Local donde ocurrió el movimiento (1 a 14). En el código: `location_id`. |
| `requested_quantity` | number | sí | no | Cantidad escrita. |
| `available_stock` | number | sí | no | Stock que mostraba la pantalla. |

### 12. `login_succeeded`

- **Clase:** Oportunidad identificada
- **Categoría:** Autenticación
- **Lo emite:** backend
- **Cuándo se dispara:** `POST /auth/login` devuelve un token.
- **Punto del sistema:** `login` en `services/api/routes/auth.py`.
- **Regla de oro:** Capturamos `login_succeeded` porque necesitamos saber **cuántas personas usan realmente el backoffice y en qué horarios**, lo que nos permite tomar la decisión de **decidir si hace falta reforzar la adopción del sistema (capacitación) antes de construir los dashboards**.
- **Entrega:** **batch**. La adopción se mide por semana.
- **PII / sanitización:** Sin PII en `properties`. El usuario va en `userId`.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `auth_method` | string (enum): `password` | sí | no | Método usado. Hoy solo `password`. |

### 13. `login_failed`

- **Clase:** Oportunidad identificada
- **Categoría:** Autenticación
- **Lo emite:** backend
- **Cuándo se dispara:** `POST /auth/login` responde 401.
- **Punto del sistema:** `login` en `services/api/routes/auth.py`.
- **Regla de oro:** Capturamos `login_failed` porque necesitamos saber **si alguien está intentando adivinar contraseñas o si hay usuarios desactivados que siguen intentando entrar**, lo que nos permite tomar la decisión de **bloquear temporalmente la cuenta o avisar al administrador cuando hay 5 fallos en 10 minutos para la misma cuenta**.
- **Entrega:** **stream**. Un ataque de adivinación de contraseñas se tiene que frenar mientras ocurre; un resumen al día siguiente llega tarde.
- **PII / sanitización:** El email es PII: **nunca** se envía en claro, solo `email_hash`. La contraseña jamás se registra. `userId` = `anonymous`.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `failure_reason` | string (enum): `invalid_credentials`, `inactive_user` | sí | no | Motivo interno (al usuario se le sigue mostrando el mismo mensaje genérico). |
| `email_hash` | string | sí | sí → anonimizado | HMAC-SHA256 del email en minúsculas con una clave secreta del servidor. Permite contar intentos por cuenta sin guardar el email. |

### 14. `session_expired`

- **Clase:** Oportunidad identificada
- **Categoría:** Autenticación
- **Lo emite:** frontend
- **Cuándo se dispara:** `apiFetch` recibe un 401 de una ruta protegida (token vencido o inválido) y redirige a `/login`.
- **Punto del sistema:** `uis/backoffice/lib/api.ts` (`apiFetch`, rama 401).
- **Regla de oro:** Capturamos `session_expired` porque necesitamos saber **si la sesión dura poco y les corta el trabajo a los operadores a mitad de una tarea**, lo que nos permite tomar la decisión de **ajustar la duración del token**.
- **Entrega:** **batch**. La duración del token se ajusta una vez, con datos de varias semanas.
- **PII / sanitización:** Sin PII. Nunca se registra el token.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `route` | string | sí | no | Plantilla de la página donde estaba el usuario. |
| `had_unsaved_form` | boolean | sí | no | Si había un formulario con datos sin enviar. |

### 15. `password_reset_requested`

- **Clase:** Oportunidad identificada
- **Categoría:** Autenticación
- **Lo emite:** backend
- **Cuándo se dispara:** Llega una petición válida a `POST /auth/forgot-password` (respuesta 200).
- **Punto del sistema:** `forgot_password` en `services/api/routes/auth.py`.
- **Regla de oro:** Capturamos `password_reset_requested` porque necesitamos saber **cuánta gente olvida su contraseña**, lo que nos permite tomar la decisión de **evaluar si conviene cambiar la política de contraseñas o agregar otra forma de entrar**.
- **Entrega:** **batch**. Es una decisión de política, se toma con datos mensuales.
- **PII / sanitización:** No se registra el email ni si existe la cuenta (igual que la respuesta de la API). `userId` = `anonymous`.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `channel` | string (enum): `email` | sí | no | Canal de envío del enlace. |

### 16. `password_reset_failed`

- **Clase:** Oportunidad identificada
- **Categoría:** Autenticación
- **Lo emite:** backend
- **Cuándo se dispara:** `POST /auth/reset-password` responde 400 (enlace inválido, vencido o usado) o 422 (contraseña corta).
- **Punto del sistema:** `reset_password` en `services/api/routes/auth.py`.
- **Regla de oro:** Capturamos `password_reset_failed` porque necesitamos saber **si los enlaces vencen antes de que la gente los use**, lo que nos permite tomar la decisión de **ajustar el tiempo de vida del enlace o el texto del correo**.
- **Entrega:** **batch**. Se ajusta con datos acumulados.
- **PII / sanitización:** Nunca se registra el token del enlace ni la contraseña. `userId` = `anonymous`.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `failure_reason` | string (enum): `invalid_or_expired_link`, `password_too_short` | sí | no | Motivo del rechazo. |
| `http_status` | integer | sí | no | Código HTTP de la respuesta. |

### 17. `access_denied`

- **Clase:** Oportunidad identificada
- **Categoría:** Autenticación
- **Lo emite:** backend
- **Cuándo se dispara:** La API responde 403 en `/users/{user_id}` (modificar o borrar a otro usuario, o cambiar roles sin ser administrador).
- **Punto del sistema:** `update_user_route` y `delete_user_route` en `services/api/routes/users.py`.
- **Regla de oro:** Capturamos `access_denied` porque necesitamos saber **si alguien intenta darse más permisos o tocar cuentas ajenas**, lo que nos permite tomar la decisión de **revisar o desactivar esa cuenta en el momento**.
- **Entrega:** **stream**. Un intento de cambiar roles es un posible incidente de seguridad: el administrador tiene que poder actuar enseguida.
- **PII / sanitización:** No se registra el ID ni el email del usuario objetivo.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `action` | string (enum): `update_user`, `change_role`, `delete_user` | sí | no | Acción bloqueada. |
| `http_status` | integer | sí | no | Siempre 403. |

### 18. `api_latency_recorded`

- **Clase:** Oportunidad identificada
- **Categoría:** Rendimiento
- **Lo emite:** backend
- **Cuándo se dispara:** Termina una petición HTTP a la API.
- **Punto del sistema:** `timing_middleware` en `services/api/main.py` (ya mide los ms).
- **Regla de oro:** Capturamos `api_latency_recorded` porque necesitamos saber **qué rutas de la API son lentas y en qué horarios**, lo que nos permite tomar la decisión de **priorizar qué rutas optimizar (consultas, caché)**.
- **Entrega:** **batch**. Optimizar se planifica por sprint; para caídas está `api_error_raised` (stream).
- **Throttle / debounce:** Muestreo: 10% de las respuestas 2xx rápidas; 100% si tarda más de 1000 ms o si el status es 4xx/5xx.
- **PII / sanitización:** Sin PII. Se usa la ruta como plantilla, nunca la URL con parámetros.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `http_method` | string (enum): `GET`, `POST`, `PUT`, `PATCH`, `DELETE` | sí | no | Método. |
| `route` | string | sí | no | Ruta como plantilla, sin IDs reales (ej. `/inventory/products/{ingredient_id}`). |
| `http_status` | integer | sí | no | Código HTTP de la respuesta. |
| `duration_ms` | integer | sí | no | Duración total en ms. |
| `cache_hit` | boolean | no | no | Solo en rutas con `@cache`: si la respuesta vino de caché. |

### 19. `page_load_recorded`

- **Clase:** Oportunidad identificada
- **Categoría:** Rendimiento
- **Lo emite:** frontend
- **Cuándo se dispara:** Una página del backoffice termina de cargar (métrica LCP disponible).
- **Punto del sistema:** Layout de `uis/backoffice/app/(authenticated)/`.
- **Regla de oro:** Capturamos `page_load_recorded` porque necesitamos saber **qué pantallas tardan en cargar en los locales**, lo que nos permite tomar la decisión de **priorizar qué páginas optimizar**.
- **Entrega:** **batch**. Igual que la latencia de la API: se planifica por sprint.
- **Throttle / debounce:** Muestreo: 50% de las cargas.
- **PII / sanitización:** Sin PII.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `route` | string | sí | no | Ruta como plantilla, sin IDs reales (ej. `/inventory/products/{ingredient_id}`). |
| `lcp_ms` | integer | sí | no | Largest Contentful Paint en ms. |
| `ttfb_ms` | integer | no | no | Tiempo hasta el primer byte en ms. |

### 20. `api_error_raised`

- **Clase:** Oportunidad identificada
- **Categoría:** Errores
- **Lo emite:** backend
- **Cuándo se dispara:** La API responde 500 por un error no controlado.
- **Punto del sistema:** `unexpected_error_handler` en `services/api/main.py`.
- **Regla de oro:** Capturamos `api_error_raised` porque necesitamos saber **si la API está fallando y en qué ruta**, lo que nos permite tomar la decisión de **avisar a quien esté de guardia para corregir o revertir el último cambio**.
- **Entrega:** **stream**. Si la API falla, los locales no pueden registrar órdenes: hay que enterarse en minutos.
- **Throttle / debounce:** Debounce: como máximo 1 evento por `route` + `error_type` cada 5 minutos, con `occurrences` acumuladas.
- **PII / sanitización:** No se envía el mensaje ni el stack trace (pueden contener datos). El detalle queda en el log del servidor y se encuentra con `requestId`.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `http_method` | string (enum): `GET`, `POST`, `PUT`, `PATCH`, `DELETE` | sí | no | Método. |
| `route` | string | sí | no | Ruta como plantilla, sin IDs reales (ej. `/inventory/products/{ingredient_id}`). |
| `error_type` | string | sí | no | Nombre de la clase de la excepción (ej. `OperationalError`). |
| `occurrences` | integer | sí | no | Veces que ocurrió en la ventana de debounce. |

### 21. `frontend_error_caught`

- **Clase:** Oportunidad identificada
- **Categoría:** Errores
- **Lo emite:** frontend
- **Cuándo se dispara:** Ocurre un error en el navegador: una pantalla que se rompe, una promesa sin `catch` o un fallo de red en `apiFetch`.
- **Punto del sistema:** `error.tsx` nuevo en `uis/backoffice/app/` (hoy NO EXISTE) y la rama de error de red de `lib/api.ts`.
- **Regla de oro:** Capturamos `frontend_error_caught` porque necesitamos saber **si a algún operador se le rompe una pantalla y no puede trabajar**, lo que nos permite tomar la decisión de **corregir o revertir el despliegue que causó el error**.
- **Entrega:** **stream**. Una pantalla rota impide registrar órdenes en el local; hay que detectarlo en minutos.
- **Throttle / debounce:** Debounce: como máximo 1 evento por `route` + `error_kind` + `error_name` por sesión cada 5 minutos.
- **PII / sanitización:** No se envía el mensaje ni el stack trace.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `route` | string | sí | no | Ruta como plantilla, sin IDs reales (ej. `/inventory/products/{ingredient_id}`). |
| `error_kind` | string (enum): `render_error`, `unhandled_rejection`, `network_error` | sí | no | Tipo de error. |
| `error_name` | string | sí | no | Nombre del error (ej. `TypeError`). Nunca el mensaje. |

### 22. `section_viewed`

- **Clase:** Oportunidad identificada
- **Categoría:** Navegación
- **Lo emite:** frontend
- **Cuándo se dispara:** El operador entra a una sección del backoffice.
- **Punto del sistema:** Layout de `uis/backoffice/app/(authenticated)/` (cambio de ruta).
- **Regla de oro:** Capturamos `section_viewed` porque necesitamos saber **qué secciones del backoffice se usan más y cuáles casi nadie usa**, lo que nos permite tomar la decisión de **decidir qué secciones mejorar primero y cuáles simplificar o quitar**.
- **Entrega:** **batch**. Es un análisis de uso semanal o mensual.
- **Throttle / debounce:** Debounce: si recarga la misma sección dentro de 30 segundos, no se repite.
- **PII / sanitización:** Sin PII.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `section` | string (enum): `home`, `inventory_products`, `inventory_orders`, `inventory_inbound`, `inventory_outbound`, `suppliers`, `incidents_analysis`, `incidents_manager`, `incidents_new`, `incidents_summary`, `account_profile`, `account_change_password` | sí | no | Sección visitada. |
| `previous_section` | string (enum): `home`, `inventory_products`, `inventory_orders`, `inventory_inbound`, `inventory_outbound`, `suppliers`, `incidents_analysis`, `incidents_manager`, `incidents_new`, `incidents_summary`, `account_profile`, `account_change_password` | no | no | Sección anterior en la misma sesión. |

### 23. `supplier_rate_updated`

- **Clase:** Oportunidad identificada
- **Categoría:** Proveedores
- **Lo emite:** backend
- **Cuándo se dispara:** Se actualiza la tarifa de un proveedor (`PATCH /suppliers/{id}/rate` con éxito).
- **Punto del sistema:** `services/api/routes/suppliers.py`.
- **Regla de oro:** Capturamos `supplier_rate_updated` porque necesitamos saber **con qué frecuencia y cuánto cambian las tarifas acordadas con los proveedores**, lo que nos permite tomar la decisión de **decidir con qué proveedores renegociar contratos de precio fijo (Lucía)**.
- **Entrega:** **batch**. La renegociación de contratos es trimestral; las subidas anómalas en compras reales ya se alertan con `ingredient_price_variance_detected`.
- **PII / sanitización:** Sin PII (el proveedor es una empresa). No se envían datos de contacto del proveedor.

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `supplier_id` | string | sí | no | ID del proveedor en TinyDB. |
| `country` | string (enum): `CO`, `US` | sí | no | País del proveedor normalizado: `Colombia` → CO, `USA` → US. |
| `currency` | string (enum): `COP`, `USD` | sí | no | Moneda del local: CO → COP, US → USD. No se convierte nada. |
| `previous_rate` | number | sí | no | Tarifa anterior (`rate_per_unit`). |
| `new_rate` | number | sí | no | Tarifa nueva. |

### 24. `incident_created`

- **Clase:** Oportunidad identificada
- **Categoría:** Incidencias
- **Lo emite:** backend
- **Cuándo se dispara:** Se registra una incidencia nueva en el gestor de incidencias (respuesta 2xx).
- **Punto del sistema:** `services/api/routes/incidents.py` (creación) y la página `/gestor-incidencias/nueva`.
- **Regla de oro:** Capturamos `incident_created` porque necesitamos saber **cuántas incidencias se registran desde el sistema y cómo evoluciona la cantidad**, lo que nos permite tomar la decisión de **decidir si el gestor de incidencias necesita más personal o mejoras**.
- **Entrega:** **batch**. El volumen de incidencias se revisa por semana; cada incidencia ya tiene su propio flujo de atención.
- **PII / sanitización:** No se copia la descripción de la incidencia (texto libre que puede tener nombres).

**Allowlist de `properties`** (no se acepta ninguna otra clave):

| Propiedad | Tipo | Obligatoria | PII | Descripción |
|---|---|---|---|---|
| `incident_id` | string | integer | sí | no | ID de la incidencia creada, con el mismo tipo que use el modelo de incidencias. |


---

## 9. Estrategia de entrega: stream vs batch

**Criterio:** se elige **stream** solo si alguien tiene que actuar en minutos para evitar un daño (quedarse sin producto, pagar de más, un ataque, una caída). Si la decisión que alimenta el evento se toma con datos diarios, semanales o mensuales, es **batch**. La elección no depende de preferencias técnicas.

| `event_type` | Entrega | Justificación |
|---|---|---|
| `inbound_order_created` | **batch** | Lucía consolida y negocia compras con una frecuencia semanal; nadie tiene que reaccionar en minutos a una compra normal. |
| `outbound_order_created` | **batch** | La sugerencia de pedidos se calcula con tendencias diarias/semanales; un consumo individual no requiere acción inmediata. |
| `stock_waste_registered` | **batch** | Las auditorías se planifican con el acumulado semanal por local; un registro aislado de merma no cambia la decisión en minutos. |
| `stock_threshold_triggered` | **stream** | Si un local se queda sin pollo, Operaciones tiene que reponer o redistribuir ese mismo día: la alerta pierde valor si llega horas después. |
| `direct_stock_edit_rejected` | **batch** | La respuesta es capacitar o ajustar permisos, decisiones que se toman con el resumen semanal; el sistema ya bloquea el intento, no hay daño que frenar. |
| `ingredient_price_variance_detected` | **stream** | La alerta tiene que llegar antes de la próxima compra a ese proveedor para poder renegociar; esperar al lote del día siguiente puede significar volver a pagar caro. |
| `order_validation_failed` | **batch** | Mejorar formularios o capacitar se decide con patrones acumulados, no con un error aislado. |
| `product_created` | **batch** | La limpieza del catálogo es una tarea mensual; no hay urgencia operativa. |
| `product_validation_failed` | **batch** | Es una mejora de formulario, se decide con datos acumulados. |
| `order_form_abandoned` | **batch** | El rediseño de un formulario se decide con semanas de datos. |
| `outbound_overstock_warning_shown` | **batch** | Los conteos físicos se planifican por semana. |
| `login_succeeded` | **batch** | La adopción se mide por semana. |
| `login_failed` | **stream** | Un ataque de adivinación de contraseñas se tiene que frenar mientras ocurre; un resumen al día siguiente llega tarde. |
| `session_expired` | **batch** | La duración del token se ajusta una vez, con datos de varias semanas. |
| `password_reset_requested` | **batch** | Es una decisión de política, se toma con datos mensuales. |
| `password_reset_failed` | **batch** | Se ajusta con datos acumulados. |
| `access_denied` | **stream** | Un intento de cambiar roles es un posible incidente de seguridad: el administrador tiene que poder actuar enseguida. |
| `api_latency_recorded` | **batch** | Optimizar se planifica por sprint; para caídas está `api_error_raised` (stream). |
| `page_load_recorded` | **batch** | Igual que la latencia de la API: se planifica por sprint. |
| `api_error_raised` | **stream** | Si la API falla, los locales no pueden registrar órdenes: hay que enterarse en minutos. |
| `frontend_error_caught` | **stream** | Una pantalla rota impide registrar órdenes en el local; hay que detectarlo en minutos. |
| `section_viewed` | **batch** | Es un análisis de uso semanal o mensual. |
| `supplier_rate_updated` | **batch** | La renegociación de contratos es trimestral; las subidas anómalas en compras reales ya se alertan con `ingredient_price_variance_detected`. |
| `incident_created` | **batch** | El volumen de incidencias se revisa por semana; cada incidencia ya tiene su propio flujo de atención. |

Lote sugerido para batch: una carga cada hora con el acumulado, suficiente para los resúmenes diarios de Felipe y el reporte semanal de Mariana.

---

## 10. Throttle / debounce para eventos frecuentes

| `event_type` | Estrategia |
|---|---|
| `stock_threshold_triggered` | Debounce: como máximo 1 evento por `product_id` + `location_id` cada 15 minutos. |
| `ingredient_price_variance_detected` | Debounce: como máximo 1 evento por `product_id` + `supplier_name` cada 24 horas. |
| `order_form_abandoned` | Como máximo 1 evento por visita al formulario. |
| `outbound_overstock_warning_shown` | Como máximo 1 evento por formulario y producto (aunque el aviso aparezca y desaparezca varias veces). |
| `api_latency_recorded` | Muestreo: 10% de las respuestas 2xx rápidas; 100% si tarda más de 1000 ms o si el status es 4xx/5xx. |
| `page_load_recorded` | Muestreo: 50% de las cargas. |
| `api_error_raised` | Debounce: como máximo 1 evento por `route` + `error_type` cada 5 minutos, con `occurrences` acumuladas. |
| `frontend_error_caught` | Debounce: como máximo 1 evento por `route` + `error_kind` + `error_name` por sesión cada 5 minutos. |
| `section_viewed` | Debounce: si recarga la misma sección dentro de 30 segundos, no se repite. |

**Definiciones:**

- **Debounce:** si el mismo hecho se repite dentro de una ventana de tiempo, se emite una sola vez.
- **Muestreo:** se emite solo un porcentaje de los casos normales; los casos raros (lentos o con error) se emiten siempre.

`login_failed` **no** se limita: cada intento cuenta para detectar ataques, y el volumen es bajo.

---

## 11. Datos sensibles (PII) y sanitización

| Dato | Dónde aparecería | Tratamiento |
|---|---|---|
| Email | Login fallido | Solo `email_hash` (HMAC-SHA256 del email en minúsculas con una clave secreta guardada en `.env`). Nunca en claro. |
| Contraseñas y tokens (JWT, enlace de reset) | Auth | Nunca se registran. |
| Nombre de empleados | Órdenes, merma | Nunca. El usuario va como `user_uuid` en `userId`, que no identifica a nadie por sí solo. |
| Datos de clientes | — | No existen en estos eventos (BRIEFING). |
| IP y navegador (user agent) | Peticiones HTTP | No se capturan (ver exclusiones). |
| Mensajes de error y stack traces | Errores | No van en eventos; quedan en el log del servidor y se buscan por `requestId`. |
| Texto libre (descripciones de incidencias, valores de formularios) | Incidencias, formularios | No se copia. Solo nombres de campos o IDs. |
| `supplier_name` | Entradas | Se permite: es el nombre de una empresa, no de una persona. |

---

## 12. Riesgos y exclusiones

### Eventos considerados y descartados

| Evento descartado | Motivo |
|---|---|
| `cache_lookup_recorded` (cada uso de la caché) | Volumen muy alto y poco valor de negocio. El dato útil se cubre con `cache_hit` dentro de `api_latency_recorded`, que ya está muestreado. |
| `inventory_read_unauthenticated` (lecturas sin token de `/inventory/products` y `/inventory/orders`) | No es un problema para medir sino para corregir: esas rutas deberían pedir token. Queda como riesgo. |
| `button_clicked` (cada clic) | Mucho volumen sin una decisión asociada. `section_viewed` y `order_form_abandoned` responden las preguntas de navegación. |
| `ui_language_changed` | El BRIEFING pide no mezclar idioma de interfaz con `country`, y hoy no hay ninguna decisión que dependa del idioma. |
| `product_viewed` (ver el detalle de un ingrediente) | No tiene decisión clara; `section_viewed` alcanza. |
| Eventos de `uis/talent-pipeline-tracker` | Maneja datos de candidatos (personas). Requiere su propio análisis de privacidad con RRHH. |
| Eventos del sitio público (`uis/website`, formulario Brasa Points) | Son datos de clientes, fuera del alcance de la telemetría de inventario. |
| `seed_data_loaded` | Los scripts `seed.py` y `seed_load.py` no son acciones de operadores. Sus datos no deben emitir eventos. |
| `stock_converted_currency` / montos en otra moneda | El BRIEFING prohíbe convertir monedas en la capa de telemetría. |

### Datos que no se capturan

- **Dirección IP y user agent:** son datos personales y no hay decisión que los necesite. Si en el futuro hiciera falta detectar ataques por IP, se haría en el servidor o el firewall, no en la telemetría.
- **Email en claro, contraseñas, tokens.**
- **Mensajes de error y stack traces** dentro de eventos.
- **Valores escritos en formularios** (solo nombres de campo).
- **Cuerpos completos de peticiones.**

### Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Las precondiciones C1 a C5 no se implementan | Tres métricas obligatorias no se pueden emitir completas | Implementarlas al inicio del proyecto de Captura. |
| El stock se calcula global, no por local (C3) | `stock_threshold_triggered` y la validación de stock insuficiente dan resultados engañosos | C3 corrige el cálculo. |
| Las rutas GET de inventario no piden token | Cualquiera puede leer el stock | Agregar `get_current_user` a esas rutas (fuera de este plan). |
| Dos taxonomías de categorías (inventario vs proveedores) | Reportes cruzados inconsistentes | La telemetría usa solo la de inventario. |
| El mensaje de stock insuficiente está en inglés | Ninguno para la telemetría (`failure_reason` es un valor fijo) | Corregir el texto en la API. |
| CORS no permite `PUT` | Puede fallar si el frontend llama directo a la API sin el proxy | Revisar `allow_methods` en `main.py`. |
| Los scripts de seed escriben directo en la base | Datos sin eventos (no hay trazabilidad) | Solo en desarrollo; no ejecutar seeds en producción. |
| `email_hash` sin clave secreta | Se podría revertir con un diccionario de emails | Usar HMAC con clave en `.env`, nunca SHA-256 solo. |

---

## 13. Versionado de esquemas

- Todos los eventos empiezan en `schemaVersion = 1.0.0`.
- **Cambio menor** (agregar una propiedad opcional): `1.1.0`.
- **Cambio mayor** (renombrar o quitar una propiedad, o volverla obligatoria): `2.0.0`, y se mantiene la versión anterior mientras haya consumidores que la usen.
- Todo cambio se hace a la vez en este documento y en `event-schemas.json`.

---

## 14. Cómo usar `event-schemas.json`

- Formato: **JSON Schema draft-07**.
- `definitions.eventEnvelope`: el sobre común.
- `definitions.<event_type>`: cada evento combina el sobre (`allOf`) con su `event_type` fijo (`const`) y su allowlist (`additionalProperties: false`).
- `oneOf` en la raíz: un evento es válido si cumple exactamente una definición.
- `x-events`: metadatos por evento (clase, categoría, quién lo emite, entrega, throttle, allowlist y si contiene PII), alineados con este documento.
