# Website

Sitio público de Brasaland (Hito 1). HTML estático servido con [http-server](https://www.npmjs.com/package/http-server).

## Con Docker

Desde la raíz del repo:

```bash
docker compose up --build
```

El sitio queda en http://localhost:3000. La guía completa está en [docs/DOCKER.md](../../docs/DOCKER.md).

## Sin Docker

1. Entra a la carpeta:

```bash
cd uis/website
```

2. Instala las dependencias:

```bash
npm install
```

3. Arranca el servidor:

```bash
npm run dev -- -p 3000
```

4. Abre http://localhost:3000.

## Estilos con Tailwind CLI

El sitio ya no carga Tailwind desde el CDN. Usa la Tailwind CLI v3 para generar el CSS antes de servir el sitio.

**Por qué:** el CDN genera el CSS en el navegador de cada visitante y bloquea el renderizado. La CLI lo genera una sola vez, antes de publicar, e incluye solo las clases que se usan. El detalle y las mediciones están en [audit/AUDIT.md](../../audit/AUDIT.md) y [audit/REPORT.md](../../audit/REPORT.md).

**Archivos:**

- `tailwind.config.js`: paleta de marca (colores `brand-*`), fuentes y animaciones. Es la única fuente de verdad, así que no hace falta volver a poner la configuración de Tailwind dentro de los HTML.
- `src/input.css`: punto de entrada con las directivas de Tailwind. No agregues CSS propio aquí.
- `dist/output.css`: CSS generado. No lo edites a mano. Está ignorado por git.

**Scripts:**

- `npm run build`: genera `dist/output.css`.
- `npm run dev`: genera el CSS y sirve el sitio sin caché. Es el que usa Docker.
- `npm run start`: sirve el sitio en modo producción, con caché, en el puerto 3000. Úsalo para medir con Lighthouse. No regenera el CSS, así que corre antes `npm run build`.

> **Importante:** si agregas o cambias clases de Tailwind en los HTML, vuelve a ejecutar `npm run build` para que `dist/output.css` se actualice. Por ejemplo, la clase `text-brand-ochredeep` no aparece en el CSS hasta que haces el build.
