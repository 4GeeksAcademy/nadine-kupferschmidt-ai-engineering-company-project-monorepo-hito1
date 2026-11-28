# Informe de mejoras de rendimiento — Frontends de Brasaland

Este informe resume las correcciones aplicadas a partir del análisis de [`AUDIT.md`](./AUDIT.md) y su impacto medido con Lighthouse. Se usó el mismo método que en la medición inicial: modo producción, **3 ejecuciones por medición y la mediana**.

---

## 1. Resultado final

| App | Página | Modo | Performance | Accessibility | Best Practices | SEO |
| --- | --- | --- | --- | --- | --- | --- |
| website | `/` | desktop | 92 → **97** (+5) | 90 → **100** (+10) | 100 → 100 | 63 → 63 |
| website | `/` | mobile | 82 → **94** (+12) | 90 → **100** (+10) | 100 → 100 | 63 → 63 |
| backoffice | `/gestor-incidencias/resumen` | desktop | 100 → 100 | 96 → **100** (+4) | 100 → 100 | 60 → 60 |

### Métricas principales

| App · modo | Métrica | Antes | Después | Diferencia |
| --- | --- | --- | --- | --- |
| website · mobile | **LCP** | 3,9 s | **2,8 s** | **−1,1 s** |
| website · mobile | FCP | 2,9 s | 2,1 s | −0,8 s |
| website · mobile | Speed Index | 2,9 s | 2,1 s | −0,8 s |
| website · mobile | CLS | 0 | 0 | = |
| website · desktop | LCP | 1,6 s | 1,2 s | −0,4 s |
| website · desktop | FCP | 1,1 s | 0,8 s | −0,3 s |
| website · desktop | CLS | 0,001 | 0,014 | +0,013 (sigue < 0,1) |
| backoffice · desktop | LCP | 0,5 s | 0,6 s | +0,1 s (variación normal) |
| backoffice · desktop | Speed Index | 1,1 s | 0,5 s | −0,6 s |
| backoffice · desktop | CLS | 0 | 0,012 | +0,012 (sigue < 0,1) |

**Capturas:** [`audit/before/`](./before/) y [`audit/after/`](./after/), con los mismos nombres de archivo.

**SEO sin cambios, a propósito:** la penalización viene de la cabecera `x-robots-tag: noindex, nofollow` que agrega GitHub Codespaces, no del código. Está demostrado con `curl` en el problema 7 de `AUDIT.md`. Por eso no se aplicó ningún cambio "cosmético" para subir esa puntuación.

---

## 2. Correcciones aplicadas (una por commit)

Cada corrección se aplicó en un commit propio y se volvió a medir antes de pasar a la siguiente.

### Website

| # | Corrección | Problema (`AUDIT.md`) | Archivos |
| --- | --- | --- | --- |
| 0 | Script `start` para servir el sitio en modo producción, con caché | Requisito de medición | `uis/website/package.json` |
| 1 | **Migración de Tailwind del CDN a la Tailwind CLI v3** y configuración unificada | 1 y candidato A | `tailwind.config.js`, `src/input.css`, `package.json`, `index.html`, `application.html` |
| 2 | Favicon de Brasaland | 4 | `favicon.svg`, `index.html`, `application.html` |
| 3 | Imágenes de Unsplash en formatos modernos (`auto=format`) | 2 | `index.html` |
| 4 | Atributos ARIA del selector de idioma y selector `button[data-lang]` | 5 | `index.html`, `application.html` |
| 5 | Color `ochredeep` (`#8F6000`) para texto sobre fondos claros | 6 | `tailwind.config.js`, `index.html` |
| 6 | Calidad de imagen según visibilidad (`q=60` con opacidad reducida, `q=70` con opacidad completa) | 2 | `index.html` |
| 7 | Google Fonts sin bloquear el renderizado (`preload` + `onload` + `<noscript>`) | 3 | `index.html`, `application.html` |

**Detalle de la corrección 1.** `npm run build` genera `dist/output.css` (**23 KB**, minificado, con solo las clases que se usan) y los HTML lo enlazan con un `<link>`. La carpeta `dist/` está ignorada por git porque es un archivo generado. Para que Docker siga funcionando sin tocar su configuración, el script `dev` ahora hace `npm run build && http-server . -c-1`.

