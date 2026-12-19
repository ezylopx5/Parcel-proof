"""A stand-in for the S3 client in tests: it keeps every version, as a bucket with Object Lock does, and computes
the SHA-256 checksum S3 returns."""

import base64
import hashlib


class FakeS3:
    def __init__(self):
        self.objects: dict[tuple[str, str], list[dict]] = {}
        self.puts: list[dict] = []
        self.fail: Exception | None = None

    def put_object(self, **kw):
        if self.fail:
            raise self.fail
        self.puts.append(kw)
        versions = self.objects.setdefault((kw["Bucket"], kw["Key"]), [])
        versions.append({"body": kw["Body"], "version": f"v{len(versions) + 1}", "mode": kw.get("ObjectLockMode"),
                         "until": kw.get("ObjectLockRetainUntilDate")})
        return {"VersionId": versions[-1]["version"]}

    def head_object(self, **kw):
        if self.fail:
            raise self.fail
        versions = self.objects[(kw["Bucket"], kw["Key"])]
        obj = next(v for v in versions if v["version"] == kw.get("VersionId", versions[-1]["version"]))
        out = {"VersionId": obj["version"], "ObjectLockMode": obj["mode"], "ObjectLockRetainUntilDate": obj["until"]}
        if kw.get("ChecksumMode") == "ENABLED":
            out["ChecksumSHA256"] = base64.b64encode(hashlib.sha256(obj["body"]).digest()).decode()
        return out
