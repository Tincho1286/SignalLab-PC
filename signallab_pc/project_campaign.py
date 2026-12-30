"""Register and resume the verified campaigns of the native engines."""

from dataclasses import asdict, dataclass
from pathlib import Path

from . import __version__
from .campaign_files import CampaignCheckpoint, safe_file
from .communications_sweep import (
    SWEEP_MANIFEST, SweepResult, export_sweep_csv, load_sweep, run_sweep,
    summarize_sweep_repetitions, sweep_header,
)
from .execution import ExecutionContext
from .monte_carlo import (
    CAMPAIGN_MANIFEST, CampaignResult, campaign_header, export_campaign_csv,
    load_campaign, run_campaign,
)
from .operation_provenance import encoded_digest, settings_digest
from .project import Project
from .project_catalog import can_resume_campaign


_ENGINES={CAMPAIGN_MANIFEST:'monte_carlo',SWEEP_MANIFEST:'communications_sweep'}
_TITLES={'monte_carlo':'Campaña de Monte Carlo','communications_sweep':'Barrido de comunicaciones'}


def _previous(project, key, context):
    record=project._records[key]
    value=record['data']
    if record['kind']!='calculation' or not can_resume_campaign(value):
        raise ValueError('El registro seleccionado no contiene una campaña reanudable.')
    if 'verified_provenance' in record:
        project._verify_record(record, context.checkpoint, {})
    if value['operation']=='project_campaign':
        if 'verified_provenance' not in record:
            raise ValueError('La campaña del proyecto requiere procedencia verificada.')
        checkpoint=value.get('checkpoint')
        if not isinstance(checkpoint,dict) or checkpoint.keys()!={'definition_sha256','completed','prefix_sha256'}:
            raise ValueError('Falta el punto de control de la campaña en el proyecto.')
        checkpoint=CampaignCheckpoint(**checkpoint)
        if not isinstance(value.get('definition'), dict) or settings_digest(value['definition'])!=checkpoint.definition_sha256:
            raise ValueError('La definición de la campaña guardada difiere de su huella.')
        return value['kind'],checkpoint
    rows=value['replicate_summaries']
    if (not isinstance(rows,list) or len(rows)!=value['replicas']
            or settings_digest(rows)!=value['replicate_sha256']):
        raise ValueError('Las réplicas históricas difieren de su huella.')
    return 'monte_carlo',CampaignCheckpoint.capture(value['settings_sha256'],rows,context.checkpoint)


def _load_or_resume(manifest, previous, context):
    kind=_ENGINES[manifest.name]
    folder=manifest.parent
    if previous is None:
        return load_campaign(folder,context) if kind=='monte_carlo' else load_sweep(folder,context)
    expected_kind,checkpoint=previous
    if expected_kind!=kind:
        raise ValueError('El manifiesto elegido corresponde a otro tipo de campaña.')
    if kind=='monte_carlo':
        spec,fingerprint,_=campaign_header(folder,context)
    else:
        spec,fingerprint=sweep_header(folder,context)
    if fingerprint!=checkpoint.definition_sha256:
        raise ValueError('La campaña elegida usa otra configuración, semilla o versión numérica.')
    if kind=='monte_carlo':
        return run_campaign(spec,folder,context,resume_checkpoint=checkpoint)
    return run_sweep(spec,folder,context,resume_checkpoint=checkpoint)


def _document(kind, result, context):
    if isinstance(result,CampaignResult):
        rows=result.replicas
        planned=result.spec.replicas
        complete=result.report['status']!='incomplete'
        report=result.report
    else:
        rows=result.runs
        planned=result.planned
        complete=result.complete
        report={'status':'complete' if complete else 'incomplete',
                'summaries':summarize_sweep_repetitions(result),
                'scope':'BER, SER y EVM se estiman con corridas alineadas. '
                        'Los intervalos t requieren al menos tres réplicas válidas por punto.'}
    checkpoint=CampaignCheckpoint.capture(result.fingerprint,rows,context.checkpoint)
    if settings_digest(result.definition)!=checkpoint.definition_sha256:
        raise ValueError('La definición nativa del experimento no coincide con su huella.')
    data={'operation':'project_campaign','schema':1,'kind':kind,'definition':result.definition,
          'checkpoint':asdict(checkpoint),'planned':planned,'complete':complete,
          'application_version':__version__,'scientific_status':'estimated' if complete else 'incomplete',
          'report':report}
    if isinstance(result,SweepResult):
        data['runs']=list(rows)
    return data,checkpoint


@dataclass(frozen=True, slots=True)
class PreparedCampaign:
    _baseline: Project
    _staged: Project
    _context: ExecutionContext
    key: str
    kind: str
    complete: bool
    planned: int
    completed: int
    executed: int
    _native: CampaignResult | SweepResult
    _changed: bool

    def publish(self, project):
        self._context.checkpoint()
        if self._changed:
            project.publish_prepared(self._staged,based_on=self._baseline,before_commit=self._context.checkpoint)
        elif not project._same_dependency(self.key,self._baseline._records[self.key]):
            raise ValueError('La campaña guardada cambió o ya no está en el proyecto.')
        return self.key

    def export_csv(self, path):
        destination=Path(path).resolve()
        directory=self._native.folder if isinstance(self._native,CampaignResult) else self._native.directory
        if destination.is_relative_to(directory):
            raise ValueError('Guardá el CSV fuera de la carpeta de la campaña.')
        export=export_campaign_csv if self.kind=='monte_carlo' else export_sweep_csv
        export(self._native,destination,self._context)

    def receipt(self):
        return {'result_id':self.key,'kind':self.kind,'complete':self.complete,'planned':self.planned,
                'completed':self.completed,'executed':self.executed}


def prepare_campaign(project, manifest, *, prior=None, context=None):
    """Validate a native manifest and prepare its Project record without mutating the live catalog."""
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint()
    path=Path(manifest)
    if path.name not in _ENGINES or not safe_file(path.parent,path.name).is_file():
        raise ValueError('Elegí un manifiesto regular monte-carlo.json o campaign.json.')
    path=path.parent.resolve()/path.name
    baseline=project.snapshot()
    previous=_previous(baseline,prior,ctx) if prior is not None else None
    result=_load_or_resume(path,previous,ctx)
    kind=_ENGINES[path.name]
    data,checkpoint=_document(kind,result,ctx)
    staged=baseline.snapshot()
    existing=baseline.get(prior) if prior is not None and checkpoint==previous[1] else None
    changed=not (isinstance(existing,dict) and existing==data)
    if changed:
        parents=() if prior is None else (prior,)
        digests=tuple(staged.record_digest(key,ctx.checkpoint) for key in parents)
        proof=(encoded_digest('calculation',data,ctx.checkpoint),digests,ctx.checkpoint)
        key=staged.add(data,title=_TITLES[kind],operation='Campaña de proyecto',parents=parents,verification=proof)
    else:
        key=prior
    return PreparedCampaign(baseline,staged,ctx,key,kind,data['complete'],data['planned'],
                            checkpoint.completed,result.executed,result,changed)
