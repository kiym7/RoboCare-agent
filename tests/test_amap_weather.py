import asyncio

import httpx
import pytest

from agent.tools.amap_weather import AmapWeatherService


SUCCESS_LIVE = {
    "province": "广东",
    "city": "深圳市",
    "weather": "多云",
    "temperature": "29",
    "winddirection": "南",
    "windpower": "≤3",
    "humidity": "71",
    "reporttime": "2026-07-21 15:00:00",
}


@pytest.mark.asyncio
async def test_amap_weather_sends_backend_parameters_and_formats_public_fields():
    captured = {}

    async def handler(request):
        captured.update(request.url.params)
        return httpx.Response(
            200,
            json={"status": "1", "lives": [SUCCESS_LIVE]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = AmapWeatherService("test-amap-key", client=client)
        result = await service.get_current_weather("深圳")

    assert captured == {
        "city": "440300",
        "extensions": "base",
        "output": "JSON",
        "key": "test-amap-key",
    }
    for expected in ("广东", "深圳市", "多云", "29", "71", "南", "≤3", "2026-07-21 15:00:00"):
        assert expected in result
    assert "test-amap-key" not in result


@pytest.mark.asyncio
async def test_amap_weather_returns_safe_message_when_key_is_missing():
    service = AmapWeatherService(None, client=httpx.AsyncClient())
    try:
        assert await service.get_current_weather("深圳") == service.UNAVAILABLE
    finally:
        await service.client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"status": "0", "info": "private-api-info"}),
        httpx.Response(200, json={"status": "1", "lives": []}),
        httpx.Response(200, content=b"{"),
        httpx.Response(500, text="private-upstream-error"),
    ],
)
async def test_amap_weather_hides_upstream_errors(response):
    async def handler(_request):
        return response

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = AmapWeatherService("test-amap-key", client=client)
        result = await service.get_current_weather("深圳")

    assert result == service.UNAVAILABLE
    assert "private" not in result
    assert "test-amap-key" not in result


@pytest.mark.asyncio
async def test_amap_weather_hides_timeout_details():
    async def handler(request):
        raise httpx.ReadTimeout("private-timeout-detail", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = AmapWeatherService("test-amap-key", client=client)
        result = await service.get_current_weather("深圳")

    assert result == service.UNAVAILABLE
    assert "private-timeout-detail" not in result


@pytest.mark.asyncio
async def test_concurrent_weather_requests_keep_city_results_isolated():
    async def handler(request):
        city = {
            "440300": "深圳",
            "330100": "杭州",
        }[request.url.params["city"]]
        await asyncio.sleep(0)
        live = {**SUCCESS_LIVE, "city": city}
        return httpx.Response(200, json={"status": "1", "lives": [live]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = AmapWeatherService("test-amap-key", client=client)
        first, second = await asyncio.gather(
            service.get_current_weather("深圳"),
            service.get_current_weather("杭州"),
        )

    assert "深圳" in first and "杭州" not in first
    assert "杭州" in second and "深圳" not in second
