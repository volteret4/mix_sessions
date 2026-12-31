# Mix Sessions

Web para escuchar sesiones de DJ grabadas con Mixxx, con su tracklist sincronizado: tema, sello, año, género y portada de lo que suena en cada momento.

**[Instalación](#instalación)** · **[Uso](#uso)** · [Documentación](https://volteret4.github.io/docs/proyectos/mix_sessions/)

## Instalación

La web es estática:

```bash
git clone https://github.com/volteret4/mix_sessions.git && cd mix_sessions
```

```bash
python3 -m http.server 8000
```

Se abre en <http://localhost:8000>. Para publicar tus propias sesiones haz un fork, activa GitHub Pages y ten instalados `ffmpeg`, `jq` y `gh`; las dependencias de Python van en `requirements.txt`.

## Uso

**Versión pública:** <https://volteret4.github.io/mix_sessions/>. Elige una sesión y pulsa un tema para saltar a él. Se pueden filtrar por etiqueta.

Para quien publica:

| Orden | Qué hace |
|---|---|
| `./publish.sh grabacion.flac "Título" [PODCAST\|AWAKENINGS\|DJ]` | Convierte a MP3, lo sube como release, copia el `.cue` y hace push |
| `python3 enrich.py sessions/X.cue` | Añade género, sello, año y portada a cada tema |
| `python3 completar.py --sin-push` | Completa lo que falte con Discogs |
| `python3 editor.py` | Editor local de títulos y etiquetas, en <http://127.0.0.1:8796> |
