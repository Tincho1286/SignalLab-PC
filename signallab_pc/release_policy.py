"""Version namespaces for publishing SignalLab LTS and engineering previews."""

LTS_BASE = '2.0.0'
LTS_FAMILY = (2, 0)
PREVIEW_MINIMUM = (2, 1, 0)
FINAL_RELEASE = '3.0.0'
TRANSITION_PREVIEW = '3.0.0-rc.3'


def supports_final_release(version):
    """The transition Preview and its successors use the new signing identity."""
    from .update_manifest import version_order

    return version_order(version) >= version_order(TRANSITION_PREVIEW)


def publication_version(version, channel):
    from .update_manifest import FINAL_3_0, FINAL_RANK, version_order

    order = version_order(version)
    numeric = order[:3]
    candidate = numeric >= FINAL_3_0 and order[3] < FINAL_RANK
    if channel == 'stable':
        if numeric[:2] != LTS_FAMILY and (numeric < FINAL_3_0 or candidate):
            raise ValueError('Stable admite la familia histórica 2.0.x y versiones finales desde 3.0.0.')
    elif channel == 'preview':
        if not candidate and (numeric[0] != 2 or numeric < PREVIEW_MINIMUM):
            raise ValueError('Preview admite entregas desde 2.1.0 de la serie 2 y candidatos desde 3.0.0.')
    else:
        raise ValueError('Seleccioná el canal stable o preview.')
    return numeric


def preview_branch(version):
    from .update_manifest import FINAL_3_0

    return 'main' if publication_version(version,'preview') >= FINAL_3_0 else 'develop'
