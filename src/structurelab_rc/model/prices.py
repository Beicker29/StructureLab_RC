"""Precios del concreto por f'c comercial y del acero, en la moneda del usuario: los usan los diseños (D-069) y el costo de
las regiones de bielas y tirantes (D-228)."""

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, field_validator

COMMERCIAL_FC = (21.0, 24.5, 28.0, 31.5, 35.0, 42.0, 48.0)  # MPa


class Prices(BaseModel):
    """Precio del concreto por m³ por f'c comercial (clave en MPa, como texto; puede traer más resistencias que las que se
    evalúan) y del acero por kg."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    concrete_per_m3: dict[str, PositiveFloat] = Field(min_length=1)
    steel_per_kg: PositiveFloat

    @field_validator("concrete_per_m3")
    @classmethod
    def _commercial(cls, value: dict[str, float]) -> dict[str, float]:
        for key in value:
            if float(key) not in COMMERCIAL_FC:
                raise ValueError(f"f'c = {key} MPa no es un valor comercial; valores: {', '.join(f'{fc:g}' for fc in COMMERCIAL_FC)}")
        return value

    def concrete(self, fc: float) -> float:
        return next(price for key, price in self.concrete_per_m3.items() if float(key) == fc)

    def has(self, fc: float) -> bool:
        return any(float(key) == fc for key in self.concrete_per_m3)
