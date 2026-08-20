"""Offline OpenAPI contract for GET /api/v1/kr-prices.

Does not import main.py, serve the app, or start polling. main.py import
runs krw_macro network backfill and merchant_ops signer-key I/O.
"""

from __future__ import annotations

import ast
import copy
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from kr_prices_openapi import apply_kr_prices_200_schema, kr_prices_200_schema


KR_PRICES_PATH = "/api/v1/kr-prices"
KIMCHI_PATH = "/api/v1/kimchi-premium"
XRPL_KR_PRICES_PATH = "/api/v1/xrpl/kr-prices"
OPTIONAL_NOT_REQUIRED = (
    "receipt",
    "price_krw",
    "volume_24h",
    "change_rate",
    "upbit",
    "bithumb",
)


def _json_200(schema):
    return {
        "description": "Successful Response",
        "content": {"application/json": {"schema": schema}},
    }


def _payment_info(amount="0.002000"):
    return {
        "price": {"mode": "fixed", "currency": "USD", "amount": amount},
        "protocols": [{"x402": {}}],
    }


def _402():
    return {
        "description": "Payment Required",
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "properties": {
                        "accepts": {"type": "array"},
                        "x402Version": {"type": "integer"},
                    },
                }
            }
        },
    }


def fastapi_like_base_document():
    """Shape FastAPI + existing custom_openapi() emit before the 200 repair.

    Query defaults match the live operation. 200 schemas are empty.
    """
    return {
        "openapi": "3.1.0",
        "info": {"title": "KR Crypto Intelligence API", "version": "0.1.0"},
        "paths": {
            KR_PRICES_PATH: {
                "get": {
                    "operationId": "kr_prices_api_v1_kr_prices_get",
                    "parameters": [
                        {
                            "name": "symbol",
                            "in": "query",
                            "required": False,
                            "schema": {
                                "type": "string",
                                "description": "Crypto symbol",
                                "default": "BTC",
                            },
                        },
                        {
                            "name": "exchange",
                            "in": "query",
                            "required": False,
                            "schema": {
                                "type": "string",
                                "description": "Exchange: upbit, bithumb, or all",
                                "default": "all",
                            },
                        },
                    ],
                    "responses": {
                        "200": _json_200({}),
                        "422": {"description": "Validation Error"},
                        "402": _402(),
                    },
                    "x-payment-info": _payment_info("0.002000"),
                }
            },
            KIMCHI_PATH: {
                "get": {
                    "operationId": "kimchi_premium_api_v1_kimchi_premium_get",
                    "parameters": [
                        {
                            "name": "symbol",
                            "in": "query",
                            "required": False,
                            "schema": {
                                "type": "string",
                                "default": "BTC",
                            },
                        }
                    ],
                    "responses": {
                        "200": _json_200({}),
                        "402": _402(),
                    },
                    "x-payment-info": _payment_info("0.002000"),
                }
            },
            XRPL_KR_PRICES_PATH: {
                "get": {
                    "operationId": "kr_prices_xrpl_api_v1_xrpl_kr_prices_get",
                    "responses": {"200": _json_200({}), "402": _402()},
                    "x-payment-info": _payment_info("0.002000"),
                }
            },
        },
    }


class _OpenApiApp:
    """Stand-in for FastAPI's app.openapi_schema cache. Never served."""

    openapi_schema = None


def reset_openapi_cache():
    _OpenApiApp.openapi_schema = None


def generate_openapi_document():
    if _OpenApiApp.openapi_schema is not None:
        return _OpenApiApp.openapi_schema
    document = apply_kr_prices_200_schema(copy.deepcopy(fastapi_like_base_document()))
    _OpenApiApp.openapi_schema = document
    return document


def _kr_prices_200_schema(document):
    return document["paths"][KR_PRICES_PATH]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]


def _schema_errors(payload, schema):
    errors = []
    if not isinstance(payload, dict):
        return ["payload is not an object"]
    required = schema.get("required", [])
    properties = schema.get("properties", {})
    for key in required:
        if key not in payload:
            errors.append("missing required %s" % key)
    symbol_type = properties.get("symbol", {}).get("type")
    if "symbol" in payload and symbol_type == "string":
        if type(payload["symbol"]) is not str:
            errors.append("symbol is not a string")
    data_spec = properties.get("data", {})
    if "data" in payload and data_spec.get("type") == "object":
        if not isinstance(payload["data"], dict):
            errors.append("data is not an object")
        else:
            min_props = data_spec.get("minProperties", 0)
            if len(payload["data"]) < min_props:
                errors.append("data has fewer than minProperties")
    if "timestamp" in payload and properties.get("timestamp", {}).get("type") == "integer":
        if type(payload["timestamp"]) is not int:
            errors.append("timestamp is not an integer")
    return errors


