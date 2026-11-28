# Auditoría de rendimiento — Frontends de Brasaland

Auditoría de los dos frontends del monorepo: el **sitio corporativo** (`uis/website`, HTML + Tailwind) y el **backoffice** (`uis/backoffice`, Next.js). El ciclo seguido fue **medir → analizar → corregir → volver a medir**. Las correcciones aplicadas y su impacto están en [`REPORT.md`](./REPORT.md).

---

## 1. Cómo se midió

| Aspecto | Detalle |
| --- | --- |
| Herramienta | Lighthouse 13.5.0, desde las DevTools de Chrome |
| Entorno | GitHub Codespaces, con las URLs públicas de los puertos (`*.app.github.dev`) |
| Website | Servido en **modo producción** con `npm run start` (`http-server` **con caché**: `Cache: 3600 seconds`) |
| Backoffice | `npm run build` + `npm run start -p 3001` (build de producción de Next.js) |
| API | `uv run uvicorn main:app --port 8000` (necesaria para iniciar sesión y cargar datos) |
| Docker | **Apagado** durante las mediciones, porque levanta las apps en modo desarrollo (`npm run dev`) |
| Repeticiones | **3 ejecuciones por página y modo**; se toma la **mediana** |

**¿Por qué 3 ejecuciones?** En la primera medición del backoffice, dos ejecuciones seguidas sin cambiar el código dieron Performance 90 y 100. En Codespaces los resultados varían varios puntos de una ejecución a otra, así que una sola medición no es confiable. Con la mediana de 3 se descartan los valores atípicos.

### Páginas auditadas

| App | Página | Modo | Por qué esta página |
| --- | --- | --- | --- |
| website | `/` (home) | Desktop y Mobile | Es la página pública con más tráfico, y la que tiene más imágenes y contenido |
| backoffice | `/gestor-incidencias/resumen` | Desktop | Es la vista más parecida a un dashboard: 5 tarjetas KPI y varias listas con barras, todo cargado desde la API |

Se descartó auditar el **Analizador CSV** (`/incidencias`), que era la primera página que se abre en el backoffice, porque casi todo su contenido es texto estático y un botón para subir un archivo. No representa la carga de datos real del panel.

---

## 2. Puntuaciones iniciales (mediana de 3)

| App | Página | Modo | Performance | Accessibility | Best Practices | SEO |
| --- | --- | --- | --- | --- | --- | --- |
| website | `/` | desktop | 92 | 90 | 100 | 63 |
| website | `/` | mobile | 82 | 90 | 100 | 63 |
| backoffice | `/gestor-incidencias/resumen` | desktop | 100 | 96 | 100 | 60 |

### Métricas principales (mediana)

| App · modo | FCP | LCP | TBT | CLS | Speed Index |
| --- | --- | --- | --- | --- | --- |
| website · desktop | 1,1 s | 1,6 s | 0 ms | 0,001 | 1,2 s |
| website · mobile | 2,9 s | **3,9 s** 🔴 | 0 ms | 0 | 2,9 s |
| backoffice · desktop | 0,3 s | 0,5 s | 0 ms | 0 | 1,1 s |

### Las 3 ejecuciones de cada medición

| Medición | 1ª | 2ª | 3ª | Mediana |
| --- | --- | --- | --- | --- |
| website · desktop (Performance) | 88 | 94 | 92 | **92** |
| website · mobile (Performance) | 77 | 83 | 82 | **82** |
| backoffice · desktop (Performance) | 90 | 100 | 100 | **100** |

La 1ª ejecución del backoffice dio **Speed Index de 8,9 s** (frente a 1,0–1,1 s en las demás). Ver el problema 9.

**Capturas:** [`audit/before/`](./before/) — `website-home-desktop.png`, `website-home-mobile.png` y `backoffice-resumen-desktop.png`.

**Lectura inicial:** el punto débil es el **website en celular**. El contenido principal tarda **3,9 s** en verse, por encima del límite recomendado de 2,5 s. El backoffice ya rinde bien en Performance, y su margen de mejora está en Accessibility.

---

## 3. Problemas identificados y causa raíz

### Website

#### Problema 1 — Tailwind cargado desde el CDN bloquea el renderizado

- **Síntoma:** "Render-blocking requests" con **420 ms** de ahorro estimado; "Reduce unused JavaScript". FCP de 2,9 s y LCP de 3,9 s en mobile.
- **Causa raíz:** `index.html` y `application.html` cargaban Tailwind con `<script src="https://cdn.tailwindcss.com">`. Ese script no es una hoja de estilos ya lista: es un **programa que genera el CSS dentro del navegador** cada vez que se abre la página. Lee todo el HTML, arma las clases y recién entonces la página se puede dibujar. Mientras tanto, el navegador no muestra nada. En un celular con CPU y red más lentas, la demora se multiplica. La propia documentación de Tailwind indica que el CDN es para pruebas y no para producción.
- **Dirección de la corrección:** generar el CSS **una sola vez, antes** (Tailwind CLI) y enlazarlo como archivo estático.

