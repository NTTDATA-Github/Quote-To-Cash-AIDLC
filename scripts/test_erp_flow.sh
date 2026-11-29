#!/bin/bash
# Operator-side ERP onboarding flow: register NetSuite + Subsidiary + Reseller binding +
# webhook notification channel. Everything here runs against the operator GraphQL API —
# there is no reseller-facing API yet (no order submission endpoint exists in this
# codebase); orders are tracked once they exist in the ERP and are picked up by the
# reconcile sweeper or an inbound ERP status webhook.
# Usage: ./test_erp_flow.sh [BEARER_TOKEN]
#
# Steps:
# 1. Register NetSuite ERP connection
# 2. Create Subsidiary
# 3. Route Subsidiary to the ERP connection
# 4. Create + verify a Reseller Binding
# 5. Register a Reseller webhook (notification channel)

set -e

API_URL="https://o2c-staging-api.calmgrass-bdb2a764.eastus.azurecontainerapps.io"
OPERATOR_ENDPOINT="$API_URL/graphql/operator"
TOKEN="${1:-your_bearer_token_here}"

if [ "$TOKEN" = "your_bearer_token_here" ]; then
  echo "Error: Please provide a bearer token as argument"
  echo "Usage: $0 <bearer_token>"
  echo ""
  echo "To get a token, authenticate with Keycloak:"
  echo "  curl -X POST https://o2c-staging-keycloak.../realms/o2c/protocol/openid-connect/token \\"
  echo "    -d 'client_id=o2c-portal&username=operator1&password=<password>&grant_type=password'"
  exit 1
fi

echo "=========================================="
echo "ERP ONBOARDING FLOW: NetSuite + Subsidiary + Reseller + Webhook"
echo "=========================================="

# ============================================
# 1. REGISTER NETSUITE ERP
# ============================================
echo ""
echo "1. REGISTERING NETSUITE ERP..."

# auth.authType is only consulted for connections with no dedicated adapter yet; NetSuite
# has one (its own OAuth 1.0a signing - see netsuite_adapter.py), so "NONE" here is fine.
# auth.secret must be the JSON blob the adapter expects: {"consumer_secret", "token_secret"}.
CONNECTION_ID=$(curl -s -X POST "$OPERATOR_ENDPOINT" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "query": "mutation RegisterConnection($erpType: String!, $instanceLabel: String!, $baseUrl: String!, $credentials: JSON!, $auth: AuthConfigInput!) { registerConnection(erpType: $erpType, instanceLabel: $instanceLabel, baseUrl: $baseUrl, credentials: $credentials, auth: $auth) { connectionId erpType instanceLabel status } }",
    "variables": {
      "erpType": "netsuite",
      "instanceLabel": "NetSuite Staging",
      "baseUrl": "https://o2c-staging-mock-netsuite.calmgrass-bdb2a764.eastus.azurecontainerapps.io",
      "credentials": {"account_id": "TSTDRV123", "consumer_key": "ck_demo", "token_id": "ti_demo"},
      "auth": {
        "authType": "NONE",
        "params": {},
        "secret": "{\"consumer_secret\": \"cs_demo\", \"token_secret\": \"ts_demo\"}"
      }
    }
  }' | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('data',{}).get('registerConnection',{}).get('connectionId',''))" 2>/dev/null)

if [ -z "$CONNECTION_ID" ]; then
  echo "Failed to register NetSuite"
  exit 1
fi

echo "NetSuite registered: $CONNECTION_ID"

# ============================================
# 2. CREATE SUBSIDIARY
# ============================================
echo ""
echo "2. CREATING SUBSIDIARY..."

SUBSIDIARY_ID=$(curl -s -X POST "$OPERATOR_ENDPOINT" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "query": "mutation CreateSubsidiary($name: String!, $country: String!, $language: String!) { createSubsidiary(name: $name, country: $country, language: $language) { subsidiaryId name } }",
    "variables": {
      "name": "Global Supply Co.",
      "country": "US",
      "language": "en"
    }
  }' | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('data',{}).get('createSubsidiary',{}).get('subsidiaryId',''))" 2>/dev/null)

if [ -z "$SUBSIDIARY_ID" ]; then
  echo "Failed to create subsidiary"
  exit 1
fi

echo "Subsidiary created: $SUBSIDIARY_ID"

# ============================================
# 3. ROUTE SUBSIDIARY TO ERP
# ============================================
echo ""
echo "3. ROUTING SUBSIDIARY TO NETSUITE..."

