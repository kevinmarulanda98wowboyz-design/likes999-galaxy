"""Identidad de marca de GRIID.online — fuente unica de verdad.

La plataforma se rebautizo de ``LIKES999 GALAXY`` a ``GRIID.online``, pero el
prefijo de las variables de entorno sigue siendo ``LIKES999_*`` a proposito: las
88 claves ya estan configuradas en el Blueprint de Render y renombrarlas
exigiria reconfigurar el servicio a mano, con el riesgo de un arranque fallido en
produccion. La separacion es deliberada:

* **Aqui** vive todo lo que ve el usuario: nombre comercial, dominio, titulos,
  descripciones y el pie de pagina.
* **En** :mod:`app.config` siguen viviendo las claves de entorno ``LIKES999_*``,
  que son infraestructura, no marca.

Cualquier plantilla que necesite el nombre de la plataforma debe importar
:data:`BRAND` en vez de escribir la cadena a mano: asi el proximo cambio de marca
toca un solo fichero.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Brand:
    """Datos de marca que las plantillas y las cabeceras HTTP consumen."""

    #: Nombre comercial corto, sin espacios: es el que va en titulos y cabeceras.
    name: str = "GRIID"

    #: Nombre completo con el sufijo de dominio, para titulos de pagina.
    full_name: str = "GRIID.online"

    #: Dominio publico. Es informativo: no se usa para construir enlaces
    #: internos (esos siguen siendo rutas relativas, para que funcionen igual en
    #: local, en Render y bajo cualquier dominio personalizado).
    domain: str = "griid.online"

    #: Pie de pagina y avisos legales.
    copyright_year: int = 2026

    @property
    def site_title(self) -> str:
        """Sufijo de ``<title>``: ``GRIID.online``."""
        return self.full_name

    @property
    def copyright_line(self) -> str:
        """Linea de copyright que se muestra en el pie."""
        return (
            f"\u00a9 {self.copyright_year} {self.full_name}. "
            "Todos los derechos reservados."
        )


#: Instancia unica que consume el resto de la aplicacion.
BRAND = Brand()
