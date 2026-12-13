from connectors.ctrader import build_authorize_url
from urllib.parse import urlparse, parse_qs


def test_demo_execution_authorization_uses_trading_scope():
    url=build_authorize_url("test-client", "trading")
    query=parse_qs(urlparse(url).query)
    assert query["scope"] == ["trading"]
    assert query["redirect_uri"] == ["http://127.0.0.1:8765/callback"]
