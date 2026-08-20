"""OpenAPI 200 contract for GET /api/v1/kr-prices.

Extracted so offline tests can generate the document without importing
main.py. Importing main.py runs krw_macro._boot_init() (network backfill)
and merchant_ops signer-key file I/O.
"""


def kr_prices_200_schema():
    """Guaranteed HTTP 200 body for GET /api/v1/kr-prices.

    Handler kr_prices always returns symbol, data, and timestamp. Exchange
    keys, inner price fields, and middleware receipt are not guaranteed.
    additionalProperties is left unset so settlement receipt / _meta may
    appear on success.
    """
    return {
        "type": "object",
        "required": ["symbol", "data", "timestamp"],
        "properties": {
            "symbol": {"type": "string"},
            "data": {"type": "object", "minProperties": 1},
            "timestamp": {"type": "integer"},
        },
    }


def apply_kr_prices_200_schema(openapi_schema):
    """Set only GET /api/v1/kr-prices application/json 200 schema.

    Mutates and returns openapi_schema. Other operations, 402 bodies, and
    x-payment-info are left unchanged. No-op if that JSON 200 content node
    is missing.
    """
    json_content = (
        openapi_schema.get("paths", {})
        .get("/api/v1/kr-prices", {})
        .get("get", {})
        .get("responses", {})
        .get("200", {})
        .get("content", {})
        .get("application/json")
    )
    if isinstance(json_content, dict):
        json_content["schema"] = kr_prices_200_schema()
    return openapi_schema
