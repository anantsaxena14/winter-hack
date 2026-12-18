"""DynamoDB repository and S3 overflow persistence with optimistic concurrency."""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from backend.models.domain import (
    AuditRecord,
    Event,
    Guest,
    GuestRelationship,
    IdempotencyRecord,
    InvitationRecord,
    JobStatus,
    OptimizationJob,
    Organizer,
    SeatingConstraint,
    SeatingPlan,
    Table,
    utc_now,
)
from backend.repositories.dynamodb_keys import (
    audit_key,
    constraint_key,
    decode_cursor,
    email_idempotency_key_pk,
    encode_cursor,
    event_key,
    from_dynamodb_safe,
    guest_key,
    idempotency_key_pk,
    job_key,
    organizer_key,
    plan_key,
    rate_limit_key_pk,
    relationship_key,
    serialize_audit,
    serialize_constraint,
    serialize_event,
    serialize_guest,
    serialize_idempotency,
    serialize_invitation,
    serialize_job,
    serialize_organizer,
    serialize_plan,
    serialize_relationship,
    serialize_table,
    table_key,
)
from backend.services.observability import with_backoff

TERMINAL = {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.STALE, JobStatus.INFEASIBLE}
INLINE_SNAPSHOT_MAX_BYTES = 200 * 1024


class NotFoundError(Exception):
    pass


class ForbiddenError(Exception):
    pass


class ConflictError(Exception):
    pass


class ValidationError(Exception):
    pass


def _strip_dynamo_keys(item: dict[str, Any]) -> dict[str, Any]:
    # Drop key attributes first so they are not needlessly converted, then convert once.
    cleaned = dict(item)
    for k in ("PK", "SK", "GSI1PK", "GSI1SK", "entity_type", "event_id", "schema_version"):
        cleaned.pop(k, None)
    return from_dynamodb_safe(cleaned)


