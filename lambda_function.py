import json
import os
import time
import uuid
import boto3
from botocore.exceptions import ClientError

TABLE = os.environ.get("TABLE", "BlanketRun")
ddb = boto3.resource("dynamodb")
client = boto3.client("dynamodb")
table = ddb.Table(TABLE)

ALLOWED_ITEMS = {"blankets", "jackets"}


def resp(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=str),
    }


def get_method(event):
    return (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "GET"
    ).upper()


def get_body(event):
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        body = base64.b64decode(body).decode("utf-8")
    if isinstance(body, str):
        body = body.strip() or "{}"
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {}
    return body if isinstance(body, dict) else {}


def clean_text(value, max_len=60):
    return str(value or "").strip()[:max_len]


def to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def create_point(data):
    name = clean_text(data.get("name"))
    area = clean_text(data.get("area"))
    blankets = to_int(data.get("blankets"), 0)
    jackets = to_int(data.get("jackets"), 0)
    if not name or not area:
        return resp(400, {"ok": False, "error": "Point name and area are required."})
    if blankets < 0 or jackets < 0:
        return resp(400, {"ok": False, "error": "Stock cannot be negative."})

    point_id = uuid.uuid4().hex[:8]
    ts = int(time.time())
    table.put_item(Item={
        "pk": f"POINT#{point_id}", "sk": "META", "type": "POINT",
        "id": point_id, "name": name, "area": area, "createdAt": ts
    })
    for item, qty in [("blankets", blankets), ("jackets", jackets)]:
        table.put_item(Item={
            "pk": f"POINT#{point_id}", "sk": f"STOCK#{item}", "type": "STOCK",
            "pointId": point_id, "item": item, "available": qty, "reserved": 0
        })
    return resp(200, {"ok": True, "pointId": point_id, "msg": "Collection point created."})


def create_shelter(data):
    name = clean_text(data.get("name"))
    area = clean_text(data.get("area"))
    blankets = to_int(data.get("blanketsNeeded"), 0)
    jackets = to_int(data.get("jacketsNeeded"), 0)
    if not name or not area:
        return resp(400, {"ok": False, "error": "Shelter name and area are required."})
    if blankets < 0 or jackets < 0:
        return resp(400, {"ok": False, "error": "Needs cannot be negative."})

    shelter_id = uuid.uuid4().hex[:8]
    ts = int(time.time())
    table.put_item(Item={
        "pk": f"SHELTER#{shelter_id}", "sk": "META", "type": "SHELTER",
        "id": shelter_id, "name": name, "area": area, "createdAt": ts
    })
    for item, qty in [("blankets", blankets), ("jackets", jackets)]:
        table.put_item(Item={
            "pk": f"SHELTER#{shelter_id}", "sk": f"NEED#{item}", "type": "NEED",
            "shelterId": shelter_id, "item": item, "needed": qty,
            "pledged": 0, "received": 0, "remaining": qty
        })
    return resp(200, {"ok": True, "shelterId": shelter_id, "msg": "Shelter need created."})


def list_board():
    items = []
    scan = table.scan()
    items.extend(scan.get("Items", []))
    while "LastEvaluatedKey" in scan:
        scan = table.scan(ExclusiveStartKey=scan["LastEvaluatedKey"])
        items.extend(scan.get("Items", []))

    points = {}
    shelters = {}
    claims = []

    for it in items:
        pk = it.get("pk", "")
        sk = it.get("sk", "")

        if pk.startswith("POINT#"):
            pid = pk.split("#", 1)[1]
            p = points.setdefault(pid, {"id": pid, "name": "", "area": "", "stock": {}})
            if sk == "META":
                p["name"] = it.get("name", "")
                p["area"] = it.get("area", "")
            elif sk.startswith("STOCK#"):
                item = sk.split("#", 1)[1]
                p["stock"][item] = {
                    "available": int(it.get("available", 0)),
                    "reserved": int(it.get("reserved", 0)),
                }

        elif pk.startswith("SHELTER#"):
            sid = pk.split("#", 1)[1]
            s = shelters.setdefault(sid, {"id": sid, "name": "", "area": "", "needs": {}})
            if sk == "META":
                s["name"] = it.get("name", "")
                s["area"] = it.get("area", "")
            elif sk.startswith("NEED#"):
                item = sk.split("#", 1)[1]
                s["needs"][item] = {
                    "needed": int(it.get("needed", 0)),
                    "pledged": int(it.get("pledged", 0)),
                    "received": int(it.get("received", 0)),
                }

        elif pk.startswith("CLAIM#") and sk == "META":
            claims.append({
                "claimId": pk.split("#", 1)[1],
                "pointId": it.get("pointId", ""),
                "shelterId": it.get("shelterId", ""),
                "item": it.get("item", ""),
                "qty": int(it.get("qty", 0)),
                "volunteer": it.get("volunteer", ""),
                "status": it.get("status", ""),
                "ts": int(it.get("ts", 0)),
            })

    # ensure both items appear for UI
    for p in points.values():
        for item in ALLOWED_ITEMS:
            p["stock"].setdefault(item, {"available": 0, "reserved": 0})
    for s in shelters.values():
        for item in ALLOWED_ITEMS:
            s["needs"].setdefault(item, {"needed": 0, "pledged": 0, "received": 0})

    claims.sort(key=lambda x: x.get("ts", 0), reverse=True)
    return {"ok": True, "points": list(points.values()), "shelters": list(shelters.values()), "claims": claims}


