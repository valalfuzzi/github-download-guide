**Español** · [English](README.md)

![github-download-guide](assets/banner.png)

# Guía de descarga para GitHub

Convierte un repo de GitHub que trae una app de escritorio en capturas marcadas que le muestran a cualquier principiante qué archivo descargar.

## El problema que resuelve

Compartes una app gratis que vive en GitHub y la gente se pierde. Hacen clic en el botón verde **Code**, descargan el código fuente y no lo pueden abrir. O llegan a un release con doce archivos y no saben cuál es el suyo. Explicarlo con capturas a mano lleva su rato, y hay que repetirlo con cada app.

## Cómo instalarlo

Necesitas Python 3.9 o más nuevo y Node.js.

1. Descarga este repo y abre una terminal en su carpeta.
2. Instala lo que necesita:
   ```bash
   pip install -r requirements.txt
   npm install -g firecrawl-cli
   ```
3. Conecta [Firecrawl](https://www.firecrawl.dev) una vez con `firecrawl login`. O copia `.env.example` en un archivo nuevo llamado `.env` y pega tu llave después de `FIRECRAWL_API_KEY=`.

**Sabrás que funcionó cuando** `python download_guide.py --demo --lang es` cree tres imágenes en `out/demo/`. La demo usa una página de mentira, así que no necesita llave.

## Cómo se usa

```bash
python download_guide.py https://github.com/DUEÑO/REPO --lang es  # etiquetas en español
python download_guide.py https://github.com/DUEÑO/REPO            # etiquetas en inglés
```

Te quedan tres imágenes en `out/<repo>/` (empiezan con `es-` o `en-`), y el README del repo para que escribas la parte de «qué es»:

- `es-repo-page.png`: el botón verde **Code** tachado y **Releases** marcado.
- `es-release-page.png`: todos los archivos del último release apagados y tachados, menos el instalador de Mac (.dmg) y el de Windows (.msi o .exe), con las etiquetas «¿Tienes Mac? Este» y «¿Tienes Windows? Este».
- `es-closeup.png`: un zoom a esos dos archivos para que el nombre se lea bien.

Si el repo no tiene un release con instalador para Mac o Windows, te dice que el formato no aplica y se detiene antes de tomar capturas.

Si usas [Claude Code](https://claude.com/claude-code), corre `/download-guide <link> es` y además te escribe el texto de la guía paso a paso a partir del README del repo.

Para usar tus propios colores, cambia `PALETTE` al principio de `download_guide.py`.

## Así se ve

![Una página de release con los instaladores de Mac y Windows marcados y los demás archivos tachados](assets/example-es.png)

*Hecha con `--demo` sobre una página de mentira. La app y los nombres de archivo son inventados.*

**Es seguro porque** solo lee páginas públicas de GitHub y guarda imágenes en la carpeta `out/` de tu computadora. No inicia sesión en ningún lado, no publica nada y no toca tus archivos. Tu llave de Firecrawl se queda en el login de Firecrawl o en `.env`, nunca en el código. Cada repo gasta dos consultas de Firecrawl, y un segundo idioma reutiliza las mismas.

<details>
<summary>Detalles técnicos</summary>

- **Stack:** Python 3.9+, Pillow y el CLI de Firecrawl.
- **Cómo funciona:** la API pública de GitHub lista los archivos del último release y elige un instalador por sistema (Mac: .dmg universal, luego Apple silicon; Windows: .msi x64, luego .exe x64; nunca portables, ARM ni 32 bits salvo que no haya otra cosa). Después Firecrawl abre la página del repo y la del release, corre un script corto que dice dónde está cada botón y cada fila, y toma la captura. Pillow dibuja sobre esas posiciones exactas.
- **Caché:** las capturas y posiciones se guardan en `out/<repo>/.capture/`. Usa `--fresh` para tomar nuevas.
- **Limitaciones:** lee el último release completo, así que un repo que solo tiene pre-releases cuenta como «sin release». Si GitHub cambia el diseño de su página, el script de posiciones puede necesitar un ajuste. La API de GitHub permite 60 consultas por hora sin token; cada corrida usa dos.
- **Pruebas:** `python -m unittest discover -s tests` (sin internet, dibuja sus propias imágenes de prueba).

</details>

## Preguntas

- Lo comparto tal cual: abre un issue y lo reviso cuando pueda.
- Licencia MIT.

## Más herramientas así

Publico herramientas gratis como esta en mi newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com).

## Quién lo hizo

Lo hice yo, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), consultora de Notion y arquitecta de sistemas con IA en [Nerd Heart](https://nerdheart.net). Si quieres algo así para tu negocio, o tienes una idea para mejorarlo, escríbeme a [team@nerdheart.net](mailto:team@nerdheart.net) o pasa por [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
