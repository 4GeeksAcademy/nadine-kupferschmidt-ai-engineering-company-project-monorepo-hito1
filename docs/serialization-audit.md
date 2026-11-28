# Auditoría de serialización de `services/api` (Fase 1)

Fecha: 2026-11-28

**Objetivo:** que cada ruta de `services/api` declare un `response_model` explícito y devuelva solo los campos que el frontend usa, separando entradas (`Create`/`Update`) de salidas (`Public`/`Read`/`Response`). Esta fase solo documenta el diagnóstico y el contrato objetivo; no cambia código.

**Leyenda:** ✅ serializado · ⚠️ parcial · ❌ sin serializar

## 1. Inventario de rutas

Las rutas de auth van primero. "Antes" es el estado actual del código. "Después" queda en *pendiente* hasta implementar la Fase 2.

| Método | Ruta | Propósito | Antes | Después |
|---|---|---|---|---|
| POST | /auth/login | Iniciar sesión | ✅ `TokenResponse` | pendiente |
| GET | /auth/me | Datos del usuario actual | ⚠️ `MeResponse` (incluye `profile.id` y `profile.user_id`) | pendiente |
| POST | /auth/forgot-password | Solicitar recuperación | ✅ `MessageResponse` | pendiente |
| POST | /auth/reset-password | Restablecer contraseña | ✅ `MessageResponse` | pendiente |
| POST | /auth/change-password | Cambiar contraseña | ✅ `MessageResponse` | pendiente |
| POST | /users | Registrar usuario | ⚠️ `UserResponse` (incluye `email`) | pendiente |
| GET | /users | Listar usuarios | ⚠️ `list[UserResponse]` (incluye `email`) | pendiente |
| GET | /users/{user_id} | Ver usuario | ⚠️ `UserResponse` | pendiente |
| PUT | /users/{user_id} | Editar usuario | ⚠️ `UserResponse` | pendiente |
| DELETE | /users/{user_id} | Eliminar usuario | ⚠️ 204 sin `response_model` | pendiente |
| GET | /profiles/me | Ver perfil propio | ⚠️ `ProfileResponse` (incluye `id` y `user_id`) | pendiente |
| PUT | /profiles/me | Editar perfil propio | ⚠️ `ProfileResponse` | pendiente |
| POST | /suppliers | Crear proveedor | ✅ `SupplierResponse` (201) | pendiente |
| GET | /suppliers | Listar proveedores | ⚠️ `list[SupplierResponse]` | pendiente |
| GET | /suppliers/{id} | Ver proveedor | ✅ `SupplierResponse` | pendiente |
| PATCH | /suppliers/{id}/rate | Cambiar tarifa | ✅ `SupplierResponse` | pendiente |
| PATCH | /suppliers/{id}/status | Cambiar estado | ✅ `SupplierResponse` | pendiente |
| DELETE | /suppliers/{id} | Eliminar proveedor | ❌ sin `response_model` | pendiente |
| POST | /api/incidents | Crear incidencia | ✅ `Incident` (201); entrada `IncidentCreate` | pendiente |
| GET | /api/incidents | Listar incidencias | ⚠️ `list[Incident]` | pendiente |
| GET | /api/incidents/{id} | Ver incidencia | ✅ `Incident` | pendiente |
| PATCH | /api/incidents/{id}/status | Cambiar estado de incidencia | ✅ `Incident` | pendiente |
| GET | /api/incidents/summary | Resumen de incidencias | ❌ sin `response_model` | pendiente |
| POST | /api/incidents/analyze | Analizar incidencias | ❌ sin `response_model` | pendiente |
| GET | /api/incidents/results/export | Exportar resultados (CSV) | ⚠️ `text/csv` sin `response_model` | pendiente |
| GET | /inventory/products | Listar ingredientes | ✅ `list[IngredientRead]` | pendiente |
| POST | /inventory/products | Crear ingrediente | ✅ `IngredientRead` (201) | pendiente |
| GET | /inventory/products/{ingredient_id} | Ver ingrediente | ✅ `IngredientRead` | pendiente |
| POST | /inventory/orders/inbound | Registrar entrada | ✅ `IngredientEntryRead` (201) | pendiente |
| POST | /inventory/orders/outbound | Registrar salida | ✅ `IngredientExitRead` (201) | pendiente |
| GET | /inventory/orders | Listar movimientos | ⚠️ `list[OrderRead]` | pendiente |
| GET | / | Estado de la API (`main.py`) | ❌ dict sin modelo | pendiente |

