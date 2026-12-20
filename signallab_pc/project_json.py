"""Stream the existing JSON project and session schemas without copying whole signals."""

import json
import base64

from .atomic_file import atomic_text_file, write_json_value
from .execution import ExecutionContext
from .jobs import checkpoint as check_job
from .project import _sample_pairs


_SAMPLE_BLOCK = 8192


def _workspace_version(workspace):
    """Use v5 only for structural editor drafts, including nested source banks."""
    def structured(field):
        if not isinstance(field,dict):
            return False
        if field.get('editor') == 'expression-v1':
            return True
        # Only descend into form containers. Record arrays and project
        # metadata are not inputs and may contain millions of elements.
        fields = field.get('fields')
        if isinstance(fields,dict) and any(structured(v) for v in fields.values()):
            return True
        banks = field.get('banks')
        if isinstance(banks,dict):
            for bank in banks.values():
                if isinstance(bank,list) and any(isinstance(row,list) and len(row)==2
                                                and structured(row[1]) for row in bank):
                    return True
        return False

    for tool in workspace.get('tools',()):
        inputs = tool.get('inputs') if isinstance(tool,dict) else None
        if isinstance(inputs,dict) and (structured(inputs) or structured(inputs.get('source'))):
            return 5
    return 4 if 'cas' in workspace else 3


def _write_signal(stream, record, encoder, check):
    properties = {key:value for key,value in record.items() if key != 'data'}
    fields = {key:value for key,value in record['data'].items() if key != 'values'}
    values = record['data']['values']
    # Both objects have mandatory fields. Append the sample array to the
    # encoded data object, with all keys and scalar values escaped by JSON.
    stream.write(encoder.encode(properties)[:-1] + ',"data":' + encoder.encode(fields)[:-1] + ',"values":[')
    for start in range(0,len(values),_SAMPLE_BLOCK):
        check()
        block = _sample_pairs(values[start:start+_SAMPLE_BLOCK])
        stream.write(',\n' if start else '\n')
        stream.write(encoder.encode(block)[1:-1])
    stream.write('\n]}}')


def save(path, records, *, workspace=None, before_commit=None, checkpoint=None):
    """Write a stable catalog with atomic publication and cancellation between blocks."""
    check = checkpoint or check_job
    check()
    largest = max((len(row['data']['values']) for row in records if row['kind']=='signal'),default=0)
    # Estimate the transient Python pairs, float objects, and their encoded text.
    block_bytes = 256*min(_SAMPLE_BLOCK,largest)
    def encode_block(value):
        if isinstance(value, bytes):
            check()
            return base64.b64encode(value).decode('ascii')
        raise TypeError('Tipo de registro de proyecto no serializable.')

    encoder = json.JSONEncoder(ensure_ascii=False,allow_nan=False,separators=(',',':'),default=encode_block)

    def commit_check():
        check()
        if before_commit is not None:
            before_commit()

    with ExecutionContext().reserve(block_bytes), atomic_text_file(path,before_commit=commit_check) as stream:
        if workspace is not None:
            version = _workspace_version(workspace)
            stream.write(f'{{"format":"signallab-session","schema_version":{version},"project":')
        stream.write('{"format":"signallab-project","schema_version":2,"records":[')
        for index, record in enumerate(records):
            check()
            stream.write(',\n' if index else '\n')
            if record['kind']=='signal':
                _write_signal(stream,record,encoder,check)
            else:
                write_json_value(stream,record,encoder=encoder,checkpoint=check)
        stream.write('\n]}')
        if workspace is not None:
            stream.write(',"workspace":')
            write_json_value(stream,workspace,encoder=encoder,checkpoint=check)
            stream.write('}')
        stream.write('\n')
