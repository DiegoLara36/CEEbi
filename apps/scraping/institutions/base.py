"""
Clase base abstracta para scrapers institucionales.
Permite incorporar nuevas instituciones (ej. UPC en fase futura) sin acoplar el motor.
"""
from abc import ABC, abstractmethod
from typing import Callable

from apps.scraping.engine.contracts import CursoExtraidoDTO, IncidenciaDTO


class BaseInstitutionScraper(ABC):
    slug: str = ''
    nombre: str = ''
    url_base: str = ''

    def __init__(self, log_fn: Callable[[str], None] | None = None):
        self.log = log_fn or (lambda msg: None)

    @abstractmethod
    def extraer(
        self,
        limit: int | None = None,
    ) -> tuple[list[CursoExtraidoDTO], list[IncidenciaDTO]]:
        """
        Ejecuta la extracción del catálogo y detalle, devolviendo contratos Pydantic
        validados y la lista de incidencias capturadas sin abortar toda la corrida.
        """
        raise NotImplementedError