**Resumen de estado actual:** ✅ 16 · ⚠️ 12 · ❌ 4 (total 32 rutas).

## 2. Hallazgos por ruta

### 2.1 Auth

**POST /auth/login ✅**
- **Hoy:** `TokenResponse`, sin sobrante.
- **Entrada objetivo:** sin cambios (formulario de login).
- **Salida objetivo:** `TokenResponse` (`access_token`, `token_type`).
- **Por qué:** ya cumple el contrato.

**GET /auth/me ⚠️**
- **Hoy:** `MeResponse` devuelve `id`, `email`, `role` y `profile` (`ProfileResponse`). Dentro de `profile` sobran `id` y `user_id`.
- **Entrada objetivo:** sin entrada (usa token).
- **Salida objetivo:** `MeResponse`: `id`, `email`, `role`, `profile` (`ProfileRead`: `name`, `phone`, `address`).
- **Por qué:** se quitan `profile.id` y `profile.user_id`, que ningún código lee (ver NOTAS-COPILOT.md, verificación b). El `email` se permite aquí porque la vista de perfil lo usa.

**POST /auth/forgot-password, POST /auth/reset-password, POST /auth/change-password ✅**
- **Hoy:** `MessageResponse`, sin sobrante.
- **Entrada objetivo:** sin cambios.
- **Salida objetivo:** `MessageResponse` (`message`).
- **Por qué:** ya cumplen el contrato.

### 2.2 Users

**POST /users ⚠️**
- **Hoy:** `UserResponse` devuelve `id`, `email`, `is_active`, `role`, `created_at`.
- **Entrada objetivo:** `UserCreate` (sin cambios).
- **Salida objetivo:** `UserPublic`: `id`, `role`, `is_active`, `created_at`.
- **Por qué:** es una ruta de auth no autenticada, así que no debe devolver `email` ni contraseña. La verificación a confirma que el registro no lee ningún campo de la respuesta.

**GET /users ⚠️**
- **Hoy:** `list[UserResponse]`, incluye `email` de todos los usuarios.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** `list[UserListItem]`: `id`, `role`, `is_active`.
- **Por qué:** no hay consumidor de `email` en el listado, y exponerlo revela emails de otros usuarios.

**GET /users/{user_id} y PUT /users/{user_id} ⚠️**
- **Hoy:** `UserResponse`.
- **Entrada objetivo:** GET sin entrada. PUT mantiene `UserUpdate`.
- **Salida objetivo:** `UserPublic`: `id`, `role`, `is_active`, `created_at`.
- **Por qué:** mismo criterio que `POST /users`.

**DELETE /users/{user_id} ⚠️**
- **Hoy:** ya declara `status_code=204` y `response_class=Response`, pero no `response_model`.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** 204 sin body. Se declara `status_code=204` y `response_model=None` de forma explícita.
- **Por qué:** hacer explícito el contrato sin body.

### 2.3 Profiles

**GET /profiles/me y PUT /profiles/me ⚠️**
- **Hoy:** `ProfileResponse` devuelve `id`, `user_id`, `name`, `phone`, `address`.
- **Entrada objetivo:** GET sin entrada. PUT mantiene `ProfileUpdate`.
- **Salida objetivo:** `ProfileRead`: `name`, `phone`, `address`.
- **Por qué:** la vista de perfil lee solo esos tres campos (verificación b). Los tests que revisan `user_id` se actualizan (ver sección 4).

### 2.4 Suppliers

**GET /suppliers ⚠️**
- **Hoy:** `list[SupplierResponse]`, incluye `notes` y todos los campos.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** `list[SupplierListItem]`: `id`, `name`, `contact_email`, `country`, `categories`, `rate_per_unit`, `currency`, `status`, `updated_at`.
- **Por qué:** la lista muestra solo esos campos (verificación d). `notes` no se usa en el listado.

