# Secretaria · bot de Telegram

Tu secretaria virtual en Telegram. Le escribes cualquier cosa (un piso, un enlace, una peli de Netflix, una cita) y la guarda en la sección adecuada. Si pones una hora en el texto, te avisa a esa hora.

Solo usa la biblioteca estándar de Python 3.9+. No hay que instalar nada.

## 1. Crear el bot (2 minutos)

1. En Telegram, busca **@BotFather** y envía `/newbot`.
2. Elige un nombre y un usuario terminado en `bot`.
3. Copia el **token** que te da (formato `123456:ABC...`). Es una contraseña: no lo subas a ningún repositorio.

## 2. Ejecutarlo

```bash
export TELEGRAM_TOKEN="123456:ABC..."     # el token de BotFather
export SECRETARIA_TZ="Europe/Madrid"      # tu zona horaria
python3 bot.py
```

Escribe `/start` a tu bot. El primer chat que escribe queda como **dueño** y el bot ignora a cualquier otra persona. Para fijarlo desde el principio, pon también `TELEGRAM_OWNER_ID` con tu chat id.

Las notas se guardan en `secretaria_data.json` junto al script (o donde indiques con `SECRETARIA_DATA`).

## 3. Dejarlo funcionando 24/7

Los avisos solo llegan si el script está corriendo. Opciones:

- **Un PC o Raspberry Pi encendido** en casa: basta con el comando de arriba.
- **Un servidor o VPS barato**, con systemd. Ejemplo de `/etc/systemd/system/secretaria.service`:

```ini
[Unit]
Description=Secretaria Telegram bot
After=network-online.target

[Service]
WorkingDirectory=/opt/secretaria-bot
Environment=TELEGRAM_TOKEN=123456:ABC...
Environment=SECRETARIA_TZ=Europe/Madrid
ExecStart=/usr/bin/python3 /opt/secretaria-bot/bot.py
Restart=always
User=secretaria

[Install]
WantedBy=multi-user.target
```

Luego: `sudo systemctl enable --now secretaria`.

## Uso

Escribe normal, por ejemplo:

- `Piso en Carabanchel https://...` → 🔗 Enlaces (sin hora, solo se guarda)
- `Cita médico mañana 10:00` → 📅 Citas con aviso mañana a las 10:00
- `Revisar correo en 2 horas` → aviso dentro de 2 horas
- `Renovar seguro 2026-12-20 09:00` → aviso ese día
- `Pagar luz 15/12 10:00` → aviso el 15 de diciembre

Comandos: `/hoy`, `/todo`, `/tareas`, `/citas`, `/pisos`, `/ver`, `/enlaces`, `/notas`, `/buscar texto`, `/hecho ID`, `/borrar ID`, `/mover ID sección`, `/ayuda`.

El ID es el número `#` que aparece al guardar o al listar.

## Tests

```bash
python3 -m unittest -v test_bot.py
```

## Modo gratis: GitHub Actions (recomendado)

El bot corre en la nube de GitHub cada 5 minutos (`.github/workflows/secretaria-bot.yml`). No necesita tu ordenador ni tarjeta de crédito. Los avisos pueden llegar con 5–15 minutos de retraso.

Las notas se guardan **cifradas** en `secretaria-bot/data.json.enc`, porque el repositorio es público.

**Configuración (una vez):**

1. En GitHub: *Settings → Secrets and variables → Actions → New repository secret*. Crea:
   - `TELEGRAM_TOKEN`: el token de @BotFather.
   - `DATA_KEY`: una contraseña larga que elijas tú (guárdala; sin ella no se pueden leer las notas).
   - `TELEGRAM_OWNER_ID` (opcional): tu chat id. Si no lo pones, el primero que escriba al bot queda como dueño.
2. El workflow solo se ejecuta desde la rama principal (`main`). Hay que fusionar la rama con `main`.
3. Escribe `/start` a tu bot. Para probar sin esperar 5 minutos: pestaña *Actions → Secretaria bot → Run workflow*.

Si cambias de contraseña `DATA_KEY`, las notas guardadas dejan de poder leerse.
