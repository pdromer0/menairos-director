"""The news the watcher prints: a closed list, each with whether it wakes the director and
whether it goes to Pedro's phone at once (`ya`) or in the daily summary (`resumen`)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

NOW = "ya"
SUMMARY = "resumen"

# kind: (wakes the director, notice to Pedro)
CATALOG: dict[str, tuple[bool, str]] = {
    "pr-abierto": (False, SUMMARY),
    "tarea-fusionada": (True, SUMMARY),
    "escalado": (True, NOW),
    "recordatorio": (True, NOW),
    "retenido": (True, NOW),
    "intento-fallido": (False, SUMMARY),
    "intento-fallido-urgente": (True, NOW),
    "orquestador-sin-recuperar": (True, SUMMARY),
    "repaso-fallido": (True, SUMMARY),
    "repaso-fallido-sin-pendiente": (False, SUMMARY),
    "aviso-menairos": (True, NOW),
    "aviso-menairos-menor": (False, SUMMARY),
    "tareas-hechas": (True, SUMMARY),
    "cierre-listo": (True, NOW),
    "hito-cerrado": (True, SUMMARY),
    "pausa-puesta": (False, SUMMARY),
    "pausa-quitada": (False, SUMMARY),
    "pausa-ilegible": (True, NOW),
    "espera-vencida": (True, SUMMARY),
    "espera-vencida-otra-vez": (True, NOW),
    "parada": (True, NOW),
    "presupuesto-80": (True, NOW),
    "presupuesto-100": (True, NOW),
    "gasto-director": (False, SUMMARY),
    "resumen-dia": (True, NOW),
    "sin-conexion": (True, SUMMARY),
    "gh-sin-sesion": (True, NOW),
    "conexion-recuperada": (True, SUMMARY),
    "linea-base": (True, SUMMARY),
    "linea-base-con-esperas": (True, NOW),
    "seguimiento-ilegible": (True, SUMMARY),
}
# Variants share the public name of their kind.
PUBLIC = {
    "intento-fallido-urgente": "intento-fallido",
    "repaso-fallido-sin-pendiente": "repaso-fallido",
    "aviso-menairos-menor": "aviso-menairos",
    "espera-vencida-otra-vez": "espera-vencida",
    "linea-base-con-esperas": "linea-base",
}
TEXT_MAX = 200


@dataclass
class News:
    kind: str
    text: str
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def wakes(self) -> bool:
        return CATALOG[self.kind][0]

    @property
    def notice(self) -> str:
        return CATALOG[self.kind][1]

    @property
    def public(self) -> str:
        return PUBLIC.get(self.kind, self.kind)

    def as_dict(self) -> dict[str, Any]:
        text = " ".join(self.text.split())
        if len(text) > TEXT_MAX:
            text = text[: TEXT_MAX - 1] + "…"
        return {
            "novedad": self.public,
            "despierta": self.wakes,
            "aviso": self.notice,
            "texto": text,
            **self.data,
        }

    def line(self) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, sort_keys=False)