def _price_object(exchange, symbol="BTC"):
    return {
        "exchange": exchange,
        "symbol": symbol,
        "price_krw": 142000000,
        "volume_24h": 1234567.89,
        "change_rate": 0.02,
        "data_age_seconds": 0,
    }


def _error_object(message="not found"):
    return {"error": message}


# Handler HTTP 200 shapes. Unknown exchange / invalid symbol are 400, not 200.
# receipt / _meta are middleware-injected after settlement, not by kr_prices.
RUNTIME_200_BRANCHES = {
    "exchange=all both prices": {
        "symbol": "BTC",
        "data": {
            "upbit": _price_object("upbit"),
            "bithumb": _price_object("bithumb"),
        },
        "timestamp": 1776340000000,
    },
    "exchange=upbit only": {
        "symbol": "ETH",
        "data": {"upbit": _price_object("upbit", "ETH")},
        "timestamp": 1776340000001,
    },
    "exchange=bithumb only": {
        "symbol": "XRP",
        "data": {"bithumb": _price_object("bithumb", "XRP")},
        "timestamp": 1776340000002,
    },
    "exchange=all upbit error dict": {
        "symbol": "BTC",
        "data": {
            "upbit": _error_object("Symbol BTC not found on Upbit"),
            "bithumb": _price_object("bithumb"),
        },
        "timestamp": 1776340000003,
    },
    "exchange=all bithumb error dict": {
        "symbol": "BTC",
        "data": {
            "upbit": _price_object("upbit"),
            "bithumb": _error_object("Symbol BTC not found on Bithumb"),
        },
        "timestamp": 1776340000004,
    },
    "exchange=all both fetch failures": {
        "symbol": "BTC",
        "data": {
            "upbit": _error_object("Upbit request failed: TimeoutException"),
            "bithumb": _error_object("Bithumb request failed: ConnectError"),
        },
        "timestamp": 1776340000005,
    },
    "exchange=upbit fetch failure": {
        "symbol": "BTC",
        "data": {"upbit": _error_object("Upbit request failed: HTTPStatusError")},
        "timestamp": 1776340000006,
    },
    "exchange=bithumb fetch failure": {
        "symbol": "BTC",
        "data": {"bithumb": _error_object("Bithumb is under maintenance")},
        "timestamp": 1776340000007,
    },
    "settled 200 with receipt": {
        "symbol": "BTC",
        "data": {
            "upbit": _price_object("upbit"),
            "bithumb": _price_object("bithumb"),
        },
        "timestamp": 1776340000008,
        "receipt": {
            "id": "rcpt_20260820_abcdef",
            "endpoint": "/api/v1/kr-prices",
            "amount": "0.002",
            "currency": "USDC",
            "network": "eip155:8453",
        },
    },
    "settled 200 receipt generation failed": {
        "symbol": "BTC",
        "data": {"upbit": _price_object("upbit")},
        "timestamp": 1776340000009,
        "_meta": {"receipt_status": "generation_failed"},
    },
}


