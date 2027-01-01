"""Undo diagram edits without touching the saved file, the project or a running job."""
from copy import deepcopy

from .workflow_draft import WorkflowDraft


class WorkflowHistory:
    def __init__(self, editor):
        self.editor = editor
        self.undo = []
        self.redo = []
        self.current = None

    def snapshot(self):
        editor = self.editor
        return (deepcopy(editor.draft.document), dict(editor.draft.bindings),
                editor.live_source, deepcopy(editor.live_settings), editor.selection_name())

    def record(self):
        current = self.snapshot()
        if self.current is not None and current[:-1] != self.current[:-1]:
            self.undo.append(self.frame(self.current))
            del self.undo[:-30]
            self.redo.clear()
        self.current = current

    def frame(self, state):
        canvas = self.editor.canvas
        return state, canvas.positions(), list(canvas._undo), list(canvas._redo)

    def restore(self, source, destination):
        editor = self.editor
        if not source or editor._active_job is not None or not editor.try_sync():
            return
        destination.append(self.frame(self.snapshot()))
        state, positions, movements, reversed_movements = source.pop()
        document, bindings, live_source, live_settings, selected = state
        self.current = None
        editor.draft = WorkflowDraft(bindings=bindings)
        editor.draft.document = document
        editor.live_source = live_source
        editor.live_settings = live_settings
        editor._live_output_explicit = False
        editor.title.setText(document['title'])
        editor.selected_input = selected if selected in editor.draft.inputs else None
        editor.rebuild_stages(editor.stage_index_for(selected), positions=positions)
        editor.canvas._undo = movements
        editor.canvas._redo = reversed_movements
        editor.refresh_inputs()
        editor.refresh_live_inputs()
        editor.status.setText('Se restauró la edición del diagrama. Revisá las entradas antes de ejecutar.')
