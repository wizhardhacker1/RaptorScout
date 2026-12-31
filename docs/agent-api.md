# Bring-your-own-agent API

External agents pull approved applications and report results. Every request is signed. The server never returns the signing secret after creation.

## Create a token

Sign in with MFA, then:

```bash
curl -X POST https://localhost/api/agent-tokens \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: $CSRF" \
  -b cookies.txt \
  -d '{"name":"bot","expires_days":7}'
```

The response includes `id` and `token` once. Store the token as the HMAC secret.

## Sign a request

Headers:

- `x-rs-agent-id`: token id
- `x-rs-timestamp`: Unix time in milliseconds
- `x-rs-signature`: `sha256=` plus hex HMAC-SHA256 of `timestamp + "." + body`

The timestamp must be within 5 minutes. A signature can be used once.

## Next job

```bash
TS=$(python3 -c 'import time; print(int(time.time()*1000))')
SIG=$(python3 -c 'import hmac,hashlib,os; ts="'"$TS"'"; print("sha256="+hmac.new(os.environ["RS_AGENT_TOKEN"].encode(), ts.encode()+b"."+b"", hashlib.sha256).hexdigest())')
curl https://localhost/api/agent/next \
  -H "x-rs-agent-id: $RS_AGENT_ID" \
  -H "x-rs-timestamp: $TS" \
  -H "x-rs-signature: $SIG"
```

## Minimal Python client

```python
import hashlib
import hmac
import time
import urllib.request

def signed_get(base, agent_id, secret, path):
    ts = str(int(time.time() * 1000))
    body = b""
    sig = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        base + path,
        headers={
            "x-rs-agent-id": agent_id,
            "x-rs-timestamp": ts,
            "x-rs-signature": "sha256=" + sig,
        },
    )
    with urllib.request.urlopen(req) as resp:
        return resp.read()
```

Report a result with `POST /api/agent/result` and a JSON body `{"application_id":"...","status":"applied"}`. Daily caps still apply.