**POST /suppliers, GET /suppliers/{id}, PATCH /suppliers/{id}/rate y PATCH /suppliers/{id}/status ✅**
- **Hoy:** `SupplierResponse` completo.
- **Entrada objetivo:** `SupplierCreate` para POST; `RateUpdate` para PATCH rate; `StatusUpdate` para PATCH status; sin entrada para GET.
- **Salida objetivo:** `SupplierResponse` completo.
- **Por qué:** la vista de detalle y la confirmación de cambios sí necesitan el objeto completo. Las entradas ya están separadas.

**DELETE /suppliers/{id} ❌**
- **Hoy:** sin `response_model`.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** esquema de mensaje (`message`).
- **Por qué:** hoy la respuesta no está tipada; el esquema de mensaje la hace explícita.

### 2.5 Incidents (gestor)

**GET /api/incidents ⚠️**
- **Hoy:** `list[Incident]`, incluye `description` y `updated_at`.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** `list[IncidentListItem]`: `id`, `title`, `status`, `category`, `origin`, `branch`, `created_at`.
- **Por qué:** el listado no muestra `description` ni `updated_at` (verificación e).

**POST /api/incidents ✅**
- **Hoy:** `Incident` (201). La entrada `IncidentCreate` incluye `status`, y `create_incident` asigna `"open"` solo si viene vacío (verificación f).
- **Entrada objetivo:** `IncidentCreate`, sin cambios (incluye `status`).
- **Salida objetivo:** `Incident`.
- **Por qué:** el formulario del backoffice (`gestor-incidencias/nueva/page.tsx`) deja elegir el estado inicial a propósito, con el selector `incident-status`. `validate_incident` ya comprueba que el estado sea válido, así que se mantiene `status` en la entrada y no se quita.

**GET /api/incidents/{id} y PATCH /api/incidents/{id}/status ✅**
- **Hoy:** `Incident`.
- **Entrada objetivo:** GET sin entrada. PATCH con `IncidentStatusUpdate`.
- **Salida objetivo:** `Incident`.
- **Por qué:** la verificación e confirma que el PATCH reemplaza la fila completa con el objeto devuelto.

**GET /api/incidents/summary ❌**
- **Hoy:** sin `response_model`; devuelve un dict.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** `IncidentSummary`: `total`, `by_status`, `by_category`, `by_origin`, `by_branch`.
- **Por qué:** el contrato del resumen queda explícito.

**POST /api/incidents/analyze ❌**
- **Hoy:** sin `response_model`.
- **Entrada objetivo:** sin cambios.
- **Salida objetivo:** `AnalysisResponse`:
  - `metrics` (`AnalysisMetrics`): `total` (int), `valid` (int), `invalid` (int), `invalid_counts` (dict str→int), `category_counts` (dict str→int), `category_percentages` (dict str→float), `status_counts` (dict str→int), `status_percentages` (dict str→float), `closed_cases` (int), `scored_cases` (int), `average_score` (float), `score_counts` (dict con claves 1–5 → int).
  - `invalid_rules` (`list[InvalidRule]`): `code`, `label`.
- **Por qué:** `metrics` y `invalid_rules` son los únicos campos que devuelve el análisis. Las claves de `score_counts` son enteros en Python y se serializan como texto en JSON.

**GET /api/incidents/results/export ⚠️**
- **Hoy:** devuelve CSV (`text/csv`), sin `response_model`.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** CSV. Se declara `response_class` explícito para `text/csv` y `response_model=None`.
- **Por qué:** no es JSON, así que no aplica un modelo Pydantic.

### 2.6 Inventory

**GET /inventory/products, POST /inventory/products, GET /inventory/products/{ingredient_id} ✅**
- **Hoy:** `IngredientRead` (201 en POST).
- **Entrada objetivo:** `IngredientCreate` para POST; sin entrada para GET.
- **Salida objetivo:** `IngredientRead` (`id`, `name`, `sku`, `unit`, `category`, `country`, `current_stock`).
- **Por qué:** ya cumplen el contrato; las entradas y salidas están separadas.

**POST /inventory/orders/inbound ✅ y POST /inventory/orders/outbound ✅**
- **Hoy:** `IngredientEntryRead` y `IngredientExitRead`, con entradas separadas.
- **Entrada objetivo:** `IngredientEntryCreate` (inbound) e `IngredientExitCreate` (outbound), sin cambios.
- **Salida objetivo:** `IngredientEntryRead` e `IngredientExitRead`, sin cambios.
- **Por qué:** ya cumplen el contrato.

