"""Dummy weather tool — returns deterministic mock data."""
from __future__ import annotations
import hashlib
from typing import Any
from .base import Tool, registry
from ..schemas import WeatherInput, WeatherOutput
from ..logging_setup import logger


CONDITIONS = ["Sunny", "Partly Cloudy", "Cloudy", "Rainy", "Stormy", "Snowy", "Foggy"]


class WeatherTool(Tool):
    name = "weather"
    description = (
        "Get current weather for a location. Use ONLY when the user explicitly asks "
        "about weather, temperature, forecast, or atmospheric conditions for a place. "
        "Returns mock data — this is a demonstration tool."
    )
    input_model = WeatherInput
    output_model = WeatherOutput

    async def run(self, payload: dict[str, Any]) -> WeatherOutput:
        params = WeatherInput.model_validate(payload)
        # Deterministic mock so tests are stable.
        seed = int(hashlib.sha256(params.location.lower().encode()).hexdigest(), 16)
        condition = CONDITIONS[seed % len(CONDITIONS)]
        temp_c = 5 + (seed % 30)  # 5–34 °C
        temp = temp_c if params.units == "metric" else round(temp_c * 9 / 5 + 32, 1)
        out = WeatherOutput(
            location=params.location,
            temperature=temp,
            units="C" if params.units == "metric" else "F",
            condition=condition,
            humidity=30 + (seed % 60),
            wind_kph=round(5 + (seed % 25), 1),
        )
        logger.info("weather_tool_ok", location=params.location, condition=condition)
        return out


registry.register(WeatherTool())
