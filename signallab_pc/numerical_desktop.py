"""Prepare a numerical result in the worker and publish it when accepted."""

from .jobs import checkpoint
from .numerical_application import run_numerical,store_numerical
from .project import Project


def run_numerical_tool(window,request,message,accept,*,with_key=False):
    project=window.project
    route=getattr(window,'current_operation',None)
    tool={'title':route[0],'route':list(route)} if route else None

    def work():
        execution=run_numerical(request)
        prepared=Project()
        key=store_numerical(prepared,execution,tool=tool)
        return execution,prepared,key

    def complete(result):
        execution,prepared,key=result
        journal=getattr(window,'_result_journal',None)
        if journal is not None:journal.reported(result,outputs_registered=True)
        if window.project is project:
            project.publish_prepared(prepared,before_commit=checkpoint)
            accept(execution,key) if with_key else accept(execution)

    window._run_operation(message,work,complete)
