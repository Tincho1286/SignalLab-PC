"""Modelo de señal muestreada: datos y metadatos comparten un solo objeto."""

from dataclasses import dataclass, field
import math
from typing import Any

import numpy as np


def validate_uniform_axis(origin, step, count):
    """Check the actual float64 grid, with bounded scratch space near collisions."""
    if count <= 1:
        return
    offset = step * (count - 1)
    end = origin + offset
    if not math.isfinite(end):
        raise ValueError("El eje excede el rango numérico finito.")
    # Two rounding stages: multiplication by the index, then translation.
    if abs(step) > math.ulp(offset) + max(math.ulp(origin), math.ulp(end)):
        return
    previous = origin
    for i in range(1, count, 8192):
        coordinates = origin + step * np.arange(i, min(i + 8192, count))
        increments = np.diff(coordinates, prepend=previous)
        if not np.all(increments > 0 if step > 0 else increments < 0):
            raise ValueError("El paso no permite distinguir coordenadas con este origen en doble precisión.")
        previous = coordinates[-1]


@dataclass
class Signal:
    values: np.ndarray
    origin: float = 0.0
    step: float = 1.0
    units: str = "n"
    name: str = "x"
    domain: str = "discrete"
    expression: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.metadata,dict):raise ValueError('Los metadatos de la señal deben ser un diccionario.')
        stale = {key for key in ('periodic_definition', 'full_axis_definition')
                 if key in self.metadata and self.metadata[key] != self.expression}
        if stale:
            self.metadata = {key: value for key, value in self.metadata.items() if key not in stale}
        self.values = np.asarray(self.values, dtype=np.complex128).reshape(-1).copy()
        if self.values.size == 0:
            raise ValueError("La señal debe contener al menos una muestra.")
        if not np.all(np.isfinite(self.values)):
            raise ValueError("Esta versión admite muestras finitas; N/D y estados especiales se están portando por separado.")
        if not np.isfinite(self.origin) or not np.isfinite(self.step) or self.step == 0:
            raise ValueError("El origen debe ser finito y el paso finito y distinto de cero.")
        if self.domain not in {"discrete","continuous","frequency"}:
            raise ValueError("El dominio debe ser discreto, continuo o de frecuencia.")
        if self.domain != "discrete":
            self.origin, self.step = float(self.origin), float(self.step)
            validate_uniform_axis(self.origin, self.step, self.values.size)
        if self.domain == "discrete":
            try:
                integer_origin = int(self.origin)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("Una secuencia requiere un origen entero finito.") from exc
            if integer_origin != self.origin or self.step != 1:
                raise ValueError("Una secuencia usa índices enteros con paso 1.")
            limit = np.iinfo(np.int64)
            last_index = integer_origin + self.values.size - 1
            if integer_origin < limit.min or last_index > limit.max:
                raise ValueError("El eje excede el rango de índices enteros de 64 bits.")
            self.origin = integer_origin

    @property
    def full_definition(self):
        return self.metadata.get('periodic_definition') or self.metadata.get('full_axis_definition')

    @property
    def data_kind(self):
        from .signal_semantics import signal_kind
        return signal_kind(self.domain,self.units,self.metadata)

    @property
    def axis(self) -> np.ndarray:
        if self.domain == "discrete":
            return np.arange(self.values.size, dtype=np.int64) + self.origin
        return self.origin + self.step * np.arange(self.values.size)

    def copy_with(self, *, values=None, origin=None, step=None, name=None, metadata=None, expression=None) -> "Signal":
        # Editing/filtering samples invalidates their old formula unless a
        # caller explicitly supplies a new one. A metadata-only copy retains it.
        definition=self.expression if expression is None else expression
        changed_axis=(origin is not None and origin!=self.origin) or (step is not None and step!=self.step)
        updated_metadata=dict(self.metadata if metadata is None else metadata)
        if definition or 'calculated_formula' in updated_metadata:
            changed=changed_axis or values is not None and not np.array_equal(np.asarray(values).reshape(-1),self.values)
            if changed:
                if expression is None:definition=''
                updated_metadata.pop('calculated_formula',None)
        return Signal(
            self.values if values is None else values,
            self.origin if origin is None else origin,
            self.step if step is None else step,
            self.units,
            self.name if name is None else name,
            self.domain,
            definition,
            updated_metadata,
        )

