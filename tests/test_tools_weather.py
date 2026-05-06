import pytest
from agentic_qa.tools.weather import WeatherTool


@pytest.mark.asyncio
async def test_weather_returns_metric():
    t = WeatherTool()
    out = await t.run({"location": "Lahore", "units": "metric"})
    assert out.location == "Lahore"
    assert out.units == "C"
    assert 0 <= out.humidity <= 100


@pytest.mark.asyncio
async def test_weather_deterministic():
    t = WeatherTool()
    a = await t.run({"location": "Tokyo"})
    b = await t.run({"location": "Tokyo"})
    assert a.condition == b.condition
    assert a.temperature == b.temperature
