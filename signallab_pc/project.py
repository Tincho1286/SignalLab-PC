"""Proyecto compartido: instantáneas tipadas, procedencia y persistencia atómica."""
from copy import deepcopy
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
import json
from math import copysign
import numpy as np
from .model import Signal
from .filters import Transfer
from .operation_provenance import content_digest, encoded_digest
from .state_space import StateModel
from . import stft_storage


def encode(value, *, compact=False):
    if isinstance(value, Signal):
        samples = np.array(value.values, dtype=np.complex128, copy=True).reshape(-1) if compact else _sample_pairs(value.values)
        if compact:
            if not samples.size or not np.isfinite(samples).all():
                raise ValueError('El registro requiere muestras finitas.')
            samples.setflags(write=False)
        return 'signal', dict(values=samples,
            origin=value.origin,step=value.step,units=value.units,name=value.name,
            domain=value.domain,expression=value.expression,metadata=deepcopy(value.metadata))
    if isinstance(value, Transfer):
        return 'system', dict(b=[[float(v.real),float(v.imag)] for v in value.b],
            a=[[float(v.real),float(v.imag)] for v in value.a],domain=value.domain,name=value.name,sos=value.sos.tolist() if value.sos is not None else None,advance=value.advance,sample_period_s=value.sample_period_s,roc=deepcopy(value.roc))
    if isinstance(value,StateModel):
        data={'dt':value.dt,'name':value.name}
        for key in ('A','B','C','D'):
            matrix=getattr(value,key)
            data[key]={'shape':list(matrix.shape),'values':[[float(z.real),float(z.imag)] for z in matrix.reshape(-1)]}
        return 'state_space',data
    if isinstance(value,dict):return 'calculation',deepcopy(value)
    raise TypeError('Tipo de objeto no admitido en el proyecto.')


def _sample_pairs(samples):
    return np.asarray(samples, dtype=np.complex128, order='C').view(np.float64).reshape(-1, 2).tolist()


def _record_without_samples(record):
    if record['kind'] != 'signal':
        return record
    return {**record, 'data': {k: v for k, v in record['data'].items() if k != 'values'}}


def _export_record(record):
    if record['kind']=='calculation' and stft_storage.is_stft(record['data']):
        return deepcopy({**record, 'data':stft_storage.json_data(record['data'])})
    if record['kind'] != 'signal':
        return deepcopy(record)
    data = deepcopy(_record_without_samples(record))
    data['data']['values'] = _sample_pairs(record['data']['values'])
    return data


def _validate_record(record, records, checkpoint=None):
    if 'channel_view' in record:
        from .channels import validate_view
        validate_view(record['channel_view'],record['kind'])
    fields = _record_without_samples(record)
    if record['kind']=='calculation' and stft_storage.is_stft(record['data']):
        from .jobs import checkpoint as check_job
        stft_storage.validate(record['data'], record['parents'], records, checkpoint or check_job)
        fields = {**record, 'data':{k:v for k,v in record['data'].items() if k!='blocks'}}
    json.dumps(fields, allow_nan=False)


def decode(kind,data,*,checkpoint=None):
    from .input_files import complex_pairs
    if kind=='signal':
        samples = data['values']
        fields = deepcopy({k: v for k, v in data.items() if k != 'values'})
        if not isinstance(samples, np.ndarray):
            samples = complex_pairs(samples, checkpoint=checkpoint)
        return Signal(samples, **fields)
    data=deepcopy(data)
    if kind=='system':
        for key in ('b','a'):
            data[key] = complex_pairs(data[key], checkpoint=checkpoint, field='coeficientes '+key)
        return Transfer(**data)
    if kind=='state_space':
        for key in ('A','B','C','D'):
            matrix = data[key]
            data[key] = complex_pairs(matrix['values'], checkpoint=checkpoint, field='matriz '+key).reshape(matrix['shape'])
        return StateModel(**data)
    if kind=='calculation' and isinstance(data,dict):return data
    raise ValueError('Tipo de registro desconocido.')