def claim_bundle(data):
    point_id = clean_text(data.get("pointId"), 40)
    shelter_id = clean_text(data.get("shelterId"), 40)
    item = clean_text(data.get("item"), 20).lower()
    qty = to_int(data.get("qty"), 0)
    volunteer = clean_text(data.get("volunteer"), 40) or "Volunteer"

    if not point_id or not shelter_id:
        return resp(400, {"ok": False, "error": "Select a collection point and a shelter."})
    if item not in ALLOWED_ITEMS:
        return resp(400, {"ok": False, "error": "Item must be blankets or jackets."})
    if qty <= 0:
        return resp(400, {"ok": False, "error": "Quantity must be at least 1."})

    claim_id = uuid.uuid4().hex[:8]
    ts = int(time.time())

    try:
        # Atomic transaction: reserve stock + reserve shelter need + create claim.
        # This prevents two volunteers from over-claiming the same bundle.
        client.transact_write_items(TransactItems=[
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"POINT#{point_id}"}, "sk": {"S": f"STOCK#{item}"}},
                    "UpdateExpression": "SET available = available - :q, reserved = if_not_exists(reserved, :z) + :q",
                    "ConditionExpression": "attribute_exists(pk) AND available >= :q",
                    "ExpressionAttributeValues": {":q": {"N": str(qty)}, ":z": {"N": "0"}},
                }
            },
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"SHELTER#{shelter_id}"}, "sk": {"S": f"NEED#{item}"}},
                    "UpdateExpression": "SET pledged = if_not_exists(pledged, :z) + :q, remaining = remaining - :q",
                    "ConditionExpression": "attribute_exists(pk) AND remaining >= :q",
                    "ExpressionAttributeValues": {":q": {"N": str(qty)}, ":z": {"N": "0"}},
                }
            },
            {
                "Put": {
                    "TableName": TABLE,
                    "Item": {
                        "pk": {"S": f"CLAIM#{claim_id}"},
                        "sk": {"S": "META"},
                        "pointId": {"S": point_id},
                        "shelterId": {"S": shelter_id},
                        "item": {"S": item},
                        "qty": {"N": str(qty)},
                        "volunteer": {"S": volunteer},
                        "status": {"S": "CLAIMED"},
                        "ts": {"N": str(ts)},
                    },
                    "ConditionExpression": "attribute_not_exists(pk)",
                }
            },
        ])
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            reasons = e.response.get("CancellationReasons", [])
            codes = [r.get("Code") for r in reasons] + ["None", "None", "None"]
            if codes[0] == "ConditionalCheckFailed":
                return resp(409, {"ok": False, "error": "Not enough stock left at this collection point. Someone may have claimed it already."})
            if codes[1] == "ConditionalCheckFailed":
                return resp(409, {"ok": False, "error": "This shelter does not need that many more of this item (need may have changed)."})
            return resp(409, {"ok": False, "error": "Claim could not be completed because stock/needs changed. Please refresh."})
        raise

    return resp(200, {"ok": True, "claimId": claim_id, "msg": "Bundle claimed successfully."})


def get_claim(claim_id):
    result = table.get_item(Key={"pk": f"CLAIM#{claim_id}", "sk": "META"})
    return result.get("Item")