**Detalle de la corrección 5.** El ocre original (`#C9A96E`) se mantiene en los fondos oscuros, donde contrasta bien. Sobre fondos claros, el nuevo `brand-ochredeep` llega a ~5,2:1 sobre ivory y ~4,7:1 sobre beige, por encima del 4,5:1 requerido. Es la misma familia de dorado, en una variante más oscura.

### Backoffice

| # | Corrección | Problema (`AUDIT.md`) | Archivos |
| --- | --- | --- | --- |
| 8 | Logo en `font-bold` + color `#DC7414` (antes `#F2A65A`) | 8 | `app/globals.css` + los 5 archivos con el logo |
| 9 | **Refactor: componente compartido `BrandLogo`** | Candidato B | `components/BrandLogo.tsx` + 5 archivos que lo usan |

**Detalle de la corrección 8.** Se probaron tres tonos: `#A85E16` (≈4,9:1, demasiado apagado), `#BA5A00` (≈4,6:1) y, finalmente, `#DC7414` en negrita. Con 20 px en negrita, el logo cuenta como "texto grande" para WCAG, que exige 3:1, y `#DC7414` llega a ≈3,2:1. Así el logo cumple la norma y mantiene un naranja vivo.

---

## 3. Impacto de cada corrección

### Website · mobile (mediana de 3 en cada paso)

| Después de… | Performance | Accessibility | FCP | LCP | Speed Index |
| --- | --- | --- | --- | --- | --- |
| Estado inicial | 82 | 90 | 2,9 s | 3,9 s | 2,9 s |
| Tailwind CLI (+ favicon) | **91** | 90 | 2,1 s | **3,2 s** | 2,1 s |
| Imágenes `auto=format` | 93 | 90 | 2,0 s | 2,9 s | 2,0 s |
| ARIA + contraste + calidad de imagen | 93 | **100** | 2,1 s | 3,0 s | 2,1 s |
| Google Fonts sin bloqueo | **94** | 100 | 2,1 s | **2,8 s** | 2,1 s |

### Website · desktop (mediana de 3, salvo donde se indica)

| Después de… | Performance | Accessibility | Best Practices | LCP |
| --- | --- | --- | --- | --- |
| Estado inicial | 92 | 90 | 100 | 1,6 s |
| Tailwind CLI (1 sola ejecución) | 96 | 90 | **96** ⚠️ | 1,1 s |
| Favicon | 95 | 90 | **100** | 1,4 s |
| ARIA + contraste + calidad de imagen | 97 | **100** | 100 | 1,1 s |
| Google Fonts sin bloqueo (final) | **97** | 100 | 100 | 1,2 s |

La bajada de Best Practices a 96 después de la migración se debió al error 404 del favicon (problema 4), que se corrigió en el commit siguiente.

### Peso de las imágenes (desktop, "Improve image delivery")

| Momento | Ahorro estimado restante |
| --- | --- |
| Inicial | 737 KiB |
| Con `auto=format` | 356 KiB |
| Con `q` ajustado por visibilidad | 258 KiB |

La foto del hero (versión de 1280 px) pasó de **475 KiB a 404 KiB**. En celular, el hero se descarga en su versión de 640 px (≈148 KiB).

### Backoffice · desktop

| Después de… | Performance | Accessibility | Best Practices | SEO |
| --- | --- | --- | --- | --- |
| Estado inicial | 100 | 96 | 100 | 60 |
| Contraste del logo | 100 | **100** | 100 | 60 |
| Refactor `BrandLogo` (final) | 100 | 100 | 100 | 60 |

El refactor no cambió las puntuaciones, como era de esperar: es una mejora de **mantenibilidad**, no de rendimiento. Lo importante es que no introdujo regresiones.

---

## 4. ¿Qué tuvo mayor impacto?

1. **La migración de Tailwind del CDN a la CLI fue, por lejos, la corrección más importante.** Por sí sola subió Performance mobile de 82 a 91 y bajó el LCP de 3,9 a 3,2 s. Atacó la causa principal: un script que generaba el CSS dentro del navegador antes de poder mostrar la página. Además, eliminó la configuración duplicada que había hecho que la home y el formulario tuvieran colores de marca distintos.