def _calculated_references(value):
    pending = [value]
    while pending:
        node = pending.pop()
        if isinstance(node,dict):
            if len(node) == 1:
                field, identifier = next(iter(node.items()))
                if field in ('result_id','record') and isinstance(identifier,str):
                    yield node, field, identifier
                    continue
            if ('dtype' in node and 'shape' in node) or set(node)=={'type','data'}:
                continue
            pending.extend(item for item in node.values() if isinstance(item,(dict,list,tuple)))
        elif isinstance(node,(list,tuple)):
            pending.extend(item for item in node if isinstance(item,(dict,list,tuple)))


def _check_calculated_links(record, known, previous):
    """Resolve embedded links in their source catalog before IDs can be remapped."""
    forward = False
    if record['kind']=='calculation':
        for _, _, key in _calculated_references(record['data'].get('calculated_data')):
            if key not in known:
                raise ValueError(f"El resultado {record['id']} contiene una referencia ausente del proyecto de origen.")
            if key not in previous:
                forward = True
    return forward


def _dependencies(record):
    yield from record['parents']
    if record['kind']=='calculation':
        yield from (key for _,_,key in _calculated_references(record['data'].get('calculated_data')))


def _contains_id(value, key, checkpoint):
    pending=[iter((value,))]
    seen=set()
    while pending:
        checkpoint()
        try:
            node=next(pending[-1])
        except StopIteration:
            pending.pop()
            continue
        if isinstance(node,str) and node==key:
            return True
        if isinstance(node,(dict,list,tuple)) and id(node) not in seen:
            seen.add(id(node))
            if isinstance(node,dict) and key in node:
                return True
            pending.append(iter(node.values() if isinstance(node,dict) else node))
    return False