def cancel_claim(data):
    claim_id = clean_text(data.get("claimId"), 40)
    if not claim_id:
        return resp(400, {"ok": False, "error": "claimId is required."})

    claim = get_claim(claim_id)
    if not claim:
        return resp(404, {"ok": False, "error": "Claim not found."})
    if claim.get("status") != "CLAIMED":
        return resp(200, {"ok": True, "msg": f"Claim is already {str(claim.get('status')).lower()}."})

    point_id = claim["pointId"]
    shelter_id = claim["shelterId"]
    item = claim["item"]
    qty = int(claim["qty"])

    try:
        client.transact_write_items(TransactItems=[
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"CLAIM#{claim_id}"}, "sk": {"S": "META"}},
                    "UpdateExpression": "SET #s = :cancelled",
                    "ConditionExpression": "#s = :claimed",
                    "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":cancelled": {"S": "CANCELLED"}, ":claimed": {"S": "CLAIMED"}},
                }
            },
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"POINT#{point_id}"}, "sk": {"S": f"STOCK#{item}"}},
                    "UpdateExpression": "SET available = available + :q, reserved = reserved - :q",
                    "ConditionExpression": "attribute_exists(pk) AND reserved >= :q",
                    "ExpressionAttributeValues": {":q": {"N": str(qty)}},
                }
            },
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"SHELTER#{shelter_id}"}, "sk": {"S": f"NEED#{item}"}},
                    "UpdateExpression": "SET pledged = pledged - :q, remaining = if_not_exists(remaining, :z) + :q",
                    "ConditionExpression": "attribute_exists(pk) AND pledged >= :q",
                    "ExpressionAttributeValues": {":q": {"N": str(qty)}, ":z": {"N": "0"}},
                }
            },
        ])
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            latest = get_claim(claim_id)
            if latest and latest.get("status") != "CLAIMED":
                return resp(200, {"ok": True, "msg": f"Claim is already {str(latest.get('status')).lower()}."})
            return resp(409, {"ok": False, "error": "Could not cancel claim (state changed). Please refresh."})
        raise

    return resp(200, {"ok": True, "msg": "Claim cancelled and stock restored."})


def mark_delivered(data):
    claim_id = clean_text(data.get("claimId"), 40)
    if not claim_id:
        return resp(400, {"ok": False, "error": "claimId is required."})

    claim = get_claim(claim_id)
    if not claim:
        return resp(404, {"ok": False, "error": "Claim not found."})
    if claim.get("status") != "CLAIMED":
        return resp(200, {"ok": True, "msg": f"Claim is already {str(claim.get('status')).lower()}."})

    point_id = claim["pointId"]
    shelter_id = claim["shelterId"]
    item = claim["item"]
    qty = int(claim["qty"])

    try:
        client.transact_write_items(TransactItems=[
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"CLAIM#{claim_id}"}, "sk": {"S": "META"}},
                    "UpdateExpression": "SET #s = :delivered",
                    "ConditionExpression": "#s = :claimed",
                    "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":delivered": {"S": "DELIVERED"}, ":claimed": {"S": "CLAIMED"}},
                }
            },
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"POINT#{point_id}"}, "sk": {"S": f"STOCK#{item}"}},
                    "UpdateExpression": "SET reserved = reserved - :q",
                    "ConditionExpression": "attribute_exists(pk) AND reserved >= :q",
                    "ExpressionAttributeValues": {":q": {"N": str(qty)}},
                }
            },
            {
                "Update": {
                    "TableName": TABLE,
                    "Key": {"pk": {"S": f"SHELTER#{shelter_id}"}, "sk": {"S": f"NEED#{item}"}},
                    "UpdateExpression": "SET pledged = pledged - :q, received = if_not_exists(received, :z) + :q",
                    "ConditionExpression": "attribute_exists(pk) AND pledged >= :q",
                    "ExpressionAttributeValues": {":q": {"N": str(qty)}, ":z": {"N": "0"}},
                }
            },
        ])
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            latest = get_claim(claim_id)
            if latest and latest.get("status") != "CLAIMED":
                return resp(200, {"ok": True, "msg": f"Claim is already {str(latest.get('status')).lower()}."})
            return resp(409, {"ok": False, "error": "Could not mark delivered (state changed). Please refresh."})
        raise

    return resp(200, {"ok": True, "msg": "Marked as delivered."})


def lambda_handler(event, context):
    method = get_method(event)

    if method == "OPTIONS":
        return resp(200, {"ok": True})

    if method == "GET":
        qs = event.get("queryStringParameters") or {}
        if qs.get("action") == "list_board":
            return resp(200, list_board())
        return resp(200, {"ok": True, "msg": "Blanket Run API alive"})

    data = get_body(event)
    action = data.get("action")

    try:
        if action == "create_point":
            return create_point(data)
        if action == "create_shelter":
            return create_shelter(data)
        if action == "list_board":
            return resp(200, list_board())
        if action == "claim_bundle":
            return claim_bundle(data)
        if action == "cancel_claim":
            return cancel_claim(data)
        if action == "mark_delivered":
            return mark_delivered(data)
        return resp(400, {"ok": False, "error": f"Unknown action: {action}"})
    except ClientError as e:
        return resp(500, {"ok": False, "error": f"AWS error: {e.response['Error'].get('Message', str(e))}"})
    except Exception as e:
        return resp(500, {"ok": False, "error": str(e)})