#### Problema 2 — Imágenes más pesadas de lo necesario

- **Síntoma:** "Improve image delivery" con **737 KiB** de ahorro estimado (desktop, medición inicial). Incluso después de pedir formatos modernos, la foto del hero seguía pesando **475 KiB** en su versión de 1280 px, y Lighthouse sugería "aumentar el factor de compresión" en las 4 imágenes más pesadas.
- **Causa raíz:** las 9 URLs de imágenes vienen de Unsplash en **JPG** (sin `auto=format`, el servidor devuelve el formato más antiguo) y con calidad `q=80` en todas, incluso en fotos que se muestran semitransparentes (`opacity-50`, `opacity-60`, `opacity-20`), donde esa calidad no se aprecia.
- **Lo que ya estaba bien:** las imágenes tienen `width` y `height` (por eso el CLS es casi 0), las que están más abajo usan `loading="lazy"`, la del hero usa `fetchpriority="high"`, y el hero usa `<picture>` con versiones de 640, 1280 y 1920 px según la pantalla.
- **Dirección de la corrección:** pedir formatos modernos (`auto=format`, WebP/AVIF) y ajustar `q` según cuánto se ve cada foto.

#### Problema 3 — La hoja de Google Fonts bloquea el texto que define el LCP en mobile

- **Síntoma:** después de corregir los problemas 1 y 2, el LCP en mobile seguía en **~3,0 s**. "Render-blocking requests" mostraba la hoja de Google Fonts con **830 ms** en mobile.
- **Causa raíz:** el "LCP breakdown" indica que en celular el elemento más grande **no es una foto, sino un párrafo de texto del hero** (`p.text-brand-ivory/80...`). Por eso optimizar imágenes casi no movió el LCP en mobile. Ese texto espera a la hoja de estilos de Google Fonts, que se cargaba con un `<link rel="stylesheet">` normal y bloquea el primer dibujo. El parámetro `display=swap` ya estaba, pero solo actúa **después** de que esa hoja llega.
- **Dirección de la corrección:** cargar la hoja de fuentes sin bloquear (`preload` + `onload`), con un `<noscript>` como respaldo.

#### Problema 4 — Error 404 del favicon en la consola

- **Síntoma:** al sacar el CDN, Best Practices bajó de 100 a 96: "Browser errors were logged to the console" con `/favicon.ico 404`.
- **Causa raíz:** el sitio no tenía favicon. Los navegadores piden `/favicon.ico` automáticamente, y el servidor respondía 404. No es un problema que haya creado la migración: con el CDN, la primera ejecución también podía registrarlo, y se hizo visible al volver a medir.
- **Dirección de la corrección:** reutilizar el ícono de marca que ya existe en el backoffice (`app/icon.svg`) y declararlo con `<link rel="icon">`.

#### Problema 5 — Atributos ARIA inválidos y un selector que afectaba a toda la página

- **Síntoma:** Accessibility 90: "`[aria-*]` attributes do not match their roles" en `#lang-es`, `#lang-en`… **y en la etiqueta `<html>`**, que además tenía clases de botón (`text-brand-ochre`, `border-brand-ochre`).
- **Causa raíz (dos causas):**
  1. **Selector demasiado amplio.** El JavaScript del cambio de idioma hace `document.documentElement.dataset.lang = safeLang` (le pone `data-lang` al `<html>`) y después recorre `document.querySelectorAll('[data-lang]')` para actualizar "los botones". Ese selector también encuentra el `<html>`, así que el código lo trata como el botón activo: le agrega clases y atributos `aria-*`. El mismo selector se usaba para asignar el evento de clic, así que **cualquier clic en la página** ejecutaba la función de cambio de idioma.
  2. **Roles que se contradicen.** En `index.html`, los botones tienen `role="radio"` con `aria-checked` (correcto) y además `aria-pressed`, que no está permitido en un radio. En `application.html` pasaba lo inverso: botones sin `role="radio"` (botones de alternar, donde corresponde `aria-pressed`) con un `aria-checked` de más.
- **Dirección de la corrección:** usar el selector `button[data-lang]` y dejar un solo atributo de estado coherente con el rol de cada página.

#### Problema 6 — Texto ocre con poco contraste sobre fondos claros

