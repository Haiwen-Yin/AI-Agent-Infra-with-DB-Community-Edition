"""Keep the generated OpenAPI document valid for client generation."""

from collections import defaultdict

import web_app


def test_documented_operation_ids_are_unique():
    operations = defaultdict(list)
    for path, methods in web_app.app.openapi()["paths"].items():
        for method, operation in methods.items():
            operation_id = operation.get("operationId")
            if operation_id:
                operations[operation_id].append((method.upper(), path))

    duplicates = {key: value for key, value in operations.items() if len(value) > 1}
    assert duplicates == {}


def test_agent_gateway_continuity_tool_route_is_in_openapi():
    document = web_app.app.openapi()
    operation = document["paths"]["/api/agent-gateway/continuity/tools/{tool_id}/invoke"]["post"]
    body = operation["requestBody"]["content"]["application/json"]["schema"]
    assert body["$ref"] == "#/components/schemas/ToolInvocation"
    assert "ToolInvocation" in document["components"]["schemas"]


def test_legacy_fallback_remains_registered_but_is_not_a_public_contract():
    routes = [route for route in web_app.app.routes
              if getattr(route, "endpoint", None).__name__ == "legacy_compatibility"]

    assert len(routes) == 1
    assert routes[0].methods == {"GET", "POST", "PUT", "PATCH", "DELETE"}
    assert routes[0].include_in_schema is False
    assert "/{path}" not in web_app.app.openapi()["paths"]
