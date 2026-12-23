import httpx

BASE = "http://127.0.0.1:8000"

# 1. Health
assert httpx.get(f"{BASE}/health").status_code == 200

# 2. Idempotent order create
headers = {"Idempotency-Key": "test-order-001"}
r1 = httpx.post(f"{BASE}/api/orders", json={"item": "biryani", "qty": 1}, headers=headers)
r2 = httpx.post(f"{BASE}/api/orders", json={"item": "biryani", "qty": 1}, headers=headers)
assert r1.json()["order_id"] == r2.json()["order_id"]

print("All basic checks passed:", r1.json()["order_id"])