"""Settings from the environment, with local compose defaults."""

import json
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://platform:platform@127.0.0.1:54500/platform")
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:63820/0")
OIDC_ISSUER = os.environ.get("OIDC_ISSUER", "http://localhost:8042/entra")
OIDC_AUDIENCE = os.environ.get("OIDC_AUDIENCE", "api://ai-gateway")
# The claim that names the team: an Entra app role or group mapped in the token configuration.
TEAM_CLAIM = os.environ.get("TEAM_CLAIM", "team")

# Backends in priority order, like an APIM backend pool: [{"name", "url", "key"}].
BACKENDS = json.loads(
    os.environ.get("BACKENDS", '[{"name": "primary", "url": "http://127.0.0.1:11439/v1", "key": "local"}]')
)
# Azure deployment name -> model name at the backend.
DEPLOYMENTS = json.loads(os.environ.get("DEPLOYMENTS", '{"chat": "qwen3.5:4b", "embed": "qwen3-embedding:0.6b"}'))
# USD per 1M tokens [input, output] per deployment, for chargeback. Set to the prices of the models deployed.
PRICES = json.loads(os.environ.get("PRICES", '{"chat": [0.40, 1.60], "embed": [0.02, 0.0]}'))