- **Síntoma:** "Background and foreground colors do not have a sufficient contrast ratio" en 8 elementos: los títulos chicos en mayúsculas de cada sección ("NUESTRA HISTORIA", "CONTACTO"…) y la palabra en cursiva "de Brasaland".
- **Causa raíz:** el ocre de marca (`#C9A96E`) fue pensado para lucir sobre fondos **oscuros** (header, hero, Brasa Points), donde funciona bien. Pero también se usa para texto chico (`text-xs`, `text-sm`) sobre los fondos **claros** `bg-brand-ivory` y `bg-brand-beige`, donde el contraste cae a **~2:1**. Para texto de ese tamaño, WCAG exige 4,5:1.
- **Por qué no alcanza con oscurecer el ocre:** ese mismo color se usa sobre fondos oscuros. Si se oscurece en toda la paleta, empeora el contraste en esas zonas.
- **Dirección de la corrección:** agregar una variante oscura del ocre **solo para texto sobre fondos claros**.

#### Problema 7 — SEO 63: "Page is blocked from indexing"

- **Síntoma:** SEO 63 en website (y 60 en backoffice) con la directiva `x-robots-tag: noindex, nofollow`.
- **Causa raíz:** **no viene del código.** Es una cabecera HTTP que **GitHub Codespaces** agrega a todas sus URLs de puertos (`*.app.github.dev`) para que los buscadores no indexen entornos de prueba.
- **Evidencia:** pidiéndole la página directamente al servidor local, sin pasar por Codespaces, la cabecera no aparece:

  ```bash
  $ curl -I http://localhost:3000
  HTTP/1.1 200 OK
  cache-control: max-age=3600
  content-type: text/html; charset=UTF-8
  ...
  # (no hay ninguna cabecera x-robots-tag)
  ```

- **Conclusión:** no se corrige desde el código. Agregar un `<meta name="robots">` o un `robots.txt` no cambiaría la puntuación, porque la cabecera del proxy tiene prioridad, y sería un cambio superficial. En un dominio propio, esta penalización no existiría.

### Backoffice

#### Problema 8 — Logo "Brasaland" con poco contraste

- **Síntoma:** Accessibility 96: contraste insuficiente en `span.font-serif.text-xl.font-semibold.tracking-wide.text-bo-logo` y en el `aside` del menú que lo contiene.
- **Causa raíz:** el logo usa el ocre original `#F2A65A` sobre fondo blanco, con un contraste de **~2,2:1**. Es `text-xl` (20 px) con `font-semibold`, así que WCAG lo trata como texto normal y exige 4,5:1. La guía de diseño del backoffice pide contraste 4,5:1, así que el logo no cumplía la propia regla del proyecto.
- **Matiz:** WCAG **exime a los logotipos** de este requisito. Lighthouse lo marca porque el logo está hecho con texto común (`<span>Brasaland</span>`), y la herramienta no puede saber que es un logo. Igual se corrige, porque mejora la legibilidad del menú.
- **Dirección de la corrección:** pasar el logo a `font-bold`. Con 20 px en negrita, WCAG lo considera "texto grande", que solo exige 3:1. Eso permite un naranja más vivo en lugar de oscurecerlo demasiado.

#### Problema 9 — Arranque en frío y retraso en el renderizado del título

- **Síntoma:** la 1ª medición del backoffice dio Speed Index **8,9 s** y Performance 90. Las siguientes, 1,0–1,1 s y 100. En otra ejecución, el "LCP breakdown" mostró que el título `h1` tenía **5,36 s de "Element render delay"**, con un TTFB de solo 190 ms.
- **Causa raíz:** el HTML llega rápido, pero el contenido de la página aparece recién cuando el cliente verifica la sesión (`/auth/me`) y recibe los datos de la API. La primera petición después de levantar la API es mucho más lenta (**arranque en frío**: conexión a la base de datos, carga inicial). Esto es lo que vive el primer usuario del día cuando dice que "el panel va lento", aunque la puntuación de Performance sea alta.
- **Decisión:** **se documenta, pero no se corrige en esta auditoría.** Resolverlo implicaría cambiar cómo se protege la ruta y cómo se cargan los datos (por ejemplo, hacer la verificación de sesión en el servidor o mostrar un esqueleto de carga), y eso es un cambio de arquitectura que la consigna pide evitar.

### Otros hallazgos menores (no corregidos)

| Hallazgo | Por qué no se corrige ahora |
| --- | --- |
| "No compression applied" (website) | `http-server` no comprime las respuestas por su cuenta. Un hosting real (Vercel, Netlify, un proxy con gzip/brotli) lo hace automáticamente. |
| Foto del plato algo borrosa en pantallas Retina | Se pide con `w=600` y se muestra a ~550 px; en pantallas 2x necesitaría ~1100 px. Es calidad visual, no rendimiento (corregirlo agrega peso). Requiere `srcset` 1x/2x. |
| "Legacy JavaScript" (14 KiB, backoffice) | Polyfills que agrega el build de Next.js. Cambiarlo implica tocar la configuración de compilación. |

---

## 4. Análisis de código duplicado (candidatos a refactor)

### Candidato A — Configuración de Tailwind duplicada (website) ✅ resuelto