class Project:
    def __init__(self):
        self._records={};self.dirty=False
        self._records_lock=RLock()
        self._revision = 0
        self._verification_cache = None

    @property
    def revision(self):
        """Version of the in-memory catalog, including changes to metadata."""
        with self._records_lock:
            return self._revision

    def _mark_changed(self):
        # Called by writers while holding the records lock.
        self._revision += 1
        self.dirty = True

    def _require_revision(self, expected):
        # The RLock serializes other threads, but a callback in the current
        # thread can run another project action before the outer commit.
        if self._revision != expected:
            raise ValueError('El proyecto cambió durante la operación. Revisá los datos y volvé a intentarlo.')

    def mark_saved(self, revision):
        """Clear the dirty flag only if this exact revision was saved."""
        with self._records_lock:
            if self._revision == revision:
                self.dirty = False

    @contextmanager
    def stage_records(self, *, before_commit):
        """Stage additions together and serialize writers during the commit."""
        with self._records_lock:
            revision = self._revision
            staged = Project()
            staged._records = self._records.copy()
            staged._verification_cache = {}
            yield staged
            before_commit()
            if staged._revision:
                self._require_revision(revision)
                # The caller may retain and edit staged after the with block.
                # Share immutable records only, never a writable catalog.
                self._records = staged._records.copy()
                self._mark_changed()

    def add(self,value,*,title=None,operation='',parents=(),tool=None,verification=None):
        kind,data=encode(value, compact=True)
        if (title is not None and not isinstance(title,str)) or not isinstance(operation,str):
            raise ValueError('El título y la operación deben ser texto.')
        parents=list(dict.fromkeys(parents))
        record=dict(id=uuid4().hex,kind=kind,title=title or getattr(value,'name','Cálculo'),
                    operation=operation,parents=parents,created=datetime.now(timezone.utc).isoformat(),data=data)
        record['tool']=deepcopy(tool) if tool else None
        with self._records_lock:
            revision = self._revision
            _validate_record(record, self._records)
            if any(parent not in self._records for parent in parents):raise ValueError('Origen no registrado en el proyecto.')
            _check_calculated_links(record,self._records,self._records)
            if verification is not None:
                expected, parent_digests, checkpoint = verification
                record['verified_provenance'] = {'schema': 1, 'content': expected, 'parents': list(parent_digests)}
                cache = self._verification_cache if self._verification_cache is not None else {}
                def check_source():
                    checkpoint()
                    self._require_revision(revision)
                self._verify_record(record, check_source, cache)
            self._require_revision(revision)
            self._records[record['id']] = record
            self._mark_changed()
        return record['id']

    def _record_digest(self, record, checkpoint):
        data = record['data']
        if record['kind'] == 'system' and record['id'] in self._records:
            pivot = data['a'][0]
            if (pivot != [1, 0] or copysign(1, pivot[1]) < 0
                    or not {'advance', 'sample_period_s', 'roc'} <= data.keys()):
                return content_digest(self.get(record['id']), checkpoint)
        return encoded_digest(record['kind'], data, checkpoint)

    def record_digest(self, key, checkpoint):
        return self._record_digest(self._records[key], checkpoint)

    def _verify_record(self, record, checkpoint, cache):
        proof = record['verified_provenance']
        if (not isinstance(proof, dict) or type(proof.get('schema')) is not int
                or proof['schema'] != 1 or not isinstance(proof.get('parents'), list)
                or len(proof['parents']) != len(record['parents'])):
            raise ValueError('La procedencia verificada del registro tiene un formato inválido.')
        key = record['id']
        if key not in cache:
            cache[key] = self._record_digest(record, checkpoint)
        if cache[key] != proof.get('content'):
            raise ValueError('El resultado o la entrada cambió después del cálculo.')
        for parent, expected in zip(record['parents'], proof['parents'], strict=True):
            if parent not in cache:
                cache[parent] = self._record_digest(self._records[parent], checkpoint)
            if cache[parent] != expected:
                raise ValueError('El origen registrado no coincide con los datos utilizados en el cálculo.')
    def _stable_records(self):
        """Take a shallow snapshot of the internally owned, immutable records."""
        with self._records_lock:
            return tuple(self._records.values())

    def _select_records(self,kind,include_archived=True):
        from .result_expressions import expression_result
        for record in self._stable_records():
            if not include_archived and record.get('organization',{}).get('archived'):
                continue
            if (kind is None or record['kind']==kind or kind=='expression' and record['kind']=='calculation'
                    and expression_result(record['data']) is not None):
                yield record

    def records(self,kind=None):
        return [_export_record(record) for record in self._select_records(kind)]

    def snapshot(self):
        """Capture the catalog under its lock and share immutable record samples."""
        snapshot = Project()
        with self._records_lock:
            snapshot._records = self._records.copy()
            snapshot._revision = self._revision
        return snapshot

    def publish_prepared(self, source, *, before_commit, based_on=None):
        """Publish validated additions without rekeying or copying their values."""
        original = {} if based_on is None else {record['id']:record for record in based_on._stable_records()}
        prepared = {}
        dependencies = set()
        for record in source._stable_records():
            key = record['id']
            if key in original:
                if original[key] is not record:
                    raise ValueError('La preparación reemplazó una entrada del proyecto.')
                continue
            dependencies.update(parent for parent in record['parents'] if parent not in prepared)
            # Historical calculations may refer to records outside parents.
            if record['kind']=='calculation' and original:
                dependencies.update(key for _,_,key in _calculated_references(
                    record['data'].get('calculated_data')) if key in original)
            prepared[key] = record
        with self._records_lock:
            revision = self._revision
            if self._records.keys() & prepared.keys():
                raise ValueError('El proyecto ya contiene uno o más resultados preparados.')
            if any(parent not in original or not self._same_dependency(parent,original[parent])
                   for parent in dependencies):
                raise ValueError('Una entrada del cálculo cambió o ya no está en el proyecto.')
            before_commit()
            if prepared:
                self._require_revision(revision)
                self._records.update(prepared)
                self._mark_changed()
    def _same_dependency(self,key,original):
        current=self._records.get(key)
        return current is not None and current['data'] is original['data'] and current['parents']==original['parents']

    def headers(self,kind=None,*,include_archived=True):
        return [deepcopy({key:value for key,value in record.items() if key!='data'})
                for record in self._select_records(kind,include_archived)]

    def active_count(self):
        with self._records_lock:
            return sum(not record.get('organization', {}).get('archived')
                       for record in self._records.values())

    def set_channel_views(self, updates):
        """Commit presentation-only changes together, keeping immutable samples and proofs."""
        from .channels import validate_view
        with self._records_lock:
            prepared={}
            for key,fields in updates.items():
                record=self._records[key]
                view={**record.get('channel_view',{}),**fields}
                validate_view(view,record['kind'])
                if view!=record.get('channel_view',{}):
                    prepared[key]={**record,'channel_view':view}
            if prepared:
                self._records.update(prepared)
                self._mark_changed()

    def channel_headers(self):
        """Lightweight channel descriptors, without decoding or copying sample arrays."""
        rows=[]
        for record in self._stable_records():
            if record['kind']!='signal' or record.get('organization',{}).get('archived'):
                continue
            data=record['data']
            meta=data.get('metadata',{})
            from .signal_semantics import signal_kind
            kind=signal_kind(data['domain'],data['units'],meta)
            if kind!='temporal' and meta.get('operation')!='DFT':
                continue
            rows.append(dict(id=record['id'],title=record['title'],operation=record['operation'],
                             count=len(data['values']),domain=data['domain'],origin=data['origin'],
                             step=data['step'],units=data['units'],kind=kind,
                             view=dict(record.get('channel_view',{})),
                             metadata={k:deepcopy(meta[k]) for k in (
                                 'channel_group','channel_id','channel_index','sample_rate_hz',
                                 'time_start_s','amplitude_units','source_file','source_variable',
                                 'column','row','source_interval','operation') if k in meta}))
        return rows

    def organize(self,key,*,title=None,group=None,description=None,tags=None,archived=None):
        """Edit catalog metadata without changing scientific values or provenance."""
        from .project_catalog import organization, title_text
        updates={name:value for name,value in (('group',group),('description',description),
                                                ('tags',tags),('archived',archived)) if value is not None}
        with self._records_lock:
            current=self._records[key]
            changed={**current}
            if title is not None:
                changed['title']=title_text(title)
            if updates:
                changed['organization']=organization({**current.get('organization',{}),**updates})
            if changed['title']!=current['title'] or changed.get('organization')!=current.get('organization'):
                self._records[key]=changed
                self._mark_changed()

    def dependencies(self):
        """Return the direct project links, including historical result references."""
        records=self._stable_records()
        known={record['id'] for record in records}
        return {record['id']:tuple(dict.fromkeys(key for key in _dependencies(record) if key in known))
                for record in records}

    def remove_unreferenced(self,key,*,workspace,checkpoint=lambda:None):
        """Remove a leaf only when no project record or saved workspace uses it."""
        with self._records_lock:
            checkpoint()
            revision = self._revision
            if key not in self._records:
                raise KeyError(key)
            if _contains_id(workspace,key,checkpoint):
                raise ValueError('Un borrador o una hoja del escritorio conserva este resultado.')
            for record in tuple(self._records.values()):
                checkpoint()
                if record['id']!=key and key in _dependencies(record):
                    raise ValueError('Otro resultado depende de este registro: '+record['title'])
            checkpoint()
            self._require_revision(revision)
            del self._records[key]
            self._mark_changed()

    def describe(self,key):
        record=self._records[key];data=record['data']
        if record['kind']=='signal':
            from .signal_semantics import comparison_traits, signal_kind
            metadata=data.get('metadata',{})
            details={k:deepcopy(data[k]) for k in ('domain','origin','step','units','name')}
            for field in ('sample_rate_hz','time_start_s'):
                if field in metadata:
                    details[field]=deepcopy(metadata[field])
            details['physical_clock']={key:details[key] for key in ('sample_rate_hz','time_start_s') if key in details}
            if metadata.get('irregular_time_grid'):
                details['irregular_time_grid']=True
                details['physical_clock']['irregular_time_grid']=True
            input_clock=metadata.get('input_clock',{}) if metadata.get('operation')=='DFT' else {}
            if isinstance(input_clock,dict):
                details['inverse_clock']={key:deepcopy(input_clock[key]) for key in ('sample_rate_hz','time_start_s','irregular_time_grid')
                                          if key in input_clock}
            if metadata.get('operation') == 'DFT':
                from .experimental_comparison import record_reference

                inverse_origin = metadata.get('input_origin', metadata.get('source_origin'))
                if type(inverse_origin) is int:
                    details['inverse_origin'] = inverse_origin
                receipt = metadata.get('dft_input_context')
                source = dict(input_clock) if isinstance(input_clock, dict) else {}
                source['amplitude_units'] = metadata.get('amplitude_units')
                if isinstance(receipt, dict):
                    source.update(receipt)
                details['inverse_experimental_reference'] = record_reference(source)
            dft_provenance=metadata.get('dft_provenance')
            if isinstance(dft_provenance,dict) and isinstance(units:=dft_provenance.get('input_units'),str) and units:
                details['dft_input_units']=units
            data_kind=signal_kind(data['domain'],data['units'],metadata)
            if data_kind in ('frequency_response','frequency_values') and 'period_s' in metadata:
                details['response_period_s']=deepcopy(metadata['period_s'])
            if data_kind == 'temporal' and data['domain'] == 'discrete' and 'sample_rate_hz' in details:
                from .experimental_comparison import record_reference
                details['experimental_reference'] = record_reference(metadata)
            return dict(details,kind='signal',count=len(data['values']),data_kind=data_kind,
                        comparison_traits=comparison_traits(data['domain'],data_kind,metadata),
                        centered_dft=(data['domain']=='frequency' and data['units']=='rad/muestra'
                                      and metadata.get('dft_order')=='centered'))
        if record['kind']=='system':
            period=data['sample_period_s'] if 'sample_period_s' in data else self.sample_period(key)
            return {'kind':'system','domain':data['domain'],'name':data['name'],
                    'advance':data.get('advance',0),'sample_period_s':period,
                    'roc_mode':(data.get('roc') or {}).get('mode'),
                    'numerator_count':len(data['b']),'denominator_count':len(data['a']),
                    'complex_coefficients':any(imag for coefficients in (data['b'],data['a']) for _,imag in coefficients),
                    'denominator_has_feedback':any(real or imag for real,imag in data['a'][1:]),
                    'sos_count':len(data['sos']) if data.get('sos') is not None else 0}
        if record['kind']=='state_space':
            return {'kind':'state_space','domain':'continuous' if data.get('dt') is None else 'discrete',
                    'sample_period_s':data.get('dt'),'states':data['A']['shape'][0],
                    'inputs':data['B']['shape'][1],'outputs':data['C']['shape'][0]}
        from .rf_storage import is_rf_data
        if is_rf_data(data):
            return {'kind':'calculation','data_kind':'rf_network','parameters':data.get('representation'),
                    'ports':data.get('ports'),'count':data.get('frequencies'),
                    'verified':'verified_provenance' in record}
        if record['kind']=='calculation' and data.get('format')=='sigmf':
            from .sigmf_storage import is_sigmf_reference
            if is_sigmf_reference(data):
                return {'kind':'calculation','data_kind':'sigmf_recording','count':data['samples'],
                        'sample_rate_hz':data['sample_rate_hz'],'label':'Referencia SigMF'}
        if record['kind']=='calculation' and type(data.get('schema')) is int and data['schema']==1:
            verified='verified_provenance' in record
            if data.get('format')=='signallab-communications':
                if data.get('kind')=='bits':
                    return {'kind':'calculation','data_kind':'communications_bits','count':data.get('length'),
                            'verified':verified}
                if data.get('kind')=='experiment':
                    from .project_catalog import result_status
                    status,qualifiers=result_status(data)
                    signals={}
                    roles=data.get('roles')
                    if verified and isinstance(roles,list) and len(roles)==len(record['parents']):
                        for role,parent in zip(roles,record['parents'],strict=True):
                            if role in ('symbols','pilot','upsampled','tx','matched','observed','channel_output','awgn'):
                                if (description:=self._typed_parent_description(record,{'result_id':parent},'signal')) is not None:
                                    signals[role]=description
                    return {'kind':'calculation','data_kind':'communications_experiment','verified':verified,
                            'status':status,'qualifiers':qualifiers,'signals':signals}
            if data.get('operation')=='rf_flat_link':
                return {'kind':'calculation','data_kind':'rf_flat_link','verified':verified,'status':'conditioned'}
            if data.get('operation')=='distribution_fit' and isinstance(law:=data.get('estimated_distribution'),dict):
                return {'kind':'calculation','data_kind':'distribution_fit','family':law.get('family'),
                        'verified':verified,'status':'estimated'}
            if data.get('kind')=='fixed-filter':
                roles=data.get('calculated_data')
                signals={}
                if isinstance(roles,dict):
                    for role in ('output','reference','storage_reference'):
                        entry=roles.get(role)
                        info=self._typed_parent_description(record,entry,'signal')
                        if info is not None:
                            signals[role]=info
                return {'kind':'calculation','data_kind':'fixed_filter','verified':verified,
                        'status':'approximate','signals':signals,'embedded_codes':True}
            if data.get('kind') in ('fixed-point','quantized-record'):
                return {'kind':'calculation','embedded_codes':True,'status':'approximate'}
            if data.get('kind')=='state-calculation' and isinstance(request:=data.get('request'),dict):
                if request.get('operation') in ('place','lqr') and record['parents']:
                    model=self._typed_parent_description(record,{'result_id':record['parents'][0]},'state_space')
                    if model is not None:
                        return {'kind':'calculation','data_kind':'state_feedback_design','verified':verified,
                                'status':'approximate','model':model}
        if record['kind']=='calculation' and 'verified_provenance' in record:
            if isinstance(references:=data.get('calculated_data'),dict) and 'trajectories' in references:
                signals=self._describe_trajectories(record,references)
                if signals is not None:
                    return {'kind':'calculation','data_kind':'state_trajectories','signals':signals,
                            'status':'approximate','verified':True}
        expression=self.expression(key)
        info={'kind':record['kind'],'expression':expression is not None,'variable':expression.variable if expression else None,'units':expression.units if expression else ''}
        from .project_catalog import result_status
        info['status'],info['qualifiers']=result_status(data)
        result=data.get('result',{});request=data.get('request',{})
        if (isinstance(result,dict) and result.get('operation')=='signal_measures_expression'
                and result.get('domain') in ('continuous','discrete') and isinstance(request,dict)
                and isinstance(request.get('expression'),str) and request['expression'].strip()
                and isinstance(conditions:=request.get('input_conditions',()),(list,tuple))
                and all(isinstance(item,str) for item in conditions)):
            info.update(input_expression=request['expression'],input_variable='n' if result['domain']=='discrete' else 't',input_conditions=tuple(conditions))
        return info

    def _typed_parent(self,record,entry,kind):
        identifier=entry.get('result_id') if isinstance(entry,dict) else None
        if (isinstance(identifier,str) and identifier in record['parents']
                and self._records[identifier]['kind']==kind):
            return self._records[identifier]
        return None

    def _typed_parent_description(self,record,entry,kind):
        parent=self._typed_parent(record,entry,kind)
        return self.describe(parent['id']) if parent is not None else None

    def _describe_trajectories(self,record,references):
        simulation=self._typed_parent(record,references.get('simulation'),'calculation')
        groups=references['trajectories']
        if simulation is None or simulation['data'].get('kind')!='state-simulation' or not isinstance(groups,dict):
            return None
        source=simulation['data'].get('calculated_data')
        if not isinstance(source,dict):
            return None
        model=self._typed_parent_description(simulation,source.get('model'),'state_space')
        if model is None:
            return None
        signals={}
        for index in range(3):
            for family in ('outputs','states','inputs'):
                role=f'{index}:{family}'
                entries=groups.get(role)
                if isinstance(entries,list) and len(entries)==model[family]:
                    channels=[self._typed_parent_description(record,value,'signal') for value in entries]
                    # Preserve channel numbering even if only part of the group is usable.
                    if any(channels):
                        signals[role]=channels
        return signals or None

    def expression(self,key):
        from .result_expressions import expression_result
        record=self._records[key]
        return expression_result(record['data']) if record['kind']=='calculation' else None
    @staticmethod
    def _required_records(key, records):
        return Project._dependency_closure([key],records)

    @staticmethod
    def _dependency_closure(keys,records):
        selected = set()
        pending = list(keys)
        while pending:
            current = pending.pop()
            if current not in selected:
                selected.add(current)
                record = records[current]
                pending.extend(ref for ref in _dependencies(record) if ref in records)
        return selected

    def origin_count(self,keys):
        records={row['id']:row for row in self._stable_records()}
        roots=set(keys)
        return len(self._dependency_closure(roots,records)-roots)

    def channel_selection(self,keys):
        """Return just the requested channels and the union of their origins."""
        source=self.snapshot()
        requested=tuple(keys)
        roots=set(requested)
        if not roots or len(roots)!=len(requested):
            raise ValueError('Marcá al menos un canal y evitá identificadores repetidos.')
        if not roots.issubset(row['id'] for row in source.channel_headers()):
            raise ValueError('La selección contiene canales inexistentes, archivados o incompatibles.')
        required=self._dependency_closure(roots,source._records)
        subset=Project()
        for key,row in source._records.items():
            if key not in required:
                continue
            if row['kind']=='signal':
                view={**row.get('channel_view',{}),'selected':key in roots}
                if key not in roots:
                    view['visible']=False
                row={**row,'channel_view':view}
            subset._records[key]=row
        return subset

    def export_record(self,key,path):
        from .project_json import save

        records = {record['id']: record for record in self._stable_records()}
        selected = self._required_records(key, records)
        save(path,tuple(record for identifier,record in records.items() if identifier in selected))
    def get(self,key):
        record=self._records[key];value=decode(record['kind'],record['data'])
        if isinstance(value,Transfer) and value.domain=='digital' and 'sample_period_s' not in record['data']:value.sample_period_s=self.sample_period(key)
        return value

    def calculation_for_replay(self, key, operation):
        """Return a verified calculation and its direct parent IDs from one record."""
        with self._records_lock:
            record = self._records[key]
            data = record['data']
            if (record['kind'] != 'calculation' or data.get('operation') != operation
                    or type(data.get('schema')) is not int or data['schema'] != 1
                    or 'verified_provenance' not in record):
                raise ValueError('El resultado requiere una ejecución guardada con procedencia verificada.')
            return decode('calculation', data), tuple(record['parents'])

    def sample_period(self,key):
        """Recover a legacy clock only when explicit ancestor clocks agree."""
        with self._records_lock:
            return self._inherited_period(key)

    def _inherited_period(self,key):
        import math
        seen = set()
        periods = set()
        pending = [key]
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            record = self._records[current]
            if record['kind']=='signal' and record['data'].get('metadata',{}).get('irregular_time_grid'):
                return None
            declared, period = _record_period(record)
            if not declared:
                pending.extend(record['parents'])
            elif period is not None:
                periods.add(period)
        periods = sorted(periods)
        return periods[0] if periods and all(math.isclose(period,periods[0],rel_tol=1e-12,abs_tol=0) for period in periods) else None
    def save(self,path):
        with self._records_lock:
            if str(path).lower().endswith('.slproj'):
                from .project_archive import save
                save(path, self)
            else:
                from .project_json import save
                save(path, self._stable_records())
            self.dirty=False

    def document(self):
        return dict(format='signallab-project',schema_version=2,records=self.records())

    @classmethod
    def from_document(cls, document, *, checkpoint=None):
        if not isinstance(document,dict):raise ValueError('El archivo de proyecto debe contener un objeto JSON.')
        version = document.get('schema_version')
        if document.get('format')!='signallab-project' or type(version) is not int or version not in (1,2):raise ValueError('Proyecto SignalLab incompatible.')
        records=document.get('records')
        if not isinstance(records,list):raise ValueError('El proyecto no contiene una lista de objetos.')
        staging={};ids=set();forward_links=False
        for record in records:
            if checkpoint is not None:
                checkpoint()
            if not isinstance(record,dict) or not isinstance(record.get('id'),str) or not record['id'] or record['id'] in ids:raise ValueError('Identificadores de proyecto inválidos o repetidos.')
            ids.add(record['id'])
        for number,record in enumerate(records,1):
            if checkpoint is not None:
                checkpoint()
            if record.get('kind') not in ('signal','system','state_space','calculation') or not isinstance(record.get('data'),dict):raise ValueError('Registro '+str(number)+': tipo o datos de resultado inválidos.')
            try:value=decode(record['kind'],record['data'],checkpoint=checkpoint)
            except (KeyError,TypeError,ValueError,IndexError,OverflowError) as exc:raise ValueError('Registro '+str(number)+' ('+record['id']+'): definición incompleta o inválida. '+str(exc)) from exc
            if (not isinstance(record.get('title'),str) or not isinstance(record.get('operation',''),str)
                    or not isinstance(record.get('parents'),list)
                    or any(not isinstance(parent,str) for parent in record['parents'])):
                raise ValueError('Registro '+str(number)+': título, operación o procedencia inválidos.')
            # Los padres deben preceder al resultado: también impide ciclos.
            if any(parent not in staging for parent in record['parents']):raise ValueError('Procedencia faltante o circular.')
            stored = deepcopy(_record_without_samples(record))
            stored.setdefault('operation','')
            if 'organization' in stored:
                from .project_catalog import organization
                stored['organization']=organization(stored['organization'])
            if isinstance(value, Signal):
                value.values.setflags(write=False)
                stored['data']['values'] = value.values
                for name in ('origin','step','units','name','domain','expression'):
                    stored['data'][name] = getattr(value,name)
            elif isinstance(value, Transfer):
                for name in ('domain','name'):
                    stored['data'][name] = getattr(value,name)
            _validate_record(stored, staging, checkpoint)
            if _check_calculated_links(stored,ids,staging):
                forward_links=True
            staging[record['id']] = stored
        if forward_links:
            # Legacy embedded links may point ahead. Check the combined graph
            # only when the serialized order does not already prove acyclicity.
            from graphlib import TopologicalSorter, CycleError
            graph=TopologicalSorter()
            for key, stored in staging.items():
                if checkpoint is not None:checkpoint()
                graph.add(key,*_dependencies(stored))
            try:graph.prepare()
            except CycleError as exc:raise ValueError('La procedencia de los resultados contiene una referencia circular.') from exc
        project=cls()
        project._records=staging
        digests = {}
        for record in staging.values():
            if 'verified_provenance' in record:
                project._verify_record(record, checkpoint or (lambda: None), digests)
        return project

    def merge(self,path):
        if str(path).lower().endswith('.slproj'):
            from .project_archive import load
            source = load(path)[0]
        else:
            source = self.from_document(read_document(path))
        return len(self.incorporate(source))

    def incorporate(self, source, *, root=None, operation_prefix=''):
        """Copy a validated project or one result and its provenance with new IDs."""
        records = {record['id']: record for record in source._stable_records()}
        selected = records.keys() if root is None else self._required_records(root, records)
        mapping = {key: uuid4().hex for key in records if key in selected}
        imported = {}
        changed_digests = {}
        for key, new_key in mapping.items():
            record = records[key]
            copied = deepcopy(_record_without_samples(record))
            copied['id'] = new_key
            copied['parents'] = [mapping[parent] for parent in record['parents']]
            if operation_prefix:
                copied['operation'] = operation_prefix + record['operation']
            if copied['kind'] == 'signal':
                copied['data']['values'] = record['data']['values']
            elif copied['kind'] == 'calculation':
                changed = False
                for node, field, identifier in _calculated_references(copied['data'].get('calculated_data')):
                    node[field] = mapping[identifier]
                    changed = True
                if changed:
                    changed_digests[key] = encoded_digest('calculation', copied['data'], lambda: None)
            proof = copied.get('verified_provenance')
            if proof is not None:
                if key in changed_digests:
                    proof['content'] = changed_digests[key]
                proof['parents'] = [changed_digests.get(parent,digest)
                                    for parent,digest in zip(record['parents'],proof['parents'],strict=True)]
            imported[new_key] = copied
        with self._records_lock:
            if imported:
                self._records.update(imported)
                self._mark_changed()
        return mapping


def _record_period(record):
    """Return whether this record decides the clock, even when its value is absent."""
    import math
    kind, data = record['kind'], record['data']
    if kind == 'system':
        if data['domain'] != 'digital':
            return True, None
        return 'sample_period_s' in data, data.get('sample_period_s')
    if kind == 'state_space':
        return True, data.get('dt')
    if kind == 'signal':
        rate = data.get('metadata',{}).get('sample_rate_hz') if data['domain']=='discrete' else None
        if isinstance(rate,bool):
            return True, None
        try:
            period = 1/float(rate)
        except (ValueError,TypeError,ZeroDivisionError,OverflowError):
            period = None
        return True, period if period is not None and math.isfinite(period) and period>0 else None
    for field, clock_key in (('cas_answer','system_context'),('result','sample_period_s')):
        payload = data.get(field)
        if isinstance(payload,dict) and clock_key in payload:
            from .transform_context import result_period
            return True, result_period(data)
    return False, None


def read_document(path, *, checkpoint=None):
    from .input_files import read_json
    return read_json(path, checkpoint=checkpoint)