class KrPricesOpenApiContractTest(unittest.TestCase):
    def setUp(self):
        reset_openapi_cache()

    def test_reset_cache_then_generate_without_serving(self):
        reset_openapi_cache()
        self.assertIsNone(_OpenApiApp.openapi_schema)
        document = generate_openapi_document()
        self.assertIs(generate_openapi_document(), document)
        reset_openapi_cache()
        self.assertIsNone(_OpenApiApp.openapi_schema)
        regenerated = generate_openapi_document()
        self.assertEqual(regenerated, document)
        self.assertIsNot(regenerated, document)

    def test_kr_prices_200_required_and_types(self):
        schema = _kr_prices_200_schema(generate_openapi_document())
        self.assertEqual(schema["required"], ["symbol", "data", "timestamp"])
        self.assertEqual(schema["type"], "object")
        self.assertEqual(schema["properties"]["symbol"]["type"], "string")
        self.assertEqual(schema["properties"]["data"]["type"], "object")
        self.assertEqual(schema["properties"]["data"]["minProperties"], 1)
        self.assertEqual(schema["properties"]["timestamp"]["type"], "integer")
        self.assertEqual(schema, kr_prices_200_schema())

    def test_optional_exchange_receipt_and_price_fields_are_not_required(self):
        schema = _kr_prices_200_schema(generate_openapi_document())
        required = schema["required"]
        data_spec = schema["properties"]["data"]
        data_required = data_spec.get("required", [])
        data_properties = data_spec.get("properties", {})
        for field in OPTIONAL_NOT_REQUIRED:
            self.assertNotIn(field, required)
            self.assertNotIn(field, data_required)
            self.assertNotIn(field, schema["properties"])
            self.assertNotIn(field, data_properties)
        self.assertNotIn("additionalProperties", schema)
        self.assertNotIn("additionalProperties", data_spec)

    def test_kimchi_premium_200_schema_unchanged(self):
        document = generate_openapi_document()
        kimchi = document["paths"][KIMCHI_PATH]["get"]["responses"]["200"][
            "content"
        ]["application/json"]["schema"]
        self.assertEqual(kimchi, {})
        xrpl = document["paths"][XRPL_KR_PRICES_PATH]["get"]["responses"]["200"][
            "content"
        ]["application/json"]["schema"]
        self.assertEqual(xrpl, {})

    def test_kr_prices_x_payment_info_price_unchanged(self):
        document = generate_openapi_document()
        amount = document["paths"][KR_PRICES_PATH]["get"]["x-payment-info"]["price"][
            "amount"
        ]
        self.assertEqual(amount, "0.002000")
        params = {
            p["name"]: p
            for p in document["paths"][KR_PRICES_PATH]["get"]["parameters"]
        }
        self.assertFalse(params["symbol"]["required"])
        self.assertEqual(params["symbol"]["schema"]["default"], "BTC")
        self.assertFalse(params["exchange"]["required"])
        self.assertEqual(params["exchange"]["schema"]["default"], "all")
        self.assertEqual(
            document["paths"][KR_PRICES_PATH]["get"]["responses"]["402"]["content"][
                "application/json"
            ]["schema"]["type"],
            "object",
        )

    def test_runtime_200_branches_match_schema(self):
        schema = _kr_prices_200_schema(generate_openapi_document())
        for name, payload in RUNTIME_200_BRANCHES.items():
            with self.subTest(branch=name):
                self.assertEqual(_schema_errors(payload, schema), [])

    def test_schema_rejects_missing_guaranteed_fields_and_empty_data(self):
        schema = _kr_prices_200_schema(generate_openapi_document())
        self.assertTrue(
            _schema_errors(
                {"data": {"upbit": _price_object("upbit")}, "timestamp": 1},
                schema,
            )
        )
        self.assertTrue(
            _schema_errors(
                {"symbol": "BTC", "timestamp": 1},
                schema,
            )
        )
        self.assertTrue(
            _schema_errors(
                {"symbol": "BTC", "data": {"upbit": _price_object("upbit")}},
                schema,
            )
        )
        self.assertTrue(
            _schema_errors(
                {"symbol": "BTC", "data": {}, "timestamp": 1},
                schema,
            )
        )

    def test_custom_openapi_calls_helper_and_route_has_no_response_model(self):
        source = (REPO_ROOT / "main.py").read_text()
        tree = ast.parse(source)
        custom = None
        kr_prices = None
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "custom_openapi":
                custom = node
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "kr_prices":
                kr_prices = node
        self.assertIsNotNone(custom)
        self.assertIsNotNone(kr_prices)
        called = []
        for node in ast.walk(custom):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                called.append(node.func.id)
        self.assertIn("apply_kr_prices_200_schema", called)
        for decorator in kr_prices.decorator_list:
            if isinstance(decorator, ast.Call):
                for keyword in decorator.keywords:
                    self.assertNotEqual(keyword.arg, "response_model")
        returns = [
            node
            for node in ast.walk(kr_prices)
            if isinstance(node, ast.Return)
        ]
        self.assertEqual(len(returns), 1)
        ret = returns[0].value
        self.assertIsInstance(ret, ast.Dict)
        keys = []
        for key in ret.keys:
            if isinstance(key, ast.Constant):
                keys.append(key.value)
        self.assertEqual(keys, ["symbol", "data", "timestamp"])


if __name__ == "__main__":
    unittest.main()