ROUTE_RESPONSE=$(curl -s -X POST "$OPERATOR_ENDPOINT" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d "{
    \"query\": \"mutation SetErpRoute(\$subsidiaryId: String!, \$connectionId: String!, \$erpCompanyId: String!) { setErpRoute(subsidiaryId: \$subsidiaryId, connectionId: \$connectionId, erpCompanyId: \$erpCompanyId) { subsidiaryId name } }\",
    \"variables\": {
      \"subsidiaryId\": \"$SUBSIDIARY_ID\",
      \"connectionId\": \"$CONNECTION_ID\",
      \"erpCompanyId\": \"NS1\"
    }
  }")

if ! echo "$ROUTE_RESPONSE" | grep -q '"setErpRoute"'; then
  echo "Failed to route subsidiary: $ROUTE_RESPONSE"
  exit 1
fi

echo "Subsidiary routed to NetSuite (Connection: $CONNECTION_ID, Company: NS1)"

# ============================================
# 4. CREATE + VERIFY RESELLER BINDING
# ============================================
echo ""
echo "4. CREATING RESELLER BINDING..."

BINDING_RESPONSE=$(curl -s -X POST "$OPERATOR_ENDPOINT" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d "{
    \"query\": \"mutation CreateBinding(\$tenantId: String!, \$connectionId: String!, \$erpCustomerId: String!, \$name: String!) { createBinding(tenantId: \$tenantId, connectionId: \$connectionId, erpCustomerId: \$erpCustomerId, name: \$name) { bindingId tenantId status } }\",
    \"variables\": {
      \"tenantId\": \"tnt_demo\",
      \"connectionId\": \"$CONNECTION_ID\",
      \"erpCustomerId\": \"101\",
      \"name\": \"Tech Solutions Inc.\"
    }
  }")
BINDING_ID=$(echo "$BINDING_RESPONSE" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('data',{}).get('createBinding',{}).get('bindingId',''))" 2>/dev/null)

if [ -z "$BINDING_ID" ]; then
  echo "Failed to create binding: $BINDING_RESPONSE"
  exit 1
fi

echo "Reseller binding created: $BINDING_ID"

VERIFY_RESPONSE=$(curl -s -X POST "$OPERATOR_ENDPOINT" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d "{\"query\": \"mutation { verifyBinding(bindingId: \\\"$BINDING_ID\\\") { bindingId status } }\"}")

if ! echo "$VERIFY_RESPONSE" | grep -q '"verifyBinding"'; then
  echo "Failed to verify binding: $VERIFY_RESPONSE"
  exit 1
fi

echo "Reseller binding verified"

# ============================================
# 5. REGISTER RESELLER WEBHOOK (operator-side notification channel)
# ============================================
echo ""
echo "5. REGISTERING RESELLER WEBHOOK..."

WEBHOOK_RESPONSE=$(curl -s -X POST "$OPERATOR_ENDPOINT" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "query": "mutation RegisterResellerWebhook($tenantId: String!, $name: String!, $url: String!) { registerResellerWebhook(tenantId: $tenantId, name: $name, url: $url) { endpoint { endpointId name url } signingSecret } }",
    "variables": {
      "tenantId": "tnt_demo",
      "name": "Tech Solutions Webhook",
      "url": "https://tech-solutions.example.com/webhooks/orders"
    }
  }')

ENDPOINT_ID=$(echo "$WEBHOOK_RESPONSE" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('data',{}).get('registerResellerWebhook',{}).get('endpoint',{}).get('endpointId',''))" 2>/dev/null)
SIGNING_SECRET=$(echo "$WEBHOOK_RESPONSE" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('data',{}).get('registerResellerWebhook',{}).get('signingSecret',''))" 2>/dev/null)

if [ -z "$ENDPOINT_ID" ]; then
  echo "Failed to register webhook"
  echo "$WEBHOOK_RESPONSE"
  exit 1
fi

echo "Webhook endpoint registered: $ENDPOINT_ID"
echo "   Signing secret: $SIGNING_SECRET"

# ============================================
# SUMMARY
# ============================================
echo ""
echo "=========================================="
echo "ONBOARDING FLOW SETUP SUCCESSFUL"
echo "=========================================="
echo ""
echo "Summary:"
echo "  ERP Connection ID: $CONNECTION_ID"
echo "  Subsidiary ID:     $SUBSIDIARY_ID"
echo "  Reseller Binding:  $BINDING_ID"
echo "  Webhook Endpoint:  $ENDPOINT_ID"
echo ""
echo "Next steps (what's actually implemented):"
echo "1. An order becomes trackable once it exists in the ERP and is picked up by the"
echo "   reconcile sweeper (RECONCILE_INTERVAL_SECONDS) or an inbound ERP status webhook"
echo "   at POST /erp/webhook/$CONNECTION_ID."
echo "2. Check tracked orders: query { orders { orderId status } } on $OPERATOR_ENDPOINT"
echo "3. Check dead letters / conflicts: query { deadLetters { id } orderConflicts { conflictId } }"
