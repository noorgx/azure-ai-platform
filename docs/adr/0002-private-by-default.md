# 0002. No public exposure

Date: 2026-12-16. Status: accepted.

| Service | Exposure |
|---|---|
| Azure OpenAI (2 accounts) | private endpoint, public access off, keys off (Entra only) |
| AI Search | private endpoint, public access off, keys off |
| Key Vault | private endpoint, RBAC, purge protection |
| Storage (documents) | private endpoint, shared keys off, TLS 1.2 |
| Container Registry | Premium, private endpoint, admin user off |
| Container Apps | internal environment; the handbook app has no external ingress |
| API Management | v2 with VNet integration, so outbound calls reach the private endpoints |

- Private DNS zones are linked to the VNet, one per service.
- The endpoints subnet allows only HTTPS from inside the VNet.
- Deployments run from a self-hosted agent pool inside the VNet, with workload identity federation and no stored secrets.
- Identities: APIM gets "Cognitive Services OpenAI User" on the two accounts. The app's user-assigned identity gets search, blob, AcrPull and Key Vault reader roles; nothing more.
- Entra ID: an app registration for the gateway with one app role per team. `app_role_assignment_required` means only identities given a team get a token.