- **Dónde:** un `<script>` con `tailwind.config = { ... }` dentro de `index.html` **y** otro dentro de `application.html`.
- **Por qué es un problema:** las dos copias se habían **desincronizado**. Usaban los mismos nombres de color con valores distintos, así que `bg-brand-ochre` era un color en la home y otro en el formulario:

  | Color | `index.html` | `application.html` |
  | --- | --- | --- |
  | ivory | `#FDF8F0` | `#F5F0EB` |
  | beige | `#F5EDE0` | `#EDE5DC` |
  | cream | `#F0E8D8` | `#E8DDD2` |
  | charcoal | `#2A2A2A` | `#2C2724` |
  | darkbrown | `#1A1410` | `#1C1816` |
  | earth | `#8B7355` | `#6B5A4E` |
  | ochre | `#C9A96E` | `#C6974A` |
  | gold | `#B8860B` | `#B8863C` |
  | warmgray | `#6B6258` | `#8C8279` |

  Además, `application.html` tenía la animación `stepFadeIn`, que solo existía ahí.
- **Abstracción:** un único `uis/website/tailwind.config.js` con la paleta de la home (la página principal) más la animación del formulario. Se implementó junto con la migración a la Tailwind CLI (problema 1).

### Candidato B — Logo del backoffice repetido en 5 archivos ✅ extraído

- **Dónde:** la misma combinación de clases `font-serif text-xl font-semibold tracking-wide text-bo-logo` y el texto "Brasaland", copiada en:
  - `app/(authenticated)/layout.tsx` (como `<span>`, en el menú)
  - `app/login/page.tsx`, `app/register/page.tsx`, `app/forgot-password/page.tsx` y `app/reset-password/page.tsx` (como `<p className="mb-2 ...">`)
- **Por qué es candidato:** la propia corrección del problema 8 lo demostró. Para pasar el logo a negrita hubo que **modificar 5 archivos**, y es fácil que en un cambio futuro uno quede distinto a los demás.
- **Abstracción:** componente `uis/backoffice/components/BrandLogo.tsx`:

  ```tsx
  type BrandLogoProps = {
    as?: "p" | "span";   // "p" por defecto
    className?: string;  // clases extra, por ejemplo "mb-2"
  };
  ```

  Uso: `<BrandLogo as="span" />` en el menú y `<BrandLogo className="mb-2" />` en las 4 páginas de acceso.

### Candidato C — Tarjeta de las páginas de acceso (backoffice) 📝 propuesto

- **Dónde:** `login`, `register`, `forgot-password` y `reset-password`. En `login/page.tsx` la estructura es: contenedor centrado → tarjeta blanca (`rounded-[18px] border border-bo-border bg-bo-surface p-6 shadow-sm sm:p-8`) → logo → `h1` → párrafo de descripción → formulario. El logo aparece en la misma posición en las otras tres páginas.
- **Por qué es candidato:** cualquier ajuste visual a las pantallas de acceso (bordes, espaciado, sombra) hoy hay que repetirlo en 4 archivos.
- **Abstracción propuesta:** `<AuthCard title="Iniciar sesión" description="...">{formulario}</AuthCard>`.
- **Por qué no se implementó ahora:** toca la estructura de 4 páginas con formularios y lógica de autenticación, con más riesgo de regresiones. Se deja como siguiente paso, después de confirmar archivo por archivo que la estructura es idéntica.

### Candidato D — Selector de idioma duplicado en los dos HTML (website) 📝 propuesto

- **Dónde:** el HTML de los botones ES/EN y la función de cambio de idioma están copiados en `index.html` y `application.html`.
- **Por qué es candidato:** igual que con la configuración de Tailwind, las dos copias **se separaron**. Una usa `role="radio"` + `aria-checked` y la otra botones de alternar con `aria-pressed`, y las dos compartían el bug del selector `[data-lang]` (problema 5). Cada bug hay que corregirlo dos veces.
- **Abstracción propuesta:** mover la lógica a un archivo compartido (`uis/website/lang.js`) cargado por las dos páginas, con un único patrón de accesibilidad.

---

## 5. Herramientas de apoyo

- **Skills de agente (`core-web-vitals`, `performance`, `web-perf`):** **no se instalaron**, porque eran opcionales. El análisis se hizo leyendo los diagnósticos de Lighthouse ("LCP breakdown", "Render-blocking requests", "Improve image delivery", "Network dependency tree") y revisando el código.
- **GitHub Copilot (modo Agent):** se usó para aplicar los cambios, con prompts que indicaban contexto, tarea, contenido exacto y restricciones ("no modifiques otros archivos"). Cada cambio se verificó en el archivo real (`grep`, `sed`, `git show --stat`), porque en dos ocasiones el resumen de Copilot mostraba URLs o etiquetas que parecían rotas y en el archivo estaban bien.
