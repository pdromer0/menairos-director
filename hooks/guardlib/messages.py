"""Decisions and the Spanish texts that explain them."""

from __future__ import annotations

from dataclasses import dataclass

DENY = "deny"
ASK = "ask"
ALLOW = "allow"

UNPARSEABLE = (
    "no puedo analizar esta orden, así que no la dejo pasar. Divídela en órdenes simples, "
    "sin variables en el nombre de la orden ni órdenes que lean de la entrada"
)
GH_DEFAULT = "esta orden de gh no está en la lista de lo permitido"
MERGE = "fusionar un PR es cosa tuya"
REVIEW = "aprobar o revisar un PR es cosa tuya"
LABELS = "las etiquetas aprobado-pedro y necesita-pedro las pones y las quitas tú"
EDIT = "editar issues o PR no está en la lista de lo permitido"
COMMENT = "comentar en GitHub (y responder a un escalado) es cosa tuya"
UNPAUSE = (
    "quitar la pausa es cosa tuya. Después lanza el orquestador: gh workflow run orquestador.yml"
)
PAUSE_ONLY = "solo se puede poner MENAIROS_PAUSA a 1"
RELEASE = "las etiquetas de versión y las Releases son cosa tuya"
SETTINGS = "secretos, variables, rulesets y ajustes del repo son cosa tuya"
MILESTONE = "cerrar o cambiar hitos es cosa tuya"
API_WRITE = "con gh api solo se lee (GET)"
GRAPHQL = "GraphQL no está permitido: solo gh api con GET"
WORKFLOW = "solo se pueden lanzar orquestador.yml y repaso.yml, sin entradas"
AUTH = "la sesión de gh y sus claves son cosa tuya"
PUSH_MAIN = "a la rama principal no se sube nada"
PUSH_FORCE = "el push forzado no está permitido"
PUSH_DELETE = "las ramas remotas no se borran"
PUSH_ALL = "se sube una rama cada vez, nunca todas ni con --mirror"
PUSH_TAGS = "las etiquetas de git son cosa tuya"
PUSH_UNKNOWN = "no sé a qué rama va este push, así que no lo dejo pasar"
PUSH_PATTERN = "se sube una rama cada vez, sin comodines en el refspec"
PUSH_OTHER = "solo se sube con git push, que es lo que se revisa"
GIT_TAG = "crear o borrar etiquetas de git es cosa tuya"
GIT_ALIAS = "es un alias de git y no sé qué hace"
GIT_CONFIG = (
    "la configuración de git que decide qué sube un push o que carga otra "
    "(alias, include, push.*, remote.*.push) es cosa tuya"
)
MENAIROS_APPLY = "--aplicar escribe en GitHub con el token de la App: es cosa de los workflows"
MENAIROS_APPROVE = "aprobar la especificación es cosa tuya: confírmalo en el diálogo"
MENAIROS_PUBLISH = "publicar la especificación en GitHub necesita tu OK: confírmalo en el diálogo"
MENAIROS_CLOSE = "cerrar el hito (y fusionar su PR) es cosa tuya"
MENAIROS_ENV = (
    "esta orden escribe el entorno (repo, rulesets, ajustes): va en /preparar-entorno, "
    "en otra sesión normal"
)
MENAIROS_SYNC = "sincronizar tras una fusión va en /sincronizar, en otra sesión normal"
MENAIROS_INTERNAL = "esta orden de menairos es de los workflows de Actions"
MENAIROS_DEFAULT = "esta orden de menairos no está en la lista de lo permitido"
NO_ASK_MODE = "en este modo de permisos no te puedo pedir el OK, así que no la dejo pasar"
NESTED_AGENT = "otro agente lanzado desde aquí no pasaría por los límites del director"
HTTP_WRITE = "en la API de GitHub no se escribe fuera de gh"
MCP_GITHUB = "con GitHub se habla solo con gh, dentro de los límites"
PROTECTED = (
    "el plugin del director (hook, skill, configuración) y los ajustes de Claude Code "
    "no se tocan desde aquí"
)
INTERNAL_ERROR = "no se pudo analizar la llamada"
SHEET_OK = "apunte de la hoja"
SHEET_FORK = (
    "la hoja de comparación solo se apunta desde un fork, para que Pedro no vea la decisión"
)
SHEET_FORM = (
    "la hoja se apunta con una sola orden simple: menairos-hoja apuntar y sus argumentos "
    "escritos tal cual, sin variables, tuberías, redirecciones ni nada delante"
)
TESTER_READ = "el probador usa el producto como Pedro: no lee su código ni su repo"
TESTER_GIT = "el probador no usa git: el director le prepara la copia que prueba"


@dataclass
class Decision:
    kind: str
    reason: str
    command: str = ""

    def text(self) -> str:
        head = f"Director: {self.reason}."
        if self.kind in (ASK, ALLOW):
            return head
        if self.command:
            return f"{head} Si quieres hacerlo, lánzala tú: ! {self.command}"
        return head


def deny(reason: str, command: str = "") -> Decision:
    return Decision(DENY, reason, command)


def allow(reason: str) -> Decision:
    return Decision(ALLOW, reason)


def ask(reason: str, command: str = "") -> Decision:
    return Decision(ASK, reason, command)


def strongest(decisions: list[Decision | None]) -> Decision | None:
    """deny beats ask, ask beats no opinion."""
    found = [d for d in decisions if d is not None]
    for kind in (DENY, ASK):
        for decision in found:
            if decision.kind == kind:
                return decision
    return None