**GET /inventory/orders ⚠️**
- **Hoy:** `list[OrderRead]`, incluye `ingredient_id`, `ingredient_name`, `ingredient_sku`, `unit`, `quantity`, `location_id`, `supplier_name`, `reason`, `user_uuid`, `created_at`.
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** `OrderRead` sin `ingredient_id`. Se mantienen `id`, `order_type`, `ingredient_name`, `ingredient_sku`, `unit`, `quantity`, `location_id`, `supplier_name`, `reason`, `user_uuid` y `created_at`.
- **Por qué:** el frontend no usa `ingredient_id` y ya tiene `ingredient_name`, `ingredient_sku` y `unit`.

### 2.7 Main

**GET / ❌**
- **Hoy:** devuelve `{"message": "La API está funcionando."}` sin modelo (verificación g).
- **Entrada objetivo:** sin entrada.
- **Salida objetivo:** esquema simple con `message: str`.
- **Por qué:** no tiene consumidores, pero debe tipar la respuesta igual que el resto.

## 3. Registro de decisiones sobre relaciones

| Endpoint | Decisión | Motivo |
|---|---|---|
| GET /auth/me | Perfil anidado (`ProfileRead`) | La vista de perfil lee `profile.name`, `profile.phone` y `profile.address` en la misma respuesta. |
| GET /inventory/orders | Proyección plana del ingrediente (`ingredient_name`, `ingredient_sku`, `unit`), sin objeto anidado. `user_uuid` como texto, nunca el usuario completo. | Evita anidar objetos y no expone datos del usuario. |
| POST /inventory/orders/inbound y /outbound | Solo el ID del ingrediente en la respuesta | El cliente acaba de enviarlo; no hace falta devolver el objeto completo. |
| IDs de `OrderRead` | Pueden repetirse entre entradas y salidas. Se deja así; el frontend usa `order_type` + `id`. | Cambiar el ID tendría más impacto que el beneficio. |

## 4. Impacto en tests

- `services/api/tests/test_users.py`, `test_list_and_get_users_when_logged_in` (línea 24): revisa `email` en el listado. Se actualiza, porque `GET /users` ya no devuelve `email`.
- `services/api/tests/test_profiles.py` (líneas 14 y 27): revisan `response.json()["user_id"]`. Se actualizan, porque `ProfileRead` no tiene `user_id`.
- Los tests PUT de `test_users.py` (aprox. líneas 58–125) comprueban la base de datos y no la respuesta, así que no cambian.
- `services/api/tests/test_token.py` (líneas 24–28) revisa `id`, `email` y `profile.name` de `/auth/me`. Siguen siendo válidos.

## 5. Observaciones fuera de alcance

No se cambian en este proyecto.

- **Autenticación:** `routes/incident_manager.py` no exige autenticación en ninguna de sus 5 rutas. En `routes/incidents.py`, `analyze` y `export` sí la exigen. En `routes/inventory.py`, solo tienen autenticación los POST (`/products`, `/orders/inbound`, `/orders/outbound`); los GET (`/products`, `/products/{ingredient_id}`, `/orders`) son públicos.
- **Variable global:** `last_analysis` en `routes/incidents.py` guarda el resultado del análisis en memoria y lo usa el export. Se comparte entre usuarios y se pierde al reiniciar.
- **Talent pipeline tracker:** `uis/talent-pipeline-tracker/lib/api.ts` llama a `/records`, `/records/{id}` y `/records/{id}/notes`. Ninguna de esas rutas existe en `services/api`.
- **Estados desalineados:** el gestor de incidencias usa `open`, `in_progress`, `resolved` y `discarded` (`packages/shared/incident_manager/constants.py`). El analizador usa `OPEN`, `CLOSED` y `DISCARDED` (`packages/shared/incidents_analysis/analysis.py`).

## 6. Checklist final

- [ ] Todas las rutas en ✅
- [ ] Cada ruta con `response_model` explícito
- [ ] Entradas separadas de salidas
- [ ] Tests en verde
- [ ] 3 rutas probadas en `/docs`