2. **Las imágenes redujeron mucho el peso, pero movieron poco el LCP en mobile.** Lighthouse las marcaba con el mayor ahorro en KiB, pero el "LCP breakdown" mostró que en celular el elemento LCP es un **texto** del hero, no una foto. Aun así, la mejora es real para los usuarios: la página descarga cientos de KiB menos, algo que se nota en planes de datos móviles.

3. **Cargar Google Fonts sin bloquear fue una mejora pequeña** (LCP mobile 3,0 → 2,8 s), casi dentro del margen de variación, pero con un efecto visible: las 3 ejecuciones salieron más parejas y el CLS se mantuvo en 0. Se conservó porque no empeora nada.

4. **Accesibilidad:** las correcciones de ARIA y contraste llevaron las dos apps a **100**. La de ARIA además corrigió un bug funcional: un selector que trataba la etiqueta `<html>` como si fuera un botón de idioma y ejecutaba el cambio de idioma con cualquier clic en la página.

**Lección principal:** el diagnóstico con más KiB de ahorro (imágenes) no fue el que más mejoró la experiencia. Lo que más pesaba era **lo que bloqueaba el primer dibujo** (el CDN de Tailwind). Por eso convenía medir después de cada cambio en lugar de aplicar todo junto.

---

## 5. Verificación de regresiones

| Verificación | Resultado |
| --- | --- |
| Website: revisión visual de la home y el formulario después de la migración a la CLI | ✅ Se ve igual. El formulario adoptó la paleta unificada de la home, que fue un cambio intencional. |
| Website: cambio de idioma ES/EN en las dos páginas | ✅ Funciona y marca el botón activo |
| Website: animación de los pasos del formulario (`stepFadeIn`) | ✅ Se conserva en `tailwind.config.js` |
| Website: fotos después de bajar la calidad | ✅ Sin pérdida visible |
| Website con Docker (`docker compose up --build`) | ✅ El contenedor ejecuta `npm run build`, genera `dist/output.css` y sirve el sitio con CSS y favicon |
| Backoffice: `npm run build` después del refactor | ✅ Compila y pasa la verificación de TypeScript sin errores |
| Backoffice: logo en el menú, `/login`, `/register` y `/forgot-password` | ✅ Se ve igual que antes del refactor |
| CLS | ✅ Se mantiene muy por debajo de 0,1 en todas las páginas |

---

## 6. Limitaciones de la medición

- **Variabilidad de Codespaces:** el mismo código dio, por ejemplo, 81 y 96 en desktop. Por eso todas las cifras son medianas de 3 ejecuciones.
- **SEO:** limitado por la cabecera `noindex` del entorno, como se explica arriba.
- **Compresión:** `http-server` no comprime las respuestas. En un hosting real, el documento HTML (~43 KiB) y el CSS se servirían comprimidos.
- **Arranque en frío del backoffice:** la primera carga después de levantar la API puede tardar varios segundos (Speed Index de 8,9 s en la medición inicial). Las puntuaciones finales reflejan la API ya "despierta".

---

## 7. Próximos pasos recomendados

| Prioridad | Mejora | Motivo |
| --- | --- | --- |
| Alta | Verificación de sesión del backoffice en el servidor, o esqueleto de carga | Atacar el retraso de renderizado del `h1` y el arranque en frío (problema 9 de `AUDIT.md`) |
| Media | Extraer `AuthCard` en el backoffice | Candidato C: estructura repetida en 4 páginas de acceso |
| Media | Mover el selector de idioma a `lang.js` | Candidato D: lógica duplicada que ya se desincronizó una vez |
| Media | Servir las fuentes desde el propio sitio y cargar solo los pesos que se usan | Lo que hoy más limita el LCP mobile |
| Baja | `srcset` 1x/2x para la foto del plato | Se ve algo borrosa en pantallas Retina |
| Baja | Desplegar en un hosting con compresión | Elimina "No compression applied" y la penalización de SEO del entorno |
