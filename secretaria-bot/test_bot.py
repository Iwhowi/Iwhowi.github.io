import datetime as dt
import os
import tempfile
import unittest

os.environ["SECRETARIA_DATA"] = os.path.join(tempfile.mkdtemp(), "test.json")

import bot  # noqa: E402

NOW = dt.datetime(2026, 12, 5, 12, 0, tzinfo=bot.ZONE)


class ParseTests(unittest.TestCase):
    def test_manana_con_hora(self):
        when, text = bot.parse_when("Cita médico mañana 10:00", NOW)
        self.assertEqual(when, dt.datetime(2026, 12, 6, 10, 0, tzinfo=bot.ZONE))
        self.assertEqual(text, "Cita médico")

    def test_relativo_horas(self):
        when, text = bot.parse_when("Revisar correo en 2 horas", NOW)
        self.assertEqual(when, NOW + dt.timedelta(hours=2))
        self.assertEqual(text, "Revisar correo")

    def test_fecha_iso_con_hora(self):
        when, text = bot.parse_when("Renovar seguro 2026-12-20 09:00", NOW)
        self.assertEqual(when, dt.datetime(2026, 12, 20, 9, 0, tzinfo=bot.ZONE))
        self.assertEqual(text, "Renovar seguro")

    def test_dia_mes(self):
        when, text = bot.parse_when("Pagar luz 15/12 10:00", NOW)
        self.assertEqual(when, dt.datetime(2026, 12, 15, 10, 0, tzinfo=bot.ZONE))
        self.assertEqual(text, "Pagar luz")

    def test_hora_futura_hoy(self):
        when, _ = bot.parse_when("Llamar 18:30", NOW)
        self.assertEqual(when, dt.datetime(2026, 12, 5, 18, 30, tzinfo=bot.ZONE))

    def test_hora_pasada_pasa_a_manana(self):
        when, _ = bot.parse_when("Llamar 10:00", NOW)
        self.assertEqual(when, dt.datetime(2026, 12, 6, 10, 0, tzinfo=bot.ZONE))

    def test_a_las(self):
        when, text = bot.parse_when("Dentista hoy a las 17", NOW)
        self.assertEqual(when, dt.datetime(2026, 12, 5, 17, 0, tzinfo=bot.ZONE))
        self.assertEqual(text, "Dentista")

    def test_sin_fecha(self):
        when, text = bot.parse_when("Ver Dune en Netflix", NOW)
        self.assertIsNone(when)
        self.assertEqual(text, "Ver Dune en Netflix")

    def test_fecha_invalida(self):
        when, _ = bot.parse_when("Algo 2026-02-31", NOW)
        self.assertIsNone(when)


class DetectTests(unittest.TestCase):
    def test_categorias(self):
        self.assertEqual(bot.detect("piso en Vallecas https://x.es"), "enlaces")
        self.assertEqual(bot.detect("Médico de cabecera"), "citas")
        self.assertEqual(bot.detect("Piso 2 hab en alquiler"), "pisos")
        self.assertEqual(bot.detect("Serie en Netflix"), "ver")
        self.assertEqual(bot.detect("Tengo que llamar a Ana"), "tareas")
        self.assertEqual(bot.detect("Idea para regalo"), "notas")


class HandleTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        bot.send_text = lambda chat, text: self.sent.append((chat, text))
        self.st = {"notes": [], "next_id": 1, "owner": "111", "offset": 0}

    def msg(self, text, chat=111):
        return {"chat": {"id": chat}, "text": text}

    def last(self):
        return self.sent[-1][1]

    def test_guarda_y_lista(self):
        bot.handle(self.msg("Ver Dune en Netflix"), self.st, NOW)
        self.assertIn("Guardado #1", self.last())
        bot.handle(self.msg("/ver"), self.st, NOW)
        self.assertIn("Dune", self.last())

    def test_recordatorio_hoy(self):
        bot.handle(self.msg("Médico mañana 10:00"), self.st, NOW)
        bot.handle(self.msg("/hoy"), self.st, NOW)
        self.assertIn("nada pendiente", self.last())
        bot.handle(self.msg("/todo"), self.st, NOW)
        self.assertIn("Médico", self.last())

    def test_hecho_y_borrar(self):
        bot.handle(self.msg("Comprar pan"), self.st, NOW)
        bot.handle(self.msg("/hecho 1"), self.st, NOW)
        self.assertTrue(self.st["notes"][0]["done"])
        bot.handle(self.msg("/borrar 1"), self.st, NOW)
        self.assertEqual(self.st["notes"], [])

    def test_mover(self):
        bot.handle(self.msg("Algo de un piso"), self.st, NOW)
        bot.handle(self.msg("/mover 1 tareas"), self.st, NOW)
        self.assertEqual(self.st["notes"][0]["cat"], "tareas")

    def test_chat_ajeno_bloqueado(self):
        bot.handle(self.msg("hola", chat=999), self.st, NOW)
        self.assertEqual(self.last(), "Este bot es privado.")
        self.assertEqual(self.st["notes"], [])

    def test_recordatorio_una_sola_vez(self):
        bot.handle(self.msg("Llamar a Ana 12:30"), self.st, NOW)
        bot.check_due(self.st, NOW + dt.timedelta(minutes=31))
        bot.check_due(self.st, NOW + dt.timedelta(minutes=40))
        avisos = [t for _, t in self.sent if t.startswith("⏰ Recordatorio")]
        self.assertEqual(len(avisos), 1)


if __name__ == "__main__":
    unittest.main()
