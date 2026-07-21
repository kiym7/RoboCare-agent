"""Asynchronous Amap weather client with a narrow public response."""

import httpx


CITY_ADCODES = {
    "北京": "110000",
    "天津": "120000",
    "上海": "310000",
    "重庆": "500000",
    "南京": "320100",
    "苏州": "320500",
    "杭州": "330100",
    "合肥": "340100",
    "厦门": "350200",
    "青岛": "370200",
    "郑州": "410100",
    "武汉": "420100",
    "长沙": "430100",
    "广州": "440100",
    "深圳": "440300",
    "成都": "510100",
    "西安": "610100",
}


def normalize_city_code(city: str) -> str:
    value = city.strip()
    if len(value) == 6 and value.isdigit():
        return value
    name = value[:-1] if value.endswith("市") else value
    return CITY_ADCODES.get(name, value)


class AmapWeatherService:
    ENDPOINT = "https://restapi.amap.com/v3/weather/weatherInfo"
    UNAVAILABLE = "实时天气暂时不可用，请稍后再试。"

    def __init__(
        self,
        api_key: str | None,
        client: httpx.AsyncClient | None = None,
    ):
        self.api_key = api_key
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(6.0, connect=3.0)
        )

    async def get_current_weather(self, city: str) -> str:
        if not self.api_key:
            return self.UNAVAILABLE
        try:
            response = await self.client.get(
                self.ENDPOINT,
                params={
                    "city": normalize_city_code(city),
                    "extensions": "base",
                    "output": "JSON",
                    "key": self.api_key,
                },
            )
            response.raise_for_status()
            payload = response.json()
            lives = payload.get("lives") if payload.get("status") == "1" else None
            if not lives:
                return self.UNAVAILABLE
            live = lives[0]
            return (
                f"{live['province']}{live['city']}实时天气：{live['weather']}，"
                f"温度{live['temperature']}℃，湿度{live['humidity']}%，"
                f"{live['winddirection']}风{live['windpower']}级，"
                f"发布时间{live['reporttime']}"
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return self.UNAVAILABLE

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()
