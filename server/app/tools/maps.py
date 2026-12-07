"""高德地图交接：传递目的地，不自动开始导航或叫车。"""
from urllib.parse import quote, urlencode


def handoff(destination: str, *, driving: bool) -> dict[str, str | dict[str, str]]:
    search = urlencode({"keyword": destination, "src": "Yueling"}, quote_via=quote)
    keyword = quote(destination, safe="")
    android = (
        f"androidamap://keywordNavi?sourceApplication=Yueling&keyword={keyword}&style=0"
        if driving else
        f"androidamap://poi?sourceApplication=Yueling&keywords={keyword}&dev=0"
    )
    return {
        "deep_link": f"https://uri.amap.com/search?{search}&callnative=1",
        "web_url": f"https://uri.amap.com/search?{search}&callnative=0",
        "app_links": {
            "android": android,
            "ios": f"iosamap://poi?sourceApplication=Yueling&name={keyword}&dev=0",
        },
    }
