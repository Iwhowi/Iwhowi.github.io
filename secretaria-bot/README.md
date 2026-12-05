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
