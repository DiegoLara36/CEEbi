"""
Contratos de datos Pydantic v2 para desacoplar los scrapers institucionales
de la capa de persistencia ORM en PostgreSQL.
"""
from datetime import date, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CategoriaDTO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    nombre: str = Field(min_length=1, max_length=150)
    padre: str | None = Field(default=None, max_length=150)


class ContenidoDTO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    orden: int = Field(ge=1)
    titulo_modulo: str = Field(min_length=1, max_length=300)
    descripcion: str = Field(default='')


class HorarioDTO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    dia_semana: str = Field(min_length=1, max_length=30)
    hora_inicio: time | None = None
    hora_fin: time | None = None


class DescuentoDTO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    nombre_beneficio: str = Field(min_length=1, max_length=200)
    porcentaje: Decimal = Field(ge=Decimal('0.00'), le=Decimal('100.00'))
    precio_con_descuento: Decimal | None = Field(default=None, ge=Decimal('0.00'))
    es_publico_general: bool = False


class CohorteDTO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    modalidad: Literal['Virtual', 'Presencial', 'Semipresencial'] = 'Virtual'
    hash_identidad: str = Field(min_length=16, max_length=64)
    url_origen: str = Field(min_length=5, max_length=500)
    url_brochure: str | None = Field(default=None, max_length=500)
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    duracion_horas: int | None = Field(default=None, ge=1)
    duracion_semanas: int | None = Field(default=None, ge=1)
    precio_regular: Decimal | None = Field(default=None, ge=Decimal('0.00'))
    moneda: Literal['PEN'] = 'PEN'
    tipo_certificacion: Literal['CERTIFICADO', 'CONSTANCIA', 'NO_ESPECIFICA'] = 'NO_ESPECIFICA'
    nombre_certificacion: str | None = Field(default=None, max_length=300)
    requisitos_certificacion: str | None = None
    estado_cohorte: Literal[
        'POR_ANUNCIAR', 'PROXIMA', 'ABIERTA', 'CERRADA', 'FINALIZADA'
    ] = 'POR_ANUNCIAR'
    horarios: list[HorarioDTO] = Field(default_factory=list)
    descuentos: list[DescuentoDTO] = Field(default_factory=list)

    @model_validator(mode='after')
    def asegurar_unico_descuento_publico(self):
        """Garantiza que a lo sumo un descuento por cohorte tenga es_publico_general=True."""
        publicos = [d for d in self.descuentos if d.es_publico_general]
        if len(publicos) > 1:
            mejor = max(publicos, key=lambda x: x.porcentaje)
            for d in self.descuentos:
                d.es_publico_general = d is mejor
        return self


class CursoExtraidoDTO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    institucion_slug: Literal['pucp', 'cibertec', 'upc']
    nombre_original: str = Field(min_length=1)
    nombre_limpio: str = Field(min_length=1, max_length=300)
    slug_normalizado: str = Field(min_length=1, max_length=300)
    estado_publicacion: Literal['PUBLICADO', 'PROXIMAMENTE', 'DESCONTINUADO'] = 'PUBLICADO'
    categorias: list[CategoriaDTO] = Field(default_factory=list)
    contenidos: list[ContenidoDTO] = Field(default_factory=list)
    cohortes: list[CohorteDTO] = Field(default_factory=list)


class IncidenciaDTO(BaseModel):
    institucion_slug: str
    url_afectada: str = ''
    mensaje_error: str
    traceback: str = ''
