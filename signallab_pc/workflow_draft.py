"""Editable workflow documents and project assignments before validation."""

from copy import deepcopy
import json

from .workflow_application import MAX_DOCUMENT_BYTES, MAX_STEPS, WorkflowDefinition, _ARITY, _LABEL
from .workflow_capabilities import WorkflowParameterError


def definition_text(definition):
    document = definition.document()
    content = json.dumps(document, ensure_ascii=False, allow_nan=False, indent=2)
    if len(content.encode('utf-8')) > MAX_DOCUMENT_BYTES:
        content = json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    if len(content.encode('utf-8')) > MAX_DOCUMENT_BYTES:
        raise ValueError(f'La definición supera el máximo de {MAX_DOCUMENT_BYTES // 1024} KiB.')
    return content


class WorkflowDraft:
    def __init__(self, definition=None, bindings=None):
        self.document = (definition.document() if definition is not None else
                         dict(schema=1, title='', inputs=[], steps=[], outputs=[]))
        self.bindings = dict(bindings or {})

    @property
    def steps(self):
        return self.document['steps']

    @property
    def inputs(self):
        return self.document['inputs']

    @property
    def outputs(self):
        return self.document['outputs']

    def _check_name(self, name):
        if not _LABEL.fullmatch(name) or name in self.inputs or any(name == step['id'] for step in self.steps):
            raise ValueError('Usá un nombre único de hasta 48 caracteres. Empezá con una letra y usá letras ASCII, números o _.')

    def _next_name(self, prefix):
        taken = set(self.inputs) | {step['id'] for step in self.steps}
        return next(f'{prefix}_{i}' for i in range(1, len(taken) + 2) if f'{prefix}_{i}' not in taken)

    def add_input(self, prefix='entrada'):
        if len(self.inputs) == MAX_STEPS:
            raise ValueError(f'El flujo admite hasta {MAX_STEPS} entradas externas.')
        name = self._next_name(prefix)
        self.inputs.append(name)
        return name

    def add_step(self, operation, parameters):
        self._check_stage_count()
        size = min(_ARITY[operation])
        name = self._next_name(operation)
        self.steps.append(dict(id=name, operation=operation, inputs=[''] * size, parameters=deepcopy(parameters)))
        self.outputs.append(name)
        return len(self.steps) - 1

    def duplicate(self, index):
        self._check_stage_count()
        step = deepcopy(self.steps[index])
        step['id'] = self._next_name(step['operation'])
        self.steps.insert(index + 1, step)
        if self.steps[index]['id'] in self.outputs:
            self.outputs.append(step['id'])

    def paste_steps(self, selection):
        """Copy a branch atomically, retaining only existing external links."""
        if len(self.steps) + len(selection) > MAX_STEPS:
            raise ValueError(f'El flujo admite hasta {MAX_STEPS} etapas.')
        available = set(self.inputs) | {step['id'] for step in self.steps}
        copies = {}
        for step, primary in selection:
            index = self.add_step(step['operation'], step['parameters'])
            new = self.steps[index]
            copies[step['id']] = new['id']
            new['inputs'] = [copies.get(name, name if name in available else '') for name in step['inputs']]
            if not primary:
                self.outputs.remove(new['id'])
        return copies

    def _check_stage_count(self):
        if len(self.steps) == MAX_STEPS:
            raise ValueError(f'El flujo admite hasta {MAX_STEPS} etapas.')

    def rename(self, old, new):
        if new == old:
            return
        self._check_name(new)
        self._replace_references(old, new)
        if old in self.inputs:
            self.inputs[self.inputs.index(old)] = new
            if old in self.bindings:
                self.bindings[new] = self.bindings.pop(old)
        else:
            next(step for step in self.steps if step['id'] == old)['id'] = new
            if old in self.outputs:
                self.outputs[self.outputs.index(old)] = new

    def _replace_references(self, old, new):
        for step in self.steps:
            step['inputs'][:] = [new if source == old else source for source in step['inputs']]

    def remove_input(self, name):
        self._replace_references(name, '')
        self.bindings.pop(name, None)
        self.inputs.remove(name)

    def remove_step(self, index):
        name = self.steps.pop(index)['id']
        self._replace_references(name, '')
        if name in self.outputs:
            self.outputs.remove(name)

    def move(self, index, destination):
        proposed = self.steps.copy()
        proposed.insert(destination, proposed.pop(index))
        available = set(self.inputs)
        for step in proposed:
            if any(source and source not in available for source in step['inputs']):
                raise ValueError(f'La etapa {step["id"]} quedaría antes de una etapa de la que depende.')
            available.add(step['id'])
        self.steps[:] = proposed

    def connect(self, source, target, port):
        """Update one inlet and keep the schema-1 topological execution order."""
        from .workflow_capabilities import LIVE_MONITORS
        by_name = {step['id']:step for step in self.steps}
        if target not in by_name or not 0 <= port < len(by_name[target]['inputs']):
            raise ValueError('El bloque no tiene esa entrada.')
        if source and source not in self.inputs and source not in by_name:
            raise ValueError('La fuente ya no existe en el flujo.')
        if source in by_name and by_name[source]['operation'] in LIVE_MONITORS:
            raise ValueError('Un visor es un destino final. Conectá la salida del bloque anterior.')
        step = by_name[target]
        updated = step['inputs'].copy()
        updated[port] = source
        connected = [name for name in updated if name]
        if len(connected) != len(set(connected)):
            raise ValueError(f'«{target}» requiere una fuente distinta en cada entrada.')
        pending = list(self.steps)
        ordered = []
        available = set(self.inputs) | {''}
        while pending:
            candidate = next((row for row in pending if set(updated if row is step else row['inputs']) <= available),None)
            if candidate is None:
                raise ValueError('Esa conexión forma un ciclo. Elegí una salida que no dependa de este bloque.')
            ordered.append(candidate)
            available.add(candidate['id'])
            pending.remove(candidate)
        step['inputs'][:] = updated
        self.steps[:] = ordered

    def definition(self):
        if not self.document['title'].strip():
            raise WorkflowParameterError('title', 'Nombre del flujo. Escribí un nombre para identificar el análisis. '
                                         'Por ejemplo, «Filtro y espectro».')
        if not self.steps:
            raise ValueError('Agregá al menos una etapa.')
        if not self.outputs:
            raise WorkflowParameterError('outputs', 'Falta elegir una salida principal. En «Salidas», marcá al menos '
                                         'un bloque para guardar su resultado. Por ejemplo, el último de la cadena.')
        for step in self.steps:
            if not all(step['inputs']):
                raise ValueError(f'Etapa {step["id"]}. Elegí una fuente para cada entrada.')
            if len(set(step['inputs'])) != len(step['inputs']):
                raise ValueError(f'Etapa {step["id"]}. Elegí entradas con nombres distintos.')
        definition = WorkflowDefinition(self.document)
        definition_text(definition)
        return definition
