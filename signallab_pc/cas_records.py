"""Signatures binding a worksheet value to its reusable scientific context."""
from hashlib import sha256
import json


def digest(value, encoded=None):
    if encoded is None:
        from .cas_engine import encode
        encoded=encode(value)
    return sha256(encoded.encode('utf-8')).hexdigest()


def record_signature(record, value_digest):
    descriptor={key:value for key,value in record.items() if key!='digest'}
    text=json.dumps(descriptor,sort_keys=True,separators=(',',':'),allow_nan=False)
    return sha256((value_digest+text).encode('utf-8')).hexdigest()
