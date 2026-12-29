# ADR 0003 — Authentication and authorization

Status: accepted (Phase 0)

## Context

The existing demo sign-in uses an HttpOnly cookie named `c2o_session` on `localhost`. Cookies are scoped by host, not by port, so every localhost application would receive that cookie. Cookie sessions across eight applications would collide.

## Decision

- Keycloak realm `lsk-enterprise` is the identity provider.
- Browser apps use OIDC Authorization Code with PKCE and hold bearer access tokens. No application uses the shared cookie.
- Services validate JWTs: signature via JWKS, `iss`, `aud`, `exp`, and role claims. Tenant and role are read from claims only.
- Service-to-service calls (including the AI platform) use Keycloak client-credentials tokens with narrowly scoped roles.
- Access tokens include an audience mapper so `aud` names the target service rather than defaulting to `account`.
- `iss` follows the hostname used to reach Keycloak. Services must be configured with the expected issuer, and tests verify that a token fetched from the host and one fetched inside the compose network are both accepted by the same service.
- Demo credentials are development-only and labelled as such. Production secrets are never committed.

## Consequences

- The legacy demo cookie login is retired when the portal migrates (Phase 9). Until then the legacy portal BFF keeps working.
- Enforcing JWT on ERP breaks the legacy portal BFF and the AI repository's calls. The BFF switches to a client-credentials token in the same commit as the enforcement change.

## Verified (Phase 1)

- `KC_HOSTNAME=http://localhost:8180` pins the issuer. Tokens fetched from the host and from inside the compose network both carry `iss = http://localhost:8180/realms/lsk-enterprise`. Without the pin they differed.
- Services must set `JWKS_URL` to the internal realm URL and `JWT_ISSUER` to the pinned issuer. The discovery document's `jwks_uri` is not usable from containers.
- Keycloak 26's user-profile validation rejects `.invalid` email domains and parentheses in names. Synthetic users use `example.com` addresses and plain names.
- Audience mapper: `oidc-audience-mapper` on the client, value `lsk-erp`. A client without it yields tokens with no `aud`, which the ERP rejects. Covered by `test_token_without_erp_audience_is_rejected`.