class DynamoEventStore:
    """Production DynamoDB + S3 overflow repository implementing access-pattern queries."""

    def __init__(
        self,
        table_name: str | None = None,
        bucket_name: str | None = None,
        dynamodb_resource: Any = None,
        s3_client: Any = None,
    ) -> None:
        self.table_name = table_name or os.environ["DYNAMODB_TABLE_NAME"]
        self.bucket_name = bucket_name or os.getenv("ARTIFACTS_BUCKET_NAME", "")
        ddb = dynamodb_resource or boto3.resource("dynamodb")
        self.table = ddb.Table(self.table_name)
        self.s3 = s3_client or (boto3.client("s3") if self.bucket_name else None)

    def _query_all(self, **kwargs: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        last_key = None
        while True:
            params = dict(kwargs)
            if "IndexName" not in params:
                params.setdefault("ConsistentRead", True)
            if last_key:
                params["ExclusiveStartKey"] = last_key
            resp = with_backoff(lambda: self.table.query(**params))
            items.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
        return items

    def _query_page(self, limit: int = 100, cursor: str | None = None, **kwargs: Any) -> tuple[list[dict[str, Any]], str | None]:
        params = dict(kwargs)
        params["Limit"] = max(1, min(limit, 500))
        start_key = decode_cursor(cursor)
        if start_key:
            params["ExclusiveStartKey"] = start_key
        resp = with_backoff(lambda: self.table.query(**params))
        return resp.get("Items", []), encode_cursor(resp.get("LastEvaluatedKey"))

    # --- Event ---

    def create_event(self, event: Event) -> Event:
        item = serialize_event(event)
        try:
            with_backoff(
                lambda: self.table.put_item(
                    Item=item,
                    ConditionExpression="attribute_not_exists(PK)",
                )
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError(f"Event '{event.event_id}' already exists.") from exc
            raise
        return event

    def get_event(self, event_id: str, organizer_id: str | None = None) -> Event:
        resp = with_backoff(lambda: self.table.get_item(Key=event_key(event_id), ConsistentRead=True))
        item = resp.get("Item")
        if not item:
            raise NotFoundError(f"Event '{event_id}' was not found.")
        data = from_dynamodb_safe(item)
        ev = Event.model_validate(data)
        if organizer_id is not None and ev.organizer_id != organizer_id:
            raise ForbiddenError("You do not have permission to access this event.")
        return ev

    def delete_event(self, event_id: str) -> None:
        with_backoff(lambda: self.table.delete_item(Key=event_key(event_id)))

    def delete_event_subtree(self, event_id: str) -> None:
        """Remove all items strictly under PK = EVENT#<event_id> (for demo reset only)."""
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}"),
            ProjectionExpression="PK, SK",
        )
        if not items:
            return
        with self.table.batch_writer() as batch:
            for item in items:
                batch.delete_item(Key={"PK": item["PK"], "SK": item["SK"]})

    def list_events_by_organizer(self, organizer_id: str, limit: int = 50) -> list[Event]:
        items, _ = self._query_page(
            limit=limit,
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(f"ORG#{organizer_id}") & Key("GSI1SK").begins_with("EVENT#"),
            ScanIndexForward=False,
        )
        return [Event.model_validate(from_dynamodb_safe(it)) for it in items]

    def bump_event_version(self, event_id: str, expected_version: int, updates: dict[str, Any] | None = None) -> Event:
        now_str = utc_now().isoformat()
        expr_parts = ["event_version = event_version + :one", "updated_at = :now"]
        attr_names: dict[str, str] = {}
        attr_values: dict[str, Any] = {
            ":expected": expected_version,
            ":one": 1,
            ":now": now_str,
        }
        if updates:
            for idx, (k, v) in enumerate(updates.items()):
                placeholder = f"#f{idx}"
                val_key = f":v{idx}"
                attr_names[placeholder] = k
                attr_values[val_key] = v
                expr_parts.append(f"{placeholder} = {val_key}")

        # Update GSI1SK as well to reflect latest updated_at
        expr_parts.append("GSI1SK = :gsi1sk")
        attr_values[":gsi1sk"] = f"EVENT#{now_str}#{event_id}"

        try:
            kwargs: dict[str, Any] = {
                "Key": event_key(event_id),
                "UpdateExpression": "SET " + ", ".join(expr_parts),
                "ConditionExpression": "event_version = :expected",
                "ExpressionAttributeValues": attr_values,
                "ReturnValues": "ALL_NEW",
            }
            if attr_names:
                kwargs["ExpressionAttributeNames"] = attr_names
            resp = with_backoff(lambda: self.table.update_item(**kwargs))
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError("Event was modified concurrently; refresh and retry.") from exc
            raise
        return Event.model_validate(from_dynamodb_safe(resp["Attributes"]))

    def commit_edit(
        self,
        event: Event,
        guests: list[Guest],
        plan: SeatingPlan | None = None,
        event_updates: dict[str, Any] | None = None,
        *,
        tables: list[Table] | None = None,
        delete_guest_id: str | None = None,
        delete_rel_ids: tuple[str, ...] = (),
    ) -> Event:
        """Publish the new event revision together with a guest edit or accepted plan."""
        update_payload: dict[str, Any] = {"event_version": event.event_version + 1, "updated_at": utc_now()}
        if event_updates:
            update_payload.update(event_updates)
        updated = event.model_copy(update=update_payload)
        if plan and not plan.is_deleted and ("accepted_plan_version" not in (event_updates or {})):
            updated.accepted_plan_version = plan.plan_version
        writes = [{"Put": {"TableName": self.table_name, "Item": serialize_event(updated),
                           "ConditionExpression": "event_version = :v",
                           "ExpressionAttributeValues": {":v": event.event_version}}}]
        if plan:
            writes.append({"Put": {"TableName": self.table_name, "Item": serialize_plan(event.event_id, plan)}})
        try:
            # The revision consumes one action. Guard subsequent chunks by
            # that revision and remove dependent relationships before the guest.
            def changes():
                for guest in guests:
                    yield {"Put": {"TableName": self.table_name, "Item": serialize_guest(event.event_id, guest)}}
                for table in tables or ():
                    yield {"Put": {"TableName": self.table_name, "Item": serialize_table(event.event_id, table)}}
                for rid in delete_rel_ids:
                    yield {"Delete": {"TableName": self.table_name, "Key": relationship_key(event.event_id, rid)}}
                if delete_guest_id is not None:
                    yield {"Delete": {"TableName": self.table_name, "Key": guest_key(event.event_id, delete_guest_id)}}

            for change in changes():
                if len(writes) == 100:
                    self.table.meta.client.transact_write_items(TransactItems=writes)
                    writes = [{"ConditionCheck": {"TableName": self.table_name, "Key": event_key(event.event_id),
                               "ConditionExpression": "event_version = :v",
                               "ExpressionAttributeValues": {":v": updated.event_version}}}]
                writes.append(change)
            self.table.meta.client.transact_write_items(TransactItems=writes)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                raise ConflictError("Event edit conflicted. Refresh and check guest seats before retrying.") from exc
            raise
        return updated

    # --- Guests ---

    def get_guest(self, event_id: str, guest_id: str) -> Guest | None:
        resp = with_backoff(lambda: self.table.get_item(Key=guest_key(event_id, guest_id), ConsistentRead=True))
        return Guest.model_validate(_strip_dynamo_keys(resp["Item"])) if "Item" in resp else None

    def guest_stats(self, event_id: str) -> list[tuple[str, str | None]]:
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("GUEST#"),
            ProjectionExpression="rsvp_status, assigned_table_id",
        )
        return [(item["rsvp_status"], item.get("assigned_table_id")) for item in items]

    def list_guests(self, event_id: str, limit: int = 500, cursor: str | None = None) -> tuple[list[Guest], str | None]:
        items, next_cursor = self._query_page(
            limit=limit,
            cursor=cursor,
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("GUEST#"),
        )
        return [Guest.model_validate(_strip_dynamo_keys(it)) for it in items], next_cursor

    def list_all_guests(self, event_id: str) -> list[Guest]:
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("GUEST#")
        )
        return [Guest.model_validate(_strip_dynamo_keys(it)) for it in items]

    def put_guest(self, event_id: str, guest: Guest) -> Guest:
        with_backoff(lambda: self.table.put_item(Item=serialize_guest(event_id, guest)))
        return guest

    def batch_put_guests(self, event_id: str, guests: list[Guest]) -> None:
        with self.table.batch_writer(overwrite_by_pkeys=["PK", "SK"]) as batch:
            for g in guests:
                batch.put_item(Item=serialize_guest(event_id, g))

    def delete_guest(self, event_id: str, guest_id: str) -> None:
        with_backoff(lambda: self.table.delete_item(Key=guest_key(event_id, guest_id)))

    # --- Relationships ---

    def list_relationships(self, event_id: str) -> list[GuestRelationship]:
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("REL#")
        )
        return [GuestRelationship.model_validate(_strip_dynamo_keys(it)) for it in items]

    def put_relationship(self, event_id: str, rel: GuestRelationship) -> GuestRelationship:
        with_backoff(lambda: self.table.put_item(Item=serialize_relationship(event_id, rel)))
        return rel

    def delete_relationship(self, event_id: str, rel_id: str) -> None:
        with_backoff(lambda: self.table.delete_item(Key=relationship_key(event_id, rel_id)))

    # --- Tables ---

    def get_table(self, event_id: str, table_id: str) -> Table | None:
        response = with_backoff(lambda: self.table.get_item(
            Key=table_key(event_id, table_id), ConsistentRead=True
        ))
        return Table.model_validate(_strip_dynamo_keys(response["Item"])) if "Item" in response else None

    def list_tables(self, event_id: str) -> list[Table]:
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("TABLE#")
        )
        return [Table.model_validate(_strip_dynamo_keys(it)) for it in items]

    def put_table(self, event_id: str, table: Table) -> Table:
        with_backoff(lambda: self.table.put_item(Item=serialize_table(event_id, table)))
        return table

    def delete_table(self, event_id: str, table_id: str) -> None:
        with_backoff(lambda: self.table.delete_item(Key=table_key(event_id, table_id)))

    # --- Constraints ---

    def list_constraints(self, event_id: str) -> list[SeatingConstraint]:
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("CONSTRAINT#")
        )
        return [SeatingConstraint.model_validate(_strip_dynamo_keys(it)) for it in items]

    def put_constraint(self, event_id: str, constraint: SeatingConstraint) -> SeatingConstraint:
        with_backoff(lambda: self.table.put_item(Item=serialize_constraint(event_id, constraint)))
        return constraint

    def delete_constraint(self, event_id: str, constraint_id: str) -> None:
        with_backoff(lambda: self.table.delete_item(Key=constraint_key(event_id, constraint_id)))

    # --- Snapshots (DynamoDB inline or S3 overflow) ---

    def save_snapshot(self, event_id: str, job_id: str, kind: str, payload: dict[str, Any]) -> str:
        return self.save_snapshot_json(event_id, job_id, kind, json.dumps(payload, separators=(",", ":"), default=str))

    def save_snapshot_json(self, event_id: str, job_id: str, kind: str, raw: str) -> str:
        if len(raw.encode("utf-8")) > INLINE_SNAPSHOT_MAX_BYTES and self.s3 and self.bucket_name:
            key = f"snapshots/{event_id}/{job_id}/{kind}.json"
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=raw.encode("utf-8"),
                ContentType="application/json",
            )
            return f"s3://{self.bucket_name}/{key}"
        item = {
            "PK": f"EVENT#{event_id}",
            "SK": f"SNAP#{job_id}#{kind}",
            "payload_json": raw,
            "expires_at": int(time.time()) + 7 * 86400,
        }
        with_backoff(lambda: self.table.put_item(Item=item))
        return f"ddb://EVENT#{event_id}/SNAP#{job_id}#{kind}"

    def load_snapshot(self, ref: str) -> dict[str, Any]:
        return json.loads(self.load_snapshot_json(ref))

    def load_snapshot_json(self, ref: str) -> str | bytes:
        if ref.startswith("s3://"):
            if not self.s3:
                raise RuntimeError("S3 client is not configured to read S3 snapshot.")
            without_scheme = ref[len("s3://") :]
            bucket, key = without_scheme.split("/", 1)
            obj = self.s3.get_object(Bucket=bucket, Key=key)
            return obj["Body"].read()
        if ref.startswith("ddb://"):
            without_scheme = ref[len("ddb://") :]
            pk, sk = without_scheme.split("/", 1)
            resp = with_backoff(lambda: self.table.get_item(Key={"PK": pk, "SK": sk}, ConsistentRead=True))
            item = resp.get("Item")
            if not item:
                raise NotFoundError(f"Snapshot '{ref}' not found.")
            return item["payload_json"]
        raise ValueError(f"Unsupported snapshot reference: {ref}")

    # --- Binary Assets (Invitation Templates in S3) ---

    def save_binary_asset(self, key: str, data: bytes, content_type: str) -> str:
        if not self.s3 or not self.bucket_name:
            raise RuntimeError("Artifacts S3 bucket is not configured for template uploads.")
        with_backoff(
            lambda: self.s3.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
        )
        return key

    def load_binary_asset(self, key: str) -> tuple[bytes, str]:
        if not self.s3 or not self.bucket_name:
            raise RuntimeError("Artifacts S3 bucket is not configured.")
        try:
            obj = with_backoff(lambda: self.s3.get_object(Bucket=self.bucket_name, Key=key))
            return obj["Body"].read(), str(obj.get("ContentType") or "application/octet-stream")
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise NotFoundError("Invitation template file was not found in S3.") from exc
            raise

    def delete_binary_asset(self, key: str) -> None:
        if not self.s3 or not self.bucket_name or not key:
            return
        with_backoff(lambda: self.s3.delete_object(Bucket=self.bucket_name, Key=key))

    # --- Idempotency & Jobs ---

    def claim_job(self, key: str, job: OptimizationJob) -> str:
        record = IdempotencyRecord(organizer_id=job.organizer_id, idempotency_key=key,
                                   job_id=job.job_id, expires_at=int(time.time()) + 86400)
        def claim():
            try:
                self.table.meta.client.transact_write_items(TransactItems=[
                    {"Put": {"TableName": self.table_name, "Item": item,
                             "ConditionExpression": "attribute_not_exists(PK)"}}
                    for item in (serialize_idempotency(record), serialize_job(job))
                ])
                return job.job_id
            except ClientError as exc:
                if exc.response["Error"]["Code"] != "TransactionCanceledException":
                    raise
                existing = self.table.get_item(
                    Key=idempotency_key_pk(job.organizer_id, key), ConsistentRead=True
                ).get("Item")
                if existing:
                    return existing["job_id"]
                raise
        return with_backoff(claim, retryable_codes=("TransactionCanceledException", "ThrottlingException"))

    def attach_execution(self, job: OptimizationJob, arn: str) -> None:
        with_backoff(lambda: self.table.update_item(
            Key=job_key(job.job_id),
            UpdateExpression="SET execution_arn = :arn", ExpressionAttributeValues={":arn": arn},
            ConditionExpression="attribute_exists(PK)",
        ))

    def put_job(self, job: OptimizationJob) -> OptimizationJob:
        with_backoff(lambda: self.table.put_item(Item=serialize_job(job)))
        return job

    def get_job(self, job_id: str, organizer_id: str | None = None) -> OptimizationJob:
        item = with_backoff(lambda: self.table.get_item(
            Key=job_key(job_id), ConsistentRead=True
        )).get("Item")
        if not item:
            # Legacy event-partition jobs remain readable through the original index.
            items = self._query_all(
                IndexName="GSI1",
                KeyConditionExpression=Key("GSI1PK").eq(f"JOB#{job_id}") & Key("GSI1SK").eq("META"),
            )
            if not items:
                raise NotFoundError(f"Optimization job '{job_id}' was not found.")
            item = items[0]
        job = OptimizationJob.model_validate(from_dynamodb_safe(item))
        if organizer_id is not None and job.organizer_id != organizer_id:
            raise ForbiddenError("You do not have permission to access this job.")
        return job

    def update_job(
        self,
        job: OptimizationJob,
        status: JobStatus,
        stage_message: str,
        resulting_plan_version: int | None = None,
        error_message: str | None = None,
        diagnostics: list[str] | None = None,
    ) -> OptimizationJob:
        job.status = status
        job.stage_message = stage_message
        job.updated_at = utc_now()
        if resulting_plan_version is not None:
            job.resulting_plan_version = resulting_plan_version
        if error_message is not None:
            job.error_message = error_message
        if diagnostics is not None:
            job.diagnostics = diagnostics
        fields = serialize_job(job)
        updates = ["status", "stage_message", "updated_at", "resulting_plan_version", "error_message", "diagnostics"]
        try:
            with_backoff(lambda: self.table.update_item(
                Key={"PK": fields["PK"], "SK": fields["SK"]},
                UpdateExpression="SET " + ", ".join(f"#f{i} = :v{i}" for i in range(len(updates))),
                ExpressionAttributeNames={f"#f{i}": k for i, k in enumerate(updates)},
                ExpressionAttributeValues={**{f":v{i}": fields.get(k) for i, k in enumerate(updates)},
                                           ":queued": "QUEUED", ":valid": "VALIDATING", ":pre": "PRECHECK",
                                           ":solve": "SOLVING", ":verify": "VERIFYING"},
                ConditionExpression="#f0 IN (:queued, :valid, :pre, :solve, :verify)",
            ))
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            return self.get_job(job.job_id)
        return job

    def next_plan_version(self, event_id: str) -> int:
        key = {"PK": f"EVENT#{event_id}", "SK": "COUNTER#PLAN"}
        def reserve():
            try:
                return self.table.update_item(
                    Key=key, UpdateExpression="ADD last_version :one",
                    ConditionExpression="attribute_exists(last_version)",
                    ExpressionAttributeValues={":one": 1}, ReturnValues="UPDATED_NEW")
            except ClientError as exc:
                if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
                # Seed once from existing plans. A concurrent initializer cannot reset the counter.
                latest = self.list_plans(event_id, limit=1, include_deleted=True)
                return self.table.update_item(
                    Key=key, UpdateExpression="SET last_version = if_not_exists(last_version, :base) + :one",
                    ExpressionAttributeValues={":base": latest[0].plan_version if latest else 0, ":one": 1},
                    ReturnValues="UPDATED_NEW")
        return int(with_backoff(reserve)["Attributes"]["last_version"])

    def put_plan(self, event_id: str, plan: SeatingPlan) -> SeatingPlan:
        # The plan already contains the complete guest-to-table map.
        with_backoff(lambda: self.table.put_item(Item=serialize_plan(event_id, plan)))
        return plan

    def publish(self, job: OptimizationJob, plan: SeatingPlan) -> OptimizationJob:
        """Commit a candidate and its terminal job state together, once per snapshot."""
        item = serialize_job(job)
        writes = [
            {"ConditionCheck": {"TableName": self.table_name, "Key": event_key(job.event_id),
                "ConditionExpression": "event_version = :expected",
                "ExpressionAttributeValues": {":expected": job.snapshot_event_version}}},
            {"Put": {"TableName": self.table_name, "Item": serialize_plan(job.event_id, plan),
                     "ConditionExpression": "attribute_not_exists(PK)"}},
            {"Update": {"TableName": self.table_name, "Key": {"PK": item["PK"], "SK": item["SK"]},
                "ConditionExpression": "#s IN (:verify, :pre)",
                "UpdateExpression": "SET #s=:s, resulting_plan_version=:v, stage_message=:m, updated_at=:t, #d=:d",
                "ExpressionAttributeNames": {"#s": "status", "#d": "diagnostics"},
                "ExpressionAttributeValues": {":verify": "VERIFYING", ":pre": "PRECHECK",
                    ":s": item["status"], ":v": plan.plan_version, ":m": job.stage_message,
                    ":t": item["updated_at"], ":d": item["diagnostics"]}}},
        ]
        try:
            with_backoff(lambda: self.table.meta.client.transact_write_items(TransactItems=writes))
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            existing = self.get_job(job.job_id)
            if existing.status in TERMINAL:
                return existing
            if self.get_event(job.event_id).event_version != job.snapshot_event_version:
                return self.update_job(existing, JobStatus.STALE, "Event changed before publication")
            raise
        return job

    def list_plans(self, event_id: str, limit: int = 20, include_deleted: bool = False) -> list[SeatingPlan]:
        plans: list[SeatingPlan] = []
        cursor = None
        while len(plans) < limit:
            # A small history request should not deserialize fifty full assignment maps.
            items, cursor = self._query_page(
                limit=limit, cursor=cursor,
                KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("PLAN#"),
                ScanIndexForward=False, ConsistentRead=True,
            )
            for item in items:
                if include_deleted or not item.get("is_deleted"):
                    plans.append(SeatingPlan.model_validate(_strip_dynamo_keys(item)))
                    if len(plans) == limit:
                        break
            if not cursor:
                break
        return plans

    def get_plan(self, event_id: str, plan_version: int) -> SeatingPlan:
        resp = with_backoff(lambda: self.table.get_item(Key=plan_key(event_id, plan_version), ConsistentRead=True))
        item = resp.get("Item")
        if not item:
            raise NotFoundError(f"Plan version {plan_version} not found for event '{event_id}'.")
        return SeatingPlan.model_validate(_strip_dynamo_keys(item))

    def put_audit(self, audit: AuditRecord) -> AuditRecord:
        with_backoff(lambda: self.table.put_item(Item=serialize_audit(audit)))
        return audit

    def put_invitation_record(self, record: InvitationRecord) -> InvitationRecord:
        with_backoff(lambda: self.table.put_item(Item=serialize_invitation(record)))
        return record

    def list_invitation_records(self, event_id: str) -> list[InvitationRecord]:
        items = self._query_all(
            KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}") & Key("SK").begins_with("INVITE#"),
            ScanIndexForward=False,
        )
        out: list[InvitationRecord] = []
        for it in items:
            cleaned = from_dynamodb_safe(dict(it))
            for k in ("PK", "SK", "GSI1PK", "GSI1SK", "entity_type", "schema_version"):
                cleaned.pop(k, None)
            out.append(InvitationRecord.model_validate(cleaned))
        return out

    # --- Organizer Profiles & Email Reliability ---

    def get_organizer(self, organizer_id: str) -> Organizer | None:
        resp = with_backoff(lambda: self.table.get_item(Key=organizer_key(organizer_id), ConsistentRead=True))
        item = resp.get("Item")
        return Organizer.model_validate(_strip_dynamo_keys(item)) if item else None

    def upsert_organizer(self, organizer: Organizer) -> Organizer:
        with_backoff(lambda: self.table.put_item(Item=serialize_organizer(organizer)))
        return organizer

    def claim_email_idempotency(self, idempotency_key: str, template_name: str, ttl_seconds: int = 7 * 86400) -> bool:
        now = int(time.time())
        key = email_idempotency_key_pk(idempotency_key)
        item = {
            **key,
            "entity_type": "EMAIL_IDEMP",
            "template_name": template_name,
            "status": "SENDING",
            "expires_at": now + ttl_seconds,
            "updated_at": utc_now().isoformat(),
        }
        try:
            with_backoff(
                lambda: self.table.put_item(
                    Item=item,
                    ConditionExpression="attribute_not_exists(PK) OR begins_with(#s, :fail)",
                    ExpressionAttributeNames={"#s": "status"},
                    ExpressionAttributeValues={":fail": "FAILED:"},
                )
            )
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def update_email_idempotency(self, idempotency_key: str, status: str, ses_message_id: str | None) -> None:
        key = email_idempotency_key_pk(idempotency_key)
        with_backoff(
            lambda: self.table.update_item(
                Key=key,
                UpdateExpression="SET #s = :s, ses_message_id = :mid, updated_at = :u",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":s": status, ":mid": ses_message_id or "", ":u": utc_now().isoformat()},
            )
        )

    def consume_rate_limit(self, scope: str, key: str, max_requests: int, window_seconds: int) -> bool:
        now = int(time.time())
        bucket = now // max(1, window_seconds)
        pk_sk = rate_limit_key_pk(scope, key, bucket)
        try:
            self.table.update_item(
                Key=pk_sk,
                UpdateExpression="SET expires_at = if_not_exists(expires_at, :exp) ADD hit_count :one",
                ConditionExpression="attribute_not_exists(hit_count) OR hit_count < :max_req",
                ExpressionAttributeValues={":exp": (bucket + 2) * max(1, window_seconds), ":one": 1, ":max_req": max_requests},
            )
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise


def _copy_plan(plan: SeatingPlan) -> SeatingPlan:
    """Detach mutable fields without deep-copying every immutable guest ID."""
    return plan.model_copy(update={
        "assignments": plan.assignments.copy(),
        "unassigned_guests": plan.unassigned_guests.copy(),
        "diagnostics": plan.diagnostics.copy(),
        "suggested_resolutions": plan.suggested_resolutions.copy(),
        "disruption_metrics": plan.disruption_metrics.model_copy(deep=True),
    })


class InMemoryEventStore:
    """In-memory store implementing identical semantics for deterministic local & integration tests."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._versions: dict[str, int] = {}
        self.events: dict[str, Event] = {}
        self.guests: dict[str, dict[str, Guest]] = {}
        self.relationships: dict[str, dict[str, GuestRelationship]] = {}
        self.tables: dict[str, dict[str, Table]] = {}
        self.constraints: dict[str, dict[str, SeatingConstraint]] = {}
        self.jobs: dict[str, OptimizationJob] = {}
        self.idempotency: dict[tuple[str, str], str] = {}
        self.snapshots: dict[str, str] = {}
        self.binary_assets: dict[str, tuple[bytes, str]] = {}
        self.plans: dict[str, dict[int, SeatingPlan]] = {}
        self.audits: dict[str, list[AuditRecord]] = {}
        self.invitations: dict[str, dict[tuple[int, str], InvitationRecord]] = {}
        self.organizers: dict[str, Organizer] = {}
        self.email_idempotency: dict[str, dict[str, Any]] = {}
        self.rate_limits: dict[tuple[str, str, int], int] = {}

    def delete_event_subtree(self, event_id: str) -> None:
        with self._lock:
            self.events.pop(event_id, None)
            self.guests.pop(event_id, None)
            self.relationships.pop(event_id, None)
            self.tables.pop(event_id, None)
            self.constraints.pop(event_id, None)
            self.plans.pop(event_id, None)
            self.audits.pop(event_id, None)
            self.invitations.pop(event_id, None)
            self._versions.pop(event_id, None)

    def create_event(self, event: Event) -> Event:
        if event.event_id in self.events:
            raise ConflictError(f"Event '{event.event_id}' already exists.")
        self.events[event.event_id] = event.model_copy(deep=True)
        return event

    def get_event(self, event_id: str, organizer_id: str | None = None) -> Event:
        ev = self.events.get(event_id)
        if not ev:
            raise NotFoundError(f"Event '{event_id}' was not found.")
        if organizer_id is not None and ev.organizer_id != organizer_id:
            raise ForbiddenError("You do not have permission to access this event.")
        return ev.model_copy(deep=True)

    def list_events_by_organizer(self, organizer_id: str, limit: int = 50) -> list[Event]:
        evs = [e.model_copy(deep=True) for e in self.events.values() if e.organizer_id == organizer_id]
        evs.sort(key=lambda e: e.updated_at, reverse=True)
        return evs[:limit]

    def bump_event_version(self, event_id: str, expected_version: int, updates: dict[str, Any] | None = None) -> Event:
        with self._lock:
            ev = self.events.get(event_id)
            if not ev:
                raise NotFoundError(f"Event '{event_id}' was not found.")
            if ev.event_version != expected_version:
                raise ConflictError("Event was modified concurrently; refresh and retry.")
            data = ev.model_dump()
            if updates:
                data.update(updates)
            data["event_version"] = expected_version + 1
            data["updated_at"] = utc_now()
            updated = Event.model_validate(data)
            self.events[event_id] = updated
            return updated.model_copy(deep=True)

    def commit_edit(
        self,
        event: Event,
        guests: list[Guest],
        plan: SeatingPlan | None = None,
        event_updates: dict[str, Any] | None = None,
        *,
        tables: list[Table] | None = None,
        delete_guest_id: str | None = None,
        delete_rel_ids: tuple[str, ...] = (),
    ) -> Event:
        with self._lock:
            updates: dict[str, Any] = dict(event_updates or {})
            if plan and not plan.is_deleted and "accepted_plan_version" not in updates:
                updates["accepted_plan_version"] = plan.plan_version
            updated = self.bump_event_version(event.event_id, event.event_version, updates or None)
            if plan:
                self.put_plan(event.event_id, plan)
            self.batch_put_guests(event.event_id, guests)
            for table in tables or ():
                self.put_table(event.event_id, table)
            for rid in delete_rel_ids:
                self.delete_relationship(event.event_id, rid)
            if delete_guest_id is not None:
                self.delete_guest(event.event_id, delete_guest_id)
            return updated

    def get_guest(self, event_id: str, guest_id: str) -> Guest | None:
        guest = self.guests.get(event_id, {}).get(guest_id)
        return guest.model_copy(deep=True) if guest else None

    def guest_stats(self, event_id: str) -> list[tuple[str, str | None]]:
        return [(g.rsvp_status, g.assigned_table_id) for g in self.guests.get(event_id, {}).copy().values()]

    def list_guests(self, event_id: str, limit: int = 500, cursor: str | None = None) -> tuple[list[Guest], str | None]:
        bucket = self.guests.get(event_id, {}).copy()
        offset = int(decode_cursor(cursor)["offset"]) if cursor else 0
        limit = max(1, min(limit, 500))
        chunk = [bucket[k].model_copy(deep=True) for k in sorted(bucket)[offset:offset + limit]]
        next_cur = encode_cursor({"offset": offset + limit}) if offset + limit < len(bucket) else None
        return chunk, next_cur

    def list_all_guests(self, event_id: str) -> list[Guest]:
        bucket = self.guests.get(event_id, {}).copy()
        return [bucket[k].model_copy(update={"prefer_with_guest_ids": bucket[k].prefer_with_guest_ids.copy(),
                                            "avoid_guest_ids": bucket[k].avoid_guest_ids.copy()})
                for k in sorted(bucket)]

    def put_guest(self, event_id: str, guest: Guest) -> Guest:
        self.guests.setdefault(event_id, {})[guest.guest_id] = guest.model_copy(deep=True)
        return guest

    def batch_put_guests(self, event_id: str, guests: list[Guest]) -> None:
        bucket = self.guests.setdefault(event_id, {})
        for g in guests:
            bucket[g.guest_id] = g.model_copy(deep=True)

    def delete_guest(self, event_id: str, guest_id: str) -> None:
        self.guests.get(event_id, {}).pop(guest_id, None)

    def list_relationships(self, event_id: str) -> list[GuestRelationship]:
        rmap = self.relationships.get(event_id, {})
        return [rmap[k].model_copy(deep=True) for k in sorted(rmap.keys())]

    def put_relationship(self, event_id: str, rel: GuestRelationship) -> GuestRelationship:
        self.relationships.setdefault(event_id, {})[rel.rel_id] = rel.model_copy(deep=True)
        return rel

    def delete_relationship(self, event_id: str, rel_id: str) -> None:
        self.relationships.get(event_id, {}).pop(rel_id, None)

    def get_table(self, event_id: str, table_id: str) -> Table | None:
        table = self.tables.get(event_id, {}).get(table_id)
        return table.model_copy(deep=True) if table else None

    def list_tables(self, event_id: str) -> list[Table]:
        tmap = self.tables.get(event_id, {})
        return [tmap[k].model_copy(deep=True) for k in sorted(tmap.keys())]

    def put_table(self, event_id: str, table: Table) -> Table:
        self.tables.setdefault(event_id, {})[table.table_id] = table.model_copy(deep=True)
        return table

    def delete_table(self, event_id: str, table_id: str) -> None:
        self.tables.get(event_id, {}).pop(table_id, None)

    def list_constraints(self, event_id: str) -> list[SeatingConstraint]:
        cmap = self.constraints.get(event_id, {})
        return [cmap[k].model_copy(deep=True) for k in sorted(cmap.keys())]

    def put_constraint(self, event_id: str, constraint: SeatingConstraint) -> SeatingConstraint:
        self.constraints.setdefault(event_id, {})[constraint.constraint_id] = constraint.model_copy(deep=True)
        return constraint

    def delete_constraint(self, event_id: str, constraint_id: str) -> None:
        self.constraints.get(event_id, {}).pop(constraint_id, None)

    def save_snapshot(self, event_id: str, job_id: str, kind: str, payload: dict[str, Any]) -> str:
        return self.save_snapshot_json(event_id, job_id, kind, json.dumps(payload, separators=(",", ":"), default=str))

    def save_snapshot_json(self, event_id: str, job_id: str, kind: str, raw: str) -> str:
        ref = f"mem://{event_id}/{job_id}/{kind}"
        self.snapshots[ref] = raw
        return ref

    def load_snapshot(self, ref: str) -> dict[str, Any]:
        return json.loads(self.load_snapshot_json(ref))

    def load_snapshot_json(self, ref: str) -> str | bytes:
        if ref not in self.snapshots:
            raise NotFoundError(f"Snapshot '{ref}' not found.")
        return self.snapshots[ref]

    def save_binary_asset(self, key: str, data: bytes, content_type: str) -> str:
        with self._lock:
            self.binary_assets[key] = (bytes(data), content_type)
            return key

    def load_binary_asset(self, key: str) -> tuple[bytes, str]:
        with self._lock:
            if key not in self.binary_assets:
                raise NotFoundError("Invitation template file was not found.")
            return self.binary_assets[key]

    def delete_binary_asset(self, key: str) -> None:
        with self._lock:
            self.binary_assets.pop(key, None)

    def claim_job(self, key: str, job: OptimizationJob) -> str:
        with self._lock:
            k = (job.organizer_id, key)
            if k not in self.idempotency:
                self.put_job(job)
                self.idempotency[k] = job.job_id
            return self.idempotency[k]

    def attach_execution(self, job: OptimizationJob, arn: str) -> None:
        with self._lock:
            self.jobs[job.job_id].execution_arn = arn

    def put_job(self, job: OptimizationJob) -> OptimizationJob:
        self.jobs[job.job_id] = job.model_copy(deep=True)
        return job

    def get_job(self, job_id: str, organizer_id: str | None = None) -> OptimizationJob:
        job = self.jobs.get(job_id)
        if not job:
            raise NotFoundError(f"Optimization job '{job_id}' was not found.")
        if organizer_id is not None and job.organizer_id != organizer_id:
            raise ForbiddenError("You do not have permission to access this job.")
        return job.model_copy(deep=True)

    def update_job(
        self,
        job: OptimizationJob,
        status: JobStatus,
        stage_message: str,
        resulting_plan_version: int | None = None,
        error_message: str | None = None,
        diagnostics: list[str] | None = None,
    ) -> OptimizationJob:
        job.status = status
        job.stage_message = stage_message
        job.updated_at = utc_now()
        if resulting_plan_version is not None:
            job.resulting_plan_version = resulting_plan_version
        if error_message is not None:
            job.error_message = error_message
        if diagnostics is not None:
            job.diagnostics = diagnostics
        with self._lock:
            current = self.get_job(job.job_id)
            if current.status in TERMINAL:
                return current
            job.execution_arn = current.execution_arn
            return self.put_job(job)

    def next_plan_version(self, event_id: str) -> int:
        with self._lock:
            self._versions[event_id] = self._versions.get(event_id, 0) + 1
            return self._versions[event_id]

    def put_plan(self, event_id: str, plan: SeatingPlan) -> SeatingPlan:
        with self._lock:
            self._versions[event_id] = max(self._versions.get(event_id, 0), plan.plan_version)
            self.plans.setdefault(event_id, {})[plan.plan_version] = _copy_plan(plan)
            return plan

    def publish(self, job: OptimizationJob, plan: SeatingPlan) -> OptimizationJob:
        with self._lock:
            current = self.get_job(job.job_id)
            if current.status in TERMINAL:
                return current
            if self.get_event(job.event_id).event_version != job.snapshot_event_version:
                return self.update_job(current, JobStatus.STALE, "Event changed before publication")
            if plan.plan_version in self.plans.get(job.event_id, {}):
                raise ConflictError("Plan version already exists.")
            self.put_plan(job.event_id, plan)
            job.execution_arn = current.execution_arn
            return self.put_job(job)

    def list_plans(self, event_id: str, limit: int = 20, include_deleted: bool = False) -> list[SeatingPlan]:
        pmap = self.plans.get(event_id, {}).copy()
        versions = [v for v in sorted(pmap, reverse=True) if include_deleted or not pmap[v].is_deleted]
        return [_copy_plan(pmap[v]) for v in versions[:limit]]

    def get_plan(self, event_id: str, plan_version: int) -> SeatingPlan:
        plan = self.plans.get(event_id, {}).get(plan_version)
        if not plan:
            raise NotFoundError(f"Plan version {plan_version} not found for event '{event_id}'.")
        return _copy_plan(plan)

    def put_audit(self, audit: AuditRecord) -> AuditRecord:
        self.audits.setdefault(audit.event_id, []).append(audit.model_copy(deep=True))
        return audit

    def put_invitation_record(self, record: InvitationRecord) -> InvitationRecord:
        with self._lock:
            self.invitations.setdefault(record.event_id, {})[(record.plan_version, record.target_key)] = record.model_copy(deep=True)
            return record

    def list_invitation_records(self, event_id: str) -> list[InvitationRecord]:
        with self._lock:
            recs = list(self.invitations.get(event_id, {}).values())
            recs.sort(key=lambda r: (r.plan_version, r.updated_at), reverse=True)
            return [r.model_copy(deep=True) for r in recs]

    def get_organizer(self, organizer_id: str) -> Organizer | None:
        org = self.organizers.get(organizer_id)
        return org.model_copy(deep=True) if org else None

    def upsert_organizer(self, organizer: Organizer) -> Organizer:
        with self._lock:
            self.organizers[organizer.organizer_id] = organizer.model_copy(deep=True)
            return organizer.model_copy(deep=True)

    def claim_email_idempotency(self, idempotency_key: str, template_name: str, ttl_seconds: int = 7 * 86400) -> bool:
        _ = ttl_seconds
        with self._lock:
            existing = self.email_idempotency.get(idempotency_key)
            if existing and not str(existing.get("status", "")).startswith("FAILED:"):
                return False
            self.email_idempotency[idempotency_key] = {
                "template_name": template_name,
                "status": "SENDING",
                "ses_message_id": None,
            }
            return True

    def update_email_idempotency(self, idempotency_key: str, status: str, ses_message_id: str | None) -> None:
        with self._lock:
            rec = self.email_idempotency.setdefault(idempotency_key, {})
            rec["status"] = status
            rec["ses_message_id"] = ses_message_id

    def consume_rate_limit(self, scope: str, key: str, max_requests: int, window_seconds: int) -> bool:
        bucket = int(time.time()) // max(1, window_seconds)
        with self._lock:
            k = (scope, key, bucket)
            cur = self.rate_limits.get(k, 0)
            if cur >= max_requests:
                return False
            self.rate_limits[k] = cur + 1
            return True
